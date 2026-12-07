# ADR 0049 - The operator restarts a UP's dataplane by an action the agent carries out

- Status: Accepted
- Date: 2026-11-02
- Deciders: Brandon

## Context

A dataplane-restart change (ADR 0048) is accepted, staged and reported
as `pending-dataplane-restart` until the UP's dataplane starts a new
life. ADR 0022 point 3 says it takes effect "through an operator
action, ideally an SRG switchover that moves the group to the other
member first", and "nothing restarts the dataplane silently". ADR 0048
point 8 queued the action (vbng #324). Today the only restart is out
of band, killing VPP on the box, which a Kubernetes operator cannot
do through the management plane, which is not audited, and which
nothing stops on a member that forwards.

research/up-dataplane-restart.md (DPR-1 to DPR-9) reads the action
path of ADR 0044 point 8 end to end, VPP's SIGTERM handling and its
`control_ping_reply` pid at the pinned tree, and v0, whose only
restart was a systemd stop and start inside the upgrade runner with
no check of what the node forwarded.

## Decision

**`user-planes/user-plane[name]/restart-dataplane` is an rfc7950
action. The CP refuses it for a UP that cannot restart its dataplane
or that forwards without the acknowledgement, sends a consumed-once
`DataplaneRestart` Action to the agent, and answers when the UP
reports a new dataplane life. The driver stops the VPP it is attached
to with SIGTERM and the next launch takes the held settings.**

1. **Placement** (DPR-1): the action sits on the user-plane entry,
   which exists in the operational state whenever the UP is
   configured. Under `dataplane/` it would answer NotFound (rfc8342
   6.2) on a UP running the defaults.
2. **Input and output** (DPR-1, DPR-6): input `message` (the audit
   line) and `acknowledge-disruption` (boolean, default false);
   output `dataplane-epoch` (the life the UP reported after the
   restart) and `pending-dataplane-restart` (that report's bit,
   false when the staged settings took).
3. **The refusal** (DPR-2): a UP forwards when its last StatusReport
   holds any group ACTIVE or an ungrouped circuit is placed on it,
   the two cases `forwarding-member` names. The action on such a UP
   without `acknowledge-disruption` fails FailedPrecondition naming
   the groups and circuits. It reads the members' own reports and
   the placement, never the configured active member, so it is right
   in both directions of a switchover and refuses both members during
   the 4.5.47.2 overlap. A single-UP deployment always needs the
   acknowledgement: everything it carries stops for the restart. A UP
   that is not associated fails Unavailable.
4. **Who stops it** (DPR-4, DPR-5): the agent, on a new `Action` kind
   `DataplaneRestart` (empty, a minor contract version), calls
   `Dataplane.RestartDataplane`. The VPP driver asks the VPP it is
   attached to for its pid (`control_ping_reply.vpe_pid`, whichever
   agent life launched it), sends SIGTERM (VPP's clean exit through
   its main loop), SIGKILL when the process is still alive after
   10 s, and ends the attachment at once so the next Run launches with
   the settings it holds (ADR 0048 point 4). The agent and the routing
   stack keep running (ADR 0038 point 10). Refused with launch off.
5. **A UP that cannot** (DPR-3): `Capabilities.dataplane_restart`,
   true from the VPP driver with launch on, false from the mock and
   from a driver attaching to a VPP it does not launch. The CP refuses
   the action for a UP whose Hello says false with FailedPrecondition
   before anything is sent.
6. **The outcome** (DPR-6): an SCi Action is never acknowledged, so
   the CP records the dataplane epoch of the UP's last report, sends
   the Action, and answers when a report carries a newer epoch, within
   the action timeout; none in time is DeadlineExceeded, never a
   claimed success.
7. **Nothing pending is no refusal**: the restart is also the
   operator's recovery of a wedged dataplane, and the output says
   what it took.
8. **The procedure** (DPR-7, DPR-8): switch each group away, restart
   the drained member, wait for the answer, switch back. The mirror
   returns every session and every group in its requested state, and
   the switchover back waits on the member's own report (4.5.47.2).

## Consequences

- tests/02's staged case is realized by the action (refused, then
  acknowledged) instead of killing VPP; tests/03 runs the procedure
  with the refusal on the active member first.
- Contract: the `DataplaneRestart` Action kind and
  `Capabilities.dataplane_restart`, both minor.
- While a drained member restarts, its groups have no backup: an
  active member failing in that window is the outage one member
  gives. The procedure is one member at a time.
- The CP's handler waits up to the action timeout (30 s); a VPP that
  takes longer to relaunch answers DeadlineExceeded although the
  restart goes on, and the leaf tells the rest.
- `pending-dataplane-restart`'s description is corrected to ADR 0048
  point 7's rule (DPR-9).

## Alternatives considered

- **`dataplane/restart`:** NotFound on a UP with no launch settings.
- **An `acknowledge-impact` leaf-list:** the commit's vocabulary for
  a call with no diff to classify.
- **Refuse on an active group only:** a single-UP box restarts
  unacknowledged, the silent outage ADR 0022 forbids.
- **Refuse on sessions forwarded:** misses an active group or a
  circuit with no session yet, whose arrivals still go unanswered.
- **The CP deletes the pod:** restarts the agent and routing too,
  needs Kubernetes credentials in the CP, nothing on bare metal.
- **An ActionResult reply message:** a second reply path for one
  action; the epoch is already the record.
- **Answer once sent:** not an outcome from the records (OS-32).
