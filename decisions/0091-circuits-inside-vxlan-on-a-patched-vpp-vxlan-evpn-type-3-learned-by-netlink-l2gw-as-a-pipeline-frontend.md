# ADR 0091 - Circuits inside VXLAN on a patched VPP vxlan, EVPN type-3 learned by netlink, the L2GW as a pipeline frontend

- Status: Accepted (2026-12-07, Brandon: six questions through the
  question tool)
- Date: 2026-12-07
- Deciders: Brandon
- Amends: design/v0-parity-plan.md "Routing architecture" (the EVPN
  bullet: learning moves to the kernel's FDB, not BMP), ADR 0038's
  consequence that EVPN brings BMP

## Context

Work package 11 is the last feature work before v1.0.0 (ADR 0088
point 1). osvbng v0 terminates IPoE, PPPoE and the LAC on VLANs
inside a VXLAN tunnel (its "pseudowire headend"), learns a tunnel's
far end from EVPN type-3 routes, and is a layer 2 wholesale gateway
(l2gw). Here the contract has drafts only. research/wp11-vxlan-evpn-
l2gw.md holds the sources, the VXL, EVPN and L2GW ledgers and v0's
defects.

Three facts shaped the decisions. Every osvbng-vpp path a subscriber
protocol takes enters through ethernet-input, a UDP port or the
circuit's ip4 and ip6 unicast arcs, so a decapsulated frame handed to
ethernet-input reaches all of them; stock VPP 26.06 decapsulates
VXLAN into l2-input or a drop only. VPP's decap key holds the remote
VTEP, so changing a remote means deleting the tunnel and every
sub-interface and session on it. And zebra advertises a VNI only from
a kernel VXLAN device, on which it also installs the remote VTEPs it
learns as FDB flood entries.

## Decision

1. **A circuit inside VXLAN is a sub-interface of a VPP vxlan tunnel,
   on a patched vxlan plugin.** A osvbng-vpp patch adds ethernet-input
   as a decap next, changes a tunnel's remote VTEP in place (one call
   that keeps the tunnel's interface, rule 12), and makes the plugin
   follow rfc7348 where it does not: the R flag bits and reserved
   fields ignored on receipt (VXL-2), the UDP source port in 49152 to
   65535 (VXL-4), DF on the outer IPv4 header so nothing is
   fragmented (VXL-6). The patch is written to be offered upstream.
2. **The terminator is the contract's `Handover.vxlan_terminator`
   parent, an entity of its own** (ADR 0028 point 1): VNI, network
   instance, local address, a static remote or EVPN, the UDP port
   (4789 by default, rfc7348 5). Its local address is the group's
   local address (ADR 0069 point 2), so the VTEP is held by every
   member and advertised by the group's state, and its underlay is
   that address's network instance. A UP that holds terminators
   advertises a transport capability; one that does not refuses the
   entity. A circuit's MTU is derived from the underlay.
3. **EVPN is type-3 with ingress replication on the VLAN-based
   service** (rfc8365 5.1.3, 9). The UP keeps a kernel VXLAN mirror
   device per EVPN VNI, enslaved to an empty bridge, learning off, in
   the dataplane namespace, for zebra to advertise from; the agent
   reads the remote VTEPs zebra installs on it **over netlink**, as
   it reads the RIB (ADR 0038), and sets the remote on the VPP tunnel
   in place. No BMP.
4. **RD and RT are auto-derived, with an optional RD and import and
   export RTs per VNI** (rfc7432 7.9, 7.10; rfc8365 5.1.2.1); one RD
   on two VNIs of a UP is refused. **One remote per VNI**: a VNI that
   learns more than one forwards to none and says so in the
   terminator's state, and the withdrawal of the last leaves the
   tunnel down, not deleted.
5. **The L2GW is a frontend of the admission pipeline and a fresh
   osvbng-vpp plugin.** A dynamic line is a session whose entity is the
   contract's L2gwCircuit: identity (the circuit and its S and C
   tuple), AAA, placement, accounting, Disconnect, the journal and
   the group's projection are the core's. The plugin holds the
   circuit table, the VLAN rewrite, per-worker counters and the
   dampened first-frame punt. Static maps are configuration rendered
   as the same entity. The RADIUS attributes are Veesix vendor types
   5, 6 and 7: Veesix-L2GW-Handoff-Group, Veesix-L2GW-SVLAN,
   Veesix-L2GW-CVLAN.
