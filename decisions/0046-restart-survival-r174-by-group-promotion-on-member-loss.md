# ADR 0046 - Restart survival: R-174 by group membership, promotion on member loss, R-173 deletes the groups, counter resets by dataplane epoch

- Status: Accepted (2026-10-27, Brandon: grilled in eight questions,
  every recommendation taken)
- Date: 2026-10-27
- Deciders: Brandon
- Issue: vbng #270
- Amends: ADR 0026 (points 2 to 4), ADR 0033 (points 6 and 7)

## Context

Phase 1 step 9 closes on restart survival: a CP restart, one UP
restarting inside its group, and both. research/restart-survival.md
read TR-459 4.4, 4.5.47 and 6.3 (R-171 to R-175), the DHCP, PPP,
PPPoE and RADIUS texts, ADRs 0010, 0011, 0021, 0022, 0026, 0031 and
0033, Restore and the UP's adoption, and v0's suites 15 and 32 with
20 defects in v0's restore and HA paths. Four things in osvbng at
fc752d7 fall short of the specification or of our own ADRs.

1. **R-174 is applied to the whole shard.** `dropUpSessions`
   (internal/cp/server.go) deletes every session-class entity of the
   shard-wide state when one UP's state epoch changes or its fault
   window passes. Sessions are shard-wide since ADR 0028, so one
   member losing its mirror ends every subscriber of the group,
   including those the healthy member is forwarding. R-174 says the
   CP MUST retain resilient SGRPs and their sessions and MUST switch
   the active ones over; only non-resilient sessions on that UP are
   deleted. The code comment still says "once the Srg entity exists",
   which it has since step 2.
2. **A dead active member is never switched away from.** The
   Promoter acts on a reported port down only (ADR 0038 point 9).
   When the active member dies outright, its association ends and
   nothing moves the group: SRG-18 (4.4.5 trigger 9) is open, and
   4.4.5 trigger 2, "failure of an entire DBNG-UP", is not handled at
   all. Its subscribers are down until an operator acts or the fault
   window passes, and at the fault window point 1 then drops them.
3. **R-173 is half done.** ADR 0026 point 2 deletes the sessions on
   CP state loss or the CP fault window and deferred "all the SGRPs
   and IP prefixes ... withdraw promptly the routing advertisements"
   to the steps that brought them. Steps 2 and 8 landed; the UP
   still advertises its pools after deleting the sessions behind
   them.
4. **A counter reset the CP did not see is not folded.** ADR 0033
   point 7 detects a reset by a report lower than the member's base
   or its previous report. The previous report is in memory only, so
   after a CP restart that coincided with a VPP restart on the
   active member the reset goes unnoticed and every later total
   lacks that member's pre-reset forwarding. v0 had the same class
   of defect (its regress check was dead code, D1). The heuristic
   also misses a reset whose new counters overtake the old within
   one push.

Two smaller findings ride with these: after a CP restart each
session's next interim is scheduled a full interval from the restore,
so one interim can be up to an interval late (rfc2869 2.1); and
ADR 0011's lease takeover and journal shipping (RS-4) do not exist,
while phase 1's exit is one CP on one node.

## Decision

**R-174 deletes only what is not resilient, a group with two or more
members is resilient, the CP promotes away from an active member whose
association is lost, the UP deletes its groups with its sessions under
R-173, and a counter reset is known by the reporting UP's dataplane
epoch.**

1. **Resilient means a group with at least two members** (R-174).
   On a UP's state epoch change or its fault window, the CP deletes,
   through the journal and the one routine with Lost Service and the
   Accounting Stop (R-100, R-101), the sessions placed on that UP
   whose circuit is in no resilience group or in a group of one
   member. Sessions of a group with two or more members are retained
   in the journal and on every other member. A member that comes
   back with a new state epoch is rebuilt by its full sync like any
   new member (TR-459 is silent on a member rejoining). The routine's ending is the same as every other path
   (RS-12); there is no HA path.
