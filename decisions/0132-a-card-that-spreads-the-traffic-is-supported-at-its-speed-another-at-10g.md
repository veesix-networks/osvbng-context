# ADR 0132 - A card that spreads the traffic is supported at its speed, another at 10G

- Status: Accepted
- Date: 2026-12-24
- Deciders: Brandon

## Context

A worker polls one receive queue, so a port is as fast as the number of
queues its traffic arrives on. Some cards cannot choose a queue for some
of our traffic: an 82599 finds nothing in PPPoE, MPLS or an L2 line, and a
virtual function nothing behind two tags (ADR 0130, osvbng #882, #908).
There one worker receives everything and hands it out (ADR 0131 point 5).

That worker is a limit no other worker lifts. Measured on the lab's 2.2 GHz
Xeon: 10 to 12 million packets a second of L2TP, 12.5 million of MPLS on an
82599, which was the port's rate at 78 octets. A 10G port carries 3.3
million a second of our mix, 25G 8.4, 40G 13.4 and 100G 33.4 (calculated).

Whether to support only cards that spread in hardware was asked on
2026-12-24, and whether a driver or DPDK could make the others do it. For
the 82599 the answer is no: its hash covers IP alone and its flow director
ignores a frame with no IP (Intel 331520, 7.1.2.7 and 7.1.2.8).

## Decision

1. A card that spreads an operator's traffic in hardware is supported at
   its full speed: the ConnectX-5, and the X710 once its circuits are
   proven under load.
2. A card that does not is supported at 10G and at the software rate, which
   the docs state in packets a second, and not above 10G.
3. Virtual machines and containers are supported at the software or the
   kernel's rate, stated the same way.
4. The docs open with which card to buy for which speed, and say of every
   figure whether it was measured, calculated or read.
5. The next card to qualify is the Intel E810, which by its documents
   spreads PPPoE, MPLS and L2TP with a profile that may be redistributed.
6. The software hand-off stays as it is: one worker reads, hashes and hands
   out. No second mechanism is built beside it.

## Alternatives considered

- **Hardware only.** VyOS takes this line with a list of accepted cards, and
  6WIND asks for a card that hashes PPPoE. The software path has to exist
  for virtual machines and containers whatever we choose, so it would lose
  the users of a common 10G card and remove no code.
- **Several workers on one receive queue.** DPDK forbids it without a lock,
  and two frames of one flow can then pass each other. Order would need
  sequence numbers and a merge that waits, for ports faster than 10G on
  cards that cannot hash, which point 2 does not support.
- **Gateway MAC addresses a worker, with the 82599's pools** (#883). Large
  work in every access protocol, for the last 2 million packets a second of
  one 10G port, and nothing for MPLS or an L2 line.

## Consequences

- A new card is brought in by the method of osvbng's `nic-bring-up` skill,
  and its row says which of points 1 and 2 it falls under for each kind of
  traffic.
- By VPP's source, every port's queue 0 is read by the same worker when a
  port has a queue a worker, so ports that need software share one. Not yet
  seen on a box; #909 measures it and gives each its own if so.
- An operator above 10G with an unsuitable card is told so before they buy
  and not by packet loss.
