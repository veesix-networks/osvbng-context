# CP performance and logging standard

Living doc. Fixed with Brandon 2026-08-08 after v0's CP repeatedly lost
throughput to mutex contention and logging on hot paths. The dataplane
has its review bar (vpp-dataplane-performance.md); this is the Go
control plane's equivalent. The one-line rule: **the CP never blocks a
hot path on observability or on a lock held across I/O.**

CP hot paths, concretely: per-frame CPRi handling, per-session
admission stages, per-entity apply/status processing, journal appends,
stats report ingestion. Anything that runs per subscriber event during
a storm.

## Logging standard (implemented in internal/logging)

1. **One logger: slog with the JSON handler from
   `internal/logging.New`.** No fmt.Print*, no log.Printf, no
   third-party loggers, no bare slog.Default() in shipped binaries.
2. **The sink never blocks.** internal/logging wraps the writer in a
   bounded async ring: a stalled stderr/journald/file NEVER stalls a
   goroutine. Overflow drops whole log lines and counts them
   (Drops(), surfaced in metrics); dropping logs is always preferable
   to dropping subscribers.
3. **Hot paths log nothing per-event at info level.** Per-event
   detail is debug, and callers MUST gate attr construction:
   `if log.Enabled(ctx, slog.LevelDebug)` before building attributes,
   so disabled debug costs ~nothing (no allocation, no boxing).
