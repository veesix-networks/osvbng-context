# Research note: CP warm standby (lease takeover, journal shipping, the follower)

Written before implementation, per ADR 0024.

- Issue: #276
- Phase 1 step or work package: the first M2 item (ADR 0046 point 6;
  design/initial-plan-and-endgoal.md phase 3, "HA pair on two nodes
  in one site")
- Feeds ADRs: 0055

## Question

A second CP replica must be able to take a shard over when the leader
dies, without any subscriber noticing: the UPs keep forwarding, every
session, lease, accounting context and group placement survives, and
the new leader resumes from where the old one stopped. ADR 0011
decided the shape (a Kubernetes Lease per shard, leader-to-follower
journal shipping, failover by acquiring the lease, replaying the tail
and re-associating with a higher epoch) and nothing of it exists: the
chart is a StatefulSet of one (deploy/helm/osvbng-cp/templates/
statefulset.yaml, "a second replica waits for the CP's failover"),
RS-4 and RSV-8 are open, and phase 1 closed on cold standby (TR-459
R-123, a reschedule with the volume). Without this a node failure
takes the CP down until the volume is re-attached somewhere else,
which is minutes on a good day and the operator's day on a bad one:
no new subscriber comes online, no renewal is answered and no CoA
lands until then. TR-459 R-125 asks for warm standby (SHOULD) and the
M2 definition of done is "survive a node failure".

## Sources read

- TR-459 Issue 2 (`research/specs/tr-459.md`): the definitions of
  Cold, Warm and Hot Standby and of Working and Protecting Instance
  (section 2, lines 980 to 1045 of the corpus); 4.4 and 4.4.1 (the CP
  as "the authoritative source of subscriber state", the active and
  backup session state on UPs); 5.6 R-123 to R-128 (cold MUST, warm
  SHOULD, hot MAY, for CPs and UPs); 6.3 R-171 to R-175 (the heartbeat
  parameters, R-173 on the UP's detection of a CP restart "from a
  Recovery Time Stamp change", R-174 on the CP's).
- The Kubernetes Lease API, fetched into
  `research/specs/kubernetes/lease-api.md` (v1.37): the concept page
  (leases for node heartbeats and component leader election, the
  controller manager's release on exit) and the coordination.k8s.io/v1
  reference, every LeaseSpec field: `holderIdentity`,
  `leaseDurationSeconds` ("a duration that candidates for a lease need
  to wait to force acquire it. This is measured against the time of
  last observed renewTime"), `acquireTime`, `renewTime`,
  `leaseTransitions`, and the alpha `strategy` and `preferredHolder`
  (coordinated leader election, not used).
- client-go's leaderelection package, fetched into
  `research/specs/kubernetes/client-go-leaderelection.md` (master at
  5297d7d, 2026-11-09, Apache-2.0): the package doc ("This
  implementation does not guarantee that only one client is acting as
  a leader (a.k.a. fencing)"; "A client only acts on timestamps
  captured locally to infer the state of the leader election"; the
  skew-rate tolerance set by the LeaseDuration to RenewDeadline
  ratio), `LeaderElectionConfig` (LeaseDuration, RenewDeadline,
  RetryPeriod with the core components' defaults 15 s, 10 s, 2 s;
  `ReleaseOnCancel` and its warning; the alpha `Recovery` and
  `WriteGate`), `tryAcquireOrRenew` (the optimistic update on the fast
  path, the Get, the "held and not yet expired" refusal, the
  transitions count, the update), the resourcelock `Interface` and the
  leader-election example.
- ADR 0010 (the association epoch in Hello and Welcome, "the UP
  abandons any stream with a lower epoch, which preserves the
  single-writer invariant across CP instance failover without
  distributed locking"; the Apply window and SyncAck as built), ADR
  0011 (the decision and its amendment: an append never waits on a
  commit, the visible log is always a prefix), ADR 0016 (Redis as the
  live shared state, the bus), ADR 0019 (generations persist "where
  every CP replica sees them"), ADR 0026 (the state epoch as the
  Recovery Time Stamp, created with the journal and persisted in it),
  ADR 0031 (every point; RS-4, RS-6, RS-9, RS-11), ADR 0033 (points 3
  to 9: the accounting lifecycle, the Accounting-On acknowledgement as
  journal metadata, the idle watermark), ADR 0045 (the DAS duplicate
  cache forgotten by a failover), ADR 0046 (points 2, 4 to 8 and the
  amendments: what a CP restart already keeps and loses), ADR 0050
  (the minimal in-tree Kubernetes client, the Secret store, the
  StatefulSet of one, the readiness probe on the SCi port, the Role
  on secrets).
- research/runtime-state.md (RS-3 to RS-6, RS-11, RS-12 and the
  "Restore and failover reads" paragraph), research/restart-survival.md
  (RSV-7, RSV-8, the case matrix, D12 to D15), research/gnmi-listener.md
  Options 5 (the candidates are process memory).
- The code at osvbng bc444b4: `internal/journal/journal.go` (the
  keyspace: `r<kind><generation>` log, `s<kind><key>` snapshot,
  `m<name>` metadata; the writer goroutine; `Replay`, `Compact`,
  `SetMeta`, `GetMeta`); `internal/cp/server.go` (`association_epoch`,
  `state_epoch`, `up_state_epochs` and last-seen metadata; `Associate`:
  the epoch incremented per association, persisted before Welcome;
  "Skeleton always full-syncs"); `internal/cp/pipeline/pipeline.go`
  `Restore` and `accounting.go` (`accounting_on_acked/<group>` meta);
  `internal/cp/lock/lock.go` (the only Redis use: `osvbng:<shard>:lock:`,
  TTL-expired); `internal/cp/config/kube.go` (`inClusterClient`:
  KUBERNETES_SERVICE_HOST and the service account directory; five REST
  calls, no client-go) and `persist_file.go` (the file store under
  `-data`); `internal/cp/gnmi/transaction.go` (candidates in process
  memory); `internal/cp/pppoe/frontend.go` (the AC-Cookie key,
  process-local); `cmd/osvbng-cp/main.go` (the start order: open the
  journal, replay apply, open the config store, components, ipam and
  pipeline restore, the orchestrator, then the CPRi and SCi listeners);
  `cmd/osvbng-up/main.go` (`-cp` and `-cp-cpri`, one address each,
  `agent.Retry` every second); `internal/agent/agent.go` (the Welcome
  with a lower epoch refused as stale; a re-assert sends nothing to
  VPP; the sweep); the chart (StatefulSet of one with a volume claim
  per pod, the SCi Service selecting every pod, readiness as a TCP
  check on the SCi port, the Role on secrets only); tests/20-restart-
  survival (the two-UP group, the case shape, the FreeRADIUS detail
  assertions) and tests/21-k3s-install (k3s as a containerlab node).
- osvbng v0 at bbcf9e00, `pkg/ha` (sync.go, sync_receiver.go,
  backlog.go, server.go, manager.go, peer.go): Brandon-authored
  throughout; audited below.

## Requirement ledger

Rows already held by another ledger are cited, not repeated: RSV-7
(cold standby, done), RSV-8 (warm SHOULD, hot MAY, deferred to here),
RS-3 (restore from the journal alone), RS-4 (every replica sees the
journal and can take over), RS-6 (live state rebuildable), RS-11 (no
lifecycle events at restore), RS-12 (one teardown routine), RAD-45
(Accounting-On once per epoch), UPS-2 and UPS-3 (R-173 on the UP).

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| CPT-1 | Warm standby for the CP: a second replica holds the configuration, receives the primary's state as it changes, is not engaged in any protocol, and restores faster than a cold start from a re-attached volume | TR-459 5.6 R-125, section 2 "Warm Standby"; ADR 0046 point 6 | done | tests/29-cp-takeover "One CP Leads And The Other Follows With Zero Lag", "Killing The Leader Moves The Lease Inside Its Duration" (vbng #394) |
| CPT-2 | One writer per shard at a time: the shard's Lease names its leader; a replica that does not hold the Lease writes nothing to the journal, programs no UP, sends no AAA packet and takes no lock | ADR 0011; ADR 0031 point 5; client-go leaderelection (no fencing, so the fence is ours) | done | cmd/osvbng-cp TestFollowerServesNothing (no SCi, CPRi or gNMI port, no Redis connection, no state assembly while another holds the Lease), TestGateWaitsForTheLease; tests/21-k3s-install "A Second Replica Follows And Is Not An Endpoint" |
| CPT-3 | The Lease is a coordination.k8s.io/v1 Lease acquired and renewed by the reference algorithm: the record's times are read only for change, elapsed time is the local clock's, a candidate acquires only after LeaseDuration without an observed change, the leader renews every RetryPeriod and gives up after RenewDeadline | lease-api.md LeaseSpec; client-go package doc and tryAcquireOrRenew; ADR 0003 (vanilla APIs) | done | internal/cp/replica TestAcquireOnlyAfterLeaseDurationUnchanged (a scripted clock, the holder's renew restarts the wait), TestRenewFastPathAndConflict, TestCreateWhenAbsent, TestHandWrittenLeaseAndCancelledRenew; internal/kube TestLeaseCallsAndResourceVersion; tests/21-k3s-install "The One Replica Leads By The Lease" |
| CPT-4 | A leader that cannot renew within RenewDeadline stops leading at once: it ends every association and CPRi stream, stops every listener and exits; nothing it held in memory outlives the exit | client-go package doc (no fencing); ADR 0011 "losing the lease means stop writing" | done | cmd/osvbng-cp TestLossEndsAssociationsAndExits (the API away, the loss inside the renew deadline, the listeners closed, exit status 2); the associations under the two-UP group are tests/29 case 7 |
| CPT-5 | A deposed or dead leader is harmless toward a UP: the new leader's Welcome carries an association epoch higher than the UP's last (the Hello's `association_epoch` is the floor), and the UP abandons any lower stream | ADR 0010; sci.proto Hello.association_epoch; agent.go "stale association epoch" | done | internal/cp TestWelcomeEpochExceedsTheHellos (a Hello above the journal's count, one below it, the floor persisted across a restart); the takeover itself is tests/29 case 7 |
| CPT-6 | A graceful stop (SIGTERM, a rolling update) releases the Lease after the associations are ended, so the follower acquires at its next retry instead of after LeaseDuration | client-go ReleaseOnCancel and its warning; lease-api.md "lock release on exit"; R-125 (restoration time) | done | internal/cp/replica TestReleaseEmptiesTheHolder (the holder emptied at a one second duration, a conflict retried, another holder's Lease left alone); cmd/osvbng-cp TestGateWaitsForTheLease (the release lands after the SCi listener closed and the components stopped; the next life acquires at once) |
| CPT-7 | Every journal record and every metadata write of the leader reaches the follower in the leader's order; the follower's visible log is always a prefix of the leader's, with the same generations, and never a hole | RS-4; ADR 0011 "ordered per-shard leader-to-follower journal" and the amendment's point 2 | done | internal/cp/replica TestShippedLogIsAPrefixWithTheSameGenerations (snapshot then log, the live tail, a follower back on the log; every kind replays the same), TestMetadataArrivesInItsPlace (each write after the records it followed), TestClientRefusesWhatWouldBreakItsLog (a hole refused); internal/journal TestWriteAtKeepsTheLogContiguous, TestRecordsReadsTheCommittedLogInGenerationOrder, TestRecordsRefusesAHole, TestWatchMetaCarriesThePosition |
| CPT-8 | The follower acknowledges a generation only once durable on its disk; the leader keeps the acknowledged generation as the follower's watermark, bounds the unacknowledged window, and exposes the lag | ADR 0010 (the SyncAck discipline, UPS-5 durable before acknowledged); ADR 0011 consequences | done | internal/cp/replica TestAckOnlyOnceDurable (the watermark never past what the follower holds, lag zero once level), TestWindowBoundsTheUnacknowledged (32 batches, an acknowledgement releases as many); tests/21-k3s-install "A Second Replica Follows And Is Not An Endpoint" (the follower in the leader's list with lag 0) |
| CPT-9 | Shipping is asynchronous: no reply to a subscriber, a UP or an AAA server waits for the follower; a follower that is down or slow never stalls the leader; what the window can lose is CP-only context a re-establishment rebuilds | ADR 0011 amendment point 4 (the same trade as the fsync window) | done | internal/cp/replica TestAppendNeverWaitsForAFollower (50000 appends with a stuck stream), TestASlowFollowerIsEndedNotWaitedFor (ended with "lagging" past the metadata bound), TestASnapshotCutByTheFollowerEndsTheStream; internal/journal TestWatchMetaCarriesThePosition (a full watcher closed, never waited for) |
| CPT-10 | A follower that cannot be fed from the log (its journal empty or of another state epoch, its last generation below the leader's compaction floor, or its tail written under a term the leader did not lead) is rebuilt from a snapshot of the leader's live records and metadata, then the tail; a snapshot cut short leaves no journal a replica would lead from | ADR 0011 "rebalance = snapshot transfer plus tail"; ADR 0031 point 8; RS-13 | done | internal/cp/replica TestSnapshotWhenBelowTheFloor, TestSnapshotOnAnotherStateEpoch, TestSnapshotOnAStaleTerm (the decision matrix and a deposed leader's window rebuilt), TestIncompleteSnapshotOpensEmpty; internal/journal TestSnapshotRestoresToTheSameState (the cut restore and the marked journal open empty) |
| CPT-11 | The follower compacts when the leader did, on the shipped `compacted_through`, so the two stores hold the same floor and the same folded snapshot; the fold is a function of the records alone | ADR 0031 point 8 ("shipped like a record"); journal.go Compact | done | internal/cp/replica TestFollowerCompactsOnInstructionToTheSameFold (the same floor, the same entries byte for byte); internal/journal TestCompactThroughFoldsTheSame, TestCompactThroughWaitsForTheRecords |
| CPT-12 | The shard's state epoch is one across replicas: a takeover's Welcome carries the epoch the UPs already hold, so no UP runs R-173 and no session is deleted by a CP failover | TR-459 6.3 R-173; ADR 0026 point 1; UPS-2 | done | internal/cp TestTakeoverKeepsTheStateEpoch (a server over the shipped journal holds the leader's epoch, a fresh journal mints its own); cmd/osvbng-cp TestTakeoverLoadsTheRunningGeneration (the epoch on disk after the takeover); tests/29 case 4 for the UPs |
| CPT-13 | Accounting-On is sent once per state epoch, not per leader: the `accounting_on_acked` metadata ships, and a takeover sends no On, so the server never closes the live sessions | ADR 0033 point 8; RAD-45 | done | internal/cp/pipeline TestTakeoverSendsNoAccountingOn (the core over the shipped journal sends no On for the acknowledged group and one for the other); tests/29 case 4 for the server |
| CPT-14 | The takeover restores from the shipped journal alone (replay by kind, rebuild the indexes, rearm the timers from the records' instants, finish any admission or teardown found mid-way) and reads nothing from a UP, Redis or the old leader | RS-3; ADR 0031 point 6; D12, D13 (v0's second restore path) | done | tests/29 "A Renewal During The Takeover Is Answered From The Shipped Lease" (the new leader's first ACK for the session's address, nothing admitted anew); `TestTakeoverLoadsTheRunningGeneration` (vbng #394) |
| CPT-15 | Restore at takeover emits no lifecycle event: no second Accounting Start, interims monotonic and on their cadence from `last_interim_at`, a Stop never below the server's total, a pending Start or Stop resumed with Acct-Delay-Time | RS-11; ADR 0033 points 5 and 7; ADR 0046 points 4 and 5 | done | tests/29 "No Session Flapped Across The Takeover", "The Interims Continue After The Takeovers", "Each Stop Counts What The Subscriber Sent Through Every Member" (vbng #394) |
| CPT-16 | The UPs forward through the takeover unchanged and re-associate with the new leader: no session flaps, no offloaded behaviour stops, and the takeover completes inside the UP's fault window with margin | ADR 0010 "the UP holds course"; ADR 0026 point 3 (the window, default 15 min); TR-459 4.4 | done | tests/29 "Killing The Leader Moves The Lease Inside Its Duration" (both UPs re-associated 18 to 20 s after the kill under a 10 min window), "No Session Flapped Across The Takeover" (vbng #394) |
| CPT-17 | A UP reaches the leader and only the leader: in a cluster the SCi and CPRi Service routes to the replica whose readiness says it leads; off cluster the agent tries each configured CP address in turn and a refused connection is the next address at once | ADR 0003 (UPs anywhere, the WAN); ADR 0050 point 7 (readiness on the SCi port); cmd/osvbng-up `-cp` | done | internal/agent TestAgentTriesEachAddressInTurn (the first refusing, the second associated; both listening, the first alone); tests/21-k3s-install "A Second Replica Follows And Is Not An Endpoint" (the follower never ready, the SCi Service's one endpoint the leader) |
| CPT-18 | Every replica sees the configuration generations; a follower loads the running generation from the store at takeover before it restores, and a CP whose store a second replica cannot read refuses to run with a Lease | ADR 0019 "where every CP replica sees them"; ADR 0050 point 2 | done | cmd/osvbng-cp TestLeaseWithFileStoreIsRefused, TestTakeoverLoadsTheRunningGeneration (the store opened after the gate: the generation the leader committed is the running one the takeover converges on) |
| CPT-19 | The per-key lock is the only shared live state: both replicas use the shard's one Redis, a dead leader's locks expire by their TTL, and a follower reads nothing from Redis before it leads | ADR 0031 points 3 and 5; RS-6; lock.go | done | cmd/osvbng-cp TestFollowerServesNothing (no Redis connection while following); lock.go unchanged by the replica work, one Redis per shard in the chart (tests/21 "The CP And Its Redis Run Under The Restricted Standard"); the shared lock under two replicas with tests/29 |
| CPT-20 | What a restart loses, a takeover loses, and no more: the mi candidates, the DAS duplicate cache, the AC-Cookie key, the idle watermark and the last stats report in memory; every position of ADR 0046 point 7 holds unchanged | gnmi-listener.md Options 5; ADR 0045 consequences; ADR 0046 point 7; ADR 0033 point 9 | done | tests/29 "No Session Flapped Across The Takeover" (the welcome under the state epoch the UPs hold, no R-173; the takeover is the restart's restore and no more) (vbng #394) |
| CPT-21 | The replica's role, the Lease holder, the term, and each follower's acknowledged generation and lag are operational state (gNMI and the CLI) and metrics; a takeover and a loss of the Lease are logged with the reason | ADR 0044; ADR 0026 point 5 (observable) | done | internal/cp/replica TestReplicaStateAndMetrics (the role, holder, term and instant; osvbng_cp_leader and osvbng_cp_lease_transitions_total); internal/cp/system TestComponentsStateFromDriverStatus (/system/state/replica as follower, leader and single); internal/cli TestViewsAgainstTheSchema and the view-replica golden (show replica); cmd/osvbng-cp TestFollowerServesNothing (the follower's scrape), TestLossEndsAssociationsAndExits ("lease lost" with the reason). The followers list and osvbng_cp_ship_lag_generations arrive with the shipper (#387) |
| CPT-22 | LeaseDuration, RenewDeadline and RetryPeriod are flags with the reference defaults (15 s, 10 s, 2 s) and the reference's validation (LeaseDuration greater than RenewDeadline, RenewDeadline greater than 1.2 times RetryPeriod); the shipping window and the snapshot threshold are constants until a run shows otherwise | client-go LeaderElectionConfig and NewLeaderElector; rule 8a | done | internal/cp/replica TestLeaseFlagsValidateAsTheReference; cmd/osvbng-cp TestLeaseWithFileStoreIsRefused (a duration set the reference refuses ends the start) |
| CPT-23 | The Lease's RBAC is the least: get, create and update on leases in the CP's namespace, beside the Secret verbs; nothing cluster-wide | ADR 0050 point 2; specs/kubernetes/rbac.md | done | tests/21-k3s-install "The Seed Commits Generation 1 As A Secret" (the Role's two rules, no cluster-wide binding); internal/kube TestLeaseCallsAndResourceVersion (every call inside the Role's verbs) |
| CPT-24 | The Lease is named per shard from the first commit (`<instance>-<shard>`), so a second shard is a second Lease and nothing else changes; two replicas of one shard share one Redis | ADR 0011 (lease per shard); design/v0-parity-plan.md load balancing 3 | done | internal/cp/replica TestLeaseFlagsValidateAsTheReference (`replica.Name`); tests/21-k3s-install "The One Replica Leads By The Lease" (the Lease osvbng-cp-shard-0); one Redis per shard is tests/29's topology |
| CPT-25 | Hot standby (MAY) is not built; the takeover's restore time at the storm suite's session counts is measured and recorded so the day it matters has a number | TR-459 5.6 R-127 | done | tests/29 "The Takeover Restores The Storm's Sessions": 4001 sessions restored 0.09 s after the acquisition, recorded in design/cp-performance-and-logging.md "Takeover record" (vbng #394) |
| CPT-26 | The exit: the leader of a two-replica CP killed over the two-UP group with IPoE and PPPoE dual stack and RADIUS accounting; every session kept with no flap, no second Start, no Accounting-On, monotonic interims; a renewal during the takeover answered from the shipped lease; the old leader back as a follower and caught up; the Lease lost by the leader (the API unreachable) ends its associations within RenewDeadline and the follower leads | ADR 0046 point 8 (the suite's shape); R-125 | done | tests/29-cp-takeover, the ten cases of design/cp-takeover.md "The lab" and the storm measurement, green on the dev box (vbng #394) |

## Options the spec leaves open, and the choice

Decided by Brandon through the question tool on 2026-11-12: twenty
questions in three rounds, every recommendation taken; Q5 (the lab API)
was confirmed after an explanation that the Kubernetes Lease is the
leader-election lock of ADR 0011 and holds no IP lease, which stay
journal records (ADR 0031).

1. **The Lease client.** client-go (about forty modules, ADR 0050
   point 3) against our minimal client gaining three calls on
   `/apis/coordination.k8s.io/v1/namespaces/<ns>/leases/<name>` (GET,
   POST, PUT with the object's resourceVersion so a concurrent update
   conflicts) and the reference algorithm written from
   client-go-leaderelection.md: the observed record and the local
   time it was observed, acquisition only after LeaseDuration on the
   local clock without a change, the optimistic renew on the fast
   path, the transitions count. Chosen: our client. The algorithm is
   about two hundred lines and the text is in the corpus; a
   dependency tree for one object is what ADR 0050 refused.
2. **The parameters.** Chosen: the reference defaults as flags
   (`-lease-duration 15s`, `-lease-renew-deadline 10s`,
   `-lease-retry-period 2s`) with the reference's validation. The UPs
   hold course for the fault window, so a 15 s acquisition wait costs
   subscribers nothing but a delayed renewal; shorter values trade
   skew tolerance for seconds no subscriber sees. kine on sqlite
   renews at this rate without noticing (ADR 0011).
3. **What the follower keeps warm.** The follower's journal on its
   own volume, shipped and durable, plus the Lease observation; it
   holds no in-memory indexes and reads no Redis, and at takeover it
   runs the one restore every CP already runs at start (CPT-14).
   Rejected: applying the shipped records into the components' memory
   as they arrive (hot standby's restoration time) for a second
   restore path, which is v0's D12 and D13. TR-459's warm standby is
   exactly this ("configured, receives configuration updates, not
   actively engaged in any protocol, state sent from the primary").
   The restore time is measured (CPT-25); the day it is too long is
   the day hot standby gets its own note.
4. **Who dials whom.** Chosen: the follower dials the leader, found
   as the Lease's `holderIdentity`, a name that resolves: the pod
   name through a headless Service the chart adds (`<release>-
   replicas`, clusterIP None, the StatefulSet's governing Service so
   `<pod>.<release>-replicas` has a record), the node name in
   containerlab. The replica's name is `-replica-name`, default the
   hostname. Rejected: the leader pushing to a list of followers (the
   leader would need the list; the UP already dials out, ADR 0010).
5. **The shipping unit.** Chosen: journal records by generation and
   metadata writes, as one ordered stream: a `Ship` bidi RPC on a new
   `JournalShipService` (api/proto/osvbng/ship/v1) where the follower
   opens with its name, state epoch, last generation and term, and
   the leader answers with the log from the next generation (records
   in batches, each metadata write in its place between them) or a
   snapshot (every live snapshot key and every metadata key, then the
   log above the floor). The follower writes records at the given
   generation (a new journal entry point beside Append), writes
   metadata synchronously, and compacts when it receives
   `compacted_through` (CPT-11). Rejected: shipping Pebble batches
   (no catch-up point once committed, a ring backlog like v0's);
   shipping the SCi's entities (loses the leases and contexts, which
   are the point).
6. **Synchronous or asynchronous.** Chosen: asynchronous with a
   bounded window (CPT-9): the leader streams what the writer has
   committed, at most 32 unacknowledged batches of 1000 records as
   the SCi does, and a follower that falls further behind is dropped
   and comes back for the log or a snapshot. Rejected: a DHCP ACK or
   an Access-Request held for the follower's fsync; a network round
   trip per setup and a leader that stalls when its follower is down.
7. **A deposed leader.** Chosen: it exits (CPT-4). The kubelet (or
   the lab's restart policy) starts it again and it comes up as a
   follower, catching up or taking a snapshot. Rejected: demoting in
   process; every component would need a stop-and-rejoin path, which
   nothing else needs, and the SCi streams, the timers and the
   accounting queue are simplest to drop whole.
8. **What a follower serves.** Chosen: nothing but its metrics
   listener and the shipping client: no SCi, CPRi or gNMI listener
   until it leads, so the chart's readiness probe (the SCi port)
   already says which pod leads and the Services route to it alone.
   Rejected: serving gNMI reads from the follower (its view is the
   journal, not the live state, and the candidates are per process).
9. **The UP's CP address.** Chosen: `-cp` and `-cp-cpri` take a
   comma-separated list; the agent dials the addresses in order and a
   refused connection moves to the next at once (a manual resolver
   with pick_first). The chart keeps the one Service name. Rejected:
   a VIP or keepalived in the lab (machinery a remote UP cannot use).
10. **The lab's API server.** Chosen: the k3s containerlab node of
    tests/21 provides the API; the two CPs run as containerlab nodes
    outside it with `KUBERNETES_SERVICE_HOST` and `_PORT_HTTPS` set to
    the node and a bind-mounted service account directory the suite
    extracts (the node's server CA, a namespace file, a token from
    `kubectl create token` for a ServiceAccount bound to the Role).
    One code path (CPT-3). The same suite runs `-config-store
    kubernetes` against the same API, because two replicas on the
    file store each have a store of their own, and a follower that
    took over with an empty store would reconcile every UP to nothing
    (CPT-18): a CP started with a Lease and the file store is refused
    at start. Rejected: a lab-only lease implementation (a second code
    path never shipped); running the CPs inside k3s (the two-UP group
    needs tests/20's UP containers and bridges, which the k3s node
    cannot carry).
11. **Divergence.** A deposed leader may have appended records in
    the window before it noticed; those generations exist on no other
    replica and collide with the new leader's. Chosen: a `term`
    metadata written at every acquisition (the Lease's
    `leaseTransitions`) with the generation the term began at; every
    shipped record carries its term; a follower whose tail was written
    under a term the leader did not lead (its last generation above
    that term's start) takes a snapshot (CPT-10). Rejected: truncating
    the follower's tail (impossible once its own compaction folded
    the tail into the snapshot; a Raft-style consistency check buys
    nothing at one leader change per failure).
12. **The epoch floor.** Chosen: the new leader's first association
    epoch for a UP is the greater of its shipped `association_epoch`
    metadata and the Hello's `association_epoch`, plus one (CPT-5).
    The metadata is in the window too; the Hello is not.
13. **A replica with no journal.** Chosen: a replica leads from
    whatever journal it opens, a new one included (the first install
    has no other), minting the state epoch only then; a snapshot in
    progress is marked and a journal whose snapshot never completed
    is opened as empty. A replica that is new while a leader lives
    becomes a follower first, because the Lease is held. Rejected:
    refusing to lead without a completed catch-up (deadlocks the
    first install and a both-volumes-lost recovery, which is state
    loss and must run R-173 anyway).
14. **The exit suite.** Chosen: tests/29-cp-takeover, tests/20's
    topology (the two-UP group, FRR core, FreeRADIUS, the two
    blasters with IPoE and PPPoE dual stack) plus cp2, a second Redis
    is not needed (one Redis per shard), and the k3s node of tests/21
    as the API. The cases of CPT-26.
15. **Transport security.** Chosen: the shipping stream follows the
    SCi: plaintext now, mTLS with the SCi's deferred TLS item, which
    this note adds the ship port to. The records carry no secret (the
    RADIUS secrets are configuration in Secrets).
16. **Where it lives.** Chosen: `internal/cp/replica` holds the Lease
    candidate and the shipping client and server; `cmd/osvbng-cp/main.go`
    gains one gate after the journal opens: run the candidate and the
    shipping client until the Lease is held, then continue exactly as
    today; on the Lease's loss, exit. The journal gains the write-at-
    generation entry point and the snapshot reader. The chart gains
    `replicas` as a value (default 1), the headless Service, the Lease
    verbs on the Role and `-lease kubernetes`; `-lease none` (the
    default, the compose rig and every suite but 29) leads at once
    with no API.
17. **Operational state.** Chosen: `/system/state/replica` in
    osvbng-system (role, name, lease holder, term, acquired-at) and a
    `followers` list (name, acknowledged generation, lag in
    generations, last ack at), the CLI's `show replica`, and metrics
    `osvbng_cp_leader` (0 or 1), `osvbng_cp_lease_transitions_total`,
    `osvbng_cp_ship_lag_generations` per follower.
18. **The partitioned leader.** A leader that reaches the API but not
    the UPs keeps the Lease; the UPs hold course and nothing takes
    over. Chosen: recorded as a known cost beside ADR 0046's partition
    case, not solved: leadership is the API's call, and a CP cut off
    from every UP has no better signal than an operator.

## v0 behavior and audited defects

v0 had one process per node holding both control and user plane, so
its `pkg/ha` (bbcf9e00) mixed what TR-459 separates: the SRG state
machine per group (UP resilience) and the session sync between peers
(CP resilience) rode one peer protocol with one heartbeat. What
carries over is the idea only: a sequenced stream of checkpoints from
the active to the standby, a bulk sync for catch-up, a backlog for
the gap. The implementation does not:

- `sync.go` `HandleEvent`: the send channel is dropped on when full
  (`select` with `default`), so a storm loses checkpoints silently.
- `Run`: a failed `SyncSession` is logged at debug and the checkpoint
  is gone; there is no retry and no acknowledgement-driven resend.
- `sync_receiver.go` `HandleSyncSession`: a sequence gap is warned
  and accepted; nothing is requested again.
- `backlog.go`: a ring of 10000 whose oldest entries vanish, so a
  standby away longer than the ring cannot be fed the gap.
- `server.go` `BulkSync` ignores `FromSequence` and sends the whole
  backlog, else iterates the live sessions; D14: no bulk sync client
  for sessions ever ran, so a standby held nothing older than its own
  boot.
- The checkpoint replaced the lease's instants with the first bind
  (D15); the HA restore was a second code path missing steps of
  `setupSession` (D12, D13; the fix history of restart-survival.md).
- The sender was gated on `active` per SRG, so a node that was backup
  for one group and active for another synced half its sessions.

Ours: the journal is the checkpoint stream already (every record,
in order, durable), the acknowledgement is the watermark, the log
above the compaction floor is the backlog with the snapshot behind
it, and there is one restore.

## Oracles and real equipment

- client-go's `tryAcquireOrRenew` is the oracle for the Lease
  algorithm: our client is written from it and its unit tests replay
  the same cases (held and valid, expired, the fast path's conflict,
  a release).
- The k3s node of tests/21 (rancher/k3s v1.36, kine on sqlite) is the
  API; a Lease renewed every 2 s is the rate every kubelet already
  renews its node Lease at.
- bngblaster 0.9.30 is the flap oracle (sessions-flapped, the renewal
  at T1); FreeRADIUS 3.2.7's detail file is the accounting oracle (one
  Start per session, no Accounting-On, monotonic interims, one Stop),
  as tests/20 reads them.
- containerlab writes every node of a lab into each container's
  /etc/hosts, which is how the follower resolves the holder's name in
  the lab; the suite proves it or passes the address instead.

## No-lock-in and resilience answers

- A second access protocol: ships by record kind; PPPoE's context
  already rides `session-context` and nothing here names a protocol.
- A second transport: records are keyed by subscriber key and circuit
  id; the Lease and the stream know no port or VLAN.
- A non-VPP UP: the agent side changes by one flag (`-cp` as a list);
  the epoch rule is already in the contract.
- Hardcoded policy: the three durations are flags with the reference
  defaults; the window and snapshot threshold are constants named as
  such (CPT-22).
- Resilience (rule 10): the groups, their active member and every
  projected session are journal and configuration, both visible to
  the follower; a takeover changes no group's state, and the promoter
  on the new leader waits for the members to re-associate before it
  judges a loss (ADR 0046 point 2), so a switchover in either
  direction behaves as on one CP. What survives CP failover: every
  record and every metadata key up to the window; what does not is
  CPT-20's list, the same as a restart.

## Exit

- ADR 0055 accepted; design/cp-takeover.md maps every CPT row.
- internal/cp/replica: the Lease candidate against a scripted API
  (held, expired, conflict, release), the shipping client and server
  (order, the watermark, the window, the snapshot, the term), the
  main gate; internal/journal: write at generation, the snapshot
  reader, compaction on instruction; internal/agent: the address
  list.
- tests/29-cp-takeover: the cases of CPT-26, with the restore time
  recorded in design/cp-performance-and-logging.md.
- The chart: `replicas`, the headless Service, the Role's lease verbs,
  tests/21's install unchanged at one replica.
- The implementation issues, in order, one per session: the Lease
  and the replica lifecycle (CPT-2 to CPT-6, CPT-17, CPT-21 to
  CPT-24), journal shipping (CPT-7 to CPT-13, CPT-18, CPT-19), and
  tests/29-cp-takeover with the restore proof (CPT-1, CPT-14 to
  CPT-16, CPT-20, CPT-25, CPT-26). RSV-8 and RS-4 close with the
  third.
