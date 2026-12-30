# Research note: DHCPv4 server and the IPoE frontend (step 3, subscriber management)

Written before implementation, per ADR 0024.

- Issue: vbng #106
- Extended for step 5: vbng #194 (relay and proxy)
- Phase 1 step or work package: step 3 (phase1-ipoe-plan.md): dhcpv4 on rfc2131, rfc2132, rfc3046 with every message type, lease lifecycle in the journal, ipam, local AAA, the ipoe frontend with sessions tagged to their group and projected to both UPs
- Feeds ADRs: the runtime state ADR (lease and session ownership, researched next in research/runtime-state.md), the subscriber-management modules (ADR 0030 shape); step 5: ADR 0039 (relay and relay-proxy over the server CPRi, written from the grill on this extension)

## Question

Step 3 brings the first subscriber online for real. Today's ipoe
frontend answers DISCOVER and REQUEST from one static pool with
accept-all admission, no lease timers, no option 82, no INFORM, one
DNS list for everyone, and a session that is not tagged to its
resilience group. Without this note the server would be written from
memory a second time (rule 3: the NAK addressing rule and RENEWING
unicast were wrong the first time), the subscriber-management modules
would take whatever shape the first PR gave them (rule 9), and the
lease would live wherever the first implementation put it, which is
the question the runtime state ADR has to answer before a second CP replica or a
switchover exists. This note reads the three RFCs the plan names,
v0's server and its recorded defects, the oracles, and v0's provider
and component seams, and records: every server-side MUST and SHOULD
with a stable id; the options the spec leaves open and our choice;
where the lease lives and who renews it; the module shape; the exit
suites.

