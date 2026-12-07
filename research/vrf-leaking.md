# Research note: VRF route leaking through the VPN RIB (rfc4364 4.3.5, 4.3.6; FRR 10.7.1)

Written before implementation, per ADR 0024.

- Issue: vbng #416
- Phase 1 step or work package: the routing work package of
  design/v0-parity-plan.md, the leaking half of the L3VPN work ADR
  0057 point 1 began
- Feeds ADRs: a new ADR or an ADR 0057 amendment, written in the
  session from the decisions below: the configuration shape of a leak,
  what the default instance may carry, how a VRF reaches the default
  instance, the mirror of a leaked route, the lab shape

## Question

A subscriber VRF cannot reach the internet in the default instance,
nor another VRF on the same member: `verifyVPN` refuses a
`route-distinguisher` or a route target on the default instance by
name ("the VPN export belongs to a VRF, not the default instance"),
and VRF-to-VRF leaking, which bgpd performs through the VPN RIB
whenever two instances export and import matching route targets, is
neither verified nor proved. The common ISP shape, a customer VRF
whose pools reach the internet in the default instance and are
reached from it, has no configuration today (Brandon, 2026-11-16,
during #403). This note reads rfc4364's distribution rules, measures
FRR 10.7.1's two leaking forms in a container, reads what bgpd and
zebra install for a leaked route and what the kernel does with it,
settles what the VPP mirror must add, and names the lab that proves a
VRF reached from and reaching the default instance and two VRFs
leaking into each other, with the leaked pool following the group
across a switchover.

## Sources read

- rfc4364 (`research/specs/rfc/rfc4364.txt`): 4.3 whole (lines 804 to
  830: routes learned in a VRF are converted to VPN-IPv4 routes and
  exported; BGP chooses the best VPN-IPv4 route and converts the
  chosen ones back into IP routes imported into one or more VRFs),
  4.3.1 whole (lines 832 to 926: every VRF is associated with one or
  more Route Targets; a route associated with target T must be
  distributed to every PE that has a VRF associated with T and is
  eligible for installation in those VRFs; the Export Targets a PE
  attaches and the Import Targets it matches "are distinct, and need
  not be the same"; a route is eligible for a VRF only if some RT of
  the route is one of the VRF's Import Targets; the RTs are BGP
  Extended Communities), 4.3.2 (lines 928 to 1081: the PE's own
  address as the BGP next hop, a label assigned and distributed with
  the route; a PE "UNLESS it is a route reflector ... should not
  install a VPN-IPv4 route unless it has at least one VRF with an
  Import Target identical to one of the route's Route Target
  attributes", lines 1047 to 1053), 4.3.5 whole (lines 1239 to 1263:
  a closed user group is one RT assigned to each VRF as both import
  and export target and to no other VRF; hub and spoke is two RT
  values with the hub exporting "Hub" and importing "Spoke" and the
  spokes the reverse), 4.3.6 whole (lines 1265 to 1275: "It is
  possible to distribute routes from one VRF to another, even if both
  VRFs are in the same PE"; the decision "depends on the Route Target
  attribute that is assigned to the route (or would be assigned if
  the route were distributed by BGP), and the import target of the
  second VRF").
- FRR 10.7.1 documentation (`research/specs/frr/bgp.md`): "L3VPN
  VRFs" (lines 3434 to 3442: VRF labels distributed to VPN SAFI
  neighbors in the default instance; "bgpd also supports inter-VRF
  route leaking"), "VRF Route Leaking" whole (lines 3465 to 3610):
  routes leaked between a unicast VRF RIB and the VPN SAFI RIB of the
  default VRF, "Unicast routes may also be leaked between any VRFs
  (including the unicast RIB of the default BGP instance)", the
  shortcut syntax using the VPN RIB as the intermediary, `import`
  meaning VPN to VRF and `export` VRF to VPN; "Required parameters"
  (lines 3481 to 3496): routes exported "must be augmented by two
  parameters", an RD and an RT list, and "Configuration for these
  exported routes must, at a minimum, specify these two parameters";
  routes imported "are selected according to their RTLISTs" and
  "Configuration for these imported routes must specify an RTLIST to
  be matched"; the shortcut auto-derives RD and RT (line 3512); `rd
  vpn export`, `rt vpn import|export|both`, `label vpn export
  allocation-mode`, `label vpn export (0..1048575)|auto` ("If Zebra
  is not running, or if this command is not configured, automatic
  label assignment will not complete, which will block corresponding
  route export", lines 3570 to 3575), `nexthop vpn export`, `route-map
  vpn import|export`, `import|export vpn`, `import vrf VRFNAME`
  ("This shortcut syntax mode is not compatible with the explicit
  import vpn and export vpn statements for the two VRF's involved. The
  CLI will disallow attempts to configure incompatible leaking
  modes", lines 3600 to 3603), `import vrf route-map`, `bgp retain
  route-target all` (default on, lines 3610 to 3615); "bgp bestpath
  use-imported-attributes" (lines 445 to 451: the best path between
  routes leaked by `import vrf` compares the source VRF's attributes
  by default).
- FRR 10.7.1 at source (the frr-10.7.1 tag, fetched and read
  2026-11-16): bgpd/bgp_mplsvpn.c `vpn_leak_to_vrf_update_onevrf`
  lines 2537 to 2553 ("The nh ifindex may not be defined (when the
  route is imported from the network statement => BGP_ROUTE_STATIC)
  or to the real interface. Rewrite the nh ifindex to VRF's
  interface. Let the kernel to decide with double lookup the real
  next-hop interface when installing the route": when the source VRF
  is not the default and the route is a local VRF's, a `network` or a
  redistributed route, the next hop interface becomes
  `if_get_vrf_loopback(src_vrf->vrf_id)`), lines 2555 to 2578 (the
  original next hop kept as the leaked route's next hop, in the
  source VRF), lines 1147 to 1175 (`leak_update_nexthop_valid`: the
  next hop is invalid while the source VRF does not exist or its
  loopback is down), lines 1972 to 1980 and 2059 to 2066 (the route's
  own RTs are stripped only under `import vrf`'s
  BGP_CONFIG_VRF_TO_VRF_EXPORT; under the explicit form the export RT
  list is merged with what the route carries), lines 2016 to 2023
  (export skipped "waiting for a valid export rt list" when no RT
  results), lines 3229 to 3256 (`vpn_leak_vrf_to_vrf`'s auto RD
  `form_auto_rd(router_id, vrf_rd_id)`, the same value as the auto
  RT, and the label set to BGP_PREVENT_VRF_2_VRF_LEAK);
  bgpd/bgp_route.c lines 2487 to 2497 (`subgroup_announce_check`: a
  VPN route carrying the BGP_PREVENT_VRF_2_VRF_LEAK label is never
  announced, "the RT and RD created are locally significant and
  globally useless"); bgpd/bgp_vty.c lines 10653 to 10667 ("Please
  unconfigure import vrf commands before using vpn commands" and the
  inverse); lib/if.c lines 665 to 675 (`if_get_vrf_loopback`: the
  first loopback interface of the VRF, the VRF device of a kernel
  VRF, `lo` of the default).
- The Linux kernel VRF document (`research/specs/linux/vrf.md`):
  setup lines 79 to 96 (a VRF device bound to a table; "An l3mdev FIB
  rule directs lookups to the table associated with the device";
  additional VRF routes added to the table) and "Route Lookup for a
  VRF" lines 357 to 372 (`ip route get vrf NAME`). The leaked route's
  behaviour, a route in one table whose output device is another
  VRF's device being resolved by a second lookup in that device's
  table, is what FRR's comment above relies on and what the rig below
  measured (a ping across it answered, `ip route get` naming the
  device).
- VPP 26.06 (`/usr/include/vnet/fib/fib_types.h` of the installed
  headers, the builder's tree): `FIB_ROUTE_PATH_DEAG` (line 395, "A
  path that resolves via another table"), `frp_fib_index` (line 562),
  the CLI's `ip4-lookup-in-table` and `ip6-lookup-in-table` forms of
  the same path (line 636); osvbng-vpp patch 0005 (`vpp/patches/
  0005-linux-cp-mpls-route-via-vrf-device.patch`): the VRF link
  record, the kernel asked once for a device it never heard of, the
  MPLS branch of `lcp_router_route_path_parse` resolving a VRF-device
  next hop, and the first iteration of the same patch (the previous
  session's work tree, 2026-11-15) which installed the label route as
  a `FIB_ROUTE_PATH_DEAG` path into the VRF's IPv4 table before the
  demux replaced it: the DEAG path is a shape linux-cp has already
  carried. research/mpls-l3vpn.md "Oracles": linux-cp keeps a route
  path only when the next hop's ifindex resolves to a paired
  interface or a sub-interface it made, and drops the route with "no
  paths" otherwise, which is where an IP route via a VRF device dies
  today.
- TR-459 (`research/specs/tr-459.md`): 4.4.7 (lines 2248 to 2267: the
  DBNG-UP advertises the SGRP prefixes of its active logical port
  "according to the relevant policy"; both states' actions installed
  irrespective of the current state), the rows MPLS-19 and V6VPN-11
  of the earlier notes: the pool's advertisement follows the group
  in every family; a leaked copy carries the same attributes.
- ADR 0038 point 5 (the pool as `network P route-map <policy>` over a
  blackhole static, the group flip rewriting that line in place),
  ADR 0057 point 1 and its amendments (the VPN export per family, the
  RD and targets as VRF properties, `verifyVPN`'s refusal of the
  default instance), design/routing.md "MPLS, LDP and L3VPN".

## Requirement ledger

Status set by the implementation PR (vbng #416, the new lab suite).
"n/a" rows name the layer that implements the requirement below this
code (bgpd, zebra, the kernel).

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LEAK-1 | Every VRF is associated with one or more Route Targets; a route is eligible for a VRF only if some RT of the route is one of the VRF's Import Targets; the Export Targets and Import Targets are distinct sets that need not be the same | rfc4364 4.3.1 | done | TestVerifyVpnLeaves, TestRenderVpnExportLines; tests/31 "The Pools Of customer-a Leak Into The Active Member's Default Instance Via The VRF Device" |
| LEAK-2 | A PE that is not a route reflector should not install a VPN-IPv4 route unless at least one of its VRFs has an Import Target among the route's RTs | rfc4364 4.3.2 | n/a | bgpd's `bgp retain route-target all`, on by default, keeps every VPN route; the member holds the routes it imports and the rest costs memory alone; nothing of ours |
| LEAK-3 | Routes can be distributed from one VRF to another in the same PE; the decision depends on the RT assigned to the route, or that would be assigned were it distributed by BGP, and the import target of the second VRF | rfc4364 4.3.6 | done | tests/31 "customer-a And customer-b Leak Into Each Other", "A customer-b Subscriber Reaches A customer-a Subscriber Across The VRFs" |
| LEAK-4 | A closed user group is one RT as both the import and the export target of each of its VRFs and of no other VRF; a VRF whose targets no other instance imports leaks nothing | rfc4364 4.3.5 | done | tests/31 "The Default Instance Holds Nothing Of customer-b And customer-b No Default Route", "customer-b's Sessions Reach No Network Side" |
| LEAK-5 | Hub and spoke is built from two RT values, each side exporting one and importing the other; an asymmetric leak (a VRF reaching another that does not reach it) is the same mechanism | rfc4364 4.3.5 | done | tests/31 "The Default Instance Holds Nothing Of customer-b And customer-b No Default Route" (customer-b sees customer-a and not the internet) |
| LEAK-6 | Routes exported from a unicast instance to the VPN RIB must carry an RD and an RT list, both configured; routes imported from the VPN RIB are selected by their RT list and need only the import RT list configured | FRR bgp.md "Required parameters", lines 3481 to 3496; measured (an export without the RD exports nothing, an import without an RD imports) | done | TestVerifyVpnLeaves (an import target without the RD accepted on a VRF and on the default instance, an export target without it refused), TestRenderVpnExportLines (the import-only lines); tests/31 "Configuration Commits Over gNMI" |
| LEAK-7 | The shortcut `import vrf` and the explicit `import vpn` and `export vpn` are incompatible on the instances involved: a VRF exported to the core's VPN peers cannot also be leaked by the shortcut | FRR bgp.md lines 3600 to 3603; bgp_vty.c 10653 to 10667; measured | done | TestRenderVpnExportLines (the explicit lines alone, no import vrf); tests/31 "The Rendered Configuration Is What FRR Runs" |
| LEAK-8 | A route leaked from a VRF that is a `network` statement or a redistributed route is installed in the importing table via the source VRF's device, for the kernel to resolve by a second lookup in the device's table; the dataplane mirror must resolve such a route the same way, in the VRF's table of the route's family | bgp_mplsvpn.c 2537 to 2553; vrf.md; measured (`192.168.123.0/24 dev cust-a proto bgp` in the default and in the other VRF's table, both families) | done | osvbng-vpp patch 0005 (the IP branch); tests/31 "VPP Holds The Leaked Pools As Lookups Into The VRF's Tables", "Traffic Flows Both Ways In Both Families Between customer-a And The Internet" |
| LEAK-9 | A route leaked from the default instance into a VRF keeps its own next hop, resolved in the default instance, an interface of the default instance as its output device; the mirror needs nothing beyond a paired next hop | bgp_mplsvpn.c 2545 (the rewrite excludes `VRF_DEFAULT`); measured (`default via 172.31.200.20 dev eth0` in the VRF's table, both families) | done | tests/31 "The Default Instance's Routes Leak Into customer-a Via The Core Interface" |
| LEAK-10 | The default instance's export to the VPN RIB without a `label vpn export` line carries implicit null (label 3); a remote VRF importing it installs a plain route via the member over the transport LSP, and the member's kernel installs no label route for the default instance | measured (s6, s9 below): `label=3` at the member and the PE, the PE's VRF table `default via <member> dev eth0` with no encap | done | TestRenderVpnExportLines (the default instance without the label line); tests/31 "The PE Sees The Default Instance's Export As Implicit Null" |
| LEAK-11 | A leaked route carries the attributes of its source, so the pool's local preference set by the group's policy reaches the default instance's unicast peers and the other member's default instance through the VPN RIB: the leaked pool prefix follows the group across a switchover | TR-459 4.4.7, R-135; rfc4760 3; measured (LocPrf 200 on the leaked copy, s5) | done | tests/31 "The PE Routes Pool A To The Active Member With The Active Policy", "The Backup Member's Default Instance Reaches The Pools Through The Active", "The PE Follows The Switchover To up2", "And Back To up1" |
| LEAK-12 | A leaked route carries its source's weight (32768 for a `network` or a redistributed route) and best path compares the ultimate source, so a member's own default route leaked into its VRF beats the same prefix exported by another member and received through a reflector; the VRF's internet path on each member is its own | bgp_route.c `bgp_path_info_cmp` (weight, then the local route check on the ultimate path); measured (weight 32768 on the leaked copy of a `network` and of a redistributed static, s5, s9) | done | tests/31 "Each Member's VRF Leaves By Its Own Default", "The PE Follows The Switchover To up2" |
| LEAK-13 | A route a member imported from the VPN peers into an instance is advertised to that instance's unicast peers like its own leak and with the attributes the exporter set, so a reflector that hands the backup the active's export makes the backup re-advertise the pool with the active's preference; the member's unicast export policy must deny routes whose source is the default instance (bgpd's `match source-vrf`, the leaked route's source instance, `default` for a remote import) | bgp_routemap.c 10.7.1 `route_match_vrl_source_vrf` lines 1485 to 1507; measured (tests/31's first run, s11) | done | TestPolicySourceInstanceIsNamedForBgpd, TestRenderLabGolden, TestVerifiersRefuse; tests/31 "The PE Routes Pool A To The Active Member With The Active Policy" (one path), "The PE Follows The Switchover To up2", "And Back To up1" |

## Options the spec leaves open, and the choice

The measurements the options cite are in "Oracles and real equipment"
(the rig, scenarios s1 to s10).

1. **The leaking form.** FRR offers two: explicit targets on every
   instance (the VRF's `rd vpn export`, `rt vpn import|export`,
   `export vpn`, `import vpn` of ADR 0057 point 1, now legal on the
   default instance too), and the shortcut `import vrf NAME` with the
   RD and RT auto-derived. The shortcut is incompatible with the
   explicit form on the instances involved (LEAK-7): a VRF that is a
   real L3VPN, exported to the core PE with the operator's RD and
   target, cannot also be leaked by `import vrf` (s3: bgpd refused
   cust-a's `rd vpn export` with "Please unconfigure import vrf
   commands before using vpn commands" and the core lost the VRF's
   export entirely). The ISP shape is exactly that VRF, so the
   shortcut is foreclosed for it; the shortcut's one advantage, that
   its routes never leave the box (bgp_route.c 2487 to 2497), is an
   accident of its sentinel label. Choice (1a): **the explicit form
   alone**: the three leaves of ADR 0057 point 1 (`route-
   distinguisher`, `import-route-target`, `export-route-target`) on
   any instance's family, the default instance included; no `import-
   network-instance` leaf, no `import vrf` rendered. Two VRFs leak
   into each other by importing each other's export target; a VRF
   reaches the default instance and is reached from it by the same
   leaves on the default instance's family. Rejected (1b): an
   `import-network-instance` leaf-list rendered as `import vrf`; two
   shapes for one mechanism, one of which cannot be used on the VRF
   the issue is for.
2. **What the verifier admits.** Today a route target without the RD
   is refused on every instance ("export and import need a route-
   distinguisher") and any of the three on the default instance is
   refused by name. FRR's rules (LEAK-6, measured): an export needs
   the RD and an export target (s7: the default instance with targets
   and no RD exported nothing, and the VRF imported nothing from it);
   an import needs the import target alone (s8: the default instance
   with `rt vpn import` and `import vpn` and no RD imported the pool).
   Choice (2a): **an export target needs the route-distinguisher on
   the same family; an import target does not; the default instance
   is admitted on the same terms as a VRF**. The default instance's
   RD is the operator's (an AS:nn no VRF uses). Rejected (2b): keep
   requiring the RD with an import target: a default instance that
   only receives the pools (the pools reach the internet, the VRF's
   own path out being something else) would carry an RD it exports
   nothing under.
3. **How a VRF reaches the default instance.** (3a) The default
   instance exports: `rd vpn export` and `rt vpn export` on its
   family, the VRF importing that target; whatever the default
   instance's BGP RIB holds for the family is leaked, a default route
   from the core or a member's own static or IGP default brought in by
   the existing `redistribute` leaf. Measured s1, s5, s9: the leaked
   default lands in the VRF's kernel table as `default via <next hop>
   dev <core interface>`, a next hop of the default instance on a
   paired interface, which linux-cp mirrors as it mirrors any route
   (LEAK-9). (3b) A static route in the VRF whose next hop is resolved
   in the default instance (FRR's `nexthop-vrf default`), a new
   `next-hop-network-instance` leaf on the static route, keyed by UP
   since #403. (3c) Both. Choice (3a): **the default instance's
   export, no new leaf**; a member whose default route is its own
   (the per-UP static the list already keys, or the IGP's) carries it
   into BGP by `redistribute STATIC` or the IGP's identifier on the
   default instance's family, as any route is carried into BGP; the
   leaked copy keeps weight 32768 and its local origin (LEAK-12), so
   each member's VRF leaves by that member's own default even when a
   reflector delivers the other member's. (3b) is a static into
   another instance, a leaf that nothing else needs yet; it is the
   note's named alternative if an operator wants a VRF's default
   without any BGP in the default instance.
4. **The label line on the default instance.** `vpnExportLines`
   writes `label vpn export auto` for a VRF (ADR 0057 point 1): zebra
   allocates a label and installs `<label> dev <vrf>`, which the demux
   of patch 0005 pops into the VRF's tables. On the default instance
   the same line installs `<label> dev lo` (s5: `18 dev lo`, `19 dev
   lo`), a label route via a device that is neither a VRF nor a paired
   interface, which linux-cp drops, so a remote VRF importing the
   default instance's target would address a label VPP cannot pop.
   Without the line the export carries implicit null (label 3) and a
   remote VRF installs it as a plain route via the member (s9: the
   PE's VRF table `default via 172.31.200.10 dev eth0`, no encap; with
   a transport LSP in front, the P pops the transport label and the
   member receives IP in its default table natively); the member's
   kernel installs no label route (LEAK-10). Choice (4a): **no label
   line on the default instance**: implicit null is what "pop
   everything and look up in the default table" is in MPLS, and the
   mirror needs nothing. Rejected (4b): the line as on a VRF plus a
   `lo` to table 0 mapping in the patch; a label allocated for a table
   the core already reaches unlabelled.
5. **The mirror of a leaked route.** The leaked pool arrives in the
   importing table as an IP route whose only output device is the
   source VRF's device (LEAK-8). linux-cp drops it ("no paths"), as it
   dropped the VRF-device label route before patch 0005. Choice (5a):
   **patch 0005 gains the IP branch**: in
   `lcp_router_route_path_parse`, a next hop that resolves to no VPP
   interface and names a VRF device (the record the label branch
   keeps, or the kernel asked once) becomes a `FIB_ROUTE_PATH_DEAG`
   path with `frp_fib_index` the VRF's VPP table of the route's own
   family (`lcp_router_table_k2f`, `fib_table_find`), IPv4 and IPv6
   alike, in the add and the delete (the same parse, so the path
   removal matches). This is VPP's `via ip4-lookup-in-table N`, one
   `lookup-ip4-dst` or `lookup-ip6-dst` node per packet into the
   leaked table, the dataplane's own inter-table mechanism and the
   kernel's double lookup made explicit; the session's /32 or /128 in
   the VRF's table (bng_ipoe's `fib_table_entry_special_dpo_add`) is
   what the second lookup finds. The patch stays one unit for the
   gerrit proposal; its header gains the IP case. Rejected (5b): the
   agent installing the leaked routes into VPP itself from a dump of
   the kernel (a second mirror, ADR 0038 point 10); (5c) a `nexthop-
   vrf` static written by the CP beside the leak so the kernel route
   has a real next hop (the pool's routes are the sessions' DPOs in
   the VRF's VPP table, which no next hop in the default table can
   name).
6. **The lab.** A new suite on tests/25's shape (the two-UP group, the
   P, the PE, LDP and the VPN families): VRF `customer-a` with
   dual-stack IPoE subscribers, its pools exported to the core PE
   with RD and target 65000:100 as in tests/25 and imported by the
   default instance; the default instance exporting with RD 65000:1
   and target 65000:1, imported by customer-a; a second VRF
   `customer-b` with its own subscribers, exporting 65000:101,
   importing 65000:100, and imported by customer-a, nothing of it
   reaching the default instance (LEAK-4, LEAK-5: customer-b sees
   customer-a and not the internet; the default instance never holds
   pool B; customer-b never holds the default route, since an imported
   route is not re-exported, s10). The "internet" is the PE's default
   instance: the blaster's network side on a PE interface in the
   default VRF, advertised to the members in ipv4 and ipv6 unicast
   with a default route, the members advertising the leaked pool A to
   the PE in unicast with the group's local preference; the P an
   iBGP unicast client of the PE so it forwards the unlabelled IP of
   this path (the pools and the blaster's network are BGP routes, not
   the IGP's). The PE is a route reflector for the members
   (`route-reflector-client`), so each member's default instance
   receives the other's VPN export and the backup member's default
   instance holds the pool through the active member (LEAK-11), while
   each member's VRF holds its own default (LEAK-12). The leaked pool
   in VPP as a lookup into the VRF's table (LEAK-8), the VRF's default
   via the core interface (LEAK-9), the PE seeing label 3 on the
   default instance's export (LEAK-10), flows both ways in both
   families between customer-a's subscribers and the blaster's network
   in the default instance, a packet from a customer-b subscriber to a
   customer-a subscriber's address forwarded across the two VRFs, the
   switchover both ways with the PE's unicast best path and the
   backup member's default-instance path following the group, the
   reload delta empty on both members after each. tests/25 stays what
   it is. Rejected: extending tests/25 (its VRF stays a pure L3VPN,
   which the leaking suite must show is unchanged beside a leaked
   one); a single-member shape (rule 10).

## v0 behavior and audited defects

v0 (osvbng at the last v0 commit the parity plan audits) had no
leaking of its own: a VRF reached the internet by a default route
written into the VRF beside NAT in the operator's core, or by `import
vrf` lines written by hand into frr.conf outside the yaml, which the
agent's next render removed. Nothing was proved in a suite. The
defects this rewrite must not reproduce: (1) hand-written frr.conf
lines outside the model; (2) the shortcut form, whose RD and RT are
derived from the router-id and a per-instance counter, different on
every member and silently different after a restart that renumbers
the instances, so a leak's identity was never the operator's and
never portable (rule 5 in spirit: nothing node-local names a leak);
(3) a VRF's internet default as a static with a hardcoded next hop in
the yaml, invented inline where the design had no leak (rule 8a).

## Oracles and real equipment

FRR 10.7.1 (the UP image's pin and the lab's core image), measured
2026-11-16 in two `quay.io/frrouting/frr:10.7.1` containers on one
docker network with IPv6 (`fd00:aa::/64`), a member `m` with VRFs
`cust-a` (table 100, a dummy `lo-a` 192.168.123.1/24 and
2001:db8:a::1/64, the pool as `network` over a blackhole static) and
`cust-b` (table 101, 192.168.124.1/24), and a PE peering iBGP with it
in ipv4 and ipv6 unicast (advertising a default route) and the VPN
families; the kernel 6.8 of the lab host. The rig's files are the
session's (`daemons`, `m-head.conf`, `pe.conf`, `s1.conf` to
`s10.conf`, `run.sh`, `show.sh`); each scenario restarts the member
on its own frr.conf and captures bgpd's, zebra's and the kernel's
view.

- s1, explicit targets on every instance (the default instance `rd
  vpn export 65000:1`, `rt vpn import 65000:100 65000:101`, `rt vpn
  export 65000:1`, `label vpn export auto`, `export vpn`, `import
  vpn`; cust-a and cust-b with their own RD and target, each
  importing the other's and the default's): every table holds every
  prefix. bgpd's unicast RIB of the default instance: `192.168.123.0/
  24 0.0.0.0@2<` (the leaked pool, next hop self in VRF id 2, weight
  32768); cust-a's: `0.0.0.0/0 172.31.200.20@0<` (the default
  instance's route with its next hop in VRF id 0) and `192.168.124.0/
  24 0.0.0.0@3<`. zebra: `B>* 192.168.123.0/24 [20/0] is directly
  connected, cust-a (vrf cust-a)` in the default and in cust-b; `B>*
  0.0.0.0/0 [200/0] via 172.31.200.20, eth0 (vrf default)` in each
  VRF. The kernel: `192.168.123.0/24 nhid 19 dev cust-a proto bgp
  metric 20` in the main table and in table 101; `default nhid 22 via
  172.31.200.20 dev eth0 proto bgp metric 20` in tables 100 and 101.
  A ping from the default VRF to 192.168.123.1 answered (`ip route
  get 192.168.123.5`: `dev cust-a src 192.168.123.1`); a ping from
  cust-a to the PE answered (`ip route get 8.8.8.8 vrf cust-a`: `via
  172.31.200.20 dev eth0 table 100`). The PE's VPN table: the default
  instance's `0.0.0.0/0` under RD 65000:1 with `EC{65000:1}
  label=18`, the pools under their RDs; the PE's unicast table: both
  pools from the member (the default instance advertises what it
  imported).
- s2, the shortcut everywhere (`import vrf cust-a` and `import vrf
  cust-b` on the default instance, `import vrf default` and the other
  VRF on each VRF, no RD or RT written): the same RIBs and kernel
  routes; the VPN RIB shows RD `172.31.200.10:1`, `172.31.200.10:2`,
  `172.31.200.10:3` (router-id and the instance's counter), the RT
  the same value, `label=VRF2VRF`; the PE's VPN table empty (nothing
  announced), its unicast table holding the pools as before.
- s3, the mixed form (cust-a with the explicit export to the PE, the
  default instance with `import vrf cust-a`): vtysh refused cust-a's
  `rd vpn export`, `rt vpn both`, `export vpn`, `import vpn` ("%
  error: Please unconfigure import vrf commands before using vpn
  commands", reproduced on the running daemon with `import vrf cust-b`
  under an explicit default instance: "% error: Please unconfigure vpn
  to vrf commands before using import vrf commands"); the running
  configuration of cust-a kept only `network` and `import vrf
  default`, the PE's VPN table was empty: the VRF's L3VPN export was
  lost.
- s4, cust-a with `redistribute static` instead of `network`: the
  pool did not reach bgpd at all, since the blackhole static is
  shadowed by the connected route of the gateway address
  (`C>* 192.168.123.0/24 is directly connected, lo-a` selected, `S
  192.168.123.0/24 [1/0] unreachable (blackhole)` not), the same
  shape the UP's unnumbered loopback gives a VRF; the `network` line
  of ADR 0038 point 5 is what leaks, and what the group flips.
- s5, dual stack with the pool's `route-map pref` (local preference
  200) and the member's own static defaults redistributed: the leaked
  pool in the default instance carries `LocPrf 200` and weight 32768;
  the IPv6 pool leaks the same way (`2001:db8:a::/64 nhid 28 dev
  cust-a proto bgp` in the main table; `default nhid 32 via fe80::42:
  acff:fe1f:c814 dev eth0 proto bgp` in table 100, the link-local next
  hop of the PE's IPv6 session); ping and ping6 across both
  directions answered. The kernel's label table: `16 dev cust-a`, `17
  dev cust-a` (the VRF's two families), `18 dev lo`, `19 dev lo` (the
  default instance's two families under `label vpn export auto`).
  The redistributed static defaults were shadowed by the container's
  kernel default and did not leak; the PE's iBGP default did.
- s6, the default instance without `label vpn export auto`: the leak
  unchanged; the export carries `label=3` at the member and the PE;
  no `dev lo` label route in the kernel.
- s7, the default instance without `rd vpn export`: no export (the
  VPN RIB holds only cust-a's pool), cust-a imports nothing from the
  default instance; the pool still leaks into the default instance.
- s8, the default instance with `rt vpn import 65000:100` and `import
  vpn` alone: the pool leaks in (`192.168.123.0/24 nhid 27 dev
  cust-a`), the default instance exports nothing, the VPN RIB holds
  cust-a's pool alone.
- s9, LDP between the two containers (loopbacks `10.254.0.10/32` and
  `10.254.0.20/32` by statics, the sessions from the loopbacks, the
  default instance exporting with no label line, the PE with a VRF
  `cust-i` importing 65000:1): the PE's VRF installs the member's
  default route as `B> 0.0.0.0/0 [200/0] via 10.254.0.10 (vrf
  default) (recursive), label implicit-null` and the kernel's table 50
  as `default nhid 22 via 172.31.200.10 dev eth0 proto bgp` with no
  encapsulation, beside the pool `192.168.123.0/24 nhid 24 encap mpls
  144 via 172.31.200.10 dev eth0`. The member's redistributed static
  to the PE's loopback leaked with weight 32768 and origin incomplete.
- s10, cust-b importing cust-a's target only: cust-b holds pool A and
  not the default route cust-a imported; an imported route is not
  re-exported.
- s11 (after tests/31's first run, which showed the backup member
  re-advertising in unicast what the reflector handed it of the
  active's export, LEAK-13): the PE's cust-i exporting 10.50.0.0/24
  with RT 65000:50 over LDP, m's default instance importing 65000:100
  (its local leak) and 65000:50 (a remote import), and `neighbor
  10.254.0.20 route-map leak-out out` with `route-map leak-out deny
  10 / match source-vrf default` and `permit 20`: m's unicast RIB
  holds both (`Imported from 65000:50:10.50.0.0/24 ... vrf default(0)`
  and `Imported from 65000:100:192.168.123.0/24 ... vrf cust-a(3)`),
  and advertises the pool and its own redistributed static alone;
  10.50.0.0/24 stays home. bgp_routemap.c at 10.7.1
  `route_match_vrl_source_vrf` (lines 1485 to 1507): the match is the
  name of the VRF of `path->extra->vrfleak->bgp_orig`, no match for a
  path that was not leaked.
- The kernel: a route whose output device is a VRF device is
  resolved by a second lookup in that device's table, in both
  families (the pings of s1 and s5); zebra writes such a route with
  the device as RTA_OIF alone, so linux-cp reads an ifindex that
  resolves to no VPP interface.
- VPP 26.06 linux-cp with patch 0005: a label route via a VRF device
  is the demux; an IP route via one is still "no paths" (option 5).
  `lookup_dpo` nodes `lookup-ip4-dst` and `lookup-ip6-dst` exist per
  table and a DEAG path resolves to one (research/vpnv6.md, VPP read
  at source).
- bngblaster 0.9.30: the subscribers in both VRFs and the network
  side in the PE's default instance; session traffic in both
  families as tests/25 uses it. A stream from one session to another
  session's address is a raw stream the blaster sends but cannot
  verify: its receive side accepts a raw stream only when the frame's
  destination MAC is the stream's own session's (bbl_stream.c
  `bbl_stream_rx`, the `memcmp(session->client_mac, eth->dst)` guard,
  read at the 0.9.30 source after tests/31's first run showed 0 of 6
  verified), so a capture on the member's access port is the proof of
  the VRF-to-VRF forward.

## No-lock-in and resilience answers

Rule 9:

1. A second access protocol: nothing here touches a frontend; a PPPoE
   or L2TP subscriber's prefix in a leaked VRF is a `network` line
   leaked by the same targets and found by the same second lookup.
2. A second transport: the leak is BGP's and the mirror's; the leaked
   route names a VRF device, whatever carries the VRF's traffic in
   from the core. A VXLAN or pseudowire attachment lands sessions in
   the same VRF table the lookup reads.
3. A non-VPP UP: the contract carries the three leaves per family on
   any instance and nothing of VPP; a UP whose dataplane is the
   kernel resolves the leaked route natively (the double lookup); a
   UP with another dataplane mirrors a VRF-device route as its own
   inter-table lookup.
4. Hardcoded policy: none. Every RD and target is the operator's,
   including the default instance's; what the default instance leaks
   is what its BGP RIB holds, by the operator's `redistribute` and
   peers; no `import vrf` with derived identities; no label on the
   default instance because MPLS has a word for it.

Rule 10:

- Projected to backup members: the leaves are per instance and family,
  rendered on every UP of the process; both members leak. The leaked
  pool's local preference is the group policy's on each member (LEAK-
  11), so the backup's default instance advertises the pool with the
  backup policy and, through the reflector, prefers the active's path
  (the labelled route to the active's VRF, popped by the demux there);
  the backup's VRF holds its own default route (LEAK-12).
- On SGRP state change: the in-place `network` flip changes the local
  preference of the pool in the VRF, in the VPN RIB and in the default
  instance's unicast RIB at once; the PE's unicast best path and each
  member's default-instance best path move to the new active; the
  VRF's default route does not move.
- What survives CP failover: everything; the leaked routes, the
  lookups and the labels live on the UP in bgpd, zebra and VPP.

## Exit

- A new suite, tests/31-vrf-leaking (option 6): the leaked pool in
  each member's default instance as `dev customer-a` in the kernel and
  a lookup into the VRF's tables in VPP, both families (LEAK-8); the
  VRF's default route via the core interface (LEAK-9); the PE seeing
  the default instance's export with label 3 (LEAK-10) and the pool in
  its unicast table with the active policy's preference (LEAK-11); the
  default instance holding no route of customer-b and customer-b no
  default route (LEAK-4, LEAK-5, s10); flows both ways in both
  families between customer-a's subscribers and the blaster's network
  in the default instance; a customer-b subscriber reaching a
  customer-a subscriber across the two VRFs (LEAK-3); the switchover
  both ways with the PE's unicast best path and the backup member's
  default-instance path following the group and each member's VRF
  keeping its own default (LEAK-11, LEAK-12); the reload delta empty
  on both members after each change.
- Go tests: `verifyVPN` admitting the default instance's leaves,
  admitting an import target without the RD and refusing an export
  target without it (LEAK-6), refusing nothing else new; the renderer
  writing the default instance's lines without `label vpn export
  auto` and an import-only family's `rt vpn import` and `import vpn`
  without `rd vpn export` (LEAK-10, LEAK-6); the golden lab render.
- osvbng-vpp: patch 0005's IP branch (LEAK-8), proved by the suite
  alone since osvbng-vpp CI never builds VPP.
- Suites 25, 03 and 21 green on the same images; `make ci` clean.

## Decisions

Grilled with Brandon on 2026-11-16 through the question tool, two
rounds, eight questions, every recommendation taken; recorded as ADR
0058.

1. The explicit form alone: the three leaves of ADR 0057 point 1 on
   any instance's family, the default instance included; no
   `import-network-instance` leaf, no `import vrf` (option 1a).
2. An export target needs the route-distinguisher on the same family,
   an import target does not; the default instance is admitted on the
   same terms as a VRF (option 2a).
3. A VRF reaches the default instance by the default instance's
   export, a member's own default brought into BGP by the existing
   redistribute leaf; no `next-hop-network-instance` static leaf
   (option 3a).
4. No label line on the default instance; its export is implicit null
   (option 4a).
5. patch 0005 gains the IP branch, an IP route via a VRF device as a
   DEAG path into the VRF's table of the route's family (option 5a).
6. A new ADR 0058, not an ADR 0057 amendment.
7. tests/31-vrf-leaking with the reflector and customer-b, tests/25
   unchanged (option 6).
8. The VRF-to-VRF forward proved by a blaster stream between sessions,
   a capture on the access bridge as the fallback (the capture it is:
   the blaster's receive side accepts a raw stream on its own
   session's MAC alone, measured at source).

Decided on 2026-11-16 after tests/31's first run, Brandon through the
question tool, the recommendation taken (the ADR 0058 amendment):

9. A `match-source-network-instance` policy condition (bgpd's `match
   source-vrf`, the default instance named `default`), the operator's
   export policy on the core peers' unicast families denying the
   routes imported from the VPN peers, so a member never
   re-advertises what a reflector handed it of the other member's
   export (LEAK-13, s11).
