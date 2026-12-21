# ADR 0116 - BNG Blaster holds each protocol steady, TRex finds the limits, and a release runs both

- Status: Accepted; point 3's bar of no loss on the ramp's first steps replaced by ADR 0125
- Date: 2026-12-16
- Deciders: Brandon

## Context

ADR 0112 point 1 made TRex the only load generator, with PPPoE and
L2TP bring-up written for it. A day of the IPoE rig showed what that
costs. Every defect found was the generator's: its mbuf pools at
65,000 subscribers, a rate it could not offer across thousands of
streams, a box's answer order turning a thousand subscribers into 864
streams and a clean trial into a lossy one, a client that gave its
server up after five quiet seconds. A PPPoE client for it is some 400
lines of protocol code that exists only in a test; L2TP as LAC and as
LNS would be more again, and IPv6 after that.

BNG Blaster already brings up IPoE, PPPoE, L2TP and IPv6 subscribers
in every other suite, sends traffic on each session and counts its
loss a session at a time. What it does not have is the rate: its
documentation stops at 8 million packets a second, and the limits
measured here are past 11 million each way.

Brandon also decided, on the same day, when the load tests run: with
a release, as part of what lets it merge, not by hand beside it.

## Decision

1. **Two generators, by what is asked.** BNG Blaster holds a
   protocol's subscribers under traffic at a rate well inside the
   box's limit and says whether anything was lost: the steady test,
   for IPoE, PPPoE, L2TP and IPv6. TRex answers what needs its rate:
   the throughput search, the ramp past the limit, the soak near it
   and the large population, for IPoE and for PPPoE, whose client
   exists. **No TRex client is written for L2TP or IPv6.** This
   replaces ADR 0112 point 1; its other points stand.
2. **A release runs them.** The release cycle ends with a load leg on
   the two lab nodes. A patch release runs the steady test of each
   protocol, five minutes each. A minor or major release runs those
   and TRex's set: the steady, the ramp, the search, the population,
   the churn and the half-hour soak. This replaces the last sentence
   of ADR 0112 point 6.
3. **A failed load leg blocks the release**, as any other leg of the
   cycle does. A steady test, a soak and the ramp's first steps pass
   on no loss. A search passes when its zero-loss answer is within
   five percent of the last release's on the same nodes; a result
   that is not the box's (the validity rule of design/load.md) is a
   failed leg, not a passed one.
4. **The nodes are kept as a release needs them.** A load figure
   means nothing on a node that is not prepared (ADR 0113), so the
   lab's playbook prepares both, and the leg refuses a node that is
   not.

## Consequences

- The fast path needs no new protocol code and no second emulation to
  keep honest: it is the oracle of every other suite, on real ports.
- L2TP and IPv6 have no limit figure, only that they hold steady at
  the rate tested. A figure for them is a later decision with its own
  cost.
- The PPPoE client for TRex stays, held to rule 3, and LOAD-16 still
  applies to it: the box must hold the same session from either tool.
- A patch release's load leg is about half an hour; a minor's about
  two hours on top. Both nodes are held for it.
- A search compared with the last release needs that release's result
  files in the repository (ADR 0112 point 6), so the first release
  with a load leg sets the baseline and compares with nothing.

## Alternatives considered

- **TRex for everything** (ADR 0112 point 1): one tool for every
  figure, at the cost above for each protocol, and a generator whose
  own limits have to be told from the box's in every new shape.
- **BNG Blaster for everything:** no TRex at all, but the published
  limits could not be measured again by the suite that claims them.
- **Load tests by hand, beside a release:** what ADR 0112 had. A
  release could then go out slower than the last with nobody having
  looked.
