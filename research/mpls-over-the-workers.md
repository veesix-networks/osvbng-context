# Research note: MPLS over every worker (the dataplane's receive spread)

- Issue: osvbng #908
- Phase 1 step or work package: none, asked for on 2026-12-24
- Feeds ADRs: none new; ADR 0130 (a card spreads what it can itself) and
  ADR 0131 point 5 (a worker shares out what no card reads)

## Question

One worker receives everything an MPLS core sends through an 82599, or
through a port with no card. A ConnectX and an X710 hash the packet under
the labels. What spreads it on the other two?

## Sources read

- rfc3032 section 2.1: a label stack entry is four octets, label, three
  bits of class, the bottom of stack bit and the TTL; what follows the
  entry with the bit is the packet. rfc4928: a payload whose first nibble
  is not 4 or 6 is not taken for IP; a pseudowire's is 0 or 1.
- VPP 26.06 `vnet/hash/handoff_eth.c`, `vnet/handoff.c` (a hash that reads
  past labels, for every frame of a port), `vnet/mpls/interface.c` (the
  callback when MPLS is enabled on an interface).
- DPDK 26.03 `drivers/net/intel/ixgbe`: no MPLS in any filter. ADR 0130's
  measurement: the flow director ignores a frame with no IP.
- The 82599's programmable VLAN type (VLNCTRL.VET), as a way to have it
  step over a label as over a tag: the two octets it would read as the
  next type are the label's last four bits, the class, the bottom of stack
  bit and the TTL, never an IP type. Read, not tried.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| MPLS-SPREAD-1 | The labels are read to the bottom of stack bit and the packet under them is hashed by its addresses and ports; one that is not IPv4 or IPv6 by its label | rfc3032 sec 2.1, rfc4928 sec 3 | open | measured below; no suite reads a port with no card by queue |
| MPLS-SPREAD-2 | A device that does not hash MPLS has its MPLS shared over the workers, one flow on one worker | osvbng #908 | done | tests/82-card-spread MPLS Is Shared Out Where The Card Does Not Hash It |
| MPLS-SPREAD-3 | A device that hashes MPLS, and a port with MPLS off, never run the node | ADR 0130 point 1 | done | tests/82-card-spread MPLS Is Shared Out Where The Card Does Not Hash It |
| MPLS-SPREAD-4 | A port that joins an aggregate, or leaves it, has the node as the aggregate's MPLS says, from then on | osvbng #908 | done | tests/62-hw-lag A Member That Joins Once MPLS Is On Has It Shared Out Too |

## Options, and the choice

- **VPP's own interface hand-off:** hands over every frame of the port,
  the IP the card has spread itself among them. Not taken.
- **The kernel's hash in the fanout group:** by MAC address for MPLS, one
  pair for a core router. The program steps over the labels instead.

## Measured

128 flows of each of the probe's eight MPLS kinds, IPv4 and IPv6, one
label and two, untagged and behind one tag, eight workers:

- af_packet: 15 to 18 a worker, none handed over. One worker had them all.
- 82599, MPLS on: 12 to 27 a worker over seven, the eighth receiving. IP
  beside it is spread by the card as before.
- A virtual function of it, four receive queues, eight workers: all eight
  kinds arrive on one worker and leave 12 to 27 a worker over seven.
- An aggregate of its two ports: each member's MPLS over seven workers. A
  member that is up already and joins once MPLS is on had none of it at
  first: no sub-interface was told to it and it did not start again. The
  aggregate sets a member's flags as it joins and gives a port that leaves
  its own MAC address back, and the node is decided at both.

The rate, an 82599 at 10G, one label to an IPv4 route, 78 octet frames, a
random one of 65,534 addresses a frame: one worker 9 Mpps, with 10 losing
1.9 of 50 million. Spread, 12.5 Mpps, the port's rate, 375 million frames
in 30 seconds with none lost; 59 clocks a frame in the node on the worker
that receives.

Not measured: the gain with a subscriber's work behind the label, which is
larger than a bare route's.

## v0 behavior and audited defects

v0 had no MPLS.

## No-lock-in and resilience answers

No access protocol, no policy and no identity is in it. The node follows
the port's MPLS setting on every member alike and holds no state, so a
switchover changes nothing.

## Exit

tests/82-card-spread and tests/62-hw-lag; tests/25-l3vpn, 68 and 69 as regression.
