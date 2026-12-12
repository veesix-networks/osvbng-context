# Research note: DHCPv6 relay and proxy inside a PPP session

Written before the code, per ADR 0024; the Exit filled in as built.

- Issue: IPv6 by every standard method on every access type (Brandon,
  2026-12-11), third of three: a PPPoE or L2TP LNS subscriber whose
  addresses an external DHCPv6 server allocates
- Phase 1 step or work package: none, after v1.0.0
- Feeds ADRs: 0106

## Question

A PPP link's in-band DHCPv6 is answered from the control plane's own
records. What does a relay, and the relay-proxy of ADR 0040 point 10,
put in a Relay-forward for a client that sits on a PPP link, how does
the server's answer find the session again, and what of the IPoE relay
half carries over unchanged.

## Sources read

- rfc9915 sections 7.2, 9, 13.1, 18.3.10, 19, 19.1.1, 19.2, 21.10 and
  21.18; rfc6939 sections 3 to 6; rfc4649; rfc4580; rfc5072 section 5
  and Appendix A.
- TR-187 Issue 2 sections 5.3 and 9 (specs/tr-187.md holds the
  passages); TR-177 Issue 1 R-25 to R-27 and R-47 to R-51 were read
  at the Broadband Forum's site: the same route rules as TR-187 R-41
  to R-43 and the relay rules research/dhcpv6-ipoe.md already holds
  from TR-459, and it leaves PPP to TR-187.
- ADR 0040 points 7 to 11 and its amendment of 2026-12-06, ADR 0039
  points 2 and 3, ADR 0065, ADR 0087 points 22 and 23.
- osvbng at e35bd82e: `internal/cp/ipoe/relay6.go` and
  `transactions.go`, `internal/cp/dhcpv6/ppp.go`, the pppoe frontend's
  and the LNS's session, delivery and rebuild, `pipeline.HandlePunt`,
  `netinst`'s redirect rule.

## What the specs require

R1. rfc9915 19.1.1: the relay "places a globally scoped unicast
address (i.e., GUA or ULA) from a prefix assigned to the link on which
the client should be assigned leases into the link-address field", the
hop-count is 0, the peer-address is the source of the client's
datagram (19.1), and "The relay SHOULD insert a Client Link-Layer
Address option as described in [RFC6939]".

R2. rfc9915 19.1.1: "If the relay agent cannot use the address in the
link-address field to identify the interface through which the
response to the client will be relayed, the relay agent MUST include
an Interface-Id option". 21.18: the server "MUST copy the Interface-Id
option from the Relay-forward message into the Relay-reply message",
and the value "SHOULD be stable and remain unchanged -- for example,
after the relay agent is restarted".

R3. rfc6939 section 5: a relay "MAY include the link-layer source
address of the received DHCPv6 message in the Client Link-Layer
Address option". A PPPoE session frame has an Ethernet source, the
client's MAC. A PPP frame inside an L2TP session has none.

R4. rfc9915 19.2: the relay "extracts the message from the Relay
Message option and relays it to the address contained in the
peer-address field", through the interface the Interface-Id or the
link-address names. On a PPP link that is the session, and the
datagram leaves as the in-band server's does: from our link-local,
UDP 547 to 546 (7.2, rfc5072 Appendix A).

R5. TR-187 5.3: the addresses and prefixes of a PPP subscriber may be
selected by "an external authority such as a RADIUS server or DHCPv6
Server (in the latter case the BNG acts as a DHCPv6 Relay Agent)".

R6. TR-187 R-41: on a Relay-reply whose Reply holds an IA_PD the BNG
"MUST add a route (allocated IPv6 prefix contained in the IA_PD, next
hop contained in the peer-address field)". R-42: on a Release with an
IA_PD it "MUST delete the route". R-43: when the lease of a delegated
prefix has expired it "MUST remove the corresponding route".

R7. TR-187 R-28 and R-30 bind the RADIUS-named prefix and address to
a BNG that "acts as Delegating Router" or serves the IA_NA itself.
Under a relay the server allocates, which is ADR 0040 point 7.

