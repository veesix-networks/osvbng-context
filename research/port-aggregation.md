# Research note: a port carried by several links, with LACP (UP node stack)

- Issue: osvbng #675
- Date: 2026-12-15
- Status: built in part, 2026-12-15 (osvbng #675): the rows marked done; AGG-15 is open, see design/port-aggregation.md "As built"
- Ledger prefix: AGG

## Question

A port of a user plane is one device (research/dataplane-port.md, ADR
0052). An operator whose link to the access or the core switch is a
link aggregation group cannot connect it, and one link is a single
point of failure for every subscriber on the port. v0 had bonded
ports; this tree has none.

What is the least this tree needs so that a role name such as
`access0` is carried by two or more links, with LACP toward the far
end, and everything that names a port (circuits, uplinks, resilience
groups, the virtual MAC, QoS, the punt path, counters, the kernel
mirror of a core port) behaves on it as on any port?

No protocol is written here. LACP itself is run by VPP's lacp plugin;
what this note pins down is what that plugin and VPP's bonding do, at
source, and what this tree must configure, expose and prove around
them.

## Sources read

- VPP v26.06 (the pinned tag), `src/vnet/bonding`: `bond.api`
  (`bond_create2`, `bond_add_member`, `bond_detach_member`,
  `sw_bond_interface_dump`, `sw_member_interface_dump`), `cli.c`
  (`bond_create_if`, `bond_add_member`, `bond_detach_member`, the link
  flag in `bond_set_intf_weight`'s neighbour at lines 28 to 39, the
  secondary addresses at 343 to 365, the member's MAC at 780 to 822,
  the feature enable at 851 to 865), `device.c` (the flag change at
  60 to 98, admin up at 102 to 113, `bond_add_del_mac_address` at 117
  to 150, the transmit path), `node.c` (`bond-input`, the rewrite at
  76 to 121, `bond_update_next` at 124 to 168).
- VPP v26.06, `src/plugins/lacp`: `lacp.api`
  (`sw_interface_lacp_dump`), `lacp.c` (`lacp_init_neighbor`, the
  actor's defaults at 320 to 352), `node.c` (the ethertype
  registration at 168), `protocol.h`, `ptx_machine.h`, `rx_machine.c`,
  `mux_machine.c`.
- VPP v26.06, `src/plugins/dpdk/device/common.c` 460 to 480 (a device
  is started with all-multicast on).
- OpenConfig `openconfig-if-aggregate.yang` and `openconfig-lacp.yang`,
  fetched 2026-12-15 into `research/specs/openconfig/`.
- DPDK's mlx5 guide (`research/specs/dpdk/nic-mlx5.md`, the
  `lacp_by_user` devarg).
- This tree: `internal/dataplane/vpp/ports.go`, `dpdk.go`, `links.go`,
  `adopt.go`, `client_srg.go`; osvbng-vpp `plugins/bng_qos/bng_qos.c`
  (`bng_qos_owner`), `bng_qos_port.c`, `bng_l2gw/bng_l2gw.c`,
  `bng_punt/bng_punt_egress.c`.
- v0 at its branch head: `pkg/southbound/bond.go`,
  `pkg/config/interfaces/interfaces.go`, `docs/configuration/interfaces.md`.
- Not read: IEEE Std 802.1AX itself. It is not in the corpus and is
  not freely redistributable. Nothing here implements a clause of it;
  the rows that name LACP behavior cite the lacp plugin's code, which
  is what runs. If a later change writes LACP state machine code, the
  standard is obtained first (rule 3).

## What VPP does, as read

1. **A bond is an interface of its own.** `bond_create2` makes
   `BondEthernet<id>` with a mode (round robin, active-backup, XOR,
   broadcast, LACP), a transmit hash (L2, L23, L34), an optional MAC
   and nothing else; mode and hash are fixed for its life (there is no
   set message). `bond_add_member` adds an interface with two flags,
   passive and long timeout.
