# ADR 0079 - bng_l2tp's dataplane shape: one input on UDP 1701 for both families, sessions without interfaces, the LAC bridge by next arcs, the arriving worker with a handoff only for stateful sessions, the IPv6 checksum always on, the same QoS on a handed-off session

- Status: Accepted (2026-12-02, Brandon: D5 and D6 of
  research/l2tp.md and Q1 to Q7, Q10, Q11, Q13, Q14 and Q15 of the
  grilling for vbng #543, through the question tool, every
  recommendation taken; Q14's way round the worker limit corrected
  in Q15 and accepted; point 6's rule for an LNS session confirmed
  as Q16)
- Date: 2026-12-02
- Deciders: Brandon
- Amended by: ADR 0081 point 2 (point 12: on a bridged session the
  plugin follows the S bit of the LNS's data) and its correction of
  point 7's cross-reference, which is to point 16
- Issue: vbng #543
- Research: research/l2tp.md, "The data channel", "What the tree
  already holds" (bng_punt, bng_pppoe, the plugin guide), "The UDP
  checksum and the flow label over IPv6", "Vendor material"
- Amends: ADR 0069 point 5 (what a backup member forwards), ADR
  0074 point 8 (the service attributes of a handed-off session)
- Ledger: L2TP-4 to L2TP-17, L2TP-107 to L2TP-113, L2TP-183 to
  L2TP-188, L2TP-DS-13, L2TP-RAD-51, L2TP-U6-1 to L2TP-U6-14,
  L2TP-TR-1 to L2TP-TR-4, L2TP-TR-8, L2TP-TR-9, L2TP-TR-20 to
  L2TP-TR-23

## Context

Without this decision the plugin's node graph, its worker ownership
and its IPv6 checksum rule would be settled in osvbng-vpp code, and
the design doc could not map the ledger (ADR 0024). ADR 0069 to 0078
fix what the CP does and what the contract carries; none says what
the dataplane looks like.

What the tree holds today (read on 2026-12-02 at osvbng-vpp 1fad18a):

- `bng-punt-l2tp` registers UDP 1701 for IPv4 only, assumes a 20
  octet IPv4 header, punts every T=1 packet on an interface with the
  L2TP punt enabled without looking at a tunnel, and sends T=0 to a
  next arc named `l2tpv2-input`, v0's node name, which no plugin
  provides.
- bng_pppoe has no interface per session (ADR 0034, ADR 0036): a
  session is a pool entry found upstream by a bihash and downstream
  by a DPO on the subscriber's routes, with its own encap nodes. It
  holds nothing for a LAC. Its owner worker is chosen through
  bng_qos (ADR 0060 point 3) and a packet is handed off only when
  the session has a policer or a scheduler. Its backup gate stops
  the offloaded LCP echo and nothing else: "Forwarding is not gated:
  a backup implements everything but the offloaded control
  messaging (TR-459 4.4.1)".
- bng_qos's policer meters a length and reads the IP header only to
  mark; its scheduler always reads the DSCP from the IP header it is
  pointed at.
- VPP 26.06's `ip6-local` and `ip4-local` both accept a UDP packet
  with a zero checksum and drop a bad non-zero one before a port
  node sees it; both send a fragment to their full reassembly node;
  `udp_register_dst_port` is one table per family keyed by port for
  every local address in every table. VPP's own tunnels (vxlan,
  gtpu, geneve) compute the IPv6 outer checksum in software.

v0's plugin (osvbng-vpp ff25936, research/l2tp.md "v0 behavior"): an
interface per LNS session created at the ICRQ, two global tables
keyed without a port or an instance, no handoff and no owner, IPv4
only, UDP checksum always zero, outer id zero, every packet through
`ip4-lookup` in table 0, and a bridged LAC session with no QoS and
no counters.

The texts. rfc2661 8.1: the checksum "MUST be enabled for both
control and data messages" by default, with an option to disable it
for data, and the ports and addresses "MUST remain static for the
life of the tunnel". rfc8200 8.1: over IPv6 a sender must compute
the UDP checksum and "IPv6 receivers must discard UDP packets
containing a zero checksum", with an exception for a tunnel protocol
that enables zero-checksum mode per port under rfc6936; rfc6935 and
rfc6936 never name L2TP, and rfc6936 section 5 requirement 5 demands
an integrity check of its own when the payload is not IP. rfc8200
section 5: only the source fragments. rfc6437 section 3 and rfc6438
section 3: a source and a tunnel endpoint SHOULD set the flow label,
the same for every packet of a user flow.

