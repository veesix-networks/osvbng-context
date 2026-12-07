# VPP dataplane performance: the review bar for every plugin

Research distilled 2026-08-08 from Denys Haryachyy's line-rate VPP series
(haryachyy.wordpress.com: "Writing a line-rate VPP plugin" 2026-07-28,
"Inside TupleMerge" 2026-07-13, "Tuning a VPP data plane to 100GbE"
2026-06-23, "VPP packet filtering 100GbE line rate" 2026-06-17), read
against what we know about the v0 plugins. Context: Brandon's concern
that the v0 plugin implementations are poorly written; this doc is the
objective bar the ADR 0005 import reviews against, and extends the
porting-discipline checklist.

## The budget (memorize these numbers)

- 100GbE, 64-byte packets: one packet every ~6.7 ns, ~20 cycles at
  3 GHz. A frame is up to 256 packets (~1.7 us per frame).
- Memory hierarchy vs that budget: L1 hit 2 ns, L2 4.5 ns, L3 13 ns
  (~2x budget), DRAM miss 190 ns (~28x budget). One DRAM miss per
  packet is game over; every hot lookup structure must be
  cache-conscious.
- Measured graph reality at line rate (EPYC 7742, ConnectX-5, 26
  workers): 346 cyc/pkt consumed, and ~74 percent of it is
  dpdk-input/ethernet-input/ip4-input node-graph overhead, NOT the
  feature. A lean feature node costs ~74 cyc. Our per-plugin budget
  thinking starts from "the graph already spent most of it".

## The two techniques that actually move throughput

1. **Never share a writable cache line between workers.** Measured
   57x throughput difference. A counter on its own line: 0.34 ns;
   same counter ping-ponged by 8 cores: ~20 ns, 3x the whole packet
   budget. Pattern: per-worker arrays indexed by vm->thread_index,
   vec_validate_aligned(..., CLIB_CACHE_LINE_BYTES), aggregation off
   the data path. **This is the exact class of the v0 cgnat bug**
   (main-thread reap racing worker session-create on shared pools;
   memory: tier-2 fix wanted per-worker pools + handoff before
   multi-queue RSS). The cgnat import is a rewrite to per-worker
   pools with handoff, not a port.
2. **Annotate hot branches.** ~25 cycles per mispredict (~7.6 ns,
   more than the packet budget); one mispredicting branch measured an
   8x slowdown (3.0 to 0.38 IPC). PREDICT_TRUE on the dominant path,
   PREDICT_FALSE guarding trace/rare/error paths, rare code peeled
   into separate functions. Only annotate branches whose bias is
   actually known.

## Zero-cost defaults: lean on VPP, do not fight it

These measured ~0-2 cycles because upstream nodes already do the work:

- Dual/quad loop batching with remainder: the standard shape; its
  value is giving prefetch known future work.
- Prefetch YOUR lookup data (hash buckets, session entries), not
  packet headers: dpdk-input already prefetches buffers 8 ahead.
  Measured: cold-data prefetch 13.5 to 8.7 ns; packet prefetch ~0
  (duplicate work).
- static_always_inline hot helpers; verify with nm --defined-only on
  the .so (an emitted symbol = not inlined). Real cost of a call is
  spilled live state, ~2 cyc/pkt.
- Keep the hot loop small: L1i is 32 KB (~8k instructions); rare code
  behind PREDICT_FALSE or out-of-line keeps miss rate ~0.02 percent.
- Parse once: extract L3/L4 fields into one compact struct (hot fields
  first) and reuse across classify/match/apply; re-parsing costs ~5
  cycles per stage.
- Counters accumulate in locals, flush once per frame; tracing behind
  PREDICT_FALSE(IS_TRACED) with the fill in a separate function.
  Observability never rides the hot path.

## Classification: TSS vs TupleMerge (matters for ACL chains and SDF)

- Plain tuple-space search: one bihash per distinct mask shape; cost
  is O(distinct shapes), rule count nearly free (1M rules: line rate
  through ~8 shapes, 77 cyc/pkt at 1 shape; linear decay to 56.8 Mpps
  at 64 shapes).
- TupleMerge (upstream acl-plugin): merges shapes into bounded
  partitions with re-verification; wins at tens-to-hundreds of
  diverse shapes, but measured 29x WORSE than plain TSS on a small
  uniform ruleset (2352 vs 82 cyc/pkt) because the relax heuristic
  collapses uniform rules into colliding buckets.
- osvbng guidance: subscriber ACL chains (R-116) and SDF filters are
  operator-authored and shape-uniform in practice: per-shape TSS is
  the default design for bng_ classification; TupleMerge only if a
  real deployment shows shape explosion. Never assume the upstream
  acl-plugin is the fast path.

## System layer (feeds node sizing + lifecycle docs)

