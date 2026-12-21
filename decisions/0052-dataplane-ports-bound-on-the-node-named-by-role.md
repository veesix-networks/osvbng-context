# ADR 0052 - Dataplane ports are bound to hardware on the node and named by role; DPDK over vfio from the SR-IOV device plugin

- Status: Accepted (2026-11-05, Brandon, grilled in two rounds of
  twelve questions on research/dataplane-port.md; every
  recommendation taken); point 1 amended by ADR 0127: a port's devices
  may be set in its user plane's configuration, which then binds it
- Date: 2026-11-05
- Deciders: Brandon

## Context

Every UP forwards on af_packet over kernel interfaces, the lab's veths
or a node device moved into the pod by Multus host-device (ADR 0050
point 11). A production deployment forwards on DPDK over a physical port or
an SR-IOV VF, and nothing in the tree can: no `dpdk { }` block, no
dpdk plugin in the image, a hugepage budget computed for a pool with no
mbuf header, a port MTU and link read from a kernel interface a DPDK
port does not have. The contract's draft `DataplanePort` carries a
`pci_address`, which rule 5 forbids on the wire, and up-node-lifecycle
and ADR 0015 say the CP pushes the device list. ULS-10 deferred DPDK
devices to this work.

research/dataplane-port.md (DPP-1 to DPP-28) read the pinned VPP's
dpdk plugin, DPDK 26.03's headers and guides, the SR-IOV device plugin,
SR-IOV CNI, Multus device-info, the Linux vfio and Intel driver docs,
v0's DPDK handling and osvbng PR #44's thread. What binds the design:

- A DPDK port is attached only at dataplane start; the plugin has no
  API and no hotplug. `dev <pci> { name <role> }` names the VPP
  interface by role.
- VPP gives a DPDK port one receive queue whatever the worker count,
  polls its link every 3 s, accepts a buffer pool on normal pages
  silently, and with the plugin loaded each buffer takes 2496 bytes
  (2368 without), plus the EAL's 16 MiB of pages per socket.
- VPP's bind pass writes sysfs without checking a write; it is skipped
  for a device already on vfio-pci under `uio-driver vfio-pci`.
- The SR-IOV device plugin never binds drivers, advertises PFs and VFs
  to an unprivileged pod with IPC_LOCK, and tells the pod the address
  in `PCIDEVICE_<RESOURCE>`.
- On net_iavf, net_i40e_vf and net_ixgbe_vf VPP refuses every
  sub-interface but a single exact-match tag, so a QinQ, dot1ad or
  inner-any circuit fails on an Intel VF (PR #44's iavf finding, never
  fixed in v0).

## Decision

**A port's binding to hardware is the node's, in the UP chart's values
per role; the CP knows the role and its MTU and nothing else. A DPDK
device reaches the unprivileged UP pod as one SR-IOV device plugin
resource per role, pre-bound to vfio-pci by the node, and the driver
renders it named by its role.**

1. **Binding on the node** (DPP-1, DPP-2). The UP chart's `ports`
   name per role either a kernel `device` (af_packet) or a device
   plugin `resource` (DPDK). No PCI address, kernel or VPP interface
   name reaches the CP. up-node-lifecycle's "the CP pushes dataplane
   NIC assignment" and ADR 0015's "the DPDK device list ... arrive
   over the SCi" are amended by this point: the CP pushes the roles a
   UP serves and their settings; the node binds roles to hardware, in
   the infra layer, the same values per hardware profile, so a spare
   stays a spare.
2. **Delivery** (DPP-7, DPP-10). One resource per role (for example
   `veesix.net/access0`), the node's device plugin selector naming the
   PF by `pciAddresses` or VFs by `pfNames` with a range. The pod
   requests one of each; the driver reads the address from
   `PCIDEVICE_<RESOURCE>` and refuses the role when it holds no
   address or more than one. No CNI is needed for a DPDK port.
3. **Node preparation** (DPP-8, DPP-9, DPP-11, DPP-21). A node unit in
   deploy/helm/prerequisites, re-run at boot, sets `sriov_numvfs`,
   sets each VF trust on and spoofchk off with no port VLAN, and binds
   the chosen functions to vfio-pci by `driver_override`. The IOMMU is
   a documented prerequisite; no-IOMMU mode is not enabled by
   anything of ours. The UP never binds a driver, and nothing selects
   a device by class, so the management NIC is never claimed.
4. **The entity** (DPP-3, DPP-16, DPP-17). `DataplanePort { id, name,
   mtu }`, placed on each UP from `user-planes/user-plane/ports/port`
   with a new `mtu` leaf, unset meaning 1500 on both kinds. Fields 2
   (`pci_address`), 4 and 5 (the queue counts) and 6 are reserved; the
   draft was never rendered by the CP, and the deletion is deliberate
   as ADR 0039's oneof was. A verifier refuses a resilience group whose
   members' ports differ in MTU. An MTU change is live
   (`rte_eth_dev_set_mtu`); a port that cannot take it refuses the
   entity, and an af_packet port refuses an MTU above its kernel
   interface's.
5. **Named or down** (DPP-26). The driver attaches every bound port
   at launch and holds it admin down until its `DataplanePort`
   applies. A `DataplanePort` for a role the node has no binding for
   is refused by name; that refusal is how the CP learns a member
   cannot serve a role. af_packet and DPDK follow the same rule; a role
   is one kind.
