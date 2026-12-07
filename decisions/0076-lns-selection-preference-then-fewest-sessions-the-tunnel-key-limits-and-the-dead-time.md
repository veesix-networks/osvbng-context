# ADR 0076 - LNS selection: preference, then fewest sessions, the tunnel key, limits and the dead time

- Status: Accepted (2026-12-01, Brandon: D8 of research/l2tp.md and
  Q9 to Q15, Q17 and Q27 of the grilling for vbng #539, through the
  question tool, every recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0081 point 1 (Context, point 5 and Consequences:
  the count is retransmissions sent, 47 s at the defaults and 7 s
  for a count of 2); ADR 0084 points 3, 6 and 11 (point 7: the one
  candidate is tried once per session and the set is then
  exhausted; point 4: the tunnel limit per peer counts the tunnels
  to one LNS address in one network instance; point 6: a dead peer
  that answers a last-resort try stays listed for its dead time)
- Issue: vbng #539
- Research: research/l2tp.md, "Tunnel and session policy", the vendor
  material (Nokia's denylist, Juniper's retransmission counts)
- Amends: ADR 0065 point 8 (the deferral "LNS pool balancing (WP10)"
  is closed by this ADR)
- Ledger: L2TP-39, L2TP-40, L2TP-127, L2TP-RAD-2, L2TP-RAD-15 to
  L2TP-RAD-17, L2TP-RAD-39, L2TP-RAD-40

## Context

A LAC session arrives with a tunnel set: alternatives from RADIUS
ordered by Tunnel-Preference (ADR 0074) or a local set (ADR 0075).
Something must pick one, decide which tunnel carries the session,
and decide what happens when an LNS does not answer. v0 sorted by
preference, used the first candidate that passed local setup, opened
a new tunnel per subscriber and never tried the next LNS when one
failed (research/l2tp.md, "LAC role" and v0 defect 20). rfc2868 3.8
leaves equal preferences to "locally configured metrics"; rfc2661 4.4.2
says of error code 7 "try another". ADR 0065 deferred this as "LNS
pool balancing (WP10)".

Three facts bound the choice. A dead LNS costs a full retransmission
cycle, 31 s at the recommended values, while the subscriber's client
is waiting for its authentication reply (ADR 0077) and typically
gives up after about 30 s. A tunnel is shared, so sessions that
arrive while a tunnel is being opened wait on the one exchange in
flight. The l2tp component runs on the leader only, and its tunnel
records are in the journal (ADR 0070).

## Decision

**The LAC tries the set by preference, picks the least loaded LNS
among equals, shares a tunnel by a stated key, skips a peer in its
dead time, and ends the session when the set is exhausted.**

1. **The order.** Preference levels are tried lowest value first
   (L2TP-RAD-17). Within a level the candidate with the fewest
   sessions is chosen; ties are broken by a rotation per admission,
   so a fresh box does not load the first name. A failed candidate
   moves the session to the next one of its level, then to the next
   level.
2. **What "sessions" counts.** Every session from this CP to that
   LNS address in the network instance, across every resilience
   group and tunnel. It balances what the LNS carries from us, and it
   is derived from the tunnel records, so it needs no store and is
   right after a takeover.
3. **The tunnel key.** A LAC holds one tunnel per network instance,
   LNS address, resilience group (ADR 0069), Tunnel-Assignment-ID
   when the set names one (L2TP-RAD-15, L2TP-RAD-16: a session
   without the attribute never joins a named tunnel), tunnel profile
   and client name. A tunnel therefore always runs under the profile
   and the Host Name its sessions asked for. The password is not in
   the key: it is used when a tunnel is opened and an established
   tunnel is used as it is.
4. **Limits.** A tunnel at its session limit is full: a second tunnel
   with the same key is opened, up to the profile's tunnel limit per
   peer, after which that LNS is unavailable for this session only.
   Unset limits are the protocol's 65535.
5. **Two retransmission counts.** The tunnel profile has
   `max-retransmissions` for an established tunnel and
   `max-retransmissions-not-established` for one still in SCCRQ,
   SCCRP or SCCCN, as Juniper and Nokia have. Both default to the 5
   of rfc2661 5.8. The operator with several LNSs lowers the second
   (2 gives 7 s per dead peer); no value of ours is the default.
6. **The dead time.** An LNS address in an instance enters its dead
   time when retransmission is exhausted on any message, when a
   StopCCN arrives during establishment, or when tunnel
   authentication fails, the Tunnel-Server-Auth-ID check included
   (ADR 0074). A CDN that answers our ICRQ does not: the LNS is alive
   and refused this call, and only that session moves on. A dead
   peer is skipped by every session for the profile's `dead-time`,
   default 60 s, and 0 means none. The 60 s is the product's default:
   the floor of the one vendor range in the corpus (Nokia's 1 to 60
   minutes), longer than one default establishment cycle.
7. **All dead.** When every candidate of a set is in its dead time,
   the one whose dead time ends soonest is tried, as Nokia does. A
   deployment with one LNS then recovers when the LNS does.
8. **Where the dead list lives.** In the component's memory, shown
   in the state tree. A new leader starts with an empty list and pays
   one failed establishment per dead peer. Nothing else reads it, so
   it is not state that must be shared (rule 7).
9. **No fallback.** A set from AAA wins over the circuit's set, and
   when every LNS of the session's set has failed the session ends.
   It is never sent to the other set: AAA named where the subscriber
   goes.
10. **The end of a failed handoff.** The provider reports the failure
    and the pipeline terminates the session through its one teardown
    routine; the frontend sends a Terminate-Request with no
    authentication verdict (L2TP-RAD-39, L2TP-RAD-40; ADR 0077). The
    client's own patience bounds the wait: a session that ends from
    the access side releases its handoff and leaves the queue.
11. **A tunnel lost later.** Retransmission exhausted on an
    established tunnel clears the tunnel and every session on it
    through the one teardown routine (L2TP-127), and the peer enters
    its dead time. The sessions are not moved to another LNS: their
    PPP ended with the tunnel.
12. **The LNS's side.** An SCCRQ is acceptable when it matches a
    tunnel group circuit (ADR 0075), and its limits are the same
    profile leaves. A call refused for a limit gets the rfc2661
    result code for a temporary lack of resources (L2TP-39), a tunnel
    refused for a limit a StopCCN with the general error for
    insufficient resources (L2TP-40). There is no knob that rewrites
    result codes for another vendor's LAC.
13. **Deferred.** Weights within a preference level (reopened by an
    operator with LNSs of unequal size); a denylist driven by chosen
    result codes, and probing a peer with one session before it
    leaves the list, both Nokia's (an LNS that answers and refuses
    for long periods); pre-opened tunnels (an operator who needs the
    first session's setup time removed).

### The five questions

- A second access protocol: selection reads a tunnel set and a
  circuit's binding and knows no frontend.
- A second transport: the key holds addresses and an instance; the
  underlay is the instance's business.
- A non-VPP UP: nothing here reaches a UP.
- Hardcoded policy: the order within a level is a fixed rule of the
  component, chosen here and reopened by the weights above. Every
  number is a leaf, and the one product default is named with its
  reason.
- Backup here, active elsewhere: the key holds the group, so a
  tunnel and its sessions move together; a UP switchover touches no
  count and no dead peer. A CP takeover keeps the counts (records)
  and loses the dead list, at the stated cost.

## Consequences

- ADR 0065 point 8's "LNS pool balancing (WP10)" is decided. The
  other deferrals of that point stand.
- A LAC with circuits of different tunnel profiles toward one LNS
  holds a tunnel per profile there. That is the operator's
  configuration, and it is visible in the state tree.
- With the default counts a second LNS is reached after 31 s, which
  is at the edge of a client's patience. The operator documentation
  says so beside the leaf.
- The unit tests of the rule start with no load (N first frames
  before any commit) and with every candidate dead, the two cases
  the handover's gotchas name.

## Alternatives considered

- **First opener's profile and name win:** fewer tunnels, and a
  session on timers and a Host Name its circuit did not configure.
- **One retransmission count:** failover rarely completes before the
  client restarts unless established tunnels are made fragile too.
- **A product default of 2 for a tunnel not established:** failover
  out of the box, on a number with no spec behind it.
- **Dead on timeouts only, or on any refusal:** an LNS that answers
  every SCCRQ with a StopCCN is retried by every session, or one
  refused call takes the LNS out for everyone.
- **Refuse at once when all are dead:** a single-LNS operator is down
  for the whole dead time after one lost tunnel.
- **The dead list in Redis:** a key family for state one instance
  reads.
- **Counting per group:** uneven groups give an uneven LNS.
- **Falling back to the circuit's set:** keeps subscribers up on an
  LNS their AAA did not name.