2. **Receive.** Adding a member enables `bond-input` on the member's
   `device-input` arc. It rewrites the buffer's receive interface to
   the bond's for every frame except the slow protocols (ethertype
   0x8809), CDP and LLDP, which keep the member's, and passes the
   frame on down the member's arc. So everything after it sees the
   bond: sub-interfaces of the bond match, and a punt names the bond.
   A feature another plugin enables on the bond's own `device-input`
   arc never runs, since no device receives as the bond.
3. **Transmit.** The bond's transmit node picks an active member by
   the hash and hands the frame to that member's output. With no
   active member it drops.
4. **Link.** The bond's link flag is up while it is admin up and has
   at least one active member (`cli.c` 28 to 39). With LACP a member
   is active once the mux machine reaches collecting and distributing
   with the partner; in the other modes, while its link is up. VPP has
   no minimum-links setting.
5. **MAC.** Without a custom MAC the bond takes its first member's
   address and every later member is rewritten to it; with one, every
   member is. A secondary address added to the bond is added to every
   member, and to a member that joins later (`device.c` 117 to 150,
   `cli.c` 343 to 365); a member that refuses fails the add.
6. **LACP.** The actor's system id is the bond's MAC, its key the
   bond's id, system and port priority the plugin's defaults (not
   settable by API). Short timeout by default: the partner is asked
   for a PDU a second and is expired after three; long timeout asks
   for one every thirty and expires after ninety. Passive waits for
   the partner to speak first. LACP PDUs reach the plugin through the
   ethertype registration in ethernet-input, on the member's own
   interface index. A DPDK device is started with all-multicast on, so
   the slow protocols group address is received without promiscuity.
7. **MTU.** The bonding code has no frame size handler: setting the
   bond's hardware MTU does not size the members.
8. **State.** `sw_member_interface_dump` lists a bond's members;
   `sw_interface_lacp_dump` gives each member's machine states and the
   actor and partner tuples (system, key, port, state bits).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| AGG-1 | An aggregated port's identity everywhere outside the UP is its role name; the devices that carry it, their count and their order are the node's binding and never cross the SCi or the CPRi | CLAUDE.md rule 5; ADR 0052 points 1 and 2; DPP-1, DPP-2 | done | osvbng #675: `TestAggregateBindings` (the members are the binding's, named by position), `TestPortAggregationRenderedAndClassed` (the entity carries the operator's settings and nothing of a member), `TestUserPlaneStateFromTheServer` (the status names members by index) |
