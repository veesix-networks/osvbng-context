# ADR 0066 - A member's readiness for a resilience group: the UP's NOT_READY condition, an instance connected when its protocols have converged, readiness gates a move and never a first activation

- Status: Accepted (2026-11-26, Brandon: five questions through the
  question tool in two calls, every recommendation taken); amended
  2026-11-27 (vbng #496's code, Brandon: three questions through the
  question tool): the switchover order's hold of point 4 moves to osvbng
  #501, a pending session is not a cause of NOT_READY, a BGP process
  with no neighbor waits for none; see the amendment at the end.
  Amended by ADR 0067 (vbng #501): DOWN for a lost core where point 1
  said NOT_READY, the read of a loss in point 2, the hold of point 4
  on the serving member, point 7 decided.
- Date: 2026-11-26
- Deciders: Brandon
- Issue: vbng #496
- Research: research/switchover-readiness.md (SWR-1 to SWR-13)
- Amends: ADR 0038 (point 8), ADR 0046 (point 2), ADR 0065 (point 6
  and its amendment)

## Context

A group's active role must move only onto a member that can serve it.
Three writers move it: the operator's commit of `active-member`, the
Promoter after a fault (ADR 0038 point 9, ADR 0046 point 2) and the
Balancer (ADR 0065 points 6 and 7). All three hold a member able once
it is associated and its logical ports in the group are reported up,
and the switchover order activates whatever member the leaf names.

On tests/43-load-balancing a rebalance four seconds after a stopped
member's dataplane restarted moved a group onto it before its routing
was back: 2.4 s of upstream lost, against 2 packets onto a routing
member. Measured for the note, twice: a booted member passes today's
test 2.4 to 2.8 s after its boot, has its first route at 7.9 to 8.5 s
and is in the core's BGP table with its pools at 9.0 to 9.5 s. It
also reports its ports up about a second before its restore from the
mirror has finished.

TR-459 gives the UP the words. Per group, the operational condition
has a value Not-ready, "the DBNG-UP is not-ready for state changes"
(6.9.18, R-33, R-119). Per network instance, the connectivity status
says connected or isolated and "can be used to derive a desired
resilience state on the DBNG-CP" (R-36, R-118, 6.7.5.4). Both exist
in the contract: `SrgStatus.CONDITION_NOT_READY`, which nothing
produces, and `NetworkInstanceStatus`, which the UP sends (RT-13:
connected while the instance's kernel table holds one route from a
dynamic protocol) and the CP records "with no automatic action" (ADR
0038 point 8). v0 elected by priority at the first heartbeat and
preempted with no hold and no look at the node's routing.

## Decision

**A member says per group whether it is ready, in the condition the
specification defines for it; a network instance is connected when
its routing protocols have converged; every writer of the active role
passes over a member that is not ready when the move is away from a
member that holds the role, and a promotion that found nobody ready
is made when somebody is.**

1. **The signal** (SWR-1, SWR-9, SWR-10, SWR-11). A member reports
   `SrgStatus.condition` NOT_READY, with the reason in `detail`,
   while it could not serve the group if made active. Two causes
   today: a network instance of one of the group's prefixes
   (`SrgPrefix.vrf_id`) is not connected on this UP, and the current
   dataplane life has not finished restoring or applying the group's
   entities. A UP that knows another cause reports it in the same
   value. No contract field is added and no capability: a UP that
   never reports the value (the mock, an older agent, a dataplane
   with no routing stack) is ready whenever its condition is UP, as
   today. ERROR and DOWN keep their meaning and outrank NOT_READY in
   the one condition a group has.

2. **Connected** (SWR-2, SWR-4, SWR-13; amends ADR 0038 point 8). An
   instance is connected when, for each dynamic protocol the CP
   configured in it on this UP, at least one neighbor has converged
   (OSPF and OSPFv3 Full, IS-IS Up, BGP Established with the
   End-of-RIB received and sent for an address family the instance
   carries, rfc4724 section 2) and its table holds a route from a
   dynamic protocol, as before. "At least one" is 6.7.5.4's reading:
   one dead route reflector does not hold a member out. The routing
   driver answers behind its interface; the FRR driver reads vtysh
   JSON on a kernel route event and on the period of its daemon
   watch. `NetworkInstanceStatus.healthy` carries the same answer:
   one definition, two reports. An instance with no dynamic protocol
   is not reported and holds nothing back. No ZAPI client and no BMP
   decoder (ADR 0038 point 8 otherwise stands).

3. **The rule on the CP** (SWR-3, SWR-7). A member is ready for a
   group when it is associated, every logical port it holds for the
   group is reported up and its condition for the group is UP. The
   Promoter's target and the Balancer's candidates are the ready
   members (amends ADR 0046 point 2 and ADR 0065 point 6). The CP
   still takes no action on `NetworkInstanceStatus` itself.

4. **The switchover order** (SWR-5, SWR-8). When the configured
   active member is not ready and another member reports the group
   ACTIVE, the reconciler leaves the roles as they are and names the
   group in its waiting list with the member's reason; it requests
   the change when the member reports ready. `overlap-switchover`
   skips the wait for the ACTIVE report as before and does not skip
   this one. The commit is never refused: configuration does not
   depend on runtime state, and the move happens by itself when it
   can.

5. **Readiness gates a move only** (SWR-8). When no member reports
   the group ACTIVE (its first activation, a site cold start, a group
   of one member), the configured active member is activated whatever
   its readiness, and the Balancer's fill of a group with no usable
   active member falls back to today's test when nobody is ready.
   Nothing better exists to wait for, and a user-plane with a dead
   uplink still serves its access side.

6. **A promotion waits for a ready member** (SWR-6). A promotion that
   found no ready member is made when one becomes ready, if the cause
   still holds: the active member is still lost (declared by this CP
   and not re-associated) or still reports the port down. The
   Promoter looks on each member report; what it remembers is the
   members this CP declared lost, in memory. A CP that takes over
   declares loss itself by ADR 0046's rules and remembers nothing
   from its predecessor.

7. **The active member becoming isolated** (SWR-12, 4.4.5 trigger 7,
   4.4.7) is vbng #501, after this issue's code: the leaf, its
   default, the UP's independent action and what the Place stage does
   with a group whose active member is not ready. Until then an
   active member that reports NOT_READY keeps the group, as an
   isolated one does today.

8. **The exit.** Go tests of the three readers and the retried
   promotion in internal/cp/access, of the condition and the
   instance rule in internal/agent and internal/routing/frr;
   tests/43-load-balancing with the rebalance issued the moment the
   stopped member's dataplane is back, inside the one-second loss
   budget, `Member Routes Again` removed; tests/20 and tests/03
   green. The design is a "Readiness" section of
   design/access-handover-and-srg.md mapping SWR-1 to SWR-13, written
   with the code.

Made in Brandon's place and recorded for him to overrule: the order
of conditions (ERROR, DOWN, NOT_READY, UP); `healthy` following the
new meaning of connected rather than keeping the old one beside it;
the Place stage left unchanged; the Balancer's fallback when nobody
is ready at a fill; the lost-member memory being process-local; the
FRR driver's read on its existing watch period rather than a new
timer.

## Consequences

- No contract change. srg.proto's comment on NOT_READY and
  osvbng-access's enum description gain the 6.9.18 meaning (the YANG
  text is a revision; the value exists).
