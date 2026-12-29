# Research note: DHCPv6 server, relay and relay-proxy, LDRA, RA and dual stack on the ipoe frontend (step 6, IPv6 subscriber management)

Written before implementation, per ADR 0024.

- Issue: vbng #199
- Phase 1 step or work package: step 6 (phase1-ipoe-plan.md): dhcpv6
  on rfc9915 (rfc8415 as obsoleted) server, relay (options 18, 37, 38)
  and proxy; LDRA on rfc6221; RA on rfc4861 with RDNSS (rfc8106) and
  MTU; unified and independent dual-stack modes; RA and NA from the
  virtual MAC on the active member only; exit suites v0 03 (v6 half),
  26, 35, 14
- Feeds ADRs: ADR 0040 (DHCPv6 on the ipoe frontend: the engine, the
  server identity, the relay and proxy over the server CPRi, LDRA
  termination, the unified dual-stack session and the mode seam, the
  contract changes), ADR 0041 (IPv6 ND on the UP: the RA sender and the
  NA responder in bng_srg from the virtual MAC on the active member,
  the unsolicited NA at activation under ADR 0037's rule), ADR 0042
  (bng_ipoe's IPv6 half: the encap6 DPO on the host and delegated
  routes, the anti-spoof by FIB source lookup)

## Question

Step 6 makes the ipoe frontend dual stack. Today a subscriber gets an
IPv4 address by DHCPv4 (server, relay or proxy) and nothing else: a
DHCPv6 Solicit is punted by bng_punt and dropped at the CP because no
frontend claims PROTOCOL_DHCPV6, no RA is ever sent so a CPE never
learns a default router, no NS for the gateway is answered, IPv6 from
a subscriber is neither filtered nor counted by bng_ipoe, and bng_srg
refuses an IPv6 gateway or announce entry "until the NA responder
exists". An operator with IPv6 subscribers, which is every operator
the product is for, cannot run osvbng. The step must settle, before any
code: the DHCPv6 server on rfc9915 (the message set, IA_NA and IA_PD,
the server DUID, T1 and T2, Reconfigure and Confirm in or out); relay
and relay-proxy over the server CPRi built at step 5 (the Relay-forward
shape, the link-address, options 18, 37, 38 and 79, the same
core_interface arrival, network_instance target and Grant with DHCPV6
beside DHCPV4 on the uplink, ADR 0039); LDRA termination on rfc6221;
RA on rfc4861 with RDNSS and MTU from the virtual MAC on the active
member only; the gateway's unsolicited NA at activation under ADR
0037's rule (the gateway's address, never the subscriber's); the
unified and independent dual-stack modes and the seam between them;
bng_ipoe's second DPO node and the ip6-unicast arc; and how every
piece behaves on a two-UP group across a switchover in both directions
(rule 10). Without this note the DHCPv6 engine would be written from
memory a third time (rule 3), the RA would be written where v0 wrote
it (the CP, per session, from whatever MAC the inject chose), the
dual-stack session would take whatever key the first PR gave it (rule
9: the key is the seam between unified and independent), and the
activation NA would carry the subscriber's address as the ARP
announce did before ADR 0037 read rfc5227.

The note reads rfc9915 and the option RFCs it relies on, rfc6221,
rfc4861, rfc4862, rfc8106, rfc4191, rfc7084 and rfc9131, TR-459's
DHCPv6 and ND text, v0's dhcpv6 and RA code with its defects, the
oracles (bngblaster 1.0.2, Kea 3's kea-dhcp6, dhcpcd), and our own
tree's IPv6 seams; it records every server, relay, proxy and router
MUST and SHOULD with a stable id, the options the specs leave open
with a recommendation each (grilled through the question tool, the
decisions recorded in place), v0's defects, the rule 9 and rule 10
answers, and the exit suites.

RFC numbering: RFC 9915 obsoletes RFC 8415 and is the standard this
note cites. Kea 3.0.4's manual still cites 8415; where a section
number differs between the two the 9915 number is used and the
mapping is in the sources section.

## Sources read

Spec text from `context/research/specs/`, read for this note (the
section lists name what was read, not what exists). rfc9915, rfc6939,
rfc4649, rfc3646, rfc8987, rfc6603, rfc9131, rfc8200, rfc2464 and
rfc5942 were fetched into the corpus for this note; rfc3315 (rfc9915
1.1 records what rfc8415 obsoleted and never refers back for
behaviour), rfc7083 (folded into rfc9915), rfc8213, rfc4075, rfc3319,
rfc6355, rfc5908, rfc6334 and rfc4242 were fetched, found not to bind
this step, and removed unread.

RFC 9915 obsoletes RFC 8415. The reading was drafted against rfc8415
and re-read against rfc9915 section by section with a whole-document
diff; 18 of the cited sections moved number or lost their text (13.3
to 13.2; 18.4, 25, 6.5 and 13.2 removed; 18.2.10.5 and 18.2.13 new),
and the substantive changes are: the Server Unicast option and the
UseMulticast status code obsoleted (21.12: the server MUST NOT send
it; 16: servers and relays SHOULD NOT accept unicast from clients,
clients SHOULD NOT accept multicast), IA_TA obsoleted (21.5: SHOULD be
ignored), the UDP port rules of 7.2 made MUSTs with a RECOMMENDED
source port, the relay SHOULD insert the Client Link-Layer Address
option (19.1.1), the PD client MUST NOT Release a delegated prefix
while any of its address space is outstanding (6.3), the Server
Identifier MUSTs of 18.2.6 to 18.2.8, and the conformance rule of
Appendix A (an implementation MUST NOT rely on the three obsoleted
mechanisms). The constants of 7.6 are unchanged. Every row below cites
rfc9915; v0's defects cite the rfc8415 numbering v0 was written
against, which is the same except where this paragraph says.

- rfc9915 (DHCPv6): 1.1, 5, 5.1, 5.2, 5.3, 6, 6.1, 6.2, 6.3 (the
  prefix delegation model, the delegated prefix lifetime rule, the PD
  client Release rule), 6.4, 6.5, 6.6, 7, 7.1 (multicast addresses),
  7.2 (UDP ports), 7.3 (message types), 7.4, 7.5, 7.6 (Table 1, the
  transmission and retransmission parameters), 7.7 (time values,
  infinity), 8 (client/server message format), 9, 9.1, 9.2 (relay
  message formats), 10 (domain name encoding), 11, 11.1 to 11.5 (DUID
  rules and types), 12, 12.1, 12.2 (IAs and IAIDs), 13, 13.1 (address
  selection and link determination), 13.2 (prefix selection for
  IA_PD), 14, 14.1, 14.2 (client transmission, rate limiting, T1 and
  T2 zero), 15 (retransmission), 16, 16.1 to 16.14 (message
  validation per type), 17, 17.1, 17.2, 18, 18.1, 18.2, 18.2.1 to
  18.2.13 (client behaviour per message, receipt of Advertise and
  Reply, link change), 18.3, 18.3.1 to 18.3.11 (server behaviour per
  message, Advertise creation, transmission, Reconfigure), 19, 19.1,
  19.1.1, 19.1.2, 19.1.3, 19.2, 19.3, 19.4 (relay agent behaviour),
  20, 20.1 (authentication, to confirm nothing binds us), 21, 21.1 to
  21.25 (every option), 22, 22.1 to 22.4 (security), Appendix A
  (changes from rfc8415), Appendix B (options per message type),
  Appendix C.
- rfc3646 (DNS options 23 and 24): 3, 4, 5, 6, 7.
- rfc6939 (Client Link-Layer Address option 79): 1, 3, 4, 5 (relay
  MAY include), 6 (server reads the innermost, never echoes), 7, 8, 9.
- rfc4649 (Remote-ID option 37): 1, 3, 4, 5, 6, 7. rfc4580
  (Subscriber-ID option 38): 1, 2, 3, 4, 5, 6. rfc6422 (relay-supplied
  options): 1 to 8.
- rfc8987 (delegating relay requirements): 1, 2.1, 2.2, 3.1 to 3.5,
  4.1 (G-1 to G-9), 4.2 (R-1 to R-5), 4.3 (S-1 to S-3), 4.4 (O-1 to
  O-3), 6.
- rfc6603 (Prefix Exclude): 3, 4.1, 4.2, 5.1, 5.2, 6.2, 7, far enough
  for the verdict in DH6-181 and option (f).
- rfc6221 (LDRA), whole: 1 to 9 (what an LDRA is, the server's
  zero-link-address rule, Relay-forward and Relay-reply construction,
  the mandatory options, client-facing and network-facing behaviour,
  trusted and untrusted interfaces, the three topologies, rate
  limiting).
- rfc4861 (Neighbor Discovery), whole: 2.3, 4.1 to 4.6 (message and
  option formats), 5, 6.1 (RS and RA validation), 6.2.1 to 6.2.8 (the
  router specification), 6.3 (host processing, read for what the CPE
  does with our RA), 7.1, 7.2.1 to 7.2.8 (address resolution, NS
  receipt, solicited and unsolicited NA, proxy), 7.3 (NUD), 8, 8.2,
  8.3 (redirect), 9, 10 (constants), 11, Appendix C.
- rfc4862 (SLAAC): 4, 5, 5.1 (DupAddrDetectTransmits), 5.3, 5.4 and
  subsections (DAD), 5.5.3 (the two-hour rule), 5.5.4, 5.6, 5.7, 6.
- rfc8106 (RDNSS and DNSSL): 1 to 8 (formats, lifetimes, host
  procedure, security).
- rfc4191 (router preference and route information): 1 to 7.
- rfc7084 (IPv6 CE router requirements): 1, 2, 4.1 (G-1 to G-5), 4.2
  (W-1 to W-6, WLL-1 to WLL-3, WAA-1 to WAA-10, WPD-1 to WPD-8), 4.3
  (L-9, L-11, L-13), 4.5.
- rfc9131 (gratuitous ND, updates rfc4861): 4.2, 5.1, 5.3, 6.1.1,
  6.1.2, 8.4, 8.5, 10.
- rfc9568 (VRRPv3): 6.4.2, 6.4.3, 8.2, as the standard that puts one
  IPv6 address on two routers behind one virtual MAC (its activation
  NA, its DAD rule, its backup rules); rfc4291 2.7.1 (solicited-node
  multicast); rfc4443 2.3 (the ICMPv6 checksum); rfc8200 5 and 8.1
  (packet size, the pseudo-header); rfc2464 (IPv6 over Ethernet: the
  link-layer address option, the multicast MAC mapping, the 1500 MTU);
  rfc5942 4 (the L flag handling rfc7084 cites); rfc5227 1.1, 2.3, 3
  (the ARP Announcement, for the parallel); rfc4941 3.3 (temporary
  addresses, one paragraph: moot without an A=1 prefix).
- TR-459 issue 2 (tr-459.md): 4.4.1, 4.4.3, 4.4.5, 4.4.6 (virtual
  MAC), 4.4.7, 4.4.10, 4.4.11, 4.5, 4.5.2, 4.5.2.1, 4.5.3 (external
  server redirection rule), 4.5.7, 4.5.8 (IPoE DHCPv6 local server,
  immediate and delayed), 4.5.9, 4.5.9.1 to 4.5.9.4 (IPoE DHCPv6 relay
  via DBNG-UP and via DBNG-CP), 4.5.10 (SLAAC), 4.5.13, 4.5.14,
  4.5.15, 4.5.36, 4.5.37.1, 4.5.37.2 (DHCPv6 release), 4.5.38, 4.5.47
  to 4.5.47.4, 5.1 (R-1 to R-41), 5.2 (R-42 to R-56), 5.4 (R-64 to
  R-101), 5.5 (R-102 to R-122), 5.6, 5.8, 6.2.1 to 6.2.4 (CPRi
  matching, the ARP and NS rules, local unicast, redirect precedence),
  6.4, 6.4.1, 6.4.3 (Tables 24 to 26), 6.4.5 (NSH metadata), 6.5.1.3,
  6.5.1.4, 6.5.2, 6.5.2.1, 6.5.2.2, 6.7.6, 6.7.7, 6.8.1.5 (Table 56),
  Table 9, 6.9.20, 6.9.30, Table 1, A.4, A.5, A.5.1, A.5.2; tr-459.2.md
  grepped (the CGNAT amendment carries nothing for this step). Not in
  the corpus and not read: TR-101 (the Interface-ID and Remote-ID
  formats an access node inserts) and 3GPP TS 29.244 8.2.62 (the UE IP
  Address IE TR-459 relies on).
- v0 (osvbng bbcf9e00, osvbng-vpp 9c689fa): pkg/dhcp6 (message.go,
  provider.go, registry.go, serialize.go), plugins/dhcp6/local, relay
  and proxy (provider.go, binding.go), pkg/dhcp/relay (v6relay.go,
  v6rewrite.go, client.go, socket_groups.go), internal/ipoe (dhcpv6.go,
  nd_ra.go, session.go, restore.go, pending.go), internal/ra/ra.go,
  internal/pppoe (ra.go, dhcpv6.go, shape only), pkg/southbound
  (ipv6.go, vpp/ipv6.go, vpp/sessions_ipoe.go), pkg/ha/manager.go
  (the switchover NA), vpp/plugins/osvbng_punt (osvbng_punt_dhcp6.c,
  osvbng_punt_ipv6_nd.c), osvbng_ipoe/osvbng_ipoe.c,
  osvbng_srg/osvbng_srg_garp.c, plugins/auth/radius/defaults.go,
  pkg/dhcp/resolve.go, docs/architecture/DHCPV6_LDRA.md,
  docs/configuration/dhcpv6.md and ipv6-profiles.md, v0's own IPv6
  audit (osvbng context/todo.md 131-167) and ADR 0010 context, suites
  03 (v6 half), 18, 26, 35, 14 with their configs, docker/dev/kea/
  kea-dhcp6.conf; `git log --follow` on every file (provenance below).
- Ours (osvbng 6f2d430): the contract (attachment, cpri, sci, srg,
  session, interfaces, policy, reports, capability, journal protos),
  internal/dataplane/vpp (entities.go, srg.go, frame.go, driver.go,
  stats.go, client_*.go, region.go, mirror.go), the vpp submodule's
  bng_punt, bng_ipoe, bng_srg and bng_pppoe, internal/cp/ipoe,
  dhcpv4, pipeline, ipam, netinst, access, aaa/radius, the YANG
  modules, the lab configs and tests/lib, design/up-contract.md,
  access-handover-and-srg.md, routing.md, cp-admission-pipeline.md,
  dhcpv4-relay-and-proxy.md, phase1-ipoe-plan.md, pppoe-and-radius.md,
  research/radius.md, transport-composition-and-srg.md,
  runtime-state.md, ADR 0036, 0037, 0038, 0039.
- Oracles: bngblaster 1.0.2 at source (refs/bngblaster commit
  622304cd5c1b: bbl_config.c, bbl_session.c, bbl_dhcpv6.c, bbl_tx.c,
  bbl_access.c, bbl_protocols.c, bbl_protocols.h, bbl_stream.c,
  bbl.c, bbl_a10nsp.c; docsrc configuration/dhcpv6.rst, ipoe.rst,
  interfaces_access.rst, access_line.rst, session_traffic.rst,
  access/pppoe.rst); Kea's ARM (latest and 3.0.4: 9.2.4, 9.2.7, 9.2.9,
  9.2.10, 9.2.20, 9.2.22, 9.2.23, 9.2.24, 9.2.29, 9.3.1, 9.5, 9.7,
  9.8, 9.9, 9.12, 9.17, 9.18, 9.22, the classify page) and source
  (src/lib/dhcpsrv/cfg_subnets6.cc, src/lib/dhcp/pkt6.h,
  src/bin/dhcp6/dhcp6_srv.cc, dhcp6_messages.mes,
  src/lib/dhcpsrv/parsers/simple_parser6.cc, csv_lease_file6.cc,
  lease.h); dhcpcd.conf(5) for dhcpcd 10.1.0 and the bngtester image's
  /etc/dhcpcd.conf and /entrypoint.sh; tests/lib/dhcp-client.py and
  tests/dhcpclient.robot; tests/kea/Dockerfile.

## Requirement ledger

Every MUST, MUST NOT, SHOULD and SHOULD NOT the sources impose on the
server, the relay, the proxy and the router, and the peer rules the
design relies on. "Role" in a row says which of server, relay, proxy,
router or all it binds. A row that binds only the client, the CPE or
the access node's LDRA is `n/a` with the reason in Evidence: nothing
of ours is tested by it, the design relies on it, and it is listed so
the reliance is visible. The ND reading's "(not sent)" rows are rules
on messages the design never sends, kept so the choice is tested.
DH6-1 to DH6-227 are rfc9915 and its option RFCs, DH6-228 to DH6-233
rfc9131, DH6-234 to DH6-300 rfc6221 and TR-459, DH6-301 to DH6-466
rfc4861, rfc4862, rfc8106, rfc4191, rfc7084 and rfc4941, DH6-467 to
DH6-472 the solicited RA where a circuit holds many subscribers
(vbng #599: rfc4861 6.2.6 again, rfc6085, rfc7772), DH6-473 a client
that unicasts to the server behind the relay (osvbng #661).

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| DH6-1 | "Clients MUST listen for DHCP messages on UDP port 546. Servers and relay agents MUST listen for DHCP messages on UDP port 547." (rfc9915 raises rfc8415's statement of fact to a MUST; the destination and source port rules it adds are DH6-219 and DH6-220.) Role: all. | rfc9915 sec 7.2 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; tests/04 "DEV-1 Comes Online Dual Stack" |
| DH6-2 | All_DHCP_Relay_Agents_and_Servers (ff02::1:2) is a link-scoped multicast address used by a client to communicate with on-link relay agents and servers. "All servers and relay agents are members of this multicast group." Role: server, relay, proxy. | rfc9915 sec 7.1 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; tests/04 "DEV-1 Comes Online Dual Stack" |
| DH6-3 | All_DHCP_Servers (ff05::1:3) is a site-scoped multicast address used by a relay agent to communicate with servers; "in order for a relay agent to use this address, it must have an address of sufficient scope to be reachable by the servers." All servers within the site are members on their in-site interfaces. Role: relay, proxy (upstream side), server (join the group). | rfc9915 sec 7.1 | n/a | no multicast destination: the relay's servers are the mandatory unicast list (DH6-135, DH6-262); the server joins no site-scoped group since nothing relays to it by multicast |
| DH6-4 | All time values for lifetimes, T1 and T2 are unsigned 32-bit integers in seconds; 0xffffffff means "infinity" for a lifetime or for T1 or T2. Setting a valid lifetime to infinity is a permanent assignment and "should only be used in cases where permanent assignments are desired"; a client with T1 infinity never renews and with T2 infinity never rebinds. Role: server, proxy. | rfc9915 sec 7.7 | done | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-5 | Relay-forward options "MUST include a Relay Message option (see Section 21.10); MAY include other options, such as the Interface-Id option (see Section 21.18), added by the relay agent." Role: relay, proxy (upstream). | rfc9915 sec 9.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`, `TestRelayChainParsesAndRebuilds`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-6 | Relay-reply options "MUST include a Relay Message option (see Section 21.10); MAY include other options, such as the Interface-Id option". hop-count, link-address and peer-address are copied from the Relay-forward message. Role: server. | rfc9915 sec 9.2 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`, `TestRelayChainParsesAndRebuilds`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-7 | A domain name or list of domain names is encoded per Section 3.1 of RFC1035; "The message compression scheme in Section 4.1.4 of [RFC1035] MUST NOT be used." (binds the Domain Search List option 24 encoding). Role: server, proxy. | rfc9915 sec 10 | done | `TestDomainListEncoding`, `TestInformationRequest`; tests/15 "An Information-request Is Answered With The DNS Options" |
| DH6-8 | "Clients and servers MUST treat DUIDs as opaque values and MUST only compare DUIDs for equality. Clients and servers SHOULD NOT in any other way interpret DUIDs. Clients and servers MUST NOT restrict DUIDs to the types defined in this document". Parsing a DUID for the link-layer address is unreliable; the Client Link-Layer Address option (rfc6939) is the recommended source. Role: server, proxy. | rfc9915 sec 11 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped" |
| DH6-9 | The DUID is "unique across all DHCP clients and servers, and stable for any specific client or server"; "the DUID used by a client or server SHOULD NOT change over time if at all possible", including across hardware or virtual interface changes. Role: server (our server DUID), proxy (the DUID it presents). | rfc9915 sec 11 | done | `TestDUIDEN`; tests/03's dual-stack renewal through the new active member |
| DH6-10 | DUID is a 2-octet type code followed by 1 to 128 octets of identifier; defined types are 1 DUID-LLT, 2 DUID-EN, 3 DUID-LL, 4 DUID-UUID. Role: server, proxy. | rfc9915 sec 11.1 | done | `TestDUIDEN`; tests/03's dual-stack renewal through the new active member |
| DH6-11 | DUID-LLT: hardware type "MUST be a valid hardware type assigned by IANA"; "Clients and servers using this type of DUID MUST store the DUID-LLT in stable storage and MUST continue to use this DUID-LLT even if the network interface used to generate the DUID-LLT is removed. Clients and servers that do not have any stable storage MUST NOT use this type of DUID"; they "MUST use some sort of time source" when generating it. Role: server, proxy (if DUID-LLT is chosen). | rfc9915 sec 11.2 | n/a | n/a, ADR 0040 point 4 |
| DH6-12 | DUID-EN: the identifier "MUST be unique to the device that is using it, and MUST be assigned to the device no later than at the first usage and stored in some form of non-volatile storage"; "The generated DUID SHOULD be recorded in non-erasable storage"; enterprise-number is the vendor's IANA PEN as an unsigned 32-bit number. Role: server, proxy (if DUID-EN is chosen). | rfc9915 sec 11.3 | done | `TestDUIDEN`; tests/03's dual-stack renewal through the new active member |
| DH6-13 | DUID-LL: hardware type "MUST be a valid hardware type assigned by IANA"; "A DUID-LL SHOULD NOT be used by DHCP clients or servers that cannot tell whether or not a network interface is permanently attached to the device". Role: server, proxy (if DUID-LL is chosen). | rfc9915 sec 11.4 | n/a | n/a, ADR 0040 point 4 |
| DH6-14 | The IAID "MUST be chosen to be unique among the IAIDs for that IA type on the client" and "MUST be consistent across restarts of the DHCP client"; the IA_NA and IA_PD IAID spaces are separate (21.4: "separate from the number space for other IA option types (i.e., IA_PD)"; IA_TA is obsoleted, 21.5). A server keys bindings on (client DUID, IA type, IAID). Role: server, proxy (client-facing binding key). | rfc9915 sec 12, 21.4, 21.21 | done | `TestIpv6PoolAllocatesAndRestores`; tests/15 "A Second IAID From The Same DUID Takes The Binding Over" |
| DH6-15 | Server link determination: a message received directly with a link-local source is on the receiving interface's link; a message from a relay is on the link identified by the link-address field, "the server MUST ignore any link-address field whose value is zero" (per RFC6221), and "the most encapsulated (closest Relay-forward to the client) has the most useful value". rfc9915 deletes rfc8415's third case (a direct message with a non-link-local source, which needed the Server Unicast option). Role: server, proxy (as server toward its own relay layer). | rfc9915 sec 13.1 | done | `TestDhcpv6SessionComesUpUnified` |
| DH6-16 | "By default, DHCP server implementations SHOULD NOT generate predictable addresses (see Section 4.7 of [RFC7721])." Role: server. | rfc9915 sec 13.1 | done | recorded, ADR 0040 point 7 (sequential allocation, the recorded deviation) |
| DH6-17 | "A server MUST NOT assign an address that is otherwise reserved for some other purpose", for example addresses using a reserved IPv6 Interface Identifier [RFC5453] [RFC7136]. Role: server. | rfc9915 sec 13.1 | done | `TestIpv6PoolAllocatesAndRestores` |
| DH6-18 | Temporary addresses (IA_TA): rfc8415's assignment rules (short lifetimes RECOMMENDED, "A server MUST return the same set of temporary addresses for the same IA_TA") are gone; rfc9915 obsoletes the IA_TA option, see DH6-225 and DH6-227. Role: server. | rfc9915 App. A | n/a | removed in rfc9915 (rfc8415 section 13.2 is deleted and 13.3 renumbered to 13.2; rfc9915 sec 21.5 is reduced to the obsoletion notice) |
| DH6-19 | Prefix selection for IA_PD "is not specified in this document"; examples are static assignment by subscription, a dynamic pool, or an external authority "such as a RADIUS server using the Framed-IPv6-Prefix option as described in [RFC3162]". Role: server. | rfc9915 sec 13.2 | done | `TestPdPoolAllocatesAndRestores`, `TestAcceptReadsTheIPv6Attributes`, `TestLocalUserIPv6Leaves` (the pd-pool, Delegated-IPv6-Prefix and the local user's delegated-prefix as the selection); under RELAY and PROXY the upstream selects (ADR 0040 point 8) |
| DH6-20 | "DHCP servers SHOULD NOT check to see whether the Layer 2 address used was multicast or not, as long as the Layer 3 address was correct." Role: server, proxy. | rfc9915 sec 14 | done | `TestParseReadsTheClientMessage` (a multicast source MAC parses) |
| DH6-21 | A client addresses an individual server by its DUID in a Server Identifier option in a multicast message; "All servers will receive this message, but only the indicated server will respond"; all servers are indicated when the option is absent. Role: server, proxy (the proxy answers only when the Server Identifier is its own). | rfc9915 sec 14 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped" |
| DH6-22 | Client rate limiting: "A DHCPv6 client MUST limit the rate of DHCP messages it transmits or retransmits"; "A transmission rate limit SHOULD be configurable. A possible default could be 20 messages in 20 seconds" (token bucket); "Rate limiting of forwarded DHCP messages and server-side messages is out of scope". Role: server, relay (the spec gives no server or relay rate-limit rule; ours is local policy). | rfc9915 sec 14.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-23 | Client behavior when T1 and/or T2 are 0: "the client MUST choose a time to avoid message storms. In particular, it MUST NOT transmit immediately"; it "MUST choose renew and rebind times to not violate rate-limiting restrictions". A server sending 0 hands the timing to the client. (rfc9915 lists two such cases, not three: the IA_TA case is gone.) Role: server, proxy (constrains the T1/T2 choice). | rfc9915 sec 14.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-24 | Retransmission: "The client MUST update an 'elapsed-time' value within an Elapsed Time option (see Section 21.9) in the retransmitted message"; RT = IRT + RAND*IRT, then RT = 2*RTprev + RAND*RTprev capped at MRT, RAND uniform in [-0.1, +0.1]; MRC bounds the count, MRD bounds the duration; both zero means retransmit until answered. Role: server, proxy (bounds how long an answer may take and when duplicates arrive). | rfc9915 sec 15 | n/a | n/a, the note |
| DH6-25 | A client "may turn off listening capabilities after waiting at least the shorter of RT and MAX_WAIT_TIME" (60 s); "a client MUST listen for a Reconfigure if it has negotiated for its use with the server." Role: server, proxy (an answer later than RT or 60 s may be ignored). | rfc9915 sec 15, 7.6 | n/a | n/a, the note |
| DH6-26 | Message validation: on a message with known options invalid for that message type, "Clients and servers MAY choose to either (1) extract information from such a message if the information is of use to the recipient or (2) ignore such a message completely and just discard it." Role: server, proxy. | rfc9915 sec 16 | done | `TestValidationDrops`; recorded |
| DH6-27 | "If a server receives a message that it considers invalid, it MAY send a Reply message (or Advertise message, as appropriate) with a Server Identifier option (see Section 21.3), a Client Identifier option (see Section 21.2) (if one was included in the message), and a Status Code option (see Section 21.13) with status UnspecFail." Role: server, proxy. | rfc9915 sec 16 | done | `TestValidationDrops`; recorded |
| DH6-28 | "Clients, relay agents, and servers MUST NOT discard messages that contain unknown options (or instances of vendor options with unknown enterprise-number values). These options should be ignored as if they were not present." Role: all. | rfc9915 sec 16 | done | `TestParseReadsTheClientMessage`, `TestValidationDrops` |
| DH6-29 | rfc8415's "A server MUST discard any Solicit, Confirm, Rebind, or Information-request messages it receives with a Layer 3 unicast destination address" is gone; rfc9915 replaces it with the role-wide rule of DH6-222. Role: server, proxy. | rfc9915 sec 16 | n/a | removed in rfc9915 sec 16 (the sentence is deleted; "Servers SHOULD NOT accept unicast traffic from clients" takes its place, DH6-222) |
| DH6-30 | "A client or server MUST discard any received DHCP messages with an unknown message type." (A relay forwards them instead, see DH6-121.) Role: server, proxy. | rfc9915 sec 16 | done | `TestParseReadsTheClientMessage`, `TestValidationDrops` |
| DH6-31 | Transaction IDs: "A client SHOULD generate a random number that cannot easily be guessed or predicted to use as the transaction ID for each new message it sends"; "A client MUST leave the transaction ID unchanged in retransmissions of a message." The server copies the transaction-id of the client message into Advertise and Reply (18.3.2 and later). Role: server, proxy. | rfc9915 sec 16.1, 18.3.2 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-32 | "Servers MUST discard any Solicit messages that do not include a Client Identifier option or that do include a Server Identifier option." Role: server, proxy. | rfc9915 sec 16.2 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-33 | A client discards an Advertise that lacks a Server Identifier option, lacks a Client Identifier option, whose Client Identifier does not match its DUID, or whose transaction-id does not match its Solicit; "Servers and relay agents MUST discard any received Advertise messages." Role: server (construct Advertise to pass these), relay, proxy. | rfc9915 sec 16.3 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-34 | "Servers MUST discard any received Request message" that does not include a Server Identifier option, whose Server Identifier does not match the server's DUID, or that does not include a Client Identifier option. Role: server, proxy. | rfc9915 sec 16.4 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-35 | "Servers MUST discard any received Confirm messages that do not include a Client Identifier option (see Section 21.2) or that do include a Server Identifier option (see Section 21.3)." Role: server, proxy. | rfc9915 sec 16.5 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-36 | "Servers MUST discard any received Renew message" that does not include a Server Identifier option, whose Server Identifier does not match the server's identifier, or that does not include a Client Identifier option. Role: server, proxy. | rfc9915 sec 16.6 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-37 | "Servers MUST discard any received Rebind messages that do not include a Client Identifier option (see Section 21.2) or that do include a Server Identifier option (see Section 21.3)." Role: server, proxy. | rfc9915 sec 16.7 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-38 | "Servers MUST discard any received Decline message" that does not include a Server Identifier option, whose Server Identifier does not match, or that does not include a Client Identifier option. Role: server, proxy. | rfc9915 sec 16.8 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-39 | "Servers MUST discard any received Release message" that does not include a Server Identifier option, whose Server Identifier does not match, or that does not include a Client Identifier option. Role: server, proxy. | rfc9915 sec 16.9 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-40 | Reply validation the client applies: discard if no Server Identifier option or transaction-id mismatch; "If the client included a Client Identifier option (see Section 21.2) in the original message, the Reply message MUST include a Client Identifier option, and the contents of the Client Identifier option MUST match the DUID of the client. If the client did not include a Client Identifier option in the original message, the Reply message MUST NOT include a Client Identifier option." Role: server, proxy. | rfc9915 sec 16.10 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-41 | "Servers and relay agents MUST discard any received Reply messages." Role: server, relay, proxy. | rfc9915 sec 16.10 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-42 | "Servers and relay agents MUST discard any received Reconfigure messages." Clients discard a Reconfigure that was not unicast, lacks Server Identifier, lacks a Client Identifier with the client's DUID, lacks a Reconfigure Message option, has an invalid msg-type in it, or "does not include authentication (such as RKAP; see Section 20.4) or fails authentication validation." Role: server, relay, proxy. | rfc9915 sec 16.11, 22.3 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-43 | "Servers MUST discard any received Information-request message" that includes a Server Identifier option whose DUID does not match the server's DUID, or that includes an IA option. Role: server, proxy. | rfc9915 sec 16.12 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-44 | "Clients MUST discard any received Relay-forward messages" and "Clients and servers MUST discard any received Relay-reply messages." Role: server (never accept a Relay-reply on 547 as input), proxy. | rfc9915 sec 16.13, 16.14 | done | `TestValidationDrops`; tests/15 "A Foreign Server Identifier Is Dropped", "A Unicast Solicit Is Dropped" |
| DH6-45 | rfc8415's source address rules for a client unicasting after Server Unicast (17.1: MUST be an address of the interface being configured; 17.2: SHOULD be from the upstream interface) are gone together with the Server Unicast option. Role: server. | rfc9915 App. A | n/a | removed in rfc9915 sec 17.1 and 17.2 (both unicast paragraphs deleted; the Server Unicast option is obsoleted, App. A item 1) |
| DH6-46 | "The client MUST NOT be using any of the addresses or delegated prefixes for which it tries to obtain the bindings by sending the Solicit message"; a client restarting discovery "MUST stop using the addresses and delegated prefixes" it had from the previous server. Role: server, proxy (a Solicit from a known client means its old leases are no longer in use by it). | rfc9915 sec 18 | done | `TestSolicitWithRapidCommitReplies` |
| DH6-47 | "Servers that can assign addresses or delegated prefixes to the IAs respond to the client with an Advertise message or Reply message if the client included a Rapid Commit option and the server is configured to accept it." Role: server, proxy. | rfc9915 sec 18 | done | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-48 | "To facilitate a client's use of a single transaction for all IA options, servers MUST return the same T1/T2 values for all IA options in a Reply (see Sections 18.3.2, 18.3.4, and 18.3.5) so that the client will generate a single transaction when renewing or rebinding its leases." Role: server, proxy. | rfc9915 sec 18.1 | done | `TestTimersAndLifetimes` |
| DH6-49 | A client SHOULD use the best configuration available when a server offers only a subset of requested IAs and "continue to request the additional IAs in subsequent messages", so a Renew may carry an IA the server never bound. Role: server, proxy. | rfc9915 sec 18.2 | done | `TestRenewExtendsNoBindingAndRetires` |
| DH6-50 | On Reconfigure the client "MUST NOT abandon any resources it might have already obtained" and "SHOULD treat the Reconfigure message as if the T1 timer had expired". Role: server (only if Reconfigure is implemented). | rfc9915 sec 18.2 | deferred | deferred, ADR 0040 point 5 |
| DH6-51 | rfc8415's "the client SHOULD unicast any Request, Renew, Release, and Decline messages to the server" after a Server Unicast option, and "The server should enable the use of unicast only when relay agent options will not be used", are gone. rfc9915 5: "A DHCP client sends all messages using a reserved, link-scoped multicast destination address (All_DHCP_Relay_Agents_and_Servers - ff02::1:2)". Role: server, proxy. | rfc9915 App. A | n/a | removed in rfc9915 sec 18.2 (both unicast paragraphs deleted; the Server Unicast option is obsoleted, App. A item 1) |
| DH6-52 | Solicit contents: "The client MUST include a Client Identifier option", "MUST include an Elapsed Time option", "MUST include an Option Request option (ORO) (see Section 21.7) to request the SOL_MAX_RT option (see Section 21.24) and any other options the client is interested in receiving", MAY include IA Address and IA Prefix hints, includes Reconfigure Accept if willing, and "MUST NOT include any other options in the Solicit message, except as specifically allowed in the definition of individual options." Role: server, proxy (what a valid Solicit carries). | rfc9915 sec 18.2.1 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-53 | Solicit timing: first Solicit "SHOULD be delayed by a random amount of time between 0 and SOL_MAX_DELAY"; IRT SOL_TIMEOUT, MRT SOL_MAX_RT, MRC 0, MRD 0; "A DHCP client SHOULD choose MRC and MRD values of 0" so Solicit retries indefinitely with backoff to SOL_MAX_RT. Role: server, proxy. | rfc9915 sec 18.2.1 | n/a | n/a, the note |
| DH6-54 | Rapid Commit on the client: "The client will discard any Reply messages that do not contain the Rapid Commit option"; a client that gets both an Advertise and a Rapid Commit Reply may use either path. Role: server, proxy (a Reply to Solicit without the Rapid Commit option is discarded). | rfc9915 sec 18.2.1 | done | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-55 | Advertise collection: "the first RT MUST be selected to be strictly greater than IRT by choosing RAND to be strictly greater than 0"; "A client MUST collect valid Advertise messages for the first RT seconds, unless it receives a valid Advertise message with a preference value of 255"; an Advertise without a Preference option "is considered to have a preference value of 0"; a preference of 255 makes the client "immediately" send a Request to that server. Role: server, proxy (Preference 255 shortens the exchange by about one second). | rfc9915 sec 18.2.1 | n/a | n/a, the note |
| DH6-56 | Request contents: "The client MUST include the identifier of the destination server in a Server Identifier option", "MUST include a Client Identifier option", "MUST include an Elapsed Time option", "MUST include an Option Request option (see Section 21.7) to request the SOL_MAX_RT option"; timing IRT REQ_TIMEOUT, MRT REQ_MAX_RT, MRC REQ_MAX_RC, MRD 0; on failure the client may select another advertised server, restart discovery or stop. Role: server, proxy (the proxy must see its own DUID here). | rfc9915 sec 18.2.2 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-57 | Confirm contents: used "when it has only addresses (no delegated prefixes)"; "The client MUST include a Client Identifier option", "MUST include an Elapsed Time option", includes IA options with all current addresses, and "SHOULD set the T1 and T2 fields in any IA_NA options (see Section 21.4) and the preferred-lifetime and valid-lifetime fields in the IA Address options (see Section 21.6) to 0, as the server will ignore these fields." Role: server, proxy. | rfc9915 sec 18.2.3 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-58 | Confirm timing: "The first Confirm message from the client on the interface MUST be delayed by a random amount of time between 0 and CNF_MAX_DELAY"; IRT CNF_TIMEOUT, MRT CNF_MAX_RT, MRC 0, MRD CNF_MAX_RD (10 s); with no response "the client SHOULD continue to use any leases, using the last known lifetimes". Role: server, proxy (silence on Confirm is a defined outcome, see DH6-93). | rfc9915 sec 18.2.3 | n/a | n/a, the note |
| DH6-59 | Renew timer selection: "the client MUST select T1 and T2 times from all IA options that will guarantee that the client initiates transmissions of Renew/Rebind messages not later than at the T1/T2 times associated with any of the client's bindings (earliest T1/T2)"; "A client MUST also initiate a Renew/Reply message exchange before time T1 if the client's link-local address used in previous interactions with the server is no longer valid and it is willing to receive Reconfigure messages. This updates the server's information so it is able to continue to communicate with the client (either directly or via Relay-reply messages)." Role: server, proxy. | rfc9915 sec 18.2.4 | n/a | n/a, the note |
| DH6-60 | Renew contents: "The client MUST include a Server Identifier option (see Section 21.3) in the Renew message, identifying the server with which the client most recently communicated", "MUST include a Client Identifier option", "MUST include an Elapsed Time option", includes an IA Address option for each address and an IA Prefix option for each prefix assigned, and "MUST NOT include addresses and prefixes in any IA option that the client did not obtain from the server or that are no longer valid (that have a valid lifetime of 0)". Role: server, proxy (the proxy's DUID is what arrives in Renew). | rfc9915 sec 18.2.4 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-61 | Renew hints: the client "MAY include an IA option for each binding it desires but has been unable to obtain" and for IA_PD "MAY include the IA Prefix option encapsulated within the IA_PD option, with the 'IPv6-prefix' field set to 0 and the 'prefix-length' field set to the desired length"; "The server MAY use this value as a hint for the prefix length." Role: server, proxy. | rfc9915 sec 18.2.4 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-62 | Renew timing: IRT REN_TIMEOUT, MRT REN_MAX_RT, MRC 0, MRD "Remaining time until earliest T2"; "The message exchange is terminated when the earliest time T2 is reached, at which point the client begins the Rebind message exchange". Role: server, proxy (the proxy's local renewal window is [T1, T2) of the lease it handed out). | rfc9915 sec 18.2.4 | n/a | n/a, the note |
| DH6-63 | Rebind: "At time T2 (which will only be reached if the server to which the Renew message was sent starting at time T1 has not responded), the client initiates a Rebind/Reply message exchange with any available server"; the Rebind is built as the Renew except msg-type REBIND and "The client does not include the Server Identifier option"; IRT REB_TIMEOUT, MRT REB_MAX_RT, MRC 0, MRD until all valid lifetimes expire, then the client Solicits anew. Role: server, proxy (a Rebind reaches every server on the link, and an expired IA may still be included). | rfc9915 sec 18.2.5 | n/a | n/a, the note |
| DH6-64 | Information-request contents: "The client SHOULD include a Client Identifier option" (may omit for privacy per RFC7844), "MUST include an Elapsed Time option", "MUST include an Option Request option (see Section 21.7) to request the INF_MAX_RT option (see Section 21.25), the Information Refresh Time option (see Section 21.23), and any other options"; "When responding to a Reconfigure, the client MUST include a Server Identifier option (see Section 21.3) with the identifier from the Reconfigure message to which the client is responding" (rfc8415 said "includes"). Role: server, proxy. | rfc9915 sec 18.2.6 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-65 | Information-request timing: first "MUST be delayed by a random amount of time between 0 and INF_MAX_DELAY"; IRT INF_TIMEOUT, MRT INF_MAX_RT, MRC 0, MRD 0 (retries indefinitely). Role: server, proxy. | rfc9915 sec 18.2.6 | n/a | n/a, the note |
| DH6-66 | Release contents: "The client MUST include a Server Identifier option (see Section 21.3) in the Renew message, identifying the server that allocated the lease(s)" (rfc9915's text says "Renew" inside the Release section; rfc8415 said the client "places" it, so the keyword is new), "MUST include a Client Identifier option", "MUST include an Elapsed Time option"; "The leases to be released MUST be included in the IAs. Any leases for the IAs the client wishes to continue to use MUST NOT be added to the IAs." Role: server, proxy (partial release is legal; the Server Identifier is the proxy's). | rfc9915 sec 18.2.7 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-67 | Release semantics: "The client MUST stop using all of the leases being released before the client begins the Release message exchange process"; a delegated prefix "MUST have been advertised with a Preferred Lifetime and a Valid Lifetime of 0 in a Router Advertisement"; "The client MUST NOT use any of the addresses it is releasing as the source address in the Release message or in any subsequently transmitted message." Role: server, relay, proxy (the source of a Release is link-local or another still-valid address). | rfc9915 sec 18.2.7 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-68 | Release timing: "Implementations SHOULD retransmit one or more times but MAY choose to terminate the retransmission procedure early"; IRT REL_TIMEOUT, MRT 0, MRC REL_MAX_RC (4), MRD 0; a retransmitted Release may get NoBinding, which "the client does not treat ... as if it indicates an error"; unreleased leases "will be reclaimed by the server when the valid lifetime of that lease expires." Role: server, proxy. | rfc9915 sec 18.2.7 | n/a | n/a, the note |
| DH6-69 | Decline contents: "The Decline message is not used in prefix delegation; thus, the client MUST NOT include IA_PD options"; "The client MUST include a Server Identifier option (see Section 21.3) in the Decline message, identifying the server that allocated the lease(s)" (rfc8415 said "places"), "MUST include a Client Identifier option", "MUST include an Elapsed Time option", "The addresses to be declined MUST be included in the IAs", and "MUST NOT use any of the addresses it is declining as the source address". Role: server, proxy. | rfc9915 sec 18.2.8 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-70 | Decline timing and aftermath: IRT DEC_TIMEOUT, MRT 0, MRC DEC_MAX_RC (4), MRD 0; NoBinding is not an error; the client "SHOULD NOT send a Release message for other bindings it may have received just because it sent a Decline message", "SHOULD retain the non-conflicting bindings", and treats the declined binding as never received for Renew and Rebind. Role: server, proxy. | rfc9915 sec 18.2.8 | n/a | n/a, the note |
| DH6-71 | Advertise selection: "Those Advertise messages with the highest server preference value SHOULD be preferred over all other Advertise messages"; the client "MAY choose a less preferred server if that server has a better set of advertised parameters". Role: server, proxy (Preference is advisory). | rfc9915 sec 18.2.9 | n/a | n/a, the note |
| DH6-72 | "The client MUST process any SOL_MAX_RT option (see Section 21.24) and INF_MAX_RT option (see Section 21.25) present in an Advertise message, even if the message contains a Status Code option (see Section 21.13) indicating a failure, and the Advertise message will be discarded by the client." A client "SHOULD only update its SOL_MAX_RT and INF_MAX_RT values if all received Advertise messages that contained the corresponding option specified the same value". Role: server, proxy (a NoAddrsAvail Advertise is still a vehicle for SOL_MAX_RT). | rfc9915 sec 18.2.9 | n/a | n/a, the note |
| DH6-73 | "The client MUST ignore any Advertise message that contains no addresses (IA Address options (see Section 21.6) encapsulated in IA_NA options (see Section 21.4)) and no delegated prefixes (IA Prefix options (see Section 21.22) encapsulated in IA_PD options (see Section 21.21))", except that it MUST process SOL_MAX_RT and INF_MAX_RT; "The client ignoring an Advertise message MUST NOT restart the Solicit retransmission timer." Role: server, proxy (an Advertise with only NoAddrsAvail does not stop the client Soliciting). | rfc9915 sec 18.2.9 | n/a | n/a, the note |
| DH6-74 | Reply receipt: the client "MUST process any SOL_MAX_RT option (see Section 21.24) and INF_MAX_RT option (see Section 21.25) present in a Reply message, even if the message contains a Status Code option indicating a failure." Role: server, proxy. | rfc9915 sec 18.2.10 | n/a | n/a, the note |
| DH6-75 | Reply with UnspecFail: the server "was unable to process the client's message due to an unspecified failure condition"; a client that retries "MUST limit the rate at which it retransmits the message and limit the duration". Role: server, proxy (UnspecFail is a retry-later signal, not a terminal one). | rfc9915 sec 18.2.10 | n/a | n/a, the note |
| DH6-76 | Reply with UseMulticast: rfc8415's client reaction (record it and resend the original message by multicast) is gone; rfc9915 obsoletes the status code: "Clients will always multicast messages (as Server Unicast option has been obsoleted) and servers will no longer check for unicast traffic" (App. A). Role: server, proxy. | rfc9915 App. A | n/a | removed in rfc9915 sec 18.2.10 (the UseMulticast paragraph is deleted; status code 5 is "Obsoleted; no longer used" in 21.13) |
| DH6-77 | "When a client receives a Reply for a Renew, Rebind, or Information-Request that does not include a requested configuration option that it previously received in a Reply, the client SHOULD stop using the previously received configuration information"; a client receiving an updated value "SHOULD make use of that updated value as soon as possible" (18.2.10). Role: server, proxy (omitting DNS from a Renew Reply removes it on the client). | rfc9915 sec 18.2.10.5, 18.2.10 | n/a | n/a, the note |
| DH6-78 | NotOnLink in a Reply to Solicit (with Rapid Commit) or Request: "the client can either reissue the message without specifying any addresses or restart the DHCP server discovery process". Role: server, proxy. | rfc9915 sec 18.2.10.1 | n/a | n/a, the note |
| DH6-79 | Client IA update on a Reply to Solicit (Rapid Commit), Request, Renew or Rebind: calculate T1 and T2 "based on T1 and T2 values sent in the message and the message reception time", add new leases, update lifetimes of known leases, "Discard any leases from the IA, as recorded by the client, that have a valid lifetime of 0 in the IA Address or IA Prefix option", and "Leave unchanged any information about leases the client has recorded in the IA but that were not included in the IA from the server." Role: server, proxy (lifetime 0 is the only way to retire a lease; omission keeps it). | rfc9915 sec 18.2.10.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-80 | The client "MAY include the IAs for which it received the NoAddrsAvail or NoPrefixAvail status code, with no addresses or prefixes, in subsequent Renew and Rebind messages sent to the server, to retry obtaining the addresses or prefixes for these IAs." Role: server, proxy. | rfc9915 sec 18.2.10.1 | done | `TestRenewExtendsNoBindingAndRetires` |
| DH6-81 | "The client MUST perform duplicate address detection as per Section 5.4 of [RFC4862] ... on each of the received addresses in any IAs on which it has not performed duplicate address detection during processing of any of the previous Reply messages from the server. The client performs the duplicate address detection before using the received addresses for any traffic"; a duplicate triggers Decline. Role: server, proxy (traffic from the new address starts only after DAD, about one second). | rfc9915 sec 18.2.10.1 | n/a | n/a, the note |
| DH6-82 | "the client MUST NOT assume that any addresses are reachable on-link as a result of receiving an IA Address option (see Section 21.6). Addresses obtained from an IA Address option MUST NOT be used to form an implicit prefix with a length other than 128." Role: server, proxy (the BNG needs RA for on-link and default route; DHCPv6 gives /128 only). | rfc9915 sec 18.2.10.1, 21.6 | n/a | n/a, the note |
| DH6-83 | Addresses the client derives from a delegated prefix: "the preferred and valid lifetimes of those addresses MUST be no longer than the remaining preferred and valid lifetimes, respectively, for the delegated prefix at any time"; RA lifetimes "MUST NOT exceed the corresponding remaining lifetimes of the delegated prefix." Role: server, proxy (short proxy lifetimes propagate into the subscriber LAN RAs). | rfc9915 sec 6.3, 18.2.10.1 | n/a | n/a, the note |
| DH6-84 | Reply to Renew or Rebind: the client "Sends a Request message to the server that responded if any of the IAs in the Reply message contain the NoBinding status code. The client places IA options in this message for all IAs"; if an IA is missing from the Reply the client "MUST rate-limit its transmissions (see Section 14.1) and MAY just wait for the normal retransmission time". Role: server, proxy (NoBinding in a Renew Reply turns into a Request to the same server). | rfc9915 sec 18.2.10.1 | n/a | n/a, the note |
| DH6-85 | On restarting discovery or selecting an alternate server, "the client SHOULD stop using any addresses and delegated prefixes for which it has bindings (see Section 18.2.7) and, if possible, any other configuration information it previously received. The client SHOULD also try to obtain new bindings and other configuration information from a new server for the same interface." Role: server, proxy. | rfc9915 sec 18.2.13 | done | `TestSolicitWithRapidCommitReplies` |
| DH6-86 | Reply for Release or Decline: the client "considers the Release event completed, regardless of the Status Code option (see Section 21.13) returned by the server"; same for Decline. Role: server, proxy. | rfc9915 sec 18.2.10.2 | n/a | n/a, the note |
| DH6-87 | Reply for Confirm: "If the client receives any Reply messages that indicate a status of Success (explicit or implicit), the client can use the addresses in the IA and ignore any messages that indicate a NotOnLink status. When the client only receives one or more Reply messages with the NotOnLink status in response to a Confirm message, the client performs DHCP server discovery". Role: server, proxy. | rfc9915 sec 18.2.10.3 | n/a | n/a, the note |
| DH6-88 | Reconfigure receipt: Reconfigure "messages sent to UDP port 546"; "The message MUST be dropped if it doesn't pass the validation, as explained in Section 16.11, particularly in cases where the authentication is missing or fails"; the client ignores the transaction-id; "the client MUST ignore any additional Reconfigure messages until the exchange is complete"; "The server MAY discontinue retransmission of Reconfigure messages to the client once the server receives the Renew, Rebind, or Information-request message from the client." Role: server (only if Reconfigure is implemented). | rfc9915 sec 18.2.11 | deferred | deferred, ADR 0040 point 5 |
| DH6-89 | Link change handling: with addresses and no delegated prefixes the client "SHOULD initiate a Confirm/Reply message exchange. The client MUST include any IAs assigned to the interface that may have moved to a new link, along with the addresses associated with those IAs, in its Confirm message"; "If the client has any valid delegated prefixes obtained from the DHCP server, the client MUST initiate a Rebind/Reply message exchange as described in Section 18.2.5, with the exception that the retransmission parameters should be set as for the Confirm message" and it "includes IA_NAs and IA_PDs"; info-only clients "MUST initiate an Information-request/Reply message exchange"; "If the client has not detected having moved to a new link but has detected a significant change regarding the prefixes available on the link, the client SHOULD initiate one of the Renew/Reply, Confirm/Reply, or Information-request/Reply exchanges" (Renew if it holds any valid delegated prefix, else Confirm if it holds addresses, else Information-request) but "a client MUST rate-limit such initiation attempts" (for example at most every 30 seconds). Role: server, proxy (a CPE with IA_PD reboots into Rebind, not Confirm, and that Rebind carries IA_NA and IA_PD; a prefix change on the link brings a Renew from a PD client). | rfc9915 sec 18.2.12 | n/a | n/a, the note |
| DH6-90 | "These Advertise and Reply messages MUST always contain the Server Identifier option (see Section 21.3) containing the server's DUID and the Client Identifier option (see Section 21.2) from the client message if one was present." Role: server, proxy (the proxy's Server Identifier is its own DUID, swapped for the upstream one). | rfc9915 sec 18.3 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-91 | "The server must be aware of the recommendations on message sizes and the use of fragmentation as discussed in Section 5 of [RFC8200]" (lowercase must; rfc9915 sets no DHCPv6 maximum message size of its own). Role: server, relay, proxy (relay encapsulation grows the datagram by 34 octets plus relay options per hop). | rfc9915 sec 18.3, 9 | done | `TestBuildAndDatagramRoundTrip` |
| DH6-92 | ORO handling: "If the client included an Option Request option (see Section 21.7) in its message, the server includes options in the response message containing configuration parameters for all of the options identified in the Option Request option that the server has been configured to return to the client. The server MAY return additional options to the client if it has been configured to do so." Role: server, proxy. | rfc9915 sec 18.3 | done | `TestSolicitAdvertisesWithPreference255`, `TestInformationRequest` |
| DH6-93 | "Any message sent from a client may arrive at the server encapsulated in one or more Relay-forward messages. The server MUST use the received message to construct the proper Relay-reply message to allow the response to the received message to be relayed through the same relay agents (in reverse order) as the original client message". Role: server, proxy (as server behind its own relay layer). | rfc9915 sec 18.3 | done | `TestRelayChainParsesAndRebuilds`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "A Nested Relay-Forward On A Trusted Circuit Is Served And The Reply Unwrapped Level By Level" |
| DH6-94 | A server "MAY initiate a configuration exchange" by Reconfigure, and in the Reply to the resulting Renew, Rebind or Information-request "MAY include options containing the IAs and new values for other configuration parameters in the Reply message, even if those IAs and parameters were not requested". Role: server (Reconfigure is optional). | rfc9915 sec 18.3 | deferred | deferred, ADR 0040 point 5 |
| DH6-95 | Solicit receipt: the server determines the client's link per section 13 "and checks its administrative policy about responding to the client. If the server is not permitted to respond to the client, the server discards the Solicit message", for example a policy requiring a Reconfigure Accept option. (rfc8415's "Unicast transmission of Solicit messages is not allowed, regardless of whether the Server Unicast option is configured or not" is deleted; the unicast rule is now DH6-222.) Role: server, proxy. | rfc9915 sec 18.3.1 | done | `TestFamilyDropsAreCounted`; tests/17 "A Solicit On A v4-Only Profile Is Dropped And Counted" |
| DH6-96 | Solicit without Rapid Commit, or Rapid Commit not enabled on the server: "the server sends an Advertise message to the client as described in Section 18.3.9." Role: server, proxy. | rfc9915 sec 18.3.1 | done | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-97 | Rapid Commit on the server: "If the client has included a Rapid Commit option in the Solicit message and the server has been configured to respond with committed assignments of leases and other resources, the server responds to the Solicit with a Reply message. The server produces the Reply message as though it had received a Request message as described in Section 18.3.2"; "The server MUST commit the assignment of any addresses and delegated prefixes or other configuration information before sending a Reply message to a client. In this case, the server includes a Rapid Commit option in the Reply message". Role: server, proxy. | rfc9915 sec 18.3.1, 21.14 | done | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-98 | Rapid Commit deployment note: "servers that are configured to use the Solicit/Reply message exchange will be deployed so that only one server will respond to a Solicit message"; otherwise leases are committed but unused. Role: server, proxy. | rfc9915 sec 18.3.1, 21.14 | done | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-99 | Request receipt: the server "creates the bindings for that client according to the server's policy and configuration information and records the IAs and other information requested"; the Reply has msg-type REPLY and copies the transaction ID; "The server MUST include in the Reply message a Server Identifier option (see Section 21.3) containing the server's DUID and the Client Identifier option (see Section 21.2) from the Request message." Role: server, proxy. | rfc9915 sec 18.3.2 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-100 | Request, NotOnLink: "For each IA_NA option (see Section 21.4) in the Request message, the server checks if the prefixes of included addresses are appropriate for the link to which the client is connected. If any of the prefixes of the included addresses are not appropriate for the link to which the client is connected, the server MUST return the IA to the client with a Status Code option (see Section 21.13) with the value NotOnLink." Role: server, proxy. | rfc9915 sec 18.3.2 | done | `TestRequestBindsAndInstalls`, `TestRequestNotOnLinkAndStatus`; tests/15 "NoAddrsAvail Inside The IA On Exhaustion" |
| DH6-101 | Request, NoAddrsAvail: "If the server does not send the NotOnLink status code but it cannot assign any IP addresses to an IA, the server MUST return the IA option in the Reply message with no addresses in the IA and a Status Code option containing status code NoAddrsAvail in the IA." Role: server, proxy. | rfc9915 sec 18.3.2 | done | `TestRequestBindsAndInstalls`, `TestRequestNotOnLinkAndStatus`; tests/15 "NoAddrsAvail Inside The IA On Exhaustion" |
| DH6-102 | Request, NoPrefixAvail: "For any IA_PD option (see Section 21.21) in the Request message to which the server cannot assign any delegated prefixes, the server MUST return the IA_PD option in the Reply message with no prefixes in the IA_PD and with a Status Code option containing status code NoPrefixAvail in the IA_PD." Role: server, proxy. | rfc9915 sec 18.3.2 | done | `TestRequestBindsAndInstalls`, `TestRequestNotOnLinkAndStatus`; tests/15 "NoAddrsAvail Inside The IA On Exhaustion" |
| DH6-103 | "The server MAY assign different addresses and/or delegated prefixes to an IA than those included within the IA of the client's Request message." "The server MUST NOT include any addresses or delegated prefixes in the IA that the server does not assign to the client." Role: server, proxy. | rfc9915 sec 18.3.2 | done | `TestRequestBindsAndInstalls`, `TestRequestNotOnLinkAndStatus`; tests/15 "NoAddrsAvail Inside The IA On Exhaustion" |
| DH6-104 | "The T1/T2 times set in each applicable IA option for a Reply MUST be the same values across all IAs. The server MUST determine the T1/T2 times across all of the applicable client's bindings in the Reply." (Repeated verbatim for Renew in 18.3.4 and Rebind in 18.3.5.) Role: server, proxy. | rfc9915 sec 18.3.2, 18.3.4, 18.3.5 | done | `TestTimersAndLifetimes` |
| DH6-105 | "The server SHOULD include a Reconfigure Accept option (see Section 21.20) if the server policy enables the reconfigure mechanism and the client supports it." Role: server (only if Reconfigure is implemented). | rfc9915 sec 18.3.2 | deferred | deferred, ADR 0040 point 5 |
| DH6-106 | Repeated Request for an existing binding: "the server sends a Reply message with existing bindings, possibly with updated lifetimes. The server may update the bindings according to its local policies, but the server SHOULD generate the response again and not simply retransmit previously sent information, even if the 'transaction-id' field value matches a previous transmission. The server MUST NOT cache its responses." Role: server, proxy. | rfc9915 sec 18.3.2 | done | `TestRequestBindsAndInstalls`, `TestRequestNotOnLinkAndStatus`; tests/15 "NoAddrsAvail Inside The IA On Exhaustion" |
| DH6-107 | Confirm receipt: "If all of the addresses in the Confirm message pass this test, the server returns a status of Success. If any of the addresses do not pass this test, the server returns a status of NotOnLink." (rfc8415's "Unicast transmission of Confirm messages is not allowed" sentence is deleted; the unicast rule is now DH6-222.) Role: server, proxy. | rfc9915 sec 18.3.3 | done | `TestConfirmSuccessNotOnLinkAndSilence`; tests/15 "A Confirm Is Answered Success, NotOnLink Or Not At All" |
| DH6-108 | Confirm with no knowledge: "If the server is unable to perform this test (for example, the server does not have information about prefixes on the link to which the client is connected) or there were no addresses in any of the IAs sent by the client, the server MUST NOT send a Reply to the client." Role: server, proxy. | rfc9915 sec 18.3.3 | done | `TestConfirmSuccessNotOnLinkAndSilence`; tests/15 "A Confirm Is Answered Success, NotOnLink Or Not At All" |
| DH6-109 | Confirm Reply: the server "ignores the T1 and T2 fields in the IA options and the preferred-lifetime and valid-lifetime fields in the IA Address options"; copies the transaction ID; "The server MUST include in the Reply message a Server Identifier option (see Section 21.3) containing the server's DUID and the Client Identifier option (see Section 21.2) from the Confirm message. The server includes a Status Code option (see Section 21.13) indicating the status of the Confirm message." Role: server, proxy. | rfc9915 sec 18.3.3 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-110 | Renew, binding found: "the server sends the IA back to the client with new lifetimes and, if applicable, T1/T2 times. If the server is unable to extend the lifetimes of an address or delegated prefix in the IA, the server MAY choose not to include the IA Address option (see Section 21.6) for that address or IA Prefix option (see Section 21.22) for that delegated prefix. If the server chooses to include the IA Address or IA Prefix option for such an address or delegated prefix, the server SHOULD set T1 and T2 values to the valid lifetime for the IA option unless the server also includes other addresses or delegated prefixes that the server is able to extend for the IA." Role: server, proxy. | rfc9915 sec 18.3.4 | done | `TestRenewExtendsNoBindingAndRetires`; tests/04 "The IPv6 Renewal Is Answered"; tests/15 "A Renew For A Key With No Binding Gets NoBinding" |
| DH6-111 | Renew, not appropriate for the link: "If the server finds that any of the addresses in the IA are not appropriate for the link to which the client is attached, the server returns the address to the client with lifetimes of 0"; likewise for delegated prefixes. Role: server, proxy. | rfc9915 sec 18.3.4 | done | `TestRenewExtendsNoBindingAndRetires`; tests/04 "The IPv6 Renewal Is Answered"; tests/15 "A Renew For A Key With No Binding Gets NoBinding" |
| DH6-112 | Renew, no binding, three choices by policy: "If the server is configured to create new bindings as a result of processing Renew messages, the server SHOULD create a binding and return the IA with assigned addresses or delegated prefixes with lifetimes and, if applicable, T1/T2 times" (MAY use the prefix-length hint per RFC8168); if configured to create but it "will not assign any leases to an IA, the server returns the IA option containing a Status Code option (see Section 21.13) with the NoAddrsAvail or NoPrefixAvail status code and a status message for a user"; "If the server does not support creation of new bindings for the client sending a Renew message or if this behavior is disabled according to the server's policy or configuration information, the server returns the IA option containing a Status Code option with the NoBinding status code and a status message for a user." Role: server, proxy. | rfc9915 sec 18.3.4 | done | `TestRenewExtendsNoBindingAndRetires`; tests/04 "The IPv6 Renewal Is Answered"; tests/15 "A Renew For A Key With No Binding Gets NoBinding" |
| DH6-113 | Renew Reply: copies the transaction ID; "The server MUST include in the Reply message a Server Identifier option (see Section 21.3) containing the server's DUID and the Client Identifier option (see Section 21.2) from the Renew message"; "The server MAY include options containing the IAs and values for other configuration parameters, even if those parameters were not requested in the Renew message." Role: server, proxy. | rfc9915 sec 18.3.4 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-114 | Rebind receipt: binding found and leases appropriate "according to the server's explicit configuration information, the server SHOULD send the IA back to the client with new lifetimes and, if applicable, T1/T2 values"; unable to extend an address or prefix, the server "MAY choose not to include" it. (rfc8415's "Unicast transmission of Rebind messages is not allowed" sentence is deleted; the unicast rule is now DH6-222.) Role: server, proxy. | rfc9915 sec 18.3.5 | done | `TestRebindExtendsCreatesAndRefuses`; tests/15 "A Rebind After The Lease Was Lost Returns In Place" |
| DH6-115 | Rebind, binding found but leases "no longer appropriate for the link to which the client's interface is attached according to the server's explicit configuration information, the server returns those addresses or delegated prefixes to the client with lifetimes of 0." Role: server, proxy. | rfc9915 sec 18.3.5 | done | `TestRebindExtendsCreatesAndRefuses`; tests/15 "A Rebind After The Lease Was Lost Returns In Place" |
| DH6-116 | Rebind, no binding, the "does not know" rule: the server checks whether the IA's addresses and prefixes are appropriate for the client's link "according to the server's explicit configuration information. For any address that is not appropriate for the link to which the client's interface is attached, the server MAY include the IA Address option with lifetimes of 0. For any delegated prefix that is not appropriate ... the server MAY include the IA Prefix option with lifetimes of 0. The Reply with lifetimes of 0 constitutes an explicit notification to the client that the specific addresses and delegated prefixes are no longer valid and MUST NOT be used by the client. If the server chooses to not include any IAs containing IA Address or IA Prefix options with lifetimes of 0 and the server does not include any other IAs with leases and/or status codes, the server does not send a Reply message. In this situation, the server discards the Rebind message." Role: server, proxy. | rfc9915 sec 18.3.5 | done | `TestRebindExtendsCreatesAndRefuses`; tests/15 "A Rebind After The Lease Was Lost Returns In Place" |
| DH6-117 | Rebind, no binding, leases on-link, three choices by policy: if configured to create new bindings on Rebind "the server SHOULD create a binding and return the IA with allocated leases with lifetimes and, if applicable, T1/T2 values and other information requested by the client. The server MUST NOT return any addresses or delegated prefixes in the IA that the server does not assign to the client"; configured to create but cannot: NoAddrsAvail or NoPrefixAvail with a status message; not configured to create: "the server returns the IA option containing a Status Code option with the NoBinding status code and a status message for a user." Role: server, proxy. | rfc9915 sec 18.3.5 | done | `TestRebindExtendsCreatesAndRefuses`; tests/15 "A Rebind After The Lease Was Lost Returns In Place" |
| DH6-118 | Rebind and Rapid Commit coupling: "the server SHOULD only create new bindings during processing of a Rebind message if the server is configured to respond with a Reply message to a Solicit message containing the Rapid Commit option." Role: server, proxy. | rfc9915 sec 18.3.5 | done | `TestRebindExtendsCreatesAndRefuses`; tests/15 "A Rebind After The Lease Was Lost Returns In Place" |
| DH6-119 | Rebind Reply: copies the transaction ID; "The server MUST include in the Reply message a Server Identifier option (see Section 21.3) containing the server's DUID and the Client Identifier option (see Section 21.2) from the Rebind message"; MAY include unrequested IAs and parameters; T1/T2 the same across IAs. Role: server, proxy. | rfc9915 sec 18.3.5 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-120 | Information-request receipt: the Reply copies the transaction ID; "The server MUST include a Server Identifier option (see Section 21.3) containing the server's DUID in the Reply message. If the client included a Client Identifier option (see Section 21.2) in the Information-request message, the server copies that option to the Reply message"; "The server MAY include additional options that were not requested"; "If the Information-request message received from the client did not include a Client Identifier option, the server SHOULD respond with a Reply message containing any configuration parameters that are not determined by the client's identity." Role: server, proxy. | rfc9915 sec 18.3.6 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-121 | Release receipt: the Reply copies the transaction ID; "If the IAs in the message are in a binding for the client and the leases in the IAs have been assigned by the server to those IAs, the server deletes the leases from the IAs and makes the leases available for assignment to other clients. The server ignores leases not assigned to the IAs, although it may choose to log an error." Role: server, proxy. | rfc9915 sec 18.3.7 | done | `TestReleaseAndDecline`; tests/04 "The Release Ends The Session" |
| DH6-122 | Release Reply contents: "the server generates a Reply message and includes a Status Code option (see Section 21.13) with the value Success, a Server Identifier option (see Section 21.3) with the server's DUID, and a Client Identifier option (see Section 21.2) with the client's DUID. For each IA in the Release message for which the server has no binding information, the server adds an IA option using the IAID from the Release message and includes a Status Code option with the value NoBinding in the IA option. No other options are included in the IA option." A server "may choose to retain a record of assigned leases and IAs after the lifetimes on the leases have expired". Role: server, proxy. | rfc9915 sec 18.3.7 | done | `TestReleaseAndDecline`; tests/04 "The Release Ends The Session" |
| DH6-123 | Decline receipt: "If the IAs in the message are in a binding for the client and the addresses in the IAs have been assigned by the server to those IAs, the server deletes the addresses from the IAs. The server ignores addresses not assigned to the IAs"; "the server SHOULD mark the addresses declined by the client so that those addresses are not assigned to other clients and MAY choose to make a notification that addresses were declined. Local policy on the server determines when the addresses identified in a Decline message may be made available for assignment." Role: server, proxy. | rfc9915 sec 18.3.8 | done | `TestReleaseAndDecline`; tests/15 "A Declined Address Is Withheld" |
| DH6-124 | Decline Reply contents: msg-type REPLY, transaction ID copied, a Status Code option Success, Server Identifier with the server's DUID, Client Identifier with the client's DUID; "For each IA in the Decline message for which the server has no binding information, the server adds an IA option using the IAID from the Decline message and includes a Status Code option with the value NoBinding in the IA option. No other options are included in the IA option." Role: server, proxy. | rfc9915 sec 18.3.8 | done | `TestReleaseAndDecline`; tests/15 "A Declined Address Is Withheld" |
| DH6-125 | Advertise creation: msg-type ADVERTISE, transaction ID copied from the Solicit, "includes its server identifier in a Server Identifier option (see Section 21.3) and copies the Client Identifier option (see Section 21.2) from the Solicit message into the Advertise message." Role: server, proxy. | rfc9915 sec 18.3.9 | done | `TestBuildAndDatagramRoundTrip`, every engine test |
| DH6-126 | Preference: "The server MAY add a Preference option (see Section 21.8) to carry the preference value for the Advertise message. The server implementation SHOULD allow the setting of a server preference value by the administrator. The server preference value MUST default to 0 unless otherwise configured by the server administrator." 21.8 adds "Allowed values are from 0 (least) to 255 (most preferred). Absence of option means preference 0." Role: server, proxy. | rfc9915 sec 18.3.9, 21.8 | done | `TestSolicitAdvertisesWithPreference255` |
| DH6-127 | Advertise ORO: "The server MUST include options in the Advertise message containing configuration parameters for all of the options identified in the Option Request option (see Section 21.7) in the Solicit message that the server has been configured to return to the client. If the Option Request option includes a container option, the server MUST include all the options that are eligible to be encapsulated in the container"; the ORO "MAY be used to signal support for a feature even when that option is encapsulated, as in the case of the Prefix Exclude option [RFC6603]"; "The server MAY return additional options". Role: server, proxy. | rfc9915 sec 18.3.9 | done | `TestSolicitAdvertisesWithPreference255`, `TestInformationRequest` |
| DH6-128 | Advertise IAs: "The server MUST include IA options in the Advertise message containing any addresses and/or delegated prefixes that would be assigned to IAs contained in the Solicit message from the client"; address and prefix hints "MAY" be used; "If the server is not going to assign an address or delegated prefix received as a hint in the Solicit message, the server MUST NOT include this address or delegated prefix in the Advertise message." Role: server, proxy. | rfc9915 sec 18.3.9 | done | `TestSolicitStatusInsideTheIA`; tests/15 "A PD-Only Subscriber Gets NoAddrsAvail In Its IA_NA" |
| DH6-129 | Advertise with nothing to give: "If the server will not assign any addresses to an IA_NA in subsequent Request messages from the client, the server MUST include the IA option in the Advertise message with no addresses in that IA and a Status Code option (see Section 21.13) encapsulated in the IA option containing status code NoAddrsAvail"; the same for IA_PD with NoPrefixAvail. Role: server, proxy. | rfc9915 sec 18.3.9 | done | `TestSolicitStatusInsideTheIA`; tests/15 "A PD-Only Subscriber Gets NoAddrsAvail In Its IA_NA" |
| DH6-130 | Transmission to a directly attached client: "the server unicasts the Advertise or Reply message directly to the client using the address in the source address field from the IP datagram in which the original message was received. The Advertise or Reply message MUST be unicast through the interface on which the original message was received." Role: server, proxy (a proxy on the subscriber link answers from its link address to the client's link-local source, port 546). The section does not say where the reply is from; it leaves from the group's link-local to a link-local destination, since a CPE's firewall may accept DHCPv6 from fe80::/10 alone (osvbng #1041). | rfc9915 sec 18.3.10 | done | `TestBuildAndDatagramRoundTrip`, `TestDhcpv6SessionComesUpUnified`, `TestAReplyToALinkLocalLeavesFromTheGroupsLinkLocal`; tests/15 "Rapid Commit On Takes The Two-Message Exchange" |
| DH6-131 | Transmission via relay: "If the original message was received in a Relay-forward message, the server constructs a Relay-reply message with the Reply message in the payload of a Relay Message option (see Section 21.10). If the Relay-forward messages included an Interface-Id option (see Section 21.18), the server copies that option to the Relay-reply message. The server unicasts the Relay-reply message directly to the relay agent using the address in the source address field from the IP datagram in which the Relay-forward message was received." Role: server. | rfc9915 sec 18.3.10 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`, `TestRelayChainParsesAndRebuilds`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-132 | Reconfigure creation: transaction-id 0, Server Identifier and Client Identifier included; "The server MUST use DHCP authentication in the Reconfigure message (see Section 20.4)"; "The server MUST include a Reconfigure Message option (see Section 21.19)"; "The server MUST NOT include any other options in the Reconfigure message, except as specifically allowed"; sent unicast to the client or, lacking a usable address, in a Relay-reply via the relay; retransmitted from REC_TIMEOUT doubling up to REC_MAX_RC attempts, then the server "SHOULD abort the reconfigure process for that client." Role: server (only if Reconfigure is implemented; the RKAP MUST makes it costly). | rfc9915 sec 18.3.11, 19.3 | deferred | deferred, ADR 0040 point 5 |
| DH6-133 | Unicast reception: rfc8415's "the server is not supposed to accept unicast traffic when it is not explicitly configured to do so" and the per-message allowance under the Server Unicast option are gone; rfc9915 has one rule for all client messages, DH6-222. Role: server, proxy. | rfc9915 App. A | n/a | removed in rfc9915 (rfc8415 section 18.4 is deleted whole; rfc9915 sec 16 carries "Servers SHOULD NOT accept unicast traffic from clients") |
| DH6-134 | UseMulticast: rfc8415's reply (discard the unicast message and answer with an Advertise or Reply carrying status UseMulticast, Server Identifier and Client Identifier) is gone; rfc9915 obsoletes the status code and "servers will no longer check for unicast traffic" (App. A), so a unicast client message is simply not accepted (DH6-222). Role: server, proxy. | rfc9915 App. A | n/a | removed in rfc9915 (rfc8415 section 18.4 is deleted whole; UseMulticast is "Obsoleted; no longer used" in rfc9915 sec 21.13) |
| DH6-135 | Relay destinations: "The relay agent SHOULD be configured to use a list of destination addresses that includes unicast addresses. The list of destination addresses MAY include the All_DHCP_Servers multicast address or other addresses selected by the network administrator. If the relay agent has not been explicitly configured, it MUST use the All_DHCP_Servers multicast address as the default." Role: relay, proxy (upstream). | rfc9915 sec 19 | done | `TestIpv6RelayLeavesAndVerifiers`; tests/14 "With kea1 Paused A New IPv6 Session Comes Up Through kea2 And NoPrefixAvail Is Relayed Inside The IA" (the unicast list is mandatory under RELAY and PROXY, so the multicast default's case cannot arise; design/dhcpv6-ipoe.md) |
| DH6-136 | "If the relay agent relays messages to the All_DHCP_Servers multicast address or other multicast addresses, it sets the Hop Limit field to 8." Role: relay, proxy (upstream). | rfc9915 sec 19 | n/a | no multicast destination: the server list is unicast and mandatory (DH6-135) |
| DH6-137 | "If the relay agent receives a message other than Relay-forward and Relay-reply and the relay agent does not recognize its message type, it MUST forward the message as described in Section 19.1.1." Role: relay. (The proxy cannot: it terminates the client exchange, see option 24.) | rfc9915 sec 19 | done | `TestProxy6CapsTheClientLeaseAndRenewsLocallyUntilT1` (an Information-request and a Confirm forwarded under RELAY), `TestRelay6ValidatesByMode` (a Request for another server forwarded) |
| DH6-138 | Relay-forward construction: on a client message, a Relay-forward, "a recognized message type for which it is not the intended target, or an unrecognized message type", the relay "copies the source address from the header of the IP datagram in which the message was received into the peer-address field of the Relay-forward message. The relay agent copies the received DHCP message (excluding any IP or UDP headers) into a Relay Message option (see Section 21.10) in the new message. The relay agent adds to the Relay-forward message any other options it is configured to include." Role: relay, proxy (upstream). | rfc9915 sec 19.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-139 | link-address for a message from a client: "the relay agent places a globally scoped unicast address (i.e., GUA or ULA) from a prefix assigned to the link on which the client should be assigned leases into the link-address field. If such an address is not available, the relay agent may set the link-address field to a link-local address from the interface on which the original message was received. This is not recommended, as it may require that additional information be provided in the server configuration." "The hop-count value in the Relay-forward message is set to 0." Role: relay, proxy (upstream). | rfc9915 sec 19.1.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-140 | Interface-Id on the first hop: "If the relay agent cannot use the address in the link-address field to identify the interface through which the response to the client will be relayed, the relay agent MUST include an Interface-Id option (see Section 21.18) in the Relay-forward message. The server will include the Interface-Id option in its Relay-reply message. The relay agent sets the link-address field as described earlier in this subsection, regardless of whether the relay agent includes an Interface-Id option". Role: relay, proxy (upstream). | rfc9915 sec 19.1.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-141 | Relaying a Relay-forward: "If the message received by the relay agent is a Relay-forward message and the hop-count value in the message is greater than or equal to HOP_COUNT_LIMIT, the relay agent discards the received message." Otherwise peer-address is the datagram source and hop-count is the received value plus 1. Role: relay. | rfc9915 sec 19.1.2, 7.6 | done | `TestRelayForwardAtTheHopLimitOrOnAnUntrustedCircuitIsDropped`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "A Relay-Forward At The Hop-Count Limit Is Dropped Under RELAY" |
| DH6-142 | link-address when relaying from another relay: "If the source address from the IP datagram header of the received message is a globally scoped unicast address (i.e., GUA or ULA), the relay agent sets the link-address field to 0; otherwise, the relay agent sets the link-address field to a globally scoped unicast address (i.e., GUA or ULA) assigned to the interface on which the message was received or includes an Interface-Id option (see Section 21.18) to identify the interface on which the message was received." Role: relay. | rfc9915 sec 19.1.2 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "Kea Sees The LDRA's Level Inside Ours", "A Relay-Forward From A Global Source Carries Link-Address Zero At Our Level" |
| DH6-143 | "A relay agent forwards messages containing prefix delegation options in the same way as it would relay addresses"; "If a server communicates with a client through a relay agent about delegated prefixes, the server may need a protocol or other out-of-band communication to configure routing information for delegated prefixes on any router through which the client may forward traffic." (rfc8987 fills this in, rows DH6-182 to DH6-203.) Role: relay, proxy. | rfc9915 sec 19.1.3 | done | `TestRelayedReplyInstallsTheIPv6Session` (the delegated prefix on the entity); tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-144 | Relaying a Relay-reply: "The relay agent extracts the message from the Relay Message option and relays it to the address contained in the peer-address field of the Relay-reply message. Relay agents MUST NOT modify the message." Role: relay. (The proxy by definition rewrites the client-facing message; it is a server toward the client, not a relay, see option 24.) | rfc9915 sec 19.2 | done | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-145 | Relay-reply link selection: "If the Relay-reply message includes an Interface-Id option (see Section 21.18), the relay agent relays the message from the server to the client on the link identified by the Interface-Id option. Otherwise, if the link-address field is not set to 0, the relay agent relays the message on the link identified by the link-address field." Role: relay, proxy (upstream). | rfc9915 sec 19.2 | done | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-146 | "If the relay agent receives a Relay-reply message, it MUST process the message as defined above, regardless of the type of message encapsulated in the Relay Message option." Role: relay, proxy (upstream). | rfc9915 sec 19.2 | done | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer` (a Release's Reply, a status-only Advertise) |
| DH6-147 | Relay-reply port: the relayed message goes to peer-address; peer-address is a client (which listens on 546) or a relay (which listens on 547), so the relay sends the extracted message to port 546 when peer-address is the client and to 547 when the extracted message is itself a Relay-reply to another relay (ports from 7.2, addressing from 19.2 and 19.3). Role: relay. | rfc9915 sec 19.2, 19.3, 7.2 | done | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-148 | Relay-reply construction by the server: "A response to the client MUST be relayed through the same relay agents as the original client message. The server causes this to happen by creating a Relay-reply message that includes a Relay Message option (see Section 21.10) containing the message for the next relay agent in the return path to the client. The contained Relay-reply message contains another Relay Message option to be sent to the next relay agent, and so on. The server must record the contents of the peer-address fields in the received message so it can construct the appropriate Relay-reply message". The figure 10 example: outer Relay-reply hop-count 1, link-address 0, peer-address A, containing an inner Relay-reply hop-count 0, link-address of C's link, peer-address C, containing the response. Role: server. | rfc9915 sec 19.3 | done | `TestRelayChainParsesAndRebuilds`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "A Nested Relay-Forward On A Trusted Circuit Is Served And The Reply Unwrapped Level By Level" |
| DH6-149 | "Each relay is allowed to insert additional options on the encapsulation level it added but MUST NOT change anything in the message being encapsulated." Relay agents "are expected to be stateless (not retain any state after a message has been processed)"; a relay may include Interface-Id (echoed) or ask for echo of other options [RFC4994], or propose client options via RSOO [RFC6422]. Role: relay, proxy (upstream). | rfc9915 sec 19.4 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions` (the LDRA's bytes forwarded verbatim), `TestRelayLevelOptionsAreReadAtTheRelayLevelOnly` |
| DH6-150 | Authentication (section 20): rfc9915 1.1 records that rfc8415 obsoleted "delayed authentication, lifetime, and timer hints sent by a client"; RKAP (20.4) exists only to protect Reconfigure; IPsec between relays and servers "can" be used (20.1) and is not mandated; "Any DHCP message MUST NOT include more than one Authentication option" (21.11). Not implemented in server, relay or proxy; the only consequence is that Reconfigure cannot be sent (DH6-132). Role: all. | rfc9915 sec 1.1, 20, 20.1, 21.11 | done | recorded (no authentication) |
| DH6-151 | Option occurrence: "each option may appear only in the options area of a DHCP message and may appear only once. If an option does appear multiple times, each instance is considered separate and the data areas of the options MUST NOT be concatenated or otherwise combined." Non-singletons are IA_NA, Vendor Class, Vendor-specific Information and IA_PD (IA_TA is no longer listed); IA Address and IA Prefix may repeat inside their IA. Role: all. | rfc9915 sec 21 | done | `TestParseReadsTheClientMessage`, `TestValidationDrops` |
| DH6-152 | IA_NA T1/T2 from the client: "In a message sent by a client to a server, the T1 and T2 fields SHOULD be set to 0. The server MUST ignore any values in these fields in messages received from a client." Role: server, proxy. | rfc9915 sec 21.4 | done | `TestParseReadsTheClientMessage` |
| DH6-153 | IA_NA T1/T2 to the client: "the client MUST use the values in the T1 and T2 fields for the T1 and T2 times, unless values in those fields are 0"; computed "since reception of the message". "The server selects the T1 and T2 values to allow the client to extend the lifetimes of any addresses in the IA_NA before the lifetimes expire, even if the server is unavailable for some short period of time. Recommended values for T1 and T2 are 0.5 and 0.8 times the shortest preferred lifetime of the addresses in the IA that the server is willing to extend, respectively. If the 'shortest' preferred lifetime is 0xffffffff ('infinity'), the recommended T1 and T2 values are also 0xffffffff. If the time at which the addresses in an IA_NA are to be renewed is to be left to the discretion of the client, the server sets the T1 and T2 values to 0." Role: server, proxy. | rfc9915 sec 21.4 | done | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-154 | IA_NA T1 greater than T2: "If a client receives an IA_NA with T1 greater than T2 and both T1 and T2 are greater than 0, the client discards the IA_NA option and processes the remainder of the message as though the server had not included the invalid IA_NA option." So the server must emit T1 <= T2 (T1 = T2 is legal). Role: server, proxy. | rfc9915 sec 21.4 | done | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-155 | IA Address lifetimes from the client: "the preferred-lifetime and valid-lifetime fields SHOULD be set to 0. The server MUST ignore any received values." "The client SHOULD NOT send the IA Address option with an unspecified address (::)." Role: server, proxy. | rfc9915 sec 21.6 | done | `TestParseReadsTheClientMessage` |
| DH6-156 | IA Address lifetimes to the client: "the client MUST use the values in the preferred-lifetime and valid-lifetime fields for the preferred and valid lifetimes. The values in these fields are the number of seconds remaining in each lifetime. The client MUST discard any addresses for which the preferred lifetime is greater than the valid lifetime." Role: server, proxy (preferred <= valid always). | rfc9915 sec 21.6 | done | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-157 | ORO: "A client MUST include an Option Request option in a Solicit, Request, Renew, Rebind, or Information-request message"; "The Option Request option MUST NOT include the following option codes": Client Identifier, Server Identifier, IA_NA, IA_TA ("option obsoleted"), IA_PD, IA Address, IA Prefix, ORO, Elapsed Time, Preference, Relay Message, Authentication, Server Unicast ("option obsoleted"), Status Code, Rapid Commit, User Class, Vendor Class, Interface-Id, Reconfigure Message, Reconfigure Accept; "Other top-level option codes MUST appear in the Option Request option or they will not be sent by the server. Only top-level option codes MAY appear in the Option Request option. Option codes encapsulated in a container option SHOULD NOT appear"; "See [IANA-OPTION-DETAILS] for the authoritative list of which option codes are required, permitted, or forbidden" (rfc8415's Table 4 is gone). The ORO is never echoed; the server answers it with the requested options. Role: server, proxy. | rfc9915 sec 21.7 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-158 | Elapsed Time option (8): "A client MUST include an Elapsed Time option in messages"; hundredths of a second since the first message of the exchange, 0 in the first message, 0xffff saturates; "Servers and relay agents use the data value in this option as input to policy that controls how a server responds to a client message. For example, the Elapsed Time option allows a secondary DHCP server to respond to a request when a primary server has not answered in a reasonable time." Role: server, relay, proxy. | rfc9915 sec 21.9 | n/a | n/a, the note |
| DH6-159 | Relay Message option (9): "In a Relay-forward message, the received message, relayed verbatim to the next relay agent or server; in a Relay-reply message, the message to be copied and relayed to the relay agent or client whose address is in the peer-address field of the Relay-reply message." Role: relay, server, proxy (upstream). | rfc9915 sec 21.10 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; #204 for the Relay Message |
| DH6-160 | Server Unicast option (12): "The Server Unicast option is obsolete. Please refer to [RFC8415] for historical information on this option. The server MUST NOT send this option. When any entity receives the Server Unicast option, the option SHOULD be ignored and the message processing should continue as usual." (rfc8415's format and its "a server should only send a Server Unicast option to a client when relay agents are not sending relay agent options" are gone.) Role: server, proxy. | rfc9915 sec 21.12 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; `TestProxyRewriteRemovesTheServerUnicastOption` (the proxy is the server toward the client and removes an upstream's option); tests/14 "A Relayed Client Sent The Server Unicast Option Is Unanswered By Unicast And Rebinds Through The Relay" (under RELAY the upstream's message passes whole, 19.2) |
| DH6-161 | Status Code option (13): status-message is "A UTF-8 encoded [RFC3629] text string suitable for display to an end user. MUST NOT be NUL-terminated"; the option "may appear in the 'options' field of a DHCP message and/or in the 'options' field of another option. If the Status Code option does not appear in a message in which the option could appear, the status of the message is assumed to be Success." Codes (Table 3): Success 0, UnspecFail 1 ("sent by a server"; rfc8415 said by a client or a server), NoAddrsAvail 2, NoBinding 3, NotOnLink 4, UseMulticast 5 ("Obsoleted; no longer used."), NoPrefixAvail 6. Role: server, proxy. | rfc9915 sec 21.13, 7.5 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; #204 for the Relay Message |
| DH6-162 | Rapid Commit option (14): "A client MAY include this option in a Solicit message"; "A server MUST include this option in a Reply message sent in response to a Solicit message when completing the Solicit/Reply message exchange." Role: server, proxy. | rfc9915 sec 21.14 | done | `TestSolicitWithRapidCommitReplies`, `TestSolicitAdvertisesWithPreference255`; tests/04 both blaster runs; tests/15 "Rapid Commit Off Takes The Advertise And Request Path" |
| DH6-163 | Vendor options: "Servers and clients MUST NOT include more than one instance of OPTION_VENDOR_CLASS with the same Enterprise Number"; "Servers and clients MUST NOT send more than one instance of the Vendor-specific Information option with the same Enterprise Number"; vendor-option-data "MUST be encoded as a sequence of code/length/value fields"; "Servers only return the Vendor-specific Information options if specified in Option Request options from clients". Role: server, proxy (if vendor options are ever returned). | rfc9915 sec 21.16, 21.17 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; #204 for the Relay Message |
| DH6-164 | Interface-Id option (18): "The relay agent MAY send the Interface-Id option to identify the interface on which the client message was received"; "The server MUST copy the Interface-Id option from the Relay-forward message into the Relay-reply message the server sends to the relay agent in response to the Relay-forward message. This option MUST NOT appear in any message except a Relay-forward or Relay-reply message." Role: relay, server, proxy. | rfc9915 sec 21.18 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`, `TestRelayLevelOptionsAreReadAtTheRelayLevelOnly`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-165 | Interface-Id content: "Servers MAY use the interface-id field for parameter assignment policies. The interface-id value SHOULD be considered an opaque value, with policies based on exact match only; that is, the interface-id field SHOULD NOT be internally parsed by the server. The interface-id value for an interface SHOULD be stable and remain unchanged, for example, after the relay agent is restarted". Role: relay (what to put in it), server (how to use it). | rfc9915 sec 21.18 | done | `TestLdraIdsAreTheEvidence`; tests/16 "The LDRA's Interface-Id Is The Circuit-Id Evidence" |
| DH6-166 | Reconfigure Message option (19) "can only appear in a Reconfigure message"; msg-type 5 Renew, 6 Rebind, 11 Information-request. Reconfigure Accept option (20): "In the absence of this option, the default behavior is that the client is unwilling to accept Reconfigure messages." Role: server (only if Reconfigure is implemented). | rfc9915 sec 21.19, 21.20 | deferred | deferred, ADR 0040 point 5 |
| DH6-167 | IA_PD T1/T2: from the client "SHOULD be set to 0. The server MUST ignore any values in these fields"; to the client "the client MUST use the values in the T1 and T2 fields for the T1 and T2 timers, unless values in those fields are 0"; "Recommended values for T1 and T2 are 0.5 and 0.8 times the shortest preferred lifetime of the prefixes in the IA_PD that the server is willing to extend"; 0 leaves renewal to the client; T1 > T2 with both non-zero makes the client discard the IA_PD. Role: server, proxy. | rfc9915 sec 21.21 | done | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-168 | IA Prefix lifetimes from the client: "the preferred-lifetime and valid-lifetime fields SHOULD be set to 0. The server MUST ignore any received values in these lifetime fields." "The client SHOULD NOT send an IA Prefix option with 0 in the 'prefix-length' field (and an unspecified value (::) in the 'IPv6-prefix' field). A client MAY send a non-zero value in the 'prefix-length' field and the unspecified value (::) in the 'IPv6-prefix' field to indicate a preference for the size of the prefix to be delegated." Role: server, proxy. | rfc9915 sec 21.22 | done | `TestParseReadsTheClientMessage` |
| DH6-169 | IA Prefix lifetimes to the client: "The client MUST discard any prefixes for which the preferred lifetime is greater than the valid lifetime"; values are seconds remaining; "An IA Prefix option may appear only in an IA_PD option. More than one IA Prefix option can appear in a single IA_PD option." Role: server, proxy. | rfc9915 sec 21.22 | done | `TestTimersAndLifetimes`, `TestIpv6ServerLeavesAndVerifiers` |
| DH6-170 | Information Refresh Time option (32): "A DHCP client MUST request this option in the Option Request option (see Section 21.7) when sending Information-request messages. A client MUST NOT request this option in the Option Request option in any other messages. A server sending a Reply to an Information-request message SHOULD include this option if it is requested in the Option Request option of the Information-request. The option value MUST NOT be smaller than IRT_MINIMUM. This option MUST only appear in the top-level options area of Reply messages." Absent, "the client MUST behave as if the option with the value IRT_DEFAULT was provided"; a value below IRT_MINIMUM is raised to IRT_MINIMUM by the client. Role: server, proxy. | rfc9915 sec 21.23, 7.6 | done | `TestInformationRequest` |
| DH6-171 | SOL_MAX_RT option (82): value "MUST be in this range: 60 <= 'value' <= 86400"; "A DHCP client MUST include the SOL_MAX_RT option code in any Option Request option (see Section 21.7) it sends in a Solicit message. The DHCP server MAY include the SOL_MAX_RT option in any response it sends to a client that has included the SOL_MAX_RT option code in an Option Request option. The SOL_MAX_RT option is sent as a top-level option"; the client "MUST ignore any SOL_MAX_RT option values that are less than 60 or more than 86400" and "MUST set its internal SOL_MAX_RT parameter" to a valid value. Server inclusion is MAY, not SHOULD. Role: server, proxy. | rfc9915 sec 21.24 | done | recorded (SOL_MAX_RT and INF_MAX_RT not sent) |
| DH6-172 | INF_MAX_RT option (83): same range 60 to 86400; "A DHCP client MUST include the INF_MAX_RT option code in any Option Request option (see Section 21.7) it sends in an Information-request message. The DHCP server MAY include the INF_MAX_RT option in any response it sends to a client that has included the INF_MAX_RT option code in an Option Request option"; top-level; client MUST ignore out-of-range and MUST set a valid value. Role: server, proxy. | rfc9915 sec 21.25 | done | recorded (SOL_MAX_RT and INF_MAX_RT not sent) |
| DH6-173 | Obsoleted mechanisms: rfc8415 25 ("implementations conformant to this document MUST NOT rely on them": delayed authentication; client lifetime hints, "servers MUST ignore any requested lifetime value"; client T1/T2 hints, "servers MUST ignore any T1/T2 values supplied by a client") is deleted. The server MUST-ignore rules survive in 21.4, 21.6, 21.21 and 21.22 (DH6-152, DH6-155, DH6-167, DH6-168) and rfc9915 1.1 records what rfc8415 obsoleted; rfc9915's own obsoletions are DH6-227. Role: server, proxy. | rfc9915 sec 1.1 | n/a | removed in rfc9915 (section 25 Obsoleted Mechanisms is deleted; 25 is now References) |
| DH6-174 | Appendix B, where the Server Identifier option appears: Advertise, Request, Renew, Decline, Release, Reply, Reconfigure, and Information-request only when answering a Reconfigure; never in Solicit, Confirm, Rebind. Hence the proxy must swap the Server Identifier in Request, Renew, Release and Decline (client to upstream) and in Advertise and Reply (upstream to client), and must see the client's Confirm and Rebind without one. (Informational table; 16.x and 18.2.x text is authoritative and agrees.) Role: proxy, server. | rfc9915 App. B, 16.2 to 16.12, 18.2.1 to 18.2.8 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-175 | Appendix B, server-sent option placement: Preference only in Advertise; Rapid Commit in Solicit and Reply; Status Code in Advertise and Reply (and inside IAs); Interface-Id only in Relay-forward and Relay-reply; Reconfigure Message only in Reconfigure; Reconfigure Accept in Solicit, Advertise, Request, Renew, Rebind, Reply, Information-request; Information Refresh Time only in Reply; SOL_MAX_RT in Advertise and Reply; INF_MAX_RT only in Reply; Authentication in Reply and Reconfigure; Relay Message only in Relay-forward and Relay-reply; Vendor-specific Information additionally in Relay-forward and Relay-reply. The Server Unicast column of rfc8415 is gone (option obsoleted). Role: server, relay, proxy. | rfc9915 App. B | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-176 | Appendix B, IA and ORO placement: IA_NA and IA_PD appear in Solicit, Advertise, Request, Confirm (IA_NA only), Renew, Rebind, Decline, Release, Reply, and never in Information-request, Reconfigure or the relay messages (the IA_TA column of rfc8415 is gone; consistent with 16.12, "the message includes an IA option" is a discard reason, so a Reply to Information-request carries no IA); ORO in Solicit, Request, Renew, Rebind, Information-request only; Elapsed Time in every client message. Role: server, proxy. | rfc9915 App. B, 16.12, 18.3.6 | done | `TestParseReadsTheClientMessage`, `TestReleaseAndDecline`; the scripted client builds them |
| DH6-177 | rfc3646 DNS Recursive Name Server option (23): a list of IPv6 addresses "in the order of preference for use by the client resolver"; "option-len: Length of the list of DNS recursive name servers in octets; must be a multiple of 16". Role: server, proxy. | rfc3646 sec 3 | done | `TestDomainListEncoding`, `TestInformationRequest`; tests/15 "An Information-request Is Answered With The DNS Options" |
| DH6-178 | rfc3646 Domain Search List option (24): "The list of domain names in the 'searchlist' MUST be encoded as specified in section 'Representation and use of domain names' of RFC 3315" (rfc9915 section 10: RFC1035 3.1 wire form, never compressed). Role: server, proxy. | rfc3646 sec 4, rfc9915 sec 10 | done | `TestDomainListEncoding`, `TestInformationRequest`; tests/15 "An Information-request Is Answered With The DNS Options" |
| DH6-179 | rfc3646 placement: "The DNS Recursive Name Server option MUST NOT appear in any other than the following messages: Solicit, Advertise, Request, Renew, Rebind, Information-Request, and Reply"; the same list for the Domain Search List option. Role: server, proxy. | rfc3646 sec 5 | done | `TestDomainListEncoding`, `TestInformationRequest`; tests/15 "An Information-request Is Answered With The DNS Options" |
| DH6-180 | rfc3646 client side: a client "SHOULD require DHCP authentication" before installing DNS servers and manually configured DNS parameters "SHOULD NOT be overridden by DHCP" (client-only; recorded because a CPE may ignore our DNS options without it being a BNG defect). Role: none (client). | rfc3646 sec 6 | n/a | n/a, the note |
| DH6-181 | rfc6603 Prefix Exclude option (67), inside IA Prefix, at most one per IA Prefix, signalled by the client putting 67 in its ORO (4.1, 5.1, 18.3.9 of rfc9915); a delegating router that does not support it "acts as specified in [RFC3633]" (5.2), so support is optional for a BNG server and a plain relay never touches it. Verdict: not applicable to step 6; it is for the link model where the WAN /64 is carved out of the delegated prefix, which a BNG with a separate access prefix does not need. Cost if ever added: a server-side option encoder with the left-shifted subnet-ID packing of 4.2 and a Release rule (6.2, NoBinding on a new excluded prefix). Role: server (n/a). | rfc6603 sec 4.1, 4.2, 5.2, 6.2 | n/a | n/a, the note |
| DH6-182 | rfc6939 Client Link-Layer Address option (79): "link-layer type: Client link-layer address type. The link-layer type MUST be a valid hardware type assigned by the IANA, as described in [RFC0826]" (Ethernet is 1); option-length is 2 plus the address length. Role: relay, proxy (upstream). | rfc6939 sec 4 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-183 | rfc6939 relay behavior: "DHCPv6 relay agents that receive messages originating from clients (for example, Solicit and Request, but not, for example, Relay-Forward or Advertise) MAY include the link-layer source address of the received DHCPv6 message in the Client Link-Layer Address option, in relayed DHCPv6 Relay-Forward messages. The DHCPv6 relay agent behavior can depend on configuration that decides whether the Client Link-Layer Address option needs to be included." First-hop relays only (section 1). Role: relay, proxy (upstream). | rfc6939 sec 1, 5 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions` (option 79 for a client's own message only); tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-184 | rfc6939 server behavior: "If the DHCPv6 server is configured to store or use a client link-layer address, it SHOULD look for the Client Link-Layer Address option in the Relay-Forward DHCP message of the DHCPv6 relay agent closest to the client"; "If the DHCP server receives a Client Link-Layer Address option anywhere in any encapsulated message that is not a Relay-Forward DHCP message, the server MUST silently ignore that option"; "There is no requirement that a server return this option and its data in a downstream DHCP message." Role: server, proxy (as server). | rfc6939 sec 6 | done | `TestRelayLevelOptionsAreReadAtTheRelayLevelOnly` |
| DH6-185 | rfc6939 client behavior: "The DHCPv6 client MUST NOT send the Client Link-Layer Address option, and MUST ignore the Client Link-Layer Address option if received." Combined with DH6-184 the server never emits option 79 toward the client. Role: server, proxy. | rfc6939 sec 7 | done | `TestRelayLevelOptionsAreReadAtTheRelayLevelOnly` (never sent toward a client: WrapReply echoes the Interface-Id alone) |
| DH6-186 | rfc6939 trust: "It is possible for a rogue DHCPv6 relay agent to insert an incorrect Client Link-Layer Address option"; a client can pose as a relay by sending its own Relay-Forward; "DHCP server administrators are strongly advised to configure DHCP servers that use this option to communicate with their relay agents using IPsec". rfc6939 does not define a "trusted relay" term; trust is a deployment property of the relay-to-server path. A BNG relay that is itself the first hop and drops client-originated Relay-forward messages on access ports is what makes its option 79 trustworthy. Role: relay, server, proxy. | rfc6939 sec 9 | done | `TestRelayForwardAtTheHopLimitOrOnAnUntrustedCircuitIsDropped`; tests/16 "A Relay-Forward On The Untrusted Circuit Is Dropped" |
| DH6-187 | rfc4649 Remote-ID option (37): "option-len: 4 + the length, in octets, of the remote-id field. The minimum option-len is 5 octets"; enterprise-number is "The vendor's registered Enterprise Number as registered with IANA"; remote-id is "The opaque value", vendor specific; "Each vendor must ensure that the remote-id is unique for its enterprise-number"; "This option may be added by DHCPv6 relay agents that terminate switched or permanent circuits and have mechanisms to identify the remote host end of the circuit." Role: relay, proxy (upstream). | rfc4649 sec 3 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables" |
| DH6-188 | rfc4649 relay behavior: "DHCPv6 relay agents may be configured to include a Remote-ID option in relayed (RELAY-FORW) DHCPv6 messages." Role: relay, proxy (upstream). | rfc4649 sec 4 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables" |
| DH6-189 | rfc4649 server behavior: "The combined enterprise-number and remote-id SHOULD be considered an opaque value, with policies based on exact string match only; that is, the remote-id field SHOULD NOT be internally parsed by the server. There is no requirement that a server return this option and its data in a RELAY-REPLY message." Confidence in the value "is no higher than the confidence that the relay agent has in the information it puts in the option." Role: server, proxy (as server). | rfc4649 sec 5, 6 | done | `TestLdraIdsAreTheEvidence` (opaque, exact, hex when not printable) |
| DH6-190 | rfc4580 Subscriber-ID option (38): "option-len: length, in octets, of the subscriber-id field. The minimum length is 1 octet"; the value "is intended to be stable as customers connect through different paths, and as network changes occur"; "the format and encoding of the data in the option is not standardized"; in dual-stack networks "it may be beneficial to use" the NVT ASCII encoding of the DHCPv4 suboption. Role: relay, proxy (upstream). | rfc4580 sec 2 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables" |
| DH6-191 | rfc4580 relay and server behavior: "DHCPv6 relay agents may be configured to include a Subscriber-ID option in relayed (RELAY-FORW) DHCPv6 messages"; the server "may use this information, if available, in addition to other relay agent option data"; "There is no special additional processing for this option. There is no requirement that a server return this option and its data in a RELAY-REPLY message." Role: relay, server, proxy. | rfc4580 sec 3, 4 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions` (forwarded and not read); tests/14 "Our Remote-Id And Subscriber-Id Are Inserted From Portable Variables" |
| DH6-192 | rfc6422 RSOO (66) content: "The RSOO MUST NOT contain any option that is not specifically called out as an RSOO-enabled option"; "No DHCP option specified prior to the issuance of this specification is RSOO-enabled"; the IANA registry "Options Permitted in the Relay-Supplied Options Option" lists them (at publication only the ERP Local Domain Name option). DNS options 23 and 24 are not RSOO-enabled. Role: relay, server, proxy. | rfc6422 sec 4 | n/a | RSOO not implemented: nothing of ours is RSOO-enabled and no RSOO is inserted (design/dhcpv6-ipoe.md, the forward) |
| DH6-193 | rfc6422 relay behavior: "Relay agents MAY include an RSOO in the option payload of a Relay-Forward message being sent toward a DHCP server. When relaying the payload of Relay-Reply messages toward clients, relay agents MUST NOT modify the payload. Relay agents MUST NOT send non-RSOO-enabled options in the Relay-Supplied Options option." Role: relay, proxy (upstream). | rfc6422 sec 5 | n/a | RSOO not implemented (DH6-192) |
| DH6-194 | rfc6422 relay filtering: relays implementing RSOO "need to have a configuration parameter that determines whether or not they will relay Relay-Forward messages containing RSOOs"; when configured to disable forwarding they "MUST silently discard any such message"; "Implementations that can be configured in this way MUST examine all Relay-Forward encapsulations, not just the outer encapsulation." Role: relay (only if RSOO is implemented). | rfc6422 sec 5 | n/a | RSOO not implemented (DH6-192) |
| DH6-195 | rfc6422 server behavior: "DHCP servers that implement this protocol specification MUST examine each option contained in an RSOO to see if it is an RSOO-enabled option. DHCP servers MUST silently discard any option contained in an RSOO that is not RSOO-enabled. DHCP server implementations SHOULD have an administrator-configurable list of RSOO-enabled options"; the server "SHOULD add any options that appear in the RSOO for which it has no internal candidate" and "SHOULD discard any options that appear in the RSOO for which it already has one or more candidates"; on nested conflicts "the DHCP server MUST choose no more than one", "MUST NOT forward more than one", and "By default, the DHCP server MUST choose the innermost value". Role: server (only if RSOO is implemented). | rfc6422 sec 6 | n/a | RSOO not implemented (DH6-192) |
| DH6-196 | rfc8987 reminder: relays "MUST forward packets that either contain message codes it may not understand (Section 19 of [RFC8415]) or options that it does not understand (Section 16 of [RFC8415])." Role: relay. | rfc8987 sec 4 | done | `TestRelay6ForwardsWhatItIsNotTheTargetOf`, `TestRelayLevelOptionsAreReadAtTheRelayLevelOnly` (unknown options kept in the forwarded bytes) |
| DH6-197 | rfc8987 G-1: "The delegating relay MUST forward messages bidirectionally between the client and server without changing the contents of the message." Role: relay. | rfc8987 sec 4.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions` (the client's bytes verbatim inside the Relay Message), `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer` (the content unmodified on the way down) |
| DH6-198 | rfc8987 G-2: "The relay MUST allow for multiple prefixes to be delegated for the same client IA_PD. These delegations may have different lifetimes." Role: relay, proxy. | rfc8987 sec 4.1 | n/a | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-199 | rfc8987 G-3: "The relay MUST allow for multiple prefixes (with or without separate IA_PDs) to be delegated to a single client connected to a single interface, identified by its DHCPv6 Client Identifier (DUID)." Role: relay, proxy. | rfc8987 sec 4.1 | n/a | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-200 | rfc8987 G-4: "The relay SHOULD allow the same client identifier (DUID) to have active delegated prefix leases on more than one interface simultaneously unless client DUID uniqueness is necessary for the functioning or security of the network." Role: relay, proxy. | rfc8987 sec 4.1 | n/a | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-201 | rfc8987 G-5: "The maximum number of simultaneous prefixes delegated to a single client MUST be configurable." Role: relay, proxy. | rfc8987 sec 4.1 | n/a | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-202 | rfc8987 G-6: "The relay MUST implement a mechanism to limit the maximum number of active prefix delegations on a single port for all client identifiers and IA_PDs. This value MUST be configurable." (Security section: failure here enables resource depletion on the relay.) Role: relay, proxy. | rfc8987 sec 4.1, 6 | n/a | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-203 | rfc8987 G-7: "It is RECOMMENDED that delegating relays support at least 8 active delegated leases per client device and use this as the default limit." Role: relay, proxy. | rfc8987 sec 4.1 | n/a | n/a, ADR 0040 point 7 (one prefix per session, the model TR-459 draws; the limit is the model) |
| DH6-204 | rfc8987 G-8: "The delegating relay MUST update the lease lifetimes based on the client's reply messages it forwards to the client and only expire the delegated prefixes when the valid lifetime has elapsed." Role: relay, proxy. | rfc8987 sec 4.1 | done | `TestIpv6PoolAllocatesAndRestores`, `TestExpiredArmsNarrowOrEnd`, `TestReleaseAndDecline` |
| DH6-205 | rfc8987 G-9: "On receipt of a Release message from the client, the delegating relay MUST expire the active leases for each of the IA_PDs in the message." Role: relay, proxy. | rfc8987 sec 4.1 | done | `TestIpv6PoolAllocatesAndRestores`, `TestExpiredArmsNarrowOrEnd`, `TestReleaseAndDecline` |
| DH6-206 | rfc8987 R-1: "The relay MUST maintain a local routing table that is dynamically updated with leases and the associated next hops as they are delegated to clients. When a delegated prefix is released or expires, the associated route MUST be removed from the relay's routing table." Role: relay, proxy. | rfc8987 sec 4.2 | done | TestIpoeSessionProgramsIPv6Members (the delegated prefix route at the IA_PD's length in the session's VRF, removed at the delete); tests/03 "IPv6 Upstream From The Address And From The Delegated Prefix Is Forwarded And Counted" |
| DH6-207 | rfc8987 R-2: "The delegating relay's routing entry MUST use the same prefix length for the delegated prefix as given in the IA_PD." Role: relay, proxy. | rfc8987 sec 4.2 | done | TestIpoeSessionProgramsIPv6Members (the delegated prefix route at the IA_PD's length in the session's VRF, removed at the delete); tests/03 "IPv6 Upstream From The Address And From The Delegated Prefix Is Forwarded And Counted" |
| DH6-208 | rfc8987 R-3: "The relay MUST provide a mechanism to dynamically update ingress filters permitting ingress traffic sourced from client delegated leases and blocking packets from invalid source prefixes. This is to implement anti-spoofing as described in [BCP38]. The delegating relay's ingress filter entry MUST use the same prefix length for the delegated prefix as given in the IA_PD." Role: relay, proxy. | rfc8987 sec 4.2 | done | bng-ipoe-input6's FIB source lookup admits the /128 and the delegated prefix at the IA_PD's length and drops the rest; perf ipoe6-baseline forward6 and spoofed6; tests/03 "A Spoofed IPv6 Source Is Dropped And Counted" |
| DH6-209 | rfc8987 R-4: "The relay MAY provide a mechanism to dynamically advertise delegated leases into a routing protocol as they are learned. If such a mechanism is implemented, when a delegated lease is released or expires, the delegated route MUST be withdrawn from the routing protocol." Role: relay, proxy. | rfc8987 sec 4.2 | n/a | The UP never advertises a delegated lease into a routing protocol; the group's pool prefix is the advertised route (ADR 0038), design/dhcpv6-ipoe.md |
| DH6-210 | rfc8987 R-5: "To prevent routing loops, the relay SHOULD implement a configurable policy to drop potential looping packets received on any DHCP-PD client-facing interfaces. The policy SHOULD be configurable on a per-client or per-destination basis"; looping packets are those destined into a prefix delegated to a client on that interface where ingress and egress interface match (and, on multi-access links, source and next-hop link-layer addresses match); an ICMPv6 Type 1 Code 6 "MAY be sent"; "The ICMP policy SHOULD be configurable." Role: relay, proxy. | rfc8987 sec 4.2 | n/a | The delegated prefix route points at the session's DPO, so a looping packet is delivered to the CPE and dropped there (rfc7084 WPD-5); no UP policy, design/dhcpv6-ipoe.md |
| DH6-211 | rfc8987 S-1: "To preserve active client prefix delegations across relay restarts, the relay SHOULD implement at least one of the following: Implement DHCPv6 Bulk Leasequery as defined in [RFC5460]. Store active prefix delegations in persistent storage so they can be reread after the reboot." Role: relay, proxy. | rfc8987 sec 4.3 | done | `TestPdPoolAllocatesAndRestores`; tests/02's VPP kill with a dual-stack session |
| DH6-212 | rfc8987 S-2: "If a client's next-hop link-local address becomes unreachable (e.g., due to a link-down event on the relevant physical interface), routes for the client's delegated prefixes MUST be retained by the delegating relay unless they are released or removed due to expiring DHCP timers." Role: relay, proxy. | rfc8987 sec 4.3 | done | TestIpoeSessionProgramsIPv6Members: the session's routes are the CP's installed state, removed only by the session's delete, never by a link event |
| DH6-213 | rfc8987 S-3: "The relay SHOULD implement DHCPv6 Active Leasequery as defined in [RFC7653] to keep the local lease database in sync with the DHCPv6 server." Role: relay. | rfc8987 sec 4.3 | deferred | Active Leasequery, with Bulk Leasequery in the handover's deferred list |
| DH6-214 | rfc8987 O-1: "The relay SHOULD implement an interface allowing the operator to view the active delegated prefixes. This SHOULD provide information about the delegated lease and client details such as the client identifier, next-hop address, connected interface, and remaining lifetimes." Role: relay, proxy. | rfc8987 sec 4.4 | done | the `ipv6-lease` state container; the clear is step 7's action |
| DH6-215 | rfc8987 O-2: "The relay SHOULD provide a method for the operator to clear active bindings for an individual lease, client, or all bindings on a port." Role: relay, proxy. | rfc8987 sec 4.4 | done | the `ipv6-lease` state container; the clear is step 7's action |
| DH6-216 | rfc8987 O-3: "it is RECOMMENDED that a time synchronization protocol be used by the delegating relays and DHCP servers." Role: relay, proxy. | rfc8987 sec 4.4 | done | recorded (time synchronisation and IPsec, deployment recommendations) |
| DH6-217 | rfc8987 security: "[RFC8213] describes a method for securing traffic between the relay agent and server by sending DHCP messages over an IPsec tunnel. It is RECOMMENDED that this be implemented by the delegating relay"; "It is RECOMMENDED that the operational security practices described in [RFC4778] be implemented." Role: relay, proxy. | rfc8987 sec 6 | done | recorded (time synchronisation and IPsec, deployment recommendations) |
| DH6-218 | rfc8987 observed defects to avoid (section 3): a relay must not drop a new client's Solicit on a port that already has an active PD lease (3.1), must not fabricate NoBinding toward the client when it has no lease state (3.1), must not lose PD routes on reboot (3.2), must not cap one prefix per DUID (3.3), must not pin a DUID to one interface by default (3.4), and must not leave a stale route that bounces traffic between relay and client after the client forgets its lease (3.5). Role: relay, proxy. | rfc8987 sec 3.1 to 3.5 | done | `TestDhcpv6SessionComesUpUnified`, `TestRenewExtendsNoBindingAndRetires`, `TestPdPoolAllocatesAndRestores` |
| DH6-219 | UDP destination ports: "clients MUST send DHCP messages to UDP destination port 547. Servers MUST send Relay-reply messages to UDP destination port 547 and client messages to UDP destination port 546. Relay agents MUST send Relay-forward and Relay-reply messages to UDP destination port 547 and client messages to UDP destination port 546." Role: server, relay, proxy. | rfc9915 sec 7.2 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; tests/04 "DEV-1 Comes Online Dual Stack" |
| DH6-220 | UDP source ports: "It is RECOMMENDED for clients to send messages from UDP source port 546 and for servers and relay agents from UDP source port 547. However, clients, servers, and relay agents MAY send DHCP messages from any UDP source port they are allowed to use." "the Relay Source Port Option [RFC8357] changes some of these rules for servers and relays agents" (rfc8357 not read; we do not implement it). Role: server, relay, proxy. | rfc9915 sec 7.2 | done | `TestParseReadsTheClientMessage`, `TestBuildAndDatagramRoundTrip`; tests/04 "DEV-1 Comes Online Dual Stack" |
| DH6-221 | "Clients SHOULD NOT accept multicast messages." Role: server, proxy (consequence: every Advertise, Reply and Reconfigure to a client is unicast, as 18.3.10 already requires; a multicast reply would be dropped by the client). | rfc9915 sec 16 | n/a | n/a, the note |
| DH6-222 | "Servers SHOULD NOT accept unicast traffic from clients. The Server Unicast option (see Section 21.12) and UseMulticast status code (see Section 21.13) have been obsoleted; hence, clients should no longer send messages to a server's unicast address nor receive the UseMulticast status code. However, a server that previously supported the Server Unicast option and is upgraded to not support it MAY continue to receive unicast messages if it previously sent the client the Server Unicast option." Replaces DH6-29, DH6-133 and DH6-134: a unicast client message is discarded, not answered. Role: server, proxy. | rfc9915 sec 16 | done | `TestValidationDrops`; tests/15 "A Unicast Solicit Is Dropped" |
| DH6-223 | "Relay agents SHOULD NOT accept unicast messages from clients." (A relay still accepts unicast Relay-forward messages from other relays and unicast Relay-reply messages from servers; the rule is about client-originated messages.) Role: relay. | rfc9915 sec 16 | done | `TestRelay6ValidatesByMode` (a unicast client message dropped under every mode); ADR 0145 forwards a Request, Renew, Release or Decline unicast to one of the circuit's own servers under RELAY (`TestRelay6ForwardsAMessageUnicastToOneOfItsServers`) |
| DH6-224 | First-hop relay and option 79: "The relay SHOULD insert a Client Link-Layer Address option as described in [RFC6939]." (rfc8415 had no keyword here; rfc6939 5 is a MAY, DH6-183; rfc9915 19.1.1 raises it to SHOULD for a relay relaying a message from a client.) Role: relay, proxy (upstream). | rfc9915 sec 19.1.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-225 | IA_TA option (4) is obsoleted: "The client SHOULD NOT send this option. The server SHOULD NOT send this option. When the server receives an IA_TA option, the option SHOULD be ignored and the message processing should continue as usual." Role: server, proxy (an IA_TA in a Solicit, Request, Renew or Rebind is skipped, not answered with NoAddrsAvail, and the rest of the message is processed). | rfc9915 sec 21.5 | done | `TestParseReadsTheClientMessage`, `TestValidationDrops` |
| DH6-226 | PD client Release rule: "A client that has delegated any of the address space received through DHCP Prefix Delegation MUST NOT issue a DHCP Release on the relevant delegated prefix while any of the address space is outstanding. That includes addresses leased out by DHCPv6 (IA_NA), prefixes delegated via DHCPv6-PD (IA_PD), and addresses autoconfigured by IPv6 Router Advertisements." (rfc9096 WPD-9.) Role: server, relay, proxy (a Release of an IA_PD from a conforming CE router means its LAN has already let the prefix go; rfc8987 G-9 still expires the route on it). | rfc9915 sec 6.3 | n/a | n/a, the note |
| DH6-227 | rfc9915 obsoletions: the IA_TA option, the Server Unicast option and the UseMulticast status code "were not widely deployed while adding complexity to client and server implementations. Legacy implementations MAY support them, but implementations conformant to this document MUST NOT rely on them. Obsoleting these features does not cause any interoperability issues when mixing updated and non-updated clients, relay agents, and servers as these mechanisms were 'optional'." Role: all. | rfc9915 App. A | done | `TestParseReadsTheClientMessage`, `TestValidationDrops` |
| DH6-228 | Router receiving a valid NA for a target with no Neighbor Cache entry: "Routers SHOULD create a new entry for the target address with the link-layer address set to the Target Link-Layer Address Option (if supplied). The entry's reachability state MUST be set to STALE." Role: router (the BNG on every subscriber circuit). | rfc9131 sec 6.1.1 | n/a | deviation, stated: we never create a neighbor entry from ND; the session is the entry (the subscriber's link-layer address and its IA_NA address and delegated prefix are installed on the UP by the admission pipeline and projected to every SRG member, rule 10), so there is no entry to pre-populate and no address resolution to short-cut. The keyword is SHOULD, and the reason for not following it is that an unsolicited NA is an unauthenticated write to forwarding state on a shared access port; rfc9131 10 itself notes the Neighbor Cache exhaustion vector and defers to rfc6583. A subscriber NA is counted and otherwise ignored. |
| DH6-229 | "If the received Neighbor Advertisement does not contain the Target Link-Layer Address Option, the advertisement SHOULD be silently discarded." (router, no existing entry) Role: router. | rfc9131 sec 6.1.1 | n/a | same deviation as DH6-228: every unsolicited NA from a subscriber is discarded for cache purposes whether or not it carries a TLLAO; the parser still reads the TLLAO so the discard can be counted by cause. |
| DH6-230 | Host receiving a valid NA for a target with no Neighbor Cache entry: "Hosts SHOULD silently discard the advertisement. There is no need to create an entry if none exists, since the recipient has apparently not initiated any communication with the target." Role: none (subscriber host); binds our activation announce. | rfc9131 sec 6.1.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-231 | Node configuring a new global address: "a node SHOULD send up to MAX_NEIGHBOR_ADVERTISEMENT Neighbor Advertisement messages"; "The destination address SHOULD be set to the all-routers multicast address." Role: router (receiver). | rfc9131 sec 6.1.2 | done | tests/15 "A Subscriber's Unsolicited NA Is Counted And Dropped Without A Punt" |
| DH6-232 | Override flag on those NAs: "If the address is preferred, then the Override flag SHOULD NOT be set. If the address is in the Optimistic state, then the Override flag MUST NOT be set." Role: router (receiver). | rfc9131 sec 6.1.2 | n/a | consequence only: with no Neighbor Cache entries created from ND (R-1) the Override flag on a subscriber's NA has no effect on the UP; recorded so a capture showing Override clear is not read as a defect. |
| DH6-233 | Pacing: "These advertisements MUST be separated by at least RetransTimer seconds. The first advertisement SHOULD be sent as soon as one of the following events happens: If Optimistic DAD [RFC4429] is used: A new Optimistic Address is assigned to the node interface. If Optimistic DAD is not used: An address changes the state from tentative to preferred." Role: router (receiver); node (our announce, by analogy). | rfc9131 sec 6.1.2 | done | tests/15 "A Subscriber's Unsolicited NA Is Counted And Dropped Without A Punt" |
| DH6-234 | "DHCP server implementations conforming to this specification MUST, for the purposes of address selection, ignore any link-address field whose value is zero", where link-address "refers to both the link-address field of the Relay-Forward message, and the link-address fields in any Relay-Forward messages that may be nested within". Binds our local DHCPv6 server when the AN is an LDRA. | rfc6221 sec 4; rfc8415 sec 13.1 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "LDRA Sessions Come Online Under SERVER, RELAY And PROXY" |
| DH6-235 | LDRA Relay-Forward: "The link-address parameter MUST be set to the unspecified address." "The LDRA MUST set the link-address field of the Relay-Forward message to the Unspecified Address (::)". Inbound validity rule for what we accept from an AN. | rfc6221 sec 5.1, 6.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-236 | LDRA Relay-Forward: "The peer-address parameter MUST be set as specified in Section 6.1", i.e. "The LDRA MUST copy the IP source address from the client-originated message into the peer-address field". The peer-address we see is the client's link-local address. | rfc6221 sec 5.1, 6.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-237 | "The Interface-ID Relay Agent option MUST be included in the Relay-Forward message." "The LDRA MUST include the Interface-ID option [RFC3315] in all Relay-Forward messages." | rfc6221 sec 5.1, 5.3.2, 6.1 | done | `TestLdraIdsAreTheEvidence`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay` (used and echoed when present) |
| DH6-238 | Mandatory options "that MUST be included by the LDRA in all Relay-Forward messages. These are the: Relay-Message Option, Interface-ID Option". | rfc6221 sec 5.3 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-239 | Server (us, local server mode): "The server MUST include the Interface-ID option in the Relay-Reply Message to indicate to the LDRA the interface on which the decapsulated message should be forwarded." | rfc6221 sec 5.2 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "The Relay-Reply Toward The LDRA Is Link-Local To Link-Local On 547 With The Interface-Id Echoed" |
| DH6-240 | "If a Relay-Message would exceed the MTU of the outgoing interface, it MUST be discarded, and an error condition SHOULD be logged." Binds the LDRA and, by rfc8415 19.1 construction, any relay building a Relay-forward; applies to our relay when nesting a second header. | rfc6221 sec 5.3.1 | done | `TestRelayForwardOverTheBudgetIsDropped` |
| DH6-241 | LDRA: "When an LDRA receives a Relay-Reply message with an Interface-ID option present and link-address unspecified, the LDRA MUST relay the decapsulated message to the client on the interface identified in the Interface-ID option." Consequence for us: our Relay-reply toward the LDRA must carry Interface-ID and link-address :: (rfc8415 9.2: both copied from the Relay-forward). | rfc6221 sec 5.3.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-242 | Server: "The Interface-ID SHOULD be considered an opaque value; i.e., the server SHOULD NOT try to parse the contents of the Interface-ID option." "Servers MAY use the Interface-ID for parameter assignment policies." | rfc6221 sec 5.3.2 | done | `TestLdraIdsAreTheEvidence`; tests/16 "The LDRA's Interface-Id Is The Circuit-Id Evidence" |
| DH6-243 | LDRA: "The LDRA SHOULD use the same Interface-ID value for a given interface, and this value SHOULD be retained across restarts." We may key policy on it on that basis. | rfc6221 sec 5.3.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-244 | LDRA: "The LDRA MUST have each of its interfaces configured as either client-facing or network-facing." | rfc6221 sec 6 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-245 | LDRA: "MUST intercept and process all IP traffic received on any client-facing interface that has: destination IP address set to All_DHCP_Relay_Agents_and_Servers (ff02::1:2); protocol type UDP; and destination port 547." | rfc6221 sec 6.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-246 | LDRA: "MUST also prevent the original message from being forwarded on the network-facing interface." "The LDRA MUST NOT forward the original client message to a network-facing interface; it MUST process the message and add the appropriate Relay-Forward options". Consequence: behind a conformant LDRA we never see a bare client Solicit, only Relay-forward. | rfc6221 sec 6.1, 7 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-247 | LDRA: "If the message received on the client-facing interface is a Relay-Forward message, the LDRA MUST set the hop-count field in the newly created Relay-Forward message to the value of the hop-count field in the received message, incremented by 1". Otherwise hop-count is 0 (sec 7.1 example). | rfc6221 sec 6.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-248 | LDRA: "MUST copy the IP destination and link-layer destination addresses from the client-originated message into the IP destination address and link-layer destination address of the Relay-Forward message." So the Relay-forward arrives at us with dst ff02::1:2 and dst MAC 33:33:00:01:00:02, not unicast. | rfc6221 sec 6.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-249 | LDRA: "MUST copy the link-layer source address from the client-originated message into the link-layer source address of the Relay-Forward message." So the source MAC we see is the client's MAC, usable as the Traffic Endpoint MAC (TR-459 6.8.1.5). | rfc6221 sec 6.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-250 | LDRA: "On receipt of a DHCP message on a client-facing interface, the LDRA MUST discard a message if it is of one of the following message types: ADVERTISE (2), REPLY (7), RECONFIGURE (10), RELAY-REPL (13)". | rfc6221 sec 6.1.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-251 | LDRA: "Options contained in the DHCPv6 message MUST NOT be validated by the LDRA, making it the responsibility of the DHCP server to check message option validity". Option validation is ours. | rfc6221 sec 6.1.1 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-252 | LDRA: "An LDRA MUST implement a configuration setting for all client-facing interfaces, marking them either as trusted or as untrusted. This setting SHOULD be configurable per interface." | rfc6221 sec 6.1.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-253 | LDRA: "When a client-facing interface is deemed untrusted, the LDRA MUST discard any message of type RELAY-FORW (12) received from the client-facing interface." Consequence: hop-count 1 or more from an AN means a trusted client-facing port with a relay behind it (sec 7.3). | rfc6221 sec 6.1.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-254 | LDRA: "MUST intercept and process all IP traffic received on the network-facing interface that has: a link-local scoped source address; a link-local scoped destination address; protocol type UDP; and destination port 547". Consequence: our Relay-reply to an LDRA MUST be sent link-local to link-local or the LDRA will not intercept it. | rfc6221 sec 6.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-255 | LDRA: "An LDRA MUST inspect the DHCP message type and only forward Relay-Reply messages. Other DHCP message types MUST be silently discarded." Consequence: a bare Reply or Advertise we send toward a client behind an LDRA is dropped by a conformant LDRA. | rfc6221 sec 6.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-256 | LDRA: "The LDRA SHOULD forward the packet to the correct client-facing interface using the destination link-layer (Media Access Control (MAC)) address or the Interface-ID in the Relay-Reply. The LDRA SHOULD NOT retransmit the packet on any other interface." | rfc6221 sec 6.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-257 | LDRA: "The LDRA MUST copy the link-layer and IP source address from the Relay-Reply message into the IP/UDP packet that is forwarded to the client." Consequence: the source MAC and source IPv6 of our Relay-reply are what the client sees as the server or relay address; in an SGRP that source MAC must be the virtual MAC. | rfc6221 sec 6.2 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-258 | LDRA: "The LDRA SHOULD implement some form of rate-limiting on client-originated traffic in order to prevent excessive process utilisation." | rfc6221 sec 9 | n/a | binds the access node's LDRA; defines the shape we accept or must produce (see option (l)) |
| DH6-259 | Relay (us, nesting): "If the message received by the relay agent is a Relay-forward message and the hop-count value in the message is greater than or equal to HOP_COUNT_LIMIT, the relay agent discards the received message." HOP_COUNT_LIMIT is 8. The relay "sets the hop-count field to the value of the hop-count field in the received message incremented by 1". | rfc8415 sec 19.1.2, 7.6 | done | `TestRelayForwardAtTheHopLimitOrOnAnUntrustedCircuitIsDropped`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "A Relay-Forward At The Hop-Count Limit Is Dropped Under RELAY" |
| DH6-260 | Relay (us, nesting): "If the source address from the IP datagram header of the received message is a globally scoped unicast address (i.e., GUA or ULA), the relay agent sets the link-address field to 0; otherwise, the relay agent sets the link-address field to a globally scoped unicast address (i.e., GUA or ULA) assigned to the interface on which the message was received or includes an Interface-Id option". An LDRA's Relay-forward arrives from the client's link-local source (DH6-236, DH6-248), so our outer link-address is a GUA or ULA of the access-facing interface, or we add our own Interface-Id. | rfc8415 sec 19.1.2 | done | `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "Kea Sees The LDRA's Level Inside Ours", "A Relay-Forward From A Global Source Carries Link-Address Zero At Our Level" |
| DH6-261 | Relay (us, bare client message, no LDRA): "the relay agent places a globally scoped unicast address (i.e., GUA or ULA) from a prefix assigned to the link on which the client should be assigned leases into the link-address field"; a link-local address "is not recommended". "If the relay agent cannot use the address in the link-address field to identify the interface through which the response to the client will be relayed, the relay agent MUST include an Interface-Id option". | rfc8415 sec 19.1.1 | done | `TestRelayForwardCarriesTheGatewayAndOurOptions`; tests/14 "Kea Sees The Group Gateway As Link-Address With Our Interface-Id And Option 79" |
| DH6-262 | Relay (us): "If the relay agent has not been explicitly configured, it MUST use the All_DHCP_Servers multicast address as the default." "The relay agent SHOULD be configured to use a list of destination addresses that includes unicast addresses." | rfc8415 sec 19 | done | `TestIpv6RelayLeavesAndVerifiers` (the list is mandatory, DH6-135) |
| DH6-263 | Relay (us): "Relay agents MUST NOT modify the message" extracted from a Relay-reply; "Each relay is allowed to insert additional options on the encapsulation level it added but MUST NOT change anything in the packet being encapsulated." | rfc8415 sec 19.2, 19.4 | done | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer`, `TestRelayForwardCarriesTheGatewayAndOurOptions` (the encapsulated message untouched) |
| DH6-264 | Relay (us): "If the relay agent receives a Relay-reply message, it MUST process the message as defined above, regardless of the type of message encapsulated in the Relay Message option." | rfc8415 sec 19.2 | done | `TestRelayReplyIsUnwrappedOneLevelAndSentToThePeer` (a Release's Reply, a status-only Advertise) |
| DH6-265 | Server (us): "A response to the client MUST be relayed through the same relay agents as the original client message", via nested Relay-reply messages whose hop-count, link-address and peer-address are "Copied from the Relay-forward message". "The server MUST use the received message to construct the proper Relay-reply message". | rfc8415 sec 19.3, 9.2, 18.3 | done | `TestRelayChainParsesAndRebuilds`, `TestLdraIsTerminatedUnderServerAndNestedUnderRelay`; tests/16 "A Nested Relay-Forward On A Trusted Circuit Is Served And The Reply Unwrapped Level By Level" |
| DH6-266 | "Clients MUST discard any received Relay-forward messages." "Clients and servers MUST discard any received Relay-reply messages." Our server drops a Relay-reply arriving on the access side; our relay drops a Relay-forward from the server side. | rfc8415 sec 16.13, 16.14 | done | `TestRelay6ValidatesByMode`, `TestRelay6RefusesAForeignOrUnknownReply` |
| DH6-267 | "[R-13] The SCi protocol MUST be able to convey rules to DBNG-UP to determine types of control packets to be re-directed to DBNG-CP." | TR-459 R-13 | done | TestIpoeSessionProgramsIPv6Members, TestSrgProgramsIPv6Gateways: the session's IPv6 members and the Srg's IPv6 gateways over the SCi, the VRF named by the session |
| DH6-268 | "[R-15] The SCi protocol MUST be able to support a DBNG-CP to: add per-subscriber access routes on a DBNG-UP, update ..., delete ... Note: access routes in [R-16] refer to framed routes, host IP address(es), host IPv6 address(es), and host IPv6 prefix(es)." | TR-459 R-15 | done | TestIpoeSessionProgramsIPv6Members, TestSrgProgramsIPv6Gateways: the session's IPv6 members and the Srg's IPv6 gateways over the SCi, the VRF named by the session |
| DH6-269 | "[R-17] The SCi protocol MUST support the programming of DBNG-UP prefix(es) through the use of SGRP". | TR-459 R-17 | done | TestIpoeSessionProgramsIPv6Members, TestSrgProgramsIPv6Gateways: the session's IPv6 members and the Srg's IPv6 gateways over the SCi, the VRF named by the session |
| DH6-270 | "[R-30] The SCi protocol MUST support the communication of the desired resilience state for groups of subscriber sessions." | TR-459 R-30 | done | `TestDhcpv6SessionComesUpUnified`; tests/03's dual-stack switchover |
| DH6-271 | "[R-42] Subscriber control messages to and from RGs MUST be tunneled between DBNG-CP and DBNG-UP through the CPR interface." | TR-459 R-42 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-272 | "[R-45] In the case of DHCP relay, where the DHCP server is connected to the DBNG-UP, control messages to and from the DHCP server MUST be tunneled between DBNG-CP and DBNG-UP through the CPR interface." | TR-459 R-45 | done | `TestEveryRelay6RequestGoesToEveryServer`, `TestRelay6PuntsOnlyTheUplinksOfRelayingInstances`; tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-273 | "[R-46] The DBNG-CP MUST be able to communicate rules to the DBNG-UP to match specific control packet types and forward these to the DBNG-CP over a default CPR interface when no subscriber session context exists on the DBNG-UP". | TR-459 R-46 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-274 | "[R-47] The DBNG-UP MUST pass access interface information (e.g., port or virtual-port on which the control traffic is received) together with the tunneled subscriber control packet to the DBNG-CP where applicable. E.g., control packets: DHCP, PPP, RA, data-trigger". Note the list says "RA" where the upstream packet is the RS. | TR-459 R-47 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-275 | "[R-48] The DBNG-CP MUST pass access interface information (e.g., port or virtual-port on which the control traffic is received) together with the tunneled control packet to the DBNG-UP where applicable." | TR-459 R-48 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-276 | "[R-49] The DBNG-CP MUST be able to signal the DBNG-UP to update the forwarding action matching specific control messages from the V interface per subscriber". | TR-459 R-49 | n/a | the redirect is per network instance (the gateway) and the reply is matched at the CP by its transaction record; no per-subscriber rule exists (design/dhcpv6-ipoe.md) |
| DH6-277 | "[R-50] The DBNG-CP MUST be able to send control packets to the A10 interface through the DBNG-UP". | TR-459 R-50 | done | `TestEveryRelay6RequestGoesToEveryServer`; tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-278 | "[R-51] The DBNG-CP MUST be able to signal the DBNG-UP to update the forwarding action matching specific control messages from the A10 interface per subscriber". | TR-459 R-51 | n/a | as DH6-276 |
| DH6-279 | "[R-52] The SCi protocol MUST allow the DBNG-CP to signal DBNG-UP to redirect only specific control packets per match criteria." | TR-459 R-52 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-280 | "[R-55] When operating as a DHCP/DHCPv6 relay with the external DHCP/DHCPv6 server reachable via the DBNG-UP, the DBNG-CP MUST be able to signal control packet redirection rules to instruct the DBNG-UP to forward subscriber-originated DHCP/DHCPv6 control packets from the DBNG-CP to the external DHCP/DHCPv6 server via the A10 interface on a per network instance basis." | TR-459 R-55 | done | `TestRelay6PuntsOnlyTheUplinksOfRelayingInstances`, `TestEveryRelay6RequestGoesToEveryServer`; tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-281 | "[R-56] When operating as a DHCP/DHCPv6 relay with the external DHCP/DHCPv6 server reachable via the DBNG-UP, the DBNG-CP MUST be able to signal control packet redirection rules to instruct the DBNG-UP to tunnel subscriber-bound DHCP/DHCPv6 control messages received from the external DHCP/DHCPv6 server via the A10 interface to the DBNG-CP on a per network instance basis." | TR-459 R-56 | done | `TestRelayedReplyInstallsTheIPv6Session`; tests/14 "Relayed And Proxied Dual-Stack Sessions Come Online Through up1" |
| DH6-282 | "[R-64] The DBNG-CP MUST support IPv4/IPv6 address pool management;" "[R-65] The DBNG-CP MUST support IPv4/IPv6 address prefix and prefix length allocation". | TR-459 R-64, R-65 | done | `TestIpv6PoolAllocatesAndRestores`, `TestPdPoolAllocatesAndRestores`, `TestAcceptReadsTheIPv6Attributes`, `TestLocalUserIPv6Leaves` |
| DH6-283 | "[R-68] The DBNG-CP MUST be able to support static address prefix allocation." "[R-69] The DBNG-CP MUST be able to support dynamic address prefix allocation on behalf of DBNG-UP upon subscriber access control procedure." | TR-459 R-68, R-69 | done | `TestIpv6PoolAllocatesAndRestores`, `TestPdPoolAllocatesAndRestores`, `TestAcceptReadsTheIPv6Attributes`, `TestLocalUserIPv6Leaves` |
| DH6-284 | "[R-83] The DBNG-CP MUST be able to create IPv4 or IPv6 prefix information for a group of subscriber sessions on the DBNG-UP via SCi." R-84 modify, R-85 delete, same wording. "[R-86] The IPv4 or IPv6 prefix information message MUST allow a vendor specific option to be included". | TR-459 R-83 to R-86 | done | TestIpoeSessionProgramsIPv6Members, TestSrgProgramsIPv6Gateways: the session's IPv6 members and the Srg's IPv6 gateways over the SCi, the VRF named by the session |
| DH6-285 | "[R-87] The DBNG-CP, when assigning a prefix to DBNG-UP via SCi, SHOULD indicate the Network Instance to which the prefix belongs. Note: if the Network Instance is not indicated, the prefix is intended to belong to the default Network Instance". | TR-459 R-87 | done | TestIpoeSessionProgramsIPv6Members, TestSrgProgramsIPv6Gateways: the session's IPv6 members and the Srg's IPv6 gateways over the SCi, the VRF named by the session |
| DH6-286 | "[R-89] The DBNG-CP MAY assign an IPv6 link-local-address to the DBNG-UP by signaling a prefix with prefix-length 128. If so, this /128 prefix MUST be used by the DBNG-UP to respond to NS requests. Note: specifying an IPv6 default link-local-address is not necessary for PPPoE-based access". | TR-459 R-89 | done | The group's link-local is derived from the virtual MAC (ADR 0041 point 4), no /128 is signalled; tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only" |
| DH6-287 | "[R-90] The DBNG-CP MUST be able to establish a default CPR tunnel on the DBNG-UP to redirect all subscriber initial control packets." | TR-459 R-90 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-288 | "[R-108] A DBNG-UP MUST NOT generate offloaded keepalive messages for a session that is in backup state." Same rule in prose: "In the backup state, the DBNG-UP must not generate offloaded control packets." | TR-459 R-108, sec 4.4.1 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only" (the backup's replied count stands still) and the switchover cases (the RA burst comes from the new active member) |
| DH6-289 | "[R-110] The DBNG-UP MUST be able to reply to ND and ICMPv6 destined for the IPv6 gateway address". | TR-459 R-110 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only": one NA per NS from the virtual MAC on the active member only |
| DH6-290 | "[R-137] The DBNG MUST support the ability to accept specific initial control packets (DHCPv4 Discover, DHCPv6 Solicit, PPPoE PADI, IPv4 data packet, IPv6 data packet) on a logical port." Note: Router Solicit is absent from this list although 4.5.2.1 step 1 names it as an initial packet. | TR-459 R-137 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-291 | "[R-166] The DBNG Control plane MUST program via SCi the same PDI, PDR, FAR, URR and QER on the backup DBNG-UP that are installed on the active DBNG-UP for all resilient sessions." | TR-459 R-166 | done | `TestDhcpv6SessionComesUpUnified`; tests/03's dual-stack switchover |
| DH6-292 | NA offload: "When an ARP Response or ICMPv6 NA message is generated by the DBNG-UP, the advertised MAC address MUST be the SGRP MAC address if a MAC address was signaled for the SGRP linked to the UP. If no MAC address is signaled in the SGRP, the DBNG-UP uses a MAC address that is associated with the logical port, this MAC address MUST be the same as what is sent in CPRi NSH". | TR-459 sec 6.2.2 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only": one NA per NS from the virtual MAC on the active member only |
| DH6-293 | NA offload, active only: the UP "will generate an ARP response or ICMPv6 NA for this SGRP, if the PDR mentioned above is present AND the SGRP state is active. Else, the packet is dropped." (The PDR: Ethertype 0x86DD plus SDF "permit out 58 from any to any ICMP types 1 35", FAR with BBF Apply Action "Reply-To-Request".) | TR-459 sec 6.2.2 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only": one NA per NS from the virtual MAC on the active member only |
| DH6-294 | Local handling veto: "when a DBNG-CP explicitly asks to redirect this packet to the DBNG-CP using the CPRi interface (Destination interface = cp-function) the UP MUST NOT handle this traffic locally." | TR-459 sec 6.2.3 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-295 | Downstream unicast interception: "if a DBNG-CP wants to intercept unicast control-plane messages such as DHCP Ack or DHCPv6 Reply, it MUST also install a per-session DHCP redirect rule in the downstream direction." | TR-459 sec 6.2.4 | n/a | as DH6-276: the Relay-reply to the gateway is redirected per instance |
| DH6-296 | "To simplify the DBNG-UP lookup logic at most one redirect PFCP session MUST exist per Network Instance. If multiple rules are required for the same network instance (for example, DHCP, DHCPv6 and L2TP Tunnel) they are to be combined in one session." | TR-459 sec 6.2.4 | done | `TestRelay6PuntsOnlyTheUplinksOfRelayingInstances` (DHCPV4 and DHCPV6 on the one uplink entity) |
| DH6-297 | SGRP virtual MAC encoding: "When present, the DBNG-CP MUST populate the virtual MAC in the 'Source MAC address value' field of the MAC Address IE as defined in 3GPP TS 29.244 [28] clause 8.2.93." Changing it needs SGRP delete then create. | TR-459 sec 6.7.6 | done | `TestDhcpv6SessionComesUpUnified` |
| DH6-298 | Traffic Endpoint: "MAC address C If present, this IE MUST be used to identify the MAC address of the subscriber where the SOUR bit MUST be set. All other bits MUST NOT be set". "The destination MAC address within a Traffic Endpoint MUST NOT be used." "signaling a range of source/destination MAC addresses MUST NOT be used in the Traffic Endpoint." "If the DBNG-CP needs to override the default gateway MAC or PPPoE Access Concentrator MAC, this must be done by setting a virtual MAC on the SGRP." | TR-459 sec 6.8.1.5 | done | `TestDhcpv6SessionComesUpUnified` |
| DH6-299 | BBF UP Subscriber Prefix: BBF IPv6 prefix "If not present, at least one BBF IPv4 Prefix IE MUST be present." and the IPv6 gateway rule: "The prefix length value "128" indicates an individual /128 IPv6 address. An IPv6 default gateway is signaled this way." | TR-459 sec 6.7.7, 6.9.20 | done | TestIpoeSessionProgramsIPv6Members, TestSrgProgramsIPv6Gateways: the session's IPv6 members and the Srg's IPv6 gateways over the SCi, the VRF named by the session |
| DH6-300 | Delayed session creation CPRi: "The traffic endpoint MUST not include MAC address" on the common two-way tunnel; "A default two-way CPR tunnel is required for each access interface." | TR-459 sec 6.5.1.4.1 | done | `TestDhcpv6SessionComesUpUnified`; tests/04 |
| DH6-301 | "All interfaces on routers MUST have a link-local address." The RA and Redirect source is this address. | rfc4861 sec 2.3 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": the RA sourced from the group's link-local set on every member circuit |
| DH6-302 | A receiving router treats the RS Reserved field as unused: it "MUST be initialized to zero by the sender and MUST be ignored by the receiver". | rfc4861 sec 4.1 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor" (the RS carries an unknown option); perf srg-nd-baseline's invalid case |
| DH6-303 | The RS Source link-layer address option "MUST NOT be included if the Source Address is the unspecified address. Otherwise, it SHOULD be included" (host rule; a router validates the first half, sec 6.1.1). | rfc4861 sec 4.1 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor" (the RS carries an unknown option); perf srg-nd-baseline's invalid case |
| DH6-304 | Receivers of RS, RA, NS and NA "MUST silently ignore any options they do not recognize and continue processing the message." | rfc4861 sec 4.1, 4.2, 4.3, 4.4, 9 | done | The ND node's option walk skips an unknown option by its length (bng_srg_nd.c); tests/03's RS case carries an unknown option |
| DH6-305 | RA IP Source Address "MUST be the link-local address assigned to the interface from which this message is sent." | rfc4861 sec 4.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": the RA sourced from the group's link-local set on every member circuit |
| DH6-306 | RA IP Hop Limit is 255; ICMP Type 134, Code 0; the 6-bit Reserved field "MUST be initialized to zero by the sender and MUST be ignored by the receiver." | rfc4861 sec 4.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-307 | Router Lifetime: "A Lifetime of 0 indicates that the router is not a default router and SHOULD NOT appear on the default router list." It "applies only to the router's usefulness as a default router"; options carry their own lifetimes. | rfc4861 sec 4.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-308 | RA M flag: "When set, it indicates that addresses are available via" DHCPv6. "If the M flag is set, the O flag is redundant and can be ignored because DHCPv6 will return all available configuration information." O flag: other configuration via DHCPv6. "If neither M nor O flags are set, this indicates that no information is available via DHCPv6." | rfc4861 sec 4.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-309 | RA Source link-layer address option: "A router MAY omit this option in order to enable inbound load sharing across multiple link-layer addresses." (So including it is the default and omission is the exception.) | rfc4861 sec 4.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-310 | RA MTU option "SHOULD be sent on links that have a variable MTU ... MAY be sent on other links." | rfc4861 sec 4.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-311 | RA Prefix Information: "A router SHOULD include all its on-link prefixes (except the link-local prefix)" so multihomed hosts have complete on-link information. | rfc4861 sec 4.2 | n/a | No Prefix Information option on an IPoE circuit: the subscriber's addresses are DHCPv6-assigned and off-link (ADR 0041 point 3); TestRaPrefixesAreRefusedUntilSlaac |
| DH6-312 | NS Target Address "MUST NOT be a multicast address"; Reserved MUST be zero by the sender and ignored by the receiver. | rfc4861 sec 4.3 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-313 | NS Source link-layer address option "MUST NOT be included when the source IP address is the unspecified address. Otherwise, on link layers that have addresses this option MUST be included in multicast solicitations and SHOULD be included in unicast solicitations." | rfc4861 sec 4.3 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-314 | NA S (Solicited) flag "MUST NOT be set in multicast advertisements or in unsolicited unicast advertisements." | rfc4861 sec 4.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-315 | NA O (Override) flag "SHOULD NOT be set in solicited advertisements for anycast addresses and in solicited proxy advertisements. It SHOULD be set in other solicited advertisements and in unsolicited advertisements." | rfc4861 sec 4.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-316 | NA R (Router) flag: "When set, the R-bit indicates that the sender is a router." Used by NUD "to detect a router that changes to a host." | rfc4861 sec 4.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-317 | NA 29-bit Reserved "MUST be initialized to zero by the sender and MUST be ignored by the receiver"; Target Address "MUST NOT be a multicast address." | rfc4861 sec 4.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-318 | NA Target link-layer address option "MUST be included on link layers that have addresses when responding to multicast solicitations. When responding to a unicast Neighbor Solicitation this option SHOULD be included." | rfc4861 sec 4.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-319 | NA destination: "For solicited advertisements, the Source Address of an invoking Neighbor Solicitation or, if the solicitation's Source Address is the unspecified address, the all-nodes multicast address. For unsolicited advertisements typically the all-nodes multicast address." | rfc4861 sec 4.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-320 | Redirect IP Source Address "MUST be the link-local address assigned to the interface from which this message is sent"; Target "MUST be the router's link-local address" when the target is a router, or equal to the Destination when the destination is a neighbor. (not sent) | rfc4861 sec 4.5 | n/a | The UP sends no Redirect: a subscriber circuit has one router and no better first hop (design/dhcpv6-ipoe.md) |
| DH6-321 | Option Length is in units of 8 octets; "The value 0 is invalid. Nodes MUST silently discard an ND packet that contains an option with length zero." | rfc4861 sec 4.6 | done | perf srg-nd-baseline's invalid case (hop limit, code, length, a zero option length); tests/03's NS cases |
| DH6-322 | Source and Target link-layer address options "MUST be silently ignored for other Neighbor Discovery messages" (Source LLA belongs in NS, RS, RA; Target LLA in NA and Redirect). | rfc4861 sec 4.6.1 | done | The ND node's option walk ignores an option that does not belong to the message (bng_srg_nd.c); tests/03's RS case |
| DH6-323 | Prefix option L flag: "When not set the advertisement makes no statement about on-link or off-link properties of the prefix. In other words, if the L flag is not set a host MUST NOT conclude that an address derived from the prefix is off-link. That is, it MUST NOT update a previous indication that the address is on-link." | rfc4861 sec 4.6.2 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-324 | Prefix option A flag: "When set indicates that this prefix can be used for stateless address configuration as specified in [ADDRCONF]." | rfc4861 sec 4.6.2 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-325 | Prefix option Reserved1 and Reserved2 "MUST be initialized to zero by the sender and MUST be ignored by the receiver"; bits after the prefix length "MUST be initialized to zero by the sender and ignored by the receiver." | rfc4861 sec 4.6.2 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-326 | Prefix option Preferred Lifetime "MUST NOT exceed the Valid Lifetime field to avoid preferring addresses that are no longer valid." | rfc4861 sec 4.6.2 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-327 | "A router SHOULD NOT send a prefix option for the link-local prefix and a host SHOULD ignore such a prefix option." | rfc4861 sec 4.6.2 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-328 | The Prefix Information option "appears in Router Advertisement packets and MUST be silently ignored for other messages." | rfc4861 sec 4.6.2 | done | The ND node's option walk ignores an option that does not belong to the message (bng_srg_nd.c); tests/03's RS case |
| DH6-329 | MTU option Reserved "MUST be initialized to zero by the sender and MUST be ignored by the receiver"; the option "MUST be silently ignored for other Neighbor Discovery messages." | rfc4861 sec 4.6.4 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": the MTU option's reserved field is zero |
| DH6-330 | "Hosts MUST silently discard any received Router Solicitation Messages." (host rule; the CPE never answers an RS) | rfc4861 sec 6.1.1 | n/a | binds the CPE (a host never answers an RS); the UP's RS handling is DH6-361 to DH6-364 |
| DH6-331 | A router MUST silently discard an RS unless: Hop Limit is 255, ICMP checksum valid, ICMP Code 0, ICMP length 8 or more octets, every option length greater than zero, and "If the IP source address is the unspecified address, there is no source link-layer address option in the message." | rfc4861 sec 6.1.1 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor" (the RS carries an unknown option); perf srg-nd-baseline's invalid case |
| DH6-332 | RS Reserved field contents and unrecognized options "MUST be ignored"; defined options not for RS "MUST be ignored and the packet processed as normal. The only defined option that may appear is the Source Link-Layer Address option." | rfc4861 sec 6.1.1 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor" (the RS carries an unknown option); perf srg-nd-baseline's invalid case |
| DH6-333 | A node MUST silently discard an RA unless: "IP Source Address is a link-local address", Hop Limit 255, checksum valid, Code 0, ICMP length 16 or more octets, every option length greater than zero. (host rule that fixes our RA shape) | rfc4861 sec 6.1.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": the scripted client validates the RA as rfc4861 6.1.2 and parses only the defined options |
| DH6-334 | RA: "The only defined options that may appear are the Source Link-Layer Address, Prefix Information and MTU options" (rfc8106 adds 25 and 31, rfc4191 adds 24); others MUST be ignored. | rfc4861 sec 6.1.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": the scripted client validates the RA as rfc4861 6.1.2 and parses only the defined options |
| DH6-335 | "A router MUST allow for the following conceptual variables to be configured by system management" (the 6.2.1 list), external behavior consistent with the document. | rfc4861 sec 6.2.1 | done | TestIpv6RaLeavesAndRanges: ra-interval 4..1800 default 600, hop-limit default 64, router-lifetime zero or ra-interval..9000 |
| DH6-336 | "AdvSendAdvertisements MUST be FALSE by default so that a node will not accidentally start acting as a router unless it is explicitly configured by system management to send Router Advertisements." | rfc4861 sec 6.2.1 | done | The RA sender runs only on a circuit whose profile has ipv6 enabled (AttachmentCircuit.ipv6_ra); TestCircuitRendersIpv6RaAndGroupIPv6Gateways, TestIpoeFamiliesAreVerified |
| DH6-337 | MaxRtrAdvInterval "MUST be no less than 4 seconds and no greater than 1800 seconds. Default: 600 seconds". | rfc4861 sec 6.2.1 | done | TestIpv6RaLeavesAndRanges: ra-interval 4..1800 default 600, hop-limit default 64, router-lifetime zero or ra-interval..9000 |
| DH6-338 | MinRtrAdvInterval "MUST be no less than 3 seconds and no greater than .75 * MaxRtrAdvInterval. Default: 0.33 * MaxRtrAdvInterval If MaxRtrAdvInterval >= 9 seconds; otherwise, the Default is MaxRtrAdvInterval." | rfc4861 sec 6.2.1 | done | MinRtrAdvInterval is 0.33 x MaxRtrAdvInterval in the plugin (bng_srg_ra.c); tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" |
| DH6-339 | AdvManagedFlag default FALSE; AdvOtherConfigFlag default FALSE; both are per-interface values placed in the M and O flags. | rfc4861 sec 6.2.1 | done | M and O are set whenever the profile's ipv6 is enabled (ADR 0041 point 3); TestCircuitRendersIpv6RaAndGroupIPv6Gateways; tests/03's RA case |
| DH6-340 | AdvLinkMTU: "A value of zero indicates that no MTU options are sent. Default: 0". | rfc4861 sec 6.2.1 | done | TestIpv6RaLeavesAndRanges: mtu 1280..65535, unset means the circuit's IPv6 payload MTU filled by the UP |
| DH6-341 | AdvReachableTime "MUST be no greater than 3,600,000 milliseconds (1 hour). Default: 0" (zero means unspecified). | rfc4861 sec 6.2.1 | done | Reachable Time and Retrans Timer are sent as zero, unspecified (bng_srg_nd.c bng_srg_build_ra); tests/03's RA case |
| DH6-342 | AdvRetransTimer: zero means unspecified, Default 0. | rfc4861 sec 6.2.1 | done | Reachable Time and Retrans Timer are sent as zero, unspecified (bng_srg_nd.c bng_srg_build_ra); tests/03's RA case |
| DH6-343 | AdvCurHopLimit: "The value zero means unspecified (by this router). Default: The value specified in the 'Assigned Numbers' [ASSIGNED] that was in effect at the time of implementation." | rfc4861 sec 6.2.1 | done | TestIpv6RaLeavesAndRanges: ra-interval 4..1800 default 600, hop-limit default 64, router-lifetime zero or ra-interval..9000 |
| DH6-344 | AdvDefaultLifetime "MUST be either zero or between MaxRtrAdvInterval and 9000 seconds. A value of zero indicates that the router is not to be used as a default router ... Default: 3 * MaxRtrAdvInterval". | rfc4861 sec 6.2.1 | done | TestIpv6RaLeavesAndRanges: ra-interval 4..1800 default 600, hop-limit default 64, router-lifetime zero or ra-interval..9000 |
| DH6-345 | AdvPrefixList: "The link-local prefix SHOULD NOT be included in the list of advertised prefixes." | rfc4861 sec 6.2.1 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-346 | AdvValidLifetime: 0xffffffff is infinity; implementations MAY allow a decrementing or a fixed value; "Default: 2592000 seconds (30 days), fixed". AdvOnLinkFlag "Default: TRUE". | rfc4861 sec 6.2.1 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-347 | AdvPreferredLifetime "Default: 604800 seconds (7 days), fixed ... This value MUST NOT be larger than AdvValidLifetime." AdvAutonomousFlag "Default: TRUE". | rfc4861 sec 6.2.1 | n/a | No Prefix Information option on an IPoE circuit (ADR 0041 point 3); the driver refuses a prefix list until SLAAC is a feature, TestRaPrefixesAreRefusedUntilSlaac |
| DH6-348 | "external router behavior MUST be the same as host behavior with respect to these variables" (CurHopLimit, RetransTimer, ReachableTime), including "the occasional randomization of the ReachableTime value as described in Section 6.3.2." | rfc4861 sec 6.2.1 | n/a | Host-side variables (CurHopLimit, RetransTimer, ReachableTime) are not configured on the UP, which runs no NUD; design/dhcpv6-ipoe.md |
| DH6-349 | "A router MUST NOT send Router Advertisements out any interface that is not an advertising interface" (enabled, at least one unicast address, AdvSendAdvertisements TRUE). | rfc4861 sec 6.2.2 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" and the switchover cases: no RA from a circuit without ipv6_ra or from a backup member, the initial burst at activation, the unsolicited timer |
| DH6-350 | "A router MUST join the all-routers multicast address on an advertising interface." | rfc4861 sec 6.2.2 | done | VPP's ip6 link joins all-routers on an ip6-enabled interface; the RS reaches the ND node in tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor" |
| DH6-351 | RA content: Router Lifetime from AdvDefaultLifetime, M and O from the flags, Cur Hop Limit, Reachable Time, Retrans Timer from the variables; Source LLA option (MAY be omitted for load balancing); MTU option only when AdvLinkMTU is non-zero; one Prefix Information option per AdvPrefixList entry with L, A and the two lifetimes from the entry. | rfc4861 sec 6.2.3 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-352 | "A router MAY choose not to include some or all options when sending unsolicited Router Advertisements ... However, when responding to a Router Solicitation or while sending the first few initial unsolicited advertisements, a router SHOULD include all options". | rfc4861 sec 6.2.3 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": hop limit 255, code 0, M and O, Router Lifetime, Cur Hop Limit, the source link-layer and MTU options, RDNSS and DNSSL |
| DH6-353 | "If including all options causes the size of an advertisement to exceed the link MTU, multiple advertisements can be sent, each containing a subset of the options." | rfc4861 sec 6.2.3, 9 | n/a | never needed: an RA with every option stays under the link MTU by construction (at most 8 RDNSS and 240 octets of DNSSL, DH6-420), so one advertisement always suffices |
| DH6-354 | "A host MUST NOT send Router Advertisement messages at any time." (a backup member that is not the link's router sends none) | rfc4861 sec 6.2.4 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" and the switchover cases: no RA from a circuit without ipv6_ra or from a backup member, the initial burst at activation, the unsolicited timer |
| DH6-355 | Unsolicited RA timer: "Whenever a multicast advertisement is sent from an interface, the timer is reset to a uniformly distributed random value between the interface's configured MinRtrAdvInterval and MaxRtrAdvInterval". | rfc4861 sec 6.2.4 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" and the switchover cases: no RA from a circuit without ipv6_ra or from a backup member, the initial burst at activation, the unsolicited timer |
| DH6-356 | "For the first few advertisements (up to MAX_INITIAL_RTR_ADVERTISEMENTS) sent from an interface when it becomes an advertising interface, if the randomly chosen interval is greater than MAX_INITIAL_RTR_ADVERT_INTERVAL, the timer SHOULD be set to MAX_INITIAL_RTR_ADVERT_INTERVAL instead." | rfc4861 sec 6.2.4 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" and the switchover cases: no RA from a circuit without ipv6_ra or from a backup member, the initial burst at activation, the unsolicited timer |
| DH6-357 | On a change of advertised information "the router MAY transmit up to MAX_INITIAL_RTR_ADVERTISEMENTS unsolicited advertisements, using the same rules as when an interface becomes an advertising interface." | rfc4861 sec 6.2.4 | done | tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content" and the switchover cases: no RA from a circuit without ipv6_ra or from a backup member, the initial burst at activation, the unsolicited timer |
| DH6-358 | Ceasing: "the router SHOULD transmit one or more (but not more than MAX_FINAL_RTR_ADVERTISEMENTS) final multicast Router Advertisements on the interface with a Router Lifetime field of zero." | rfc4861 sec 6.2.5 | done | TestRaConfigRemovalSendsTheFinal (the driver's RA removal); the plugin sends one final RA with Router Lifetime 0 at the circuit's or the active group's deletion (bng_srg_ra.c) |
| DH6-359 | A router becoming a host "SHOULD also depart from the all-routers IP multicast group" and "MUST ensure that subsequent Neighbor Advertisement messages sent from the interface have the Router flag set to zero." | rfc4861 sec 6.2.5 | done | After the final RA the circuit is deleted or ungrouped and the ND node answers no NS for it (bng_srg_nd.c); TestRaConfigRemovalSendsTheFinal |
| DH6-360 | If forwarding is disabled while the interface still advertises, "subsequent Router Advertisements MUST set the Router Lifetime field to zero." | rfc4861 sec 6.2.5 | done | TestRaConfigRemovalSendsTheFinal (the driver's RA removal); the plugin sends one final RA with Router Lifetime 0 at the circuit's or the active group's deletion (bng_srg_ra.c) |
| DH6-361 | Answering an RS: "A router MAY choose to unicast the response directly to the soliciting host's address (if the solicitation's source address is not the unspecified address), but the usual case is to multicast the response to the all-nodes group. In the latter case, the interface's interval timer is reset". | rfc4861 sec 6.2.6 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor": the random delay under MAX_RA_DELAY_TIME, the unicast reply, the 3 s floor between multicast RAs (bng_srg_ra.c) |
| DH6-362 | "Router Advertisements sent in response to a Router Solicitation MUST be delayed by a random time between 0 and MAX_RA_DELAY_TIME seconds. (If a single advertisement is sent in response to multiple solicitations, the delay is relative to the first solicitation.)" | rfc4861 sec 6.2.6 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor": the random delay under MAX_RA_DELAY_TIME, the unicast reply, the 3 s floor between multicast RAs (bng_srg_ra.c) |
| DH6-363 | "consecutive Router Advertisements sent to the all-nodes multicast address MUST be rate limited to no more than one advertisement every MIN_DELAY_BETWEEN_RAS seconds." | rfc4861 sec 6.2.6 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor": the random delay under MAX_RA_DELAY_TIME, the unicast reply, the 3 s floor between multicast RAs (bng_srg_ra.c) |
| DH6-364 | A router may answer RSs more often than MinRtrAdvInterval, but "unsolicited multicast advertisements MUST NOT be sent more frequently than indicated by MinRtrAdvInterval." | rfc4861 sec 6.2.6 | done | tests/03 "An RS Is Answered Within Half A Second And Unicast To The Solicitor": the random delay under MAX_RA_DELAY_TIME, the unicast reply, the 3 s floor between multicast RAs (bng_srg_ra.c) |
| DH6-365 | "Router Solicitations in which the Source Address is the unspecified address MUST NOT update the router's Neighbor Cache". | rfc4861 sec 6.2.6 | done | The ND node keeps no neighbor cache, so an RS updates nothing (bng_srg_nd.c, design/dhcpv6-ipoe.md) |
| DH6-366 | RS with a proper source and a Source LLA option differing from the cache: the link-layer address "SHOULD be updated in the appropriate Neighbor Cache entry, and its reachability state MUST also be set to STALE"; no entry: the router "creates one, installs the link-layer address and sets its reachability state to STALE". (design deviates: the session is the entry, see options 15 and 16) | rfc4861 sec 6.2.6 | done | The ND node keeps no neighbor cache, so an RS updates nothing (bng_srg_nd.c, design/dhcpv6-ipoe.md) |
| DH6-367 | "if a Neighbor Cache entry for the solicitation's sender exists (or is created) the entry's IsRouter flag MUST be set to FALSE." | rfc4861 sec 6.2.6 | done | The ND node keeps no neighbor cache, so an RS updates nothing (bng_srg_nd.c, design/dhcpv6-ipoe.md) |
| DH6-368 | "Routers SHOULD inspect valid Router Advertisements sent by other routers and verify that the routers are advertising consistent information on a link. Detected inconsistencies ... SHOULD be logged to system or network management." | rfc4861 sec 6.2.7 | done | tests/03 "An RA From The Subscriber Side Is Dropped And Counted" (RA guard) |
| DH6-369 | A router changing an interface's link-local address "SHOULD inform hosts of this change. The router SHOULD multicast a few Router Advertisements from the old link-local address with the Router Lifetime field set to zero and also multicast a few Router Advertisements from the new link-local address." | rfc4861 sec 6.2.8 | done | The group's link-local is set when the group is created and never changes while it exists; the group's deletion restores the port's address with no RA, the circuit being deleted or regrouped (bng_srg.c link_local_set, design/dhcpv6-ipoe.md) |
| DH6-370 | Host: "the receipt of a Router Advertisement MUST NOT invalidate all information received in a previous advertisement or from another source"; the most recent value of a single-valued parameter is authoritative. | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-371 | Host: an unspecified (zero) Cur Hop Limit, Reachable Time or Retrans Timer is ignored; "a host MUST NOT interpret the unspecified value as meaning change back to the default value". | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-372 | Host default router list: a new source with non-zero Router Lifetime creates an entry; an existing entry resets its timer to the received Router Lifetime; "If the address is already present in the host's Default Router List and the received Router Lifetime value is zero, immediately time-out the entry". | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-373 | Host: "a host MUST retain at least two router addresses and SHOULD retain more." | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-374 | Host: non-zero Cur Hop Limit "SHOULD" be adopted; non-zero Reachable Time "SHOULD" set BaseReachableTime with a re-randomized ReachableTime; Retrans Timer "SHOULD be copied ... if the received value is non-zero." | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-375 | Host: an RA's Source LLA option "SHOULD be recorded in the Neighbor Cache entry for the router (creating an entry if necessary) and the IsRouter flag in the Neighbor Cache entry MUST be set to TRUE"; a created entry's state "MUST be set to STALE"; an updated address also "MUST" be STALE. | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-376 | Host: an RA MTU option "SHOULD" be copied into LinkMTU "so long as the value is greater than or equal to the minimum link MTU [IPv6] and does not exceed the maximum LinkMTU value specified in the link-type-specific document". | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-377 | Host: a prefix with L=0 "conveys no information concerning on-link determination and MUST NOT be interpreted to mean that addresses covered by the prefix are off-link. The only way to cancel a previous on-link indication is to advertise that prefix with the L-bit set and the Lifetime set to zero." Without on-link information the host forwards to a default router. | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-378 | Host prefix list (L=1): new prefix with non-zero Valid Lifetime creates an entry; existing prefix resets its timer; "If the new Lifetime value is zero, time-out the prefix immediately"; zero lifetime for an unknown prefix is silently ignored. | rfc4861 sec 6.3.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-379 | Host: when a default router entry expires or is removed "the node MUST update the Destination Cache in such a way that all entries using the router perform next-hop determination again". | rfc4861 sec 6.3.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-380 | Host RS: "a host SHOULD transmit up to MAX_RTR_SOLICITATIONS Router Solicitation messages, each separated by at least RTR_SOLICITATION_INTERVAL seconds", to the all-routers address, source a unicast address or unspecified, Source LLA "SHOULD" be set when the source is not unspecified; first one "SHOULD" be delayed 0 to MAX_RTR_SOLICITATION_DELAY. | rfc4861 sec 6.3.7 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-381 | Host: after a valid RA with non-zero Router Lifetime "the host MUST desist from sending additional solicitations on that interface"; after MAX_RTR_SOLICITATIONS unanswered it "concludes that there are no routers on the link for the purpose of [ADDRCONF]" but keeps processing RAs. | rfc4861 sec 6.3.7 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-382 | NS validation: a node MUST silently discard an NS unless Hop Limit 255, checksum valid, Code 0, ICMP length 24 or more octets, Target not multicast, every option length greater than zero, "If the IP source address is the unspecified address, the IP destination address is a solicited-node multicast address", and no Source LLA option when the source is unspecified. | rfc4861 sec 7.1.1 | done | perf srg-nd-baseline's invalid case (hop limit, code, length, a zero option length); tests/03's NS cases |
| DH6-383 | NS: Reserved and unrecognized options "MUST be ignored"; "The only defined option that may appear is the Source Link-Layer Address option." | rfc4861 sec 7.1.1 | done | perf srg-nd-baseline's invalid case (hop limit, code, length, a zero option length); tests/03's NS cases |
| DH6-384 | NA validation (host side, fixes our NA shape): discard unless Hop Limit 255, checksum valid, Code 0, length 24 or more, Target not multicast, "If the IP Destination Address is a multicast address the Solicited flag is zero", every option length greater than zero. | rfc4861 sec 7.1.2 | done | The solicited NA's shape as a host validates it: tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only" parses the reply |
| DH6-385 | "It is possible that a host may receive a solicitation, a router advertisement, or a Redirect message without a link-layer address option included. These messages MUST NOT create or update neighbor cache entries, except with respect to the IsRouter flag". | rfc4861 sec 7.2 | done | perf srg-nd-baseline's invalid case (hop limit, code, length, a zero option length); tests/03's NS cases |
| DH6-386 | "When a multicast-capable interface becomes enabled, the node MUST join the all-nodes multicast address on that interface, as well as the solicited-node multicast address corresponding to each of the IP addresses assigned to the interface." | rfc4861 sec 7.2.1 | done | VPP's ip6 link joins all-nodes and the solicited-node groups of its addresses, the set link-local included; the NS cases in tests/03 reach the ND node through the mfib specials |
| DH6-387 | As addresses are added and removed "the node MUST join and leave the solicited-node multicast address corresponding to the new and old addresses"; "a node MUST NOT leave the solicited-node multicast group until all assigned addresses corresponding to that multicast address have been removed." | rfc4861 sec 7.2.1 | done | VPP's ip6 link joins all-nodes and the solicited-node groups of its addresses, the set link-local included; the NS cases in tests/03 reach the ND node through the mfib specials |
| DH6-388 | Sending NS (not sent in this step): a multicast NS "MUST include its link-layer address (if it has one) as a Source Link-Layer Address option"; retransmissions "MUST be rate-limited to at most one solicitation per neighbor every RetransTimer milliseconds"; after MAX_MULTICAST_SOLICIT failures "The sender MUST return ICMP destination unreachable indications with code 3". | rfc4861 sec 7.2.2 | n/a | The UP sends no NS toward subscribers and runs no NUD: the session's MAC is the CP's installed state (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-389 | Receipt of NS: "A valid Neighbor Solicitation that does not meet any of the following requirements MUST be silently discarded": Target is a valid unicast or anycast address assigned to the receiving interface, or an address the node proxies for, or a tentative address under DAD. | rfc4861 sec 7.2.3 | done | tests/03 "An NS For A Subscriber Address Is Unanswered": an NS whose target is not a gateway address is dropped and counted |
| DH6-390 | Receipt of NS with a unicast source and a Source LLA option: the recipient "SHOULD create or update the Neighbor Cache entry for the IP Source Address", new entry STALE, changed address "MUST be set to STALE". (design deviates, see option 15: the session is the entry) | rfc4861 sec 7.2.3 | done | The ND node keeps no neighbor cache, so an NS creates or updates nothing (bng_srg_nd.c); tests/03 "An NS For A Subscriber Address Is Unanswered" |
| DH6-391 | Receipt of NS: a created entry's IsRouter "SHOULD be set to FALSE"; an existing entry's IsRouter "MUST NOT be modified." | rfc4861 sec 7.2.3 | done | The ND node keeps no neighbor cache, so an NS creates or updates nothing (bng_srg_nd.c); tests/03 "An NS For A Subscriber Address Is Unanswered" |
| DH6-392 | Receipt of NS: "If the Source Address is the unspecified address, the node MUST NOT create or update the Neighbor Cache entry." | rfc4861 sec 7.2.3 | done | The ND node keeps no neighbor cache, so an NS creates or updates nothing (bng_srg_nd.c); tests/03 "An NS For A Subscriber Address Is Unanswered" |
| DH6-393 | Solicited NA: "The Target Address of the advertisement is copied from the Target Address of the solicitation." Target LLA option "MAY be omitted" for a unicast NS; "If the solicitation's IP Destination Address is a multicast address, the Target Link-Layer option MUST be included in the advertisement." | rfc4861 sec 7.2.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-394 | Solicited NA: "if the node is a router, it MUST set the Router flag to one; otherwise, it MUST set the flag to zero." | rfc4861 sec 7.2.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-395 | Solicited NA Override: anycast, proxied, or no Target LLA option: "the Override flag SHOULD be set to zero. Otherwise, the Override flag SHOULD be set to one." | rfc4861 sec 7.2.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-396 | Solicited NA addressing: "If the source of the solicitation is the unspecified address, the node MUST set the Solicited flag to zero and multicast the advertisement to the all-nodes address. Otherwise, the node MUST set the Solicited flag to one and unicast the advertisement to the Source Address of the solicitation." | rfc4861 sec 7.2.4 | done | tests/03 "An NS For The Gateway's Link-Local And Global Is Answered By The Active Member Only", "A DAD NS For The Gateway Is Defended": the NS validation, the solicited NA's R, S and O flags, destination and target link-layer option |
| DH6-397 | Solicited NA for an anycast target "SHOULD delay sending a response for a random time between 0 and MAX_ANYCAST_DELAY_TIME seconds." (gateway is unicast, not engaged) | rfc4861 sec 7.2.4, 7.2.7 | n/a | No anycast target: the gateway addresses are unicast (design/dhcpv6-ipoe.md) |
| DH6-398 | Host receipt of NA: "the Neighbor Cache is searched for the target's entry. If no entry exists, the advertisement SHOULD be silently discarded. There is no need to create an entry if none exists". | rfc4861 sec 7.2.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-399 | Host receipt of NA in INCOMPLETE: no Target LLA option, "SHOULD silently discard"; else record the address, "If the advertisement's Solicited flag is set, the state of the entry is set to REACHABLE; otherwise, it is set to STALE", set IsRouter from R, send queued packets. Override is ignored in INCOMPLETE. | rfc4861 sec 7.2.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-400 | Host receipt of NA, entry not INCOMPLETE, O=0 and the address differs: REACHABLE becomes STALE with no other change; in any other state the advertisement "MUST NOT update the cache." | rfc4861 sec 7.2.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-401 | Host receipt of NA, O=1 or same address or no option: "the received advertisement MUST update the Neighbor Cache entry": the address "MUST be inserted"; "If the Solicited flag is set, the state of the entry MUST be set to REACHABLE. If the Solicited flag is zero and the link-layer address was updated with a different address, the state MUST be set to STALE. Otherwise, the entry's state remains unchanged." | rfc4861 sec 7.2.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-402 | Host receipt of NA: "The IsRouter flag in the cache entry MUST be set based on the Router flag in the received advertisement"; TRUE to FALSE "the node MUST remove that router from the Default Router List". | rfc4861 sec 7.2.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-403 | Unsolicited NA: "a node MAY send up to MAX_NEIGHBOR_ADVERTISEMENT unsolicited Neighbor Advertisement messages to the all-nodes multicast address. These advertisements MUST be separated by at least RetransTimer seconds." | rfc4861 sec 7.2.6 | done | TestAnnounceEntriesCarryTheIPv6GatewaysAndLinkLocal: one unsolicited NA per gateway address per encapsulation at activation, paced by bng_srg; tests/03's switchover cases count them on the bridge |
| DH6-404 | Unsolicited NA content: Target "is set to an IP address of the interface, and the Target Link-Layer Address option is filled with the new link-layer address. The Solicited flag MUST be set to zero ... If the node is a router, it MUST set the Router flag to one ... The Override flag MAY be set to either zero or one." | rfc4861 sec 7.2.6 | done | TestAnnounceEntriesCarryTheIPv6GatewaysAndLinkLocal: one unsolicited NA per gateway address per encapsulation at activation, paced by bng_srg; tests/03's switchover cases count them on the bridge |
| DH6-405 | Unsolicited NA effect: "neighboring nodes will immediately change the state of their Neighbor Cache entries for the Target Address to STALE ... If the Override flag is set to one, neighboring nodes will install the new link-layer address in their caches. Otherwise, they will ignore the new link-layer address". | rfc4861 sec 7.2.6 | done | TestAnnounceEntriesCarryTheIPv6GatewaysAndLinkLocal: one unsolicited NA per gateway address per encapsulation at activation, paced by bng_srg; tests/03's switchover cases count them on the bridge |
| DH6-406 | A node with multiple addresses "MAY multicast a separate Neighbor Advertisement for each address. In such a case, the node SHOULD introduce a small delay between the sending of each advertisement". | rfc4861 sec 7.2.6 | done | TestAnnounceEntriesCarryTheIPv6GatewaysAndLinkLocal: one unsolicited NA per gateway address per encapsulation at activation, paced by bng_srg; tests/03's switchover cases count them on the bridge |
| DH6-407 | Unsolicited NAs "should only be viewed as a performance optimization to quickly update the caches in most neighbors. The Neighbor Unreachability Detection algorithm ensures that all nodes obtain a reachable link-layer address". | rfc4861 sec 7.2.6 | done | TestAnnounceEntriesCarryTheIPv6GatewaysAndLinkLocal: one unsolicited NA per gateway address per encapsulation at activation, paced by bng_srg; tests/03's switchover cases count them on the bridge |
| DH6-408 | Proxy: "a router MAY proxy for one or more other nodes"; "A proxy MUST join the solicited-node multicast address(es)" of the proxied addresses; "All solicited proxy Neighbor Advertisement messages MUST have the Override flag set to zero." (not done: no proxy ND for subscriber addresses) | rfc4861 sec 7.2.8 | done | The NA responder answers for the group's gateway addresses only, not as a proxy; the NS reaches it through VPP's solicited-node mfib special; tests/03 "An NS For A Subscriber Address Is Unanswered" |
| DH6-409 | NUD confirmation: "Receipt of other Neighbor Discovery messages, such as Router Advertisements and Neighbor Advertisement with the Solicited flag set to zero, MUST NOT be treated as a reachability confirmation." | rfc4861 sec 7.3.1 | n/a | The UP runs no NUD (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-410 | NUD: "A node MUST NOT send Neighbor Solicitations to the same neighbor more frequently than once every RetransTimer milliseconds." | rfc4861 sec 7.3.3 | n/a | The UP sends no NS toward subscribers and runs no NUD: the session's MAC is the CP's installed state (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-411 | NUD: "a node MUST compare the Router flag field in all received Neighbor Advertisement messages with the IsRouter flag recorded in the Neighbor Cache entry"; router to host "the node MUST remove that router from the Default Router List". | rfc4861 sec 7.3.3 | n/a | The UP runs no NUD (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-412 | NUD: "link-specific information MUST NOT be used to confirm the reachability of a neighbor". | rfc4861 sec 7.3.3 | n/a | The UP sends no NS toward subscribers and runs no NUD: the session's MAC is the CP's installed state (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-413 | NUD "may also be used between routers, but is not required if an equivalent mechanism is available"; it is "performed only for neighbors to which unicast packets are sent". | rfc4861 sec 7.3 | n/a | The UP sends no NS toward subscribers and runs no NUD: the session's MAC is the CP's installed state (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-414 | Redirect: "A router MUST be able to determine the link-local address for each of its neighboring routers in order to ensure that the target address in a Redirect message identifies the neighbor router by its link-local address." (not sent) | rfc4861 sec 8 | n/a | The UP sends no Redirect: a subscriber circuit has one router and no better first hop (design/dhcpv6-ipoe.md) |
| DH6-415 | Redirect: "A router SHOULD send a redirect message, subject to rate limiting, whenever it forwards a packet that is not explicitly addressed to itself" where the source is a neighbor, a better first hop is on the same link, and the destination is not multicast. (not sent, see option 7) | rfc4861 sec 8.2 | n/a | The UP sends no Redirect: a subscriber circuit has one router and no better first hop (design/dhcpv6-ipoe.md) |
| DH6-416 | Redirect: "A router MUST limit the rate at which Redirect messages are sent"; "A router MUST NOT update its routing tables upon receipt of a Redirect." | rfc4861 sec 8.2 | n/a | The UP sends no Redirect: a subscriber circuit has one router and no better first hop (design/dhcpv6-ipoe.md) |
| DH6-417 | "A host MUST NOT send Redirect messages." (a backup member, or a CPE, sends none) | rfc4861 sec 8.3 | done | A Redirect from the subscriber side is dropped and counted by the ND node (ra guard); tests/03 "An RA From The Subscriber Side Is Dropped And Counted" |
| DH6-418 | Options: "all nodes MUST silently ignore any options they do not recognize in received ND packets and continue processing the packet. All options specified in this document MUST be recognized. A node MUST NOT ignore valid options just because the ND message contains unrecognized ones." | rfc4861 sec 9 | done | The ND node's option walk skips an unknown option by its length (bng_srg_nd.c); tests/03's RS case carries an unknown option |
| DH6-419 | Options "can appear in any order; receivers MUST be prepared to process them independently of their order"; "a receiver MUST NOT associate any action with the absence of an option in a particular packet." | rfc4861 sec 9 | done | The ND node's option walk skips an unknown option by its length (bng_srg_nd.c); tests/03's RS case carries an unknown option |
| DH6-420 | "The size of an ND packet including the IP header is limited to the link MTU. When adding options to an ND packet, a node MUST NOT exceed the link MTU." | rfc4861 sec 9 | done | The RA builder's bounds (8 RDNSS addresses, 240 octets of DNSSL) keep the RA under 1280 octets (bng_srg_nd.c bng_srg_build_ra); the schema's max-elements 8 on dns-server and the driver's refusal of a ninth in TestIPv6DumpsDecode |
| DH6-421 | Security: "The Hop Limit field of all received packets is verified to contain 255"; with AH or ESP in use "ND packets MUST be verified for the purpose of authentication. Packets that fail authentication checks MUST be silently discarded." | rfc4861 sec 11.2 | done | perf srg-nd-baseline's invalid case (hop limit, code, length, a zero option length); tests/03's NS cases |
| DH6-422 | "A node MUST allow the following autoconfiguration-related variable to be configured by system management for each multicast-capable interface: DupAddrDetectTransmits ... A value of zero indicates that Duplicate Address Detection is not performed on tentative addresses ... Default: 1". | rfc4862 sec 5.1 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-423 | "Duplicate Address Detection MUST be performed on all unicast addresses prior to assigning them to an interface, regardless of whether they are obtained through stateless autoconfiguration, DHCPv6, or manual configuration, with the following exceptions: An interface whose DupAddrDetectTransmits variable is set to zero does not perform Duplicate Address Detection." Also "Duplicate Address Detection MUST NOT be performed on anycast addresses." | rfc4862 sec 5.4 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-424 | "Each individual unicast address SHOULD be tested for uniqueness"; skipping global DAD because the link-local shares the IID "is NOT RECOMMENDED, and new implementations MUST NOT do that optimization." | rfc4862 sec 5.4 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-425 | Routers: "Routers are expected to generate a link-local address using the procedure outlined below. In addition, routers perform Duplicate Address Detection on all addresses prior to assigning them to an interface." (no keyword; bound by DH6-423) | rfc4862 sec 5 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-426 | DAD NS shape: "Before sending a Neighbor Solicitation, an interface MUST join the all-nodes multicast address and the solicited-node multicast address of the tentative address"; "The solicitation's Target Address is set to the address being checked, the IP source is set to the unspecified address, and the IP destination is set to the solicited-node multicast address of the target address." | rfc4862 sec 5.4.2 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-427 | DAD: "a node MUST NOT respond to a Neighbor Solicitation for a tentative address"; an NS for a tentative target from a unicast source "should be silently ignored". | rfc4862 sec 5.4.3 | done | tests/03 "A DAD NS For The Gateway Is Defended": an NS from :: for a gateway address is answered with a multicast NA |
| DH6-428 | DAD receive: an NS for a non-tentative target "is processed as described in [RFC4861]" (so a router answers a DAD NS that targets its own assigned gateway address: that is the defense). | rfc4862 sec 5.4.3 | done | tests/03 "A DAD NS For The Gateway Is Defended": an NS from :: for a gateway address is answered with a multicast NA |
| DH6-429 | DAD receive: an NA whose target is tentative means "the tentative address is not unique"; an NA whose target matches an assigned address "would possibly indicate that the address is a duplicate ... How to handle such a case is beyond the scope of this document." | rfc4862 sec 5.4.4 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-430 | "A tentative address that is determined to be a duplicate as described above MUST NOT be assigned to an interface, and the node SHOULD log a system management error." | rfc4862 sec 5.4.5 | n/a | The gateway addresses are the group's, configured and owned by the virtual MAC; the UP runs no DAD for them (ADR 0041, design/dhcpv6-ipoe.md) |
| DH6-431 | Host: SLAAC "SHOULD be locally configurable. However, the processing described below MUST be enabled by default." | rfc4862 sec 5.5 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-432 | Host prefix processing: "If the Autonomous flag is not set, silently ignore the Prefix Information option"; link-local prefix ignored; "If the preferred lifetime is greater than the valid lifetime, silently ignore"; "If the sum of the prefix length and interface identifier length does not equal 128 bits, the Prefix Information option MUST be ignored." | rfc4862 sec 5.5.3 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-433 | Host two-hour rule: for an existing SLAAC address, "If the received Valid Lifetime is greater than 2 hours or greater than RemainingLifetime, set the valid lifetime ... to the advertised Valid Lifetime"; "If RemainingLifetime is less than or equal to 2 hours, ignore the Prefix Information option with regards to the valid lifetime" unless authenticated; "Otherwise, reset the valid lifetime of the corresponding address to 2 hours." The preferred lifetime "is always reset". | rfc4862 sec 5.5.3 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-434 | Host: a deprecated address "SHOULD continue to be used as a source address in existing communications, but SHOULD NOT be used to initiate new communications"; an invalid address "MUST NOT be used as a source address in outgoing communications and MUST NOT be recognized as a destination on a receiving interface." | rfc4862 sec 5.5.4 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-435 | Host consistency: "Hosts accept the union of all information received via Neighbor Discovery and DHCPv6"; "the most recently obtained values SHOULD have precedence over information learned earlier." | rfc4862 sec 5.6 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-436 | Host: "Hosts conforming to this specification MUST extract DNS information from RA messages, unless static DNS configuration has been specified by the user. If there is DNS information available from multiple RAs and/or from DHCP, the host MUST maintain an ordered list". | rfc8106 sec 1.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-437 | RDNSS option: Type 25; Length "minimum value is 3 if one IPv6 address is contained in the option. Every additional RDNSS address increases the length by 2"; addresses "(Length - 1) / 2"; all addresses in one option share one Lifetime. | rfc8106 sec 5.1 | done | TestDnsslEncodesRfc1035Labels; tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": RDNSS and DNSSL with lifetime 3 x the interval |
| DH6-438 | RDNSS Lifetime: "The value of Lifetime SHOULD by default be at least 3 * MaxRtrAdvInterval ... A value of all one bits (0xffffffff) represents infinity. A value of zero means that the RDNSS addresses MUST no longer be used." | rfc8106 sec 5.1 | done | TestDnsslEncodesRfc1035Labels; tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": RDNSS and DNSSL with lifetime 3 x the interval |
| DH6-439 | RDNSS addresses "MAY be link-local addresses"; a resolver sending to a link-local RDNSS "MUST use the corresponding link." | rfc8106 sec 5.1 | done | TestDnsslEncodesRfc1035Labels; tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": RDNSS and DNSSL with lifetime 3 x the interval |
| DH6-440 | DNSSL option: Type 31; Length "minimum value is 2 if at least one domain name is contained"; Lifetime "SHOULD by default be at least 3 * MaxRtrAdvInterval", 0xffffffff infinity, zero "MUST no longer be used". | rfc8106 sec 5.2 | done | TestDnsslEncodesRfc1035Labels; tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": RDNSS and DNSSL with lifetime 3 x the interval |
| DH6-441 | DNSSL names "MUST be encoded as described in Section 3.1 of [RFC1035]" (labels ending in a zero octet, concatenated), "MUST NOT be encoded in the compressed form", the field "MUST be a multiple of 8 octets" and the remainder "MUST be padded with zeros." | rfc8106 sec 5.2 | done | TestDnsslEncodesRfc1035Labels; tests/03 "The Circuit's RA Is On The Bridge At The Interval With The Configured Content": RDNSS and DNSSL with lifetime 3 x the interval |
| DH6-442 | Host: validity by Length ((Length - 1) % 2 == 0 for RDNSS, Length >= 2 for DNSSL), addresses "should be unicast"; valid options "SHOULD" be copied to the repositories, invalid "MUST" be discarded. | rfc8106 sec 5.3.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-443 | Host with multiple sources: "The DNS options from RAs and DHCP SHOULD be stored ... so that information from DHCP appears there first and therefore takes precedence"; storing at least three entries from multiple sources is RECOMMENDED. | rfc8106 sec 5.3.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-444 | Host: RDNSS and DNSSL entries "need not be dropped if the expiry of the RA router lifetime happens. This is because these options have their own lifetime values"; a Lifetime of zero for a known entry deletes it. | rfc8106 sec 6.1, 6.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-445 | Network devices: it is RECOMMENDED "to block rogue RA messages that include the RDNSS and DNSSL options from unauthorized nodes [RFC6104] [RFC6105]." (the UP's RA guard toward subscribers) | rfc8106 sec 7.2 | done | tests/03 "An RA From The Subscriber Side Is Dropped And Counted" (RA guard) |
| DH6-446 | Prf field in the RA header: "01 High, 00 Medium (default), 11 Low, 10 Reserved - MUST NOT be sent"; "If the Router Lifetime is zero, the preference value MUST be set to (00) by the sender and MUST be ignored by the receiver"; Resvd 3 bits "MUST be initialized to zero by the sender". | rfc4191 sec 2.1, 2.2 | done | Prf is zero in every RA; tests/03's RA case parses the header |
| DH6-447 | Route Information option: Type 24, Length 1, 2 or 3 by prefix length, Prf, Route Lifetime (seconds, 0xffffffff infinity); "Routers MUST NOT include two Route Information Options with the same Prefix and Prefix Length in the same Router Advertisement." | rfc4191 sec 2.3 | n/a | No Route Information option is sent (design/dhcpv6-ipoe.md) |
| DH6-448 | "Routers SHOULD NOT advertise preferences or routes by default. In particular, they SHOULD NOT 'dump out' their entire routing table to hosts." "Routers SHOULD NOT send more than 17 Route Information Options in Router Advertisements per link." Preferences "SHOULD be configured", not derived from metrics. | rfc4191 sec 4 | n/a | No Route Information option is sent (design/dhcpv6-ipoe.md) |
| DH6-449 | When ceasing with Router Lifetime zero "the Router Advertisement SHOULD also set the Route Lifetime to zero in all Route Information Options." | rfc4191 sec 4 | n/a | No Route Information option is sent (design/dhcpv6-ipoe.md) |
| DH6-450 | CPE G-3: "The IPv6 CE router MUST NOT forward any IPv6 traffic between its LAN interface(s) and its WAN interface until the router has successfully completed the IPv6 address and the delegated prefix acquisition process." | rfc7084 sec 4.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-451 | CPE G-4: a CE router with no default router on its WAN "MUST NOT advertise itself as an IPv6 default router on its LAN interfaces"; G-5: on losing its default router or WAN connectivity it "MUST explicitly invalidate itself as an IPv6 default router ... by immediately transmitting one or more Router Advertisement messages with the 'Router Lifetime' field set to zero". (our RA lifetime drives the subscriber LAN) | rfc7084 sec 4.1 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-452 | CPE W-1: on the WAN link "it MUST act as an IPv6 host for the purposes of stateless [RFC4862] or stateful [RFC3315] interface address assignment." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-453 | CPE W-2: "The IPv6 CE router MUST generate a link-local address and finish Duplicate Address Detection according to [RFC4862] prior to sending any Router Solicitations on the interface. The source address used in the subsequent Router Solicitation MUST be the link-local address on the WAN interface." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-454 | CPE W-3: "Absent other routing information, the IPv6 CE router MUST use Router Discovery as specified in [RFC4861] to discover a default router(s) and install a default route(s) in its routing table with the discovered router's address as the next hop." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-455 | CPE W-4: "The router MUST act as a requesting router for the purposes of DHCPv6 prefix delegation"; W-5: a persistent DUID that "MUST NOT change between network-interface resets or IPv6 CE router reboots." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-456 | CPE WLL-1: Ethernet WAN "MUST support IPv6 over Ethernet [RFC2464]"; WLL-2: PPP WAN "MUST support IPv6 over PPP [RFC5072]"; WLL-3: IPCP and IPV6CP "MUST be treated as independent of each other". | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-457 | CPE WAA-1: "MUST support Stateless Address Autoconfiguration (SLAAC)"; WAA-2: "MUST follow the recommendations in Section 4 of [RFC5942], and in particular the handling of the L flag in the Router Advertisement Prefix Information option." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-458 | CPE WAA-3: "MUST support DHCPv6 [RFC3315] client behavior"; WAA-4: "MUST be able to support the following DHCPv6 options: Identity Association for Non-temporary Address (IA_NA), Reconfigure Accept [RFC3315], and DNS_SERVERS [RFC3646]. The IPv6 CE router SHOULD be able to support the DNS Search List (DNSSL) option". | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-459 | CPE WAA-6: "If the IPv6 CE router receives a Router Advertisement message (described in [RFC4861]) with the M flag set to 1, the IPv6 CE router MUST do DHCPv6 address assignment (request an IA_NA option)." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-460 | CPE WAA-7: "If the IPv6 CE router does not acquire a global IPv6 address(es) from either SLAAC or DHCPv6, then it MUST create a global IPv6 address(es) from its delegated prefix(es) and configure those on one of its internal virtual network interfaces, unless configured to require a global IPv6 address on the WAN interface." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-461 | CPE WAA-8: "MUST support the SOL_MAX_RT option [RFC7083] and request the SOL_MAX_RT option in an Option Request Option"; WAA-10: "SHOULD implement the Information Refresh Time option" [RFC4242]. | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-462 | CPE WAA-9: "As a router, the IPv6 CE router MUST follow the weak host (Weak End System) model [RFC1122]. When originating packets from an interface, it will use a source address from another one of its interfaces if the outgoing interface does not have an address of suitable scope." (a CPE may source WAN packets from a delegated-prefix address; anti-spoof must admit the delegated prefix) | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-463 | CPE WPD-1: "MUST support DHCPv6 prefix delegation requesting router behavior as specified in [RFC3633] (Identity Association for Prefix Delegation (IA_PD) option)"; WPD-2: a hint, if sent, "MUST ask for a prefix large enough to assign one /64 for each of its interfaces, rounded up to the nearest nibble"; WPD-3: "MUST be prepared to accept a delegated prefix size different from what is given in the hint." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-464 | CPE WPD-4: "By default, the IPv6 CE router MUST initiate DHCPv6 prefix delegation when either the M or O flags are set to 1 in a received Router Advertisement (RA) message. Behavior of the CE router to use DHCPv6 prefix delegation when the CE router has not received any RA or received an RA with the M and the O bits set to zero is out of scope". | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-465 | CPE WPD-5: packets to the delegated prefix but outside the LAN-assigned prefixes "must be dropped"; WPD-6: when requesting both IA_NA and IA_PD "it MUST accept an IA_PD option in DHCPv6 Advertise/Reply messages, even if the message does not contain any addresses, unless configured to only obtain its WAN IPv6 address via DHCPv6"; WPD-7: "MUST NOT initiate any dynamic routing protocol on its WAN interface"; WPD-8: "SHOULD support the [RFC6603] Prefix Exclude option." | rfc7084 sec 4.2 | n/a | binds the client or CPE, relied on by the design (see the options) |
| DH6-466 | Temporary addresses are created only "When processing a Router Advertisement with a Prefix Information option carrying a global scope prefix for the purposes of address autoconfiguration (i.e., the A bit is set)"; "The node MUST perform duplicate address detection (DAD) on the generated temporary address." (moot for IPoE: no A=1 prefix is sent) | rfc4941 sec 3.3 | n/a | Temporary addresses are a host's behaviour under a Prefix Information option, which the UP never sends |
| DH6-467 | "If there is no existing Neighbor Cache entry and no Source Link-Layer Address option was present in the solicitation, the router may respond with either a multicast or a unicast router advertisement." (the plugin keeps no cache, so every solicitor with an address is answered unicast at its frame's source MAC, ADR 0089 point 2) | rfc4861 sec 6.2.6 | done | tests/15 "A Storm Of Solicitations From Distinct C-VLANs Of One S-VLAN Is Answered Within A Second Each" (each RA unicast at its solicitor's MAC); the rig's rs-storm scenario answers solicitors with no option (osvbng-vpp bng_srg docs/PERF.md) |
| DH6-468 | "An IPv6 node receiving an IPv6 packet with a multicast destination address and an Ethernet link-layer unicast address MUST NOT drop the packet as a result of the use of this form of address mapping." (host rule the answer to a solicitation from the unspecified address relies on: all-nodes at the solicitor's MAC, ADR 0089 point 2) | rfc6085 sec 3 | n/a | binds the CPE; the design relies on it for the answer to an unspecified source and for a PPPoE link's RA |
| DH6-469 | "Router manufacturers SHOULD allow network administrators to configure the routers to respond to Router Solicitations with unicast Router Advertisements if: The Router Solicitation's source address is not the unspecified address, and: The solicitation contains a valid Source Link-Layer Address option." (always on here, with no leaf: ADR 0089 point 2) | rfc7772 sec 5.1 | done | tests/15 "A Storm Of Solicitations From Distinct C-VLANs Of One S-VLAN Is Answered Within A Second Each": 300 solicitors with an address and the option, 300 unicast RAs, no multicast |
| DH6-470 | The suggested procedure for the multicast answer: "If the router sent a multicast Router Advertisement (solicited or unsolicited) within the last MIN_DELAY_BETWEEN_RAS seconds, schedule the advertisement to be sent at a time corresponding to MIN_DELAY_BETWEEN_RAS plus the random value after the previous advertisement was sent." (a PPPoE or L2TP link's answer, ADR 0089 point 6) | rfc4861 sec 6.2.6 | done | tests/46 "A Flood Of Solicitations Gets One Advertisement In Three Seconds And The Rest Are Counted" (the link's floor holds with the random value added to it; bng_srg_ra.c ra_solicited_multicast) |
| DH6-471 | Host: "a host SHOULD transmit up to MAX_RTR_SOLICITATIONS Router Solicitation messages, each separated by at least RTR_SOLICITATION_INTERVAL seconds" (3 and 4 s, section 10; the intake limit of one per 3.5 s per subscriber passes every one, ADR 0089 point 3) | rfc4861 sec 6.3.7 | n/a | binds the CPE; the intake limit is sized against it |
| DH6-472 | House rule (ADR 0089, ADR 0087 point 25): no limit on a solicited RA is scoped wider than one subscriber. On a circuit holding many subscribers every solicitation is answered within MAX_RA_DELAY_TIME however many others are pending, one subscriber's flood spends only its own budget, and the all-nodes floor of DH6-363 holds per subscriber | ADR 0089 points 1 to 3 | done | tests/15 "A Storm Of Solicitations From Distinct C-VLANs Of One S-VLAN Is Answered Within A Second Each" (300 of 300, the slowest 0.509 s), "A Solicitation From The Unspecified Address Is Answered To All-Nodes At The Solicitor's MAC" and "A Subscriber's Second Solicitation Inside The Interval Spends Only Its Own Budget"; the rig's rs-flood scenario (one subscriber at 100,000 pps takes nothing from 32,000 others) |
| DH6-473 | House rule (ADR 0042 amendment of 2026-12-14, osvbng #661): a subscriber's DHCPv6 message is the control plane's whatever its destination. A client that was sent the Server Unicast option "SHOULD unicast any Request, Renew, Release, and Decline messages to the server" (rfc8415 18.2), and behind a relay that server is not this node; rfc9915 has servers and relays not accept such a message ("Relay agents SHOULD NOT accept unicast messages from clients") and the client "will eventually switch back to sending multicast messages (such as after the lease's rebinding time is reached or the client is rebooted)". That holds only when nothing answers the unicast message, so the user plane must not route it to the server: on every access protocol a session's UDP datagram to port 547 is handed to the control plane, which drops and counts it (DH6-222, DH6-223), or under RELAY forwards the four addressed to one of the circuit's servers (ADR 0145): dropping is harmless for a Renew and not for a Release, after which the client sends nothing. Role: relay, proxy, server; the user plane. | rfc9915 sec 16; rfc8415 sec 18.2, 21.12 | done | tests/14 "A Relayed Client Sent The Server Unicast Option Is Unanswered By Unicast And Rebinds Through The Relay"; `TestRelay6ValidatesByMode` |

## Options the spec leaves open, and the choice

Each option names what the specs allow, the recommendation put to
Brandon, and the decision as grilled through the question tool on
2026-10-24 (nineteen questions in five rounds, every recommendation
taken). "Decided" lines are his; the rest is the reasoning that led to
the recommendation.

### The shape of the frontend and the session

- **(a) One ipoe frontend, two engines.** rfc9915 says nothing about
  how a BNG organises its code; rule 6 says protocol frontends own
  FSMs and wire formats and a second access protocol touches no core
  file; rule 9 says the seam is the pipeline's Frontend interface.
  Two shapes fit: the ipoe frontend claims PROTOCOL_DHCPV6 beside
  PROTOCOL_DHCPV4 and drives a second engine package
  (internal/cp/dhcpv6: codec, server engine, relay rules) under the
  same Delivery, the same mode leaf and the same transaction record
  shape; or a second frontend (ipoe6) with its own profile and its own
  session. Recommended: one frontend. The unified dual-stack session
  of (b) is one session with one key, one admission and one
  accounting lifecycle, which only one frontend can own; the relay
  half of step 5 (the core_interface arrival, Route, Grant, the Redis
  transaction) is reused by family, not copied; the dhcpv6 engine
  package stays frontend-neutral so the pppoe frontend drives it
  in-band later (rfc5072 DHCPv6 over PPP) exactly as the dhcpv4 engine
  is one package today. Rule 9: the second access protocol (PPPoE with
  IPv6CP) reuses the engine and touches no ipoe file.
  Decided (Brandon, 2026-10-24, Q1): as recommended, one frontend and
  two engines.
- **(b) The dual-stack mode and the subscriber key.** TR-459 keys a
  subscriber session by the Traffic Endpoint (port, tags, source MAC;
  6.8.1.5, 6.2.1) and treats the IPv4, SLAAC and DHCPv6 parts of a
  dual-stack subscriber as parts of one subscriber added and removed by
  Session Modification, with Session Deletion only for "the final
  DHCPv6 session" (4.5.13, 4.5.36, 4.5.37.1; DH6-300 and facts 17 and
  18). rfc9915 keys a lease by (DUID, IA type, IAID) and never a
  session. v0 had two modes: unified (one session, both families) and
  independent (a session per family, each authenticated and accounted
  alone) selected per profile. Our subscriber key today is the circuit
  plus the DHCPv4 client identity (option 61 else chaddr,
  pipeline.go:1413-1434), which a DUID cannot share. Recommended:
  unified is the one mode built at step 6, and the seam for an
  independent mode is the key: under unified the subscriber key is the
  circuit plus the client MAC (TR-459's traffic endpoint; the frame's
  source MAC, which is chaddr for DHCPv4 and the Solicit's source for
  DHCPv6, and which bng_ipoe already binds), and the DHCPv4 client
  identity and the DHCPv6 DUID become per-family lease identities
  under that key (rfc9915 11: the DUID is compared for equality and
  never parsed, DH6-8). AAA runs once, at the first family's trigger,
  and the second family joins the session with no second
  Access-Request (its addresses come from the same Access-Accept's
  IPv6 attributes or from the pools); accounting is one lifecycle
  with both families' counters (RAD-80 already sums them); the
  session ends when its last family's lease ends or on any ending
  through the one routine (RS-12). An independent mode, when an
  operator asks for it, is a profile leaf that qualifies the key with
  the family and runs admission per family; nothing in the engines or
  the core changes for it, which is the rule 9 test. Not built now
  (rule 1: no flexibility nobody asked for), recorded here as the
  seam. The DH4-1 lease identity rule is unchanged: option 61 else
  chaddr still names the IPv4 lease, it just no longer names the
  session.
  Decided (Q2): unified only, the key is the circuit plus the client
  MAC, the independent mode recorded as the seam.
- **(c) Family enable per profile (v0 suite 35).** A profile may
  serve one family: `ipv4` and `ipv6` presence containers (or enable
  leaves) on the ipoe profile; a Solicit on a profile without ipv6 is
  dropped and counted, a DISCOVER on one without ipv4 likewise, and a
  session comes up with the families the profile serves. The RA's M
  flag is sent only when ipv6 is enabled. Recommended as stated; a
  profile with neither family is refused by the verifier.
  Decided (Q19): `ipv4` and `ipv6` presence containers on the ipoe
  profile, the existing DHCPv4 leaves moved under `ipv4` in the same
  change, the verifier refusing a profile with neither.
### The DHCPv6 server

- **(d) The server DUID.** rfc9915 11 lets a server use DUID-LLT,
  DUID-EN, DUID-LL or DUID-UUID; it SHOULD NOT change over time (DH6-9);
  DUID-LLT and DUID-EN need stable storage (DH6-11, DH6-12); DUID-LL
  SHOULD NOT be used where the implementation cannot tell an interface
  is permanent (DH6-13). The client puts the DUID it learned into
  Request, Renew, Release and Decline and a server discards those four
  when the DUID is not its own (DH6-34, DH6-36, DH6-38, DH6-39), so the DUID
  must be identical on every CP replica, across CP failover and across
  a UP switchover (rule 10), and rule 5 forbids a node-local value.
  Three candidates: DUID-EN with the Veesix enterprise number (66471,
  research/radius.md) and an operator-set identifier leaf; DUID-LL from
  the group's virtual MAC (the port MAC on an ungrouped port); DUID-EN
  generated once and persisted in the journal. Recommended: DUID-EN
  with PEN 66471 and an operator identifier, a mandatory `server-duid`
  leaf on the ipoe profile's ipv6 container (the shape of the group's
  mandatory nas-identifier): no generation, no persisted secret, no
  node-local value, visible in the config and in a capture, and
  identical wherever the profile is served. DUID-LL from the virtual
  MAC was the twin of DHCPv4's server identifier being the gateway
  (DH4-12) but an ungrouped port has no virtual MAC and DH6-13 names
  the case; a generated DUID is state the datastore would have to
  carry. The proxy presents the same DUID toward the client (DH6-90).
  Decided (Q3): DUID-EN with PEN 66471 and the mandatory `server-duid`
  leaf.
- **(e) Lifetimes, T1 and T2.** rfc9915 21.4 and 21.21 recommend T1
  at 0.5 and T2 at 0.8 of the shortest preferred lifetime the server
  will extend; T1 and T2 MUST be the same across every IA in a Reply
  (DH6-48, DH6-104); preferred MUST NOT exceed valid (rfc9915 21.6, 21.22;
  DH6-326 for the RA's prefix option); no default lifetime is given.
  Kea's defaults are valid 7200 and preferred 0.625 x valid.
  Recommended: profile leaves `preferred-lifetime` (default 3600, the
  DHCPv4 lease-time's default) and `valid-lifetime` (default 7200, so
  a client is deprecated for an hour before it is invalid, the Kea
  shape), with `renewal-time` and `rebinding-time` optional overrides
  in seconds and the 0.5 and 0.8 fractions of the preferred lifetime
  when unset; the verifier enforces preferred <= valid and T1 < T2 <
  preferred. The same values apply to IA_NA and IA_PD so DH6-48 holds by
  construction. Never 0 (the client's choice, DH6-23) and never infinity
  by default. RADIUS Session-Timeout caps nothing here (the lease is
  renewed; the session timeout ends the session), as in DHCPv4.
  Decided (Q4): as recommended, preferred 3600 and valid 7200 by
  default, the 0.5 and 0.8 fractions when the timers are unset.
- **(f) Rapid Commit, Preference, Reconfigure, Server Unicast, IA_TA,
  Prefix Exclude.** Rapid Commit is a server configuration choice
  (DH6-47, DH6-97) meant for links with one server (DH6-98); bngblaster and
  dhcpcd send it by default and Kea honours it only when configured.
  Recommended: a `rapid-commit` profile leaf, default true: the BNG is
  the only server on a subscriber circuit and the two-message exchange
  halves setup. Preference (21.8) MAY be sent, default 0, SHOULD be
  settable; 255 makes the client skip its one-second Advertise
  collection window (DH6-55). Recommended: sent always with value 255
  under SERVER and PROXY (the BNG is the sole responder the client
  sees) and never added under RELAY (the upstream's Advertise is
  forwarded as it is, DH6-263); no leaf, since a second server on a
  subscriber circuit is not a deployment this product has. Reconfigure
  is a MAY (DH6-94) that mandates RKAP authentication (18.3.11) and Kea
  does not implement it (oracles): not implemented at step 6, no
  Reconfigure Accept sent; a changed DNS reaches a client at its next
  renewal. Server Unicast is obsoleted by rfc9915 (21.12: the server
  MUST NOT send it; 16: servers SHOULD NOT accept unicast from
  clients; the UseMulticast status code is gone): never sent, and a
  client message that arrives unicast is dropped and counted. IA_TA is
  obsoleted too (21.5: SHOULD be ignored by the server): an IA_TA in a
  Solicit is ignored and the rest of the message processed. The Prefix
  Exclude option (rfc6603, DH6-181) is not implemented.
  Decided (Q4): as recommended; Preference 255 is a mechanism constant
  with no leaf.
- **(g) The message set and the per-message rules.** Recommended as
  the ledger reads them, with these choices where 18.3 leaves them
  open: a Solicit from a circuit whose profile refuses the family or
  whose admission is refused is discarded silently and counted
  (18.3.1's "not permitted to respond", DH6-95), never answered with a
  status code; pool exhaustion answers the Advertise or Reply with
  NoAddrsAvail or NoPrefixAvail inside the IA (DH6-101, DH6-102); Confirm
  is answered Success or NotOnLink against the circuit's pools and
  the session's binding and is left unanswered when the circuit has
  neither (18.3.3's MUST NOT reply, DH6-107); a Renew for a key with no
  binding gets NoBinding so the client falls back to Request (DH6-84),
  and a Rebind for a key with no binding whose addresses are inside
  the circuit's pools creates the binding through admission when the
  profile allows Rapid Commit (18.3.5's "SHOULD follow the Rapid
  Commit setting"), which is what makes a client that rebinds after a
  CP failover with a lost lease come back without a Solicit; Release
  and Decline end the session through the one routine with User
  Request and User Error as DHCPv4 does (DH4-60's twin), a declined
  address is withheld for `decline-hold` as the DHCPv4 leaf already
  says; Information-request is answered with the DNS options and the
  Information Refresh Time (IRT_DEFAULT 86400, never below IRT_MINIMUM
  600, rfc9915 21.23) whether or not it carries a Client
  Identifier, the circuit being the identity; a Relay-reply or a
  Reply received on the access side is dropped and counted (DH6-41,
  DH6-44). Every Advertise and Reply carries the Server Identifier and
  the Client Identifier (DH6-90) and copies the transaction-id.
  Decided (Q17): as recommended, including the Rebind that creates a
  binding through admission under rapid commit.
- **(h) IA model and pools.** rfc9915 13.2 leaves prefix selection to
  the implementation and names a dynamic pool and RADIUS
  Framed-IPv6-Prefix as examples (DH6-19); 6.5 allows several IAs per
  message; rfc7084 obliges a CPE to accept a Reply with IA_PD and no
  address (WPD-6, DH6-465). Recommended: one IA_NA and one IA_PD per
  session, one address and one prefix each, a second IA of the same
  type answered with NoAddrsAvail or NoPrefixAvail in that IA (the
  one-address-plus-one-prefix session model TR-459 draws and every CE
  router implements); both optional per profile (a PD-only profile
  serves IA_PD and answers IA_NA with NoAddrsAvail; the RA carries M=1
  O=1 either way, option (p)). osvbng-ipam gains `ipv6-pool` (a prefix
  the /128 addresses are allocated from sequentially, DNS, network
  instance, resilience group binding) and `pd-pool` (an aggregate
  prefix and a `delegated-length`, allocated sequentially at that
  length, the same bindings), the subscriber profile referencing one
  of each; the pool-to-group binding verifier and the SrgPrefix
  projection (access.go groupPrefixes) take both families, and FRR
  already renders an IPv6 SrgPrefix (render.go). The IA_NA address is
  a /128 (DH6-82); the gateway for the subscriber is never inside the
  pool, it is the loopback's address (the IPv4 shape). RADIUS:
  Framed-IPv6-Address, Framed-IPv6-Prefix (as the IA_NA /128 when
  length 128, else as a framed route), Delegated-IPv6-Prefix,
  Framed-IPv6-Pool, Delegated-IPv6-Prefix-Pool, Stateful-IPv6-Address-
  Pool and DNS-Server-IPv6-Address are read into AuthResult and
  override the profile's pools exactly as the IPv4 attributes do
  (RAD-72, RAD-73, RAD-74 close with this step; NAS-IPv6-Address,
  RAD-71, waits for an IPv6 RADIUS transport). A new IAID from the
  same DUID on the same key (bngblaster's counter, the oracles) takes
  over the binding: the key has one IA_NA lease and one IA_PD lease,
  and a Solicit means the client stopped using what it had (DH6-46).
  Decided (Q14): one IA_NA plus one IA_PD, the two pool kinds, the
  RADIUS attributes as listed.
- **(i) DAD, lifetimes 0 and what the UP learns.** The client MUST
  DAD its IA_NA address before using it (DH6-81), so the first upstream
  packet from the new address arrives about a second after the Reply;
  the session is installed at Commit (the Reply) as DHCPv4's is at the
  ACK, which is TR-459's delayed shape (4.5.9.3 step 13: "as soon as
  step 9" with the warning), and the UP's anti-spoof admits the
  address from the install. An address is retired only by a lifetime
  of 0 in a Reply (DH6-79): the server sends IA Address and IA Prefix
  lifetimes 0 for a lease it is ending at the client's next Renew or
  Rebind (18.3.4), never NoBinding, so the client releases cleanly and
  Solicits anew (the proxy's rule in (m) is the same).
  Decided (Q17): the install at the Reply and lifetimes 0 as the only
  retirement.
### The relay and the relay-proxy

- **(j) The Relay-forward: link-address, source, Interface-Id.**
  rfc9915 19.1.1 puts "a globally scoped unicast address from a
  prefix assigned to the link on which the client should be assigned
  leases" in link-address and makes Interface-Id a MUST when the
  link-address alone cannot identify the return interface (DH6-261);
  19.1.2 makes the nesting relay behind an LDRA set its own GUA or
  ULA link-address (DH6-260); 13.1 has the server select the link by
  the innermost non-zero link-address (DH6-234, DH6-15); TR-459 A.5.2 and
  4.5.9.x name "the DBNG-UP local IPv6 address of the subscriber
  logical port (V interface)", a global address learned "via Mi"
  (B facts 13 and 14, open point 2), which is node-local and changes
  on a switchover (rule 5). Kea selects the subnet by the first
  non-zero, non-link-local link-address walking from the client and
  replies to the Relay-forward's IP source on port 547 (oracles).
  Recommended, the twin of ADR 0039 point 1: the link-address and the
  IP source of our Relay-forward are the group's IPv6 gateway, the
  circuit's unnumbered loopback's global /128 in the subscriber's
  network instance, inside the prefix the group advertises (ADR
  0038), so the server's Relay-reply routes to the active member and
  is redirected there, and a switchover changes nothing the server
  sees; TR-459's per-UP address is not used, as giaddr's was not. The
  Interface-Id option is always included, with the portable circuit
  id (the attachment circuit's id, never a VPP handle), since one
  gateway fronts many circuits and 19.1.1 then makes it a MUST; the
  return path still uses the transaction record (keyed by the
  gateway, the client MAC and the inner transaction-id, the step 5
  shape), so the relay stays stateless in rfc9915's sense and the
  echoed option is checked, not trusted. A real LDRA's Interface-Id
  is innermost and is what Kea reads first (RELAY_GET_FIRST); ours is
  the outer level.
  Decided (Q5): the group gateway as link-address and source, the
  Interface-Id always included.
- **(k) Options 37, 38 and 79.** rfc4649 and rfc4580 let a relay be
  configured to insert Remote-ID and Subscriber-ID (DH6-187, DH6-190);
  rfc6939 lets a first-hop relay include the client's link-layer
  address (DH6-182, MAY) and rfc9915 19.1.1 now says the relay SHOULD
  insert it (DH6-224); the server reads them from the innermost
  Relay-forward only (DH6-185). The DHCPv4 rule (ADR 0039 point 6,
  rfc3046 2.1) is insertion off by default per sub-option with
  portable format variables. Recommended: `remote-id` and
  `subscriber-id` as format leaves on the profile's ipv6 container,
  each inserted only when set (the same variables as option 82:
  `$circuit$`, `$port$`, `$svlan$`, `$cvlan$`, `$mac-address$`; the
  remote-id carries PEN 66471), and `client-link-layer-address` as a
  boolean leaf default true (its value is a fact the relay knows, the
  client MAC, not operator-defined identity; an upstream server
  correlating a dual-stack subscriber needs it and rfc9915 11 forbids
  mining the DUID for it). Inserted only into the Relay-forward we
  build at our level, never into one we forward (DH6-263, rfc6939 5).
  The Interface-Id, Remote-ID and Subscriber-ID an access node
  inserted inside its own Relay-forward are forwarded untouched and
  are what the server reads.
  Decided (Q6): remote-id and subscriber-id off by format, client-link-
  layer-address on by default.
- **(l) LDRA termination and trust.** An LDRA's Relay-forward arrives
  with link-address ::, peer-address the client's link-local,
  Interface-Id mandatory, from the client's MAC to ff02::1:2 (DH6-235 to
  DH6-238, DH6-248, DH6-249); a conformant LDRA accepts only a Relay-reply,
  link-local to link-local, with the Interface-Id echoed (DH6-241, DH6-254,
  DH6-255); rfc6221 6.1.2 makes an untrusted client-facing port drop any
  Relay-forward (DH6-253) and 9 warns the hop count proves nothing
  (fact 4). Recommended: under SERVER the frontend terminates the
  LDRA's Relay-forward (DH6-234: a zero link-address is ignored, the
  client is the circuit's) and answers with a Relay-reply whose
  hop-count, link-address and peer-address are copied, Interface-Id
  echoed, source our gateway link-local, destination the
  Relay-forward's IP source (bngblaster's LDRA sources from the
  client's own link-local, a real one from its own: the reply goes to
  the datagram source, never to the peer-address, so both work);
  under RELAY and PROXY the frontend nests its own Relay-forward
  outside the LDRA's (hop-count received plus one, link-address and
  options at our level per (j) and (k), DH6-259, DH6-260) and, on the
  Relay-reply, unwraps one level and sends the inner Relay-reply to
  the peer as above (DH6-264, fact 9); a Relay-forward whose hop-count is
  at HOP_COUNT_LIMIT (8) is dropped (DH6-259). Trust reuses step 5's
  `untrusted` circuit leaf: on an untrusted circuit any Relay-forward
  is dropped and counted (rfc6221 6.1.2's rule applied by the BNG
  where the access node did not), on a trusted one it is accepted
  whatever its hop count below the limit. A bare Solicit (no LDRA) is
  always accepted: TR-459 assumes an LDRA but rfc9915 does not, and
  the lab's scripted client and bngblaster without `ldra` are bare.
  Decided (Q7): as recommended, the trust from the circuit's
  `untrusted` leaf.
- **(m) The proxy.** TR-459 has no DHCPv6 relay-proxy (B fact 28); it
  is the DHCPv4 pattern of ADR 0039 point 7 carried over and named as
  our extension. rfc9915's relay MUST NOT modify the relayed message
  (DH6-263), so the proxy is specified as a server toward the client
  (bound by 16.x and 18.3) that is a client of the upstream through an
  internal relay (bound by 19.1 and 19.3), never as a modifying relay
  (A option 24). Recommended: the proxy presents its own DUID (d) in
  every Advertise and Reply, accepts only its own DUID in Request,
  Renew, Release and Decline, rewrites the Server Identifier to the
  upstream's DUID (learned from the upstream Advertise or Reply and
  held in the lease record's upstream arm, the DH4-59 shape) when it
  forwards those four, and back to its own on the way down; Rebind,
  Confirm, Solicit and Information-request carry no Server Identifier
  and need no rewrite; Client Identifier, IAIDs and transaction-id
  pass through so 16.10 holds at the client. The client lease is the
  profile's `client-lease` capped at the upstream's remaining valid
  lifetime (DH4-57's twin), with the client's preferred lifetime
  capped at the upstream's preferred and T1 and T2 at the (e)
  fractions of it; the proxy answers Renew and Rebind locally until
  the upstream's T1 has passed, then forwards with the identifier
  restored and the Reply refreshes the binding (DH4-58's twin); the
  Information-request is answered locally. When the upstream answers
  nothing during Solicit or Request the proxy stays silent and the
  client retransmits (18.2.1: an Advertise with a status code would be
  ignored anyway, DH6-73); when the upstream stops answering renewals
  the proxy keeps answering locally with shrinking lifetimes until
  the upstream valid lifetime nears its end, then answers the next
  Renew with lifetimes 0 so the client Solicits anew (A option 17),
  never NoBinding (which triggers a Request it cannot satisfy) and
  never UnspecFail (which leaves the client looping). Every upstream
  Advertise is passed through with the identifier rewritten and the
  subscriber selects by the offered address (ADR 0039 point 10's
  twin); the transaction records which server offered what.
  Decided (Q15): as recommended, in the same step as the relay.
- **(n) The server CPRi for DHCPv6 and the contract.** R-55 and R-56
  name DHCP and DHCPv6 together (DH6-280, DH6-281) and step 5 built the
  wire once for both (ADR 0039 point 2 and 3, design/dhcpv4-relay-
  and-proxy.md "Open until the implementation"). Recommended, and
  mostly already true: PUNT_PROTOCOL_DHCPV6 on the uplink's
  `punt_protocols` beside DHCPV4 (the netinst reconciler sets it for
  every uplink of an instance a circuit with a RELAY or PROXY ipv6
  profile lives in; bng_punt's dhcp6 node already punts UDP 546 and
  547 on an enabled interface, so a server's Relay-reply to the
  gateway arrives with the uplink as its RX interface and is punted
  with the core_interface arrival as DHCPv4's is); the same
  `network_instance` CpFrame target for the forward, with the payload
  starting at the IPv6 header and the family taken from the version
  nibble (the driver's routed inject and bng_punt's routed egress
  gain the IPv6 branch: `fib_table_find(FIB_PROTOCOL_IP6, table)` and
  `ip6-lookup`; no new descriptor flag, the comment on `CpFrame.
  protocol` already says "0x0800 or 0x86dd by the version nibble");
  the same `Allocator.Grant` extended with the IPv6 arm (address or
  prefix, prefix length, preferred and valid lifetimes, IAID, the
  upstream's DUID). Capabilities: `server_cpri` already covers the
  redirect and the routed inject; the IPv6 forwarding and ND offload
  gates are new bits (option (w)). Contract v0.5, minor and additive.
  A server that cannot be reached from the UP waits for the cp-d path
  as DHCPv4's does (ADR 0039 point 1).
  Decided (Q13): contract v0.5 as listed under (w), no new descriptor
  flag.
### Router Advertisement and Neighbor Discovery on the UP

- **(o) Who sends the RA.** TR-459 has the DBNG-CP generate every RA
  over the CPRi, per session, and defines no RA offload (B fact 22,
  open point 4); rfc4861 6.2 binds the router on the link, whichever
  plane that is; the RA MUST be sourced from the link-local address of
  the sending interface (DH6-305), which on a group is the same address on
  every member (DH6-369 and fact 17: a changed source is a new router to
  every CPE), and a backup member is a host for the circuit and MUST
  NOT send one (DH6-354, rfc9568 6.4.2); unsolicited RAs recur every
  MinRtrAdvInterval to MaxRtrAdvInterval (DH6-355) and an RS MUST be
  answered within MAX_RA_DELAY_TIME (DH6-362). up-contract.md (audit
  item 7, fixed with Brandon 2026-08-08) already places the RA on the
  UP: "RS via the offloaded RA profile", RS never punted. Recommended:
  the UP sends the RA, as bng_srg's ND half (the plugin that holds the
  group's state, the virtual MAC and the ARP responder): a periodic
  RA per circuit from the circuit's RA parameters, the rfc4861 6.2.4
  initial burst on activation of the group and on a circuit's
  creation, the RS answered at the UP within the random delay and
  rate-limited per circuit, nothing sent and every pending RA dropped
  when the group is backup, exactly as the echo offload is gated (ADR
  0035 point 3) and the ARP responder is (ADR 0028). This is a
  capability-advertised extension beyond TR-459 (rule 3, recorded in
  ADR 0041): the CP-generated RA of TR-459 would be a CP timer per
  circuit, a CPRi inject per RA, a backup gate re-implemented in the
  CP and a WAN round trip inside the RS answer, for a message whose
  content is per circuit and whose cadence is the link's.
  Decided (Q8): the UP sends the RA, in bng_srg.
- **(p) The RA's content and parameters.** rfc4861 6.2.1 lists the
  variables and their defaults and ranges (DH6-335 to DH6-347); rfc8106
  bounds the DNS lifetimes (DH6-438); rfc7084 says what the CPE does
  with M and O (DH6-459, DH6-464) and that a PD-only CPE still needs M or
  O set (WPD-4). Recommended, as leaves of the ipoe profile's ipv6
  container rendered inline into the AttachmentCircuit entity (an
  `ipv6_ra` message; the dead `Ipv6RaProfile` and `MulticastRoute`
  entities are deleted from the contract under ADR 0027, nothing
  reads them): `ra-interval` (MaxRtrAdvInterval, default 600, range 4
  to 1800; MinRtrAdvInterval is 0.33 of it, the spec's default, not a
  leaf), `router-lifetime` (default 3 x interval, zero or interval to
  9000), `hop-limit` (default 64), `mtu` (default the circuit's IPv6
  payload MTU from the port MTU less its tags, an override leaf),
  `dns-server` and `dns-search` lists shared with the DHCPv6 options
  (RDNSS and DNSSL in every RA with lifetime 3 x interval, DNS_SERVERS
  and DOMAIN_LIST in DHCPv6 from the same lists, so the two cannot
  disagree, DH6-443's ordering being the CPE's). M=1 and O=1 whenever
  the profile serves IPv6 by DHCPv6 (WAA-6 and WPD-4; "the O flag is
  redundant" when M is set but some stacks key PD off O and it costs
  nothing). No Prefix Information option for an IPoE subscriber: the
  IA_NA address is a /128 with no on-link assumption (DH6-82), the
  circuit is routed and nothing is on-link but the gateway, a CPE
  then forwards everything to the default router (DH6-377), and an A=1
  prefix would invite SLAAC addresses the BNG has no binding for
  (bngblaster overwrites its IA_NA address with one, oracles); the
  prefix list exists in the message for the PPPoE SLAAC step. Reachable
  Time and Retrans Timer 0 (unspecified, DH6-371). Source link-layer
  address option always included (DH6-309's omission is for load sharing,
  there is one MAC). Redirects never sent (8.2's condition, a better
  first hop on the same link, cannot arise on a routed subscriber
  circuit; DH6-415). Router Lifetime 0 is sent only when a circuit is
  deleted or a group deleted while active (6.2.5's final RAs, at most
  3), never on session end: the circuit stays the link's router and
  the session's address is what ends (option 17 of the C reading;
  G-4 and G-5 would otherwise make the CPE withdraw itself from its
  LAN at every rebind hiccup).
  Decided (Q9): the RA leaves on the profile rendered inline into the
  circuit entity, Ipv6RaProfile and MulticastRoute deleted, no Prefix
  Information option for IPoE.
- **(q) The RA's unit and the RS reply.** 6.2.4's timer and 6.2.3's
  content are per advertising interface. Recommended: the circuit is
  the unit, as ADR 0037's announce dedups on encapsulation: one
  multicast RA per N:1 VLAN reaches every subscriber on it, one per
  1:1 circuit reaches its one; a circuit with no session sends no
  unsolicited RA (nobody to teach) but answers an RS on it, because
  the RS is how a CPE finds the router before DHCPv6 and the M flag is
  what starts DHCPv6 on a conformant CPE (bngblaster starts DHCPv6
  without an RA on IPoE, the scripted client covers the ordering). An
  RS is answered after the 0 to 0.5 s random delay, multicast on a
  1:1 circuit, unicast to the RS source on an N:1 VLAN when the source
  is unicast with a link-layer option (6.2.6's MAY; the multicast rate
  limit of one per 3 s would otherwise pin a VLAN's RA under a CPE
  reboot storm), folded into the next scheduled multicast RA when that
  is sooner; RS intake rate-limited per circuit in the UP as a
  mechanism constant. A session's install also sends a unicast RA to
  the client at once (bngblaster needs an RA after its Reply to count
  the session Established, and a CPE that Solicited before any RS gets
  its default router without waiting for the interval).
  Decided (Q18): per circuit, unicast RS replies on an N:1 circuit, a
  unicast RA at the session install. The answer to an RS and its
  limits were decided again in ADR 0089 (the next option).
- **(q2) The solicited RA where a circuit holds many subscribers**
  (vbng #599, 2026-12-06). rfc4861 6.2.6 states its two limits per
  interface: the random delay of 0 to MAX_RA_DELAY_TIME on every
  answer (DH6-362) and one RA to all-nodes per MIN_DELAY_BETWEEN_RAS
  (DH6-363). Both assume the interface is one link. A circuit is one
  link only when it holds one subscriber; an N:1 VLAN and a circuit
  matching any inner tag hold thousands, each its own link in every
  way that matters to the CPE. v0 took VPP's RA, which keeps both per
  sw_if_index, and ten subscribers on one S-VLAN were answered one
  every 3 s (osvbng #51). (q) above kept an intake limit and four
  pending unicast answers per circuit, with the rest folded into the
  circuit's multicast: the same sharing in a milder form, and on an
  inner-any circuit the multicast cannot be built at all.
  What the texts allow: the unicast answer to a solicitor with an
  address (DH6-361), also without a Source Link-Layer Address option
  when no cache entry exists (DH6-467); a packet to a multicast
  address sent to one Ethernet unicast address when only one
  receiver is relevant (rfc6085, DH6-468); rfc7772 5.1 recommends
  the unicast answer (DH6-469). What a host does: at most three
  solicitations, 4 s apart (DH6-471).
  What other gateways document. Nokia SR OS ESM: "Unsolicited Router
  Advertisements (RA) must explicitly be enabled on a group
  interface", the `force-mcast` option "Configures multicast router
  advertisements on this interface, either IP or MAC" and defaults to
  off, and "Neighbor discovery messages are not processed prior to
  IPoE IPv6 host authentication" (ESMv6: IPoE Dual Stack Hosts,
  advanced configuration guide 25.3); the page's own summary of its
  RA timing, that solicited RAs are throttled to one per three
  seconds, was read through a fetch tool's summary and its scope is
  not stated. Cisco IOS XR: the subscriber dynamic template's
  `ra-unicast` leaf, "Enable RA unicast Flag", and no RS or RA rate
  leaf in the module (Cisco-IOS-XR-ipv6-nd-subscriber-cfg,
  2019-04-05). Junos subscriber management: the RA is configured per
  subscriber dynamic interface and sent "in response to router
  solicitations received from hosts"; whether unicast, and any
  limit, is not stated on the pages read. VPP: `ra-send-unicast`,
  "Use the source address of the router-solicitation message if
  available", per interface, off by default. RtBrick: no RA page
  found. No page read states a limit shared by the subscribers of a
  VLAN; none states the delay.
  Decided (ADR 0089): the subscriber is the tag pair on an inner-any
  circuit and the source MAC elsewhere; every admitted solicitation
  gets its own RA at the solicitor's MAC after the delay, to its
  address or to all-nodes when it gave none; one solicitation per
  3.5 s per subscriber, which keeps the all-nodes floor per
  subscriber with no state on the main thread (DH6-472); the main
  thread's work is bounded apart from the number of RA states.
- **(r) The gateway's IPv6 addresses.** Every router interface MUST
  have a link-local address (DH6-301), the RA source; the CPE's default
  route points at it (W-3, DH6-454); R-89 lets the CP assign the UP a
  link-local /128 under the SGRP that the UP MUST answer NS for
  (DH6-286); 6.4.5's NSH metadata derives it from the port MAC. On a
  group the address must be identical on every member (fact 17).
  Recommended: the gateway link-local is the EUI-64 of the MAC the
  circuit speaks from, the group's virtual MAC on a grouped port and
  the port MAC otherwise (rfc4862 5.3 and rfc2464 4, the derivation
  TR-459 6.4.5 names), with no leaf: it is identical on every member
  by construction and needs no configuration; an operator-set
  link-local is a leaf for the day someone asks. The global gateway
  is the unnumbered loopback's IPv6 /128 (the IPv4 shape, ADR 0037
  "every gateway address of the group"), listed on the group as
  `gateway-ipv6-address` beside the IPv4 list and projected into the
  Srg entity's `gateway_ipv6_addresses`, answered for by the NA
  responder so a CPE that pings or traceroutes it gets an answer, and
  the DHCPv6 relay's link-address and source (j). DAD is not run for
  either (DupAddrDetectTransmits 0, DH6-422, DH6-423; rfc9568 6.4.3 names
  the two-routers-one-MAC case): the gateway is defended, never
  probed.
  Decided (Q10): the link-local is the EUI-64 of the virtual MAC (the
  port MAC ungrouped) with no leaf, the global gateway on the group, no
  DAD.
- **(s) The NA responder and the activation NA.** TR-459 6.2.2 has
  the UP answer an NS for a gateway in a linked SGRP from the SGRP MAC
  when the SGRP is active, else drop (DH6-292, DH6-293); rfc4861 7.2.3 and
  7.2.4 give the NS validation and the NA content (DH6-382, DH6-393 to
  DH6-396); 7.2.6 the unsolicited NA (DH6-403 to DH6-405); 7.2.8 proxy NA
  with O=0 (DH6-408). Recommended: bng_srg gains the NA responder beside
  its ARP responder: an NS whose target is one of the group's gateway
  addresses (global list plus the derived link-local), on a circuit of
  the group, hop limit 255 and the 7.1.1 checks, is answered when
  active (R=1; S=1 unicast to the solicitor when its source is
  unicast, S=0 to all-nodes when the source is unspecified, which
  defends the gateway against a CPE's DAD for it; O=1; the target
  link-layer option the virtual MAC; sourced from the targeted
  address), dropped and counted when backup, and an NS for any other
  target (a subscriber's address, a DAD for the subscriber's own
  address) is dropped: no proxy ND, the session is the neighbor entry
  and received ND never creates one (up-contract.md's corollary; DH6-366
  and DH6-390 are the SHOULDs the design deviates from, recorded with
  the reason: an unauthenticated cache is 11.1's spoofing vector). The
  activation announce (ADR 0037) gains the IPv6 entries: per
  encapsulation of the group's sessions, one unsolicited NA per
  gateway IPv6 address (the global and the link-local, 7.2.6's "a
  separate Neighbor Advertisement for each address"), R=1, S=0, O=1,
  target the gateway, target link-layer the virtual MAC, to all-nodes,
  in the same paced list at the same rate, dropped at backup and
  refused while backup; the target is the gateway's address, never the
  subscriber's (ADR 0037 point 1; rfc4862 5.4.4 would read a
  subscriber-targeted NA as a duplicate). Once per address, not
  MAX_NEIGHBOR_ADVERTISEMENT times: the address and the MAC did not
  change, only the port behind the MAC, and the frame exists for the
  access network's learning; a CPE holding the entry with the virtual
  MAC is left "unchanged" by 7.2.5 (fact 19) and one with no entry
  discards it. The RA initial burst of (o) on activation is the
  second teacher and carries the source link-layer option (DH6-375).
  rfc9131, which updates 4861 so that a router SHOULD create a STALE
  entry from an unsolicited NA for an unknown target (DH6-228), is read
  and not applied on the subscriber side (the session is the entry,
  the deviation recorded in DH6-228 and DH6-229); it changes nothing for the
  CPE, which still discards an unsolicited NA for a target it has no
  entry for (DH6-230) and updates an existing entry per 7.2.5.
  Decided (Q11): as recommended, one NA per gateway address per
  encapsulation in the paced list.
- **(t) ND hygiene at the UP.** rfc4861 11.1 says the protocol has no
  authorization mechanism; rfc8106 7.2 recommends blocking rogue RAs
  from unauthorized nodes (DH6-445); rfc6104 is in the corpus.
  Recommended: on a subscriber circuit the UP accepts from the
  subscriber side only RS, NS targeting the gateway, NA and ICMPv6
  echo to the gateway, with hop limit 255 for ND, source :: or a
  link-local or the session's bound address, and the session's MAC;
  an RA received on a subscriber circuit is dropped and counted (RA
  guard: there is no legitimate second router on the circuit and the
  6.2.7 consistency check has nothing to reconcile); redirects
  received are dropped; a subscriber's unsolicited NAs for its new
  address (rfc9131 6.1.2, up to three per address, DH6-231, DH6-233) are
  counted and dropped without a punt. These are the IPv6 twin of ADR
  0036's anti-spoof, stated here as the design's policy (rule 8a) and
  enforced in bng_ipoe's input node and bng_srg's responder. No NUD
  toward the subscriber (7.3 allows "an equivalent mechanism"; the
  session's liveness is DHCPv6's and the accounting's), as for ARP.
  Decided (Q19): as recommended.
### bng_ipoe's IPv6 half

- **(u) The session entry and the downstream.** ADR 0036 said IPv6 is
  "a second DPO node and a second arc, no reshaping". rfc8987 wants a
  route and an ingress filter per delegated prefix at the IA_PD's
  exact length, updated from each Reply's lifetimes, removed on
  Release or expiry, surviving a link-down and a relay restart
  (DH6-196 onward). Recommended: `bng_ipoe_session_t` gains the IPv6
  members (the IA_NA /128, the delegated prefix and length, the
  client's link-local learned from the Solicit for the rewrite's
  benefit only) and the API gains them beside `client_ip4`; downstream
  a `bng-ipoe-encap6` node registered as the DPO's IPv6 node does
  ip6-rewrite's duty (hop limit decrement with ICMPv6 time exceeded,
  the MTU check with ICMPv6 packet too big and no fragmentation, since
  an IPv6 router never fragments, rfc8200 5) on the /128 host route
  and on the delegated prefix route, both FIB entries in the session's
  VRF resolved by ip6-lookup straight to the session's DPO (the CPE
  is the next hop for its own delegated prefix; nothing resolves a PD
  address by ND, which bngblaster would not answer anyway); the
  rewrite is the one the IPv4 half holds (the client MAC, the local
  MAC, the tags) with ethertype 0x86dd. A session may hold IPv4, IPv6
  or both; the driver programs what the entity carries and no longer
  refuses an entity without an IPv4 address.
  Decided (Q12): as recommended.
- **(v) The upstream rule: anti-spoof by FIB source lookup.** ADR
  0036 keys the IPv4 lookup by (circuit, source /32) in a bihash. A
  CPE sources from its IA_NA address, from any address in its
  delegated prefix (WAA-7, WAA-9, DH6-460, DH6-462), and from its
  link-local for ND and DHCPv6. An exact-match bihash cannot admit a
  prefix. Two shapes: (a) a `bng-ipoe-input6` feature on ip6-unicast
  that looks the source up in the circuit's IPv6 FIB
  (`ip6_fib_table_fwding_lookup`) and admits the packet when the
  result is this plugin's DPO for a session on this circuit with the
  source MAC the session's: one lookup covers the /128 and the
  delegated prefix at whatever length each session has, with no
  second structure to keep in step, the uRPF shape VPP itself uses;
  or (b) the bihash on (circuit, /128) plus a second bihash per
  delegated length. Recommended: (a); its cost is the FIB's own (one
  hash per distinct prefix length present in the table: /128, the
  delegated length, the default) and it is measured on the perf rig
  as ADR 0036's nodes were. A link-local source (fe80::/10) is passed
  uncounted when its destination is link-local or multicast (DHCPv6
  to ff02::1:2, RS to ff02::2, NS to a solicited-node group, echo to
  the gateway's link-local) and dropped otherwise (rfc4291 2.5.6: a
  router MUST NOT forward a link-local source off the link), the twin
  of the 0.0.0.0 pass; a global source that names no session is
  dropped and counted as spoofed; a PPPoE-framed packet passes as in
  ADR 0036. Per-session IPv6 counters both ways fill the
  `SessionCounters` ipv6 fields the CP already folds (RAD-80).
  Decided (Q12): the FIB source lookup, measured on the perf rig before
  merge.
- **(w) The capability.** `bng_ipoe_capabilities_get` answers ipv6
  true; bng_srg's answers `na_responder` true and gains `ra_sender`;
  the driver advertises two new Capabilities bits, `ipv6` (the UP
  forwards, filters and counts IPv6 for its access technologies) and
  `nd_offload` (the UP sends RAs and answers NS for the gateway), only
  on those answers; the ipoe frontend gates every DHCPv6 admission on
  both bits on every member of the circuit's group, as the IPoE gate
  does (ADR 0036 point 6), and a profile with ipv6 on a circuit whose
  UP lacks either is refused by name at the Solicit. A non-VPP UP
  implements IPv6 by advertising it.
  Decided (Q13): the two bits `ipv6` and `nd_offload`, contract v0.5.
### What is not in step 6

- PPPoE's IPv6 (IPv6CP, SLAAC by an A=1 prefix over the PPP link,
  DHCPv6 in-band for IA_PD, the RA over PPPoE) is its own issue after
  step 6: the dhcpv6 engine and the RA parameters are built to be
  driven by the pppoe frontend and bng_pppoe's IPv6 node, and the
  prefix list is in the RA message for it; nothing in step 6 assumes
  the Ethernet encapsulation beyond the frame builder.
- The independent dual-stack mode (b), Reconfigure, Server Unicast
  (never sent; a client an upstream told to unicast is "A client that
  unicasts to the server behind the relay", below), IA_TA, Prefix Exclude, the cp-d relay path, Bulk and Active
  Leasequery (rfc8987 S-1, S-3), NUD toward subscribers, SLAAC-only
  session establishment (up-contract.md audit item 7, by policy), the
  CoA-driven re-addressing Reconfigure would serve.

### A client that unicasts to the server behind the relay (osvbng #661)

Sources read for this: rfc8415 18.2 (the paragraph on unicast after a
Server Unicast option), 18.4, 21.12 and 22 (the malicious server);
rfc9915 16, 19.2, 21.12 and Appendix A; Kea's dhcp6_srv.cc
`testUnicast` and std_option_defs.h at 3.0.1 and master; bng_ipoe's
bng_ipoe_input6.c and bng_pppoe_input.c at osvbng-vpp e7d511e.

What the specs say. rfc8415 let a server send the Server Unicast
option, after which the client "SHOULD unicast any Request, Renew,
Release, and Decline messages to the server", and warned that "the
server should enable the use of unicast only when relay agent options
will not be used" (18.2, 21.12). rfc9915 obsoletes the option: "The
server MUST NOT send this option. When any entity receives the Server
Unicast option, the option SHOULD be ignored" (21.12); "Servers SHOULD
NOT accept unicast traffic from clients" and "Relay agents SHOULD NOT
accept unicast messages from clients" (16); a client that still
unicasts "causes no harm and the client will eventually switch back to
sending multicast messages (such as after the lease's rebinding time
is reached or the client is rebooted)" (16).

What was there, on tests/14 at osvbng 9a2e9e43 (2026-12-14). bng_ipoe
took DHCPv6 only from ip6-local, so a session's datagram to port 547
at the server's global address was transit. A relayed client renewed
by unicast from its leased address to Kea's: the user plane routed it,
Kea 3.0.4 answered it directly (it had sent no option; Kea answers a
unicast Renew regardless), the control plane logged nothing, and at
180 s it ended the session ("lease expired, session terminated")
while the client held a lease renewed at 20 s. rfc9915's "no harm"
did not hold, because something answered. bng_pppoe and bng_l2tp
already hand every datagram to port 547 to the control plane, which
drops a unicast one (DH6-223), so the same client was treated two ways
by access protocol. DHCPv4 had the same defect in the same place and
its user plane takes every client message (DH4-46). Under PROXY the
upstream's option passed through the rewrite under our DUID, which
21.12's MUST NOT forbids of the server the proxy is.

The options, and the choice (Brandon, 2026-12-14; ADR 0042's
amendment of that date):

1. The user plane hands a session's datagram to port 547 to the
   control plane whatever its destination, and the relay drops a
   unicast one as rfc9915 16 has it. Chosen. The client's Renew is
   unanswered from T1 to T2 and its multicast Rebind is relayed; a
   unicast Release is lost and that session stays until its lease
   expires, the server holding the lease as long. No control plane
   change, and IPoE, PPPoE and L2TP agree.
2. The same punt, and the relay forwards a unicast Request, Renew,
   Release or Decline addressed to one of the circuit's servers, as
   DH4-46 does for DHCPv4. Rejected: it contradicts rfc9915's SHOULD
   NOT for a client behaviour the same RFC retires, and adds relay
   code on three frontends for it.
3. Leave the routing and tell operators not to configure the option.
   Rejected: the session is lost for any client that unicasts, whether
   or not the server sent the option.

The proxy removes the option from what it sends (21.12, DH6-160); the
relay passes the upstream's message whole (19.2) and the client that
honours the option is then unanswered by unicast, as above.

Rule 9: the rule is each session plugin's (bng_ipoe's filter here,
bng_pppoe's and bng_l2tp's in-band rule already) and the drop is the
dhcpv6 package's validation, which no frontend repeats; a non-VPP user
plane states it as "a subscriber's DHCPv6 is punted whatever its
destination". Rule 10: the filter runs on whichever member is active;
a backup member's circuit receives nothing from the subscriber; the
record of a Rebind in flight at a switchover is the relay's own
(osvbng #657).

Not covered: a client that unicasts on a PPPoE or an L2TP session in
the lab (the in-band rule and `TestRelay6ValidatesByMode` cover it),
a unicast Release's session held to its lease's end as a case, the
rule's cost at 100,000 sessions beyond the perf rig's forward path.

## What the tree holds today (read at osvbng 6f2d430, contract v0.4)

Read so the design reuses what exists and names what must change;
file and line references are at that commit.

- The contract already names IPv6 end to end and nothing reads it:
  `PUNT_PROTOCOL_DHCPV6` is programmed by the driver on a circuit or an
  uplink (entities.go:244-259, :669-694; tests/02 redeploys it
  hitlessly) and bng_punt's `bng-punt-dhcp6` node punts UDP 546 and
  547 on an enabled interface (bng_punt_dhcp6.c:65-177), the punt
  arrives at the CP as `PROTOCOL_DHCPV6` (frame.go:18-25) and no
  frontend claims it (ipoe.go:83-85). `SubscriberAddressing` carries
  `ipv6_address`, `delegated_prefix` and `ipv6_next_hop`
  (session.proto:88-100), none filled by the pipeline (pipeline.go:
  1016-1020) and none read by the driver, which refuses an entity
  without an IPv4 address (entities.go:772-774, pppoe.go:75-77). The
  Srg carries `gateway_ipv6_addresses` (srg.proto:65) that no
  reconciler fills (access.go:428; no `gateway-ipv6-address` leaf in
  osvbng-access.yang) and the driver refuses (srg.go:103-105).
  `Ipv6RaProfile` (interfaces.proto:90-100: id, name, managed_flag,
  other_flag, interval, router lifetime, suppress; no RDNSS, MTU or
  prefix) and `MulticastRoute` are referenced by nothing but
  internal/contract/key.go: dead under ADR 0027. `SessionCounters` has
  both families (reports.proto:23-32) and the CP folds both
  (accounting.go:250-292); the VPP driver fills IPv4 only
  (stats.go:55, :70). `Capabilities` has no ipv6, dhcpv6 or ND flag
  (capability.proto:65-104); the plugin answers carry IPv6 booleans
  the driver drops (driver.go:445-456). The journal `Lease` is one
  address with a dotted netmask (journal.proto:80-117): no prefix
  length, delegated prefix, IAID, DUID, preferred lifetime or server
  DUID; `SessionContext` has `ipv4_address` and no dhcpv6 evidence
  arm (journal.proto:201-209).
- The user plane: the routed inject refuses a non-IPv4 payload
  (driver.go:616-618) and bng_punt's routed egress resolves
  `FIB_PROTOCOL_IP4` and hands to `ip4-lookup` only
  (bng_punt_egress.c:115, :298); `buildEthernet` maps the IPv4
  broadcast to a link address and nothing for IPv6 multicast
  (frame.go:150-155); bng_punt has no ICMPv6 node and no plugin has an
  RA, NS or NA node; bng_punt has no ip6 twin of
  `bng_punt_dhcp_bcast_route` (bng_punt.c:178-215), so whether a
  Solicit to ff02::1:2 on an unnumbered sub-interface reaches
  ip6-local and the UDP demux is untested (v0 installed an ff02::1:2
  mroute with a local path per table, pkg/southbound/vpp/ipv6.go:73-
  123). bng_srg's gateways and announce entry are `ip4_address_t`
  (bng_srg.h:55-77), `gateway_add_del` and `announce` return
  UNIMPLEMENTED on IPv6 (bng_srg_api.c:80-83, :110-119), `na_responder`
  is false and `na_sent` never moves; the virtual MAC is a secondary
  hardware address per port (bng_srg.c:151-188) and nothing joins the
  solicited-node multicast MAC of a gateway address. bng_ipoe's
  session is `client_ip4` with a bihash on (sw_if_index, ip4), a
  DPO_PROTO_IP4 node and an ip4-unicast feature only (bng_ipoe.h:52-
  62, :125; bng_ipoe.c:87-88, :260); IPv6 from a subscriber is
  neither filtered nor counted. bng_pppoe drops PPP protocol 0x0057
  with a counter (bng_pppoe_input.c:325-327). The circuit's unnumbered
  borrow already binds the circuit to the lender's ip6 table
  (entities.go:353-364), and the loopback's `ipv6_addresses` are
  programmed (entities.go:635-637) and mirrored to the kernel by
  lcp-sync; the FRR driver already renders an IPv6 SrgPrefix
  (render.go:421-423, :530-550, driver.go:273-300), which nothing
  projects (access.go:369 reads Ipv4Pool only).
- The control plane: the ipoe frontend's HandleFrame branches on the
  core_interface arrival then parses DHCPv4 (ipoe.go:120-262);
  `Delivery` reads the loopback's ipv4-address only (delivery.go:62-
  67, :157-158) and `Servers` with To4 (:180); the relay transaction
  is keyed giaddr:chaddr:xid (transactions.go:31-68); the subscriber
  key is the circuit plus the DHCPv4 client identity (pipeline.go:
  1413-1434); `Binding`, `Grant` and `AddressRequest` hold one net.IP
  and a net.IPMask (pipeline.go:124-184) and the Allocator is one
  binding per key (:201-209); the ipam allocator does uint32
  arithmetic and refuses a non-IPv4 Grant (allocator.go:63, :95-101,
  :194); osvbng-ipam has ipv4-pool only (osvbng-ipam.yang:162-197);
  `AuthResult` has IPv4Address, IPv4Pool, IPv4Netmask (pipeline.go:
  270-295) and the RADIUS reader skips rfc3162, rfc4818 and rfc6911
  (accept.go:38-45); the local user has ipv4 leaves only
  (osvbng-aaa.yang:102-123); osvbng-ipoe.yang has no ipv6 or ra container
  and the session state tree has ipv4-address only
  (osvbng-subscriber-management.yang:179-182); netinst sets DHCPV4 on
  relaying uplinks (netinst.go:343-345); `dhcpv4.Datagram` builds an
  IPv4 header with UDP checksum 0 (dhcpv4.go:601-617), where IPv6
  needs the pseudo-header checksum (rfc8200 8.1). The arch test
  `TestPipelineCoreNamesNoProtocol` forbids dhcp, pppoe, relay, proxy
  and l2tp in the core; ipv6 and prefix are not protocol names.
- The lab: every bngblaster config sets `dhcpv6.enable false` and
  `ipoe.ipv6 false`; the scripted client (tests/lib/dhcp-client.py)
  is DHCPv4 over raw sockets; the Kea image installs kea-dhcp4 only
  (tests/kea/Dockerfile:18); the FRR core and every CP config run
  IPv4 unicast only with no IPv6 address on any link; the unit frame
  harness builds IPv4 only (ipoe_test.go:31-140).
- The design docs: up-contract.md audit item 7 and its corollary
  (ARP and ND never punted, the UP answers NS/NA and RS "via the
  offloaded RA profile" when a session exists and the group is active,
  received ND never creates a binding, SLAAC-only establishment
  unsupported by policy); design/dhcpv4-relay-and-proxy.md promises
  DHCPv6 the same arrival, target and Grant with DHCPV6 beside DHCPV4
  on the uplink; research/radius.md defers RAD-71 to RAD-74 to this
  step and names the AuthResult fields; research/transport-
  composition-and-srg.md SRG-3 and SRG-9 are marked done on the ARP
  responder alone and gain their IPv6 half here; ADR 0037 point 1
  states the NA rule.

## v0 behavior and audited defects

Audited at osvbng commit `bbcf9e00` (fix(cgnat): serialize activate and
release per subscriber key) with the osvbng-vpp submodule at `9c689fa`.
All paths below are relative to the osvbng checkout unless prefixed
`vpp/`, which is the osvbng-vpp submodule. Line numbers are at those
commits.

### What v0 did

#### DHCPv6 codec and server (local provider)

- Codec: `pkg/dhcp6/message.go`. Hand-written binary parser (gopacket
  was replaced in #216). One `IA_NA` and one `IA_PD` per message, last
  one wins (135-138); one `IAADDR` per `IA_NA` and one `IAPREFIX` per
  `IA_PD` (183-187, 210-215). Parsed options: 1, 2, 3, 5, 9, 13, 14,
  18, 23, 25, 26, 37, 79 (31-46). No ORO, Elapsed Time, Preference,
  Reconfigure Accept, SOL_MAX_RT or DNS search list parsing. Remote-Id
  parsing strips the 4 byte enterprise number (143-148). Relay-forward
  unwrap recurses to the innermost envelope and returns only that
  envelope's context (234-270). Serializer `pkg/dhcp6/serialize.go`
  writes Client-ID, Server-ID, one IA_NA with one IAADDR, one IA_PD
  with one IAPREFIX, option 23 DNS, one Status Code and arbitrary
  extras (12-35, 31-88); option 24 (domain list) is never written
  although `OptDomainList` is declared and `dns.domain_list` is
  documented (docs/configuration/dhcpv6.md:11).
- Provider interface: `pkg/dhcp6/provider.go:14-36`. `HandlePacket`
  takes a `Packet` carrying `SessionID`, `MAC`, VLANs, `DUID`, `Raw`,
  the AAA-resolved `ResolvedDHCPv6`, `SwIfIndex`, the VPP interface
  name `Interface`, `PeerAddr` (the client link-local), the IPv6
  profile, `LocalMAC` and `RelayInfo` (22-36). `ReleaseLease(duid)`.
  Three registered providers: local, relay, proxy
  (`pkg/dhcp6/registry.go`, `plugins/dhcp6/all`).
- Server DUID: `plugins/dhcp6/local/provider.go:130-137`
  `generateServerDUID` builds a DUID-LLT (type 1, hw type 1) from
  `time.Now().Unix()` and the fixed bytes `00:16:3e:aa:bb:cc`. It lives
  in `Provider.serverDUID` (31) and nowhere else: regenerated on every
  process start, not persisted, not shared between SRG members.
- Pools: IA_NA pools (`network`, `range_start`, `range_end`,
  `gateway`, lifetimes) and PD pools (`network`, `prefix_length`,
  lifetimes) from every `ipv6-profiles.<name>` plus the global
  `dhcpv6.iana-pools` and `dhcpv6.pd-pools` (93-118). Defaults
  preferred 3600, valid 7200, PD length 64 (154-159, 181-189).
  `IANAPool.Gateway` is parsed and never read.
- Allocation: two paths. With `pkt.Resolved` (the IPoE component always
  resolves in server mode, `internal/ipoe/dhcpv6.go:559-563`) the
  address and prefix come from the AAA/allocator context
  (`pkg/dhcp/resolve.go:111-190`): `ResolveV6` allocates an IA_NA
  address AND a PD prefix from the profile (or the RADIUS pool
  override, or reserves a RADIUS-supplied address/prefix) on the first
  call, regardless of which IAs the client asked for; the provider then
  only reserves them in its own maps (`reserveIANA` 798-819,
  `reservePD` 821-842) and answers the IAs the message carries
  (718-743). Without `Resolved`, `allocateIANAAddress` scans the range
  linearly from `RangeStart` on every allocation (547-569) and
  `allocatePDPrefix` walks a `nextPrefix` cursor (571-611).
- Lease state: `ianaLeases` and `pdLeases` keyed by DUID bytes only,
  plus reverse maps by address and prefix (32-37); one `sync.RWMutex`
  over all of it (38). `ExpireTime` is written (560, 593, 814, 837) and
  never read; there is no sweeper. Release comes only from a client
  Release/Decline or `ReleaseLease` (500-521).
- Message handling (`HandlePacket` 195-225): Solicit, Request, Renew,
  Rebind, Release, Decline. Renew and Rebind are literal aliases of
  Request (437-443). Confirm, Information-request, Reconfigure and
  Leasequery return an error and nothing is sent (215-216; documented
  at docs/architecture/DHCPV6_LDRA.md:58). Rapid Commit is parsed
  (`message.go:151-152`) and never acted on: a Solicit always gets an
  Advertise. Server Identifier in Request/Renew/Release is never
  compared with the server's DUID. Request for an unknown DUID returns
  a Reply with Client-ID, Server-ID and DNS and no IA and no status
  (379-435). Release and Decline both free the lease back to the pool
  and reply with a top-level Status Code Success (445-498). Allocation
  failure returns a Go error and no Advertise (345-349, 361-365); the
  `StatusNoAddrsAvail` and `StatusNoPrefixAvail` constants (24-27)
  have no users.
- T1/T2 and lifetimes: T1 = preferred / 2, T2 = preferred * 0.8 per IA
  (630-631, 643-644), from the pool's or the resolved preferred time.
  Lifetimes are the pool's or `ipv6-profiles.<n>.dhcpv6.preferred-time
  / valid-time` (resolve.go:157-186). No check that preferred <= valid
  anywhere in config validation. DNS is `Resolved.DNS` or the global
  `dhcpv6.dns_servers` (657-666); per-pool `dhcpv6-options` extras are
  appended (668-673).
- Relay wrapping of the reply: when the request arrived through an
  LDRA the local provider wraps its Advertise/Reply with
  `relay.BuildRelayReply` (218-222).

#### Relay

- `plugins/dhcp6/relay/provider.go`. Forwards Solicit, Request, Renew,
  Rebind, Release, Decline and Information-request (64); anything else
  is an error. Relay-forward is built by `pkg/dhcp/relay/v6relay.go:38-98`:
  hop-count 0 (88), link-address = the profile's configured
  `link-address` string or `::` (77-80), peer-address = the frame's
  IPv6 source as recorded on the session (82-85, `PeerAddr` is
  `sess.ClientLinkLocal`), then options 18 Interface-Id (default format
  `{interface}:{svlan}:{cvlan}`, 93-97, where `{interface}` is the VPP
  access interface name), 37 Remote-Id with the configured enterprise
  number (99-102, `EnterpriseNumber` defaults to 0 and is not
  validated, `pkg/config/ip/profiles.go:158`), 38 Subscriber-Id
  (104-106), and the Relay-Message last. Option 79 is never inserted.
  The `pkt.Raw[0] == RelayForward` branches that would increment the
  hop count (110-112, 117-118) are unreachable: the IPoE component
  unwraps the LDRA envelope before calling any provider
  (`internal/ipoe/dhcpv6.go:127-137`, `558-578` passes `msg.Raw`, the
  inner message).
- Socket: `pkg/dhcp/relay/client.go` and `socket_groups.go`. One UDP
  socket per (family, VRF, source IP) bound on port 547 on the CP's
  Linux host (`server.go:23-26`, `socket_groups.go:27-28`,
  `pkg/netbind/netbind.go:80-100`), source address the configured
  `EndpointBinding.SourceIP` or whatever the kernel picks. Replies are
  matched on (transaction id, peer-address) (`client.go:43-46`,
  `179-183`, `socket_groups.go:161-195`), one outstanding request per
  key, with per-server timeout, dead time and priority failover
  (194-234). The Relay-reply is unwrapped and the inner message
  returned bare (141-153); the relay provider never re-wraps for an
  LDRA.

#### Proxy

- `plugins/dhcp6/proxy/provider.go`. Forwards Solicit, Request, Renew,
  Rebind, Release (103); Decline and Information-request are errors.
  Same Relay-forward construction as the relay (120-161). Binding key
  is the client DUID bytes (`bindings.Set(string(pkt.DUID), ...)`,
  189-203) in a 16-shard map (`binding.go:12-30`). On Solicit it stores
  the upstream server DUID only; on Request it stores the server DUID,
  "server" lifetimes taken from the profile's `preferred-time /
  valid-time` config, not from the upstream Reply, and the client
  lifetimes (193-203). On Request/Renew/Rebind it rewrites the client's
  Server Identifier to the stored upstream DUID (155-159), forwards,
  then rewrites the Reply's Server Identifier to its own DUID (205) and
  all IA T1/T2 and IAADDR/IAPREFIX lifetimes to the configured client
  values (206, `v6rewrite.go:23-78`: T1 = pref/2, T2 = pref*4/5,
  default 300/300). Every Renew and Rebind is forwarded upstream;
  `UpstreamT1Elapsed` and `UpdateLastRenew` (`binding.go:24-26`,
  `124-132`) have no callers. The proxy's own DUID is a DUID-LLT built
  per `LocalMAC` (the SRG virtual MAC or the access interface MAC) at
  first use with a correct 2000 epoch, kept in process memory
  (49-72). Release is forwarded and the binding deleted; the client
  gets no Reply (218-271). A sweeper deletes bindings older than
  2 x ServerValid since bind (`binding.go:54-82`); bindings created by
  a Solicit have ServerValid 0 and are never swept (73-75).

#### LDRA termination

- `internal/ipoe/dhcpv6.go:127-137`: a Relay-forward from the access
  side is unwrapped with `dhcp6.UnwrapRelay` (innermost envelope
  only), gated by the per-group `dhcpv6.allow-relay-forward`
  (`resolve.go:274-280`) and dispatched as the inner message with the
  `RelayInfo` attached. The LDRA's Interface-Id and Remote-Id are used
  as the AAA circuit-id and remote-id when the frame carried none
  (245-252). Hop-count, link-address (should be `::`) and Interface-Id
  presence are not validated. The local provider echoes hop-count,
  link-address, peer-address and Interface-Id verbatim in the
  Relay-reply (`v6relay.go:104-144`); Remote-Id is not echoed because
  the parser dropped its enterprise number (100-103). The Relay-reply
  is sent to UDP 547 (the fix in #424) at the frame's source MAC with
  the session's recorded link-local as destination (728-779). Design
  note: docs/architecture/DHCPV6_LDRA.md.

#### Router Advertisements

- Built in Go, `internal/ra/ra.go`, sent from the IPoE component
  `internal/ipoe/nd_ra.go`. Two triggers: a punted RS is answered at
  once (67-119, 352-391) for any RS whose S-VLAN maps to a v6-enabled
  group, with no session or AAA check; and a periodic emitter walks a
  hashed bucket wheel of sessions (one bucket per second, 122-315)
  and sends a per-session RA when `nextRADue` has passed, only for
  sessions with `IPv6Bound` (243), only while the SRG is active
  (247-250). Refresh = min(MaxInterval, RouterLifetime/3) floored at
  MinInterval (`ra.go:126-152`).
- Addressing: source MAC = SRG virtual MAC when the group is in an
  SRG, else the parent physical MAC walked up the sup chain
  (`session.go:338-368`); source IPv6 = EUI-64 link-local of that MAC
  (`ra.go:35-51`); RS replies go unicast to the RS source (multicast
  `ff02::1` when the RS source was `::`, 371-374); periodic RAs go
  unicast to the client's link-local and MAC when `unicast` (default
  true) and the link-local is known, else `ff02::1` (289-296).
- Content (`ra.go:157-253`): M and O from config, defaults both true
  (56-62); Cur Hop Limit 64 (221); Router Lifetime default 1800,
  clamped to 9000 (215-218); Reachable and Retrans 0; Source
  Link-Layer option on IPoE (167-172); one Prefix Information option
  per IA_NA pool of the group's profile with L=1, A=0 and the pool's
  preferred/valid lifetimes (defaults 604800/2592000) (174-213), or
  with both lifetimes 0 when `on_link` is false (the default, 193-199).
  No RDNSS, DNSSL or MTU option. Per-group overrides under
  `subscriber-groups.<g>.ipv6.ra` (`pkg/config/subscriber/group.go:165-173`);
  the documented profile-level `ipv6-profiles.<n>.ra`
  (`pkg/config/ip/profiles.go:272`) is never read.
- Cessation: a single RA with Router Lifetime 0 is multicast only when
  the group's v6 profile is removed while sessions are advertising
  (253-263, 321-350). Nothing is sent on session end, lease expiry or
  SRG switchover; a backup member simply stops.
- VPP's own RA: `ConfigureIPv6RA` (`pkg/southbound/vpp/ipv6.go:126-180`)
  programs `sw_interface_ip6nd_ra_config` with Suppress 0 for core
  interfaces that configure `ipv6.ra`; access sub-interfaces get ip6
  enabled by autoconfig and VPP's native RA timer runs on them
  unsuppressed with the physical MAC and on the standby (recorded in
  v0's own ADR 0010 context, `context/decisions/0010-...md:23-26`, and
  `context/todo.md:135-141`).

#### ND, NS and NA

- Punt: `vpp/plugins/osvbng_punt/osvbng_punt_ipv6_nd.c` registers the
  node for ICMPv6 RS and NS (222-224) and punts both when the RX
  `sw_if_index` is in the enabled table (110-137); otherwise the packet
  passes through to `icmp6-router-solicitation` or
  `icmp6-neighbor-solicitation` by type (139-154, 200-204). There is
  no sup walk, unlike the DHCPv6 node (`osvbng_punt_dhcp6.c:93-107`),
  and `osvbng_ipoe_input.c:210` rewrites RX to the per-session
  interface for classified session traffic.
- Go responder (`nd_ra.go:420-492`): answers an NS only when the target
  equals the EUI-64 link-local of the local MAC (466-473); any other
  target (including the group's global gateway address on the
  loopback) is dropped without a counter. NA carries R and O, plus S
  when solicited, Target Link-Layer option = local MAC, hop limit 255
  (485-491, 536-598); a DAD-style NS from `::` is answered to
  `ff02::1` without S (479-483). The CP runs no DAD of its own.
- Unsolicited NA: on daemon restore one multicast NA per session for
  the gateway link-local with R and O (`sendRestoreNA` 502-534, called
  from `restore.go:112`). On SRG activation the HA manager sends a
  batched GARP/NA through the SRG plugin
  (`pkg/ha/manager.go:761-795`): for each active session with an IA_NA
  address the entry's IP is the subscriber's address (787-790) and the
  plugin builds an NA whose target is that address from the virtual
  MAC's link-local (`vpp/plugins/osvbng_srg/osvbng_srg_garp.c:144-165`).
  Sessions with a PD only get no announcement.

#### VPP punt and IPv6 southbound

- DHCPv6 punt (`osvbng_punt_dhcp6.c`): `udp_register_dst_port` for 546
  and 547 (IPv6) on first enable (184-186); per packet a hash lookup on
  RX `sw_if_index`, then on its sup (93-107); the buffer is rewound to
  the Ethernet header and copied to the shared punt ring (109-122). VPP
  only delivers these locally because `EnableDHCPv6Multicast` installs
  an `ff02::1:2/128` mroute with local path per table
  (`pkg/southbound/vpp/ipv6.go:73-123`).
- Southbound IPv6 interface (`pkg/southbound/ipv6.go:3-12`):
  `EnableIPv6`, `DisableIPv6`, `DumpIPv6Enabled`, `ConfigureIPv6RA`,
  `DumpIPv6RA`, `EnableDHCPv6Multicast`, all by interface name. Per
  session (`pkg/southbound/sessions.go:29-30`,
  `pkg/southbound/vpp/sessions_ipoe.go:178-268`):
  `IPoESetSessionIPv6(swIfIndex, addr)` installs a /128 attached to
  the session interface in the session's ip6 FIB
  (`vpp/plugins/osvbng_ipoe/osvbng_ipoe.c:402-453`);
  `IPoESetDelegatedPrefix(swIfIndex, prefix, nextHop)` installs the
  delegated prefix as an attached route on the session interface; the
  `next_hop` (the IA_NA address or `::`, `internal/ipoe/dhcpv6.go:657-661`)
  is stored in the session struct and never used in the FIB path
  (459-515). No ip6 neighbour entry, no per-session link-local and no
  per-session RA config are programmed. Both are withdrawn on Release
  (`dhcpv6.go:484-498`) and on session delete (`osvbng_ipoe.c:234-237`).
  Everything crosses the southbound as `sw_if_index`.

#### Session model and dual-stack modes

- One `SessionState` (`internal/ipoe/session.go:21-70`) carries both
  families: `IPv4`, `LeaseTime`, `BoundAt`; `IPv6Address`,
  `IPv6Prefix`, `ClientLinkLocal`, `DHCPv6DUID`, `DHCPv6XID`,
  `IPv6LeaseTime`, `IPv6BoundAt`, `IPv6Bound`, pending v6 bindings and
  raw pending Solicit/Request frames (replayed after AAA, `pending.go`).
  `IPv6LeaseTime` is the IA_NA valid lifetime only (`dhcpv6.go:610-613,
  625`).
- Mode per subscriber group, `session-mode: unified | independent`,
  default unified (`pkg/config/subscriber/group.go:33-44, 153-159`).
  Unified: one session keyed `ipoe:<mac>:<svlan>:<cvlan>` for both
  families (`session.go:388-402`); the first family triggers AAA, the
  second finds the approved session and goes straight to its provider
  (`dhcpv6.go:254-266`); the DHCPv6 Reply publishes the session as
  active only once v4 is also bound (689-692); releasing one family
  keeps the session while the other is bound (418-430,
  `dhcpv4.go:686-704`) and in unified mode the v6 release publishes no
  lifecycle event (530-553). Independent: two sessions keyed
  `ipoe-v4:` and `ipoe-v6:`, each with its own AAA request and
  lifecycle (same functions, mode check inverted).
- Lease reaper (`session.go:224-336`, every 5 min) deletes a session
  only when every bound family is past lease plus grace; it releases
  the allocator IANA/PD but calls `ReleaseLease` only on the DHCPv4
  providers (304-306). Restore on daemon restart drops a session when
  either family is expired (`restore.go:169-189`).
- Family disabled (suite 35): a group with no `ipv6-profile` drops
  Solicit/Request/RS/NS for v6 at ingress with a counter
  (`dhcpv6.go:174-199`, `365-370`, `nd_ra.go:102-105, 438-441`,
  `resolve.go:137-155`, `telemetry.go:43-44`); once AAA has resolved,
  the session's `AllocCtx.IPv6ProfileName` is authoritative for DHCPv6
  but the RS/NS gates still consult the group.
- Session cache and HA: the checkpoint carries IPv6 address, prefix,
  lease time, bound-at and DUID (`restore.go:427-441`), so a
  switchover restores routes; the server's lease table, the proxy's
  bindings and both DUIDs are process memory.

#### RADIUS IPv6 attributes

`plugins/auth/radius/defaults.go:77-90`: Framed-IPv6-Prefix (97) as
`ipv6_wan_prefix` (used only in accounting, `accounting.go:92`),
Framed-IPv6-Pool (100) as `iana_pool`, Delegated-IPv6-Prefix (123) as
`ipv6_prefix`, Framed-IPv6-Address (168) as `ipv6_address`,
Delegated-IPv6-Prefix-Pool (171) as `pd_pool`. The pools override the
profile pool and the address/prefix are reserved as given
(`pkg/dhcp/resolve.go:111-148`). Not decoded: DNS-Server-IPv6-Address
(169), Framed-Interface-Id (96), Stateful-IPv6-Address-Pool (172);
IPv6 DNS comes only from config. Accounting never sends
Framed-IPv6-Address (v0 `context/todo.md:153-155`).

#### PPPoE in-band variant (shape only)

`internal/pppoe/ra.go` and `internal/pppoe/dhcpv6.go` reuse
`internal/ra` and the same three providers over PPP (protocol 0x0057),
with a bounded worker pool instead of a goroutine per packet
(`dhcpv6.go:54-65`), no Source Link-Layer option in RAs and no Target
Link-Layer option in NAs, and periodic RAs gated on IPv6CP open
instead of a DHCPv6 bind (`ra.go:204-236`). It pre-allocates an IA_NA
address per PPPoE session at open (v0 `context/todo.md:113-130`).

### Audited defects

Each item: what v0 does, why it is wrong, where. "Parity plan" means
`context/design/v0-parity-plan.md` in osvbng; "v0 todo 15" means v0's own
IPv6 audit at `osvbng/context/todo.md:131-167`.

Server

- D6-1 The server DUID is a DUID-LLT built from `time.Now().Unix()` and a
  fixed fake MAC at every process start, held only in memory
  (`plugins/dhcp6/local/provider.go:130-137`). rfc8415 11 requires one
  stable DUID per server across restarts and 11.2 counts the time field
  from 2000-01-01, not the Unix epoch; a restart or an SRG switchover
  changes the server identity under every bound client. Not in the
  parity plan.
- D6-2 Server Identifier is never compared in Request, Renew or Release
  (`provider.go:379-435, 445-481`). rfc8415 18.3.2, 18.3.4 and 18.3.7
  discard a message whose Server Identifier is another server's; v0
  answers messages addressed to any server on the link.
- D6-3 Renew and Rebind are aliases of Request (437-443). rfc8415 18.3.4
  and 18.3.5 require a Reply carrying the IA with Status Code NoBinding
  when the server has no binding and fresh T1/T2 and lifetimes when it
  has; v0 returns a Reply with no IA and no status for an unknown DUID
  (426) and the client cannot tell a dead server from a lost binding.
- D6-4 Confirm and Information-request produce no reply at all
  (`provider.go:215-216`, dropped earlier at
  `internal/ipoe/dhcpv6.go:149-158`). rfc8415 18.3.3 requires a Reply
  with Success or NotOnLink and 18.3.6 a Reply with configuration and
  no IAs; the RA advertises O=1 which invites Information-request.
  Parity plan 197-198; v0 todo 15.
- D6-5 Decline is handled as Release and the address goes back to the
  pool (496-498). rfc8415 18.3.8 requires the server to mark a declined
  address as not available; v0 re-leases a duplicate address at once.
  Not in the parity plan.
- D6-6 On allocation failure the handler returns a Go error and sends
  nothing (345-349, 361-365). rfc8415 18.3.9 requires an Advertise with
  an IA_NA carrying NoAddrsAvail or an IA_PD carrying NoPrefixAvail;
  the constants exist (24-27) and are unused.
- D6-7 Bindings are keyed by DUID alone, and the codec keeps one IA_NA,
  one IA_PD, one IAADDR and one IAPREFIX per message
  (`provider.go:32-37, 562, 595`; `pkg/dhcp6/message.go:135-138,
  183-187, 210-215`). rfc8415 12 identifies a binding by (DUID, IA
  type, IAID); a client with two IAIDs or two addresses per IA silently
  loses all but the last.
- D6-8 Leases never expire in the provider: `ExpireTime` is written and
  never read, there is no sweeper, and the session reaper calls
  `ReleaseLease` only on DHCPv4 providers (`provider.go:560, 593, 814,
  837`; `internal/ipoe/session.go:304-306`). A lease outlives its valid
  lifetime until the client releases it, so the DUID-keyed maps grow
  without bound.
- D6-9 Request mutates `lease.ExpireTime` while holding only the read
  lock (`provider.go:393-394, 402, 417`). It is a data race under
  concurrent Solicits.
- D6-10 The PD cursor allocator reports exhaustion on the first wrap even
  when freed prefixes exist, because `ones == poolSize` is always true
  (571-611, 672-683 as read), and IA_NA allocation is a linear scan of
  the range per Solicit (547-569). Freed prefixes are never reused and
  allocation cost grows with pool size.
- D6-11 `ResolveV6` allocates an IA_NA address and a PD prefix for every
  session at first contact, whatever IAs the Solicit carries
  (`pkg/dhcp/resolve.go:115-144` from `internal/ipoe/dhcpv6.go:559-563`).
  rfc8415 18.3.1 answers the IAs in the message; a PD-only CPE burns an
  address until the session ends. v0 todo 14 records the PPPoE twin.
- D6-12 Rapid Commit is parsed and ignored (`message.go:151-152`, no
  reader). rfc8415 18.3.1 lets a server answer a Rapid Commit Solicit
  with a Reply; v0 has no way to enable the two-message exchange.
- D6-13 No validation that preferred <= valid in pools or profiles, and
  `IANAPool.Gateway` is parsed and unused (`pkg/config/ip/profiles.go`,
  no check found; `provider.go:139-162`). rfc8415 21.6 and rfc4862
  5.5.3 treat preferred greater than valid as invalid; the doc says
  "must be >= preferred" (docs/configuration/ipv6-profiles.md:74) and
  nothing enforces it.
- D6-14 Any Reply is treated as a bind: `handleDHCPv6Reply` sets
  `IPv6Bound` and publishes the session active even when the Reply has
  no IA (a NoAddrsAvail from an upstream server, or the Reply to a
  Release) (`internal/ipoe/dhcpv6.go:597-600, 622-630, 694-725`).
  Status Code is never read in `internal/ipoe`.
- D6-15 `IPv6LeaseTime` is the IA_NA valid lifetime only (610-613, 625);
  a PD-only session has lifetime 0, is never reaped
  (`session.go:228`) and never expires on restore (`restore.go:181,
  244`). The PD valid lifetime (rfc8415 21.22) is not tracked.
- D6-16 The session key is MAC plus VLANs and the DUID is overwritten on
  every Solicit (`session.go:396-402`; `dhcpv6.go:228`). A new DUID on
  the same MAC inherits the old binding unnoticed, and the 3-byte
  transaction id index is global across sessions (243, 382).
- D6-17 One goroutine per punted DHCPv6 packet, three parses per packet,
  and a process-wide RWMutex over the lease table on every message
  (`dhcpv6.go:87`; `provider.go:38`; v0 todo 11). A Solicit storm
  becomes a goroutine storm in the CP.

Relay

- D6-18 Relay-forward link-address is a per-profile constant from config,
  default `::` (`plugins/dhcp6/relay/provider.go:77-80`). rfc8415
  19.1.1 requires a global address of the link the client is on (`::`
  only when none exists) and TR-459 A.5.2 has the relay speak for the
  UP's subscriber-facing interface; every group sharing a profile
  presents the same subnet to the server. Parity plan 210-213 fixes the
  v4 twin (giaddr) but not this.
- D6-19 The relay socket is the CP's own Linux UDP port 547 with the CP's
  source address (`pkg/dhcp/relay/server.go:23-26`,
  `socket_groups.go:27-28`, `pkg/netbind/netbind.go:80-100`), and
  replies are matched on (transaction id, peer-address) only
  (`client.go:43-46, 179-183`). Relay traffic never transits the UP, so
  the server sees the CP's address, and a server-initiated Reconfigure
  has no path to the client. Parity plan 210-213 (ADR 0039 routes the
  v4 relay through the UP).
- D6-20 An LDRA Relay-forward is unwrapped before the provider sees it
  and the relay builds a fresh hop-0 envelope around the inner message,
  dropping the LDRA's Interface-Id, Remote-Id and hop count; the
  nested-relay branches are dead (`internal/ipoe/dhcpv6.go:127-137,
  558-578`; `relay/provider.go:108-121`). rfc8415 19.1.2 requires a
  relay that receives a Relay-forward to encapsulate it whole,
  increment hop-count and discard at HOP_COUNT_LIMIT (8, section 7.6);
  v0 never checks the hop count.
- D6-21 In relay and proxy mode the reply to an LDRA is sent bare to UDP
  546; only the local provider wraps a Relay-reply
  (`relay/provider.go:146-153`; `proxy/provider.go:208-215`;
  `local/provider.go:218-222`; `dhcpv6.go:751-754`). rfc6221 6.2 has
  the LDRA forward only Relay-Reply and silently discard everything
  else, so LDRA plus relay or proxy cannot work. Not in the parity plan.
- D6-22 The default Interface-Id is `<vpp interface name>:<svlan>:<cvlan>`
  and the packet carries `SwIfIndex` (`relay/provider.go:93-97, 158-165`;
  `pkg/dhcp6/provider.go:30-31`). Both are node-local handles that
  change when a subscriber moves UP (osvbng rule 5); the server keys
  policy on them.
- D6-23 Remote-Id is emitted with enterprise number 0 unless configured,
  with no validation (`relay/provider.go:99-102`;
  `pkg/config/ip/profiles.go:158`), and option 79 is never inserted
  (`v6relay.go:27-35`). rfc4649 requires the vendor's registered
  Enterprise Number; rfc6939 lets the first-hop relay add the client
  link-layer address, which is exactly what a BNG knows and the
  server needs for MAC-keyed reservations.
- D6-24 Relay forwards Information-request and Decline, proxy rejects
  both (`relay/provider.go:64`; `proxy/provider.go:103`). One frontend
  behaving two ways by mode; v0 todo 15.

Proxy

- D6-25 The proxy's server DUID is generated per gateway MAC at first use
  and lost on restart (`proxy/provider.go:49-72, 205`). After a restart
  the client's Renew carries a Server Identifier the proxy no longer
  owns; with no binding (156) it is forwarded with that unknown DUID
  and the upstream server discards it (rfc8415 18.3.4), so every
  subscriber falls back to Rebind or re-Solicit.
- D6-26 Documented local renewal until upstream T1
  (docs/configuration/ipv6-profiles.md:172-179) is not implemented:
  every Renew and Rebind goes upstream, `UpstreamT1Elapsed` and
  `UpdateLastRenew` have no callers, and the "server" lifetimes stored
  are the profile's config, not the upstream Reply's
  (`proxy/provider.go:103-104, 155-177, 193-203`; `binding.go:24-26,
  124-132`). The feature the mode exists for is absent.
- D6-27 Client lifetimes are rewritten unconditionally to config values
  (default 300/300) with no check against the upstream lease, and the
  upstream Status Code is not inspected before rewriting or storing a
  binding (`proxy/provider.go:187-206`; `v6rewrite.go:23-78`). A
  client can be told a lease longer than the one the proxy holds, and a
  NoAddrsAvail Advertise creates a binding.
- D6-28 The proxy sends no Reply to a client Release and sweeps bindings
  2 x ServerValid after bind regardless of renewals, never sweeping
  Solicit-only bindings (`proxy/provider.go:218-271`;
  `binding.go:54-82`). rfc8415 18.3.7 requires a Reply with Success;
  the binding table leaks.

LDRA termination

- D6-29 Only the innermost relay context survives unwrap, so a chain of
  relays flattens to one hop on the reply, and the inbound
  Relay-forward is accepted without checking hop-count, that
  link-address is `::` or that Interface-Id is present
  (`pkg/dhcp6/message.go:234-270`; `internal/ipoe/dhcpv6.go:127-137`).
  rfc6221 6.1 makes link-address `::` and Interface-Id mandatory and
  rfc8415 19.3 echoes every envelope; documented as unsupported at
  docs/architecture/DHCPV6_LDRA.md:57.

Router Advertisements

- D6-30 Any RS from a v6-enabled S-VLAN gets an RA with prefix and
  default route before any session or AAA exists (`nd_ra.go:67-119`),
  while the periodic RA serves only sessions with a DHCPv6 bind (243).
  Unauthenticated hosts are told a router; a host that waits for an
  unsolicited RA before soliciting is served only by VPP's native RA
  (D6-31). v0 todo 15 first bullet.
- D6-31 VPP's native RA runs unsuppressed on every ip6-enabled access
  sub-interface with the physical MAC and on the standby member
  (`pkg/southbound/vpp/ipv6.go:153` sets Suppress 0 only on configured
  core interfaces; nothing suppresses access sub-interfaces; v0 ADR
  0010 context 23-26). Two routers are advertised, one of them never
  the virtual MAC, so a switchover leaves hosts with a default route to
  a MAC the new Active does not own (osvbng rule 10, ADR 0037).
- D6-32 RA lifetimes and intervals are not validated: Router Lifetime 0
  is impossible because 0 maps to 1800 (`profiles.go:68-73`) although
  documented as "not a default router" (docs/configuration/dhcpv6.md:34);
  only the >9000 clamp exists (`ra.go:216-217`). rfc4861 6.2.1 requires
  AdvDefaultLifetime 0 or in [MaxRtrAdvInterval, 9000],
  MaxRtrAdvInterval in [4, 1800] and MinRtrAdvInterval in [3,
  0.75 x Max]; a config with lifetime below the interval ships as is.
- D6-33 The RA has no RDNSS, DNSSL or MTU option, Cur Hop Limit is a
  hardcoded 64, and off-link mode emits the PIO with L=1 and both
  lifetimes 0 instead of omitting it (`ra.go:174-227`). rfc8106 5.1
  sizes the RDNSS lifetime from MaxRtrAdvInterval and rfc4861 4.6.2
  defines L=0 as "no on-link statement"; subscribers on a managed
  network get DNS only through DHCPv6. Parity plan 199-200 and 219.
- D6-34 The profile-level `ra` block is parsed and documented but never
  read (`pkg/config/ip/profiles.go:272`; docs/configuration/ipv6-profiles.md:14;
  `ra.go:55-121` reads only `dhcpv6.ra` and the group). Operators
  configure values that have no effect.
- D6-35 RS replies are sent immediately and unicast with no
  MAX_RA_DELAY_TIME or MIN_DELAY_BETWEEN_RAS handling and no per-circuit
  rate limit (`nd_ra.go:67-119, 352-391`). rfc4861 6.2.6 requires the
  delay and the multicast rate limit; an RS flood is an RA flood from
  the CP.
- D6-36 No RA with Router Lifetime 0 on session end or lease expiry, and
  nothing is announced on an SRG switchover; cessation exists only for
  group v6 removal (`nd_ra.go:253-263, 321-350`). rfc4861 6.2.5; a
  host keeps a default route to a gateway that no longer serves it for
  up to the lifetime.

ND and NA

- D6-37 The Go responder answers NS only for the EUI-64 link-local of the
  local MAC and drops every other target without a counter, including
  the group's global gateway address held on the loopback
  (`nd_ra.go:466-473`; suite 03 config `2001:db8:0:1::1`). A
  subscriber resolving the global gateway gets no answer.
- D6-38 Post-bind NS from a subscriber arrives on the per-session
  interface, which is not in the ND punt table (no sup walk,
  `osvbng_punt_ipv6_nd.c:110-154` versus `osvbng_punt_dhcp6.c:93-107`;
  RX rewrite at `osvbng_ipoe_input.c:210`), so NUD probes pass to
  VPP's native handler and are answered with the sub-interface's
  physical MAC, on the standby too (v0 ADR 0010 context 18-22). With an
  SRG the subscriber learns a MAC that is not the virtual MAC. As read
  from the code; not exercised in a v0 lab.
- D6-39 The switchover NA announces the subscriber's IA_NA address as the
  target from the virtual MAC's link-local, and nothing for PD-only
  subscribers (`pkg/ha/manager.go:787-790`;
  `vpp/plugins/osvbng_srg/osvbng_srg_garp.c:144-165`). rfc4861 7.2.6
  has a node advertise its own address; osvbng ADR 0037 announces the
  gateway's address, never the subscriber's. The restore NA does
  announce the gateway (`nd_ra.go:502-534`) but only on daemon restore,
  and it resolves the MAC by `EncapIfIndex` while every other path uses
  the parent index. v0 todo 15.
- D6-40 The CP runs no DAD for its link-local on a subscriber VLAN and
  never checks a DAD NS against addresses it has leased (`nd_ra.go`,
  no path). rfc4862 5.4; a duplicate gateway link-local or a host
  squatting a leased address is never detected.

VPP and southbound

- D6-41 Every per-session IPv6 call and the DHCPv6 `Packet` are keyed by
  `sw_if_index`, and `EncapIfIndex` and `IPoESwIfIndex` are persisted
  in the session checkpoint (`pkg/southbound/sessions.go:29-30`;
  `pkg/dhcp6/provider.go:30`; `internal/ipoe/session.go:28-29`;
  `restore.go:427-441`). osvbng rule 5; none of it survives a move to
  another UP.
- D6-42 The delegated prefix is installed as an attached route on the
  session interface; the next hop the CP computes is stored and never
  used (`osvbng_ipoe.c:459-515`; `dhcpv6.go:657-661`). It works only
  because the session interface is point-to-point and leaves dead state
  in both planes.
- D6-43 In unified mode an expired v6 lease keeps its /128 and PD route
  installed for as long as v4 keeps renewing, because the reaper
  requires every bound family to be past lease (`session.go:226-245`).
  rfc8415 18.2.10.1 and 21.6: an address past its valid lifetime is no
  longer the client's.
- D6-44 The DHCPv6 punt node does a hash lookup and a sup lookup per
  packet and punts to a shared ring with no node counters
  (`osvbng_punt_dhcp6.c:93-122`), and the ND node punts every RS and NS
  on an access interface with no rate limit (`osvbng_punt_ipv6_nd.c`).
  v0 ADR 0010 names the punt path as the storm surface.

Session model and dual-stack

- D6-45 In independent mode the v6 session's Release calls
  `DeleteIPoESessionAsync(mac, encap, cvlan)` whether or not a v4
  session for the same MAC exists (`dhcpv6.go:418-422, 499-514`;
  `dhcpv4.go:686-704` mirrors it); the two sessions share one VPP
  session, so ending one family tears down the other's forwarding. As
  read; no v0 suite runs independent mode.
- D6-46 In unified mode the v6 release publishes no lifecycle event
  (`dhcpv6.go:530-553`), so accounting and the subscriber view never
  learn the v6 half ended while v4 lives.
- D6-47 The RS and NS family gates consult the group, not the session's
  resolved policy (`nd_ra.go:102-105, 438-441` versus
  `resolve.go:137-155`), so a config reload flips RA behaviour under a
  live session while DHCPv6 keeps the old answer.

HA and state

- D6-48 All DHCPv6 server state (DUID, lease maps, proxy bindings, proxy
  DUIDs) is process memory with no replication
  (`local/provider.go:29-39`; `proxy/provider.go:30-36`). After a
  switchover the new Active returns an empty Reply to every Renew
  (D6-3) and the proxy forwards with a DUID the server never saw
  (D6-25); routes are restored from the checkpoint but the protocol
  state is not.

Docs

- D6-49 Documentation promises behaviour the code lacks: proxy local
  renewal (D6-26), profile-level `ra` (D6-34), `router_lifetime: 0`
  (D6-32), `dns.domain_list` (docs/configuration/dhcpv6.md:11, no
  option 24 serializer), per-pool `gateway` (ipv6-profiles.md:72, unused).

### Suites

| Suite | Client | Asserted | What it reveals |
|---|---|---|---|
| 03-ipoe-local (v6 half) | bngblaster IPoE 1:1 QinQ, `dhcp` and `dhcpv6` enabled, `ia-na: true`, `ia-pd: true`, `rapid-commit: false`, `access-line: true`, `ldra: true`, `ipoe.ipv6: true`; osvbng local server, IA_NA pool `2001:db8:0:1::/64` range `::1000-::ffff` gateway `::1`, PD `2001:db8:100::/40` len 56, lifetimes 3600/7200, RA M=O=1 lifetime 1800 max 600 min 200 | All sessions established in bngblaster and the API with `check_ipv6=true` (every session has `IPv6Address`); `Verify Sessions Have IPv6` checks the API field only | The bngblaster config is byte-identical to suite 26, so the "v6 half" of 03 is an LDRA path too: v0 never lab-tested a directly attached DHCPv6 client. Nothing asserts the PD prefix, RA content, Renew, Release or forwarding. bngblaster with `ldra: true` wraps every client message in Relay-forward with Interface-Id from `access-line`. |
| 18-ipoe-linux-client | bngtester Alpine container, `ACCESS_METHOD: dhcpv4`, QinQ 100/10 | OSPF adjacency, QinQ sub-interface, IPv4 lease, session count 1, ping gateway and core, iperf3 | IPv4 only; no DHCPv6, RA, SLAAC or ND assertion despite the BNG config carrying a v6 profile. The clab file forces a v4-only management network because a dual-stack mgmt default route raced the test RA (v0 context ipoe-v6-dataplane-gap.md). v0 todo 15 names this gap. |
| 26-dhcpv6-ldra | Same bngblaster config as 03 (`ldra: true`) | Established with `check_ipv6=true`, API has `IPv6Address`, bngblaster report count | Proves the local provider's Relay-reply reaches bngblaster's LDRA emulation and the IA_NA binds. The test name says "IANA And PD" but only `IPv6Address` is checked. |
| 35-ipoe-family-disabled | bngblaster, three sessions on S-VLANs 100 (v4-only group), 120 (v6-only), 140 (dual-stack), same `dhcpv6` block as 03 | 140 has v4 and v6 (address or prefix); 100 has v4 and no v6; 120 has no v4; `osvbng_ipoe_dhcpv6_dropped_family_disabled{group=v4only}` and the v4 twin are positive | The robot header states bngblaster bootstraps DHCPv6 only after a DHCPv4 bind and emits no RS/NS, so the v6-only group is proven only by the absence of v4 plus unit tests (`TestProcessRSPacketFamilyGate`, `TestProcessNSPacketFamilyGate`, `TestSessionFamilyEnabled`). A standalone-v6 subscriber was never driven in a lab. |
| 14-ha-failover-ipoe | bngblaster 5 sessions, `dhcp` only, one IPv4 UDP NAT stream | HA states, v4 in 100.64/10, CGNAT mappings, sync, kill Active, force promote, sessions and mappings restored, traffic recovers | No IPv6 at all on the client side although both BNG configs carry `default-v6`; no v6 assertion across the switchover (v0 todo 15 last bullet). The switchover NA path (D6-39) is therefore untested. |

Kea v6 oracle (`docker/dev/kea/kea-dhcp6.conf`, used by the dev compose
only, no lab suite): subnet `2001:db8:0:1::/64`, pool `::2000-::2fff`,
PD pool `2001:db8:200::/40` delegated /56, `relay.ip-addresses
["2001:db8:0:1::1"]` (so Kea selects the subnet by the relay's
link-address, which v0 must set to the gateway by config, D6-18),
preferred 3600, valid 7200, renew 1800, rebind 3150, DNS via
`option-data`.

### Provenance

`git log --follow --format='%h %an %s' -- <path> | tail -3` at
`bbcf9e00` (vpp paths at osvbng-vpp `9c689fa`). Brandon appears as
"Brandon" and "BSpendlove".

| File | Oldest three commits |
|---|---|
| pkg/dhcp6/message.go | 8cfd1c97 Brandon; 1144dcce Brandon; a3992d25 Brandon |
| pkg/dhcp6/provider.go | dff18f16 Brandon; 3e17a888 Brandon; f6e46097 Brandon |
| pkg/dhcp6/registry.go | 3e17a888 Brandon; f6e46097 Brandon |
| pkg/dhcp6/serialize.go | db1a5fb6 Brandon; 8cfd1c97 Brandon; a3992d25 Brandon |
| plugins/dhcp6/local/provider.go | dff18f16 Brandon; 6191faf6 Brandon; 3e17a888 Brandon |
| plugins/dhcp6/relay/provider.go | c980a891 Brandon; 6dd6a1d6 Brandon; 1c2e5a1f Brandon |
| plugins/dhcp6/proxy/provider.go | 1cc6715a Brandon; 0daeaf99 Brandon; 1c2e5a1f Brandon |
| plugins/dhcp6/proxy/binding.go | 8cfd1c97 Brandon; 0daeaf99 Brandon; 1c2e5a1f Brandon |
| pkg/dhcp/relay/v6relay.go | 8cfd1c97 Brandon; 6dd6a1d6 Brandon; 1c2e5a1f Brandon |
| pkg/dhcp/relay/v6rewrite.go | 8cfd1c97 Brandon; 1c2e5a1f Brandon |
| pkg/dhcp/relay/client.go | 998eb9d6 Brandon; 0daeaf99 Brandon; 1c2e5a1f Brandon |
| pkg/dhcp/relay/socket_groups.go | ed9e597f Brandon |
| internal/ipoe/dhcpv6.go | c7f4bcb0 Brandon; c6b38018 BSpendlove; f8f51420 Brandon |
| internal/ipoe/nd_ra.go | d66ff015 Brandon; f8f51420 Brandon |
| internal/ipoe/session.go | 86ef3443 Brandon; 1150e78f Brandon; f8f51420 Brandon |
| internal/ra/ra.go | 84dc8807 Brandon |
| internal/pppoe/ra.go | f13730d3 Brandon; 84dc8807 Brandon |
| internal/pppoe/dhcpv6.go | 84dc8807 Brandon |
| pkg/southbound/ipv6.go | 9fda8b91 Brandon; ba8b5948 Brandon |
| pkg/southbound/vpp/ipv6.go | 9fda8b91 Brandon; ba8b5948 Brandon |
| pkg/southbound/vpp/sessions_ipoe.go | f7bad7bf Brandon; 978b4f5f Brandon; ba8b5948 Brandon |
| vpp/plugins/osvbng_punt/osvbng_punt_dhcp6.c | 12a57bb BSpendlove; 9e3751c BSpendlove; 99ebdcf BSpendlove |
| vpp/plugins/osvbng_punt/osvbng_punt_ipv6_nd.c | 7a3e42e BSpendlove; 9e3751c BSpendlove |
| vpp/plugins/osvbng_ipoe/osvbng_ipoe.c | 87f0272 BSpendlove "feat: import osvbng_ipoe with history"; ee4512b Tim Raphael |
| docs/architecture/DHCPV6_LDRA.md | 3b36b4d4 Brandon; bb929d81 Brandon |
| docs/configuration/dhcpv6.md | 99591de8 Brandon; 925f019c Brandon; b745ff5e Brandon |
| docs/configuration/ipv6-profiles.md | 09006dd6 Brandon; 99591de8 Brandon; 925f019c Brandon |
| docker/dev/kea/kea-dhcp6.conf | 1c2e5a1f Brandon |
| tests/03, 26, 35, 18, 14 robot files | Brandon only |

None of the four named external contributors (Christopher Adigun,
Saphal, kbu9999, nicko170) touched any file read for this audit.
Two other non-Brandon authors appear, and their work is recorded
here as the provenance rule asks (ADR 0085 point 2):

- Nathan Mudie, two commits: `6545ccdf` "fix(dhcpv6): reject
  overflowing option lengths instead of panicking (#431)", which
  changed the bounds checks in `pkg/dhcp6/message.go` `ParseOptions`,
  `parseIANA` and `parseIAPD` to compute `end := 4 + int(length)`
  before slicing (lines 125-129, 179-181, 206-208 at `bbcf9e00`) plus
  tests; and `46b71017` "fix(dhcpv6): send LDRA Relay-Reply to port
  547, not 546 (#424)", the `dstPort` selection at
  `internal/ipoe/dhcpv6.go:751-754`. Both are trivial and the osvbng codec
  is written fresh from rfc8415 anyway, so nothing is taken from them.
- Tim Raphael, one commit in osvbng-vpp: `ee4512b` "fix(ipoe): parent
  session interfaces on their encap sub-interface", the 14 added lines
  that set `si->sup_sw_if_index = a->encap_if_index` after
  `vnet_register_interface` in `osvbng_ipoe.c`. The file itself was
  imported by BSpendlove (`87f0272` "feat: import osvbng_ipoe with
  history", 2026-08-10) and the IPv6 route functions audited above
  (`vnet_ipoe_set_session_ipv6`, `vnet_ipoe_set_delegated_prefix`) are
  Brandon's; only the 14-line sup-parenting block is his. It is in the
  VPP plugin, which osvbng does not carry (plugins are rewritten in
  osvbng-vpp under Apache-2.0); the osvbng-vpp port of bng_ipoe must not
  copy that block.

## Oracles and real equipment

Read from bngblaster 1.0.2 at source (refs/bngblaster, commit
622304cd5c1b; `bbl:` is code/bngblaster/src), Kea's manual and source
(the "latest" ARM cites RFC 9915, the 3.0.4 ARM cites 8415 with the
chapter numbers one higher; Kea master source on GitHub), dhcpcd's
manual, and v0's suites. Every fact below is cited to a file and
line or a manual section in the reading record
(context/research/dhcpv6-ipoe.md's sources section names them).

### bngblaster 1.0.2

- Enable keys: global `ipoe.ipv6` default true, per interface `ipv6:
  false`; global `dhcpv6` keys `enable` (true), `ldra` (false),
  `ia-na` (true), `ia-pd` (true), `rapid-commit` (true), `ia-separate`
  (false), `timeout` 5 s, `retry` 10, `access-line` (true)
  (bbl_config.c:4379-4382, :5484-5510).
- Identity: the client MAC is `02:00:<modifier>:<session id>`; the
  link-local is NOT EUI-64 but `fe80::ffff:ffff:ff<mac3>:<mac4><mac5>`
  (bbl_session.c:1035-1044), so nothing may predict a subscriber's
  link-local from its MAC: it is learned from the Solicit source, the
  RS or NS source, or the Relay-forward's peer-address. The DUID is
  DUID-LL `00 03 00 01 <mac>` (bbl_session.c:1046-1049). IAIDs come
  from one process-global counter and CHANGE on every FSM restart (T2
  expiry, a status code, retry exhaustion; bbl_dhcpv6.c:130-152), so
  a server sees a second IA_NA under the same DUID while the old
  lease lives: a new IAID on the same key takes over the binding
  (option (h)).
- Ordering: on IPoE the Solicit is sent at session start with no RA
  precondition (bbl.c:445-456); the session counts as Established only
  when an RA has been received AND DHCPv6 is Bound (bbl_access.c:502-
  521); after the Reply the client sends an RS (bbl_dhcpv6.c:402-411),
  so the gateway must answer an RS at any point of a session and the
  install's unicast RA (option (q)) is what makes the session
  Established at once. Only the FIRST RA is processed; its router
  lifetime, MTU and source link-layer option are ignored; M, O, one
  Prefix Information option and one RDNSS (two addresses) are read
  (bbl_access.c:546-589, bbl_protocols.c:2602-2636). A Prefix
  Information option with A set OVERWRITES the IA_NA address with a
  SLAAC address on IPoE (bbl_access.c:551-561): the IPoE RA carries no
  such option (option (p)). The first RA's source MAC becomes the
  server MAC and the client NSes the RA's source address
  (bbl_access.c:573-580).
- Messages: source the link-local, destination ff02::1:2, hop limit
  64, UDP 546 to 547, Renew and Release multicast too, never unicast,
  option 12 never parsed (bbl_tx.c:583-591, bbl_protocols.c:2918-
  2970). Solicit: Elapsed Time, Client Identifier, Rapid Commit when
  enabled, IA_NA (T1 = T2 = 0), IA_PD with a ::/0 hint, ORO with
  option 23 only; no Reconfigure Accept, no vendor class
  (bbl_tx.c:614-626). The first Advertise with a non-error IA wins,
  no collection window, no preference comparison (bbl_dhcpv6.c:412-
  434). A Reply to a Solicit is accepted without checking the Rapid
  Commit echo (bbl_dhcpv6.c:299-393). Renew at T1 (IA_NA's T1 else
  IA_PD's; 180 s and T2 300 s when both are 0); Rebind is NEVER sent:
  at T2 the FSM restarts from Solicit with new IAIDs (bbl_dhcpv6.c:
  194-202). Confirm, Decline and Information-request are never sent.
  Retransmission is a fixed 5 s times 10 for every message, not the
  rfc9915 schedule (bbl_tx.c:508-525). Release on stop with Server
  Identifier and both IAs; the Reply is not inspected. Status codes
  are read only INSIDE IA_NA and IA_PD, a top-level one is invisible,
  and any IA status (or an IA with no address or prefix when that IA
  was requested) restarts the FSM from Solicit (bbl_dhcpv6.c:204-253):
  a partial refusal looks like a flap, so a profile's IA_NA and IA_PD
  must both be served to a client that asks for both, or the client
  config must disable the one not served. Replies are matched by xid
  only (bbl_dhcpv6.c:284-287). Reconfigure is ignored.
- ND: no DAD, no NS for the client's own address; an NS whose target
  is the session's IA_NA or link-local is answered with S, O and a
  target link-layer option, never one for the delegated prefix
  (bbl_access.c:590-599); NS is sent only for a static `gateway-ipv6`;
  an unsolicited NA does nothing unless it answers that pending NS
  (bbl_access.c:604-616); echo is answered from any address. The
  gateway's own DAD defence and the activation NA's effect on a CPE
  are therefore testable only with the scripted client; the bridge
  capture proves the frames (ADR 0037's method).
- LDRA emulation (`ldra: true`): every client message wrapped in a
  Relay-forward with hop-count 0, link-address ::, peer-address the
  session's link-local, UDP 547 to 547, the IPv6 source STILL the
  session's own link-local (a real LDRA sources from its own), options
  18 (the `agent-circuit-id` string, else the MAC as text), 37
  (enterprise 3561, the `agent-remote-id`) and 17 (3561 with the
  TR-101 rate sub-options) (bbl_tx.c:552-577, bbl_protocols.c:270-
  291, :431-465). One Relay Message level is unwrapped on the reply
  and the outer options are not checked; replies to UDP 546 or 547
  are both accepted (bbl_dhcpv6.c:276-282, bbl_access.c:454-467).
  Without `ldra`, 1.0.2 inserts NO access-line options into DHCPv6
  (its documentation says otherwise and describes an older build).
  Not emulatable: a non-zero link-address, hop counts, nested relays,
  a relay source that differs from the peer-address, Rebind, Confirm,
  Information-request: the scripted client covers them.
- Report fields: `dhcpv6-state`, `ipv6-address`, `ipv6-prefix` (the
  IA_NA /128), `ipv6-delegated-prefix`, `ipv6-link-local`, `ipv6-dns1/
  2` (RDNSS), `dhcpv6-dns1/2` (option 23), `dhcpv6-lease-time` (the
  VALID lifetime), `dhcpv6-lease-expire-t1/t2`, the per-type tx and rx
  counters; `dhcpv6-sessions-established` in the report; session
  traffic `ipv6-pps` from the IA_NA address and `ipv6pd-pps` from the
  delegated prefix's ::1 (bbl_stream.c:181-190).

### Kea kea-dhcp6 (3.0.4 in the house image recipe, master source)

- The house image installs kea-dhcp4 only (tests/kea/Dockerfile:18);
  step 6 adds `isc-kea-dhcp6-server`, a v6 entrypoint and a mounted
  data directory so the server DUID (`kea-dhcp6-serverid`) and
  `kea-leases6.csv` persist across a suite.
- Subnet selection for a relayed message: the Interface-Id of the
  relay closest to the client first (`RELAY_GET_FIRST`), then the first
  link-address that is neither :: nor link-local walking from the
  client side (cfg_subnets6.cc `initSelector`); the relay's SOURCE
  address plays no part. With an LDRA (link-address ::) inside our
  relay, our link-address selects the subnet, so it must be inside the
  subscriber subnet or listed in the subnet's `relay.ip-addresses`.
  No subnet: NoAddrsAvail and NoPrefixAvail inside the IAs and
  DHCP6_SUBNET_SELECTION_FAILED at debug 50, which the suite logs at
  (bngblaster then re-Solicits every 5 s).
- Reply addressing: to the Relay-forward's IP source on port 547 (or
  the rfc8357 relay source port), never to the link-address
  (dhcp6_srv.cc `processLocalizedQuery6`); Kea must listen on a
  global address (`"interfaces": ["eth1/<addr>"]`) to receive unicast
  Relay-forwards (ARM 9.2.4, 9.2.7); the gateway /128 in the
  subscriber VRF must be routable from the Kea host (the FRR core's
  IPv6 unicast family and the group's v6 SrgPrefix).
- Required options per message as rfc9915 16.x; a foreign server-id
  is dropped with DHCP6_PACKET_DROP_SERVERID_MISMATCH; Rapid Commit
  off by default and per subnet; Reconfigure not implemented ("not yet
  supported"); Confirm answered Success or NotOnLink per IAADDR
  against the selected subnet; Rebind for IA_NA without a subnet gets
  NoBinding but Rebind for IA_PD without a subnet is DROPPED
  (DHCPv6DiscardMessageError), so the proxy's silence rule must not
  read that as upstream failure; Release of an unknown lease gets
  NoBinding in the IA; Decline moves the lease to declined for
  `decline-probation-period` (86400) with Success; one lease per IA;
  the Unicast option is deprecated but still defined (`unicast`, code
  12, std_option_defs.h) and is sent when configured with
  `always-send`; a direct unicast Solicit, Confirm, Rebind or
  Information-request is dropped as an RFC violation
  (dhcp6_srv.cc `testUnicast`, DHCP6_PACKET_DROP_UNICAST), while a
  direct unicast Request, Renew, Release or Decline is answered,
  whether or not the option was sent (read at Kea 3.0.1 and master,
  seen on 3.0.4 in tests/14).
- Timers: `valid-lifetime` 7200 default, `preferred-lifetime` 0.625 x
  valid when unset, `calculate-tee-times` true with `t1-percent` 0.5
  and `t2-percent` 0.8 of the IA's shortest PREFERRED lifetime, T1
  sent only when strictly less than T2 else 0 (dhcp6_srv.cc
  `setTeeTimes`), the same T1 and T2 for IA_NA and IA_PD. A server
  sending T1 = T2 = 0 puts bngblaster on a 5-minute re-Solicit cycle
  with new IAIDs each time.
- Prefix delegation: `pd-pools` with `prefix`, `prefix-len`,
  `delegated-len`, `excluded-prefix` (rfc6603 supported), iterative
  allocator; logs DHCP6_PD_LEASE_ALLOC and DHCP6_LEASE_ALLOC at INFO.
- Server DUID: DUID-LLT by default, persisted in
  `kea-dhcp6-serverid`, pinnable with `server-id`; a DUID change makes
  clients Rebind without a server identifier.
- Relay options: rfc6422 RSOO supported; `store-extended-info` writes
  a `relay-info` list per hop (`hop`, `link`, `peer`, `options`,
  `remote-id`, `relay-id`) into the lease's user context, the oracle
  for our link-address and options 18, 37, 38 and 79 as the v4 rig
  reads option 82; the lease CSV columns are `address, duid,
  valid_lifetime, expire, subnet_id, pref_lifetime, lease_type (0
  IA_NA, 2 IA_PD), iaid, prefix_len, ..., hwaddr, state, user_context,
  ...` (csv_lease_file6.cc); DHCP6_QUERY_DATA at debug 55 prints the
  Relay-forward levels.

### Linux and scripted clients

- v0 suite 18's Linux client ran DHCPv4 only; the image at hand
  (veesixnetworks/bngtester, Alpine 3.21, dhcpcd 10.1.0) supports
  `ACCESS_METHOD=dhcpv6` with the Alpine default dhcpcd.conf: DUID-LLT
  (`duid`), `slaac private` (rfc7217 identifiers), `option
  rapid_commit`, no explicit `ia_na` or `ia_pd`; dhcpcd starts DHCPv6
  on an RA's M or O flag by default ("Normally DHCPv6 is started by
  an IPv6 Router Advertisement instruction"), which is the ordering
  bngblaster does not exercise. What it requests when neither IA is
  configured must be observed on the rig, not assumed.
- The scripted client (tests/lib/dhcp-client.py, raw AF_PACKET, one
  message per invocation, the suite is the state machine) gains a
  DHCPv6 twin: an IPv6 and UDP builder with the pseudo-header checksum,
  the link-local from the MAC (or the kernel device's own, filtering
  replies by DUID), an RA listener reporting M, O, prefix options,
  RDNSS, MTU and the source MAC, a Solicit, Request, Renew, Rebind,
  Confirm, Decline, Release and Information-request builder with
  Rapid Commit optional, a Relay-forward wrapper for the LDRA cases
  bngblaster cannot shape (a non-zero link-address, a hop count, a
  nested relay, a relay source differing from the peer-address, an
  Interface-Id of the suite's choosing), an RS and an NS builder
  (unicast and DAD-shaped with source ::), and a parser into status
  codes per IA, T1, T2, lifetimes, the server DUID, the presence of
  option 12 and Reconfigure Accept.

### Traps the design is written against

- RA ordering, the M and O flags and "DHCPv6 only when M is set" are
  tested by the scripted client and dhcpcd, not by bngblaster on IPoE.
- RA refresh, prefix withdrawal and Router Lifetime 0 are not
  observable through bngblaster (first RA only); the bridge capture is
  the evidence for RA cadence and the activation burst.
- A top-level status code is invisible to bngblaster; a partial IA
  refusal restarts it; our server's error shape for "IA_NA granted,
  IA_PD refused" is checked against this in the exit suites.
- bngblaster's LDRA sources the Relay-forward from the client's
  link-local; a real LDRA from its own. The relay reply goes to the
  datagram's source, never to the peer-address, so both pass.
- Kea replies to the relay's source on 547 and selects by
  link-address; a wrong link-address shows only at debug 50.
- Kea's T1 = 0 when T1 >= T2, and preferred 0.625 x valid; the report's
  lease-time is the valid lifetime. Expect the columns to disagree by
  that ratio and assert on T1 and T2 explicitly.

## No-lock-in and resilience answers

- A second access protocol: PPPoE's IPv6 is IPv6CP for the link-local
  identifiers, an RA over the PPP link (with an A=1 prefix for SLAAC,
  which the RA message's prefix list exists for) and DHCPv6 in-band
  for IA_PD (rfc5072); it drives the same dhcpv6 engine package and
  the same RA parameters through the pppoe frontend and bng_pppoe's
  IPv6 node, and touches no ipoe file. The engine takes a Delivery and
  returns a Result as the dhcpv4 engine does; nothing in it names a
  circuit shape, a MAC or an Ethernet frame. L2TP: not applicable (ND,
  RA and DHCPv6 are forwarded to the LNS without the CP, TR-459 A.4).
- A second transport: the subscriber key is the circuit plus the
  client MAC; the relay reads the circuit id and the arrival's port
  and tags for the option formats and nothing else of the transport;
  the gateway addresses belong to the network instance and the group,
  not to a port; the RA's unit is the circuit whatever encapsulation
  the circuit has; the announce entries dedup on encapsulation as ADR
  0037's do.
- A non-VPP UP: implements IPv6 forwarding with the anti-spoof and
  per-session counters, the RA sender and the NA responder, and
  advertises `ipv6` and `nd_offload`; a UP without either is refused
  a DHCPv6 admission by name at the Solicit, as IPoE and `server_cpri`
  are gated today. The CP holds every protocol state (leases, DUIDs,
  transactions, the RA parameters it renders); the UP holds the
  session entity (addresses, prefix, MACs, circuit) and the circuit's
  RA parameters and nothing of DHCPv6.
- Hardcoded policy: the server DUID identifier, lifetimes, T1 and
  T2, rapid commit, the family enables, the RA interval, router
  lifetime, hop limit, MTU, DNS and search lists, the relay's servers,
  the option 37 and 38 formats and the option 79 switch, the client
  lease, and the circuit's trust are leaves; the defaults are the
  specs' own (MinRtrAdvInterval 0.33 x Max, T1 and T2 at 0.5 and 0.8,
  HOP_COUNT_LIMIT 8, IRT_DEFAULT 86400) or the DHCPv4 twin's
  (preferred lifetime 3600); Preference 255 and the link-local
  derivation are mechanism, recorded as such; a Framed-IPv6-Address or
  Delegated-IPv6-Prefix under RELAY or PROXY is counted and never
  silently applied (DH4-63's twin); a profile that serves neither
  family is refused.
- Resilience (rule 10): the session entity carries its group and
  both families' addresses and is projected to every member; the
  circuit's RA parameters are projected to every member and only the
  active member sends; the lease records (IA_NA, IA_PD, their timers,
  the DUID, the upstream arm) are the CP's and survive a switchover
  untouched; a Renew or Rebind arrives at the active member only (the
  backup punts nothing from the access side, DH4-30) and is answered
  from the same record with the same server DUID; the relay's
  link-address and source are the group's gateway, so the upstream's
  Relay-reply follows the SrgPrefix advertisement (ADR 0038) to the
  member now active after the announce (ADR 0037, now with the NA and
  RA entries); a transaction in flight at the switchover is lost and
  the client retransmits (rfc9915 15); on CP failover the leases are
  replayed from the journal with their instants and a renewal is
  answered or forwarded from the same record; the RA keeps its cadence
  on the new active member from the UP's own timer and the initial
  burst on activation refreshes every CPE's default router within 16
  s; the NA responder answers on the active member only and the
  activation NA teaches the access network the new port. What changes
  on a group state change: which member answers NS and RS, sends RAs
  and holds the announce list; nothing the subscriber or the upstream
  sees. The two-UP exit: a switchover in both directions mid-lease
  with dual-stack, v6-only and PD-only sessions under SERVER, RELAY
  and PROXY, renewals through the new active member, the RA and NA
  frames on the bridge within the activation second, IPv6 upstream
  and downstream loss within a second's worth, sessions-flapped 0.

## Exit

Step 6 closes when the DH6 rows the feature issues name are done, in
this order (each issue's exit in its own text):

- The ADRs accepted (0040, 0041, 0042) and the design doc
  (design/dhcpv6-ipoe.md) with the ledger mapping before code.
- osvbng-vpp: bng_srg's ND half (the NA responder with its counters, the
  RA sender per circuit with the initial burst, the RS answer with the
  random delay and the per-circuit limits, the IPv6 announce entries,
  all gated on the group's state and dropped at backup), bng_ipoe's
  IPv6 half (encap6 on the host and delegated routes, the ip6-unicast
  input node with the FIB source lookup and the link-local rule, IPv6
  counters, the capability), bng_punt's IPv6 routed egress and the
  ff02::1:2 local delivery; the perf rig numbers for the new nodes.
- Go, unit: the dhcpv6 codec and engine per message type and client
  state (the ledger's server rows), the relay rules in both directions
  with the LDRA nesting and termination, the proxy's rewrites and
  local renewals, the v6 and PD pools with Grant and Restore, the
  unified session's key and the second family joining, the family
  enables, the RADIUS IPv6 attributes, the RA and NA frame builders
  checked byte for byte against rfc4861 and rfc8106 layouts, the
  driver's IPv6 session, announce entries and RA parameters, the
  verifiers, and the arch test that no pipeline core file names a
  protocol.
- Lab, Robot, on the two-UP group: tests/04-ipoe-local's IPv6 half (v0
  03: bngblaster dual stack with IA_NA and IA_PD, RA received, the
  PD's ::1 forwarding both ways, Renew, Release, the RA and NA frames
  on the bridge); a tests/15-dhcpv6-client suite with the scripted
  client (RA before Solicit, M and O, Rapid Commit on and off,
  Confirm, Rebind, Decline, Information-request, DAD for the gateway
  defended, an NS for a subscriber address unanswered, an RA from the
  subscriber side dropped, a PD-only subscriber, v6-only, a second
  IAID taking over, a foreign server-id dropped); tests/16-dhcpv6-ldra
  (v0 26: bngblaster's LDRA against SERVER, RELAY and PROXY, the
  Relay-reply shape, the scripted client's nested and untrusted
  cases); tests/14-dhcp-relay-proxy's IPv6 half (kea-dhcp6 behind the
  core with two servers, the link-address and options 18, 37, 38 and
  79 in Kea's lease context, the proxy's identifier and capped lease,
  renewals before and after the upstream's T1, kea1 paused, Release,
  Decline, an upstream NoAddrsAvail); tests/11-ipoe-radius's IPv6
  attributes (Framed-IPv6-Address, Delegated-IPv6-Prefix, the pools,
  DNS-Server-IPv6-Address, accounting with both families' counters);
  a family-disabled suite (v0 35: v4-only, v6-only and dual-stack
  profiles, the dropped family counted); tests/03-srg-switchover's
  IPv6 half (dual-stack sessions across a switchover both ways, the NA
  and RA frames within the activation second, IPv6 upstream on the new
  member within a second, renewals through it, a gateway NS answered
  by the active only with the bridge entry deleted, sessions-flapped
  0); tests/02's VPP-kill with IPv6 sessions adopted from the dump;
  the FRR core carrying IPv6 unicast and the group's v6 prefix moving
  with the state (tests/12's IPv6 twin case).
- The parity plan's IPoE row, ported-suites table and work package 2
  updated; research/radius.md's RAD-72 to RAD-74 and research/
  transport-composition-and-srg.md's SRG-3 and SRG-9 pointed at the
  IPv6 evidence; design/up-contract.md's entity table without
  Ipv6RaProfile and MulticastRoute.
