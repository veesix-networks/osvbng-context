# ADR 0043 - The TCP MSS clamp runs in the session plugins' nodes per session; the core derives the values from the frontend's link MTU; the service profile's tcp-mss-clamp with enabled true by default

- Status: Accepted (Brandon, 2026-10-25, grilled in eight questions,
  every recommendation taken). Amends ADR 0032 (the Frontend interface
  gains LinkMTU), ADR 0034 and ADR 0036 (two MSS values on the
  session line, the rewrite in the encap and input nodes).
- Date: 2026-10-25
- Deciders: Brandon
- Issue: vbng #221

## Context

A PPPoE subscriber at the rfc2516 MRU of 1492 carries 1492 octets of
IP; a host behind the CPE announces an MSS of 1460 from its 1500 byte
LAN and the far end sends 1500 byte packets that bng_pppoe cannot
encapsulate. ADR 0034 point 1 chose a counted drop (ICMP when DF is
set) over fragmentation and named the MSS clamp as the TCP mitigation;
Path MTU Discovery across the public internet fails often enough that
the ICMP does not arrive (rfc6691 5.4). The contract has carried
`ServiceBundle.MssClamp {enabled, ipv4_mss, ipv6_mss}` since v0.1 with
no producer, the service profile has no leaf and neither session
plugin rewrites anything (research/pppoe.md, "TCP MSS clamp", PP-111
to PP-116; the one open row of work package 4).

v0 clamped with VPP's mss_clamp plugin on an interface per session,
both directions, from the subscriber group's `mss-clamp` (enabled by
default, the negotiated PPP MTU less 40 and 60, a separate
`subscriber-path-mtu` of 1500 for IPoE groups clamped per access
sub-interface), asserted by tests/22 on the API and the VPP CLI, never
by a SYN through the dataplane. The interface per session is the
shape ADR 0034 rejected; the policy on the group was the circuit's,
not the service's, so RADIUS could not vary it.

VPP's mss_clamp plugin is a feature per interface per family on the
unicast and output arcs. Under ADR 0034 and ADR 0036 the downstream
path is a DPO node that prepends the rewrite and hands the frame to
interface-output on the port, so no output arc of any circuit runs;
upstream the arc sees the circuit, where an N:1 VLAN carries sessions
with different MRUs and one value per interface is wrong for all but
one. The decision is where the rewrite runs, who derives the values,
and what the operator configures.

## Decision

**The MSS rewrite is the session plugins' own, per session, in both
directions and both families: two values on the session line of
bng_pppoe and bng_ipoe, applied to TCP SYN segments in the encap and
input nodes. The CP derives the values in the pipeline core from the
service profile and one fact the frontend owns, the subscriber link's
MTU, and projects them on the entity's MssClamp identically to every
member. The service profile gains `tcp-mss-clamp` with `enabled`
(default true) and explicit `ipv4-mss` and `ipv6-mss` that beat the
derivation.**