- A member is passed over for six to seven seconds after a boot on
  the lab, and for as long as its BGP takes on a real table. An
  operator's switchover onto such a member waits that long and says
  why.
- The UP agent folds two more inputs into `srgStatuses`; the FRR
  driver runs two or three vtysh shows per evaluation, on route
  events and on a period, off the stream loop.
- An instance whose only BGP neighbors never send an End-of-RIB is
  never connected under this rule. FRR sends it by default and
  rfc4724 recommends it of every speaker; a core that does not is
  the reopening condition for tracked prefixes (the note's option
  2c).
- The Promoter gains state, the set of lost members, where it had
  none.
- SWR-12 stays open with vbng #501.

## Alternatives considered

- **The CP derives readiness from the instance status:** no UP
  change, but blind to the restore, a new leaf for the reason and a
  CP that must know which instances a group needs; rejected.
- **Both signals checked:** two sources for one fact; rejected.
- **Any dynamic route (the rule as it was):** leaves the BGP exchange
  uncovered, a second on the lab and far more on a full table;
  rejected.
- **Tracked prefixes per instance:** explicit, but silent on the
  member's own advertisement and a leaf to configure before a
  default deployment is safe; kept for the operator who needs it.
- **A settle time after the first route:** too short or too long by
  construction; rejected.
