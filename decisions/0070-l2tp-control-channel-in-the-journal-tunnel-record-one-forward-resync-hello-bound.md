# ADR 0070 - The L2TP control channel lives in the journal: a tunnel record per tunnel, one forward resync after a restore, the peer's timeout as the bound

- Status: Accepted (2026-12-01, Brandon: D2 and D4 of
  research/l2tp.md and Q3, Q12 and Q14 of the grilling for osvbng
  #533, through the question tool, every recommendation taken); point 1's queue and calls as
  members of the tunnel record superseded by ADR 0103 (each a record
  of its own)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0081 (point 1: the Call Serial Number counter is
  one per CP in the journal's metadata, not in the tunnel record;
  our own retransmission cycle is 47 s at the defaults, the 31 s of
  point 8 standing as the peer's earliest); ADR 0084 points 4, 5
  and 11 (point 2: a write that fails ends the tunnel at once with
  nothing sent; point 5: a resumed tunnel runs under the profile
  the tree holds now and holds its secret only when the configured
  sets give one back; point 4: any well formed control datagram
  from the peer resets the Hello timer)
- Issue: vbng #533
- Research: research/l2tp.md, finding 5 and "No-lock-in and
  resilience answers"
- Amends: ADR 0031 point 1 (a record kind), ADR 0055 (what its
  window costs an L2TP tunnel)
- Ledger: L2TP-115, L2TP-119 to L2TP-132, L2TP-138 to L2TP-140,
  L2TP-FO-1 to L2TP-FO-31 (deferred), L2TP-TR-10, L2TP-TR-11

## Context

An established tunnel is not like an established PPPoE session.
Every later control message, a new ICRQ, a CDN, a Hello, an
acknowledgement, needs the current Ns and Nr, and they change with
every control message in either direction (rfc2661 5.8). A CP that
restarts or is taken over without them loses every tunnel and every
subscriber on it, which contradicts ADR 0055's "no flap". rfc4951
exists for this case, needs the peer to implement it, and none of
bngblaster, xl2tpd or accel-ppp does, so it could not be proven on
the rig.

Two facts of the tree bound what "in the journal" can promise. The
journal appends without fsync and group-commits per interval (ADR
0011; internal/journal). ADR 0055 point 3 ships to the follower
asynchronously, and no reply waits for it. So after a host crash or
a takeover the new leader can hold a tunnel record a few messages
behind what the peer saw. With strict sequencing that tunnel dies on
the peer's retransmission timeout: one unshipped message would cost
a tunnel of up to 65535 subscribers, where the same window costs a
PPPoE subscriber one re-establishment.

Hello is a sequenced control message, TR-459 defines no offload for
it, and the CP answers every one (R-43, R-44). v0 drove one channel
from four goroutines with no lock and kept all of it in process
memory (research/l2tp.md, v0 defects 2 to 8).

## Decision

**The l2tp component owns a tunnel record kind in the journal that
holds the control channel's sequence state, written before a message
is sent or acknowledged. A new leader continues every established
tunnel from its record, sends a Hello at once and takes one forward
resynchronisation from the peer's answer. The peer's timeout bounds
a CP outage. rfc4951 is deferred.**

1. **The record.** Kind `l2tp-tunnel`, one per tunnel, owned by the
   l2tp component (ADR 0031 point 1: a new component adds a kind).
   It holds the tunnel's entity id, group, network instance,
   addresses, the peer's port, both tunnel ids, the role, the state
   (established, or the exchange it is in), the authentication
   outcome, the peer's receive window, Ns, Nr, the unacknowledged
   queue as sent, and the Call Serial Number counter. The session
   context of the pipeline core gains an l2tp evidence arm: the
   tunnel, both session ids, the Call Serial Number and the PPP link
   evidence (ADR 0072).
2. **Written before** (ADR 0031 point 2). The record with the new Ns
   and the queued message, before the message is sent. The new Nr
   and the message's effect, before its acknowledgement is sent,
   piggybacked or ZLB. The record, before the L2tpTunnel entity is
   applied and before an SCCRQ or SCCRP leaves. The deletion, after
   the retransmission cycle that follows a StopCCN (L2TP-128). A
   retransmission, a ZLB and a discarded out of order message write
   nothing: none moves Ns or Nr (L2TP-122).
3. **One owner.** One goroutine per tunnel owns its record and its
   channel; nothing is shared (rfc2661 7.3).
4. **Hello.** Sent after the profile's interval with no control
   message received from the peer (L2TP-139; default 60 s).
   rfc2661 5.5 lets data count as liveness (L2TP-115); we do not
   use it, so no UP reports data activity per tunnel and the
   contract carries no such report. The cost is one Hello and one
   write per tunnel per interval on an idle control channel.
5. **Restore.** An established tunnel resumes from its record with
   its Ns, Nr and queue, and its timers are re-armed. A tunnel still
   in SCCRQ, SCCRP or SCCCN, and a session still in ICRQ, ICRP or
   ICCN, is withdrawn, never resumed, as the PPPoE precedent
   withdraws an LCP in flight. One StopCCN or CDN is sent when the
   record holds the peer's id, nothing otherwise, and the entity is
   deleted.
6. **One forward resynchronisation.** At a restore the leader sends
   a Hello on every established tunnel at once. If its Ns is stale
   the peer treats it as a duplicate and must acknowledge it
   (L2TP-121), and that acknowledgement carries the peer's Ns and
   Nr. From the first message the peer sends after the restore, and
   only from the tunnel's own peer address, port and tunnel id, the
   tunnel moves forward once: our Ns to the peer's Nr when that is
   greater, dropping from the queue what the peer has acknowledged,
   and our Nr to the peer's Ns when that is greater. "Greater" is
   rfc2661 5.8's ordering (L2TP-120). The right ends with that
   message or with one retransmission cycle, the record says it was
   used, and the channel is strict again. A peer that does not
   answer is cleared by retransmission exhaustion as always
   (L2TP-127). This goes beyond rfc2661, which has no restart of one
   end; it is what rfc4951 3.2 does with the peer's consent, done
   here without it, documented as an extension.
7. **What the window still costs.** The messages lost between the
   record and the peer's view are not recovered. A message that
   names a session we do not hold is answered with a CDN. A session
   whose CDN was lost stays until its PPP echo fails (LNS) or its
   client gives up (LAC). A StopCCN lost means the peer is gone and
   the Hello's retransmission clears the tunnel. A session admitted
   inside the window re-establishes, as ADR 0055 already records
   for every protocol.
8. **The bound of a CP outage** (D4). No Ns or Nr lives on a UP. If
   no leader acknowledges within the peer's retransmission cycle
   after its Hello, about 31 s at the recommended timers, the peer
   clears the tunnel and every session on it. ADR 0055's takeover
   must fit inside that, the Hello of point 6 is the leader's first
   act for a tunnel, and the takeover suite measures it. A CP outage
   longer than the bound ends L2TP subscribers where PPPoE and IPoE
   subscribers stay up. This is a stated limit of the feature.
9. **rfc4951 deferred.** We send no Failover Capability AVP. The
   L2TP-FO rows carry the reopening condition: a peer that
   advertises the AVP and an operator who needs recovery beyond the
   journal.

### The five questions

- A second access protocol: the record kind and the evidence arm are
  the l2tp component's; another protocol with a sequenced channel
  adds its own kind.
- A second transport: the record holds addresses and an instance,
  nothing of the underlay.
- A non-VPP UP: nothing here reaches a UP. Dropping the activity
  report removes the one thing it would have had to implement.
- Hardcoded policy: the Hello interval and the retransmission timers
  are profile leaves with the protocol's recommended defaults; the
  resync is a fixed rule of the component, not a knob.
- Backup here, active elsewhere: a UP switchover touches none of
  this state. A CP takeover is points 5 to 8.

## Consequences

- One journal write per control message in each direction: about
  four per session setup beside the pipeline's two, one per Hello.
- The journal proto gains the record kind and the evidence arm, and
  replay gains one case.
- A tunnel survives a takeover with any peer, at the cost of a
  documented extension the unit tests must prove against a peer
  model: a stale Ns, a stale Nr, both, and a peer that never
  answers.
- The stale session of point 7 can outlive the takeover by an echo
  cycle. It is recorded, not hidden.
- L2TP is the one access whose subscribers a long CP outage ends.

## Alternatives considered

- **rfc4951 alone:** no peer on the rig implements it.
- **Drop every tunnel at a takeover:** breaks ADR 0055's no flap.
- **Ns and Nr in Redis:** ADR 0031 point 3 admits no state whose
  loss ends sessions.
- **Ship before send:** exact state, but a round trip per message, a
  stance for a follower that is down or catching up, and no cover
  for the fsync window on one CP.
- **Accept the window's loss:** least machinery; one message can
  cost a whole tunnel.
- **A Hello responder on the UP:** needs Ns and Nr on the UP and
  contradicts "the CP runs the control channel".
- **A per-tunnel data activity report:** saves one Hello per
  interval on a busy tunnel for a report every UP must implement.
