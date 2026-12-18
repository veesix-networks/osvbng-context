# Research note: upstream of subscribers the card does not spread

Written before implementation, per ADR 0024.

- Issue: osvbng #726
- Phase 1 step or work package: none; opened by Brandon on 2026-12-16
  from the load suites' PPPoE figures
- Feeds ADRs: one, on which of the options below is built

## Question

A card puts a received frame on a queue by a hash of headers it can
read, and a worker polls a queue. No card of the lab reads inside a
PPPoE frame, so everything a port receives from PPPoE subscribers is
on one queue and one worker carries it, whatever the worker count.
tests/67-load-steady holds IPoE subscribers at 15 Gb/s of the mix
each way on eight workers and PPPoE at 5; an operator with PPPoE
subscribers sizes a box for a fraction of what its cores can do. The
82599 does the same to IPoE behind two tags as VPP configures it.
What must hold: frames of subscribers the card did not spread are
spread over the workers, a session always on one worker, and where
the card does spread them nothing is paid for it in software
(Brandon, 2026-12-16).

## Sources read

- research/nic-qualification-matrix.md, "Measured: what the X520
  hashes", "what the X710 hashes", "what the ConnectX-5 hashes" and
  the device facts table: which frame shapes each card spreads, and
  what each refuses as a flow rule.
- research/specs/dpdk/nic-mlx5.md, "Ethernet" under the flow items
  (the Ethernet header is matched by `RTE_FLOW_ITEM_TYPE_ETH`), and
  its RSS sections.
- osvbng-vpp `plugins/bng_pppoe/bng_pppoe_input.c`: where a session's
  upstream policer is applied, and the hand-off to the session's
  owner by the node's frame queue (`pm->fq_input`,
  `bng_qos_handoff_flush`).
- osvbng-vpp `plugins/bng_qos/bng_qos.h` and `bng_qos.c`
  (`bng_qos_owner`, `bng_qos_owner_seed`): how a session's owner
  worker is chosen, and why state there has one writer.
- osvbng-vpp `plugins/bng_ipoe/bng_ipoe_input.c`: the same hand-off
  for an IPoE session.
- ADR 0060 points 2 and 3 and ADR 0062 point 5: QoS after
  decapsulation on the session's owner, and the owner seed shared
  with CGNAT so the upstream takes one hop at most.
- research/vpp-dataplane-performance.md, the concurrency doctrine:
  state has one writer, reached by the card's hash or by a hand-off.
- The load suites' results of 2026-12-16 and 2026-12-17
  (docs/hardware/throughput.md).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| SUS-1 | Upstream frames of subscribers that a port's card did not spread over its queues are carried by more than the worker of the queue they arrived on | Brandon, 2026-12-16; nic-qualification-matrix (PPPoE on every card, two tags on the 82599) | open | PPPoE on every card: osvbng tests/67-load-steady "PPPoE Subscribers Hold The Mix With Nothing Lost" and "PPPoE Subscribers Hold The Mix Spread In Software" (ADR 0119). Open: IPoE behind two tags on the 82599 |
