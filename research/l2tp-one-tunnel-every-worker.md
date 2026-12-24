# Research note: one L2TP tunnel on every worker (the dataplane's receive spread)

Written before implementation, per ADR 0024.

- Issue: osvbng #882
- Phase 1 step or work package: none, a 1.2.0 item
- Feeds ADRs: 0131

## Question

Every call of one L2TP tunnel is one UDP flow, so a card that picks a
receive queue from addresses and ports gives one worker the whole
tunnel: the upstream of an LNS and the downstream of a LAC are bound
at what one worker carries, whatever the worker count. The
requirement (Brandon, 2026-12-24): tens of gigabits and tens of
thousands of subscribers through one tunnel or a few, as LAC and as
LNS, on every card we run and where there is no card to ask, at the
fewest clocks a packet, with PPPoE, IPoE, LAC and LNS on the same
port at once and none disturbing another.

## Sources read

- rfc2661 section 3.1 (the header: T, L, S, O, P, Ver, the optional
  Length, Tunnel ID, Session ID, optional Ns and Nr, optional Offset)
  and section 8.1 (UDP port 1701, the initiator's and the recipient's
  port, static for the tunnel's life), `research/specs/rfc/rfc2661.txt`.
- DPDK 26.03 source, the version VPP builds:
  `drivers/net/intel/i40e/i40e_flow.c` (the flow director's raw item,
  1478-1514 and 2292-2380), `i40e_fdir.c` (the flexible payload mask,
  1217-1285), `drivers/net/intel/ixgbe/ixgbe_flow.c` (the raw item of
  its flow director, 2246-2300), `ixgbe_fdir.c` (two flexible octets,
  one mask bit for both), `drivers/net/mlx5/mlx5_flow.c` (the VXLAN
  item's check, 3166-3232), `mlx5.c` (`mlx5_udp_tunnel_port_add`),
  `app/test-pmd/cmdline_flow.c` (the raw item's syntax).
- `research/specs/dpdk/nic-mlx5.md` (flex item, VXLAN, the firmware's
  parser profiles), `nic-i40e.md` (flow director, DDP, input sets).
- ADR 0068, 0079 point 7, 0119, 0130; `design/qualified-hardware.md`;
  `research/l2tp.md` ("One outer 5-tuple", rows L2TP-183 to 186).
- osvbng-vpp at c6ff054: `patches/0018`, `plugins/bng_l2tp/bng_l2tp.h`
  (the affinity statement) and `bng_l2tp_input.c`.
- Measurements of 2026-12-24 on the two lab nodes, method below.

Not read: the 82599 and X710 datasheets (register names are DPDK's),
any ice or ConnectX-6 hardware, a vendor LAC or LNS.

## What the header gives us

rfc2661 3.1: the Tunnel ID and the Session ID in a message are the
recipient's. Every data message we receive, as LAC and as LNS,
carries a tunnel id and a session id that we assigned. Nothing else
in the frame differs between two calls of one tunnel, and nothing
else is ours to choose: the ports are static for the tunnel's life
(8.1), so a port a call is not allowed.

So the spread is in the ids. A session id's top four bits are its
bucket, 1 to 15, never 0. A tunnel id's top four bits are 0. A card
that can read those bits names a queue from them; a card that cannot
delivers the tunnel to one queue and the plugin hands each packet to
its bucket's worker.

Why the tunnel id's bits are fixed: with the L bit set the Length
field sits in front and both ids move two octets, so the octets at
offset 4 of the UDP payload are the session id without L and the
tunnel id with it. Whether a peer sets L on data is the peer's
choice. A rule cannot test L on either card that takes rules (below),
so it tells the two layouts apart by the value: bucket bits that are
not zero at offset 4 are a session id, zero is a tunnel id and the
session id is at offset 6.

What that costs: 4095 tunnel ids and 4096 session ids a bucket, so
61,440 calls a tunnel. The bucket is not a worker: it is the same
number on every member of a resilience group, and each user plane
maps a bucket to one of its own workers (rule 5).

## Method

`dpdk-testpmd` from the VPP build's own DPDK, eight receive queues,
`rxonly`, `set verbose 1`, as research/nic-qualification-matrix.md.
The far node sends two sets of frames out of the kernel port cabled
to the card:

- `tests/lib/spread-probe.py`: the 45 kinds of tests/82-card-spread,
  128 flows a kind: IPoE, PPPoE, an L2 line, MPLS, IP from the core,
  and L2TP with ids that follow no scheme, untagged, behind one tag
  and behind two of either TPID.
- `research/l2tp-spread/l2tp-send.py --top`: one tunnel, one 5-tuple
  (1701 to 1701, one address pair, one tunnel id), 256 calls a kind,
  16 kinds: IPv4 and IPv6, untagged, one tag, 0x8100 0x8100 and
  0x88a8 0x8100, with L, with S, with L and S, with O. A call's
  bucket is its index modulo eight plus one and its frame length is
  200 plus its index, so the log shows where each call arrived.

Run A is the card with the rules VPP gives it today (patch 0018),
run B the same with the L2TP rules of `research/l2tp-spread/rules.py`
added. `cmp.py show` prints frames a queue a kind and how many calls
arrived off their bucket's queue; `cmp.py same` counts the frames of
the 45 kinds whose queue differs between two runs.

## Measured

Frames of one tunnel a queue, eight queues. "32 each" is 256 calls
with every one on its bucket's queue.

| Kind of L2TP frame, one tunnel | ConnectX-5 | X710 | 82599 (X520) |
| --- | --- | --- | --- |
| Before, every kind | one queue | one queue | one queue |
| IPv4 or IPv6, untagged, with or without L, S, O | 32 each | 32 each | one queue |
| IPv4 or IPv6, one tag | 32 each | 32 each | one queue |
| IPv4 behind 0x8100, 0x8100 | 32 each | 32 each, when it is the port's one layout | one queue |
| IPv4 behind 0x88a8, 0x8100 | 32 each | one queue, or the port's one layout | one queue |
| IPv6 behind two tags | 32 each | one queue, or the port's one layout | one queue |
| Frames of the 45 other kinds whose queue changed, of 5,760 | 0 | 0 | not applicable |
| Rules, fifteen buckets | 998 | 510, and 255 for a two tag layout | none |

- ConnectX-5 (MT28800, firmware 16.31.1014): all 16 kinds, 4,096
  frames, none off its queue. The 45 kinds arrived exactly where they
  did in run A.
- X710 (i40e): 12 of 16 kinds on their queues with the two tag rules
  in, 4 on one queue (the two tag layouts the port's one set of rules
  does not read). 774 rules held with no refusal. The 45 kinds
  unchanged, but for L2TP whose ids follow no scheme.
- 82599: testpmd cannot ask it. A rule of `eth / ipv4 / udp / raw` is
  taken by the driver's 5-tuple parser (`cons_parse_ntuple_filter`),
  which stops at a UDP item with no fields and never reads the raw one:
  every UDP frame went to the queue, which this note first recorded as
  the card's own limit. It is not. `x520flow.c` asks the flow director
  itself, with the IPv4 mask its parser insists on and a mark, which the
  5-tuple parser refuses: exact session ids arrived on the queues named,
  at octet 46 untagged, 48 with the Length, 50 behind one tag, 2.7 us a
  rule. Two tags match at 54 once the card is in its double VLAN mode
  (osvbng-vpp patch 0019).

## Measured in VPP, with the change built

osvbng-vpp with patches 0021 and 0022, eight workers, a queue each, one
tunnel a family and 256 terminated sessions with the probe's ids.
"Card" is frames given to the call's own worker by the card or the
kernel; "software" is frames that arrived on one worker and were shared
out by bng-l2tp-spread. Every frame of every kind was worked.

| Tags, IPv4 unless said | ConnectX-5 | X710 | 82599 | af_packet, a veth |
| --- | --- | --- | --- | --- |
| None, with and without the Length | card | card | card | kernel |
| One 0x8100 | card | card | card | kernel |
| 0x8100, 0x8100 | card | card | card | kernel |
| 0x88a8, 0x8100 | card | software; card where the port has no 0x8100, 0x8100 | software | kernel |
| None or one, IPv6 | card | card | software | kernel |
| Two, IPv6 | card | software; card where every tunnel is IPv6 | software | kernel |

- An X710 reads the one two tag layout its port's sub-interfaces ask
  for. An 82599 reads one offset, the first bng_l2tp met, and the three
  rows were run a tunnel at a time.
- VXLAN on UDP 4789 beside the ConnectX's rules, 256 flows: spread over
  eight workers and every one decapsulated, with UDP 1701 registered and
  with the host's own vxlan devices on 4789 and 8472 too.

The rate, on a ConnectX-5 Ex at 100G (design/load.md's rig: TRex on the
peer node, the box's CPUs isolated, flow control off at both ends). The
box is an LNS: one tunnel from one address pair in on one port, a random
one of 32,768 sessions a frame, each inner packet checked against its
session and routed out of the other port. A rate passes when the
generator received what it sent and the box decapsulated and sent on the
same count, five seconds a trial.

| Case | Frame | Highest rate with no loss | Next rate tried |
| --- | --- | --- | --- |
| One worker | 512 | 4 Mpps, 17.0 Gb/s | 5 Mpps lost 4.2 million of 25 |
| Eight workers, the card delivers | 128 | 21 Mpps, 24.9 Gb/s | 22 Mpps lost 0.3 million of 110 |
| Eight workers, the card delivers | 512 | 21 Mpps, 89.4 Gb/s | 22 Mpps lost 9.6 million of 110 |
| Eight workers, software | 128 | 12 Mpps, 14.2 Gb/s | 13 Mpps lost 4.8 million of 52 |
| The same behind 0x8100, 0x8100 | 128 | 12 Mpps | 13 Mpps lost 5.9 million of 65 |
| Eight workers, software | 512 | 11 Mpps, 46.8 Gb/s | 12 Mpps lost 4.1 million of 60 |
| LAC, 28,672 bridged subscribers, the card delivers | 128 | 20 Mpps | 22 Mpps lost 1.7 million of 110 |
| The same | 512 | 21 Mpps, 89.4 Gb/s | not tried |
| LAC, software | 128 | 10 Mpps | 12 Mpps lost 3.9 million of 48 |

- **An earlier version of this table said 23 Mpps, 97.9 Gb/s, for 32,768
  sessions.** They were configured, and the generator's session ids, a
  fixed step through the range, reached eight of them. The sessions that
  received are counted now.
- Held: 12 Mpps in software for 30 seconds, 360 million frames, and 8
  Mpps for 35 seconds while the node left the port, 280 million, none
  lost.
- One call at 6 Mpps beside 4 Mpps over the 32,767 others, in software:
  16.9 million frames lost, all on that call's worker. The six others
  worked 3.37 to 3.38 or 3.56 million, 18 or 19 of the 128 slots in use,
  which is their share.
- A tunnel that first arrives at 10 Mpps loses 49,357 frames, 5 ms,
  while the node comes on, and none when it returns after 34 seconds of
  silence. Where in the 5 ms they go is not taken apart.
- The first design handed calls off in bng-l2tp-input, behind the IP
  path, and gave the arriving worker its own share: 5 Mpps.

With the product itself, tests/67-load-steady on the same nodes, a
thousand subscribers of BNG Blaster and the control plane's own ids, none
of 6,000 flows losing a packet in each:

- One tunnel as LNS, 5 Gb/s each way, and 15 into the box: each of eight
  workers worked between 22.2 and 29.8 million of the tunnel's packets.
- IPoE, PPPoE, a LAC's tunnel and an LNS's on one pair of ports, 15 Gb/s
  each way: 4.5 to 7.4 million of the tunnels' packets a worker.
- As a LAC the generator's downstream leaves its LNS as plain IP, so what
  a LAC receives from a tunnel is TRex's rows above and not this suite's.

## How each card does it, and what it cannot

**ConnectX-5 (mlx5).** The card matches nothing in a UDP payload by
offset: the flex item needs a programmable parser
(`PROG_PARSE_GRAPH`), which this card's firmware does not list. It
does parse a VXLAN header behind a UDP port registered with the
firmware, and a VXLAN header's 24 bit VNI is octets 4 to 6 of the UDP
payload: the octets the ids' top bits are in. The kernel registers a
port when a vxlan device with that `dstport` exists
(`ethtool --show-tunnels`: a table of three ports beside 4789). With
1701 registered, rules on the VNI's first octet name a queue, and for
the L layout a second table reads its third octet: whole octets, as
ADR 0130 point 4 found the card needs.

- Without the registration the rules are accepted and match nothing.
- A rule in a table must name the UDP port, or the driver takes it
  for 4789, and a frame no rule of a table matches is dropped, so
  each table ends in a rule that keeps the card's hash.
- The jump into the tables has to outrank the IP hash rules of patch
  0018, whose expansion includes UDP: they move to priority 1.
- The card then reports these frames as `TUNNEL_VXLAN` with the
  checksum flags unknown, never bad.
- The second table needs tables past the card's own, which ADR 0130
  point 5 already gives the user plane (CAP_SYS_RAWIO). Without them
  the first table's rules fit the card's own table and frames with L
  stay on one queue.
- The registration is the kernel's and reaches every card in the
  namespace that offloads UDP tunnel ports. An X710 with one port on
  the kernel driver took it for the whole card and classified 1701 as
  a tunnel on its DPDK port too, after which none of its own L2TP
  rules matched. `ethtool -K <port> rx-udp_tunnel-port-offload off`
  on a kernel port of another card keeps it out.

**X710 (i40e).** The flow director matches up to three fields of the
payload, exactly, with a bit mask on at most two 16 bit words a
packet type, and every rule of a packet type shares one mask. So a
rule reads four bits at offset 4 and four at offset 6 and cannot
test L as well: without L the word at 6 is payload and all 16 values
are enumerated, 16 rules a bucket, and one more a bucket for the L
layout. It is 255 rules a family at fifteen buckets, found by an
exact match, not a walk.

- IP the card finds (untagged and one tag) is matched through the UDP
  packet type, IPv4 and IPv6 each.
- Behind two tags the card finds no IP. The same match works through
  the layer 2 payload, counted from the inner TCI behind 0x8100,
  0x8100 and from the outer TCI behind 0x88a8: the UDP port at 26 or
  30, the ids at 36 or 40. That is one set of offsets a port, so one
  of the four two tag layouts (either TPID, either family) is read
  and the other three stay on one queue.
- The receive path stayed the vector one.

**82599 (ixgbe).** Its flow director compares two octets at one offset
in the first 64, whole: no bits of a word, so no bucket, and an exact
rule a call. The perfect filters are 2,047 for 64 KB of the 512 KB
receive buffer, which is what DPDK asks for. One offset for all rules of
the port, and it depends on the tags and on whether the peer sets L,
which nothing says beforehand: bng_l2tp reads it from the first frames
it shares out and tells the card. IPv4 alone: behind an IPv6 header the
ids are past octet 64.

**No card to ask** (af_packet: a container, a veth). The kernel picks a
queue by its flow hash, which is one for a tunnel, and osvbng opened one
queue anyway. A fanout group can run a program instead
(`PACKET_FANOUT_CBPF`): the plugin's reads the session id for a tunnel of
ours, hashes the addresses and ports of other IP behind up to two tags,
and the MAC addresses of the rest.

**A virtual function** has none of its PF's rules and is not measured:
its tunnel is shared out in software.

## The path where the card does not spread

bng-l2tp-spread is a feature of the port's receive arc ahead of
ethernet-input, as bng-pppoe-spread is (ADR 0119). It needs no table for
the worker: the id says it. The worker a tunnel arrives on is given none
of the port's calls while such workers are a quarter at most; past that
every worker fronts some tunnel and sparing them would leave the calls to
the few others.

A frame handed over goes to ethernet-input and not on along the arc: its
place there is an index of the port's feature configuration, and a change
of the port's features while it is in the ring frees that. The first
build resumed from one so freed and ended VPP when the node left a port
under load.

## The control channel

A card's rule cannot test the T bit, so a tunnel's control messages,
which carry a call's session id once it has one, arrive on several
workers too, and reach the control plane a few microseconds out of
order. rfc2661 5.8 lets a receiver queue them or discard them; osvbng
discarded, so each waited for the peer's retransmission a second later.
With bngblaster's 1,000 calls in one tunnel, 71 were up after two
minutes. Held for their turn, up to the window we advertise: 1,000 in 26
seconds, 594 messages early in one run and not one sent again.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| L2TP-SPREAD-1 | A session id we assign has a bucket, 1 to 15, in its top four bits, and a tunnel id we assign has zero there | this note, "What the header gives us" | done | `TestSessionIdsCarryABucketGivenEvenly`, `TestAllocatedIdsAreRandomNonZeroAndQuarantined` |
| L2TP-SPREAD-2 | Buckets are given to a tunnel's calls evenly | Brandon, 2026-12-24 | done | `TestSessionIdsCarryABucketGivenEvenly` |
| L2TP-SPREAD-3 | A bucket means the same on every member of a resilience group, and each user plane maps it to a worker of its own | CLAUDE.md rule 5 | done | tests/67-load-steady One Tunnel's Calls Reach Every Worker With The Box As LNS on eight workers and tests/82-card-spread on six, one id scheme; tests/48-l2tp-switchover moves the calls between members |
| L2TP-SPREAD-4 | A call's data is worked on its bucket's worker, and a packet that arrives elsewhere is handed to it before any lookup | ADR 0079 point 6, ADR 0119 | done | tests/67-load-steady One Tunnel's Calls Reach Every Worker With The Box As LNS, Every Protocol Holds The Mix At Once On The Same Ports |
| L2TP-SPREAD-5 | A ConnectX and an X710 deliver a call's packets to its bucket's queue, with or without L, S and O, IPv4 and IPv6, untagged and behind one tag | measured above | done | tests/82-card-spread Frames Of Every Kind Arrive On Every Worker, the kinds L2TP to the box, on a ConnectX-5 and an X710; `TestRegisterL2TPPortMakesAVxlanDeviceOnPort1701AndBringsItUp`, `TestTheCardsAreGivenL2tpsPortOnceWhereAPortIsAConnectX` |
| L2TP-SPREAD-6 | Behind two tags a ConnectX does the same for both TPIDs and families, and an X710 for one layout a port | measured above | done | the same case, the kinds behind two tags; an X710's 0x88a8 and IPv6 layouts by hand |
| L2TP-SPREAD-7 | The rules match only what is addressed to a local tunnel address on port 1701, so a subscriber's own UDP flow to port 1701 keeps its hash and its order | this note, "Interference" | open | measured on the X710 with testpmd: the same frames to another address kept the card's hash; no suite case yet |
| L2TP-SPREAD-8 | No frame of another kind changes queue when the rules are added | measured above | done | tests/82-card-spread, the 45 other kinds spread as before with the rules in; tests/67-load-steady Every Protocol Holds The Mix At Once On The Same Ports |
| L2TP-SPREAD-9 | A rule a card refuses is said once and the port forwards as before | ADR 0130 point 1 | open | patch 0021 logs the first refusal and removes its rules; not exercised |
| L2TP-SPREAD-10 | The ports stay as they were for the tunnel's life | rfc2661 sec 8.1 | done | unchanged: `TestL2tpPeerPortChangesInPlace` |
| L2TP-SPREAD-11 | A control message that arrives ahead of its turn is held for it, up to the window we advertise, and not acknowledged while it waits | rfc2661 sec 5.8 | done | `TestAMessageAheadWaitsForItsTurn` |

## Options the spec leaves open, and the choice

- **A port a tunnel** (8.1 allows it). Not taken. It spreads tunnels
  and not the calls of one, bngblaster ignores anything but 1701 to
  1701, and the rules above match the port.
- **Where the bucket is.** The top bits: a ConnectX matches whole
  octets, and the top octet of the session id is the VNI's first
  without L and its third with it.
- **How many bits.** Four. Five would be 31 buckets and 2,046 rules
  on an X710, with 2,047 tunnel ids.

## Interference

- The rules read octets 4 to 7 of anything sent to UDP port 1701. A
  subscriber's own flow to that port, a CGNAT port among them, would
  be steered by payload that changes a packet, and reordered. So the
  rules carry the local tunnel addresses (L2TP-SPREAD-7): on a
  ConnectX the jump into the tables, a rule an address; on an X710
  the destination address joins the rule's input set, so its rules
  are 255 a family an address.
- L2TP that is not ours, forwarded through the box, has a constant
  session id a flow and stays in order whichever queue it takes.

## v0 behavior and audited defects

v0 had no L2TP dataplane of its own and nothing to port.

## Oracles and real equipment

- bngblaster 0.9.30 sends 1701 to 1701 only and, as an LNS, puts our
  session id in what it sends: it can drive the LAC's receive. An
  LNS's receive needs a LAC generator: bngblaster's LAC mode, or the
  probe's frames at rate.
- Whether a vendor LAC or LNS sets L on data is not read. Both
  layouts are covered, so it changes nothing but which rule matches.

## No-lock-in and resilience answers

- A second access protocol: nothing here names one. The ids are the
  L2TP component's.
- A second transport: the tunnel's outer tags are read as measured
  above; another outer encapsulation falls to the spread at receive.
- A non-VPP user plane: gets ids with buckets and may use them or
  not. Nothing crosses the contract.
- Hardcoded policy: none. Four bits is the wire format of an id, not
  a setting.
- Resilience: the rules are a port's, made at its start on every
  member alike, and hold no session state. A bucket is in the id,
  which every member has; a member with another worker count maps it
  to its own. A switchover changes nothing.

## Exit

- osvbng-vpp: patches 0021 and 0022 and bng-l2tp-spread, measured as
  above.
- osvbng: tests/67-load-steady, tests/82-card-spread on the three cards,
  tests/45 to 48, and the unit tests the ledger names.
- Open: a refused rule (L2TP-SPREAD-9) was not provoked, and a flow of a
  subscriber's own to port 1701 (L2TP-SPREAD-7) is no suite's case.