2. **Promotion on member loss** (4.4.5 triggers 2 and 9, R-174, SRG-18).
   A new resilience group leaf, `promote-on-member-loss`, boolean,
   default true, the sibling of `promote-on-port-down`. When the
   active member's SCi association is declared down (ADR 0010: three
   missed heartbeats) and another member of the group is associated
   with its ports in the group reported up, the access component
   commits `active-member` to that member with a message naming the
   trigger, as an operator would: a configuration generation, the
   4.5.47.2 switchover rendered from it, journaled, and never
   reverted when the old member returns (4.5.47.2 leaves reversion
   to the implementation). A member that has not associated since
   this CP started is not lost: nothing is promoted while the members
   re-associate after a CP restart. Independently of the leaf, a new
   state epoch from the active member or its fault window runs the
   same promotion, because R-174 makes that switchover a MUST. Under
   `track-logical-port` the members decide and the CP stays out, as
   for port down.
3. **R-173 deletes the groups too** (amends ADR 0026 point 2). On CP
   state loss or the CP fault window the UP deletes every Srg entity
   from the dataplane and the mirror with its sessions; deleting the
   group withdraws its prefixes, which is what R-173's "withdraw
   promptly" asks. Configuration entities (ports, VRFs, circuits,
   core interfaces) stay, as ADR 0026 decided. On CP state loss the
   Welcome's full sync re-creates the groups at once; after the fault
   window they return with the CP.
4. **Counter resets by dataplane epoch** (amends ADR 0033 point 7).
   SessionStatsReport gains the UP's dataplane epoch (an additive
   field; the agent knows it, ADR 0022 point 2). The session context
   records the contributing member's dataplane epoch beside its base.
   A report from the contributor under a different epoch is a reset:
   what the member contributed before it is folded and it counts from
   zero again. Without a previous report in memory (the CP restarted
   too), the fold takes the member's counters at the last acknowledged
   interim from the record itself (floor less baseline plus base), so
   the only forwarding lost is what passed between that interim and
   the reset while the CP was down. The lower-than-previous check
   stays for a UP that reports no epoch. No extra journal write.
