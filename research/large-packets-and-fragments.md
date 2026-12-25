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
| BIG-1 | A packet that fits the port and what its access protocol leaves of it crosses with every octet as it was, at any size to 9000, in both directions | osvbng #910 | open | measured on a ConnectX-5, an X520, an X710 and virtual functions, below; on container ports by tests/01, 08 and 51 |
| BIG-2 | A PPPoE session whose MRU was raised by PPP-Max-Payload carries packets of that size both ways | rfc4638 sec 5 | open | measured; tests/08-pppoe-max-payload has a case for 3000 octets with osvbng #910's fix |
| BIG-3 | A subscriber's own fragments pass as they came | rfc791 sec 3.2 | open | measured, below |
| BIG-4 | The fragments of a tunnel's packet, which ends at the box, are put together whatever their order, and a packet with one missing goes nowhere | rfc791 sec 3.2, rfc2661 sec 8.1 | open | measured, below |
| BIG-5 | An IPv4 packet too large for the way out without DF is fragmented; with DF, and any IPv6 one, it draws an ICMP error | rfc791 sec 3.2, rfc4443 sec 3.2 | open | tests/10-pppoe-switchover and tests/48-l2tp-switchover: the core learns the size, IPv4 with DF and IPv6 |
| BIG-6 | A VTEP does not fragment, so what a circuit takes has to fit the underlay with the outer headers | rfc7348 sec 4.3 | open | tests/51-vxlan-access carries 1500 octets of IPoE and 1492 of PPPoE over an underlay of 9000 |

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

**On 2026-12-25,** on the ConnectX-5 and the X520, and on the X520's virtual
functions, eight a port:

- IPv6 in fragments (rfc8200 4.5), IPoE and PPPoE: both halves pass in either
  order, and the first alone, 1024 of 1024, unchanged.
- CGNAT: whole at every size to 9000 (the X520 and its functions). Fragments: both halves leave,
  translated, in either order, and both of each packet from one outside
  address. The first alone passes too.
- The virtual functions carry every size and every order their port does.
- An X710's virtual functions the same, but for circuits behind two tags,
  which they take none of. One run of theirs lost between 1 and 13 of 256
  packets at nearly every size and of every kind, the largest the most. The
  same run again lost none, nor did ten more starts with 4.5 million packets
  of 9000 octets. What was different is not known: the port's own count of
  damaged frames was not kept then. The tool keeps it now.

**What it costs,** on the ConnectX-5. With one worker 9000 octet packets are
lost from 0.07 million a second, by the card: `rx_discards_phy` was the whole
of the loss, 100,738 of 100,738, and nothing in the dataplane counted one.
One receive queue does not take a burst of them at the port's rate. Two queues
lost 52 of 750,000 and eight none at 1.39 million, the port's rate. osvbng's
state has the count since (`port-buffer-drops`). Packets of 2000 octets in two
fragments: 4 million frames a second by one worker and 11 by eight; through
CGNAT 1.3 and 2; a tunnel's own, put together at the box, 2.7 and 2.4. Past
that VPP holds as many unfinished packets as it may, 1024 a worker, and drops
the rest by a counter that says so.

**Container ports.** The answer to a packet too large found a stop that had
nothing to do with it. The core then sent what fits, 1492 octets to a PPPoE
session behind two tags, a frame of 1522 octets, and the bridge of the access
network took 1500. A veth refuses a frame longer than its far end takes. The
kernel puts a refused frame back at the head of an af_packet ring and offers
it again at every send (net/packet/af_packet.c, tpacket_snd: ENOBUFS), so that
one frame stopped the port for good. PACKET_LOSS covers malformed frames
only. osvbng-vpp #85 gives such a frame up: it is lost and counted, and the
port goes on.

## Not measured

Virtual functions of a ConnectX. An aggregate of two X520 ports carries 9000
octets out and back (osvbng tests/62-hw-lag).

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
