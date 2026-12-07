# ADR 0055 - CP warm standby: the shard's leader by Kubernetes Lease, the follower fed by asynchronous journal shipping, takeover as the one restore

- Status: Accepted (2026-11-12, Brandon: grilled in twenty questions
  over three rounds on research/cp-takeover.md, every recommendation
  taken)
- Date: 2026-11-12
- Deciders: Brandon
- Issue: vbng #276
- Amends: ADR 0011 (the mechanics it left open), ADR 0031 point 3 (a
  follower keeps nothing warm in Redis), ADR 0050 (the chart's replica
  count, the Role, a headless Service)
- Amended by: ADR 0090 (a second lock backend for a pair without
  Kubernetes, and the journal configuration store)
- Amended by: ADR 0070 (what the shipping window costs an L2TP
  tunnel, and the one forward resynchronisation that bounds it)

## Context

ADR 0011 decided that CP resilience is a Kubernetes Lease per shard
and leader-to-follower journal shipping, with failover by acquiring
the Lease, replaying the tail and re-associating with a higher epoch,
and none of it exists: the chart is a StatefulSet of one, RS-4 and
RSV-8 are open, and phase 1 closed on cold standby (ADR 0046 point 6).
TR-459 asks for warm standby for the CP (5.6 R-125 SHOULD) and the M2
definition of done is a node failure survived. research/cp-takeover.md
read the Lease API and client-go's leader election (fetched into the
corpus), TR-459's definitions and 6.3, the ADRs that bind a restart,
the code as it stands and v0's pkg/ha, and ledgered CPT-1 to CPT-26.
Three facts shaped the decision:

- A takeover is a restart of a different process from the same
  journal. Everything ADR 0026, 0031, 0033, 0045 and 0046 decided for
  a CP restart (the state epoch kept so no UP runs R-173, no
  Accounting-On within an epoch, one restore that finishes mid-way
  work, the positions of ADR 0046 point 7) holds for a takeover
  unchanged, provided the follower's journal is the leader's up to a
  window, metadata included.
