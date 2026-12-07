# ADR 0065 - Subscriber load balancing: the group is the unit, a circuit in several groups with the session's group chosen at admission, the active member pinned or balanced, the operator's rebalance; shards, the SSS, PADO delay and server-side spread deferred by condition

- Status: Accepted (2026-11-25, Brandon: seven questions through the
  question tool; the unit of placement decided against the note's
  recommendation, every other recommendation taken). Points 6 and 7
  amended 2026-11-26 (vbng #486, Brandon: three questions through the
  question tool, every recommendation taken): the tie, when the
  balanced writer acts outside the rebalance, the active-member leaf
  of a balanced group; see the amendment at the end. Point 8's
  deferral of LNS pool balancing is closed by ADR 0076.
- Date: 2026-11-25
- Deciders: Brandon
- Issue: vbng #482 (work package 7)
- Research: research/load-balancing.md (LB-1 to LB-25)

## Context

Two or more user planes under one CP must share the subscribers of
one access network so that every member forwards in normal operation,
a user plane added to the estate takes a share, and nobody chooses
every group's active member by hand. Today a resilience group is every
circuit of a logical port (the pipeline's placement view keys the
group by the circuit's port; bng_srg refuses a circuit already in
another group), and a group's active member is the operator's
`active-member` leaf or the Promoter's answer to a fault (ADR 0038
point 9, ADR 0046 point 2). An operator whose two user planes share
one aggregation handoff, the common small-ISP shape, can make only one
of them forward; the other idles until a failure and a third user
plane adds no capacity to that segment.

TR-459 has one unit for everything resilient and everything
distributive: the subscriber group. 4.4 fixes one active DBNG-UP per
session and leaves active/active for one session FFS; 4.4.3 tags a
session with its SGRP at establishment and sets active or backup at
the SGRP; 4.4.4 lets a UP be active for one set of SGRPs and backup
for another; 4.4.8 requires that the sessions of one logical port can
be grouped into different SGRPs, which the code does not allow; 6.9.2
makes the logical port the port and not a VLAN; R-71 to R-74 say what
a CP that integrates the User Plane Selection Function must do (select
the UP for a new subscriber by a policy that may weigh AAA policy,
load, maintenance, topology, latency and subnet placement); R-70 and
R-73's Traffic Steering Function "has not been specified in this
document" (4.2.1), and 4.4 says the PADO delay mechanism is
unnecessary under one control entity. The component architecture
fixed in August already read the model this way: "active/active is
multiple groups with actives spread across members, same machinery,
group granularity".

The parity plan proposed five layers (access-side placement, group
placement, CP shards, LNS pools, server-side spread). The note read
the specification for what each rests on. Every deployment runs one
shard and nothing has measured a pipeline near its limit; RADIUS
already fails over in order with a dead time and Status-Server (RAD-8,
RAD-9, RAD-63); DHCP relay goes to every server by decision (ADR 0039
point 5); LNS pools are WP10.

## Decision

**The resilience group is the unit of placement. A circuit may belong
to several groups, the session's group is chosen at admission by one
rule, the session entities carry it, and a group's active member is
the operator's or the CP's by the group's placement policy, moved only
by a fault or the operator's rebalance. Everything else the parity
plan proposed is deferred by a named reopening condition.**

1. **The unit** (LB-1 to LB-3, LB-11). A session is active on one
   member, its group's, and moves only with its group by the
   switchover that exists (4.5.47.2, SRG-16). Spreading load is
   spreading groups' active roles across members (4.4.4). A
   per-session active inside one group (4.4 note 1) is never built.

2. **A circuit in several groups** (LB-4 to LB-6, 4.4.8). The circuit's
   config gains a `resilience-groups` leaf-list. Absent, the circuit
   is in every group whose members' logical ports carry its port,
   which for a port with one group is today's behaviour unchanged;
   one name pins the circuit to that group; several name its
   candidate set; a name whose group does not span the circuit's
   port is refused at commit. A group's members still name logical
   ports (6.7.6) and nothing changes on the Srg entity.

