# ADR 0114 - A user plane receives single-segment unless it carries jumbo frames

- Status: Accepted
- Date: 2026-12-16
- Deciders: Brandon

## Context

VPP's dpdk plugin asks every port for scattered receive, for frames
longer than one buffer, and a port asked for that takes its driver's
scalar receive. On a ConnectX-5 the load suite found the cost: eight
workers stop at about 36 Gb/s of IMIX each way with their vectors
nearly empty and the port discarding, and with scatter off the same
box holds 45 (research/single-segment-receive.md, osvbng #699). The
option that turns it off is VPP-wide and caps every DPDK port's frame
at one buffer. A BNG's ports rarely carry more. Put to Brandon on
2026-12-16: fast by default with jumbo frames asked for, or jumbo by
default with the fast path asked for. He chose the first.

## Decision

1. **A user plane's dataplane starts single-segment** (`no-multi-seg`)
   unless it carries jumbo frames.
2. **Jumbo frames are a launch setting**, `jumbo-frames` under a user
   plane's dataplane configuration, carried in DataplaneLaunch
   (`jumbo_frames`). Set true, the dataplane starts multi-segment.
   Like every launch setting it takes effect at the dataplane's next
   start, and a difference from the running one is a restart pending.
3. **Not given, the ports decide.** A user plane one of whose ports
   has an MTU over 2,000 starts multi-segment. A configuration from
   before the setting therefore keeps its jumbo ports across an
   upgrade, and an operator who raises an MTU past the limit is told
   a restart is pending instead of being refused. Set false, the
   user plane is single-segment whatever its ports ask.
4. **A DPDK port's MTU over 2,000 on a dataplane started
   single-segment is refused** by the user plane, with the setting
   and the restart named. One buffer holds 2,048 octets of frame;
   2,000 leaves room for the Ethernet header, three tags and the FCS.
   A port that is not DPDK's is not bounded.
5. **The figures published are the default's.**

## Consequences

- A DPDK port receives through its driver's vectorized path on every
  user plane that does not ask for jumbo frames.
- An mlx5 receive queue of 8,192 descriptors holds 8,192 packets, not
  1,024: a worker held off its CPU has eight times as long before the
  queue overflows. The buffer pool sized beside the rings (ADR 0052's
  amendment of 2026-12-15) is the same number of buffers.
- A user plane that carries jumbo frames keeps today's receive path
  and today's figures.
- Raising a port's MTU past 2,000 on a running single-segment
  dataplane needs a dataplane restart, where it was live before.
- The contract gains a field (DataplaneLaunch.jumbo_frames).

## Alternatives considered

- **Jumbo by default, the fast path asked for.** No upgrade question
  at all, and the gain reaches only the operators who know to ask.
- **A setting with a default of false and no following of the
  ports.** A box with a 9000 octet core port would lose it at its
  first restart after an upgrade, and the leaf cannot be set before
  the upgrade that brings it.
- **The mlx5 multi-packet receive queue with scatter on.** Measured:
  no gain, the receive function stays the scalar one.
- **Per port.** VPP offers no option that reaches one port's scatter.
