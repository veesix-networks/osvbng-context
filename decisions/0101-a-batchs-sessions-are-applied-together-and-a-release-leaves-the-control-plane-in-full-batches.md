# ADR 0101 - A batch's sessions are applied together, and a release leaves the control plane in full batches

- Status: Accepted; point 6 narrowed by ADR 0102 to an agent that
  shares the main thread's CPU
- Date: 2026-12-09
- Deciders: Brandon

## Context

The handover of the throughput track named the user plane's apply
rate as the next limit: about 1,000 sessions a second into VPP where
the control plane sets up 2,267, and a resync of the UP in a stop of
50,000. research/up-apply-rate.md measured it on tests/55-scale-mlx5
(one wave of 50,000 dual-stack IPoE subscribers) and found the
premise half right:

- At the product's defaults the ramp is not the user plane. It is the
  DHCPv4 punt policer: 5,000 pps, 102,783 frames policed, 966
  subscribers a second. With the DHCP policers at 40,000 pps the same
  build set up 2,590 a second. PPPoE is held the same way by PPPoE
  discovery's 5,000 pps, at about 1,200 a second.
- With the policers open the user plane does lag: about 1,150
  sessions a second installed. The agent keeps one VPP call in flight,
  2.3 calls a session, 230 microseconds a call, and most of a call is
  the agent and VPP's main thread waking each other. VPP was asleep
  for 71 percent of the ramp. Calls that arrive together it answers
  at 12 to 40 microseconds each.
- The barrier and its hold-down are about 10 microseconds a call. A
  batch message per plugin would save that and nothing else.
- A mass release reaches the UP as a resync and a sweep, one session
  at a time, because the CP's queue passes its bound of 64,000
  entities five seconds into a stop of 50,000, and before that its
  batches carry two or three entities: the CP never merges an upsert
  behind a deletion, and a release is every session's narrow among
  every other session's deletion.
- A restore after a dataplane restart is one session at a time as
  well: the apply rate is the length of that outage.

## Decision

**The agent applies the session entities of a batch several at a
time, and the control plane sends a mass release in full batches.**

1. **Sessions together, one session in order.** In a batch the
   session entities are the tail of the apply order and the head of
   the deletion order (applyRank). The agent hands them to the
   dataplane 32 at a time. Two upserts of one session in a batch are
   applied in the order sent, one after the other. Everything that is
   not a session is applied as before, in order, one at a time.
2. **The bookkeeping stays in order.** A changing session's counters
   are reported before any session of the batch is touched (they were
   read before the batch); each status, mirror write and ledger entry
   is made after the dataplane answered, in the batch's order.
3. **The sweep and the restore apply sessions the same way.** A
   resync's sweep and a restore after a dataplane restart are the
   two places every session is touched at once.
4. **A narrowing change merges behind session deletions.** An Apply
   whose every upsert is a session the UP holds giving up addresses
   and changing nothing else (`contract.Narrows`) may share a batch
   with session deletions queued before it. Every other upsert still
   starts a new batch behind a deletion: the dataplane names a
   session by its addresses, so an install applied before the
   deletion of the session that held its address would reshape that
   session and then be removed with it.
5. **The driver takes different sessions at once.** `ApplyEntity` and
   `DeleteEntity` of two different sessions may run together; of one
   session they never do. This is now part of the dataplane
   interface's contract.
6. **The agent yields the main core to a dataplane with workers.**
   The agent is pinned to the core of VPP's main thread (ADR 0050
   point 8). With calls in flight together both have work at once,
   and a main thread descheduled inside a handler left the barrier
   closed for 57 to 89 ms where the access port's ring holds about 20
   ms: twice a stop of 100,000 lost 29 and 48 DHCPRELEASEs at the
   port and that many sessions stayed. The agent runs at nice 19
   while its dataplane has workers, raises the forking thread for a
   launch so a VPP it starts is at the default, and keeps the default
   priority for a dataplane without workers, where there is no
   barrier and the main thread never sleeps. An agent that may not
   raise its priority again does not lower it.
