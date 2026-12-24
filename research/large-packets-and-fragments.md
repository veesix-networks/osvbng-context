# Research note: packets over 1500 octets, and fragments (access and dataplane)

- Issue: osvbng #910
- Phase 1 step or work package: none, release 1.2.0
- Feeds ADRs: none so far

## Question

Does a packet of any size a port is configured for, and one that comes in
fragments, cross osvbng as it came, on each access protocol, tag layout and
card? A full-size packet behind two tags was lost on a ConnectX with no
counter to say so (osvbng #712), and the suites send small ones.

## Sources read

- rfc4638 sections 4 and 5; rfc2516 section 7.
- rfc2661 8.1, on fragmentation of the tunnel's packets.
- rfc8200 4.5 and 5; rfc4443 3.2.
- rfc3032 3.4 and 3.5; rfc7348 4.3.
- rfc791 is not in the corpus. Section 3.2, that the fragments of a datagram
  may arrive in any order and are put together by the identification,
  addresses and protocol, is cited by osvbng's CGNAT design and was not read
  again here.
- osvbng-vpp's encapsulation and decapsulation nodes; osvbng's tests/08.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| BIG-1 | A packet that fits the port and what its access protocol leaves of it crosses with every octet as it was, at any size to 9000, in both directions | osvbng #910 | open | measured on a ConnectX-5, an X520 and an X710, below; no virtual function or container port is |
| BIG-2 | A PPPoE session whose MRU was raised by PPP-Max-Payload carries packets of that size both ways | rfc4638 sec 5 | open | measured; tests/08-pppoe-max-payload has a case for 3000 octets with osvbng #910's fix |
| BIG-3 | A subscriber's own fragments pass as they came | rfc791 sec 3.2 | open | measured, below |
| BIG-4 | The fragments of a tunnel's packet, which ends at the box, are put together whatever their order, and a packet with one missing goes nowhere | rfc791 sec 3.2, rfc2661 sec 8.1 | open | measured, below |
| BIG-5 | An IPv4 packet too large for the way out without DF is fragmented; with DF, and any IPv6 one, it draws an ICMP error | rfc791 sec 3.2, rfc4443 sec 3.2 | open | PPPoE with DF: tests/08; IPv6 by hand, below; neither by a suite for L2TP |
| BIG-6 | A VTEP does not fragment | rfc7348 sec 4.3 | open | - |

## Measured

On 2026-12-24 with osvbng's `tests/hw/qualify.py`, the dataplane of the user
plane by itself on a ConnectX-5 with eight workers and 3,840 subscribers of
each kind. 256 packets of each size, each compared octet by octet as it left.

**Whole packets,** at a port MTU of 1500 (1280, 1492 and 1500 octets) and of
9000 (64 to 9000, with each side of 1500, 2000, 2048 and 4096):

- IPoE behind one tag and behind two of either outer type, MPLS, an L2 gateway
  line, L2TP as an LNS and plain IP, up; IPoE, QinQ, PPPoE and L2TP, down: all
  whole at every size that fits.
- **PPPoE up: whole to 2001 octets and none from 2047.** The decapsulation
  held the PPPoE LENGTH against the length of the first of VPP's buffers.
  Fixed in osvbng-vpp #81, after which every size was whole.
- What does not fit, down, leaves as fragments: a 9000 octet packet into a
  session that takes 8992 left in five, where two would do. VPP's `ip_frag.c`
  makes no fragment larger than one of its buffers (2048 octets), whatever
  the MTU. It is allowed (rfc791 3.2 has no least number) and costs frames
  only on a path that carries jumbo packets and fragments them, so it stays.

**IPv6,** IPoE, PPPoE and L2TP, both ways: whole at every size that fits.
One that does not fit is answered with a Packet Too Big (rfc4443 3.2) that
says the size that does, 1492 for a PPPoE session and 1462 for an L2TP one:
100 of 100. The answer needs an IPv6 address on the port the packet came by.

**An X520 and an X710,** the same 13 kinds of IPv4 traffic at the same sizes:
all whole. Their fragments too. Three packets in some 100,000 were lost on the
X710 in one run of four, and the card had counted three frames damaged on the
way: the fibre, whose optic had been reseated that evening, and not the box.

**Fragments,** a packet of 2000 octets in two, in order, reversed and the
first half alone, up:

- IPoE, QinQ, plain IP and MPLS: both halves pass, 1024 of 1024, unchanged.
- PPPoE the same, 1024 of 1024 of each half.
- L2TP, the tunnel's own packet in fragments: put together in either order,
  and the packet inside whole. The first half alone went nowhere. The second
  half has no UDP header, so no card and no spread at receive can give it the
  worker of its call; that it arrives anywhere is enough, since it is put
  together before the call is looked for.

A virtual function hears nothing when its largest frame is over what its port
is set to (osvbng docs/hardware/virtual-functions.md).

## Not measured

Virtual functions, a container port, IPv6 in fragments, CGNAT, VXLAN, and a
rate with fragments or with large packets.

## Options, and the choice

None is open so far. A finding that needs one gets it here.

## v0 behavior and audited defects

v0 raised its access MTU for rfc4638 in one suite (research/pppoe.md) and
tested nothing else over 1500 octets.

## No-lock-in and resilience answers

No protocol, policy or identity is in it. A port's MTU is its group's on every
member (osvbng's `mtu` leaf refuses otherwise).

## Exit

`sizes` and `fragments` of tests/hw/qualify.py on each card, and suites for
BIG-2 and BIG-5.
