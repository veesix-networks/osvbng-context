# ADR 0118 - A group may hand its sessions' routes to FRR as kernel routes, for the operator to advertise

- Status: Accepted (2026-12-17, Brandon, grilled on research/own-frr-build.md)
- Date: 2026-12-17
- Deciders: Brandon

## Context

osvbng #585: two LNSes share subscribers, the LACs balance between
them, and a session lands on either. A static Framed-IP-Address cannot
sit in a pool, because a pool belongs to one resilience group and does
not follow the subscriber. Today such an address is installed in VPP
and never advertised, a Framed-Route outside the group's prefixes is
refused (ADR 0038 point 4), and the metrics of a Framed-Route are
dropped.

Two ways of deploying a pair need different things:

- **Active/standby:** the active member advertises the group's
  prefixes (SrgPrefix, ADR 0038 points 4 and 5) and nothing per
  subscriber. An address outside them has nothing to attract its
  traffic, and refusing it is right.
- **Active/active:** each subscriber's /32 and /128, and its framed
  routes, are advertised from the member that holds the session, and
  the operator's routing policy decides what reaches the core. Other
  vendors give these routes a class of their own (subscriber or access
  routes) that redistribution matches.

Forwarding is not in question. Whatever is advertised, the session
plugins install each session's routes in VPP under their own FIB
source (`bng-ipoe`, `bng-pppoe`, `bng-l2tp`), resolved through the
session's DPO, which writes the subscriber's own layer 2 headers;
return traffic finds them by longest match over the group prefix's
drop route.

What crosses from the user plane to FRR was grilled down to the
simplest shape that keeps one owner per piece of state:

- FRR learns routes from the kernel already, and VPP's linux-cp
  copies the kernel's routes into VPP. The kernel is the seam the two
  share.
- A zebra module reading VPP's API, or a ZAPI client in the agent,
  would avoid the kernel entry but add a client of an internal
  protocol on one side or the other. Their per-session cost is the
  same as the kernel's except for one kernel route, which holds a
  prefix, a protocol number and a realm, and no subscriber identity.
- Static routes written over vtysh would be configuration that
  frr-reload owns (ADR 0038 point 6).

## Decision

**A resilience group has a setting, off by default, that hands its
sessions' routes to FRR as kernel routes; what is advertised is the
operator's routing policy.**

1. **The setting.** A per-group leaf, off by default. Off is today's
   behavior: no session route reaches FRR; a static address outside
   every prefix of the group is served and installed in VPP but not
   advertised (the static assignment, design/subscriber-management.md);
   a framed route outside them is refused, never installed (ADR 0038
   point 4 and FR-8 stand for it). On, every session of the group,
   IPv4 and IPv6, hands FRR its address, its delegated or framed IPv6
   prefix and its framed routes, whether a prefix of the group covers
   them or not, and an uncovered framed route is accepted.

   Corrected 2026-12-18: the first text said off refused an uncovered
   address as well. It never was refused, and the grilling chose off
   so that a group keeps today's behavior; the text now says what
   today's behavior is.
2. **Forwarding is unconditional.** The plugins install a session's
   routes in VPP with the session's DPO whatever the setting. The
   setting decides only what FRR learns.
3. **The carrier.** The UP agent writes each such route into the
   kernel table of the session's VRF, under a route protocol number of
   osvbng's own, with the RADIUS tag as the route's realm. The FRR
   osvbng builds reads the realm as the route tag (ADR 0117). The
   agent is the only writer of kernel routes in a VRF table of a user
   plane, so every kernel route there is a subscriber route.
