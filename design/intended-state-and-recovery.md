# Intended state, recovery and change impact

Living design for ADR 0022, with ADR 0019 (config reconcile), ADR
0011 (journal), ADR 0010 (association and audit), ADR 0015 (driver-
rendered dataplane) and ADR 0021 (resilience on every step). Written
2026-10-16 after verifying the current behavior in code and in the
layer-3 lab.

## The question

Three processes can die: the CP, the UP agent, and VPP. A new
configuration can be redeployed at any time. The guarantee to build
is that in every case the system converges back to the intended
state, and that the dataplane never drops for a reason the operator
did not accept.

## Where osvbng stood before step 1b (facts, 2026-10-16 morning)

| Event | What happens now | Verdict |
| --- | --- | --- |
| CP restart | `internal/cp/server.go` recover replays the journal; the agent is not in the packet path, so VPP keeps forwarding; re-association is a full sync (`server.go`, FullSync always true); unchanged re-asserts are no-ops in the driver (`entities.go`, "full-sync re-assert, nothing changed") | hitless; assert it in the lab |
| UP agent restart | `driver.go` Run in launch mode launches VPP and `defer stop()` kills it; on attach `circuits.reset()` then `establishPorts` recreates host ports over binapi; no adoption | dataplane restart; gap |
| VPP crash | shm identity check ends the epoch (`driver.go`, "shm region was replaced"); `agent.ResetApplied`; next full sync from the CP rebuilds everything; no local copy on the UP | needs the CP; gap against ADR 0003 |
| CP and VPP down together | VPP recovery waits for the CP | gap |
| Config redeploy | ADR 0019 reconcilers against observed state; no impact classes yet | undefined for disruptive changes |

## Where osvbng stands after step 1b (2026-10-16, osvbng PRs 71 to 73)

| Event | What happens now | Proof |
| --- | --- | --- |
| CP restart | journal replay, re-association, full sync of no-ops, digest audit clean; traffic never pauses | tests/02-recovery cp-kill |
| UP agent restart | VPP untouched (own session, tini reaps it); the new agent adopts ports, circuits, core interfaces, VRFs and sessions from the dumps and re-applies its mirror with nothing programmed; traffic never pauses | tests/02-recovery agent-kill |
| VPP crash, CP up | the API socket refuses, the driver relaunches, the region identity is new, the mirror is reprogrammed in dependency order, the CP audits clean | tests/02-recovery vpp-kill |
| VPP crash, CP down | as above with no association; the session route is back before the CP returns; the CP then audits clean | tests/02-recovery vpp-kill-cp-down |
| Config redeploy | impact classes and the acknowledgement gate live in the datastore (CFG-45, PR 67); the rig assertion joins at step 2 with the first entity-disruptive leaf | internal/cp/config tests |

Two things the suite found that the unit tests could not: a VPP
killed with -9 leaves its region file behind, so identity alone never
notices the dead dataplane (the driver now probes the API socket on
every liveness tick); and a restore that parks refusals for the SCi
retry ticker never converges while the CP is down (the restore now
repeats passes until no progress). Both are why the matrix is an exit
criterion and not a checklist.

## Target behavior

### Recovery