4. **Storm-shaped errors are sampled, never per-event.** A RADIUS
   timeout during a storm is one line per key per interval plus a
   suppressed count, not ten thousand identical lines that melt the
   sink and hide the signal. v0's log-every-timeout pattern is a
   do-not-port. `logging.Sampler` (vbng #279): one per component
   instance, keyed by the message (a constant at every call site, so
   the key space is the code's size, never a subscriber's), the first
   of a message per 10 s at its level with `suppressed` carrying the
   count held back, the rest at debug behind the Enabled check.
5. **Child loggers are precomputed.** log.With("shard", ..) at
   construction (per shard, per logical UP, per frontend), primitives
   as attrs, never fmt.Sprintf into a message.
6. **The level is a flag.** `-log-level` on both binaries
   (`OSVBNG_LOG_LEVEL` in the UP entrypoint), info by default. Every lab
   topology runs debug, because the suites read per-event lines (a
   reply's type, a relay's giaddr) that have no counter; a sampled
   warning's repeats are debug, so a lab count sees each one. The
   storm rig runs info, the production level.

## Concurrency standard (the dataplane doctrine, translated to Go)

1. **Prefer ownership to locking.** One goroutine owns a piece of
   state; others talk to it via bounded channels. The admission
   pipeline's per-subscriber-key serialization and the association
   stream loops are this pattern; extend it, do not sprinkle mutexes.
2. **Mutexes are for short critical sections only**: never held
   across I/O, RPC, journal writes, or channel sends. If a lock wraps
   a function call you cannot bound, redesign.
3. **Read-mostly state is an immutable snapshot behind
   atomic.Pointer, swapped on write**, not a sync.RWMutex (RWMutex
   degrades badly under reader contention). Config views, capability
   sets and resolved policy read this way.
4. **Every channel on a hot path is bounded and its full-behavior is
   chosen** (drop-and-count like CPRi, or backpressure with a stated
   budget like SCi applies). Unbounded queues and blocking sends into
   unowned channels are how storms deadlock CPs.
5. **No global singletons on hot paths.** Scope state to shard, then
   key. A package-level mutex is a red flag in review.

## Measurement (how we keep it true)

- pprof always on the management endpoint of both binaries;
  MutexProfileFraction and block profiling enabled at low rate in
  production builds, because contention you cannot see in prod is
  contention you ship. Built (vbng #279) as `-profile-listen` on both
  binaries (`OSVBNG_PROFILE_LISTEN` in the UP entrypoint), empty by
  default: net/http/pprof under /debug/pprof/ with the block rate at
  1000 and the mutex fraction at 10, v0's measured-free rates
  (internal/profiling). Plain HTTP, so loopback or a management
  address only.
- The storm rig is tests/19-reconnect-storm: one UP, a dual-stack
  IPoE wave from bngblaster at its start rate on an untagged N:1
  circuit, released and brought up again with both binaries' block,
  mutex and CPU profiles captured over the reconnect wave
  (tests/lib/fetch-profiles.sh, `?seconds=` deltas). Every session
  must establish in both waves; the setup rates and the profiles' top
  tables are in the suite's output.
- Hot functions get benchmarks with allocs/op tracked; a hot-path
  change that adds allocations justifies them in the PR.
- Storm rigs (bngblaster reconnect waves, M2 soak) are the acceptance
  test: CP latency percentiles must hold while logging is enabled at
  info, which is only true if rules 2-4 hold.

## Audit of 2026-10-27 (vbng #279)

The CP (pipeline, ipam, aaa, ipoe, pppoe, the SCi server, bus,
access), cpri, the agent and the VPP driver, read for a lock held
across journal or disk I/O, an RPC, a blocking send or a callback
that does any of those. What was found and what became of it:

- **Pipeline `mu`** (every frame takes it) was held across journal
  appends in the accounting paths (the first stats report of every
  session, every Start and interim acknowledgement, folds, resets),
  across the Accounting-On metadata write (synced), the CoA rewrite
  and the operator's accounting clear. Fixed: `jmu` orders the
  pipeline's journal writers, a section under `mu` queues cloned
  records (`journalWrites`) and they are written under `jmu` alone,
  the SCi server's applyMu pattern from #272. jmu is also what keeps
  a session's withdrawal after its last rewrite, so the renewal and
  narrow paths, which marshalled the live record outside any lock (a
  data race with the accounting tick), now snapshot under `mu` too.
- **RADIUS provider `mu`** was held while the core was told of an
  acknowledgement (the journal write above, and the pipeline's lock).
  Fixed: the core is told outside it; the record stays in flight
  meanwhile, so a replacement merges into it and cannot overtake.
- **pppoe `clmu`** (the closing set) was held across every goodbye
  inject and across the delivery render. Fixed: packets are decided
  under it and injected after; the timers are read before it.
- **pppoe session `mu`** is held by the frame path across the
  session's RADIUS exchange and its commit. Recorded with its bound:
  the frame path is already serialized per key, so the only other
  taker is the timer, which now skips a busy session (TryLock) and
  takes it a second later; the injects under it are a non-blocking
  queue push (cpri dropQueue).
- **ipam allocator `mu`** is held across its NoSync journal append.
  Recorded with its bound: the allocator's contract is the record
  before the memory (a refused write leaves the address free), so
  the append is the reservation; it is a WAL buffer write and a
  memtable insert (microseconds), no fsync. Pebble can stall it only
  when memtable flushes fall behind the disk. Revisit if a storm's
  mutex profile shows it. It did once punts ran on 32 workers (10.2 s
  of wait in a 30 s profile); fixed in vbng #286: the view is an
  atomic snapshot, leases live in key shards whose locks cover a map
  access, each pool's address space has its own lock, and a writer
  claims its address there before the append and drops the claim if
  the record is refused. Only the key's own writers wait across the
  append (its owner lock, writer-only like applyMu); Lookup waits on
  no writer.
- **Agent `mu`** was held across the full mirror scan of a sync's
  sweep. Fixed: the scan runs before the lock.
- **VPP driver `groupMu`** was held across the group callback to the
  agent, which commits FRR (seconds) and reads the driver back, so a
  link event's local switchover queued behind another writer's
  commit. Fixed: `afterGroups` releases it, then calls back (the
  handoff gotcha of #281 in code).
- **VPP driver `mu`** (every inject takes it) was held across the
  netlink namespace open. Fixed: `kernelMu` guards the handle.
- Clean or accepted: the SCi server's `s.mu` sections (#272), its
  `metaMu` and `applyMu` writer-only ordering locks, the bus, cpri,
  the ipoe frontend, access, the agent's other sections, the driver's
  `srgMu`, `linkMu`, circuit registry and `statsMu` (single-flight,
  one caller).

The storm found the bigger fault, which is not a lock: the SCi apply
path drops when the agent falls behind, and the agent cannot keep
up. At 4000 dual-stack sessions at 1000/s the agent applied about 135
entities/s (one VPP call and two synced mirror writes each), the
server's 64-deep apply channel dropped 5577 batches, the audit found
the missing sessions and resynced the association, and punts were
refused for each 16 s full sync, in a loop: 2587 of 4000 sessions in
five minutes. ADR 0010's flow control (at most 4 unacked batches of
up to 1000 entities, SyncAck as the ack) was never built; the
follow-up PR of the same session builds it (Brandon, 2026-10-27).

## Storm record (tests/19-reconnect-storm)

4000 dual-stack IPoE subscribers on one UP, untagged N:1, bngblaster
at a start rate of 1000 a second, on this lab box (24 cores shared
with other work). Wave 1 is cold; the reconnect wave follows its
release.

| Build | Wave 1 | Reconnect wave |
| - | - | - |
| main before #279 | 2587 of 4000 in 300 s | 55 of 4000 |
| #279 (logs, locks) | 3349 of 4000 in 300 s | 100 of 4000 |
| the follow-up, on defaults | 4000 in 5.0 s, 731 a second average, 856 peak | 4000 in 8.6 s |

With the UP's punt policers raised out of the way, 8000 at 3000 a
second came up in 9.4 s, 1259 a second average and 1605 peak, with
nothing dropped: the CP carries over a thousand setups a second here.
CP and agent stayed under a fifth of a core each.

What the follow-up fixed, each found by the storm in turn (vbng #279's
follow-up PR; ADR 0010 amendment points 1 to 7):

- ADR 0010's Apply window, and one mirror fsync per batch on the
  agent.
- The digest audit judged while batches were in the window: a resync
  per audit in a wave. It now waits for the window to drain.
- The agent's StatusReport after every batch decoded the whole mirror
  for its highest generation: two fifths of the agent's CPU at 4000
  sessions, quadratic in a wave. The generation is kept as written.
- Every per-frame view copied the whole running configuration tree to
  compare a generation: a fifth of the CP's CPU and most of its
  garbage. `Datastore.RunningGeneration` is checked first.
- Punts ran one at a time per UP on the CPRi receive goroutine, so
  setup was capped at the inverse of one exchange's latency (Redis,
  journal, SCi). `pipeline.PuntWorkers` runs them on 32 workers by
  client MAC.
- The bus dropped stats reports at its 256 default; the stats topic
  queues 16384 (`bus.QueueFor`), so a release wave's final reports
  reach accounting.
- bng_punt's DHCP policers allowed 1000 packets a second, 500 setups
  (vbng-vpp #21 raised them to 5000 with a burst of 1000, Brandon
  2026-10-28), and the ipoe profile's offer-timeout of 10 s NAKed a
  client whose first REQUEST was policed (now 60 s, DH4-3).

The ipam allocator's one mutex (vbng #286) was the next lock the
storm showed: with punts on 32 workers, 10.2 s of mutex wait in a
30 s profile of the reconnect wave, all under `Allocator`, because
each writer held it across its journal append and Lookup waited
behind every one. v0's prefix allocator was the same finding (its 40
percent dual-stack gap). Per-key and per-pool ownership replaced it
(the audit entry above). On the same box, the same day, before and
after (the reconnect wave in both is bound by the agent, below):

| Run | Before #286 | After #286 |
| - | - | - |
| 4000 at 1000 a second, wave 1 | 4000 in 5.0 s, 827 average | 4000 in 5.1 s, 656 average, 873 peak |
| 4000 at 1000 a second, reconnect | 4000 in 23.3 s, 82 average | 4000 in 13.8 s, 151 average |
| 8000 at 3000 a second, policers raised, wave 1 | 8000 in 15.2 s, 511 average, 750 peak | 8000 in 8.6 s, 1643 average, 2031 peak |
| 8000 at 3000 a second, policers raised, reconnect | 8000 in 108 s, 41 average | 8000 in 38.5 s, 149 average |
| Allocator in the CP mutex profile, 1000 a second reconnect | 7.9 s of 12.8 s on its own lock | none on its own lock; 1.0 s in its journal appends |

The 1000 a second cold wave sits at the blaster's start rate either
way; its average moves with the box. The allocator's benchmarks
(internal/cp/ipam, BenchmarkLookupDuringAppends) show the read path:
a Lookup while eight writers append through a 5 us journal went from
8.7 us to 93 ns at 8 cores.

The release drain's window (vbng #304). With every RELEASE reaching
the CP, tests/19's bound still failed about one run in three on a
loaded box. A trace of the agent over the 3000 a second release found
873 mirror flushes at 7.8 ms each, each covering the whole window of 4
batches (about 18 entities), and the loop idle 3 s waiting for the
window to refill: about 1000 sessions a second, the rate bngblaster
released at. The window is now 32 batches and the agent reads 64
ahead (ADR 0010 point 13). The faster drain then lost one RELEASE in
3 of 40 waves: the IPv6 release's narrow was a delete and an add in
the driver, and the client's DHCPv4 RELEASE arriving between them was
dropped by bng_ipoe's filter as from no session. bng_ipoe 1.3's add is
an upsert and the narrow is that one call (ADR 0047, vbng-vpp #24).
Alternating runs on the same box, quiet (load 2 to 4):

| Run | main | #304 |
| - | - | - |
| 8000 at 3000 a second, policers raised, ten runs each | 10 of 10 passed; up to 2119 programmed at the stop, gone in 1 to 3 s | 10 of 10 passed; 0 programmed at the stop in all 20 waves |
| 4000 at 1000 a second on defaults, ten runs each | 9 of 10 passed; up to 3120 at the stop, 700 left at 5 s in the failure | 10 of 10 passed; at most 99 at the stop, 0 at 5 s |
| RELEASEs counted, "no session" drops | every one, none | every one, none |
| The window alone, without the upsert, 40 waves | - | 3 waves lost one RELEASE each, dropped as from no session |

On a loaded box (load 20 to 55, other sessions' builds) both builds
failed the bound at 1000 a second; the drain is then bound by the
box, not the window.

The lost RELEASEs (vbng #301). The UP's two punt queues in series (the
driver's channel, 256 frames, shedding the newest; the CPRi client's
drop-oldest queue, 256) shed RELEASEs at 3000 a second, and neither
counter was read anywhere. The first storm with them logged named both:
the client queue shed 374 to 1150 frames a run, the driver 15 to 52,
while the UP sat at a tenth of a core waiting on the stream. Now one
drop-oldest queue in the driver, 4096 frames, counted on the `punt`
show (ADR 0010 amendment points 10 to 12). That left 0 to 10 RELEASEs
a wave dying before VPP's session node, at 1000 a second too: a VPP
debug build under the storm aborted on "freeing known-free buffer" in
bng_srg's ND node, which freed an RS a second time when its handoff
queue was full (vlib's single-thread enqueue frees what it cannot
take). The double-owned buffer corrupted received frames (`ip4 length
> l2 length`, `llc-input: unknown llc ssap/dsap`), RELEASEs among them
(vbng-vpp #23). On the same box, alternating runs, RELEASEs the CP
counted against the wave:

| Run | main | #301 with vbng-vpp #23 |
| - | - | - |
| 8000 at 3000 a second, policers raised, ten waves on main and six on #301 | 7839 to 8000, 0 to 161 lost a wave | 8000 every wave |
| UP queue shed, high-water mark | not counted | 0, high water 327 to 463 of 4096 |
| `ip4 length > l2 length` over a run | 4 to 35 | 0, the handoff queue congesting 1 to 3 times a wave |
| 4000 at 1000 a second on defaults | 3960 and 3970 in two waves, the rest 4000 | 4000 every wave |

Wave rates and the drain curves moved with the box, not the change.

The agent's release drain (vbng #287). The issue blamed one VPP round
trip per entity; an execution trace of the agent (`go tool trace
-pprof=sync`, focused on `Agent.serve`) over the release found its
loop 7.0 of 8 seconds in Pebble fsyncs and 0.6 in VPP calls. Each live
batch paid a flush and then a synced write of the applied generation,
and the batches held about two entities: a dual-stack release is a
narrow upsert then a deletion, and the CP's window never merges an
upsert behind a deletion. The agent now answers the live batches
already waiting with one flush (ADR 0010 amendment point 8). On the
same box, the same day, before and after:

| Run | Before #287 | After #287 |
| - | - | - |
| 4000 at 1000 a second, left 1 s after the stop | 2622, the last gone after 9 s | 552, none after 2 s |
| 4000 at 1000 a second, reconnect | 1028 average | 1077 average |
| 8000 at 3000 a second, policers raised, left after the stop | 1987 after 20 s, still draining | none after 2 s, beyond lost RELEASEs |
| 8000 at 3000 a second, policers raised, wave 1 and reconnect | 1601 and 358 average | 1348 to 1806 and 1546 to 1853 average, two runs |
| Agent loop over the 3000 a second release | 7.2 of 7.7 s in fsync | 6.5 of 7.5 s in fsync, 1.1 s in VPP |

At 3000 a second the agent is still bound by the flush: the window of
4 batches of two entities caps a group at eight. It keeps up with the
wave, so neither the window nor pipelined VPP calls is worth its
machinery yet (ADR 0010 point 9); a wider window is the next lever if
a bigger wave needs it.

The journal's append lock (vbng #298). With the allocator out of the
way the CP's top mutex wait was `journal.Append`: `j.mu` ordered the
generations and was held across Pebble's NoSync Set, so the punt
workers queued behind each other's marshal and memtable insert, and
behind any commit Pebble stalled. An execution trace of the wave
showed the holder mostly on CPU, and one stall the issue named: a
compaction's batch, over Pebble's large-batch threshold, rotated the
WAL inside its commit and fsynced the old one for 143 to 233 ms
under Pebble's commit mutex, an Append behind it holding `j.mu` for
86 ms. Three designs were measured. A writer goroutine that appenders
wait on, and a leader-follower group commit, both took the lock away
and lost the A/B: a parked appender's wake made the median append
131 us against the lock's 2.2 us (a 32-worker test on tmpfs). What
shipped never waits on a commit: an append validates and marshals on
its caller, takes its generation and its place in a bounded queue
under a lock of two lines, and returns; one writer commits the queue
in order, a group per Pebble batch (ADR 0011 amendment). Median
0.88 us on the same test, 144000 appends a second against 129000.
On the same box, the same day, alternating runs, the CP mutex
profile over the reconnect wave:

| Run | main | #298 |
| - | - | - |
| 1000 a second, total mutex wait in 30 s | 10.7 s and 10.8 s | 8.0 s and 8.2 s |
| 1000 a second, `journal.Append` | 2.7 s and 2.5 s, the top | none |
| 1000 a second, `Server.ApplyTo` (applyMu across the append) | 2.4 s and 2.3 s | 0.05 s and 0.06 s |
| 3000 a second, policers raised, total | 22.5 s and 34.2 s | 19.5 s and 18.7 s |
| 3000 a second, `journal.Append` and `Server.ApplyTo` | 3.1 to 3.5 s and 5.1 to 5.6 s | none and 0.26 s |
| 1000 a second, wave 1 and reconnect CPS, three runs | 826 to 1060, 835 to 1076 | 897 to 983, 730 to 1039 |
| 3000 a second, wave 1 and reconnect CPS, two runs | 1835 and 1954, 1263 and 2027 | 1927 and 1960, 1892 and 2032 |

The 1000 a second waves sit at the blaster's start rate either way;
the release bound failed once on each side at each rate (#304).

## Takeover record (tests/29-cp-takeover)

The CP takeover (ADR 0055, CPT-25): two replicas on the two-UP group
of tests/20, the leader killed where it stands with the reference
Lease timings (15 s, 10 s, 2 s), on this lab box, 2026-11-13 (osvbng
#394). The restore is `sessions restored` against `lease acquired`
on the new leader: the running generation loaded from the store, the
journal's replay apply, the allocator's and the pipeline's restore.

| Sessions on the group | Lease moved after the kill | Restore after the acquisition | Both UPs re-associated after the kill |
| - | - | - | - |
| 3 (an IPoE and a PPPoE dual stack, one ungrouped) | 14.0 s | 0.07 s | 18.4 s |
| 4001 (the storm's 4000 dual-stack IPoE plus the ungrouped) | 14.8 s | 0.09 s | 20.2 s |

The takeover's cost is the Lease's duration, not the restore: the
restore of 4001 sessions is under a tenth of a second against the
15 s a follower must wait without an observed renewal (CPT-3), and
the UPs are back under the new leader four to five seconds after
that through their own retry. Hot standby (R-127 MAY) buys nothing at
these counts; the number to move is the Lease duration, which is an
operator's flag. The other timings of the suite: a leader cut from
the API gives the Lease up 10.8 s after the cut (the renew deadline),
a graceful stop's release is taken by the follower 2.2 s later (the
retry period), and the IPoE subscriber's renewal is answered 2.6 s
after the restore. A second run of the same build read 16.2 s, 0.17 s
and 18.9 s on the first row: the spread is the Lease's retry period
and the box's load.

## v0 evidence (from osvbng-context qa/session-setup-profiling)

v0's own profiling work proves every rule above with measurements:

- **The headline symptom:** dual-stack 82 avg CPS (target 500), Go at
  5.1 percent CPU during burst: goroutines spent ~95 percent of their
  time BLOCKED. Latency-bound, not compute-bound; a CPU profile misses
  the real bottleneck entirely. This is why block/mutex profiling
  comes before histograms.
- **One global `sessionMu` RWMutex** across all session state, hit by
  four goroutine families (DHCPv4 workers, DHCPv6 workers, AAA
  handlers, VPP async callbacks): convoy effects where one writer
  blocks every reader. osvbng's per-subscriber-key ownership in the
  admission pipeline exists to make this impossible; rules 1/3/5.
- **Synchronous json.Marshal + SQLite write (checkpointSession) from
  VPP async callbacks**: allocation plus disk I/O inside an event
  handler. Rule 2 in code form. osvbng: the journal group-commits its
  appends (NoSync plus one WAL fsync per interval, internal/journal
  syncLoop), and since vbng #298 an append only queues, one writer
  committing the queue in order; the synced metadata writes stay one
  fsync each. osvbng met
  the disease itself on 2026-10-27 (vbng #272): the SCi server held
  its one lock, which every punt and every SCi receive loop takes,
  across those synced writes, and a 10 s fsync on a loaded box
  stalled them all until the new heartbeat dropped both UPs. The
  server now snapshots under the lock and writes outside it
  (persistMeta), and orders journal appends under a writer-only lock.
- **IA_PD allocator with its own mutex**: dual-stack doubles
  allocations, doubling contention, explaining the 40 percent
  dual-stack gap. Allocators shard or go per-key like everything else.
- **Event bus: single publishLoop plus `go h(event)` per event**:
  goroutine-per-packet spawning at storm rates is scheduler overhead
  and unbounded concurrency. osvbng uses owned worker loops over bounded
  channels, never per-event goroutine spawns on hot paths.
- **What was NOT the bottleneck:** GoVPP async stream measured 245K
  rr/sec capacity, used at 0.16 percent. Do not optimize the transport
  before profiling the blocking.
- Profiling rates that worked without degrading CPS:
  SetBlockProfileRate(1000), SetMutexProfileFraction(10). Adopt as the
  production defaults from the Measurement section.

## Review shorthand

Red flags that block a CP PR: logging in a per-event loop without an
Enabled gate; any lock held across await/IO; RWMutex on read-mostly
state; unbounded channel; fmt.Sprintf in a log call; a new logger that
is not internal/logging.
