# Research note: MPLS on the core interface, LDP and BGP/MPLS L3VPN (rfc3031, 3032, 5036, 4364, 4760)

Written before implementation, per ADR 0024.

- Issue: vbng #399
- Phase 1 step or work package: todo item 6's remaining piece, the
  routing work package of design/v0-parity-plan.md (suite 25); the
  `mpls_enabled` leaf ADR 0038 point 13 deferred
- Feeds ADRs: ADR 0057, written in the session from the decisions below
  (the VPNv4 advertisement against ADR 0038 point 5, the egress VPN
  label into VPP, the LDP tree, the VPN leaves, the family limit); ADR
  0038 is not amended

## Question

A core interface with `mpls_enabled` is refused by the VPP driver
("mpls not implemented yet", internal/dataplane/vpp/entities.go), so
no UP can be an LDP label switching router or a BGP/MPLS L3VPN
provider edge, the LdpInstance entity the contract already carries is
rendered by nothing the CP places, and v0 suite 25 (LDP on the core
links, VPNv4 between the PE and the core, a subscriber VRF reachable
over the label switched path) cannot be ported. A wholesale or
multi-site deployment that carries subscriber VRFs over an MPLS core
has no osvbng PE. This note settles what the UP must do as a PE (rfc4364
section 5: push the VPN label and the tunnel label; pop the VPN label
and look up in the VRF), what the kernel mirror and VPP already do and
where they fall short, what the configuration exposes (the interface
leaf, LDP from the network instance, the VPN export of a VRF's BGP
instance), and how a two-member group behaves when both members are
PEs.

## Sources read

- rfc3031 (`research/specs/rfc/rfc3031.txt`, fetched 2026-11-14): 3.9
  the label stack, 3.10 the NHLFE, 3.11 the ILM, 3.13 label swapping,
  3.16 penultimate hop popping (an LSR capable of popping MUST do so
  when its downstream peer requests it, lines 1046 to 1053), 3.18 an
  invalid incoming label MUST be discarded (line 1100), 3.19 ordered
  against independent control, 3.23 TTL (a packet SHOULD emerge from
  an LSP with the TTL it would have had unlabelled, lines 1334 to
  1338).
- rfc3032 (`rfc3032.txt`): 2.1 the label stack entry (label, TC, S,
  TTL), 2.4.2 the protocol-independent TTL rules (outgoing TTL 0 MUST
  NOT be forwarded, the top entry's TTL MUST be set to the outgoing
  TTL), 2.4.3 the IP-dependent rules (the stack entry's TTL MUST be
  set from the IP TTL when the packet is first labelled, the IP TTL
  SHOULD be replaced on the last pop), 3.2 the "Maximum Initially
  Labeled IP Datagram Size" an LSR SHOULD support (lines 645 to 695),
  3.3 and 3.4 a labelled datagram larger than the link's true maximum
  frame payload MUST be treated as too big.
- rfc5036 (`rfc5036.txt`): 2.2 label spaces and identifiers, 2.4.1
  basic discovery (Hellos to the all-routers group on UDP 646), 2.5.2
  transport connection establishment (an LSR MUST advertise the same
  transport address in every Hello for a label space, line 741), 2.5.3
  session initialisation and the retry backoff (lines 860 to 868),
  2.6.1 independent and ordered control, 2.6.2 liberal and
  conservative retention, 2.6.3 downstream unsolicited against on
  demand, 2.9 TCP MD5 (MUST be supported as a configurable option, line
  1487), 3.5.2 the Hello (hold time, the transport address TLV and its
  default of the Hello's source, lines 2900 to 2935), 3.5.4.1
  KeepAlive (line 3525), 3.10.1 the well-known ports.
- rfc4364 (`rfc4364.txt`): 3.1 and 3.2 VRFs and attachment circuits,
  4.1 the VPN-IPv4 address family (an RD prepended to an IPv4 prefix;
  the RD carries no inherent information), 4.2 RD encoding (type 0
  AS:nn, type 1 IP:nn), 4.3.1 route targets (export attached, import
  matched), 4.3.2 distribution among PEs by iBGP, 4.3.4 the VPN-IPv4
  NLRI carrying the label (lines 1212 to 1238), 5 forwarding (the VPN
  route label as the sole label, then tunnelled to the BGP next hop;
  PEs insert their /32 into the backbone IGP; LDP MUST be supported
  with downstream unsolicited on non-ATM interfaces, lines 1028 to
  1040), 6 isolation (a backbone router MUST NOT accept a labelled
  packet from a non-backbone device, line 1440).
- rfc4760 (`rfc4760.txt`): 3 MP_REACH_NLRI (an UPDATE carrying it MUST
  carry ORIGIN and AS_PATH and, in iBGP, LOCAL_PREF, lines 235 to 237),
  4 MP_UNREACH_NLRI, 8 the multiprotocol capability (each speaker MUST
  advertise the AFI/SAFI to exchange it, line 463).
- The kernel's MPLS sysctls (`research/specs/linux/mpls-sysctl.md`,
  Documentation/networking/mpls-sysctl.rst at v6.8): `platform_labels`
  is the per-namespace label table size, 0 disables MPLS and 1048575 is
  the maximum; `ip_ttl_propagate` defaults to the rfc3443 uniform
  model; `conf/<interface>/input` admits labelled packets on an
  interface, off by default.
