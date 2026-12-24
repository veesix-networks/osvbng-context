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
- 82599: no rule that reads the session id. The driver took
  `eth / ipv4 / udp / raw offset 46` and the card sent every IPv4 UDP
  frame to the rule's queue whatever the two octets were; 953 frames
  of the other kinds moved. The rule was removed.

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

**82599 (ixgbe).** Its flow director compares two octets at one
offset in the first 64, with one mask bit for both: no bits of a
word, so no bucket. An exact session id a rule would be 8,000 rules
at most, one offset a port (so one of with or without L, one tag
depth, IPv4 alone since IPv6 puts the ids past octet 64), and as
DPDK drives it the octets were not compared at all. Nothing in this
card spreads one tunnel.

**No card to ask** (af_packet in the container rig, virtio, a VF
without the PF's rules). One queue, or queues by 5-tuple.

## The path where the card does not spread

bng_l2tp already hands a packet to its session's owner through the
node's own frame queue when the session has a policer or a scheduler
(ADR 0079 point 6). The owner becomes the bucket's worker for every
session, and the hand-off is taken whenever a packet arrives
elsewhere. On a ConnectX-5 and an X710 it is never taken: the card
delivered the packet to the owner. On an 82599 and where there is no
card it is the spread: the worker the tunnel arrives on reads the
header and hands the packet on, and decapsulation, the session's
checks and the inner forwarding run on the owner. This is ADR 0119's
shape for PPPoE (ADR 0130 point 7), not a node in front of the port.

What the one worker in front then bounds is a clocks figure to
measure, with the load case.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| L2TP-SPREAD-1 | A session id we assign has a bucket, 1 to 15, in its top four bits, and a tunnel id we assign has zero there | this note, "What the header gives us" | open | - |
| L2TP-SPREAD-2 | Buckets are given to a tunnel's calls evenly | Brandon, 2026-12-24 | open | - |
| L2TP-SPREAD-3 | A bucket means the same on every member of a resilience group, and each user plane maps it to a worker of its own | CLAUDE.md rule 5 | open | - |
| L2TP-SPREAD-4 | A session's owner is its bucket's worker, and a packet that arrives elsewhere is handed to it | ADR 0079 point 6, ADR 0119 | open | - |
| L2TP-SPREAD-5 | A ConnectX and an X710 deliver a call's packets to its bucket's queue, with or without L, S and O, IPv4 and IPv6, untagged and behind one tag | measured above | open | - |
| L2TP-SPREAD-6 | Behind two tags a ConnectX does the same for both TPIDs and families, and an X710 for one layout a port | measured above | open | - |
| L2TP-SPREAD-7 | The rules match only what is addressed to a local tunnel address on port 1701, so a subscriber's own UDP flow to port 1701 keeps its hash and its order | this note, "Interference" | open | - |
| L2TP-SPREAD-8 | No frame of another kind changes queue when the rules are added | measured above | open | - |
| L2TP-SPREAD-9 | A rule a card refuses is said once and the port forwards as before | ADR 0130 point 1 | open | - |
| L2TP-SPREAD-10 | The ports stay as they were for the tunnel's life | rfc2661 sec 8.1 | open | - |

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
  above; another outer encapsulation falls to the hand-off.
- A non-VPP user plane: gets ids with buckets and may use them or
  not. Nothing crosses the contract.
- Hardcoded policy: none. Four bits is the wire format of an id, not
  a setting.
- Resilience: the rules are a port's, made at its start on every
  member alike, and hold no session state. A bucket is in the id,
  which every member has; a member with another worker count maps it
  to its own. A switchover changes nothing.

## Exit

- osvbng-vpp: bng_l2tp's perf suite with packets arriving on and off
  their owner; patch 0021's rules on both cards.
- osvbng: `internal/cp/l2tp` id tests; tests/82-card-spread with the
  16 kinds; a load case with one tunnel, every worker receiving and
  no flow losing a packet.
