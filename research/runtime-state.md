# Research note: runtime state, the journal, the cache, and what opdb was (CP state architecture)

Written before implementation, per ADR 0024.

- Issue: vbng #107
- Phase 1 step or work package: before step 3 (the first leases and sessions); every later step adds records to this shape
- Feeds ADRs: 0031 (runtime state ownership)

## Question

Step 3's leases, sessions and in-flight admissions are the first
runtime state that must survive a CP restart, be visible to a second
CP replica, be rebuilt after loss, and stay correct across a UP
switchover. The journal (ADR 0011) and Redis (ADR 0016) are decided
in outline, and today the journal holds Apply records and four meta
keys while the static pool holds leases in memory and rebuilds them
from session entities on restart. v0 reached step 3's point with
three stores and paid for the gaps between them for the rest of its
life (ADR 0003's open gaps: teardown not mirrored, HA restore a
second code path). This note answers, record by record: what is
durable and where, what is live and shared, what is derived and
never stored; who writes each record; how restart, replica failover
and UP switchover read it; and what v0's single-writer-per-key rule
becomes. Decided now because the cost of changing it grows with
every record kind added after the first.

## Sources read

- v0 (osvbng at main): pkg/opdb/store.go (Store: Put, Delete, Load,
  Count, Clear by namespace; the seven namespaces: ipoe_sessions,
  pppoe_sessions, ha_synced_ipoe, ha_synced_pppoe, ha_synced_cgnat,
  ha_synced_l2gw, acct_sessions), pkg/opdb/provider.go (a Provider
  per component: Namespaces and Restore), pkg/opdb/sqlite (one table
  keyed by namespace and key, upsert with updated_at), pkg/cache/
  cache.go (Cache: Set with TTL, Get, GetAll, Delete, Scan, Incr,
  Decr, Expire; memory implementation only, the Redis one was
  removed with the srg prototype), the cache's users (subscriber:
  session lookups by key and ARP lookup by address with TTL; ipoe
  and pppoe: session snapshots and per-VLAN counters; arp: session
  data by address; aaa: pending state), context/decisions/0003
  (setupSession as the one programming primitive and opdb as the
  authoritative inventory; what opdb checkpoints: lookup keys,
  addresses and lease times, PPP phase and options, LAC binding, LCP
  echo sequence, accounting baselines; FSMs and index maps rebuilt;
  restored-session events distinct from lifecycle events; the two
  open gaps), 0013 (single writer per subscriber key for CGNAT: want,
  have, busy, converge, no queue), docs/architecture/HA.md session
  sync (SessionCheckpoint per session with per-SRG sequence, standby
  stores in opdb namespaces and reserves addresses, bulk sync in
  pages), tests 32 and 33 (opdb restore after daemon restart).
- Ours: ADR 0010 (association epochs preserve single writer across
  CP failover; the UP holds course), 0011 (per-shard pebble journal
  as the desired-state log plus CP-only context records, snapshots,
  leadership by Kubernetes Lease, replication by journal shipping;
  what does not live there), 0016 (Redis for live shared state:
  leases, in-flight admissions, per-key locks, dampening; journal
  stays the durable record; the bus rule), 0021, 0026 (state epochs,
  fault windows, session-class deletion), 0029 (placement journaled
  with the batch); internal/journal (records keyed j<gen>, meta keys
  m<name>: stateEpoch, upEpochs, upLastSeen, epoch), internal/cp/
  server.go (replay rebuilds state and perUP maps from Apply
  records), internal/cp/pipeline (lockKey per subscriber key in
  process memory; the static pool in memory; RestoreLeases from
  session entities), internal/cp/config/persist_file.go (config
  generations beside the journal), tests/02-recovery (CP kill, state
  loss, fault window).
- research/dhcpv4-ipoe.md rows DH4-24, 25, 27, 28, 29.
- Not read: Redis Streams and NATS semantics beyond ADR 0016's
  framing (the broker choice is its own decision); pebble snapshot
  and checkpoint APIs in detail (the journal's compaction is
  implementation).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RS-1 | Everything a CP restart must not lose is a journal record: desired-state Applies with placement, leases with their timers, session context the UP does not hold (accounting ids and baselines, AAA attributes, pending admissions), state epochs and UP epochs | ADR 0011, ADR 0016 bus rule, ADR 0026 | done | the record kinds of api/proto/osvbng/journal/v1; `TestKindsShareOneSequenceAndReplayApart`, `TestDurabilityAcrossReopen`; the writers of lease, session-context and admission close RS-2 |
