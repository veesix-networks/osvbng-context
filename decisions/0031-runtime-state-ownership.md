# ADR 0031 - Runtime state ownership: the journal is the one durable store, Redis the rebuildable live mirror, one writer per subscriber key

- Status: Accepted (2026-10-17, Brandon: "yes sounds good and real redis yes").
  Point 1 amended by ADR 0070: the l2tp component adds the
  `l2tp-tunnel` kind, and the session context an l2tp evidence arm.
- Date: 2026-10-17
- Deciders: Brandon

## Context

Step 3 writes the first leases, sessions and in-flight admissions.
Where they live decides how a CP restart, a second replica and a UP
switchover behave for every feature after. v0 had opdb (the
authoritative inventory), an in-memory cache with TTLs and the HA
session sync, three writers of overlapping truth, and its two
recorded open gaps (teardown not one primitive, HA restore a second
code path) came from the seams between them. ADR 0011 decided the
per-shard journal and ADR 0016 decided Redis for live shared state;
neither said which record goes where, who writes it, or what
replaces v0's single-writer rule. research/runtime-state.md read v0
and ours and ledgered RS-1 to RS-14.

## Decision

**The journal is the only durable store on a CP and holds typed
records: desired state with placement, leases, session context and
in-flight admissions. Redis holds what a second replica must see live
and nothing that cannot be rebuilt from the journal plus time. One
component owns each record kind. One writer per subscriber key at a
time across the shard. Restore reads the journal and nothing else.**

1. **Record kinds** (RS-1, RS-8), each a typed protobuf under a kind
   prefix with the generation it was written at, deletions
   included: `apply` (the reconcilers, through placement, ADR 0029),
   `lease` (the ipam component: address, client identity, circuit,
   absolute expiry, T1, T2, pool, offered or bound, owning session),
   `session-context` (the pipeline core: accounting session id and
   baselines, AAA attributes and the policy that produced them,
   timers), `admission` (the pipeline core: key, stage reached,
   started at). A new component adds a kind; the journal's replay is
   one switch.
2. **Durable before visible** (RS-2): the lease is written before the
   ACK, the session context before the Apply reaches a UP, the
   deletion before the accounting stop.
3. **Redis, narrowed** (RS-6): the per-key lock, the in-flight
   admission and the offer with its timeout, the lookup indexes a
   follower keeps warm, dampening counters. All rebuildable from the
   journal plus time; Redis loss costs re-establishment, never a
   wrong lease. Redis is real in every deployment from day one
   (Brandon, 2026-10-17: one code path everywhere): the chart runs
   one beside the CP, the compose rig and the lab topologies run a
   redis container, and there is no in-process implementation. The
   entry deployment is therefore one binary, its data directory and
   one Redis; the failure stance stays ADR 0016's (Redis down: no new
   admissions, existing sessions forward, the CP reconnects).
4. **Derived, never stored** (RS-7): indexes by MAC, address and
   circuit, the placed maps, timers. Rebuilt from records at start
   and maintained on every record.
5. **One writer per key** (RS-5): the per-key lock names the writer
   for an admission, renewal, termination or CoA; intent is the
   record; a burst collapses into the latest intent, v0's ADR 0013
   pattern for every subscriber key. The SCi epoch keeps a deposed
   CP harmless toward the UP; the lock keeps two live replicas
   harmless toward each other.
6. **Restore and failover** (RS-3, RS-4, RS-12): replay, rebuild,
   rearm timers from absolute expiries, finish any admission or
   teardown found mid-way, then associate; failover is the same
   from the shipped journal plus the lease and a higher epoch. A UP
   switchover reads nothing (RS-9). Restore emits restored-session
   events, never lifecycle events (RS-11).
7. **Teardown is one routine** (RS-12) with the same steps in every
   path, resumable after a crash.
8. **Compaction** (RS-13): a snapshot of live records as a new head
   plus the tail; leader-driven at a size threshold, shipped like a
   record.
9. **Out of the journal**: long-term accounting, metrics, show
   output, the config tree (its own generations, ADR 0019), the UP's
   observed state beyond the last status.
10. **A UP has one store, its mirror, and UPs share nothing** (rule
   5, ADR 0021, Brandon 2026-10-17). The mirror holds what the CP
   placed on that UP plus what the UP observed in its own dataplane:
   no lease, no timer, no AAA context, no accounting baseline. Two
   UPs in one site, members of one group, each hold their own mirror
   with every session projected to both (hot standby), so a
   switchover transfers nothing and no inter-UP cache or sync exists.
   What a UP derives locally (responder state, echo sequences,
   quota counters) is per UP and rebuilt from its entities. Redis is
   CP-side only; a UP never reads it, and a site with one CP runs
   one Redis beside that CP.

## Consequences

- No opdb and no second durable store; v0's restore-from-sync path
  does not exist here because the replica replays the same journal.
- The journal package grows from one record kind to a typed set with
  snapshots; the pipeline writes two records per establishment.
- Redis is a dependency of every deployment, so the recovery suite
  and the compose rig gain a redis container and the HA-pair code
  path is the only path there is; a Redis outage is a tested case
  of the recovery suite, not a different implementation.
- The static pool stops rebuilding leases from session entities: the
  lease is its own record, which is what lets a renewal after a CP
  restart be answered from the same record and what makes ADR 0026's
  session class deletion honest about leases.
- Every later feature (PPPoE, L2TP, CGNAT mappings, accounting) adds
  records to this shape or none; adding a store is an ADR.

## Alternatives considered

- **Carry v0's opdb and cache as they were:** proven in v0, but the
  seams between three stores are exactly what ADR 0003 recorded as
  open gaps; rejected.
- **Redis as the lease store, journal for Apply only:** ADR 0016's
  first reading; rejected because lease timers and accounting context
  must survive Redis loss (ADR 0011's reasoning), and a lease the
  journal does not hold cannot be replayed after a CP restart.
- **Leases in the UP** (the UP renews): rejected by TR-459 (R-64 to
  R-66, address management is the CP's) and by rule 5 (a lease is
  per subscriber, not per node).
- **One record per session holding everything:** simpler replay,
  rejected because the ipam, pipeline and aaa components would then
  share one write path, against ADR 0016's ownership rule and v0's
  lesson from its acct_sessions namespace.
