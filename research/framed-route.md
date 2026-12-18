# Research note: Framed-Route installed on the UP (rfc2865 5.22, rfc3162 2.5, TR-459 R-15)

Written before implementation, per ADR 0024.

- Issue: vbng #369
- Phase 1 step or work package: work package 3 (AAA) of
  design/v0-parity-plan.md, the last open M1 item beside the VRF
  binding and the HTTP provider; the install is ADR 0038 point 4's
  rule realized
- Feeds ADRs: none new; ADR 0038 point 4 decides the shape, this note
  records how it lands (an amendment of ADR 0038 for the aggregate and
  the refusal, written with the implementation PR)

## Question

A RADIUS Access-Accept's Framed-Route attributes are parsed (RAD-28),
carried on the session context and on the session entity's
`SubscriberAddressing.framed_routes` to every member of the group, and
installed by nothing: both VPP plugins program the session's host
route (and the IPv6 prefixes) alone. A subscriber whose Accept routes
a prefix behind it, a customer LAN or a static block, gets no
forwarding for it in either direction: the downstream has no FIB entry
for the prefix, and the upstream sourced from it is dropped by the
anti-spoof filter, which admits the session's own address only. The
operator sees the attribute accepted and nothing happen, which is
exactly what v0 did. This note settles how the route is installed
next hop the session on every member, how the filter admits its
sources, where a route no advertised prefix covers is refused (ADR
0038 point 4: no invented fallback, rule 8a), what the IPv6 attribute
does, and what moves at a switchover (nothing).

## Sources read

- rfc2865 5.22 Framed-Route (`research/specs/rfc/rfc2865.txt`): text
  "prefix[/len] gateway metric...", the classful default length, the
  0.0.0.0 gateway meaning the user's address, "MUST NOT affect
  operation of the protocol", zero or more per Access-Accept; 5.9
  Framed-IP-Netmask ("when the user is a router to a network"); 5.44
  (0+ Framed-Route in an Accept, 0 in a request); 2.5 (the NAS treats
  an unsupported Service-Type as a Reject, the only attribute the RFC
  says that of).
- rfc2866 5.13 (`rfc2866.txt`): 0+ Framed-Route in an
  Accounting-Request.
- rfc3162 2.5 Framed-IPv6-Route (`rfc3162.txt`): the same text shape,
  the unspecified gateway meaning the user's address, addresses
  formatted per rfc2373; 2.3 Framed-IPv6-Prefix ("since it is assumed
  that the NAS will plumb a route corresponding to the prefix, it is
  not necessary for the server to also send a Framed-IPv6-Route
  attribute for the same prefix"); section 3's table (0+
  Framed-IPv6-Route in an Accept). The issue text says 2.4; in rfc3162
  2.4 is Login-IPv6-Host and the route is 2.5.
