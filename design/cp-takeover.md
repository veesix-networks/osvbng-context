# CP warm standby: the Lease, the follower, journal shipping and the takeover

Living design for ADR 0055 (research/cp-takeover.md, CPT-1 to
CPT-26; vbng #276). The three implementation issues build it in
order: the Lease and the replica lifecycle, journal shipping, the
exit suite. Everything below is design until a row's test names it
built.

## The pieces

- `internal/kube` (moved from `internal/cp/config/kube.go`): the
  minimal API client of ADR 0050 point 3 (in-cluster host and port,
  the service account directory, the token re-read per request), with
  the Secret calls the config store uses and three Lease calls: get,
  create and update on
  `/apis/coordination.k8s.io/v1/namespaces/<ns>/leases/<name>`, the
  update carrying `metadata.resourceVersion` so a concurrent writer
  conflicts.
- `internal/cp/replica`: the Lease candidate (`candidate.go`, the
  reference algorithm), the shipping server on the leader
  (`ship_server.go`) and client on the follower (`ship_client.go`),
  the snapshot (`snapshot.go`), the state provider and metrics
  (`state.go`).
- `internal/journal`: `WriteAt(gen, rec)` for shipped records (the
  writer goroutine commits them in order as it does appends, the
  generation taken from the record), `SetMeta` as today, `Snapshot`
  (every `s` and `m` key, in key order, with the floor) and
  `Restore(snapshot)`, and `CompactThrough(gen)` for the shipped
  floor. A `ship_term` metadata with the term and its start
  generation; `snapshot_in_progress` while a snapshot is being
  applied.
- `api/proto/osvbng/ship/v1`: `JournalShipService.Ship` (bidi).
  Follower to leader: `Open{replica, state_epoch, last_generation,
  term}`, `Ack{generation}`. Leader to follower: `Snapshot{entries...,
  done}`, `Records{records...}` (each a journal `Record` with its
  generation and term), `Meta{name, value}`, `End{reason}`.
  As built (vbng #392, issue #387): `WriteAt` refuses a generation
  that is not the next (a hole is what RS-4 forbids) and a record
  during a restore; `Records(after, limit)` reads the committed log
  above a generation in generation order across the four kinds (one
  iterator per kind, merged), at most `ShipBatchBytes` (1 MB), and
  answers `ErrBelowFloor` when the record after was folded, a
  compaction beside the read included (the result is checked for
  contiguity); `Committed()` is the wake; `WatchMeta` hands every
  metadata write to a watcher with its position, the last generation
  allocated before it, and closes a watcher that let its channel
  fill; `Metas()` is the current set; `Snapshot(fn)` visits the live
  entries and metadata keys under one pebble snapshot and returns the
  floor; `BeginRestore`, `RestoreEntries`, `EndRestore(complete)` are
  the restore, the mark `snapshot_in_progress` set with the keyspace
  cleared and removed at the end, an incomplete end or an open with
  the mark emptying the store; `CompactThrough(gen)` waits for the
  writer to reach the generation and folds through it, so the
  compaction's place in the stream is the generation it folded
  through; `SetCompactAfter` turns the follower's own threshold off
  while it is fed (zero never compacts). The term list is the replica
  package's `ship_term` (replica.Terms, replica.WriteTerm): one
  `{term, start}` per acquisition, the start the last generation held,
  the last 64 kept; a record carries no term of its own because the
  metadata precedes the term's first record in the stream.
- `cmd/osvbng-cp/main.go`: after `journal.Open`, the gate: with `-lease
  none` continue; with `-lease kubernetes` run the candidate and the
  shipping client until the Lease is held, then continue as today;
  the Lease's loss cancels the root context with a reason that makes
  the shutdown exit non-zero after the associations are ended. The
  gate is wiring (rule 6); the candidate and client are the replica
  package's.
- `cmd/osvbng-up/main.go`: `-cp` and `-cp-cpri` split on commas into a
  manual resolver with `pick_first`.
- The chart: `replicas` (default 1), a headless Service
  `<release>-replicas` as the StatefulSet's `serviceName`, the Role's
  `leases` rule (get, create, update), `-lease kubernetes`,
  `-replica-name` from the pod name (`metadata.name` by the downward
  API), the ship port on the pod and the headless Service only.
  As built (vbng #392): the replica's name is
  `$(POD_NAME).<release>-replicas`, the pod's record under the
  headless Service, because the Lease's holder is the name a follower
  dials and a bare pod name has no record (Option 4: "a name that
  resolves"); `-ship-listen :9503` (`service.shipPort`), the port on
  the container and on the headless Service alone.

## The Lease (ADR 0055 point 1)

The candidate keeps `observed` (the last record read, as raw bytes)
and `observedAt` (the local instant it changed), as
client-go-leaderelection.md does. Every RetryPeriod:

1. Leading and the lease valid on the local clock: update with the
   same acquireTime and transitions, renewTime now (the fast path);
   a conflict falls to the slow path.
2. Get. Not found: create with our identity; now leading.
3. The record changed since last observed: record it and the
   instant. A holder named, not us, and `observedAt + LeaseDuration`
   still ahead: not ours, try again next period.
4. Otherwise update with our identity, acquireTime now, transitions
   plus one when the holder was another; now leading.

Leading ends when a renew has not succeeded for RenewDeadline. The
validation at start is the reference's: LeaseDuration greater than
RenewDeadline, RenewDeadline greater than 1.2 times RetryPeriod, all
greater than zero (NewLeaderElector's check as written; the tests run
the candidate at milliseconds). A graceful stop updates the Lease
with an empty holder after the associations are ended
(ReleaseOnCancel's warning: the critical path is finished first). The
term is the transitions count read back from the record at
acquisition.

As built (vbng #390, issue #386): `internal/cp/replica/candidate.go`
`tryAcquireOrRenew` step for step, the observed record compared on
its spec (the resourceVersion moves on every write, the spec only on
a change), the candidate's clock a function a test replaces, the
renew round bounded by a context at RenewDeadline so a hung API call
ends with the round; `Acquire` blocks until held, `Renew` returns
`ErrLost`, `Release` is tryRelease. `mode.go` `Enabled` reads
`-lease` and refuses the file store. The Lease API is the kube
package's three calls over the shared client (`internal/kube`,
`client.go`, `secret.go`, `lease.go`), `MicroTime` as the API
serializes it.

## The follower (ADR 0055 points 2 and 3)

Opens its journal, starts the metrics listener and the candidate, and
dials the holder named by the Lease (`<holder>:<ship port>`) with
`Open`. On `Snapshot` it sets `snapshot_in_progress`, clears its
keyspace, writes every entry, and clears the flag on `done`; a journal
opened with the flag set is emptied first. On `Records` it writes
each at its generation and acknowledges the last once the syncer has
made it durable (the journal's `Sync`). On `Meta` it writes the key
synchronously; `compacted_through` runs `CompactThrough`. On `End`
or a stream error it re-reads the Lease and dials the holder again
after RetryPeriod. The follower serves no SCi, CPRi or gNMI and reads
no Redis; its view of the world is its disk.

As built (vbng #392): `ship_client.go` `Client.Run` beside the
candidate in main's gate, the holder read from the candidate's state
on every attempt, a holder of the follower's own name not dialled,
the retry the Lease's RetryPeriod. Open carries the replica's name,
its `state_epoch` metadata (zero for none), `Last()` and the last
term of its `ship_term` list. A batch is written with `WriteAt`,
then `Sync`, then acknowledged; a snapshot's `done` is acknowledged
with the floor once applied; a metadata write is `Sync` then
`SetMeta`, so the store never holds a metadata ahead of the log it
followed; `compacted_through` is `CompactThrough`. A record that
would leave a hole or a compaction instruction that is no generation
ends the stream with the error logged (the leader re-decides at the
next Open). The stream ending for any reason mid-snapshot empties the
store (`EndRestore(false)`, "snapshot cut short"). Its own compaction
threshold is off while it runs and restored when it returns, which
is the takeover's first step.

## The leader's shipper (ADR 0055 point 3)

Per follower stream: on `Open`, decide the feed. The log can feed a
follower whose state epoch is ours, whose last generation is at or
above the floor, and whose term is ours or whose last generation is
at or below the start of the first term it lacks; else a snapshot.
Then the log from `last_generation + 1`: the journal's records above
that generation in batches of 1000, every metadata write the leader
makes placed in the stream at the generation it followed, at most 32
batches unacknowledged. The writer's commit is the point a record
becomes shippable (the visible log is a prefix, ADR 0011 amendment).
A follower whose unacknowledged window would exceed 64 batches is
ended with a reason and comes back for the log or a snapshot. The
acknowledged generation per follower is the watermark the state and
the metric show.

As built (vbng #392): `ship_server.go` `Shipper`, one `Ship` handler
per follower. The journal on disk is the queue: a batch is read with
`Records` from the committed log when the window has room, so no
record is buffered per follower and the SCi's in-memory queue has no
counterpart here (rule 1: the log already is the ordered, durable
queue). The feed decision `feed` is the research's: the log for a
follower of the leader's state epoch whose last generation is at or
above the floor and at or below the log's end and whose tail is of a
term the leader led (its term the leader's, or its last generation
at or below the start of the first term it lacks); else a snapshot
with the reason logged ("no state epoch", "another state epoch",
"below the floor", "ahead of the log", "unknown term", "stale
term"). The watch on metadata precedes the decision, so a write
during the snapshot is in the stream; after Open the follower is
brought level with the metadata as it stands, placed at the
generation of that instant. Constants: `ShipBatch` 1000,
`ShipWindow` 32 (the shipper waits for an acknowledgement),
`ShipQueueMax` 64: with records never buffered, what a follower can
fall behind on is the metadata it has not taken, held per stream in
position order, and a follower past that bound is ended with
"lagging" (the SCi's 64-batch bound, applied to the one thing held
in memory). "below the floor" ends a follower whose next record a
compaction folded while it was fed. The watermark starts at the
follower's claimed generation on a log feed and at zero on a
snapshot feed until the snapshot is acknowledged; a follower's entry
leaves the list when its stream ends. Log lines: "feeding the log",
"feeding a snapshot" (reason), "snapshot sent" (entries, floor,
duration), "follower caught up" (generation, once per stream),
"shipping ended" (reason).

## The takeover (ADR 0055 point 5)

On acquisition: cancel the shipping client, write `ship_term`, load
the running generation from the config store (refused at start with
the file store and a Lease), then `cp.NewServer` (replays apply),
`allocator.Restore`, `pipe.Restore`, the orchestrator, the listeners:
the start sequence of main.go from the point the gate sits at. The
association epoch rule in `Associate`: `s.epoch = max(s.epoch,
hello.association_epoch)` before the increment. Nothing else in the
takeover is new code: the state epoch, the UP epochs, the
accounting-on acknowledgements and the last-seen instants are the
shipped metadata; the pending Starts and Stops, the interim cadence
and the counter folds are the records (ADR 0033, ADR 0046).

As built (vbng #392): `Acquire` returns, the shipping client is
cancelled and waited for (no write lands after this point),
`replica.WriteTerm` records the term at the last generation held,
and main continues at `cp.NewServer`, which reads the shipped state
epoch instead of minting one; the config store is opened after the
gate, so the running generation is loaded at the takeover by
construction. The leader's own `Shipper` is built after the server
(the state epoch exists) and its listener opened with the others;
the shutdown cuts the followers' streams after the SCi and CPRi
stopped. A CP with `-lease none` runs no shipper and writes no term.

## The deposed leader (ADR 0055 point 6)

The candidate's loss cancels the root context: the SCi server cancels
every association (the UPs' agents retry every second and find the
new leader through the Service or the next address), the CPRi server
stops, the components stop in reverse order, the process exits with
status 2. The kubelet's restart policy (and the lab's) starts it
again; it finds the Lease held and follows. Between the loss at
RenewDeadline and the follower's acquisition at LeaseDuration there
are at least 5 s with the reference defaults in which neither leads.

As built (vbng #390): main's root context is a `WithCancelCause` over
the signal context; `Renew`'s `ErrLost` is the cause, the stop
sequence runs as for a signal, and once the components have stopped
the process exits 2 (a signal's cause is nil and releases the Lease
instead). The follower's life is the gate: `Acquire` under the same
context, a stop while following is a clean return. `-replica-name`
empty is the hostname. `cmd/osvbng-cp/main_test.go` runs main in
process against a fake API server (`exit` and `stderr` are package
variables the test replaces) for the gate, the follower's listeners,
the loss and the release.

## The state and metrics (ADR 0055 point 8)

osvbng-system gains `/system/state/replica`: `role` (leader, follower,
single), `name`, `holder`, `term`, `acquired-at`, and `followers`
(list by name: `acknowledged-generation`, `lag`, `last-ack-at`). The
provider reads the candidate and the shipper. The CLI's `show
replica` prints it. Metrics: `osvbng_cp_leader` (0 or 1),
`osvbng_cp_lease_transitions_total`, `osvbng_cp_ship_lag_generations`
with a `follower` label. Log lines: `lease acquired` (term), `lease
lost` (reason), `follower caught up` (generation), `snapshot sent`
and `snapshot applied` (entries, duration).

As built (vbng #390): `/system/state/replica` with `role` (LEADER,
FOLLOWER, SINGLE; the enum is upper case as every enum of the model
is, YM-13), `name`, `holder`, `term` and `acquired-at`, served by the
system module's provider from a `system.Replica` the candidate
implements, SINGLE when main hands it none; the `followers` list and
`osvbng_cp_ship_lag_generations` land with the shipper (#387), which is
their only source. `show replica` is the CLI's first tree view (a view
with no columns names a container). `osvbng_cp_leader` and
`osvbng_cp_lease_transitions_total` are the candidate's own
`prometheus.Collector`, registered beside the tree's collector on a
leader and alone on a follower, which has no state assembly to read;
a CP with `-lease none` emits neither. A follower logs `osvbng-cp
following` with its metrics address, a leader `osvbng-cp serving` with
every bound address.

As built (vbng #392): the `followers` container under
`/system/state/replica`, a list `follower` keyed by name with a
`state` container (`name`, `acknowledged-generation`, `lag`,
`last-ack-at`; YM-11), read through `system.Replica.Followers()`
from the candidate, which carries the leader's shipper; absent on a
follower and on a single. `show replica` prints it as part of the
tree. `osvbng_cp_ship_lag_generations{follower}` is the shipper's own
collector beside the candidate's on the leader's metrics listener.
The follower's log lines: `shipping from` (holder, last generation,
state epoch, term), `snapshot applied` (entries, generation,
duration), `shipping ended by the leader` (reason), `shipping stream
ended` (the error) and `snapshot cut short`.

## The lab (ADR 0055 point 9)

tests/29-cp-takeover: tests/20's topology (up1, up2 in one group,
the FRR core, FreeRADIUS, the two blasters) plus `cp2`, one Redis,
and the k3s node of tests/21 as the API. Setup: the node up, a
namespace, a ServiceAccount with the CP's Role (secrets and leases),
a token from `kubectl create token`, the node's server CA and the
namespace written into a bind directory each CP mounts at the service
account path; both CPs with `KUBERNETES_SERVICE_HOST` set to the
node, `-lease kubernetes`, `-config-store kubernetes`, `-replica-name`
their node names; both UPs with `-cp cp:9500,cp2:9500` and the CPRi
list. Cases, in order:

1. One CP Leads And The Other Follows With Zero Lag.
2. The Subscribers Come Online On Both Members With One Start Each.
3. Killing The Leader Moves The Lease Inside Its Duration.
4. No Session Flapped Across The Takeover (bngblaster counts, no
   second Start, no Accounting-On, interims monotonic, the FreeRADIUS
   detail as tests/20 reads it).
5. A Renewal During The Takeover Is Answered From The Shipped Lease.
6. The Old Leader Returns As A Follower By Snapshot.
7. A Leader Cut From The API Ends Its Associations Within The Renew
   Deadline (iptables on the leader's management interface toward the
   node; the UPs re-associate with the follower with a higher epoch).
8. A Graceful Stop Releases The Lease At Once.
9. A Switchover Under The New Leader Moves The Group.
10. Each Stop Counts What The Subscriber Sent Through Every Member.

The takeover's restore time (`sessions restored` against `lease
acquired`) at the storm suite's counts is recorded in
design/cp-performance-and-logging.md.

As built (vbng #394, issue #388): tests/29-cp-takeover as above, with
these shapes decided by the lab. The CPs wait for the node: the
suite's deploy runs in the background, the service account is made
on the node as soon as its API answers (the namespace, the chart's
rbac.yaml rendered by helm, the node's server CA, a token from
`kubectl create token`), the token is written last and is the node's
healthcheck, which both CPs' create stage waits for (containerlab
stages); the node runs no workload, so every packaged component is
disabled. The roles are read from the Lease (whichever replica won
leads first) and swapped at every takeover. The kill case cuts the
leader's shipping stream first (iptables on its ship port) and waits
for the follower's lag to rise, so the leader dies with records its
follower never took and the returning old leader is fed a snapshot
for "stale term", the divergence of point 4, rather than the log.
The API cut is iptables on the leader toward the node; the loss
exits 2 and the lab's restart policy starts the container again as
the kubelet would, so the evidence is the container's restart count
and a new following life, not an exited container. The RADIUS source
address of tests/20's configuration has no place in one two replicas
share and is unset; the dynamic authorization listener is enabled
with no address (ADR 0056, vbng #396) and tests/18's CoA and
Disconnect run against whichever replica leads: a CoA moves the IPoE
session's profile on both members before the first takeover, the
change holds across it and a CoA to the new leader lands, and a
Disconnect on the replica that leads at the end ends the ungrouped
session; the follower answers nothing on 3799. FreeRADIUS's detail
module is replaced so both replicas' records land in one file in the
order received. The storm measurement is an eleventh case after the
Stops: a storm blaster on the access bridge brings 4000 dual-stack
IPoE sessions on the group's circuit ac-storm (ACCEPT_ALL, its own
/16 and IPv6 gateway on srg-1) and the leader is killed under them.
Found and fixed on the way: the VPP driver's cached counters dump is
keyed by the session's addresses, so the agent's final report at a
deletion that shared its batch with the IPv4 family's release looked
the session up under its new key in a snapshot taken before the
change, found nothing, and the Stop went out on the bound with the
last push (100 packets short); the driver moves the session's entry
to its new key when it changes a session
(`TestIpoeSessionCountersFollowAFamilyChange`). Dropping the snapshot
instead made a dual-stack release wave dump every session's counters
per session and tests/19's drain missed its bound.

## The pair without Kubernetes (ADR 0090)

research/cp-pair-lock.md, CPP-1 to CPP-15; vbng #591. Everything
above is unchanged on a pair except the lock and where the
generations live.

- `api/proto/osvbng/lease/v1`: `LeaseVoteService` with `Vote(VoteRequest)
  returns (VoteReply)` and `Release(ReleaseRequest) returns
  (ReleaseReply)`. `VoteRequest{lease, candidate, term,
  duration_ms}`, `VoteReply{granted, holder, term}`,
  `ReleaseRequest{lease, candidate}`.
- `internal/cp/replica/voter.go`: the `Voter` (per lease name a holder
  and an expiry in memory, the highest term in a JSON file written
  with a rename and an fsync before the answer that raised it), its
  start instant for the restart silence, its own LeaseDuration as the
  ceiling a request may ask. A test replaces its clock. A vote whose
  context has ended grants nothing, read under the voter's lock
  (osvbng #782): a round ends at its majority or its wait and cancels
  the votes still on their way before the candidate releases, so a
  vote that reaches the voter after that release is refused there,
  and one that reached it before is what the release gives back.
  Without it a late first-round vote was granted after the release
  of a short second round and held the voter for a whole lease with
  no candidate behind it. A takeover includes two syncs of the local
  voter's disk, one a round, and the round waits for them: with the
  other box dead the majority is the local voter and the witness, so
  the local answer cannot be done without, and its term must be on
  disk first (CPP-6). Measured on a lab node (osvbng #971): 6.4 ms a
  sync at the median and 21 ms at most, beside rounds RetryPeriod
  apart and a lease that must run out, both the operator's; on a
  busy disk a round took 0.8 to 1.5 s (osvbng #782). Bounding the
  wait would end a round sooner and no takeover sooner, since the
  next round needs the same sync, so the round is left as it is.
- `internal/cp/replica/pair.go`: the `Pair` candidate over three
  `VoteClient`s (the local voter called in process, the two others by
  gRPC with a deadline of RetryPeriod), `Acquire`, `Renew`, `Release`,
  `State`, `Collector`, with `Followers` from its `Shipper` as the
  Lease candidate has. main takes either through one small interface
  in the replica package (`Leader`), which both satisfy.
- `mode.go`: `Enabled` learns `pair` and requires `-config-store
  journal` for it.
- `internal/cp/config/persist_journal.go`: `Journal` persistence over
  `KIND_CONFIG_GENERATION` records keyed by the zero-padded number;
  Save appends and deletes past the retention, Confirm rewrites the
  record, Load replays the kind.
- `cmd/osvbng-cp/main.go`: `-lease-witness` (serve the voter and
  return), `-lease-voters`, `-lease-vote-listen`; with `pair` the
  voter is served before the gate and stopped last.
- deploy/box: the pair's settings in `env.example` and the page's
  "A pair" section with the witness's command and the recovery of
  ADR 0090 point 9.
- tests/50-cp-pair: tests/29's topology with a `witness` node in
  place of the k3s node, both CPs with `-lease pair` and
  `-config-store journal`, each with its own Redis.

| Id | Where | Test |
| --- | --- | --- |
| CPP-1 | `voter.go` grant rule and instance, `pair.go` majority, `DialVoters` | built: `TestTwoCandidatesNeverBothHoldAMajority`, `TestVoterGrantsOneHolderAtATime`, `TestVoterTellsInstancesOfOneNameApart`, `TestDialVotersRefusesACountedTwice`; tests/50 "A Cut Between The Boxes Keeps The Leader" |
| CPP-2 | `pair.go` | built: `TestPairLosesWithoutAMajorityAtTheRenewDeadline`, `TestAcquisitionDoesNotWaitOnADeadVoter`; tests/50 "The Witness Stopped Changes Nothing", "Killing The Leader Moves The Lead Inside Its Duration" |
| CPP-3 | `pair.go` Renew, main's loss path | built: `TestPairLosesWithoutAMajorityAtTheRenewDeadline`, `TestPairLosesAfterAStall`; tests/50 "A Leader Cut From Both Voters Exits And The Follower Leads" |
| CPP-4 | `pair.go` round timing, `NewPair` bounds | built: `TestVoterGrantsOneHolderAtATime`, `TestPairOptionsBounds`, `TestLeaseWithFileStoreIsRefused` |
| CPP-5 | `voter.go` restart silence | built: `TestVoterIsSilentAfterStart`, `TestVoterSilenceOutlastsAnEarlierLongerLease`, `TestWitnessServesVotesOnly` |
| CPP-6 | `voter.go` terms file, `pair.go` second round and Renew | built: `TestAcquisitionTermExceedsEveryEarlier`, `TestVoterTermSurvivesRestart`, `TestPairLosesOnALaterTerm` |
| CPP-7 | `pair.go` release | built: `TestSplitVoteReleasesAndRetries`, `TestShortSecondRoundReleases`, `TestCancelledAcquireReleases`, `TestAVoteThatArrivesAfterItsRoundGrantsNothing` |
| CPP-8 | `pair.go` Release | built: `TestPairReleaseFreesEveryVoter`, `TestPairTakeoverLoadsTheShippedGeneration`; tests/50 "A Graceful Stop Hands Over At Once" |
| CPP-9 | main's witness branch, `RunWitness` | built: `TestWitnessServesVotesOnly`, `TestRunWitness`; tests/50 "The Witness Serves Its Vote And Nothing Else" |
| CPP-10 | `persist_journal.go` | built: `TestJournalStoreKeepsTheRetention`, `TestJournalStoreShipsToTheFollower`, `TestPairTakeoverLoadsTheShippedGeneration`; tests/50 "No Session Flapped Across The Takeover" |
| CPP-11 | deploy/box `pair.yml`, tests/50 topology | built: tests/50 "No Session Flapped Across The Takeover" |
| CPP-12 | `pair.go` State and collector | built: `TestPairStateAndMetrics` |
| CPP-13 | `pair.go` Acquire | built: `TestTwoCandidatesNeverBothHoldAMajority`; tests/50 "One CP Leads And The Other Follows With Zero Lag", "Started Together Exactly One Leads" |
| CPP-14 | deploy/box README "A pair", `OSVBNG_LEASE` | built: `TestNoLeaseOnTheJournalStoreLeadsFromIt` |
| CPP-15 | tests/50-cp-pair | built: every tests/50 case above |

## Resilience contract (rule 10) and no-lock-in answers (rule 9)

The replica package projects nothing to a UP and changes nothing on
a group's state change; what survives CP failover is every record and
metadata key up to the window. A second access protocol, transport or
dataplane touches none of it: the stream carries journal records by
kind, the agent's change is one flag. The durations are flags; the
window, batch and snapshot threshold are named constants.

## Ledger mapping (CPT-1 to CPT-26)

Design until built; each row's Test is the one that will close it.

| Id | Where | Test |
| --- | --- | --- |
| CPT-1 | the follower above; ADR 0055 point 2 | built: tests/29 "One CP Leads And The Other Follows With Zero Lag", "Killing The Leader Moves The Lease Inside Its Duration" |
| CPT-2 | the gate in main; the follower opens no listener | built: `TestFollowerServesNothing`, `TestGateWaitsForTheLease`; tests/21 "A Second Replica Follows And Is Not An Endpoint" |
| CPT-3 | `candidate.go` | built: `TestAcquireOnlyAfterLeaseDurationUnchanged`, `TestRenewFastPathAndConflict`, `TestCreateWhenAbsent`, `TestHandWrittenLeaseAndCancelledRenew` |
| CPT-4 | the deposed leader above | built: `TestLossEndsAssociationsAndExits`; tests/29 case 7 |
| CPT-5 | `Associate`'s epoch floor | built: `TestWelcomeEpochExceedsTheHellos`; tests/29 case 7 |
| CPT-6 | the graceful stop | built: `TestReleaseEmptiesTheHolder`, the release after the listeners in `TestGateWaitsForTheLease`; tests/29 case 8 |
| CPT-7 | `ship_server.go`, `WriteAt` | built: `TestShippedLogIsAPrefixWithTheSameGenerations`, `TestMetadataArrivesInItsPlace`, `TestClientRefusesWhatWouldBreakItsLog`; the journal's `TestWriteAtKeepsTheLogContiguous`, `TestRecordsReadsTheCommittedLogInGenerationOrder`, `TestRecordsRefusesAHole`, `TestWatchMetaCarriesThePosition` |
| CPT-8 | the acknowledgement and the window | built: `TestAckOnlyOnceDurable`, `TestWindowBoundsTheUnacknowledged`; tests/21 "A Second Replica Follows And Is Not An Endpoint" (lag 0); tests/29 case 1 |
| CPT-9 | the shipper never blocks an append | built: `TestAppendNeverWaitsForAFollower`, `TestASlowFollowerIsEndedNotWaitedFor`, `TestASnapshotCutByTheFollowerEndsTheStream` |
| CPT-10 | `snapshot.go`, the feed decision | built: `TestSnapshotWhenBelowTheFloor`, `TestSnapshotOnAnotherStateEpoch`, `TestSnapshotOnAStaleTerm`, `TestIncompleteSnapshotOpensEmpty`; the journal's `TestSnapshotRestoresToTheSameState`; tests/29 case 6 |
| CPT-11 | `CompactThrough` on the shipped floor | built: `TestFollowerCompactsOnInstructionToTheSameFold`; the journal's `TestCompactThroughFoldsTheSame`, `TestCompactThroughWaitsForTheRecords` |
| CPT-12 | the shipped `state_epoch` | built: `TestTakeoverKeepsTheStateEpoch` (internal/cp), `TestTakeoverLoadsTheRunningGeneration` (the epoch on disk after the takeover); tests/29 case 4 (no R-173 on either UP) |
| CPT-13 | the shipped `accounting_on_acked/` | built: `TestTakeoverSendsNoAccountingOn` (internal/cp/pipeline); tests/29 case 4 |
| CPT-14 | the takeover runs main's start sequence | built: `TestTakeoverLoadsTheRunningGeneration`; tests/29 "A Renewal During The Takeover Is Answered From The Shipped Lease" |
| CPT-15 | ADR 0033 and 0046 as they stand | built: tests/29 "No Session Flapped Across The Takeover", "The Interims Continue After The Takeovers", "Each Stop Counts What The Subscriber Sent Through Every Member" |
| CPT-16 | the UPs hold course; the agent's retry | built: tests/29 "Killing The Leader Moves The Lease Inside Its Duration" (re-association 18 to 20 s after the kill, the window 10 min), "No Session Flapped Across The Takeover" |
| CPT-17 | the agent's address list; the readiness probe | built: `TestAgentTriesEachAddressInTurn`; tests/21 "A Second Replica Follows And Is Not An Endpoint"; tests/29 case 3 |
| CPT-18 | the store check at start; the Load at takeover | built: `TestLeaseWithFileStoreIsRefused`, `TestTakeoverLoadsTheRunningGeneration` |
| CPT-19 | lock.go unchanged; the follower opens no Redis client | built: the follower's half in `TestFollowerServesNothing`, one Redis in the chart (tests/21); the shared lock under two replicas with tests/29 |
| CPT-20 | ADR 0046 point 7 as it stands | built: tests/29 "No Session Flapped Across The Takeover" (the same state epoch, nothing deleted, the PPPoE session never renegotiated) |
| CPT-21 | `state.go`, the CLI, the metrics | built: `TestReplicaStateAndMetrics`, `TestComponentsStateFromDriverStatus`, the CLI's `TestViewsAgainstTheSchema` and its golden; the followers with #387; tests/29 case 1 |
| CPT-22 | the three flags and the validation | built: `TestLeaseFlagsValidateAsTheReference`, `TestLeaseWithFileStoreIsRefused` |
| CPT-23 | the chart's Role | built: tests/21 "The Seed Commits Generation 1 As A Secret" |
| CPT-24 | the Lease name; one Redis | built: tests/21 "The One Replica Leads By The Lease"; tests/29 (one Redis in the topology) |
| CPT-25 | the recorded restore time | built: tests/29 "The Takeover Restores The Storm's Sessions"; design/cp-performance-and-logging.md "Takeover record" |
| CPT-26 | tests/29 | built: every case above, green on the dev box (vbng #394) |
