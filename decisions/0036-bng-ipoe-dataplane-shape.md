# ADR 0036 - The bng_ipoe dataplane shape: a session entry with a DPO on the host route and an anti-spoof input node on the circuit, per-session counters both ways, one driver path, IPoE advertised on the plugin's capability

- Status: Accepted (Brandon, 2026-10-19, grilled in eight questions,
  every recommendation taken). Point 1 amended by ADR 0043: the session
  line carries the MSS clamp values and the encap and input nodes
  rewrite SYNs. Amended by ADR 0047: the session add is an upsert and
  a change is that one call. Point 6 amended 2026-11-10 (vbng #366):
  the gate asks the associated members; a member away does not
  refuse the DISCOVER.
- Date: 2026-10-19
- Deciders: Brandon
- Issue: vbng #167

## Context

An IPoE session on the VPP UP is what M0 made it: a static neighbour
and a /32 host route the driver programs through VPP's own tables
(internal/dataplane/vpp/entities.go applyIpoeSession, "the bng_ipoe
plugin replaces this with the real subscriber datapath at M1").
Nothing in that dataplane counts per session, so the UP sends no
SessionStatsReport for an IPoE session: its Accounting-Stop carries the
baseline (ADR 0033 point 5's "without the final report" path), no
Interim-Update carries counts, and the core's idle verdict for it is
taken from a watermark set at Commit that nothing moves, so an IPoE
session with an Idle-Timeout is terminated after the timeout whether or
not it forwards. tests/11-ipoe-radius records the first two in its Stop
case; the third was found in this session's reading of
internal/cp/pipeline/accounting.go (newClocks, idle). PPPoE has all of
it from bng_pppoe (ADR 0034).

TR-459 4.5.46 and R-96 to R-101 want the UP's statistics for the
interim and the Stop; 6.8.1.5 (Create Traffic Endpoint) names the
source MAC as what identifies a subscriber and as the broadband
anti-spoof filter; up-contract.md's corollary of 2026-08-08 says the
session IS the neighbour entry on the access side and received ARP
never creates a binding. The host route and neighbour shape has no
anti-spoof at all: today any IPv4 a client sends on an access circuit
is forwarded, whatever its source.

v0's osvbng_ipoe created one vnet interface per subscriber (the storm
shape ADR 0034 rejected) and hooked every IPv4 and IPv6 frame of every
port through its input node by ethertype registration; counters were
the interface's, read through the stats segment by interface name
(rule 5). Not ported.

## Decision

**An IPoE session in the dataplane is one bng_ipoe pool entry in
bng_pppoe's image: downstream a DPO of the plugin's own type on the
client's host route whose node does ip4-rewrite's work with the
driver's rewrite and counts tx; upstream an ip4-unicast feature node on
the circuit that finds the session by (circuit, source address),
checks the source MAC, counts rx, and drops what names no session. The
neighbour and the host route leave the driver, which programs IPoE
through the plugin alone, adopts from its dump and advertises IPoE only
on its capability answer; the ipoe frontend gates the DISCOVER on that
advertisement. The core withholds the idle verdict until the active
member has reported.**

1. **Session state.** `bng_ipoe_session_t` is a cache-line pool entry:
   the downstream rewrite (Ethernet header with the client and local
   MACs, the tags, ethertype IPv4), the client's IPv4 address, the
   circuit (`encap_sw_if_index`) and the port the frame leaves on
   (`tx_sw_if_index`), the FIB index of its VRF. Upstream lookup is a
   bihash_8_8 keyed by (circuit sw_if_index, source IPv4): a circuit is
   the subscriber's attachment, and one address may exist in two VRFs
   on two circuits. Downstream the client's /32 in its VRF is a FIB
   entry with the plugin's DPO and the session index, resolved by
   ip4-lookup straight to `bng-ipoe-encap4`. Per-session counters are
   combined counters per thread, indexed by session, summed on dump.
   Add and delete are binapi handlers under VPP's API barrier; the
   pool and the bihash are written only there. No interface per
   session (ADR 0034).

2. **The upstream rule: anti-spoof, not pass-through.** `bng-ipoe-
   input` sits on the `ip4-unicast` arc ahead of `ip4-lookup`, enabled
   per circuit by the driver with the attachment circuit it programs
   (`bng_ipoe_interface_enable_disable`), so every access circuit
   filters whether or not it has sessions and whatever access protocol
   it serves. A packet whose (circuit, source address) names a session
   and whose source MAC is the session's is counted and forwarded into
   the session's FIB; a source of 0.0.0.0 passes uncounted, because
   DHCP DISCOVER, REQUEST and DECLINE must reach the punt (rfc2131
   4.1); everything else is dropped and counted as spoofed. The session
   binds (circuit, IPv4, MAC), which is TR-459 6.8.1.5's traffic
   endpoint and its anti-spoof filter, and up-contract.md's "the
   session IS the neighbor entry". This is the BNG's stated function,
   not invented policy (rule 8a). Consequence recorded: an INFORM from
   an address with no session never reaches the control plane now;
   tests/06-dhcpv4-client's unknown-client case asserts the UP's drop.

3. **The downstream node does ip4-rewrite's duty, including
   fragmentation.** `bng-ipoe-encap4` does the TTL check with ICMP time
   exceeded, the decrement with the incremental checksum, then the MTU:
   a packet over the port's IPv4 MTU with DF set is ip4-icmp-error with
   the MTU (rfc1812 4.2.2.7, rfc1191); with DF clear it goes to
   ip4-frag with IP_FRAG_NEXT_IP4_LOOKUP, so the fragments re-enter the
   lookup, resolve to the same host route and are encapsulated one by
   one (rfc791, rfc1812 4.2.2.7: a router fragments; VPP's own tunnels
   take this path). An IPoE subscriber is a plain IP hop and keeps the
   behaviour ip4-rewrite gave it; bng_pppoe's counted drop (ADR 0034)
   was the PPP link's recorded exception and does not spread. The MTU
   is held per port in a vector the plugin keeps from the add and from
   VNET_SW_INTERFACE_MTU_CHANGE_FUNCTION: one load on the hot path, no
   per-packet walk of the interface tables.

4. **The driver supplies the rewrite's identity** as for PPPoE (ADR
   0034 point 5): the local MAC is the group's virtual MAC on a grouped
   port whatever its state (TR-459 4.4.6, one identity on every
   member), the port's own otherwise; the tags come from the circuit's
   shape, and a circuit matching any inner tag is refused until the
   arrival context rides the session (the gap PPPoE and the announce
   burst record; no lab circuit is inner-any). Visible change:
   downstream IPoE frames on a grouped port leave from the virtual MAC
   where ip4-rewrite sent them from the port's hardware MAC; PPPoE
   already does this.

5. **One driver path.** The neighbour, the host route and their dumps
   leave the driver (ADR 0027: dead code never merges). IpoeSession is
   programmed through `bng_ipoe_session_add`, adopted from
   `bng_ipoe_session_dump` keyed by (circuit, address) as the orphans
   were, and the per-session counters are read from the same dump kept
   for a second, as bng_pppoe's are (ADR 0033 point 6). A UP without
   the plugin refuses the entity by name.

6. **The capability.** `bng_ipoe_capabilities_get` answers the API
   version, ipv4 true, ipv6 false until step 6, anti_spoof true and
   max_sessions. The driver advertises ACCESS_TECHNOLOGY_IPOE and
   plugin_versions["bng_ipoe"] only on that answer (IPoE was
   advertised unconditionally), and the ipoe frontend gates every
   admission on it for every member of the circuit's group exactly as
   the pppoe frontend gates the PADI (ADR 0032 point 5): a UP without
   the plugin refuses IPoE honestly at the CP. A non-VPP UP implements
   IPoE by advertising it. The contract gets no new field:
   SessionStatsReport is what per-session counting means, a UP that
   advertises an access technology counts its sessions (reports.proto
   says so), and the CP keeps its no-report tolerance for one that
   does not.

7. **The idle verdict.** ADR 0033 point 9 derives the idle timeout from
   the active member's reports. The watermark no longer starts at
   Commit: it starts at the active member's first report, and a
   session that member has never reported on is never idled out, with
   a counter ("idle withheld: no report from the active member") so a
   UP that counts nothing is visible rather than guessed from. The
   core's unit test proves it; tests/11-ipoe-radius proves both halves
   on the VPP UP (a forwarding IPoE session outlives its idle timeout,
   a silent one ends with Idle-Timeout).

Ledger: no new row. RAD-78 to RAD-80 gain IPoE on the VPP UP; DH4-25's
"waits for the final stats" is now true of IPoE.

## Consequences

- An IPoE session on the VPP UP reports on the entity's period, its
  Stop carries the final report, its interim carries counts, and its
  idle timeout is judged from forwarding. tests/11-ipoe-radius gains
  the interim and idle cases and its Stop case asserts the final
  report's counters.
- Access circuits are anti-spoofed: an IPv4 source without a session is
  dropped at the UP with a counter, whatever the access protocol of the
  circuit. The lab's unknown-client INFORM is now a UP drop.
- Learned on the lab (vbng #168, tests/07-pppoe-local): the IPv4 that
  bng_pppoe decapsulates enters ip4-input on the circuit and runs the
  ip4-unicast arc there, so point 2's "everything else is dropped"
  would have dropped every PPPoE subscriber's upstream. The filter
  passes a packet whose frame is a PPPoE session frame (the ethertype
  before the L3 header ethernet-input recorded) uncounted: bng_pppoe
  checked its source against its own session and counts it there. The
  binding each plugin enforces is its own session's; neither reads the
  other's state.
- Downstream IPoE frames on grouped ports leave from the virtual MAC.
- The lab's "Sessions In VPP" keyword reads `show bng_ipoe sessions`;
  every IPoE suite (01 to 06, 11, 02, 03) runs on the plugin, and
  tests/03-srg-switchover is the two-member proof (rule 10): both
  members hold the session entry, the switchover both ways flaps
  nothing. The baseline fold across members is the core's and
  protocol-agnostic (tests/13 proves it on PPPoE).
- The perf rig gains ipoe-baseline.sh (input pass and spoofed, encap)
  with its Clocks/Packet in the osvbng-vpp PR; no Robot in osvbng-vpp.
- IPv6 waits for step 6: the DPO type registers an IPv4 node only, the
  input node is on the ip4-unicast arc, the capability says ipv6 false;
  adding IPv6 is a second node and a second arc, no reshaping.
- Workers read the session line and the per-port MTU vector; the main
  thread writes both under the barrier. Nothing on the data path is
  shared-written.
- A port's MTU change updates the vector, not the sessions; a session
  programmed before its port joined a group keeps the port MAC until
  re-applied (ADR 0034's recorded gap, shared).
- The mock dataplane of the compose rig advertises IPoE, since the rig
  exists to drive IPoE entities over the SCi; it counts what a test
  stages, nothing of its own.

## Alternatives considered

- **A counting DPO stacked on VPP's adjacency** (the handover's second
  option): keeps ip4-rewrite and the neighbour, but costs one extra
  node on every downstream packet forever (rule 4) and our DPO must
  follow the adjacency through VPP's back-walks, the midchain machinery
  ADR 0034 rejected as fragile.
- **Counters only, pass on a miss**: leaves the spoofing hole open and
  the node checks nothing on a miss; rejected, the standard names the
  filter.
- **IP bound, MAC not checked**: one compare cheaper; a client could
  source another subscriber's address from its own MAC until the lease
  moves. Rejected.
- **bng_pppoe's no-fragmentation rule for IPoE**: less code, a
  regression from today's forwarding and a departure from rfc1812 that
  would need recording. Rejected.
- **The port's hardware MAC always**: a second rewrite rule beside
  PPPoE's and a binding to VPP's sub-interface rewrite. Rejected.
- **Keep the M0 shape as a fallback when the plugin is absent**: two
  paths to test and adopt from, and the capability could not say which
  UP counts. Rejected.
- **A per_session_counters bool in Capabilities**: a field no code
  would read. Rejected (rule 1).
- **Leave the idle defect to the counters**: stays for any non-VPP UP
  that advertises IPoE and never reports. Rejected.

## Amendment (2026-11-10, vbng #366): the gate asks the associated members

Point 6 gates every admission "for every member of the circuit's
group", and a member that is not associated has advertised nothing,
so a group with its backup down refused every DISCOVER by the absent
member's name (tests/23-hw-x520 found it with up2 stopped). ADR 0032's
amendment of the same date carries the decision and its reasons
(research/srg-admission-with-a-member-absent.md); for IPoE it reads:

1. The DHCPv4 gate (the DISCOVER and the REQUEST that admit) asks the
   associated members of the circuit's group; a member that is not
   associated is skipped and gets the group's sessions from its full
   sync when it returns; a member that is associated without IPoE
   refuses by name as before. A member whose Hello advertises nothing
   yet is associated and refuses for those seconds (rfc2131 4.1: the
   client retransmits).
2. The admission with a member away is logged naming the circuit and
   the member, and counted ("admitted: member absent").
3. A member that associates naming access technologies without IPOE
   is not handed the group's IpoeSession entities: the server
   withholds them from its desired state, logs it once per
   association, and projects them at its next Hello with the
   technology. A Hello naming no technology at all (the agent's before
   its dataplane attaches) is handed everything (ADR 0032's amendment
   point 6, 2026-11-11).

tests/03-srg-switchover proves it: the backup stopped dead, three
dual-stack subscribers admitted through the active, the backup booted
and holding them from its full sync, a switchover to it with no flap.
