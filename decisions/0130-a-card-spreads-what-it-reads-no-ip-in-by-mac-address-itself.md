# ADR 0130 - A card spreads what it reads no IP in by MAC address, itself

- Status: Accepted
- Date: 2026-12-23
- Deciders: Brandon

## Context

A worker polls one receive queue of a port and the card picks a
frame's queue from what it reads in it. As VPP configures a card that
is the IP header alone, and a frame the card finds none in goes to
queue 0. Measured with testpmd from the build's own DPDK (26.03), 128
flows a kind (osvbng #726):

| Kind of frame | ConnectX-5 | X710 | 82599 (X520) |
| --- | --- | --- | --- |
| IP, untagged or one tag | spread | spread | spread |
| IP behind two tags | spread | queue 0 | queue 0 |
| PPPoE, any tags | queue 0 | queue 0 | queue 0 |
| an unknown ethertype (an L2 line) | queue 0 | queue 0 | queue 0 |
| MPLS | spread | spread | queue 0 |

So one worker received a QinQ port's whole upstream on the Intel
cards, and a PPPoE or L2 gateway port's on every card. ADR 0119 gave
PPPoE a path to the session's owner, and where the card took no rule
that path still began on one worker.

Brandon's ruling (2026-12-22): a frame arrives on every worker
straight from the card wherever the card can do it. No worker stands
in front of the others to share frames out, no queue is polled in
turns, and no card is turned away for what it cannot hash.

A first design put the Intel cards in their double VLAN mode, so they
read IP behind two tags. A review found it one kind of traffic with
exceptions: it did nothing for PPPoE or an L2 line, the X710's outer
TPID is the card's and not the port's, and the X710's mode moved its
receive to the scalar path (115.8 clocks a packet against 90.8). It
was withdrawn for the X710.

## Decision

1. **The card spreads, asked once at each start of a port.** VPP's
   dpdk plugin gives a card rte_flow rules of its own when the port
   starts and removes them before it stops (neither driver keeps a
   rule through a stop). Nothing runs per packet, the rules are the
   device's, so each member of a bond has them, and a refusal is
   logged and the port forwards as before (osvbng-vpp patch 0018).
2. **What differs between subscribers in front of every tag is the
   MAC address, so that is the key.** Every frame of one pair of MAC
   addresses arrives on one queue, in order. What a card hashed
   before, it hashes as before.
3. **An X710 (i40e) hashes the MAC addresses of a frame it finds no
   IP in.** One rule asks for the hash; the driver's first hash rule
   clears what it was configured with, so each IP kind is asked for
   again, nine rules a port. Its vector receive path is kept.
4. **A ConnectX (mlx5) has no such hash, so rules name the queue from
   the last octet of both addresses.** Any rule takes a frame from
   the card's hash, so IP and MPLS keep it by rules of their own.
   Below them a table reads the source's last octet and names one of
   a table a queue, which adds the destination's: 256 rules and 256 a
   queue. A rule matches a whole octet of one address, because the
   card finds a rule by a hash of the octets a table matches whole:
   1024 rules on five bits of each address shared one bucket and
   passed 1.4 of 400 million frames at 33 Mpps, where whole octets
   passed every one.
5. **A ConnectX gives tables past its own only to a process with
   CAP_SYS_RAWIO, so the user plane's container holds it.** Brandon's
   ruling (2026-12-23): the box's compose file and the chart, for a
   user plane with an mlx5 port, add the capability. A user plane
   installed on the host has it already. A process without it is
   refused the tables and falls to the source address alone, 256
   rules in the card's own table: what subscribers send is spread,
   what an L2 line hands back from one MAC address is not, and the
   log says which it got.
6. **An 82599 reads IP behind two tags in its double VLAN mode, and
   nothing else is added.** The plugin puts a port in the mode while
   it has a sub-interface with two tags, for one outer TPID a port,
   and a bond tells its members of its sub-interfaces (patches 0019,
   0020). The card has no hash for PPPoE, MPLS or an unknown
   ethertype and its flow director ignores a frame with no IP, so
   those stay on one queue. The mode outlives every reset short of a
   power cycle and stops the port's virtual functions receiving two
   tags, so a user plane that stops ends its VPP through its main
   loop, which takes the port out of it.
7. **ADR 0119 stands, and its hand-off now has every worker as a
   writer.** A card that takes a rule a session steers it to its
   owner (ConnectX). Elsewhere the session's frames arrive on the
   worker its MAC address names and that worker hands them to the
   owner. A writer takes an element of the owner's ring a dispatch
   whatever it carries, so the ring is sized by its writers, 64 a
   worker: behind eight writers the default 64 lost 15 of 1.4 billion
   frames in five minutes, and 512 lost none.

## Consequences

- On an X710 and a ConnectX-5 every kind above arrives on every
  worker: tests/82-card-spread sends 128 flows of 45 kinds through
  the box and reads each frame's queue. Under the mix for five
  minutes a ConnectX-5's eight queues each received 172.1 million
  PPPoE frames and no flow lost one (tests/67).
- Still one queue on every card: every call of one L2TP tunnel, which
  is one UDP flow (osvbng #882), and one pair of MAC addresses whose
  frames differ in the C-VLAN alone. On an X710 also IP from one MAC
  pair behind two tags, which is L2TP behind QinQ on a core port.
- An 82599 still gives one worker its PPPoE, MPLS and L2 line frames.
  Its hardware delivers by destination MAC address to separate
  queues, which is the open research of osvbng #883: a MAC address a
  worker.
- The user plane's container holds one more capability,
  CAP_SYS_RAWIO, which also admits raw I/O port access. It was held
  out before (tests/44, tests/49 asserted its absence); an operator
  who removes it keeps the spread by source address.
- A ConnectX port holds 256 rules for the spread, or 256 and 256 a
  queue with tables; made in under a second at 24 queues.
- Resilience: the rules are a port's, made at its start on every
  member of a group alike, and hold no session state. A switchover
  changes nothing in them.

## Alternatives considered

- **A node at receive that shares frames out in software:** one
  worker receives the port's whole upstream first. Ruled out by name.
- **The double VLAN mode on the X710:** one kind of traffic, a
  card-wide TPID, and the scalar receive path.
- **A patch to DPDK's i40e so the mode keeps the vector path:** it
  measured 90.8 clocks, and still did nothing for PPPoE or an L2
  line.
- **Rules on bits of an octet, fewer of them:** the card walks them a
  frame (point 4).
- **Both octets in one table:** 65536 rules a port.
