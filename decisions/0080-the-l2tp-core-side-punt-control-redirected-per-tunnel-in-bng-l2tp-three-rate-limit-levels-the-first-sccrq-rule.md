# ADR 0080 - The L2TP core-side punt: control redirected per tunnel inside bng_l2tp, three rate limit levels with one writer each, the first SCCRQ's rule, the backup member's copy dropped at the driver

- Status: Accepted (2026-12-02, Brandon: Q1, Q7, Q8, Q9, Q11, Q12
  and Q15 of the grilling for vbng #543, through the question tool,
  every recommendation taken; point 3's leaf names confirmed as
  Q17)
- Date: 2026-12-02
- Deciders: Brandon
- Amended by: ADR 0081 (the cross-reference of point 6 is to ADR
  0073 point 6); ADR 0084 point 9 (point 5: the descriptor of a
  held tunnel's control message carries the peer's address and port
  in front of the message, as a first SCCRQ's does; the punt's
  shared memory protocol is version 4)
- Issue: vbng #543
- Research: research/l2tp.md, "TR-459 on L2TP", "What the tree
  already holds" (bng_punt, the driver), "Vendor material"
- Amends: ADR 0073 points 1, 4 and 5 (the rate limit fields join the
  revision; where the filter and its policer sit), ADR 0075 (two
  optional pairs of leaves)
- Ledger: L2TP-5, L2TP-11, L2TP-185, L2TP-TR-5, L2TP-TR-10 to
  L2TP-TR-18, L2TP-TR-23

## Context

Without this decision any sender to UDP 1701 on a core interface
reaches the CP. bng_punt punts every T=1 packet received on an
interface with the L2TP punt enabled, IPv4 only, without looking at
a tunnel, an address or a table, under one token bucket per protocol
per thread (500 packets a second and a burst of 50 for L2TP, the
rate divided by the thread count). One peer, or a spoofed SCCRQ
flood, drains it for every tunnel on the node. The enable installs
no receive route. The punt descriptor names an interface and nothing
else, the driver turns a core interface arrival into a CoreInterface
id, and the backup gate in the driver tests VLAN arrivals only, so
an L2TP control packet would never be gated by group state.

ADR 0073 point 5 decided that the redirect is implied by the
entities: a UP redirects the control messages of every L2tpTunnel it
holds and a first SCCRQ that matches an L2TP-transport circuit, and
nothing else on port 1701. It left "where the filter and its policer
sit in the dataplane, and R-54" to this ADR. ADR 0073 point 6 put
the payload at the L2TP header and addressed it to the tunnel's
entity.

TR-459 5.2. R-52 (L2TP-TR-16): the redirect is "only specific
control packets per match criteria", as fine as a subscriber or as
coarse as the node. R-54 (L2TP-TR-18): "The DBNG-UP MUST be able to
perform rate limiting on the control packets per match criteria".
R-53 (L2TP-TR-17): "The CUPS protocol MUST allow the DBNG-CP to
signal the DBNG-UP the priority of specific control messages per
match criteria". 4.5.24: the first SCCRQ of an LNS "is received
through the CPR interface following the common packet redirect
rule", after which the CP programs rules "to only accept particular
tunnels".

What others do (documentation, none checked on a device): Junos DDoS
protection polices L2TP as a protocol group and per packet type in
aggregate; IOS XR LPTS has static policers per flow type; SR OS's
distributed CPU protection lists no L2TP protocol. None read polices
per tunnel or per peer.

## Decision

**The filter is bng_l2tp's tunnel lookup. Control is rate limited at
three levels, a bucket per tunnel, a bucket per LNS tunnel group for
first SCCRQs and the protocol's aggregate above both, each bucket
with one writer. A backup member's copy is dropped at the driver
edge. R-53 is a recorded gap of the whole punt path with its own
issue.**

1. **Where the filter sits.** In `bng-l2tp-input4` and
   `bng-l2tp-input6` (ADR 0079 point 1). A T=1 packet is redirected
   in exactly two cases and dropped and counted in every other:
   - its tunnel id finds a tunnel this UP holds, by ADR 0079 point
     2's key and source check;
   - its tunnel id is zero, its destination is the local address of
     an L2TP-transport circuit in that circuit's network instance,
     and its source address is within the circuit's allowed peers.
     This is the first SCCRQ's default rule (L2TP-TR-12): the only
     control message whose header carries tunnel id zero.
   Nothing is enabled per interface, and receivability is the
   group's local address, which every member owns (ADR 0069 point
   2), not a route the punt installs. A retransmitted SCCRQ still
   carries tunnel id zero and still takes the default rule; the CP
   matches it to the tunnel it applied by the peer's address, port
   and Assigned Tunnel ID.
2. **Three levels.** A redirected packet is charged, in this order:
   the bucket of its tunnel, or of its tunnel group's circuit for a
   first SCCRQ; then bng_punt's aggregate bucket for the protocol,
   unchanged. A packet refused by the first is not charged to the
   second, so a flooding peer or a spoofed SCCRQ storm spends its
   own bucket and not the node's (L2TP-TR-18).