- TR-459 R-15 (`research/specs/tr-459.md` line 10460: the SCi MUST
  support add, update and delete of per-subscriber access routes on a
  UP); 6.9.3 Table 17 (the Framed-Route and Framed-Ipv6-Route IEs, 153
  and 155, in the PFCP profile's Create and Update Traffic Endpoint);
  6.8.1.5 (the source MAC is the subscriber's identity and the
  broadband anti-spoof filter); 4.4.7 and R-129 (the session on every
  member, the UP acting on its group state alone).
- ADR 0038 point 4 (the framed route installed in the UP FIB, reaching
  the core only under an advertised prefix, an uncovered one refused
  with the reason); design/routing.md "The UP" (the SrgPrefix on every
  member, the blackhole static, the network line) and "Resilience
  contract"; research/routing.md RT-1, RT-3, RT-8; research/radius.md
  RAD-28, RAD-36, RAD-52, RAD-72 and "The RADIUS reader"; ADR 0045
  point 4 and DA-25 (Framed-Route in a CoA NAKed 401);
  design/pppoe-and-radius.md "Open until the implementation issues"
  (the deferral this issue closes).
- The plugins at osvbng-vpp's current pin (`vpp/plugins`):
  `bng_ipoe/bng_ipoe.c` `host_route`, `route6`, `routes6`,
  `session_link`, `bng_ipoe_session_add` (the upsert);
  `bng_ipoe_input.c` (the IPv4 filter: an exact bihash match on
  (circuit, source), a miss is "no session for the source");
  `bng_ipoe_input6.c` (the IPv6 filter: a FIB lookup of the source in
  the circuit's table, admitted when it resolves to this plugin's DPO
  for a session on this circuit); `bng_pppoe/bng_pppoe.c` `host_route`,
  `route6`, `session_change`; `bng_pppoe_input.c` (IPv4: the source
  must equal `client_ip4`; IPv6: the source must lie in the SLAAC /64,
  the delegated prefix or equal the IA_NA address). Every route of a
  session is `fib_table_entry_special_dpo_add` with the plugin's FIB
  source and the session's DPO, in the session's table.
- The driver: `internal/dataplane/vpp/entities.go` `applyIpoeSession`
  (the entity to `ipoeSess`, compared whole for the no-op re-assert),
  `pppoe.go` `applyPppoeSession`, `client_ipoe.go`, `client_pppoe.go`
  (the binapi calls); `scripts/gen-binapi.sh` (the bindings regenerated
  from the build container's artifacts).
- The CP: `internal/cp/aaa/radius/accept.go` `framedRoute` (the 5.22
  parse to a prefix string, the session as next hop, metrics ignored,
  unparsable text counted and skipped); `internal/cp/pipeline/
  pipeline.go` `Admit` (stage 3), `addressing` (the entity's
  `SubscriberAddressing`), the profiles view (`placements` by circuit:
  the group of the circuit's port); `internal/cp/access/access.go`
  `groupPrefixes` (every pool of the three kinds bound to a group by
  `resilience-group` is an SrgPrefix of that group, in the pool's
  instance); `internal/cp/ipam/yang/osvbng-ipam.yang` (range-start and
  range-end optional: unset, the whole prefix).
- v0 at osvbng main: `plugins/auth/radius/defaults.go:80` (attribute 22
  decoded as the string attribute `routed_prefix`), `pkg/aaa/
  attributes.go:18` (`AttrRoutedPrefix`), `plugins/auth/radius/
  coa.go:534` (deleted from a CoA's attribute set), `docs/
  configuration/provisioning.md:121` ("Per-subscriber static route");
  `tests/05-ipoe-radius` and `tests/29-radius-vrf` (no Framed-Route
  in either fixture or suite).
- bngblaster 0.9.30's stream configuration (rtbrick.github.io/
  bngblaster/configuration/streams.html): `access-ipv4-source-address`
  ("Overwrite the access IPv4 source address (client)", for RPF
  tests), `destination-ipv4-address` ("Overwrite the IPv4 destination
  address"), session streams by `stream-group-id`; tests/07's
  `config-spoof.json` uses the IPv6 source override today and asserts
  the drop by `verified-flows`.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| FR-1 | Framed-Route's text SHOULD be "prefix[/len] gateway metric..." for IP routes; an omitted length is the classful default (8, 16 or 24 bits) | rfc2865 5.22 | done | `accept.go` `framedRoute`, `classfulBits`; `TestFramedRouteParsing` (RAD-28) |
| FR-2 | A gateway of 0.0.0.0 SHOULD mean the user's address is the gateway: the route's next hop is the session | rfc2865 5.22 | done | `framedRoute` renders 0.0.0.0 and the user's own address alike as the session; `TestFramedRouteParsing`; the UP's realization is FR-7 |
| FR-3 | The text MUST NOT affect operation of the protocol: an unparsable Framed-Route is counted and skipped and the session still comes up | rfc2865 5.22 | done | `readAccept` ("framed-route not parseable"); `TestFramedRouteParsing` |
| FR-4 | Zero or more Framed-Route per Access-Accept, none in an Access-Request; zero or more in an Accounting-Request | rfc2865 5.44, rfc2866 5.13 | done | RAD-36, RAD-52: none sent in a request; `TestAccessRequestPerArm`, `TestAccountingRequestAttributes`. The Accounting-Request carries none (the server issued them; echoing them is not required) |
| FR-5 | Framed-IPv6-Route's text SHOULD be "prefix[/len] gateway metric..." with rfc2373 formatting; an unspecified gateway (any of its forms) SHOULD mean the user's address; zero or more per Accept | rfc3162 2.5, section 3 | done | `accept.go` `framedRoute6` (a prefix without a length is unparsable: the section names no default); `TestFramedIPv6RouteParsing`. The lab proof waits for a dual-stack RADIUS suite with a group |
| FR-6 | A NAS plumbs a route for a Framed-IPv6-Prefix, so a Framed-IPv6-Route for the same prefix is unnecessary; one that repeats a prefix the session already routes changes nothing | rfc3162 2.3 | done | bng_ipoe.c and bng_pppoe.c `own_route`: a framed prefix equal to one of the session's own routes installs nothing and removes nothing (vbng-vpp #28); the driver passes the list whole, `TestIpoeSessionCarriesFramedRoutes` |
| FR-7 | The SCi MUST support adding, updating and deleting per-subscriber access routes on a UP; the route rides the Traffic Endpoint (Framed-Route, Framed-Ipv6-Route IEs) | TR-459 R-15, 6.9.3 Table 17 | done | the entity's `framed_routes` (contract, unchanged) through the plugins' session add (bng_ipoe 1.4, bng_pppoe 1.5, vbng-vpp #28): added with the session, the delta in place at a re-apply (one call, rule 12), deleted with the session; `TestIpoeSessionCarriesFramedRoutes`, `TestPppoeSessionCarriesFramedRoutes`, `TestFramedRoutesAreAdoptedFromTheDump`; tests/13 "The Accept's Framed-Route Is In The FIB Of Both Members Next Hop The Session", "The Framed Route Leaves With The Session"; tests/18 "DEV-1's Framed-Route Is On bng_ipoe Of Both Members", "DEV-1's Framed Route Leaves With Its Session" |
| FR-8 | A framed route is installed in the UP FIB next hop the session and reaches the core only when an advertised prefix (an SrgPrefix of the session's group, in the session's instance) covers it; an uncovered framed route is refused with the reason, no invented fallback | ADR 0038 point 4, rule 8a | done | the plugin's route to the session's DPO in the session's table; the CP's cover check at Admit in the session's instance (`internal/cp/pipeline/framed.go`), refused by name, counted `framed-routes-refused`; `TestFramedRouteUncoveredRefuses`, `TestFramedRouteCoveredByTheGroupsPrefix`; tests/13 "The Core Routes The Framed Prefix Under The Advertised Aggregate", "A Framed-Route No Advertised Prefix Covers Is Refused By Name" |
| FR-9 | The source MAC is the subscriber's identity and the broadband anti-spoof filter; a packet sourced from the subscriber's routed prefix is the subscriber's and is admitted, any other source is dropped | TR-459 6.8.1.5 | done | the filters admit a source whose FIB lookup resolves to this session's DPO on the exact-match miss alone, counted apart (vbng-vpp #28); tests/13 "Traffic Through The Framed Route Flows Both Ways"; tests/18 "The Upstream From The Framed Prefix Is Admitted For DEV-1 Alone" (one flow of ten verified, the nine others dropped by the MAC check behind the lookup) |
| FR-10 | The route exists on every member of the session's group, forwarding follows the group's state, and a switchover re-programs nothing: the core's path to the covering prefix moves with the SrgPrefix | TR-459 4.4.7, R-129; rule 10 | done | the entity carries the routes to every member and nothing is re-programmed at a switchover; tests/13 "The Accept's Framed-Route Is In The FIB Of Both Members Next Hop The Session", "The Framed Route Forwards On The New Active", "The Framed Route Forwards On up1 Again" |
| FR-11 | Framed-Route in a CoA-Request is NAKed 401 (not a change the mutable set admits) | rfc5176 3.6; ADR 0045 point 4 (DA-25) | done | `das.go`; tests/18 "Framed-Route In A CoA Is NAKed 401". Unchanged by this issue: a route change is a new session |
| FR-12 | A framed prefix another session holds in the same instance is not stolen: the second add is refused by name | fib_table_entry_special_dpo_add's semantics (one source, one entry: a second add with the same source replaces the DPO) | done | the plugins' owner hash by (table, prefix) refuses the add (`VNET_API_ERROR_ENTRY_ALREADY_EXISTS`, vbng-vpp #28); the CP refuses the admission first when a live session of another key holds the prefix (`framedRouteHeld`); `TestFramedRouteHeldByAnotherSessionRefuses` |
| FR-13 | In a group whose subscriber-routes setting is on (ADR 0118), an uncovered framed route is accepted and installed next hop the session, and every framed route of the group's sessions reaches the routing stack; FR-8 stands for a group with it off | ADR 0118 points 1 and 3; osvbng #585 | done | `coverFramedRoutes`; TestFramedRouteUncoveredAcceptedWithSubscriberRoutes; tests/13 "With Subscriber Routes The Uncovered Framed Route Is Admitted" |
| FR-14 | The metrics of a Framed-Route or Framed-IPv6-Route are read by the Cisco convention, documented as a convention: `tag N` is the route tag, once; every number is a metric (the first the administrative distance in that convention), so the sections' own examples ("1 2 -1 3 400") still parse; a token that is neither refuses the route with the reason, and the session still comes up (FR-3) | rfc2865 5.22 ("one or more metrics"), rfc3162 2.5; ADR 0118 point 5 | done | `framedMetrics`; TestFramedRouteMetrics; tests/13 user2's "200 tag 100" |
| FR-15 | The route tag reaches the routing stack with the route, where the operator's policy matches it; the distance changes no forwarding, since the UP forwards the prefix through the session's own route whatever the stack holds | ADR 0118 points 3 and 5 | done | `framed_route_tags`, the realm, `match-tag`; TestRenderSubscriberSourceIsKernel; tests/13 "The Core Learns The Framed Route From The Active Member With The Tag's Local Preference" |

## Options the spec leaves open, and the choice

Every option below was put to Brandon through the question tool with
the recommendation first (2026-11-11); the choices are recorded in
"Decided" at the end of this section.

1. **Where the FIB entry comes from.** (a) The plugins' session add
   carries the framed prefixes and each plugin installs them exactly
   as it installs the delegated prefix: `fib_table_entry_special_dpo_add`
   with its own FIB source and the session's DPO, in the session's
   table, removed with the session, the delta applied in place on a
   re-add (rule 12). The filter's source lookup then finds the same
   entries, which keeps the route and the filter in step by
   construction (the property bng_ipoe's IPv6 path already has).
   (b) The driver installs a VPP route via the session's address
   (`ip_route_add_del`, a recursive path resolving through the host
   route); the filter still needs (a)'s lookup, so two owners of one
   fact. (c) An FRR static on the kernel mirror: never reaches VPP's
   FIB for a circuit that is not mirrored. Recommended: (a).
2. **Where the cover rule is checked.** (a) The CP, at Admit after
   the Accept, where the Framed-Pool naming no pool refuses today: the
   pipeline's view knows the circuit's group and the prefixes of the
   pools bound to it (the same decode `access.groupPrefixes` makes),
   so an uncovered route is refused before any address is allocated,
   by name ("framed route 192.0.2.0/24 of user1 is covered by no
   advertised prefix of group srg-1 in instance default"), logged and
   counted. (b) The UP driver, against the Srg entity's prefixes on
   that member: per-member refusals leave a session installed on some
   members and not others. (c) Both. Recommended: (a); the UP installs
   what the entity carries, and a UP without the capability refuses by
   name as the last line.
3. **What an uncovered route refuses.** (a) The admission: the
   subscriber gets no session, the way an Accept naming an unknown pool
   or profile gets none (rule 8a, RAD-62). The RFC has no text for an
   attribute the NAS cannot honour except Service-Type (2865 5.6: as
   if a Reject); treating the Accept as unhonourable is the honest
   reading. (b) The route alone, the session admitted without it and
   the drop counted: the silent half-service the issue exists to end.
   Recommended: (a).
4. **Where the advertised aggregate comes from.** ADR 0038 point 4
   has one source of SrgPrefix: a pool bound to a group. A static
   block's aggregate is then a pool bound to the group that no profile
   or Framed-Pool names; with range-start and range-end optional it
   is a pool over its whole prefix that allocates nothing because
   nothing selects it. No new list, no YANG change. The alternative, a
   `routed-prefix` list under the resilience group projected as
   SrgPrefix, is a second owner of the advertisement. Recommended: the
   pool, documented as such in design/routing.md.
5. **IPv6: Framed-IPv6-Route.** (a) Build it in the same shape: the
   parse (FR-5) beside the IPv4 one, the same `framed_routes` list
   (already mixed-family by its contract comment), the plugins'
   install by the prefix's family (route6 exists in both), the cover
   rule against the group's IPv6 and PD pools (projected today), the
   bng_pppoe IPv6 filter gaining the same FIB fallback. Unit tests on
   the parse, the driver and the plugin's add; the lab proof waits for
   a dual-stack RADIUS suite with a group (tests/13 is IPv4-only,
   tests/11 has no group), named as the deferred lab item. (b) Defer
   the attribute entirely by name. Recommended: (a); the cost is the
   parse and one filter branch, and a second family without touching
   the core is the rule 9 answer.
6. **The switchover.** Nothing moves: both members hold the route to
   their copy of the session, the core's path to the covering prefix
   follows the SrgPrefix's tag flip, the backup's filter admits the
   source like the active's and its downstream never arrives because
   the core does not send it there. Not an option, the consequence of
   points 1 and 2; the lab proves it in both directions.
7. **Capability.** A `framed_routes` bit on both plugins' capability
   replies; the driver refuses a session carrying framed routes on a
   plugin without the bit, by name, with no new Hello field (the MSS
   clamp pattern: the CP has no gate, the EntityStatus and the audit
   show it). Recommended as stated.
8. **The lab.** tests/13-radius-switchover (PPPoE, two members, the
   FRR core): user1's Accept gains a Framed-Route covered by a new
   pool bound to srg-1 that nothing selects; two session streams, one
   upstream sourced from the framed prefix, one downstream to an
   address in it; cases for the route on both members next hop the
   session, the core's path to the aggregate and the /26 absent at the
   core, the two flows verified, the flows moving on the new active
   after each switchover, the route gone after the Stop, and last an
   uncovered route refused by name (the covering pool unbound from the
   group over gNMI, the next admission refused, the counter and the
   log line). tests/18-radius-coa (IPoE, two members, FRR core): one
   subscriber's Accept gains a Framed-Route; the route on bng_ipoe on
   both members, an upstream stream from the framed prefix verified
   for that session alone, the nine others counted as no session, the
   route gone after its Disconnect. Recommended as stated.

Decided (Brandon, 2026-11-11, through the question tool): see
"Decisions" below. Landed in vbng-vpp #28 and the osvbng PR that moved
the pin; the counter is `framed-routes-refused` (one leaf for both
rules, the log line carrying the reason).

## v0 behavior and audited defects

v0 (osvbng main) decodes attribute 22 as the string attribute
`routed_prefix` (`plugins/auth/radius/defaults.go:80`,
`pkg/aaa/attributes.go:18`), documents it as "Per-subscriber static
route (Framed-Route)" (`docs/configuration/provisioning.md:121`,
`docs/configuration/plugins/auth-radius.md:61`), strips it from a CoA
(`plugins/auth/radius/coa.go:534`) and never reads it anywhere else:
no southbound call installs it, no suite asserts it (suites 05 and 29
carry no Framed-Route). Defects:

1. Parsed, documented and never installed: the operator's RADIUS says
   the subscriber has a routed block and the BNG silently forwards
   nothing for it (v0-parity-plan.md AAA row, "Framed-Route parsed and
   never enforced"; research/radius.md v0 defect 12).
2. No anti-spoof treatment: had the route been installed, v0's
   per-session uRPF would have dropped the block's sources (the
   filter was keyed on the assigned address alone).
3. The text was kept raw, so a classful default or a gateway other
   than 0.0.0.0 had no defined meaning.

osvbng already parses per 5.22 (RAD-28) and carries the prefix on the
entity; this issue is the install and the filter.

## Oracles and real equipment

- FreeRADIUS 3.2.7 sends Framed-Route and Framed-IPv6-Route as the
  text of the users file verbatim (one attribute per line, `+=` for
  several); the lab's authorize file carries
  `Framed-Route := "10.1.3.0/26 0.0.0.0 1"`.
- bngblaster 0.9.30: a session stream with
  `access-ipv4-source-address` sends the upstream from that address
  over the session (tests/07 uses the IPv6 form today), one with
  `destination-ipv4-address` sends the downstream to that address from
  the network interface; the receive side verifies a flow by its own
  header, so a downstream packet to an address in the framed prefix
  that arrives on the session's link counts as verified, and a spoofed
  upstream the UP drops leaves the flow unverified (`stream-stats`,
  `verified-flows`). With several sessions on one access interface a
  session stream runs on every session: in tests/18 the nine sessions
  without the route send a source the filter drops as "no session for
  the source", which the case asserts.
- Real CPEs: a routed RG with a LAN block sources that block from its
  own MAC over the one session; a bridged household never does. The
  filter keeps the MAC check in front of the prefix check (6.8.1.5).

## No-lock-in and resilience answers

Rule 9:

1. A second access protocol: the route rides `SubscriberAddressing`,
   common to IpoeSession and PppoeSession; the cover check is in the
   pipeline core at Admit, not in a frontend; an L2TP session would
   carry the same list.
2. A second transport: the plugins install by the session's DPO and
   table, whatever encapsulation the session rides.
3. A non-VPP UP: the contract's `framed_routes` is unchanged; another
   driver installs them its own way and advertises the capability or
   refuses by name.
4. Hardcoded policy: none. The cover rule is ADR 0038 point 4's; the
   aggregate is the operator's pool; an uncovered route refuses, it
   does not fall back.

Rule 10:

- Projected to backup members: the whole session entity with its
  framed routes (today), installed in the backup's FIB to its copy of
  the session.
- On SGRP state change: nothing in the session or its routes changes;
  the core's path to the covering SrgPrefix moves with the tag
  (design/routing.md resilience contract), the filter on the new
  active admits the prefix's sources as the old one did.
- What survives CP failover: the session context record carries
  `framed_routes`; the entity is rebuilt from it at replay and the
  members hold their FIB entries meanwhile (ADR 0022).

## Exit

- Unit: `TestFramedIPv6RouteParsing` (accept), `TestFramedRouteUncoveredRefuses`,
  `TestFramedRouteCoveredByTheGroupsPrefix`,
  `TestFramedRouteHeldByAnotherSessionRefuses` (pipeline),
  `TestIpoeSessionCarriesFramedRoutes`,
  `TestPppoeSessionCarriesFramedRoutes`,
  `TestFramedRoutesNeedTheCapability` (driver).
- Lab: tests/13-radius-switchover's framed-route cases (the route on
  both members, the core's aggregate, both flows, the switchover both
  ways, the Stop, the uncovered refusal) and tests/18-radius-coa's
  IPoE cases; every suite green on rebuilt images.

## Decisions

Brandon, 2026-11-11, through the question tool, every recommendation
taken:

1. The FIB entry is the plugin's: the session add carries the framed
   prefixes and each plugin installs them to the session's DPO in the
   session's table, as it installs the delegated prefix; removed with
   the session; the delta in place on a re-add. The filters admit a
   source whose lookup resolves to the session.
2. The cover rule is checked in the CP at Admit, after the Accept,
   and an uncovered route refuses the admission by name, logged and
   counted (`framed-routes-uncovered` under
   subscriber-management/statistics). The UP installs what the entity
   carries.
3. The advertised aggregate is a pool bound to the group that nothing
   selects; no YANG change.
4. Framed-IPv6-Route is built in the same shape, unit-tested end to
   end; its lab proof waits for a dual-stack RADIUS suite with a group
   (named in the handoff).
5. Nothing moves at a switchover; tests/13 proves the flows on the new
   active in both directions.
6. The lab is tests/13 for PPPoE end to end and tests/18 for the IPoE
   route on bng_ipoe.
7. A `framed_routes` capability bit on both plugins, the driver
   refusing by name without it; a framed prefix a live session of the
   instance holds refuses the admission in the CP, and the plugin
   refuses the add as the last line.