1. **The dataplane** (PP-111 to PP-115). `bng_pppoe_session_t` and
   `bng_ipoe_session_t` gain `mss4` and `mss6` (u16, 0 for none) in
   spare bytes of their existing cache lines, so no line grows. Each
   node that carries a session's packets (`bng-pppoe-encap4`,
   `-encap6`, `-input`; `bng-ipoe-encap4`, `-encap6`, `-input`,
   `-input6`) compares the IP protocol and the SYN flag, both in the
   header it already reads, `PREDICT_FALSE` on the SYN; on a SYN with
   a clamp set it walks the options (End of Option List ends the
   walk, No-Operation is one octet, every other option carries its
   length, rfc9293 3.2), lowers an MSS option above the clamp to the
   clamp and updates the TCP checksum incrementally (3.1). A SYN
   without the option is not given one (MUST-65, MUST-15: the default
   applies); an option at or below the clamp is left alone (the
   receiver's bound, rfc879 sec 3); a malformed option list leaves the
   segment untouched. IPv4 options are stepped over by the header
   length; an IPv6 SYN whose fixed header's Next Header is not TCP is
   not walked and passes unclamped, counted. Each node counts the
   SYNs it clamped. The order on the encap nodes is TTL, MTU, then the
   clamp, before the rewrite is prepended; on the input nodes the
   clamp follows the source check, before the decapsulation.
2. **The API** (bng_pppoe and bng_ipoe 1.2). `session_add` and
   `session_details` carry `mss4` and `mss6`; the capability reply
   gains `mss_clamp`. The CLI's session command takes `mss <v4> <v6>`
   and the show prints them. A value is what the control plane
   programmed; the plugin derives nothing (plugins/CLAUDE.md: policy
   is the control plane's).
3. **The driver.** An entity whose `services.mss_clamp.enabled` is
   true programs both values (0 for a family the entity leaves at 0);
   on a plugin without the `mss_clamp` capability such an entity is
   refused by name, like an IPv6 member on a plugin that says ipv6
   false. The values are adopted from the dump, compared on the
   re-assert, and a change is a delete and an add as every other
   session field is. There is no CP admission gate: unlike the echo
   (ADR 0032 point 5) the CP has nothing of its own to fall back to,
   and the refusal is visible in EntityStatus and the audit; the
   compose mock applies the field as it applies every other.
4. **The derivation** (PP-111, PP-116). The Frontend interface gains
   `LinkMTU(sc *SessionContext) uint32`, the largest IP packet the
   subscriber's link carries as the protocol learnt it: the pppoe
   frontend answers the record's peer MRU (rfc1661 6.1, 1492 or the
   rfc4638 value, the entity's `ppp_mtu`); the ipoe frontend answers
   1500, the Ethernet data field (rfc894), since the protocol
   negotiates no MTU with the client. The core computes, at the
   install, `ipv4_mss = LinkMTU - 40` and `ipv6_mss = LinkMTU - 60`
   (rfc6691 sec 2) unless the profile sets a family's value
   explicitly; a LinkMTU of 0 yields no auto value for that family.
   The IPoE value is never the port MTU: an access link run above 1500
   for MPLS or SR in the access network does not widen the CPE's LAN,
   and the CP does not hold the port MTU.
5. **The leaves** (rule 8a). The service profile's `tcp-mss-clamp`
   container: `enabled` (boolean, default true), `ipv4-mss` (536 to
   8960) and `ipv6-mss` (1220 to 8940), the explicit values beating
   the derivation per family; the verifier refuses an explicit value
   under `enabled false`. No `subscriber-path-mtu`: a narrower IPoE
   path is said with the explicit leaves, and no deployment needs the
   fourth leaf today (rule 1). A profile that says nothing clamps at
   the link's capacity, which is the value PMTUD would converge to, so
   rfc6691 5.1's caution against a too-small MSS does not apply;
   `enabled false` opts a path that does PMTUD end to end out.
6. **Resilience** (rule 10). The clamp rides the ServiceBundle of the
   entity projected to every member, identical on each: the values
   depend on the record and the profile, never on the UP. A switchover
   changes nothing; the new active rewrites the next SYN with the same
   values. The plugin holds them across a CP outage; the driver adopts
   them from the dump after an agent restart; a restored CP re-derives
   the same values from the record's MRU and the profile at the next
   re-assert.

Ledger mapping: PP-111 and PP-116 point 4; PP-112, PP-113 and PP-114
point 1; PP-115 point 5's range and PP-90. Each row closes with the
tests design/pppoe-and-radius.md names.

## Consequences

- Both session plugins' hot paths gain two header compares per packet
  and nothing else off the SYN path; the perf rig records the
  Clocks/Packet before and after in the osvbng-vpp PR.
- The plugin APIs move to 1.2; the driver's bindings regenerate and
  the submodule pin moves after the osvbng-vpp merge, as every plugin
  change does.
- The Frontend interface is one method wider; a third access protocol
  (L2TP LNS) answers its PPP link's MRU and gets the clamp with no
  core change. The L2tpSession's ServiceBundle carries the same
  field.
- The lab proves the rewrite on the wire with a raw-socket SYN both
  ways from the subscribers container (tests/lib), which bngblaster's
  own traffic does not exercise; tests/08 carries v0 22's MSS half
  and tests/10 the clamp on both members and after each move.
- A SYN carrying an MSS below the clamp, or none, is not raised or
  given one; a subscriber that announces less gets less, as rfc879
  sec 3 reads.
- An IPv6 SYN behind an extension header is not clamped; the counter
  shows if a deployment ever sees one.
- A profile that enables the clamp against a UP whose plugin lacks it
  has its sessions refused at the apply, visibly, until the operator
  disables it or upgrades the UP.

## Alternatives considered

- **VPP's mss_clamp plugin on the circuit or the port**: downstream it
  never runs under the DPO shape; upstream it is one value per
  interface for sessions with different MRUs; rejected.
- **An interface per session** so the upstream plugin could attach:
  the shape ADR 0034 rejected on rule 4; rejected.
- **The UP derives the values** from `ppp_mtu` or the circuit's MTU
  vector with an "auto" on the wire: wrong for IPoE on a jumbo access
  link, the CP could not show the values, the plugin would hold
  policy; rejected.
- **Each frontend derives** the values from the profile: the rfc6691
  arithmetic once per protocol (rule 6); rejected for `LinkMTU`.
- **A `link_mtu` field on the SessionContext** written by the
  frontend at Commit: duplicates the pppoe arm's peer MRU on the
  record; rejected.
- **v0's `subscriber-path-mtu` leaf** for the IPoE derivation: no
  current need, the explicit leaves cover it (rule 1); rejected.
- **A `mode` enumeration** (DISABLED, AUTO, EXPLICIT): the same
  meaning in more words; rejected.
- **Enabled false by default**: the knob every operator turns on;
  rejected for v0's default.
- **The IPoE auto value from the port MTU**: v0's stated reason
  against it stands; rejected.
- **A CP admission gate on the capability on every member** as for
  the echo: the clamp is not something the CP could do itself, and a
  mock UP would have to advertise it; rejected for the driver's
  refusal by name.
- **Walking IPv6 extension headers** on every non-TCP Next Header: a
  per-packet walk for a case no host produces; rejected.
- **Asserting the plugin's dump only** in the lab, as v0 did: no SYN
  would cross the UP; rejected for the raw-socket tool.
