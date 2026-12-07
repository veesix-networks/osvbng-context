# ADR 0035 - A port leaving backup announces each PPPoE session with its Echo-Request at once, paced on the echo wheel under a per-tick budget with a one-frame floor, never as a burst

- Status: Accepted (Brandon, 2026-10-19, grilled in five questions,
  every recommendation taken). Amends ADR 0032 point 8 and ADR 0034
  point 4. Point 6 closed by ADR 0037: bng_srg's announce follows the
  rule at the floor alone.
- Date: 2026-10-19
- Deciders: Brandon
- Issue: vbng #163

## Context

A PPPoE session's local identity on every member of a resilience
group is the group's virtual MAC (TR-459 4.4.6, ADR 0034 point 5).
The access network (a bridge in the lab, an OLT in the field) learns
which port that MAC sits behind from the source address of the frames
it sees, so after a switchover the subscriber's upstream keeps going
to the old member until the new one sends something from the virtual
MAC. The activation burst of ADR 0028 decision 5 is a gratuitous ARP
per IPoE address; a PPPoE session has no address to announce. The
first frame the new active sends for a PPPoE session is therefore its
first Echo-Request, which ADR 0032 point 8 and ADR 0034 point 4 placed
one interval after activation: "on becoming active the miss count
starts at zero and the first Echo-Request leaves after one interval".
The old member drops the virtual MAC on becoming backup (ADR 0028
decision 5), so for up to `interval_seconds` (30 s by default) the
subscriber's upstream is black-holed. tests/10-pppoe-switchover found
it on 2026-10-18 (ADR 0034 consequences); suite 13 then counted the
packets the gap costs accounting (design/pppoe-and-radius.md, point 7
of the accounting lifecycle).

Brandon's direction when the gap was found: the plugin sends each
session's Echo-Request at once when its port leaves backup, and never
as a burst. Tens of thousands of LCP frames in one tick are a storm on
the UP's main thread, which builds them, and a flood toward OLTs that
police control traffic; the timer wheel's per-second walk is the
pacing. Taken literally ("session k on tick k mod interval") a group
of 30 sessions at a 30 s interval sends one echo a second and its last
subscriber waits 29 s, although 30 frames in one tick harm nothing;
the rule below keeps the spread for the groups that need it and the
instant announce for the groups that do not.

v0 had the same gap bounded by its own CP-side echo timer
(research/pppoe.md defects 3 and 13); its switchover GARP flood
covered the gateway addresses, not PPPoE sessions.

## Decision

**A port that leaves backup sends one Echo-Request for every PPPoE
session whose frames leave on it, from the session's own rewrite (the
virtual MAC), as the session's activation announce. The announce is
paced on the echo wheel under a per-tick budget of max(ceil(N /
interval), one vlib frame), session k of the port going on tick k /
budget and tick 0 sent in the activation walk itself. The walk runs on
the echo process outside the API barrier, only on a backup-to-active
transition, and it also announces sessions whose echo offload is
disabled, once, with no timer after. The rule holds for every
activation announcement; bng_srg's gratuitous ARP burst follows it in
its own issue.**

1. **The announce replaces "one interval later".** ADR 0032 point 8
   now reads: on becoming active the miss count starts at zero and
   each session's Echo-Request leaves at once, paced as below; ADR
   0034 point 4's "sends its first request one interval later" is
   replaced the same way. Everything else of both points stands: a
   backup generates nothing, answers nothing and counts no misses
   (R-108), and the gate stays a per-interface bitmap the driver sets.
   A session installed on a port that is already active keeps its
   first echo one interval after the install: the PADS and the LCP
   exchange just moved the MAC, there is nothing to announce.

2. **The pacing rule.** N is the number of sessions whose frames leave
   on the activating port (a count the plugin keeps at add and
   delete). The budget per tick is the larger of ceil(N / interval),
   the steady-state echo rate of that port, which the wheel sends
   every second forever once the stint settles, and one vlib frame
   (VLIB_FRAME_SIZE, 256), the batch the tick already flushes at and
   VPP's own unit of work. Session k of the walk goes on tick k /
   budget; tick 0 is sent inside the walk, so one session, or any
   group under 256, is announced in the instant the port activates,
   and 10k sessions at a 30 s interval take the 30 s at 333 a tick.
   Where sessions on one port have different intervals (different
   profiles) each uses its own interval against N. The floor is a
   mechanism constant, not a knob (rule 1): an operator whose OLT
   wants a different rate is the day it becomes a startup.conf
   parameter.

3. **Where the walk runs, and when.** The binapi handler (and the CLI)
   flips the bitmap under the barrier as today and, on a
   backup-to-active transition only, signals the echo process with
   the port. The process walks the session pool in slices of 4096
   indices with a yield between slices: it is the main thread but not
   the barrier, the timer state is the main thread's own, adds and
   deletes between slices are tolerated by walking indices and
   re-checking each, and a port set backup again mid-walk ends the
   walk (its sessions already slotted fall into the tick's backup
   branch). A set to active on a port already active is a no-op, so
   the driver keeps re-applying the gate on every group state change
   and at adoption (ADR 0034 point 4) without re-announcing and
   without zeroing miss counts; the driver is unchanged by this ADR.
   An operator re-announce for PPPoE, if ever wanted, is a later gNMI
   action beside SrgAnnounce (ADR 0028 decision 5), not a second
   meaning of the gate.

