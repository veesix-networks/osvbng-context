# ADR 0057 - MPLS on the core interface: the VRF label mirrored by a linux-cp patch, LDP and the VPN export from the network instance, VPNv4 first

- Status: Accepted (2026-11-15, Brandon, grilled in three rounds of
  fourteen questions on research/mpls-l3vpn.md; every recommendation
  taken)
- Date: 2026-11-15
- Deciders: Brandon

## Context

A core interface with `mpls_enabled` is refused by the VPP driver, so
no UP can be an LDP label switching router or a BGP/MPLS L3VPN
provider edge, and v0 suite 25 (LDP on the core links, VPNv4 between
the PE and the core, a subscriber VRF over the label switched path)
cannot be ported. ADR 0038 point 13 deferred it; todo item 6 held it
as the queue's next piece (vbng #399).

What the sources fix (research/mpls-l3vpn.md, ledger MPLS-1 to
MPLS-20): the ingress PE pushes the VPN route label as the sole label
and tunnels the packet to the BGP next hop by the backbone's LSP, LDP
with downstream unsolicited distribution being mandatory for that
tunnel (rfc4364 5); the egress PE pops the VPN label and forwards by
the VRF the label names (rfc4364 4.3.4, 5); the RD and the route
targets are properties of the VRF (4.1, 4.3.1); each speaker
advertises the VPN family capability (rfc4760 8) and an iBGP MP_REACH
carries LOCAL_PREF (rfc4760 3), so a VPN-IPv4 route's preference is
what the receiving PE's best path follows; an LSR advertises one
transport address per label space and supports TCP MD5 as an option
(rfc5036 2.5.2, 2.9); the kernel recognises no label while a
namespace's `platform_labels` is 0 (mpls-sysctl.md).

