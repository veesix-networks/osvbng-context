# ADR 0042 - bng_ipoe's IPv6 half: an encap6 DPO on the host and delegated routes, an ip6-unicast input node that anti-spoofs by FIB source lookup, link-local sources passed to the link only, IPv6 advertised on the capability

- Status: Accepted (Brandon, 2026-10-24, grilled with ADR 0040, every
  recommendation taken). Completes ADR 0036 for IPv6. Amended
  2026-10-25 (issue #205, the amendment below): bng_pppoe's IPv6 node
  in this shape, with the session-line compare as its upstream check.
- Date: 2026-10-24
- Deciders: Brandon
- Issue: vbng #199 (research); the UP half of step 6

## Context

ADR 0036 made an IPoE session one bng_ipoe pool entry: downstream a
DPO of the plugin's type on the client's /32 host route whose node does
ip4-rewrite's work, upstream an ip4-unicast feature on the circuit
keyed by (circuit, source /32) in a bihash with the source MAC checked,
per-session counters both ways; it said IPv6 is "a second DPO node and
a second arc, no reshaping" and left the capability at ipv6 false.
Today IPv6 from a subscriber is neither filtered nor counted, a
v6-only entity is refused by the driver, and the UP reports IPv4
counters only.

An IPv6 subscriber holds a /128 from IA_NA and a delegated prefix from
IA_PD and sources packets from the /128, from any address inside the
delegated prefix (rfc7084 WAA-7, WAA-9: a CE router with no WAN
address puts one from its prefix on an internal interface and sources
WAN packets from it) and from its link-local for ND and DHCPv6. An
exact-match bihash cannot admit a prefix. rfc8987 wants the delegating
relay to hold a route and an ingress filter per delegated prefix at
its exact length, removed on release or expiry and surviving a
link-down (R-1 to R-3, S-2). rfc4291 2.5.6 forbids a router from
forwarding a packet with a link-local source off the link. An IPv6
router never fragments (rfc8200 5): a packet over the link MTU is
answered with ICMPv6 Packet Too Big. bngblaster answers NS for its
IA_NA address and link-local only, never for an address in its
delegated prefix, so nothing may resolve a PD address by ND.

## Decision

**An IPoE session's IPv6 half is the same pool entry with the IA_NA
/128, the delegated prefix and the client's link-local: downstream a
`bng-ipoe-encap6` node registered as the DPO's IPv6 node on the /128
host route and on the delegated prefix route in the session's VRF;
upstream a `bng-ipoe-input6` feature on ip6-unicast that looks the
source up in the circuit's IPv6 FIB and admits the packet when the
result is this plugin's DPO for a session on this circuit with the
session's MAC; a link-local source passes only to a link-local or
multicast destination; IPv6 counted per session both ways; ipv6 true
on the capability.**

1. **The session entry (Q12).** `bng_ipoe_session_t` gains the IA_NA
   address, the delegated prefix and its length and the client's
   link-local (for the install's unicast RA and the dump, never for a
   lookup), beside `client_ip4`; the API's add, delete, dump and
   counters carry them; a session holds IPv4, IPv6 or both, and the
   driver programs what the entity carries and no longer refuses an
   entity without an IPv4 address. The delegated prefix route is the
   session's: the CPE is the next hop for its own prefix and nothing
   resolves a PD address by ND (rfc8987 R-1).
2. **The downstream.** `bng-ipoe-encap6` does ip6-rewrite's duty: the
   hop limit check with ICMPv6 time exceeded, the decrement, the MTU
   check with ICMPv6 Packet Too Big and never fragmentation (rfc8200
   5), then the session's rewrite (the client MAC, the local MAC, the
   tags) with ethertype 0x86dd. The /128 host route and the delegated
   prefix route are FIB entries in the session's VRF with the plugin's
   DPO and the session index, resolved by ip6-lookup straight to the
   node, as the IPv4 /32 is. The MTU is the per-port vector of ADR
   0036 point 3.
3. **The upstream rule: anti-spoof by FIB source lookup (Q12).**
   `bng-ipoe-input6` sits on the ip6-unicast arc ahead of ip6-lookup,
   enabled per circuit with the attachment circuit as the IPv4 filter
   is. For a global source it looks the source up in the circuit's
   IPv6 FIB (`ip6_fib_table_fwding_lookup`) and admits the packet when
   the result is this plugin's DPO naming a session on this circuit
   whose MAC is the frame's source: one lookup covers the /128 and the
   delegated prefix at whatever length each session has, with no
   second structure to keep in step with the FIB, the uRPF shape VPP
   itself uses; a global source that names no session, or names one on
   another circuit or with another MAC, is dropped and counted as
   spoofed. A link-local source (fe80::/10) passes uncounted when its
   destination is link-local or multicast (DHCPv6 to ff02::1:2, RS to
   ff02::2, NS to a solicited-node group, echo to the gateway's
   link-local) and is dropped otherwise (rfc4291 2.5.6), the twin of
   the 0.0.0.0 pass; a PPPoE-framed packet passes as ADR 0036 records.
   The cost is the FIB's own, one hash per distinct prefix length
   present in the table (the /128s, the delegated length, the
   default), measured on the perf rig in Clocks/Packet before merge
   (rule 4) as ADR 0036's nodes were.
