# Research note: UP intended state (mirror, adoption, epoch, audit)

Written before implementation, per ADR 0024. Phase 1 step 1b.

- Issue: vbng #61
- Phase 1 step or work package: 1b
- Feeds ADRs: ADR 0022 (accepted; this note realizes it), ADR 0010
  (audit digest, association), ADR 0015 (supervision mode)

## Question

The UP must own its intended state so that the dataplane recovers to
it without the CP: a durable local mirror of every entity the CP has
asserted, adoption of a live VPP on agent restart instead of a kill
and recreate, a dataplane epoch that is VPP's lifetime rather than
the agent's, and a StatusReport and audit digest that make the UP's
convergence observable. Without it an agent restart or upgrade is a
dataplane restart for every subscriber on the node, and a VPP crash
while the CP is unreachable leaves subscribers down until the CP
returns, which breaks ADR 0003's survivability requirement. Verified
facts for osvbng at commit 696cd89:

- The UP persists nothing. The agent keeps `appliedGen`, the CP
  association epoch and a set of entity keys for mark-and-sweep
  (`internal/agent/agent.go:30-41`); entity bodies are not kept.
  `ResetApplied` zeroes the generation only (`agent.go:68-78`).
- VPP is a direct child of the agent with no process group and no
  subreaper; `Run` kills it on return (`driver.go:127-133`,
  `launch.go:106-140`). On every attach the driver empties its handle
  registry and recreates the host ports (`driver.go:184-185`,
  `circuits.go:196-208`). Nothing reads live VPP state back; the
  only dump used reads a MAC (`client.go:282-304`).
- An epoch is implicitly one successful attach inside one `Run`; the
  shm identity check (`attach.go:98-113`) ends it and the agent
  cancels the SCi stream to force a full sync (`cmd/osvbng-up/main.go:
  78-86`). The CP always full-syncs and ignores
  `Hello.applied_generation` (`internal/cp/server.go:186-214`).
- `StatusReport` carries ports and network instances only
  (`reports.proto:68-71`) and is never sent; `AuditRequest`,
  `AuditReport` and `Digest` exist in the contract and are never
  used. Deletions send no status (`agent.go:233-246`).
- The binapi already generates every dump adoption needs:
  `SwInterfaceDump` with sub-interface fields and `Tag`,
  `SwInterfaceTagAddDel`, `AfPacketDump`, `IPTableDump`,
  `IPAddressDump`, `IPUnnumberedDump`, `IPRouteDump`,
  `IPNeighborDump`, `BngPuntRegistrationDump`; none is called.
- pebble v1.1.5 is a dependency, used by the CP journal only
  (`internal/journal/journal.go`).

## Sources read

- TR-459 Issue 2 (`research/specs/tr-459.md`): 4.4.7 DBNG-UP
  independent actions; 4.5.1 association; the PFCP heartbeat and
  Recovery Time Stamp text at the start of the resilience procedures
  and requirements R-173 and R-174 (restart detection and the
  deletions it mandates); R-102 (association and dissociation).
- ADR 0003 (deployment model, UP survivability), ADR 0010 (SCi
  lifecycle: Hello generation and epoch, full sync versus resume,
  heartbeat loss never touches the dataplane, CP unreachable means
  the UP holds course, audit cadence), ADR 0015 (driver renders the
  dataplane; supervision is a mode), ADR 0022 (the decision this
  note realizes), `design/intended-state-and-recovery.md`,
  `design/up-contract.md` (reconciliation flows).
- osvbng code survey at 696cd89 (the files cited above) and v0 code
  survey at osvbng bbcf9e00 (section "v0 behavior").
- 3GPP TS 29.244 (PFCP association, Recovery Time Stamp) is cited
  by TR-459 and was not read; the SCi is not PFCP (ADR 0006), so
  only TR-459's requirements on behavior apply.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| UPS-1 | While the CP is unreachable the UP keeps forwarding and its offloaded behaviors; sessions are neither created nor destroyed; heartbeat loss never touches the dataplane | ADR 0010, ADR 0003 | done | tests/02-recovery (cp-kill, vpp-kill-cp-down: forwarding and the session survive the CP being away) |