| RS-2 | A record is durable before its effect is externally visible: the lease before the ACK, the session before the Apply reaches the UP, the deletion before the accounting stop | ADR 0011; DH4-27 | done | TestEveryBindingChangeIsALeaseRecord, TestARefusedLeaseRecordIsNotAcked, TestJournalRefusalsLeaveNothingAnnounced (the lease); TestAdmissionAndSessionContextAreJournaledInOrder, TestJournalRefusalsStopTheStage (the context before the Apply, the admission before the provider); TestTerminateIsOneRoutine (the deletions before the accounting-stop step, which step 4 fills) |
| RS-3 | Restart rebuilds every in-memory structure from the journal alone; nothing is discovered from a UP, Redis or a peer | v0 ADR 0003 (opdb replays into VPP, never discovers from it); ADR 0026 | done | TestRestoreReplaysLeasesWithTheirInstants, TestRenewalAfterRestartIsAnsweredFromTheLeaseRecord, tests/02-recovery "CP Kill" (the leases); TestRestoreWithdrawsInFlightAndOrphanedSessions, TestRedisAwayRefusesWorkUnderAKey (the sessions and admissions, replayed without Redis) |
| RS-4 | Every CP replica of a shard sees the journal (shipping) and the live state (Redis) and can take over by acquiring the lease, replaying the tail and re-associating with a higher epoch | ADR 0010, ADR 0011 | done | research/cp-takeover.md CPT-7 to CPT-14 (ADR 0055): the follower's copy by journal shipping, the one Redis lock per shard, the takeover from the shipped journal with a higher association epoch; tests/29-cp-takeover (vbng #394) |
| RS-5 | One writer per subscriber key at a time across the shard: an admission, a renewal, a termination or a CoA for one key is serialized; a burst collapses into the latest intent | v0 ADR 0013; cp-admission-pipeline.md stage 2 | done | TestOneWriterPerKey, TestACrashedHolderExpiresAndCannotReleaseTheNext, TestRedisAwayRefuses (the lock in Redis); TestRedisAwayRefusesWorkUnderAKey, TestRedisAwayRefusesTheFrame (every admission and ending under it); tests/02-recovery "Redis Outage" |
| RS-6 | Live shared state (in-flight admissions, offers, per-key locks, dampening counters, lookup indexes) is rebuildable from the journal plus time; its loss costs re-establishment, never a wrong answer | ADR 0016 | done | TestACrashedHolderExpiresAndCannotReleaseTheNext (a lock outlives its holder by its TTL only), TestRedisAwayRefusesWorkUnderAKey (nothing in Redis is read by a restore), tests/02-recovery "Redis Outage" (Redis gone and back costs the retry alone); the in-flight admissions and offers are journal records, their Redis mirror for a follower lands with journal shipping (RS-4) |
| RS-7 | Derived state (indexes by MAC, by address, by circuit; placed maps; timers) is never stored; it is rebuilt from records at start and on every record | v0 ADR 0003 (index maps in-memory only) | open | - |
| RS-8 | Every record kind has one owning component that writes it; others read it or receive an event; a record carries the generation it was written at | ADR 0016 components; ADR 0011 | done | `TestAppendRefusesAMalformedRecord`, `TestKindsShareOneSequenceAndReplayApart`, `TestCompactionReplaysToTheSameState` |
| RS-9 | A session's identity, group and placement survive a UP switchover unchanged; nothing is rewritten in the journal on a state change | ADR 0021, ADR 0028, ADR 0029; DH4-28 | open | - |
| RS-10 | On CP state loss the UPs delete session class state (R-173) and the new CP starts empty; on UP state loss the CP deletes that UP's session class placements as journaled deletions (R-174) | ADR 0026 | done | tests/02-recovery "CP State Loss", "CP Fault Window"; TestCpStateLossDeletesSessionsKeepsConfig, TestUpStateLossDropsSessionsOnCp |
| RS-11 | Restore never emits the lifecycle events of a fresh establishment (no duplicate accounting start, no re-replication); counters are rebaselined so interim totals stay monotonic | v0 ADR 0003 restored-session events; RFC 2866 | open | - |
| RS-12 | Teardown is one routine with the same steps in every path (release, expiry, admin, fault, CoA); restore after a crash mid-teardown finishes it | v0 ADR 0003 open gap; DH4-25 | done | TestTerminateIsOneRoutine (the same idempotent steps, a second ending harmless), TestTimersEndSessionsThroughTheRoutine, TestServerDropsConvergeOnTheRoutine (the server's fault drops over the bus), TestRestoreWithdrawsInFlightAndOrphanedSessions (an attempt cut short and a session whose entity is gone are withdrawn); admin clear and CoA call the routine when they land |
| RS-13 | The journal is compactable: a snapshot of live records plus the tail replays to the same state, bounded in size by the live session count, not by history | ADR 0011 | done | `TestCompactionReplaysToTheSameState`, `TestRecoverFromACompactedJournalMatchesTheFullLog`, `TestCompactionRunsAtTheThreshold` |
| RS-14 | Operational reads (show, gNMI state, Prometheus) are served from derived in-memory state and the UP's reports, never from a scan of the durable store on the request path | ADR 0019 operational state; v0 cache Scan use | open | - |

## Options the spec leaves open, and the choice

- **One durable store or two.** v0 had opdb for the inventory and a
  cache for lookups and counters, and the HA sync wrote into opdb
  under other namespaces: three writers of overlapping truth. Ours:
  the journal is the only durable store on a CP; it already holds
  the desired state and ADR 0011 says the CP-only context rides with
  it. Config generations stay in their own files (ADR 0019, step 7
  custom resource) because they are the operator's, not the
  shard's. There is no opdb; its role (the authoritative inventory
  that restore replays into the dataplane) is the journal's, and
  the UP's mirror (step 1b) is the dataplane-side equivalent.
