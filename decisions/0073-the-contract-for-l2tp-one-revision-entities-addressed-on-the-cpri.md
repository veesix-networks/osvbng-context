# ADR 0073 - The contract for L2TP in one revision: the group on the entities, the LAC bridge on the PppoeSession, control and PPP addressed to entities on the CPRi

- Status: Accepted (2026-12-01, Brandon: Q4, Q6, Q7, Q8, Q11, Q12
  and Q14 of the grilling for vbng #533, through the question tool,
  every recommendation taken). Points 1 to 3 amended by ADR 0078:
  the revision also carries a control DSCP on L2tpTunnel and a
  session DSCP on the L2tpSession and on the PppoeSession's L2TP
  bridge. Points 1, 4 and 5 amended by ADR 0080: the revision also
  carries a control rate and burst on L2tpTunnel and a setup rate
  and burst on the circuit's L2TP transport, and the filter and its
  rate limits sit in bng_l2tp's input
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0081 point 2 (point 3: the bridge carries no
  `sends Ns` field; the plugin follows the LNS's data); ADR 0084
  point 9 (point 4: the arrival of a held tunnel's control message
  carries the sender's address and port beside the tunnel's entity
  id, which is how the peer's port is learned)
- Issue: vbng #533
- Research: research/l2tp.md, findings 2 and 3 and "The seam
  changes"
- Amends: design/up-contract.md (the L2TP entities and its open
  item)
- Ledger: L2TP-5, L2TP-10, L2TP-183 to L2TP-187, L2TP-TR-1 to
  L2TP-TR-7, L2TP-TR-12 to L2TP-TR-18, L2TP-TR-20

## Context

The contract has carried `L2tpTunnel` and `L2tpSession` since the
first draft, ported from v0 and never produced by anything. They
name no group, so they cannot be projected (ADR 0069). `local_port`
allows what the punt node cannot receive, and our port is always
1701 (research/l2tp.md, "What follows from D1 to D10").
`ppp_hdr_skip` is a byte count the plugin "reads branch-free", VPP
vocabulary for a rule that must be per packet. A LAC session is two
entities. The transport and arrival oneofs and the Transport
capability have no L2TP member. Control redirect is per core
interface with one node-wide policer, so any sender to port 1701
reaches the CPRi, where TR-459 6.5.4.1 and R-52 ask for a redirect
per tunnel. PPP inside an LNS session has no CPRi protocol at all,
and bng_punt's rule is that a T=0 packet never reaches the CP as
`PROTOCOL_L2TP`. The CPRi's conventions (the Ethernet frame up, an
IP packet down into a network instance) would have the CP parse and
build IPv4, IPv6 and UDP for every control message.

## Decision

**Every L2TP change to the contract lands as one revision of the v0
draft. The entities carry their group, a LAC session is one entity,
the per-tunnel redirect is implied by the entities, and on the CPRi
a control message is addressed to its tunnel and a PPP frame to its
session.**

1. **L2tpTunnel.** Gains `srg_id` and a UDP checksum flag for data
   messages (control is always checksummed, L2TP-187). `local_port`
   is removed. `peer_tunnel_id` and `peer_port` are zero until
   learned and are then changed in place (rule 12). The local
   address is a local address of the tunnel's group (ADR 0069).
2. **L2tpSession** is the LNS's PPP-terminated session only. `mode`
   and `ppp_hdr_skip` are removed. It gains `ac_id` (the tunnel
   group's circuit), `srg_id`, `ppp_mtu` and `ipv6_ra` by the names
   PppoeSession uses, and whether the session sends Ns (ADR 0069
   point 6). The receive rule for the address and control octets is
   per packet (rfc1662 3.2) and needs no field.
3. **PppoeSession.** `lac_l2tp_session_id` is removed. It gains a
   handoff oneof with one member, the L2TP bridge: the tunnel's
   entity id, both session ids and whether the session sends Ns. A
   second handoff protocol is a second member. Nothing else in
   PppoeSession changes.
4. **The transport and the arrival.** `AttachmentCircuit.transport`
   gains an L2TP member: the network instance, the local address
   and the peers allowed. `CircuitRef.arrival` gains an L2TP member:
   the tunnel's entity id and, for a PPP frame, the session's; for a
   first SCCRQ, which has no tunnel yet, the circuit with the peer's
   address and port. The Transport capability enum gains L2TP.
5. **The redirect is implied.** A UP redirects the control messages
   of every L2tpTunnel it holds, and a first SCCRQ that matches an
   L2TP-transport circuit's address and peers, and nothing else on
   port 1701. The CP therefore applies a tunnel before its first
   message leaves, in either role, and a refusal of an SCCRQ is a
   tunnel that lives for one retransmission cycle. A core interface
   that lists L2TP in `punt_protocols` is refused. Where the filter
   and its policer sit in the dataplane, and R-54, are the punt
   ADR's.
6. **The CPRi.** `PROTOCOL_L2TP` is tunnel control: the payload
   starts at the L2TP header in both directions. `PROTOCOL_PPP` is
   new: the payload starts at the PPP protocol field in both
   directions. `CpFrame.target` gains two members, a tunnel entity
   and a session entity. For both the UP builds what is outside the
   payload from the entity it holds: IP and UDP with the checksum,
   and for a PPP frame the L2TP data header, 0xFF 0x03 and the
   Priority bit (L2TP-10). The CP never parses or builds an outer
   header and never learns the data channel's framing.
7. **The Srg** gains `local_addresses` (ADR 0069 point 2).
8. **Capabilities.** Beside the two access technology values that
   exist, a UP advertises the L2TP transport, Srg local addresses,
   data sequencing and each underlay family; rfc3308 marking joins
   with its fields. An entity that needs one a UP lacks is refused
   by name.
9. **Counters.** `SessionCounters` gains the L2tpSession kind. A LAC
   session is counted as the PppoeSession it is. There is no
   per-tunnel activity report (ADR 0070 point 4).
10. **One revision, deliberate breaks.** The four removals
    (`L2tpTunnel.local_port`, `L2tpSession.mode`,
    `L2tpSession.ppp_hdr_skip`, `PppoeSession.lac_l2tp_session_id`)
    are breaking edits of the v0 draft, recorded here as ADR 0028
    recorded its two. Their numbers and names are reserved. Nothing
    produces either L2TP entity and no UP in the field holds one;
    `make proto-breaking` is advisory until the v1.0 freeze. The
    revision is the next after v0.14 and lands as one PR before the
    code that uses it.

### The five questions

- A second access protocol: `PROTOCOL_PPP` and the handoff oneof are
  named for what they carry, not for L2TP.
- A second transport: this is the oneof seam rule 9 names, one
  member in the transport, the arrival and the capability enum.
- A non-VPP UP: every field is protocol vocabulary; the one byte
  count leaves. A UP builds headers from entities it holds, which
  any dataplane can.
- Hardcoded policy: the checksum and DF are the profile's; port 1701
  is the protocol's.
- Backup here, active elsewhere: every entity carries its group, the
  ids are the CP's, and a backup member redirects nothing (ADR
  0069).

## Consequences

- One proto PR: session.proto, srg.proto, attachment.proto,
  capability.proto, reports.proto and cpri.proto, with the committed
  `gen/` and the driver's refusals for what it does not yet hold.
- `UpFrame.payload` no longer always starts at the Ethernet header:
  its start is stated per protocol.
- The UP does more for L2TP than for any other punt: it strips and
  builds the outer headers. bng_punt and bng_l2tp carry that (the
  plugin and punt ADRs).
- up-contract.md's open item, "CP-managed or CPRi-negotiated", is
  closed: the CP runs the channel and programs the tunnel (ADR
  0071).

## Alternatives considered

- **Deprecate the fields until v1.0, or two revisions:** dead
  vocabulary in the contract, or two version steps for one feature.
- **Two entities for a LAC session:** see ADR 0071.
- **An explicit redirect entity per tunnel:** closest to TR-459's
  wording, one more entity to order before every tunnel.
- **The interface-wide punt with the CP filtering:** R-54 unmet
  against a spoofed SCCRQ flood.
- **The L2TP data packet on the CPRi, or `PROTOCOL_L2TP` reused for
  PPP:** the CP learns the data channel, or tunnel control and
  subscriber PPP share one policer against bng_punt's rule.
- **IP in a network instance for control:** see ADR 0071.