- TR-459 (`research/specs/tr-459.md`): 4.4.7 (the UP advertises the
  SGRP prefixes of an active logical port by the prefix's policy and
  holds both states' actions), 6.7.5.4 (the network instance report,
  connectivity by BGP neighbours among other means), 6.7.6 Table 49
  (the Route Advertisement State), R-135 as research/routing.md RT-3.
  The standard names MPLS only as a core encapsulation (2.3 Table 3,
  "IP/MPLS" on A10) and cites rfc4364 for the security of a VPN
  backbone (section 5.6); it says nothing about a PE's labels.
- FRR 10.7.1 documentation (`research/specs/frr/ldp.md`, `bgp.md`
  "L3VPN VRFs" and "VRF Route Leaking" lines 3434 to 3610,
  `zebra.md` "MPLS Commands" and the per-interface `mpls
  <enable|disable>` at line 192): ldpd implements rfc5036 with liberal
  retention, downstream unsolicited and independent control,
  `ordered-control` an option; `router-id`, per-family `interface` and
  `discovery transport-address`, `neighbor A.B.C.D password`,
  `neighbor A.B.C.D session holdtime`, `discovery hello holdtime` and
  `interval` (defaults 15 and 5 seconds), `dual-stack
  transport-connection prefer ipv4`; bgpd's VPN export per VRF address
  family: `rd vpn export`, `rt vpn import|export|both`, `label vpn
  export auto` (a label from zebra's pool; without zebra "automatic
  label assignment will not complete, which will block corresponding
  route export"), `export vpn`, `import vpn`, `address-family ipv4
  vpn` on the default instance's neighbours; the `show bgp ipv4 vpn`
  and `show mpls ldp neighbor` shows.
- VPP v26.06 at source, on the osvbng-vpp builder's work volume
  (`src/vnet/mpls/mpls.api` version 1.1.1: `sw_interface_set_mpls_
  enable`, `mpls_table_add_del`, `mpls_route_add_del`, `mpls_interface_
  dump`, `mpls_route_dump`; `src/vnet/mpls/interface.c` lines 55 to
  60: enabling an interface looks MPLS table 0 up and is refused with
  `VNET_API_ERROR_NO_SUCH_FIB` when it is absent, and `mpls_api.c`
  `mpls_table_create`: "The MPLS default table must also be explicitly
  created via the API", one lock however many times it is added; the
  note's first reading had the enable creating the table, which the
  lab disproved on the member where no kernel label route had made
  linux-cp create it first (tests/25, 2026-11-15); `src/vnet/fib/
  fib_types.h` line 384: `FIB_ROUTE_PATH_DEAG` with `frp_fib_index` is
  the "look up in table" path the `mpls local-label ... ip4-lookup-in-
  table` CLI builds). The linux-cp plugin (`src/plugins/linux-cp`):
  `lcp_mpls_sync.c` whole (a pair add copies the phy's MPLS state to
  the host tap; an MPLS state change on a phy enables MPLS on its tap,
  toggles the `linux-cp-xc-mpls` feature and, with lcp-sync, writes
  `/proc/sys/net/mpls/conf/<tap>/input` in the pair's namespace);
  `lcp_nl.c` lines 920 to 926 (the route socket joins RTNLGRP_MPLS_
  ROUTE); `lcp_router.c` lines 599 and 1020 to 1040 (AF_MPLS routes
  become FIB_PROTOCOL_MPLS prefixes, label from the destination, NEOS,
  table by `lcp_router_table_k2f` so the kernel's one MPLS table lands
  in VPP MPLS table 0), 1067 to 1095 (a next hop's `newdst` is a label
  swap stack, none is a pop), 1110 to 1175 (`lcp_router_route_path_
  parse`: a path is added ONLY when `lcp_router_intf_h2p` resolves the
  next hop's kernel ifindex to a VPP interface, lines 1115 to 1118; an
  `encap mpls` on an IP route's next hop becomes the path's label
  stack under NL_CAPABILITY_VERSION_3_6_0), 1414 to 1432 (an MPLS
  route is installed as its NEOS entry and again as EOS with the
  payload protocol of the first path), 1437 to 1442 ("no paths for
  route" when nothing resolved: the route is dropped with a debug
  line). Nothing in lcp_router.c knows a VRF device: `grep -i vrf`
  finds nothing, and `lcp_router_intf_h2p` resolves pairs and the
  linux-side sub-interfaces it created (`lcp_routing_itf_db`).
- The driver and the renderer as they stand: `internal/dataplane/vpp/
  entities.go` (`applyCoreInterface` refuses `mpls_enabled` by name
  before any VPP call), `mirror.go` (the pair made after the interface
  carries its table, addresses and admin state; the VRF device named
  for the Vrf id with the driver's table number), `launch.go` line 503
  (`linux-cp { default netns ... lcp-sync }`), `internal/routing/frr/
  render.go` `renderLdp` (v0's LDP shape, rendered for an LdpInstance
  nothing places) and `renderBgp` (the VRF's `router bgp ASN vrf X`
  block with its `network P route-map` lines from the placed
  SrgPrefixes, the unicast families only), `api/proto/osvbng/up/v1/
  routing.proto` (`AddressFamily` already names IPV4_VPN and IPV6_VPN
  "arriving with suite 25"; `LdpInstance`, `LdpAddressFamily` with
  `transport_interface_id` and `interface_ids`, `LdpNeighbor`),
  `capability.proto` field 9 `mpls` (declared, set by no driver),
  `internal/cp/routing/routing.go` `gate` (the per-protocol capability
  gate, ADR 0038 point 3), `docker/frr-daemons` (ldpd started under
  watchfrr already, so every UP advertises LDP in `routing_protocols`
  today), `deploy/helm/osvbng-up/templates/daemonset.yaml` (the UP
  container unprivileged with NET_ADMIN, SYS_ADMIN, IPC_LOCK,
  SYS_NICE; ADR 0050 point 10).
- osvbng v0 at commit bbcf9e0 (provenance: `git log --follow` on each,
  all Brandon's): `pkg/handlers/conf/protocols/mpls/enabled.go` and
  `platform_labels.go`, `pkg/handlers/conf/protocols/ldp/ldp.go`,
  `pkg/southbound/vpp/mpls.go`, `templates/frr/mpls.tmpl`, `ldp.tmpl`,
  `bgp.tmpl` lines 142 to 205 and 295 to 305, `docker/docker-
  entrypoint.sh` lines 155 to 157, `tests/25-l3vpn/` whole (the robot
  file, the topology, bng1's osvbng.yaml, p1's and corerouter1's
  frr.conf and entrypoints, the blaster config).
- An experiment on this host (2026-11-14, `quay.io/frrouting/frr:
  10.7.1`, the image the lab core runs and the release the UP image
  pins, privileged, kernel 6.8): a VRF `cust` (table 200) with a
  connected dummy and a blackhole static under `network 10.9.9.0/24`,
  `rd vpn export 65000:1`, `rt vpn both 65000:1`, `label vpn export
  auto`, `export vpn`, `import vpn`. Result: `ip -f mpls route` holds
  `80 dev cust proto bgp`; `show mpls table` holds label 80, type BGP,
  next hop `cust`; `show bgp ipv4 vpn` holds both prefixes under RD
  65000:1 with label 80 and next hop self. The per-VRF label is a
  kernel MPLS route whose only next hop is the VRF device, no gateway,
  which the kernel treats as "pop and look up in the device's table".

## Requirement ledger

Status set by the implementation PR (vbng #399, tests/25-l3vpn). "n/a" rows name the layer that implements the
requirement below this code (VPP's mpls nodes, FRR's daemons).

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| MPLS-1 | When an IP packet is first labelled, the stack entry's TTL MUST be set from the IP TTL; when the last label is popped the IP TTL SHOULD be replaced with the outgoing TTL (the uniform model) | rfc3032 2.4.3; rfc3031 3.23 | done | tests/25 "Two Labels Leave The Active Member" (the stack entry carries the IP TTL, 64) and "One Label Arrives From The P" (63 after the P); VPP's mpls nodes implement the uniform model below the driver |
| MPLS-2 | A labelled packet whose outgoing TTL is 0 MUST NOT be forwarded, labelled or stripped | rfc3032 2.4.2 | n/a | VPP's mpls-input drops an expired TTL (the ttl_expired counter); nothing of ours |
| MPLS-3 | An LSR that labels unlabelled IP SHOULD support a "Maximum Initially Labeled IP Datagram Size" parameter; a labelled datagram larger than the link's true maximum frame payload MUST be treated as too big | rfc3032 3.2, 3.3 | deferred | ADR 0057 point 8: not exposed, the uplink's mtu leaf is the operator's |
| MPLS-4 | A labelled packet received with an invalid incoming label MUST be discarded | rfc3031 3.18 | n/a | VPP's mpls-lookup drops an unknown label (the no_label counter); nothing of ours |
| MPLS-5 | An LSR capable of popping MUST do penultimate hop popping when its downstream peer requests it; the egress requests it with the implicit null label | rfc3031 3.16; rfc5036 3.10.2 | done | tests/25 "One Label Arrives From The P" |
| MPLS-6 | An LSR MUST advertise the same transport address in every Hello that advertises the same label space; absent the TLV the Hello's source address is the transport address | rfc5036 2.5.2, 3.5.2 | done | TestRenderLdp, TestRenderIgpsGolden; tests/25 "LDP Sessions Are Operational On Both Members" |
| MPLS-7 | The TCP MD5 signature option on the LDP session MUST be supported as a configurable option | rfc5036 2.9 | done | TestRenderIgpsGolden (the neighbor password line) |
| MPLS-8 | An LSR MUST arrange that its peer receives an LDP message at least every KeepAlive period, a KeepAlive message when nothing else was sent | rfc5036 3.5.4.1 | n/a | ldpd's; the session holdtime leaf proposes the time (TestRenderIgpsGolden) |
| MPLS-9 | Session setup retries after a NAK'd Initialization MUST back off, no less than 15 s growing to no less than 2 minutes | rfc5036 2.5.3 | n/a | ldpd's |
| MPLS-10 | Downstream unsolicited label distribution MUST be supported on interfaces that are not label-controlled ATM or Frame Relay; LDP MUST be supported for the tunnel to the BGP next hop | rfc4364 5; rfc5036 2.6.3 | done | tests/25 "LDP Sessions Are Operational On Both Members" (ldpd's downstream unsolicited mode toward the P) |
| MPLS-11 | A VPN-IPv4 route is an RD prepended to the prefix; the RD is configured per VRF, type 0 (AS:nn) or type 1 (IP:nn) | rfc4364 4.1, 4.2 | done | TestRenderVpnExport, TestRenderVpnExportLines, TestVerifyVpnLeaves; tests/25 "The Pool Is A VPN Route With The Instance's RD And RT" |
| MPLS-12 | Export route targets are attached to a VRF's exported routes and import route targets select what a VRF imports | rfc4364 4.3.1 | done | TestRenderVpnExport, TestRenderVpnExportLines, TestVerifyVpnLeaves; tests/25 "The Pool Is A VPN Route With The Instance's RD And RT", "The Members Import The PE's VRF Network" |
| MPLS-13 | The VPN-IPv4 NLRI carries the label the advertising PE assigned to the route; the PE that receives a packet with that label pops it and forwards by the VRF the label names | rfc4364 4.3.4, 5 | done | tests/25 "VPP Holds The VPN Label As A Lookup Into The VRF", "Traffic Flows Both Ways" (the downstream popped into the VRF) |
| MPLS-14 | At the ingress PE the VPN route label is the sole label pushed, then the packet is tunnelled to the BGP next hop by the backbone's LSP (the tunnel label below it) | rfc4364 5 | done | tests/25 "Two Labels Leave The Active Member", "The Members Import The PE's VRF Network" |
| MPLS-15 | A PE that distributes VPN-IPv4 routes inserts its /32 into the backbone IGP so the LSP to it exists | rfc4364 5 | done | tests/25 "OSPF Adjacencies Form Across The Core" (the loopbacks by OSPF), "The Members Hold The Transport Labels In VPP" |
| MPLS-16 | A backbone router MUST NOT accept a labelled packet from a non-backbone device unless it distributed that label to it and the packet leaves the backbone before a lower label or the IP header is inspected | rfc4364 6 | done | TestCoreInterfaceMplsEnabled (the enable on core interfaces alone; a circuit carries no MPLS flag) |
| MPLS-17 | Each speaker MUST advertise the AFI/SAFI capability for a family to be exchanged bidirectionally | rfc4760 8 | done | TestRenderVpnFamilies, TestRenderLabGolden; tests/25 "The VPN Family Is Established From Both Members" |
| MPLS-18 | An iBGP UPDATE carrying MP_REACH_NLRI MUST carry LOCAL_PREF, so a VPN-IPv4 route's preference is what the receiving PE's best path follows | rfc4760 3 | done | tests/25 "The Pool Is A VPN Route With The Instance's RD And RT" (local preference 200 on the VPN path), "The Core PE Follows The Switchover To up2" |
| MPLS-19 | The UP advertises the SGRP prefixes of its active logical port by the prefix's policy, in the VPN family as in the unicast one, so traffic is attracted to the active member; both states' actions are installed irrespective of the current state | TR-459 4.4.7, R-135, 6.7.6 Table 49 | done | tests/25 "The Core PE Follows The Switchover To up2", "And Back To up1" |
| MPLS-20 | The kernel recognises no label while `platform_labels` is 0 and forwards no labelled packet in on an interface whose `input` is 0; both are per network namespace and per interface | mpls-sysctl.md | done | TestCoreInterfaceMplsEnabled, TestMplsRefusedWhenNotWritable, TestMplsFailures, TestAdoptClaimsMplsInterfaces; tests/25 "The Member's Namespace Holds The Label Table" |

## Options the spec leaves open, and the choice

Each option is put to the grill; the recommendation is stated with
its reason. The first two are the decisions the issue names for an
ADR.

1. **The VPNv4 advertisement's shape.** ADR 0038 point 5 makes the
   subscriber prefix `network P route-map <policy>` in the BGP
   instance of its VRF plus a blackhole static, the policy carrying
   the group state's local preference, the group flip rewriting that
   one line in place. rfc4364 4.3.1 and FRR's model (bgp.md "VRF Route
   Leaking") export a VRF's unicast RIB to the VPN RIB with the VRF's
   RD, route targets and label; the experiment above shows a
   `network` under the VRF exported as a VPN-IPv4 route with its
   attributes and label 80. Candidates: (a) point 5 unchanged, the
   VPN export being instance-level configuration of the VRF's BGP
   (RD, route targets, `label vpn export auto`, `export vpn`, `import
   vpn`) and the `ipv4 vpn` and `ipv6 vpn` families activated on the
   default instance's neighbours; the core PE sees one VPN-IPv4 route
   per member with the member's local preference (rfc4760 3 carries
   LOCAL_PREF in iBGP MP_REACH) and its label, and its best path is
   the active member's; (b) a VPN-specific prefix entity or SrgPrefix
   field carrying RD and RT per prefix, point 5 amended. Against (b):
   two advertising shapes for one prefix, and the RD and RT are
   properties of the VRF (rfc4364 4.1: the RD is configured so that
   routes leading to a CE share it; 4.3.1: the PE is configured to
   associate the routes of a site with a route target), not of the
   pool. Recommendation: (a), recorded in a new ADR together with
   option 2, ADR 0038 untouched; the ADR says that point 5 holds in
   the VPN family because the export copies the unicast route's
   attributes.
2. **How the egress VPN label reaches VPP.** zebra installs bgpd's
   per-VRF label as `<label> dev <vrf-device>` (the experiment), the
   kernel's "pop and look up in the VRF" shape. linux-cp's
   `lcp_router_route_path_parse` keeps a path only when the next hop's
   ifindex is a paired interface or a sub-interface it made (lines
   1115 to 1118), so the route reaches VPP with no path and is dropped
   ("no paths for route"), and a labelled packet for the VRF arriving
   from the core is dropped by `mpls-lookup` (the `no_label` counter).
   v0 never proved the downstream (its suite's streams were all
   upstream), so this is where v0's L3VPN silently stopped half way.
   Candidates: (a) a patch to linux-cp in osvbng-vpp (the patch queue
   `vpp/patches/`, as 0001 to 0004 patch VPP itself): an MPLS route
   whose next hop is a kernel link of kind `vrf` becomes a path with
   `FIB_ROUTE_PATH_DEAG` and `frp_fib_index` of the VPP table the
   device's table id maps to (`lcp_router_table_k2f`, the same
   mapping the IP routes use), the VRF links learned from the link
   netlink messages linux-cp already receives (`rtnl_link_get_type`
   "vrf", `rtnl_link_vrf_get_tableid`, libnl 3.7 in the builder); the
   EOS entry's payload protocol is the VRF table's address family,
   so the kernel's one route becomes the two VPP entries the IPv4 and
   IPv6 tables need, as linux-cp installs every label route as NEOS
   and EOS today; (b) a fixed label per network instance the operator
   sets, rendered as `label vpn export <n>` and programmed by the
   driver as an `mpls_route_add_del` with the lookup path into the
   VRF's table, the kernel's own route still dropped by the mirror;
   (c) the agent as a second mirror, watching the kernel's MPLS routes
   over netlink and programming the VRF-device ones itself. Against
   (b): the operator must allocate labels, `auto` and per-next-hop
   allocation are foreclosed, and the same fact lives in FRR and in
   the driver; against (c): a second mirror beside linux-cp for one
   route shape, re-created by the agent on every dataplane epoch,
   while ADR 0038 point 10 keeps the agent out of the mirror.
   Recommendation: (a); it is the mirror doing what the kernel does
   with the route, labels stay FRR's, a VPP restart re-dumps it with
   the rest, and the patch is upstreamable to linux-cp as written.
   Cost: C in osvbng-vpp under its guide, a VPP rebuild, and the lab as
   the only proof (osvbng-vpp CI never builds VPP).
3. **Where `platform_labels` is written and its value.** The kernel
   mirror lives in the dataplane namespace the entrypoint creates,
   and every new namespace starts with `platform_labels` 0, so zebra's
   label routes are refused by the kernel (and never reach linux-cp)
   until it is set. Candidates: (a) the driver writes
   `/proc/sys/net/mpls/platform_labels` in its namespace when the
   first `mpls_enabled` core interface is applied, idempotent, and
   refuses the interface by name when the write fails; (b) the
   entrypoint writes it as v0's did, `|| true`. Value: 1048575, the
   kernel's maximum, so that every label zebra's manager hands out is
   recognised; the table is an array of that many pointers (8 MB),
   nothing to tune. Recommendation: (a): the driver owns the mirror's
   kernel state (the VRF devices, the taps' enslavement, the
   addresses), the write is reported where the interface is, and a
   read-only /proc/sys (the Kubernetes chart's unprivileged container,
   option 9) is a refusal the CP sees, not a silent nothing.
4. **FRR's per-interface `mpls enable`.** zebra's `interface X / mpls
   enable` writes the kernel's `conf/X/input` sysctl (zebra.md line
   192); linux-cp's `lcp_mpls_sync_state_cb` writes the same sysctl for
   the tap when the phy's MPLS state changes and lcp-sync is on, which
   it is (`launch.go`). v0 rendered the zebra line for every IGP
   interface. Candidates: (a) render nothing; the mirror's sync sets
   the tap's input when the driver enables MPLS on the phy; (b) render
   the line too. Recommendation: (a), one mechanism; the kernel never
   receives labelled packets anyway (VPP forwards them; the kernel's
   own labelled output rides the `linux-cp-xc-mpls` feature the sync
   enables), and the lab checks the sysctl once to prove the sync.
5. **Which interfaces carry MPLS, and what the leaf means.** v0 had
   one global `protocols.mpls.enabled` and derived the interface set
   from the IGP's. The contract has `CoreInterface.mpls_enabled`
   (rule 9: a per-interface fact, not a process flag). Candidates:
   (a) a `mpls-enabled` leaf on the network-instance interface,
   default false, legal on an uplink of any instance and on a
   loopback; the driver calls `sw_interface_set_mpls_enable` on the
   VPP interface, one call per change (rule 12), after creating VPP's
   default MPLS table once per dataplane life (the lab corrected the
   first reading that the enable creates it); the verifier requires
   every LDP interface to carry it; (b)
   derive it from LDP membership. Recommendation: (a): an interface
   can carry MPLS without LDP (static LSPs, SR later) and the contract
   already says so.
6. **The LDP tree.** LDP is a protocol of the default instance in FRR
   (ldpd has no VRF). Candidates for the YANG: (a) a `protocol` entry
   with identifier LDP under `network-instances/network-instance/
   protocols`, verified to sit on the DEFAULT_INSTANCE, with
   `user-planes/user-plane[user-plane]/config: user-plane, router-id,
   ipv4-transport-interface, ipv6-transport-interface` (the transport
   address is per UP, a loopback of that UP, rfc5036 2.5.2; unset,
   ldpd uses the router id for IPv4), `global/config: ordered-control,
   dual-stack-prefer-ipv4, hello-holdtime, hello-interval`,
   `address-families/address-family[afi-safi]` listing the interfaces
   discovery runs on (`interfaces/interface[id]`, each an uplink that
   names its UP, as the OSPF area's interfaces do), and `neighbors/
   neighbor[address]/config: address, password, session-holdtime`
   (rfc5036 2.9 MD5 as a configurable option; a neighbour entry placed
   on every UP of the process, since every member peers with the same
   P routers); (b) LDP leaves on the OSPF process (v0's derivation).
   Recommendation: (a); it is the shape `LdpInstance` already carries
   per UP, and the renderer exists.
7. **The VPN export leaves and the families.** Candidates: (a) on the
   VRF instance's BGP `address-family[IPV4_UNICAST|IPV6_UNICAST]/
   config`: `route-distinguisher` (AS:nn or IP:nn), `import-route-
   target` and `export-route-target` leaf-lists; the renderer writes
   `rd vpn export`, `rt vpn import`, `rt vpn export`, `label vpn export
   auto`, `export vpn` when the RD and an export target are set and
   `import vpn` when an import target is, nothing else; the default
   instance's peer groups and neighbours gain the `IPV4_VPN` and
   `IPV6_VPN` identities in their address-family lists (rfc4760 8: the
   capability is advertised by activating the family); (b) explicit
   `export-vpn` and `import-vpn` booleans and a label leaf. Against
   (b): a label value is the one thing an operator should never pick
   by hand here (zebra's manager allocates, option 2 keeps labels
   FRR's), and export without an RD is a configuration FRR refuses
   anyway. Recommendation: (a). A fixed label or per-next-hop
   allocation is a later leaf if a deployment needs it.
8. **The capability.** `Capabilities.mpls` is declared and unset.
   Candidates: (a) the VPP driver advertises `mpls` when its namespace
   holds a writable `/proc/sys/net/mpls/platform_labels` (the
   `mpls_router` module loaded on the node and /proc/sys writable in
   the container), since VPP's mpls nodes and linux-cp's sync are
   always built; the CP refuses an `mpls-enabled` interface and an LDP
   process on a UP without it by name (the netinst reconciler gains
   the gate the routing reconciler has); (b) advertise it
   unconditionally. Recommendation: (a): a UP that cannot hold a label
   says so before the operator commits (rule 8a).
9. **The chart.** The UP container runs unprivileged with
   capabilities (ADR 0050 point 10) and the runtime mounts /proc/sys
   read-only there; a pod's `securityContext.sysctls` applies to the
   pod's namespace, not to the dataplane namespace the entrypoint
   adds. With option 8 such a UP advertises no `mpls` and the CP
   refuses the interface by name. Candidates for the chart: a
   `mpls.enabled` value that runs the container privileged, or
   `procMount: Unmasked` where the cluster's feature gate allows it.
   Recommendation: out of this issue (the exit is the driver, the
   configuration and the lab, which containerlab runs privileged), a
   handover line, and the honest refusal meanwhile.
10. **MTU.** rfc3032 3.2's parameter is a SHOULD. VPP's mpls-output
    counts `pkts_need_frag` and the core uplink's `mtu` leaf is the
    operator's; a subscriber at 1500 behind two labels needs a core
    link of at least 1508. Candidates: (a) document it in the design
    doc and leave the uplink MTU to the operator, as the IPoE MTU
    comment in ipoe.go already reads; (b) a verifier relating the pool's
    subscriber MTU to the core MTU. Recommendation: (a): the relation
    depends on the core beyond the first hop, which the CP cannot see.
11. **The lab.** v0's suite had one BNG, a P router and a PE, IPoE and
    PPPoE sessions in two VRFs, upstream streams only. Candidates: (a)
    tests/25-l3vpn on the two-UP group of tests/03 with a P router
    between each member and the core PE (so the member pushes a real
    transport label and the P pops it, MPLS-5 and MPLS-14 on the wire),
    one IPoE subscriber in a VRF `customer-a` whose pool rides the
    group with the active and backup policies, the blaster's network
    side in the PE's VRF so bngblaster verifies both directions, the
    VPN families in both IP versions in the configuration with the
    IPv4 pool's forwarding asserted and the IPv6 pool's VPN route
    asserted, a CP-managed switchover both ways with the PE's VRF best
    path following the active, the empty reload delta after each; (b)
    v0's single-BNG shape. Recommendation: (a) (rule 10, the issue's
    exit).

## v0 behavior and audited defects

v0 at bbcf9e0 (all Brandon's code): `protocols.mpls.enabled` created
MPLS table 0 through `mpls_table_add_del` and enabled MPLS on every
OSPF and IS-IS interface it could resolve by name at apply time
(`enabled.go` lines 38 to 66); `platform_labels` was a config value
with a default of 1048575, written by `setPlatformLabels` and again by
the entrypoint with `|| true`; `mpls.tmpl` rendered `interface X / mpls
enable` for every IGP interface; `ldp.tmpl` rendered the LDP process
with every non-passive IGP interface as an LDP interface, the
transport address per family and `label local advertise`; `bgp.tmpl`
rendered the `ipv4 vpn` and `ipv6 vpn` families on the default
instance's neighbours and, per VRF, `rd vpn export`, `rt vpn import`
and `rt vpn export` from the VRF's config and `label vpn export`,
`export vpn`, `import vpn` from the VRF's BGP address family. Suite 25
asserted OSPF, LDP and VPNv4 sessions, the VRF isolation of pools and
loopbacks, the VPN prefix with its RD and RT on the BNG and in the
PE's VRF RIB, `show mpls fib` holding an `unicast-ip4-chain` (the LDP
routes), and a two-label capture on the BNG's core link during
upstream streams.

Defects, which the rewrite must not reproduce:

1. The downstream was never proved: every stream was upstream, and
   the only MPLS FIB assertion was the presence of LDP's routes. With
   linux-cp dropping the VRF-device route (option 2) VPP held no
   entry for the VPN label, so a labelled packet from the core for
   the VRF was dropped; v0's L3VPN forwarded in one direction.
2. MPLS was a global process flag; the interface set was the IGP's,
   so an interface could not carry MPLS without the IGP, nor the IGP
   without MPLS once the flag was on.
3. The LDP interface set was derived from the IGP's non-passive
   interfaces, never configured; a link running the IGP without LDP
   was not expressible.
4. `EnableMPLS` resolved interfaces by name at apply time and skipped
   silently when one did not exist yet; an interface created after
   the flag never had MPLS enabled until the next apply of the flag.
5. The MPLS table was created by the agent beside VPP's own
   on-demand creation in the enable call: two owners of one table.
6. `platform_labels` was written by two places (the handler and the
   entrypoint), each ignoring failure.
7. The VRF's `redistribute connected` exported the VRF gateway
   loopback as a /32 VPN route beside the pool; the design's pool
   advertisement (ADR 0038 point 5) needs no redistribute.
8. The PE's and the P's MPLS sysctls lived in hand-written entrypoints
   per router, so a lab router could silently run without them.

## Oracles and real equipment

- FRR 10.7.1 (the UP image's pin and the lab's core image): the VRF
  label as `<label> dev <vrf> proto bgp` (the experiment above);
  ldpd defaults: liberal retention, downstream unsolicited,
  independent control, hello interval 5 s and hold time 15 s, the
  session keepalive from the Initialization message, GTSM on; the
  IPv4 transport address defaults to the router id when no
  `discovery transport-address` is set; `label vpn export auto` needs
  zebra's label manager (always running here); a VRF's `network` with
  a blackhole static exports as a VPN route with the attributes the
  route map set; the per-VRF label is allocated and installed in the
  kernel when the VRF first exports a route, not at configuration, and
  stays once the route is withdrawn (measured 2026-11-15), so a backup
  member with advertise-when-backup off holds no VPN label until its
  first activation, which is correct: nothing is addressed to it.
- VPP 26.06 linux-cp: every kernel label route installs as NEOS and
  EOS; an IP route's `encap mpls` next hop becomes the path's label
  stack (libnl at or above 3.6, the builder's is 3.7); a next hop on
  an unknown kernel interface drops the path (option 2); the MPLS
  sync writes the tap's `input` only with lcp-sync.
- The kernel (6.8 on the lab host, ADR 0053's hosts): `mpls_router`,
  `mpls_iptunnel` and `mpls_gso` loaded on this host (`lsmod`); the
  host's own namespace has `platform_labels` 0, as every new
  namespace does.
- bngblaster 0.9.30 has no MPLS role here: it is the subscriber and
  the remote network behind the PE's VRF; the labels are the UP's, the
  P's and the PE's.
- containerlab runs the lab's containers privileged, so the UP's and
  the routers' sysctls take; the Kubernetes chart does not (option 9).

## No-lock-in and resilience answers

Rule 9:

1. A second access protocol: nothing here touches a frontend; a PPPoE
   or L2TP session in the VRF rides the VRF's tables and the VRF's
   VPN export exactly as an IPoE session does (v0's suite had both).
2. A second transport: `mpls_enabled` is a property of a core
   interface, independent of what an attachment circuit rides; a
   pseudowire or SR-MPLS transport (the attachment oneofs) shares the
   MPLS table this enables and adds its own entities then.
3. A non-VPP UP: the contract carries a bool on CoreInterface, an
   LdpInstance per UP and the VPN families and leaves on the routing
   entities, nothing of VPP or linux-cp; a UP without `mpls` in its
   Capabilities is refused by name; the linux-cp patch is the VPP
   driver's business.
4. Hardcoded policy: none. Labels are the stack's (`auto`), the
   platform label table is the kernel's maximum, the RD, the route
   targets, the LDP interfaces, the transport address and the MD5
   password are the operator's, and the MTU is the operator's uplink
   leaf (option 10).

Rule 10:

- Projected to backup members: both members are PEs. Each holds the
  VRF instance with its VPN export, its LDP process and its MPLS
  interfaces whatever the group state; the LSPs from the core to each
  member's loopback exist throughout.
- On SGRP state change: the in-place `network P route-map` flip of
  ADR 0038 point 6 changes the local preference of the VPN-IPv4 route
  the member exports, with the member's own label and next hop; the
  core PE's best path for the VRF prefix moves to the new active
  (rfc4760 3: LOCAL_PREF rides the iBGP MP_REACH), and downstream
  traffic arrives at the new active with that member's VPN label,
  popped into the VRF by the mirror's lookup path (option 2). With
  advertise-when-backup off the backup exports nothing for the
  prefix, as in the unicast family. Nothing in LDP changes.
- What survives CP failover: everything; routing lives on the UP (ADR
  0003, ADR 0038 point 1), the labels are FRR's and VPP's.

## Exit

- tests/25-l3vpn on the two-UP group: LDP sessions OPERATIONAL from
  both members to their P routers (`show mpls ldp neighbor json` on
  the UP), the VPN families Established at the core PE, the pool's
  VPN-IPv4 route in the PE's VRF from the active member with the
  active policy's local preference and absent from the backup with
  advertise-when-backup off, the pool absent from every default RIB
  (the UPs' and the PE's), `platform_labels` and the tap's `input`
  set in the member's namespace, VPP's MPLS FIB holding LDP's routes
  and the VPN label with a lookup into the VRF's table, a two-label
  capture on the member's core link upstream and a one-label capture
  toward the member downstream (penultimate hop popping at the P),
  bngblaster's flows verified in both directions, a CP-managed
  switchover to up2 and back with the PE's best path and the flows
  following and the reload delta empty on both members after each.
- Go tests: the renderer's LDP process, VPN families and VRF export
  lines; the driver's MPLS enable as the fewest calls (rule 12), the
  `platform_labels` write and its refusal by name, the capability from
  the namespace; the CP's LDP verifiers (DEFAULT_INSTANCE only, every
  LDP interface mpls-enabled on a UP that runs LDP), the VPN leaves'
  verifiers, the `mpls` gate on the netinst reconciler, and the LDP
  entities placed per UP.
- Suites 01, 03, 10, 20 and 24 green beside 25; `make ci` clean.

## Decisions

Grilled with Brandon on 2026-11-15 through the question tool, three
rounds, fourteen questions, every recommendation taken; recorded as
ADR 0057.

1. ADR 0038 point 5 unchanged; the VPN export is per-instance
   configuration of the VRF's BGP family (option 1a).
2. The egress VPN label through a linux-cp patch in osvbng-vpp mapping
   a kernel MPLS route via a VRF device to a lookup in the VRF's VPP
   table (option 2a).
3. VPNv4 now; the patch installs a VRF-device label as an IPv4 lookup;
   a `route-distinguisher` on an IPV6_UNICAST family is refused by
   name until a VPNv6 issue with its own research note (rfc4659). A
   nibble-dispatching disposition and fixed labels per family were
   rejected for this session.
4. `platform_labels` written by the driver at the first mpls_enabled
   interface, 1048575, the failure refusing the interface by name
   (option 3a).
5. Nothing rendered for zebra's per-interface `mpls enable`; the
   mirror's sync sets the tap's input (option 4a).
6. A per-interface `mpls-enabled` leaf (option 5a).
7. The LDP protocol entry on the default instance with per-UP router
   id and transport interfaces (option 6a).
8. RD and route target lists on the VRF's BGP family, `label vpn
   export auto`, export and import derived from what is set, the VPN
   families on the default instance's neighbours (option 7a).
9. The capability from a writable `platform_labels` in the dataplane
   namespace, gated at the CP (option 8a).
10. The chart out of this issue, a handover line (option 9).
11. MTU documented, the uplink leaf the operator's (option 10a).
12. tests/25-l3vpn on the two-UP group with a P router, both
    directions, a switchover both ways (option 11a).
13. A new ADR (0057), ADR 0038 untouched.