Step 5 (vbng #194) extends this note in place rather than opening a
second one, because relay and proxy are the same frontend answering
the same messages with a different authority behind the Address
stage. Without the extension the relay would be written from v0
(whose relay sets giaddr from configuration, overwrites a set giaddr,
never checks hops, and whose proxy never implemented the local
renewal its docs describe), the server-facing leg would be wired to
whatever socket the first PR opened (via the CP's own address, as
v0, or via the UP, as TR-459 draws it), and the proxy binding would
live wherever that PR put it. The step 5 additions below record the
relay and proxy MUSTs with stable ids (DH4-31 onward), the options
with a recommendation each for the grill, v0's relay and proxy code
and its defects, the upstream server oracle, and the exit suite.

## Sources read

- rfc2131 (DHCP): 3.1 and 3.2 (the client-server exchanges, timers
  T1 and T2), 4.1 (constructing messages: server identifier, the
  giaddr, ciaddr, broadcast bit addressing rules, option overload),
  4.2 (administrative controls: client identifier precedence over
  chaddr, servers may refuse), 4.3 (server behaviour: 4.3.1 DISCOVER
  and the address and lease selection order, Table 3 of fields and
  options per reply, the parameter rules; 4.3.2 REQUEST in SELECTING,
  INIT-REBOOT, RENEWING and REBINDING with the NAK and silence rules;
  4.3.3 DECLINE; 4.3.4 RELEASE; 4.3.5 INFORM; 4.3.6 Table 4), 4.4.5
  (reacquisition: T1 and T2 defaults, fuzz, RENEWING unicast,
  REBINDING broadcast, expiry to INIT), 4.4.6 RELEASE.
- rfc2132 (options): 3.3 subnet mask (1), 3.5 router (3), 3.8 DNS
  (6), 3.14 host name (12), 3.17 domain name (15), 5.3 broadcast
  address (28), 9.1 requested IP address (50), 9.2 lease time (51),
  9.3 option overload (52), 9.6 message type (53), 9.7 server
  identifier (54), 9.8 parameter request list (55, the server MUST
  try to answer in the requested order), 9.9 message (56), 9.10
  maximum message size (57), 9.11 renewal time T1 (58), 9.12
  rebinding time T2 (59), 9.13 vendor class identifier (60), 9.14
  client identifier (61).
- rfc3046 (relay agent information, option 82): 2.1 agent operation,
  2.2 server operation (echo the whole option in every reply, last
  option, never in overloaded fields, be prepared for it in unicast
  messages), 3.1 circuit id, 3.2 remote id.
- rfc6842 (the client identifier option in server replies, which
  updates rfc2131): section 3. Read on 2026-12-30 (osvbng #1047): the
  first pass held rfc2131 alone and returned no client identifier.
- rfc951 (BOOTP): section 3, the packet format, for the 300 octet
  message rfc1542 2.1's consistency check names.
- rfc3442 (classless static route option 121): sections 2 to 4,
  fetched into the corpus for this note because v0's unnumbered
  point-to-point address model delivers the default route with it;
  used at step 3 only where that model is chosen.
- v0 (osvbng at current main): pkg/dhcp4/provider.go and registry.go
  (DHCPProvider interface, factory registry by name), plugins/dhcp4/
  local, relay, proxy (the three providers), internal/ipoe/dhcpv4.go
  (dispatch: DISCOVER, REQUEST, RELEASE and server responses; no
  DECLINE, INFORM; S-VLAN required; group active check; session
  creation at DISCOVER with AAA in flight), session.go (session key
  by MAC and VLANs, lease grace, cleanup), restore.go (checkpoints,
  restore from opdb and HA sync), pending.go; context/design/
  aaa-provisioning-model.md (allocator context, the AAA to DHCP
  bridge, allocation timing, provider architecture),
  subscriber-access-model.md (IPoE), docs/configuration/dhcp.md,
  ipv4-profiles.md, subscriber-groups.md, aaa.md; the parity plan's
  IPoE and AAA sections with the audited defects.
- Ours: internal/cp/dhcpv4 (Parse, BuildReply), internal/cp/ipoe
  (the M0 responder), internal/cp/ipam (static pool), internal/cp/
  pipeline (stages 1 to 8 as code), cp-admission-pipeline.md, ADR
  0016 (components, bus, providers, Redis), ADR 0021 (sessions carry
  their group), ADR 0026 (state epochs, fault windows), ADR 0029
  (placement), ADR 0030 (module shape).
- Oracles: bngblaster 0.9.30 IPoE as the three lab suites drive it
  (tests/01, 02, 03): the client broadcasts DISCOVER with the
  broadcast bit clear on tagged access, selects with option 54 and
  50, unicasts RENEWING REQUESTs to the server identifier, sends
  RELEASE on a clean stop (SIGINT), retries DISCOVER on the `retry`
  interval, and counts a renegotiation as sessions-flapped. Not read:
  a Linux dhclient capture (v0 suite 18 used one; captured at step 3
  when the suite is ported), the bngblaster source.

Read for step 5 (relay and proxy), 2026-10-23:

- rfc1542 (BOOTP clarifications, the relay agent specification
  rfc2131 section 1.5 and 3.1 point to; rfc1542 has 4.1.1 and 4.1.2
  only, the issue's "4.1.3 and 4.1.4" are its 4.1.2 and 5.4): 3.4
  (giaddr is not a router, a client ignores it in replies), 4 (a
  relay agent receives a message as a final destination and
  generates a new one, never forwards it "straight through"), 4.1
  (port 67 only, requests from source 0.0.0.0 accepted, datagrams to
  port 68 discarded, the 2.1 consistency checks), 4.1.1 (BOOTREQUEST:
  relaying off by default, hops over 16 discarded with a configurable
  threshold defaulting to 4, giaddr filled only when zero and never
  modified when set, never a broadcast address, hops incremented,
  every other field preserved, a configurable destination, the same
  destination set for every message of one client, no rebroadcast on
  the receiving interface, TTL and checksum), 4.1.2 (BOOTREPLY:
  servers send to giaddr, a reply whose giaddr is not one of the
  relay's own addresses is discarded, the broadcast flag decides
  broadcast or unicast to yiaddr and chaddr, no field modified, port
  68), 5.4 (the server's delivery order: ciaddr, then giaddr on port
  67 with the broadcast flag preserved, then the flag).
- rfc2131, the relay parts: 2 (the hops and giaddr fields), 3.1 step
  3 (the REQUEST is broadcast and relayed, with the same secs and
  broadcast address so relays reach the same servers), 4.1 (return
  messages go to giaddr on port 67 when giaddr is set; the server
  identifier is an address reachable from the client, chosen from the
  receiving interface for a relayed message; a server or relay that
  sends directly to the client honours the broadcast bit), 4.3.1
  (the pool is chosen from giaddr's subnet when set, and the client
  need not be on that subnet), 4.3.2 (INIT-REBOOT's wrong-network
  test uses the remote mask when giaddr is set; a NAK to a relayed
  client goes to giaddr with the broadcast bit set; a RENEWING
  REQUEST is unicast and involves no relay).
- rfc3046, the relay side: 2.1 (adding the option is configurable per
  sub-option and off by default; last option before End; a request
  with giaddr zero that already carries option 82 is discarded and
  counted on an untrusted circuit and forwarded without a second
  option on a trusted one; a configurable maximum size and the MTU;
  the echoed option MUST be removed by the agent that added it; never
  through overload; unicast client packets need not be monitored; no
  modification of IPsec-protected packets), 2.1.1 (a request with a
  nonzero giaddr is discarded when giaddr spoofs one of ours and
  otherwise forwarded WITHOUT adding option 82 and without modifying
  giaddr), 2.2, 3.1, 3.2 (reread: the circuit id is local to one
  relay and qualified by giaddr; the remote id MUST be globally
  unique).
- rfc3527 (link selection sub-option 5): 1 (the two things a relay
  may modify are giaddr and option 82; the case of a giaddr the
  server cannot reach or a point-to-point link with no giaddr
  subnet), 3 (a subnet address; added whenever giaddr is set; the
  server MUST allocate on that subnet or its link; it takes
  precedence over option 118; the relay MUST assume the server
  supports it and MUST NOT act on its presence in the reply; the
  reply address is unchanged).
- rfc3011 (subnet selection option 118): 1, 1.1 (a client option for
  a device requesting addresses on its own behalf), 2 (the server
  MUST echo it, the client MUST discard replies without it, giaddr
  MUST then be an address the requester accepts replies on), 6
  (disabled by default on servers).
- rfc5010 (relay agent flags sub-option 10, v0's include-flags): 3
  (the unicast flag), 4 (a relay that claims conformance MUST include
  the sub-option in every option 82 it adds).
- TR-459: 4.5.3 and Figure 19 (the external server is reachable
  either directly over cp-d or via the UP; the server CPR redirect
  rules are programmed after association; the AN inserts circuit
  information; the DBNG-CP processes the packet "as a stateful
  relay"), 4.5.5 (the flows apply to relay and relay-proxy alike),
  4.5.6.1 to 4.5.6.4 with Figures 22 to 25 (Access-Request and
  Accept are steps 1 and 2 in every flow; the DBNG-CP converts the
  broadcast to unicast "including setting the relay agent IP address
  (GIADDR) to the DBNG-UP local IPv4 address of the logical port (V
  interface)", which it "may learn ... during UP configuration via
  Mi"; the reply is converted back per the broadcast bit of the
  DISCOVER; the session's forwarding rules are updated with the
  address at the ACK, step 15, or installed at the ACK in the delayed
  flow), 4.5.35 (a relayed RELEASE is forwarded to the server, then
  the session deleted), 6.2.4 (a per-session downstream DHCP redirect
  rule is needed to intercept a unicast ACK from the core), A.5.1 (one
  unicast per eligible server; the unicast RENEW exchange is snooped
  by the DBNG-CP), A.5.2 (DHCPv6 relay with the same shape and the
  link address set to the UP's V-interface address), R-45, R-47,
  R-48, R-50, R-55, R-56 (the server-side CPRi and the arrival
  metadata), R-137.
- v0 (osvbng at bbcf9e00; `git log --follow` on every file below
  shows Brandon or BSpendlove only, so a port carries no external
  work): plugins/dhcp4/relay/provider.go, plugins/dhcp4/proxy/
  provider.go and binding.go, plugins/dhcp4/local/provider.go (the
  seam only), pkg/dhcp4/provider.go and registry.go, pkg/dhcp/relay/
  client.go, server.go, socket_groups.go, option82.go, rewrite.go,
  internal/ipoe/dhcpv4.go (consumeDHCPPackets, processDHCPPacket,
  dhcpv4Mode, handleDiscover, handleRequest, handleRelease,
  handleServerResponse, handleAck, sendDHCPResponse), docs/
  architecture/DHCP_RELAY_PROXY.md, docs/configuration/dhcp.md and
  ipv4-profiles.md (mode, servers, giaddr, server-timeout,
  client-lease, option82, dead-time, dead-threshold), tests/07-dhcp-
  relay-proxy (the robot suite, the clab topology, config/bng1/
  osvbng.yaml, config/kea/kea-dhcp4.conf, config/subscribers/
  config.json), docker/dev/Dockerfile.kea.
- Ours: cp-admission-pipeline.md ("Protocol frontends" and the open
  item "where DHCP relay modes, via-CP vs via-UP, sit in the frontend
  interface"), phase1-ipoe-plan.md step 5, v0-parity-plan.md "IPoE:
  DHCP server, relay, proxy", research/runtime-state.md and ADR 0031
  (record kinds, Redis narrowed, one writer per key, restore from the
  journal alone), ADR 0037 (the activation announce of each gateway),
  ADR 0038 (prefixes advertised by the active member), api/proto/
  osvbng/cpri/v1/cpri.proto (UpFrame carries a circuit arrival; CpFrame
  addresses a subscriber on a circuit, nothing else), api/proto/osvbng/
  journal/v1 (the Lease record), internal/cp/ipoe (HandleFrame,
  Delivery, the engine), internal/cp/pipeline (Frontend, Allocator,
  Injector, Store), internal/cp/aaa/radius/provider.go (Authenticate
  waits for the server inside the per-key closure), osvbng-ipoe.yang,
  osvbng-access.yang (unnumbered-interface, punt-protocol).
- Kea 3 (kea.readthedocs.io, latest ARM, fetched 2026-10-23, the
  upstream server of v0 suite 07): 8.6 "The giaddr set by the relay
  agent is used to select the subnet for the client"; 8.6.1 the
  per-subnet `relay` with a mandatory `ip-addresses` list; the RAI
  sub-option table: `link-selection` (code 5) "if present, used to
  select the appropriate subnet" and option 118 `subnet-selection`
  "used in the subnet selection process"; 8.2.28 `store-extended-info`
  (off by default; keeps `relay-agent-info` with `sub-options`,
  `remote-id` and `relay-id` in the lease's user context, the values
  from the last DHCPREQUEST that carried them); 8.2.29
  `stash-agent-options`; logging: the `kea-dhcp4.packets` and
  `kea-dhcp4.options` loggers, debuglevel 55 printing full packet
  contents with every option. Not read: ISC dhcpd, dnsmasq, any
  vendor relay or access node document, Kea's leasequery by relay id.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| DH4-1 | The client is identified by the client identifier option when present, else by chaddr; the server MUST use it for the binding | rfc2131 4.2 | done | TestClientIdentityPrefersOption61, TestClientMacKeysTheBinding (the binding key is the circuit and the client MAC since ADR 0040 point 2; the client identifier stays the DHCPv4 identity the frontend reads) |
| DH4-2 | On DISCOVER the address is chosen in order: the client's current binding, its previous binding if free, the requested IP address if valid and free, else a new address from the pool for the subnet of giaddr or the receiving circuit | rfc2131 4.3.1 | done | TestOfferFollowsTheSelectionOrder, TestFullExchangeSelecting, TestExhaustedPoolDropsTheDiscover |
| DH4-3 | An offered address SHOULD NOT be reused before the client responds; an offer is recorded with a timeout | rfc2131 4.3.1, 4.3.2 | done | TestOfferHoldsTheAddressUntilTheTimeout, TestLeaseExpiryPlusGraceEndsTheSession |
| DH4-4 | The lease time is the binding's existing expiry when the client has an address and asked for none, the configured default when it has none, and policy when it asked for one | rfc2131 4.3.1 | done | TestDiscoverFromABoundClientOffersTheRemainingLease (the policy for a requested lease is the profile's lease-time) |
| DH4-5 | OFFER and ACK carry message type, server identifier and lease time (not on INFORM's ACK); they MUST NOT carry requested IP address, parameter request list or maximum message size; NAK carries no lease, no yiaddr, no other options except message, server identifier and client identifier | rfc2131 4.3.1 Table 3 | done | TestFullExchangeSelecting, TestRenewAndRebind, TestInformAnswersHeldClientsWithoutALease |
| DH4-6 | Requested parameters are answered from explicit configuration, else the Host Requirements default, else omitted; each at most once; in the order the client listed them | rfc2131 4.3.1; rfc2132 9.8 | done | TestRequestedParametersInTheClientsOrder, TestFullExchangeSelecting |
| DH4-7 | A REQUEST with server identifier (SELECTING) for another server releases our offer silently; for us it is ACKed with the offered address and parameters that do not conflict with the OFFER | rfc2131 4.3.2 | done | TestSelectingAnotherServerReleasesTheOffer, TestFullExchangeSelecting |
| DH4-8 | A REQUEST without server identifier and with requested IP (INIT-REBOOT): NAK when the address is on the wrong network or not the client's; silence when the server has no record of the client | rfc2131 4.3.2 | done | TestInitRebootPaths; tests/06-dhcpv4-client, the four Init-Reboot cases (the scripted client) |
| DH4-9 | A REQUEST with ciaddr and no requested IP (RENEWING, unicast; REBINDING, broadcast): verify ciaddr, extend per policy, ACK regardless of extension; NAK a client we do not hold | rfc2131 4.3.2, 4.4.5 | done | TestRenewAndRebind |
| DH4-10 | NAK is broadcast to 255.255.255.255 when giaddr is zero and sent with the broadcast bit via the relay when giaddr is set | rfc2131 4.1, 4.3.2 | done | TestBuildCopiesClientFieldsAndAddressesPerSection41, TestInitRebootPaths, TestRelayedMessagesAreAnsweredThroughGiaddr |
| DH4-11 | OFFER and ACK are unicast to ciaddr when giaddr is zero and ciaddr is set, broadcast when the broadcast bit is set, else unicast to yiaddr and chaddr; via giaddr on port 67 when giaddr is set | rfc2131 4.1 | done | TestBuildCopiesClientFieldsAndAddressesPerSection41, TestRenewAndRebind, TestRelayedMessagesAreAnsweredThroughGiaddr |
| DH4-12 | The server identifier is an address of the server reachable from the client: the circuit's gateway address | rfc2131 4.1 | done | TestFullExchangeSelecting, TestUnnumberedPtpDeliversSlash32AndClasslessRoute, TestCircuitsWithoutProfilePoolOrGatewayAreRefused |
| DH4-13 | DECLINE marks the address unavailable and raises an operator-visible warning; no reply. The address is the one the client was offered or leased, and the server it names, when it names one, is ours (4.4.1 Table 5: both are in a DECLINE): any other DECLINE withholds nothing and ends nothing, so one client cannot take a pool's free addresses out of use (osvbng #1048) | rfc2131 4.3.3, 4.4.1 | done | TestDeclineWithholdsTheAddress, TestDeclineWithholdsTheAddressForTheHold, TestADeclineOfAnAddressThatIsNotTheClientsWithholdsNothing; tests/06-dhcpv4-client "Decline Withholds The Address And Ends The Session", "A Decline Of An Address That Is Not The Client's Changes Nothing" |
| DH4-14 | RELEASE frees the address and SHOULD retain the client's parameters for reuse; no reply | rfc2131 4.3.4 | done | TestReleaseTerminatesSession, TestReleaseRetainsThePreviousAddress |
| DH4-15 | INFORM is answered with an ACK to ciaddr carrying parameters, no lease time, no yiaddr | rfc2131 4.3.5 | done | TestInformAnswersHeldClientsWithoutALease; tests/06-dhcpv4-client "Inform From The Bound Client Is Acked Without A Lease", "Inform From An Unknown Client Is Silent" |
| DH4-16 | T1 and T2 are returned when the client asked (58, 59) with defaults 0.5 and 0.875 of the lease and fuzz, adjusted for the time remaining on a renewal | rfc2131 4.4.5; rfc2132 9.11, 9.12 | done | TestTimersFollowTheProfileOrTheFractions, TestRenewAndRebind, TestDiscoverFromABoundClientOffersTheRemainingLease |
| DH4-17 | An expired lease moves the client to INIT; the server's binding expires at the same instant plus a grace the operator sets, and the session is terminated then | rfc2131 4.4.5, 3.3; v0 session.go leaseGrace | done | TestLeaseExpiryPlusGraceEndsTheSession, TestExpireFreesPastReleaseInstant, TestTimersEndSessionsThroughTheRoutine, TestRestoreReplaysLeasesWithTheirInstants (the instants are the lease record's, DH4-27) |
| DH4-18 | xid, flags, giaddr and chaddr are copied from the client's message into the reply; secs and hops are zero | rfc2131 4.3.1 Table 3 | done | TestBuildCopiesClientFieldsAndAddressesPerSection41 |
| DH4-19 | Option overload (52) in a client message is honoured when parsing; the server never overloads its own replies | rfc2131 4.1; rfc2132 9.3; rfc3046 2.2 | done | TestParseHonoursOptionOverload |
| DH4-20 | Option 82 present on a client message is echoed whole as the last option of every reply; a reply that cannot carry it is sent without it and counted | rfc3046 2.2 | done | TestBuildEchoesRelayAgentLastWithinTheMaximum, TestRelayedMessagesAreAnsweredThroughGiaddr; tests/06-dhcpv4-client "Option 82 Names The User And Is Echoed Last" |
| DH4-21 | Option 82 circuit id and remote id are identification evidence for the Identify stage and the AAA username; they never select the circuit, which is the arrival context (rule 5) | rfc3046 3.1, 3.2; cp-admission-pipeline.md stage 2 | done | TestOption82IsEvidenceAndNeverSelectsTheCircuit, TestEvidenceReadsRelayAgentSubOptions (the username variables come with the aaa providers); tests/04-ipoe-local "The Enabled User Comes Online By Its Remote Id", tests/06-dhcpv4-client "Option 82 Names The User And Is Echoed Last" |
| DH4-22 | A relayed message (giaddr set) from an access node that relays is answered through that relay by the server mode; our own relay and proxy modes are DH4-31 to DH4-64 | rfc2131 4.1; phase1 plan step 5 | done | The server mode answers via giaddr (TestRelayedMessagesAreAnsweredThroughGiaddr); the relay and proxy modes are the frontend's relay half (ADR 0039, design/dhcpv4-relay-and-proxy.md): TestModeIsMandatoryAndSelectsTheEngine; tests/14-dhcp-relay-proxy "Relayed And Proxied Sessions Come Online With Kea's Address Through up1" |
| DH4-23 | The unnumbered point-to-point address model delivers a /32 and the default route by classless static route option 121, with the router option 3 beside it for clients that ignore 121 | rfc3442 3, 4; v0 ipv4-profiles.md address-model | done | TestUnnumberedPtpDeliversSlash32AndClasslessRoute, TestClasslessRouteEncoding (the router option is left out when the client asked for 121, as rfc3442 says) |
| DH4-24 | One in-flight admission per subscriber key; a second DISCOVER while AAA is in flight joins it, never starts another | cp-admission-pipeline.md stage 2; v0 dhcpv4.go AAAInFlight | done | TestOneWriterPerKey, TestRedisAwayRefusesWorkUnderAKey, TestAdmissionAndSessionContextAreJournaledInOrder, TestOfferFollowsTheSelectionOrder (the retransmit lands on the same offer under the key's lock); the admission record is the attempt; an asynchronous provider (RADIUS, step 4) joins on the same lock |
| DH4-25 | A session is terminated by RELEASE, lease expiry, admin clear, group policy or the UP's fault report, and every path converges on one routine that withdraws the entity, waits for the final stats and emits accounting stop | cp-admission-pipeline.md stage 8 | done | TestTerminateIsOneRoutine, TestTimersEndSessionsThroughTheRoutine, TestServerDropsConvergeOnTheRoutine, TestReleaseTerminatesSession, TestDeclineWithholdsTheAddress, TestRedisAwayRefusesTheFrame; the final stats wait and the accounting stop are the routine's last step, filled at step 4 (rfc2866); admin clear and group policy call the same routine when they land |
| DH4-26 | The DHCPv4 engine, the address allocator and the authenticator are providers behind the stage interfaces, selected in configuration by identity, so a RADIUS or third-party provider is one implementation and one identity | ADR 0016; v0 pkg/dhcp4/registry.go, pkg/auth | done | TestPolicySelectsTheProviderByIdentity, TestAThirdProviderIsOneRegistration, TestRefusalsAreNamed, TestStageErrorsAreNamed, TestLocalUserAddressAndNoReadmissionOnRenewal, TestEvidenceBuildsTheUsername, TestAddressPrecedence; tests/04-ipoe-local (LOCAL users on the box, the disabled user and the empty username refused) |
| DH4-27 | Leases are durable in the shard journal before the ACK is sent, visible to every CP replica, and rebuilt from the journal on restart; a lease is never the UP's | ADR 0011, ADR 0016; ADR 0031 | done | TestEveryBindingChangeIsALeaseRecord, TestRestoreReplaysLeasesWithTheirInstants, TestRenewalAfterRestartIsAnsweredFromTheLeaseRecord, TestARefusedLeaseRecordIsNotAcked, TestJournalRefusalsLeaveNothingAnnounced; tests/02-recovery "CP Kill" (the lease replayed on the box); the replica's view is the shipped journal (RS-4) |
| DH4-28 | The session entity carries its resilience group and is projected to every member; a switchover changes nothing in the session and nothing in the lease | ADR 0021, ADR 0028, ADR 0029 | open | - |
| DH4-29 | A renewal that arrives at the member now active is answered by the same CP lease; the server identifier the client holds stays valid across a switchover because it is the group's gateway address on every member | rfc2131 4.1, 4.4.5; ADR 0028 | done | tests/03-srg-switchover "Renewals Arrive Through up2 And Are Acked From The Same Lease" (a 60 s lease with T1 at 15 s, the renewal punted through the new active member, ACKed, no NAK, sessions-flapped 0) |
| DH4-30 | A client whose circuit is in a group answers DHCP only through the active member; the backup punts nothing (R-108) | TR-459 R-108; tests/03-srg-switchover "Backup Member Punts Nothing" | done | TestBackupGroupPuntsAreDropped; tests/03-srg-switchover "Backup Member Punts Nothing" and the renewal case (the CP's punt line names the member a frame came through; the UP logs nothing per punt) |
| DH4-31 | Relaying of BOOTREQUEST messages MUST be configurable and MUST be disabled by default; a circuit relays only under a profile that says RELAY or PROXY | rfc1542 4.1.1 | done | the profile's mandatory `mode`; the netinst reconciler punts DHCPV4 only on the uplinks of relaying instances: TestModeIsMandatoryAndSelectsTheEngine, TestRelayPuntsOnlyTheUplinksOfRelayingInstances |
| DH4-32 | A relay MUST silently discard a request whose hops field exceeds 16; the threshold SHOULD be configurable, defaulting to 4; hops MUST be incremented on every forwarded request | rfc1542 4.1.1 | done | TestHopsOverTheThresholdAreDroppedAndIncrementedOtherwise; tests/14-dhcp-relay-proxy "A Pre-Relayed Request Is Forwarded Without Insertion And One Over Max-Hops Is Dropped" |
| DH4-33 | A zero giaddr MUST be filled with the address of the interface the request arrived on, one address used consistently; a nonzero giaddr MUST NOT be modified; giaddr is never a broadcast address | rfc1542 4.1.1; rfc2131 4.1 | done | TestGiaddrIsFilledWithTheGatewayAndNeverModified; tests/14-dhcp-relay-proxy "The Upstream Sees giaddr As The Group Gateway And The Access Node's Option 82" (Kea's log: every request received from 10.1.1.1) |
| DH4-34 | Every other BOOTP field MUST be preserved intact in a forwarded request; a relay modifies only giaddr and the relay agent information option | rfc1542 4.1.1; rfc3527 1 | done | TestForwardPreservesEveryOtherField (the forwarded bytes differ from the client's in hops and giaddr only) |
| DH4-35 | The relay destination MUST be configurable; all requests from one client MUST be relayed to the same destination or set of destinations, so a REQUEST reaches the servers that saw its DISCOVER | rfc1542 4.1.1; rfc2131 3.1 | done | TestEveryRequestGoesToEveryServer; tests/14-dhcp-relay-proxy "With kea1 Stopped A New Session Comes Up Through kea2" |
| DH4-36 | A relay MUST accept requests whose IP source is 0.0.0.0, MUST silently discard datagrams to port 68, SHOULD apply the 2.1 consistency checks and MUST discard a message that fails them | rfc1542 4.1, 2.1 | done | TestRelayConsistencyChecks (port 68 and a reply on the circuit refused, 0.0.0.0 accepted); the 300-octet SHOULD of 2.1 is not applied: bngblaster's DISCOVER is 274 octets (tests/14, 2026-10-23), so the check would refuse rfc2131 clients (design/dhcpv4-relay-and-proxy.md, client to server, step 1) |
| DH4-37 | A request received as a broadcast MUST NOT be rebroadcast on the interface it arrived on | rfc1542 4.1.1 | done | TestEveryRequestGoesToEveryServer (nothing injected toward the circuit on a forward) |
| DH4-38 | A reply whose giaddr is not one of the relay's own addresses MUST be silently discarded; replies arrive at giaddr on port 67 because the server sends them there | rfc1542 4.1.2; rfc2131 4.1 | done | TestReplyForAForeignGiaddrOrUnknownTransactionIsDropped |
| DH4-39 | A relayed reply is delivered per the broadcast flag: broadcast to 255.255.255.255 and the link broadcast address when set, unicast to yiaddr and chaddr when clear, broadcast when unicast is impossible; the relay MUST NOT modify any field of the reply; UDP destination port 68; checksum recomputed | rfc1542 4.1.2; rfc2131 4.1 | done | TestRelayedReplyFollowsTheBroadcastFlag; tests/14-dhcp-relay-proxy "A Relayed Reply Is Delivered Per The Broadcast Flag" |
| DH4-40 | A NAK from the upstream to a relayed client carries the broadcast bit the server MUST set and is delivered broadcast; the flag on OFFER and ACK is the client's, preserved by the server | rfc2131 4.3.2; rfc1542 5.4 | done | TestUpstreamNakIsBroadcastAndEndsTheSession; tests/14-dhcp-relay-proxy "An Upstream NAK Ends The Session" |
| DH4-41 | Adding option 82 SHOULD be configurable per sub-option and SHOULD be disabled by default; when added it is the last option before End, never through overload | rfc3046 2.1 | done | TestOption82IsAddedPerSubOptionOnlyWhenConfigured; tests/14-dhcp-relay-proxy "Our Option 82 Is Inserted From Portable Variables And Stripped From The Reply" |
| DH4-42 | A request with giaddr zero that already carries option 82 SHALL be discarded and counted when the circuit is untrusted; on a trusted circuit it is forwarded without a second option 82, giaddr set as usual | rfc3046 2.1 | done | TestOption82OnAnUntrustedCircuitIsDiscardedAndKeptOnATrustedOne; tests/14-dhcp-relay-proxy "A Request From The Untrusted Circuit With Option 82 Is Discarded", "The Upstream Sees giaddr As The Group Gateway And The Access Node's Option 82" (the trusted circuit's option at Kea's lease) |
| DH4-43 | A request with a nonzero giaddr SHALL be discarded when that giaddr is one of our own addresses; otherwise it is forwarded WITHOUT adding option 82 and without modifying giaddr | rfc3046 2.1.1 | done | TestNonzeroGiaddrIsForwardedWithoutInsertionAndOurOwnIsDropped, TestGiaddrIsFilledWithTheGatewayAndNeverModified; tests/14-dhcp-relay-proxy "A Pre-Relayed Request Is Forwarded Without Insertion And One Over Max-Hops Is Dropped" |
| DH4-44 | The option 82 echoed by the server MUST be removed by the agent that added it before the reply reaches the client; an option 82 the access node added and we forwarded is left in place for the access node | rfc3046 2.1 | done | TestOurEchoedOption82IsStrippedAndTheAccessNodesKept; tests/14-dhcp-relay-proxy "Our Option 82 Is Inserted From Portable Variables And Stripped From The Reply" |
| DH4-45 | A request that would exceed the configured maximum or the interface MTU after option 82 is appended is forwarded without it and an error counter SHOULD be incremented; a rendered sub-option or field longer than its one length octet (rfc3046 2.0) is forwarded without it the same way, never truncated (#319) | rfc3046 2.0, 2.1 | done | TestOption82IsOmittedWhenTheMessageWouldExceedTheMaximum, TestOption82IsOmittedWhenARenderedValueOverflowsItsLength |
| DH4-46 | Relay agents are not required to monitor unicast client packets (the RENEWING REQUEST); where the UP punts every DHCPv4 frame on the circuit the relay applies DH4-32 to DH4-45 to the unicast ones unchanged, as TR-459 snoops the RENEW | rfc3046 2.1, 2.2; TR-459 A.5.1 | done | TestUnicastRenewalIsRelayedUnderTheSameRules; tests/14-dhcp-relay-proxy "A Proxied Renewal After The Upstream's T1 Reaches Kea" |
| DH4-47 | A relay that claims rfc5010 MUST include the flags sub-option (10) in every option 82 it adds, with the unicast flag reflecting how the request arrived; a relay that does not claim it adds none | rfc5010 3, 4 | done | TestOption82IsAddedPerSubOptionOnlyWhenConfigured (no flags sub-option is ever added; rfc5010 not claimed) |
| DH4-48 | The circuit id we add SHOULD be an opaque value the server matches exactly, local to this relay and qualified by giaddr; the remote id MUST be globally unique; neither names a node-local handle | rfc3046 3.1, 3.2; rule 5 | done | TestFormatVariablesArePortableOnly, TestOption82FormatsAreVerified (a node-local variable is refused at commit), TestOption82FormatsCarryNoDanglingSeparatorPerCircuitShape (one exact value per circuit shape, no dangling separator, #316); tests/14-dhcp-relay-proxy "Our Option 82 Is Inserted From Portable Variables And Stripped From The Reply" |
| DH4-49 | When link selection is used the sub-option (5) is added whenever giaddr is set and carries the subnet address; the server MUST allocate on that subnet or its link and MUST reply to the same address as without it; the relay MUST assume support and MUST NOT act on the sub-option's presence in the reply | rfc3527 3 | deferred | ADR 0039 point 1: link selection arrives with the cp-d path when a deployment needs it; at step 5 giaddr is the gateway inside the advertised prefix and the server's pool is that prefix (the verifier states it) |
| DH4-50 | Option 118 is a client's option for a device requesting on its own behalf: the server MUST echo it, the client MUST discard replies without it, giaddr MUST then be an address the requester accepts replies on; link selection takes precedence over it | rfc3011 2; rfc3527 3 | n/a | A relay and the relay-proxy set giaddr and never request on their own behalf (ADR 0039 points 1 and 7); the option is never sent, so none of its requirements bind us |
| DH4-51 | The DBNG-CP is the stateful relay: it receives the subscriber's broadcast over the CPRi, converts it to unicast with giaddr set to the UP's local IPv4 address of the subscriber's logical port, sends one unicast per eligible server, and converts the reply back per the broadcast bit of the DISCOVER | TR-459 4.5.6.1 steps 5, 9, 11, 17; A.5.1 | done | TestRelayedExchangeInstallsTheSessionFromTheAck; tests/14-dhcp-relay-proxy "Relayed And Proxied Sessions Come Online With Kea's Address Through up1" |
| DH4-52 | With the server reachable via the UP, control messages to and from the server MUST be tunnelled between CP and UP over the CPRi, under redirect rules per network instance for server-originated DHCP toward the CP and CP-originated DHCP toward the server; the UP passes the arrival interface as metadata | TR-459 R-45, R-47, R-48, R-50, R-55, R-56; 4.5.3 | done | contract v0.4 (core_interface arrival, network_instance target, CoreInterface.punt_protocols, server_cpri): TestCoreInterfacePuntsRegisterAndResolveToTheId, TestRoutedInjectWritesTheTableDescriptor, TestRelayPuntsOnlyTheUplinksOfRelayingInstances; vbng-vpp #15 (the routed egress) |
| DH4-53 | AAA precedes the forward: Access-Request and Access-Accept are steps 1 and 2 of every relay flow and the DISCOVER is forwarded only after them, in the immediate and the delayed flow alike | TR-459 4.5.6.1 to 4.5.6.4 | done | TestARefusedSubscriberNeverReachesTheServer, TestRelayedExchangeInstallsTheSessionFromTheAck (admitted, then forwarded) |
| DH4-54 | The session takes its address from the upstream ACK: the forwarding rules are updated at the ACK (immediate) or the session installed at the ACK (delayed); a relayed RELEASE is forwarded to the server and then the session is deleted | TR-459 4.5.6.1 step 15, 4.5.6.3, 4.5.35 | done | TestRelayedExchangeInstallsTheSessionFromTheAck, TestReleaseAndDeclineAreForwardedThenEnded; tests/14-dhcp-relay-proxy "A Release Reaches Kea And The Session Ends" |
| DH4-55 | A unicast reply from the core bound for a subscriber is intercepted only with a per-session downstream redirect rule beside the per-instance one; a relay that sets giaddr on every forwarded request receives every reply at giaddr and needs no such rule | TR-459 6.2.4; rfc2131 4.1 | done | TestEveryRequestGoesToEveryServer (giaddr set on every forward, so every reply comes to the gateway; no per-session downstream rule exists) |
| DH4-56 | The proxy presents itself as the DHCP server: the server identifier the client sees is the circuit's gateway (DH4-12), the same on every group member (DH4-29); the upstream's identifier is held in the binding and restored on every message forwarded upstream, since the upstream ignores a REQUEST naming another server | v0 DHCP_RELAY_PROXY.md; rfc2131 4.1, 4.3.2 | done | TestProxyPresentsTheGatewayAndRestoresTheUpstreamIdentifier, TestReleaseAndDeclineAreForwardedThenEnded; tests/14-dhcp-relay-proxy "Proxied Sessions Hold The Gateway As Their Server And The Capped Client Lease" |
| DH4-57 | The client's lease is the profile's client lease capped at the upstream's remaining lease, with T1 and T2 derived as DH4-16; the client never holds an address past the upstream's expiry | phase1 plan step 5; rfc2131 4.3.1 | done | TestProxyClientLeaseIsCappedAtTheUpstreamsRemainingLease, TestProxyPresentsTheGatewayAndRestoresTheUpstreamIdentifier; tests/14-dhcp-relay-proxy "Proxied Sessions Hold The Gateway As Their Server And The Capped Client Lease" |
| DH4-58 | A renewal before the upstream's T1 is answered locally from the binding; one at or after it is forwarded upstream with the upstream's identifier and the ACK refreshes the binding; a RELEASE or DECLINE always goes upstream | phase1 plan step 5; v0 DHCP_RELAY_PROXY.md; rfc2131 4.4.5 | done | TestProxyAnswersRenewalsLocallyUntilTheUpstreamsT1; tests/14-dhcp-relay-proxy "A Proxied Renewal Before The Upstream's T1 Is Answered Locally", "A Proxied Renewal After The Upstream's T1 Reaches Kea" |
| DH4-59 | The proxy binding (upstream server, upstream expiry and T1, the client-facing lease) and the relay's lease (the upstream's address and expiry) are the journal's lease record, durable before the ACK, keyed by the subscriber key, rebuilt on restart and failover; in-flight transactions are live state in Redis with a timeout | ADR 0031 points 1 to 3; RS-1, RS-2, RS-6 | done | TestGrantIsALeaseRecordWithTheUpstreamArm, TestRestoreReplaysProxyBindingsAndDropsInFlightReplies, TestPerServerCountersAndTimeouts (the transaction record in Redis); tests/14-dhcp-relay-proxy "The CP Restarted Mid-Lease Serves The Next Proxied Renewal From The Record" |
| DH4-60 | Under proxy: RELEASE and DECLINE are forwarded with the upstream identifier and end the binding and the session; INFORM is answered locally with the profile's parameters; an upstream NAK is passed through with the identifier rewritten and ends the session; under relay every one of them is forwarded and a NAK or RELEASE ends the session | rfc2131 4.3.3 to 4.3.5; TR-459 4.5.35 | done | TestReleaseAndDeclineAreForwardedThenEnded, TestInformIsAnsweredLocallyUnderProxyAndForwardedUnderRelay, TestUpstreamNakIsBroadcastAndEndsTheSession; tests/14-dhcp-relay-proxy "INFORM And DECLINE Under Each Mode", "An Upstream NAK Ends The Session" |
| DH4-61 | Relay and proxy are selected per DHCPv4 profile and touch no pipeline core file: Identify and Authenticate run unchanged, the Address stage records what the upstream granted through the Allocator interface, Install and Terminate are the core's | cp-admission-pipeline.md "Protocol frontends"; rule 6, rule 9 | done | TestPipelineCoreNamesNoProtocol (internal/arch: the core imports no protocol package and names none; Route, Send and Grant are its only additions) |
| DH4-62 | A relayed or proxied session projects the same session entity to every member; a switchover changes neither giaddr nor the server identifier the client holds nor what the upstream server sees; a transaction in flight at the switchover costs one client retransmission | ADR 0021; RS-6, RS-9; phase1 plan step 5 | done | tests/14-dhcp-relay-proxy "Switchover To up2 Keeps Every Relayed And Proxied Session And Renewals Follow", "Switchover Back To up1" (sessions-flapped 0, no NAK across either move) |
| DH4-63 | Under relay and proxy the upstream allocates: a Framed-IP-Address or Framed-Pool from AAA is not enforced, it is logged and counted as a conflict, and the session's address is the ACK's yiaddr; the relay inserts no requested-address hint | rfc3527 1; rfc1542 4.1.1; rule 8a | done | TestFramedAddressIsCountedAndTheUpstreamsKept; tests/14-dhcp-relay-proxy "Proxied Sessions Hold The Gateway As Their Server And The Capped Client Lease" (acc1:400's Framed-IP-Address counted, Kea's address kept) |
| DH4-64 | Per configured server the forwards, replies, timeouts and the instant of the last reply are counters and state leaves; a server that answers nothing is visible, never silently skipped | v0 DHCP_RELAY_PROXY.md (show dhcp relay); rfc1542 4.1.1 | done | TestPerServerCountersAndTimeouts; tests/14-dhcp-relay-proxy "With kea1 Stopped A New Session Comes Up Through kea2" |
| DH4-65 | A client identifier option present in a client's message MUST be returned unaltered in the server's OFFER, ACK and NAK, and MUST NOT be sent to a client that sent none; a client silently discards a reply whose identifier is not its own | rfc6842 3 (updates rfc2131 4.3.1 Table 3) | done | TestBuildReturnsTheClientIdentifierTheClientSent; under RELAY and PROXY a server's reply is passed on as the server wrote it, so the option there is the upstream's to return |
| DH4-66 | No DHCPv4 message leaves shorter than a BOOTP message of 300 octets, built or relayed, toward a client or a server: receivers SHOULD check for it and MUST discard a message that fails the check; the fill is pad options after the end option. The check itself is still not applied to what we receive (DH4-36) | rfc951 3; rfc1542 2.1; rfc2132 3.2 | done | TestNoMessageLeavesShorterThanABootpMessage |

## Options the spec leaves open, and the choice

- **The subscriber key.** rfc2131 identifies the client by client
  identifier else chaddr (DH4-1); v0 keyed sessions by (MAC, S-VLAN,
  C-VLAN) and rejected untagged access. Ours: the subscriber key is
  the arrival context (circuit id and the exact tags) plus the DHCP
  client identity (option 61 else chaddr), which is what stage 2
  already builds; untagged circuits are allowed because the circuit
  is the identity, not the VLAN. One MAC on two circuits is two
  subscribers; one client identity on one circuit is one session by
  the key's construction, so v0's per-group session limit has no
  counterpart (Brandon, 2026-10-18: the leaf that proposed one was
  removed).
- **Where the lease lives.** rfc2131 says nothing; TR-459 puts
  address management in the CP (R-64 to R-66). v0 kept leases in the
  provider's memory with checkpoints to opdb and an HA sync. Ours
  (proposed here, decided by the runtime state ADR): the lease is a journal record in the shard, written
  before the ACK, with its expiry and T1 and T2; Redis mirrors what a
  second replica needs live (the binding, the offer timeout, the
  in-flight admission); the UP holds no lease and no timer. Renewals
  reach whichever member is active and are answered from the same
  record. Expiry is a CP timer rebuilt from the journal on restart;
  the UP keeps forwarding until the CP withdraws the session, which
  is the fault window's job when the CP is away (ADR 0026).
- **Offer reservation.** The spec leaves the offer timeout to the
  implementation (DH4-3). Ours: an offered address is reserved for
  `offer-timeout` (default 60 s, a profile leaf) and returns to the
  pool when no REQUEST selects us; a REQUEST for another server
  releases it at once (DH4-7). The default was 10 s until vbng #279's
  storm (Brandon, 2026-10-28): a client whose first REQUEST was
  dropped retransmits it after about 4 and then 8 s (4.1), by which
  time a 10 s offer was gone and the REQUEST was NAKed (4.3.2), and
  bngblaster never restarted discovery after the NAK. 60 s outlives
  the first three retransmissions.
- **Lease, T1 and T2 values.** The spec gives defaults for T1 and T2
  and none for the lease. Ours: the lease time is a leaf of the
  DHCPv4 profile (default 3600 s as v0), T1 and T2 derived at 0.5 and
  0.875 with a 2 percent fuzz unless the profile sets them; both are
  always sent, since bngblaster and Linux clients honour them and the
  parameter request list of most clients asks for them.
- **Address models.** v0 offered connected-subnet (the pool's mask,
  router option 3) and unnumbered-ptp (/32 with option 121 and the
  loopback as next hop). Ours: both, as a profile leaf
  `address-model` with identities CONNECTED_SUBNET and
  UNNUMBERED_PTP; the circuit's unnumbered interface is the gateway
  and the server identifier in both. The UP's host route per session
  (step 1b) makes either model forward.
- **Parameters the server answers.** Only what configuration states
  (DH4-6): subnet mask, router, DNS, domain name, lease, T1, T2,
  server identifier, broadcast address, classless static routes
  under UNNUMBERED_PTP, and option 82 echoed. Vendor class (60) is
  recorded on the session as evidence and never used to select
  parameters at step 3 (no class policy yet; a profile may gain
  classes later without changing the shape).
- **INFORM.** Answered with the profile's parameters for a client
  whose ciaddr is a session we hold; silence otherwise (DH4-15). v0
  never implemented it; bngblaster does not send it; a Linux client
  does after a static configuration.
- **DECLINE.** The address is quarantined for `decline-hold`
  (default 10 minutes, profile leaf), logged at warning with the
  circuit, and the session attempt is abandoned so the client starts
  over (DH4-13).
- **Relayed clients at step 3.** A DISCOVER with giaddr set is
  answered through giaddr with the broadcast bit honoured (DH4-10,
  DH4-11, DH4-22), so an access node that relays is not broken; the
  relay and proxy frontends that forward to an upstream server are
  step 5 as planned.
- **Providers, carried from v0.** v0's DHCPProvider registry (local,
  relay, proxy by name), AuthProvider factory (local, RADIUS, HTTP)
  and the allocator context are the seams. Ours, under ADR 0016:
  three stage provider interfaces in the pipeline (Authenticator,
  Allocator, and the DHCPv4 engine's Policy that renders parameters),
  a registry keyed by identity, and the configuration naming the
  provider per profile with an identityref whose base other modules
  may derive from. Step 3 ships the local providers; step 4 adds
  RADIUS as a second Authenticator and Allocator (Framed-IP-Address,
  Framed-Pool, Framed-Route) without touching the core or the ipoe
  frontend. A third party adds a provider as one module with one
  identity and one implementation, the v0 intent kept.
- **AAA at step 3.** Local only: a user store on the CP keyed by the
  AAA username the policy builds (v0's format variables kept: MAC,
  S-VLAN, C-VLAN, circuit id, remote id, hostname), with accept-all
  as a named policy, not a default (rule 8a: no implicit policy; a
  circuit with no AAA policy refuses admission). The username
  placeholder password of v0 is a RADIUS concern and arrives with
  it.
- **Session and lease timers.** Lease expiry plus grace terminates
  the session (DH4-17); a configurable `idle-timeout` and
  `session-timeout` on the service profile are enforced from the
  journal's timers from the first commit (v0 parsed and never
  enforced them); liveness probing (ARP) is a later per-group knob.

### Step 5: relay and proxy (each "Recommended, to be grilled")

Every item gives what the spec allows, v0's choice, the recommended
choice with its reason, and where it is configured. The grill ran on
2026-10-23 and its outcome is ADR 0039; where an item and the ADR
differ the ADR governs, and each item ends with what was decided. The
list at the end records every decision with its outcome.

- **(a) Which plane relays, and what giaddr is.** The spec: rfc1542
  4.1.1 fills giaddr with the address of the interface the request
  arrived on and rfc2131 4.1 sends every reply to giaddr port 67, so
  giaddr is both the subnet selector (4.3.1) and the return address.
  TR-459 puts the relay in the CP (4.5.3 "stateful relay", 4.5.6) and
  sets giaddr to the UP's local address of the subscriber's logical
  port (4.5.6.1 step 5, A.5.1), with the server reachable either
  directly over cp-d or via the UP under a server CPRi (R-45, R-55,
  R-56). v0 relayed from a UDP socket in the CP's own namespace with
  giaddr a configured leaf (suite 07: the management address) and
  made Kea map that address to the subscriber subnet (`relay.ip-
  addresses`). Recommended: the CP's ipoe frontend is the relay,
  giaddr is the circuit's gateway address (the unnumbered interface's
  address the server identifier already uses, DH4-12), and the
  server-facing leg runs through the UP: the UP redirects DHCP
  arriving from the core for the gateway address on port 67 to the
  CP, per network instance, and injects CP frames toward the core
  (TR-459's via-UP model, R-55 and R-56). Reasons: giaddr is then
  HA-portable by construction (the gateway is the group's, the same
  on every member, DH4-29, moved by ADR 0037's announce and ADR
  0038's advertisement at a switchover), the upstream server sees
  one relay address per group whatever the CP's pod address is, the
  subnet selection works on any server without server-side mapping
  under CONNECTED_SUBNET, and no CP address ever reaches the
  subscriber or the server. Cost: a contract v0.x addition (an
  arrival kind for a core-side DHCP punt that names the network
  instance, not a circuit; a CpFrame arm addressed to a network
  instance and server address instead of a subscriber), capability-
  advertised, plus the UP rule that punts port-67 traffic to the
  gateway address from the core. The alternative is v0's shape (a CP
  socket, giaddr a `relay-address` leaf, rfc3527 link selection to
  name the subnet): no contract change and the lab's Kea could stay
  on the management network, but giaddr becomes a CP address that
  changes with the pod (what the upstream sees changes on CP
  failover, Kea's relay list or a stable VIP per CP must follow it)
  and the TR-459 flows are not followed. Lab consequence of the
  recommendation: Kea moves behind the core router (a node on the
  core side of tests/03's topology), the pool and gateway prefix are
  advertised by the active member (ADR 0038), and the server's reply
  reaches whichever member is active. Configured: `mode` on the
  DHCPv4 profile (b); the servers list (e); no giaddr leaf at all.
  Decided: ADR 0039 points 1 to 3 as recommended, the contract
  addition being v0.4 (a `core_interface` arrival on CircuitRef, a
  `network_instance` target on CpFrame, `punt_protocols` on
  CoreInterface); the cp-d path with rfc3527 waits for a deployment
  that needs it.
- **(b) Modes of one frontend, or separate frontends.** The spec is
  silent; TR-459 4.5.5 says the server, relay and relay-proxy flows
  share one call flow with one difference, where the address comes
  from. v0: a `dhcp.mode` leaf (server, relay, proxy) on the IPv4
  profile selecting a DHCPProvider by name, resolvable from RADIUS
  too (sessionDHCPv4Mode). Recommended: one ipoe frontend and a
  `mode` leaf on the DHCPv4 profile with identities SERVER, RELAY and
  PROXY (base DHCPV4_MODE), mandatory, no default. The frontend's
  classification, Identify and Authenticate run unchanged (DH4-53);
  the difference is the authority the Address stage consults: under
  SERVER the pool allocator, under RELAY and PROXY an upstream
  allocator provider (identity UPSTREAM, registered as DH4-26
  registers the others) whose Offer and Bind record what the upstream
  OFFER and ACK granted, the forward and the reply matching being the
  frontend's. The engine's reply rendering is reused by the proxy for
  the local renewal and the INFORM (DH4-58, DH4-60) and bypassed by
  the relay, which forwards the upstream's reply with giaddr and
  option 82 handled per DH4-39 and DH4-44. Rule 6 and 9 test: no
  pipeline core file changes; a second access protocol never sees the
  mode; DHCPv6 relay at step 6 copies the shape with its own
  identities. Configured: `mode` on the profile, verified against the
  other leaves (a RELAY or PROXY profile needs servers; a SERVER
  profile refuses them). RADIUS choosing the mode per subscriber (v0)
  is not carried: the mode is the circuit's profile; a decision for
  the grill.
- **(c) Option 82 by our relay.** The spec: rfc3046 2.1 makes
  insertion configurable per sub-option and off by default; a request
  with giaddr zero already carrying option 82 is discarded on an
  untrusted circuit and forwarded as is on a trusted one; 2.1.1
  forwards a nonzero-giaddr request without adding anything; 3.1 and
  3.2 make the values opaque, the remote id globally unique. v0:
  format strings `{interface}:{svlan}:{cvlan}` and `{mac}` inserted
  on every forwarded message with a `policy` of keep, replace
  (default) or drop. Recommended: an `option-82` container on the
  profile with an optional `circuit-id` and `remote-id` format each
  (absent means not added, DH4-41), the variables being the portable
  names only: the circuit id, the port role name, the tags, the
  client MAC, the AAA username (rule 5: never a dataplane interface
  name), and an `existing` leaf with identities DISCARD (rfc3046 2.1
  untrusted) and KEEP (trusted: forward as is, add nothing), no
  default. v0's REPLACE and DROP contradict 2.1 and are not carried
  unless Brandon wants REPLACE as a documented extension (a decision
  for the grill). The flags sub-option (rfc5010) is not claimed at
  step 5 (DH4-47): v0 always wrote "broadcast" in it, which is wrong
  information rather than none. Configured: the profile's option-82
  container; the TR-459 interface-id and line-id sub-options are not
  in scope. Decided: ADR 0039 point 6, with one change to the
  recommendation: access circuits are trusted by default (the BNG
  case, where the access node inserts and we consume, DH4-21) and an
  `untrusted` leaf on the circuit turns a pre-inserted option into
  the 2.1 discard, so there is no `existing` leaf on the profile; the
  per-sub-option insertion with portable variables stands and
  REPLACE is rejected.
- **(d) Hops.** The spec: rfc1542 4.1.1 discards hops over 16, the
  threshold SHOULD be configurable with default 4, hops MUST be
  incremented. v0: incremented, never checked. Recommended: a
  `max-hops` leaf, range 1 to 16, default 4 (the spec's SHOULD, the
  one default rule 8a allows because the section states it); a
  request over it is dropped and counted.
- **(e) Servers, failover and dead detection.** The spec: rfc1542
  4.1.1 allows a unicast, a set or a broadcast destination, requires
  the same destination set for every message of one client, and
  names round-robin as the scheme that breaks DHCP; TR-459 A.5.1
  sends "a unicast packet ... for each eligible external DHCP
  server". v0: a priority-sorted list tried one at a time with
  server-timeout (5 s), dead-threshold (3) and dead-time (30 s),
  blocking the caller. Recommended: a `servers` list of addresses
  (keyed by address, with the network instance the server is reached
  in), fan-out to every listed server on every forwarded request,
  every reply forwarded to the client, which selects per rfc2131 3.1
  and whose REQUEST then reaches the same set (DH4-35 met without
  per-client state). No priority, no dead detection, no blocking:
  the relay is asynchronous, a reply is matched to its client by xid,
  chaddr and giaddr when it arrives, and the in-flight record is a
  Redis entry with a `transaction-timeout` (default 10 s, the offer
  timeout's reasoning). Server health is observability (DH4-64), not
  forwarding policy. Reason: the protocol already does server
  selection and failover on the client's side; v0 rebuilt it on the
  relay and got the MUST of 4.1.1 wrong (D11 below). Under PROXY the
  fan-out brings several OFFERs; recommended: every OFFER is passed
  through with the identifier rewritten and the binding records each
  offered address against its upstream server, so the client's
  REQUEST (option 50) selects the upstream; the alternative, first
  OFFER wins, is simpler and a policy. Decided: ADR 0039 point 5 for
  the fan-out and point 10 for the OFFERs passed through.
- **(f) Link selection and subnet selection.** The spec: rfc3527 3
  lets a relay name the subnet when giaddr is not on it, the server
  MUST honour it and the relay MUST assume support; rfc3011's option
  118 is a client option. v0: neither; Kea's `relay` list did the
  work. Recommended: a `link-selection` leaf on the profile naming the
  pool prefix to allocate from, off when absent; needed exactly under
  UNNUMBERED_PTP, where giaddr (the loopback /32) is on no pool
  subnet, and under CONNECTED_SUBNET only when the operator wants a
  pool other than the gateway's; the verifier requires it under
  UNNUMBERED_PTP with RELAY or PROXY (rule 8a: the case is refused,
  not defaulted). Option 118 is not sent (DH4-50 is a client's
  requirement; the proxy acts as a relay with giaddr set, not as a
  client). Decided: ADR 0039 point 1 defers link selection together
  with the cp-d path; at step 5 giaddr is the gateway inside the
  prefix the group advertises and the server's pool must be that
  prefix or one the operator routes to the group, which the verifier
  states rather than guesses (ADR 0039 consequences). DH4-49 is
  deferred on that and DH4-50 does not apply.
- **(g) The proxy.** The spec has no proxy; TR-459 names relay-proxy
  without defining it (4.5.3, 4.5.5). v0 (as documented): rewrite the
  server identifier to giaddr, the lease to client-lease with T1 and
  T2 at 1/2 and 7/8, restore the upstream identifier on the REQUEST,
  answer renewals locally until the upstream's T1; as coded, every
  REQUEST went upstream (D1). Recommended: the proxy answers locally
  the RENEWING and REBINDING REQUEST before the upstream's T1 (from
  the lease record, as DH4-9) and the INFORM (DH4-15); it forwards
  the DISCOVER, the SELECTING and INIT-REBOOT REQUEST (the upstream is
  the authority on whether the binding still stands), the renewal at
  or after the upstream's T1 (with the upstream identifier restored,
  DH4-56), RELEASE and DECLINE. The server identifier presented is the
  circuit's gateway (DH4-12, DH4-29); the client lease is
  `client-lease-time` (profile leaf, no default: a PROXY profile
  states it) capped at the upstream's remaining lease (DH4-57); T1
  and T2 come from DH4-16 over the client lease, the profile's
  renewal-time and rebinding-time applying. The binding is the lease
  record with an upstream arm (server identifier, upstream expiry,
  upstream T1 instant), written by the UPSTREAM allocator before the
  ACK (DH4-59). Configured: `mode PROXY`, `client-lease-time`, and
  (c) to (f) as for RELAY.
- **(h) RELEASE, DECLINE, INFORM, NAK.** The spec: rfc1542 4.1.1
  relays every BOOTREQUEST; rfc2131 4.3.3 to 4.3.5 define the three on
  the server; 4.3.2 sets the broadcast bit on a relayed NAK; TR-459
  4.5.35 forwards the RELEASE and then deletes the session. v0:
  RELEASE forwarded, DECLINE and INFORM refused as unsupported, a NAK
  passed through without ending anything. Recommended (DH4-60):
  under RELAY all four are forwarded with giaddr and option 82 per
  the rules, a RELEASE ends the session after the forward (cause
  USER_REQUEST), a DECLINE abandons the attempt (USER_ERROR) and the
  upstream withholds the address, an upstream NAK ends a bound
  session and the client starts over; under PROXY the INFORM is
  answered locally, RELEASE and DECLINE go upstream with the upstream
  identifier and end the binding, a NAK is rewritten and passed
  through and ends the session.
- **(i) Pipeline interplay.** The spec is silent; TR-459 4.5.6 puts
  AAA before the forward in every flow and the address into the
  session at the ACK. v0: the session was created at DISCOVER, the
  message buffered until Access-Accept, then handed to the provider.
  Recommended (DH4-53, DH4-54): Identify and Authenticate on the
  DISCOVER as the server mode does, the forward after the accept, the
  per-key lock held for the forward only (not for the wait: the reply
  is a second frame under the same key, joining as DH4-24 joins),
  install at the upstream ACK in the delayed mode and the entity
  updated with the address at the ACK in the immediate mode (the
  pipeline's one timing knob, unchanged). Termination: RELEASE, an
  upstream NAK, lease expiry tracked from the ACK's option 51 plus
  lease-grace (DH4-17), AAA Disconnect and admin clear, all through
  the one routine (DH4-25). A reply for an unknown transaction (after
  a CP failover, or late) is dropped and counted; the client
  retransmits.
- **(j) AAA and the upstream's address.** The spec: rfc3527 1 says a
  relay may modify only giaddr and option 82, so the relay cannot
  carry a RADIUS address upstream as a requested-address hint; the
  upstream allocates. v0: Framed-IP-Address was ignored in relay and
  proxy modes without a word. Recommended (DH4-63): under RELAY and
  PROXY a Framed-IP-Address or Framed-Pool is logged and counted as a
  conflict and the ACK's yiaddr is the session's address; the
  subscriber-management precedence table gains the row. Framed-Route,
  Session-Timeout, Idle-Timeout and the service attributes apply as
  in server mode. The alternatives were refusing the admission on a
  conflicting Framed-IP-Address and RADIUS overriding the ACK.
  Decided: ADR 0039 point 9, the upstream wins and the conflict is
  counted.
- **(k) The lab oracle.** v0 suite 07 used Kea 3 (veesixnetworks/
  kea:local from docker/dev/Dockerfile.kea, ISC's kea-3-0 apt repo on
  debian 12, memfile leases) on the management network with
  bngblaster driving one relay and one proxy session, option 82 from
  bngblaster's access-line, and asserted session counts and show
  counters only. Recommended: Kea 3 again, built by tests/build-
  images.sh (osvbng has no Kea image yet), placed on the core side of
  the two-UP topology; bngblaster drives the sessions and renewals
  and inserts the access node's option 82; the scripted client
  (tests/lib/dhcp-client.py) drives the cases bngblaster cannot: a
  request already carrying option 82 with giaddr zero on a DISCARD
  profile, a pre-relayed request with a nonzero giaddr (one flag
  added to the client) and hops at the threshold, INIT-REBOOT,
  DECLINE and INFORM under each mode. Option 82 is asserted at the
  server with `store-extended-info: true` and a persistent memfile
  (the lease's user context carries relay-agent-info), or from the
  `kea-dhcp4.packets` log at debuglevel 55; which one is settled when
  the suite is written. Failover is a second Kea container stopped
  mid-suite.

#### Decisions for the grill (outcome: ADR 0039, 2026-10-23)

1. The relay's plane and giaddr: TR-459's via-UP model with giaddr the
   circuit's gateway and a server CPRi added to the contract
   (recommended), or v0's CP socket with a `relay-address` leaf.
   Decided as recommended (ADR 0039 points 1 to 3).
2. Modes of the one ipoe frontend selected by a mandatory `mode` leaf
   on the DHCPv4 profile (recommended), or separate frontends.
   Decided as recommended (point 4).
3. The mode is the circuit's profile only; RADIUS does not choose it
   (recommended; v0 allowed it). Decided as recommended (point 4:
   selected per ipoe profile).
4. Option 82 on a pre-inserted request: DISCARD and KEEP only
   (recommended) or also v0's REPLACE as a documented extension.
   Decided: trusted by default, an `untrusted` circuit leaf for the
   discard, REPLACE rejected (point 6).
5. rfc5010 flags sub-option: not claimed at step 5 (recommended).
   Not grilled, a mechanism choice under point 6's per-sub-option
   rule; the recommendation stands (DH4-47 open).
6. Servers: fan-out to every listed server with no priority and no
   dead detection (recommended), or v0's ordered list with timeouts.
   Decided as recommended (point 5).
7. Proxy with several OFFERs: pass every OFFER through and map the
   REQUEST by its requested address (recommended), or first wins.
   Decided as recommended (point 10).
8. Link selection: a `link-selection` leaf, required under
   UNNUMBERED_PTP with RELAY or PROXY (recommended), or deferred.
   Decided: deferred with the cp-d path; the server's pool is the
   advertised prefix, stated by the verifier (point 1, consequences).
9. Proxy local answers: renewals before the upstream's T1 and INFORM
   only (recommended); INIT-REBOOT always upstream. Decided as
   recommended for the renewals (point 7); INFORM and INIT-REBOOT
   not named, the recommendation stands.
10. `client-lease-time` with no default, capped at the upstream's
    remaining lease (recommended), or v0's 300 s default. Decided:
    the profile's `client-lease`, shorter than the upstream lease
    (point 7); the cap is the mechanism that makes "shorter" hold.
11. Framed-IP-Address under RELAY and PROXY: logged and counted, the
    upstream wins (recommended), or the admission refused, or RADIUS
    overriding the ACK. Decided as recommended (point 9; DH4-63).
12. The lab's upstream: Kea 3 behind the core router, option 82
    asserted from the lease's extended info (recommended). Decided
    as recommended, two Kea servers and FreeRADIUS added (point 8).

## v0 behavior and audited defects

- v0 served DISCOVER, REQUEST and RELEASE only; no DECLINE, no
  INFORM, no NAK path (dhcpv4.go dispatch); the INIT-REBOOT and
  RENEWING distinctions were not made, every REQUEST was treated as
  a renewal of whatever binding existed. DH4-8, 9, 13, 15 close those.
- v0 required an S-VLAN and matched the subscriber group by VLAN
  range; untagged access was rejected at the first line. The circuit
  model (ADR 0028) removes that limit.
- v0 created the session at DISCOVER with AAA in flight and the
  DISCOVER buffered (pending.go), and the response was synthesized
  inside the AAA reply path: the right idea, done as a special case.
  Ours is the pipeline's immediate versus delayed install knob,
  chosen per service, with the same stages either way.
- v0's lease lived in the local provider's memory with checkpoints
  and an HA sync of session snapshots; a CP restart replayed opdb and
  a switchover restored from the sync. The lease and the session were
  two records that could disagree. The runtime state note settles
  the lease as one record the session refers to.
- v0 never enforced Session-Timeout, Idle-Timeout or Framed-Route
  and sent interim accounting on a fixed cadence (parity plan AAA);
  those are step 4's, but the timers exist from step 3.
- v0's option 82 handling was format strings for the relay and proxy
  modes and username variables for AAA; the server mode echoed
  nothing. DH4-20 and 21 close the server side.
- v0 kept the provider registry pattern and the component lifecycle
  right (Brandon, 2026-10-17: the orchestrator with components and
  providers is the basis, so components can be split into services
  and others can add providers); that is carried, not rewritten.

### Step 5: v0's relay and proxy (osvbng bbcf9e00)

What v0 does, step by step:

- Dispatch (internal/ipoe/dhcpv4.go): consumeDHCPPackets starts one
  goroutine per punted packet; processDHCPPacket requires an S-VLAN,
  drops when the circuit's SRG is not active, and switches on the
  message type: DISCOVER, REQUEST, RELEASE, and OFFER, ACK, NAK from
  a server through handleServerResponse. handleDiscover and
  handleRequest create the session keyed by (MAC, S-VLAN, C-VLAN),
  buffer the message (PendingDHCPDiscover, PendingDHCPRequest),
  publish the AAA request once (AAAInFlight) and, once approved, hand
  the raw message to the provider the IPv4 profile's `dhcp.mode`
  names (dhcpv4Mode, getDHCP4Provider; "local" when the mode is
  server), the profile resolvable from RADIUS (sessionDHCPv4Mode).
- Relay (plugins/dhcp4/relay/provider.go handleForward): servers
  resolved and priority-sorted once and cached (pkg/dhcp/relay/
  client.go ResolveServers); giaddr overwritten with the profile's
  `giaddr` leaf (rewrite.go SetGIAddr); hops incremented
  (IncrementHops); option 82 built from the format strings
  `{interface}:{svlan}:{cvlan}` and `{mac}` (option82.go
  FormatOption82Field, BuildOption82) and inserted with the policy
  keep, replace or drop, default replace (InsertOption82); then
  Forward4: the first non-dead server by priority, a UDP socket per
  (family, VRF, source) in the CP's namespace (socket_groups.go
  groupFor, netbind), the reply matched by (xid, chaddr)
  (dispatchV4), a wait of server-timeout per server, a failure
  recorded per timeout and the server marked dead after dead-
  threshold for dead-time (server.go RecordFailure, IsDead). The
  reply: option 82 stripped (StripOption82), wrapped in IP and UDP
  with the upstream's server identifier as source and
  255.255.255.255 as destination (WrapIPUDP), sent to the client's
  MAC from the virtual MAC (dhcpv4.go sendDHCPResponse). RELEASE:
  forwarded fire-and-forget (SendOnly4), no reply.
- Proxy (plugins/dhcp4/proxy/provider.go handleForwardAndRewrite):
  the same forward; on a REQUEST the upstream's server identifier is
  restored from the binding (bindings.Get by MAC, SetOptionIP 54); on
  the reply the binding is written (DISCOVER: the server IP; REQUEST
  with a lease: client IP, server IP, server lease, client-lease,
  ServerBoundAt, LastClientRenew) and the reply rewritten
  (rewrite.go RewriteForProxy: option 54 := giaddr, option 51 :=
  client-lease, T1 := half, T2 := seven eighths), then wrapped with
  giaddr as source and broadcast as destination. RELEASE: forwarded
  and the binding deleted. The bindings (binding.go) are 16 in-memory
  shards keyed by the MAC string, swept every 60 s when twice the
  server lease has passed; no checkpoint, no HA sync, nothing in
  opdb.
- Server-sourced replies punted from the dataplane
  (handleServerResponse): matched by xid, forwarded only when the
  session's mode is relay or proxy, giaddr zeroed, the destination
  per the broadcast bit; an ACK binds the session (handleAck: IPv4,
  lease time, the VPP session binding, a checkpoint, the lifecycle
  event).
- Configuration (docs/configuration/ipv4-profiles.md): `mode`,
  `servers` (address, priority), `giaddr`, `server-timeout` 5 s,
  `client-lease` 300, `option82` (circuit-id-format, remote-id-
  format, policy, include-flags), `dead-time` 30 s, `dead-threshold`
  3. Suite 07: giaddr 172.20.33.2 is bng1's management address; Kea 3
  on the management network maps that address to 10.255.0.0/16 with
  `relay.ip-addresses`; bngblaster brings one relay and one proxy
  session with access-line option 82; the suite asserts that both
  sessions come up with an address, that relay requests4 is at least
  2, proxy v4Bindings at least 1 and RADIUS accepts at least 2; it
  asserts nothing about option 82 at the server, no renewal, no
  failover, no switchover.
- HA: a bound session's address and lease are checkpointed and synced
  (handleAck checkpointSession), the proxy binding is not; the relay
  carries no state.

Defects established from the code (the rewrite must not reproduce
one):

- D1. The proxy's local renewal does not exist: binding.go
  UpstreamT1Elapsed and UpdateLastRenew have no caller (grep over the
  tree), and proxy/provider.go handleForwardAndRewrite forwards every
  REQUEST upstream. DHCP_RELAY_PROXY.md and ipv4-profiles.md describe
  a behaviour that was never implemented; with client-lease 300 the
  upstream sees a REQUEST every 150 s per client. DH4-58.
- D2. The proxy's server identifier is giaddr (rewrite.go
  RewriteForProxy, called with giaddr by provider.go), in suite 07 a
  management address the subscriber cannot reach: rfc2131 4.1 says
  the identifier MUST be reachable from the client; the client's
  RENEWING unicast leaves through its default route and never reaches
  the proxy, so every renewal fails until T2's broadcast. It also
  breaks DH4-29 across a switchover. DH4-56.
- D3. Bindings keyed by MAC alone (binding.go shard and Get,
  provider.go bindings.Get(pkt.MAC)): one MAC on two circuits is one
  binding, the second overwriting the first's upstream server and
  lease. The subscriber key is the arrival context plus the client
  identity (DH4-1). DH4-59.
- D4. Bindings in process memory only (binding.go): after a CP
  restart or a failover the REQUEST goes upstream with the proxy's
  own identifier, which the server treats as a REQUEST for another
  server and ignores (rfc2131 4.3.2); the client renews into silence
  until T2, when the REBINDING REQUEST without an identifier is
  answered. The sweep also deletes a binding at twice the server lease
  regardless of the client lease. DH4-59.
- D5. client-lease is written blindly (RewriteForProxy sets option 51
  to client-lease): an upstream lease shorter than client-lease
  leaves the client holding an address the upstream has expired and
  may reassign. DH4-57.
- D6. giaddr is overwritten unconditionally (relay/provider.go
  handleForward and handleRelease, proxy/provider.go likewise:
  relay.SetGIAddr on every message): rfc1542 4.1.1 says a nonzero
  giaddr MUST NOT be modified; a request an access node already
  relayed loses its relay address and the access node's return path.
  The value is a configured leaf, not the receiving interface's
  address the section requires. DH4-33.
- D7. hops is incremented and never checked (rewrite.go
  IncrementHops; GetHops has no caller in the providers): rfc1542
  4.1.1 MUST discard hops over 16, SHOULD default to 4; a forwarding
  loop is not broken. DH4-32.
- D8. Option 82 is inserted regardless of giaddr and of an existing
  option (option82.go InsertOption82, default policy replace):
  rfc3046 2.1.1 forwards a nonzero-giaddr request WITHOUT adding
  options; 2.1 discards a zero-giaddr request with option 82 on an
  untrusted circuit and leaves it alone on a trusted one. Replace and
  drop are in no spec, and replace destroys the access node's circuit
  information that the AAA username was built from one function
  earlier (handleDiscover parseOption82). DH4-42, DH4-43.
- D9. The circuit id format carries a VPP interface name
  (`{interface}` from Option82Params.Interface, filled by
  resolveAccessInterfaceName(sess.EncapIfIndex) in dhcpv4.go): a
  node-local handle on the wire (rule 5); the circuit id the upstream
  records changes when the subscriber moves to the other member.
  DH4-48.
- D10. Relayed replies are always IP-broadcast (relay/provider.go and
  proxy/provider.go: WrapIPUDP(..., net.IPv4bcast)) to the client's
  unicast MAC (sendDHCPResponse DstMAC = mac) whatever the broadcast
  flag says: rfc1542 4.1.2 SHOULD unicast to yiaddr and chaddr when
  the flag is clear. handleServerResponse additionally zeroes giaddr
  in the reply (RelayAgentIP = net.IPv4zero): 4.1.2 says the relay
  MUST NOT modify any field of the BOOTREPLY. DH4-39.
- D11. Sequential failover changes the destination mid-exchange
  (client.go Forward4: the first non-dead server, the next on a
  timeout; ResolveServers sorts by priority): rfc1542 4.1.1 says all
  requests from one client MUST go to the same destination set; a
  SELECTING REQUEST naming server A that times out on A is retried
  on B, which silently ignores it, and the client waits out its own
  timer. One server at a time also contradicts TR-459 A.5.1's one
  unicast per eligible server. DH4-35.
- D12. Forward4 blocks its goroutine for up to server-timeout per
  server (client.go Forward4's timer select): a primary below
  dead-threshold adds 5 s to every DISCOVER and REQUEST; and since
  every punted packet runs in its own goroutine
  (consumeDHCPPackets), a retransmitted DISCOVER forks a second
  concurrent forward for the same client, the second registerV4
  overwriting the first's reply channel for the same (xid, MAC).
  DH4-24, DH4-59.
- D13. DECLINE and INFORM are refused as "unsupported message type"
  by both providers (HandlePacket default arm): a DECLINE never
  reaches the upstream, so the conflicting address is offered again;
  rfc1542 4.1.1 relays every BOOTREQUEST. DH4-60.
- D14. No rfc3527 link selection: the only way an upstream picks the
  subscriber subnet from a management giaddr is server-side mapping
  (Kea 8.6.1 `relay`, as suite 07 does); a server without such a knob,
  or UNNUMBERED_PTP where the gateway is a /32 on no pool subnet,
  cannot be served. DH4-49.
- D15. An upstream NAK reaches the client (Forward4 returns any
  reply) but ends nothing: handleRequest acts only on an ACK, so a
  NAK on a renewal of a bound session leaves the UP forwarding for an
  address the server took back until the lease reaper, and the
  session stays "requesting" on a NAKed first REQUEST. DH4-60.
- D16. The rfc5010 flags sub-option, when `include-flags` is on,
  always says broadcast (BuildOption82 called with unicast=false by
  every provider call), on a unicast RENEWING REQUEST too: wrong
  information rather than none. DH4-47.
- D17. Suite 07 proves that two sessions come up and three counters
  move; it never asserts the option 82 the server received, a renewal
  under either mode, a server failover or a switchover. The step 5
  suite does (Exit).

## Oracles and real equipment

- bngblaster 0.9.30 IPoE (the lab's subscriber): one DISCOVER per
  `retry` seconds until an OFFER, REQUEST in SELECTING with options
  50 and 54, RENEWING at T1 as unicast to the server identifier with
  ciaddr set, REBINDING broadcast at T2, RELEASE on a clean stop,
  counts a lease lost and re-acquired as a flap. It sets the
  broadcast bit clear on tagged access, so OFFER and ACK go unicast
  to chaddr and yiaddr (DH4-11), which the three suites already
  exercise. It honours T1 and T2 from the server. Option 82 can be
  added by its access-line configuration; the step 3 suite adds it
  to prove DH4-20 and 21.
- The scripted client (osvbng tests/lib/dhcp-client.py, keywords in
  tests/dhcpclient.robot): python3 over a raw socket on a kernel VLAN
  device in the subscribers container, one message per call, the
  reply as JSON. It sends what bngblaster cannot: INIT-REBOOT,
  INFORM, DECLINE, option 82 of the suite's choosing and a REQUEST
  the suite delays (tests/06-dhcpv4-client, tests/02-recovery "CP
  Restart Between OFFER And REQUEST"). It is not a state machine:
  the suite is the client's state.
- Linux dhclient (v0 suite 18): sets the broadcast bit on some
  distributions, sends INFORM after a static address, and sends the
  client identifier (61) by default on modern releases, so DH4-1 is
  exercised by that suite's port.
- Real access nodes insert option 82 and may relay (giaddr set);
  neither is in the lab until step 5's relay topology.

Step 5 additions:

- Kea 3, the upstream server of v0 suite 07 and the recommended one
  for ours: built from ISC's kea-3-0 apt repository on debian 12
  (docker/dev/Dockerfile.kea), configured with a non-persistent
  memfile, valid-lifetime 3600, renew-timer 1800, rebind-timer 3150,
  one subnet 10.255.0.0/16 with pool .0.100 to .255.254, routers
  10.255.0.1 and DNS, and `relay.ip-addresses` naming the BNG's
  management address so that giaddr selected the subnet. From its
  ARM (fetched, see Sources read): giaddr selects the subnet (8.6);
  the per-subnet `relay` list overrides that match (8.6.1); the
  link-selection sub-option 5 selects the subnet when present;
  `store-extended-info` (8.2.28) stores the relay-agent-info of the
  last DHCPREQUEST that carried it, with the remote-id and relay-id
  sub-options, in the lease's user context; `stash-agent-options`
  (8.2.29) reuses the initial REQUEST's option 82 on later RENEWING
  REQUESTs that lack it; `kea-dhcp4.packets` and `kea-dhcp4.options`
  at debuglevel 55 print every option of every packet. How Kea
  addresses its replies (to giaddr on port 67, per rfc2131 4.1) is
  taken from the RFC, not from the ARM; the suite's first run
  confirms it with a capture. v0's suite shows Kea answering a
  DISCOVER whose option 82 was inserted by bngblaster and whose
  giaddr was a management address, so Kea does not apply the
  untrusted-circuit discard of rfc3046 2.1 (that rule is the relay's,
  not the server's).
- bngblaster 0.9.30 under relay and proxy: its access-line
  `agent-circuit-id` and `agent-remote-id` insert option 82 with
  giaddr zero, exactly the "access node already inserted option 82"
  case of DH4-42, so both the DISCARD and the KEEP branch are
  testable with the oracle alone; its RENEWING REQUEST is unicast to
  the server identifier it was given (under RELAY the upstream's,
  under PROXY the gateway's), which is what exposes D2 and proves
  DH4-56; it honours the T1 and T2 the proxy rewrites. It cannot set
  giaddr or hops itself.
- The scripted client (tests/lib/dhcp-client.py): --circuit-id and
  --remote-id exist; a --giaddr and a --hops flag are the one
  addition step 5 needs, for DH4-43 (a pre-relayed request) and
  DH4-32 (the threshold), plus the DECLINE, INFORM and INIT-REBOOT
  forms it already has, replayed under each mode.
- Real access nodes (an OLT or DSLAM that inserts option 82 as a
  trusted element, or sets giaddr itself as a first-hop relay): none
  in the lab; the scripted client stands in for both. ISC dhcpd and
  dnsmasq relay handling: not read.

## No-lock-in and resilience answers

- A second access protocol: PPPoE's addressing is IPCP, which calls
  the same Allocator provider and the same lease record; the DHCPv4
  engine is one frontend module behind the pipeline's Frontend
  interface and the core does not know DHCP.
- A second transport: the subscriber key is the circuit id plus
  tags plus client identity; nothing in the engine names a port or a
  VLAN shape.
- A non-VPP UP: the UP holds the session entity (addresses, MACs,
  circuit) and nothing of DHCP; all protocol state is the CP's.
- Hardcoded policy: lease, T1, T2, offer timeout, decline hold,
  address model, DNS, domain, AAA policy and provider are profile
  leaves; a circuit without a profile is refused, never defaulted.
- Resilience (rule 10): the session entity carries its group and is
  projected to every member (DH4-28); the lease is the CP's and
  survives a switchover untouched (DH4-29); a renewal arrives at the
  active member only (DH4-30) and is answered from the same record;
  CP failover reads the journal, so the lease, its timers and the
  in-flight admissions are rebuilt (DH4-27). Nothing in this feature
  changes on a group state change.

Step 5, relay and proxy:

- A second access protocol: PPPoE has no DHCP relay and never sees
  the mode; DHCPv6 relay at step 6 (TR-459 4.5.9, A.5.2: the same
  flows with a RELAY-FORW header and the link address set to the UP's
  V-interface address, options 18 and 37 in place of option 82) is
  the same shape under its own frontend and profile, and the server
  CPRi of (a) is built once for both, since R-55 and R-56 name DHCP
  and DHCPv6 together. L2TP: not applicable.
- A second transport: the relay reads the circuit id and the
  arrival's parent and tags for the option 82 formats and nothing
  else of the transport; giaddr is the circuit's gateway, which
  belongs to the network instance, not to a port or a VLAN shape.
- A non-VPP UP: the relay and the proxy are CP code; the UP punts
  circuit DHCPv4 as it already does and, new at step 5 and
  capability-advertised, redirects server-originated DHCP for the
  gateway address to the CP per network instance and injects a CP
  frame toward the core. A UP without the capability refuses a RELAY
  or PROXY profile on its circuits by name.
- Hardcoded policy: mode, servers, transaction timeout, max-hops,
  the option 82 formats and the `existing` stance, link selection,
  client lease are profile leaves; the only default is max-hops 4,
  which rfc1542 4.1.1 states; a profile that leaves a required leaf
  unset is refused by the verifier, and a Framed-IP-Address under
  RELAY or PROXY is counted, never silently applied.
- Resilience (rule 10): a relayed or proxied session projects the
  same session entity as a served one (addresses from the ACK, the
  circuit, the MACs; no DHCP state in the UP, ADR 0031 point 10).
  On a switchover nothing the client or the upstream sees changes:
  the server identifier the client holds is the upstream's under
  RELAY and the group's gateway under PROXY (DH4-29); giaddr is that
  same gateway, so the upstream's replies follow the gateway and pool
  advertisement to the member now active (ADR 0038) after ADR 0037's
  announce, exactly as a renewal does today; had giaddr been a CP
  address (v0, the alternative in (a)) a switchover would still
  change nothing but a CP failover would change what the upstream
  sees. A transaction in flight at the switchover (a reply addressed
  to the gateway while the route moves) is lost and the client
  retransmits per rfc2131 4.1; the in-flight record in Redis expires
  by its timeout (RS-6). On CP failover the proxy binding and the
  relayed lease are journal records (DH4-59, RS-1) replayed with
  their instants, so a renewal after failover is answered or
  forwarded from the same record with the upstream identifier
  restored (D4 cannot recur); the in-flight transactions are live
  state and a reply for one of them is dropped and counted, costing
  the client one retransmission (RS-6). The backup member punts
  nothing (DH4-30) and receives no server reply, because the route
  to the gateway is the active's.

## Exit

- The runtime state ADR accepted; the subscriber-management modules (ipoe
  profiles, ipam pools, aaa policies and local users, service
  profiles, the subscribers state tree) landed in the ADR 0030 shape
  with verifiers and impact classes before the implementation.
- Go: dhcpv4 engine tests per message type and client state (DH4-1
  to DH4-21, DH4-23), journal lease tests (DH4-27), pipeline tests for
  in-flight joins and the single terminate routine (DH4-24, DH4-25),
  provider registry tests (DH4-26).
- Lab, Robot: tests/01 kept green; the two-UP suite extended with a
  renewal across a switchover (DH4-29); v0 suites 03 (IPv4 half) and
  36 (empty username drop) ported; a suite with option 82 from the
  access side and a DECLINE, INFORM and INIT-REBOOT exchange, which
  bngblaster's client cannot produce alone and a scripted client in
  the subscribers container does.

Step 5 (closes DH4-31 to DH4-64 and moves DH4-22 to done):

- The decisions above answered, the ADR for the relay plane and the
  server CPRi written (an ADR, since it changes the contract), and
  the design doc's ledger mapping extended before code.
- Go: relay forwarding tests per rule (hops threshold and increment,
  giaddr fill and preserve, the trusted and untrusted option 82
  branches, nonzero-giaddr forwarding without insertion, the echoed
  option removed, size limit, the destination set, reply addressing
  per the broadcast flag, a reply for a foreign giaddr or unknown
  transaction dropped: DH4-32 to DH4-45), the upstream allocator recording OFFER and ACK as lease records
  before the ACK is sent (DH4-59), proxy tests for the identifier
  rewrite and restore, the capped client lease and T1 and T2, local
  renewal before the upstream's T1 and the forward after it, RELEASE,
  DECLINE, INFORM and NAK under each mode (DH4-56 to DH4-60), the
  Framed-IP-Address conflict counted (DH4-63), restore replaying
  proxy bindings and dropping in-flight replies (DH4-59), the mode
  verifier (a RELAY profile without servers, a PROXY profile without
  a client lease, UNNUMBERED_PTP without link selection refused), and
  the arch test that no pipeline core file changed (DH4-61).
- Lab, Robot: tests/14-dhcp-relay-proxy from v0's 07 on the two-UP
  group of tests/03 with Kea 3 behind the core router and two Kea
  instances for failover: a relayed session comes online by
  bngblaster with the address from Kea; a proxied session comes
  online with the gateway as its server identifier and the capped
  client lease; Kea's lease carries the circuit id and remote id our
  relay added, in the portable format (store-extended-info); a
  bngblaster-inserted option 82 is discarded on a DISCARD profile
  and forwarded untouched on a KEEP profile; a pre-relayed request
  from the scripted client is forwarded without insertion and one at
  the hops threshold is dropped and counted; a proxied renewal before
  the upstream's T1 is answered without a packet reaching Kea and one
  after it reaches Kea with the upstream's identifier; a switchover
  mid-lease on both modes, renewals arriving through the new active
  member and answered or relayed from the same record, sessions-
  flapped 0 (DH4-62); a CP restart mid-lease with the proxy binding
  replayed and the next renewal served from it; the primary Kea
  stopped and the session coming up through the second (DH4-35 with
  fan-out); a RELEASE forwarded to Kea and the session gone; an
  upstream NAK ending the session; a Framed-IP-Address from RADIUS
  under RELAY counted and the Kea address kept (DH4-63).