| AGG-2 | A role the node binds to more than one device is one port to the driver: the bond's interface index is the port's, so circuits, uplinks, sub-interfaces, the punt's port name and counters need no second path | VPP bonding node.c 76 to 121 (the receive interface is rewritten to the bond's) | done | `TestAggregateMadeInANewLife` (the bond's index is the role's port, a member is no port); tests/61 "Each Role Bound To Two Interfaces Is One Port Named By The Role", "A Subscriber Comes Online Over The Aggregated Access Port" |
| AGG-3 | The bond is found by its role name in every agent life, launched or adopted, and its members by names derived from the role; nothing depends on `BondEthernet<id>` or on attach order | rule 5; DPP-5; VPP bond.api `bond_create2` (the name is VPP's) | done | `TestAggregateMadeInANewLife`, `TestAggregateAdoptedAsItIs`; tests/61 "An Agent Restart Adopts The Aggregates And Flaps Nothing" |
| AGG-4 | The bond's MAC is the same in every dataplane life: stated by the driver from the binding, not whichever member VPP added first | VPP bonding cli.c 780 to 812 | done | `TestAggregateMadeInANewLife` (the bond made with the first member's MAC); tests/61 "A Change Of The Hash Waits For A Dataplane Restart And Keeps The Bond's MAC" |
| AGG-5 | What an operator chooses is set in the configuration, on the port: the aggregation type, the LACP rate and activity, the transmit hash, the minimum number of members; none is hardcoded | CLAUDE.md rule 8a, rule 9 question 4; openconfig-if-aggregate `lag-type`, `min-links`; openconfig-lacp `interval`, `lacp-mode` | done | `TestPortAggregationRenderedAndClassed`, `TestAggregatePortEntity` |
| AGG-6 | A setting VPP fixes at the bond's creation (type, hash) is a launch setting: a change is staged and takes effect at the next dataplane start, reported pending until then, never a delete and re-create under live circuits | VPP bond.api (no set message); ADR 0048; rule 12 | done | `TestPortAggregationRenderedAndClassed` (the class), `TestAggregatePortEntity` (held, pending, nothing programmed); tests/61 "A Change Of The Hash Waits For A Dataplane Restart And Keeps The Bond's MAC" |
| AGG-7 | A member lost leaves the port up and its sessions untouched; the port's link is down when fewer members than the configured minimum are active, and that is the link a resilience group tracks | VPP bonding cli.c 28 to 39; TR-459 4.4.7, R-35, R-117 (ADR 0038 point 9); openconfig-if-aggregate `min-links` | done | `TestAggregateLinkIsTheMembersAgainstMinLinks`; tests/61 "A Member Lost Leaves The Port Up And The Subscriber Online", "Below Min-Links The Port's Link Is Down And Its Group Withdraws" |
| AGG-8 | With LACP a member that has not agreed with the partner carries no traffic in either direction | VPP lacp mux_machine.c; bonding node.c 124 to 168 | done | tests/62-hw-lag "A Far End That Stops Speaking LACP On A Live Link Is Taken Out By LACP Alone" (the link up, the member out of the aggregate, no frame of the aggregate's leaving by it) |
| AGG-9 | The port's MTU sizes every member's device, and a member that cannot take it refuses the port | VPP bonding has no frame size handler; ADR 0052 point 4; DPP-16 | done | `TestAggregatePortEntity` (every member sized, a member's refusal the port's); tests/61 "A Subscriber Comes Online Over The Aggregated Access Port" (both kernel interfaces at 1508, a full-size packet both ways) |
| AGG-10 | A resilience group's virtual MAC on an aggregated port is accepted on every member, and a member that refuses it refuses the group as a single port does | VPP bonding device.c 117 to 150, cli.c 343 to 365; ADR 0036; client_srg.go `errVmacRefused` | done | tests/61 "A Subscriber Comes Online Over The Aggregated Access Port" (the group's virtual MAC answers the subscriber over the bond) |
| AGG-11 | The port's state shows each member's link, whether it is in the aggregate, and the partner's system id and key; a member is named there by its position in the binding, not by a device | rule 5; VPP lacp.api `sw_interface_lacp_details`; openconfig-lacp member state | done | `TestAggregateLinkIsTheMembersAgainstMinLinks`, `TestUserPlaneStateFromTheServer`; tests/61 "Both Members Of Each Port Agree LACP With The Kernel's Bond" |
| AGG-12 | A user plane advertises whether it aggregates, and a user plane that holds a role as one device refuses an aggregation on it by name | CLAUDE.md rule 9 question 3; up-contract.md capability gating | done | `TestAggregatePortEntity` (an aggregation on a role bound to one device refused by name); tests/61 "Each Role Bound To Two Interfaces Is One Port Named By The Role" (the capability as advertised) |
| AGG-13 | A core port that is aggregated carries its kernel mirror pair as a single port does: FRR's sessions run over the bond | ADR 0038; VPP linux-cp | done | tests/61 "The Routing Stack Runs Over The Aggregated Core Port" |
| AGG-14 | The L2 gateway works on an aggregated port: its `device-input` feature runs for frames of the bond | VPP bonding node.c (a feature on the bond's own arc never runs); bng_l2gw.c 33 to 36 | done | tests/64 "The Gateway's Input Runs On Every Member Behind The Bond's", "Every Subscriber Reaches The Retail BNG Through The Aggregates", "Either Member Of The Access Port Alone Carries Every Line", "Either Member Of The Handoff Port Alone Carries Every Line" |
| AGG-15 | The QoS owner rule names a worker that serves the port: on an aggregated port, a worker that polls a member's queue | bng_qos.c `bng_qos_owner`, `serves_port` (reads the port's own receive queues, of which a bond has none); ADR 0060 point 3 | open | - |
| AGG-16 | The cost of the bond's receive and transmit nodes is measured on the terminated IPoE and PPPoE paths, release build, and recorded; a path that does not cross a bond pays nothing | CLAUDE.md rule 4; vpp-dataplane-performance.md | done | osvbng-vpp #59: plugins/bng_l2gw/docs/PERF.md "A line on a bond" (bond-input 10.4 clocks a packet, the bond's transmit node 10.4; every row that crosses no bond unchanged) |
| AGG-17 | Group behavior is unchanged: a switchover in both directions with the port aggregated on both members, and a member whose aggregate falls below its minimum loses the group as a port whose link fell | CLAUDE.md rule 10; ADR 0021 | done | tests/63 "Switchover To up2 Moves The Subscribers Within A Second", "Switchover Back To up1 Moves The Subscribers Within A Second", "Below Its Minimum The Active's Port Hands The Group To The Other Member Both Ways" |
| AGG-18 | An agent restart adopts the bond and its members as they are and flaps nothing; LACP stays up through it, since VPP runs it | ADR 0022; ports.go (an adopted port keeps its state) | done | `TestAggregateAdoptedAsItIs`; tests/61 "An Agent Restart Adopts The Aggregates And Flaps Nothing" |
| AGG-19 | LACP is proven against a partner that is not VPP, on real NIC ports as well as in containers | CLAUDE.md "verify against reality"; ADR 0053 | done | tests/61-port-aggregation in containers; tests/62-hw-lag on real NICs: two Intel X520 ports under DPDK on vfio-pci against the Linux kernel's 802.3ad bond on an X710, "Both Links Agree LACP With The Peer Node's Kernel Bond", "A Carrier Lost On One Link Takes Its Member Out And The Port Stays Up" |
| AGG-20 | The Kubernetes chart binds several devices to a role: a port's members, each bound as a port is, rendered as one binding of the role in the members' order | ADR 0111 amendment of 2026-12-15 (the chart); ADR 0052 point 2 | done | tests/65 "Each Member Is An Attachment And The Role Binds Them In Order", "Both Members Of Each Port Agree LACP With The Kernel's Bond"; scripts/check-helm.sh (`make helm-check`) |