What was measured (2026-11-14, FRR 10.7.1 in a container, the release
the UP image pins and the lab core runs): a VRF's `network` under `rd
vpn export`, `rt vpn both`, `label vpn export auto` and `export vpn`
is exported as a VPN-IPv4 route with the route map's attributes and
the VRF's label, and zebra installs that label in the kernel as `80
dev cust proto bgp`, a route whose only next hop is the VRF device,
which the kernel treats as "pop and look up in the device's table" by
the payload's version nibble. VPP 26.06's linux-cp keeps a route path
only when its next hop is a paired interface or a sub-interface it
made (`lcp_router_route_path_parse`), knows no VRF device, and drops
the route with "no paths", so the egress VPN label never reaches VPP
and a labelled packet from the core for the VRF dies in mpls-lookup.
v0's suite 25 streamed upstream only and never found this: v0's L3VPN
forwarded in one direction. VPP's MPLS disposition carries one fixed
payload protocol per label (no nibble dispatch), while FRR allocates
one label per address family and installs both in the same shape, so
a mirror cannot tell a VPNv6 label from a VPNv4 one.

What v0 did and got wrong (eight defects in the note): a global MPLS
flag with the interface set derived from the IGP's, the LDP interface
set derived the same way, the MPLS table created by the agent beside
VPP's own on-demand creation, `platform_labels` written twice with
failures ignored, interfaces resolved by name at apply time and
skipped silently, the VRF gateway exported by `redistribute
connected`.

## Decision

**The subscriber prefix's advertisement keeps ADR 0038 point 5's
shape in the VPN family: the VRF's BGP instance exports its unicast
RIB to VPN with the RD and route targets of the instance and a label
zebra allocates; the egress VPN label reaches VPP through a linux-cp
patch that turns a kernel MPLS route via a VRF device into a lookup
in that VRF's VPP table; MPLS is a per-interface leaf the driver
enables with one call; LDP is a protocol entry of the default
instance; VPNv4 lands now and VPNv6 is refused by name until its own
issue.**

1. **The VPNv4 advertisement.** ADR 0038 point 5 is unchanged: the
   pool is `network P route-map <policy>` plus a blackhole static in
   the BGP instance of its VRF, the group flip rewriting that line in
   place (point 6). The VPN export is per-instance configuration of
   the VRF's BGP address family: `route-distinguisher` (AS:nn or
   IP:nn, rfc4364 4.2), `import-route-target` and `export-route-target`
   leaf-lists (4.3.1). The renderer writes `rd vpn export`, the `rt
   vpn import` and `rt vpn export` lines, `label vpn export auto`,
   `export vpn` when the RD and an export target are set and `import
   vpn` when an import target is, nothing else. The default instance's
   peer groups and neighbours gain the `IPV4_VPN` and `IPV6_VPN`
   address families (rfc4760 8). No label leaf: zebra's label manager
   allocates. The core PE sees one VPN-IPv4 route per member with that
   member's local preference, next hop and label, and its best path is
   the active member's (rfc4760 3); with advertise-when-backup off the
   backup exports nothing for the prefix, as in the unicast family.
2. **The egress VPN label.** osvbng-vpp carries a patch to linux-cp
   (`vpp/patches/`, beside the four that patch VPP today): a kernel
   MPLS route whose next hop is a link of kind `vrf` becomes a path
   with `FIB_ROUTE_PATH_DEAG` and the `frp_fib_index` of the VPP table
   the device's table id maps to (`lcp_router_table_k2f`, the mapping
   the IP routes already use), the VRF links learned from the link
   messages linux-cp receives (`rtnl_link_is_vrf`,
   `rtnl_link_vrf_get_tableid`, libnl 3.7 in the builder). Labels stay
   FRR's, a VPP restart re-dumps the route with the rest (ADR 0038
   point 10), and the patch is written to be proposed upstream. A
   fixed label per instance programmed by the driver was rejected
   (labels become an operator's chore, `auto` and per-next-hop
   allocation are foreclosed, one number lives in two entities); the
   agent as a second mirror was rejected (against point 10, re-created
   on every epoch).
3. **The label's family.** The patch installs a VRF-device label as an
   IPv4 lookup, the only family this ADR delivers. A
   `route-distinguisher` on an `IPV6_UNICAST` family is refused by the
   verifier by name until a VPNv6 issue brings rfc4659 into the corpus
   and either a nibble-dispatching disposition in the patch or
   another family signal. Both families now (a new DPO type with an
   IPv4 and an IPv6 child in the VPP core patch) was rejected for this
   session as hot-path C without its research note.
4. **`platform_labels`.** The VPP driver writes
   `/proc/sys/net/mpls/platform_labels` in its dataplane namespace to
   1048575, the kernel's maximum, when the first `mpls_enabled` core
   interface is applied, idempotent; a failed write refuses that
   interface by name, so a read-only /proc/sys is a refusal the CP
   sees. The entrypoint writes nothing (v0 wrote it twice, each
   ignoring failure).
5. **The interface leaf.** `mpls-enabled` is a per-interface leaf of
   the network-instance interface, default false, legal on any uplink
   and loopback. The driver calls `sw_interface_set_mpls_enable` on
   the VPP interface and nothing else: VPP creates MPLS table 0 on
   demand (rule 12, one call per change), and linux-cp's MPLS sync
   enables MPLS on the tap and writes the tap's `input` sysctl under
   lcp-sync. Nothing is rendered for zebra's per-interface `mpls
   enable`, which writes the same sysctl (one mechanism). The verifier
   requires the leaf on every LDP interface; an interface may carry
   MPLS without LDP.
6. **The LDP tree.** A `protocol` entry with identifier LDP under the
   network instance, verified to sit on the DEFAULT_INSTANCE (ldpd
   has no VRF): `user-planes/user-plane[user-plane]/config:
   user-plane, router-id, ipv4-transport-interface,
   ipv6-transport-interface` (the transport address is per UP, a
   loopback of that UP, rfc5036 2.5.2); `global/config:
   ordered-control, dual-stack-prefer-ipv4, hello-holdtime,
   hello-interval`; `address-families/address-family[afi-safi]/
   interfaces/interface[id]` (uplinks, each naming its UP);
   `neighbors/neighbor[address]/config: address, password,
   session-holdtime` (rfc5036 2.9), placed on every UP of the process.
   The CP renders one `LdpInstance` per UP the process lists; the
   renderer's `renderLdp` is the shape.
7. **The capability.** The VPP driver advertises `Capabilities.mpls`
   when its dataplane namespace holds a writable
   `/proc/sys/net/mpls/platform_labels` (the `mpls_router` module
   loaded on the node, /proc/sys writable in the container); VPP's
   mpls nodes and linux-cp's sync are always built. The CP refuses an
   `mpls-enabled` interface and an LDP process on a UP without it by
   name: the netinst reconciler gains the gate the routing reconciler
   has (ADR 0038 point 3).
8. **MTU.** rfc3032 3.2's parameter is not exposed. The core uplink's
   `mtu` leaf is the operator's; a subscriber at 1500 behind two
   labels needs a core link of at least 1508, which the design doc
   states. A verifier was rejected: the relation depends on the core
   beyond the first hop, which the CP cannot see.
9. **The chart.** Out of this issue. The UP pod runs unprivileged with
   capabilities (ADR 0050 point 10), /proc/sys is read-only there and
   a pod's `securityContext.sysctls` reaches the pod's namespace, not
   the dataplane namespace the entrypoint adds; such a UP advertises
   no `mpls` and the CP refuses the interface by name. The two options
   for the chart, a `mpls` value running the container privileged or
   `procMount: Unmasked` where the cluster allows it, are a handover
   line for the issue that needs them.
10. **The lab.** tests/25-l3vpn on the two-UP group of tests/03 with a
    P router between each member and the core PE (a real transport
    label pushed by the member and popped at the P, MPLS-5 and MPLS-14
    on the wire), one IPoE subscriber in a VRF whose pool rides the
    group with the active and backup policies, the blaster's network
    side in the PE's VRF so flows verify in both directions, a
    CP-managed switchover both ways with the PE's VRF best path
    following the active, the reload delta empty on both members after
    each. v0's single-BNG shape was rejected (rule 10, ADR 0021).

## Consequences

- The contract: `CoreInterface.mpls_enabled` becomes real;
  `BgpAddressFamily` gains `route_distinguisher`,
  `import_route_targets` and `export_route_targets`; the VPN values of
  `AddressFamily` are placed; `LdpInstance` is placed; `Capabilities.
  mpls` is set by the VPP driver. A minor addition under up-contract.md
  rule 7.
- osvbng-vpp: a fifth patch in the queue, a VPP rebuild and a binapi
  regeneration with `mpls.api` in the allowlist (the enable call and
  the interface dump for adoption). The lab is the patch's only proof,
  since osvbng-vpp CI never builds VPP.
- The UP image needs the node's `mpls_router` module and a writable
  /proc/sys in its container; the lab has both (containerlab runs
  privileged); the Kubernetes chart does not yet (point 9).
- VPNv6 is a named gap with a named refusal, not a silent one; its
  issue brings rfc4659 and the family signal.
- v0 suite 25 is ported as tests/25-l3vpn, the downstream proved for
  the first time; ADR 0038 point 13's deferral closes.
- Static LSPs, SR-MPLS transports and pseudowire headends share the
  MPLS table this enables and add their own entities later; nothing
  here forecloses them.

## Alternatives considered

- **A VPN prefix entity or RD and RT on the SrgPrefix:** rejected;
  two advertising shapes for one prefix, and the RD and route targets
  are VRF properties (rfc4364 4.1, 4.3.1).
- **A fixed label per instance programmed by the driver; the agent as
  a second mirror:** rejected (point 2).
- **Both VPN families now with a nibble-dispatching disposition;
  fixed labels per family:** rejected (point 3).
- **`platform_labels` from the entrypoint:** rejected (point 4).
- **MPLS derived from LDP membership; LDP derived from the IGP's
  interfaces (v0):** rejected (points 5 and 6).
- **Rendering zebra's `mpls enable` beside the mirror's sync:**
  rejected, two writers of one sysctl.
- **Explicit export, import and label leaves (v0's yaml):** rejected;
  export and import derive from what is set, and a label is the one
  value an operator should not pick here.
- **The capability advertised unconditionally:** rejected; the
  refusal must precede the commit.
- **An MTU verifier:** rejected (point 8).
- **A privileged knob in the chart this session:** rejected, past one
  issue (point 9).
- **v0's single-BNG lab shape first:** rejected (point 10).

## Amendment (2026-11-15, tests/25's first run): the MPLS table is the driver's one call per life

Point 5 says VPP creates MPLS table 0 on demand inside the enable. It
does not: `mpls_table_create` (mpls_api.c) says "The MPLS default
table must also be explicitly created via the API", and
`mpls_sw_interface_enable_disable` (mpls/interface.c) is refused with
"No such FIB" while the table is absent. The first lab run had one
member enabled and the other refused: on the first, a kernel label
route (bgpd's VPN label) had reached linux-cp before the driver's
enable and `lcp_router_table_add_or_lock` had created the table; on
the second the enable came first. The driver therefore creates the
default MPLS table once per dataplane life before its first enable,
reads it at adoption so a re-asserted interface makes no call, and
refuses the interface by name when the table call fails, as it does
for `platform_labels` (point 4). One enable call per interface change
stands (rule 12).

The same run showed linux-cp's VRF link record (point 2) empty for a
VRF device made before the first pair, since the netlink socket opens
with the first pair and the kernel's link announcement had gone by;
the patch asks the kernel for a link it never heard of when a label
route names it (`rtnl_link_get_kernel` on a socket in the plugin's
namespace, once per device) and keeps the answer.

## Amendment (2026-11-15, vbng #404, Brandon through the question tool, every recommendation taken): the chart needs nothing, the driver mounts its own procfs for the label table

Point 9 left the chart two options, a `mpls` value running the
container privileged or `procMount: Unmasked`. research/helm-chart.md
"Appendix: the UP pod's MPLS privilege" (vbng-context #199, HLM-27 to
HLM-29) measured both and a third under the chart's exact privileges
and decided it:

1. **The driver mounts a procfs of its own.** internal/kernelnet
   mounts procfs at a private path once per container, on every
   dataplane life, and makes the platform_labels write (point 4) and
   the writable probe (point 7) through it on its locked thread in
   the dataplane namespace, on every host alike: the pod, the
   privileged containerlab node and bare metal run one path. The
   container's own `/proc/sys` stays as the runtime left it. The
   mount is skipped when a procfs is already at the path, so an agent
   respawn stacks nothing. The entrypoint still writes nothing.
2. **The chart changes nothing.** No value, no privileged flag, the
   four capabilities and AppArmor unconfined of ADR 0050 point 10 as
   amended by ADR 0051, the namespace labelled for the Privileged
   standard, which admits the pod under k3s as shipped and hardened
   and under RKE2 with and without `profile: cis` (the admission
   configuration's defaults apply only where the label is not set).
   The device plugins of ADR 0051 and ADR 0052 and IPC_LOCK's meaning
   for VPP and vfio are untouched.
3. **Stated plainly.** The runtime's read-only bind of `/proc/sys` is
   a blanket over an unprivileged container's view of its own proc; it
   is not a boundary against a container holding SYS_ADMIN in the
   initial user namespace, and the UP holds SYS_ADMIN for `ip netns
   add` whatever else is decided. The kernel's own rule for the write
   is net_ctl_permissions: CAP_NET_ADMIN over the user namespace that
   owns the network namespace, which the UP holds for the dataplane
   namespace it created. The write reaches that namespace's table and
   nothing of the node's. Where the mounts are locked (a
   user-namespaced pod, a sandboxed runtime) the fresh procfs keeps
   the masks, the probe answers false and the refusal by name of
   point 7 stands.
4. **The proof.** tests/21-k3s-install carries `mpls-enabled` on its
   core interface permanently, and a case asserts the pod's member
   advertises `mpls`, the VPP interface is MPLS-enabled, the dataplane
   namespace's platform_labels reads the maximum, and the container
   has no privileged flag. The install README adds `mpls_router` to
   the node's modules.

Rejected, with the measurements in the appendix: `privileged: true`
behind a value (every host device and capability on every provider
edge, ADR 0051's gain lost, two privilege shapes in the chart, for
one sysctl); `procMount: Unmasked` (from v1.30 it requires
`hostUsers: false`, a user-namespaced pod whose capabilities are void
outside its namespace and whose IPC_LOCK the kernel's mlock and vfio
no longer honour; a research note and lab runs of its own before it
could be chosen); `securityContext.sysctls` (the pod's namespace, not
the dataplane one, and outside the safe set); the entrypoint writing
it (point 4).

## Amendment (2026-11-15, vbng #403, Brandon through the question tool, every recommendation taken): the VPN label's family is the payload's version nibble, dispatched by a demux DPO in the linux-cp patch; VPNv6 lands

Point 3 refused a `route-distinguisher` on an IPV6_UNICAST family
until a VPNv6 issue brought rfc4659 and a family signal.
research/vpnv6.md (V6VPN-1 to V6VPN-10) read rfc4659 and rfc3032 2.2
and measured the candidates, and the grill decided:

1. **The nibble is the signal.** bgpd allocates one label per address
   family and zebra installs both as `<label> dev <vrf>` with no
   family in the netlink message (zapi_msg.c discards the AFI,
   rt_netlink.c sends RTA_OIF alone), the kernel pops either and reads
   the payload's version nibble (af_mpls.c mpls_egress), and no
   per-family signal exists to read: `allocation-mode per-nexthop`
   leaves a `network` prefix on the per-VRF label and one explicit
   label for both families is refused by the label manager (measured
   on FRR 10.7.1). rfc3032 2.2 allows a label used for a set of
   protocols "distinguishable by inspection of the network layer
   header" and rfc4659 1 names the per-packet Version lookup, so the
   mirror pops a VRF-device label into the VRF's table of the
   packet's own family, as the kernel does with the identical route.
   A payload whose nibble is neither 4 nor 6 is dropped with its own
   counter (rfc3032 2.2 MUST). The mirror stays what point 2 made it:
   one kernel route, one VPP entry, nothing known of bgpd's
   allocation.
2. **A demux DPO in the linux-cp patch.** osvbng-vpp's patch 0005
   registers a DPO type of its own whose one node reads the first byte
   of the popped packet and hands it to one of two children, VPP's own
   ip4 or ip6 disposition over a lookup DPO in the VRF's VPP table of
   that family (every VRF has both tables; a drop where one is
   absent); the VRF-device route becomes an EXCLUSIVE path carrying
   it, so the FIB stacks no per-family disposition of its own and
   every input check, TTL and EXP rule stays VPP's. Nothing in VPP
   core changes and the patch stays one unit for the gerrit proposal.
   The cost is one graph dispatch per labelled packet into a VRF,
   measured in tests/25 beside the disposition node's Clocks/Packet
   and recorded in design/routing.md; a dual disposition node in VPP
   core is the next step only if that number says so. Rejected: the
   core node now (a core struct every MPLS packet dereferences, one
   family's error nexts translated by hand in hot-path code, a core
   reviewer upstream) and a generic demux DPO in core (the same hot
   path with a second upstream surface for one user).
3. **The configuration.** The verifier admits the route-distinguisher
   on IPV6_UNICAST and adds no rule; the RD stays a per-family leaf
   with no relation verified between the families (rfc4659 2's MAY is
   the operator's); the transport is the IPv4 LSP, bgpd writing the
   VPNv6 next hop as the IPv4-mapped address on the IPv4 session
   (rfc4659 3.2.1.2, 4), nothing rendered beyond the `ipv6 vpn` family
   point 1 already places on the default instance's peers; the
   ingress half (the imported VPN-IPv6 route as an IPv6 route via an
   IPv4 gateway with labels, which linux-cp already parses) is proved
   by the lab, not patched.
4. **The lab.** tests/25-l3vpn gains the VRF's IPv6 pool and PD pool,
   the `ipv6 vpn` family on the members and the PE, the blaster's IPv6
   network side in the PE's VRF, six flows per session both ways, two
   labels per VRF each printed as the demux into both families'
   tables, the demux's counters, and the switchover both ways with the
   PE's best path following in both families.

Point 3 closes; points 1, 2 and 4 to 10 and the two earlier amendments
stand.

## Amendment (2026-11-16, vbng #403, Brandon through the question tool, every recommendation taken): the transport for VPN-IPv6 is an IPv6 LSP, the static routes are keyed by UP

The amendment of 2026-11-15 chose IPv4 transport for VPN-IPv6 (the
IPv4-mapped next hop of rfc4659 3.2.1.2 over the IPv4 LSP). The first
run of tests/25 with it disproved the choice, measured on the live
lab:

1. **The kernel cannot hold the route.** bgpd on both ends sends Cease
   when the IPv6 VPN family is negotiated on a session whose
   update-source carries no IPv6 address ("No local IPv6 address, and
   zebra does not support V6 routing with v4 nexthops", bgp_packet.c
   2229 to 2243) unless zebra runs `--v6-with-v4-nexthops`; with the
   flag the session comes up and the VPN-IPv6 routes arrive with the
   mapped next hop, but zebra's install of the imported route fails,
   because the Linux kernel refuses an IPv6 route via an IPv4 gateway
   outright (net/ipv6/route.c at v6.8, "IPv6 does not support RTA_VIA
   attribute"). The route never reaches linux-cp, so VPP never
   forwards it. A dataplane fed through the kernel mirror (ADR 0038
   point 10) cannot take IPv4 transport for IPv6 VPN routes; the flag
   is for dataplanes fed otherwise.
2. **IPv6 transport (rfc4659 3.2.1.1, 4).** The VPN-IPv6 next hop is
   the member's IPv6 loopback, the update-source of the core session,
   and the LSP to it is LDP's IPv6 family (rfc7552) over the same
   TCPv4 session as the IPv4 FECs (`dual-stack-prefer-ipv4`, one
   neighbour entry and one password as before). Measured on the same
   lab: both ends install with the IPv6 LSP's label under the VPN
   label, VPP mirrors the labelled IPv6 route and the demux pops both
   families, and all eighteen bngblaster flows verify. A verifier
   refuses IPV6_VPN on a neighbour whose update-source carries no IPv6
   address, by name, since bgpd would otherwise drop the whole session
   with the IPv4 VPN family in it. Nothing is rendered for the
   transport beyond what point 1 and point 6 already place. Rejected:
   a second mirror path feeding VPP without the kernel (an FPM or
   dplane seam for one family, against ADR 0038 point 10); deferring
   VPNv6 behind an IPv6 transport design (this is that design).
3. **Static routes keyed by UP and prefix.** The IPv6 routes to the
   loopbacks are statics while OSPFv3 has no YANG, and each member
   reaches the PE's loopback by its own P link, two next hops for one
   prefix. The static-route list is keyed by `user-plane` and
   `prefix`, as the neighbour list is, a route meant for every UP
   written once per UP (decided 2026-10-23 for the first session to
   need it; this one). The `user-plane` leaf is a name the verifier
   resolves, as the neighbour's is.

The amendment of 2026-11-15 stands in everything else: the nibble as
the family signal, the demux DPO in the linux-cp patch, the RD per
family, the lab shape.
