# ADR 0089 - A solicited Router Advertisement is one subscriber's on every circuit: the line or the MAC is the subscriber, one RA per solicitor, one solicitation per 3.5 s

- Status: Accepted (2026-12-06, Brandon: three questions through the
  question tool, every recommendation taken)
- Date: 2026-12-06
- Deciders: Brandon
- Issue: vbng #599
- Amends: ADR 0041 point 2 (the answer to a Router Solicitation on a
  circuit and its intake limit). Extends ADR 0087 point 25 from an
  L2TP session to every access.

## Context

A CPE that waits for the RA's M flag before it starts DHCPv6 depends
on the answer to its Router Solicitation, and a host gives up after
three (rfc4861 6.3.7, MAX_RTR_SOLICITATIONS). After an access node
restart thousands of CPEs solicit at once.

ADR 0041 point 2 made the circuit the unit of every limit: four
pending unicast answers per circuit, the rest folded into the
circuit's multicast RA under MIN_DELAY_BETWEEN_RAS, and an intake of
64 solicitations a second per circuit per worker. A circuit is one
subscriber only in one deployment. On an N:1 VLAN and on a circuit
that matches any inner tag (one S-VLAN, a C-VLAN per subscriber) it
holds thousands, and they shared all three. On the inner-any circuit
the multicast the folded solicitors waited for cannot be built at
all, since the circuit has no one tag pair to send it with. This is
the defect v0 recorded as osvbng #51: rfc4861 6.2.6 states its limits
per interface because it assumes one link per interface, and here a
subscriber is the link (ADR 0087 point 25 said so for an L2TP
session).

What 6.2.6 binds, read in the corpus: the answer MUST be delayed by a
random 0 to MAX_RA_DELAY_TIME; RAs to the all-nodes address MUST be
no more frequent than one per MIN_DELAY_BETWEEN_RAS; a router MAY
unicast the answer to a solicitor that gave its address; with no
Neighbor Cache entry and no Source Link-Layer Address option it "may
respond with either a multicast or a unicast router advertisement".
rfc6085 lets a packet to a multicast address go to a unicast Ethernet
address "when it is clear that only one address is relevant", and a
receiver MUST NOT drop it. rfc7772 5.1 recommends the unicast answer.

What other gateways do, from their documentation: Nokia's ESM sends
RAs to a subscriber host by unicast unless `force-mcast` is set, and
Cisco IOS XR has `ra-unicast` in the subscriber's dynamic template;
Juniper configures the RA per subscriber's dynamic interface. None of
the pages read states a limit shared by the subscribers of a VLAN
(research/dhcpv6-ipoe.md, "The solicited RA where a circuit holds
many subscribers").

## Decision

No limit on a solicited RA is scoped wider than one subscriber, on
any access. For a circuit:

1. **The subscriber of a solicitation is the line where the tags name
   it and the MAC where they do not.** A Router Solicitation arrives
   before any session, so the plugin reads the subscriber from the
   frame. On a circuit that matches any inner tag the outer and inner
   tag pair is the subscriber, whatever MAC the frame comes from: a
   CPE that changes its MAC spends its own line's budget. On every
   other circuit (N:1, or one VLAN per circuit, which the plugin
   cannot tell apart) the source MAC is the subscriber. A PPPoE
   link's solicitation is also keyed by its session id.
2. **Every admitted solicitation is answered by its own RA.** After
   the random 0 to MAX_RA_DELAY_TIME delay, one RA goes to the
   solicitor's MAC with the tags its frame carried: to its address
   when it gave one, with or without a Source Link-Layer Address
   option, and to all-nodes at its MAC (rfc6085) when its source is
   the unspecified address. Nothing is folded into a multicast and no
   answer waits on another subscriber's. The unsolicited multicast RA
   is unchanged. A PPPoE or L2TP link keeps its answer by multicast
   into the session (ADR 0041 amendment point 1, ADR 0087 point 24),
   which was one subscriber's already.
3. **A subscriber may hand over one solicitation per 3.5 s**
   (MIN_DELAY_BETWEEN_RAS plus MAX_RA_DELAY_TIME), counted on the
   worker that receives it. Two answers to one subscriber are then
   never less than 3 s apart, so 6.2.6's floor on RAs to all-nodes
   holds per subscriber with no record of the solicitor kept on the
   main thread, where an unauthenticated sender could grow it. A
   conforming host's retries are 4 s apart and all pass. The worker's
   record of a subscriber is a slot of a fixed table that a colliding
   subscriber takes over, never shares: a collision costs the limit
   its memory of one subscriber, not a subscriber its answer. The
   plugin adds the two ticks of its answer queue to the 3.5 s, so the
   3 s holds exactly. The count is a worker's: a host's solicitations
   have one source and one destination and reach one worker, and a
   sender that spreads itself over W workers is held to W per
   interval. The limit is asked before the message is validated, so a
   flood costs one checksum per interval.
4. **The main thread's work for solicitations is bounded apart from
   the number of RA states.** A solicitation costs the main thread
   one queue entry and one RA, never a walk of the RA states. The
   pending answers of circuits are capped; one over the cap is
   dropped and counted, and the host's retry is its recovery. A
   link's pending answer is one per link and is not held against that
   cap. The RA process sends at most one vlib frame of RAs a wake, a
   quarter of it kept for unsolicited RAs so that a storm slows them
   and never stops them, and visits a bounded number of RA states a
   wake, so the unsolicited timers of many thousands of states cost a
   bounded slice whatever is due. The
   figures are mechanism constants, measured on the perf rig and
   recorded in the plugin's docs.
5. **A link's add sends one RA, not two.** The install's RA is the
   first of the initial advertisements (6.2.4) and sets the link's
   last multicast time, so a solicitation that follows is floored
   against one RA and the next initial advertisement is at most 16 s
   later.
6. **The multicast floor follows 6.2.6's procedure**: an answer by
   multicast inside MIN_DELAY_BETWEEN_RAS of the last one is due at
   that time plus the random delay, not exactly at it.

## Consequences

- The four solicitor slots, the fold into the multicast and the 64 a
  second per circuit leave bng_srg. `RS folded` leaves `show bng srg
  ra`; the ND node's limit error names the subscriber.
- A solicitation from the unspecified address on an N:1 VLAN is no
  longer answered by a multicast every host of the VLAN hears. Each
  such host that needs the RA solicits for itself, and the periodic
  multicast still reaches all.
- Several hosts bridged onto one line of an inner-any circuit share
  that line's one solicitation per 3.5 s: the second host's first
  solicitation in the window is dropped and its retry, 4 s later, is
  answered.
- A flood from changing MACs on an N:1 VLAN is bounded by the cap of
  point 4 and the hand-off queue, both shared: the access node's MAC
  limit per port (TR-101) is what scopes it to one subscriber, since
  nothing in the frame does.
- Rule 10: nothing new is projected. A backup member answers no
  solicitation; a pending answer whose group went backup is dropped
  and counted at its turn. The solicitor's retry reaches the member
  that is active.

## Alternatives considered

- Always the circuit, the tags and the MAC as the subscriber: one
  rule, but a CPE on its own C-VLAN gets a fresh budget with every
  MAC it invents.
- The circuit's real multicast for a solicitation from the
  unspecified address: the RFC's usual case, under a floor an N:1
  VLAN shares, and impossible on an inner-any circuit.
- One solicitation a second as on an L2TP session: the answers to an
  unspecified source could be under 3 s apart for one subscriber
  unless the main thread kept a record per solicitor.
- Answering on the worker in place, as the NS is: no main thread cost
  at all, and no delay, which 6.2.6 makes a MUST.
