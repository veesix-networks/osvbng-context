# ADR 0131 - A session id says which worker a call is for, and a card reads it

- Status: Proposed
- Date: 2026-12-24
- Deciders: Brandon

## Context

Every call of one L2TPv2 tunnel has the tunnel's addresses and ports,
so a card gives one receive queue, and one worker, everything a peer
sends through it: the upstream of an LNS and the downstream of a LAC
(osvbng #882; ADR 0079 point 7 stated the limit, ADR 0130 left it
standing). Measured on a ConnectX-5 at 100G: one worker carries 4
million packets a second of one tunnel, 17 Gb/s at 512 octets,
whatever the worker count.

The requirement (Brandon, 2026-12-24): tens of gigabits and tens of
thousands of subscribers through one tunnel or a few, as LAC and as
LNS, untagged, tagged and double tagged, on every card we run and
where there is no card to ask, at the fewest clocks a packet, with
PPPoE, IPoE and L2TP on one port and none disturbing another.

rfc2661 8.1 fixes a tunnel's ports for its life, so a port a call is
not allowed and a port a tunnel spreads tunnels, not the calls of
one. What is ours in every data message we receive, in both roles,
is the tunnel id and the session id (rfc2661 3.1: they are the
recipient's). research/l2tp-one-tunnel-every-worker.md has what each
card can read of them and every measurement below.

## Decision

Proposed by the session that measured it, for Brandon to rule on.

1. **A session id we assign carries a bucket, 1 to 15, in its top
   four bits, and a tunnel id we assign has 0 there.** The twelve
   bits below stay random (rfc2661 9.1). A tunnel's calls are given
   the bucket with the fewest calls in it. Nothing in an id is a
   worker: ids are the same on every member of a resilience group,
   whose worker counts may differ, and last the call's life.
2. **Each user plane maps an id to a worker of its own by the id's
   top octet**, 1 + octet % workers: 240 slots, so the share is even
   at any worker count and more than fifteen workers each have one. A
   card that can match no more than the bucket (an X710) uses 1 +
   (bucket - 1) % workers, and bng_l2tp works a call where either rule
   puts it.
3. **A card delivers a call to its worker's queue wherever it can
   read the id** (osvbng-vpp patch 0021), each its own way:
   - A ConnectX reads the header as a VXLAN one, whose VNI is octets
     4 to 6 of the UDP payload, in two tables a family on whole
     octets, behind any tags. It does so once UDP port 1701 is its
     firmware's as a VXLAN port, which the kernel does for a vxlan
     device with that destination port: the user plane makes one,
     `osvbng-l2tp`, that carries nothing.
   - An X710 matches the bucket with its flow director, 255 rules a
     family an address, and behind two tags through its layer 2
     payload, for the one outer TPID and family the port's
     sub-interfaces ask for: a packet type has one set of offsets.
   - An 82599 compares two whole octets at one offset of the frame,
     so it takes an exact rule a call: 2,047, over IPv4, behind any
     tags. The offset depends on the tags and on the peer's use of
     the L bit, which nothing says in advance, so bng_l2tp tells the
     card where it saw an id.
4. **A port with no card is spread by the kernel** (patch 0022): an
   af_packet interface has a receive queue a worker, and its fanout
   group runs a program of the plugin's that chooses the queue, by
   session id for a tunnel here, by addresses and ports for other IP
   and by MAC addresses for the rest.
5. **What still arrives off its worker is spread at receive**, by
   bng-l2tp-spread ahead of ethernet-input. The worker a tunnel
   arrives on is given none of the port's calls while such workers are
   a quarter of them at most, so a call that grows does not take the
   clocks the others are shared out with. The node comes onto a port
   when a worker meets a thousand such messages, at that event, and
   leaves it when the card has delivered every call for thirty seconds.
   **That thirty seconds is a constant of the product's own** (point
   13). A frame handed over goes on at ethernet-input, since its place
   on the receive arc may be gone by then; bng-pppoe-spread did resume
   the arc, and does the same now, because this node changes the arc of
   a port with subscribers on it.