4. **Advertisement is the operator's.** `redistribute kernel route-map
   M` in the VRF's BGP instance, `match tag` in M; VPNv4 and VPNv6
   follow from the instance's existing `export vpn`. osvbng
   redistributes nothing on its own and maps no tag to an attribute
   (rule 8a).

   Amended 2026-12-18 in the implementation: the operator writes it in
   osvbng's routing model as the redistribute source `SUBSCRIBER`
   (osvbng-routing), with the policy's `match-tag`, the class other
   vendors' BNGs name the same way; the FRR driver renders it as
   `redistribute kernel`, which is the same set because the agent is
   the only writer of kernel routes in a user plane's tables. A routing
   stack other than FRR renders the source its own way (rule 9).
5. **Framed-Route and Framed-IPv6-Route metrics** (rfc2865 section
   5.22, rfc3162 section 2.5, "one or more metrics") are read by the
   Cisco convention: the first metric is the administrative distance,
   `tag N` is the route tag. The reading is documented as a convention,
   and anything it does not recognise refuses the route with the
   reason.

   Amended 2026-12-18 in the implementation: every number is read as a
   metric and none is used, the distance included, so the RFCs' own
   example ("1 2 -1 3 400") still parses; `tag N` is the one metric
   carried (FR-14). A refused route is skipped and counted, and the
   session comes up without it (FR-3).
6. **The invariant: a subscriber route is in the kernel only while
   VPP forwards for that session.** The agent writes it after the
   session's routes are in VPP and removes it before they leave.
7. **Group state.** Routes are written on the member where the group
   is active, and on a backup only where the group advertises when
   backup, as its SrgPrefix flags say (`advertise_when_backup`,
   `active_policy`, `backup_policy`, ADR 0028); a promotion or a
   demotion writes or removes them without the CP (TR-459 4.4.7).
   Every member already holds every session in VPP (rule 10), so a
   promotion writes kernel routes and programs nothing.

   Amended 2026-12-18 in the implementation (Brandon): the active
   member only, never a backup, whatever `advertise_when_backup` says.
   One redistribution carries one policy, so a backup's copy of a
   subscriber route reaches the core with the same attributes as the
   active's, and tests/13 measured the core choosing the backup's.
   The core learns a subscriber's routes from the member that forwards
   for it, and a switchover moves them.
8. **Restarts.** The agent reconciles the kernel's subscriber routes
   against its mirror (ADR 0022) in place: it adds what is missing,
   removes what is stale, and never removes and re-adds a route it
   keeps (rule 12).

   | Restart | Forwarding | Subscriber routes |
   | --- | --- | --- |
   | The agent | VPP keeps forwarding (ADR 0022) | stay in the kernel; FRR keeps advertising; the new agent reconciles in place |
   | The CP, or its failover | the UP serves alone (ADR 0003) | untouched; the next full sync is reconciled in place; a route leaves only when its session ends |
   | FRR | VPP keeps forwarding | stay in the kernel; zebra reads them again on start; BGP resets unless the operator turns graceful restart on (ADR 0038 point 11) |
   | VPP | stops on that box | the agent removes them at the new epoch and writes each back after its session is in VPP again; BGP is already down with the taps, so the removal costs nothing, and no route is advertised before its session forwards |
   | A switchover | the backup already forwards for every session | written on the new active, removed on the old; already advertised with the backup policy where the group advertises when backup |

   A planned upgrade of the agent, the CP or FRR (with graceful
   restart) is hitless in place. An upgrade of VPP on a pair moves the
   group to the other member first and back afterwards; on a single
   box it is an outage as long as VPP's restart.

   Amended 2026-12-18 in the implementation: on a pair, the FRR and VPP
   rows end with the group moved. Each cuts the member's network
   instance off from the core for a moment, so the member reports the
   group not ready and the CP promotes the other member (ADR 0046,
   ADR 0066); the routes follow the group, written there and removed
   here, and the group comes back only by the operator or a
   rebalance. tests/13 proves both. The switchover row's last clause
   no longer holds (point 7 as amended).
9. **Before code**, one lab check: that linux-cp, copying a subscriber
   kernel route into VPP, does not displace the session's own route.
   If it does, osvbng-vpp's patch queue gets a linux-cp change that
   skips routes of osvbng's protocol number.

The protocol number, how the distance travels and what it means where
VPP, not the kernel, forwards, and the batching of writes are the
design doc's.

This amends ADR 0038 point 4: an uncovered framed route is accepted,
and every session route reaches FRR, in a group with the setting on.

## Consequences

- Active/active LNS and BNG pairs can advertise per-subscriber routes
  with the RADIUS tag driving local preference, as on the equipment
  they replace (#585).
- Active/standby groups are unchanged.
- One kernel route per session address on each member that holds the
  group active, and on a backup that advertises; the spike put 2,000
  into the kernel and at a route reflector in 0.65 s.
- `redistribute kernel` takes every kernel route of the VRF, which is
  correct only while the agent is the only writer there; anything
  else that writes kernel routes into a VRF table on a user plane
  breaks the invariant and must not.
- The core carries the per-subscriber routes an operator chooses to
  advertise; that is the operator's trade-off and the reason the
  setting is off by default.
- The agent gains a writer and a reconciler for kernel routes; the
  lab exit proves an agent, a CP and an FRR restart with no
  withdrawal, a VPP restart with no route advertised before its
  session forwards, and a switchover in both directions.

## Alternatives considered

- **A zebra module reading subscriber routes from VPP's API:** no
  kernel entry, but a VPP API client inside zebra, event messages in
  the session plugins and the two builds coupled; and a route held
  only in zebra is lost when zebra restarts.
- **A ZAPI client in the agent:** ties Go code to FRR's internal
  protocol, whose version moves with FRR's major releases.
- **Static routes written over vtysh per session:** keep tag and
  distance, but are configuration that the next frr-reload removes or
  must render, thousands of lines rewritten per change.
- **A `network` statement per session with a tag-to-policy map:** the
  same configuration churn, and a configuration concept only osvbng
  would have.
- **The agent as a local BGP peer of FRR:** no FRR change, but the
  tag becomes a community the operator must learn, and distance does
  not travel.
- **The tag carried as the kernel route's metric on stock FRR:**
  works without our own build, but the metric becomes BGP's MED.
- **The setting per subscriber profile:** coverage is decided by the
  group's prefixes, so a profile and its group could disagree.
- **Only uncovered routes handed to FRR:** active/active could not
  advertise the /32s of pool addresses.