| Event | Target |
| --- | --- |
| CP restart or failover | Journal replay or lease takeover (ADR 0011); UP unaffected; full sync or generation resume; audit digest confirms convergence |
| UP agent restart | VPP untouched (supervised independently); driver adopts live state, rebuilds the handle map from the dataplane, reconciles mirror against observed; no reprogram unless drift |
| VPP crash | Supervisor restarts VPP; driver sees a new punt region, declares a new epoch; agent reprograms from the local mirror immediately; reconciles with the CP when reachable; sessions back within the VPP restart time whether or not the CP is up |
| CP and VPP down | As VPP crash, from the mirror; CP catches up later |
| Whole node restart | Mirror on local disk; as VPP crash once the agent starts |
| CP state lost (new CP state epoch in Welcome) | ADR 0026, TR-459 R-173: the UP deletes its session-class entities (ipoe_session, pppoe_session, l2tp_tunnel, l2tp_session, nat_mapping) from the dataplane and the mirror, keeps configuration entities, deletes its resilience groups after the sessions and commits the routing stack without them, so their prefixes are withdrawn (ADR 0046 point 3, vbng #273), then syncs, which re-creates the groups the CP still places; subscribers re-establish |
| (either R-173 event) | A routing commit refused during the teardown is retried on the stream's tick once the CP is back and on the fault watcher's one-second tick while it is away (agent.go `tearDownSessions`, `WatchFaults`) |
| CP away longer than the fault window (agent `-cp-fault-window`, default 15 minutes) | ADR 0026, R-173: the UP holds course until the window expires, then deletes its session-class entities and groups the same way |
| UP state lost (new UP state epoch in Hello) or away longer than the CP's `-up-fault-window` | ADR 0026, R-174: the CP journals deletions of that UP's non-resilient session-class entities and, once AAA exists, sends accounting stops; sessions in a group of two or more members are retained, and a group the UP was active for is switched over, as it is when the active member's association is lost (ADR 0046 points 1 and 2, vbng #272; research/restart-survival.md) |

### Config redeploy

A redeploy is a commit (ADR 0019), whatever brought it: gNMI Set, the
CLI, a Helm upgrade writing the config custom resource, or a GitOps
push. The config component validates, commits a generation, and every
component's reconcilers realize the diff against observed state. The
Cilium shape (coalesced signal, backoff, periodic resync) is the loop;
the difference from Cilium is that the diff is against observed state
and that every diff carries an impact class.

## The UP-local mirror

- One embedded pebble store per UP under the agent's data directory.
  Keys: entity type and id. Values: the entity bytes, the generation
  that asserted it, the association epoch it arrived in.
- Written before the agent sends the apply status, so the CP never
  believes something applied that the mirror does not hold.
- Deletion removes the key before the deletion status is sent.
- A full sync's sweep also sweeps the mirror.
- On agent start: open the mirror, attach to the dataplane, adopt,
  reconcile mirror against observed, then associate with the CP with
  the mirror's generation as applied generation. If the CP's Welcome
  says full sync, the sweep applies.
- The mirror is what this UP applied, not what the CP last asked of
  it, and the two differ when a sync arrives while the dataplane is
  away: a member that boots associates and is synced seconds before
  its VPP is up, every entity of that sync is refused, and the mirror
  keeps the state of before the stop. The agent holds that sync's
  word in memory, the refused upserts in its pending set and the
  deletions its sweep could not make in its unwanted set, and the
  restore of the dataplane life that follows reads them before the
  mirror (RSV-26, vbng #495): a pending entity is programmed in place
  of its record and stays pending until the retry loop or the resync
  writes it to the mirror with its status to the CP; a swept record
  is not programmed and goes at the next sync's sweep. So a member
  that died active for a group promoted away meanwhile comes back
  backup, reports backup and announces nothing; before this it held
  the group active beside the real active member and announced the
  virtual MAC, for 1.2 s on tests/43. The mirror alone decides for
  whatever the CP has not spoken of in this agent life: with the CP
  unreachable that is everything (ADR 0003, RSV-14), and it is also
  the case of a dataplane that comes up before the first sync of the
  life has ended, where the group is as the mirror has it until that
  sync lands. Resilience: nothing here is protocol specific or
  group-count specific; the order holds for every entity type, and
  tests/20 and tests/43 prove it on a two-UP and a three-UP group in
  the stopped-member cases.
- Rule 5: entities only. The mirror never stores a sw_if_index or any
  handle; adoption rebuilds handles from the dataplane by name and
  tags.

## Dataplane adoption

On attach the driver:

1. Queries the punt plugin capabilities and the region identity. A
   region identity equal to the one recorded in the mirror means the
   same VPP life; a different one means a new epoch.
2. Dumps interfaces. Host ports are matched by host interface name
   (host-ports mode) or later by DataplanePort identity; sub-
   interfaces by parent and tag stack; loopbacks by the name the
   driver gave them; resilience groups, their members and gateways
   from the bng_srg dumps. Unknown interfaces are left alone and
   reported.
3. Rebuilds the name-to-handle map from the dump, then walks the
   mirror and reconciles each entity against what it observed:
   present and equal, nothing; present and different, reconcile in
   place or rebuild per the entity's rules; absent, apply.
4. Only then reports attached, with the epoch, so the agent and CP
   see a UP that is already converged.

VPP supervision: in labs the driver launches VPP detached (its own
process group, not killed on agent exit) and re-attaches on restart;
in production systemd or the kubelet supervises VPP and the agent only
renders its configuration (ADR 0015).

## Change impact classes

Every reconciler returns, per diff item, one of:

- **hitless**: applied in place; forwarding never pauses.
- **entity-disruptive**: the named entities drop and re-establish;
  the sessions on them lose forwarding for the rebuild time.
- **dataplane-restart**: a startup knob; takes effect only with a new
  VPP process.

The datastore's Diff shows the class per item. Commit rules:

- A commit with only hitless items applies.
- A commit with entity-disruptive items is refused unless the commit
  carries an explicit acknowledgement naming the class; the response
  lists the affected entities so the operator knows what drops.
- A commit with dataplane-restart items is accepted into running but
  the restart is staged, reported in operational state as pending,
  and applied by an operator action. The recommended action is an SRG
  switchover (ADR 0021) that moves the group to the other member, a
  VPP restart on the drained member, and a switchover back, which is
  hitless at the service level.

Known classes per entity, grown as they are discovered:

| Entity and change | Class | Why |
| --- | --- | --- |
| AttachmentCircuit enabled flag, punt protocols | hitless | feature enable on the sub-interface |
| AttachmentCircuit transport (tags, parent) | entity-disruptive | sub-interface is rebuilt; sessions on it drop |
| CoreInterface addresses, MTU, admin state | hitless | in-place binapi calls |
| CoreInterface VRF binding | entity-disruptive | VPP refuses to rebind an addressed interface (`entities.go` note); addresses are removed and re-added |
| Vrf delete with members | refused | ordering, not a class |
| Session entities | hitless | per-session programming |
| Launch settings: workers, packet buffers, heap (ADR 0048) | dataplane-restart | startup.conf, rendered at the next launch only |
| DPDK devices | dataplane-restart, a node change (ADR 0052 point 1) | the UP chart's ports and a pod deletion (ADR 0049's procedure) |
| Port MTU (DataplanePort, ADR 0052 point 4) | live | rte_eth_dev_set_mtu or the af_packet port's MTU; refused by name when the port cannot take it |

## Launch settings (ADR 0048, vbng #237)

The first dataplane-restart leaves. research/up-launch-settings.md
holds the ledger (ULS-1 to ULS-10) and the VPP grammar.

- **Model.** `osvbng-user-planes` 0.4.0 adds `user-plane/dataplane` with
  `config` and its `state` re-export: `workers` (uint16, 0..1024),
  `packet-buffers` (uint32, 1024..4194304), `heap-size` (uint32,
  units megabytes, 64..1048576). Unset leaves take the driver's
  defaults (0, 16384, 512), stated in each description.
- **Classifier and renderer** (`internal/cp/userplanes`): any change
  under `user-plane[name]/dataplane` is DataplaneRestart naming
  `user-plane <name>`; the user-planes component gains a reconciler
  that places one `DataplaneLaunch` (id the UP name) on each UP with
  any leaf set and deletes it from a UP with none, the netinst
  `place` shape.
- **Contract.** `DataplaneLaunch { id, workers, packet_buffers,
  heap_size_mb }` as Entity 33; `StatusReport.dataplane_restart_pending`.
  Zero means the dataplane's default.
- **Agent.** The entity is mirrored like any other. The agent hands
  the mirrored launch entity to the dataplane before the dataplane
  first runs (agent.New), so the first launch of an agent life takes
  it, and reports `dp.RestartPending()` in every StatusReport; a
  status is sent after an apply batch as today, so the bit follows
  the entity within one batch.
- **VPP driver.** `ApplyEntity` of a DataplaneLaunch checks it
  (refused when launch is off, or when workers is more than the CPUs
  of the agent's affinity less one) and records it as desired; no VPP
  call. `launchVPP` renders from desired over the defaults and writes
  the rendered settings to `<run-dir>/launch.json`; `RestartPending`
  compares desired with what the running life launched with: the
  record written at launch, or read back from `launch.json` on
  adoption. The flags `heap`, `buffers` and `workers` are gone from
  `-dataplane-config`; `main-core` stays.
- **First deploy** (ADR 0048 point 9). `Agent.Synced()` closes at New
  when the mirror has an applied generation, else at the first
  SyncEnd; cmd/osvbng-up starts the dataplane's Run after it.
- **Mock.** Refuses the entity by name; `RestartPending` is false.
- **CP state.** `pending-dataplane-restart` is the last report's bit;
  `cp.Server` no longer records the dataplane epoch's start, and the
  state view no longer reads the staged changes.

| Id | Code | Test |
| --- | --- | --- |
| ULS-1 | osvbng-user-planes `dataplane`, userplanes.classify | TestLaunchSettingsClassifiedDataplaneRestart |
| ULS-2 | the datastore's staging (CFG-45); the driver never touches a running VPP | TestLaunchSettingsClassifiedDataplaneRestart, TestLaunchEntityRecordedNotApplied; tests/02 staged case (VPP pid unchanged) |
| ULS-3 | StatusReport bit, userplanes state | TestPendingDataplaneRestart, TestRestartPendingFollowsTheLaunchedSettings; tests/02 staged case |
| ULS-4 | userplanes reconciler, agent prime from the mirror | TestLaunchEntityPlacedPerUP, TestMirroredLaunchSettingsReachTheFirstLaunch |
| ULS-5 | vpp.renderStartupConf | TestRenderStartupConfLaunchSettings; tests/02 staged case (startup.conf and show threads) |
| ULS-6 | names in the YANG and the contract | review (up-contract.md rule 8) |
| ULS-7 | a count, no core list | review (rule 5) |
| ULS-8 | vpp.ApplyEntity with launch off, the mock | TestLaunchEntityRefusedWithoutLaunch, TestMockRefusesLaunchSettings; the compose rig |
| ULS-9 | vpp.launchConfig.place | TestLaunchRunsWithTheCPUsThereAre |
| ULS-10 | - | deferred, todo item 6 |

## Observability

- UP StatusReport gains applied generation, dataplane epoch, mirror
  generation and pending-restart.
- CP operational state shows per-UP drift: desired generation versus
  applied, last audit result, pending restarts.
- ADR 0010 digest audit implemented: periodic, and on demand after a
  recovery event. Done at step 1b (`internal/contract/digest.go`,
  both sides compute the same digests; the CP's `-audit-interval`
  defaults to five minutes, the lab uses ten seconds). A mismatch
  ends the association so the agent full-syncs; the per-type
  dump-and-diff of ADR 0010 is the optimization that arrives with
  generation resume, when a full sync stops being free.

## The recovery matrix (lab suite, phase 1 step 1 exit)

Each case starts with one IPoE subscriber online and bngblaster
session traffic verified in both directions, and asserts the verified
flow count never drops unless stated.

| Case | Action | Assertion |
| --- | --- | --- |
| CP kill | kill the CP container, restart it | traffic never drops; CP replays, re-associates, audit clean |
| Agent kill | kill the agent process, restart it | traffic never drops; adoption reports zero diff |
| VPP kill, CP up | kill VPP, supervisor restarts it | traffic resumes within the restart time, programmed from the mirror; CP audit clean afterwards |
| VPP kill on a backup member | kill VPP on the backup of a two-UP group | relaunched and reprogrammed from the mirror as BACKUP with its sessions, the active member untouched, traffic never drops (tests/03-srg-switchover) |
| VPP kill, CP down | stop the CP, kill VPP, restart VPP | traffic resumes from the mirror with no CP; CP restart later converges with zero diff |
| Hitless redeploy | commit a hitless change (punt protocol added) over gNMI | applied in place, session stays in VPP, traffic never drops (tests/02-recovery hitless-redeploy) |
| CP state loss | stop the CP, wipe its journal, keep its configuration, restart | UP deletes its sessions on the new state epoch (ADR 0026), circuits stay, subscriber re-establishes (tests/02-recovery cp-state-loss) |
| CP fault window | stop the CP longer than the window | both sides tear down sessions (R-173, R-174), subscriber re-establishes when the CP returns (tests/02-recovery cp-fault-window) |
| Disruptive redeploy | commit a transport change without acknowledgement | refused, nothing changes; with acknowledgement, the named circuit drops and re-establishes, others untouched |
| Staged restart | commit a worker count change | accepted and staged; VPP not restarted; pending-restart visible in state |

## Migration from current code

1. Mirror store in the agent, written on apply, swept on full sync.
   Done, osvbng PR 71 (`internal/agent/mirror.go`).
2. Driver adoption on attach; launch mode detached; epoch declared
   from region identity. Done, PR 72 (`internal/dataplane/vpp/adopt.go`,
   tags `osvbng:<type>:<id>`, VRF tables named `osvbng:vrf:<id>`, VPP
   launched with Setsid; the lab image runs the agent under tini in
   a respawn loop).
3. Agent start order: mirror, attach, adopt, reconcile, associate.
   The mirror opens first and Hello carries its generation; attach
   and association run concurrently and an apply that lands before
   attach is retried by the agent. Strict ordering was not needed
   for the matrix and is not enforced.
4. Impact class in the reconciler interface and the commit
   acknowledgement in the transaction API. Done at step 1, PR 67.
5. StatusReport fields and the audit digest. Done, PRs 71 and 73.
6. The recovery matrix as tests/02-recovery on the layer-3 lab. Done,
   PR 73; the hitless-redeploy case is a placeholder until step 2.