6. **The control plane puts a tunnel's control messages in order.** No
   card can test the T bit either, so they arrive on several workers. A
   message ahead of its turn is held until the ones before it are here
   (rfc2661 5.8's first option, where the second was taken), up to the
   window we advertise, and never acknowledged while it waits.
7. **The 0 in a tunnel id is how a rule tells the two layouts of
   rfc2661 3.1 apart.** With the L bit the Length field moves both ids
   two octets, and no card can test the bit and read the ids in one
   rule.
8. **The rules name the local tunnel addresses**, which bng_l2tp gives
   both plugins, so a subscriber's own UDP flow to port 1701 keeps its
   hash and its order.
9. **An X710 with a port left on its kernel driver is told to take no
   tunnel port** before a ConnectX beside it is given 1701: its table is
   the whole card's, and its own rules would match nothing.

Chosen in Brandon's place, each for him to overrule:

10. Four bits. A tunnel holds 61,440 calls and a local address 4,095
   tunnels; `session-limit` and `tunnel-limit` above those are those.
11. The spread at receive of point 5 stands where no card can do it,
    against the ruling of 2026-12-22 that no worker stands in front of
    the others: an IPv6 tunnel and calls past 2,047 on an 82599, the
    second two tag layout on an X710, a virtual function.
12. No port a tunnel. bngblaster speaks 1701 to 1701 alone and the
    rules match the port.
13. The thirty seconds of point 5, and the same after which a worker no
    tunnel arrives on any more is given calls again. No frame waits for
    either: a port that keeps the node past its need pays some 50 clocks
    a frame, and every call is on its worker meanwhile. The event that
    could replace the first, the card's rules being in, says nothing of
    a tunnel the rules do not read.

## Consequences

- One tunnel with 32,768 sessions sending, on a ConnectX-5 with eight
  workers: 21 Mpps with no frame lost, 89.4 Gb/s at 512 octets, where
  one worker carries 4 Mpps and 17.0 Gb/s.
- The spread at receive alone: 12 Mpps with none lost, untagged and
  behind two tags, which is 37 Gb/s of the mix. A call at 6 Mpps, more
  than a worker carries, lost frames on its own worker and none on the
  six others.
- A tunnel that first arrives at 10 Mpps on a port whose card does not
  deliver it loses some 5 ms while the node comes on: a member of a
  group at its first switchover. Where the card delivers there is no
  such moment.
- No frame of 45 other kinds (PPPoE, IPoE, an L2 line, MPLS, IP)
  changed queue when the rules were added, and VXLAN on 4789 was
  spread and decapsulated beside them.
- A port with no card had one receive queue whatever the worker count.
  It has one a worker now, 10 MB of locked memory each.
- The 82599's rules take 64 KB of its 512 KB receive buffer.
- A ConnectX needs its rule tables (CAP_SYS_RAWIO, ADR 0130 point 5),
  and a host with something else on UDP port 1701 keeps the spread at
  receive.
- Ids a CP assigned before this have no scheme. Such a session is
  worked where it arrives, as before, until it ends.
- Resilience: a card's rules hold no session state, but for an
  82599's, which every member makes from the sessions it holds. A
  switchover changes none of them.

## Alternatives considered

- **A UDP port a tunnel** (rfc2661 8.1): spreads tunnels, not the
  calls of one, and one tunnel is the requirement.
- **A port a call:** 8.1 forbids it.
- **A rule a session on every card:** tens of thousands of sessions do
  not fit an X710's flow director or an 82599's, and four bits do with
  hundreds of rules. The 82599 has no other way.
- **More of the 82599's receive buffer for rules:** 8,191 calls for
  half of it. Not measured.
- **The card's own L2TP hash** (`RTE_ETH_RSS_L2TPV2`): only the ice
  and iavf drivers implement it, with a DDP package. No card we run.
- **A ConnectX's programmable parser** (the flex item): this card's
  firmware does not offer it.
- **The owner by bucket, so a session with a policer takes no hop:**
  the owner is chosen by the subscriber's address so its NAT mapping
  shares the worker (ADR 0062 point 5), and the address is not known
  when the session id is assigned.
- **Five bits:** 31 buckets, 2,046 rules on an X710 and 2,047 tunnel
  ids.