What others do (research/l2tp.md, "Vendor material" and the
additions of this issue, documentation and source, none checked on
a device). Linux sends the checksum and refuses zero on IPv6 by
default and sets no flow label; an L2TPv2 tunnel is one flow hash
there. Juniper and Nokia add the tunnel and session id to the hash
of hardware LAG and ECMP only. No implementation read varies the
source port per session. On a LAC session Cisco classifies on the
embedded IP ToS, polices and marks, with no queueing; Nokia LAC
hosts carry an sla-profile and a sub-profile with policer and
scheduler; RtBrick polices upstream as for any subscriber and queues
downstream from the subscriber's profile.

## Decision

**bng_l2tp is one plugin that owns the one input on UDP 1701 for
both families, the tunnel and session tables, the encap and the two
ends of the LAC bridge. A session has no interface. A packet is
worked on the worker it arrives on and is handed off only when its
session holds per-packet state. Over IPv6 the UDP checksum is always
sent and required. A handed-off LAC session carries the QoS of a
terminated one.**

1. **One input, both families.** bng_l2tp registers UDP 1701 for
   IPv4 and IPv6, under the barrier (the plugin guide's trap), with
   `bng-l2tp-input4` and `bng-l2tp-input6`. bng_punt's
   `bng-punt-l2tp` node, its `l2tpv2-input` arc and the L2TP member
   of its per-interface enable are removed (a bng_punt api version
   step; ADR 0073 point 5 already refuses a core interface that
   lists L2TP). The input parses the header by its bits (L2TP-4 to
   L2TP-17): Ver other than 2 is dropped and counted (L2TP-11,
   L2TP-188), T=1 goes to the control path of ADR 0080, T=0 to
   decap. A global port registration is not enablement: a packet
   that matches no tunnel and no tunnel group is dropped and
   counted in the node.
2. **The tables and the source check.** One bihash, written only by
   binapi handlers, read by every worker. A tunnel is found by
   (table, family, local address, local tunnel id) and a session by
   the same with its local session id. On a hit the packet's source
   address and source port must be the tunnel's peer, or it is
   dropped and counted (L2TP-185; rfc6935 4.1's 5-tuple context).
   The peer's port is the one learned from the SCCRQ or SCCRP and
   changed in place on the tunnel (ADR 0073 point 1); until it is
   learned only the address is checked.
3. **No interface per session.** An LNS session is a pool entry: its
   subscriber routes resolve through a DPO to `bng-l2tp-encap4` and
   `bng-l2tp-encap6`, and its decapsulated IP goes to `ip4-input` or
   `ip6-input` with the session's table, exactly as bng_pppoe (ADR
   0034, ADR 0036). The source check, the MSS clamp, the counters
   per family and direction and the offloaded LCP echo of an LNS
   session are bng_pppoe's rules applied to the L2tpSession's PPP
   link fields. PPP that is not IPv4, IPv6 or an offloaded echo is
   punted as `PROTOCOL_PPP` (ADR 0080). v0's interface per session
   is not carried over.
4. **The receive rule for PPP.** Per packet (rfc1662 3.2): a leading
   0xFF 0x03 is skipped when present, an offset pad is skipped, a
   protocol field with an odd first octet is the compressed form.
   Transmit always writes 0xFF 0x03 and never the Length bit or an
   offset (research/l2tp.md, "The data channel").
5. **The LAC bridge is two next arcs.** Upstream, `bng-pppoe-input`
   sends every PPP frame of a session whose handoff member is set,
   LCP included, to `bng-l2tp-bridge-encap` by node name, with the
   tunnel's handle and the peer's session id in buffer metadata; no
   frame of a bridged session is punted and it has no offloaded echo
   (L2TP-TR-9). Downstream, the input finds the session entry, whose
   mode is bridged, and sends the PPP frame to
   `bng-pppoe-bridge-encap` by node name with the PPPoE session's
   handle. A bridged session is one upsert in each plugin (rule 12),
   each naming the other's object by the handle its add returned;
   the handles are the driver's and never leave it (rule 5). Either
   arc absent, the capability is false and the add is refused.
6. **Worker ownership.** An L2TPv2 tunnel is one outer 5-tuple, so
   everything a peer sends arrives on one worker. The input and the
   decap run on the arriving worker with read-only lookups. A
   session that has a policer, a scheduler or a transmit Ns has an
   owner chosen by bng_qos's rule (ADR 0060 point 3, ADR 0062 point
   5: the seed is the session's IPv4 address and table, else its
   index). An LNS session has no access port, so the rule's
   candidates are every worker, and it joins no port tree, which is
   rooted at an access logical port (ADR 0060 point 5): its
   scheduler shapes the subscriber alone. A packet off its owner is
   handed off through the node's own frame queue, drop on
   congestion counted. A session with none of the three takes no
   hop. A bridged session's owner is the PppoeSession's, port tree
   included.