3. **The rates are the operator's.** The tunnel profile gains
   `control-rate` and `control-burst` (packets per second and
   packets) for a tunnel that uses it, and the LNS tunnel group
   gains `setup-rate` and `setup-burst` for its first SCCRQs. Each
   pair is optional and has no default: unset, that level does not
   exist and the aggregate is the only limit, which is today's
   behaviour. A rate without its burst, or a burst without its
   rate, is refused; no burst is derived (rule 8a, ADR 0060 point
   1's precedent). No text gives a figure to default to.
4. **One writer per bucket.** A tunnel, and a tunnel group's
   circuit, has a control owner thread the plugin chooses at add. A
   control packet that arrives elsewhere is handed to it through
   the input node's frame queue before it is charged, so the rate
   enforced is the rate configured whatever the worker count and
   wherever RSS lands the peer. The hop is paid by control packets
   only. The owner is the plugin's and never leaves it (rule 5).
5. **What is punted and how it is named.** The packet goes to
   bng_punt's ring through `bng-punt-shm-tx` with the buffer at the
   L2TP header (ADR 0073 point 6) and a descriptor that carries the
   plugin's handle of the tunnel, or of the circuit with the peer's
   address and port for a first SCCRQ. PPP of an LNS session that
   is not data or an offloaded echo is punted the same way as the
   PPP protocol with the session's handle, the buffer at the PPP
   protocol field; it is charged to the aggregate of that protocol
   only. The driver resolves a handle to the entity id it applied
   and drops and counts what it cannot resolve (rule 5); it never
   sends an arrival without an identity. The descriptor's new
   fields are a version step of the punt's shared memory protocol.
6. **The other direction.** A `CpFrame` addressed to a tunnel or a
   session entity (ADR 0071 point 6) leaves `bng-punt-egress` by a
   next arc, by node name, to bng_l2tp's encap with the handle; the
   plugin builds the outer headers, the checksum and, for PPP, the
   data header with 0xFF 0x03 and the Priority bit (L2TP-10, ADR
   0079 points 8 and 9). A frame for a session that sends Ns is
   handed to the session's owner first.
7. **The backup member's copy.** A backup member holds the tunnel
   and matches the same packets; in steady state none arrive. The
   driver drops and counts a redirected packet whose tunnel's or
   circuit's group is backup on this member, at the edge where it
   already drops a backup port's punts, so the CP never sees a
   message twice and no group state is added to bng_punt or tested
   per packet (ADR 0069 point 5, L2TP-TR-23's control half). The
   driver's gate learns the group from the entity the arrival names
   instead of from a port.
8. **The contract.** The fields join ADR 0073's one revision:
   L2tpTunnel gains the control rate and burst, the L2TP member of
   `AttachmentCircuit.transport` gains the setup rate and burst.
   `PuntPolicer` stays the per-protocol aggregate. A UP advertises
   per-tunnel control rate limiting with the L2TP transport
   capability; an entity that names a rate on a UP without it is
   refused by name.
9. **R-53 is a recorded gap.** Nothing in the contract signals a
   priority for any punt protocol and bng_punt's ring is one FIFO
   per thread. Point 2 gives the effect of TR-459's own example, an
   established tunnel's control ahead of a peer yet to be accepted,
   but it is not a signalled priority. L2TP-TR-17 stays open with
   this reason. The gap is the whole punt path's and is vbng #547,
   a research issue covering DHCP, PPPoE and L2TP together.

### The five questions

- A second access protocol: the levels are "an entity's bucket,
  then the protocol's"; nothing in the driver's gate or the
  descriptor names L2TP beyond the handle's kind.
- A second transport: the match is an address in a network
  instance; what carries the instance does not matter.
- A non-VPP UP: it must redirect by tunnel, rate limit per tunnel
  and per circuit, and name what it redirects by entity. Where the
  bucket lives and who writes it are this plugin's.
- Hardcoded policy: none. The two rates have no default and the
  aggregate's is the `PuntPolicer` the CP sets.
- Backup here, active elsewhere, both directions: point 7. The
  same entities on both members, the copy dropped by group state
  at the driver, the CP sending through the serving member (ADR
  0067).

## Consequences

- bng_l2tp carries the buckets and the control handoff; bng_punt
  keeps the ring, the aggregate and the egress, and gains a handle
  in its descriptor and one egress arc.
- The driver gains the L2TP arrival and target resolution, the
  group gate by entity, and the first applier of `PuntPolicer`'s
  sibling fields.
- The osvbng-l2tp module gains four leaves and one verifier rule; ADR
  0075's lists are amended by this ADR.
- An operator who sets no rate is protected by the aggregate alone,
  as every other punt protocol is today.
- A refused SCCRQ costs a tunnel that lives for one retransmission
  cycle (ADR 0073 point 5), bounded by the group's setup bucket
  when it is set and by the profile's tunnel limit per peer (ADR
  0076).

## Alternatives considered

- **The filter in bng_punt:** a second tunnel table kept in step
  with bng_l2tp's, two calls per tunnel change.
- **A per-thread share of each bucket, as bng_punt's aggregate:**
  no handoff, and an enforced rate that depends on the worker count
  and on where RSS lands the tunnel; a small rate divided by 24
  threads is under one packet a second each.
- **Mandatory rates:** two figures every operator must pick with no
  text to guide them.
- **The aggregate and the setup bucket only:** closer to what
  vendors document, and one misbehaving established peer still
  drains the node's bucket.
- **A group gate in the plugin for control:** new state in the
  punt path for a drop the driver already makes at control rate.
- **A priority field decided here:** designed for one protocol
  first and widened later, the lock-in rule 9 bans; it has its own
  issue.