3. **The Place stage** (LB-7, LB-8, LB-18, LB-23 to LB-25). Stage 2b
   of the admission pipeline, between Identify and Authenticate,
   called by every frontend at its trigger as Identify is, before the
   first reply (the PADO carries the group's virtual MAC, the OFFER
   its gateway). The candidates are the circuit's groups whose active
   member is associated with its ports in the group up; none refuses
   the admission with the reason named. The rule: a subscriber key
   with a bound lease or a session context on record is placed in
   that record's group (a returning DHCP client keeps its address and
   gateway, rfc2131 INIT-REBOOT and RENEWING, DH4-29); otherwise the
   candidate whose active member is active for the fewest sessions,
   weighted by `max-sessions` when every candidate's active advertises
   it and equally otherwise, ties by group name. No leaf: the
   circuit's leaf-list is the pin. The group is written into the
   admission record and the session context's `resilience_group`,
   journaled, so a restore and a takeover (ADR 0055) find it. The
   reply leaves from the chosen group's active member only; the same
   frame punted by another member of the port lands on the attempt
   through the per-key serialization (ADR 0031) and is dropped,
   counted `punts-dropped-not-the-groups-active`, never answered. The
   driver's punt gate becomes: a port punts unless every group of the
   port is backup on this member. The capability gates of SGA-1 and
   SGA-5 run after Place, over the chosen group's members.

4. **The session carries its group** (LB-2, 4.4.3). `IpoeSession` and
   `PppoeSession` gain `srg_id` (contract v0.14, additive). The UP
   takes the session's local MAC from that group's virtual MAC
   (ADR 0034, ADR 0036: supplied by the driver, now per session),
   gates offloaded echoes and announces by the session's group
   (bng_pppoe's backup gate keyed by the group, not the port), and
   resolves an ARP or NS for a gateway on a circuit by (circuit,
   target address) among the circuit's groups (bng_srg's responder and
   RA per group). A `srg_id` naming a group whose logical ports do
   not carry the session's circuit is refused by name (6.7.6's
   rejection rule). An empty `srg_id` means the circuit's one group as
   today, for the mock UP and a UP at an older contract; a UP holding
   the circuit in several groups refuses an empty one by name.

5. **The pools** (LB-14, LB-15). A pool stays bound to one group (ADR
   0038 point 4). The subscriber profile's `ipv4-pool`, `ipv6-pool`,
   `pd-pool` and `slaac-pool` become leaf-lists in a module revision;
   the Address stage allocates from the named pool bound to the
   session's group; the verifier refuses a profile that leaves a
   candidate group of any of its circuits without a pool of a kind
   the profile names; a one-entry list is today's case. RADIUS's
   Framed-Pool naming a pool of another group is refused by name as an
   unknown pool is (RAD-62). The group's gateway addresses and virtual
   MAC are the group's, as today.

6. **The active member by policy** (LB-3, LB-8, LB-9, LB-24). The
   group gains a `placement` leaf: `pinned` (the default; `active-
   member` is the operator's, as today) or `balanced` (the CP writes
   `active-member` itself, as the Promoter does, a configuration
   generation under principal `cp:access`, journaled and visible in
   the tree, choosing the associated member whose ports in the group
   are up and that is active for the fewest sessions, weighted by
   `max-sessions` when every member of the group advertises it and
   equally otherwise, ties by member name). It runs when a `balanced`
   group is created, when a member joins or leaves it, and on the
   rebalance of point 7; never on its own at steady state. The
   promotion rules (ADR 0038 point 9, ADR 0046 point 2) are untouched
   under both: a fault moves the group, policy or not, and nothing
   reverts when the member returns.

7. **The rebalance** (LB-9, LB-19, LB-20, 4.4.5 trigger 1). An action
   `rebalance` on the resilience-groups container recomputes the
   `balanced` groups' active members by point 6's rule, groups in
   name order with the counts updated as it assigns, and commits the
   changes in one generation naming the groups moved; each change is
   the CP-managed switchover of 4.5.47.2. A member returning from a
   fault or joining a group takes its share at the next rebalance
   only: its join is a backup joining, and the operator decides when
   it carries traffic.

