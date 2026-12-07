# ADR 0067 - The active member isolated from the core and the held switchover: DOWN for a lost core, promote-on-isolation, the serving member as the CP's own order

- Status: Accepted (2026-11-27, Brandon: six questions through the
  question tool in two calls, every recommendation taken); amended
  the same day with the code (three more questions): "this life" is
  the dataplane's, the Place stage is unchanged, a daemon restart and
  a flap after a restart move the group as any loss does; see the
  amendment at the end.
- Date: 2026-11-27
- Deciders: Brandon
- Issue: vbng #501
- Research: research/switchover-readiness.md, "The active member
  isolated, and the held switchover" (SWR-5, SWR-12, SWR-14 to
  SWR-19)
- Amends: ADR 0066 (points 1, 2, 4 and 7, and point 1 of its
  amendment), ADR 0065 (point 3: the member a group's control traffic
  leaves through)

## Context

Two problems were left by ADR 0066, and they need the same two
things.

An active member that loses its core keeps the group. Its access port
and its association are up, so no trigger fires and its subscribers'
upstream is dropped until an operator commits `active-member`. TR-459
names this a switchover trigger (4.4.5 trigger 7). Measured on
tests/43: the member reported NOT_READY 4.4 to 6.5 s after the cut and
the CP did nothing.

An operator's switchover onto a member that is not ready is run as
committed, and the group loses its upstream for as long as the
member's routing takes. It could not be held, because every reader in
the pipeline core takes the group's serving member from the configured
`active-member`: a held group's replies would leave through the member
that is still backup.

The first needs the CP to tell a member that failed from one that is
starting. The condition is NOT_READY in both cases today, and an agent
respawned under an active group reports it too. 6.9.18 already has the
two words: Not-ready, "the DBNG-UP is not-ready for state changes and
DBNG-CP must wait for operational condition of SGRP to return to
either up or down value, to make any changes for SGRP", and Down, "not
operational due to a failure. Possible failures: access/core network,
forwarding, routing". Moving a group off a member that says Not-ready
would be a change made while the CP was told to wait.

The second needs one definition of the member that serves a group,
for the reconciler, the pipeline and the Promoter, that can differ
from the configured leaf.

The member's read of a lost instance waited for the driver's five
second period in four of six measured cuts.

## Decision

**A member reports DOWN for a group when its core is lost and
NOT_READY only while it is starting; the CP promotes away from an
active member that reports DOWN under a leaf that defaults to true;
the member that serves a group is the one the CP has asked, read from
its own orders by every reader; the operator's switchover onto a
member that is not ready is held on that definition.**

1. **DOWN against NOT_READY** (SWR-14; amends ADR 0066 point 1). A
   member reports `SrgStatus.condition` DOWN, with the instance's
   reason in `detail`, when a network instance of one of the group's
   prefixes that was connected in this agent life is no longer
   connected. It reports NOT_READY while such an instance has not
   connected yet in this life, while the dataplane life's restore
   runs and while the group's own entity is pending. Both are computed
   from the instance and the restore, never from the role. The order
   of ADR 0066 stands (ERROR, DOWN, NOT_READY, UP). The CP's readiness
   rule is unchanged: ready is UP. No contract change.

2. **The trigger** (SWR-12, SWR-15; closes ADR 0066 point 7). A group
   gains `promote-on-isolation`, default true, the sibling of
   `promote-on-port-down` and `promote-on-member-loss`. When the
   member that serves the group reports it DOWN with every logical
   port it holds for the group reported up, the Promoter commits
   `active-member` to a ready member, as for its other triggers: one
   generation of `cp:access`, never reverted. Nothing under
   track-logical-port. NOT_READY is never a trigger.

3. **Nobody ready** (SWR-17). The promotion is owed (ADR 0066 point
   6): made when a member becomes ready while the serving member
   still reports DOWN, dropped when it recovers first. Both members
   isolated is this case, and nothing moves.

4. **No damping.** The move is made on the first such report. The
   detection contains the protocol's own timers, the target must be
   ready and a promotion never reverts. A hold time is reopened by a
   deployment that shows churn.

5. **The member acts on nothing by itself** (4.4.5, 4.4.7). An
   isolated member keeps the role it was asked to hold and reports.
   It does not hold the group backup, stop its offloaded control
   messages or withdraw. With both members isolated, the leaf off or
   a group of one, a self-demotion would drop every PPPoE session of
   the group for a core outage they survive today.

6. **The read of a loss** (SWR-16; amends ADR 0066 point 2). Once an
   instance is connected, the removal of a dynamic route from its
   table asks the driver for a read of the protocols, at most one a
   second. The period stays as the fallback for a session that
   carried no route.

7. **The serving member** (SWR-18, SWR-19; amends ADR 0065 point 3).
   The member that serves a group is the configured active member
   when the CP has requested it ACTIVE, else the member the CP last
   requested ACTIVE and has not yet requested BACKUP; with none, and
   under track-logical-port, the configured active member as today.
   One function (internal/contract, since the access component and
   the pipeline core both read it) over the configuration and the
   placed Srg entities, which are journaled, so a CP that restarts
   or takes over has the answer before any member reports. The
   pipeline core's `placement.active` is that answer: replies, the
   frames the CP originates, the drop of another member's punt, the
   Place stage's candidates and load, the accounting member and the
   session's forwarding member in state. The Promoter's triggers are
   keyed on it.

8. **The hold** (SWR-5; restores ADR 0066 point 4, replacing point 1
   of its amendment). When the configured active member is not ready
   for the group and the member that serves it reports it ACTIVE and
   UP, the reconciler requests nothing: the roles stay, the serving
   member stays, and the waiting list names the group, the member and
   its reason. The order runs when the member reports ready.
   `overlap-switchover` does not skip the wait. The commit is never
   refused. The hold ends too when the operator commits the leaf
   back, and when nobody reports the group ACTIVE (ADR 0066 point 5).

