# ADR 0041 - IPv6 Neighbor Discovery is the UP's: bng_srg sends the Router Advertisement per circuit and answers NS for the gateway from the virtual MAC on the active member only, the activation announce gains an unsolicited NA per gateway address under ADR 0037's rule, the gateway link-local is the EUI-64 of the virtual MAC

- Status: Accepted (Brandon, 2026-10-24, grilled with ADR 0040, every
  recommendation taken). Extends ADR 0037 to IPv6 and records a
  capability-advertised extension beyond TR-459. Points 2 and 3
  amended 2026-10-25 (issue #205, the amendment below): a PPP session
  is an advertising interface of its own and the prefix list is used
  for its SLAAC prefix. Point 2's answer to a Router Solicitation and
  its intake limit are amended by ADR 0089 (2026-12-06, vbng #599):
  every limit is one subscriber's, not the circuit's.
  Point 3's "no Prefix Information option for an IPoE circuit" is
  refined by ADR 0104 (2026-12-11): the circuit's RA still carries
  none, and an IPoE subscriber's own RA carries its /64.
- Date: 2026-10-24
- Deciders: Brandon
- Issue: vbng #199 (research); the UP half of step 6

## Context

An IPv6 subscriber needs a default router: an RA from the link's
router, sourced from the router's link-local address (rfc4861 4.2,
C-5 of research/dhcpv6-ipoe.md), recurring between MinRtrAdvInterval
and MaxRtrAdvInterval (6.2.4), answering a Router Solicitation within
MAX_RA_DELAY_TIME (6.2.6), with M=1 so a CPE runs DHCPv6 (rfc7084
WAA-6, WPD-4); the gateway's Neighbor Solicitations answered with an
NA carrying the router flag and the gateway's MAC (7.2.4); and, on a
resilience group, the address and the MAC identical on every member
(6.2.8: a changed RA source is a new router to every host; rfc9568
6.4.2: a backup MUST NOT send RAs or answer NS for the virtual
address). Nothing of this exists: bng_punt has no ICMPv6 node, no
plugin has an RA, NS or NA node, bng_srg's gateways are
`ip4_address_t` with `na_responder` false and an IPv6 announce entry
refused "until the NA responder exists" (ADR 0037), the contract's
`Ipv6RaProfile` is read by nothing.

TR-459 has the DBNG-CP generate every RA over the CPRi per session
and defines no RA offload (4.5.7 to 4.5.10, 6.4.5; the note's open
point 4); it has the UP answer NS for a gateway in a linked SGRP from
the SGRP MAC when the SGRP is active, else drop (6.2.2, R-110), lets
the CP signal a link-local /128 under the SGRP that the UP MUST answer
NS for (R-89) and derives one from the port MAC in the NSH metadata
(6.4.5); 4.5.47.2 says nothing about an NA or RA at activation.
up-contract.md (audit item 7, fixed with Brandon 2026-08-08) already
places ND on the UP: ARP and ND are never punted, the UP answers NS
and NA and RS "via the offloaded RA profile" when a session exists
and the group is active, received ND never creates a binding, the
session is the neighbor entry. ADR 0037 point 1 fixed the IPv6 rule
for the activation announce: an unsolicited NA of the gateway's
address, never the subscriber's (rfc4862 5.4.4 would read a
subscriber-targeted NA as a duplicate). rfc9131 updates rfc4861 so a
router SHOULD create a STALE entry from an unsolicited NA; hosts keep
discarding one for a target they hold no entry for.

v0 built the RA in the CP per session (D6-30 to D6-36: any RS
answered before any session, VPP's native RA running unsuppressed
from the physical MAC on the standby too, no RDNSS or MTU, lifetimes
unvalidated, no delay or rate limit, nothing on switchover), answered
NS only for the link-local and never the global gateway (D6-37),
announced the subscriber's address on switchover (D6-39).

