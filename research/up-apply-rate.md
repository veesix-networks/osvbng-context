# Research note: the user plane's apply rate (the agent, the driver and VPP's API)

Written before implementation, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08), its third item
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: 0101

## Question

How fast does a user plane take session state from the control plane,
what bounds it, and what does an operator see when it is too slow. The
handover before this one said "the next limit is the UP's apply rate,
about 1,000 sessions a second into VPP where the CP does 2,267, and in
a stop of 50,000 the CP's apply queue passes its bound and resyncs the
UP". Two things are blocked by a slow apply: a subscriber is answered
by the CP before its session forwards (ADR 0033 point 4), so a UP that
lags leaves established subscribers without forwarding for as long as
the lag; and after a dataplane restart the agent programs every
session again from its mirror, so the apply rate is the length of the
outage.

## Sources read

- VPP 26.06 at source, from the build volume: `src/vlib/file.c`
  (`vlib_file_poll`: when the main thread polls its files and when it
  skips 1,024 loops), `src/vlib/threads.c`
  (`vlib_worker_thread_barrier_sync_int` and `_release`: the
  hold-down, `BARRIER_MINIMUM_OPEN_FACTOR` 3 and
  `BARRIER_MINIMUM_OPEN_LIMIT` 1 ms), `src/vlibmemory/socket_api.c`
  (`vl_socket_read_ready`: one read of up to 4,096 octets, an event
  per whole message; `vl_socket_api_send`: the reply is written in
  the handler), `src/vlibmemory/memclnt_api.c` (the API process takes
  every event of one read in one run), `src/vlibapi/api_shared.c`
  (a handler that is not `is_mp_safe` runs under the barrier).
- govpp v0.13.0, `core/stream.go` (`Connection.Invoke`: a stream, a
  send, a wait for the reply) and `adapter/socketclient` (a write per
  message; nothing paces or serialises requests).
- osvbng at d9426414: `internal/agent/agent.go` (`serve`,
  `applyLive`, `applyBatch`, `sweep`, `restore`),
  `internal/dataplane/vpp/entities.go` and `pppoe.go` (the calls a
  session makes), `internal/cp/applyq.go` (ADR 0010's window, batch
  and bound).
- osvbng-vpp at 7048802: `plugins/bng_ipoe/bng_ipoe.c` (a session add
  is up to three FIB entries under the barrier),
  `plugins/bng_punt/bng_punt.c` (the policer defaults).
- TR-459 issue 2 imposes no rate. Its R-173 and R-174 (state loss)
  and 4.4.7 are why a full sync and a restore exist; ADR 0010, ADR
  0022 and ADR 0031 are ours.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124: a ConnectX-5 port, VPP
with a main thread and two workers on cores 4 to 6), one wave of
50,000 dual-stack IPoE subscribers at `-v waves:50000 -v rate:5000 -v
outstanding:10000`, main at d9426414. The agent's block and CPU
profiles and `perf` on VPP's main thread in ten second slices; nothing
read through VPP's CLI during a wave.

M1. **At the product's defaults the ramp is the DHCPv4 policer, not
the user plane.** The wave filled in 77 s (966 a second) with 102,783
DHCPv4 frames policed of 252,783 offered, 102,566 of them
DHCPDISCOVERs. With the DHCPv4 and DHCPv6 policers at 40,000 pps the
same build filled in 22 s, 2,590 a second at bngblaster. ADR 0099's
"as built" and control-overload.md's OVL-9 name the user plane for
the 67 s ramp; that was wrong. PPPoE is the same shape at its own
policer: 58 to 61 s, 1,180 to 1,200 a second, with 207,387 PADIs
policed over the session's waves at PPPoE discovery's 5,000 pps.

M2. **With the policers open the user plane installs about 1,150
sessions a second and the CP sets up 2,590.** The agent made 1,800 to
3,000 API calls a second, 2.3 a session (a `bng_ipoe_session_add`,
then a `bng_srg_ra_listener_add_del`, and a second add for the
sessions whose IPv6 family arrived in a later batch), and was blocked
in them 50 to 65 percent of the time; its own CPU was 0.42 of a core.