9. **The exit** is the note's: Go tests of the condition, the read,
   the serving member, the hold and the third trigger; on tests/43 or
   tests/03 the active member's core cut with its access up moving
   the group within the loss budget, both cut moving nothing, and an
   operator's switchover onto a member that is not ready leaving the
   roles, naming the wait, keeping a renewal of the group answered
   and completing by itself. The design is added to the "Readiness"
   section of design/access-handover-and-srg.md with the code.

Made in Brandon's place and recorded for him to overrule:

- The hold protects a serving member that is UP only. A move off a
  member that is DOWN or NOT_READY onto another that is not ready is
  run as committed.
- The Promoter's three triggers follow the serving member, so during
  a hold a fault of the member that holds the role is acted on, and
  in a group of three it may write a member other than the one the
  operator's held commit named.
- An agent that restarts while its core is already lost reports
  NOT_READY, not DOWN, and its group is not moved by this trigger;
  the reason is in its detail. (What "this life" is: amendment
  point 1.)
- The trigger reads the condition, not its cause. The only DOWN a
  member produces with its ports up today is the lost instance; a
  later cause of DOWN moves the group under the same leaf unless it
  is given its own.
- TR-459's third technique of 6.7.5.4 (an instance with no interface
  whose port has link is isolated at once) is not built. On the rig
  the member reported its core port down 0.3 s after the cut and its
  routes stayed for the OSPF dead interval. Explained with the code:
  a lab port is an af_packet interface that VPP keeps up without a
  carrier, so its tap and routes stay; a DPDK port takes its tap
  down and the read on a route's removal catches it.
- Under track-logical-port the pipeline keeps reading the configured
  leaf for what the CP originates, as it does today; whether that is
  right for a tracked group is its own issue.

## Consequences

- `osvbng-access` gains a leaf (a revision, hitless). srg.proto's
  comments on DOWN and NOT_READY change; no field does.
- An agent respawn under an active group, and a booting member, are
  never a trigger. A core loss is one within the protocol's detection
  plus a read.
- A group can sit with its configuration naming one member and
  another serving it, for as long as the named member is not ready.
  The operator reads it in the waiting list and in the members'
  state.
- The pipeline's view no longer depends on the configuration
  generation alone: it must refresh when the serving member moves.
- In a network where the SCi runs in band a core cut is also an
  association loss, and the partition cost of ADR 0046 is unchanged.

## Alternatives considered

- **NOT_READY for every cause:** against 6.9.18 for an active
  member, and a trigger on it fires on an agent respawn; rejected.
- **A cause field in the contract:** the two defined values already
  say it; rejected.
- **The leaf defaulting to false, or no leaf:** today's outage as the
  default, or policy hardcoded; rejected.
- **A hold time before the promotion:** a timer nobody asked for on a
  total outage; left until a deployment shows churn.
- **The member holds the group backup by itself when isolated:** the
  access side goes dark whenever nobody takes over; rejected.
- **The same only when the CP is lost too:** removes the overlap of
  an in-band partition and costs PPP sessions on a core blip during a
  CP outage; decided with ADR 0046 amendment point 10 at M2.
- **The serving member from the members' reports:** unknown to a CP
  that takes over, and a punt can precede its member's ACTIVE report;
  rejected.
- **Requested, and reported under tracking:** two sources for one
  fact; rejected until tracking has its own issue.
- **The five second period alone:** up to five seconds added after
  the protocol knows, against R-118; rejected.

## Amendment (2026-11-27, vbng #501's code): the dataplane life, the Place stage

Found while building, put to Brandon through the question tool, the
recommendation taken each time.

1. **Point 1, "this life" is the dataplane's.** An instance counts as
   lost when it was connected in the dataplane life that is running;
   a restore forgets what was connected. A VPP that restarted under
   an active group reports NOT_READY, a member starting, and the CP
   waits: promote-on-isolation does not move the group for a
   dataplane restart. Whether a restart of the active member's
   dataplane should move the group is 4.4.5 trigger 3, a policy of
   its own when somebody needs it. Rejected: counting per agent life,
   which folds trigger 3 into the isolation leaf.

2. **The Place stage is unchanged.** A circuit in several groups
   still places a new subscriber in a group whose serving member
   reports DOWN or NOT_READY when that member is associated with its
   ports up. With the leaf set the member is replaced within the
   protocol's detection, and with nobody ready a preference for the
   other group would put every new subscriber on one member, which no
   rebalance undoes. Reopened by a deployment that shows the need.

3. **Point 4 stands against two cases the suites showed.** With the
   leaf set and no hold time, a routing daemon killed on the serving
   member (bgpd, with graceful restart or without) is a lost core by
   point 1 and moves the group; and after a VPP kill the member
   returns UP, the core's BGP hold time then expires from the outage
   (nine seconds on the lab core), the session flaps and the group
   moves. Both are real losses of the member's converged BGP, each
   costs one switchover and nothing reverts. Kept as decided.
   tests/12-routing and tests/20-restart-survival clear the leaf on
   their group, since they prove graceful restart and a member's
   return to its role; tests/43 proves the trigger. Rejected: a
   daemon restart reported as NOT_READY (the flap after a dataplane
   restart would still move the group), a hold time (seconds added to
   every isolation), the leaf defaulting to false.

Built with the code and recorded here: the trigger also needs the
member to report the group ACTIVE, which tells a lost core from a
port that failed and came back (the member holds the group backup by
itself and reports the port up before the group follows); and the
VPP driver reports its groups NOT_READY from a VPP's death to the
next attachment's adoption, asking the API socket on each report.