7. **The stated limit, and the way round it.** A tunnel whose
   sessions have no QoS is bound to one worker's rate in the
   direction that arrives from the peer; for a LAC that is the
   downstream of every subscriber behind one LNS address. The rate
   is a measured row (point 15). Tunnels to one LNS from one group
   share the 5-tuple whatever their Tunnel-Assignment-ID, so the way
   round is more resilience groups, each with its own local address
   (ADR 0069 point 3), or more LNS addresses. A spread of one
   tunnel's sessions across workers by a hash of the session id is
   deferred; reopened by a deployment whose measured tunnel exceeds
   one worker. RSS on the L2TPv2 header (DPDK's
   `RTE_ETH_RSS_L2TPV2`) is a hardware qualification question (ADR
   0068) and was not read per NIC.
8. **Encap and the outer path.** The UP builds the outer headers
   (ADR 0073 point 6). A tunnel holds a forwarding object that
   tracks its peer's route in the tunnel's network instance, so an
   encapsulated packet goes to the adjacency with no lookup per
   packet and follows a route change or ECMP; a tunnel whose peer
   has no route drops and counts at the tunnel. Outer IPv4: TTL 64,
   the DF bit from the tunnel (ADR 0075), an id that is not a
   constant when DF is clear. The outer DSCP is the tunnel's control
   DSCP or the session's DSCP when set and zero when not (ADR 0078
   point 9, L2TP-DS-13). The source port is 1701 and the destination
   the peer's learned port (L2TP-183, L2TP-184).
9. **The UDP checksum.** Control is always checksummed in both
   families (L2TP-187). Data over IPv4 follows the tunnel's checksum
   flag (ADR 0075's leaf, on by default); a received zero is
   accepted and a non-zero one is verified by `ip4-local`. Over
   IPv6 the checksum is always computed, data and control, a zero
   result sent as 0xFFFF, and a received zero is dropped and counted
   by bng_l2tp, because `ip6-local` lets it through (L2TP-U6-1 to
   L2TP-U6-4). The checksum leaf has no effect on an IPv6 tunnel and
   the module's description says so. rfc6936's zero-checksum mode is
   not offered (L2TP-U6-5 to L2TP-U6-9): no text enables it for
   L2TP, the payload is PPP, and nobody has asked. The checksum is
   handed to the NIC where the interface offloads it and computed in
   the node where it does not.
10. **The IPv6 flow label.** A session's outer flow label is computed
    once at session add from the tunnel's and the session's ids and
    written on every data packet of the session; control packets
    carry a label computed from the tunnel's ids (L2TP-U6-12 to
    L2TP-U6-14). There is no inner parse and no state. IPv4 has no
    equivalent field.
11. **Oversize packets.** An outer IPv4 packet above the path's MTU
    is fragmented when DF is clear and dropped and counted when it
    is set. An outer IPv6 packet above it is fragmented by us as its
    source through `ip6-frag` and counted (L2TP-U6-10, L2TP-U6-11),
    the same outcome as IPv4 with DF clear. Fragments addressed to
    us are reassembled by VPP's local reassembly before the input
    sees them. The operator documentation still says to size the
    core MTU for the tunnel overhead: fragmentation is a slow path.
12. **Data sequencing.** Ns is written while the session's flag says
    so, from a counter the session's owner alone writes (point 6);
    a received Ns is parsed and ignored, Nr ignored (L2TP-107 to
    L2TP-113, L2TP-16). The counter restarts at a switchover, ADR
    0069 point 6's stated limit.
13. **The backup member** (amends ADR 0069 point 5). A backup holds
    every tunnel and session with its QoS, as TR-459 4.4.1 requires
    of a backup. Data that arrives is forwarded: no gate is tested
    per packet, and what is in flight at a switchover is not lost.
    In steady state nothing arrives, because the group's address is
    advertised by state. The offloaded LCP echo of an LNS session is
    gated in the plugin by the session's group, by name, as
    bng_pppoe's (L2TP-TR-23); control is ADR 0080's. ADR 0069 point
    5's "it forwards nothing for the tunnel" is replaced by this
    point; the rest of that point stands.