M3. **A call is 230 microseconds and neither side is busy.** One call
is in flight at a time. Timestamped syscalls of both processes across
a run of calls: the agent's write to VPP's read 40 to 115 µs, the
handler 19 to 79 µs (an add about 40, a listener about 12), VPP's
reply to the agent's read about 37 µs, the agent's next write 35 to 40
µs later. VPP's main thread was asleep in `epoll_wait` for 71 percent
of the ramp (0.23 of a CPU used) and the agent's goroutine was asleep
waiting for it. Most of a call is the two threads waking each other,
on a virtual machine.

M4. **VPP answers calls that arrive together at 12 to 40 µs each.**
With 32 calls in flight VPP read 4,096 octets at a time, about 27
messages, and answered them back to back, then slept until the agent
sent more. That is 15,000 sessions a second and more of VPP capacity.

M5. **The barrier is not the limit.** VPP holds the barrier open
three times as long as it was last closed (the hold-down), and a
session handler runs under it. `vlib_worker_thread_barrier_sync_int`
and `_release` were 4.2 to 5.4 percent of the main thread's samples,
about 10 µs a call. The first reading of this track's code blamed the
hold-down for all of it; the profile did not agree.

M6. **VPP's main thread polls its API socket once in 1,024 loops
while it carries packets.** `vlib_file_poll` skips 1,024 loops when
the thread's last loop carried two vectors or more, which on this box
is the CP's injected replies leaving through the main thread. It is
part of M3's wait before the read during a wave, and it is the whole
of a round trip on a lab UP whose main thread forwards (1.9 s, ADR
0097). Calls in flight together are read in one poll.

M7. **The release is the sweep of a resync.** bngblaster stops 50,000
subscribers in one burst; the CP ends them in a few seconds and queues
a narrow and a deletion for each, 100,000 entities against a bound of
64,000. The queue is dropped five seconds into the stop, the UP is
resynced, and the agent's sweep deletes what the sync did not assert,
one session at a time: two calls each, 2,180 sessions a second, 23 s
for 50,000. Before the bound is passed the queue drains slowly for a
second reason: the CP never merges an Apply with upserts behind one
that deletes, and a mass release is every session's narrow interleaved
with every other session's deletion, so the batches carry two or
three entities each.

M8. **A restore after a dataplane restart is one session at a time
too** (`restore`), so 50,000 dual-stack IPoE sessions wait about 45 s
for forwarding at M2's rate.

M9. **A stop of 100,000 leaves PPPoE sessions to their keepalive, on
main and with this work.** bngblaster stops 50,000 IPoE and 50,000
PPPoE subscribers in one burst. PPPoE discovery's policer turns away
PADTs (28,287 policed as ending over the lab's waves, a burst of
50,000 against 5,000 pps) and the CP's punt workers drop continuing
frames, LCP Terminate-Requests among them (22,000 to 145,000 a wave).
A session that lost both ends by its keepalive. With main's binaries
four stops took 64, 68 and 69 s and one did not finish in its window;
neither a larger apply queue nor a narrower width changed it.

M10. **Calls in flight together cost frames at the access port until
the agent yields the core.** The box pins the agent to the core of
VPP's main thread (ADR 0050 point 8). One call at a time the two take
turns. With a batch's sessions in flight both have work, the kernel
shares the core, and a main thread descheduled inside a handler leaves
the barrier closed for a scheduler slice: 57 to 89 ms at a time in a
stop of 100,000 (bpftrace on `vlib_worker_thread_barrier_sync_int`
and `_release`), against 20 to 31 ms with main's binaries. Twice the
access port missed frames in such a stop, 29 and 48, and exactly that
many IPoE sessions stayed: the frames were DHCPRELEASEs. With every
thread of the agent at nice 19 the longest closure was 27 to 44 ms in
seventeen stops, and no frame was missed.

