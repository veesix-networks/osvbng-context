# ADR 0033 - RADIUS: layeh.com/radius as the codec behind our own transport; accounting is a lifecycle on the session context and the stop is a step of the one routine

- Status: Accepted (2026-10-18, Brandon: grilled in ten questions,
  every recommendation taken); amended by ADR 0046 (counter resets by dataplane epoch, the interim cadence across a restart) and by ADR 0074 (the rfc2868 tunnel set in the Accept, the rfc2867 attributes and the per-link records in accounting)
- Date: 2026-10-18
- Deciders: Brandon
- Issue: vbng #144

## Context

Step 4 adds RADIUS as the aaa component's third provider and the
product's first accounting client (research/radius.md, RAD-1 to
RAD-80). Two things in it are architecture rather than protocol
choice. The codec: v0 used layeh.com/radius for packets and wrote
its own transport, and the note confirmed why (the library's Client
dials a socket per exchange, retries fixed, manages no identifiers,
has no Message-Authenticator); the note's Decisions 1 chose the same
split and asked for an ADR. The accounting state: ADR 0031 point 1
names `accounting_session_id` and `accounting_baseline` on the
session context and point 7 says teardown is one routine; the design
doc places the accounting stop "after the deletions, once the UP's
final stats report is consumed"; ADR 0026 point 4 says the CP runs
the session deletion procedure "once AAA exists at step 4". None of
them gives the record a lifecycle, the terminate routine a cause or
a final-report wait, or says who writes the record when the aaa
component sends. The CP consumes no SessionStatsReport today
(internal/cp/server.go at osvbng 0b1bbc7), so the idle timeout is
captured and unenforced and interim accounting has no source.

v0's Start and Stop were fire-and-forget goroutines whose errors
were dropped, the checkpoint was deleted before the Stop was sent,
and a Stop that failed one pass through the server list, or a CP
restart with one pending, lost the record for good (radius.md, v0
defects). rfc2866 section 2 asks the client to keep trying with
backoff. TR-459 R-100 and R-101 want the Stop after the session
deletion procedure with the latest statistics the CP holds; the
contract already emits a SessionStatsReport with `final=true` before
the deletion's EntityStatus.

## Decision

**layeh.com/radius is the codec and nothing else, confined to one
package. Accounting is fields of the session-context record, owned
and written by the pipeline core alone, and the aaa component's
provider only sends. The one routine rewrites the context as
STOP_PENDING and ends at the entity deletion; the stop follows the
active member's final report and the record is deleted on the
server's acknowledgement, so a restart finishes whatever was
pending and never reports less than the server holds.**