## Options the spec leaves open, and the choice

Each is a recommendation for the ADR; the ones marked for Brandon are
his to decide.

1. **Who names the members.** The node's binding, as it names the one
   device today: a role bound to several devices
   (`access0:0000:01:00.0+0000:01:00.1`, and the same for a kernel
   interface port). The alternative, member devices in the
   configuration, puts PCI addresses in the CP's model and breaks rule
   5 and ADR 0052 on the first resilience group. Chosen: the node.
2. **What the configuration holds.** An `aggregation` container on the
   port with the operator's four settings (AGG-5). OpenConfig splits
   them across the interface (`lag-type`, `min-links`) and a separate
   `/lacp` tree (`interval`, `lacp-mode`); one container on our port
   is simpler and the leaf names are OpenConfig's. A port with the
   container and one device bound is a legal aggregate of one, which
   is how an operator starts with one link and adds the second.
3. **Which types (for Brandon).** OpenConfig has two, LACP and STATIC.
   v0 exposed VPP's five. Recommended: LACP and STATIC (VPP's XOR)
   first, active-backup when someone asks for it, round robin and
   broadcast never (they reorder or duplicate subscriber traffic).
4. **Minimum links.** VPP has none. The driver already owns the
   port's link as reported to the CP and acted on by the group
   (links.go); it counts the active members and reports the link down
   below the minimum. The bond itself keeps forwarding on what it has,
   which is right for a port with no group.
5. **LACP priorities and system id.** Not settable in VPP's API. Left
   at the plugin's defaults; the system id is the bond's MAC, which
   AGG-4 makes stable. A leaf for them would need a VPP patch and
   nobody has asked.
6. **Kernel interface ports.** Two ways and both are kept. A kernel
   bond named as the role's interface already works with no change:
   the kernel runs LACP and the user plane sees one interface. And the
   same binding syntax on kernel interfaces makes a VPP bond of them,
   which costs nothing extra in the driver (a bond's members are
   whatever interfaces the driver attached) and is what lets the
   container suite prove LACP without hardware.