5. **The interim cadence holds across a CP restart** (amends ADR 0033
   point 6). The context records `last_interim_at` in the rewrite that
   already follows each acknowledged interim. Restore schedules the
   next interim at that instant plus the interval; one already
   overdue goes out at a uniform offset within the first 10 percent
   of the interval, so a restart never bursts every session's interim
   at once (rfc2869 2.1's fudge factor).
6. **Phase 1 closes on cold standby for the CP** (R-123 MUST). One CP,
   its journal on its own volume; a process restart or a reschedule
   with the volume replays the journal and re-associates (ADR 0011,
   ADR 0026). Lease takeover, journal shipping and a follower (RS-4,
   R-125 SHOULD, R-127 MAY) get their own research issue, queued at
   M2 ahead of the first chart with two CP replicas.
7. **Positions recorded as they stand**: the PPPoE AC-Cookie key stays
   process-local (a PADR in flight across a CP restart costs one PADI);
   the idle watermark resets at a CP restart (ADR 0033 point 9);
   Accounting-On only at a new CP state epoch (ADR 0033 point 8); the
   DAS duplicate cache is lost at a restart (ADR 0045); the deletion of
   non-resilient sessions is immediate at a new UP state epoch and at
   the window for a fault (R-174's note leaves the timing to the
   implementation).
8. **The exit is one suite on the two-UP group**,
   tests/19-restart-survival, with v0 15-ha-failover-pppoe and
   32-ipoe-opdb-restore as the yardstick: IPoE and PPPoE dual stack
   from bngblaster with RADIUS accounting, one CoA'd session and one
   ungrouped circuit, through a CP restart, an agent kill and a VPP
   kill on the active member, a VPP kill on the backup, a wiped mirror
   on the backup and on the active, the active member stopped, and the
   CP down with a VPP kill on the active. Every case asserts no session
   flapped, no second Start and no Accounting-On in the server's
   detail, monotonic interims, and a final Stop covering every member.

## Consequences

- The CP's R-174 path needs the group of each placed session, which
  the session context already carries (`resilience_group`). `dropUpSessions` becomes a split by group size, and the
  resilient half becomes a promotion when the lost member was active.
- osvbng-access gains `promote-on-member-loss` (a revision, hitless).
  The Promoter gains a second trigger on the association's end, which
  bus/topics.go already publishes as a nil report.
- The contract gains `dataplane_epoch` on SessionStatsReport (additive,
  proto-breaking clean) and the journal's SessionContext gains the
  contributor's epoch and `last_interim_at`; a context written before
  has neither and falls back to today's behaviour.
- The partition case is a known cost of point 2: a CP cut off from a
  live active member while the access and core still reach it gives
  two active members until that member's own fault window (R-173)
  deletes its groups. Operators with access-side signalling choose
  `track-logical-port`; operators who prefer an outage to the overlap
  clear the leaf.
- UPS-2 reopens against the new test for point 3; SRG-18 closes with
  point 2.
- RS-4 stays open, deliberately, with its own issue.

## Alternatives considered

- **Any group is resilient, even one member:** its sessions would wait
  in the journal for a UP that may never return; rejected.
- **Switch only at the fault window or a new state epoch (R-174
  literally):** up to fifteen minutes of outage for a crashed active;
  rejected.
- **Reuse `promote-on-port-down` for member loss:** an operator could
  not enable one trigger without the other; rejected.
- **The UP demotes itself on association loss:** a CP restart would
  demote every member at once, an outage the journal exists to
  prevent; rejected.
- **Journal every stats report:** exact folds at one write per session
  per push; rejected for the epoch, which is exact for every reset and
  free.
- **Keep the reset heuristic:** reproduces v0's D1 in the both-down
  case; rejected.
- **Withdraw prefixes but keep the groups under R-173:** a recorded
  deviation without a need; rejected.
- **Lease takeover in phase 1:** machinery no single-node deployment
  exercises; deferred to its own issue.
- **Restart cases spread over suites 03, 10 and 13:** no single proof
  of v0 15 and 32; rejected for one suite.

## Amendment (2026-10-27, #272): when an association is declared down

Point 2 leans on ADR 0010's heartbeat, which the CP never sent: a
powered-off UP's stream lingered until TCP gave up. Brandon decided,
all three recommendations taken:

1. The CP sends the ADR 0010 heartbeat (`-sci-heartbeat-interval`,
   default 1 s) and ends an association with nothing from the UP for
   `-sci-heartbeat-misses` intervals (default 3); any UP message
   counts. Enforcement starts at the first SyncAck, so a long full
   sync never trips it.
2. An association ended by missed heartbeats is a lost member at
   once. One ended otherwise (an agent restart, a stream error, the
   CP's audit resync) is lost only if the UP has not re-associated
   within the declaration time; an audit resync never promotes.
3. R-174's split reads a session's group from the server's own
   entities (the session's circuit, that circuit's parent on the UP,
   the UP's Srg holding the parent, the members holding that Srg),
   synchronously before a returning UP's full sync, rather than from
   the session context's `resilience_group` over the bus.

design/access-handover-and-srg.md "Member loss and R-174" maps it.

Found in the lab the same day (vbng #272, tests/14 on a loaded box),
and fixed in the same PR:

4. The UP sends its own heartbeat at the interval the Welcome names
   (`Welcome.heartbeat_interval_ms`, an additive contract field), from
   beside the loop that applies the CP's batches, and no longer echoes
   the CP's. An echo from that loop waited behind a 5 s apply (a
   synced mirror write) and both UPs were declared down. The interval
   comes from the CP so the two never disagree on the declaration
   time.
5. The CP counts silence only while its receive loop waits on the UP,
   and the SCi server holds no lock across journal I/O
   (design/cp-performance-and-logging.md rule 2): a 10 s fsync under
   the server's lock had stalled every punt and both receive loops.

## Amendment (2026-10-29, #275): what the exit suite found

tests/20-restart-survival (point 8) ran the eight cases on the
two-UP group and found the following, each fixed in vbng #294 with a
unit test that fails without it. Brandon chose to record them here
(2026-10-29).

6. **The announce after a VPP restart (RSV-14).** The restore creates
   a group before its circuits and sessions are back (a circuit waits
   for its unnumbered loopback, a session for its circuit), so the
   announce the driver sends at the group's activation had nothing to
   announce for. Once the restore of a new dataplane life has finished,
   the agent announces every group it holds active, as at an
   activation (ADR 0037).
7. **Counter resets, point 4 completed.** The contributor's reset is
   folded at its first report from the new life whatever its role: a
   member wiped as the group moved away reported first as a backup, or
   answered the fold's query, from its new life, and that report
   replaced the old-life report the fold needed. A report below the
   previous one is a reset under the same epoch as well, since a wiped
   mirror counts its dataplane lives from one again and a dataplane
   that reinstalls a session restarts its counters inside one life.
   With no previous report in memory (the CP restarted), the record's
   mark at the last acknowledged interim stands for it. Undetected, a
   reset held the total at the floor until the new counters overtook
   it.
8. **A report before a session change.** Both VPP plugins apply a
   change to a session (a CoA's MSS clamp, a family joining) as a
   delete and an add, which restarts its counters. The agent sends the
   session's counters just before it applies a change it holds (an
   entity hash on the session's stats clock tells a change from a
   re-assert), on the stream loop that sends every report, so the fold
   starts from the exact count. No contract change.
9. **The sweep keeps an asserted entity.** A member booting with its
   mirror took the CP's full sync before its VPP was attached; the
   entities the dataplane refused for now were kept pending but not
   marked seen, so the sweep deleted them from the mirror. An entity
   the sync asserted is seen whether or not its apply succeeded.
10. **Known edge, deferred to M2 (Brandon, 2026-10-29).** A member the
   CP promoted away from, booting from its mirror while the CP is also
   down, restores its groups active and announces them: two active
   members until the CP returns. With the CP up its sync reaches the
   booting member before its VPP does, as the suite shows. Booting
   backup until the CP confirms would cost a lone surviving member
   with the CP down, so the choice waits for M2 beside point 2's
   partition cost.

The lab's FRR core gained 3/9 s BGP timers to the members, the lab's
stand-in for BFD: a stopped member's next hop resolved through the
container's management default route, so its last path stayed best
until the 180 s hold timer.

## Amendment (2026-12-13, osvbng #638): a member absent after the CP's start

Point 2 and the amendment of 2026-10-27 declare a member lost when
its association ends. A CP that has just started holds no
association, so a member that never comes back to it has nothing to
end, and "nothing is promoted while members re-associate after a CP
start" left one case with no answer short of the fault window: the
member that died together with the CP that led. A compact pair that
loses the box holding both the leading CP and a group's active member
is exactly that. tests/60-acceptance ACC-11 powered that box off: the
other CP led 19 s later, its own UP was associated and ready, and the
group stayed on the dead member until the
fifteen minutes of `-up-fault-window`. Brandon decided, the
recommendation taken:

11. **A UP the journal last saw that has not associated within a hold
    of the CP's start is a lost member, by reason association.** The
    hold is the agent's reconnect cap (4 s: how late a live agent's
    dial may find a CP that is listening again) plus the declaration
    time (heartbeat interval times misses, 3 s by default), counted
    from the start of the CP's watch of its UPs, and has no setting of
    its own. It applies to every start on a journal, a restart and a
    takeover alike, and to every UP in the journal's last-seen
    metadata, which the leader ships. The loss is point 2's:
    `promote-on-member-loss` governs it, the promotion needs a member
    that is ready (ADR 0066) and is owed until one is, and nothing
    reverts. A UP that associated and ended inside the hold is judged
    by that ending. The fault window and R-174 are unchanged.

Considered and not taken: the hold as a flag of its own (one more
timing for an operator to keep consistent with two that already
define it); leaving it to the fault window (fifteen minutes of
outage for a failure the pair exists to survive); the backup member
taking the group by itself when it loses the CP and hears nothing of
the active member (two active members on a partition, point 10's
edge made the rule).

Cost: a live member slower than the hold to find the new CP, with
another member already ready, loses its groups to that member, one
switchover that the old rule would not have made. Both members slow
is no change: nobody is ready, the promotion is owed, and the first
member to report ready takes the group while the other is still
absent.

Found on the same run and fixed first (osvbng #639): the agent never
left a CP whose host had lost power, because its connections carried
no transport keepalive (ADR 0010, Heartbeats), so the surviving UP
did not associate with the CP on its own box at all.