6. **A QoS port tree on a terminator is refused at commit by name**;
   per-session QoS works on a circuit inside one wherever it needs no
   tree. Reopened by an operator who needs a scheduler tree over a
   VXLAN NNI.
7. **The order**: the terminator with a static remote (v0 suites 42 to
   45), then EVPN (47 to 50), then the L2GW on ports and inside VXLAN
   (38 to 40, 40-l2gw-vxlan, 46), each its own issue and suite with a
   two-UP switchover both ways.

## Consequences

- osvbng-vpp carries a ninth patch against VPP; the patch's rows are
  VXL-1 to VXL-6 and 11, proven on the rig.
- No node is added to a subscriber's packet path for VXLAN, and a
  learned or edited remote never touches the sessions inside.
- A VNI behind a dual-homed leaf pair needs the pair's anycast
  service VTEP, as v0 required; two remotes are refused rather than
  guessed.
- The L2GW reuses the core's AAA, accounting, journal and HA paths,
  so the core gains a frontend and an entity kind; a new plugin is
  written to the plugin guide's performance bar.
- An operator moving from v0 updates their RADIUS dictionary for the
  L2GW attributes (v0 used the documentation enterprise number 32473).

## Alternatives considered

- **v0's headend plugin**: a stable loopback in front of a tunnel that
  is re-created when the remote changes; two extra nodes per packet
  and about 500 lines of C.
- **A VXLAN plugin of our own**: full control, about 800 lines, and
  VPP's own plugin duplicated.
- **BMP from bgpd for the remote VTEPs**: a BMP listener and an EVPN
  route parser for a fact the kernel already holds; the mirror device
  is needed either way.
- **EVPN-VPWS (rfc8214)**: the standard point-to-point service, not
  originated by FRR.
- **Auto-derived RD and RT only, as v0**: the interop friction v0's
  own docs describe.
- **Ingress replication to several remotes**: a multipoint service no
  suite or operator asks for.
- **The L2GW as a component beside the pipeline, as v0**: AAA,
  accounting, persistence and HA written a second time.
- **VPP's l2 xconnect for the L2GW**: two sub-interfaces per line and
  a trigger node still needed.
- **A port tree rooted at a terminator**: new bng_qos work that v0
  never had and no operator has asked for.

## Amendment (2026-12-07, vbng #632): what the build settled

Brandon decided (the question tool, four questions) after the reviewer
read the first diff. design/vxlan.md holds the detail.

1. **The patch changes the whole key in place.** Point 1's in-place
   remote became `vxlan_tunnel_update`: remote, local address, VNI,
   UDP port and encap VRF in one call. A key changed while a UP was
   disconnected arrives in the reconnect's full sync with the
   circuits still inside, and a delete and an add could never move
   them; one in-place update does. Only a change of address family
   stays a delete and an add, refused by the UP while circuits ride
   the terminator and classified entity-disruptive by the CP. The
   patch refuses the update on an L3 or a NIC-offloaded tunnel (osvbng
   uses neither) and leaves VPP's upstream test test_vxlan.py
   encap_big_packet, which expects fragmentation, recorded and as it
   is.
2. **Membership.** Every member of a terminator's group lists it as a
   logical port, or the commit is refused: each member holds the
   tunnel on the same VTEP and only a listed port is backup-gated.
   track-logical-port is refused on a group with a terminator: the
   tunnel is up on every member at once. A member whose UP does not
   advertise TRANSPORT_VXLAN gets neither the terminator nor its
   circuits, its Srg lists only what it holds, and it reads not ready
   for the terminator.
3. **The underlay MTU is documented and counted, not checked.** With
   DF set nothing is fragmented (point 1), so a frame larger than the
   underlay carries is dropped; VPP counts it node wide in
   ip4-rewrite's and ip6-rewrite's mtu_exceeded errors, which the
   errors show reads. The operator sizes the underlay for the
   terminator's mtu plus the encapsulation (rfc7348 4.3). A commit
   check against the members' uplinks was rejected: routing chooses
   the uplink.
4. **An untagged circuit inside a terminator is the tunnel itself**,
   so disabling it takes the tunnel and every circuit inside down, as
   an untagged circuit on a port does.

Found on the way and fixed in osvbng-vpp beside the patch: the DHCPv4
and DHCPv6 punts rewind to the frame's L2 header offset rather than by
a computed length, which IPv4 options broke.

## Amendment (2026-12-07, vbng #633): EVPN's shape