- **Record kinds in the journal.** Today one kind, Apply. Proposed:
  `apply` (desired state, placed), `lease` (address, client
  identity, circuit, expiry, T1, T2, pool, state offered or bound,
  the session it belongs to), `session-context` (what the UP does
  not hold: accounting session id and baselines, AAA attributes and
  the policy that produced them, timers), `admission` (an in-flight
  attempt: key, stage reached, started at), each with the generation
  it was written at. Deletions are records too. The record is a
  typed protobuf under a kind prefix, so replay is one switch and a
  new component adds a kind without touching the journal.
- **What Redis holds.** ADR 0016 named leases; this note narrows it.
  Leases are durable and therefore journal records; Redis holds the
  live mirror a second replica reads without replaying: the per-key
  lock (RS-5), the in-flight admission and the offer with its
  timeout (RS-6), the lookup indexes a replica needs before it is
  leader, and dampening counters. Everything in Redis is rebuildable
  from the journal plus time, so Redis loss degrades to re-
  establishment and never to a wrong lease. Redis is real in every
  deployment, the lab and the compose rig included (Brandon,
  2026-10-17: one code path everywhere); v0's memory cache is not
  carried as an alternative implementation.
- **Ownership.** The pipeline core owns `admission` and `session-
  context` records and the per-key lock; the ipam component owns
  `lease` records; the config component's reconcilers own `apply`
  records through the placement API; the aaa component (step 4)
  owns accounting baselines inside the session context it is given.
  A frontend owns no record: it asks the core.
- **The single writer per key.** v0's ADR 0013 for CGNAT keys
  (want, have, busy, converge, no queue) is the pattern for every
  subscriber key here: the per-key lock in Redis names the writer,
  the journal records the intent, and a burst for one key collapses
  into the latest intent. The SCi's association epoch already makes
  a deposed CP harmless toward the UP; the per-key lock makes two
  live replicas harmless toward each other.
- **Restore and failover reads.** Restart: replay the journal, set
  up the derived indexes, rearm timers from the records' absolute
  expiries (not durations), finish any admission or teardown found
  mid-way (RS-12), then associate. Replica failover: the same from
  the shipped journal, then acquire the lease, Hello with a higher
  epoch. UP switchover: no read at all; the records are per
  subscriber, not per UP (RS-9). CP state loss: the UPs delete
  session class state (RS-10) and the new journal starts empty.