4. **The miss state at activation.** The walk zeroes the miss count,
   the timeout, the outstanding flag and the peer-seen flag; the
   activation echo is the first request of the stint, so a reply that
   never comes is the first miss and nothing is special about it
   (ADR 0032 point 7 unchanged); the periodic phase after it is the
   session's slot, which spreads the steady state over the interval
   as well.

5. **Sessions whose offload is disabled** (`echo-interval 0`, TR-459
   R-28, ADR 0032 point 8) are announced too: one Echo-Request in the
   session's slot, no timer after it and no miss counted. The peer's
   Echo-Reply is punted like every LCP frame of such a session and the
   CP discards it (rfc1661 5.8: an Echo-Reply is the RXR event, which
   the automaton takes no action on; internal/cp/pppoe/lcp.go does
   exactly that). R-28 disables the liveness detection, not the one
   frame a PPPoE session has to announce itself with. This is the one
   LCP frame the UP sends for a session whose echo it does not run,
   and it is recorded here so it is never read as a defect.

6. **One rule for every activation announcement.** An announcement a
   member sends on becoming active is paced: one frame per tick as
   the floor, the steady rate of the thing announced as the ceiling
   where one exists, never every entry in one call. PPPoE is built to
   it here. bng_srg's announce (ADR 0028 decision 5) sends every
   entry of the driver's list in one binapi call, the same storm
   shape for IPoE at scale; it follows this rule in its own issue,
   queued after the per-session IPoE counters, and that issue picks
   its rate (an IPoE session has no interval to pace against, so the
   floor alone or a rate that ADR states).

Ledger: no new row. PP-85 (the backup rule) is re-proven by the suite
case this ADR names; PP-84 and PP-86 (the echo rule) gain the
activation echo as their first request of a stint.

## Consequences

- A PPPoE subscriber's upstream after a switchover is forwarded by
  the new active within its slot: for the lab's one session, and for
  any group under 256 sessions, within the process's wake latency of
  the gate opening and before the old active is even told BACKUP
  (4.5.47.2 activates the new member first). tests/10-pppoe-switchover
  "Switchover To up2 Announces The Session At Once" and "Switchover
  Back To up1 Announces The Session At Once" measure it: the new
  active's session RX counter moves within one second of its gate
  reading active, and bngblaster's upstream loss across each move is
  within one second's worth of the 10 pps flow.
- The last subscriber of a large group still waits up to one interval,
  at the rate the box sustains anyway; that is the price of "never a
  burst" and it is the steady-state rate, not a new load.
- The plugin keeps a session count per port (a u32 per sw_if_index),
  an announce flag per session (a spare byte of the echo line) and an
  activation echo counter in `show bng_pppoe sessions`. No API
  change: `bng_pppoe_interface_set_backup` keeps its shape and the
  capability query says nothing new, because nothing a control plane
  programs changed.
- The accounting switch-back mark of ADR 0033 (design doc point 7)
  counts less on the old member, since it stops forwarding the
  subscriber's upstream at the new member's activation rather than an
  interval later.
- A port that flaps backup, active, backup within one interval
  announces once per activation; each walk zeroes the miss counts, so
  a dead peer's detection restarts with the stint. Acceptable: the
  stint is what the liveness rule measures.
- bng_srg's announce stays a burst until its issue lands (point 6).

## Alternatives considered

- **Strictly k mod interval** (the direction taken literally): one
  slice of the sessions per second across the whole interval, so a
  group of 30 at a 30 s interval announces one a second and its last
  subscriber waits 29 s. Rejected for the budget with the frame floor.
- **The floor as a startup.conf knob** (`activation-rate`, default
  256): a knob nobody has asked for; rejected under rule 1, noted as
  the next step if an operator does.
- **The walk inside the binapi handler**: simpler code, but an
  O(sessions) pass under the worker barrier, tens of milliseconds of
  worker stall at 100k sessions once per switchover; rejected by the
  plugin guide (no unbounded batches in a handler).
- **Every set-to-active walks**: doubles as the re-announce, but the
  driver re-applies the gate at adoption and on every group state
  change, so each re-apply would re-echo and zero the miss counts;
  rejected for the transition.
- **The activation echo outside the liveness count**: a dead peer
  would cost one more interval to detect; rejected, it is the first
  request of the stint.
- **Disabled-offload sessions left to the CP**: the gap would stay for
  exactly those sessions, written down as a consequence; rejected,
  the announce is one frame and the CP already discards the reply.
- **A pending queue drained per tick instead of restarting the
  timers**: a second structure beside the wheel for the same pacing,
  and a session would get its announce and its periodic echo a second
  apart; rejected, the wheel is the pacing.
- **Pacing bng_srg's GARP burst in this session**: against one issue
  per session; the osvbng-vpp change would double and suites 03 and 13
  would join the run. Rejected for its own issue under point 6.
- **An announcement frame other than the echo** (a PADx, a frame with
  no PPP payload): PPPoE defines none for a live session and the echo
  is a frame the peer expects and answers; rejected.