M11. **A larger apply queue is slower.** At 256,000 entities a stop of
100,000 queued without a resync and took 67 to 166 s in six runs,
against 34 to 49 s in the six of eight runs at 64,000 that did not
meet M9. A resync's sweep has every session at once; the queue feeds
them in the order they were released. The bound stays.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| UAR-1 | The sessions of one batch reach the dataplane together, and one session's changes in the order sent | M3, M4; ADR 0031 (one writer per subscriber key) | done | TestBatchAppliesItsSessionsTogether; TestBatchAppliesOneSessionsUpsertsInOrder |
| UAR-2 | Everything that is not a session is applied in the batch's order, one at a time, and a session after what it names | ADR 0010; design/cgnat.md "As built" (a mapping before its session) | done | TestBatchAppliesItsSessionsTogether (a vrf among the sessions); TestBatchDeletesItsSessionsBeforeWhatTheyName; TestApplyOrderPutsAMappingBeforeItsSession |
| UAR-3 | A status, a mirror record and a counter report are each their own entity's, in the order the batch was sent, whatever order the dataplane answered in | UPS-5, UPS-6; reports.proto | done | TestBatchAppliesOneSessionsUpsertsInOrder (each status its own entity's, a refused session among them); TestLiveGroupAnswersEachBatchInOrderAfterOneFlush |
| UAR-4 | A sweep and a restore apply sessions together as a batch does | M7, M8 | done | tests/20-restart-survival (19 of 19 on the mlx5 host, the restore after a VPP kill); tests/55-scale-mlx5 (the sweep after a resync) |
| UAR-5 | A session installed at an address another session's deletion freed is never applied before that deletion | rule 12; bng_ipoe names a session by its addresses | done | TestApplyQueueMergesANarrowBehindSessionDeletions; TestReleaseStormLeavesTheQueueInOneBatch (an install at a freed address stays behind the deletions) |
| UAR-6 | A mass release leaves the CP's queue in full batches | M7 | done | TestReleaseStormLeavesTheQueueInOneBatch; TestNarrows |
| UAR-7 | With the policers open, one wave of 50,000 IPoE subscribers is installed at the rate the CP sets it up | M2 | done | tests/55-scale-mlx5 at `-v waves:50000 -v rate:5000 -v outstanding:10000`, three consecutive runs: IPoE full in 26, 22 and 32 s (main 67 to 77) |
| UAR-8 | A stop of 50,000 dual-stack IPoE subscribers in one burst leaves no session | M7 | done | tests/55-scale-mlx5, the same three runs: IPoE released in 19, 19 and 16 s with no session left and no resync (main 25 to 28 s and one resync) |
| UAR-10 | With calls in flight together the agent does not keep VPP's main thread off its core while it holds the barrier | M10 | done | TestAgentYieldsTheMainCoreToADataplaneWithWorkers; tests/55-scale-mlx5, three consecutive runs with nothing missed at the access port and the mixed 100,000 released in 40, 36 and 42 s |
| UAR-9 | Anything per session through VPP's API is no slower on a UP whose main thread forwards | ADR 0097; M6 | done | tests/32-ipoe-qos on the mlx5 host: 25 of 29, the four cases main fails there and no other; tests/11-ipoe-radius 16 of 16, tests/06-pppoe-radius 20 of 20, tests/19-reconnect-storm 6 of 6 |

## Options the spec leaves open, and the choice

No standard speaks here; the options are ours.

(a) **Session calls in flight together, in the agent.** The agent
applies the session entities of a batch several at a time, each
session's own changes in order; the driver and the plugins are
unchanged. It takes M3's wake-ups out of the rate and uses M4's
capacity, on any dataplane, and it is what M6 needs on a UP whose main
thread forwards. Its reach is the batch: a batch of two entities
gains nothing, so it needs (c) for a release.

(b) **A batch message per plugin** (`bng_ipoe_session_add_many`).
One call and one barrier for many sessions. A VPP API message has one
variable-length array, at its end, and a session add already carries
one (the framed routes), so the message would be a second shape of
every session, in four plugins, with a result per session to carry
back. M5 says the barrier it saves is 10 µs a call.

(c) **Full batches from the CP in a release.** An Apply whose every
upsert only takes addresses from a session the UP holds may merge
behind session deletions: it claims nothing a deletion frees. Any
other upsert stays behind them, because the dataplane names a session
by its addresses, and an install applied before the deletion of the
session that held its address would reshape that session and be
removed by the deletion (UAR-5).