6. **Kinds.** PFs and VFs on vfio-pci (the Intel ixgbe, i40e and ice
   families and their VFs, virtio-net in a VM) and af_packet. mlx5
   (bifurcated, rdma-core, the netdev in the pod) waits for a
   qualification row.
7. **Rendering** (DPP-5, DPP-6, DPP-15, DPP-19, DPP-23, DPP-24,
   DPP-25). With a DPDK port bound the driver enables
   `dpdk_plugin.so` and renders `dpdk { uio-driver vfio-pci
   file-prefix <unique per UP> link-state-poll-interval 0.1 dev <pci>
   { name <role> num-rx-queues <workers, at least 1> } }`. No RSS,
   hash, RETA or descriptor leaf: those are qualification facts of the
   M2 NIC matrix (DPP-28). Nothing turns VLAN strip on. A name
   collision or a port that failed setup is refused by name. The UP
   image ships vpp-plugin-dpdk.
8. **Hugepages** (DPP-12, DPP-13, DPP-14). Mandatory with a DPDK
   port: the driver refuses the launch without `hugepage-size` and
   `hugepages`, and the budget check takes the stride of the plugin
   set it renders (2496 with dpdk) plus 16 MiB per socket. The chart's
   schema requires hugepages when a port has a resource. This amends
   ADR 0050 point 9's "optional while ports are af_packet".
9. **Link** (DPP-18). A DPDK port's link is VPP's hardware link,
   followed from VPP's interface events into the same table the kernel
   carrier feeds for af_packet (ADR 0038 point 9), so PortStatus,
   Track Logical Port and the CP's promotion act on it unchanged.
10. **Intel VFs** (DPP-20, DPP-22). A VF carries core roles and
    single exact-match circuits. A circuit VPP refuses on a VF is that
    circuit's EntityStatus, naming the port, from VPP's own error: no
    driver table in the agent. A osvbng-vpp patch to the dpdk plugin
    (a shape the filter cannot express turns the port's VLAN filter off
    and the port into accept-all on a trusted VF) is its own issue,
    gated on the hardware suite. A VF carries at most 15 groups'
    virtual MACs (16 filters, one reserved); a refused MAC add is a
    refused group.
11. **Lab.** A containerlab suite over DPDK's net_af_packet virtual
    device runs the dpdk plugin on every run without hardware; a
    hardware suite on the build host's NICs proves vfio, the device
    plugin and the VF filters.

## Consequences

- Four implementation issues, in order: vbng #341 (the entity, the
  mtu leaf, ports down until named, the contract fields reserved),
  vbng #342 (the driver's DPDK path and the vdev suite), vbng #343
  (the chart's DPDK ports, the node unit, the device plugin manifest,
  the install documentation), vbng #344 (the hardware suite and the
  Intel VF QinQ patch). #344 is blocked on hardware: no SFP or cable is
  in any port of the build host, and the X710 exposes no SR-IOV today.
- Every lab topology must name its ports in the CP's configuration
  before a port forwards; the suites already list them for circuit
  validation.
- `make proto-breaking` (advisory) flags the reserved fields once.
- Adding, removing or rebinding a DPDK device is a chart change and a
  pod deletion, the dataplane restart of ADR 0049's procedure.
- Until #344 lands, access ports carrying QinQ or inner-any circuits
  run on PFs, not VFs.
- up-node-lifecycle.md, ADR 0015 and ADR 0050 carry a status line or
  note naming the points this ADR replaces.

## Alternatives considered

- **The CP assigns a PCI address per role:** a node handle on the
  wire (rule 5), hardware on the CP (TR-459 4.2.3.1), and a privileged
  agent to bind drivers.
- **The address from `network-status` device-info:** a CNI per port
  and a downward API volume for the address the environment already
  holds.
- **A hostPath of /dev/vfio:** refused by the device cgroup as
  vhost-net was (ADR 0051), or privileged.
- **The SR-IOV CNI or the SR-IOV network operator for VF settings:**
  a CNI per port for two flags, or an operator with its own CRDs.
- **No entity, MTU in node values:** two members of a group can
  disagree on MTU.
- **Every bound port up from launch:** forwarding the CP never asked
  for, and no way for the CP to learn a member lacks a role.
- **Queue, RSS and RETA leaves now:** flexibility nobody asked for;
  VPP has no symmetric hash or RETA size to render.
- **VPP's normal-page fallback:** a silent change of what the
  operator sized, one vfio map per 4 KiB page.
- **VPP's 3 s link poll, or an LSC patch:** a port failure acted on
  seconds late, or a patch to carry for a 100 ms poll's worth.
- **The VF patch now, or the PF's port VLAN:** a patch with no
  hardware to prove it, or the circuit's outer tag in node config and
  one S-VLAN per VF.
- **mlx5 now:** a second device path to design and test.

## Amendment (2026-11-06, vbng #341): the driver sizes an af_packet port's kernel interface

Point 4 said an af_packet port refuses an MTU above its kernel
interface's, the kernel interface being the node's to size
(research/dataplane-port.md Q12). tests/01's live MTU case disproved
the premise. Setting core0 to 1400 synced the mirror tap to 1400
(lcp_interface_sync.c), linux-nl reflected the tap's link message into
`vnet_hw_interface_set_mtu` on the port (lcp_router.c
`lcp_router_link_mtu`), and af_packet's `set_max_frame_size` wrote the
kernel interface to 1444, the MTU plus twice its 22 byte overhead
(af_packet.c). The return to 1500 was then refused as above the
kernel's 1444. On any port carrying a mirror pair the kernel MTU is
VPP's, not the node's, and the rule refuses a legal change. Decided
(Brandon, 2026-11-06, through the question tool, the recommendation
taken):

