# ADR 0010 - SCi/CPRi wire details: channels, backpressure, association lifecycle

- Status: Accepted; amended by ADR 0026 (the UP holds course while the
  CP is unreachable for the fault window, not indefinitely); the
  Apply window as built in the amendment below (vbng #279); one flush
  per group of live batches in the second amendment (vbng #287); one
  punt queue on the UP in the third (vbng #301); a window of 32
  batches in the fourth (vbng #304); the flush beside the agent's
  loop in the fifth (vbng #350)
- Date: 2026-08-08
- Deciders: Brandon

## Context

ADR 0006 fixed the roles (SCi = protobuf desired-state contract, CPRi =
punt/inject stream) and the contract v0/v0.1 fixed message shapes, but
deferred the mechanics: connection topology, flow control, association
lifecycle and takeover, and behavior during CP unreachability (a
first-class requirement per ADR 0003).

## Decision

- **Transport: gRPC over mTLS, UP dials out.** The agent's client
  certificate is the node identity issued at enrollment
  (up-node-lifecycle); the CP verifies the cert-to-logical-UP binding
  before Welcome. Dial-out matches the ZTP posture and needs no inbound
  reachability to nodes.
- **SCi and CPRi use separate TCP connections.** HTTP/2 streams on one
  connection share TCP flow control, so a punt burst could head-of-line
  block state programming at the transport layer; two gRPC channels
  (StateControlService.Associate, ControlPacketRedirectService.Stream)
  make the independence real, per (shard, logical UP).
- **Association lifecycle and takeover.** Hello carries the UP's last
  applied generation and last association epoch; Welcome assigns a new
  monotonic epoch per (shard, logical UP). The UP abandons any stream
  with a lower epoch, which preserves the single-writer invariant
  across CP instance failover without distributed locking. The CP
  chooses generation-resume or mark-and-sweep from
  Hello.applied_generation.
- **Heartbeats.** Application-level Heartbeat both directions, default
  1s, association declared down after 3 missed (both configurable);
  gRPC transport keepalive tuned below that. Heartbeat loss on SCi does
  not touch the dataplane.
- **CP unreachable: the UP holds course.** Forwarding continues,
  offloaded behaviors (ARP/ND responder, RA, LCP echoes, quotas)
  continue, sessions are neither created nor destroyed. SessionEvents
  and final stats reports buffer in a bounded queue (drop-oldest with a
  drop counter surfaced in gNMI); reassociation reconciles state and
  flushes the buffer. New subscribers cannot come online while the CP
  is away, which is inherent to CUPS, not a defect.
- **Apply flow control.** An Apply message carries at most 1000
  entities or 1 MiB, whichever first. The CP keeps at most 4 unacked
  Apply batches in flight per association (SyncAck is the ack); this
  application-level watermark, not gRPC flow control, is the pacing
  mechanism, so a slow UP degrades programming latency without
  unbounded CP memory.
- **CPRi discipline.** Punt volume is bounded UP-side by the desired
  -state punt policers first; the agent adds a bounded drop-oldest
  queue with counters in both directions. Dropped control frames are
  safe by construction: every CPRi protocol (DHCP, PPPoE discovery,
  PPP, L2TP) retransmits.
- **Audit cadence.** Digest audit runs periodically (default 5
  minutes) and on demand; mismatch scopes a dump-and-diff to the
  disagreeing entity type.
- **Versioning.** contract_version exchanged in Hello/Welcome;
  incompatible major = association refused with a terminal error the
  agent logs and retries with backoff (operator intervention expected).

## Consequences

- Wire fields this ADR required (association_epoch in Hello/Welcome)
  are in contract v0.1; the rest is behavioral and lands in the CP and
  agent implementations.
- Buffer sizes, timers and watermarks are configuration with the
  defaults above, so scale tuning never needs a contract change.
- The bounded-buffer stance means accounting can lose interim reports
  under prolonged CP outage (final reports are regenerated from live
  counters at reassociation, so totals survive); acceptable, and the
  drop counters make it observable.

## Alternatives considered

- **One connection, two streams:** simpler socket accounting; rejected
  for transport-level head-of-line coupling between punt bursts and
  state programming.
- **CP dials UP:** rejected; inverts the ZTP/enrollment posture and
  requires inbound reachability to every node.
- **Unbounded event buffering during CP outage:** rejected; a long
  outage would turn the agent into a memory bomb that falls over at
  the worst moment, and protocols already tolerate loss.

## Amendment (2026-10-27, vbng #279): the Apply window as built

The flow control above was never built: the CP put live batches in a
64-deep channel per association and dropped on full, and the agent
made each entity durable with its own fsync. #279's storm (4000
dual-stack IPoE sessions at 1000/s, one UP) found the result: the
agent applied about 135 entities/s, the channel dropped, the audit
found the holes and resynced, and the association looped through
full syncs. Built as written, with what the text left open decided
(Brandon, 2026-10-27, the recommendation taken):

1. Every live Apply the agent handles is acknowledged with a SyncAck
   carrying its generation, after the batch's statuses. The first
   SyncAck of an association acknowledges the full sync; the stream
   is ordered, so the CP tells them apart by position.
2. The CP queues an association's live Applies and sends at most 4
   unacknowledged batches of at most 1000 entities. Consecutive
   Applies merge into one batch while the merge leaves what applying
   them in turn would: the agent applies an Apply's upserts before
   its deletions, so an Apply with upserts never joins a batch that
   already deletes. A larger Apply is split, its upserts first. The
   full sync goes in batches of the same size.
3. The queue is bounded at 64 batches' worth (64,000 entities). A UP
   that far behind has its association ended and comes back for a
   full sync, which carries everything the queue held; nothing is
   dropped silently. The window, the batch and the bound are
   constants for now, not configuration.
4. The agent stages a batch's mirror writes and deletions and makes
   them durable with one fsync before any status or ack of the batch
   leaves (UPS-5 holds: durable before acknowledged).
5. The 1 MiB cap is not enforced: a batch of 1000 session entities is
   a few hundred kilobytes, well inside gRPC's 4 MiB default.

Found by the storm on the window's branch and decided with it:

6. A digest audit is judged only when nothing for that UP is queued
   or unacknowledged. The agent answers the request in stream order,
   so with batches in the window its mirror is behind by the window,
   not drifted; judged anyway, the audit resynced a UP five times in
   one wave. A deferred audit waits for the next tick.
7. Each UP's punts are handled on a fixed set of CP workers chosen by
   the frame's source MAC, not inline on the CPRi stream's receive
   goroutine (pipeline.PuntWorkers, 32 workers of 256 frames, full
   drops and counts per the CPRi discipline above). One client's
   frames keep their order; the per-key lock does the rest. Inline,
   setup was capped at the inverse of one exchange's latency.

design/cp-performance-and-logging.md "Audit of 2026-10-27" has the
storm's numbers before and after.

## Amendment (2026-10-29, vbng #287): one flush per group of live batches

tests/19's release wave left the dataplane at about 350 sessions a
second: 2622 of 4000 still programmed a second after the stop at 1000
a second, 1987 of 8000 twenty seconds after it at 3000. An execution
trace of the agent over the release showed its loop 7.0 of 8 seconds
in two synced Pebble writes per live batch (point 4's flush, then the
applied generation written with its own fsync) and 0.6 seconds in
VPP calls. The batches were small because a dual-stack release is a
narrow (an upsert without the IPv4 family) then a deletion, and point
2 never merges an upsert behind a deletion, so a batch held about two
entities. Decided (Brandon, 2026-10-29, through the question tool,
the recommendation taken):

8. The agent answers the live batches already waiting together: it
   reads up to 8 CP messages ahead, takes every consecutive live
   Apply among them, applies each in turn, stages the applied
   generation with them, and makes all of it durable with one flush.
   Then each batch's statuses and its SyncAck leave in order, and one
   StatusReport follows the group. Point 4 holds per batch (durable
   before acknowledged); only the fsync is shared. A message read that
   is not a live Apply is handled next, in order. A full sync keeps
   one flush per batch.
9. The VPP calls stay one serial round trip per entity. The issue
   proposed pipelining them over govpp's async stream (v0's ADR
   0008); the trace put them under a seventh of the agent's time
   after point 8 at 3000 a second, so that machinery waits until a
   trace shows VPP as the bound. The window stays 4 batches.

With point 8 the release at 1000 a second is gone 2 s after the stop
and the reconnect wave runs at the cold wave's rate at 1000 and at
3000 a second; design/cp-performance-and-logging.md "Storm record"
has the tables.

## Amendment (2026-10-30, vbng #301): one punt queue on the UP

The CPRi discipline above was built as two queues in series on the UP:
the VPP driver's channel (256 frames), which shed the NEWEST frame when
full, then the CPRi client's drop-oldest queue (256), fed by a
forwarding goroutine. Neither drop counter was read anywhere, so "drop
counters surfaced" did not hold on the UP. tests/19 at 3000 a second
with the punt policers raised (8000 dual-stack IPoE sessions) found
the cost: the stream waits on the CP for tens of milliseconds at a
time while the UP sits at a tenth of a core, the queues filled, and
DHCPv4 RELEASEs were shed with the rest (VPP punted against the CP's
`dhcpv4-releases`, six waves on a quiet box: 24, 143, 123, 66, 37 and
0 lost on the UP). A RELEASE is sent once (rfc2131 4.4.6), so each
lost one held a session until its lease ended. Decided (Brandon,
2026-10-30, through the question tool, the recommendation taken):

10. The driver's punt channel is the UP's one punt queue. Full sheds
    the OLDEST frame, as this ADR always said, counted and logged
    through the sampler. The CPRi client reads the channel directly;
    its own queue and the agent's forwarder are gone.
11. The default bound is bng_punt's punt ring, 4096 frames (at most
    8 MB of 2 KB slots), the `punt-queue` driver setting. The same
    six waves on the change shed nothing, the queue's high-water mark
    327 to 463.
12. The UP's punt counters are a dataplane show, `punt` on the
    osvbng-show origin (`RoutingShowQuery.KIND_PUNT`, ADR 0044 point
    5's shape): punted, shed, the queue's depth, bound and high-water
    mark, and the driver's translate, backup and inject counters.
    bng_punt's own counters in the `errors` show say what reached the
    ring; this says what left it.

The same storm found the last RELEASEs lost before VPP's session node:
bng_srg's ND node freed an RS a second time when its handoff queue was
full, and the double-owned buffer corrupted received frames (osvbng-vpp
#23). design/cp-performance-and-logging.md "Storm record" has the
tables.

## Amendment (2026-10-31, vbng #304): a window of 32 batches

With every RELEASE reaching the CP (#301), tests/19's release bound
still failed on main about one run in three on a loaded box. An
execution trace of the agent over the 3000 a second release found 873
mirror flushes at 7.8 ms each (6.8 s), each covering the whole window
of 4 batches, about 18 entities, and the loop idle about 3 s waiting
for the window to refill. That drained about 1000 sessions a second,
the rate bngblaster released at, so any fsync slowed by the box left
sessions programmed: on a quiet box main still held up to 2830 at the
stop. Decided (Brandon, 2026-10-31, through the question tool, the
recommendation taken):

13. The window is 32 batches and the agent reads 64 messages ahead.
    Point 8 already answers every live batch waiting with one flush,
    so a slow disk now grows the group rather than the backlog. The
    batch, the merge rule of point 2 and the queue bound of point 3
    are unchanged, and so is the ordering guarantee: a batch still
    leaves what applying its Applies one by one would, and a group
    applies its batches in turn. Point 9's window of 4 is superseded.

The wider window exposed a gap the slow drain had hidden: the narrow
of a dual-stack release was a delete and an add in the driver, and a
DHCPv4 RELEASE arriving between them was dropped by bng_ipoe's
anti-spoof filter (3 of 40 waves). ADR 0047 closes it with the
session add as an upsert. design/cp-performance-and-logging.md "Storm
record" has the tables.

## Amendment (2026-11-08, vbng #350): the flush runs beside the loop

tests/02's Redis Outage failed once in three full lab runs with every
flow of the re-admitted session late by more than a second. Looped
with its logs kept, the case passed 15 of 15 on a quiet box, but run
11 showed the client bound 195 ms before its old session's deletion
reached the UP. When Redis returns, the CP drains the punts queued
during the outage in one burst: the old run's RELEASE narrows the
session, the next frames end it and admit it again, and the client is
ACKed at the commit (ADR 0033 point 4). The UP applied the narrow,
then ran point 8's flush inside its stream loop, and the deletion and
the new session, already read, waited for the disk. With the root
disk loaded by a writer the wait was 5 s and all six flows were
violated. Decided (Brandon, 2026-11-08, through the question tool,
the recommendation taken):

14. The agent programs a live batch into the dataplane the moment it
    reads it. One mirror flush runs beside the loop at a time; the
    batches applied while it runs wait together for the next one.
    Each batch's statuses and SyncAck still leave only after the
    flush that covers it, in order, then one StatusReport (point 4,
    UPS-5). A flush makes durable every write staged before it is
    called, and Pebble publishes a later unsynced write without
    waiting for an earlier sync, so staging during a flush is safe
    and does not block. Anything the loop sends that is owed after
    the acks (a full sync, a retry's statuses, an audit over the
    mirror, a report) first waits for the flushes in flight; stats,
    session events and routing shows do not.

With point 14 the same loaded box passed the case 5 of 5 with the
first packet of every flow received, and the quiet box 10 of 10. The
reply still does not wait for the install (ADR 0033 point 4); the
premise that the two are milliseconds apart on one node now holds
whatever the disk does.

## Amendment (2026-12-10): the CP's send queue is the egress ring's depth, and counted

The other direction of the amendment of 2026-10-30. The CP queued the
frames it writes for a UP behind that UP's stream in 256 slots, shed
the oldest when they were full, and nothing read the count, so
"counters in both directions" did not hold on the CP. tests/55 with
50,000 subscribers inside a VXLAN terminator at 5,000 a second found
the cost (research/vxlan-at-scale.md M5 to M8): 466 to 2,771 frames
shed a wave, a CHAP Success and the two NCP requests behind it lost
together and the subscriber left to its 10 s retry, with the agent at
half a CPU and the CP at a quarter of the box. The queue overflowed on
the bursts of 32 punt workers, not on a slow sender. Within this ADR's
discipline, so not a new decision:

15. The CP's send queue toward a UP is bng_punt's default egress ring,
    4,096 frames: the CP holds as many as the dataplane takes in one
    go, as point 11 has the UP hold the punt ring's. Full still sheds
    the oldest. Five waves on the change shed nothing, and a clear of
    25,000 PPPoE sessions at once reached every client.
16. What is shed is counted over the server's life, past the end of
    the stream that shed it, and read as the reason "frame to the user
    plane dropped: send queue full" of subscriber-management/drops.

Found by the relay wave of the same suite and decided the same day
(Brandon, 2026-12-10, through the question tool, the recommendation
taken; research/dhcp-relay-at-scale.md M1 and M2):

17. A frame redirected from the core side (ADR 0039 point 2) is
    queued on the worker the hash of its whole payload names, not on
    its Ethernet source's as point 7 has every punt. The source of
    such a frame is the next hop's MAC, one address for every reply of
    every server, so they shared one worker and its share of one
    queue: 1,000 relayed subscribers came up at 44 a second with
    about 3,000 replies shed. Two replies for one client may now run
    on two workers; the per-subscriber lock serializes them, and a
    server's replies to one client follow each other by cause. Naming
    the client in the frontend (chaddr, the DHCPv6 peer address) would
    keep point 7's order strictly, for a parse on the stream's receive
    goroutine and a method on every frontend; not chosen.
18. So a frontend that handles a frame from the core side reads what
    it acts on as the subscriber key's one holder. The relay read its
    transaction record ahead of the lock, for the key, and acted on
    that copy; with two servers answering one request on two workers
    the later reply wrote the record without the earlier one's offer
    (tests/14, 12 of 38 failed on point 17 alone). It reads the record
    again under the lock.
