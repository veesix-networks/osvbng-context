# Research note: the operator's dataplane restart (UP lifecycle)

Written before implementation, per ADR 0024.

- Issue: vbng #324
- Phase 1 step or work package: step 7 follow-up (the realization of
  a staged dataplane-restart change, ADR 0048 point 8)
- Feeds ADRs: 0049

## Question

A dataplane-restart change (ADR 0048, #237) is accepted, staged and
reported as `pending-dataplane-restart` until the UP's dataplane
starts a new life. ADR 0022 point 3 names "an operator action" as the
step that takes it, ideally after an SRG switchover moved the group
away, and ADR 0048 point 8 queues that action. Today the only restart
is out of band: kill VPP on the box (tests/02 and tests/19 do exactly
that), which no operator of a Kubernetes deployment can do through the
management plane, which is not audited, and which nothing stops on a
member forwarding for a group. What must be settled: the action's
YANG and SCi shape, who stops the dataplane and how, what the refusal
on a member that forwards reads, how the operator learns the outcome,
and how a UP that cannot restart its dataplane (the mock, a VPP the
driver does not launch) says so.

## Sources read

- ADR 0022 point 3 (impact classes; "a dataplane-restart change is
  staged, not applied: it takes effect through an operator action,
  ideally an SRG switchover that moves the group to the other member
  first (ADR 0021), so even a VPP restart is hitless at the service
  level. Nothing restarts the dataplane silently.").
- ADR 0048 points 4, 6, 7, 8 and 9; research/up-launch-settings.md
  "What a restart costs the sessions on the member" (about 5 s
  without forwarding on the lab, sessions survive, an aggressive PPPoE
  client may not).
- ADR 0044 point 8 and design/operational-state.md "The operator's
  actions (#230)": rfc7950 7.15 actions on the node they act on, one
  `Action` RPC on `osvbng.mi.v1`, the node MUST exist in the operational
  state (rfc8342 6.2), FailedPrecondition for an action with nothing
  to act on, every action reporting its outcome from the records
  (OS-32), audit line per call (OS-33).
- research/specs: rfc7950 7.15 (action, input, output; allowed under
  a keyed list entry), rfc8342 6.2.
- The SrgAnnounce path end to end: internal/cp/access/announce.go
  (the handler reads the members' own reports, never the configured
  active member), internal/cp/server.go `Announce` (a consumed-once
  Action on the member's stream, never acknowledged),
  api/proto/osvbng/up/v1/sci.proto `Action` ("consumed-once operation,
  not desired state ... kept deliberately rare"), internal/agent
  routing.go `runAction` (off the stream loop, the dataplane's refusal
  a log line), internal/agent/dataplane.go `AnnounceSrg`, the Mock.
- internal/dataplane/vpp launch.go (`ensureVPP`, `launchVPP`: VPP in
  its own session, deliberately not tied to the agent; the launch
  record) and driver.go `Run` (a dead VPP ends the attachment on the
  liveness poll, every `livenessInterval`; the next Run launches).
- internal/cp/gnmi/action.go (`actionTimeout` 30 s; the existence
  check by assembling the state under the node).
- internal/cp/pipeline/state.go `forwarding-member` ("the group's
  active member, or the UP holding the circuit when ungrouped");
  internal/cp/access/access.go `Placer` (`PlacedEntities`,
  `SrgOperational`).
- design/up-contract.md modeling rules 1 (desired state, not verbs;
  Actions only for events by nature), 5 (capability-gated), 7 (adding
  a message or field is minor), 8 (dataplane-neutral vocabulary).
- VPP at the osvbng-vpp pin (build volume tree):
  - src/vlib/unix/main.c `unix_signal_handler`: SIGTERM once the main
    loop is set up sets `main_loop_exit_now` (a clean exit through the
    main loop's exit functions, "received SIGTERM from PID ...,
    exiting..."); an early SIGTERM is ignored; SIGINT, SIGQUIT and
    SIGHUP are fatal paths (`os_exit`).
  - src/vlibmemory/memclnt_api.c `vl_api_control_ping_t_handler`:
    the reply carries `vpe_pid = getpid ()`, the pid of the VPP that
    answered (binapi memclnt `ControlPingReply.VpePID`).
- osvbng v0 at bbcf9e00: pkg/upgrade/runner.go `restartVPP`
  (systemctl stop and start of vpp.service inside the upgrade flow)
  and the absence of any operator restart.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| DPR-1 | The restart is an operator action on the UP it restarts, an rfc7950 action invoked by the mi Action RPC and audit-logged with principal, target and outcome | ADR 0022.3; ADR 0044.8; OS-31, OS-33 | done | internal/cp/userplanes TestRestartActionRefusesAForwardingUPAndAnswersTheNewEpoch (path and output against the schema); tests/02-recovery The Staged Commit Shows Pending Dataplane Restart Until Acknowledged (through the mi Action RPC) |
| DPR-2 | Nothing restarts a forwarding dataplane silently: the action on a UP that forwards (a group its last StatusReport holds ACTIVE, or an ungrouped circuit placed on it) is refused with FailedPrecondition naming what it forwards, unless the input acknowledges the disruption | ADR 0022.3; ADR 0021; vbng #324 Done when | done | internal/cp/userplanes TestRestartActionRefusesAForwardingUPAndAnswersTheNewEpoch; tests/03-srg-switchover The Active Member's Dataplane Restart Is Refused; tests/02-recovery staged case (a circuit in no group refused, then acknowledged) |
| DPR-3 | A UP that cannot restart its dataplane advertises so, and the CP refuses the action for it before anything is sent (the mock; a VPP the driver does not launch) | up-contract.md rule 5; ULS-8 stance | done | internal/cp/userplanes TestRestartActionRefusesAForwardingUPAndAnswersTheNewEpoch; internal/dataplane/vpp TestRestartDataplaneRefusals; internal/agent TestDataplaneRestartActionReachesTheDataplane (the mock); deploy/compose/check.sh |
| DPR-4 | The action reaches the UP as a consumed-once SCi Action naming nothing node-local; the contract change is minor | up-contract.md rules 1, 2, 7; sci.proto Action; CLAUDE.md rule 5 | done | internal/cp TestDataplaneRestartReachesTheUPsStream; internal/agent TestDataplaneRestartActionReachesTheDataplane |
| DPR-5 | The driver stops exactly the dataplane it is attached to, by VPP's clean exit (SIGTERM), forced after a bound, and the next launch renders the settings it holds | VPP unix/main.c, memclnt_api.c; ADR 0048.4 | done | internal/dataplane/vpp TestRestartDataplaneStopsTheAttachedVPP, TestRestartDataplaneKillsAVPPThatIgnoresSigterm, TestRestartDataplaneFailures; tests/02-recovery staged case (a new VPP pid, startup.conf and show threads carry the settings) |
| DPR-6 | The action answers from the records: the new dataplane epoch the UP reports and the pending bit of that report; no new life within the bound is an error, never a claimed success | OS-32; ADR 0048.7 | done | internal/cp/userplanes TestRestartActionRefusesAForwardingUPAndAnswersTheNewEpoch (new epoch, pending bit, DeadlineExceeded); tests/02-recovery and tests/03-srg-switchover (the answer's epoch is the state's) |
| DPR-7 | The sessions and groups on the member survive the restart: reprogrammed from the mirror, every group back in the state the CP requests | UPS-9; ADR 0021; ADR 0022.1 | done | tests/03-srg-switchover The Drained Member's Dataplane Restarts Without Touching The Sessions (sessions back in VPP, the group BACKUP); tests/02-recovery staged case (session back from the mirror, routing back with FRR untouched) |
| DPR-8 | The two-member procedure is hitless at the service level: switch the group away, restart the drained member, switch back | ADR 0022.3; ADR 0021 | done | tests/03-srg-switchover The Drained Member's Dataplane Restarts Without Touching The Sessions (loss within the move's second, no flap) and the switchover back cases onto the restarted member |
| DPR-9 | `pending-dataplane-restart`'s description states the rule ADR 0048 point 7 decided (the UP's bit), not the deleted time rule | ADR 0048.7 | done | osvbng-user-planes 0.5.0 pending-dataplane-restart description; internal/cp/userplanes TestPendingDataplaneRestart |

## Options the spec leaves open, and the choice

No standard governs this: TR-459 4.2.3.1 keeps the UP's hardware off
the CP and says nothing of restarting a UP's dataplane. The choices
are ours. Each went to the grill (Brandon, 2026-11-02, through the
question tool); every recommendation below was taken, with tests/03
asserting the refusal on the active member before the procedure, and
ADR 0049 records them.

1. **Where the action sits.** (a) `user-planes/user-plane[name]/
   restart-dataplane`; (b) `user-plane[name]/dataplane/restart`.
   The `dataplane` container exists in the operational state only
   when launch settings are configured, so (b) would answer NotFound
   (rfc8342 6.2) on a UP running the defaults, which is the UP an
   operator most often restarts to recover. Recommendation (a): the
   user-plane entry exists whenever the UP is configured.
2. **Input and output.** Input: `message` (the audit line, as every
   action) and `acknowledge-disruption` (boolean, default false).
   Output: `dataplane-epoch` (the new life the UP reported) and
   `pending-dataplane-restart` (that report's bit, false when the
   settings took). Alternative: reuse the commit's vocabulary, an
   `acknowledge-impact` leaf-list taking `entity-disruptive`. The
   restart is not an entity change and has no diff to classify;
   a boolean that says what is accepted reads plainer.
3. **What "forwards" means for the refusal.** (a) Any group the UP's
   last StatusReport holds ACTIVE, or any ungrouped circuit placed on
   it (the two cases `forwarding-member` names); (b) groups only, as
   the issue's wording; (c) any session forwarded through it. (b)
   lets a single-UP deployment, where every circuit is ungrouped, be
   restarted unacknowledged, which is the silent outage ADR 0022
   forbids. (c) misses an active group or a circuit with no session
   yet, whose arrivals still go unanswered for the outage.
   Recommendation (a), read from the members' own reports and the
   placement, the same sources the announce reads, never the
   configured active member (which may not hold the group yet across
   a switchover). A UP that is not associated is Unavailable.
4. **Who stops the dataplane.** (a) The agent, through a new SCi
   Action kind handed to `Dataplane.RestartDataplane`, the driver
   stopping the VPP it supervises; (b) the CP through Kubernetes
   (delete the pod). (b) restarts the agent and the routing stack too
   (ADR 0038 point 10 keeps them across a dataplane restart), needs
   Kubernetes credentials in the CP and does nothing on bare metal
   (ADR 0003). Recommendation (a).
5. **How the driver stops VPP.** The VPP may be one this agent life
   launched or one it adopted (an agent restart, ADR 0022). The pid
   the attached VPP gives in its `control_ping_reply` is the pid of
   the process the driver is talking to, whichever life launched it,
   with no record to go stale. SIGTERM is VPP's clean exit; a VPP
   still alive after a bound (10 s) is killed. The driver then ends
   the attachment at once rather than waiting out the liveness poll,
   so the next Run launches within the agent's retry. Refused with
   launch off (something else owns the process, as ADR 0048 point 6
   refuses the settings).
6. **How the operator learns the outcome, and the refusal from a UP
   that cannot.** An SCi Action is never acknowledged (sci.proto).
   (a) The CP records the dataplane epoch of the UP's last report,
   sends the Action and answers when a report carries a newer epoch,
   bounded by the action timeout; a UP that cannot restart is known
   before sending by a capability bit (`dataplane_restart`, true from
   the VPP driver with launch on, false from the mock). (b) A new
   UP-to-CP ActionResult message: a second reply path for one action.
   Recommendation (a): the epoch is the record the outcome is (OS-32),
   and the capability is how every other UP limit reaches the CP
   (rule 5).
7. **A restart with nothing pending.** Allowed: the restart is also
   the operator's recovery of a wedged dataplane; the output's pending
   bit says what the restart took. No refusal for "nothing staged".

## What the restart costs, and the procedure

research/up-launch-settings.md measured about 5 s without forwarding
for a SIGKILL, which includes the liveness poll (3 s) the driver's own
stop removes. On a member that holds every group backup and has no
ungrouped circuit, nothing it forwards stops: the backup member punts
nothing and answers nothing (tests/03 "Backup Member Punts Nothing").
While the drained member restarts its groups have no backup: a failure
of the active member in that window is the outage a single member
gives. After the restart the mirror reprograms every session and every
group in the state the CP requests (backup), and the CP's switchover
back waits on the member's own report (4.5.47.2), so the procedure
is hitless at the service level: switch away, restart, wait for the
new epoch, switch back.

## v0 behavior and audited defects

osvbng v0 (bbcf9e00) had no operator restart. The only restart is in
the upgrade runner (pkg/upgrade/runner.go `restartVPP`): `systemctl
stop --no-block vpp.service`, poll, start, then restart FRR because
`PartOf=vpp.service` cascade-stopped it. Defects for this note:

1. No check of what the node forwards: an upgrade restarts a member
   holding an active group as readily as a drained one.
2. Tied to systemd units; nothing for a container deployment.
3. The routing stack stops with the dataplane and is restarted by
   hand, so the node's routes are withdrawn for the outage.
4. The outcome is "the unit is active", not the dataplane's own
   report.

## Oracles and real equipment

No protocol oracle applies. The dataplane is the oracle: VPP's pid
before and after (a new process), the new life's startup.conf and
`show threads` (the staged settings took), the dataplane epoch on the
UP's log and in the state, bngblaster's traffic across the procedure
on tests/03.

## No-lock-in and resilience answers

- A second access protocol: untouched; the refusal reads groups and
  circuits, never a protocol.
- A second transport: untouched; a circuit is placed whatever its
  transport.
- A non-VPP UP: the Action names no mechanism ("restart your
  dataplane"); a UP whose dataplane the agent does not own advertises
  false and is refused at the CP (option 6).
- Hardcoded policy: none. Whether to restart a forwarding member is
  the operator's acknowledgement, not a rule of ours; the stop bound
  is the driver's (a VPP that ignores SIGTERM for 10 s is wedged).
- Resilience (rule 10): the refusal follows the members' own reports,
  so it is right in both directions of a switchover and during the
  overlap (both members reporting ACTIVE refuses both). The restarted
  member returns every group in its requested state from the mirror.
  A CP failover mid-action loses the waiting call, not the restart:
  the UP restarts and reports, the new CP reads the report. Nothing
  is projected; the Action is to one UP.

## Exit

- Unit tests: the handler's refusals (not associated, capability
  false, forwarding without the acknowledgement) and its wait for the
  new epoch; the agent's dispatch to the dataplane and the mock's
  refusal; the driver's stop of the attached pid (a stand-in process)
  and its refusal with launch off.
- tests/02 "The Staged Commit Shows Pending Dataplane Restart Until
  Acknowledged" driven by the action instead of Kill VPP, with the
  refusal on the forwarding UP and the acknowledged restart.
- tests/03: switchover to up2, the action on up1 (refused while it
  was active, accepted drained), the new epoch on up1, switchover
  back, the sessions forwarding throughout.
- The compose rig: the action refused for the mock by capability.