bngblaster 1.0.2 starts DHCPv6 on IPoE without an RA, counts a session
Established only after an RA, sends an RS after its Reply, processes
only the first RA and overwrites its IA_NA address with a SLAAC one if
the RA carries an A=1 prefix (the note's oracles section).

## Decision

**The UP sends the RA and answers the gateway's NS, in bng_srg, on the
active member only: a periodic RA per circuit from the circuit's RA
parameters, the RS answered at the UP, the NA responder beside the ARP
responder for the group's gateway IPv6 addresses, the activation
announce extended with one unsolicited NA per gateway IPv6 address per
encapsulation in the same paced list, the gateway link-local derived
from the virtual MAC, no DAD, no proxy ND, received ND never creating
an entry.**

1. **The RA is the UP's (Q8).** bng_srg gains an RA sender: per
   circuit of a group's ports (and per ungrouped circuit), a periodic
   multicast RA on a timer uniform in [MinRtrAdvInterval,
   MaxRtrAdvInterval] (6.2.4), the initial burst of up to 3 at most
   16 s apart when the group activates and when a circuit is created
   (6.2.4's "becomes an advertising interface"), nothing sent and
   every pending RA dropped while the group is backup (the echo
   offload's gate, ADR 0035 point 3; rfc4861 6.2.4: a host MUST NOT
   send one; rfc9568 6.4.2). This is a capability-advertised extension
   beyond TR-459, which has the CP generate the RA: a CP timer per
   circuit, a CPRi inject per RA, a backup gate re-implemented in the
   CP and a WAN round trip inside every RS answer, for a message whose
   content is per circuit and whose cadence is the link's. Advertised
   as `Capabilities.nd_offload` with the NA responder (ADR 0040 point
   11); a non-VPP UP implements it by advertising it.
2. **The RA's unit and the RS (Q18).** The circuit is the advertising
   interface: one multicast RA per N:1 VLAN reaches every subscriber
   on it, one per 1:1 circuit reaches its one. A circuit with no
   session sends no unsolicited RA (nobody to teach) but answers an
   RS on it, since the RS is how a CPE finds the router before DHCPv6
   and M is what starts DHCPv6. An RS is answered after the 0 to
   MAX_RA_DELAY_TIME random delay (6.2.6, C-62), multicast on a 1:1
   circuit, unicast to the RS source on an N:1 circuit when the source
   is unicast with a source link-layer option (6.2.6's MAY, so a CPE
   reboot storm cannot pin the VLAN's RA at the MIN_DELAY_BETWEEN_RAS
   floor), folded into the next scheduled multicast RA when that is
   sooner; RS intake is rate-limited per circuit as a mechanism
   constant. A session's install sends one unicast RA to the client at
   once (bngblaster needs it; a CPE that Solicited before any RS gets
   its default router without waiting).
3. **The RA's content (Q9).** From the ipoe profile's ipv6 container,
   rendered inline into the `AttachmentCircuit` entity as an `ipv6_ra`
   message (`Ipv6RaProfile` and `MulticastRoute` deleted, ADR 0027):
   `ra-interval` (MaxRtrAdvInterval, default 600, 4 to 1800;
   MinRtrAdvInterval 0.33 of it, no leaf), `router-lifetime` (default
   3 x interval, zero or interval to 9000), `hop-limit` (default 64),
   `mtu` (default the circuit's IPv6 payload MTU, the port MTU less its
   tags, an override leaf), `dns-server` and `dns-search` lists shared
   with the DHCPv6 DNS options (RDNSS and DNSSL in every RA with
   lifetime 3 x interval, rfc8106 5.1 and 5.2). M=1 and O=1 whenever
   the profile serves IPv6. No Prefix Information option for an IPoE
   circuit: the IA_NA address is a /128 with no on-link assumption
   (rfc9915 18.2.10.1), nothing is on-link but the gateway, and an A=1
   prefix would invite SLAAC addresses with no binding; the prefix list
   is in the message for the PPPoE SLAAC step. Source link-layer
   address option always; Reachable Time and Retrans Timer 0
   (unspecified); redirects never sent (8.2's condition cannot arise on
   a routed subscriber circuit). Router Lifetime 0 (6.2.5's final RAs,
   at most 3) only when a circuit is deleted or an active group is
   deleted, never on session end: the circuit stays the link's router
   and the session's address is what ends.
4. **The gateway's addresses (Q10).** The link-local is the EUI-64 of
   the MAC the circuit speaks from (rfc4862 5.3, rfc2464 4; TR-459
   6.4.5's derivation): the group's virtual MAC on a grouped port, the
   port MAC otherwise, identical on every member by construction, no
   leaf. The global gateway is the unnumbered loopback's IPv6 /128,
   listed on the group as `gateway-ipv6-address` and projected into
   `Srg.gateway_ipv6_addresses`; it is the DHCPv6 relay's link-address
   and source (ADR 0040 point 8) and answered for by the NA responder.
   DAD is not run for either (DupAddrDetectTransmits 0, rfc4862 5.1;
   rfc9568 6.4.3's two-routers-one-MAC rule): the gateway is defended,
   never probed.
5. **The NA responder (Q11).** bng_srg answers an NS whose target is one
   of the group's gateway IPv6 addresses (the global list plus the
   derived link-local), on a circuit of the group, after the 7.1.1
   checks (hop limit 255, code 0, length, target not multicast, the
   unspecified-source rules), when the group is active: R=1, S=1
   unicast to the solicitor when its source is unicast, S=0 to
   all-nodes when the source is unspecified (a DAD for the gateway is
   defended, rfc4862 5.4.3 and 5.4.5), O=1, the target link-layer
   option the virtual MAC, sourced from the targeted address; dropped
   and counted when backup (TR-459 6.2.2). An NS for any other target
   is dropped: no proxy ND (7.2.8), a subscriber's address is reached
   by routing through the session, and received ND never creates or
   updates an entry (the session is the entry; rfc4861 6.2.6 and
   7.2.3's cache SHOULDs and rfc9131 6.1.1's SHOULD are the recorded
   deviations, the reason being 11.1's spoofing vector on a shared
   access port). ICMPv6 echo to the gateway is VPP's, as the IPv4 echo
   is (ADR 0037 point 8).
6. **The activation announce (Q11).** ADR 0037's list gains the IPv6
   entries: per encapsulation of the group's sessions, one unsolicited
   NA per gateway IPv6 address (the global and the link-local, rfc4861
   7.2.6's "a separate Neighbor Advertisement for each address"), R=1,
   S=0, O=1, target the gateway, target link-layer option the virtual
   MAC, destination all-nodes, in the same paced list at the same rate
   (one vlib frame per tick per group), dropped at backup and refused
   while backup. The target is the gateway's address, never the
   subscriber's (ADR 0037 point 1). Once per address, not
   MAX_NEIGHBOR_ADVERTISEMENT times: the address and the MAC did not
   change, only the port behind the MAC, and the frame exists for the
   access network's learning; a CPE holding the entry with the virtual
   MAC is left unchanged by 7.2.5 and one with no entry discards it
   (rfc9131 leaves the host rule as it was). The RA initial burst of
   point 1 is the second teacher and carries the source link-layer
   option. The responder's own-announcement rule (ADR 0037 point 7)
   applies: an NA or NS sourced from the virtual MAC is another
   member's and is dropped.
7. **ND hygiene (Q19).** On a subscriber circuit the UP accepts from
   the subscriber side only RS, NS targeting the gateway, NA and
   ICMPv6 echo to the gateway, with hop limit 255 for ND, source :: or
   link-local or the session's bound address, and the session's MAC;
   an RA or a redirect from the subscriber side is dropped and counted
   (RA guard, rfc8106 7.2); a subscriber's rfc9131 NAs for its new
   address are counted and dropped without a punt; no NUD toward the
   subscriber (7.3's "equivalent mechanism" is the lease and the
   accounting). The design's policy, stated (rule 8a), enforced in
   bng_ipoe's input node (ADR 0042) and bng_srg's responder.

Ledger: research/dhcpv6-ipoe.md DH6-301 to DH6-466 (rfc4861, rfc4862,
rfc8106, rfc4191, rfc7084), DH6-228 to DH6-233 (rfc9131), the TR-459
rows DH6-267 to DH6-300; SRG-3 and SRG-9 gain their IPv6 evidence
here.

## Consequences

- bng_srg gains an ICMPv6 node on the circuit's ip6-local path (RS,
  NS, NA, the RA guard), an RA builder and a per-circuit RA timer
  process beside the announce process, the NA builder, `gateways6`
  beside `gateways4`, the IPv6 announce entry, `na_responder` true and
  `ra_sender` in its capability, counters for every drop reason. The
  driver programs the circuit's `ipv6_ra`, the group's IPv6 gateways
  and the IPv6 announce entries and advertises `nd_offload`.
- The ipoe profile's ipv6 container carries the RA leaves (ADR 0040
  point 3); the access reconciler renders them into the circuit entity
  and the group's `gateway-ipv6-address` into the Srg.
- A CPE on an N:1 VLAN sees one RA per interval for the VLAN and a
  unicast answer to its own RS; a CPE on a 1:1 circuit sees its
  circuit's RA. A session's install adds one unicast RA.
- tests/03's switchover cases gain the IPv6 frames on the bridge (NA
  per gateway address per encapsulation, the RA burst) within the
  activation second and the IPv6 upstream on the new member within a
  second; a gateway NS flooded to both members is answered by the
  active only, as the ARP and ping cases prove today.
- The CP never sends an RA, an NA or an NS; a CP that cannot reach the
  UP changes nothing on the link (UP survivability, ADR 0003).
- The RS answer and the RA cadence are the UP's own timers: a UP whose
  group is active keeps advertising while the CP is away.

## Alternatives considered

- **The CP generates the RA per TR-459:** a timer per circuit in the
  CP, an inject per RA, the backup gate rebuilt in the CP, the RS
  answer across the WAN; rejected.
- **A new bng_nd plugin:** one more plugin reading bng_srg's state;
  rejected.
- **Ipv6RaProfile kept as a referenced entity:** one indirection for
  parameters already per profile per circuit; rejected, deleted.
- **A Prefix Information option with L=0 A=0:** rfc4862 ignores it and
  rfc4861 reads L=0 as no statement; rejected.
- **An operator link-local leaf (default or mandatory):** a leaf with
  a default nobody asked to change, or one more mandatory leaf on
  every group; rejected, the derivation recorded.
- **Three NAs per address at RetransTimer spacing:** rfc4861 7.2.6's
  maximum for a changed address; the address and MAC did not change,
  the extra frames teach nothing; rejected (ADR 0037's argument).
- **The link-local alone in the announce:** a CPE that pinged the
  global gateway keeps a STALE entry until NUD; two entries cost
  nothing; rejected.
- **Per-session unicast RAs (v0):** the same content once per
  subscriber on an N:1 VLAN, scheduling tied to session state;
  rejected. **Always multicast RS replies:** one answer per 3 s under
  a reboot storm; rejected.
- **Accept subscriber-side RAs and only count them:** a rogue CPE
  advertises itself to its VLAN neighbours; rejected.
- **Router Lifetime 0 on session end:** rfc7084 G-4 and G-5 would make
  the CPE withdraw itself from its LAN at every rebind hiccup;
  rejected.

## Amendment (Brandon, 2026-10-25, issue #205): the PPP link as an advertising interface, the prefix list, no link-layer options over PPP

Grilled with research/pppoe.md "IPv6 over PPP" (eight questions, every
recommendation taken). Point 2 made the circuit the advertising
interface and point 3 left the Prefix Information list in the message
for the PPPoE SLAAC step. A PPP link has no circuit multicast: an RA to
all-nodes inside a PPPoE session frame reaches exactly that session's
peer (rfc2516 sec 6), and the RA's content is per session because the
Prefix Information option carries the session's own /64. rfc4861 3.2
handles a point-to-point link like a multicast link with its own
link-local address.

1. **The PPP session is an advertising interface** (point 2 extended).
   bng_srg's RA state is keyed by the link: the circuit for IPoE, as
   today, or (circuit, PPPoE session id, client MAC, tags) for a PPPoE
   session, each with its own timer, its own initial burst at
   activation and its own prefix list, programmed by
   `bng_srg_ra_config` with the link's identity; a PPP link has no
   listener count (the link is its one listener): the add sends the
   first RA to the peer at once and starts the burst, the delete sends
   nothing (point 3's rule: the session's address is what ends, and on
   a PPP link the router ends with the link). The unsolicited RA of a
   PPP link is framed in the session to the peer (Ethernet to the
   client MAC, the PPPoE header with the link's session id, protocol
   0x0057, the IPv6 RA to ff02::1); an RS from the link is answered to
   the link's one peer after the 6.2.6 delay; the group's state gates
   every link as it gates every circuit (6.2.4, rfc9568 6.4.2, R-108).
   The CP carries the link's parameters in `PppoeSession.ipv6_ra`
   (`Ipv6Ra`, the same message as the circuit's), rendered from the
   pppoe profile's `ipv6` container with the session's SLAAC prefix in
   the list.
2. **The prefix list** (point 3 extended). A PPP link's RA carries one
   Prefix Information option (rfc4861 4.6.2): the session's SLAAC /64
   with A = 1 and L = 0, valid and preferred lifetimes the profile's
   `valid-lifetime` and `preferred-lifetime`, re-advertised fixed each
   interval (6.2.1; rfc4862 5.5.3 e). L = 0 because nothing but the
   router lives on the link and the UP proxies no ND (point 5): an
   on-link statement would make the CPE solicit addresses no one
   answers for, where L = 0 sends them to the default router (rfc4861
   4.6.2's "no statement"). The M flag of a PPP link's RA is 1 exactly
   when the session has an IA_NA source (the subscriber profile's
   `ipv6-pool`, Framed-IPv6-Address or Stateful-IPv6-Address-Pool) and
   O is 1 whenever the profile serves IPv6, a mechanism rule: a SLAAC
   plus PD profile advertises M = 0 O = 1 and a CE router runs prefix
   delegation and asks for DNS (rfc7084 WPD-4) without requesting an
   address the profile has no source for (WAA-6). An IPoE circuit
   keeps M = 1 O = 1 and no prefix (point 3 unchanged there).
3. **No link-layer options over PPP.** The Source Link-Layer Address
   option of the RA and the Target Link-Layer Address option of the NA
   exist on link layers that have addresses (rfc4861 4.2, 4.4, 4.6.1,
   7.2.4); PPP has none, so neither is sent on a PPP link and one
   received is ignored. The NA responder (point 5) answers an NS that
   arrives inside a PPPoE session frame (bng_pppoe decapsulates every
   0x0057 frame of a session into ip6-input, so the NS reaches
   ip6-local) in place, the PPPoE header kept and its LENGTH rewritten
   to the NA's size, for the group's link-local and the global gateway
   addresses, on the active member only.
4. **The router identity on a PPP link** (point 4 extended). Our
   IPv6CP Interface-Identifier is the modified EUI-64 of the group's
   virtual MAC (rfc5072 4.1 case 1), so our link-local on every PPP
   session of a group is the group's link-local of point 4: the RA
   source, the NS target and the DHCPv6 reply source are one address,
   identical on every member. A PPPoE profile serving IPv6 on a
   circuit whose port is in no resilience group has no virtual MAC the
   CP knows (rule 5): the pppoe frontend Protocol-Rejects IPv6CP with a
   counter naming the port and the session comes up IPv4-only; the
   operator link-local leaf deferred under point 4 lifts it, as it
   lifts the LDRA on an ungrouped port.
5. **The announce** (point 6) gains no PPP entry: a PPPoE session's
   activation announce is its Echo-Request (ADR 0035), which moves the
   virtual MAC in the access network for both families; the RA burst
   of the link at activation is the second teacher, as for a circuit.

Consequences: bng_srg API 1.2, additive (`bng_srg_ra_config` with the
link's identity and the prefix list, the RS lookup by link);
`PppoeSession.ipv6_ra` in the contract (v0.6, additive); the driver
programs a PPPoE session's RA after its add and removes it before its
delete; the mock advertises nothing new. Ledger: research/pppoe.md
PP-98 to PP-104.

Alternatives considered: the circuit as the unit with per-session
prefixes (cannot be framed: one circuit's RA cannot carry every
session's /64 to every session's peer); the CP sending the per-session
RA as TR-459 4.5.18 step 14 draws it (point 1's rejection applies); a
random per-session identifier journaled on the context (every session
its own router link-local, a per-session NS target list); the port MAC
reported upward (identity the CP never carries).