1. On every change of a port's MTU, before VPP is set, the driver sets
   the kernel interface under an af_packet port to the port's MTU over
   netlink in the agent's own namespace, where af_packet opened it. The
   port is refused only when the kernel refuses the MTU (beyond the
   device's range), with the kernel's error. An unchanged re-assert
   touches neither (rule 12).
2. The same on paired and unpaired ports. On a paired port linux-cp's
   own resize follows and only ever raises the kernel MTU above the
   port's, which drops nothing.
3. Q12's "not the driver's to change" is replaced by this point. A
   DPDK port has no kernel interface and is unaffected.

Alternatives: refusing only above the kernel's `max_mtu` and never
setting it, which leaves an unpaired port's kernel dropping frames
between the node's MTU and the port's silently; recording the MTU the
agent first saw per pod life, more machinery, and the kernel still
drops what VPP sends once linux-cp lowered it.

## Amendment (2026-11-06, vbng #341): an uplink's MTU sits within its port's, and an uplink waits for its port

Two more findings of the same issue. The review found that an
untagged UPLINK, which is the port's own interface, kept its own
`mtu` leaf beside the port's: one interface with two values, which a
UP restarting cannot tell apart (adoption reads one number), whose
kernel the driver sizes to the port's, and a tagged uplink set above
its port forwarding what the port drops. tests/02's VPP kill with the
CP down found that the restore applies `core_interface` before
`dataplane_port` (key order), so the uplink's mirror pair was made on
a port still down; linux-nl replayed the tap's down event onto the
port after it came up and af_packet took the kernel link down, so the
core lost carrier on every such restore. Decided (Brandon,
2026-11-06, through the question tool, the recommendation taken):

1. network-instances refuses an UPLINK whose `mtu` is above its
   port's on that UP, and an untagged UPLINK whose `mtu` is set and
   differs from its port's. Unset, an uplink takes its port's. The
   driver sets the port's MTU on the port's own interface always.
2. The driver refuses a new uplink on a port that is not named yet;
   the agent's retry applies it once the DataplanePort has (the
   pattern of a circuit waiting for its lender). A circuit is not
   refused: it makes no pair, and the port's admin state holds it.
3. A DataplanePort whose id differs from its name is refused, since
   its deletion carries the id.

## Amendment (2026-11-07, vbng #342): the driver's DPDK path as built

Building points 2 and 7 to 11 found what the research had not read
and settled what it had left open. Decided (Brandon, 2026-11-07,
through the question tool, both recommendations taken):

1. **The vdev is named by role after the launch.** A net_af_packet
   vdev takes no `dev { name }`; VPP names it `af_packet<port id>`.
   The driver renders `vdev net_af_packet<n>,iface=<if>,qpairs=<workers>`
   (setting `dpdk-vdevs`, kernel interface to role, the lab's alone)
   and after the launch renames the one hardware interface named
   `af_packet<n>` whose MAC is its kernel interface's (the PMD copies
   it) with `sw_interface_set_interface_name`. From then on it is found
   by role as a PCI port is, so adoption is one path. Two candidates
   are refused, never guessed. Rejected: the port id order (DPDK's
   probe order as a contract) and keeping VPP's name.
2. **A refused virtual MAC refuses the group, and the vdev suite
   proves it.** bng_srg (1.4, osvbng-vpp) adds the MAC everywhere an
   activation or an active group's change needs it before anything
   changes and fails with UNSUPPORTED on the first refusal, the group
   as it was; the driver reports the group's refusal naming its ports
   (DPP-20). The PMD keeps one address, so a group on a vdev port is
   refused: suite 22 runs its subscriber with no group and asserts the
   refusal. Rejected: treating a PMD with no filter operation as
   accept-all (a real NIC lacking it would drop silently).

Found while building, recorded here:

3. Upstream VPP builds DPDK with `net/af_packet` disabled
   (build/external/packages/dpdk.mk), so point 11's vdev did not
   exist. osvbng-vpp's patch 0002 enables the PMD; it probes only when a
   vdev names it, so a deployment naming none is unchanged.
4. With no PCI device named, VPP's bind pass and the EAL claim every
   Intel Ethernet device on the host (init.c
   `dpdk_bind_devices_to_uio`: no allowlist means all). The driver
   renders `no-pci` whenever no PCI port is bound, and `uio-driver
   vfio-pci` only when one is.
5. Point 8's refusal has a VPP half: with a DPDK port the driver
   renders `buffers { page-size <hugepage-size> }`, so VPP fails its
   start when the pool cannot have its pages or lock them instead of
   falling back to normal pages (vlib/buffer.c, pmalloc.c). The EAL's
   preallocation is 16 MiB rounded up to whole pages per node with
   CPUs (`/sys/devices/system/node/online`): a 1 GiB page size takes a
   whole page per node. DPDK's heap tries the smallest page size first
   (malloc_heap.c), so it stays on the size the pool uses.