7. **Virtual functions.** LACP is between ports. A VF does not own its
   port's link and a PF's switch may not pass the slow protocols group
   address to it. Documented as physical functions only; not refused
   in code, since the driver cannot tell a VF that would work from one
   that would not.
8. **The L2 gateway (AGG-14).** A wholesale handoff is commonly a LAG,
   so refusing it is not an answer. The feature is enabled on each
   member, after `bond-input`. Whether the plugin resolves a bond to
   its members or the driver names them is the design's question; the
   plugin doing it keeps one call per port (rule 12).
9. **The QoS owner (AGG-15).** `serves_port` reads the port's own
   receive queues. For a bond it must read the members'. A plugin
   change of a few lines, in osvbng-vpp.

## v0 behavior and audited defects

v0 made a VPP bond from a `bond` section on an interface: a mode of
VPP's five, a hash, GSO, a MAC, and members by VPP interface name with
passive and long-timeout flags. Under af_packet it told the operator
to bond in the host and name `bond0`.

- V0-AGG-1: members were VPP interface names
  (`TenGigabitEthernet0/0/0`) in the central configuration, node-local
  identity of exactly the kind rule 5 bans.
- V0-AGG-2: no minimum links; a LAG on one member of four stayed the
  active side of a resilience group.
- V0-AGG-3: the bond's MAC was its first member's unless set, so it
  followed attach order.
- V0-AGG-4: no suite. Nothing in v0's tests made a bond, so none of it
  was proven, LACP against a partner least of all.
- V0-AGG-5: round robin and broadcast were offered on subscriber
  ports.
- Carried forward: VPP's bond and lacp plugin as the mechanism, the
  three hashes, passive and long timeout as the LACP knobs, and the
  kernel bond under af_packet.

## Oracles and real equipment

- **In containers.** A user plane with a role on two veth links and,
  at the far end, a Linux `802.3ad` bond (the kernel's LACP, not
  VPP's). BNG Blaster documents LAG interfaces with LACP; if the
  pinned version's hold up, it is the subscriber side as well, and the
  suite proves subscribers over the aggregate. To be confirmed on the
  rig before the design relies on it.
- **On hardware.** The lab's two 10G links cross the nodes (X520 on
  one, X710 on the other, design/test-hosts.md L3 and L4). The user
  plane takes both physical functions of one node as one role; the
  other node's kernel bond is the partner. L4 is the hardware suites'
  return path and the acceptance suite's management network, so this
  suite runs alone on the nodes.
- **Not proven by this work.** A ConnectX pair: the card stays on its
  kernel driver, and whether the slow protocols frames reach DPDK
  rather than the kernel there is unknown (the mlx5 guide's
  `lacp_by_user` is about a kernel bond over the card, a different
  shape). It waits for the second ConnectX cable. A vendor switch as
  partner: the lab has none.

## No-lock-in and resilience answers

- A second access protocol: nothing here is per protocol; a bond is a
  port.
- A second transport: a VXLAN terminator's underlay and an uplink ride
  a port and so ride an aggregate unchanged (AGG-2, AGG-13).
- A non-VPP UP: the contract carries the operator's four settings and
  a capability; how a UP aggregates is its own (AGG-12).
- Policy hardcoded: none (AGG-5); the two things VPP fixes (priorities,
  the system id) are stated above.
- Resilience: the group tracks the port's link, which AGG-7 defines
  for an aggregate; AGG-17 is the exit test on a two-member group.
  Nothing is projected that was not before: the aggregation settings
  are the port's, per user plane, like its MTU.
- CP failover: the settings are configuration; nothing new in the
  journal.

## Exit

The ADR (the binding, the container, the types, minimum links), then
design/port-aggregation.md mapping AGG-1 to AGG-19 to code and tests,
then the build: the driver and the contract, the two plugin changes in
osvbng-vpp (AGG-14, AGG-15), the YANG and its verifier, a container
suite, the hardware leg on the 10G pair, and the measured cost
(AGG-16).
