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
   the bucket with the fewest calls in it. The bucket is not a
   worker: it is the same number on every member of a resilience
   group, and each user plane maps it to a worker of its own, 1 +
   (bucket - 1) % workers (rule 5).
2. **A call's data is worked on its bucket's worker.** bng_l2tp
   hands a data message that arrives elsewhere to that worker through
   its own frame queue, before any lookup. This is the mechanism, on
   every card and with none.
3. **A card that can read the bucket delivers the call there, and
   the hand-off is then never taken.** The dpdk plugin gives the card
   rules (osvbng-vpp patch 0021), made after each start and when the
   local tunnel addresses change, some at a time with the workers
   running. They are an aid: a refusal is logged and the port
   forwards as before.
4. **The 0 in a tunnel id is how a rule tells the two layouts
   apart.** With the L bit the Length field moves both ids two
   octets, and neither card can test the bit and read the ids in one
   rule. Bucket bits that are not 0 at octet 4 of the UDP payload are
   a session id; 0 is a tunnel id, and the session id's are at 6.
5. **An X710 reads both places with its flow director**: 16 rules a
   bucket for a session id at 4 and one for the L layout, 255 a
   family an address.
6. **A ConnectX reads the header as a VXLAN one**, whose VNI is
   octets 4 to 6, in two tables a family on whole octets. It does so
   only once UDP port 1701 is its firmware's as a VXLAN port, which
   the kernel does for a vxlan device with that destination port: the
   user plane makes one, `osvbng-l2tp`, at its first tunnel or
   circuit on a box with a ConnectX port. The device carries nothing.
   The IP hash rules of patch 0018 move to priority 1 so the rule
   that sends L2TP into the tables comes first.
7. **The rules name the local tunnel addresses**, which bng_l2tp
   gives the dpdk plugin, so a subscriber's own UDP flow to port 1701
   keeps the card's hash and its order.
8. **An 82599, and a port with no card behind it, has the hand-off
   alone.** The 82599 compares two whole octets at one offset and no
   bits of them.

Chosen in Brandon's place, each for him to overrule:

9. Four bits. A tunnel holds 61,440 calls and a local address 4,095
   tunnels; `session-limit` and `tunnel-limit` above those are those.
10. The hand-off of point 2 stands on cards that cannot spread,
    against the ruling of 2026-12-22 that no worker stands in front
    of the others: there it is that or one worker for the tunnel, and
    ADR 0119 already does it for PPPoE on an 82599.
11. No port a tunnel. bngblaster speaks 1701 to 1701 alone and the
    rules match the port.

## Consequences

- One tunnel of 32,768 sessions on a ConnectX-5 with eight workers:
  24 Mpps at 128 octets and 23 Mpps at 512, which is 97.9 Gb/s and
  the port's rate, no frame lost, each worker an eighth, where one
  worker carried 4 Mpps. Beside 10 Mpps of plain routed IP, 10 Mpps
  of the tunnel lost nothing.
- No frame of 45 other kinds (PPPoE, IPoE, an L2 line, MPLS, IP)
  changed queue on either card when the rules were added.
- With the hand-off alone the worker a tunnel arrives on is the
  bound: 5 Mpps on the lab's hardware against 4 without it. That is
  a 10G port at frames of 250 octets and more. A node ahead of
  ethernet-input, as bng-pppoe-spread is, would lift it and is not
  built.
- Behind two tags an X710 finds no IP. Its flow director reads the
  ids through the layer 2 payload for one tag layout a port
  (measured), which patch 0021 does not yet ask for: such a tunnel is
  handed off.
- A ConnectX needs its rule tables (CAP_SYS_RAWIO, ADR 0130 point 5)
  and the kernel's vxlan device, which opens UDP port 1701 in the
  user plane's namespace: a host with something else on that port
  keeps the hand-off. The kernel gives the port to every card of the
  namespace that takes VXLAN ports, so an X710 with one port left on
  its kernel driver classes port 1701 as a tunnel on its DPDK port
  too and stops matching its own rules.
- The card reports an L2TP frame as VXLAN with its checksum flags
  unknown. Nothing in the path reads the packet type.
- Ids a CP assigned before this have no scheme. Such a session is
  worked where it arrives, as before, until it ends.
- Resilience: the rules are a port's, made at its start on every
  member alike, and hold no session state. The bucket is in the id
  every member has. A switchover changes nothing.

## Alternatives considered

- **A UDP port a tunnel** (rfc2661 8.1): spreads tunnels, not the
  calls of one, and one tunnel is the requirement.
- **A port a call:** 8.1 forbids it.
- **A rule a session:** an 82599 holds 8,000 and an X710 its flow
  director's table; tens of thousands of sessions do not fit, and
  every session would cost a call to the card.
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