(d) **The RA listener folded into the session add.** 2.3 calls a
session become 1.3. A plugin API change across bng_ipoe and bng_srg;
worth about a third of the agent's CPU a session and 12 µs of VPP's.
Not needed to meet UAR-7 once (a) is in.

(e) **A VPP patch**: poll the API socket more often than once in
1,024 loops, or shorten the hold-down. Each is a trade against
forwarding on a thread that carries packets, in code that is not
ours.

(f) **Sessions in flight across batches.** The agent would order
changes by session across every batch it holds. It cannot know
UAR-5's conflict, which is the dataplane's identity of a session, so
it would need the driver to tell it. More machinery than (c) for the
same release.

(g) **The agent yields the main core** (M10). With (a) the agent and
VPP's main thread have work at the same time on the one core they
share. The agent runs at the lowest scheduling priority while its
dataplane has workers, so the main thread is not descheduled inside a
handler; without workers there is no barrier and the main thread
never sleeps, so the agent keeps its share there. The other ways out
of M10 are a core of its own for the agent, which a box with three
cores for the user plane does not have, and going back to one call at
a time.

Chosen: (a), (c) and (g), with the sweep and the restore applied as a
batch is (UAR-4). (b), (d), (e) and (f) are not built. The apply
queue's bound stays at 64,000 (M11).

The policers' defaults are an operator's policy and were put to
Brandon (2026-12-09, through the question tool): DHCPv4, DHCPv6 and
PPPoE discovery go from 5,000 to 20,000 pps with a burst of 2,000. At
20,000 the IPoE wave set up at 2,430 a second and PPPoE at 1,370;
40,000 added nothing.

## v0 behavior and audited defects

v0's southbound called VPP once per session operation from the
component that owned the session, under one mutex, with no batch, no
window and no mirror: there is nothing to carry over and nothing to
avoid repeating beyond the one call at a time.

## Oracles and real equipment

- bngblaster 0.9.30: `session-stop` releases a group in one burst at
  no rate, which is M7's storm; a start is paced by `sessions.start-
  rate` and `max-outstanding`. A DHCPDISCOVER is sent again after
  `dhcp.timeout`, so a policed start costs the subscriber seconds and
  the policer the frame again.
- Real access networks start together (an access node's power
  returning) more often than they release together; a mass release
  is a BNG's own maintenance (`clear circuit`, a group moved away).

## No-lock-in and resilience answers

- A second access protocol: its entity type is session class
  (`contract.SessionClass`) and is applied as the others are; a
  frontend that narrows sessions gets (c) by `contract.Narrows`
  reading the session's addressing, which the three session entities
  share.
- A second transport: nothing here reads one.
- A non-VPP UP: (a) is in the agent, above the driver boundary. A
  driver must take `ApplyEntity` and `DeleteEntity` for different
  sessions at once, which the VPP driver's registries already allow
  and the mock is given.
- Policy: the width (32) is a constant of the mechanism. The policer
  defaults are the operator's to override (`punt-policers`).
- Resilience: a session is applied to each member of its group on
  that member's own stream, so each member applies its batch as
  above. A restore is UP independent action (TR-459 4.4.7) and is
  the path UAR-4 shortens. A CP failover resyncs every UP, which is
  a full sync in batches of 1,000 sessions and a sweep.

## Exit

- osvbng: unit tests of the agent's batch (sessions together, one
  session's upserts in order, each status its own, deletions before
  what they name), of `contract.Narrows`, of the queue's merge and of
  the server's marking; `go test -race` of the agent.
- tests/55-scale-mlx5 on the mlx5 host at `-v waves:50000 -v
  rate:5000 -v outstanding:10000`, at the defaults and with the DHCP
  policers open, the three waves and the churn case, the agent built
  with the race detector for one wave.
- tests/32-ipoe-qos on a lab UP whose main thread forwards, against
  main's images on the same host (UAR-9); tests/11-ipoe-radius,
  tests/06-pppoe-radius, tests/20-restart-survival.