8. **Deferred, each with its reopening condition** (the ADR 0062 point
   17 shape): CP shards, layer 3 (reopened by a measured admission
   rate one leader cannot hold; the seam is the shard id on every
   record and Lease); the SSS interface, R-70 and R-73 (reopened when
   the BBF publishes the SSS specification or a customer runs a
   steering function); a PADO or DHCP offer delay (reopened by a
   segment shared with another vendor's BNG, where it is that BNG's
   mechanism and not ours; the parity plan's knob is withdrawn);
   dynamic prefix pull-back, LB-14, SRG-20, RT-17 (a session's address
   is its group's and the prefix follows the group's active; reopened
   by a pool that must serve several groups); partial state, LB-13
   (reopened by a UP that advertises it); AAA-chosen placement,
   R-74's first criterion (reopened by an operator whose AAA must
   name the group, IPoE only, since the PADO fixes a PPPoE session's
   group before authentication); weighted or least-outstanding RADIUS
   server selection beyond today's ordered failover (reopened by an
   operator whose servers it starves); LNS pool balancing (WP10).

9. **The exit and the issues.** Three implementation issues in the
   development cycle (ADR 0063), in order: the plugins in osvbng-vpp
   (bng_srg's responder and RA by the session's group, bng_pppoe's
   gate by group, written for a public reader) with the contract's
   `srg_id`; the CP (the circuit's `resilience-groups`, the Place
   stage and its rule, the duplicate punt, the profile's pool
   leaf-lists, the driver's local MAC per session and its punt gate);
   the `placement` leaf, the `balanced` rule, the `rebalance` action
   and tests/43-load-balancing on tests/03's topology (one N:1
   circuit in two `balanced` groups, the actives on opposite members,
   bngblaster's sessions split between the groups by the rule with
   each group's gateway, virtual MAC and pool, every session on both
   members, a returning subscriber placed in its record's group, a
   switchover of one group both ways hitless and invisible to the
   other, the active member of one group stopped dead promoting that
   group only, a rebalance after its return moving one group back
   with no session renegotiated, a third member taking a group at the
   next rebalance, the duplicate punt counter moving with no reply
   from the non-chosen member). The design doc is a "Placement"
   section of design/access-handover-and-srg.md mapping LB-1 to
   LB-25, written with the first issue. The parity plan's WP7 exit
   becomes that suite; v0's 45 and 50 are WP11's.

Made in Brandon's place and recorded here for him to overrule: the
Place stage's position (before Authenticate, for the PADO), the
candidate rule's tie by name, the counter's name, the driver's punt
gate rule, the empty `srg_id` reading, the issue split.

## Consequences

- The contract gains one additive field per session entity (v0.14);
  osvbng-access gains the circuit's leaf-list, the group's `placement`
  leaf and the `rebalance` action; osvbng-subscriber-management's pool
  leaves become leaf-lists (a revision; the datastore's upgrade of a
  stored single value to a one-entry list is the first CP issue's).
- bng_srg and bng_pppoe change in osvbng-vpp: a circuit maps to a set of
  groups, the responder resolves by target address, the echo gate is
  per group. bng_ipoe is untouched; its local MAC was always the
  driver's to supply.
- A port with several groups punts a subscriber's first frame from
  every member active on it: the CPRi carries the duplicate, bounded
  by the punt policer, and the CP drops it with a counter. A port with
  one group behaves exactly as today.
- Address space is partitioned by group (TR-459.2 3.3.3 per group): an
  operator sizes one pool per group per kind, and a profile names
  them all. The `balanced` writer commits configuration, as the
  Promoter already does, so an operator reading the tree sees the
  CP's choice with its message.
- The session-count list (ADR 0044 point 9) and the `max-sessions`
  capability are the load inputs; nothing new is measured.
- Rule 10 holds with no new path: a placed session is a group's
  session with its hot standby, promotion, R-174 handling and
  switchover unchanged; what the component projects, what changes on
  state change and what survives failover are the group's and the
  journal's as before.

## Alternatives considered

- **Groups stay per port, policy only:** cheap, 4.4.8 unmet, a port's
  subscribers one UP's; rejected by Brandon.
- **Groups by circuit now, the session's group later** (the note's
  recommendation): the same machinery with one candidate per circuit,
  a second step for N:1 circuits; Brandon chose the full step now.
- **A per-session active inside one group:** TR-459 4.4 note 1's FFS
  and a second HA path; rejected.
- **A hash of the subscriber key as the session rule:** deterministic,
  blind to load and to a member away; rejected. The record-first rule
  gives the stickiness that matters, a returning lease.