14. **The service attributes of a handed-off session** (answers ADR
    0074 point 8). A handed-off session carries the policers and the
    downstream scheduler of its service profile and the two rate
    VSAs, CoA-mutable as for any session (ADR 0060). Upstream the
    policer runs in `bng-pppoe-input` on the session's owner before
    the bridge arc; downstream the policer and the scheduler's
    enqueue run in `bng-pppoe-bridge-encap` on the downstream owner.
    The bridge reads the PPP protocol field (point 4's rule) to find
    an inner IPv4 or IPv6 header for the scheduler's class and for a
    MARK_DSCP action, which marks the inner header. A frame that is
    neither is never policed and takes the scheduler's best effort
    class: the subscriber's LCP, authentication and NCP frames are
    not dropped by a policer. The session is counted as the
    PppoeSession it is (ADR 0073 point 9), which is where its
    accounting octets come from. Every other service of the profile
    has nothing to act on at a LAC and is not applied, and is never
    a refusal, because one profile serves the terminated and the
    handed-off subscribers of a circuit: NAT, the source address
    check, the MSS clamp, the IPv6 RA and address assignment
    (L2TP-RAD-51). The entity of a handed-off session carries none
    of them.
15. **Binapi and capabilities.** Tunnel and session adds are
    upserts, deletes of the absent succeed, a re-assert is no call,
    and a peer's learned id and port, a rate and the bridge member
    are changes in place (rule 12). The capability query reports the
    LAC bridge, the LNS mode, each underlay family, data sequencing
    and the DSCP marking (ADR 0073 point 8). The plugin's header
    states its affinity: arriving worker, handoff to the owner for
    stateful sessions.
16. **Measurement gates the merge** (rule 4). The osvbng-vpp PR
    records release build Clocks/Packet from `make vpp-perf` for the
    LNS decap and encap, the bridge in both directions, each in both
    families, with the IPv6 and the IPv4 checksum on and the IPv4
    one off, and the handoff cost, against a budget the design doc
    states from bng_pppoe's rows for the same work and answers the
    seven questions of research/vpp-dataplane-performance.md. A row
    above the budget fails the merge. Hardware numbers, the one
    worker tunnel rate of point 7 among them, come from hw.yml's
    perf job at the tag (ADR 0063), never per PR.

### The five questions

- A second access protocol: the plugin terminates PPP inside a
  tunnel and bridges PPP into one; a second PPP access bridges
  through the same arc, and nothing here names PPPoE outside the
  two arc names.
- A second transport: the tunnel is routed in a network instance by
  a tracked forwarding object; what carries the instance is the
  instance's business.
- A non-VPP UP: the contract asks for a tunnel, a session, the
  checksum rule, a DSCP and the same QoS; the nodes, the handles,
  the owner and the flow label's hash are this plugin's own.
- Hardcoded policy: none. TTL 64 and port 1701 are the protocol's
  and the stack's; the checksum over IPv6 is rfc8200's default, not
  a choice; DF, the IPv4 checksum, the DSCPs and the rates are
  leaves.
- Backup here, active elsewhere, both directions: point 13. The
  same entities on every member, no per-packet gate, the echo gated
  by the group, no L2TP-specific path.

## Consequences

- osvbng-vpp gains bng_l2tp, bng_pppoe gains the bridge member of a
  session, one arc out and one node in, and bng_punt loses its L2TP
  node. bng_srg is not consulted on the packet path.
- An IPv6 tunnel pays a checksum over every data packet where the
  NIC does not offload it; the perf rows show the price.
- An unpoliced wholesale tunnel is one worker in one direction until
  the spread is built. The operator documentation states the limit
  and the way round it.
- A core left at 1500 octets fragments every full-size subscriber
  packet of a LAC in either family; a counter shows it.
- research/l2tp.md gains the L2TP-U6 rows, and its "data activity
  per tunnel" and `l2tpv2-input` statements are stale and marked.
- The design doc (the next issue) maps every ledger id above to a
  node and a test and states the budget of point 16.

## Alternatives considered

- **bng_punt keeps port 1701 and gains a tunnel filter:** two tables
  to keep in step for every tunnel and two calls per change.
- **Hand every data packet off by a hash of its session:** a frame
  queue hop for every packet of every session from the first
  commit, for a limit not yet measured.
- **An interface per session:** v0's shape; ADR 0034 and ADR 0036
  already removed it for PPPoE and IPoE.
- **rfc6936 zero-checksum leaves for IPv6:** two leaves and the
  rfc6936 requirement set for a mode no text gives L2TP and no
  operator asked for.
- **Flow label zero, or a label per inner flow:** one flow on the
  core in both families, or an inner parse per packet.
- **A data gate on the backup member:** ADR 0069's first wording; a
  load per packet and the loss of what is in flight, against TR-459
  4.4.1.
- **Policers only, or no QoS, on a handed-off session:** one profile
  could not serve both outcomes on a circuit, or the wholesale
  subscriber is limited only by its LNS.
- **Refusing a profile with L3 services for a handed-off session:**
  forces a LAC-only circuit and profile.
- **Dropping an oversize outer IPv6 packet:** a silent black hole on
  a core that was not resized.
- **A lookup per packet for the outer header:** one more node and
  lookup on every packet, v0's path.
- **Accepting a tunnel's packets from any source port:** tolerates
  a rebinding NAT against L2TP-185 and weakens the injection check.