1. **The codec and its boundary.** layeh.com/radius at
   v0.0.0-20231213012653-1006025d24f8 (no tagged release exists; its
   go directive is 1.12, so the pin keeps this tree's go directive)
   for packet encode and parse with the Length checks, the Request
   and Response Authenticators, the User-Password hiding, random
   Identifier and Authenticator per packet, and the generated
   dictionaries (rfc2865, 2866, 2868, 2869, 3162, 4679, 4818, 5176,
   6911, Microsoft). MPL-2.0, an unmodified dependency under its
   section 3.3 (a Larger Work distributed under our terms while the
   library's files stay MPL). Imported by one package only, the aaa
   component's RADIUS provider (internal/cp/aaa/radius), which holds
   our transport: the identifier space per server, retransmit on the
   group's schedule, ordered failover with dead time and
   Status-Server, Message-Authenticator with crypto/hmac over
   crypto/md5, the source address. internal/arch fails CI on any
   other import of the module, so the codec never reaches the
   pipeline core, the journal or a frontend. Not used: its Client,
   and it computes no Message-Authenticator.
2. **The fields** (ADR 0031 point 1, never a second record):
   `accounting_session_id` (allocated at Identify on the admission
   record, radius.md Decisions 8, copied at Commit), `accounting_state`
   (NONE, START_PENDING, STARTED, STOP_PENDING), `terminate_cause`
   (the TerminateCause of ADR 0032 point 3) and `terminated_at`,
   `class` (repeated bytes, every instance received), the accounting
   username, `acct_interim_interval_seconds`, and the baseline of
   point 7. A session whose policy names no accounting group is NONE
   from Commit and the routine deletes its context at the deletions
   exactly as today.
3. **Ownership.** The pipeline core owns every state transition on
   the record and calls an `Accounting` provider interface of the
   aaa component for the sends (Start, Interim, Stop, On); the
   provider holds the retry queue and reports each acknowledgement
   back, and the core rewrites the record. One owner per record kind
   (ADR 0031) holds. The queue is derived state (RS-7): at restore
   the core hands the provider every START_PENDING and STOP_PENDING
   context it replays.
4. **The Start** goes out at Commit, immediately after the context
   is journaled START_PENDING and before the Apply is issued (durable
   before visible, RS-2), not held for the active member's
   EntityStatus: the ACK or IPCP Ack leaves at the same instant, the
   difference on one node is milliseconds, and waiting would couple
   the step to the apply status path. The acknowledgement rewrites
   the context STARTED. A Start the servers never acknowledge retries
   on the backoff forever and the session forwards regardless:
   accounting never tears a session down (RAD-38).
5. **The stop as a step of the routine** (RAD-39, RAD-79; ADR 0026
   point 4). The routine's steps become: withdraw the admission,
   release the lease, rewrite the context STOP_PENDING with the
   cause and the instant (instead of deleting it), delete the entity
   through the journal, call the frontend's Ending (ADR 0032), and
   return. The stop is finished asynchronously: the server publishes
   every SessionStatsReport on the bus, the core takes the active
   member's `final=true` report for the session, hands the Stop to
   the provider with those counters (R-101), and deletes the context
   record on the acknowledgement. A final report that does not
   arrive within 10 s (not a leaf: the SCi heartbeat already bounds a
   live UP's reply) sends the Stop from the baseline with a counter
   and a log line, which is also what a Lost Service ending does at
   once (the UP that lost state sends no report). A context found
   STOP_PENDING at restore is handed to the provider again with
   Acct-Delay-Time from `terminated_at` and the baseline counters
   when the final report was lost with the process (RS-12). A
   STOP_PENDING context whose Start was never acknowledged drops the
   pending Start and sends the Stop alone with the full session time
   and counters; the server never receives a Start after the Stop.
6. **The interim** (RAD-55, RAD-78, RAD-80). The core's session
   timer drives each session's interim from the context's interval,
   the first at the interval plus a uniform offset of up to 10
   percent, then every interval, from the latest counters the core
   holds in memory: a report is attributed to the member whose
   association delivered it, the active member's (placement) is the
   accounting source and the backup's is kept as last seen only,
   both families summed (reports.proto carries both always). One
   generation per session in the provider's queue, replaced by the
   next interval's counters and never queued behind; the
   acknowledgement moves the baseline by one context rewrite. The
   entity's `stats_interval_seconds` is the smaller of the interim
   interval and the idle timeout; neither set means no push, and a
   UP that cannot push is polled with StatsQuery at the interval, so
   a non-VPP UP changes nothing in the provider.
7. **The baseline** is three things on the record: `folded`, the
   sum of every previous contributor's last counters (the old
   active's at a switchover, after a StatsQuery to it with the last
   push as the fallback and a counter; a member's previous report
   when a new report from the same member is lower, which is a
   counter reset, as a VPP restart that adopts the session from its
   mirror produces, ADR 0022); `member`, the logical UP currently
   contributing (an operator role name, portable per rule 5); and
   `floor`, the total the server last acknowledged in an interim. The
   total reported is folded plus the contributor's current counters,
   never below the floor. Rewritten on each acknowledged interim,
   each fold and each detected reset: at 50 thousand sessions and a
   600 s interval that is 83 records per second, compaction's
   business (ADR 0031 point 8). A Stop after a switchover is the sum
   of both members' forwarding (RAD-54); a Stop after a CP restart is
   never below what the server holds (RS-11). A switchover sends no
   RADIUS packet.
8. **Accounting-On once per CP state epoch, Accounting-Off never**
   (RAD-45, radius.md Decisions 5). The acknowledgement is durable: a
   journal metadata entry per server group, `accounting_on_acked`,
   written when the Accounting-Response arrives, beside the per-UP
   epochs ADR 0026 keeps there; until written the provider retries
   the On on the accounting backoff, and a group that enters the
   configuration later gets its On at the commit that names it. A
   restart within the epoch therefore never tells the server its
   live sessions are gone.
9. **The idle timeout** (RAD-33) is derived: the core keeps, per
   session, the active member's last packet counters and the instant
   they last changed (RS-7, never journaled); a session whose packets
   have not moved for `idle_timeout_seconds` ends through the one
   routine with Idle Timeout. The watermark resets at a CP restart
   and at a switchover, so an idle session can live up to one extra
   idle period after either.
10. **The cause** (RAD-50) is ADR 0032's TerminateCause on the
   context, mapped from the trigger by radius.md's table and sent as
   Acct-Terminate-Cause. A CP restart or stop sends no Stop: the
   sessions survive it (ADR 0026), so Admin Reboot and NAS Reboot
   never apply.

Ledger mapping: RAD-38 points 3 to 5 (the queue retries forever on
the group's schedule and backoff, alternate servers by the group's
order); RAD-39 point 1 (the Response Authenticator and Identifier
match are the codec's and the transport's; no response is a retry);
RAD-50 point 10; RAD-55 point 6; RAD-78 point 6 (push and
StatsQuery); RAD-79 point 5; RAD-80 point 6. Each row closes with the
test the design doc names, not with this ADR.

## Consequences

- The session context gains the fields of point 2 and a context now
  outlives its entity for the length of a Stop's acknowledgement;
  Restore's "context without an entity is withdrawn" rule applies to
  STARTED contexts only, and a STOP_PENDING one is resumed, not
  withdrawn.
- The pipeline core gains an Accounting provider interface, the
  timer gains the interim and the idle watermark, the server
  publishes SessionStatsReport on the bus, and the journal gains a
  metadata key per server group. The aaa component gains the
  provider package with the transport and the queue.
- go.mod gains layeh.com/radius and golang.org/x/crypto and x/text at
  the versions the pseudo-version requires, checked against the go
  directive gotcha; internal/arch gains the import gate.
- The write rate of point 7 is the cost of never reporting below
  what the server holds; compaction already handles it.
- A session ended while every accounting server is away keeps its
  context in the journal until a server answers or the operator
  clears the session's accounting (a gNMI action at step 7; a log
  line every pass at the backoff cap until then).
- A short session during a server outage is reported by a Stop
  alone; a billing system that insists on a Start sees none, which
  is what rfc2866 allows and FreeRADIUS records as a closed session.

## Alternatives considered

- **A codec of our own**: about four hundred lines from rfc2865
  sections 3 and 5, independence from a single-maintainer module;
  rejected in the note because the codec is the part the library
  gets right and we would write it from the same text.
- **The library's Client as the transport**: no identifier
  management, no failover, no Message-Authenticator; rejected, as v0
  did.
- **No import gate**: convention only; rejected, one arch test is
  cheaper than the first leak.
- **An accounting record kind owned by the aaa component**: two
  writers of one session's truth, v0's acct_sessions seam; rejected
  (ADR 0031 point 1).
- **The provider rewrites the session context itself**: two writers
  of one kind; rejected.
- **The routine blocks for the final report and the acknowledgement**:
  a terminate held by a server outage; rejected.
- **The Start after EntityStatus**: couples the step to the apply
  status path for milliseconds of accuracy; rejected.
- **Every push triggers an interim** (TR-459 R-99's MAY literally):
  the cadence would follow the UP's clock instead of the server's
  interval; rejected.
- **Fold without a floor**: a reset during a CP restart would report
  below the last interim; rejected.
- **Accounting-On at every start**: the server closes live sessions
  that survived the restart; rejected.
- **Journal the idle watermark**: one record per report per session;
  rejected for a derived clock that costs one extra period after a
  restart.
- **Start then Stop in order**: holds the Stop behind a Start that
  may never be acknowledged; rejected.
- **accel-ppp's terminate on accounting timeout**: the subscriber is
  not the one at fault; rejected (RAD-38 keeps the session).

## Amendment (2026-11-01, #299): an interim waits for a report younger than half the push period

tests/06 failed under load with an interim whose output octets were
zero. The core arms the first interim at Commit (the interval plus up
to 10 percent), the agent arms the push clock at the apply, and the
agent's report before a change (ADR 0046 point 8) reaches the core at
the install, before any forwarding. When the interim's offset was
shorter than the commit-to-push skew (about 0.6 s on a quiet box,
seconds under load), the interim found that install report and went a
full interval stale, and every later interim of the session kept the
same phase. The guard of point 6 (wait for the contributor's first
report) no longer fired, because the install report is one.

1. Point 6 gains one rule (Brandon, 2026-11-01, through the question
   tool): an interim whose contributor's last report is older than
   half the entity's push period is unsettled, like one with no
   report. The active member is queried and the interim waits for the
   answer, bounded by the same 3 s, then goes with what the core
   holds. While the member answers, no interim carries counters older
   than half the push period.
2. A session pays at most one extra StatsQuery per interim, and only
   in the phase where the interim falls just before the push.

Alternatives considered: polling at every interim (doubles the
reports when the push period equals the interval); arming the first
interim from the first report (a pre-change report or a re-assert
moves the phase, and the agent's 1 s tick can still land the push
after it).

## Amendment (2026-11-15, #402): the dead member

research/radius.md "Appendix: the dead member" (RAD-81 to RAD-87)
asked what accounting does when a session's active member dies and
the CP promotes the backup on its missed heartbeats (ADR 0046 point
2). Brandon decided through the question tool, every recommendation
taken:

3. **No record marks the promotion.** Point 7's "a switchover sends
   no RADIUS packet" holds for the failure-driven switchover as for
   the CP-managed one: no Start, no Stop and no Interim-Update off
   the interval. The next interim on the session's cadence is the
   first to count both members; the move is visible in the
   configuration generation the Promoter commits, the "promoted on
   member loss" log line and the group's state. A marker interim
   would carry no attribute naming the move (NAS-Identifier is the
   server group's, every other attribute the session's), would state
   the dead member's last push the CP knows to be up to a push period
   stale, would be a second generation against RAD-55, and fifty
   thousand sessions marking at once is the burst rfc2869 2.1 warns
   against.
4. **The fold without an association completes at once.** Point 7's
   StatsQuery to the old active, bounded by 5 s before the last push
   is taken, is for a member that may answer. A member with no SCi
   association (stopped dead, promoted away from) cannot be asked, so
   the new active's first report folds its last push at once, counted
   `baseline-folds-no-association` apart from
   `baseline-folds-without-answer` (asked and silent). An interim due
   in that window no longer waits the bound.
5. **The idle verdict is withheld while the contributor has no
   association.** Point 9's watermark is the active member's last
   report; with that member dead and nobody promoted to (no member
   associated with its ports up), the watermark stops for want of a
   reporter, not for the subscriber's silence. The verdict is
   withheld as ADR 0036 point 7 withholds it for a member that never
   reported, counted `idle-verdicts-withheld`, and the group's
   sessions stay as R-174 and ADR 0046 point 1 retain them, until the
   Session-Timeout, the operator, or a member that reports. The
   member's return alone does not resume the verdict: its first
   report after the gap restarts the idle clock (tests/30's first
   run idled a session out the second its member re-associated after
   an outage longer than the timeout, on the watermark the outage had
   frozen). Ending them with Lost Service at the declaration was
   rejected: it ends on a guess what the standard says to keep.

What stays as it was: the Stop's source is the member active at the
ending (point 5), the live one after a promotion, with the dead
member's last push folded; a session ending while its active member
has no association sends the Stop at once from what the core holds
with the ending's own cause (`stops-from-baseline-no-report`), one
ending while it is associated but silent at the 10 s bound.
tests/30-radius-failover is the proof (RAD-81 to RAD-87).

## Amendment (2026-12-14, osvbng #664): the Stop at once is for a session the server dropped

Problem: point 5 has a Lost Service ending send its Stop at once from
the baseline, for the reason it gives: "the UP that lost state sends
no report". The code keyed that on the terminate cause. Frontends end
live sessions with Lost Service too (an LNS closing a call or a
tunnel, an upstream DHCP lease ending, an address stage failing), and
there the member still holds the session and reports its last
counters about a millisecond later, which sent the Stop again "with
the newer counters". On tests/55-scale-mlx5's LAC wave with RADIUS,
186 of 50,000 sessions drew two Accounting-Request Stops, the first
with no packets and the second with the session's own (a capture of
the accounting packets, 2026-12-14), where rfc2866 5.1 has one Stop a
session.

1. **The Stop goes at once only where no final report can come**: the
   ending has no member to wait for, the member has no association,
   or the server itself dropped the entity (the drops queue of
   `OnSessionsDropped`: a UP's fault window or state loss). That is
   point 5's reason, read as written.
2. **Every other ending waits for the final report, whatever its
   cause**, bounded by the same 10 s, and sends one Stop with the
   member's last counters. A Lost Service ending of a session its
   member still holds is one of them.
3. **Neither the cause nor the store decides it.** The cause says why
   the session ended, not whether its member can report; and a
   frontend may withdraw its entity before the routine runs (the LNS
   frontend does), so the entity's absence does not say the UP lost
   it.

Consequences: a session ended with Lost Service by a frontend has its
Stop up to 10 s later when its member never reports, counted
`stops-from-baseline-bound-passed` as any silent member's is, where it
was immediate. A session withdrawn at a restore because the desired
state lacks its entity waits the same bound. The LAC wave logs 50,000
Stops for 50,000 Starts.

Alternatives considered: keeping the Stop at once and dropping the
one the final report sends (the server would hold a Stop without the
session's last counters, against R-101); comparing the two Stops as
encoded in the RADIUS provider (they are not the same record: the
second carries the counters).