6. A DPDK port's MTU (point 4) is the device's: the driver sets VPP's
   hardware MTU (`hw_interface_set_mtu`, the plugin's
   `rte_eth_dev_set_mtu`) before the interfaces when it grows and after
   them when it shrinks, as it sizes an af_packet port's kernel
   interface, and a device that refuses it refuses the port.
7. Point 10's circuit refusal: VPP answers `create_subif` with a bare
   UNSPECIFIED and logs "unsupported VLAN setup", so the circuit's
   status names the port and VPP's code; the reason is in VPP's log.
8. A DPDK port VPP did not attach (a failed setup, a collision) is
   refused by name at its entity with the device it was given, and the
   other ports carry on; a role whose resource gave no single address
   is refused with the variable and the count (DPP-6, DPP-10).

## Amendment (2026-11-07, vbng #343): the chart, the node unit and the device plugin as built

Building points 1 to 3 and 8 settled what the decision left to the
build. Decided (Brandon, 2026-11-07, through the question tool, every
recommendation taken):

1. **The node unit guards the management NIC.** Besides naming every
   function it touches (`vfs <pf-interface> <count>`, `pf
   <pci-address>` in /etc/osvbng/dpdk-ports.conf), dpdk-ports.sh refuses
   a whole function whose kernel interface has a global address or a
   route, so a typo cannot unbind the NIC the node is reached on
   (DPP-9). Rejected: names alone.
2. **The SR-IOV device plugin runs as upstream ships it**, v3.11.0's
   DaemonSet privileged, in kube-system, as node infrastructure; the UP
   stays unprivileged (ADR 0050 point 10). Rejected: an unprivileged
   plugin upstream does not support.
3. **NUMA is the kubelet's, documented** (DPP-27): on a multi-NUMA
   node `topology-manager-policy=single-numa-node`, scope `pod`,
   `memory-manager-policy=Static` with `reserved-memory`, the device
   plugin's NUMA hint left on. A pod that does not fit one node is
   refused, never spread. Nothing in the chart. Rejected: best-effort,
   which admits a pod across nodes silently.

Found while building, recorded here:

4. The device plugin refuses a hyphen in a resource name, so a role
   such as `access-0` takes a resource such as `veesix.net/access_0`;
   the chart's schema refuses a hyphen after the slash.
5. A resource given to two roles, or a role listed twice, is one key
   twice in the pod's resources or networks: the chart refuses both by
   name. A role with both `device` and `resource`, or neither, is
   refused by the schema.
6. The node unit binds by `driver_override` then the driver's `bind`
   (sysfs-bus-pci.md), with `sriov_drivers_autoprobe` off before VFs
   are created so no kernel VF driver takes them first; a count change
   goes through zero, which the kernel refuses while a UP holds a VF.
   It refuses a function whose IOMMU group holds a device the config
   does not name (bridges aside), and refuses to run with no IOMMU
   groups or with vfio's no-IOMMU mode on (DPP-11).
7. The device plugin reads devices only at its start: after the node
   unit changes them the plugin is restarted. The unit runs before the
   kubelet at boot, so a reboot needs nothing.
8. A UP with only DPDK ports carries no networks annotation and no
   NetworkAttachmentDefinition: a DPDK port needs no CNI (point 2).

## Amendment (2026-11-10, vbng #344): the Intel VF patch programs the outer VLAN, qualified per driver

Point 10 named the patch's mechanism before hardware could test it: a
shape the VF filter cannot express turns the filter off and the
trusted VF into accept-all. On the X520 host's X520 (82599, Linux
ixgbe PF on 6.8, design/test-hosts.md) that cannot work. The PF
refuses a VF's promiscuous request on the 82599 and never grants a VF
VLAN promiscuous on any MAC type (kernel-ixgbe-sriov-excerpt.md,
`ixgbe_update_vf_xcast_mode`), and a trusted VF in promiscuous mode
still received no frame for an unknown unicast address. Probed with
raw frames over the DAC loop to a VF on the kernel's ixgbevf: the
filter matches a frame's outer 802.1Q tag alone (100.200 and 100.201
pass once VID 100 is registered, 101.200 drops, nothing tagged passes
with nothing registered), an 802.1ad outer tag passes as untagged with
nothing registered, and with spoofchk off the VF transmits every shape
from a foreign source MAC. Decided (Brandon, 2026-11-10, through the
question tool, every recommendation taken):

1. **The patch programs the outer VID** (osvbng-vpp patch 0003). On a
   driver flagged `vlan_filter_outer_tag`, any tagged sub-interface
   (one tag, two tags exact, inner-any) programs its outer 802.1Q VID
   into the VF filter, and a dot1ad one programs none; a sub-interface
   matching any outer VID, or a default one, is still refused. VIDs
   are counted per device, so sub-interfaces sharing an outer VID
   release it with the last. Rejected: accept-all, which the 82599's
   PF refuses.
2. **Qualified per driver.** net_ixgbe_vf carries the flag, proven by
   the hardware suite (tests/23-hw-x520). net_iavf and net_i40e_vf
   keep VPP's one exact tag until an X710 with SR-IOV proves them:
   the ice and i40e PFs treat 802.1ad differently
   (kernel-intel-ice.md), so the probe does not carry over. The
   refusal stays VPP's, reported at the circuit as point 10 has it.
3. **The core role in the suite is af_packet.** The far PF is
   bngblaster's (it receives for many subscriber MACs, which a VF
   filter drops), so the UPs' hardware is the near PF: the whole PF
   in one phase, its VFs for two UPs in the switchover phase. A VF as
   a core role stays unproven on hardware.