4. **ND and the punt on the way in.** The ICMPv6 ND messages a
   subscriber may send (RS, NS for the gateway, NA, echo to the
   gateway, ADR 0041 point 7) and DHCPv6 to ff02::1:2 arrive with a
   link-local source and a link-local or multicast destination and
   pass this node to bng_srg's responder and bng_punt's dhcp6 node;
   bng_punt gains the ff02::1:2 local delivery per IPv6 table that
   bng_punt_dhcp_bcast_route gives 255.255.255.255 per IPv4 table, and
   its routed egress gains the IPv6 branch (`FIB_PROTOCOL_IP6`,
   `ip6-lookup`) chosen by the payload's version nibble (ADR 0040
   point 11).
5. **Counters and the capability.** Per-session IPv6 rx and tx packets
   and bytes as combined counters per thread, read by the driver into
   `SessionCounters`' ipv6 fields the CP already folds (RAD-80).
   `bng_ipoe_capabilities_get` answers ipv6 true; the driver advertises
   `Capabilities.ipv6` on that answer and a session with IPv6 members
   is refused by name on a UP whose plugin says false.

Ledger: DH6-196 to DH6-218 (rfc8987) and the rfc9915 rows on
delegated prefixes and the client's source addresses; the design doc
maps them.

## Consequences

- An IPv6 subscriber's upstream is filtered to its own addresses,
  including the whole delegated prefix, and counted; its downstream
  leaves from the virtual MAC on a grouped port as IPv4's does.
- bng_ipoe gains a second DPO node, a second input node, the IPv6
  members and API fields, the FIB lookup on the upstream path and the
  counters; the perf rig gains ipoe6-baseline.sh (input pass, spoofed,
  encap). bng_punt gains the ff02::1:2 local delivery and the routed
  IPv6 egress.
- The driver's ipoeDetail and ipoeKey carry both families; adoption
  from the dump keys on (circuit, IPv4) or (circuit, IPv6) as present.
- A delegated prefix route is a session route in the UP's FIB and in
  the session entity, projected to every member (rule 10); it is never
  a FRR route.
- bng_pppoe's IPv6 (the 0x0057 protocol it drops today) follows the
  same shape in its own issue after step 6.

## Alternatives considered

- **A bihash on (circuit, /128) plus a per-length PD bihash:** mirrors
  the IPv4 shape; a second table to keep in step with the FIB and one
  bihash per delegated length in use; rejected.
- **Exact /128 only, PD sources unfiltered or dropped:** either wrong
  under rfc7084 WAA-9; rejected.
- **Resolving the PD route's next hop by ND:** bngblaster and a CE
  router answer no NS for PD addresses; rejected.
- **Fragmenting downstream as IPv4 does:** rfc8200 5 forbids it;
  Packet Too Big is the standard's path.

## Amendment (Brandon, 2026-10-25, issue #205): bng_pppoe's IPv6 node

Grilled with research/pppoe.md "IPv6 over PPP" (eight questions, every
recommendation taken). The consequence above said bng_pppoe's IPv6
follows the same shape in its own issue; this is that shape, with one
difference the PPP session's identity allows.

