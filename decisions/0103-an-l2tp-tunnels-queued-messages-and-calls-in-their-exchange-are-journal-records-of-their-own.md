# ADR 0103 - An L2TP tunnel's queued messages and calls in their exchange are journal records of their own

- Status: Accepted
- Date: 2026-12-10
- Deciders: Brandon

## Context

ADR 0070 put an L2TP tunnel's control channel in the journal as one
record: Ns, Nr, the whole unacknowledged queue and every call still in
its exchange, written before a message is sent or acknowledged. That
is what lets a new leader continue an established tunnel.

The record was written whole at every message. research/l2tp-at-scale.md
ran the box as a LAC in tests/55-scale-mlx5, PPPoE subscribers tunnelled
to four LNSs. A burst of 10,000 calls puts 2,500 ICRQs on each tunnel's
queue, since a peer takes a window at a time, and each of the 40,000
messages of the burst then wrote a record that held 2,500 messages and
2,500 calls. No session established and every tunnel was declared
dead: the control plane's CPU was idle, one thread waited on disk, and
each tunnel's sends waited at the journal behind the PPPoE admissions
(73 s of waiting for the journal's lock in ten seconds of the block
profile). A wave of 50,000 wrote 4 GB of journal in about a minute.
With the journal on memory-backed storage 10,000 held in 23 s: the
protocol code was not the limit, the record's size was.

Separately, the L2TP punt policer's default of 500 packets a second
with a burst of 50 policed the LNS's ICRPs in a ramp of 500 sessions a
second. Every policed ICRP cost its tunnel one retransmission
interval, and 10,000 sessions took 230 s.

## Decision

**A tunnel's record keeps Ns, Nr and the tunnel's own state. Each
queued message and each call in its exchange is a journal record of
its own, written once and deleted when it is acknowledged, established
or gone.**

1. Two journal kinds beside `KIND_L2TP_TUNNEL`: `KIND_L2TP_MESSAGE`,
   one control message as sent with its Ns, keyed by the tunnel's
   entity id and the Ns; `KIND_L2TP_CALL`, one call in its exchange
   (what `L2tpTunnelRecord.calls` held one entry of), keyed by the
   tunnel's entity id and the call's subscriber key. Both name their
   tunnel in the body.
2. One write of a tunnel appends, in this order: the deletions of the
   messages the peer has acknowledged, the messages newly queued, the
   calls whose record changed and the deletions of the calls that
   left their exchange, and the tunnel's record last. ADR 0070 point
   2 holds as it was: all of it is appended before the message leaves
   or the acknowledgement does.
3. The journal is one ordered log, so a crash keeps a prefix of a
   write. A message or a call may be there ahead of the tunnel record
   that counts it, never the reverse. A restore reads Ns forward from
   the last message when the messages are ahead of the record.
4. A restore makes each tunnel record whole from its message and call
   records before anything reads it, and everything after that is ADR
   0070 points 5 and 6 unchanged. A message or a call whose tunnel
   has no record is removed: a tunnel's end deletes the tunnel's
   record first.
5. A record of before this ADR holds its queue and calls inside it.
   A restore that meets one writes its messages and calls as their
   own records and the record again without them. The two fields stay
   in the message for that reader; nothing writes them.
6. **L2TP control's punt default is 20,000 packets a second with a
   burst of 2,000** (Brandon, 2026-12-10), the figure of ADR 0101
   point 7 for DHCP and PPPoE discovery. What opens a tunnel is
   bounded before the policer, by bng_l2tp's refusal of an unlisted
   peer and the circuit's setup rate (ADR 0080 point 3).

7. **The control plane's data format is 2** (Brandon, 2026-12-10),
   the first change of it (ADR 0098 point 7). A format 1 journal is
   read as it is and stamped 2; point 5 is the whole of the way
   forward. The way back is built: `osvbng-cp -convert-data-to 1`
   folds every tunnel's messages and calls into its record and stamps
   1, and `osvbng update rollback` stops the control plane and runs
   it, from the release still installed, before the older packages go
   in. A conversion that fails changes no package and starts the
   control plane again.

This supersedes ADR 0070 point 1's "the unacknowledged queue" and
"the calls still in their exchange" as members of the tunnel record.

## Consequences

- A message costs a constant amount of journal whatever the tunnel
  holds. tests/55 on the mlx5 host, the box as LAC: 10,000 tunnelled
  subscribers hold in 19 to 21 s and 50,000 in 68 to 73 s, released
  in 21 s, with 216 MB of journal after 120,000 calls.
- A mass release, which queues one CDN a session, is fixed by the
  same change.
- A call in its exchange costs about ten small records: its ICRQ and
  ICCN each written and deleted, its own record written, changed and
  deleted, and the tunnel's record at each. Compaction drops them.
- An acknowledgement alone still writes nothing, as before: the
  records of what it acknowledged go at the tunnel's next write, and
  a restore that meets them sends those messages again, which the
  peer discards as duplicates, as it did with the record of ADR 0070.
- The tunnel keeps, in memory, which messages and calls the journal
  holds for it, and visits only the calls that may be in an exchange
  at a write, not every call it carries.
- A rollback from the first release with format 2 works on any host,
  L2TP or not, at the cost of a stop of the control plane for the
  conversion; the user plane forwards throughout.
- v1.0.0 has no stamp check and no packages: its control plane, put
  back by image tag under Compose or Kubernetes, opens format 2 data
  as if it were its own. Going back to it, the operator runs
  `osvbng-cp -convert-data-to 1` from the newer image on the stopped
  control plane's data first; the docs and the release notes say so.
- A pair's follower of before does not read the two kinds it is
  shipped, and a takeover by it would resume a tunnel without its
  queue. A pair is updated follower first.
- Found beside it and fixed with it: a rollback that failed was read,
  at the next `rollback`, as an update that had stopped half way, and
  the retry reinstalled the release the host already ran and said it
  had rolled back. A rollback now records which kept bundle it was
  going to.
- A LAC's setup is now bounded by the receive window we advertise (4,
  rfc2661's default) and the peer's pace: bngblaster sends four ICRPs
  a tunnel every 12 ms. That is the next thing to measure.

## Alternatives considered

- **Hold only a window of calls in their exchange a tunnel, the rest
  waiting in memory:** less code, but a call that waits is lost at a
  control plane restart, and a mass release needs the same again for
  its CDNs.
- **Write the record less often:** it breaks ADR 0070 point 2, which
  is what makes a takeover safe.
- **Format 2 with rollback refused, or no new stamp:** the first
  takes rollback from every host for an L2TP matter; the second lets
  an older control plane resume a tunnel without its queue, which is
  what the stamp exists to stop.
- **A faster disk:** the volume grows with the square of the burst;
  memory-backed storage filled at 50,000.