- The NIC RX ring sets the ceiling: workers help only by adding RSS
  queues until per-queue load < drain rate (measured: 8 workers 34
  Mpps from RETA imbalance; 26 workers 142 Mpps line rate; 8192-entry
  rings). RSS/RETA balance is a first-class deployment concern for
  the UP chart and the multi-queue cgnat plan.
- **Release-vs-debug is a 60x cliff** (0.56 vs 35+ Mpps on identical
  code). Formalizes v0's hard-won rule (wipe-release/build-release):
  performance claims exist ONLY from release builds; any perf number
  without the build type stated is invalid.

## Concurrency doctrine: ownership before cleverness

Locks vs lockless is the wrong first question; the first question is
"who OWNS this state". Fixed with Brandon 2026-08-08:

1. **Every piece of dataplane state has exactly one writer**: either
   one worker (reached via RSS affinity or explicit handoff) or the
   main thread under the VPP worker barrier. Multi-writer shared
   state is prohibited outright, not mitigated with locks.
2. **The per-packet path takes no locks, ever.** Spinlocks are
   slow-path only (config application, pool growth), never held
   across node dispatch, always with a single documented ordering.
3. **Reading foreign state is allowed only through structures that
   are safe for lock-free readers** (bihash) or stable snapshots
   swapped atomically. Never iterate another worker's pool.
4. **Flow-to-worker affinity is a design input, not luck.** The BNG
   trap: upstream lands on worker A (RSS on access-side headers),
   downstream for the same subscriber lands on worker B (RSS on
   core-side headers), and suddenly session state has two writers.
   Resolutions, in order of preference: symmetric/deliberate RSS so
   both directions hash to the same worker; VPP handoff nodes that
   queue the frame to the owning worker (bounded, measurable cost,
   preserves single-writer); worker-sharded state with per-direction
   sub-state that never crosses. Chosen per plugin and DOCUMENTED in
   the plugin's header comment.
5. **Barrier rules: the main thread may barrier-sync workers; a
   worker never waits on the barrier or on another worker.** The v0
   cgnat wedge was exactly this class (main-thread reap racing
   worker session-create on shared pools; tier-1 barrier band-aid
   applied, tier-2 per-worker pools + handoff never finished). Any
   wait-for-each-other shape between workers is a deadlock waiting
   for a storm.
6. Main-thread barrier mutation is fine for config-rate changes and
   dies at session-storm rates; per-session state that churns fast
   belongs worker-owned with handoff, which is exactly the cgnat
   tier-2 design and the multi-queue RSS precondition.

## Deployment documentation and hardware qualification

The concurrency model only holds if the deployment steers flows the
way the plugins assume, which makes RSS behavior a QUALIFICATION
matter, not a tuning detail:

- Per-NIC capability matrix to build and maintain: RSS hash fields
  available on QinQ/tagged traffic (many NICs cannot hash inner
  headers under double tags, degrading distribution to
  per-port/per-VLAN), symmetric hashing support, RETA size, max
  queues, ring sizes. This becomes the "qualified
  hardware" list for the M2 install experience; unqualified NICs run
  in documented degraded modes (fewer effective queues, uneven
  worker load).
- Worker/queue layout per node profile (cores, isolated set, queue
  counts, ring sizes) is generated configuration (chart/bootstrap
  per up-node-lifecycle), never hand-tuned per site; the sizing
  guidance in the plan documents Mpps-per-worker expectations from
  measured Clocks/Packet.
- Every plugin documents its affinity assumption (RSS-pinned vs
  handoff vs main-thread) in one standard header block; the qualified
  -hardware doc cross-references which assumptions each NIC can
  satisfy.

## Measurement discipline (adopt as standard)

- Per-technique cost: toggle it, read Clocks/Packet from vppctl show
  runtime under steady load.
- Mispredicts: perf stat, delta-cycles over delta-branch-misses.
- Inlining: nm on the .so; hot-path size: nm --print-size.
- Numbers get recorded in testing-strategy.md with the command that
  produced them (rig rule).

## Import review additions (extends the porting-discipline checklist)

Every bng_/cgnat/l2gw plugin import answers, in the PR:

1. Any writable cache line reachable by two workers? (grep for shared
   pools, global counters, main-thread walkers over worker state)
2. Hot branches annotated and biased correctly? Trace/error paths out
   of line?
3. Prefetch aimed at lookup data, not packets? Dual-loop shape used?
4. One parse pass? Hot struct layout deliberate (hot fields, first
   cache line)?
5. Counters per-worker with off-path aggregation? Trace behind
   PREDICT_FALSE?
6. Classification O(shapes) not O(rules)? Justify any TupleMerge use.
7. Clocks/Packet measured before and after import, release build,
   recorded in the PR.

Known v0 suspects going in: cgnat (shared pools: mandatory per-worker
rewrite, see project memory), the punt plugin's counters (verify
per-worker), and every plugin's trace paths (v0 grew them ad hoc).
