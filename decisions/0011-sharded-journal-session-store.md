# ADR 0011 - Session store: embedded per-shard journal with lease-based leadership

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

The CP needs durable session state: active sessions with their AAA
context (accounting session ids, auth outcome, CoA bindings), address
leases and their timers, SRG placement, and the per-shard desired-state
generation journal the SCi is built on. Constraints already decided
elsewhere:

- ADR 0003: must run on ONE node with no mandatory quorum; must scale
  to a sharded central CP cluster.
- Write rate: PPPoE reconnect storms mean thousands of session
  transitions per second per shard, each a small write on the session
  setup latency path.
- Sharding: exactly one CP controller writes a shard at a time; the
  SCi association epoch (ADR 0010) already enforces single-writer
  toward the UP.
- Uniquely for this system, the UPs are a recovery source: applied
  desired state can be rebuilt from Hello/audit. Only CP-side context
  (lease timers, AAA/accounting context, pending establishments) is
  unrecoverable from below, which softens the durability burden a
  general database of record would carry.
- v0 already built and proved per-session incremental sync plus bulk
  sync between HA peers (pkg/ha SyncSender/BulkSync); this is logic
  osvbng can carry over.

## Decision

**Each CP instance embeds a local KV store (pebble); session state
lives in per-shard journals; shard leadership is a Kubernetes Lease;
replication is leader-to-follower journal shipping.** No external
database is required at any deployment size.

- **The journal IS the desired-state log.** A shard's record stream is
  the ordered sequence of Applies (generation-stamped) plus CP-only
  session context records, with periodic snapshots for compaction and
  fast follower catch-up. One mechanism serves SCi programming,
  durability, replication and CP failover resume.
- **Embedded pebble** (LSM, write-optimized, Go-native): session churn
  is write-heavy; bbolt's fsync-per-transaction B+tree profile is
  wrong for storms. One pebble instance per CP pod, one keyspace per
  owned or followed shard.
- **Shard leadership via Kubernetes Lease objects**: native on every
  conformant cluster including single-node k3s (kine/sqlite handles
  the low renewal rate trivially), no etcd operations owned by us, no
  quorum of our own. Losing the lease means stop writing, demote to
  follower; the SCi association epoch makes a deposed leader harmless
  toward the UP even before it notices.
- **Replication = journal shipping** to the shard's follower CP
  instance(s): the generalization of v0's proven HA session sync.
  Follower applies the journal to its local pebble; failover is
  acquire lease, replay tail, Hello the UP with the resumed epoch.
  Deployment shapes: single node = leader only, no follower (loss
  recovery = UP audit plus re-establishment of CP-only context, and
  subscribers stay forwarding throughout per ADR 0010); HA pair = one
  follower; central cluster = leaders and followers spread across
  instances, rebalance = snapshot transfer plus tail.
- **What does NOT live here**: operator config (Mi config tree:
  versioned files/API, small, separate concern), long-term accounting
  (streams to RADIUS; the store keeps only live counters context),
  metrics (gNMI/Prometheus).

## Consequences

- Zero external dependencies at every size; the entry deployment
  stays one binary plus its data directory, and "bring your own
  cluster" central CPs need nothing but the k8s API they already
  have.
- We own replication correctness, deliberately scoped: ordered
  per-shard leader-to-follower journal, not a general distributed
  database; v0's sync machinery is the ported starting point.
- Storm ingestion is a local LSM append, off the network; the
  follower lags by shipping latency, bounded by the same watermark
  discipline as ADR 0010, and a failover replays the tail before
  taking over.
- Single-node deployments accept CP-context loss on disk death
  (sessions keep forwarding; re-establishment repopulates), which is
  the honest entry-tier tradeoff and documented sizing guidance adds
  a second node to remove it.
- If a customer ever demands SQL visibility into sessions, that is a
  read-side export, not a store swap.

## Alternatives considered

- **etcd as the session store:** quorum machinery against ADR 0003's
  entry constraint, fsync-per-raft-commit latency and known write
  ceilings against storm churn, 8GB practical limit. Fine for leases
  (we use the k8s Lease API which may sit on etcd or kine); wrong for
  session data.
- **PostgreSQL:** handles the write rate, but mandates operating an HA
  database inside every customer's CP cluster; unacceptable
  operational weight for the appliance tier. Revisit only as an
  optional read-side export target.
- **Redis/KeyDB:** persistence semantics too weak for lease timers and
  AAA context; v0's deleted Redis-based prototype (pkg/srg) is the
  cautionary history.
- **No store, rebuild everything from UPs:** attractive purity, but
  lease timers, accounting session ids and pending establishment
  context exist only CP-side; losing them on every CP restart would
  force mass re-establishment events.

## Amendment (2026-10-30, vbng #298): an append never waits on a commit

The journal ordered its generations with a lock held across Pebble's
NoSync Set. tests/19's mutex profile put `journal.Append` at the top
of the CP's wait, and a trace of the wave found a compaction's batch
rotating the WAL inside Pebble's commit with a 233 ms fsync, every
appender queued behind it. Appenders that wait on a group commit
instead (a writer goroutine, then a leader-follower group) lost the
A/B: a parked appender's wake made the median append 131 us against
the lock's 2.2 us. Decided (Brandon, 2026-10-30, through the
question tool, the recommendation taken):

1. An append validates and marshals its record on its caller, takes
   the next generation and its place in a bounded write queue in one
   short critical section, and returns. One writer goroutine commits
   the queue in order, every record already queued (up to 1 MB) in
   one NoSync Pebble batch; the syncer's fsync per interval is
   unchanged.
2. Generations stay contiguous and in Pebble's commit order, so the
   visible log is always a prefix (RS-4). A replay and Sync wait for
   the writer to reach every generation appended before them, so a
   read after an append sees it.
3. What can refuse an append (validation, marshalling, a closed
   journal) refuses it before the caller moves memory (RS-2). A
   commit the writer cannot make after the appends were acknowledged
   stops the CP, as Pebble already does on a WAL failure; a hole in
   the log is what RS-4 forbids.
4. The durability window of the decision above gains the queue's
   delay: microseconds in a storm, up to a stalled commit (a WAL
   rotation) at worst. The queue holds 16384 records, twice a 233 ms
   stall at 3000 setups a second; a full queue backpressures the
   appenders. The accepted trade is unchanged in kind: what the window
   can lose is CP-only context a re-establishment rebuilds.

design/cp-performance-and-logging.md "Storm record" has the before
and after.