- **A per-circuit policy leaf:** a leaf for one rule; rejected.
- **Balanced by group count:** blind to session load; rejected.
- **A weight leaf per user plane:** machinery for a heterogeneous pair
  nobody runs; the capability is the weight until it misdescribes a
  box.
- **Automatic rebalance above a threshold:** hitless per move but a
  route convergence each and an estate that moves by itself;
  rejected. **Automatic on member join:** the join is a backup
  joining; rejected.
- **The group names its pools:** two places naming pools; rejected.
  **A pool bound to several groups:** two owners of one prefix,
  against ADR 0038 point 4 and TR-459.2 3.3.3; rejected.
- **The shard design decided now:** a design for a limit nobody has
  measured; deferred with its condition. **RADIUS server weights with
  this package:** no starved server set; deferred with its condition.

## Amendment (2026-11-26, vbng #486): the tie, the writer's occasions, the leaf of a balanced group

Building point 6 showed three places where its text and point 7's did
not fit each other or the issue's exit. Brandon decided each through
the question tool on 2026-11-26, the recommendation taken every time.

1. **The tie** (point 6 said "ties by member name"). On a box with no
   subscriber every member carries zero sessions, so two groups created
   together both went to the first member name, and the spread the
   policy exists for only appeared after subscribers and a rebalance.
   A tie on the session load now goes, in order: to the group's
   current active member, so a rebalance never switches a group over
   for no gain; then to the member active for the fewest groups, which
   spreads groups created before any subscriber exists; then to the
   first member name. The count of groups is a tie breaker only: the
   load is still sessions, and "balanced by group count" stays
   rejected as the rule. Consequence, accepted: a third member joining
   two groups already spread one each takes nothing at a rebalance,
   since moving a whole group to an empty member lowers nobody's load;
   it takes a group when the rule gives it one (a member away, a
   member carrying two groups, a third group).

2. **When the writer acts outside the rebalance** (point 6 ran the
   rule "when a member joins or leaves"; point 7 has a joining or
   returning member take its share "at the next rebalance only"). A
   joiner carries no session, so the rule run at its join would hand
   it the group at once, against point 7. Point 7 holds: outside the
   rebalance the CP writes `active-member` only for a balanced group
   that has no usable one, that is, the leaf absent (the group's
   creation) or naming a user-plane that is no longer a member (the
   active member taken out of the group), and it writes as soon as one
   member is associated with its logical ports in the group reported
   up, which is also when a CP start or a late association finds such
   a group. A group whose active member is a member is never moved by
   a join, a return or a report; a fault is the Promoter's and the
   rest is the operator's rebalance. Consequence, accepted: where the
   members associate one after the other with the configuration
   already committed, the first to report takes every such group, and
   the spread is the operator's first rebalance.

3. **The leaf of a balanced group.** `active-member` is no longer
   mandatory in the schema; the verifier requires it of a pinned group
   and requires it to name a member there, as before. On a balanced
   group the operator may leave it out, and may write it: that is the
   operator-directed switchover of 4.4.5 trigger 1 (LB-19) and it
   stands until the next rebalance. No verifier reads the committing
   principal.

Made in Brandon's place while building, recorded for him to overrule:

- The enum values are `PINNED` and `BALANCED`: the YANG conventions
  (YM-13) take upper case, the ADR's lower case was prose.
- `placement BALANCED` with `track-logical-port` is refused at the
  commit: under tracking the members decide (4.5.47.3) and there is no
  active member for a policy to choose.
- A group none of whose members can serve keeps the active member it
  has, at the fill and at the rebalance: nobody is made active on a
  guess, as the Promoter promotes nobody on one. A member can serve
  when it is associated and every logical port it holds for the group
  is reported up, the Promoter's test (a port the report does not
  carry is not known up), which is stricter than the Place stage's.
- The load is the installed sessions by the group they carry, each
  group's counted on its active member; pending placements are left
  out, since a group is not switched over on a burst's tiebreak.
- The rebalance's output is the leaf-list `moved` (the groups, in name
  order) and `generation`, absent when nothing moved; a rebalance with
  nothing to move writes no generation. Its optional `message` input
  is appended to the generation's message, as the other actions carry
  one for the audit line.
