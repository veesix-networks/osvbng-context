# ADR 0040 - DHCPv6 is the ipoe frontend's second engine: a unified dual-stack session keyed by circuit and MAC, the server identity an operator DUID-EN, relay and relay-proxy over the server CPRi with the group gateway as link-address, LDRA terminated or nested, contract v0.5

- Status: Accepted (Brandon, 2026-10-24, grilled in nineteen
  questions on research/dhcpv6-ipoe.md, every recommendation taken).
  Point 11 amended 2026-11-10 (vbng #366): the gate asks the
  associated members; a member away does not refuse the Solicit.
- Date: 2026-10-24
- Deciders: Brandon
- Issue: vbng #199 (research); the step 6 feature issues it opens

## Context

Phase 1 step 6 (design/phase1-ipoe-plan.md) makes the ipoe frontend
dual stack. Today a DHCPv6 Solicit is punted by bng_punt and dropped at
the CP because no frontend claims PROTOCOL_DHCPV6; the contract names
IPv6 everywhere (`PUNT_PROTOCOL_DHCPV6`, `SubscriberAddressing.
ipv6_address` and `delegated_prefix`, `Srg.gateway_ipv6_addresses`)
and nothing reads it; the pipeline, the ipam allocator, the journal
lease, the RADIUS reader and the YANG modules are single-address IPv4
(research/dhcpv6-ipoe.md, "What the tree holds today"). An operator
with IPv6 subscribers cannot run osvbng.

RFC 9915 obsoletes RFC 8415 and is the standard: the Server Unicast
option and the UseMulticast status code are gone (servers MUST NOT
send the option and SHOULD NOT accept unicast from clients), IA_TA is
obsoleted, the relay SHOULD insert the Client Link-Layer Address
option (19.1.1), and the rest is rfc8415's text. The server's DUID
MUST be stable and a server MUST discard a Request, Renew, Release or
Decline carrying a foreign one (16.4 to 16.9); a relay puts a GUA of
the client's link in link-address and MUST include Interface-Id when
the link-address alone cannot name the return interface (19.1.1); a
relay behind an LDRA nests its own Relay-forward (19.1.2) and the
server selects the link by the innermost non-zero link-address
(13.1, rfc6221 4). TR-459 A.5.2 and 4.5.9.x put "the DBNG-UP local
IPv6 address of the V interface", a per-UP global learned via Mi, in
the link-address: node-local, it changes on a switchover, and TR-459
gives no resilient answer (the note's open point 2). TR-459 keys a
subscriber session by the traffic endpoint (port, tags, source MAC;
6.8.1.5) and treats the IPv4 and DHCPv6 parts of a dual-stack
subscriber as one subscriber (4.5.13, 4.5.37.1); it names a
relay-proxy for DHCPv4 only. rfc7084 obliges a CPE to accept a Reply
with IA_PD and no address (WPD-6) and to run DHCPv6 only when the RA's
M or O flag says so (WAA-6, WPD-4).

v0 had a DHCPv6 server, relay and proxy as providers with 49 audited
defects (the note's v0 section): a server DUID regenerated on every
start, Renew and Rebind aliased to Request with no NoBinding, Confirm
and Information-request dropped, the relay's link-address a config
constant sent from the CP's own socket, the LDRA's Relay-forward
unwrapped and a bare Reply sent to an LDRA under relay and proxy, the
proxy's documented local renewal absent, bindings keyed by DUID alone,
leases that never expired, everything keyed by sw_if_index. v0 had two
dual-stack modes, unified and independent, selected per group, with
the session keyed by MAC and VLANs.

Step 5 built the server CPRi once for both families (ADR 0039: the
core_interface arrival, the network_instance CpFrame target, the
uplink's punt_protocols, `Allocator.Grant`) and R-55 and R-56 name
DHCP and DHCPv6 together.

## Decision

**DHCPv6 is the ipoe frontend's second engine (internal/cp/dhcpv6
beside internal/cp/dhcpv4), serving one unified dual-stack session
keyed by the circuit and the client MAC; the server's identity is an
operator-configured DUID-EN; relay and relay-proxy run over the step 5
server CPRi with the group's IPv6 gateway as the Relay-forward's
link-address and source; an LDRA's Relay-forward is terminated under
SERVER and nested under RELAY and PROXY; contract v0.5 adds the two
capability bits and fills the IPv6 fields that exist.**

1. **One frontend, two engines (Q1).** The ipoe frontend claims
   PROTOCOL_DHCPV6 beside PROTOCOL_DHCPV4 and drives a second engine
   package (the codec, the server engine per message type, the relay
   rules) under the same Delivery, the same `mode` leaf and the same
   transaction record shape; the engine is frontend-neutral so the
   pppoe frontend drives it in-band later (rfc5072) as the dhcpv4
   engine is one package today. The pipeline core is untouched
   (rule 6; the arch test).
2. **The unified session and the key (Q2).** The one mode built is
   unified: the subscriber key is the circuit plus the client MAC
   (TR-459's traffic endpoint; chaddr for DHCPv4, the Solicit's source
   MAC for DHCPv6, which bng_ipoe binds), and the DHCPv4 client
   identity (option 61 else chaddr, DH4-1 unchanged for the lease) and
   the DHCPv6 DUID are per-family lease identities under it. AAA runs
   once at the first family's trigger; the second family joins the
   session with no second Access-Request, its addresses from the same
   Access-Accept's IPv6 attributes or the pools; accounting is one
   lifecycle with both families' counters; the session ends with its
   last family's lease or through the one routine. The independent
   mode is the recorded seam: a profile leaf that qualifies the key
   with the family and runs admission per family, touching no engine;
   built when an operator asks (rule 1).
3. **Family enables (Q19).** The ipoe profile gains `ipv4` and `ipv6`
   presence containers, the existing DHCPv4 leaves moved under `ipv4`
   in the same change; the verifier refuses a profile with neither; a
   Solicit on a profile without `ipv6` and a DISCOVER on one without
   `ipv4` are dropped and counted; the RA's M flag is set only with
   `ipv6`.
4. **The server identity (Q3).** DUID-EN with the Veesix enterprise
   number 66471 and an operator identifier, a mandatory `server-duid`
   leaf in the profile's ipv6 container: no generation, no persisted
   secret, no node-local value, identical wherever the profile is
   served and across CP failover and UP switchover. The proxy presents
   the same DUID.
5. **Lifetimes and timers (Q4).** `preferred-lifetime` (default 3600)
   and `valid-lifetime` (default 7200) leaves, optional `renewal-time`
   and `rebinding-time` with T1 at 0.5 and T2 at 0.8 of the preferred
   lifetime when unset (rfc9915 21.4, 21.21), the same values for
   IA_NA and IA_PD (18.1); the verifier enforces preferred <= valid
   and T1 < T2 < preferred; never 0, never infinity by default. A
   `rapid-commit` leaf, default true. Preference 255 is sent under
   SERVER and PROXY as a mechanism constant and never added under
   RELAY. Reconfigure (RKAP), Server Unicast and IA_TA (obsoleted) and
   Prefix Exclude are not implemented; an IA_TA is ignored, a unicast
   client message dropped and counted.
6. **The message set (Q17).** Solicit, Request, Confirm, Renew, Rebind,
   Release, Decline and Information-request as the ledger reads
   rfc9915 18.3, with these choices: a refused Solicit is discarded
   silently and counted (18.3.1); pool exhaustion answers NoAddrsAvail
   or NoPrefixAvail inside the IA; Confirm is answered Success or
   NotOnLink against the circuit's pools and the binding and left
   unanswered otherwise (18.3.3); a Renew with no binding gets
   NoBinding; a Rebind with no binding whose addresses are inside the
   circuit's pools creates the binding through admission when rapid
   commit is on (18.3.5), the hitless return after a CP failover with
   a lost lease; Release and Decline end the session through the one
   routine (User Request, User Error) with the declined address
   withheld for `decline-hold`; a lease the server ends is retired by
   lifetimes 0 at the next Renew or Rebind, never NoBinding; the
   session is installed at the Reply (TR-459's delayed shape, as
   DHCPv4's at the ACK).
7. **IA model, pools and RADIUS (Q14).** One IA_NA and one IA_PD per
   session, one address and one prefix each, a second IA of the same
   type answered with the status in that IA; both optional per
   profile (a PD-only profile answers IA_NA with NoAddrsAvail; the RA
   says M=1 O=1 either way). osvbng-ipam gains `ipv6-pool` (/128s
   allocated sequentially from a prefix, DNS, network instance, group
   binding) and `pd-pool` (an aggregate prefix and a
   `delegated-length`); the group binding verifier and the SrgPrefix
   projection take both families (FRR already renders an IPv6
   SrgPrefix). Framed-IPv6-Address, Framed-IPv6-Prefix,
   Delegated-IPv6-Prefix, Framed-IPv6-Pool, Delegated-IPv6-Prefix-Pool,
   Stateful-IPv6-Address-Pool and DNS-Server-IPv6-Address are read into
   AuthResult and override the pools as the IPv4 attributes do
   (RAD-72 to RAD-74); under RELAY and PROXY a RADIUS address is
   counted and never applied (DH4-63's twin). A new IAID from the same
   DUID on the same key takes over the binding.
8. **The relay's Relay-forward (Q5, Q6).** The link-address and the IP
   source are the group's IPv6 gateway, the circuit's unnumbered
   loopback global /128 in the subscriber's network instance inside the
   prefix the group advertises (ADR 0038), giaddr's twin (ADR 0039
   point 1): the server's Relay-reply routes to the active member and
   a switchover changes nothing the server sees; TR-459's per-UP
   V-interface address is not used. Interface-Id is always included
   with the portable circuit id (19.1.1's MUST, one gateway fronting
   many circuits); the return path is the transaction record (the
   gateway, the client MAC, the inner transaction-id) and the echoed
   option is checked, not trusted. `remote-id` and `subscriber-id` are
   format leaves inserted only when set (the option 82 variables, PEN
   66471 on the remote-id); `client-link-layer-address` is a boolean
   leaf default true (rfc9915 19.1.1's SHOULD; its value is a fact,
   not operator identity). All three only at our level; an access
   node's own options are forwarded untouched.
9. **LDRA (Q7).** Under SERVER the frontend terminates an LDRA's
   Relay-forward (the zero link-address ignored, rfc6221 4) and
   answers with a Relay-reply whose header fields are copied, the
   Interface-Id echoed, the source our gateway link-local and the
   destination the datagram's source; under RELAY and PROXY it nests
   its own Relay-forward outside the LDRA's (hop-count plus one, our
   link-address and options at our level) and unwraps one level on
   the Relay-reply; a hop-count at HOP_COUNT_LIMIT (8) is dropped.
   Trust reuses the circuit's `untrusted` leaf from step 5: untrusted
   drops any Relay-forward (rfc6221 6.1.2's rule applied by the BNG),
   trusted accepts any below the limit. A bare Solicit is always
   accepted.
10. **The proxy (Q15).** TR-459 has no DHCPv6 relay-proxy; this is
    ADR 0039 point 7 carried over as our extension and specified as a
    server toward the client that is a client of the upstream through
    an internal relay, so no rfc9915 relay rule is broken on either
    leg. The proxy presents its own DUID in every Advertise and Reply,
    accepts only it in Request, Renew, Release and Decline, rewrites
    the Server Identifier to the upstream's (held in the lease
    record's upstream arm) when forwarding those four and back on the
    way down; the client lease is `client-lease` capped at the
    upstream's remaining valid lifetime, preferred capped likewise,
    T1 and T2 at the point 5 fractions; Renew and Rebind are answered
    locally until the upstream's T1 has passed, then forwarded;
    Information-request is answered locally; the proxy is silent while
    the upstream does not answer a Solicit or Request; when the
    upstream stops answering renewals it answers locally with
    shrinking lifetimes until the upstream lease nears its end, then
    lifetimes 0 so the client re-Solicits, never NoBinding and never
    UnspecFail; every upstream Advertise is passed through and the
    client selects by offered address (ADR 0039 point 10).
11. **The server CPRi and the contract (Q13).** DHCPV6 joins DHCPV4 in
    the uplink's `punt_protocols` for every uplink of an instance in
    which a circuit with a RELAY or PROXY ipv6 profile lives; the
    forward uses the `network_instance` target with the payload at the
    IPv6 header and the family taken from the version nibble, the
    driver's routed inject and bng_punt's routed egress gaining the
    IPv6 branch with no new descriptor flag; `Allocator.Grant` gains
    the IPv6 arm. Contract v0.5, minor and additive: `Capabilities.
    ipv6` and `Capabilities.nd_offload` (ADR 0042 and 0041 say what
    each means), `SubscriberAddressing`'s IPv6 members filled (the
    IA_NA address, the delegated prefix, the client's link-local),
    `AttachmentCircuit.ipv6_ra` (ADR 0041), `Srg.gateway_ipv6_
    addresses` filled, the journal `Lease`'s IPv6 arm (address or
    prefix with length, IAID, the client DUID, preferred and valid
    lifetimes, T1, T2, the upstream's DUID), a `Dhcpv6Evidence` arm on
    the session context; `Ipv6RaProfile` and `MulticastRoute` are
    deleted (ADR 0027, read by nothing). The frontend gates every
    DHCPv6 admission on `ipv6` and `nd_offload` on every member of the
    circuit's group, as the IPoE and `server_cpri` gates do.

Ledger: research/dhcpv6-ipoe.md, DH6-1 to DH6-300 (rfc9915 and its
option RFCs, rfc9131, rfc6221, TR-459); the design doc maps them.

## Consequences

- A dual-stack, v6-only or PD-only IPoE subscriber comes online on
  one session with one AAA exchange and one accounting lifecycle; the
  DHCPv4 subscriber key changes from circuit plus client identity to
  circuit plus MAC, which no existing suite distinguishes (every
  client's option 61 is absent or equal to its chaddr) and the design
  doc records as the one visible change to IPv4.
- The ipoe module's leaves move under `ipv4` (a schema change every
  lab config follows in the same PR) and gain the `ipv6` container:
  server-duid, the lifetimes and timers, rapid-commit, the pools, the
  RA leaves (ADR 0041), remote-id, subscriber-id,
  client-link-layer-address and client-lease (shared with ipv4 by
  mode). osvbng-ipam gains the two pool kinds and the session state tree
  the IPv6 leaves.
- The relay's link-address being the gateway means an upstream server
  selects the subnet by the group's prefix, which the operator's Kea
  subnet must contain or list under `relay.ip-addresses`; the
  verifier states the requirement and checks nothing, as the v4 one
  does. Kea must listen on a global address and the gateway /128 must
  be routable from it (the group's v6 SrgPrefix over the core).
- The cp-d path, the independent mode, Reconfigure, several IAs per
  session and the PPPoE IPv6 half are recorded and not built.
- Two authors other than Brandon touched v0's audited files (Nathan
  Mudie, two trivial fixes; Tim Raphael, a 14-line block in
  osvbng_ipoe.c); nothing of theirs is taken, the osvbng codec and plugin
  being written from the RFCs.

## Alternatives considered

- **A separate ipoe6 frontend:** two sessions joined by convention and
  the relay half copied; rejected (rule 1, rule 9).
- **Both dual-stack modes now:** a leaf with two values for a mode
  nobody has asked for; rejected, the seam recorded.
- **Keep option 61 in the key and join families by MAC:** two keys per
  subscriber under one session against RS-5's single writer; rejected.
- **DUID-LL from the virtual MAC:** the gateway twin of DH4-12, but an
  ungrouped port has no virtual MAC and rfc9915 11.4 names the case;
  rejected. **A generated DUID persisted in the journal:** state every
  replica must share and an operator cannot read; rejected.
- **A preference leaf:** a leaf with no deployment; rejected.
- **TR-459's per-UP V-interface address as link-address:** node-local,
  changes the server's link selection on every switchover; rejected
  as giaddr's twin was.
- **All relay options off by default:** contradicts rfc9915 19.1.1's
  SHOULD for option 79; rejected. **All on with fixed formats:**
  hardcoded identity; rejected.
- **Hop-count 0 only:** refuses a conformant chain with no leaf to
  allow it; rejected. **v0's unwrap and bare relay:** D6-20 and D6-21
  recur; rejected.
- **Relay only at step 6, proxy later:** the plan names both and the
  v4 record shape exists; rejected. **A proxy forwarding every Renew
  (v0):** the mode's feature absent; rejected.
- **Rebind without a binding gets NoBinding:** uniform, but a
  CP-failover rebind re-Solicits instead of returning in place;
  rejected. **An Advertise with NoAddrsAvail for a refused Solicit:**
  the client ignores it and the v4 engine does not do it; rejected.
- **Several IAs per session:** a list of leases in the session, the
  entity and the journal for a model no CPE asks for; rejected.
  **IA_PD only:** refuses the CPE that wants a WAN address; rejected.
- **One capability bit for forwarding and ND, or gating on the plugin
  version:** a hardware UP with ND elsewhere could not say so, and
  the version ties the CP to VPP (rule 9); rejected.

## Amendment (2026-11-10, vbng #366): the gate asks the associated members

Point 11's last sentence gates a DHCPv6 admission on `ipv6` and
`nd_offload` "on every member of the circuit's group, as the IPoE and
`server_cpri` gates do", and a member that is not associated has
advertised nothing, so a group with its backup down refused every
Solicit by the absent member's name (tests/23-hw-x520 found it with
up2 stopped). ADR 0032's amendment of the same date carries the
decision and its reasons (research/srg-admission-with-a-member-absent
.md). For this ADR: the DHCPv6 gate (the Solicit, Request and Rebind
that admit), the `server_cpri` gate of ADR 0039 point 2 and the IPv6CP
gate of a PPPoE session's IPv6 half ask the associated members of the
circuit's group; a member that is not associated is skipped and gets
the group's sessions from its full sync when it returns; a member
associated without the capability refuses by name as before, and a
member whose Hello advertises nothing yet is associated and refuses
for those seconds (rfc9915 15: the client retransmits). The admission
with a member away is logged and counted as the DHCPv4 one is.

## Amendment (2026-12-06, vbng #601): a PPP link is not its leases, and IPv6CP down takes every IPv6 arm

Point 2 ends a session "with its last family's lease". That is an
IPoE session, which is nothing but its leases. The in-band DHCPv6 of
a PPP link (PPPoE since step 9, the L2TP LNS since vbng #593) took
the rule with the engine, and three things followed that a defect
review of vbng #593 read from the code:

- A client that restarted and sent a Release for its last bound arm
  lost its PPP session, on a link addressed by DHCPv6 alone (ADR 0087
  point 23).
- IPv6CP going down on its own freed the SLAAC prefix and left the
  IA_NA address and the delegated prefix bound and installed, with no
  next hop and no RA, until their leases ran out. Reproduced on
  tests/07 with main's control plane: after bngblaster's
  `ip6cp-close` the member's session still listed the /56 and its
  route.
- The DHCPv6 evidence was a copy each frontend kept and wrote at
  every Commit, so it outlived the binding and was written before a
  Commit that could fail.

Decided by Brandon on the issue (2026-12-06): a PPP session is the
authenticated link and stays up when its last DHCPv6 address is
released; it ends by LCP, the tunnel or the timers. IPv6CP going down
releases every IPv6 arm.

1. **The link stands without an address.** rfc1661 3.7: "the fact
   that one NCP has Closed is not sufficient reason to cause the
   termination of the PPP link, even if that NCP was the only NCP
   currently in the Opened state." The pipeline's Frontend interface
   gains `LinkHeld`: true for the pppoe frontend and the LNS, false
   for ipoe. Where a session narrows to nothing bound, the core asks
   it and re-asserts the entity of a held link with no address in
   place of ending it. The rule is the protocol's and the core names
   no access protocol (rule 9: a third PPP transport answers true and
   touches no core file).
2. **It holds for every way an arm leaves.** A Release, a Decline,
   and the lease timer's expiry of the last arm, which no frontend
   runs: the link is not ended for a lease in any of them. The
   client's next Solicit is served on the same session.
3. **What ends the link is unchanged.** LCP (the peer's
   Terminate-Request, ours, the echo timeout), the PADT, the call or
   the tunnel, the session and idle timers, an operator's clear. The
   PPP engine's own rule also stands (`Link.ncpFinished`): an NCP
   that finishes with no other NCP open or opening closes the link
   by LCP with Lost Carrier. So an IPv6-only link whose IPv6CP the
   peer closes is no longer ended at once for want of an address; it
   is closed by Terminate-Requests one Restart time later, when
   IPv6CP has finished. A link whose last DHCPv6 arm was released
   keeps IPv6CP Opened and stays.
4. **IPv6CP down takes every IPv6 arm.** This-Layer-Down of IPv6CP
   "MAY be used by a NCP to indicate that the link is no longer
   available for its network layer traffic" (rfc1661 4.4). The
   frontends release the SLAAC prefix, the IA_NA address and the
   delegated prefix and re-assert the session in one Commit, so the
   entity loses the addresses, the next hop and the RA together. The
   peer's DHCPv6 starts over when it opens IPv6CP again. A session
   rebuilt under a profile whose ipv6 was disabled (ADR 0087 point
   30) does the same at the rebuild. As before, IPv6CP going down
   with the link (LCP leaving the Network phase) releases nothing:
   the session keeps its addressing for the accounting Stop; if the
   link comes back to the Network phase and IPv6CP then finishes
   while IPCP carries the link, its arms go at that tlf (from a frame
   today; from the Restart timer it waits on vbng #621, as the SLAAC
   prefix did before). A good Configure-Request in Opened is a
   renegotiation (rfc1661 4.3: tld, then a new request and the ack):
   the arms go and the link is programmed again with a fresh SLAAC
   prefix before our ack leaves, so the ack never leaves on a link
   with nothing programmed; the peer's DHCPv6 starts over.
5. **The evidence follows the binding.** The frontends keep no copy.
   The Reply that binds an IA writes the `Dhcpv6Evidence` in its own
   Commit and the record keeps it. The Frontend interface gains
   `Narrowed`: the core calls it wherever it has refreshed a record's
   addresses from the binding (a Commit, a narrow, the lease timer's
   expiry, which no frontend runs), and the frontend drops the
   evidence of a record that holds neither an IA_NA address nor a
   delegated prefix (`dhcpv6.TrimEvidence`, one rule for the three
   frontends). The core says when and names no protocol
   (`internal/arch` holds it to that); the evidence stays the
   frontend's. This holds for an IPoE session as well, whose record
   named a DUID after its IPv6 arms were released.

6. **The member holds a link with no address.** The VPP driver and
   the mock dataplane refused an L2tpSession with no address that
   carried echo offload, a policer or an RA, so the re-assert of an
   LNS link with nothing left was refused and the member kept the
   freed addresses' routes. ADR 0087's amendment of the same date
   lifts it. A PPPoE session with no address was always held.
7. **A Commit the journal refuses leaves the core's record as it
   was.** The installed-session branch of Commit put the rewritten
   record in memory before the journal write and kept it on a
   failure, so the client's retransmission found nothing changed,
   wrote nothing and was answered (RS-2). It is put back on a refusal.
8. **A change of authorization reaches a link with nothing bound.**
   The CoA path skipped a session with no bound arm, for the lease
   timer to end; a link held by its frontend takes the change.

Resilience (rule 10): nothing here is per member. The binding, the
record and the entity are the group's as before; a session
re-asserted with no address is projected to every member like any
other change, and a takeover rebuilds the link from a record that
holds what the binding holds.

Not changed, and found on the way, each its own issue: a link rebuilt
after a CP restart serves only the NCPs its record held Opened, so a
peer that opens the other family after the restart is refused (osvbng
#620); a PPP layer event raised by the Restart timer cannot commit
through the core (vbng #621). Left as it is, on purpose: an entity
re-asserted from a binding that holds nothing carries no network
instance, since the instance is the pool's; a link with no address
routes nothing in any table, and its next bind is the one add that
would change it anyway.
