# ADR 0125 - A release proves the product; a hardware qualification measures a box

- Status: Accepted
- Date: 2026-12-21
- Deciders: Brandon

## Context

ADR 0116 point 3 made the release cycle's load leg a gate with zero
loss as its bar: the steady tests, the soak and the ramp's first
steps on no loss, and the throughput search within five percent of
the last release's. Running that leg as the cycle runs it (osvbng
#810) showed what the bar was measuring. Over two days every loss the
leg found was traced, each cause proven by switching it on and off:

- one was the product's, a ConnectX port's receive buffer left at a
  thirteenth when the user plane turned flow control off (#842,
  fixed);
- one was how the host shared memory with the user plane's NUMA node,
  a property of the host and of whatever else runs on it (#844);
- one was the load generator's own cores sending their batches in
  step;
- and what was left, full-size frames at 30 to 40 Gb/s each way, was
  lost the same way by DPDK's testpmd in place of the user plane: two
  100G ports of one card sharing a PCIe 3.0 slot (#845).

So a zero-loss bar at a rate near what the hardware carries does not
say whether osvbng is fit to release. It says whether that box, its
slot, its memory and the generator could carry that traffic, and it
goes red for reasons no change to osvbng can fix. The rate a box
carries is still worth knowing, but to the operator who is sizing a
box, about that box. Operators run osvbng on hardware we have never
seen; the figure from our two lab nodes is not theirs.

## Decision

**A release is gated on the product being correct and not having
regressed, on our reference lab. What a given box can carry is a
separate hardware qualification, portable to any box, which gates
nothing.**

1. **The release gate's load leg holds the product to zero loss only
   where the platform carries the traffic with room.** Each access
   protocol held steady under the mix at a rate well inside the lab's
   limit (ADR 0116's steady tests), and the soak at a share of what
   the same run measured that box carrying (half of the search's half
   percent answer, design/load.md). Both pass on no frame lost.
2. **Regression is measured against the platform and against the last
   release, not against a fixed number.** A step where osvbng loses
   frames that testpmd on the same box and traffic did not is the
   product's, and fails the leg (osvbng #847). The search's answer
   within half a percent may not fall more than five percent below
   the last release's on the same nodes (ADR 0116 point 3, which
   stands for this).
3. **Limits are reported, not gated.** The search's answers, the
   ramps past the limit and the full-size frames are in the release's
   report for whoever releases to read, as the full-size ramp already
   is (Brandon, 2026-12-21). A step where testpmd loses too is marked
   the platform's.
4. **A hardware qualification kit measures a box.** It runs on one or
   two Debian 13 boxes a customer lends, outside the release cycle:
   the host's checks (slot speed against the card's, memory channels
   populated, NUMA placement of the cards, CPUs and memory, the
   isolation of osvbng install), the testpmd baseline, then the same
   load profiles through osvbng, and writes a report of what that box
   carries with nothing lost and where it starts to lose. It decides
   nothing about a release.

This replaces the part of ADR 0116 point 3 that has the ramp's first
steps pass on no loss; its other points stand.

## Consequences

- A red load leg means osvbng regressed or lost what the platform
  carried. It no longer goes red for a slot, a host or a generator.
- The release gate needs the testpmd baseline (#847) before point 2
  can be applied; until then the leg compares with the last release
  and the report carries the steps as they are.
- The figures operators read come from their own hardware, by the
  kit, not from our lab. docs/hardware/throughput.md stays the lab's
  report and says so.
- The kit is new work: the host checks partly exist (`osvbng install`,
  node.sh), the load profiles need a generator the customer's site can
  offer or one brought along, and the report needs a shape an
  operator can read. It is its own issue.
- A loss the platform also shows is left to a person's reading. That
  is a judgement, recorded in the report and the release's notes, not
  a number that passes by itself.

## Alternatives considered

- **Keep zero loss at the lab's limits as the release bar** (ADR 0116
  point 3): it measured the lab's hardware, went red for causes no
  change to osvbng fixes, and taught nothing an operator could use.
- **Drop load from the release gate**: a release could then go out
  forwarding less than the last, or not forwarding a protocol under
  load at all, the problem ADR 0116 solved.
- **Gate on the lab's limit with a tolerance**: a tolerance on a loss
  nobody can attribute is rule 14's tuning past a symptom.