- **Compaction.** A snapshot is the live records (bound leases,
  installed sessions, their contexts, the current desired state per
  placement) written as a new journal head; the tail after it
  replays on top. Compaction runs on the leader at a size threshold
  and ships to followers like any record.
- **The UP side.** The UP's mirror is its only store and is per UP;
  members of a group each hold the full projection, so nothing is
  shared or synced between UPs and a switchover reads nothing on
  either side. A UP-side cache of leases would be a second source of
  truth that lets two members of a site disagree, which is the case
  rule 5 and TR-459's CP-owned address management exist to prevent.
- **What stays out.** Long-term accounting (streams to RADIUS at
  step 4), metrics, show output, the config tree, the UP's observed
  state (reported, never stored by the CP beyond the last status).

## v0 behavior and audited defects

- opdb was authoritative and sqlite-backed with one table, per-
  component namespaces and a Provider per component that knew how to
  restore its namespace: the right idea. Its defects were around it:
  the cache was a second store with TTLs on session lookups, so a
  restore had to repopulate both and an expired cache entry could
  make a live session invisible to ARP; the HA sync wrote checkpoints
  into opdb under separate namespaces and restored from them through
  a second code path (restoreFromHASync) that duplicated setupSession
  and had to be kept in step by hand; accounting state lived in a
  namespace of its own with no transaction across the session and
  its baselines.
- v0's tests 32 and 33 proved opdb restore after a daemon restart;
  there was no test of a restore interrupted mid-way, and teardown
  was not a single primitive.
- The single-writer-per-key rule (ADR 0013) existed for CGNAT only;
  sessions had a per-session mutex and a sync.Map, which was enough
  for one process and nothing more.
- v0's Redis-backed srg prototype was removed; ADR 0011 records why
  Redis is not the durable store. This note keeps Redis to what
  ADR 0016 meant: live, shared, rebuildable.

## Oracles and real equipment

- The recovery suite (tests/02-recovery) is the oracle for RS-3 and
  RS-10 today: CP kill replays the journal and audits clean, state
  loss and the fault window delete sessions on both sides. Step 3
  extends it with a lease that must survive a CP kill (the renewal
  after restart is ACKed from the same record) and a restart mid-
  admission.
- A second CP replica does not exist in the lab yet; RS-4 is proven
  first by unit tests of replay from a shipped journal and later by
  the HA pair topology of the parity plan.
- bngblaster renews at T1 and flaps on a lost lease, so a CP restart
  that forgot a lease shows as sessions-flapped, the same signal the
  switchover suite uses.

## No-lock-in and resilience answers

- A second access protocol: PPPoE adds no record kind; its session
  context rides `session-context` and its addresses `lease`.
- A second transport: records are keyed by subscriber key and
  circuit id, never by port or VLAN.
- A non-VPP UP: the UP holds the mirror of its own entities and no
  CP record; nothing here names a dataplane.
- Hardcoded policy: timers come from profiles; the fault windows
  from ADR 0026's flags; compaction thresholds are operator knobs
  with defaults stated in the ADR.
- Resilience (rule 10): records are per subscriber and carry the
  group; a switchover rewrites nothing; replica failover replays the
  journal; CP state loss is the R-173 procedure both sides already
  implement.

## Exit

- ADR 0031 accepted 2026-10-17 with real Redis in every deployment.
- internal/journal: typed record kinds with a kind prefix, replay by
  kind, snapshot and tail; tests for replay equivalence (RS-1, RS-8,
  RS-13). Landed with vbng #118; design/subscriber-management.md,
  "The journal's records".
- internal/cp/pipeline: lease and admission records written before
  the reply, per-key lock behind an interface with the in-process
  implementation, restore that finishes mid-way work (RS-2, RS-5,
  RS-6, RS-12); the static pool rebuilt from lease records instead of
  session entities (RS-7).
- tests/02-recovery extended: a lease survives a CP kill and is
  renewed from the same record; a restart mid-admission ends in one
  session or none, never two.
