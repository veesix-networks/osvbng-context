# ADR 0058 - VRF route leaking through the VPN RIB: the explicit targets on any instance, the default instance exporting unlabelled, a leaked route mirrored as a lookup

- Status: Accepted (2026-11-16, Brandon, grilled in two rounds of
  eight questions on research/vrf-leaking.md; every recommendation
  taken)
- Date: 2026-11-16
- Deciders: Brandon

## Context

A subscriber VRF cannot reach the internet in the default instance,
nor another VRF on the same member: `verifyVPN` refuses a
`route-distinguisher` or a route target on the default instance by
name, and VRF-to-VRF leaking is neither verified nor proved. The
common ISP shape, a customer VRF whose pools reach the internet in
the default instance and are reached from it, has no configuration
(vbng #416, raised during #403).

What the sources fix (research/vrf-leaking.md, LEAK-1 to LEAK-12):
every VRF has import and export targets, distinct sets that need not
be the same, and a route is eligible for a VRF when some target of
the route is one of the VRF's import targets (rfc4364 4.3.1); routes
may be distributed from one VRF to another in the same PE by the same
decision, the route's target against the second VRF's import target
(4.3.6); a closed user group and a hub-and-spoke topology are target
assignments (4.3.5). bgpd leaks between any two instances, the
default included, through the VPN RIB of the default instance (FRR
bgp.md "VRF Route Leaking"); an export needs an RD and an export
target, an import needs the import target alone; the shortcut `import
vrf` derives an RD and an RT from the router-id, marks its routes
with a sentinel label so they never leave the box, and is refused
together with the explicit form on the instances involved.

What was measured (2026-11-16, FRR 10.7.1 in containers, ten
scenarios): with explicit targets on the default instance every table
holds every prefix in both families; the leaked pool is installed in
the importing table via the source VRF's device (`192.168.123.0/24
dev cust-a proto bgp`, bgp_mplsvpn.c rewriting the next hop interface
of a `network` or redistributed route to the VRF's loopback for the
kernel's double lookup), which linux-cp drops with "no paths"; the
default instance's route leaked into a VRF keeps its own next hop on
the core interface; the leaked copy carries the source's local
preference and weight; the shortcut on the default instance cost the
VRF its L3VPN export; `redistribute static` of the pool's blackhole
is shadowed by the connected route of the gateway address, so the
`network` line of ADR 0038 point 5 is what leaks; the default
instance's export without `label vpn export auto` is implicit null
and a remote VRF installs it as a plain route via the member over
LDP, while with the line zebra installs `<label> dev lo`, a device the
mirror cannot resolve; an imported route is not re-exported.

v0 had no leaking: hand-written `import vrf` lines outside the yaml
that the next render removed, and VRF defaults with hardcoded next
hops.

## Decision

**A leak is the explicit form on any instance: the three leaves of
ADR 0057 point 1 on the BGP family of a VRF or of the default
instance, an export needing the RD and an import not; the default
instance exports without a label line, so its routes reach a remote
VRF unlabelled; a leaked route via a VRF device is mirrored into VPP
as a lookup in that VRF's table of the route's family by the IP
branch of osvbng-vpp's patch 0005; the lab is a new suite with a
reflector and a second VRF.**

1. **The leaves.** `route-distinguisher`, `import-route-target` and
   `export-route-target` on the BGP address family of any network
   instance, the default instance included (rfc4364 4.3.1, 4.3.6).
   Two VRFs leak into each other by importing each other's export
   target; a VRF reaches the default instance by importing the
   default instance's export target and is reached from it by the
   default instance importing the VRF's. No `import-network-instance`
   leaf and no `import vrf` rendered: the shortcut is incompatible
   with a VRF's L3VPN export, the one VRF this is for, and its derived
   identities differ per member and after a restart.
2. **The verifier.** An `export-route-target` needs the
   `route-distinguisher` on the same family (bgpd exports nothing
   without it, measured); an `import-route-target` alone is legal
   (measured); the default instance is admitted on the same terms as
   a VRF, its RD the operator's. The refusals by name of the default
   instance and of an import target without the RD are removed;
   nothing else changes in `verifyVPN`.
3. **The VRF's way out.** The default instance's export: `rd vpn
   export` and `rt vpn export` on its family, the VRF importing that
   target; whatever the default instance's BGP RIB holds for the
   family is leaked. A member whose default route is its own (the
   per-UP static the list keys since #403, or the IGP's) carries it
   into BGP by the existing `redistribute` leaf, and the leaked copy
   keeps weight 32768 and its local origin, so each member's VRF
   leaves by that member's own default even when a reflector delivers
   the other member's (LEAK-12). No `next-hop-network-instance` static
   leaf: it is the named alternative if an operator wants a VRF's
   default without BGP in the default instance.
4. **No label line on the default instance.** `vpnExportLines` writes
   `label vpn export auto` for a VRF and nothing for the default
   instance: its export carries implicit null (label 3), which is
   MPLS for "pop everything and look up in the default table"; a
   remote VRF installs it as a plain route via the member over the
   transport LSP (measured) and the member's kernel installs no label
   route, so the mirror needs nothing. A `lo` to table 0 mapping in
   the patch was rejected: a label allocated for a table the core
   already reaches unlabelled.
5. **The mirror.** patch 0005 gains the IP branch: in
   `lcp_router_route_path_parse`, a next hop that resolves to no VPP
   interface and names a VRF device (the record the label branch
   keeps, or the kernel asked once) becomes a `FIB_ROUTE_PATH_DEAG`
   path whose `frp_fib_index` is the VRF's VPP table of the route's
   own family, IPv4 and IPv6, in the add and the delete alike (the
   same parse, so the removal matches the path). This is VPP's `via
   ip4-lookup-in-table`, one lookup node per packet into the leaked
   table, the kernel's double lookup made explicit; the session's /32
   or /128 in the VRF's table is what the second lookup finds. The
   patch stays one unit for the gerrit proposal, its header gaining
   the IP case. Rejected: the agent installing the leaked routes
   itself (a second mirror, ADR 0038 point 10); a `nexthop-vrf` static
   beside the leak (the sessions' routes are DPOs in the VRF's VPP
   table that no next hop in another table can name).
6. **The lab.** tests/31-vrf-leaking on tests/25's shape (the two-UP
   group, the P, the PE, LDP, the VPN families): VRF `customer-a`
   with dual-stack IPoE subscribers, its pools exported to the PE with
   RD and target 65000:100 and imported by the default instance; the
   default instance exporting with RD 65000:1 and target 65000:1,
   imported by customer-a; a second VRF `customer-b` with its own
   subscribers, exporting 65000:101, importing 65000:100, imported by
   customer-a and by nothing else (isolation and asymmetry: the
   default instance never holds pool B, customer-b never holds the
   default route). The internet is the PE's default instance: the
   blaster's network side on a PE interface in the default VRF,
   advertised to the members in ipv4 and ipv6 unicast with a default
   route, the members advertising the leaked pool A in unicast with
   the group's local preference, the P an iBGP unicast client of the
   PE so it forwards the unlabelled IP of this path. The PE is a route
   reflector for the members, so each member's default instance holds
   the pool through the active member while each member's VRF holds
   its own default. Proved: the leaked pool in VPP as a lookup into
   the VRF's tables, the VRF's default via the core interface, the PE
   seeing label 3 on the default instance's export, flows both ways in
   both families between customer-a's subscribers and the blaster's
   network, a packet from a customer-b subscriber to a customer-a
   subscriber forwarded across the VRFs (a blaster stream between
   sessions, a capture on the access bridge as the fallback proof),
   the switchover both ways with the PE's unicast best path and the
   backup member's default-instance path following the group, the
   reload delta empty after each. tests/25 stays a pure L3VPN, the
   control. Rejected: extending tests/25; a suite without customer-b;
   a single-member shape (rule 10).
7. **The record.** A new ADR rather than a fifth ADR 0057 amendment:
   leaking reuses 0057's leaves but is its own feature with its own
   mirror case and lab. ADR 0057 point 1 is referenced, not amended.

## Consequences

- The YANG gains no leaf; the three leaves' descriptions and
  `verifyVPN` change; the contract is unchanged (the default
  instance's `BgpAddressFamily` carries the same fields).
- The renderer writes an import-only family's `rt vpn import` and
  `import vpn` without `rd vpn export`, and the default instance's
  export without `label vpn export auto`.
- osvbng-vpp: patch 0005 grows by the IP branch, a VPP rebuild and a
  pin move; the lab is the patch's only proof.
- The default instance's export target reaches the core's VPN peers
  as any export does: a remote VRF importing it gets this member as
  its internet exit, unlabelled. That is the operator's target to
  choose; nothing filters it.
- An operator who wants a VRF's default without any BGP route in the
  default instance has no leaf yet (point 3's alternative).
- A VPN route's egress for a leaked prefix on the backup member is the
  active member's label through the reflector, the demux of ADR 0057
  popping it there; the leaked prefix follows the group with no
  protocol-specific path (ADR 0021).

## Alternatives considered

- **An `import-network-instance` leaf rendered as `import vrf`,
  beside or instead of the explicit form:** rejected (point 1).
- **Requiring the RD with any target:** rejected (point 2).
- **A `next-hop-network-instance` static leaf, alone or beside the
  export:** rejected for now (point 3).
- **`label vpn export auto` on the default instance with a `lo`
  mapping in the patch:** rejected (point 4).
- **The agent as a second mirror; a static beside the leak:**
  rejected (point 5).
- **Extending tests/25; a suite without the second VRF; a
  single-member lab:** rejected (point 6).
- **An ADR 0057 amendment:** rejected (point 7).

## Amendment (2026-11-16, tests/31's first run, Brandon through the question tool, the recommendation taken): a reflector hands the backup the active's export, and a policy condition keeps it from re-advertising it

Point 6 expected the PE's unicast best path for a leaked pool to be the
active member's by the group policy's local preference. The first run
of tests/31 showed a second path: the PE, a route reflector, hands the
backup member the active's VPN export of the pool; the backup's default
instance imports it under the same target as its own leak (RT
65000:100) and re-advertises it to the PE in unicast with the active's
local preference 200 and its own next hop. The PE then holds the pool
from both members at 200 and chooses by router-id, so after a
switchover it may send the pool's traffic to the backup, which forwards
it to the active over the LSP (correct, one extra hop) instead of
following the group. A core with reflectors always does this.

Measured on the rig (research/vrf-leaking.md, s11): bgpd's route-map
`match source-vrf NAME` matches a leaked route by the instance it came
from (`bgp_routemap.c route_match_vrl_source_vrf`, the name of
`vrfleak->bgp_orig`'s VRF): a local leak matches its VRF's name, a
route imported from the VPN peers matches `default`, a route that was
not leaked matches nothing. An outbound policy denying `source-vrf
default` on the core session stopped the re-advertisement and let the
local leak and the native routes through.

1. **A `match-source-network-instance` statement condition** in
   osvbng-routing-policy, a network instance's name, rendered as `match
   source-vrf` with the default instance named `default` whatever the
   tree calls it (bgpd's VRF_DEFAULT_NAME), the contract's
   `RoutePolicyStatement.match_source_network_instance` carrying that
   name; the verifier refuses an instance the tree does not hold.
2. **The operator's export policy** on the core peers' unicast
   families denies the routes whose source is the default instance,
   the remote imports; nothing is rendered by itself (rule 8a). The
   design doc states the pattern and tests/31 configures it
   (`core-unicast-out`), asserting the PE holds each pool from the
   active member alone, in unicast as in the VPN family, across the
   switchover both ways.
3. **The backup's own path.** With advertise-when-backup off the
   backup's VRF exports no network line, so its default instance holds
   no leak of its own and reaches the pool by the active's export
   through the reflector, a labelled route toward the P popped by the
   active's demux into the VRF where the sessions are active; tests/31
   asserts that too (LEAK-11). What point 6 called "each member's
   default instance holds the pool through the active member" is this.

Rejected: documenting the hairpin without a condition (the group's
preference would steer the core only by accident of router-id); a lab
without the reflector (a real core keeps the hairpin, unproved).