| SUS-2 | Every frame of one session is worked by one worker, whichever path spread it | vpp-dataplane-performance concurrency rules 1 and 4; ADR 0060 point 3 | done | osvbng tests/67-load-steady "PPPoE Subscribers Hold The Mix Spread In Software": no flow loses or reorders a packet with every frame handed to its owner |
| SUS-3 | On a port whose card spreads a shape itself, a frame of that shape pays no hand-off and no test that costs a cache line it had not loaded | Brandon, 2026-12-16; rule 4 | done | osvbng tests/67-load-steady "PPPoE Sessions Were Brought To Their Owners As This Card Allows": a card that steers runs no spread, and a port with no PPPoE never gains the node (ADR 0119 point 2) |
| SUS-4 | Which path a port's frames take is the user plane's to find from the card, not a list of card models and not an operator's setting | ADR 0052 (card facts stay out of the model); rule 8a | done | osvbng tests/67-load-steady "PPPoE Sessions Were Brought To Their Owners As This Card Allows", on the ConnectX-5 and with `steering:software` on the X520 |
| SUS-5 | A frame the hand-off cannot place (the owner's frame queue full) is dropped and counted by name, never worked on the wrong worker | ADR 0060 point 3; bng_pppoe_input `HANDOFF_CONGESTION` | done | osvbng tests/67-load-steady "PPPoE Subscribers Hold The Mix Spread In Software": the full-queue drops of both nodes are read and are none |
| SUS-6 | The spread survives a session moving to another worker for its QoS, and a switchover: the owner is the session's, the same on every member of a group | rule 10; ADR 0062 point 5 | open | - |
| SUS-7 | The steady load case for PPPoE runs at IPoE's rate, and the search by worker count is published for PPPoE with what bounds it | ADR 0116; docs/hardware/throughput.md | open | osvbng tests/67-load-steady "PPPoE Subscribers Hold The Mix With Nothing Lost" at 15 Gb/s; docs/hardware/throughput.md. The steady case is there; the search by worker count waits for the TRex client (osvbng #710) |

## Options the spec leaves open, and the choice

No standard governs this; the options are ours.

1. **The hand-off the plugins already have.** Every session has an
   owner worker, chosen at its add by `bng_qos_owner` from a seed of
   its table and address, and bng_pppoe's and bng_ipoe's input nodes
   already hand a packet of a session with an upstream policer to
   that owner through the node's frame queue, where it is looked up
   again. A session without a policer is worked where it arrived.
   Spreading is then one more condition under which the same
   hand-off is taken: the session's port does not spread this shape
   and the arriving worker is not the owner. Nothing new crosses
   threads. Its cost is the receiving worker's: it still receives,
   classifies and looks up every frame of the port, and one hop is
   paid a packet. Its ceiling is what one worker can receive and hand
   on, not what it can forward.
2. **Flow rules on what the card does read.** A PPPoE frame's
   Ethernet header and tags are read by every card. A handful of
   rules matching bits of the subscriber's source MAC, each naming a
   queue, would spread sessions in the card at no cost to any worker
   and keep a session on one queue. The matrix tried RSS over a
   PPPoE item (refused on the ConnectX-5) and never tried a match on
   masked source MAC bits; whether mlx5, ixgbe and i40e take it under
   VPP is not known. The queue such a rule names is the card's
   choice, not the session's owner, so a policed session would still
   take its hop.
3. **A card that hashes PPPoE.** An E810 with its PPPoE profile
   hashes on the inner headers. No code, and none in the lab.

They are not exclusive: 2 and 3 are ways for a port to "spread this
shape", which is the condition 1 reads (SUS-3, SUS-4). The choice of
what to build is made after two measurements on the load rig, both
possible with what is merged:

- Option 1 without writing it: give the PPPoE subscribers of
  tests/67 an upstream policer set far above their traffic. Every
  packet is then handed to its owner as option 1 would hand it. The
  PPPoE search by worker count with and without it is the gain and
  the hop's cost.
- Option 2 by hand: the rules created from VPP's flow CLI on the
  ConnectX-5 and the X520, and the queues the frames land on read
  from the port's counters.

## v0 behavior and audited defects

v0's PPPoE plugin had no hand-off and no flow rule: PPPoE upstream
was one worker's there too (osvbng-vpp `v0`, the pppoe plugin's
input node).

## Oracles and real equipment

BNG Blaster's PPPoE subscribers under DPDK are the load (tests/67),
and TRex's once its client has run (osvbng #710). A subscriber's MAC
in both is sequential from a base, so a rule on low MAC bits spreads
them evenly; real CPE MACs share a vendor prefix and differ in their
low octets, which is the same case.

## No-lock-in and resilience answers

A second access protocol: the condition is the port's and the frame
shape's, read in each session plugin's input beside its existing
policer test; L2TP's LNS side arrives as IP and UDP and is spread by
the card today. A second transport: a shape the card does not spread
under a new transport is one more row of what a port spreads, not a
new path. A non-VPP user plane spreads as its own dataplane does;
nothing of this crosses the contract. No policy is the operator's to
set (SUS-4). Resilience: the owner is chosen from the session's
table and address, the same on each member, and a session's frames
arrive at the member that is active; nothing of the spread is state
to move (SUS-6).

## What was built

ADR 0119, after the two measurements and a third: the hand-off alone
lost 2.8 % of the upstream at IPoE's rate, a hand-off at receive lost
none, and a rule in the card a client MAC lost none and leaves the
polling worker nothing to do. All three are kept, each a backstop for
the one before, and the software path is what every card gets.
Upstream VPP's soft-rss was read first and reads no PPPoE.

## Exit

The two measurements, an ADR on what is built, the change in
osvbng-vpp with its pin, tests/67's PPPoE case at IPoE's rate and
the PPPoE table on docs/hardware/throughput.md.