| UPS-2 | On detecting a CP restart or a long connectivity fault the UP MUST delete session contexts, SGRPs and prefixes | TR-459 R-173, ADR 0026, ADR 0046 point 3 | done | internal/agent TestCpStateLossDeletesSessionsKeepsConfig, TestFaultWindowTearsDownSessionsAndGroups, TestCpStateLossDeletesGroupsAndTheSyncRecreatesThem; tests/02-recovery "CP State Loss", "CP Fault Window" (the pool withdrawn from the core and re-advertised after the sync, vbng #273) |
| UPS-3 | On detecting a UP restart the CP MUST delete the session contexts of non-resilient SGRPs on that UP and release their resources | TR-459 R-174, ADR 0026 | done | internal/agent TestUpStateLossDropsSessionsOnCp, TestUpFaultWindowDropsSessionsOnCp; tests/02-recovery cp-fault-window (CP side); resilient SGRP retention joins at step 2, the accounting stop at step 4 |
| UPS-4 | The UP MUST support association and dissociation with the CP; Hello carries the last applied generation and association epoch; the UP abandons a stream with a lower epoch | TR-459 R-102, ADR 0010 | done | internal/agent TestAssociationTakeover, TestCpRestartRecoversFromJournal |
| UPS-5 | Every entity the CP asserts is written to the mirror with its generation and association epoch, durably, before the UP reports it applied | ADR 0022.1 | done | internal/agent TestAgentMirrorsWhatTheCpAsserts, TestMirrorPutListDeleteAcrossReopen |
| UPS-6 | A deletion removes the mirror entry before the agent processes the next message; a full sync's sweep also sweeps the mirror | ADR 0022.1, design doc | done | internal/agent TestAgentMirrorsWhatTheCpAsserts, TestAuditFindsDriftAndResyncRepairsIt (mirror-aware sweep) |
| UPS-7 | The mirror stores contract entities with portable ids only; no sw_if_index, table number, PCI address or VPP name is ever written | rule 5, ADR 0022.1 | done | internal/agent TestMirrorPutListDeleteAcrossReopen (values decode to contract entities; no handle field exists) |
| UPS-8 | The dataplane epoch is VPP's lifetime: a new epoch is declared only when the punt region identity differs from the one the mirror recorded; an agent restart against the same VPP is not an epoch | ADR 0022.2 | done | internal/agent TestNewDataplaneEpochRestoresFromMirrorWithoutCp; tests/02-recovery agent-kill (same identity, epoch unchanged) and vpp-kill (new identity) |
| UPS-9 | On a new epoch the agent reprograms the dataplane from the mirror immediately, with or without the CP, and reconciles with the CP when reachable | ADR 0022.1, ADR 0003 | done | internal/agent TestRestoreConvergesDependencyOrderWithoutCp; tests/02-recovery vpp-kill-cp-down |
| UPS-10 | Agent start order: open mirror, attach, adopt, reconcile mirror against observed, then associate with the mirror's generation as applied generation | design doc | done | cmd/osvbng-up opens the mirror first and Hello advertises its generation; attach and association run concurrently and an apply that lands before attach is retried by the agent (internal/agent TestOutOfOrderEntitiesConverge); tests/02-recovery agent-kill |
| UPS-11 | Adoption rebuilds the name-to-handle map from the dataplane: host ports by host interface name, every object the driver created by its tag carrying the contract id, VRF tables by name; unknown objects are left alone and counted | ADR 0022.2, design doc | done | internal/dataplane/vpp TestAdoptionRebuildsRegistryWithoutProgramming, TestAdoptionOfAnEmptyDataplaneCreatesPorts, TestCreatedObjectsAreTagged, TestTagHelpers |
| UPS-12 | Adoption reconciles each mirror entity against observed state: present and equal does nothing, present and different reconciles or rebuilds per the entity's rules, absent applies; only then is attached reported | ADR 0022.2 | done | internal/dataplane/vpp TestReapplyAfterAdoptionProgramsNothing, TestReapplyAfterAdoptionReconcilesTheDifference |
| UPS-13 | An agent restart leaves VPP running (launch mode detaches VPP into its own session) and adoption of an unchanged dataplane reports zero diff | ADR 0022.2, ADR 0015 | done | tests/02-recovery agent-kill (VPP pid unchanged, nothing created, zero violated flows); internal/dataplane/vpp TestReapplyIsIdempotent |
| UPS-14 | In launch mode the driver relaunches a dead VPP (API socket unreachable) and attaches to a live one; under an external supervisor it only attaches | ADR 0015 | done | internal/dataplane/vpp TestApiAliveNeedsAListener; tests/02-recovery vpp-kill (relaunch) and agent-kill (attach to a live VPP) |
| UPS-15 | StatusReport carries applied generation, dataplane epoch and mirror generation, sent at association, on every epoch change, after adoption, after every live Apply batch and after a retry converges (the CP's drift leaves follow placement, ADR 0044 point 6) | ADR 0022.4 | done | internal/agent TestAgentMirrorsWhatTheCpAsserts (CP holds the report, the live batch reported), TestOutOfOrderEntitiesConverge (the retry's report) |
| UPS-16 | Audit digest per entity type over canonical encodings, periodic (default 5 minutes) and on demand; a mismatch scopes a dump-and-diff to the disagreeing type | ADR 0010, ADR 0022.4 | done | internal/contract TestDigestsAreOrderIndependentAndTyped; internal/agent TestAuditFindsDriftAndResyncRepairsIt; tests/02-recovery (audit clean after every event) |
| UPS-17 | Pending dataplane restart is reported in operational state | ADR 0022.4 | done | internal/cp/userplanes TestPendingDataplaneRestart; internal/agent TestRestartPendingRidesTheStatusReport; tests/02-recovery The Staged Commit Shows Pending Dataplane Restart Until Acknowledged: `user-planes/user-plane[name]/state/pending-dataplane-restart` is the UP's StatusReport bit, true while the launch settings it holds differ from those its running dataplane started with (ADR 0048 point 7, which replaced the first design's epoch time rule) |
| UPS-18 | The UP MUST advertise or withdraw SGRP prefixes on logical port state and may act independently as backup when the access network signals it; the SGRP state installed on the UP includes the actions for both active and backup | TR-459 4.4.7 | deferred | SGRP entity and routing land at steps 2 and 8 (ADR 0021); the mirror design admits it because the Srg entity is mirrored like any other. |
| UPS-19 | An unreadable or corrupt mirror never prevents the agent from starting: it logs, starts empty, and the CP's full sync rebuilds it; VPP is adopted, not restarted | ADR 0003, rule 8a (no silent policy) | done | internal/agent TestMirrorCorruptStoreStartsEmpty |
| UPS-20 | The recovery matrix is a lab suite: CP kill, agent kill, VPP kill with the CP up, VPP kill with the CP down, hitless redeploy, each with bngblaster verified session traffic never dropping except where stated | ADR 0022.5 | done | tests/02-recovery/run.sh: cp-kill, agent-kill, vpp-kill, vpp-kill-cp-down; hitless-redeploy is a placeholder until step 2 lands the access module |

