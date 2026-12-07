# Research note: VPNv6, the egress VPN label's family (rfc4659, rfc3032 2.2)

Written before implementation, per ADR 0024.

- Issue: vbng #403
- Phase 1 step or work package: the VPNv6 half of ADR 0057 (points 2
  and 3), the routing work package of design/v0-parity-plan.md
- Feeds ADRs: an ADR 0057 amendment (or a new ADR) written in the
  session from the decisions below: the family signal of the egress
  VPN label and where it lives, the lab shape

## Question

A `route-distinguisher` on an IPV6_UNICAST family is refused by name
("VPNv6 is not implemented (ADR 0057 point 3)", internal/cp/routing
`verifyVPN`), so a subscriber VRF exports its IPv4 pool to the VPN
family and its IPv6 pools to nothing: a dual-stack subscriber in an
L3VPN reaches the core over the label switched path in IPv4 alone. The
cause is in the egress mirror: bgpd allocates one VPN label per
address family and zebra installs both as the same kernel route shape
(`<label> dev <vrf>`), the kernel picks the payload's family from the
IP version nibble when it pops, VPP's MPLS disposition carries one
fixed payload protocol per label, and osvbng-vpp's linux-cp patch 0005
installs every VRF-device label as an IPv4 lookup. This note reads
rfc4659, settles what the UP must do as an IPv6 VPN PE, measures the
candidates for the family signal, and names the lab that proves both
families on the two-UP group.

## Sources read

- rfc4659 (`research/specs/rfc/rfc4659.txt`, fetched 2026-11-15): 1
  (a site may be IPv4 and IPv6 capable; the same logical interface may
  carry both, "in which case a per-packet lookup at the Version field
  of the IP packet header determines the IP version", lines 130 to
  132), 2 (the VPN-IPv6 address family, a 24-octet quantity of an
  8-octet RD and a 16-octet IPv6 address; the same RD MAY be used for
  both families or a different one, lines 249 to 251), 3.1 (the iBGP
  connections MAY be over IPv4 or IPv6), 3.2 (the advertising PE MUST
  assign and distribute MPLS labels with the IPv6 VPN routes; AFI 2
  and SAFI 128 MUST be set; the NLRI is an RD followed by an IPv6
  prefix, lines 289 to 306), 3.2.1 (the next hop's encoding follows
  the transport the speaker requests), 3.2.1.2 (IPv4 transport: a
  VPN-IPv6 next hop with a zero RD and an IPv4-mapped IPv6 address
  carrying the speaker's IPv4 address, which must be routable by the
  other speaker, lines 404 to 414), 3.3 (route targets as in rfc4364),
  3.4 (the capability for AFI 2 SAFI 128 MUST be negotiated, lines 426
  to 430), 4 (the ingress PE MUST tunnel the data to the egress PE the
  next hop names; with a mapped next hop it MUST use IPv4 tunnelling
  unless configured otherwise; with MPLS LSPs the ingress PE MUST push
  the LSP tunnel label directly on the labelled packet, with the
  embedded IPv4 address determining the tunnel label; all systems MUST
  support LDP-established LSPs, lines 432 to 536), 5 (link-local
  addresses are never advertised to remote PEs; global and unique
  local addresses are, lines 538 to 570), 14 (AFI 2 and SAFI 128 as
  registered).
- rfc3032 (`rfc3032.txt`): 2.2 "Determining the Network Layer
  Protocol" whole (lines 271 to 322): the label stack carries no
  field naming the network layer protocol; when the last label is
  popped the LSR must identify it from the label's value, "possibly
  along with the contents of the network layer header itself"; a label
  must therefore be used ONLY for one network layer protocol, or ONLY
  for a set of protocols whose packets "can be distinguished by
  inspection of the network layer header"; a packet whose protocol
  cannot be identified when it cannot be forwarded MUST be silently
  discarded.
- rfc4364 (`rfc4364.txt`): 5 (the egress label names the VRF or the
  route; the egress PE's choice of algorithm "is entirely at the
  discretion of the egress PE, and is otherwise transparent", lines
  1009 to 1017; LDP MUST be supported for the tunnel, lines 1028 to
  1040), the rows MPLS-13 and MPLS-14 of research/mpls-l3vpn.md.
- rfc4760 (`rfc4760.txt`): 8 (each speaker MUST advertise the
  AFI/SAFI capability to exchange that family, line 463), the row
  MPLS-17.
- TR-459 (`research/specs/tr-459.md`): 4.4.7 and R-135, the row
  MPLS-19: the pool's advertisement follows the group, in every family.
