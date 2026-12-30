# Research note: PPPoE discovery, PPP, LCP, IPCP, PAP and CHAP (the pppoe frontend)

Written before implementation, per ADR 0024.

- Issue: vbng #138
- Phase 1 step or work package: step 4 of the phase 1 order of work is the aaa component; this note is the pppoe frontend that lands beside it (v0-parity-plan.md work package 4, "PPPoE and PPP with LCP echo offload", suites 04, 06, 22, 33), the second access protocol on the pipeline
- Feeds ADRs: one ADR, the frontend-supplied session entity at the install stage and the echo offload contract (the install, terminate and restore paths of the core name `ipoe_session` today, and the UP's KEEPALIVE_TIMEOUT report has no consumer); the pppoe profile module in the ADR 0030 shape; the design doc section mapping PP-n to code and tests; the step 4 implementation issues

## Question

Step 4 brings the second access protocol onto the pipeline: PPPoE
discovery and session on rfc2516, PPP and the LCP automaton on
rfc1661, IPCP on rfc1332 with the rfc1877 name server options, PAP
on rfc1334 and CHAP on rfc1994, with the LCP echo offloaded to the
UP as TR-459 R-27 to R-29 and R-106 to R-108 require. The contract
already carries a PppoeSession entity with LcpEchoOffload and
MssClamp, but the pipeline core builds an IpoeSession at the install
stage, deletes `ipoe_session` at terminate and checks for it on
restore, and nothing on the CP consumes the UP's KEEPALIVE_TIMEOUT
report. Without this note the frontend would be written from memory
and repeat what v0 learned on the rig (rule 11): the AC-Name was a
constant, the LCP echo lived in Go with fixed timers, the automaton
deviated from the rfc1661 table in four cells, a client's
Terminate-Request left the session and its dataplane state in place
until the echo generator noticed, and the PPP framing differences
between PPPoE and L2TP cost a day. This note reads the five RFCs
and the two that bear on them (rfc4638, rfc1662), the TR-459
sections on keepalive offload and PPPoE call flows, v0's code with
its provenance, bngblaster's client, and the pipeline's seam, and
records every requirement with a stable id, the options chosen, the
defects the rewrite must not reproduce, and the one seam change
step 4 needs.

## Sources read

- rfc2516 (PPPoE), in full: 3 (two stages, resources allocated only
  when the session exists), 4 (frame and payload formats: ethertypes,
  VER and TYPE, SESSION_ID with 0xffff reserved, LENGTH), 5 (tags, the
  unknown-tag rule), 5.1 PADI, 5.2 PADO, 5.3 PADR, 5.4 PADS and
  Service-Name-Error, 5.5 PADT, 6 (session stage framing: the payload
  is a PPP frame beginning with the Protocol-ID), 7 (LCP: magic
  RECOMMENDED, PFC NOT RECOMMENDED, FCS-Alternatives, ACFC and ACCM
  forbidden, MRU at most 1492, the AC SHOULD send Echo-Requests, LCP
  termination ends the PPPoE session), 8 (host retry behaviour), 9
  (AC-Cookie, service-name policies), Appendix A (every tag).
- rfc1661 (PPP), in full: 2 (encapsulation, Protocol field rules,
  MRU default 1500, padding), 3.4 to 3.7 (phases: what is discarded
  in each, authentication before Network, the termination rules), 4
  (the option negotiation automaton: 4.1 the transition table, 4.2
  states, 4.3 events, 4.4 actions, 4.5 loop avoidance, 4.6 counters
  and timers with their defaults), 5 (packet formats and the rules of
  each code: 5.1 to 5.9), 6 (options: 6.1 MRU, 6.2 Authentication-
  Protocol, 6.4 Magic-Number with its loop detection, 6.5 PFC, 6.6
  ACFC).
- rfc1332 (IPCP): 2 (differences from LCP: codes 1 to 7, timeouts
  wait for authentication), 2.1, 3.1 IP-Addresses deprecated, 3.2
  IP-Compression-Protocol, 3.3 IP-Address with the 0.0.0.0 request
  and the Configure-Nak reply, Appendix A.
- rfc1877 (IPCP name server options): 1, 1.1 primary DNS (129), 1.3
  secondary DNS (131); 1.2 and 1.4 NBNS read and rejected.
- rfc1334 (PAP, section 2 only; its CHAP section is superseded by
  rfc1994): 2 (CHAP MUST be offered before PAP), 2.1, 2.2.1
  Authenticate-Request and the repeated-request rule, 2.2.2 Ack and
  Nak.
- rfc1994 (CHAP), in full: 2 and 2.3 (secret and challenge
  requirements), 3 (MD5 required), 4.1 Challenge and Response with
  the identifier and value rules and the repeated-response rule, 4.2
  Success and Failure, Security Considerations.
- rfc4638 (PPP-Max-Payload), fetched into the corpus for this note:
  3, 4 (the tag MUST be echoed in PADO and PADS when the server can
  support it), 5.1 (the MRU rule: min of the tag and the interface
  MTU minus 8, only when the tag is present and above 1492), 5.2.
- rfc1662 (HDLC-like framing), fetched for the framing point: 3.1
  (Address 0xff, Control 0x03), 3.2 (ACFC: compressed fields are
  omitted on transmission and recognised by the first two octets on
  reception).
- rfc2661 (L2TP): 5.3 only, the one framing sentence: PPP frames
  reach the LAC "stripped of CRC, link framing and transparency
  bytes" and are forwarded in L2TP; the Address and Control octets
  are not named either way, which is the root of the rig surprise.
- rfc4679 (DSL Forum RADIUS VSAs), fetched: 1 and 3.3.1, 3.3.2 (the
  Agent-Circuit-Id and Agent-Remote-Id carried in the PPPoE Vendor-
  Specific tag, vendor 3561, sub-options 1 and 2, mapped to RADIUS).
  TR-101 itself is not in the corpus; the tag layout is taken from
  rfc4679's description and v0's parser, which the suites exercise.
- rfc1570 and rfc3817: section lists only; neither bears on the
  frontend (no LCP extension is negotiated at step 4; rfc3817 is the
  L2TP relay of discovery, phase 2).
- TR-459: 4.2.1 (keepalives: the CP must process and generate PPP
  keepalives, should offload them, and must process Echo-Replies
  until the UP takes over), 4.2.2 (keepalive offload is the
  recommended mode; the UP informs the CP of keepalive state
  changes), 4.4 (the PADO delay mechanism is unnecessary with one
  CP), 4.4.1 (the backup UP must not generate offloaded control
  packets), 4.4.3 (sessions tagged with their SGRP at establishment),
  4.4.6 (virtual MAC), 4.4.7 (UP independent actions include
  stopping offloaded control messages), 4.5.2.2 (CPRi programming
  for PPPoE: the traffic endpoint carries VLANs, port, PPPoE session
  id and MAC, programmed before IPCP ack), 4.5.16 (immediate session
  creation call flow, steps 1 to 13), 4.5.17 (delayed), 4.5.39
  (termination on LCP echo timeout), 4.5.40 (client-initiated LCP
  termination, "equally applies" to a PADT), 4.5.41 (server-
  initiated), 6.8.5 (PPP LCP Connectivity IE: offloaded echoes MUST
  NOT be redirected to the CP), 6.9.5 (PPPoE Session ID IE), 6.9.8
  (PPP LCP Magic Number IE: Tx and optional Rx magic), R-27, R-28,
  R-29, R-75, R-106, R-107, R-108.
- v0 (osvbng at bbcf9e00, 2026-09-12), with provenance in the v0
  section: pkg/pppoe/tags.go and cookie.go; pkg/ppp/fsm.go, lcp.go,
  auth.go, ipcp.go, phase.go, protocol.go, timewheel.go (ipv6cp.go
  skimmed, out of scope); internal/pppoe/component.go, session.go,
  setup.go, echo.go, lac.go; internal/ppp/dispatcher.go;
  internal/l2tp/ppp.go; pkg/southbound/sessions.go;
  pkg/config/subscriber/pppoe.go; docs/configuration/
  subscriber-groups.md (Group PPPoE, Group MSS Clamp) and l2tp.md
  (ppp-framing); tests/04-pppoe-local, 06-pppoe-radius, 22-mss-clamp
  and 33-pppoe-opdb-restore with their bngblaster and pppd configs;
  osvbng-context design/pppoe-architecture.md and decisions/0011-
  lcp-echo-offload.md as v0 design memory.
- Ours: internal/cp/pipeline/pipeline.go (Frontend, FrameContext,
  Trigger, Admission, Store, Journal, Locker, Allocator, Evidence,
  Commit, install, terminate, OnSessionsDropped, Tick, Restore),
  internal/cp/ipoe/ipoe.go, engine.go, delivery.go, module.go and
  yang/osvbng-ipoe.yang, internal/cp/pipeline/yang/osvbng-subscriber-
  management.yang (the ACCESS_PROTOCOL identity base),
  api/proto/osvbng/up/v1/session.proto (PppoeSession, LcpEchoOffload,
  MssClamp, IpoeSession, L2tpSession.ppp_hdr_skip), capability.proto
  (lcp_echo_offload), reports.proto (SessionEvent
  TYPE_KEEPALIVE_TIMEOUT), api/proto/osvbng/cpri/v1/cpri.proto
  (Protocol enum with PPPOE_DISCOVERY and PPPOE_SESSION, UpFrame,
  CpFrame, CircuitRef), api/proto/osvbng/journal/v1/journal.proto
  (Lease, SessionContext and its evidence oneof, Admission),
  internal/cp/bus/topics.go, internal/cp/server.go (no SessionEvent
  consumer); context/design/cp-admission-pipeline.md (Protocol
  frontends, Concurrency and failure), subscriber-management.md
  (The DHCPv4 profile; The session records, the lock and the one
  routine; Resilience contract), phase1-ipoe-plan.md (Order of
  work), up-contract.md (audit item 3), v0-parity-plan.md (PPPoE and
  PPP), research/dhcpv4-ipoe.md as the shape; ADRs 0021, 0024, 0026,
  0030, 0031.
- Oracles: bngblaster 0.9.30 source (code/bngblaster/src/
  bbl_access.c, bbl_tx.c, bbl_session.c, bbl_config.c,
  bbl_protocols.c) and its documentation sources
  (docs/_sources/configuration/pppoe, ppp, ppp_lcp,
  ppp_authentication, ppp_ipcp, sessions; docs/_sources/access/
  pppoe); pppd as v0 suite 33 drives it (tests/33-pppoe-opdb-
  restore/config/subscribers/ppp/peers/osvbng); accel-ppp-ng
  (accel-pppd/ppp/lcp_opt_accomp.c, ctrl/pppoe/pppoe.c) and
  osvbng-vpp (plugins/l2tpv2/l2tpv2_encap_raw.c, plugins/
  osvbng_pppoe/osvbng_pppoe_lac_tx.c) for the framing paragraph.
  Not read: xl2tpd source (not on this machine; what is recorded
  about it comes from v0's code comment and documentation, which the
  rig produced).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| PP-1 | Discovery holds no per-peer state; once a PPP session is established both the Host and the AC MUST allocate the resources for a PPP virtual interface | rfc2516 sec 3 | done | `TestPadsAllocatesAPerPairRandomSessionId`, `TestInstallUsesTheFrontendsEntity` |
| PP-2 | PADO, PADS, PADT and every session frame carry the peer's unicast address learned in discovery as DESTINATION_ADDR; SOURCE_ADDR MUST be the sender's MAC (ours is the circuit's local identity, the SRG virtual MAC under a group, built by the UP at inject) | rfc2516 sec 4; TR-459 4.4.6 | done | `TestPadoCarriesAcNameServiceNameCookieAndEchoesHostUniq`, `TestEndingSendsTheGoodbyePerCause` |
| PP-3 | ETHER_TYPE is 0x8863 for discovery and 0x8864 for the session; VER MUST be 0x1 and TYPE MUST be 0x1; a frame with any other VER or TYPE is not PPPoE and is dropped and counted | rfc2516 sec 4, 8 | done | `TestDiscoveryParseRejectsBadVersionTypeAndLength` |
| PP-4 | SESSION_ID is fixed for a session and defines it together with the two MACs; 0xffff is reserved and MUST NOT be used; LENGTH is the PPPoE payload length excluding the Ethernet and PPPoE headers and bounds the parse | rfc2516 sec 4 | done | `TestDiscoveryParseRejectsBadVersionTypeAndLength`, `TestPadsAllocatesAPerPairRandomSessionId` |
| PP-5 | A discovery tag of unknown TAG_TYPE MUST be ignored | rfc2516 sec 5 | done | `TestUnknownTagsAreIgnoredAndEndOfListEndsTheParse` |
| PP-6 | A PADI carries SESSION_ID 0x0000, exactly one Service-Name tag and at most 1484 octets including the PPPoE header (client rule the AC validates: a PADI failing it is dropped and counted, never answered) | rfc2516 sec 5.1 | done | `TestPadiRulesAreValidated` |
| PP-7 | A PADO is unicast to the Host with CODE 0x07 and SESSION_ID MUST be 0x0000; it MUST contain one AC-Name tag, a Service-Name tag identical to the PADI's, and any number of other Service-Name tags for other services offered | rfc2516 sec 5.2 | done | `TestPadoCarriesAcNameServiceNameCookieAndEchoesHostUniq`, `TestServiceNameErrorUnderAcceptListed`, `TestAcNameIsMandatory` |
| PP-8 | When the AC cannot serve the PADI it MUST NOT respond with a PADO (no circuit, no pppoe profile, group not active here, a service name the policy refuses, a malformed PADI) | rfc2516 sec 5.2 | done | `TestNoPadoWhenTheAcCannotServe`, `TestPadiIsRefusedWithoutTheCapabilityOnEveryMember` |
| PP-9 | A PADR is unicast to the AC with CODE 0x19, SESSION_ID MUST be 0x0000 and exactly one Service-Name tag (client rule the AC validates; a PADR failing it is dropped and counted) | rfc2516 sec 5.3 | done | `TestPadiRulesAreValidated`, `TestPadrNeedsAValidCookie` |
| PP-10 | On a PADR the AC generates a unique SESSION_ID and replies with a PADS (CODE 0x65) unicast to the Host with that SESSION_ID and exactly one Service-Name tag naming the accepted service | rfc2516 sec 5.4 | done | `TestPadsAllocatesAPerPairRandomSessionId`, `TestPadoCarriesAcNameServiceNameCookieAndEchoesHostUniq` |
| PP-11 | When the AC does not accept the Service-Name in the PADR it MUST reply with a PADS carrying a Service-Name-Error tag and SESSION_ID 0x0000 | rfc2516 sec 5.4 | done | `TestServiceNameErrorUnderAcceptListed` |
| PP-12 | A PADT may be sent by either side any time after the session is established, unicast, CODE 0xa7, SESSION_ID MUST name the session to terminate; no tags are required | rfc2516 sec 5.5 | done | `TestPadtEndsTheSessionWithNoReply`, `TestEndingSendsTheGoodbyePerCause` |
| PP-13 | After sending or receiving a PADT no further PPP traffic MUST be sent on that session, not even PPP termination packets | rfc2516 sec 5.5 | done | `TestPadtEndsTheSessionWithNoReply`, `TestEndingSendsTheGoodbyePerCause` |
| PP-14 | A peer SHOULD bring a session down with PPP itself (LCP Terminate-Request and Terminate-Ack) and MAY use the PADT when PPP cannot be used | rfc2516 sec 5.5 | done | `TestEndingSendsTheGoodbyePerCause`, `TestTerminateSequenceAndPadtAfterOneRestartTime` |
| PP-15 | Session frames are unicast with ETHER_TYPE 0x8864, CODE MUST be 0x00, SESSION_ID MUST NOT change and MUST be the discovery value; the payload is a PPP frame that begins with the PPP Protocol-ID: there is no HDLC Address or Control field in a PPPoE session frame | rfc2516 sec 6, App B; rfc1662 3.1 | done | `TestSessionFrameHasNoHdlcFields`, `TestDiscoveryParseRejectsBadVersionTypeAndLength` |
| PP-16 | The Magic-Number option is RECOMMENDED and the PFC option NOT RECOMMENDED | rfc2516 sec 7 | done | `TestPfcAcfcAccmFcsAreRejected`, `TestMagicNumberLoopDetection` |
| PP-17 | The AC MUST NOT request and MUST reject a request for FCS-Alternatives, ACFC or ACCM | rfc2516 sec 7 | done | `TestPfcAcfcAccmFcsAreRejected` |
| PP-18 | The MRU MUST NOT be negotiated larger than 1492, unless both sides exchanged PPP-Max-Payload in discovery, in which case the cap is the lesser of the tag and the interface MTU minus 8 | rfc2516 sec 7; rfc4638 sec 3, 5.1 | done | `TestMruIsCappedAt1492UnlessMaxPayload`, `TestMaxPayloadFitsThePortMtuOfEveryCircuit` (the MTU term: the commit refuses a `max-payload` above any of its circuits' port MTU minus 8, so min(tag, max-payload) is within it; tests/08 "A Max-Payload Over The Port's MTU Is Refused From Either Side") |
| PP-19 | The AC SHOULD occasionally send Echo-Request packets to determine the state of the session, since a Host may vanish without a Terminate-Request | rfc2516 sec 7 | done | `TestEntityCarriesTheOffloadWithBothMagics` (the UP generates them, the CP none) |
| PP-20 | When LCP terminates, the Host and the AC MUST stop using that PPPoE session; a new PPP session MUST return to discovery | rfc2516 sec 7 | done | `TestTerminateSequenceAndPadtAfterOneRestartTime`, `TestSessionIdQuarantine`, `TestMaxConfigureAbandons` |
| PP-21 | A Host that gets no PADO SHOULD resend the PADI with a doubled wait and, waiting for a PADS, resend the PADR then fall back to PADI: the AC never retransmits a PADO or PADS and relies on the client's retry | rfc2516 sec 8 | done | `TestDuplicatePadrReemitsOrReplaces`, `TestPadrNeedsAValidCookie` |
| PP-22 | The AC-Cookie SHOULD be uniquely regenerable from the PADR SOURCE_ADDR, for example an HMAC over the Host MAC with a key known only to the AC; the AC MAY use it to limit concurrent sessions for that address | rfc2516 sec 9 | done | `TestPadrNeedsAValidCookie`, `TestDuplicatePadrReemitsOrReplaces` |
| PP-23 | Service-name policy is one of two: never refuse a request on the Service-Name and always return the TAG_VALUE sent (RECOMMENDED), or accept only the zero-length Service-Name | rfc2516 sec 9 | done | `TestServiceNameErrorUnderAcceptListed`, `TestServiceNamesAreReadUnderAcceptListedOnly` |
| PP-24 | An End-Of-List tag MUST have TAG_LENGTH zero; it ends the parse and is never required | rfc2516 App A 0x0000 | done | `TestDiscoveryParseRejectsBadVersionTypeAndLength`, `TestUnknownTagsAreIgnoredAndEndOfListEndsTheParse` |
| PP-25 | A Host-Uniq tag received in a PADI or PADR MUST be included unmodified in the associated PADO or PADS; it is never interpreted | rfc2516 App A 0x0103 | done | `TestPadoCarriesAcNameServiceNameCookieAndEchoesHostUniq` |
| PP-26 | The AC MAY include an AC-Cookie in the PADO; a Host MUST return it unmodified in the PADR, so a PADR without a valid cookie is dropped and counted | rfc2516 App A 0x0104 | done | `TestPadrNeedsAValidCookie` |
| PP-27 | A Vendor-Specific tag MAY be silently ignored; the first four octets are the vendor id; the DSL Forum vendor 3561 sub-options 1 (Agent-Circuit-Id) and 2 (Agent-Remote-Id) are read as identification evidence and every other vendor is ignored | rfc2516 App A 0x0105; rfc4679 3.3.1, 3.3.2 | done | `TestVendorTagFillsTheEvidence` |
| PP-28 | A Relay-Session-Id tag received in any discovery packet MUST be included unmodified in any discovery packet sent as a response; the AC never adds one | rfc2516 App A 0x0110 | done | `TestRelaySessionIdIsEchoedUnmodified` |
| PP-29 | Service-Name-Error, AC-System-Error and Generic-Error data, when present and the first octet is nonzero, MUST be printable UTF-8 and is not NUL terminated | rfc2516 App A 0x0201, 0x0202, 0x0203 | done | `TestServiceNameErrorUnderAcceptListed` (the error tag is sent with no data) |
| PP-30 | When a PADI or PADR carries PPP-Max-Payload above 1492 and the server can support it, the tag MUST be echoed in the PADO and PADS; the LCP MRU cap then follows PP-18; absent or at most 1492, the 1492 constraint MUST stay | rfc4638 sec 4, 5.1 | done | `TestMaxPayloadIsEchoedWhenSupported`, `TestMruIsCappedAt1492UnlessMaxPayload` |
| PP-31 | A PPP Protocol field whose least significant bit of the least significant octet is not 1, or whose most significant octet's least significant bit is not 0, MUST be treated as an unrecognized Protocol | rfc1661 sec 2 | done | `TestProtocolFieldValidity`, `TestSessionFrameHasNoHdlcFields` |
| PP-32 | Non-LCP packets received during Link Establishment MUST be silently discarded; a Configure-Request received in the Authentication or Network-Layer phase returns the link to Link Establishment | rfc1661 3.4 | done | `TestNonLcpPacketsAreDiscardedOutsidePhase`, `TestConfigureRequestInOpenedRenegotiates` |
| PP-33 | Authentication MUST be requested with the Authentication-Protocol option during Link Establishment; advancement to the Network-Layer phase MUST NOT occur until authentication completes; on failure the authenticator SHOULD proceed to Link Termination; only LCP, authentication and link quality packets are allowed in the Authentication phase and all others MUST be silently discarded | rfc1661 3.5 | done | `TestAuthenticationProtocolOptionOrder`, `TestNonLcpPacketsAreDiscardedOutsidePhase`, `TestAuthenticationFailureTerminatesTheLink` |
| PP-34 | Authentication SHOULD NOT fail on timeout or lack of response alone; the authenticator SHOULD retransmit and proceed to Link Termination only after a number of attempts | rfc1661 3.5 note | done | `TestChallengeRetryOnTheRestartTimer` |
| PP-35 | Network-layer packets whose NCP is not Opened MUST be silently discarded; while LCP is Opened a packet of an unsupported protocol MUST be returned in a Protocol-Reject | rfc1661 3.6 | done | `TestNonLcpPacketsAreDiscardedOutsidePhase`, `TestSessionFrameHasNoHdlcFields` |
| PP-36 | The sender of a Terminate-Request SHOULD disconnect after Terminate-Ack or after the Restart counter expires; the receiver of a Terminate-Request SHOULD wait for the peer to disconnect and MUST NOT disconnect until at least one Restart time after sending the Terminate-Ack; non-LCP packets in the Termination phase MUST be silently discarded (disconnect, for PPPoE, is the PADT) | rfc1661 3.7; rfc2516 5.5 | done | `TestTerminateSequenceAndPadtAfterOneRestartTime`, `TestEndingSendsTheGoodbyePerCause` |
| PP-37 | The option negotiation automaton follows the state transition table exactly: the ten states, the events Up, Down, Open, Close, TO+, TO-, RCR+, RCR-, RCA, RCN, RTR, RTA, RUC, RXJ+, RXJ-, RXR and the actions of each cell; the Restart timer runs only in Closing, Stopping, Req-Sent, Ack-Rcvd and Ack-Sent | rfc1661 4.1, 4.2 | done | `TestAutomatonTransitionTable` |
| PP-38 | A Configure-Request received in the Opened state MUST be renegotiated immediately (This-Layer-Down, a new Configure-Request, the reply) | rfc1661 4.3 RCR | done | `TestConfigureRequestInOpenedRenegotiates` |
| PP-39 | An out of sequence or otherwise invalid Configure-Ack, Nak or Reject is silently discarded without affecting the automaton; a correctly formed one that arrives by a crossed connection SHOULD be logged | rfc1661 4.3 RCA, RCN | done | `TestInvalidAcksAreDiscarded`, `TestConfigureAckNakRejectRules` |
| PP-40 | A Terminate-Request does not override the local Open: the implementation MUST be prepared to receive a new Configure-Request afterwards without administrative intervention | rfc1661 4.3 RTR | done | `TestTerminateRequestDoesNotOverrideOpen` |
| PP-41 | On a permitted Code-Reject or Protocol-Reject (RXJ+) the implementation MUST stop sending the offending packet type; a catastrophic one (a Code-Reject of Configure-Request, a Protocol-Reject of LCP) terminates the connection (RXJ-) | rfc1661 4.3 RXJ | done | `TestCodeAndProtocolRejectHandling` |
| PP-42 | Initialize-Restart-Count sets the counter to Max-Configure or Max-Terminate and, when backoff is used, MUST reset the timeout period to its initial value; Zero-Restart-Count MUST set the timeout to a value that lets the peer process the Terminate-Ack before the automaton proceeds | rfc1661 4.4 irc, zrc | done | `TestRestartCountersAndZeroRestartCount` |
| PP-43 | Loop detection or a higher-level timeout SHOULD bound a negotiation that does not converge | rfc1661 4.5 | done | `TestMaxConfigureAbandons`, `TestChallengeRetryOnTheRestartTimer`, `TestAuthenticationProtocolOptionOrder` (a Reject of the Authentication-Protocol closes the link) |
| PP-44 | The Restart timer MUST be configurable and SHOULD default to 3 s; Max-Terminate MUST be configurable and SHOULD default to 2; Max-Configure MUST be configurable and SHOULD default to 10; Max-Failure MUST be configurable and SHOULD default to 5, after which further Configure-Naks for peer options become Configure-Rejects and locally desired options are no longer appended | rfc1661 4.6 | done | `TestProfileDefaultsAndRangesAreTheSpecs`, `TestMaxFailureTurnsNaksIntoRejects`, `TestMaxConfigureAbandons` |
| PP-45 | An LCP packet with an unknown Code is answered with a Code-Reject; a packet with an invalid Identifier or Length is silently discarded without affecting the automaton; Length MUST NOT exceed the MRU and octets beyond it are padding | rfc1661 sec 5 | done | `TestLcpPacketRules`, `TestCodeAndProtocolRejectHandling`, `TestNonLcpPacketsAreDiscardedOutsidePhase` |
| PP-46 | Link Configuration, Link Termination and Code-Reject packets (codes 1 to 7) are always sent as if no options were negotiated | rfc1661 sec 5 | done | `TestLcpPacketRules` (no option changes what is sent: PFC and ACFC are never negotiated) |
| PP-47 | An implementation wishing to open MUST transmit a Configure-Request; options SHOULD NOT be included at their default values; the Identifier MUST change whenever the options change or after a valid reply to a previous request; on reception an appropriate reply MUST be transmitted | rfc1661 5.1 | done | `TestLcpPacketRules`, `TestMruIsCappedAt1492UnlessMaxPayload`, `TestConfigureAckNakRejectRules` |
| PP-48 | When every option is recognizable and acceptable a Configure-Ack MUST be sent; its options MUST NOT be reordered or modified; a received Configure-Ack MUST match the last request's Identifier and its options MUST exactly match the last request, else it is silently discarded | rfc1661 5.2 | done | `TestConfigureAckNakRejectRules` |
| PP-49 | When every option is recognizable but some values are unacceptable a Configure-Nak MUST be sent with only those options, not reordered, each single-instance option modified to an acceptable value; boolean options MUST be Rejected instead; an option the sender wants but the peer omitted MAY be appended; a received Nak MUST match the last request's Identifier and the implementation MUST handle a changed option length | rfc1661 5.3 | done | `TestConfigureAckNakRejectRules`, `TestMruIsCappedAt1492UnlessMaxPayload`, `TestPfcAcfcAccmFcsAreRejected`, `TestIpcpAddressNegotiation` |
| PP-50 | Options that are not recognizable or not negotiable MUST be returned in a Configure-Reject with only those options, not reordered or modified; a received Reject MUST match the last request's Identifier and its options MUST be a proper subset of the last request; the next request MUST NOT include a rejected option | rfc1661 5.4 | done | `TestConfigureAckNakRejectRules`, `TestMagicNumberLoopDetection`, `TestMruIsCappedAt1492UnlessMaxPayload` |
| PP-51 | A close SHOULD be signalled with Terminate-Request, repeated until Terminate-Ack, the lower layer going down or Max-Terminate sends; on receiving a Terminate-Request a Terminate-Ack MUST be transmitted with the request's Identifier; an unelicited Terminate-Ack means the peer is Closed or Stopped and needs renegotiation | rfc1661 5.5 | done | `TestLcpPacketRules`, `TestTerminateSequenceAndPadtAfterOneRestartTime`, `TestAutomatonTransitionTable` |
| PP-52 | An unknown Code MUST be reported with a Code-Reject whose Identifier changes per send and whose copy of the rejected packet MUST be truncated to the peer's MRU; on receiving a Code-Reject of a fundamental code the implementation SHOULD report the problem and drop the connection | rfc1661 5.6 | done | `TestCodeAndProtocolRejectHandling` |
| PP-53 | An unknown PPP Protocol while LCP is Opened MUST be reported with a Protocol-Reject (the rejected protocol and the packet truncated to the peer's MRU, Identifier changed per send); on receiving a Protocol-Reject the implementation MUST stop sending that protocol at the earliest opportunity; a Protocol-Reject received outside Opened SHOULD be silently discarded | rfc1661 5.7 | done | `TestCodeAndProtocolRejectHandling`, `TestSessionFrameHasNoHdlcFields` |
| PP-54 | An Echo-Request received in LCP Opened MUST be answered with an Echo-Reply that copies the Identifier and carries the responder's own Magic-Number; Echo packets MUST only be sent in Opened and received outside Opened SHOULD be silently discarded; the Magic-Number field MUST be zero until the option is negotiated | rfc1661 5.8 | done | `TestEchoRequestIsAnsweredInOpenedOnly`, `TestMagicNumberLoopDetection`, `TestCpAnswersEchoesBetweenOpenedAndInstall` |
| PP-55 | A received Discard-Request MUST be silently discarded; Discard-Requests MUST only be sent in Opened | rfc1661 5.9 | done | `TestDiscardRequestIsSilentlyDiscarded` |
| PP-56 | An option absent from a Configure-Request takes its default; a negotiable option with an invalid or unrecognized Length SHOULD draw a Configure-Nak carrying the desired option; an option whose Data extends beyond the Information field discards the whole packet silently | rfc1661 sec 6 | done | `TestConfigureAckNakRejectRules`, `TestMruIsCappedAt1492UnlessMaxPayload`, `TestIpcpRejectsCompressionAndDeprecatedOptions` |
| PP-57 | The MRU option states a receive capability with default 1500; an implementation that requests smaller packets MUST still receive a full 1500 octet Information field; the peer is not required to maximize use of a larger MRU | rfc1661 6.1 | done | `TestMruIsCappedAt1492UnlessMaxPayload` |
| PP-58 | A Configure-Request MUST NOT include more than one Authentication-Protocol option; the most desirable protocol SHOULD be tried first and the next on Configure-Nak; a Configure-Ack of the option is the peer's agreement to authenticate with it | rfc1661 6.2 | done | `TestAuthenticationProtocolOptionOrder` |
| PP-59 | The Magic-Number MUST be chosen before it is requested, as randomly as possible; a Configure-Request whose Magic equals the one in our last request MUST be Configure-Nak'd with a different value; a Configure-Nak whose Magic equals our last Nak means a new Magic MUST be chosen; having requested Magic we MUST NOT Configure-Reject the peer's; a Configure-Reject of ours SHOULD be treated as success; a Magic of zero MUST be Nak'd if not Rejected; Echo and Discard packets MUST carry the negotiated Magic and received ones SHOULD be inspected: our own value means a loop, any value other than ours, the peer's or zero means a misconfigured link | rfc1661 6.4 | done | `TestMagicNumberLoopDetection` |
| PP-60 | By default two-octet Protocol fields MUST be transmitted; compressed Protocol fields MUST NOT be sent unless PFC was negotiated, and then both forms MUST be accepted; LCP packets never compress the Protocol field | rfc1661 6.5 | done | `TestSessionFrameHasNoHdlcFields`, `TestProtocolFieldValidity`, `TestPfcAcfcAccmFcsAreRejected` |
| PP-61 | By default Address and Control fields appropriate to the framing MUST be transmitted; a compressed frame received without ACFC negotiated MAY be silently discarded; LCP packets never compress them; for PPPoE the framing has no such fields (PP-15) and ACFC MUST be rejected (PP-17) | rfc1661 6.6; rfc1662 3.2 | done | `TestPfcAcfcAccmFcsAreRejected`, `TestSessionFrameHasNoHdlcFields` |
| PP-62 | IPCP uses codes 1 to 7 only and Code-Rejects the rest; IPCP packets received before the Network-Layer phase are silently discarded; an IPCP exchange MUST be prepared to wait for authentication before timing out and SHOULD give up only after a configurable time | rfc1332 sec 2 | done | `TestIpcpWaitsForAuthentication`, `TestNonLcpPacketsAreDiscardedOutsidePhase`, `TestCodeAndProtocolRejectHandling` |
| PP-63 | IP datagrams (protocol 0x0021) are carried only once IPCP is Opened | rfc1332 2.1 | done | `TestIpcpWaitsForAuthentication`, `TestIpcpAddressNegotiation` (the entity, which forwards, exists at the Configure-Ack) |
| PP-64 | The deprecated IP-Addresses option (1) SHOULD NOT be sent; a received one is Configure-Rejected | rfc1332 3.1 | done | `TestIpcpRejectsCompressionAndDeprecatedOptions` |
| PP-65 | IP-Compression-Protocol (2) defaults to no compression; a request for it is Configure-Rejected (the dataplane forwards uncompressed IP only) | rfc1332 3.2 | done | `TestIpcpRejectsCompressionAndDeprecatedOptions` |
| PP-66 | An IP-Address option (3) of 0.0.0.0 requests that the peer provide the address, answered with a Configure-Nak carrying it; when the remote address must be negotiated and the peer omitted the option, the option SHOULD be appended to a Configure-Nak; a Nak'd value must be acceptable as the peer's address; a request for an address other than the one assigned is Nak'd with the assigned one | rfc1332 3.3 | done | `TestIpcpAddressNegotiation` |
| PP-67 | Primary (129) and Secondary (131) DNS Server Address options are negotiated independently and are identical in format to IP-Address: 0.0.0.0 is an explicit request answered by Configure-Nak with the server's address; the primary SHOULD be tried before the secondary; NBNS (130, 132) are Configure-Rejected | rfc1877 1, 1.1, 1.3 | done | `TestDnsOptionsFromThePoolOrRejected`, `TestIpcpRejectsCompressionAndDeprecatedOptions` |
| PP-68 | An implementation that includes CHAP MUST offer to negotiate it prior to PAP | rfc1334 sec 2 | done | `TestAuthenticationProtocolOptionOrder` |
| PP-69 | The authenticator SHOULD expect an Authenticate-Request; on reception some Authenticate reply MUST be returned; repeated Authenticate-Requests after the Authentication phase completed MUST be allowed and MUST return the same reply Code (the message MAY differ); an Authenticate-Request in any other phase MUST be silently discarded | rfc1334 2.2.1 | done | `TestPapRequestAckNak`, `TestRepeatedResponseReturnsTheSameCode`, `TestNonLcpPacketsAreDiscardedOutsidePhase` |
| PP-70 | A recognizable and acceptable Peer-ID and Password draw an Authenticate-Ack; otherwise an Authenticate-Nak MUST be sent and the authenticator SHOULD terminate the link; the reply Identifier MUST be copied from the request; the Message MUST NOT affect protocol operation | rfc1334 2.2.2 | done | `TestPapRequestAckNak`, `TestVendorTagFillsTheEvidence` |
| PP-71 | When the Authenticate-Nak is lost, the LCP Terminate-Request and Terminate-Ack that follow are the alternative indication of failure, so a failed PAP is followed by LCP termination | rfc1334 2.2.1 note | done | `TestAuthenticationFailureTerminatesTheLink`, `TestPapRequestAckNak` |
| PP-72 | The CHAP secret MUST be at least one octet; each Challenge Value SHOULD be unique and unpredictable, with global and temporal uniqueness | rfc1994 2.3 | done | `TestChapChallengeResponseSuccessFailure`, `TestChallengeRetryOnTheRestartTimer` (the password leaf is at least one octet by length) |
| PP-73 | Algorithm 5, CHAP with MD5, is the one value required to be implemented and the one offered | rfc1994 sec 3 | done | `TestChapChallengeResponseSuccessFailure`, `TestAuthenticationProtocolOptionOrder` |
| PP-74 | The authenticator MUST transmit a Challenge; additional Challenges MUST be sent until a valid Response is received or a retry counter expires; the Identifier MUST change with each Challenge and the Challenge Value MUST change with each Challenge | rfc1994 4.1 | done | `TestChallengeRetryOnTheRestartTimer` |
| PP-75 | On a Response the authenticator MUST send a Success or a Failure; repeated Responses during the Network-Layer phase MUST be allowed, and a Response carrying the current Challenge Identifier MUST return the same reply Code previously returned for that Challenge (the message MAY differ); Responses in any other phase MUST be silently discarded; a Response whose Identifier is not the Challenge's is invalid | rfc1994 4.1 | done | `TestRepeatedResponseReturnsTheSameCode`, `TestChapChallengeResponseSuccessFailure`, `TestChallengeRetryOnTheRestartTimer` |
| PP-76 | The Response Value is the MD5 hash over the Identifier, the secret and the Challenge Value concatenated in that order (16 octets); the Name field identifies the sender and ours in the Challenge is the AC-Name | rfc1994 4.1 Value, Name | done | `TestChapChallengeResponseSuccessFailure`, `TestCredentialsReachTheProvider` |
| PP-77 | A Response Value equal to the expected value MUST draw a Success; an unequal one MUST draw a Failure and the authenticator SHOULD terminate the link; the reply Identifier MUST be copied from the Response; the Message MUST NOT affect operation | rfc1994 4.2 | done | `TestChapChallengeResponseSuccessFailure`, `TestAuthenticationFailureTerminatesTheLink` |
| PP-78 | A Challenge MAY be repeated at any time during the Network-Layer phase; the option taken is no re-challenge, so the peer is never challenged after Success | rfc1994 sec 2, 4.1 | n/a | Re-challenge is a MAY and is not performed (options section, CHAP re-challenge); a Challenge after Success never leaves the CP |
| PP-79 | Counters of authentication failure SHOULD NOT be reset until successful authentication or termination of the failed link; authentication is one-way here, so the mutual-secret rule does not apply | rfc1994 Security Considerations | done | `TestAuthenticationFailureTerminatesTheLink`, `TestRepeatedResponseReturnsTheSameCode` |
| PP-80 | The SCi MUST support requesting and confirming the offload of PPP keepalive generation and processing, including the generation of and response to Echo-Request and the processing of Echo-Reply, per session | TR-459 R-27 | done | `TestEntityCarriesTheOffloadWithBothMagics` (the Apply's EntityStatus confirms it, the plugin issue's suite) |
| PP-81 | The SCi MUST support disabling the keepalive offload per session | TR-459 R-28 | done | `TestEchoIntervalZeroDisablesTheOffloadAndTheCpAnswers`, `TestProfileDefaultsAndRangesAreTheSpecs` |
| PP-82 | The SCi MUST support advertising the presence of the keepalive offload capability | TR-459 R-29 | done | `TestCapabilitiesAreKeptPerAssociation`, `TestPadiIsRefusedWithoutTheCapabilityOnEveryMember` |
| PP-83 | The CP MUST support PPP keepalive processing: the generation of and response to Echo-Request and the processing of Echo-Reply, and must process Echo-Replies until the UP takes over the offload for a session | TR-459 R-75, 4.2.1 | done | `TestCpAnswersEchoesBetweenOpenedAndInstall`, `TestEchoIntervalZeroDisablesTheOffloadAndTheCpAnswers` (the generation half is the offload's, ADR 0032) |
| PP-84 | The UP MUST be able to support the keepalive offload, per session | TR-459 R-106, R-107 | done | `TestLcpEchoOffloadBitFollowsTheDriver`, `TestPppoeSessionProgramsThePlugin`, `TestKeepaliveTimeoutsBecomeSessionEvents`; tests/07-pppoe-local "The UP Answers The Echoes And The CP Sees None"; bng_pppoe's rig scenario (osvbng-vpp perf/pppoe-baseline.sh) |
| PP-85 | A UP MUST NOT generate offloaded keepalive messages for a session that is in backup state; the backup UP fully implements every other aspect of the session state | TR-459 R-108, 4.4.1 | done | `TestSrgStateMarksTheGroupsPortsBackupInThePppoePlugin`; tests/10-pppoe-switchover "Only The Active Member Generates And Answers Echoes", "Echoes Stop On The Backup And Start On The New Active", "Switchover Back To up1 Moves The Echoes Back", and the activation announce of ADR 0035 in "Switchover To up2 Announces The Session At Once" and "Switchover Back To up1 Announces The Session At Once" |
| PP-86 | When LCP echo is offloaded on the UP, the echo hellos MUST NOT be redirected to the CP | TR-459 6.8.5 | done | tests/07-pppoe-local "The UP Answers The Echoes And The CP Sees None"; bng_pppoe_input.c answers and consumes echoes of a session with the offload enabled and punts nothing of them |
| PP-87 | The offload carries the Tx Magic Number (ours, used in generated keepalives) and optionally the Rx Magic Number (the peer's, against which received keepalives are verified when present) | TR-459 6.9.8 | done | `TestEntityCarriesTheOffloadWithBothMagics`, `TestRestoredContextRebuildsTheEntityFromTheRecord`; `make proto-breaking` |
| PP-88 | The dedicated CPRi and session state for a PPPoE session is programmed with the VLANs, logical port, PPPoE session id and MAC before address assignment (prior to the IPCP ack); termination on echo timeout, on the client's Terminate-Request or PADT, and on the server's own Terminate-Request each ends with the session deleted on the SCi and an accounting stop | TR-459 4.5.2.2, 4.5.16, 4.5.39, 4.5.40, 4.5.41 | done | `TestInstallUsesTheFrontendsEntity`, `TestKeepaliveTimeoutEndsTheSessionThroughTheRoutine`, `TestEndingIsCalledOncePerEndingAfterTheDeletions`, `TestTerminateSequenceAndPadtAfterOneRestartTime` (the accounting stop is RAD-79's row) |
| PP-89 | Before any IPv6 packet is sent PPP MUST reach the Network-Layer phase and IPv6CP MUST reach Opened; exactly one IPv6 packet is carried per frame under Protocol 0x0057; an IPv6 datagram of a session whose IPv6CP is not Opened is discarded (rfc1661 3.6) | rfc5072 sec 2; rfc1661 3.6 | done | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply` (0x0057 before Opened discarded and counted); tests/07 "An IPv4-Only Client Rejects IPv6CP And Comes Up IPv4-Only"; bng_pppoe's `ip6 no session` drop |
| PP-90 | A PPP link supporting IPv6 MUST allow an Information field at least as large as the IPv6 minimum link MTU (1280 octets); the MRU rule of PP-18 (1492, or PPP-Max-Payload) satisfies it and a peer MRU below 1280 refuses the IPv6 half | rfc5072 sec 2; rfc8200 sec 5 | done | `TestPeerMruBelow1280RefusesTheIpv6Half` |
| PP-91 | IPv6CP is LCP's mechanism under Protocol 0x8057 with Codes 1 to 7 only (other Codes draw a Code-Reject); IPv6CP packets received before the Network-Layer phase are silently discarded; an implementation waits for Authentication to finish before timing out on a Configure-Request | rfc5072 sec 3 | done | `TestIpv6cpIsLcpWithCodesOneToSeven` |
| PP-92 | A Configure-Request MUST contain exactly one Interface-Identifier option (type 1, length 10); the identifier MUST be unique within the PPP link; the tentative identifier SHOULD be unique to the link and reproducible across initialisations; derived from an EUI-48 by inserting ff:fe and inverting the u bit (case 1), from another source of uniqueness with u = 0 (case 2), or random with u = 0 (case 3); zero only when no source exists | rfc5072 4.1 | done | `TestIpv6cpUsesTheGroupsEui64AndRefusesAnUngroupedPort` (ours the modified EUI-64 of the group's virtual MAC, one option per request, the ungrouped port refused); tests/07 "The Dual-Stack Subscriber Holds A SLAAC Prefix And A Delegated Prefix" |
| PP-93 | On a received Interface-Identifier compared with our last request's: different and zero, Configure-Nak with a non-zero suggestion different from ours (u = 0 unless an EUI-derived value is given for the peer's exclusive use); different and non-zero, the identifier MUST be acknowledged (Configure-Ack); equal and non-zero, a Configure-Nak with a different non-zero value MUST be sent; both zero, the negotiation MUST be terminated with a Configure-Reject carrying zero | rfc5072 4.1 | done | `TestIpv6cpInterfaceIdentifierRules` (the four responses) |
| PP-94 | A new Configure-Request SHOULD NOT be sent until normal processing would send it; it MUST NOT contain the Interface-Identifier option after a valid Configure-Reject of it; a Configure-Nak whose suggestion differs from the one in our last Nak MUST be adopted in the next request; a suggestion equal to our last Nak means a new identifier MUST be chosen and SHOULD be sent | rfc5072 4.1 | done | `TestIpv6cpInterfaceIdentifierRules` (the Reject dropping the option; a Nak of ours repeats it, ours is the group's and not negotiable, the recorded deviation of the Decided paragraph) |
| PP-95 | When the peer's Configure-Request omits the Interface-Identifier option and negotiation is required, the option SHOULD be appended to a Configure-Nak with a value acceptable as the peer's (different from ours); if the next request still omits it the peer MUST NOT be Nak'd with it again (its implementation does not support the option) | rfc5072 4.1 | done | `TestIpv6cpInterfaceIdentifierRules` (the appended option once, the second omission refused) |
| PP-96 | By default an implementation SHOULD attempt to negotiate the interface identifier for its end; no default value is assumed when none can be negotiated | rfc5072 4.1 | done | `TestIpv6cpUsesTheGroupsEui64AndRefusesAnUngroupedPort` (always negotiated; a peer that rejects ours leaves the family refused, no default assumed) |
| PP-97 | The negotiated identifier forms the local end's link-local address (fe80::/64 plus the identifier, the 54 bits between zero); the peer MAY use other identifiers for its global addresses (rfc4941) and it SHOULD NOT be assumed that the negotiated one is used for them; DAD is redundant on the link-local and RECOMMENDED off (DupAddrDetectTransmits 0) for global addresses when the advertised prefixes are exclusive to the PPP link and the router configures no address from them | rfc5072 sec 5; rfc4941 | done | `TestIpv6cpUsesTheGroupsEui64AndRefusesAnUngroupedPort` (the peer's link-local as the entity's next hop), `TestPppoeSessionProgramsTheIpv6MembersAndTheLinkRa` (the SLAAC /64 admitted whole, no address assumed); tests/07 "Traffic Forwards Both Ways Through The Plugin" |
| PP-98 | The Prefix Information option (type 3, length 4): Prefix Length, L, A, Valid Lifetime, Preferred Lifetime (MUST NOT exceed the valid one), the bits beyond the prefix length zero; a router SHOULD NOT send one for the link-local prefix; it appears in RAs only | rfc4861 4.6.2 | done | `TestLinkRaPrefixesAreChecked` (preferred at or below valid, a /64 for A), `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply` (the entity's prefix with A set and L clear); tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option" |
| PP-99 | Host SLAAC on a Prefix Information option: ignored unless A = 1, unless the preferred lifetime is at most the valid one, unless the prefix length plus the interface identifier length equals 128 (a /64 for PPP's 64-bit identifier); an address is formed from the prefix and an interface identifier of the link and refreshed by later advertisements of the same prefix (the two-hour rule for a shortened valid lifetime); the prefix MUST be enabled for processing by default | rfc4862 5.5, 5.5.3 | done | `TestSlaacPoolMustBeAPdPoolOfLength64`, `TestOfferAndBindSlaac`; tests/07 "The Dual-Stack Subscriber Holds A SLAAC Prefix And A Delegated Prefix" (the client's address formed from the advertised /64) |
| PP-100 | Neighbor Discovery handles a point-to-point link like a multicast link: multicast is trivially provided and the interfaces carry link-local addresses; the RA's IP source MUST be the link-local of the sending interface, the destination all-nodes or the solicitor, hop limit 255 | rfc4861 3.2, 4.2, 6.2.6 | done | `TestPppoeSessionProgramsTheIpv6MembersAndTheLinkRa` (the RA per link on bng_srg); tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option" (source the group's link-local, destination all-nodes, hop limit 255, framed in the session) |
| PP-101 | The Source Link-Layer Address option of an RS or RA and the Target Link-Layer Address option of an NA are used on link layers that have addresses (SHOULD in an RS, MUST in an NA to a multicast NS, MAY omitted in an RA); PPP has no link-layer address, so no link-layer option is sent over a PPP link and one received is ignored | rfc4861 4.1, 4.2, 4.4, 4.6.1, 7.2.4 | done | tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option" (no Source Link-Layer Address option), "An NS For The Gateway's Link-Local Over The Link Is Answered Without A Link-Layer Option" (no Target Link-Layer Address option); vbng-vpp #17 and #18 (bng_srg's PPP detection by the PPP protocol and the PPPoE ethertype) |
| PP-102 | The RA's variables apply per advertising interface: MaxRtrAdvInterval 4 to 1800 (default 600), MinRtrAdvInterval 0.33 x Max, AdvDefaultLifetime 0 or Max to 9000, the initial burst of MAX_INITIAL_RTR_ADVERTISEMENTS at most MAX_INITIAL_RTR_ADVERT_INTERVAL apart, an RS answered after a 0 to MAX_RA_DELAY_TIME delay, a backup member sending none; on a PPP link the advertising interface is the PPP link itself | rfc4861 6.2.1, 6.2.4, 6.2.6; rfc9568 6.4.2 | done | `TestPppoeSessionProgramsTheIpv6MembersAndTheLinkRa` (the RA state per link, re-applied in place on a change, removed before the session); tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option" (two RAs at most the interval apart); tests/10 "The Link's RA Comes From The Active Member Only" |
| PP-103 | AdvValidLifetime and AdvPreferredLifetime of an advertised prefix are per prefix, the preferred one MUST NOT exceed the valid one; an RA's prefix lifetimes are re-advertised as fixed values each interval | rfc4861 6.2.1; rfc4862 5.5.3 | done | `TestLinkRaPrefixesAreChecked`; tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option" (the profile's lifetimes on every RA) |
| PP-104 | The NS for the router's link-local and global addresses over the PPP link are answered from the targeted address with R = 1, S = 1 to a unicast solicitor, O = 1, no proxy for other targets, received NAs never create an entry; a backup member answers nothing | rfc4861 7.1.1, 7.2.3, 7.2.4; TR-459 6.2.2 | done | tests/07 "An NS For The Gateway's Link-Local Over The Link Is Answered Without A Link-Layer Option" (R, S and O set, from the targeted address, framed in the session); tests/10 "The Gateway Answers A Ping From The Active Member Only" (the backup answers nothing); vbng-vpp #18 |
| PP-105 | DHCPv6 over PPP is DHCPv6 on the PPP link: the client's messages come from its link-local to ff02::1:2 and are answered to that source from an address of the link (the server's link-local), UDP 547 to 546; the rfc9915 server rules are those of the step 6 engine (DH6-1 to DH6-233) | rfc9915 7.1, 7.2, 18.3 (as research/dhcpv6-ipoe.md reads them); rfc5072 App A | done | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply` (the in-band Solicit with Rapid Commit and IA_PD, the Reply in the session from our link-local, the Release), `TestParseDatagramIsParseWithoutTheEthernetWalk`; tests/07 "The Dual-Stack Subscriber Holds A SLAAC Prefix And A Delegated Prefix" |
| PP-106 | PPPoEv6 session creation: the RG's IPv6CP Configure-Request, the CP obtaining the addresses and prefixes from the local server or AAA VSAs, a session modification programming the forwarding rules and the redirect of DHCPv6 and SLAAC requests before the IPv6CP Configure-Ack, then DHCPv6 or SLAAC with the RA in the SLAAC case | TR-459 4.5.18 steps 10 to 14 | done | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply`, `TestRestoredContextRebuildsIpv6cpFromTheRecord`, `TestIpv4OnlyPeerAndPrefixlessAndIpv6OnlyLinks`; tests/07 "An IPv4-Only Client Rejects IPv6CP And Comes Up IPv4-Only" |
| PP-107 | Framed-Interface-Id is the IPv6 interface identifier to be configured for the user (an Access-Accept MAY carry it); it MUST be sent in the Access-Request as a hint once the Interface-Identifier option has been negotiated, which has not happened when a PPPoE Access-Request leaves (Authentication precedes IPv6CP) | rfc3162 2.2 | done | `TestFramedInterfaceIdIsTheNakSuggestion`, `TestAcceptReadsTheIPv6Attributes`, `TestAccessRequestPerArm` (never in a PPPoE Access-Request) |
| PP-108 | Framed-IPv6-Prefix is a prefix and its corresponding route to be configured for the user, for authorization and accounting of addresses assigned by SLAAC; it may appear with Delegated-IPv6-Prefix in one Accept, which carries the prefix delegated to the user's network | rfc3162 2.3; rfc6911 2.1; rfc4818 sec 1 | done | `TestAcceptReadsTheIPv6Attributes`, `TestLocalUserIPv6Leaves`; tests/06 "RADIUS Assigns The SLAAC And Delegated Prefixes By Attribute", "Accounting Start Reached The Server With The Session's Identity" (Framed-IPv6-Prefix on the Start), "The Client's Terminate-Request Ends The Session With A Stop Carrying The Final Counters" (Delegated-IPv6-Prefix on the Stop) |
| PP-109 | Framed-IPv6-Pool names the pool an IPv6 prefix is assigned from, for SLAAC prefix pools; Delegated-IPv6-Prefix-Pool is restricted to prefix delegation pools and Stateful-IPv6-Address-Pool to DHCPv6 address pools; a NAS without multiple prefix pools MUST ignore Framed-IPv6-Pool | rfc3162 2.6; rfc6911 2.4, 2.5 | done | `TestAcceptReadsTheIPv6Attributes` (Framed-IPv6-Pool the SLAAC pool, Delegated-IPv6-Prefix-Pool the PD pool, Stateful-IPv6-Address-Pool the IA_NA pool; the IA_NA fallback of step 6 gone); tests/06 "The Veesix VSA Selects The Service Profile And An Idle Session Ends With Idle-Timeout" (user2's pools by name) |
| PP-110 | A CE router's PPP WAN MUST support IPv6 over PPP, and IPCP and IPV6CP MUST be treated as independent of each other; it MUST support SLAAC, MUST request IA_NA when the RA's M flag is 1 and MUST initiate prefix delegation when M or O is 1 | rfc7084 4.2 WLL-2, WLL-3, WAA-1, WAA-6, WPD-4 | n/a | binds the CPE; relied on by the design: a Protocol-Reject of one NCP leaves the other, the RA's flags select the DHCPv6 exchange |
| PP-111 | The MSS option value SHOULD be the effective MTU decreased by only the fixed IP and TCP headers (20 and 20 for IPv4, 40 and 20 for IPv6) and SHOULD NOT be decreased for IP or TCP options; the sender MUST reduce its data for the options it includes. The clamp's auto values are the link MTU minus 40 for IPv4 and minus 60 for IPv6 | rfc6691 sec 2, 4; rfc879 sec 13; rfc9293 3.7.1 | done | `TestMssClampDerivesFromTheLinkMtu`, `TestServicesCarryTheClampBesideTheStatsInterval`; tests/08 "The Session's MSS Clamp Follows The Negotiated MRU", "At 1492 The Clamp Is 1452 And A Home LAN's SYN Is Rewritten" |
| PP-112 | The MSS option may be sent in the initial connection request (a segment with SYN set) and MUST NOT be sent in other segments; without it any segment size is allowed and the receiver assumes a default send MSS of 536 for IPv4 or 1220 for IPv6. The rewrite reads SYN segments only, lowers an option that is present and never adds one | rfc9293 3.2 (MUST-65), 3.7.1 (MUST-15) | done | bng_tcp_mss.h (vbng-vpp #19); tests/08 "The Session's MSS Clamp Follows The Negotiated MRU" (the SYN and the SYN-ACK rewritten, the UDP streams of the suite untouched); the perf rig's syn scenario |
| PP-113 | The MSS is announced by the data receiver to the data sender independently in each direction and bounds what that receiver accepts; the effective send MSS MUST be the smaller of the received MSS and what the IP layer permits. The clamp lowers an option above the bound, never raises one below it, and runs on SYNs in both directions, since segments cross the subscriber's link both ways | rfc879 sec 3; rfc9293 3.7.1 (MUST-16, MUST-67) | done | tests/08 "The Session's MSS Clamp Follows The Negotiated MRU" (65535 to 1460 upstream, the SYN-ACK to 1460 downstream, 1400 untouched); tests/10 "The Clamp Is On Both Members And The Active Rewrites The SYN", "The Clamp Follows The Move To up2", "The Clamp Follows The Move Back To up1"; tests/04 "An IPoE Session Clamps To Ethernet" |
| PP-114 | The checksum covers the header and the text, options included; option-length counts the kind and length octets and MUST be included in every option but End of Option List and No-Operation; option space past End of Option List MUST be zero padding. A rewritten option updates the checksum incrementally; the walk ends at End of Option List, skips No-Operation and leaves a segment with a malformed option (a length under 2 or past the data offset) untouched | rfc9293 3.1, 3.2 (MUST-68, MUST-69) | done | bng_tcp_mss.h (vbng-vpp #19); tests/08 "The Session's MSS Clamp Follows The Negotiated MRU" (the rewritten SYN is read whole by the far edge, so its checksum held) |
| PP-115 | Every IPv6 link has an MTU of 1280 or more and a PPP link carrying IPv6 must be configured at 1280 or more; the IPv6 clamp is therefore never below 1220, the IPv6 default send MSS: the auto value by PP-90's refusal of IPv6CP under an MRU below 1280, the explicit leaf by its range | rfc8200 sec 5; rfc9293 3.7.1 | done | `TestTcpMssClampLeavesAreVerified`, `TestPeerMruBelow1280RefusesTheIpv6Half` |
| PP-116 | An MSS set too small impairs Path MTU Discovery, so the clamp is the path's MTU less the fixed headers and nothing smaller by default: for PPPoE the MRU the peer negotiated (the entity's ppp_mtu, rfc1661 6.1, PP-57); for IPoE the Ethernet maximum data field of 1500 octets, the link the subscriber is on, unless the profile says otherwise | rfc6691 5.1; rfc1661 6.1; rfc894 | done | `TestLinkMtuIsThePeerMru`, `TestLinkMtuIsEthernet`, `TestMssConfigReadsAsThePolicy`; tests/08 "At 1492 The Clamp Is 1452 And A Home LAN's SYN Is Rewritten"; tests/04 "An IPoE Session Clamps To Ethernet" |
| PP-117 | "The closing of the link by LCP is sufficient. There is no need for each NCP to send a flurry of Terminate packets. Conversely, the fact that one NCP has Closed is not sufficient reason to cause the termination of the PPP link, even if that NCP was the only NCP currently in the Opened state." A PPP session is the authenticated link and is not ended for want of an address: a Release, a Decline or the expiry of its last bound arm re-asserts the session with none, and the peer's next Solicit is served on it (ADR 0040's amendment of 2026-12-06; the same for an LNS session) | rfc1661 3.7 (implementation note) | done | `TestTheLastDhcpv6ArmReleasedOrExpiredLeavesTheLinkUp`, `TestIpv6cpClosedOnAnIpv6OnlyLinkEndsByLcpAndNotForWantOfAnAddress`, `TestTheLastDhcpv6ArmsReleasedOrExpiredLeaveTheLnsSessionUp`, `TestALinkHeldSessionNarrowsToNothingAndStays`; tests/46 "A Session Addressed By DHCPv6 Alone Outlives Its Release And Is Bound Again" |
| PP-118 | This-Layer-Down "indicates to the upper layers that the automaton is leaving the Opened state" and "MAY be used by a NCP to indicate that the link is no longer available for its network layer traffic". IPv6CP's This-Layer-Down on its own releases every IPv6 arm of the session, the SLAAC prefix and the IA_NA address and delegated prefix the in-band DHCPv6 bound, and the entity loses them, the next hop and the RA in one Commit; the DHCPv6 evidence on the record goes with the binding. The same at the rebuild of a session whose profile lost its ipv6. IPv6CP going down with the link releases nothing before the ending; a renegotiation from Opened (4.3 RCR+: tld, scr, sca) programs the link again before the ack; an IPv6CP that finishes while IPCP carries the link takes its arms with it (ADR 0040's amendment of 2026-12-06; the same for an LNS session; the finish from the Restart timer is vbng #621) | rfc1661 4.4 (This-Layer-Down), 4.3 | done | `TestIpv6cpDownReleasesTheDhcpv6ArmsWithTheSlaacPrefix`, `TestAnIpv6cpRenegotiationProgramsTheLinkAgainBeforeTheAck`, `TestAnIpv6cpThatNeverReopensAfterAnLcpRenegotiationReleasesItsArms`, `TestARebuiltSessionWhoseProfileLostIpv6ReleasesItsIpv6Arms`, `TestAFailedDhcpv6CommitLeavesNoEvidenceForTheNextCommit`, `TestIpv6cpDownReleasesTheDhcpv6ArmsOfAnLnsSession`, `TestIpv6cpAloneNarrowsAndTheLinksEndingDoesNot`; tests/07 "IPv6CP Closing Alone Takes Both Prefixes And The Client Solicits Again On The Same Session" |
| PP-119 | The Up event "occurs when a lower layer indicates that it is ready to carry packets". On PPPoE the access concentrator has that indication from the host's first session frame and not from its own PADS: a host whose PPP runs in its kernel discards session frames until it has connected its session socket, so a Configure-Request sent with the PADS is lost and the link waits a Restart time. LCP is opened at the PADS and comes up at the host's first frame, or one Restart time after the PADS for a host that sends none; L2TP links come up when they are made (ADR 0146) | rfc1661 4.2 (Starting), 4.3 (Up); rfc2516 5.4 | done | `TestLcpComesUpAtThePeersFirstFrameOrOneRestartTimeAfterOpen`, `TestFullExchangeChapInstallsThePppoeSession`, `TestMaxConfigureAbandons`; a pppd client on tests/07: 0.1 s from PADS to the IPCP Configure-Ack, 3.26 s before |

## Options the spec leaves open, and the choice

- **AC-Name (PP-7).** rfc2516 Appendix A says the AC-Name uniquely
  identifies the AC unit and may be trademark, model and serial, or
  the MAC as text; it is also the CHAP Name we send (PP-76). v0
  hardcoded "osvbng". Ours: a leaf `ac-name` of the pppoe profile.
  Decided with Brandon (2026-10-18): mandatory, no default; a circuit
  whose pppoe profile has no `ac-name` refuses every PADI with a
  counter (rule 8a: the name is operator policy, visible to every
  subscriber's PPPoE client log). It is not the NAS identity RADIUS
  sees: that is the server group's `nas-identifier`, one per CP
  (research/radius.md, Decisions, 2). The
  alternative, defaulting to the CP's system hostname, is one leaf
  cheaper and one invented policy more, and was not taken.
- **Service-name policy (PP-7, PP-8, PP-11, PP-23).** rfc2516 sec 9
  names two policies and recommends the first. Ours: a leaf
  `service-name-policy` on the pppoe profile with identities
  ACCEPT_ANY (RECOMMENDED by the spec: every PADI is served, the
  PADO and PADS echo the TAG_VALUE sent, nothing else is advertised)
  and ACCEPT_LISTED (a leaf-list `service-names`; the PADO echoes
  the PADI's name only when it is listed or empty, carries the listed
  names as additional Service-Name tags, and a PADR naming an
  unlisted service draws a PADS with Service-Name-Error and
  SESSION_ID 0, PP-11). The spec's second policy, zero-length only,
  is ACCEPT_LISTED with an empty list. Decided with Brandon
  (2026-10-18): ACCEPT_ANY is the default, since the spec recommends
  it and the alternative leaks the service list to unauthenticated
  hosts, which the spec names as the reason to prefer the first.
- **AC-Cookie (PP-22, PP-26).** The spec leaves the algorithm open
  and suggests HMAC over the Host MAC with a private key. Ours:
  always sent in the PADO; HMAC-SHA256 truncated to 16 octets over
  the Host MAC, the circuit id, the exact arrival tags and a
  timestamp bucket, with the bucket appended, keyed by a per-CP-
  process random key, valid for two buckets (`cookie-lifetime`,
  default 60 s, not a leaf: the client's PADR follows the PADO
  within its discovery timeout, which bngblaster sets to 5 s and
  pppd to a few seconds). A PADR without a cookie or with one that
  fails is dropped and counted, never answered. What it protects: no
  session state is allocated and no session id is consumed until a
  PADR proves the Host MAC is reachable on that circuit. The key is
  process-local and never persisted: a CP restart during discovery
  costs the client one PADI retry (PP-21), which is the cheaper
  stance than a shared key in Redis. The circuit and tags in the
  HMAC are what v0 lacked in spirit (it used MAC and VLAN pair,
  pkg/pppoe/cookie.go:228-249), carried over the ADR 0028 arrival.
- **PADO delay and PADI rate limiting.** rfc2516 says nothing about
  delay; TR-459 4.4 notes that with one CP the PADO delay mechanism
  (vendors' way of steering a client between two BNGs) is
  unnecessary. Ours: no PADO delay and no leaf for one. PADI rate
  limiting is the pipeline's backpressure (cp-admission-pipeline.md,
  overflow drops new triggers; the client retries, PP-21) plus the
  cookie; no per-MAC limiter at step 4. The spec's MAY of limiting
  concurrent sessions per address (PP-22) is answered by the
  subscriber key: one Host MAC on one circuit is one subscriber, and
  a second PADR from it while a session exists is handled under the
  duplicate PADR rule below.
- **Session id allocation (PP-4, PP-10).** The spec requires
  uniqueness per session, where a session is the id plus the two
  MACs. v0 used one global sequential counter across every peer
  (internal/pppoe/component.go:1035-1059), which caps a CP at 65534
  live PPPoE sessions and makes ids guessable. Ours: ids are unique
  per (circuit's local MAC identity, Host MAC) pair, which for a
  group is the SRG virtual MAC plus the Host MAC, so the space is
  per peer as the spec allows; chosen at random from 1 to 0xfffe
  excluding the pair's live ids and the pair's recently ended ids
  for a quarantine of 60 s (an in-memory set, derived state, lost on
  restart, which is acceptable because the session context record
  holds every live id and a restart rebuilds the live set from it).
  Random, not sequential, so a PADT or a session frame with a
  guessed id from a spoofed MAC does not land (PP-12, PP-13 and the
  PADT validation below). The id lives in the session context record
  (the pppoe evidence arm) and in the PppoeSession entity; a
  switchover changes neither (rule 5: the pair is the same on every
  member because the local identity is the group's virtual MAC).
- **MRU and PPP-Max-Payload (PP-18, PP-30, PP-57).** We request MRU
  1492 in our Configure-Request (it is not the 1500 default, so
  PP-47 allows it); a peer's MRU above 1492 is Configure-Nak'd to
  1492 unless the discovery exchange carried PPP-Max-Payload from
  both sides, in which case the cap is min(tag, UP port MTU minus
  8). The UP port MTU is the circuit's parent port MTU from the
  user-planes tree; v0 validated the same arithmetic at commit
  (docs/configuration/subscriber-groups.md:103). The server-side
  value is a leaf `max-payload` of the pppoe profile (1492 to 9000,
  default 1492, meaning the tag is never echoed and baby giants are
  off, v0's default). A peer's MRU below 64 is Nak'd to 1492 as v0
  did; a peer's MRU between 64 and 1492 is accepted and becomes the
  entity's `ppp_mtu`, which the MSS clamp derives from (v0 suite 22
  asserts 1500 with the tag and the clamp values). PP-57's "MUST
  still receive 1500" is the UP's, and on PPPoE it is bounded by
  rfc2516 sec 7: a 1500 Ethernet payload carries a PPP Information
  field of 1492 at most, so a full 1500 is received only where
  `max-payload` and the port MTU allow it (corrected by issue #357;
  this note first said the port MTU is never below a 1500 MRU's
  frame, which an unset port MTU of 1500 contradicts). In scope at
  step 4 because v0 shipped it and suite 22 is in the exit.
- **Magic number (PP-16, PP-59).** Requested always, from
  crypto/rand per session, kept in the session context record (both
  ours and the peer's, which the UP's echo offload needs as Tx and
  Rx magic, PP-87). The loop detection of 6.4 is implemented as
  written: equal Magic in the peer's request draws a Nak with a new
  random value; a Nak of ours with the value of our last Nak picks a
  new random value (never the peer's suggestion, which v0 adopted);
  a zero Magic is Nak'd; a Reject of ours is treated as agreed, and
  the session then runs with magic zero on our side (the UP's Tx
  magic is zero, PP-54). Echo-Reply magic is checked by whoever
  consumes the reply: the UP when offloaded (Rx magic present), the
  CP for the replies it still sees (PP-83).
- **PFC and ACFC (PP-16, PP-17, PP-60, PP-61).** We never request
  either. A peer's ACFC request is Configure-Rejected (the spec's
  MUST). A peer's PFC request is also Configure-Rejected, not
  accepted: rfc2516 marks it NOT RECOMMENDED, accepting it would
  oblige us to receive one-octet Protocol fields on every session
  frame (PP-60), and the dataplane's session node reads the Protocol
  field at a fixed offset (osvbng_pppoe decap keeps `ppp_proto` as a
  u16 at a fixed position, plugins/osvbng_pppoe/osvbng_pppoe.h:33).
  Rejecting both keeps the hot path branch-free (rule 4) and is what
  v0 did (pkg/ppp/lcp.go:116-117) and what accel-ppp-ng does for
  ACFC by default (lcp_opt_accomp.c:15, 73-85). Not a leaf.
- **Authentication order and fallback (PP-33, PP-58, PP-68).** We
  request CHAP-MD5 first (rfc1334 sec 2 MUST). A Configure-Nak that
  proposes PAP is accepted and the next request carries PAP only
  when the pppoe profile's `authentication` leaf allows it
  (identities CHAP_THEN_PAP, the default, CHAP_ONLY, PAP_ONLY,
  NONE); any other proposal (MS-CHAP, EAP, an unknown protocol) is
  not adopted: the next request repeats our choice until Max-Failure
  is reached on the peer's side or Max-Configure on ours, then the
  link ends (PP-44). A peer that Configure-Rejects the
  Authentication-Protocol option outright is refused: the request is
  repeated and the session ends at Max-Configure, because an
  unauthenticated subscriber is never admitted unless the profile
  says NONE (rule 8a; NONE exists for the lab and for wholesale
  cases where the LNS authenticates, and it is never the default).
  A peer that asks us to authenticate to it (an Authentication-
  Protocol option in its Configure-Request) is Configure-Rejected:
  we are the authenticator only (v0 Acked it and never did it,
  pkg/ppp/lcp.go:101-110). MS-CHAP is out of scope for this note
  and for phase 1. Which protocol was used and the outcome go on the
  session context.
- **CHAP re-challenge (PP-78).** Not performed. A Challenge after
  Success is a MAY that no subscriber-facing BNG in the parity set
  does, and it would re-run the Authenticate stage on a session the
  pipeline never re-reads against its profiles (subscriber-
  management.md). The Challenge timer is the PPP restart timer with
  Max-Configure as the retry count (3 s, 10 sends; v0 used the same
  values hardcoded, internal/pppoe/session.go:269-270), configurable
  through the same two leaves as LCP (PP-34, PP-74). PAP has no
  authenticator-side retransmit: the peer repeats its request.
- **CHAP and PAP verification against the providers.** The
  Authenticate stage's provider receives, for PAP, the username and
  password; for CHAP, the username, the Challenge Identifier, the
  Challenge Value and the Response Value (what RADIUS needs as
  CHAP-Password and CHAP-Challenge, what the local user store needs
  to compute the MD5 itself, PP-76). This is an extension of the
  core's AuthRequest (a credentials arm) and the aaa component's
  providers, which is in the leakage budget: the core carries the
  credentials and reads none of them, exactly as it carries
  Evidence. After the provider answers, the Authentication phase
  completes with Success or Ack, or Failure or Nak followed by LCP
  Terminate-Request (PP-70, PP-71, PP-77); a Response or Request
  repeated after completion is answered with the same code (PP-69,
  PP-75), which v0 silently dropped.
- **IPCP addressing (PP-66).** The address comes from the Allocator
  provider at the Address stage with the same AddressRequest the
  DHCPv4 engine builds (the user's static address and pool from
  AuthResult ahead of the profile's pool), through Offer then Bind
  with zero instants: a PPP lease has no T1, T2 or expiry; it is
  held for the session's lifetime and released only by the terminate
  routine. The allocator's Expire skips zero instants. The lease
  record is the same kind (ADR 0031): a restored CP finds the
  address by the subscriber key exactly as for DHCPv4. On the wire:
  a peer IP-Address of 0.0.0.0 or of any value other than the bound
  address is Configure-Nak'd with the bound address; the bound
  address is Acked; a peer request without IP-Address is Nak'd with
  the option appended (the SHOULD of 3.3, because the UP's host
  route needs the peer to hold the address we routed); IP-Addresses
  (1), IP-Compression-Protocol (2) and the NBNS options are Rejected
  (PP-64, PP-65, PP-67). Our Configure-Request carries our IP-Address
  (the circuit's unnumbered interface address, the gateway of the
  subscriber-management design, so the peer learns its next hop) and
  nothing else. DNS primary and secondary come from the binding's
  pool (or the user's dns-server leaves, as DHCPv4), answered by Nak
  to the peer's 0.0.0.0 requests; a peer that asks only one gets
  one; a peer that asks neither gets none. There are no hardcoded
  fallbacks (v0 fell back to 100.64.0.1 and the Google resolvers,
  internal/pppoe/session.go:532-540, a rule 8a violation): a pool
  without DNS answers the DNS options with a Configure-Reject, and
  bngblaster's fail-fast then fails the session, which is the
  honest outcome for a profile the operator left incomplete.
- **IPCP timing (PP-62).** IPCP's restart timer and Max-Configure
  are the LCP values; IPCP packets arriving before the Network-Layer
  phase are discarded, and the NCP's Configure-Request is sent only
  after the Authentication phase completed, so the "wait for
  authentication" rule holds by construction. The install stage
  (Commit) runs when IPCP reaches Opened on both sides: the
  immediate-timing variant of TR-459 4.5.16 step 11 (session
  modification after the address is assigned, before the IPCP ack
  from our side) is the pipeline's delayed mode with the PADS as the
  trigger that admits and the IPCP Ack as what commits, the same two
  points the DHCPv4 engine uses with DISCOVER and ACK.
- **LCP echo and its offload (PP-19, PP-54, PP-80 to PP-87).** The
  contract already has LcpEchoOffload {enabled, interval_seconds,
  max_missed} on PppoeSession, the capability `lcp_echo_offload`
  (R-29) and SessionEvent TYPE_KEEPALIVE_TIMEOUT. Ours: the pppoe
  profile carries `echo-interval` (default 30 s) and `echo-misses`
  (default 3), v0's and bngblaster's defaults; the entity is
  installed with the offload enabled, our magic as Tx and the peer's
  as Rx (PP-87), and from that instant the UP answers the peer's
  Echo-Requests, generates ours and never punts an echo (PP-86); the
  CP answers Echo-Requests itself only between LCP Opened and the
  install (PP-54, PP-83), which is the Authentication and NCP window.
  When the UP does not advertise the capability the circuit's PPPoE
  sessions are refused at admission with a counter and a log line
  naming the UP: decided with Brandon (2026-10-18) over a CP-side
  generator, because R-75's generation half exists in the model
  (bngblaster's own client and a CP generator would both be Go
  timers per session, v0's defect 3) and no UP without the
  capability exists in phase 1; the alternative, a CP-side time
  wheel as a fallback path, is exactly the machinery v0 carried and
  ADR 0011 of v0 retired. If a non-VPP UP ever needs it, it is a
  provider behind the same frontend with no core change. The UP's
  KEEPALIVE_TIMEOUT report has no consumer today (internal/cp/
  server.go handles no SessionEvent): step 4 publishes it on the bus
  as a session event beside TopicSessionsDropped, the pipeline maps
  the session id to its key and runs the one routine, and the
  routine's frontend callback sends the PADT (below).
- **Termination (PP-12 to PP-14, PP-20, PP-36, PP-51).** Every
  ending converges on the pipeline's terminate routine; what differs
  per trigger is the wire-level goodbye the frontend sends, so the
  routine gives the owning frontend one callback with the session
  context (the seam section names it). The map: a PADT received is
  validated against the session's Host MAC and id (both define the
  session, PP-4; v0 looked up the id alone, component.go:669-680)
  and, under the key's lock, runs terminate with no reply at all
  (PP-13); an LCP Terminate-Request received draws a Terminate-Ack
  (PP-51), runs terminate, and the frontend sends a PADT one Restart
  time (3 s) later from a small closing set it keeps for that
  purpose (PP-36: never disconnect before one Restart time has
  passed; the PADT is suppressed if the client's own PADT arrives
  first), a CP restart inside those 3 s losing nothing of value; a
  server-initiated ending with a live peer (session timeout, admin
  clear, CoA disconnect, auth failure) sends Terminate-Request with
  Max-Terminate 2 at the Restart timer and then the PADT (PP-14's
  SHOULD: PPP first; TR-459 4.5.41 places the session deletion on
  the SCi between the Terminate-Request and the Terminate-Ack, and
  ours withdraws the entity when the routine runs, before the
  Terminate-Request, which the figure's order allows because the
  inject goes by circuit and client MAC and needs no session
  entity); a dead peer (KEEPALIVE_TIMEOUT, a UP
  drop) sends the PADT only (PP-14's MAY: PPP cannot be used). After
  any of these the session id is quarantined and a new PADI is
  needed (PP-20). A Terminate-Request received for an unknown
  session draws nothing; a session frame for an unknown session id
  is dropped and counted, never answered with a PADT (a PADT in
  reply to a guessed id would be the DoS amplifier).
- **Duplicate PADI, duplicate PADR (PP-21, pipeline idempotence).**
  A repeated PADI is answered with a fresh PADO every time: the
  cookie makes it free and the client's doubling retry needs it. A
  PADR is handled under the subscriber key's Serialize (circuit plus
  Host MAC): a PADR for a key with an admission in flight or a
  session installed whose Host-Uniq and cookie match the one that
  created it re-emits the same PADS (cp-admission-pipeline.md,
  idempotence); a PADR for a key with a session installed but a
  different Host-Uniq or a fresh cookie is a client that restarted
  (pppd after a crash, bngblaster with reconnect): the old session
  ends through the routine with a PADT and a new one is admitted, so
  one client identity on one circuit is one session by the key's
  construction (the DHCPv4 note's decision of 2026-10-18 applies;
  there is no `max-sessions` leaf). v0 created a new session on
  every PADR and leaked the first (component.go:595-667).
- **Restart timers and counters (PP-44).** The rfc1661 4.6 defaults:
  `restart-timer` 3 s, `max-configure` 10, `max-terminate` 2,
  `max-failure` 5, four leaves of the pppoe profile shared by LCP,
  CHAP (as the Challenge retry) and IPCP; no backoff. After
  Max-Failure Naks of the peer's options the next replies are
  Rejects and we stop appending the options we wanted (the DNS and
  IP-Address appends above), as the spec says. Max-Configure
  exhausted ends the attempt (Abandon) and the PPPoE session with a
  PADT; the client returns to discovery (PP-20).
- **Host-Uniq and Relay-Session-Id (PP-25, PP-28).** Echoed
  unmodified in the PADO and PADS, as v0 did; the Host-Uniq is also
  the duplicate-PADR discriminator above and goes on the session
  context as evidence.
- **TR-101 vendor tags (PP-27).** The DSL Forum Vendor-Specific tag's
  Agent-Circuit-Id and Agent-Remote-Id fill the pipeline's Evidence
  (CircuitID, RemoteID), the same two fields DHCPv4 fills from
  option 82, so the aaa username format variables and the RADIUS
  VSAs of rfc4679 work for both protocols without a core change.
  Every other vendor id is ignored (the spec's MAY).
- **IPv6CP (seam only).** Out of this note: IPv6CP, RA and DHCPv6
  over PPP arrive with the step 6 note. The seam: the frontend runs
  a list of NCPs after authentication, each an automaton instance
  with its own option handler, and the session's Commit waits for
  the first NCP to open (IPCP at step 4); the entity's
  SubscriberAddressing already has the IPv6 fields. A Protocol-
  Reject of IPv6CP from a v4-only client (bngblaster with ip6cp
  disabled Protocol-Rejects it, bbl_access.c:1027-1038) closes that
  NCP alone (PP-41, RXJ+).
- **The pppoe profile module.** osvbng-pppoe in the ADR 0030 shape
  mirroring osvbng-ipoe: identity PPPOE under ACCESS_PROTOCOL; a
  profiles list with config and state; the leaves named above
  (`ac-name`, `service-name-policy`, `service-names`,
  `authentication`, `max-payload`, `echo-interval`, `echo-misses`,
  `restart-timer`, `max-configure`, `max-terminate`, `max-failure`);
  the circuit augment `pppoe-profile` beside `ipoe-profile`; the
  subscribers state augment with the pppoe evidence block (session
  id, service name, host-uniq, agent circuit and remote id, our and
  the peer's MRU, our and the peer's magic, the authentication
  protocol and outcome, the IPCP result). Nothing subscriber-generic:
  pool, DNS, policy and service profile reach the session through
  the subscriber profile as for DHCPv4. The MSS clamp stays the
  service profile's (it is a ServiceBundle field in the contract),
  derived from the entity's `ppp_mtu` when the profile says auto, as
  v0 did per session (subscriber-groups.md:114-124).

Decided with Brandon (2026-10-18), each as recommended above: the
AC-Name leaf is mandatory with no default, the service-name policy
defaults to ACCEPT_ANY, and a UP without the echo offload capability
has its PPPoE sessions refused with a counter, no CP-side generator.

## v0 behavior and audited defects

v0 is osvbng at bbcf9e00 (2026-09-12, "fix(cgnat): serialize
activate and release per subscriber key"). Provenance of every file
read, from `git log --follow`:

| File | Authors | Note |
| --- | --- | --- |
| pkg/pppoe/tags.go, cookie.go | Brandon only | portable after review |
| pkg/ppp/fsm.go, lcp.go, auth.go, ipcp.go, ipv6cp.go, phase.go, protocol.go, timewheel.go | Brandon only | the automaton deviations below mean the FSM is rewritten from the rfc1661 table, not ported |
| internal/pppoe/component.go, echo.go, lac.go | Brandon only | - |
| internal/pppoe/session.go | Brandon, Tim Raphael (b8f47a8e, #434, hqos observability) | b8f47a8e touched only the two `AccessIfIndex: s.EncapIfIndex` fields added to the PPPSession lifecycle events at session.go:714-736 and :818-832 and one comment; nothing of PPP or PPPoE; not ported |
| internal/pppoe/setup.go | Brandon, Tim Raphael (b8f47a8e) | one line, `AccessIfIndex: sess.EncapIfIndex` at setup.go:250; not ported |
| internal/ppp/dispatcher.go, internal/l2tp/ppp.go | Brandon only | - |
| pkg/southbound/sessions.go | Brandon, Tim Raphael (b8f47a8e) | b8f47a8e added ErrSchedV2Unsupported, DumpScheduler, DumpSchedulersByParent and the SchedulerState and SchedulerTinState fields (sessions.go:9-13, 46-54, 86-130); the PPPoE methods at :16-25 predate it; nothing of it is ported (the contract replaces this file, up-contract.md) |
| pkg/config/subscriber/pppoe.go, docs/configuration/*.md, tests/04, 06, 22, 33 | Brandon only (BSpendlove and Brandon are the same author) | - |

None of the four external contributions (Adigun, Saphal, kbu9999,
nicko170) touches any file above: nicko170's fe2e7fb8 changed
docs/configuration/plugins.md and its own plugin page only; the
other three are confined to the files CLAUDE.md names. Nathan
Mudie's two commits are dhcpv6 only.

What v0 did per layer, at bbcf9e00:

- Discovery (internal/pppoe/component.go): PADI accepted only when
  the component is ready and the VLAN pair matches a subscriber
  group (:563-593); PADO carries the Service-Name echoed, the
  AC-Name, the cookie, the Host-Uniq and Relay-Session-Id echoed,
  and PPP-Max-Payload per rfc4638 when the group opted in (:858-
  883); PADR validated against the cookie (:608-614), a session
  allocated with a global sequential id (:622, :1035-1059) and the
  PADS sent (:885-916); PADT received looked up by session id and
  terminated the session (:669-692); PADT sent only on dead peer
  (:1078-1095) and on VPP failure (:811). The cookie
  (pkg/pppoe/cookie.go) is HMAC-SHA256 over MAC, S-VLAN, C-VLAN and
  a timestamp with a 60 s TTL and a per-process random key, the
  shape ours keeps with the circuit in place of the VLAN pair.
- PPP (pkg/ppp/fsm.go, lcp.go; internal/pppoe/session.go): one
  generic automaton with an OptionHandler per protocol; LCP
  requests MRU 1492, a random magic and CHAP-MD5 (lcp.go:58-72);
  PFC and ACFC and unknown options Rejected (:116-119); the
  dispatcher (internal/ppp/dispatcher.go) routes by protocol, gates
  the NCPs on the phase and intercepts Echo and Protocol-Reject
  before the FSM. Authentication publishes an AAA request on the bus
  and the reply sends Ack or Success, or Nak or Failure plus LCP
  Close (session.go:325-376). IPCP Naks the peer's address with the
  one AAA or the pool gave, Rejects compression, IP-Addresses and
  NBNS, answers DNS 0.0.0.0 with Nak (pkg/ppp/ipcp.go:316-373).
- Echo (internal/pppoe/echo.go, pkg/ppp/timewheel.go): a 60-bucket
  time wheel in Go, interval 30 s, 3 misses, 5000 echoes per tick,
  all constants (echo.go:31-38); replies reset the miss count; dead
  peers get a PADT and teardown. v0's ADR 0011 (osvbng-context
  decisions/0011-lcp-echo-offload.md, accepted 2026-08-16) decided
  to move echo answering and generation into the osvbng_pppoe plugin
  with magic programmed per session and a miss event punted back;
  design/pppoe-architecture.md records the same direction as "not
  scheduled". Cited as v0 design memory: ours is the TR-459 offload
  on the contract, which lands the same mechanism as a UP capability.
- Dataplane (pkg/southbound/sessions.go:16-19): AddPPPoESession took
  the session id, client IP and MAC, the local MAC, the encap
  sw_if_index, both VLANs, the VRF id, the PPP MTU and the MSS clamp
  policy; the contract's PppoeSession replaces it with the circuit
  id and no local MAC.
- Framing: PPPoE session frames were built as PPPoE header plus
  Protocol-ID plus the PPP packet (session.go:920-929, :941-949), no
  Address or Control octets, which is correct (PP-15). The L2TP LNS
  path strips a leading 0xff 0x03 if present (internal/l2tp/ppp.go:
  121-124, "xl2tpd's pppd does" send it even when ACFC was rejected)
  and the LAC and LNS dataplane paths carry a per-session
  `ppp-framing` knob, `hdlc` (prefix present, the default, "matches
  every major LNS / pppd-based LAC") or `compressed`
  (docs/configuration/l2tp.md:35, 57, 88; sessions.go:73-75;
  osvbng-vpp plugins/l2tpv2/l2tpv2_encap_raw.c:153-182 adds the two
  octets on encap, plugins/osvbng_pppoe/osvbng_pppoe_lac_tx.c:164-167
  strips them when bridging a PPPoE frame into L2TP). The contract
  carries the same knob as L2tpSession.ppp_hdr_skip.
- Configuration: `pppoe.mru` on the subscriber group was the only
  PPPoE leaf (pkg/config/subscriber/pppoe.go:9-11; subscriber-
  groups.md:93-105); the AAA policy's `max_concurrent_sessions` was
  parsed (tests/06 osvbng.yaml:206) and not enforced for PPPoE
  (v0-parity-plan.md, "PPPoE and PPP").

Audited defects, with evidence; the rewrite reproduces none:

1. AC-Name hardcoded to "osvbng" (component.go:44, :272), also used
   as the CHAP Name (session.go:288). Ours: a mandatory leaf.
2. No service-name policy: every PADI served, the name echoed,
   Service-Name-Error never sent (component.go:858-861, :885-887).
   Ours: PP-23 as a leaf with two identities.
3. LCP echo generated in Go with fixed timers and a per-tick cap
   (echo.go:31-38); no offload (R-27 to R-29, R-106 to R-108
   unmet); during a daemon restart nothing answered the CPE's
   echoes (v0 ADR 0011 context). Ours: offloaded on the entity.
4. The automaton deviates from the rfc1661 4.1 table: RCN in
   Ack-Sent goes to Req-Sent (fsm.go:374-377; the table says
   irc,scr/8), so a peer that Naks our request after Acking its own
   converges only after an extra Restart cycle; RTA in Ack-Sent goes
   to Req-Sent and RTA in Ack-Rcvd stays (fsm.go:409-410; the table
   says 8 and 6 respectively); every Code-Reject is treated as RXJ-
   (fsm.go:418-429) with no RXJ+ case; a Protocol-Reject never
   reaches the FSM (fsm.go:212-214), so a Protocol-Reject of LCP is
   ignored instead of ending the link (PP-41); Max-Failure is
   counted and never applied (fsm.go:467-470, PP-44). Ours: a table-
   driven FSM with a test per cell.
5. A client's LCP Terminate-Request leaves the session, its address,
   its VPP state and its echo entry in place: the FSM sends
   Terminate-Ack and This-Layer-Down, onLCPDown only resets the
   phase (session.go:259-265), no LayerFinished callback is wired
   (grep: none in internal/pppoe), nothing sends a PADT and nothing
   releases anything until the echo generator counts three misses
   some 90 s later and sends a PADT to a client that already left
   (component.go:1078-1095). The same hole follows an authentication
   failure's lcp.FSM().Close() (session.go:376). Ours: PP-36 and the
   terminate map above.
6. A PADT is honoured by session id alone (component.go:669-680),
   with no check of the source MAC; with sequential ids a PADT from
   any MAC on the segment ends anyone's session. Ours: validated
   against the pair, random ids.
7. Every PADR creates a session; a retransmitted PADR (bngblaster
   resends after 5 s, bbl_tx.c:1153-1154) leaks the first session
   with its id (component.go:595-667). Ours: the duplicate PADR rule.
8. The session limit was not enforced for PPPoE (parity plan); ours
   has no limit leaf and no need of one (the key).
9. Hardcoded policy at rule 8a's expense: the fallback address
   100.64.0.1 and the resolvers 8.8.8.8 and 8.8.4.4 (session.go:
   532-540). Ours: a profile without DNS Rejects the options.
10. Magic number handling: a zero Magic from the peer is Acked
    (lcp.go:92-96; PP-59 says Nak); a Nak of our Magic adopts the
    peer's suggested value as ours (lcp.go:147-150), which lets the
    peer choose our magic and defeats loop detection; Echo-Reply
    magic is never inspected (echo.go:101-114).
11. MRU above 1492 accepted from the peer without PPP-Max-Payload
    (lcp.go:77-85 accepts anything above 64; PP-18).
12. A peer's request that we authenticate to it is Acked and never
    honoured (lcp.go:101-110); a peer's Nak proposing any
    authentication protocol is adopted unchecked (lcp.go:151-157),
    MS-CHAP included.
13. An Echo-Request during the Authentication phase is not answered
    (session.go:62-66 answers only in Network or Open), though LCP
    is Opened (PP-54). pppd starts its echo timer at LCP up.
14. A repeated PAP Authenticate-Request or CHAP Response after the
    phase completed is silently dropped (session.go:101-103,
    :131-133) instead of drawing the same reply code (PP-69, PP-75).
15. Code-Reject and Protocol-Reject payloads are not truncated to
    the peer's MRU (fsm.go:431-438, session.go:913-918; PP-52,
    PP-53), and the Protocol-Reject identifier is always 0.
16. The CHAP Challenge retry (10 sends at 3 s, session.go:269-270),
    the cookie TTL (component.go:45) and the echo parameters are
    constants, not configuration (PP-44, PP-34).
17. The framing lesson, recorded so it is not relearned: PPPoE
    session frames carry the Protocol-ID first (PP-15); L2TP carries
    "PPP frames" with the link framing stripped (rfc2661 5.3) but
    says nothing about the HDLC Address and Control octets, and
    pppd-based peers (xl2tpd) send them even when ACFC was rejected
    (internal/l2tp/ppp.go:121-124, learned on the rig); v0 first
    assumed the PPPoE shape on the L2TP path and the session failed
    at LCP. The rule for every PPP frame handler: the transport
    decides whether 0xff 0x03 may precede the Protocol-ID, PPPoE
    never, L2TP per the peer, and rfc1662 3.2's recognition rule
    (the first octet of a Protocol field is never 0xff) is how a
    receiver tells them apart; a sender never adds them on PPPoE.

## Oracles and real equipment

- bngblaster 0.9.30, the lab's subscriber (file and line in
  code/bngblaster/src). Discovery: PADI with Service-Name only when
  configured (`service-name`, default none, bbl_tx.c:1046-1049),
  Host-Uniq when `host-uniq` is true (an 8-octet big-endian session
  index, bbl_session.c:1023-1025; the suites enable it),
  PPP-Max-Payload when `max-payload` is set (bbl_tx.c:1054-1056;
  suite 22 sets 1500), and the TR-101 vendor tag with agent-circuit-
  id and agent-remote-id from `access-line` (bbl_tx.c:1032, the
  suites set both); PADI resent every `discovery-timeout` (default
  5 s, no doubling, bbl_tx.c:1005-1012, :1144-1145); PADR resent at
  the same interval and after `discovery-retry` (default 10) retries
  it returns to PADI (bbl_tx.c:1016-1024). On PADO it stores the
  cookie (bbl_access.c:1689-1695), checks the Service-Name equals
  the one it sent or adopts the PADO's when it sent none, and fails
  on a missing one when it sent one (:1696-1715), checks Host-Uniq
  (:1716-1721); it does not check AC-Name. On PADS it checks
  Host-Uniq and Service-Name the same way (:1729-1749). A PADT is
  honoured only when the session id and the source MAC match
  (:1771-1778), then the session is Terminated with no reply.
  LCP: its Configure-Request carries MRU (`mru`, default 1492) and
  Magic only (bbl_tx.c:946-948), the magic being the session index
  (bbl_session.c:1003), so magics are small and sequential, and a
  Nak'd magic is adopted (bbl_access.c:1546-1548); it never requests
  PFC, ACFC or authentication; any option other than MRU, Auth and
  Magic in our request is Configure-Rejected (:1298-1324, :1460-
  1463); restart timer `conf-request-timeout` 5 s and
  `conf-request-retry` 10 by default (bbl_config.c:4677-4678; the
  suites set 5 and 10), the session is cleared after the retries
  (bbl_tx.c:892-893). Authentication: both PAP and CHAP accepted by
  default; `authentication-protocol` pins one and a request for the
  other is Nak'd with the pinned one (:1472-1476); CHAP with any
  algorithm other than MD5 is Nak'd with CHAP-MD5 (:1467-1468,
  :1480-1487); the CHAP response is MD5 over identifier, password,
  challenge (:905-909) with the username as Name (bbl_tx.c:353-354);
  authentication timeout 5 s and 30 retries by default (the suites
  set 10 and 10); a PAP Nak or CHAP Failure sends an LCP Terminate-
  Request (:861-866). IPCP: Configure-Request with IP-Address
  0.0.0.0 (`request-ip`), primary and secondary DNS 0.0.0.0
  (`request-dns1`, `request-dns2`, all default true), values taken
  from our Nak (bbl_tx.c:828-840, bbl_access.c:1239-1253); it
  Configure-Rejects any DNS or unknown option in our request and
  Acks our IP-Address (bbl_access.c:1184-1188); fail-fast: with two
  DNS requested the session fails if only one is returned
  (docs access/pppoe). Echo: `keepalive-interval` 30 s and
  `keepalive-retry` 3 by default (the suites set retry 5); more
  misses than the retry count terminates the session with a PADT
  (bbl_access.c:1339-1351, bbl_tx.c BBL_TERMINATING); our Echo-
  Requests are answered unless the test asks it to ignore them
  (:1554-1560, the `lcp-echo-request-ignore` control, which is how
  a two-UP echo switchover is proven). Termination: on our
  Terminate-Request it sends Terminate-Ack and its own Terminate-
  Request (:1562-1573), and on Terminate-Ack a PADT (:1574-1585);
  its own close sends up to three Terminate-Requests then PADT
  (bbl_tx.c:898-910). Protocol-Reject of IPCP or IP6CP marks that
  NCP rejected and continues (:1586-1598); an unknown LCP code
  draws a Code-Reject (:1599-1611). Framing: a session frame is the
  PPPoE header followed by the Protocol-ID (bbl_protocols.c:2108-
  2128), no Address or Control octets.
- pppd (v0 suite 33 as the restart-survival client): `mtu 1492`,
  `mru 1492`, `lcp-echo-interval 30`, `lcp-echo-failure 20`,
  `usepeerdns`, `+ipv6`, `persist`, `maxfail 0`, `holdoff 5`
  (tests/33-pppoe-opdb-restore/config/subscribers/ppp/peers/osvbng).
  Its LCP option defaults and the instant its echo timer starts were
  not read for this note (pppd source is not on this machine); what
  suite 33 proves is that it interoperates with v0's Reject of PFC
  and ACFC and that an echo failure count of 20 at 30 s is what let
  v0's restart survive. Defect 13 stands on rfc1661 5.8 regardless
  of when any client starts its timer.
- xl2tpd (not local): the v0 comment at internal/l2tp/ppp.go:121-124
  and l2tp.md:57 record that its pppd sends the 0xff 0x03 prefix on
  L2TP data frames regardless of the ACFC outcome, and that every
  major LNS expects the prefix, which is why `hdlc` is the default.
  accel-ppp-ng leaves PPPoE framing to the kernel PPPoX channel
  (ctrl/pppoe/pppoe.c:497-504, PX_PROTO_OE), never requests ACFC
  and Configure-Rejects a peer's by default (ppp/lcp_opt_accomp.c:
  15, 73-85). The rule that follows is defect 17's: a PPPoE session
  frame carries no Address or Control field, an L2TP data frame may,
  and the receiver on L2TP applies rfc1662 3.2.
- Real CPE: not in the lab. Noted for the implementation: residential
  gateways commonly send PFC and ACFC requests (both Rejected here),
  a Service-Name that is empty, and PPP-Max-Payload 1500 when
  configured for baby giants; access nodes insert the TR-101 vendor
  tag. None of this is measured here; the step 4 suites run against
  bngblaster and pppd.

## No-lock-in and resilience answers

- A second access protocol (rule 9, question 1): the pppoe frontend
  is the second; what it needs of the core is the seam change below
  (the entity constructor and the ending callback) and the
  credentials arm of AuthRequest, after which L2TP LNS adds a third
  frontend that runs the same PPP automaton over a different
  transport with no core change (the PPP library is a package the
  frontends share, v0's pkg/ppp split kept). Corrected 2026-12-01:
  the package did not exist when this was written and is ADR 0072's
  extraction, `internal/cp/ppp` since vbng #554; L2TP costs the core three generic additions (ADR
  0071).
- A second transport (question 2): the subscriber key is the circuit
  plus the Host MAC; the frame reaches the frontend with the
  arrival's circuit ref, the reply goes back by circuit and client
  MAC; nothing in discovery or PPP names a port, a VLAN or a VNI.
- A non-VPP UP (question 3): the UP holds the PppoeSession entity
  (session id, client MAC, circuit, addressing, services, the echo
  offload with both magics) and nothing of discovery or of the PPP
  automaton; a UP without the echo capability is refused by name,
  not worked around.
- Hardcoded policy (question 4): AC-Name, service-name policy,
  authentication order, max-payload, echo interval and misses, the
  four automaton counters are profile leaves; address, DNS, pool,
  policy and service profile reach the session through the
  subscriber profile; a circuit without a pppoe profile or a profile
  without an AC-Name refuses, never defaults.
- Resilience (rule 10, question 5). What the frontend projects: the
  PppoeSession entity with its resilience group, placed on every
  member of the circuit's group as the IpoeSession is; the Srg
  entity covers the circuit on every member. What changes on SGRP
  state change: nothing in the session; the UP in backup stops
  generating echoes and drops the peer's (R-108, 4.4.1, 4.4.7) and
  the new active starts from the same entity with the same magics,
  so the client sees one missed interval at most (its retry is 3 by
  default); the session id and the local MAC are the same on every
  member because the local identity is the group's virtual MAC
  (4.4.6) and the id was chosen per pair. What survives CP failover:
  the session context's pppoe arm must hold what a restored CP needs
  to answer the client without renegotiating, which is the session
  id, the Host MAC and circuit (already on the record), our MRU and
  the peer's, our magic and the peer's (to answer an Echo-Request
  with our magic and to verify replies, to send Terminate-Request
  and PADT with the right id, and to re-assert the entity's offload
  with both magics), the authentication protocol used and its
  outcome (so a repeated Response after failover draws the same
  code, PP-75), the IPCP result (the address is the lease's; the DNS
  given are the pool's and re-rendered). The lease record holds the
  address with zero instants. A CP restart mid-LCP: the admission
  record is withdrawn by Restore as for DHCPv4 (the exchange is not
  "still live" in any sense the restored CP can verify: the
  automaton's state and the Restart timer were process memory, RS-7,
  and rebuilding them from the journal would be a second record
  kind for a 3 s window); the client's next Configure-Request after
  its Restart timer arrives with an unknown session id, is dropped
  and counted, the client reaches Max-Configure, returns to
  discovery (PP-20, PP-21) and is admitted again. Recommended:
  withdraw, never resume, at step 4. An installed session (IPCP
  Opened, entity applied) survives the failover whole: the UP kept
  answering echoes throughout (PP-86), which is the restart
  survival v0 suite 33 proves and v0's ADR 0011 was written for.
- The seam change, in one sentence: Commit takes a frontend-supplied
  entity constructor and the core's session index remembers each
  session's entity type, so `install`, `terminate` and `Restore`
  (internal/cp/pipeline/pipeline.go, which build an IpoeSession,
  delete "ipoe_session" and check HasEntity("ipoe_session"))
  stop naming a protocol; and the terminate routine gains one
  owning-frontend callback with the session context, through which
  the pppoe frontend sends its Terminate-Request and PADT, injected
  by circuit and client MAC toward the circuit's active member
  (placement, ADR 0029), since a timer-driven ending has no frame to
  reply to.

## Exit

- The ADR on the frontend-supplied entity and the echo offload
  contract accepted; the osvbng-pppoe module in the ADR 0030 shape
  with its verifier (ac-name present, max-payload against the port
  MTU, timer bounds) before the implementation; the three decisions
  above are answered. As built (vbng #148, design/pppoe-and-radius.md):
  ac-name is mandatory and the timer bounds are ranges in the schema;
  the verifier refuses service-names under ACCEPT_ANY; the port MTU
  comparison waited for the port entity and its mtu leaf (Brandon,
  2026-10-18) and landed as the `pppoe-max-payload` verifier (issue
  #357, design/pppoe-and-radius.md).
- As built (vbng #152, issue #151; design/pppoe-and-radius.md, the
  frontend seam): PP-1 to PP-83, PP-87 and PP-88 closed on the tests
  the mapping names. Two choices above were made as the
  specs require rather than as worded here: a peer that
  Configure-Rejects the Authentication-Protocol option closes the
  link at once (rfc1661 5.4 forbids repeating a rejected option), and
  the username for PPPoE is the policy's format's product with
  `$peer-id$` (the PAP Peer-ID or CHAP Name) as a variable, so one
  policy serves `$peer-id$` deployments and `$remote-id$` lines alike.
  The CPRi's CpFrame gained a protocol field so the UP frames a PPPoE
  payload; the driver reads it with the plugin issue.
- As built (vbng #155; vbng-vpp #4 and #5; ADR 0034; design/
  pppoe-and-radius.md points 7 and 8): the bng_pppoe plugin, the
  driver's PppoeSession programming with the per-port backup gate and
  the keepalive event as SessionEvent, the agent's capability bit from
  the driver and the re-association when an attach changes it,
  `CpFrame.protocol` read by the driver; PP-84 and PP-86 closed on the
  tests the mapping names and on tests/07-pppoe-local (v0 suite 04
  ported: CHAP then PAP by bngblaster's `authentication-protocol`, the
  wrong password refused, traffic both ways, the echoes answered and
  generated in the dataplane, the client's Terminate-Request ending
  the session with the plugin's entry gone).
- As built (vbng #159, issue #158; vbng-vpp #7): the three remaining
  lab suites of this exit. tests/10-pppoe-switchover (the 03 topology
  with a PPPoE subscriber) closes PP-85: the PppoeSession on both
  members with the group's virtual MAC as its local MAC, the backup's
  port marked in `show bng_pppoe interfaces` with nothing generated or
  answered through it, a switchover to up2 and back with the gate and
  the echo generation following the group's state (the new active
  starts from zero within two intervals, the old active's count
  freezes), sessions-flapped 0 and every flow verified, then
  bngblaster's `lcp-echo-request-ignore` making the active member
  report KEEPALIVE_TIMEOUT, the CP ending the session with Lost
  Carrier through the one routine, the PADT taking the client to
  Terminated, nothing reported by the backup and nothing dropped as
  non-active. tests/08-pppoe-max-payload (v0 suite 22's rfc4638 half):
  PPP-Max-Payload 1500 echoed and an MRU of 1500 on the plugin's
  session with 1500 byte streams verified both ways; on a circuit
  whose profile keeps the default, the client's MRU of 1500 Nak'd to
  1492 and adopted and a 1500 byte downstream packet with DF drawing
  the plugin's ICMP. tests/09-pppoe-cp-restart (v0 suite 33): pppd on
  a dot1q circuit with echo failure 3 at 2 s comes online by CHAP, a
  CP restart mid-session with a ping losing nothing, one
  authentication for the whole suite, the plugin's magics unchanged,
  pppd's close ending the session through the routine. Suite 08's
  first run found bng_pppoe checking the echo length before the LCP
  code, so a bare Terminate-Request was dropped as a truncated echo
  and the session ended on the client's PADT fallback; fixed in
  vbng-vpp #7 and proven by "The Client's Terminate-Request Reaches
  The CP Whole". Suite 09's first run found two more: the host
  route's exclusive path contributed no uRPF interface, so ip4-local
  dropped a subscriber's packets for the UP's own addresses as a
  source lookup miss (vbng-vpp #8: the DPO reports the circuit), and
  the UP's VPP loaded no ping plugin, where upstream keeps the ICMP
  echo responder (vbng #159 enables it in the launch config); both
  proven by "The Gateway And The Core Answer Pings Through The
  Session". Suite 10's first run found the frontend's Ending path
  logging no "pppoe session ended" line (fixed, one line per ending)
  and the switchover announce gap recorded in ADR 0034's
  consequences. v0 suite 22's MSS assertions wait for an MssClamp
  producer (none yet); its per-session interface MTU has no
  counterpart under ADR 0034.
- Go: a test per cell of the rfc1661 4.1 table (PP-37 to PP-42,
  PP-44), LCP option tests (PP-47 to PP-50, PP-56 to PP-61
  including the magic loop sequence and the Reject of PFC and
  ACFC), packet rule tests (PP-45, PP-46, PP-51 to PP-55 with the
  MRU truncation), discovery tests per message and tag (PP-3 to
  PP-15, PP-21 to PP-30: the cookie round trip, the unmodified
  Host-Uniq and Relay-Session-Id, Service-Name-Error under
  ACCEPT_LISTED, the duplicate PADR, the PADT validation, the
  per-pair id space and quarantine), PAP and CHAP tests against the
  local provider (PP-68 to PP-77 including the repeated Response
  and the Failure then Terminate-Request), IPCP tests (PP-62 to
  PP-67: the 0.0.0.0 Nak, the wrong address Nak, the appended
  option, the DNS Reject on a pool without DNS), pipeline tests for
  the entity constructor, the ending callback and the keepalive
  event through the one routine (PP-80 to PP-88), the resilience
  test that a restored context re-asserts the entity with both
  magics.
- Lab, Robot (tests/<nn>-<name>, bngblaster keywords): v0 suite 04
  ported as the local-user PPPoE suite (CHAP then PAP by the
  `authentication-protocol` pin, Host-Uniq and the vendor tag as
  evidence, the address and DNS from the pool, sessions-flapped 0);
  suite 22 ported with max-payload 1500 (the negotiated MRU 1500 on
  the session, the MSS values on the entity); suite 33 ported with
  pppd (a CP restart with the session established: no re-
  establishment, the echo answered by the UP throughout, the ping
  survives); suite 06 waits for the RADIUS note (the aaa component's
  own research; its port adds CHAP-Password and CHAP-Challenge to
  the Access-Request); a new two-UP suite: a PPPoE session with
  echoes on a group, a CP-managed switchover in both directions
  with the UP's echoes stopping on the backup and starting on the
  new active, bngblaster's `lcp-echo-request-ignore` proving the
  KEEPALIVE_TIMEOUT report ends the session with a PADT through the
  routine, sessions-flapped 0 across the switchover; the client's
  Terminate-Request and the client's PADT each ending the session
  within one Restart time with the address released.

## IPv6 over PPP (the step 6 extension, issue #205)

Written after step 6 (research/dhcpv6-ipoe.md, ADR 0040 to 0042) and
before any IPv6 code touches the pppoe frontend, bng_pppoe or bng_srg's
PPP side. The rows are PP-89 to PP-110 above; the sections below are
the extension's own. What breaks without it: a PPPoE subscriber gets
IPv4 only, since the frontend negotiates IPCP alone, bng_pppoe drops
PPP protocol 0x0057 with a counter, no RA crosses the PPP link and no
DHCPv6 runs in-band, so a dual-stack PPPoE subscriber (TR-459 4.5.18,
the parity plan's PPPoE row) cannot come online.

### Sources read for the extension

- rfc5072 (IPv6 over PPP), in full and fetched for this note: 2 (the
  Opened precondition, protocol 0x0057, the 1280 octet floor), 3
  (IPv6CP is LCP's mechanism under 0x8057 with codes 1 to 7), 4.1 (the
  Interface-Identifier option, the three ways to choose one, the u bit,
  the four-way response table, the Nak and Reject rules, the append
  rule), 5 (the link-local from the negotiated identifier, the peer's
  freedom to use other identifiers for global addresses, DAD redundant
  under the two conditions), Appendix A (global addresses by SLAAC or
  DHCPv6), Appendix B (what changed from rfc2472: the compression
  option removed, several identifiers allowed).
- rfc4861: 3.2 (point-to-point links handled like multicast links), 4.1,
  4.2, 4.4, 4.6.1 (the link-layer address options exist on link layers
  that have addresses), 4.6.2 (the Prefix Information option, read in
  full), 6.2.1, 6.2.4 and 6.2.6 as ADR 0041 and research/dhcpv6-ipoe.md
  DH6-301 to DH6-466 read them, 7.2.4 (the Target Link-Layer Address
  option MUST be included on link layers that have addresses).
- rfc4862 5.5 in full (5.5.1 to 5.5.4: the host side of SLAAC, the A
  flag, the length rule, the two-hour rule, deprecation and expiry).
- rfc4941 by reference from rfc5072 sec 5 (the peer may form more than
  one identifier; not read beyond that, nothing in it binds the
  router).
- rfc9915 as research/dhcpv6-ipoe.md read it (DH6-1 to DH6-233): the
  in-band path changes the transport of the message, not one server
  rule; the engine package is driven unchanged (ADR 0040 point 1).
- rfc3162 2.2 (Framed-Interface-Id), 2.3 (Framed-IPv6-Prefix), 2.6
  (Framed-IPv6-Pool); rfc6911 2.1 (Framed-IPv6-Address for DHCPv6
  addresses, Framed-IPv6-Prefix and Framed-Interface-Id for SLAAC), 2.4
  (Framed-IPv6-Pool for SLAAC pools, Delegated-IPv6-Prefix-Pool for PD
  pools), 2.5 (Stateful-IPv6-Address-Pool); rfc4818 sec 1 (Delegated-
  IPv6-Prefix beside Framed-IPv6-Prefix in one packet).
- rfc7084 4.2 WLL-2, WLL-3, WAA-1, WAA-6, WPD-4 (what the CE router
  does on a PPP WAN; read as DH6-456 to DH6-464 hold them).
- TR-459 4.5.18 (PPPoEv6 immediate session creation, steps 1 to 14,
  figure 40), 4.5.19 and 4.5.20 by their references to it ("follows the
  same procedure as section 4.5.18 step 10 to 14"), R-27 to R-29 (the
  keepalive offload rows PP-80 to PP-82 already hold; the IPv6 half
  rides the same offloaded session).
- Ours: ADR 0040 (point 1: the engine frontend-neutral; point 7: the
  IA model, the pools, the RADIUS attributes; point 11: the contract),
  ADR 0041 (points 1 to 7: the RA per circuit, the gateway addresses,
  the NA responder, the announce, the hygiene; the prefix list left in
  the message for this step), ADR 0042 (the FIB source lookup, the
  encap6 node, the consequence naming bng_pppoe), design/dhcpv6-ipoe.md
  (the contract v0.5 section, the ND half, the engine's Delivery and
  Result, the pipeline's arms and Reinstall, the RADIUS reader),
  design/pppoe-and-radius.md (the frontend seam as built),
  internal/cp/pppoe (frontend.go, ipcp.go, session.go, delivery.go),
  internal/cp/ipoe/dhcpv6.go (how a frontend drives the engine),
  internal/cp/dhcpv6 (Delivery, Handle, Parse, Datagram),
  internal/cp/pipeline (Binding, Lease6, Arm, Allocator, FrameContext),
  internal/cp/aaa/radius/accept.go (readIPv6), internal/dataplane/vpp
  (pppoe.go, raparams.go, entities.go applyIpoeSession, the listener),
  osvbng-vpp plugins bng_pppoe (bng_pppoe.h, bng_pppoe_input.c,
  bng_pppoe_encap.c, bng_pppoe.api), bng_srg (bng_srg_ra.c,
  bng_srg_nd.c make_na) and bng_ipoe (bng_ipoe_input6.c), the lab's
  tests/07, 06, 10 and 03 configurations and osvbng.robot's IPv6
  keywords.
- v0 (osvbng at bbcf9e00): pkg/ppp/ipv6cp.go, internal/pppoe/ra.go,
  internal/pppoe/dhcpv6.go, internal/ra/ra.go, the wiring in
  internal/pppoe/session.go, component.go and setup.go, plugins/dhcp6/
  local/provider.go, plugins/auth/radius/defaults.go and accounting.go,
  osvbng/context/todo.md items 14 and 15 (lines 113 to 163),
  docs/configuration/dhcpv6.md and ipv6-profiles.md; osvbng-vpp at
  origin/main 9c689fa (the branch checked out locally, feat/hqos-
  migration, predates the PPPoE IPv6 API): plugins/osvbng_pppoe/
  osvbng_pppoe_decap.c and osvbng_pppoe.c.
- Oracles: bngblaster 0.9.30 source (bbl_access.c, bbl_tx.c,
  bbl_session.c, bbl_dhcpv6.c, bbl_protocols.c, bbl_config.c,
  bbl_stream.c, bbl_ctrl.c, bbl_stats.c, bbl_def.h) and its docs
  (access/pppoe, configuration/ppp_ip6cp, configuration/dhcpv6,
  configuration/session_traffic, configuration/interfaces_access,
  faq); pppd through v0 suite 33's `+ipv6` peer file only (its IPv6CP
  behaviour is not measured here).

### Options the specs leave open, and the choice

Each option with the recommendation; the "Decided" lines are Brandon's
through the question tool.

- **Our Interface-Identifier and the link-local on the PPP link
  (PP-92, PP-97).** rfc5072 4.1 prefers an EUI-derived, reproducible
  identifier; ADR 0041 point 4 made the gateway link-local of an IPoE
  circuit the modified EUI-64 of the MAC the circuit speaks from (the
  group's virtual MAC), identical on every member by construction, and
  bng_srg answers NS for it and sources the RA from it. The PPP link's
  router identity must be one address for the RA source (PP-100), the
  NS target (PP-104), the DHCPv6 reply source (PP-105) and the
  IPv6CP-negotiated identifier (PP-97), or the peer's view of its
  router splits. Recommended: our identifier is the modified EUI-64 of
  the group's virtual MAC (rfc5072 4.1 case 1: ff:fe inserted, the u
  bit inverted), the same derivation as `linkLocalOf` in the driver
  and `bng_srg_link_local_of` in the plugin, so our link-local on
  every PPP session of a group is the group's link-local, the one
  bng_srg already defends, on every member. The CP knows no port MAC
  (rule 5, cp-component-architecture.md gateway identity), so a PPPoE
  profile serving IPv6 on a circuit whose port is in no resilience
  group refuses the IPv6 half honestly: IPv6CP is Protocol-Rejected
  (rfc1661 5.7, the peer's "this NCP is not available here") with a
  counter naming the port, and the session comes up IPv4-only; the
  operator link-local leaf of ADR 0041 point 4's deferred list is the
  day an ungrouped port serves PPPoE IPv6, exactly as for the LDRA.
  The alternatives: a random per-session identifier journaled on the
  context (rfc5072 case 3) gives every session its own router
  link-local, which the NA responder cannot answer for without a
  per-session target list and the RA source would differ from the
  circuit's; the port MAC reported upward is identity the CP never
  carries. The peer's identifier is taken as rfc5072 4.1 says: a
  non-zero value different from ours is Acked, zero is Nak'd with a
  suggestion (the modified EUI-64 of the peer's own MAC with the u bit
  zero, reproducible across the peer's restarts and never ours, since
  ours derives from the virtual MAC), a value equal to ours is Nak'd
  with the same suggestion, both zero draws the Configure-Reject; the
  peer's link-local is fe80:: plus its identifier and is the entity's
  `ipv6_next_hop` (the delegated prefix's next hop and the unicast
  RA's destination, ADR 0042 point 1). A peer that omits the option is
  Nak'd once with the appended option (PP-95) and then accepted
  without it: a session without a peer identifier has no link-local to
  route the delegated prefix to and no RA destination, so its IPv6
  half is refused by name (IPv6CP closes, IPv4 stays).
- **The anti-spoof unit for SLAAC (the issue's first question).** A
  SLAAC host forms one or more addresses inside the advertised /64
  with identifiers of its own choosing (rfc5072 sec 5 names rfc4941;
  rfc4862 5.5.3 forms one per prefix; bngblaster uses its IPv6CP
  identifier, a CE router may use several). The address is therefore
  not knowable at the install and the filter unit is the prefix.
  Recommended: the /64 is the session's, routed to the session's DPO
  as the delegated prefix is (rfc8987 R-1's shape at a different
  length) and admitted as the session's source whole; upstream
  bng_pppoe checks a global source against the session's own prefixes
  (the SLAAC /64, the delegated prefix at its length, the IA_NA /128
  when one exists) by masked compare on the session entry, which the
  bihash already found by (client MAC, session id), the same place
  the IPv4 /32 is compared today. Not the per-address filter (the
  CPE's privacy addresses would be dropped, rfc5072 sec 5), and not
  ADR 0042's FIB source lookup: that shape exists because an IPoE
  session is found by its address, where a PPPoE session is found by
  its L2 identity first and three masked compares on a line already
  loaded cost less than a FIB walk (rule 4); the routes are still in
  the FIB for the downstream, so nothing is kept in step by hand. The
  ADR 0042 amendment records bng_pppoe's IPv6 node "in bng_ipoe's
  shape" as the DPO, the routes, the encap6 node with Packet Too Big,
  the counters and the capability, with the session-line compare as
  the upstream check.
- **The RA's unit on a PPP link (the issue's second question).**
  ADR 0041 point 2 made the circuit the advertising interface: one
  multicast RA per N:1 VLAN. A PPP link has no circuit multicast: an
  RA to ff02::1 inside a PPPoE session frame reaches exactly that
  session's peer (rfc2516 sec 6: session frames are unicast), and the
  RA's content is per session, because the Prefix Information option
  carries the session's own /64. Recommended: the PPP session is the
  advertising interface (rfc4861 3.2: a point-to-point link is handled
  like a multicast link, with its own link-local; PP-102's variables
  apply per link): bng_srg's RA state is keyed by the link, a circuit
  for IPoE or a PPPoE session (circuit, session id, client MAC, tags)
  for PPP, each with its own timer, its own burst at activation and
  its own prefix list; the "multicast" RA of a PPP link is framed in
  the session to the peer; an RS from the link is answered to the
  link's one peer after the 6.2.6 delay; a session's install programs
  the link's RA (the listener call becomes the link's RA config for
  PPP, one call carrying the parameters and the prefix), its end
  removes it with no final RA (ADR 0041 point 3's rule: the session's
  address is what ends; on a PPP link the router ends with the link,
  and a Router Lifetime 0 to a peer whose PPP is closing teaches
  nothing); the group's state gates every link as it gates every
  circuit. The RA parameters come from the pppoe profile's own
  `ipv6` container (below); the prefix from the session's SLAAC arm.
  No Source Link-Layer Address option and no Target Link-Layer Address
  option over PPP (PP-101: PPP has no link-layer address; v0 omitted
  them too; bngblaster sends a TLLAO in its NA over PPP and ignores the
  RA's absence of one). The alternative, the circuit as the unit with
  a per-session prefix list, cannot be framed: one circuit's RA cannot
  carry every session's /64 to every session's peer.
- **Where the SLAAC prefix comes from.** TR-459 4.5.18 step 11 has the
  CP obtain the prefixes "from the local address server or from AAA
  returned VSAs"; rfc6911 2.1 and 2.4 name the attributes
  (Framed-IPv6-Prefix, Framed-IPv6-Pool). Recommended: the subscriber
  profile gains a `slaac-pool` leafref to a pd-pool whose
  `delegated-length` is 64 (the `ipv6-pool-range` verifier holds the
  64, rfc4862 5.5.3 d: prefix length plus the 64-bit identifier is
  128), so the allocator's sequential prefix allocation, the group
  binding and the SrgPrefix projection are reused and no third pool
  kind exists; the Address stage gains a SLAAC arm beside IA_NA and
  IA_PD (`pipeline.ArmSLAAC`, a `Lease6` with the prefix, zero instants
  as the PPP IPv4 lease: held for the session's life), the journal's
  Lease and the session context carry it, the entity's
  SubscriberAddressing gains `slaac_prefix`. RADIUS: Framed-IPv6-Prefix
  with a length below 128 is the static SLAAC prefix for a frontend
  that advertises one (the pppoe frontend) and stays a framed route
  for the ipoe frontend, which advertises no prefix (rfc3162 2.3 reads
  both ways and rfc6911 2.1 settles it for SLAAC); Framed-IPv6-Pool
  names the SLAAC pool (rfc6911 2.4) and no longer falls back to the
  IA_NA pool, which step 6 took it for (research/dhcpv6-ipoe.md RAD-73
  as built; rfc6911 2.4 and 2.5 separate the two, Stateful-IPv6-
  Address-Pool being the DHCPv6 one), so an Accept naming only
  Framed-IPv6-Pool for an IPoE subscriber is counted and not applied
  (the twin of DH4-63); the local user gains `slaac-prefix` and
  `slaac-pool`. Framed-Interface-Id (PP-107) is read as the peer's
  identifier to Nak a zero or colliding request with, in place of the
  MAC-derived suggestion; it is never sent in the Access-Request
  (Authentication precedes IPv6CP, so the hint's precondition never
  holds). The alternatives: a new `slaac-pool` kind duplicating
  pd-pool; the ipv6-pool's prefix as one shared /64 (every session's
  route and filter would be the same /64, the anti-spoof above
  impossible).
- **Where the PPPoE IPv6 leaves live.** The RA parameters and the
  DHCPv6 server leaves are the ipoe profile's `ipv6` container (ADR
  0040 point 3, ADR 0041 point 3, design/dhcpv6-ipoe.md). The pppoe
  frontend needs the same leaves with the same meaning (the engine is
  frontend-neutral, ADR 0040 point 1; the RA sender is the UP's).
  Recommended: the two groupings (`ipv6-ra-config`, `dhcpv6-server-
  config`) move from osvbng-ipoe into osvbng-subscriber-management, the
  protocol-neutral hub (design/subscriber-management.md), with their
  leaves, defaults and descriptions unchanged, so osvbng-ipoe's tree is
  byte-identical to a reader and the pppoe profile gains an `ipv6`
  container (`enabled`, the two groupings) that `uses` them; the
  `ipoe-families` verifier's twin on the pppoe profile holds
  `server-duid` whenever `ipv6` is enabled. Nothing moves that is
  DHCPv4's or the relay's (`mode`, the relay leaves stay ipoe's). The
  alternatives: the leaves duplicated by hand in osvbng-pppoe (two
  copies to keep equal), or an `ipv6-profile` list referenced by both
  (one more list and one more indirection for values already per
  profile).
- **IA_NA, M and O over PPP.** TR-459 4.5.18 says "DHCPv6/SLAAC";
  rfc7084 WAA-6 has the CE request IA_NA when M = 1 and WPD-4 run
  prefix delegation when M or O is 1; bngblaster never requests IA_NA
  on PPPoE and starts DHCPv6 only from an RA with M or O set.
  Recommended: the engine is driven as built, so an IA_NA is served
  when the subscriber profile or the Accept supplies an address source
  (`ipv6-pool`, Framed-IPv6-Address, Stateful-IPv6-Address-Pool) and
  answered NoAddrsAvail otherwise (DH6-129, as under IPoE); the RA's M
  flag is 1 exactly when such a source exists for the session and O is
  1 whenever the profile serves IPv6 (DNS and the delegated prefix
  come by DHCPv6), a mechanism rule and not a leaf: a SLAAC plus PD
  profile advertises M = 0 O = 1 and a CE router asks for IA_PD and
  DNS only (WPD-4), where M = 1 would make it ask for an address the
  profile has no source for. Under IPoE both flags stay 1 (ADR 0041
  point 3): an IPoE subscriber has no SLAAC and its address is
  DHCPv6's.
- **When the entity is installed and re-asserted.** The IPv4 half
  installs at the IPCP Configure-Ack (PP-88, TR-459 4.5.2.2). rfc7084
  WLL-3 keeps the NCPs independent and bngblaster runs both at once
  after Authentication. Recommended: the frontend runs IPCP and IPv6CP
  side by side from the Network-Layer phase; the SLAAC /64 is offered
  at IPv6CP's start (the Address stage's Offer with the SLAAC arm, from
  the admission's static prefix, pool or the profile's `slaac-pool`)
  and bound at the IPv6CP Configure-Ack; the entity is installed at
  whichever NCP's Configure-Ack comes first (Commit, the record's
  pppoe arm carrying `ipcp_opened` and `ipv6cp_opened`, the peer's
  identifier and ours) and re-asserted by the same Commit when the
  second NCP opens (the core rewrites the context when the evidence
  changed, design/dhcpv6-ipoe.md "The pipeline") and again at the
  DHCPv6 Reply that binds the IA_PD or IA_NA arm (`Commit` on an
  installed session, as the ipoe frontend's second family); TR-459
  4.5.18 step 11's "session modification before the IPv6CP ack" is the
  re-assert before our Configure-Ack leaves, the shape ipcp.go has. A
  session whose IPCP the peer Protocol-Rejects or whose IPv4 pool is
  absent comes up IPv6-only when IPv6CP opens, and an IPv4-only peer
  that Protocol-Rejects IPv6CP (bngblaster with ip6cp off,
  bbl_access.c:1031-1040) closes that NCP alone (RXJ+, PP-41), as the
  step 4 note promised; a session where both NCPs finish without
  opening closes the link (ipcp.go's actTLF rule widened to "no NCP
  open"). The in-band DHCPv6 (PP-105): bng_pppoe punts a 0x0057 frame
  whose IPv6 next header is UDP and whose destination port is 547 as
  PPPOE_SESSION whatever the session's state, the pppoe frontend's
  session-frame dispatch parses the IPv6 datagram (a `ParseDatagram`
  on the engine's codec beside `Parse`), validates it (rfc9915 16 as
  `Validate`), drives `Handle` with the key's admission and the
  profile's Delivery (the reply source our link-local, DNS from the
  profile's lists or the Accept's), and sends the reply as a session
  frame to the peer through `ReplyAs(PPPOE_SESSION)`; a DHCPv6 message
  before IPv6CP is Opened is discarded (PP-89). The IA_PD and IA_NA
  arms expire and renew as under IPoE (the core's Tick, Reinstall
  narrowing the session, which keeps IPv4 and the SLAAC arm); the
  Release of the last arm never ends a PPPoE session, since the PPP
  link and its SLAAC arm remain. Accounting: Framed-IPv6-Prefix in the
  Accounting-Request is the SLAAC prefix for a PPPoE session (rfc6911
  2.1), Delegated-IPv6-Prefix the PD, Framed-IPv6-Address the IA_NA.
- **The dataplane shape (ADR 0042's consequence).** bng_pppoe gains a
  second cache line per session (the SLAAC /64, the delegated prefix
  with its length, the IA_NA /128, the peer's link-local, the IPv6
  FIB index), `bng-pppoe-encap6` registered as the DPO's IPv6 node on
  three routes in the session's VRF (the /64, the delegated prefix,
  the /128, each present when the session has it) doing ip6-rewrite's
  duty with ICMPv6 Time Exceeded and Packet Too Big against `ppp_mtu`
  and never fragmenting (rfc8200 5), the input node's 0x0057 branch
  (the punt rule above, then the source rule: a link-local source
  passes to a link-local or multicast destination only, rfc4291 2.5.6;
  a global source must lie in one of the session's prefixes; the
  decapsulated packet enters ip6-input on the circuit with the
  session's table), per-session rx6 and tx6 counters, `ipv6` true on
  the capability, and the API's add, dump and details carrying the
  members. bng_ipoe's input6 keeps passing a PPPoE session frame
  uncounted (bng_pppoe counted it). bng_srg's ND node answers an NS
  for the group's link-local or a global gateway that arrives inside
  a PPPoE session frame (the frame reaches ip6-local through
  bng_pppoe's decapsulation) with the PPPoE header kept in place and
  its LENGTH rewritten to the NA's size, no Target Link-Layer Address
  option (PP-101), and hands an RS to the link's RA state by the
  PPPoE session id read from the header; the RA builder frames a PPP
  link's RA as Ethernet to the peer's MAC, the PPPoE header with the
  link's session id, protocol 0x0057, then the IPv6 RA to ff02::1
  from the group's link-local without a Source Link-Layer Address
  option and with the link's Prefix Information option. The announce
  (ADR 0037, ADR 0041 point 6) needs no PPP entry: a PPPoE session's
  activation announce is its Echo-Request (ADR 0035), which moves the
  virtual MAC in the access network for both families at once.

Decided (Brandon, 2026-10-25, eight questions in two rounds through
the question tool, every recommendation taken): the /64 as the
anti-spoof unit by the session-line compare; the PPP session as the
advertising interface with the RA framed in the session and no
link-layer options over PPP; the SLAAC prefix from a `slaac-pool` that
is a pd-pool of length 64, Framed-IPv6-Prefix below /128 as the static
one and Framed-IPv6-Pool as the pool with step 6's IA_NA fallback
removed, Framed-Interface-Id as the Nak suggestion; our identifier the
modified EUI-64 of the group's virtual MAC with the IPv6 half
Protocol-Rejected on an ungrouped port; the two groupings moved to
osvbng-subscriber-management and the pppoe profile's `ipv6` container
using them; the engine as built with M = 1 only when an IA_NA source
exists and O = 1 whenever IPv6 is served; the entity at the first NCP
to open, re-asserted at the second and at the DHCPv6 Reply; the lab as
suites 07 and 06 on a one-member group and suite 10 dual stack across
the switchover. ADR 0041 and ADR 0042 carry the amendments;
design/pppoe-and-radius.md "IPv6 over PPP" maps PP-89 to PP-110.

### v0 behavior and audited defects (the IPv6 half)

Provenance (git log --follow at bbcf9e00): pkg/ppp/ipv6cp.go (87aef691,
b04c7356), internal/pppoe/ra.go (f13730d3, 84dc8807),
internal/pppoe/dhcpv6.go (84dc8807) and internal/ra/ra.go (84dc8807)
are Brandon's alone. osvbng-vpp's osvbng_pppoe at origin/main carries
one Tim Raphael commit (75a46a5, hqos) beside Brandon's; nothing of
osvbng_pppoe is taken, bng_pppoe being written from the RFCs and ADR
0034.

What v0 did: IPv6CP's own identifier was the modified EUI-64 of the
BNG MAC (the SRG virtual MAC when set, else the physical access MAC;
ipv6cp.go:19-32, session.go:548-554, 986-1011) and random for the LNS;
the peer's zero or colliding identifier was Nak'd with a fresh random
value (ipv6cp.go:92-99), a valid one Acked and stored but never read
(:100-102); IPCP and IPv6CP started together after authentication
(session.go:545-557); a session opened on either NCP (:697-699). The
RA was built in the CP per session (ra.go:157-253): source the EUI-64
link-local of the BNG MAC, hop limit 255, M and O from `dhcpv6.ra`,
Router Lifetime 1800 capped at 9000, no Source Link-Layer Address
option on PPP, no MTU, RDNSS or DNSSL, one Prefix Information option
per IA_NA pool network with L = 1 and A never set (:203), lifetimes
zero when off-link; sent on IPv6CP open as a burst of three 16 s apart
and then from a hash wheel sized once at start (:115-198, component.go:
447-451), to ff02::1 inside a PPPoE session frame built in Go and
written to the punt egress ring (session.go:931-984); an RS answered
at once with no delay or limit (:1038-1064). DHCPv6 over PPP: the
plugin punted every multicast-destined 0x0057 frame (decap.c:301-325)
and forwarded unicast IPv6 to ip6-input with no source check
(:335-352); the CP matched UDP 547 (session.go:1029-1031), ran the
same three providers as IPoE under a 16-slot semaphore (component.go:
285; dhcpv6.go:54-65), pre-allocated an IA_NA address per session at
NCP start whatever the client asked (session.go:504-514, 592-626), and
bound the IA_NA /128 and the delegated prefix as routes via the
per-session interface (osvbng_pppoe.c:572-589, 632-651) with no /64
WAN route. RADIUS: Delegated-IPv6-Prefix and Framed-IPv6-Address
reached the session (defaults.go:87-88), Framed-IPv6-Prefix was mapped
(`ipv6_wan_prefix`) and never read by PPPoE; accounting sent 97 and 123
and not 168.

Audited defects, numbered on from the step 4 list; the rewrite
reproduces none:

18. A Configure-Nak of our identifier was adopted as ours
    (ipv6cp.go:125-134) while the RA, NA and DHCPv6 sources stayed the
    MAC-derived link-local (ra.go:377, session.go:1058, dhcpv6.go:149),
    so after a Nak the peer's negotiated router identity and the
    advertised one differed (rfc5072 sec 5). Ours: our identifier is
    the group's and a Nak of it is answered by repeating it (rfc1661
    5.3: modifying is a MAY, and ours is not negotiable), the link
    closing at Max-Configure if the peer insists.
19. The peer's identifier was stored and never used or checked
    (ipv6cp.go:101); RS, NS and DHCPv6 were accepted from any source
    and DHCPv6 replies went to whatever source arrived (dhcpv6.go:
    44-46). Ours: the peer's link-local is fe80:: plus its identifier,
    the entity's next hop, and a DHCPv6 or ND message from another
    source is dropped and counted.
20. The Nak suggestion was fresh random per request (ipv6cp.go:95, 98,
    154-164), unstable and unscreened against rfc5453. Ours: the
    modified EUI-64 of the peer's MAC with u = 0, reproducible.
21. A Protocol-Reject of IPv6CP was answered with Close, a
    Terminate-Request to a peer that just rejected the protocol
    (session.go:875-886, fsm.go:171-193) instead of RXJ- (rfc1661 4.1;
    PP-41). Ours: RXJ+ closes the NCP silently (the step 4 automaton
    already does this for IPCP).
22. IPv6CP was started and an RS answered with M = 1, O = 1 and a
    default route on groups with no IPv6 profile (session.go:556-557,
    1043-1062). Ours: a profile without `ipv6` Protocol-Rejects IPv6CP
    and advertises nothing.
23. The Prefix Information option never set A and advertised the shared
    IA_NA pool network, with zero lifetimes when off-link (ra.go:96-108,
    193-203): SLAAC was impossible and no per-session /64 existed;
    Framed-IPv6-Prefix was dropped. Ours: a per-session /64 with A = 1
    from the SLAAC pool or the Accept.
24. RS replies had no delay or rate limit (session.go:1038-1064;
    rfc4861 6.2.6). Ours: bng_srg's 6.2.6 delay and intake limit apply
    per link.
25. Router Lifetime 0 disabled every periodic RA (ra.go:126-130,
    383-386) and the cease RA kept M and O (rfc4861 6.2.1 lets a
    non-default router keep advertising). Ours: the UP's RA sender as
    ADR 0041 built it, lifetime 0 or in range, the cadence independent
    of it.
26. The RA wheel was sized once at start (component.go:447-451), so a
    lowered interval took effect late. Ours: the UP's per-link timer.
27. The RS, NS and DHCPv6 responders had no SRG gate, so a standby that
    received punts answered them, and the BNG MAC fell back to the
    physical MAC on an ungrouped port so the router link-local
    differed between members (component.go:540-560; session.go:
    996-1008; v0 todo 15). Ours: bng_srg answers on the active member
    only from the group's link-local; an ungrouped port refuses the
    IPv6 half.
28. HA promotion lost all IPv6: restoreFromHASync never restored the
    IPv6CP automaton, never enrolled the RA, never programmed the
    routes (component.go:1389-1615), so a promoted member dropped every
    0x0057 punt and sent no RA. Ours: the entity with its IPv6 members
    is on every member, the RA runs on the UP, the context record
    rebuilds the NCP states (PP-87's shape).
29. State keyed by sw_if_index and a startup race: bindDHCPv6 skipped
    the dataplane while the async session add was pending
    (dhcpv6.go:183) and nothing replayed it (session.go:787-853), so a
    Request between IPv6CP open and the add left a lease with no
    route; restore inferred IPv6CP Opened from a pre-allocated address
    (component.go:1244-1250). Ours: the binding rides the entity
    through Commit under the key's lock; the record carries the NCP
    states.
30. The local DHCPv6 server DUID was DUID-LLT from process start and
    a fake MAC, never validated on Request or Renew (local/provider.go:
    130-137): D6-1 and D6-2 of the step 6 note, closed by ADR 0040
    point 4's DUID-EN which the PPPoE path presents unchanged.
31. Only multicast-destined 0x0057 frames were punted (decap.c:
    309-325); a unicast NS for the gateway's link-local went to
    ip6-input and VPP's responder. Ours: bng_pppoe decapsulates every
    0x0057 frame of a session and bng_srg's ND node on ip6-local sees
    the NS.
32. IPv6CP going down left the /128 and PD routes and the lease in
    place (session.go:682-688). Ours: IPv6CP's This-Layer-Down frees
    the SLAAC arm and re-asserts the entity without the IPv6 members
    (Reinstall); the DHCPv6 arms expire or are released as the core
    does.
33. No upstream IPv6 anti-spoof at all (decap.c:335-352; uRPF optional
    and off by default). Ours: the session-line compare above.
34. A v6-only session was programmed with a shared IPv4 /32
    (100.64.0.1 when no pool existed, session.go:532-534). Ours: a
    session holds IPv4, IPv6 or both; no invented address (rule 8a).
35. The DHCPv6 send path read session fields without the mutex
    (ra.go:251, 283; dhcpv6.go:153); a changed client DUID locked the
    session out of DHCPv6 (dhcpv6.go:35-40). Ours: the engine's binding
    is per key with the DUID as the arm's identity (a new DUID takes
    the binding over, ADR 0040 point 7); the frontend's sends are under
    the session's mutex.

### Oracles and real equipment (the IPv6 half)

bngblaster 0.9.30 (code/bngblaster/src):

- IPv6CP starts with IPCP after authentication (bbl_access.c:850-862,
  929-941; at LCP open without authentication, :1376-1389), gated by
  the access interface's `ip6cp` (bbl_config.c:1384-1388, default the
  global `ppp.ip6cp.enable`, true). Its Configure-Request carries the
  Interface-Identifier alone (bbl_tx.c:730-734), the identifier built
  from the client MAC as mac[0..2]:ff:fe:mac[3..5] with the u bit NOT
  inverted (bbl_session.c:907-915; the MAC is 02:00:..., so the
  identifier is 0200:MMff:feXX:XXXX, never zero). It Acks whatever we
  request, a zero identifier included, echoing our options byte for
  byte (bbl_access.c:1046-1079, bbl_tx.c:767-769); a Configure-Request
  of ours with no options is Acked with its own identifier inserted
  (bbl_tx.c:770-772). A Nak with a non-zero identifier is adopted
  (:1080-1088); a Configure-Reject is not handled and the request is
  retransmitted until the timeout (5 s, 10 retries,
  bbl_config.c:4694-4695), after which IPv6CP is CLOSED, which does not
  count as success: a timed-out IPv6CP with IPCP open leaves the
  session in PPP Network forever (:683-701, :965-976). Our
  Protocol-Reject of IPv6CP marks it REJECTED, which counts as success
  (:1595-1602, :970), so an IPv4-only profile brings the session up.
  With `ip6cp` disabled it Protocol-Rejects ours (:1031-1040, the
  global setting). The session is Established the moment both NCPs are
  in {DISABLED, REJECTED, OPENED} (:985-1017): no RA, SLAAC or DHCPv6
  is awaited, unlike IPoE (:497-509).
- On IPv6CP open the link-local becomes fe80:: plus its own identifier
  (:1064-1066) and an RS is queued: protocol 0x0057, from the
  link-local to ff02::2, hop limit 255, no options (bbl_tx.c:390-416,
  bbl_protocols.c:900-903), retransmitted every 5 s without limit
  until an RA arrives (bbl_tx.c:363-372). Only the first RA is
  processed (bbl_access.c:541-543); nothing of it is validated (no
  checksum, hop limit, source or flag check, bbl_protocols.c:2560-2589);
  an address is formed only when a Prefix Information option is
  present, from its upper 64 bits and the IPv6CP identifier (:544-547),
  which activates the ipv6 endpoint (:548-550); the A and L flags, the
  lifetimes and the prefix length are not checked, the last option
  wins. RDNSS is read (two addresses) only when a prefix was present
  (:554-559). DHCPv6 starts only if the first RA has M or O set
  (:569-575): an RA before DHCPv6 is required, and an RA without the
  flags disables DHCPv6 for the life of that IPv6CP instance. Without a
  prefix the ipv6 streams never start although the session is
  Established (bbl_stream.c:1384-1386, 1822-1830).
- DHCPv6 over PPP never requests IA_NA (the IAID is assigned for IPoE
  only, bbl_dhcpv6.c:110-113) and ignores an IA_NA the server returns
  (:298); IA_PD with a ::/0 hint, Rapid Commit when configured, an ORO
  of DNS only, DUID-LL of the client MAC (bbl_session.c:929-932), from
  the link-local to ff02::1:2 on 546 to 547, hop limit 64 (bbl_tx.c:
  561-590). Only the transaction id is checked on receipt (:244); a
  Reply straight from SELECTING is accepted whether or not Rapid Commit
  was echoed (:266-339); a Reply without an IA_PD prefix is rejected
  when PD was requested (:208); the delegated prefix's ::1 becomes the
  ipv6pd stream's source (:317-324); Renew at T1, a new Solicit at T2
  (no Rebind), fixed 5 s retransmits up to 10 then restart (bbl_tx.c:
  483-504). It sends no NS or DAD over PPP (bbl_tx.c:446-448) and
  answers an NS for its SLAAC address or link-local with S plus O and a
  Target Link-Layer Address option carrying its MAC (bbl_access.c:
  578-587, bbl_protocols.c:935-946); it answers any echo request.
- What the suites can read: `session-info` carries `ip6cp-state`,
  `ipv6-prefix` (the RA's prefix and length), `ipv6-delegated-prefix`,
  `ipv6-dns1`, `ipv6-dns2`, `dhcpv6-state`, `tx-icmpv6`, `rx-icmpv6`
  (bbl_session.c:1342-1390) and no SLAAC address field (it shows as
  the `session-ipv6` stream's source in `session-streams`); the
  `session-traffic` keys `ipv6-pps` and `ipv6pd-pps` drive the two
  streams, sourced from the SLAAC address and from PD::1
  (bbl_stream.c:177-190); the report's verified-flows counters cover
  `ipv6` and `ipv6pd` up and down.
- pppd: `+ipv6` negotiates IPv6CP with a random or MAC-derived
  identifier and accepts a Nak; its SLAAC and DHCPv6 behaviour over
  the lab PPP link is not measured here (suite 09 stays IPv4).
- Real CPE: not in the lab. Noted for the implementation: a CE router
  forms a SLAAC address with its own identifier (not the IPv6CP one,
  rfc5072 sec 5 allows it), may use privacy addresses, and runs DHCPv6
  for IA_PD on M or O (rfc7084 WPD-4) and IA_NA on M (WAA-6).

### No-lock-in and resilience answers (the IPv6 half)

- A second access protocol (rule 9, question 1): L2TP LNS forwards
  ND and DHCPv6 to the LNS (TR-459 A.4) and runs IPv6CP over its own
  transport with the same PPP library when the LNS mode lands; nothing
  here names the Ethernet beneath the PPP session beyond the UP's
  framing. The dhcpv6 engine is driven by a second frontend without a
  change (ADR 0040 point 1 held).
- A second transport (question 2): the PPP link's identity is the
  circuit, the session id and the client MAC; the RA state in bng_srg
  is keyed by that and the frame is built from the session's rewrite,
  whatever the tags or the tunnel beneath.
- A non-VPP UP (question 3): the entity carries the SLAAC prefix, the
  delegated prefix, the IA_NA address, the peer's link-local and the
  link's RA parameters with its prefix; a UP implements the per-link
  RA, the NA answer, the three routes, the source check and the
  counters and advertises `ipv6` and `nd_offload`; the pppoe frontend
  gates the IPv6 half on both bits on every member and
  Protocol-Rejects IPv6CP without them (the IPv4 half stays).
- Hardcoded policy (question 4): the SLAAC pool, the static prefix,
  the RA leaves and the DHCPv6 leaves are the profile's or the
  Accept's; the identifier derivation, the M flag rule, the omission
  of the link-layer options and the in-band punt rule are mechanism,
  recorded here and in the ADR amendments.
- Resilience (rule 10, question 5). Projected to every member: the
  PppoeSession entity with its IPv6 members and its RA parameters, so
  both members hold the routes, the filter and the RA state; the
  group's link-local is the RA source, the NS target and the DHCPv6
  reply source on every member because it derives from the virtual
  MAC. On a group state change: the backup's bng_srg sends no RA and
  answers no NS for the link (ADR 0041), bng_pppoe's gate stops the
  echoes (ADR 0034); the new active's RA burst per link starts at
  activation and its first Echo-Request moves the MAC (ADR 0035); the
  CPE's default router, its SLAAC address and its delegated prefix
  are unchanged across the move (rfc4861 6.2.8 satisfied: the same
  source). CP failover: the context record's pppoe arm carries
  `ipv6cp_opened`, the peer's identifier and ours; the lease record
  carries the SLAAC, IA_NA and IA_PD arms; a restored CP rebuilds the
  NCP states without renegotiating and answers the next DHCPv6 Renew
  from the record with the same DUID-EN (ADR 0040 point 4). The exit
  suite runs a dual-stack PPPoE session on the two-UP group through a
  switchover both ways with the ipv6 and ipv6pd flows verified and
  sessions-flapped 0.

### Exit (the IPv6 half)

- The two decisions grilled and the ADR amendments written (ADR 0041:
  the prefix list and the PPP link as an advertising interface; ADR
  0042: bng_pppoe's IPv6 node); the design section of design/pppoe-
  and-radius.md with PP-89 to PP-110 mapped.
- Go: IPv6CP tests per rfc5072 4.1 cell (the four responses, the Nak
  and Reject rules, the appended option, the identifier derivation and
  the u bit), the in-band DHCPv6 dispatch and reply framing, the
  install at the first NCP and the re-assert at the second and at the
  Reply, the IPv6-only and IPv4-only sessions, the Protocol-Reject of
  either NCP, the refusal on an ungrouped port and without the
  capability bits, the entity's IPv6 members and RA from the record,
  the RADIUS reader's Framed-IPv6-Prefix, Framed-IPv6-Pool and
  Framed-Interface-Id, the allocator's SLAAC arm, the driver's PPPoE
  IPv6 programming and per-link RA.
- Lab: tests/07-pppoe-local's IPv6 half (v0 suite 04: bngblaster with
  ip6cp and dhcpv6 ia-pd, the SLAAC prefix in `ipv6-prefix`, the
  delegated prefix, the ipv6 and ipv6pd flows both ways, the routes
  and counters in `show bng_pppoe sessions`, the RA on the link with
  A = 1 and the profile's content, the NS for the gateway answered,
  the IPv4-only client Protocol-Rejecting IPv6CP), tests/06-pppoe-
  radius's IPv6 attributes (v0 suite 06: Framed-IPv6-Prefix,
  Delegated-IPv6-Prefix, Framed-IPv6-Pool, Delegated-IPv6-Prefix-Pool,
  DNS-Server-IPv6-Address, the accounting attributes) with the port in
  a one-member group as suite 04 has, and tests/10-pppoe-switchover's
  dual-stack session across a switchover both ways; the perf rig's
  pppoe6 baseline (input pass, spoofed, encap6) recorded in the
  osvbng-vpp PR.

## TCP MSS clamp (issue #221)

The one open row of work package 4 (design/v0-parity-plan.md, suite
22's MSS half). The contract has carried `ServiceBundle.MssClamp`
since v0.1 with no producer, the service profile has no mss leaf and
neither session plugin rewrites anything. This section is the rule 11
note for all three; its ledger rows are PP-111 to PP-116 above.

### Question (the MSS half)

A subscriber whose link carries less than 1500 octets of IP (a PPP
link at the rfc2516 MRU of 1492, the common case without the rfc4638
tag) loses large TCP segments: a host behind the CPE announces an MSS
of 1460 from its 1500 byte LAN, the far end sends 1500 byte packets,
and the BNG's downstream encapsulation cannot carry them. bng_pppoe
does not fragment (ADR 0034 point 1: a counted drop, ICMP when DF is
set, "the MSS clamp is the mitigation for TCP"), and Path MTU Discovery
across the public internet is broken often enough that the ICMP never
reaches the sender (rfc6691 5.4: fragments and oversized packets are
dropped by middleboxes). Every BNG rewrites the MSS option of the SYNs
that cross the subscriber link to the link's capacity; v0 did
(docs/configuration/subscriber-groups.md, Group MSS Clamp) and suite 22
asserted the values. Without it an osvbng PPPoE subscriber at 1492 has
broken TCP to any peer behind a PMTUD black hole.

### Sources read (the MSS half)

- rfc9293 (TCP, obsoleting rfc793): 3.1 the header and the checksum
  over header and text; 3.2 the mandatory option set (End of Option
  List kind 0, No-Operation kind 1, Maximum Segment Size kind 2 length
  4, MUST-65 the option only in a SYN, MUST-68 the length octets,
  MUST-69 zero padding past End of Option List); 3.7.1 the MSS option
  (MUST-14 to MUST-16, MUST-67, SHLD-5: the value is the effective MTU
  minus the fixed IP and TCP headers, the defaults 536 and 1220, the
  effective send MSS the smaller of the received value and what IP
  permits). Fetched into the corpus for this note.
- rfc6691 (TCP options and MSS, updating rfc879): sec 2 the short
  statement (decrease by the fixed headers only, SHOULD and SHOULD
  NOT), sec 3.1 and 4 why options are not counted, 5.1 PMTUD and a
  too-small MSS, 5.4 fragmentation, Appendix A the rfc1122 derivation
  (EMTU_R minus 20 minus 20 or 40). Fetched.
- rfc879 (the TCP maximum segment size): sec 3 the option is an
  announcement from the data receiver, independent per direction,
  counting data octets only; sec 7 the three header-size positions and
  the liberal one chosen; sec 9 and 10 source and gateway
  fragmentation; sec 13 the rule (IP maximum datagram size minus
  forty). Fetched.
- rfc894 (IP over Ethernet): the maximum data field of 1500 octets,
  the IPoE subscriber's link. Fetched.
- rfc8200 sec 5: the IPv6 minimum link MTU of 1280, PPP links
  configured at 1280 or more. rfc1661 6.1 and rfc4638 (PP-18, PP-30,
  PP-57): the MRU the clamp derives from on a PPP link; the entity's
  `ppp_mtu` is the peer's acknowledged MRU (research above, "MRU and
  PPP-Max-Payload").
- TR-459: no MSS text anywhere (grep of tr-459.md). 6.8.1.4 Forwarding
  Parameters carries an MTU IE per FAR "primarily used in the case of
  PPPoE", which is the `ppp_mtu` the entity already carries; a per
  session service with no TR-459 IE rides the contract's ServiceBundle
  as design/up-contract.md placed it in v0.1 (the issue's citation of
  4.5.42 is RG initiated LCP termination for L2TP, not this). 4.5.33
  session modification is how a changed service reaches the UP.
- VPP 26.06 src/plugins/mss_clamp (Apache-2.0, Cisco 2018), read as the
  reference for the option walk and the incremental checksum update
  (mss_clamp_node.c mssc_mss_fixup): a per-interface feature on the
  ip4-unicast, ip4-output, ip6-unicast and ip6-output arcs with one
  value per interface per family. Not used here (below), the option
  walk is written fresh against rfc9293 3.2.
- v0 at osvbng HEAD: pkg/config/subscriber/mss_clamp.go (the
  derivation), pkg/southbound/mss_clamp.go (the policy type and the
  interface), pkg/southbound/vpp/mss_clamp.go (the plugin call, both
  directions by bitmask), pkg/southbound/vpp/sessions_pppoe.go:153 and
  internal/pppoe/component.go:727-737 (the per-session call with the
  negotiated MRU), pkg/southbound/vpp/interfaces.go:110 (the IPoE
  clamp on the access sub-interface), docs/configuration/
  subscriber-groups.md:114-124, tests/22-mss-clamp. Provenance
  (`git log --follow`): mss_clamp.go in both packages and the suite
  were created by Brandon in 07a9f859 (#279) and touched only by
  Brandon since; sessions_pppoe.go is Brandon's throughout.
  interfaces.go carries kbu9999's promisc handling (#301) and nothing
  of it is read for shape or ported.

### Options the specs leave open, and the choice (the MSS half)

Each with the recommendation; grilled with Brandon before the ADR
(the decisions are recorded below the list).

- **Where the rewrite runs.** Two candidates. (a) VPP's mss_clamp
  plugin, a feature per interface per family on the unicast and output
  arcs. It cannot serve: downstream, both session plugins' DPO nodes
  prepend the rewrite and hand the frame to interface-output on the
  port, so no ip4-output arc of any circuit runs (ADR 0034 and 0036:
  no interface per session, no adjacency); upstream, the arc runs on
  the circuit, where an N:1 VLAN carries sessions with different MRUs
  and one value per interface is wrong for all but one of them. v0
  used it per session only because it had an interface per session,
  the shape ADR 0034 rejected on rule 4. (b) The rewrite in the
  session plugins' own nodes, where the session line is already
  loaded: `bng-pppoe-encap4` and `-encap6` before the rewrite is
  prepended, `bng-pppoe-input` after the source check, `bng-ipoe-
  encap4`, `-encap6`, `-input` and `-input6` likewise. Two u16 per
  session (IPv4 and IPv6, 0 for none) in spare bytes of the session
  struct (bng_pppoe has a two-byte `_pad` on the first line and three
  on the second; bng_ipoe three on the first and fifteen on the
  second), so no line grows. Hot-path cost: one compare of the IP
  protocol and one of the SYN flag per packet, both in the header the
  node already reads, `PREDICT_FALSE` on the SYN; the option walk,
  the rewrite and the checksum update run on SYNs only, a few per
  connection. Counted per node ("TCP SYN MSS clamped"). Recommended:
  (b), the session plugins' nodes, per session, both directions,
  both families.
- **What rides the contract.** `MssClamp {enabled, ipv4_mss,
  ipv6_mss}` as it stands: resolved values, the CP's arithmetic, the
  same on every member. The UP programs two integers and derives
  nothing (rule 9 question 3: any UP can). The plugin API gains the
  two values on `session_add` and `session_details` and a `mss_clamp`
  capability bit (version 1.2); the driver refuses an entity whose
  clamp is enabled on a plugin without the bit, by name, and adopts
  the values from the dump. No CP admission gate for it: the clamp is
  not something the CP could do itself as the echo was (ADR 0032
  point 5's reason), and a member that cannot honour it reports the
  refusal through EntityStatus, which the audit shows; the compose
  mock advertises nothing and applies the field as it applies every
  other. Recommended as written.
- **Who derives the auto value.** The pipeline core (rule 6: services
  are the core's), at the install, from one fact the frontend owns:
  the largest IP packet the subscriber's link carries. The Frontend
  interface gains `LinkMTU(sc) uint32`: the pppoe frontend answers
  the record's peer MRU (rfc1661 6.1; 1492 or the rfc4638 value), the
  ipoe frontend answers 1500 (rfc894, the Ethernet data field; the
  protocol negotiates no MTU with the client). The core's arithmetic
  is PP-111's and nothing else. Alternatives: each frontend derives
  (duplicates the arithmetic, rule 6 leakage); the UP derives from
  what it knows (the plugin's `ppp_mtu` or the circuit's MTU vector:
  the IPoE case is wrong on a jumbo access link whose CPE is 1500,
  v0's stated reason for a separate path MTU, and the CP could not
  show the values). Recommended: the core, from `LinkMTU`.
- **The profile's leaves.** On the service profile (the ServiceBundle
  is the service profile's, and RADIUS selects the service profile by
  the Veesix VSA, which is how an operator gives one subscriber
  another clamp), a container `tcp-mss-clamp` with `enabled`
  (boolean) and `ipv4-mss`, `ipv6-mss` (uint16, explicit values that
  beat the auto derivation, ranges 536 to 8960 and 1220 to 8940 from
  the defaults and a 9000 jumbo link less the headers). Unset
  explicit values mean auto. v0's fourth leaf, `subscriber-path-mtu`
  for the IPoE derivation, is not carried: no current deployment
  needs it (rule 1), and an IPoE path narrower than Ethernet is said
  with the explicit leaves. A `mode` enumeration (DISABLED, AUTO,
  EXPLICIT) says the same in more words. Recommended: the three
  leaves.
- **Enabled by default or not.** v0 enabled it for every group
  ("because broken PMTUD middleboxes are common on the public
  internet"). The clamp at the path MTU less the fixed headers is the
  value PMTUD would converge to, so rfc6691 5.1's caution against a
  too-small MSS does not bite, and a profile that says nothing gets
  TCP that works through the black holes the Question names.
  Disabling is `enabled false`, for a deployment where every link in
  the path does PMTUD. Recommended: default true. The alternative is
  default false and every operator opting in, which is the knob most
  BNGs ship off and most operators turn on.
- **The IPoE default.** The issue asks whether an IPoE session clamps
  from the port MTU. No: the port MTU is the access link's, which an
  operator runs above 1500 for MPLS or SR in the access network while
  the CPE's LAN stays at 1500 (v0's reasoning, subscriber-groups.md),
  and the CP does not hold it (the port entity has no mtu leaf). The
  IPoE link MTU is Ethernet's 1500 (rfc894) from the ipoe frontend's
  `LinkMTU`, so the auto values are 1460 and 1440; a narrower path is
  the explicit leaves. Recommended as stated.
- **Which SYNs.** Every TCP segment with SYN set in either direction,
  SYN-ACK included (the far end's announcement to the subscriber,
  PP-113), on IPv4 and IPv6. IPv4 options are stepped over by the
  header length; an IPv6 SYN behind an extension header is not walked
  (the fixed header's Next Header must be TCP) and passes unclamped,
  counted, as the in-band DHCPv6 rule reads a fixed offset (ADR 0042
  amendment point 4). A SYN whose option list is malformed (PP-114)
  passes untouched; a SYN without the option is not given one
  (PP-112). An option at or below the clamp is left alone (PP-113).
  Recommended as stated.
- **The ledger ids.** PP-111 to PP-116 in this note's ledger: the
  clamp is a service of the PPPoE work package and the rows live
  with the MRU rows they derive from, as the issue placed them.

### v0 behavior and audited defects (the MSS half)

- v0 clamped a PPPoE session on its per-session VPP interface with
  VPP's mss_clamp plugin, both directions in one call
  (`EnableMSSClamp(swIfIndex, policy)`, the direction enum used as a
  bitmask RX|TX, pkg/southbound/vpp/mss_clamp.go:15-20), the values
  from the subscriber group's `mss-clamp` (internal/pppoe/
  component.go:727-737: the negotiated PPP MTU less 40 and 60 unless
  explicit values were set) and re-applied on restore (:1484). An IPoE
  group was clamped on the access sub-interface at its creation
  (pkg/southbound/vpp/interfaces.go:110) from `subscriber-path-mtu`
  (default 1500): per circuit, not per session, so one value for every
  subscriber of a VLAN. tests/22 asserted 1500 negotiated, 1460 and
  1440 on the API and `show interface tcp-mss-clamp` naming the
  session interface; it never sent a SYN.
- Defects, none reproduced here: (1) keyed by sw_if_index and bound
  to an interface per session (rule 5; ADR 0034); (2) the policy on
  the subscriber group, the circuit's choice, so RADIUS could not vary
  it per subscriber, where osvbng's service profile is selectable by the
  VSA; (3) the IPoE clamp per circuit rather than per session, and
  absent from the UP-side session model entirely; (4) a derivation
  that returned 0 (no clamp) for an MTU under 40 or 60 instead of
  refusing a nonsensical configuration; (5) no dataplane proof in the
  suite.

### Oracles and real equipment (the MSS half)

- bngblaster 0.9.30 (the lab's subscriber) generates no TCP in our
  suites; its HTTP client rides an lwIP stack whose MSS is its own
  and is not configured in any topology. The proof is a raw-socket
  SYN from the subscribers container (python3, no scapy, no tcpdump
  in the image: tests/lib/nd-client.py's shape), framed inside the
  PPPoE session on eth1 with a chosen MSS, its forwarded copy read on
  eth2 behind the core; and the reverse, a SYN-ACK or SYN from eth2
  toward the subscriber's address read inside the session on eth1.
  Both topologies that matter have both edges on the one container
  (tests/08 directly, tests/10 through the FRR core).
- Linux pppd (tests/09) and a CPE's own TCP announce MRU minus 40
  themselves (1452 at 1492), so the clamp rewrites nothing for the
  CPE's own connections; the rewrite shows on the SYN of a host behind
  the CPE whose LAN is 1500 (1460 announced), which is the home
  network case and what the tool sends.
- Vendor BNGs (Juniper `tcp-mss`, Cisco `ip tcp adjust-mss`, Nokia
  `tcp-mss-adjust`) all rewrite both directions per subscriber
  interface and lower only; none adds an option or touches a non-SYN.

### No-lock-in and resilience answers (the MSS half)

- A second access protocol: implements `LinkMTU` (L2TP LNS answers
  the LCP MRU of its PPP link) and gets the clamp with no core change;
  the arithmetic and the leaves are the core's and the service
  profile's.
- A second transport: the values sit on the session line of a plugin
  that already knows nothing of ports, tags or tunnels; nothing in the
  derivation names a transport.
- A non-VPP UP: programs two integers per session and rewrites SYNs
  at its own forwarding edge; it advertises the capability or the
  driver refuses the entity by name.
- Hardcoded policy: enabled and the explicit values are leaves; the
  derivation is rfc6691's; the one constant is Ethernet's 1500 for a
  protocol that negotiates no MTU, which the explicit leaves override.
- Resilience (rule 10): the clamp is in the ServiceBundle of the
  entity projected to every member, identical on each (the values
  depend on the record and the profile, not on the UP); a switchover
  changes nothing, the new active rewrites the next SYN with the same
  values; the plugin holds the values across a CP outage and the
  driver adopts them from the dump after an agent restart; a restored
  CP re-derives the same values from the record's MRU and the
  profile at the next re-assert.

### Exit (the MSS half)

- Go: the derivation and the leaves in `internal/cp/pipeline`
  (explicit beats auto, auto from `LinkMTU`, disabled yields no
  clamp, the verifier on the ranges and on explicit values under
  `enabled false`); `LinkMTU` of both frontends; the driver programs
  and adopts the values and refuses an enabled clamp on a plugin
  without the capability.
- Lab: tests/08-pppoe-max-payload "The Session's MSS Clamp Follows
  The Negotiated MRU" (1460 and 1440 at 1500, 1452 and 1432 at 1492,
  from the plugin's session dump, and a SYN through the UP with its
  option rewritten in both directions); tests/10-pppoe-switchover
  asserts the values on both members and after the move;
  tests/11-ipoe-radius or tests/04-ipoe-local asserts the IPoE
  default on a session (1460 and 1440) and a rewritten SYN.
- PP-111 to PP-116 closed by those tests; `make ledger-check` green.

Decided with Brandon (2026-10-25, eight questions through the question
tool, every recommendation taken): the rewrite in the session plugins'
nodes, both directions, both families, two u16 per session; the
contract's MssClamp as it stands with resolved values; the core
derives from `Frontend.LinkMTU` (pppoe the peer MRU, ipoe 1500); the
service profile's `tcp-mss-clamp {enabled, ipv4-mss, ipv6-mss}` with
enabled true by default and no path-mtu leaf; the IPoE auto value is
Ethernet's 1500, never the port MTU; a plugin without the capability
has the entity refused by the driver, no admission gate; an IPv6 SYN
behind an extension header passes unclamped and counted; the lab
proves the rewrite with a raw-socket SYN both ways. ADR 0043 records
it.