## Options the spec leaves open, and the choice

- **Store.** pebble, already a dependency, one database per UP under
  the agent's data directory (new flag `-data`, default
  `osvbng-up-data`, mirroring the CP's). bbolt or SQLite would add a
  dependency for no gain. Writes are `pebble.Sync` per entity: the
  SCi apply rate is paced by ADR 0010's four-batch watermark, so a
  synchronous write per entity costs nothing visible and buys the
  guarantee in UPS-5. The CP journal's group commit is not copied;
  the mirror is small and written rarely.
- **Key layout.** `e/<type>/<id>` holds the entity bytes (protobuf,
  the contract's own encoding) plus generation and epoch in a small
  envelope message added to `reports.proto` or a UP-local proto;
  `m/applied` the applied generation, `m/epoch` the CP association
  epoch, `m/dataplane` the dataplane identity and epoch counter.
  Type and id are the contract's `entity_type` string and
  `entity_id`, so a dump of the mirror reads like an Apply.
- **Dataplane identity.** The punt shm region's device and inode, as
  the liveness check already uses (`attach.go:98-113`), recorded in
  the mirror on attach. On the next attach, same identity means the
  same VPP life: adopt. Different means a new epoch: the epoch
  counter increments and is persisted. VPP's PID or start time is
  not used: a PID is reused and VPP has no boot id on the API.
- **Tagging.** Every interface the driver creates gets
  `SwInterfaceTagAddDel` with `osvbng:<entity_type>:<entity_id>`
  (64-byte limit; ids that do not fit are refused at apply with a
  clear error, which the CP's id policy avoids by construction).
  Host ports are matched by host interface name from the
  `host-ports` setting; VRF tables by the name the driver gives them
  (`osvbng:vrf:<id>`). The tag carries a portable id, never the other
  way round: rule 5 holds because the handle map is rebuilt at the
  driver's edge and never leaves it. v0 matched by a `parent.svlan`
  naming convention and paid for it (defects below).
- **Unknown objects.** Left untouched and counted, logged once per
  attach. The driver does not own VPP: an operator's vppctl object
  or, later, a kubelet-managed interface is not drift. CGNAT's
  orphan handling in v0 was gated by an explicit `drop_orphans`
  flag; the same gate, when a plugin needs it, is an entity setting,
  not a driver default.
- **Reconcile precedence at association.** The CP's journal is the
  record (ADR 0022). A full sync after a mirror-driven recovery
  re-asserts every entity and sweeps what the CP no longer holds;
  the agent applies the sweep to the mirror too. Until the CP
  implements generation resume, every association is a full sync,
  which is correct and costs only no-op re-asserts.
- **Supervision in the lab image.** `osvbng-up` stays PID 1's child
  under `tini -s` (Debian package, prebuilt), so orphaned VPP is
  reaped; the entrypoint respawns `osvbng-up` in a loop. The driver
  launches VPP with `Setsid` so it survives the agent's exit, and
  on start checks the API socket: alive means attach, dead means
  launch. Production supervision is the kubelet with VPP in its own
  container sharing `/run/vpp` and `/dev/shm` (ADR 0015 glue, the
  Helm work); the driver then runs with `launch=false`.
- **Session adoption shape.** M0's `ipoe_session` is a host route
  plus a neighbor on the circuit; adoption compares `IPRouteDump`
  and `IPNeighborDump` against the mirror. When bng_ipoe lands at
  step 3 the session dump replaces this; the adoption interface per
  entity type is what changes, not the agent.
- **Audit canonical encoding.** Deterministic protobuf marshaling of
  the entity, sorted by id, sha256 per type with the entity count,
  as `Digest` already states. Both sides compute it the same way
  from the same package, so a disagreement is state, not encoding.

## v0 behavior and audited defects

osvbng v0 at bbcf9e00. Authorship of the restore path (pkg/opdb,
internal/ipoe/restore.go, internal/watchdog, bootstrap in
cmd/osvbngd/main.go) is Brandon only; kbu9999's commit touched
pkg/southbound/vpp/interfaces.go (parent promisc, #301), which also
holds `LoadInterfaces`; that file is studied here and not ported.
Tim Raphael and Nathan Mudie touched callers, not persistence.

What v0 did:

- A SQLite key-value opdb at /var/lib/osvbng/opdb.db
  (`pkg/opdb/sqlite/sqlite.go:45-58`), namespaces per session kind,
  JSON `SessionState` values keyed by session id.
- Restore on daemon start: full commit of startup config with the
  dataplane cache empty, then `LoadFromDataplane` (interfaces,
  addresses, unnumbered, IPv6 state, punt registrations), then
  handlers re-registered with the live cache, then each component
  replays its sessions into VPP relying on plugin idempotency
  (`cmd/osvbngd/main.go:796-883`, `internal/ipoe/setup.go:245-328`).
- Watchdog on VPP: health by GetVersion, reconnect with backoff, and
  if one or fewer interfaces remain, bootstrap again and recover
  sessions from the opdb (`cmd/osvbngd/main.go:505-535`). The
  default action is recover, not restart; the docker entrypoint
  starts VPP in the background and systemd restarts the container.
- Suites 32 and 33 (opdb restore after daemon SIGTERM and after VPP
  kill -9) pass with ping assertions on a Linux client; the full
  container restart case is skipped.

Defects the rewrite must not reproduce:

1. The opdb write was fire-and-forget after the DHCPACK left
   (`internal/ipoe/restore.go:39-43`, `dhcpv4.go:895-972`): a crash
   between ack and write lost the session. UPS-5 orders the write
   before the ack.
2. Restart cause was inferred from interface name prefixes
   (`restore.go:151-167`) and "fewer than two interfaces" meant VPP
   lost state (`main.go:505-509`). UPS-8 uses the region identity.
3. Encap interfaces were re-resolved by the `parent.svlan` naming
   convention because indexes renumber (`ipoe/setup.go:205-243`);
   tags were dumped and never used for matching. UPS-11 matches by
   tag.
4. The first full commit ran with the dataplane cache empty, so the
   adopt-if-present checks were inactive on that pass (suite 32 case
   2c, "bootstrap re-apply conflict"). UPS-10 adopts before anything
   is applied.
5. Unknown dataplane objects were ignored silently; CGNAT alone
   diffed and could drop orphans. UPS-11 counts and reports.
6. No impact classes: a config commit applied whatever the handlers
   did. osvbng has CFG-45 (datastore impact gate, done at step 1).
7. Sessions survived only because every component wrote its own
   checkpoint logic. In osvbng the mirror is one mechanism in the agent
   for every entity type (rule 9: a new protocol adds entities, not
   persistence code).

## Oracles and real equipment

- bngblaster 0.9.30 (`veesixnetworks/bngblaster:0.9.30`) with
  session traffic enabled is the oracle: `session-traffic` in the
  JSON report gives `verified-flows` and per-flow rx and loss
  counters. The recovery suite runs one blaster for the whole case
  (CP kill, agent kill, VPP kill), reads the report at the end and
  asserts loss per flow: zero for the hitless cases, bounded and
  recovered for the VPP kill cases. The exact field names in the
  0.9.30 report are confirmed on the rig when the suite is written;
  tests/01-ipoe-punt already reads `session-traffic.verified-flows`.
- VPP (the osvbng-vpp artifact set): `SwInterfaceDetails.Tag` is 64
  bytes; `CreateAfPacket` on an existing host interface name fails,
  which is why adoption must run before port creation (UPS-10).
  Whether `IPTableAddDel` with a different name on an existing
  table id errors is confirmed in the driver test on the rig.
- Linux: a process started with `Setsid` is not killed by the
  parent's death, SIGTERM to the container's PID 1 does not reach
  it, and the container stops when PID 1 exits; `tini -s` reaps the
  orphan. This is why the lab needs a respawn loop under tini
  rather than osvbng-up as PID 1.

## No-lock-in and resilience answers

- A second access protocol: the mirror stores every `Entity` kind
  the contract defines, by type and id; PPPoE sessions and L2TP
  tunnels are mirrored by the same code path. Adoption per entity
  type is a driver concern behind the existing `ApplyEntity` and
  `DeleteEntity` boundary plus one new `Adopt` call.
- A second transport: tags carry the contract id, not the tag
  stack; a VXLAN or pseudowire circuit is matched the same way.
- A non-VPP UP: the mirror and the agent start order are
  dataplane-agnostic; `Adopt` is a driver method and the mock driver
  implements it trivially. The region identity is a VPP detail
  behind the driver, surfaced as an opaque identity string.
- Hardcoded policy: none; the only defaults are the data directory,
  the audit cadence (ADR 0010's 5 minutes, configurable) and the
  unknown-object stance (leave alone), all recorded here.
- Resilience (rule 10): the mirror is per UP and holds whatever the
  CP projected to that member, including entities whose SGRP state
  is Backup; a switchover changes the Srg entity, which is mirrored
  and adopted like any other, so recovery on either member restores
  the correct role. Nothing here depends on CP failover: a new CP
  instance full-syncs and the agent's Hello carries the mirror's
  generation and epoch.

## Exit

- Go: `internal/agent` mirror tests (write before status, delete,
  sweep, portable ids only, corrupt store starts empty), driver
  adoption tests against the mock and against VPP on the box (tag
  match, unknown counted, zero diff on same identity, reprogram on
  new identity), audit digest tests on both sides, StatusReport
  fields.
- Lab: `tests/02-recovery` on the layer-3 lab, the ADR 0022 matrix:
  CP kill, agent kill, VPP kill with the CP up, VPP kill with the CP
  down, hitless redeploy; disruptive redeploy and staged restart
  join at step 2 with the first entity-disruptive leaf (plan row).
- Ledger rows UPS-1, 4 to 16, 19, 20 marked done with those tests.