R8. TR-187 states nothing on the content of the Relay-forward for a
PPP session and nothing on an LNS's DHCPv6. rfc9915 names PPP only as
a link type (section 4.2's "link").

## What was there

- `dhcpv6.ServePPP` serves one datagram of a PPP link for both
  frontends: the peer's link-local as the only accepted source, the
  session's binding, the reply into the session.
- The IPoE relay half has every rule of ADR 0040 points 8 to 10. What
  in it is not IPoE's: the reading of a server's grant, the proxy's
  lifetimes and its two rewrites, the retired arms. What is IPoE's:
  the admission by the MAC, the LDRA chain, the trust leaf, the
  delivery to a circuit by a client MAC, the record's key by index.
- A server's Relay-reply reaches the control plane as a DHCPV6 punt
  from an uplink of an instance with a relaying ipoe profile, and the
  pipeline hands a protocol to one frontend, the IPoE one.
- A PPPoE circuit and an LNS tunnel group's circuit both name an
  unnumbered interface, whose IPv4 address is IPCP's. Its IPv6
  address is what an IPoE circuit relays from.
- A PPP session is held by its link (ADR 0040's amendment): no lease
  starts it and none ends it.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| PPR-1 | Under RELAY or PROXY a client message on a PPP link is forwarded to every configured server as a Relay-forward with hop-count 0, the link-address and source the circuit's IPv6 gateway, the peer-address the peer's link-local, the message unmodified | R1, R5; ADR 0106 points 1, 2 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession; tests/14 "DHCPv6 Inside A PPPoE Session Is Relayed To Kea And Its Reply Binds The Session"; tests/46 "DHCPv6 Inside A Session Is Relayed To Kea And Its Reply Binds The Session" |
| PPR-2 | The Relay-forward carries the Interface-Id with the circuit id, the Client Link-Layer Address with the PPPoE client's MAC under the leaf and never on an LNS session, and the Remote-ID and Subscriber-ID only when their formats are set | R1, R2, R3; ADR 0106 point 2 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession; tests/14 "DHCPv6 Inside A PPPoE Session Is Relayed To Kea And Its Reply Binds The Session"; tests/46 "DHCPv6 Inside A Session Is Relayed To Kea And Its Reply Binds The Session" |
| PPR-3 | A circuit with no IPv6 gateway, or a message from a source that is not the peer's link-local, forwards nothing and is counted | R1; rule 8a; ADR 0106 point 1 | done | TestAPppoeRelayWithoutAGatewayOrFromAChainForwardsNothing |
| PPR-4 | A Relay-reply finds its session by the record of the forward (the gateway, the peer-address, the inner transaction-id), is refused when the Client Identifier is not the record's, and its message leaves inside the session from our link-local to the peer's, UDP 547 to 546 | R4; ADR 0106 points 3, 4 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession; TestARelayedReplyForASessionThatEndedIsDropped; tests/14 "DHCPv6 Inside A PPPoE Session Is Relayed To Kea And Its Reply Binds The Session"; tests/46 "DHCPv6 Inside A Session Is Relayed To Kea And Its Reply Binds The Session" |
| PPR-5 | A Reply that grants an IA binds it with the upstream's lifetimes and the session is re-asserted with the address and the delegated prefix, routed by the peer's link-local; the link's own state is untouched | R6 (R-41); ADR 0106 point 5 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession; tests/14 "DHCPv6 Inside A PPPoE Session Is Relayed To Kea And Its Reply Binds The Session"; tests/46 "DHCPv6 Inside A Session Is Relayed To Kea And Its Reply Binds The Session" |
| PPR-6 | A Release on the way up frees the named arms and narrows the session, an arm the upstream answers with lifetimes 0 is freed, and the link stays up with nothing bound | R6 (R-42, R-43); ADR 0040 amendment point 1; ADR 0106 point 5 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession |
| PPR-7 | An address, prefix or pool the provider named for IA_NA or IA_PD is not applied nor sent upstream under RELAY or PROXY, and is counted; the SLAAC prefix of the link is unaffected | R7; ADR 0040 point 7; ADR 0106 point 6 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession |
| PPR-8 | Under PROXY the client sees our DUID, lifetimes capped at the upstream's, and a Renew before the upstream's T1 answered from the record; the forward names the upstream's DUID | ADR 0040 point 10; ADR 0106 point 7 | done | TestDhcpv6InsideAPppoeSessionIsProxiedWithOurIdentifierAndACappedLease; tests/14 "A Proxied PPPoE Session's Renewal Is Answered From The Record" |
| PPR-9 | A Relay-reply that is no IPoE transaction's is offered to the frontends that relay, and one that is nobody's is dropped and counted once | ADR 0106 point 3 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession |
| PPR-10 | The uplinks of an instance in which a circuit with a relaying PPP profile lives punt DHCPV6 | ADR 0040 point 11; ADR 0106 point 3 | done | TestAPppProfileThatRelaysPuntsDhcpv6OnItsInstancesUplinks |
| PPR-11 | A profile under RELAY or PROXY without a server, a client-lease outside PROXY, or relay leaves under SERVER is refused at commit | ADR 0106 point 1 | done | TestAPppoeProfilesRelayLeavesAreHeldToItsMode; TestAnL2tpProfilesRelayLeavesAreHeldToItsMode |
| PPR-12 | The RA of a link whose DHCPv6 is relayed or proxied sets M, whatever the subscriber profile's pools | rfc4861 6.2.3; ADR 0106 point 6 | done | TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession; TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession |
| PPR-13 | A reply is taken only within the transaction's timeout; a renewal's record outlives it, so that a Renew retransmitted to a silent upstream is answered from the record under PROXY | ADR 0040 point 10; ADR 0106 point 4 | done | TestDhcpv6InsideAPppoeSessionIsProxiedWithOurIdentifierAndACappedLease |
| PPR-14 | Under PROXY a Request sent again after its Reply is forwarded naming the bound arms' upstream, and a Rebind for an arm the key does not hold binds nothing from a local pool | rfc9915 18.2.2, 18.3.5; ADR 0106 point 7 | done | TestDhcpv6InsideAPppoeSessionIsProxiedWithOurIdentifierAndACappedLease; TestAProxiedRebindForNoArmBindsNothingFromALocalPool |

## Options the spec leaves open, and the choice

- **The link-address:** the first IPv6 address of the circuit's
  unnumbered interface, as an IPoE circuit's (ADR 0040 point 8). A PPP
  link has no prefix of its own before the server answers, so "a
  prefix assigned to the link" is the aggregate the operator routes
  to the group, which is what that loopback sits in.
- **The Interface-Id:** the circuit id. It is stable across a restart
  (21.18) and it is what an IPoE circuit sends, so a server's policy
  reads one thing. A session id would change at every reconnect.
- **The return path:** the record, as ADR 0040 point 8 has it. The
  echoed Interface-Id is not what selects the session.
- **The Client Link-Layer Address:** the PPPoE client's MAC, which is
  the link-layer source of the frame the message came in (rfc6939
  section 5). An LNS session has no such address and sends none.
- **Two links with one link-local:** IPv6CP identifiers are unique on
  a link, not across links, so two sessions may speak from the same
  link-local. The record is then told apart by the transaction-id, 24
  bits a client picks at random, and a Reply for the wrong client is
  refused by its Client Identifier. The cost of a collision is one
  retransmission.
- **A Relay-forward from the peer:** not forwarded. A PPP link has no
  access node between the peer and us to be an LDRA (rfc6221 section
  1 places it on a layer 2 access node), and the in-band server never
  accepted one.

## Not covered here

- Reconfigure and Server Unicast on a relayed PPP link.
- Scale: measured 2026-12-12, a wave under RELAY and one under PROXY
  in tests/55 (ADR 0106's amendment of that date).
- A switchover between the forward and the reply: the record is in
  Redis and the gateway is the group's, as for IPoE; no lab case.

## Exit

A case against Kea in the PPPoE suite and one in tests/46, the PPP
suites green, tests/55-scale-mlx5 three consecutive runs.

As built, on VM 124 with main's plugins (bng_punt 1.3, bng_srg 1.10):
the PPPoE cases are in tests/14-dhcp-relay-proxy, the suite that has
Kea and a routed core, not in tests/07 or 06, which have neither.
bngblaster's PPPoE client asks for a delegated prefix alone, so the
IA_NA is proven relayed in tests/46, where dhcp6c asks for both.

tests/14 40 of 40 with the two PPPoE cases, tests/46 28 of 28 with
the LNS case, tests/16 15 of 15, tests/07 17 of 17, tests/06 20 of
20, tests/10 35 of 35; tests/55-scale-mlx5 whole (`waves:50000
rate:5000 outstanding:10000`), three consecutive runs, 12 of 12 each.
A reviewer told only to find defects found five, each fixed with a
test that fails without it: the RA's M flag on a relayed link (PPR-12),
a renewal's record ending with its timeout (PPR-13), a session
resurrected by a reply that waited behind its ending, and the two of
PPR-14. Three of them were the IPoE relay's as well.