1. **The session entry** (point 1's twin). `bng_pppoe_session_t` gains
   a second cache line: the SLAAC /64 (the prefix a PPP peer forms its
   addresses in, rfc5072 sec 5, rfc4862 5.5.3), the delegated prefix
   with its length, the IA_NA /128 and the peer's link-local (for the
   dump and the RA's destination, never a lookup), with the IPv6 FIB
   index beside the IPv4 one; the API's add, delete, dump and details
   carry them; a session holds IPv4, IPv6, both, or neither yet (a
   link whose NCPs opened before any address is bound, the RA being
   what starts the CPE's DHCPv6), and the driver programs what the
   entity carries.
2. **The downstream** (point 2's twin). `bng-pppoe-encap6` is the
   DPO's IPv6 node on three routes in the session's VRF, each present
   when the session has it: the SLAAC /64, the delegated prefix at its
   length, the IA_NA /128 (the session is the next hop of all three,
   rfc8987 R-1's shape at every length; nothing resolves a PPP peer's
   address by ND). The node does ip6-rewrite's duty: the hop limit
   check with Time Exceeded, the decrement, the check against the
   peer's MRU (`ppp_mtu`) with Packet Too Big and never fragmentation
   (rfc8200 5), the session's rewrite with protocol 0x0057 and the
   PPPoE LENGTH written.
3. **The upstream rule: the session's own prefixes** (point 3's
   difference). A PPPoE session is found by its L2 identity first
   (the bihash on client MAC and session id, ADR 0034 point 1), so the
   anti-spoof is a masked compare of a global source against the
   session's own prefixes on the line already loaded (the /64, the
   delegated prefix, the /128), where the IPv4 node compares the /32
   today; a global source outside all three is dropped and counted
   as spoofed. The whole /64 is admitted, not an address: a PPP peer
   forms its addresses with identifiers of its own (rfc5072 sec 5,
   rfc4941) and the address is unknowable at the install. Point 3's
   FIB source lookup is the shape for a session found by its address
   and is not used here: three compares cost less than a FIB walk on
   a path that already holds the session (rule 4), and the routes
   stay in the FIB for the downstream, so nothing is kept in step by
   hand. A link-local source passes to a link-local or multicast
   destination only (rfc4291 2.5.6) and is dropped otherwise, the
   point 3 rule unchanged; the decapsulated packet enters ip6-input on
   the circuit with the session's table, so bng_ipoe's input6 passes
   it uncounted as before.
4. **DHCPv6 in-band** (point 4's twin). A 0x0057 frame of a session
   whose IPv6 next header is UDP and whose destination port is 547 is
   punted as PPPOE_SESSION whatever the session's address state, so
   the pppoe frontend owns the PPP link's DHCPv6 (rfc5072 Appendix A;
   TR-459 4.5.18 step 11's redirect) and the frames never reach
   bng_punt's dhcp6 node; the ND messages of the link reach bng_srg's
   ND node through ip6-local as a circuit's do.
5. **Counters and the capability** (point 5's twin). Per-session IPv6
   rx and tx counters per thread beside the IPv4 ones, read by the
   driver into `SessionCounters`' ipv6 fields; `bng_pppoe_
   capabilities_get` answers ipv6 true; the driver's `Capabilities.
   ipv6` is true when every loaded session plugin answers true, and a
   PppoeSession with IPv6 members is refused by name on a UP whose
   bng_pppoe says false.

Consequences: bng_pppoe API 1.1, additive; the perf rig gains
pppoe6-baseline.sh (input pass, spoofed, encap6); `SubscriberAddressing`
gains `slaac_prefix` (contract v0.6, additive). Ledger: research/
pppoe.md PP-89, PP-90, PP-97, PP-105 and the rfc8987 rows of
research/dhcpv6-ipoe.md as they apply to the delegated prefix.

Alternatives considered: the per-address filter (rejected, rfc5072
sec 5); the FIB source lookup of point 3 (rejected for a session
already found, recorded above); a separate IPv6 session entry per
PPPoE session (two entries to keep in step for one link).

## Amendment (Brandon, 2026-12-14, osvbng #661): a session's DHCPv6 is the control plane's whatever its destination

Problem: bng_ipoe took DHCPv6 only from ip6-local, so a session's
datagram to port 547 at an upstream server's address was routed to
it. A client that an rfc8415 server had sent the Server Unicast option
renewed past the relay, the server answered, and the control plane
ended the session at the expiry of a lease its client had renewed
(tests/14, research/dhcpv6-ipoe.md "A client that unicasts to the
server behind the relay"). bng_pppoe (the amendment above, point 4)
and bng_l2tp already take every such datagram.

1. **The rule.** In bng-ipoe-input6 a packet that resolved to a
   session with its MAC, whose next header is UDP with destination
   port 547 straight behind the IPv6 header, goes to bng_punt's dhcp6
   node whatever its destination: not forwarded, not policed, not
   counted as the session's traffic, counted `dhcp_punt`. Extension
   headers are not walked, as in point 4 above. Without bng_punt the
   packet keeps the path it had.
2. **What the control plane does with it.** Nothing new: a unicast
   client message is dropped and counted under every mode (rfc9915
   16; DH6-222, DH6-223). The relay does not forward it to the server
   it names. Brandon chose this over relaying it as DHCPv4's DH4-46
   does: rfc9915 retires the client behaviour and has the client fall
   back to a multicast Rebind, which is relayed.
3. **The proxy does not send the option.** `ProxyRewrite` removes an
   upstream's Server Unicast option (rfc9915 21.12: "The server MUST
   NOT send this option"); under RELAY the upstream's message is
   relayed whole (19.2).

Consequences: a subscriber cannot reach any DHCPv6 server past the
BNG on port 547, on IPoE as already on PPPoE and L2TP; a unicast
Renew is unanswered until the client's T2, and a unicast Release is
lost, so that session stays until its lease expires. No API change in
bng_ipoe. The forward path gains one compare for a packet that is not
UDP and two for one that is, measured in bng_ipoe's PERF.md. Ledger:
DH6-473.

Alternatives considered: relaying the unicast message (point 2);
leaving the routing and documenting the server's configuration
(rejected, the session is lost for any client that unicasts, since a
current Kea answers a unicast Renew whether or not it sent the
option).