7. **DHCPv4, DHCPv6 and PPPoE discovery default to 20,000 pps with a
   burst of 2,000** (Brandon, 2026-12-09, through the question tool,
   over keeping 5,000 and over 40,000). A rate admits far fewer
   setups than half of itself when more is offered, because a client
   that was turned away asks again: at 5,000 the wave set up at about
   1,000 a second behind a control plane that does 2,500. At 20,000
   IPoE set up at 2,430 a second and PPPoE at 1,370, and a stop of
   50,000 PPPoE subscribers had no PADT policed; 40,000 measured the
   same. The PPP session policers stay at 40,000 (ADR 0099 point 8):
   at discovery's 20,000 they policed 829 frames in one wave of two
   and changed no result.
8. **The apply queue's bound stays at 64,000 entities.** At 256,000 a
   stop of 100,000 queued without a resync and was slower, 67 to 166
   s against 34 to 49: a resync's sweep has every session at once.

## Consequences

- The install rate with a backlog is VPP's, not the round trip's, and
  it holds on a UP whose main thread forwards, where VPP reads its
  API socket once in 1,024 loops: the calls in flight are read
  together.
- The width is a constant. A wider one closes VPP's barrier for
  longer at a time; 8, 32 and 128 measured alike, and 32 is about one
  read of VPP's socket buffer.
- The agent's work per session is unchanged: 2.3 calls, a mirror
  write, a status. Past this the agent's own CPU (0.4 of a core at
  2,500 sessions a second) is the next cost, and folding the RA
  listener into the session add is the first thing to take from it.
- A driver that is not safe for two sessions at once is a defect
  under point 5. The VPP driver's registries were already locked; the
  lab ran a wave of 100,000 with the agent built under the race
  detector.
- The agent's punt relay and heartbeat run at the lowered priority
  too. With workers the main thread sleeps whenever it has nothing to
  do, and the waves ran at the control plane's rate with the agent at
  nice 19; a box that ran the main thread at full load for long would
  starve the agent, which point 6's condition is there to exclude.
- A flood of DHCP or PADI reaches the control plane at up to four
  times the old rate before the policer acts. The control plane's punt
  workers drop new before continuing before ending (ADR 0099), and an
  operator lowers the rate per user plane.
- A stop of 100,000 IPoE and PPPoE subscribers in one burst left in
  40, 36 and 42 s in three consecutive runs as built. Before point 7 it
  took 35 to 150 s, and with main's binaries one run in four did not
  finish: PPPoE discovery's 5,000 pps policed about half the PADTs,
  the control plane's punt workers dropped LCP Terminate-Requests as
  continuing frames while they served the burst, and a session that
  lost both ended by its keepalive. At 20,000 no PADT is policed, so
  the Terminate-Request is no longer the only thing between a session
  and its keepalive; ADR 0099 point 1 keeps it continuing, and a stop
  larger than the policer's burst would meet the same loss.

## As built

osvbng #570, osvbng-vpp #46 and #47. tests/55-scale-mlx5 on the mlx5
host at `-v waves:50000 -v rate:5000 -v outstanding:10000`, the
product's defaults, three consecutive runs, 7 of 7 each:

| | main | as built |
| --- | --- | --- |
| IPoE 50,000 to full | 67 to 77 s | 26, 22, 32 s |
| IPoE released | 25 to 28 s, one resync | 19, 19, 16 s, no resync |
| PPPoE 50,000 to full | 57 to 63 s | 46, 44, 47 s |
| PPPoE released | 14 to 18 s | 17, 14, 12 s |
| Both, 100,000, to full | 56 to 70 s | 72, 69, 66 s |
| Both released | 31 to 69 s, one in four not at all | 40, 36, 42 s |

tests/11-ipoe-radius 16 of 16, tests/06-pppoe-radius 20 of 20,
tests/20-restart-survival 19 of 19, tests/22-dpdk-vdev 14 of 14,
tests/19-reconnect-storm 6 of 6, tests/32-ipoe-qos 25 of 29 with the
four cases main fails on that host and no other.

## Alternatives considered

- **A batch message per plugin:** one call and one barrier for many
  sessions. A VPP message has one variable-length array and a session
  add already carries one, so it is a second shape of every session
  in four plugins, for the 10 microseconds a call the barrier costs.
- **The RA listener folded into the session add:** 2.3 calls become
  1.3. Not needed for the rate once calls are in flight together;
  the next step if the agent's CPU binds.
- **A VPP patch for the socket poll or the hold-down:** a trade
  against forwarding in code that is not ours.
- **Sessions in flight across batches:** the agent cannot know which
  install conflicts with which deletion without the driver telling
  it; point 4 gives the release its batches with one comparison in
  the CP.
