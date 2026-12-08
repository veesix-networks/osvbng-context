# ADR 0097 - A session's counters are read by session, never by dumping every session

- Status: Accepted
- Date: 2026-12-08
- Deciders: Brandon

## Context

The agent reads a session's counters at three moments: when its
reporting period elapses (TR-459 4.5.46, the push method), before an
apply that changes it (ADR 0046 point 4, so a dataplane that
reinstalls the session loses nothing), and before its deletion (the
final report the accounting Stop carries, R-100 and R-101).

The VPP driver answers each read from a dump of every session of the
plugin, kept for one second (ADR 0033 point 6). That was chosen for a
push interval over thousands of sessions: one dump a second instead of
one read per session. It costs the size of the box, not the size of
the change. At 100,000 sessions, any second in which one session
changes, ends or falls due has VPP's main thread build 100,000 detail
messages and the agent decode them, and the agent shares a core with
that thread. In the 100,000 wave of tests/55-scale-mlx5 the agent
spent as long in SessionCounters as in applying sessions, its apply
rate collapsed, and the release of 100,000 drained past its window.
The same dump runs every second on an idle box that large, because
some session's period always elapses.

The read must stay exact for the plugin's own counters (both
families, both directions), the session's policers and its scheduler
classes, which live in three places: the session plugin's per-thread
combined counters, bng_qos's policer counters, and the scheduler's own
class counters, which are not VPP counters at all.

## Decision

**The driver reads one session's counters with one call that names
that session, and the dump of every session is no longer a counter
path.** Each session plugin's dump message takes a flag and a session
index: with the flag set, the index the plugin returned at add selects
that one session; without it the dump is every session as today (the
restore's read of what the dataplane holds and the shows, the only
callers left that want them all). The flag is its own field so that a
request of zeroes, which is what a client that sets nothing sends,
still means every session and never session 0. The reply is the same
details message, so the policers' and the scheduler's counters come
with it and nothing is read twice. This applies to bng_ipoe, bng_pppoe
and bng_l2tp alike, and to bng_l2gw's line counters, where the line is
named by its access tuple as its delete names it; the driver's
one-second caches and their rekeying go.

The index is a node-local handle and stays one (rule 5): the driver
learnt it from the plugin, holds it only while it holds the session,
and it never leaves the driver. bng_ipoe's and bng_pppoe's handlers
stay thread safe, as their dumps became in osvbng-vpp #42: a read of
theirs never stops the workers. bng_l2tp's and bng_l2gw's run under
the barrier as before, now for one session instead of all of them.

A read costs one round trip per session read, so the cost follows the
work: a session that changes or ends pays one, a session at rest pays
one per reporting period.

## Consequences

- The cost of counters no longer grows with the sessions on the box.
  A release of n sessions reads n sessions, not n squared over the
  seconds it takes.
- A box where every session falls due in the same second pays one
  round trip per session where it paid one dump. Periods are armed at
  install, so sessions are due together only as far as they were set
  up together; that worst case is about the old cost, and every other
  case is far below it.
- The final report still precedes the deletion, so the frames
  forwarded between the read and the delete are still not counted.
  Nothing changes there.
- The API of four plugins changes shape (the flag and what it names
  on each dump request); the driver and the plugins are built from one
  pin, so no
  version of one meets another version of the other.
- Each change and each deletion of a session now costs two round
  trips where the apply costs one. If a measured setup or release
  rate comes to be bounded by that, the next step is the alternative
  below that carries the counters in the reply.

Measured on the mlx5 host (tests/55-scale-mlx5, 2026-12-08, 50,000
IPoE, 50,000 PPPoE and 100,000 together, offered at 5,000 a second
with 10,000 outstanding, one run each side):

| | Dump of every session | Read by session |
| --- | --- | --- |
| IPoE 50,000 established | 49,999, window of 180 s spent | 50,000 in 97 s |
| Agent's memory at full, IPoE / PPPoE / together | 315 / 446 / 600 MB | 154 / 231 / 304 MB |
| Agent's CPU in the counter read, per 10 s sample under load | 0.6 to 2.4 s | 0.1 to 0.6 s |
| PPPoE 50,000 established, setups a second | 46,718, 466 | 47,249, 391 |
| Together, established, setups a second | 99,469, 1,281 | 97,745, 1,352 |

What it did not change is as much a finding. No wave's release held on
either side, and not because the user plane drained slowly: the count
of IPoE sessions in the dataplane fell to about 14,900 and stayed
there, the same on both sides, beside about 7,450 DHCPv4 and 11,830
DHCPv6 frames dropped at a full punt ring during the stop. Those are
releases the control plane never read, so it never deleted their
sessions. The PPPoE setup rate and the mixed wave are bounded there
too. That is the control plane's limit past its ceiling, which is the
next work, not this decision's.

## Alternatives considered

- **Read the stats segment.** The plugins' combined counters are in
  VPP's statistics memory already (bng-ipoe-rx and its siblings), and
  a read there costs VPP's main thread nothing. But the scheduler's
  class counters are not there, the policers' are indexed by a policer
  index the driver does not hold, and govpp's client copies a whole
  counter vector per read (every thread's 100,000 entries, for each of
  seven counters) unless osvbng carries its own reader of the segment.
  That is three pieces of new machinery, one of them on the
  scheduler's packet path, to save a round trip that is not yet
  measured as the limit.
- **Carry the counters in the delete's and the change's reply.** No
  extra round trip at all, and the final count would be exact at the
  deletion. It changes the agent's dataplane interface for every
  driver (an apply and a delete that return counters), the order of
  the final report and the deletion, and the reply of every add and
  delete in four plugins. Kept as the next step if the round trip is
  measured as the limit, not built ahead of that.
- **Keep the dump and lengthen its cache.** Staler counters for every
  reader and the same cost at each refresh; a final report would carry
  a count seconds old.