- The kernel's MPLS forwarding at v6.8 (net/mpls/af_mpls.c, read
  2026-11-15 from the v6.8 tag; not copied into the corpus, GPL): a
  route's `rt_payload_type` is set only from the route config
  (`rtm_to_route_config` never sets `rc_payload_type`, so every
  netlink-added route is MPT_UNSPEC); `mpls_egress` lines 289 to 291:
  "payload_type = rt->rt_payload_type; if (payload_type == MPT_UNSPEC)
  payload_type = ip_hdr(skb)->version", then the IPv4 branch rewrites
  the TTL and checksum and the IPv6 branch the hop limit; the only
  routes with a fixed payload type are the kernel's own explicit-null
  entries (lines 2544 and 2558). The kernel's "pop and look up in the
  VRF" is a per-packet nibble dispatch, for every route zebra installs.
- FRR 10.7.1 at source (the frr-10.7.1 tag, read 2026-11-15):
  zebra/zapi_msg.c `zread_vrf_label` (lines 3337 to 3412): the AFI
  bgpd sends is read, the label is installed with `mpls_lsp_install
  (def_zvrf, ltype, nlabel, 1, &out_label /* implicit null */,
  NEXTHOP_TYPE_IFINDEX, NULL, ifp->ifindex)` for either family, and the
  AFI is kept only to know which family's label to uninstall; the
  scrubber loop (lines 3380 to 3395) skips the uninstall when the other
  family holds the same label, so zebra anticipates one label for
  both. zebra/rt_netlink.c `_netlink_route_build_singlepath` (lines
  2192 to 2208): an IFINDEX next hop is encoded as RTA_OIF alone, no
  RTA_VIA, so the netlink message carries no family; lines 57 to 61 and
  `is_route_v4_over_v6`: an IPv6 route with an IPv4 gateway is encoded
  with RTA_VIA of family AF_INET (the ingress side of VPNv6 over an
  IPv4 core). bgpd/bgp_mplsvpn.c `vpn_leak_from_vrf_get_per_nexthop_
  label` (lines 1666 to 1773): in `allocation-mode per-nexthop` a
  prefix with a blackhole or ECMP next hop (lines 1745 to 1758) and a
  `network` prefix via an interface (lines 1761 to 1767) fall back to
  the per-VRF label; `vpn_leak_from_vrf_update` (lines 2097 to 2103):
  the label is `bgp_mplsvpn_get_vpn_label(&from_bgp->vpn_policy[afi])`,
  one per address family. bgpd/bgp_updgrp_packet.c lines 530 to 540:
  an unspecified VPNv6 next hop on an IPv4 session is written as the
  IPv4-mapped IPv6 address of the session's IPv4 next hop (rfc4659
  3.2.1.2). FRR docs (`research/specs/frr/bgp.md` lines 3563 to 3575):
  `label vpn export allocation-mode per-vrf|per-nexthop` ("one label
  is used for all prefixes from the VRF" by default), `label vpn export
  (0..1048575)|auto`.
- VPP v26.06 at source (the osvbng-vpp builder's work volume, read
  2026-11-15): `src/vnet/mpls/mpls_lookup.c` lines 155 to 171 and 282
  to 301 (the EOS lookup takes the load balance's bucket, saves the
  entry's TTL and EXP into `vnet_buffer(b)->mpls`, pops the label by
  advancing the buffer, and goes to the bucket DPO's next node);
  `src/vnet/dpo/mpls_disposition.c` whole (one `mdd_payload_proto` per
  object; four nodes, `ip4-` and `ip6-mpls-label-disposition-pipe` and
  `-uniform`, each `sibling_of` its family's `ip4-input` or `ip6-input`
  so that `ip4_input_check_x1` and `ip6_input_check_x1` can set the
  error next; the uniform nodes copy the MPLS TTL into the IP header;
  the node then goes to its one child `mdd_dpo`); `src/vnet/fib/
  fib_entry_src.c` lines 284 to 298 and 343 to 360 (an EOS MPLS
  entry's chain is the path's forwarding for the prefix's
  `fp_payload_proto` with `fib_path_stack_mpls_disp(path, payload_
  proto, FIB_MPLS_LSP_MODE_PIPE, ...)` on top: pipe mode for a plain
  label route, so the VPN label's pop leaves the IP TTL as the ingress
  sent it); `src/vnet/fib/fib_path.c` lines 1334 to 1337 (a
  FIB_ROUTE_PATH_DEAG path), 2083 to 2112 (a DEAG path resolves to a
  `lookup_dpo` of the path's `fp_nh_proto` in `fp_tbl_id`), 2355 to
  2405 (`fib_path_stack_mpls_disp`: a disposition is stacked for
  ATTACHED_NEXT_HOP and DEAG paths and for NO other path type, so an
  EXCLUSIVE path's DPO receives the popped packet straight from
  mpls-lookup), 2555 to 2560 (an EXCLUSIVE path contributes its DPO as
  given), 1344 to 1346 and 1455 (FIB_ROUTE_PATH_EXCLUSIVE with
  `rpath->dpo`); `src/vnet/dpo/lookup_dpo.c` (`lookup-ip4-dst` and
  `lookup-ip6-dst` nodes per table, a lookup DPO locking its table
  while it lives); `src/vnet/dpo/dpo.c` `dpo_register_new_type` (a
  plugin may register a DPO type with its node per protocol; the
  `dpo_stack` edge from a parent type's node to a child's node is made
  at stack time); `src/plugins/linux-cp/lcp_router.c` as patched by
  osvbng-vpp 0005 (the VRF-device label as a DEAG path with `frp_proto
  = DPO_PROTO_IP4`, EOS alone), and lines 1277 to 1283 (a next hop's
  `via` of either family becomes the path's `frp_addr` and
  `frp_proto`, so an IPv6 route via an IPv4 gateway with an MPLS encap
  is a path VPP's FIB already resolves: the ingress half of VPNv6
  needs no patch).
- The Linux kernel's IPv6 route configuration at v6.8 (net/ipv6/route.c
  `rtm_to_fib6_config`, read 2026-11-16 from the v6.8 tag): "IPv6 does
  not support RTA_VIA attribute", the refusal of any IPv6 route whose
  gateway is of another family; measured on the lab host as `Error:
  IPv6 does not support RTA_VIA attribute` for `ip -6 route add ...
  encap mpls 16/81 via inet 10.100.1.2`.
- FRR 10.7.1 bgpd/bgp_packet.c lines 2229 to 2243 (read 2026-11-16):
  when an IPv6 family is negotiated and the peer's `nexthop.v6_global`
  is unspecified and zebra did not advertise `v6_with_v4_nexthops`,
  "No local IPv6 address, and zebra does not support V6 routing with v4
  nexthops, BGP routing for V6 will not work" and a Cease notification
  for the whole session; zebra/main.c line 491: the flag is zebra's
  `--v6-with-v4-nexthops` ("Underlying dataplane supports v6 routes
  with v4 nexthops"), an assertion about the dataplane, not a feature
  of the kernel.
- FRR upstream issues found 2026-11-16 after the lab had shown both
  facts (read on GitHub, not in the corpus): FRRouting/frr #24032
  (open, 2026-10-28, "zebra does not install 6PE and 6VPE routes in
  the Linux kernel": the IPv4-mapped next hop resolves to an IPv4
  gateway, which the kernel refuses for an IPv6 route; first reported
  as #21031 against 10.5.1 and closed unfixed) and #24034 (open,
  2026-10-28, "bgpd: VPNv6 and 6PE routes get an unreachable IPv6
  nexthop when the update-source also has an IPv6 address": bgpd
  writes the update-source's global IPv6 address as the VPNv6 next hop
  on an IPv4 session, the general fix #15368 having been reverted in
  #16615). The second is the behaviour the IPv6 transport here relies
  on, and it is correct for an IPv6 LSP (rfc4659 3.2.1.1); a future
  FRR that writes the mapped form on an IPv4 session would need the
  VPN sessions over IPv6 or `nexthop vpn export <ipv6 loopback>`
  rendered per member (handoff).
- FRR 10.7.1 bgpd/bgp_labelpool.c (read 2026-11-16 after tests/25 lost
  the IPv4 pool's export in one run of four, with bgpd's label pool and
  leak debugging on): `lp_cbq_docallback` looks the instance up by the
  request's `vrf_id` and, finding none, releases the label and drops
  the request; `bgp_lp_get` on a request already in the ledger returns
  without queueing again. A `router bgp vrf X` created before zebra
  has announced X's device (bgpd logs "vrf_id not set") asks for its
  VPN labels with the VRF id unknown; the family whose only route was
  processed before the instance bound never asks again, the family
  with a later route event asks again and is served. The UP side fix
  is the renderer waiting for the VRF device (design/routing.md).
- The Go code as it stands: `internal/cp/routing/routing.go`
  `verifyVPN` (the refusal), `internal/routing/frr/render.go`
  `vpnExportLines` (called per family; the IPv6 family's lines render
  today for a VRF the verifier never admits), `renderBgp`'s family
  loop (`ipv6 vpn` among the four families on the default instance's
  peers, `familyOrder`), `internal/dataplane/vpp/entities.go` lines
  561 to 566 (a VRF gets its IPv4 and IPv6 VPP tables at creation,
  both named for the contract id), `context/design/routing.md` "MPLS,
  LDP and L3VPN".
- bngblaster 0.9.30 (`~/osvbng-dev/bngblaster/docs`, the pinned
  release): `configuration/interfaces_network` (`address-ipv6`,
  `gateway-ipv6`, the gateway resolved by ND, `gateway-resolve-wait`),
  `configuration/session_traffic` (`ipv6-pps` and `ipv6pd-pps`:
  bidirectional traffic between the network interface and every
  session's IA_NA address and delegated prefix; `ipv6-label` sends the
  downstream labelled, unused here: the labels are the PE's), the
  shape tests/03 already runs (network `eth2` with
  `2001:db8:ffff::2/64` and gateway `::1`, `dhcpv6` with `ia-na` and
  `ia-pd`, `ipoe: {ipv6: true}`). bngblaster has no VRF notion; the
  network interface sits in the PE's VRF because the PE's `eth2`
  does.
- osvbng v0 at bbcf9e0 (`templates/frr/bgp.tmpl` lines 142 to 205 and
  295 to 305, `tests/25-l3vpn/`), as audited in research/mpls-l3vpn.md.

## Requirement ledger

Status set by the implementation PR (vbng #403's PR, tests/25-l3vpn). "n/a" rows name the layer that
implements the requirement below this code. MPLS-13, MPLS-14,
MPLS-17 and MPLS-19 of research/mpls-l3vpn.md cover the IPv6 family
as they cover IPv4 and gain their IPv6 evidence in the same PR.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| V6VPN-1 | The advertising PE MUST assign and distribute MPLS labels with the IPv6 VPN routes; AFI MUST be 2 and SAFI 128; the NLRI is an 8-octet RD followed by the IPv6 prefix | rfc4659 3.2 | done | TestRenderVpnExport, TestRenderLabGolden; tests/25 "The IPv6 Pools Are VPN-IPv6 Routes With The IPv6 Loopback Next Hop" |
| V6VPN-2 | The same RD MAY be used for the IPv4 and the IPv6 advertisements of a site, or a different one | rfc4659 2 | done | TestVerifyVpnLeaves, TestRenderLabGolden; tests/25 (the same RD in both families) |
| V6VPN-3 | A speaker requesting IPv4 transport SHALL advertise a VPN-IPv6 next hop with a zero RD and the IPv4-mapped IPv6 address of its IPv4 address, routable by the other speaker | rfc4659 3.2.1.2 | n/a | IPv4 transport is not taken: the kernel refuses an IPv6 route via an IPv4 gateway (net/ipv6/route.c), measured 2026-11-16, so the mapped next hop could never reach the mirror |
| V6VPN-4 | Two PEs MUST negotiate the capability for AFI 2 SAFI 128 to exchange labelled IPv6 VPN NLRIs | rfc4659 3.4; rfc4760 8 | done | TestRenderVpnFamilies, TestRenderLabGolden; tests/25 "The VPN Families Are Established From Both Members" |
| V6VPN-5 | The ingress PE MUST tunnel IPv6 VPN data to the egress PE the next hop names; with an IPv4-mapped next hop it MUST use IPv4 tunnelling; with MPLS LSPs it MUST push the LSP label directly on the labelled packet, the embedded IPv4 address determining the tunnel label | rfc4659 4 | done | tests/25 "The Members Hold The IPv6 Transport Labels In VPP", "The Members Import The PE's VRF Networks", "Traffic Flows Both Ways In Both Families" (bgpd, the IPv6 LSP, linux-cp's mirror of the labelled IPv6 route) |
| V6VPN-6 | All systems MUST support tunnelling over LDP-established LSPs | rfc4659 4; rfc4364 5 | done | tests/25 "LDP Sessions Are Operational On Both Members", "Traffic Flows Both Ways In Both Families" |
| V6VPN-7 | When the last label is popped the LSR must identify the network layer protocol from the label's value, possibly with the network layer header; a label is used ONLY for one protocol or ONLY for a set of protocols distinguishable by inspection of the header | rfc3032 2.2 | done | tests/25 "VPP Holds Each VPN Label As A Demux Into Both Families' Tables", "The Demux Counts Both Families And Drops Nothing" (osvbng-vpp 0005, lcp_mpls_vrf.c) |
| V6VPN-8 | A packet whose network layer protocol cannot be identified MUST be silently discarded | rfc3032 2.2 | done | tests/25 "The Demux Counts Both Families And Drops Nothing" (the version counter at zero; the drop next of lcp_mpls_vrf.c) |
| V6VPN-9 | Link-local addresses are never advertised to remote PEs; global and unique local addresses are | rfc4659 5 | n/a | bgpd advertises the VRF's unicast RIB; no link-local prefix exists to export |
| V6VPN-10 | The egress PE that receives a packet with the label it advertised pops it and forwards by the IPv6 VPN context the label names | rfc4659 3.2; rfc4364 5 | done | tests/25 "VPP Holds Each VPN Label As A Demux Into Both Families' Tables", "Traffic Flows Both Ways In Both Families" |
| V6VPN-11 | A speaker requesting IPv6 transport SHALL advertise a VPN-IPv6 next hop with a zero RD and its global IPv6 address | rfc4659 3.2.1.1 | done | tests/25 "The IPv6 Pools Are VPN-IPv6 Routes With The IPv6 Loopback Next Hop", "The Core PE Follows The Switchover To up2" (bgpd's next hop self from the update-source's IPv6 address) |
| V6VPN-12 | When the next hop is not IPv4-mapped the ingress PE MUST use IPv6 tunnelling; with MPLS LSPs it MUST push the LSP label directly on the labelled packet | rfc4659 4 | done | tests/25 "The Members Hold The IPv6 Transport Labels In VPP", "Traffic Flows Both Ways In Both Families" (the IPv6 LSP by LDP's IPv6 family, rfc7552) |

## Options the spec leaves open, and the choice

Each option is put to the grill; the recommendation is stated with
its reason. The first two are the decision the issue names.

1. **The family signal of the egress VPN label.** The facts, measured
   on 2026-11-15 (FRR 10.7.1, the image the lab's core runs and the
   release the UP image pins, a VRF `cust` with a `network` in each
   family, `label vpn export auto`, `rd vpn export` and `rt vpn both`
   in both): bgpd allocates label 80 for the IPv4 family and 81 for
   the IPv6 family; `ip -d -f mpls route` shows `unicast 80 dev cust
   proto bgp scope global` and `unicast 81 dev cust proto bgp scope
   global`, nothing else on either; `show mpls table` shows both with
   next hop `cust` and no outbound label; `show bgp ipv4 vpn` carries
   10.9.9.0/24 with label 80 and `show bgp ipv6 vpn` 2001:db8:9::/64
   with label 81. The kernel pops either and dispatches on the version
   nibble (af_mpls.c). Candidates:
   (a) **the nibble**: the mirror installs a VRF-device label as a
   lookup in the VRF's table of the payload's family, decided per
   packet from the IP version nibble after the pop, as the kernel does
   for the same route. rfc3032 2.2 allows it in so many words (a label
   used for a set of protocols "distinguishable by inspection of the
   network layer header"), rfc4659 1 names the per-packet Version
   lookup for a dual-stack interface, and rfc4364 5 leaves the egress
   algorithm to the egress PE. The mirror stays what it is: one kernel
   route, one VPP entry, no knowledge of bgpd's allocation. A packet
   whose nibble is neither 4 nor 6 is dropped with a counter (V6VPN-8).
   (b) **a per-family signal from the routing daemon**: none exists.
   zebra reads the AFI and installs both labels identically
   (zapi_msg.c 3337 to 3412), the netlink message carries RTA_OIF and
   no family (rt_netlink.c 2192 to 2208), and the kernel has no
   attribute for a route's payload type (af_mpls.c). A signal would be
   a zebra and kernel change, which is not ours to make and would not
   reach the pinned release.
   (c) **`label vpn export allocation-mode per-nexthop`**: measured
   with both families: the labels stayed 80 and 81 and the kernel
   routes unchanged, because a `network` prefix with its blackhole
   static (ADR 0038 point 5) falls back to the per-VRF label
   (bgp_mplsvpn.c 1745 to 1767); a per-next-hop label would carry a
   `via` with a family, but no subscriber prefix we advertise has one.
   (d) **one label for both families** (Juniper's `vrf-table-label`
   shape, which zebra's scrubber loop anticipates): measured: `label
   vpn export 1000` in both families from boot leaves the IPv6 family
   unexported ("Unable to assign Label Chunk 1000 - 1000 to bgp
   instance 0", the label manager hands a label to one requester) and
   `auto` never allocates one label twice. Not available on 10.7.1,
   and it would still need (a) to forward.
   (e) **a fixed label per family programmed by the driver**: rejected
   by ADR 0057 point 2 and unchanged.
   Recommendation: (a). It is what the kernel does with the identical
   route, the specs allow it by name, nothing in FRR or the kernel
   offers (b), and (c) and (d) do not apply to the prefix shape ADR
   0038 point 5 fixed. The two labels a VRF holds are each dispatched
   by nibble; an IPv6 packet arriving under the IPv4 family's label
   is forwarded by the IPv6 table as the kernel would forward it, and
   the standards do not forbid it (rfc3032 2.2's second clause).
2. **Where the nibble dispatch lives.** mpls-lookup pops the label,
   saves TTL and EXP, and hands the packet to the EOS entry's bucket
   DPO; VPP's disposition node is per family and the FIB stacks one
   for every DEAG path (fib_entry_src.c 343 to 360). Candidates:
   (a) **a demux DPO in the linux-cp patch**: the patch registers a
   DPO type of its own (`dpo_register_new_type`, as the plugins that
   own a DPO do) with one graph node whose only work is to read the
   first byte of the popped packet and hand it to one of two children,
   VPP's own `ip4-` or `ip6-mpls-label-disposition-pipe` object over
   a `lookup-ip4-dst` or `lookup-ip6-dst` DPO in the VRF's table of
   that family (the two VPP tables every VRF has, entities.go 561 to
   566), a drop DPO where a family's table is absent; the VRF-device
   route becomes an EXCLUSIVE path carrying this DPO (fib_path.c 2555
   to 2560), so the FIB stacks no per-family disposition of its own
   (2393 to 2405). Every input check, TTL and EXP rule stays VPP's
   (the existing nodes run after the demux); the node adds one graph
   dispatch per labelled packet into a VRF, a byte compare on a header
   the next node reads anyway, and two error counters (the two
   families' packets as a third pair of counters for the operator, an
   unknown version dropped). The MPLS FIB prints the entry through the
   DPO's format function (the lab's assertion). Written as C in the
   plugin under the osvbng-vpp guide, measured in the lab as the
   dispatch node's Clocks/Packet beside the disposition node's,
   recorded in the design doc.
   (b) **a dual disposition node in VPP core**: a core patch to
   `mpls_disposition.c` giving the disposition object a second child
   and a node that runs the IPv4 or IPv6 input check by nibble, so no
   extra node runs. The node cannot be `sibling_of` both `ip4-input`
   and `ip6-input`, whose next indices the inline checks write, so one
   family's error nexts must be translated by hand in hot-path code,
   and the object every MPLS packet in VPP dereferences grows; a core
   change on top of the plugin patch, with a core reviewer upstream.
   (c) **a generic version-demux DPO in VPP core** (`src/vnet/dpo`):
   (a)'s object as a core facility. The same hot path as (a) with a
   second upstream surface for one user.
   Recommendation: (a). The fewest moving parts (rule 1): nothing of
   VPP core changes, the plugin patch grows by one DPO and its node,
   the patch stays one unit for the gerrit proposal (what the kernel
   does with the route, the plugin now does in full), and the
   per-packet cost is a graph dispatch the lab measures. If the
   measurement shows the node above the disposition node's own cost,
   (b) is the next step and the ADR says so; nothing in (a)
   forecloses it.
3. **The RD per family.** rfc4659 2 allows the same or a different RD
   for the IPv6 advertisements; the YANG already carries the
   `route-distinguisher` leaf per address family (ADR 0057 point 1),
   and FRR takes it per family. Candidates: (a) keep the per-family
   leaf, no relation verified between the two families' values;
   (b) require them equal; (c) a VRF-level RD. Recommendation: (a):
   the standard's MAY is the operator's, and (b) and (c) would take it
   away for no current need.
4. **The transport for VPN-IPv6.** The lab's core and every deployment
   this plan covers run IPv4 LSPs by LDP (ADR 0057 point 6; ldpd's
   IPv6 family is not configured). bgpd on an IPv4 session writes the
   VPNv6 next hop as the IPv4-mapped address of its IPv4 next hop
   (bgp_updgrp_packet.c 530 to 540, rfc4659 3.2.1.2) and the ingress
   PE resolves it over the IPv4 LSP (rfc4659 4). Candidates: (a) IPv4
   transport, nothing rendered: the `ipv6 vpn` family on the default
   instance's IPv4 peers is the whole configuration; (b) an IPv6 LSP
   by ldpd's IPv6 family and IPv6 peering. Recommendation: (a). (b) is
   a later LDP leaf (`ipv6-transport-interface` exists; the IPv6
   address family of the LDP tree too) and changes nothing here.
   **Corrected 2026-11-16, from the first lab run.** (a) cannot work
   through the kernel mirror: bgpd ceases the session without an IPv6
   address on the update-source unless zebra asserts
   `--v6-with-v4-nexthops`, and with the flag the imported VPN-IPv6
   route with the mapped next hop is refused by the kernel ("IPv6 does
   not support RTA_VIA attribute"), so it never reaches linux-cp. (b)
   is what ships: IPv6 on the loopback and uplink, LDP's IPv6 family
   with `dual-stack-prefer-ipv4` (one TCPv4 session carrying both
   families' FECs, rfc7552), the VPN-IPv6 next hop the member's IPv6
   loopback (rfc4659 3.2.1.1). Measured on the live lab: the PE and
   the member install with the IPv6 LSP's label under the VPN label,
   VPP mirrors `encap mpls 20/81 via 2001:db8:ffff:1::2`, and all
   eighteen flows verify. A verifier refuses IPV6_VPN on a neighbor
   whose update-source has no IPv6 address. The IPv6 routes to the
   loopbacks are per-member statics (OSPFv3 has no YANG), which needs
   the static-route list keyed by user-plane and prefix, decided
   2026-10-23 for the first session that needs it.
5. **The ingress half.** bgpd installs the imported VPN-IPv6 route in
   the VRF as an IPv6 route whose next hop is the IPv4 LSP endpoint
   with the label stack (`is_route_v4_over_v6`, RTA_VIA AF_INET);
   linux-cp turns a `via` of either family into the path's next hop
   with its own protocol (lcp_router.c 1277 to 1283) and VPP's FIB
   stacks the IPv6 imposition on the IPv4 adjacency. By source; the
   lab is the proof (the upstream flows). No candidate: if the lab
   contradicts the source reading, that is a second patch and a
   handover line, not a design choice.
   **Measured 2026-11-16:** the source reading of the IPv4 via was
   right for linux-cp and wrong for the kernel above it; with the IPv6
   transport the imported route is an IPv6 route via an IPv6 gateway
   with the label stack, installed and mirrored.
6. **The lab.** Candidates: (a) tests/25-l3vpn gains the IPv6 pool and
   the PD pool of the VRF (both pools are prefixes of the family, the
   second proves the export carries every prefix of the family, as
   tests/03 does in unicast), the `ipv6 vpn` family on the members'
   peer group and on the PE, the PE's VRF interface with an IPv6
   address and the blaster's network side with `address-ipv6` and
   `gateway-ipv6`, `dhcpv6` with IA_NA and IA_PD and `ipoe: {ipv6:
   true}` as tests/03, `ipv6-pps` and `ipv6pd-pps` flows beside
   `ipv4-pps` so bngblaster verifies six flows per session; the
   assertions: both families Established at the PE, the IPv6 pool and
   the PD pool as VPN-IPv6 routes under the VRF's RD with the active
   member's label and local preference, the IPv4-mapped next hop in
   the PE's view, two labels per VRF in each member's MPLS FIB each
   printed as the demux with both families' tables, the dispatch
   node's counters moving for both families, flows both ways in all
   three, a switchover both ways with the PE's best path in both
   families following; (b) a separate suite for VPNv6. Recommendation:
   (a) (rule 10; one suite is one proof of the dual-stack PE).
7. **The verifier.** Candidates: (a) `verifyVPN` admits the
   route-distinguisher on IPV6_UNICAST and keeps every other rule
   (VRF only, targets need the RD, the VPN families on the default
   instance's peers); (b) a further verifier requiring a VRF that
   exports IPv6 to hold an IPv6 pool. Recommendation: (a): a VRF may
   export IPv6 routes that are not pools (a loopback, an imported
   network), and the IPv4 side has no such rule.

## v0 behavior and audited defects

v0 at bbcf9e0 rendered `address-family ipv6 vpn` beside `ipv4 vpn` on
the default instance's neighbours and, per VRF, the IPv6 family's `rd
vpn export`, `rt vpn import|export`, `label vpn export auto`, `export
vpn` and `import vpn` from the same yaml as the IPv4 family's
(`bgp.tmpl` lines 142 to 205 and 295 to 305). Its suite 25 streamed
IPv4 upstream only; the IPv6 half was never proved and could not have
forwarded in either direction, since linux-cp dropped every VRF-device
label route (research/mpls-l3vpn.md defect 1). Defects the rewrite
must not reproduce:

1. The IPv6 VPN family was rendered and never proved: a configuration
   that said VPNv6 and a dataplane that dropped it. Here the refusal
   stands until the lab passes in both directions.
2. The two families shared one set of leaves in the yaml, so a VRF
   could not export one family alone; the YANG keeps the RD and
   targets per family (ADR 0057 point 1).

## Oracles and real equipment

- FRR 10.7.1: one VPN label per address family under `label vpn
  export auto`, both installed as `<label> dev <vrf>` with no family
  (measured, option 1); `allocation-mode per-nexthop` leaves a
  `network` prefix on the per-VRF label; the same explicit label in
  two families fails in the label manager; the VPNv6 next hop on an
  IPv4 session is the IPv4-mapped address (source); the imported
  VPN-IPv6 route is installed as an IPv6 route via an IPv4 gateway
  with labels (source, `is_route_v4_over_v6`).
- The kernel (6.8): every netlink-added label route dispatches on the
  version nibble at egress; the explicit-null labels alone carry a
  fixed family.
- VPP 26.06: an EOS entry carries one payload protocol; the
  disposition is stacked for DEAG and ATTACHED_NEXT_HOP paths only; an
  EXCLUSIVE path's DPO receives the popped packet with the TTL and EXP
  saved in the buffer metadata; a plugin may register a DPO type; a
  `via` of the other family on an IP route is already a path.
- bngblaster 0.9.30: `ipv6-pps` and `ipv6pd-pps` are bidirectional
  flows between the network interface and the sessions' NA and PD
  prefixes; the network interface's IPv6 gateway is resolved by ND
  before sessions start (`gateway-resolve-wait`); no MPLS role here.
- containerlab runs the lab's containers privileged; the PE's VRF
  needs `net.ipv6.conf.all.forwarding` (tests/lib/frr-core.sh sets
  it) and an IPv6 address on the VRF interface.

## No-lock-in and resilience answers

Rule 9:

1. A second access protocol: nothing here touches a frontend; a PPPoE
   or L2TP subscriber's IPv6 prefixes in the VRF are exported by the
   same lines and popped by the same demux.
2. A second transport: the demux is a property of a label route via a
   VRF device, whatever carries the label to the UP; an SR-MPLS or
   pseudowire transport shares the MPLS table and adds nothing here.
   An IPv6 LSP transport (option 4b) is an LDP leaf, not a change to
   the demux.
3. A non-VPP UP: the contract carries the RD and targets per family
   and the VPN families on the peers, nothing of VPP; a UP whose
   dataplane pops by nibble natively (the kernel) needs no demux; the
   demux is the VPP driver's business inside the linux-cp patch.
4. Hardcoded policy: none. The labels are FRR's (`auto`), the RD per
   family is the operator's, the family of a packet is the packet's.
   The drop of an unidentifiable payload is rfc3032 2.2's MUST.

Rule 10:

- Projected to backup members: both members are PEs; each exports the
  VRF's IPv6 pools with the group's policies as it exports the IPv4
  pool (MPLS-19), each holds its own labels per family, and each
  member's demux pops into its own VRF tables.
- On SGRP state change: the in-place `network` flip changes the local
  preference of the IPv6 pools' VPN-IPv6 routes as of the IPv4 pool's;
  the core PE's best path in both families moves to the new active,
  whose labels the downstream then carries; the switchover is one
  event in both families, since one route-map line per prefix flips.
- What survives CP failover: everything; the routes, labels and the
  demux objects live on the UP.

## Exit

- tests/25-l3vpn gaining: the `ipv6 vpn` family Established from both
  members at the PE; the IPv6 pool and the PD pool as VPN-IPv6 routes
  with the VRF's RD, RT and the active member's label at the PE
  (V6VPN-1, V6VPN-2, V6VPN-4, MPLS-19) and absent from the backup with
  advertise-when-backup off; the PE's best path next hop the
  active member's IPv6 loopback (V6VPN-11); the
  blaster's IPv6 network imported into each member's VRF IPv6 table
  with the PE's label over the IPv6 LSP (V6VPN-5, V6VPN-6, V6VPN-12); each
  member's MPLS FIB holding the VRF's labels as the demux into both
  families' tables (V6VPN-7, V6VPN-10); the dispatch node's IPv4 and
  IPv6 counters moving and the unknown counter at zero (V6VPN-8);
  IPv4, IPv6 and IPv6PD flows verified both ways; a switchover both
  ways with the PE's best path following in both families and the
  reload delta empty on both members; the dispatch node's
  Clocks/Packet read from `show runtime` beside the disposition
  node's and recorded in the design doc.
- Go tests: `verifyVPN` admitting the IPv6 family's RD and refusing
  the other combinations as before; the renderer's IPv6 export lines
  and the `ipv6 vpn` family on the peers (the existing golden tests
  extended).
- Suites 25, 03 and 21 green; `make ci` clean.

## Decisions

Grilled with Brandon on 2026-11-15 through the question tool, two
rounds, eight questions, every recommendation taken; recorded as the
ADR 0057 amendment of the same date.

1. The family signal is the payload's version nibble, read after the
   pop, as the kernel reads it for the identical route (option 1a).
2. The dispatch is a demux DPO registered by the linux-cp patch, its
   two children VPP's own per-family disposition and lookup objects
   in the VRF's tables, the VRF-device route an EXCLUSIVE path; its
   Clocks/Packet measured in the lab beside the disposition node's
   and recorded in the design doc; a core node is the next step only
   if that number says so (option 2a).
3. Recorded as an ADR 0057 amendment, not a new ADR.
4. tests/25 gains the IPv6 pool and the PD pool in the VRF, six flows
   per session, the switchover both ways in both families (option 6a).
5. The route-distinguisher stays a per-family leaf with no relation
   verified between the families (option 3a).
6. IPv4 transport; nothing rendered beyond the `ipv6 vpn` family on
   the default instance's peers (option 4a); the ingress half is proved
   by the lab (option 5).
7. A payload whose version nibble is neither 4 nor 6 is dropped with
   its own counter (V6VPN-8).
8. The verifier lifts the IPv6 refusal and adds no rule (option 7a).

Corrected on 2026-11-16 after the first lab run, Brandon through the
question tool, every recommendation taken (the second ADR 0057
amendment): item 6 is reversed, the transport is an IPv6 LSP by LDP's
IPv6 family with `dual-stack-prefer-ipv4`, the VPN-IPv6 next hop the
member's IPv6 loopback (option 4b as corrected above); item 8 gains
one rule, IPV6_VPN on a neighbor whose update-source carries no IPv6
address is refused by name; the static-route list is keyed by
user-plane and prefix so each member holds its own IPv6 route to the
PE's loopback.