- client-go's leader election does not fence: a deposed leader must
  make itself harmless. Our fence is already in the contract (the
  association epoch, ADR 0010, and the UP's refusal of a lower one),
  with one gap: a UP dials one CP at a time, so a deposed leader that
  keeps its streams open keeps the UP.
- v0's HA sync (pkg/ha) dropped checkpoints on a full channel, lost
  failed sends, warned on gaps and never repaired them, kept a ring
  backlog, and restored through a second code path (D12 to D15). The
  journal is already the ordered, durable, acknowledgeable stream v0
  lacked.

## Decision

**One replica of a shard leads, named by a coordination.k8s.io Lease
acquired by the reference algorithm on our minimal client; the
follower holds nothing but its own copy of the journal, fed
asynchronously by the leader in generation order with metadata in
place; a takeover is the one restore every CP runs at start; a leader
that loses the Lease exits.**

1. **The Lease** (CPT-2, CPT-3, CPT-22 to CPT-24). One Lease per
   shard, `<instance>-<shard>`, in the CP's namespace; the Role gains
   get, create and update on leases. The client is three REST calls on
   the kube package (moved out of internal/cp/config to be shared) and
   the algorithm written from client-go-leaderelection.md: the
   observed record and the local instant it changed, acquisition only
   after LeaseDuration without an observed change, the optimistic
   renew, `leaseTransitions` incremented at every acquisition. The
   flags `-lease-duration`, `-lease-renew-deadline` and
   `-lease-retry-period` carry the reference defaults (15 s, 10 s,
   2 s) and its validation. `-lease none` is the default and leads at
   once with no API (the compose rig, every suite but the takeover
   suite); the chart sets `-lease kubernetes`. The Lease is the
   leader-election lock of ADR 0011 and holds no subscriber data; IP
   leases stay journal records (ADR 0031).
2. **The follower** (CPT-1, CPT-19, CPT-20). A replica that does not
   hold the Lease opens its journal, runs the Lease candidate and the
   shipping client, listens for metrics, and nothing else: no SCi,
   CPRi or gNMI listener, no restore into memory, no Redis. The
   chart's readiness probe on the SCi port therefore names the leader
   and the Services route to it alone. A new replica with a leader
   alive is a follower first because the Lease is held; a replica
   that finds the Lease free leads from whatever complete journal it
   opens, an empty one included (the first install; both volumes lost
   is state loss and runs R-173 as ADR 0026 decided).
3. **Shipping** (CPT-7 to CPT-11). The follower dials the Lease's
   holder by name (`-replica-name`, default the hostname; the pod name
   resolves through a headless Service the chart adds as the
   StatefulSet's governing Service, the node name in containerlab) on
   a `Ship` bidi RPC of a new `JournalShipService`, opening with its
   name, state epoch, last generation and term. The leader streams
   records by generation in batches with each metadata write in its
   place, at most 32 unacknowledged batches of 1000 records; the
   follower writes records at the given generation, metadata
   synchronously, acknowledges a generation once durable, and compacts
   when it receives `compacted_through`, so both stores hold the same
   floor and the same fold. A follower the log cannot feed (empty or
   of another state epoch, below the floor, or a tail written under a
   term the leader did not lead) takes a snapshot of every live
   snapshot key and metadata key, then the log above the floor; a
   snapshot is marked in metadata until complete and an incomplete one
   opens as empty. No reply to a subscriber, a UP or a server waits
   for the follower; a follower too far behind is dropped and returns
   for the log or a snapshot.
4. **The term** (CPT-10). A `term` metadata (the Lease's
   `leaseTransitions`) with the generation it began at is written at
   every acquisition and every shipped record carries its term; a
   deposed leader's window writes are the only divergence and a
   snapshot is their only repair, since a follower's own compaction
   makes truncation impossible.
5. **The takeover** (CPT-5, CPT-12 to CPT-18). On acquisition the
   replica closes the shipping client, writes the term, loads the
   running configuration from the store, and continues exactly as a
   starting CP does (replay apply, ipam and pipeline restore, the
   components, then the listeners). The state epoch is the shipped
   one, so Welcome carries what the UPs hold; `accounting_on_acked`
   shipped, so no Accounting-On; a Start or Stop pending resumes as
   ADR 0033 point 5 says. The association epoch for a UP is the
   greater of the shipped metadata and the Hello's `association_epoch`,
   plus one. A CP started with a Lease and the file config store is
   refused: the generations must be where every replica reads them
   (ADR 0019, ADR 0050).
6. **A deposed leader exits** (CPT-4, CPT-6). A leader that cannot
   renew within RenewDeadline ends every association and CPRi stream,
   stops its listeners and exits; the kubelet restarts it as a
   follower. A graceful stop ends the associations, releases the Lease
   and exits, so the follower acquires at its next retry. There is no
   in-process demotion.
7. **The UP's addresses** (CPT-17). `-cp` and `-cp-cpri` take a list;
   the agent dials in order and a refused connection is the next
   address at once. The chart keeps the one Service name.
8. **Observable** (CPT-21). `/system/state/replica` (role, name,
   holder, term, acquired-at) and `followers` (name, acknowledged
   generation, lag, last-ack-at) in osvbng-system, `show replica` on the
   CLI, metrics `osvbng_cp_leader`, `osvbng_cp_lease_transitions_total`
   and `osvbng_cp_ship_lag_generations`; a takeover and a loss logged
   with the reason.
9. **The proof** (CPT-26). tests/29-cp-takeover: tests/20's topology
   and assertions plus cp2 and the k3s node of tests/21 as the API,
   the CPs outside it on a bind-mounted service account; the leader
   killed, cut from the API, and stopped gracefully; no flap, no
   second Start, no Accounting-On, monotonic interims; the renewal
   during the takeover; the old leader back by snapshot; a switchover
   under the new leader. The restore time at the storm counts is
   recorded (CPT-25; hot standby waits for that number).

## Consequences

- The entry deployment is unchanged: one replica, `-lease none` in
  the rig and the lab, the chart's Lease on; a second replica is
  `replicas: 2` and a second volume claim.
- The CP gains internal/cp/replica, a gate in main, the kube package
  shared with the config store, the Ship service and two journal entry
  points (write at generation, the snapshot reader). The agent gains
  the address list. The chart gains the headless Service, the Role's
  verbs and the value.
- The window's loss at takeover is the fsync window's loss plus
  shipping latency: a session admitted in the last milliseconds is
  swept from the UP by the full sync and re-establishes; a Start
  acknowledged but not shipped is sent again (harmless); a lease ACKed
  but not shipped costs that one client a re-discovery.
- What a restart loses, a takeover loses: the mi candidates, the DAS
  duplicate cache, the AC-Cookie key, the idle watermark (ADR 0046
  point 7).
- Known costs, recorded: a leader that reaches the API but no UP keeps
  the Lease (the UPs hold course; an operator deletes the pod); the
  returning old leader pays one snapshot per takeover; the shipping
  stream is plaintext until the SCi's TLS item, which now covers it.
- ADR 0031 point 3's "lookup indexes a follower keeps warm" in Redis
  is withdrawn: the follower reads nothing from Redis and the lock is
  the only shared live state.
- RS-4 and RSV-8 close with the third implementation issue.

## Alternatives considered

- **client-go for the Lease:** forty modules for one object; rejected
  as ADR 0050 did for Secrets.
- **Hot standby (records applied into memory as they arrive):** a
  second restore path, v0's D12 and D13; rejected until the measured
  restore time says otherwise.
- **Synchronous shipping:** a round trip per setup and a stance for a
  follower that is down; rejected.
- **Ship Pebble batches:** no catch-up point once committed, a ring
  backlog like v0's; rejected.
- **Truncate a diverged follower:** impossible after its own fold;
  rejected for the snapshot.
- **Demote in process:** every component gains a stop-and-rejoin
  nothing else needs; rejected.
- **A lab-only lease implementation:** a second code path never
  shipped; rejected for the k3s node as the lab's API.
- **The leader pushes to a peer list:** a list to keep in step with
  the StatefulSet; rejected.
- **A VIP for the lab's UPs:** machinery a remote UP cannot use;
  rejected for the address list.
- **A follower that serves gNMI reads:** its view is the journal, not
  the live state; rejected.
- **A UP-reachability criterion for leadership:** a second signal that
  flaps on a quiet site; rejected, recorded as a cost.
- **Refuse to lead without a completed catch-up:** deadlocks the first
  install; rejected.