- **Refuse the commit of a not-ready active member:** a verifier
  reading runtime state, so a configuration that loads today fails
  to load after a restart; rejected.
- **Readiness gates every activation:** a site with its core down
  admits nobody and a lab without routing never activates; rejected.
- **The promotion stays an event:** the gate would turn a six second
  boot into an outage until an operator acts; rejected.
- **The isolation trigger in this issue:** a second feature with its
  own flap analysis; its own issue.

## Amendment (2026-11-27, vbng #496's code): the operator's switchover is not held yet, what holds a group, a BGP process without neighbors

Found while building, put to Brandon through the question tool, the
recommendation taken each time.

1. **Point 4 is deferred to vbng #501.** The switchover order does
   not hold an operator's move onto a member that is not ready; the
   commit is run as before. The pipeline core reads the configured
   `active-member` for every reply, for the duplicate punt of ADR
   0065 point 3 and for the accounting member (internal/cp/pipeline
   place.go `forwarding`, `isActive`). During a hold the configuration
   names the new member while the old one still holds the role, so
   the held group's DHCP and PPPoE control traffic would leave through
   the member that is still backup and the real active member's punts
   would be dropped, for as long as the hold lasts, which is for ever
   when the member's BGP never comes up: forwarding would continue
   and every lease of the group would expire. The hold needs the
   pipeline to follow the member that holds the role, which is the
   question vbng #501 already owns (what the pipeline does with a
   group whose active member is not ready), so the two are designed
   once there. SWR-5 stays open with it. Until then: the Promoter and
   the Balancer never write a member that is not ready (point 3,
   built), the member's condition and detail are in its operational
   state for the operator to read first, and the CP logs once when a
   member takes the active role while it reports NOT_READY.
   Alternatives rejected: the hold with a runtime overlay in the
   pipeline in this issue (a second feature on the shared path), the
   hold with the pipeline unchanged (a dead control plane for the
   held group).

2. **Point 1, what holds a group.** The member reports NOT_READY for
   three causes: the current dataplane life's restore has not
   returned, the group's own Srg entity is pending, a network instance
   of one of the group's prefixes is not connected. A pending session
   entity is not a cause: one session the dataplane keeps refusing
   would hold the member out of every promotion of its group, and a
   whole group's failover would be lost to one broken session.

3. **Point 2, a BGP process with no neighbor of its own** (an L3VPN
   VRF fed by the default instance's VPN import, ADR 0057) waits for
   no neighbor: the dynamic route in its table is its evidence, as
   before. Following the default instance's convergence was rejected:
   it couples two instances and has the driver know which one carries
   the VPN families.

Made in Brandon's place while building, recorded for him to overrule:

- A member whose report does not carry the group at all is not ready
  for it (the group is not held yet). Before, the ports alone
  decided.
- The Promoter's memory of point 6 is the promotion that is owed, per
  group, not a set of lost members: it holds exactly what a retry
  needs and nothing about a loss that moved its groups.
- A promotion owed for a new state epoch (R-174) is dropped when the
  member reports again, as for an association loss: the cause of
  point 6 is "not re-associated", and a member that lost its state
  has re-associated by the time it is declared.
- An agent that just started reports its instances not connected
  until its first read of the protocols, a moment later; the active
  member keeps its group through it (point 7).
- IS-IS is not read: no CP module produces an IS-IS instance yet. It
  joins the connected rule with its YANG.
- A vtysh show that cannot be run leaves the last answer standing; a
  timeout never flaps a group's readiness.
- `osvbng-access` goes to 0.8.1 for the enum's description.