4. **The MAC filter limits are the NIC's, measured.** On ixgbe a VF's
   extra MACs come from one pool shared by every VF of the PF, 128 RAR
   entries less 16 and one per VF by the PF's sizing, 48 with 63 VFs
   as measured on the X520 (the sizing gives 49; the one between is
   not accounted for), not iavf's 16 per
   VF. A spare VF on the kernel's ixgbevf fills the pool and the
   switchover to the other member is then refused naming its port,
   the group staying active where it was (DPP-20); freeing the pool
   lets the CP's switchover through. This replaces the decision's
   first form (fifty groups on one port, and the loss while groups
   leave), which the hardware run disproved: bng_srg refuses a circuit
   in two groups and a group takes its circuits through its port, so
   a port carries one group's virtual MAC (Brandon, 2026-11-10,
   through the question tool, the recommendation taken). DPDK's
   ixgbevf still removes one MAC by clearing the VF's filters and
   adding the rest back (the PF's mailbox has no delete of one); with
   one group per port nothing else on the VF is hurt by it.

Found while building, recorded here:

5. VPP calls a device's sub-interface hook only at the create, never
   at the delete (vnet/interface.c), so every program_vlans driver
   kept a VID after its sub-interface went, in a table the PF shares
   among its VFs (64 VLANs on the 82599, kernel-intel-ixgbevf.md).
   Patch 0003 calls the hook with is_add 0 from
   `vnet_delete_sw_interface` and from the create's set-flags
   failure.
6. **The node unit raises a VF-carrying PF to its maximum MTU.** On
   the 82599 the PF refuses a VF frame over 1518 bytes while its own
   MTU is 1500 (kernel-ixgbe-sriov-excerpt.md, `ixgbe_set_vf_lpe`,
   the legacy rule), and VPP sizes a 1500 byte port for two tags
   (1522), so every VF port was refused its MTU and held down. The
   port shares one MTU, the largest set (dpdk nic-ixgbe.md "MTU
   setting"), so at its maximum the PF leaves each VF's MTU to the UP,
   where the CP sets it (point 4). dpdk-ports.sh sets it on every
   `vfs` PF.
7. **The node unit makes a VF-carrying PF all-multicast.** A trusted
   VF's all-multicast, which VPP asks for at every start, takes effect
   on the 82599 only while the PF is all-multicast too (measured with
   kernel ixgbevf and with VPP: ff02::2 reached a trusted all-multicast
   VF only then, and never an untrusted one); without it a VF passes
   only the groups the PF's own netdev joined, so the subscribers' RS
   and DHCPv6 Solicit never arrived. dpdk-ports.sh sets it on every
   `vfs` PF.
8. dpdk-ports.sh refused a whole function whose netdev had a route,
   and every interface that is up holds the kernel's `fe80::/64`: a PF
   could never be bound once brought up. The check now ignores that
   route alone.
9. VPP asks for the solicited-node multicast MACs through the unicast
   filter (`rte_eth_dev_mac_addr_add`), which the ixgbe PF refuses as
   an invalid MAC; harmless while the port is all-multicast (point 7),
   and left as VPP has it.
10. **A port is restarted when its PMD asks** (osvbng-vpp patch 0004,
    Brandon 2026-11-10: our patch queue is where this belongs). A
    Linux ixgbe PF resets on a carrier loss with transmit pending and
    on its own MTU change; each VF then loses its mailbox
    clear-to-send and DPDK's ixgbevf reports the link down until the
    application restarts the port, signalled by
    RTE_ETH_EVENT_INTR_RESET, which VPP never handled: one flap of the
    far end left both VF ports down for good (seen on the X520,
    intermittently, as the reset depends on transmit in flight). The
    patch restarts every admin up port whose PMD raised the event, on
    VPP's main thread with the workers held, and logs it. After the
    start it asks for all-multicast again, off then on: the PF's reset
    cleared the VF's multicast mode while ethdev still recorded it on
    (the stop's request had failed against the reset device), so the
    start's request never reached the PF and the VF passed no RS or
    DHCPv6 again (seen on the X520 as DHCPv6 punts stopping at the PF
    reset). A restart that fails is tried again every second until it
    succeeds: after a carrier loss the PF resets with no link, the
    VF's reset handshake times out, and the failed start leaves the
    VF's mailbox interrupt off, so no second event would come (seen on
    the X520 as both VFs down until the next PF reset; tests/23 forces
    the case by resetting the PF with the far port down). iavf raises
    the same event after its PF resets.

## Amendment (2026-11-30, vbng #519): mlx5 is a kind, a PCI port that stays on its kernel driver

Point 6 left mlx5 until a qualification row needed it. vbng #509 is
that row. research/mlx5-dataplane-port.md has the measurements and
the options; Brandon chose on 2026-11-30.

1. **The kind.** A Mellanox ConnectX PF is a DPDK port through the
   dpdk plugin and DPDK's mlx5_pci (MLX-1). The driver renders it as
   any PCI port, `dev <pci> { name <role> }`, found by its role in
   every VPP life. VPP's rdma plugin is not used.
2. **The node binds nothing.** The device stays on mlx5_core; the
   node unit's configuration does not list it. The node has mlx5_ib
   and ib_uverbs loaded (MLX-2), which the node prerequisites say.
3. **The pod shape is a port with a `resource` and a `device`**
   (MLX-3, MLX-4, MLX-5). The resource is the SR-IOV device plugin's,
   with `isRdma: true`: it gives the PCI address in
   `PCIDEVICE_<RESOURCE>` and mounts the port's verbs device. The
   device is the port's kernel netdev, moved into the pod by a Multus
   host-device attachment, as an af_packet port's is: the PMD does
   not probe a port whose netdev is outside VPP's namespace. Such a
   role is a DPDK port and never an af_packet one; it is the one case
   where a port carries both keys.
4. **NET_RAW** (MLX-6). A pod with such a port holds NET_RAW beside
   the four capabilities of ADR 0050 point 10: without it the PMD's
   probe fails at its first transmit object. The chart adds it only
   when a port carries both keys.
5. **A port VPP could not take is refused by name**, as point 5
   already says for every kind: an mlx5 port whose netdev is missing
   fails its probe, VPP starts without it and its `DataplanePort` is
   refused (MLX-3).
6. **A node whose IOMMU is narrower than VPP's addresses is fixed on
   the node** (MLX-12). A guest with a 39 bit virtual IOMMU stops
   VPP's start with any PCI port listed. The driver renders no IOVA
   mode and reads no IOMMU width; the node prerequisites name the
   limit and its two fixes (a 48 bit virtual IOMMU, or the guest's
   IOMMU driver off when no port there is on vfio-pci).
7. **Qualification** (MLX-14, ADR 0068). The ConnectX-5 PF's row
   reads Qualified when a hardware suite on hw-mlx5 proves every
   circuit shape, the virtual MAC filter, a link event and a
   switchover between the mlx5 member and an af_packet member on one
   access segment. The card's VFs are not measured: SR-IOV is off in
   its firmware.

Alternatives not taken: the rdma plugin (a second driver path);
a CNI of its own for the netdev (a component the node does not
have); the pod on the host's network namespace (ADR 0050); the
driver rendering `iova-mode pa` from the IOMMU width it reads (a
policy chosen from a hardware fact).

## Amendment (2026-11-30, vbng #522): a VF that missed its PF's reset notice restarts at its next refused request

Point 10 of the amendment of 2026-11-10 rests on one message. tests/23
failed once on hw-x520 with up2's VF never restarted after a PF reset
(hw.yml run 46445981290), and the cause is in how the notice travels,
read in Linux 6.8's ixgbe and DPDK 26.03's ixgbevf and reproduced on
the X520.

1. **What was wrong.** A Linux ixgbe PF that resets marks every VF
   not clear to send, refuses each VF request but a VF reset from
   then on (`ixgbe_rcv_msg_from_vf`), and says so with one mailbox
   control message per VF that it never sends again (`ixgbe_ping_vf`;
   a later link change pings once more). DPDK's ixgbevf raises
   RTE_ETH_EVENT_INTR_RESET from that message alone
   (`ixgbevf_mbx_process`). The message is lost when it meets a
   request of the VF's own in the mailbox: the PF's write fails on
   the VF's lock and is not retried, or the PF's refusal of the
   request overwrites it. A BNG makes such a request at exactly that
   moment, because the link event that comes with the reset moves the
   resilience group and the group adds or removes its virtual MAC on
   the VF; each later ping, sent on a link change, meets the request
   that same link change causes. The VF then reads its link up, holds
   no filter, and has every request refused: in the failing run the
   group could not go active on up2 (`a port refuses the group's
   virtual mac`), which reads as a full filter pool and is not one.
2. **The fix is in the PMD** (osvbng-vpp patch 0008, a DPDK patch in
   VPP's external build, the first the queue carries). The refusal of
   a PF that reset is the only message it sends without
   clear-to-send, so a reply without it marks the VF, and the VF's
   next link update, which the dpdk plugin polls every 0.1 s, raises
   the same event the control message would have. Patch 0004 then
   restarts the port as before. A VF start clears the mark. Nothing
   changes in the plugin, the driver or the contract.
3. **What is not covered, and why it is left.** A VF that lost the
   notice and makes no request stays unaware until its PF pings it
   again, which the PF does at its next link change with nothing of
   the VF's to collide with. No periodic probe was added for it: a
   probe is a mailbox request per poll on VPP's main thread, and one
   that meets a PF in reset blocks it for the mailbox timeout.
4. **Proof.** tests/23 "A PF Notice Lost To A Busy VF Is Made Up At
   The VF's Next Request" keeps up2's VF asking for promiscuous mode
   while the PF pings it alone, twenty times, and requires a restart
   after every ping. Measured on the X520 by hand before the case was
   written: unpatched, the third ping was lost and the port never
   restarted; patched, 100 pings gave 100 restarts, the PMD's new log
   line on those the control message did not deliver. A notice that
   does arrive beside a refused request restarts the port twice in a
   row, about 175 ms each; that is left as it is.

5. **The restart says the link is down** (patch 0004, amended). Found
   while repeating tests/23's reset cases: the restart's stop makes
   the dpdk plugin forget the device's link, its poll reports a
   change only, and a carrier lost within a second of the restart,
   before the link was read up again, was never reported. Both
   members showed access0 up with the PF's LINKS register down and
   DPDK's own carrier down, for twenty seconds and more, until the
   next link event. The restart now sets the interface's link down
   between its stop and its start; the poll reports what the link
   then is. A restart is therefore always a link down and up to the
   agent, which a PF reset already was. tests/23 "A Carrier Lost Just
   After A PF Reset's Restart Is Reported Down".

Decided by Brandon on 2026-11-30 through the question tool: the DPDK
patch stays in the queue (point 2), and point 3's idle VF and point
4's double restart are left as they are.

Alternatives not taken: telling the refusal from a full pool in the
dpdk plugin (the PMD strips clear-to-send before the plugin sees the
reply, and both read as -34); restarting the port on any refused MAC
(a full pool would then cost a forwarding gap per retry); raising the
event from the PF's reset indication bits at the link poll (the VF's
own reset reads the same bits, and whether one of them can follow it
late and ask for the next restart was not measured).

## Amendment (2026-12-03, vbng #552): an mlx5 port's receive ring is rendered, 8192 descriptors

Point 7 says the driver renders no descriptor option. For an mlx5
port that left a receive ring of 128 packets. hw.yml's scheduled run
46998479403 failed on it: tests/44 counted 128 of 500 frames sent to
the port's own address.

1. **What was wrong.** VPP configures a DPDK port for its 9000 octet
   default MTU with scatter over 2048 octet buffers (dpdk common.c
   225 to 233). The mlx5 PMD then reserves a power of two of
   descriptors for every packet whatever its length, eight here
   (mlx5_rxq.c: "Determine the number of SGEs needed for a full
   packet and round it to the next power of two"; a queue holds
   elts_n / sges_n packets). VPP's default of 1024 descriptors is a
   ring of 128 packets. Measured on the mlx5 host with VPP stopped across a
   burst: 128 of 129, of 200 and of 500 frames arrived. An ixgbe port
   spends a descriptor per buffer used, so its 1024 are 1024 standard
   frames.
2. **The drop is in no counter.** The frames are counted as received
   by the port (`rx_unicast_packets`) and never reach a queue;
   `rx_out_of_buffer`, `rx_missed_errors` and VPP's rx-miss stay
   zero. nic-mlx5.md: "out_of_buffer statistics are not available on
   NICs older than ConnectX-7". An operator cannot see this loss on
   a ConnectX-5, which is why the ring is sized and not left to be
   noticed.
3. **The rendering** (MLX-15). The driver reads each PCI port's
   kernel driver from the device's driver link in sysfs. A port on
   `mlx5_core` is rendered `dev <pci> { name <role> num-rx-queues <n>
   num-rx-desc 8192 }`: 1024 packets a queue, what a vfio port's
   default ring holds. Every other port renders as point 7 says. The
   kernel driver's name stays in the driver (rule 5). This is still
   no leaf: the figure is a fact of the PMD, not an operator's
   choice, and DPP-28's "qualification facts, not leaves" stands.
4. **The pool.** A receive ring owns one buffer per descriptor from
   the start, a queue per worker. A `packet-buffers` setting the
   rings of the mlx5 ports fill is refused by name with the numbers,
   at open and when a DataplaneLaunch arrives, as a pool beyond the
   hugepages is (ADR 0050 point 9). No margin is added beyond the
   rings: what the workers need above them is the operator's sizing,
   as before (rule 8a). The default pool of 16384 carries one mlx5
   queue; a UP with workers on a ConnectX port sets `packet-buffers`.
5. **Proof.** tests/44 "The Receive Ring Holds A Burst That Arrives
   While VPP Is Away": 500 frames sent while up1's VPP is stopped are
   all counted when it runs again. On the image before the fix the
   case reads 128.

Decided by Brandon on 2026-12-03 through the question tool.

Alternatives not taken: MPRQ (`mprq_en=1`), which posts strides and
reserves nothing per packet but has no scatter and is a different
receive routine to requalify; capping the configured frame to one
buffer, which gives 1024 packets and the vector receive but refuses
an MTU above about 2000 on a ConnectX port; leaving the ring and
shrinking the suite's bursts, which leaves the silent loss in
production.

## Amendment (2026-12-06, vbng #608): a port on a kernel interface carries that interface's MAC, and the kernel's stack leaves the interface

The problem. An af_packet port was created with a random MAC, a new
one in every VPP life. After a VPP restart, or a restart of the UP
container, the neighbour on that port still held the old one. A Linux
router relearned it from the UP's next ARP request, which is why every
suite with an FRR core passed. A neighbour that resolves its gateway
once, a static entry, or a switch with port security does not, and the
traffic to the box was dropped at `ethernet-input` as an l3 mac
mismatch for good. Found in vbng #607, where bngblaster on the core
port of tests/49's first shape lost its downstream flows after the UP
restart. A DPDK port keeps its NIC's MAC and was never affected.

1. **The MAC** (Brandon, 2026-12-06). An af_packet port is created
   with its kernel interface's own MAC, as a DPDK port carries its
   NIC's. The driver reads it in its own namespace when it creates
   the port and it goes no further (rule 5). A net_af_packet vdev
   already carries it, by the PMD's own choice.
2. **The kernel's stack leaves the interface** (Brandon, 2026-12-06,
   the question tool: the whole stack, not IPv6 alone). With the
   interface's MAC on the port, every frame sent to the box is the
   kernel's own too. Left alone it answers ARP and neighbour
   solicitations beside the dataplane, forwards a subscriber's
   packets where the host routes (the box under compose is on the
   host's namespace, where Docker turns forwarding on), takes an
   address and a default route from a core router's advertisement,
   and sends its own RS, MLD and DAD from the port's MAC and the
   link-local address VPP derives from the same MAC. The driver
   therefore takes the interface, for an af_packet port and for a
   vdev's interface alike, in three steps:
   - IPv6 address generation off (`addrgenmode none`), so no
     link-local address returns when the link comes up again;
   - the link-local addresses the kernel already made removed;
   - a clsact qdisc with one ingress filter, matchall, that drops
     everything. A packet socket is served before the ingress hook,
     so the dataplane receives every frame and the stack none.
   Egress is not filtered: the dataplane's frames leave through it,
   and with no address the kernel has nothing of its own to send.
3. **By netlink, never /proc/sys.** All three are netlink requests
   under NET_ADMIN, which the UP already holds in the chart and under
   compose. `/proc/sys` is read-only in an unprivileged container and
   is not the UP's to write on a host, so `disable_ipv6` was not an
   option.
4. **Asserted, not remembered.** Each step is a no-op when already
   done, so the driver repeats them in every epoch and on every
   adoption, with nothing persisted. An interface that cannot be
   taken fails the epoch before the port is made.
5. **An adopted port keeps its MAC.** A port created by an agent
   older than this amendment is adopted with its random MAC and a
   warning that names both addresses: changing it under a forwarding
   port is the flap adoption exists to avoid (ADR 0022). The next VPP
   life creates it with the interface's.
6. **What the operator sees.** A kernel interface named as a port
   stops working for the host: no address on it answers. That was
   already the instruction ("the interface is the UP's alone"); it is
   now enforced, and naming the management interface as a port cuts
   the host off. The filter and the address generation mode stay on
   the interface after the UP stops; `tc qdisc del dev <if> clsact`
   and `ip link set <if> addrgenmode eui64` give it back.
7. **Proof.** tests/02 "A VPP Kill Keeps The Port's MAC For A
   Neighbour That Does Not Re-Resolve": the core's IPv6 neighbour
   entries for the UP are made permanent, VPP is killed, the flows
   return through them, the core's IPv4 entry carries the same MAC
   before and after, and the kernel interface holds no IPv6 address
   and drops what it receives. On the image before the change the
   case fails at its first read: the core held the UP at a `02:fe`
   address and the kernel's own link-local address as a second
   neighbour.

Alternatives not taken: IPv6 alone (address generation off and the
link-local removed), which is less machinery but leaves the kernel
receiving and acting on every IPv4 and IPv6 frame to the port's MAC;
`disable_ipv6` through `/proc/sys`, point 3; deriving a stable MAC
from the role name or the node, which is an invented address (rule
8a) where the interface already has one; setting the MAC on an
adopted port, point 5.

## Amendment (2026-12-13): the kernel interface under an af_packet port has room for two tags

The amendment of 2026-11-06 sized the kernel interface under an
af_packet port to the port's MTU. The port's `mtu` is its circuits'
L3 MTU, the tags being the UP's to add (osvbng-user-planes.yang, and
the PPPoE verifier's "max-payload plus 8" with no tags counted), but
the kernel counts a frame's tags against its interface's MTU, and
af_packet's send refuses a frame longer than the MTU and one tag. A
QinQ subscriber's full-size downstream frame, 1500 bytes of IP and
eight of tags, was dropped by the kernel: pings passed and downloads
stalled (found by a gateway's IPoE session in a containerlab run,
2026-12-13). On a port carrying a mirror pair linux-cp had already
raised the kernel MTU above the port's, which hid it on the uplinks.

1. The driver sets the kernel interface under an af_packet port to the
   port's MTU plus 8, two tags, the most a circuit's handover stacks.
   VPP's interfaces keep the port's MTU. A refusal names both numbers.
2. The far end of the link is the node's: an access network that
   carries a QinQ circuit's full-size frame carries the extra eight
   bytes, as tests/01's access link now does at 1600.
3. A DPDK port is unaffected: the NIC's own frame size allows for VLAN
   tags, as the hardware suites' QinQ circuits at 1500 show.

Proof: tests/01 "A Full-Size Packet Crosses The QinQ Circuit Both
Ways", a 1500 byte stream each way through the QinQ circuit at the
unset port MTU, the kernel interface read at 1508.

## Amendment, 2026-12-15: the default pool is beside the rings

Point 4 of the mlx5 amendment left the default pool at 16384 and told
a user plane with workers on a ConnectX port to set `packet-buffers`.
Two ConnectX ports fill that default with their rings alone, and the
agent's opening check refused it before the agent had associated, so
no configuration could reach a box with two such ports (osvbng #690
made it start once the setting arrived). Brandon decided the same day
that such a box starts with nothing set.

- **An unset `packet-buffers` is 16384 and what the receive rings of
  the node's mlx5 ports hold**: 8192 a port for each worker, or for
  the main thread with no workers. The rings own their buffers from
  the first moment, so this is the pool the workers had before with
  the rings beside it, not a margin: nothing is added for a port
  whose ring VPP sizes itself.
- **A value the operator set is theirs.** It is never grown, and one
  the rings fill is refused by name when it arrives and at a launch,
  as point 4 says.
- The hugepage budget is checked against the grown default as against
  any pool; a budget too small for it is refused with the numbers.
- The leaf's description and the configuration guide say what the
  default is on such a user plane.