Brandon decided (the question tool, three questions before the build,
a fourth after tests/52's third run and a fifth after a bgpd kill on
its standing lab).
design/vxlan.md "EVPN type-3" holds the detail.

1. **The per-VNI RD and targets are on the terminator.** A
   terminator's remote is a choice: `remote-address`, or an `evpn`
   container with an optional `route-distinguisher` and optional
   import and export targets. The routing model gains only the
   `L2VPN_EVPN` family, which turns on `advertise-all-vni` in the
   default instance and is activated per peer. Rejected: a `vni` list
   under the routing family, two places describing one VNI.
2. **No remote is a state of the patched tunnel.** Patch 0009 is
   widened: the add and `vxlan_tunnel_update` take a zero remote on a
   unicast Ethernet tunnel, which holds no decap key, stacks its
   encapsulation on a drop and tracks no FIB entry. A terminator with
   no remote learned yet, its last one withdrawn, or two learned is
   such a tunnel, and every change between them is one call (rule 12).
   Rejected: v0's placeholder remote (169.254.0.1) held admin down, a
   decap key for an address nobody owns and two calls per change.
3. **EVPN's underlay is the default instance.** An `evpn` terminator
   whose local address is in another instance is refused at commit by
   name: FRR has one EVPN underlay instance (`advertise-all-vni`), and
   the suite proves the default. Reopened by an operator who needs a
   VRF underlay for EVPN. A static terminator keeps any instance.

4. **No remote is no link event** (asked after tests/52's third run).
   A terminator learned by EVPN reads its admin state as its logical
   port's link, whatever its remote: no remote, or two, is the
   fabric's state and the same on every member, so as a link event it
   moved the group to whichever member learned the leaf first, at
   start and after every withdrawal (promote-on-port-down). The
   terminator's per-member state reports it instead. Rejected: no
   remote as link down with a hold time before the promotion. One
   member alone losing EVPN while its core stays up is then no
   promotion trigger.
5. **The last remote is held for graceful restart** (asked after a
   bgpd kill on tests/52's standing lab). zebra drops every flood
   entry bgpd installed the moment bgpd dies, where graceful restart
   keeps the routes (ADR 0038 point 11), and the tunnel lost its
   remote for the 10 to 20 s of the restart. With graceful restart on
   for the default instance, a VNI's last remote is held for FRR's
   restart time (120 s, FRR's default, which the render leaves) unless
   another remote arrives first; with it off nothing is held, since a
   bgpd restart is a routing outage then. A fabric withdrawal shows up
   to 120 s later with graceful restart on, its traffic lost either
   way. Rejected: holding only while bgpd is down (daemon tracking and
   a reconvergence signal), and recording the outage as a limit.

And chosen from the sources, not put as a question: the kernel mirror
and its watch are the routing driver's (zebra needs the device, VPP
never sees it), and the remote reaches the dataplane through one
driver call, so a non-FRR stack or a non-VPP dataplane replaces its own
side alone (rule 9); a UP advertises `vxlan_evpn` when its stack
learns remotes, and the CP places an `evpn` terminator only there.

## Amendment (2026-12-07, vbng #634): the L2GW's open choices

Brandon decided (the question tool: three questions before the
build, a fourth after the first lab run). design/l2gw.md holds the detail.

1. **An L2GW circuit's outer tag may be an S-VLAN range**, as v0's
   maps and dynamic ranges are; any other circuit that sets one is
   refused by name. A line stays one S and C pair. Rejected: one
   circuit per S-VLAN.
2. **A port switchover announces each triggered line by RARP**
   (rfc903) out the handoff from the line's client MAC, with its
   egress tags, paced as bng_srg's announce; the first downstream
   frame then moves the retail side's MAC on the access network. A
   static map resumes when the networks re-learn, a stated limit.
   Rejected: no announce; per-line MACs of both sides carried through
   the CP.
3. **A DHCP-triggered line does not replay its trigger.** The client
   retransmits (rfc2131 4.1, rfc8415 18.2.1) into the installed line,
   as a packet-triggered line's protocol does. Rejected: v0's replay,
   which needed a new egress flag in bng_punt's shared memory.
4. **A handoff group may keep each line's access C-VLAN**
   (`keep-cvlan`; asked after tests/53 showed bngblaster's retail side
   answering on the access C, the L2BSA model): a new S-VLAN per line
   from the group's range, the C kept, AAA's C still first. Rejected:
   the egress C from AAA or a range only, which cannot keep the C-VLANs
   of lines that carry many.
