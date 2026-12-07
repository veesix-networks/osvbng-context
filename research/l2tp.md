# Research note: L2TPv2 LAC and LNS (the l2tp component, bng_l2tp, the contract and the pipeline seam)

Written before implementation, per ADR 0024.

- Issue: vbng #530
- Phase 1 step or work package: v0-parity-plan.md work package 10, "L2TP LAC and LNS with LNS pool balancing" (M3), suites 30, 31, 44, 49; the next plugin of the ADR 0005 rename map (bng_l2tp)
- Feeds ADRs: twelve, named in "ADRs this note needs" below; none is written here. The decisions Brandon took on 2026-12-01 through the question tool are recorded in "Options the spec leaves open, and the choice" as D1 to D10

## Question

What must osvbng implement to carry PPP subscribers over L2TPv2
(rfc2661), as a LAC toward a third party's LNS and as an LNS, and
what does that require of a bng_l2tp plugin, the punt path, the
contract and the admission pipeline?

Without this note the L2TP work would repeat v0 (rule 11). v0's L2TP
came up against bngblaster and xl2tpd and went no further: a ZLB
advanced Nr, so the first real message after it was dropped and
acknowledged; nothing was ever torn down, in Go or in VPP; the LAC
opened one tunnel per subscriber; the peer's UDP port was assumed;
the RADIUS provider decoded no tunnel attribute, so every LAC suite
ran on local users; no L2TP state survived a restart or a
switchover; and the PPP framing difference between bngblaster and
xl2tpd was learned on the rig and frozen into a per-session
constant that cannot follow a peer whose framing changes with LCP.
Thirty-nine audited defects are listed below.

The tree anticipates L2TP in several places (two contract entities,
a punt protocol, a punt node, two capability values, sentences in
six ADRs) and the reading found that the anticipations do not agree
with each other or with the code: the pipeline core refuses a
session with no access circuit, the PPP engine the design memory
calls a shared library is bound to the PPPoE frontend, the punt node
feeds a data arc no plugin provides, and "tunnels are journaled and
projected like sessions" has no shape for a control channel or for
the tunnel's own address. TR-459 says who runs the control channel
and how the redirect is programmed, and leaves L2TP resilience for
further study, which rule 10 does not allow us to do.

This note reads rfc2661 in full with the eight RFCs that extend or
bind it, TR-459 on LAC and LNS, v0's Go and VPP code with its
provenance, bngblaster, xl2tpd, the Linux kernel's pppol2tp and
accel-ppp from source, the vendor material in the corpus, and every
place in the tree and the design memory that names L2TP. It records
every requirement with a stable id, the choice for every option the
texts leave open, the defects the rewrite must not reproduce, the
rule 9 and rule 10 answers, and the ADRs the build needs first.

## Sources read

Protocol text, read from `context/research/specs/rfc/` (rfc2809,
rfc2867, rfc3145, rfc3193, rfc3308, rfc3931 and rfc5515 were fetched
there for this note on 2026-12-01; rfc2661, rfc2868, rfc3437 and
rfc4951 were already in the corpus; rfc3140, the PHB code rfc3308
signals, was fetched for ADR 0078; rfc6935, rfc6936, rfc6437 and
rfc6438 were fetched on 2026-12-02 for ADR 0079, and rfc8200 was
already there, which D6 below did not know). The RFCs live in
`specs/rfc`
with every other RFC; `specs/l2tp` keeps the vendor material.


All from context/research/specs/rfc/, read from the file.

- rfc2661 (L2TPv2), in full: 1.2 (terminology: LAC, LNS, Call,
  Session, Tunnel, ZLB), 2 (topology), 3.0 (control channel reliable,
  data channel not, network order), 3.1 (the header: T, L, S, O, P
  bits, Ver 2, Length, Tunnel ID and Session ID of the recipient, Ns,
  Nr, Offset Size), 3.2 (message types 1 to 16), 4.1 (AVP header, the
  M and H bits, the unrecognized-AVP rules), 4.2 (when an M bit is
  justified, new AVPs configurable off), 4.3 (hiding: the subformat,
  the MD5 chain, the Random Vector), 4.4.1 (Message Type, Random
  Vector), 4.4.2 (Result Code, the StopCCN and CDN result codes, the
  general error codes), 4.4.3 (Protocol Version, Framing and Bearer
  Capabilities, Tie Breaker, Firmware Revision, Host Name, Vendor
  Name, Assigned Tunnel ID, Receive Window Size, Challenge, Challenge
  Response), 4.4.4 (Q.931 Cause Code, Assigned Session ID, Call Serial
  Number, Minimum and Maximum BPS, Bearer Type, Framing Type, Called
  and Calling Number, Sub-Address, Tx and Rx Connect Speed, Physical
  Channel ID, Private Group ID, Sequencing Required), 4.4.5 (the three
  proxy LCP AVPs and the five proxy authentication AVPs), 4.4.6 (Call
  Errors, ACCM), 5.0 to 5.2 (tunnel before session, the two three
  message exchanges, tunnel authentication), 5.3 (forwarding: frames
  "stripped of CRC, link framing, and transparency bytes", ID 0 is
  special), 5.4 (data sequencing is the LNS's to enable and disable,
  the LAC follows), 5.5 (Hello after silence in the receive
  direction), 5.6 and 5.7 (CDN, StopCCN, the 31 second retention), 5.8
  (reliable delivery: Ns and Nr, duplicates acknowledged, the 1 second
  timer with exponential backoff capped no lower than 8 seconds, 5
  retransmissions, the window, no withholding of acknowledgments), 6.1
  to 6.14 (the required and optional AVPs of each message), 7.1
  (invalid and malformed messages and AVPs), 7.2 and 7.2.1 (the
  control connection state table and its states), 7.3, 7.4, 7.4.1,
  7.4.2 (incoming call tables for the LAC and the LNS), 7.5, 7.5.1,
  7.5.2 (outgoing call tables), 7.6 (tunnel disconnection is policy),
  8.1 (UDP 1701, the recipient's free source port, ports and addresses
  static for the tunnel's life, UDP checksums, L2F discard, loss and
  reordering as seen by PPP), 8.2, 9.1 to 9.5 (one shared secret,
  unpredictable IDs, proxy authentication configurable off), 10 (IANA
  ranges), Appendix A (slow start and congestion avoidance), Appendix
  B (the two Ns and Nr examples), Appendix C (IPR notice only).
- rfc3145 (PPP Disconnect Cause Code AVP), in full: 1 (informational
  only, used with the Result Code and never instead of it), 2 (AVP 46
  in the CDN only, never mandatory, the format, Direction), 3.1 to 3.4
  (codes 0 to 20 in four groups with the Control Protocol Number each
  requires), 4 (either end may send; the draft's 3Com vendor form), 5
  (never distinguish a wrong name from a wrong password), 6.
- rfc3437 (LCP negotiation AVPs), in full: 1 (why proxy LCP alone is
  not enough), 2 (the AVPs override Bearer Type and Framing Type
  hints, coexist with the proxy AVPs, omitting the proxy AVPs forces
  LCP at the LNS, not mandatory by default), 2.1 (LCP Want Options,
  49), 2.2 (LCP Allow Options, 50), 2.3 (LNS Last Sent and LNS Last
  Received LCP Confreq, 51 and 52, in an SLI once the LNS finishes
  LCP), 3, 4.
- rfc3308 (diffserv extension), in full: 3 and 3.1 (Control
  Connection DS AVP 47 in SCCRQ and SCCRP, the ignore, counter-offer
  and StopCCN result code 8 rules), 4 and 4.1 (Session DS AVP 48 in
  ICRQ, ICRP, OCRQ, OCRP, CDN result code 12), 5 (the two are
  independent), 6 (PHB encoding of rfc3140, each end maps the PHB to
  its own DSCP on the outer header), 8, 9 (the outer DSCP may be
  rewritten in transit), 10, 11.
- rfc5515 (Access Line Information AVPs; Informational), in full: 1,
  2.2, 3 (the LAC forwards what it has in the ICRQ and nothing when
  it has nothing; filtering; source precedence; when Connect Speed
  Update Enable is and is not sent), 4, 4.1, 4.2 (CSUN 28 and CSURQ
  29, their M bit clear), 5 (vendor 3561, M bit 0 by default, 64 bit
  rates), 5.1 to 5.19 (each AVP's type, length and value), 6, 6.1,
  6.2 (Connect Speed Update 97 and Connect Speed Update Enable 98,
  vendor 0), 7 and 7.1 (the mapping table), 8, 9 (the access node is
  trusted unconditionally).
- rfc4951 (failover extensions), in full: 1, 1.1 (active, backup,
  recovery and remote endpoints; old, recovery and recovered tunnels),
  2 (the three phases; what a control protocol can and cannot
  recover), 3.1 (capability negotiation in SCCRQ and SCCRP), 3.2 and
  3.2.1 (the recovery tunnel: same version and secret, Tunnel Recovery
  AVP, tie breaker scoping, when to terminate it), 3.2.2 (control
  channel reset, Ns and Nr from the Suggested Control Sequence AVP or
  zero), 3.2.3 (data channel reset for sequenced sessions), 3.3
  (session state synchronization with FSQ and FSR, the stale marking),
  4.1, 4.2 (FSQ 21, FSR 22), 5.1 to 5.4 (AVPs 76 to 79, the L2TPv2
  forms), 6 (configuration), 7, 8 (a spoofed recovery SCCRQ),
  Appendix A, B, C (single failover, double failover, session ID
  mismatch dialogues).
- rfc2809 (compulsory tunneling via RADIUS; Informational), in full:
  1, 3, 3.1 (static, realm-based and user-based tunnel selection), 4
  (authentication alternatives), 4.1.1 (NAS authentication with LCP
  forwarding), 4.1.2 (RADIUS reply forwarding, called impractical),
  4.1.2.1 to 4.1.2.3 (tunnel server authentication by telephone number
  or by userID, the LCP renegotiation and NCP rules), 4.2 (dual
  authentication), 5 (termination), 6.1, 6.2 (distinct RADIUS
  servers), 7, 9 (proxies, address attributes ignored when tunnel
  attributes are present).
- rfc2868 (RADIUS tunnel attributes; Informational), in full: 3 (tags
  and alternatives), 3.1 to 3.10 (Tunnel-Type 64, Tunnel-Medium-Type
  65, Tunnel-Client-Endpoint 66, Tunnel-Server-Endpoint 67,
  Tunnel-Password 69 and its salted encryption, Tunnel-Private-
  Group-ID 81, Tunnel-Assignment-ID 82 and its named-tunnel rules,
  Tunnel-Preference 83, Tunnel-Client-Auth-ID 90, Tunnel-Server-
  Auth-ID 91), 4 (which packet carries which), 5, 6.
- rfc2867 (RADIUS accounting for tunnels; Informational), in full: 2
  (Call Serial Number as the connection identifier), 3.1 to 3.6
  (Acct-Status-Type 9 to 14 and the attributes each should carry),
  4.1 (Acct-Tunnel-Connection 68), 4.2 (Acct-Tunnel-Packets-Lost 86),
  5 (the table), 6.
- rfc3193 (L2TP over IPsec), in part: 1, 1.1, 1.2, 2, 2.1, 2.2
  (requirements of a secured deployment), 3.1 to 3.3 (teardown,
  fragmentation and the MTU given to PPP, per-packet checks), 4, 4.1,
  4.2, 4.2.1 to 4.2.5 (the floating port and address: the initiator
  must accept a responder port change, a responder that wants a new
  address says so in a StopCCN with error code 7). Not read: 5
  (security considerations of IKE and PPP authentication), 6,
  Appendix A (filter examples).
- rfc3931 (L2TPv3), in part, only what bears on a v2-only speaker:
  1.1 (changes from rfc2661), 3.2.1 (control header, the Ver field),
  4.1.2, 4.1.2.1, 4.1.2.2 (the UDP session header shares its first
  two octets with v2, Ver inspected first, port selection identical
  to v2), 4.7, 4.7.1, 4.7.2, 4.7.3 (interoperability: the fallback
  SCCRQ with Ver 2 and v3 AVPs with the M bit clear). Not read: the
  rest of the document.
- Ours, for the shape only: context/research/pppoe.md (Sources read,
  Requirement ledger, Options), scripts/check-ledger.sh and the
  Makefile's ledger-check target (five cells per row, an id unique
  across every ledger, status one of open, done, deferred, n/a, a row
  that is not open needs evidence, a Go test named in evidence must
  exist).


The other sources, each read from the file and cited where used:

- TR-459 (`context/research/specs/tr-459.md`): Table 1 and Table 3
  (LAC and LNS as MS-BNG functions, the L2TP A10 stack), 4.4 (the
  three statements that leave L2TP resilience undefined), 4.5.22 to
  4.5.27 (LAC and LNS call flows, immediate and delayed), 4.5.42 to
  4.5.44 (terminations), 5.1, 5.2, 5.4 and 5.5 (the R-nn that bind),
  6.3, 6.4, 6.5.4 and 6.5.5 (the PFCP use cases), 6.8.6 and 6.9.3 to
  6.9.12 (the L2TP IEs), Appendix A.4 and I.4 to I.6. TR-459.2,
  TR-101 and TR-178 were searched and add nothing that binds.
- The tree at osvbng aefb21e, osvbng-vpp 1fad18a and osvbng-context
  3a62155: the contract protos, internal/contract, the pipeline core,
  the pppoe frontend, the VPP driver, bng_punt's L2TP node and the
  plugin guide, and every ADR, design doc and research note that
  names L2TP. Listed by file in "What the tree already holds".
- v0: osvbng at bbcf9e00 (pkg/l2tp, internal/l2tp, the config
  package, the southbound wrapper, the PPPoE LAC hooks, docs, suites
  30 and 31, the xl2tpd image), osvbng-vpp at ff25936 and at the
  submodule pin 9c689fa (plugins/l2tpv2, the punt L2TP node, the
  PPPoE LAC bridge), osvbng-context at 22cc2bc, with `git log
  --follow` on every file read.
- The oracles, from source: bngblaster 0.9.30 (f6831b0), xl2tpd
  1.3.18 (a713b98, the Debian 12 package the v0 image installs),
  Linux v6.8 net/l2tp/l2tp_ppp.c, l2tp_core.c and
  drivers/net/ppp/ppp_async.c, accel-ppp at 3e30d9b. pppd's source
  was not read.
- The vendor material under `context/research/specs/l2tp/`: Cisco,
  Juniper, Nokia 7750 SR (two pages) and RtBrick are first party;
  the two 53bits write-ups, nokia-acg-l2tp-lns.md (a paraphrase) and
  the ze guide are secondary and are used as pointers only.

Defects in the texts, so nobody trusts a cross-reference blind:

- rfc2661 sec 10.3.1 says "StopCCN" twice (the 0 to 11 range is the
  CDN's); sec 10.3.2 says error codes 0 to 7 while sec 4.4.2 defines
  0 to 8.
- rfc2661 sec 5.4 points to "Section 4.4.6" for Sequencing Required
  (it is in 4.4.4); sec 4.4.1 points to 4.2 for hiding (it is 4.3);
  sec 7.2.1 points to 5.8 for collisions (it is the Tie Breaker text
  of 4.4.3); sec 3.0 points to 5.1 for reliability (it is 5.8).
- rfc2661 sec 4.3 gives the first hiding hash two ways: the prose
  says MD5 over the 2 octet attribute number, the secret and the
  random vector; the formula writes "MD5(AV + S + RV)" after
  defining AV as the attribute value. L2TP-29 follows the prose.
- rfc2661 sec 4.4.4 says the CDN's Assigned Session ID lets the peer
  "identify the appropriate tunnel"; the evident meaning is session.
- rfc2661 gives Proxy Authen ID no Length.
- rfc3437 sec 2.1 opens "The LCP Allow Options AVP, Attribute Type
  49" under the heading LCP Want Options.
- rfc3145 sec 2 says the Value "MUST be at least 11 octets" and then
  that the attribute Length "MUST be at least 11"; the fixed value is
  5 octets, so the second is the consistent one.
- rfc2868 sec 3.10 describes Tunnel-Server-Auth-ID under the name
  "Tunnel-Client-Auth-ID"; rfc2867's accounting table omits
  attributes 90 and 91 that rfc2868 sec 4 allows there.
- rfc2809 sec 5 puts MUSTs on a "Call-Clear-Request" from the tunnel
  server. rfc2661 has no such message; L2TP-RAD-46 and L2TP-RAD-47
  quote the text as written and are read as "a CDN".
- rfc3193 sec 4 says rfc2661 "allows the responder to use a new IP
  address when sending the SCCRP"; rfc2661 sec 8.1 speaks of a free
  port only.
- TR-459: feature flag 7/4 reads "LNS Informs the DBNG-CP that the
  DBNG-UP supports LAC" (the second line gives the intent);
  Appendix I.4 and I.5 cite issue 1's section numbers (4.4.12,
  4.4.13) for what are 4.5.22 and 4.5.24 here; 4.5.43 step 1 has
  the PADT's direction reversed; TR-459.2 cites "6.5.8" for the
  L2TP Tunnel IE, which is 6.8.6.

Folklore the texts contradict, each with its ledger row:

- A Hello is sent after silence, and data counts as traffic (sec
  5.5, 6.5); a peer MUST NOT expect one at any interval.
- The SCCRP may come from a port other than 1701 (sec 8.1).
- Bearer Capabilities is optional in SCCRQ and SCCRP, Bearer Type is
  optional in the ICRQ, and an ICRQ with neither bearer bit set is
  valid (sec 4.4.4, 6.1, 6.2, 6.6). Receive Window Size is optional
  and its absence means 4.
- Data sequencing is the LNS's to enable unless the LAC sent
  Sequencing Required, and the LAC MUST follow what it last received
  (sec 5.4).
- A ZLB carries the next Ns without consuming it and never advances
  the receiver's Nr; a duplicate MUST still be acknowledged (sec
  5.8).
- The retransmission cap is optional and MUST be at least 8 s; the
  31 s cycle is 1, 2, 4, 8 and 16, which needs no cap or one of 16 s
  or more.
- The tunnel authentication CHAP ID is the Message Type of the
  message that carries the response: 2 for SCCRP, 3 for SCCCN (sec
  4.4.3).
- rfc2809 says authentication forwarding SHOULD NOT be used with
  RADIUS user-based tunnelling (sec 4.2, 6.1), against every vendor
  LAC read.
- rfc5515: a LAC that takes its line information from PPPoE tags
  only MUST NOT send Connect Speed Update Enable (sec 3).

## Requirement ledger

Ids are stable. L2TP-1 to L2TP-194 follow rfc2661 in section
order; the prefixed groups are rfc3145 (DC), rfc3437 (LCP), rfc3308
(DS), rfc5515 (AL), rfc4951 (FO), rfc2868, rfc2867 and rfc2809
(RAD), rfc3193 (SEC), rfc3931 (V3), TR-459 (TR) and the IPv6
underlay's rfc8200, rfc6935, rfc6936, rfc6437 and rfc6438 (U6,
added for vbng #543), and IPv6 inside an LNS session, rfc4861,
rfc8415 and rfc6939 (V6, added for vbng #593). Rows are
written against the requirement; the statuses that are not `open`
are explained after the Options tables.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| L2TP-1 | Control messages are sent over a reliable control channel that guarantees delivery; data messages are not retransmitted when packet loss occurs | rfc2661 sec 3.0 | done | vbng #560, `channel.go` queues every control message and retransmits it until it is acknowledged, and no data node keeps a copy of a data message; `TestAControlMessageIsRetransmittedUntilAcknowledged`, `TestTheTunnelIsClearedAfterTheLastRetransmissionInterval`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-2 | Sequence numbers are required to be present in all control messages and are used to provide reliable delivery on the control channel; data messages may use sequence numbers to reorder packets and detect lost packets | rfc2661 sec 3.0 | done | vbng #560, `channel.go` gives every control message its Ns and the current Nr, both in the tunnel record before the message leaves; `TestNsAndNrAdvanceModulo65536FromZero`, `TestNsAndNrAreRecordedBeforeTheMessageLeaves`; the data channel's Ns is vbng-vpp #51's, perf l2tp-baseline byte checks "a session that sequences (rfc2661 5.4, Sequencing Required): S 1, Ns from 0, Nr 0" and "Ns and Nr: flags 0x0802, skipped" |
| L2TP-3 | All values are placed into their respective fields and sent in network order (high order octets first) | rfc2661 sec 3.0, 6.0 | done | vbng #560, `header.go` and `avp.go` build and parse every field in network order; `TestEveryHeaderAndAvpFieldIsInNetworkOrder`; the data header is vbng-vpp #51's, perf l2tp-baseline byte checks of "what the transmit nodes write" (the peer's ids at their offsets) |
| L2TP-4 | Control and data messages share one header format; where a field is optional its space does not exist in the message when the field is marked not present, so the header is parsed by its bits | rfc2661 sec 3.1 | done | vbng #560, `header.go` parses the control header by its bits, as `bng-l2tp-input4/6` parse a data header (vbng-vpp #51); `TestControlHeaderIsParsedByItsBits`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated" |
| L2TP-5 | The Type (T) bit is set to 0 for a data message and 1 for a control message | rfc2661 sec 3.1 | done | vbng #560, `header.go` sets T on every control message and discards a control header without it; `TestControlHeaderIsParsedByItsBits`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; perf l2tp-baseline byte check of a terminated session's data, T 0 (vbng-vpp #51) |
| L2TP-6 | If the Length (L) bit is 1 the Length field is present; the L bit MUST be set to 1 for control messages; the Length field is the total length of the message in octets | rfc2661 sec 3.1 | done | vbng #561 on vbng #560's `header.go`, which sets L and writes Length on every control message and takes a control header only with L set and a Length that matches the datagram; bng_l2tp's input reads Length on a data message when its bit says so; `TestControlHeaderCarriesThePeersTunnelAndSessionId`, `TestAMalformedControlHeaderIsDiscardedAndCounted`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; tests/46-l2tp-lns "Data With The Length Bit Is Received" |
| L2TP-7 | All reserved (x) header bits MUST be set to 0 on outgoing messages and ignored on incoming messages | rfc2661 sec 3.1 | done | vbng #560, `header.go` writes the reserved bits zero and ignores them on parse; `TestReservedHeaderBitsAreZeroOnBuildAndIgnoredOnParse` |
| L2TP-8 | If the Sequence (S) bit is 1 the Ns and Nr fields are present; the S bit MUST be set to 1 for control messages | rfc2661 sec 3.1 | done | vbng #561 on vbng #560's `header.go`, which sets S and writes Ns and Nr on every control message and discards a control header with S clear; `TestControlHeaderCarriesThePeersTunnelAndSessionId`, `TestAMalformedControlHeaderIsDiscardedAndCounted`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" (the control exchange with xl2tpd in both directions) |
| L2TP-9 | If the Offset (O) bit is 1 the Offset Size field is present; the O bit MUST be set to 0 for control messages | rfc2661 sec 3.1 | done | vbng #560, `header.go` builds no control message with O and discards a received one that carries it (reading 21); `TestControlHeaderNeverCarriesAnOffset`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated" (data with O and an offset of 0) |
| L2TP-10 | If the Priority (P) bit is 1 the data message should receive preferential treatment in its local queuing and transmission; LCP echo requests used as a keepalive for the link should generally be sent with this bit set to 1; the P bit MUST be set to 0 for all control messages | rfc2661 sec 3.1 | done | vbng #560, `header.go` builds every control message with P clear; `TestControlHeaderHasThePriorityBitClear`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated" (P on the LNS's PPP control frames); perf l2tp-baseline byte checks "a PPP frame the control plane sends for a session: the Priority bit, 0xFF 0x03 in front of the protocol" and "the Priority bit: flags 0x0102, ignored" (vbng-vpp #51) |
| L2TP-11 | Ver MUST be 2; packets received with an unknown Ver field MUST be discarded (the value 1 is reserved to permit detection of L2F packets) | rfc2661 sec 3.1 | done | vbng #561, `header.go` writes Ver 2 and discards and counts any other, and bng_l2tp's input drops and counts another Ver before any lookup; `TestAMalformedControlHeaderIsDiscardedAndCounted` (Ver 1 and Ver 3), `TestControlHeaderCarriesThePeersTunnelAndSessionId` (Ver 2 on build); tests/46-l2tp-lns "A Packet With Another Version Is Dropped And Counted" |
| L2TP-12 | The Length, Ns and Nr fields, optional on data messages, are required to be present on all control messages | rfc2661 sec 3.1 | done | vbng #561 on vbng #560's `header.go`: Length, Ns and Nr are on every control message built and a control header without L or S, or with a Length that does not match, is discarded and counted; `TestControlHeaderCarriesThePeersTunnelAndSessionId`, `TestAMalformedControlHeaderIsDiscardedAndCounted`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; tests/46-l2tp-lns "Data With The Length Bit Is Received" |
| L2TP-13 | Tunnel IDs have local significance only; the Tunnel ID in each message is that of the intended recipient, not the sender; Tunnel IDs are selected and exchanged as Assigned Tunnel ID AVPs during the creation of a tunnel | rfc2661 sec 3.1 | done | vbng #561, both roles: our tunnel id is the CP's and is sent as the Assigned Tunnel ID of our SCCRQ or SCCRP, and every message carries the peer's in its header; `TestEveryMessageCarriesThePeersAssignedIds`, `TestEntitiesCarryBothIdsAndThePeersIdChangesInPlace`, `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestL2tpTunnelIsOneUpsert` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-14 | Session IDs have local significance only; the Session ID in each message is that of the intended recipient, not the sender; Session IDs are selected and exchanged as Assigned Session ID AVPs during the creation of a session | rfc2661 sec 3.1 | done | vbng #561, both roles: our session id is the CP's and is sent as the Assigned Session ID of our ICRQ or ICRP, and every message of the session carries the peer's in its header; `TestEveryMessageCarriesThePeersAssignedIds`, `TestIcrpCarriesTheAssignedSessionId`, `TestL2tpSessionIsOneUpsert` and `TestLacSessionBridgesBothHalvesInThePluginsOrder` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-15 | Ns is the sequence number of this data or control message, beginning at zero and incrementing by one (modulo 2**16) for each message sent | rfc2661 sec 3.1 | done | vbng #560, `channel.go` starts Ns at zero and adds one modulo 65536 per message queued; `TestNsAndNrAdvanceModulo65536FromZero`, `TestNsAndNrAreRecordedBeforeTheMessageLeaves`; the data Ns is the plugin's, perf l2tp-baseline byte check "a session that sequences (rfc2661 5.4, Sequencing Required): S 1, Ns from 0, Nr 0" (vbng-vpp #51) |
| L2TP-16 | Nr is the sequence number expected in the next control message to be received: the Ns of the last in-order message received plus one (modulo 2**16); in data messages Nr is reserved and, if present (S bit), MUST be ignored upon receipt | rfc2661 sec 3.1 | done | vbng #560, `channel.go` sends Nr as the next Ns expected in every control message; `TestNsAndNrAdvanceModulo65536FromZero`, `TestNsAndNrAreRecordedBeforeTheMessageLeaves`; a data message's Nr is sent as zero and a received one skipped, perf l2tp-baseline byte check "Ns and Nr: flags 0x0802, skipped" (vbng-vpp #51) |
| L2TP-17 | The Offset Size field, if present, gives the number of octets past the L2TP header at which the payload data starts; data within the offset padding is undefined; when the offset field is present the L2TP header ends after the last octet of the offset padding | rfc2661 sec 3.1 | done | vbng #560 for the control header, which carries no offset (`TestControlHeaderNeverCarriesAnOffset`), on vbng-vpp #51's input, which skips a data message's pad; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated" (O with an offset of 0; no oracle sends a pad above zero); perf l2tp-baseline byte check "an offset pad of four octets: flags 0x0202, skipped" |
| L2TP-18 | The Message Type AVP defines the control message type; the defined types are 1 SCCRQ, 2 SCCRP, 3 SCCCN, 4 StopCCN, 6 HELLO, 7 OCRQ, 8 OCRP, 9 OCCN, 10 ICRQ, 11 ICRP, 12 ICCN, 14 CDN, 15 WEN, 16 SLI; 0, 5 and 13 are reserved | rfc2661 sec 3.2 | done | vbng #560, `avp.go` holds the message types of 3.2 and `call.go` answers an OCRQ with a CDN; `TestEveryMessageTypeOf32HasItsValue`, `TestAnOcrqIsAnsweredWithACdn` |
| L2TP-19 | AVP header: M bit, H bit, four reserved bits, a 10 bit Length that counts the whole AVP (6 plus the value length, minimum 6, value absent at 6, at most 1023 octets), a 16 bit Vendor ID (0 for every AVP of this document) and a 16 bit Attribute Type unique under the Vendor ID | rfc2661 sec 4.1 | done | vbng #560, `avp.go` frames every AVP with M, H, the reserved bits zero, the 10 bit Length, the Vendor ID and the Type; `TestAnAvpIsFramedWithMHLengthVendorAndType` |
| L2TP-20 | Reserved AVP bits MUST be set to 0; an AVP received with a reserved bit set to 1 MUST be treated as an unrecognized AVP | rfc2661 sec 4.1 | done | vbng #560, `avp.go` sends a received AVP with a reserved bit set to the unknown AVP rule; `TestAnAvpWithAReservedBitSetIsUnrecognized`, `TestAnAvpIsFramedWithMHLengthVendorAndType` |
| L2TP-21 | If the M bit is set on an unrecognized AVP within a message associated with a particular session, the session associated with this message MUST be terminated | rfc2661 sec 4.1 | done | vbng #560, `avp.go`'s unknown AVP rule: M set in a session's message ends that session with a CDN, result 2 and error 8; `TestAnUnknownAvpWithMSetEndsTheSessionOrTheTunnelWithError8NamingIt`, `TestAnInvalidCallMessageEndsTheCall` |
| L2TP-22 | If the M bit is set on an unrecognized AVP within a message associated with the overall tunnel, the entire tunnel (and all sessions within) MUST be terminated | rfc2661 sec 4.1 | done | vbng #560, `avp.go`'s unknown AVP rule: M set in a tunnel's message ends the tunnel with a StopCCN, result 2 and error 8; `TestAnUnknownAvpWithMSetEndsTheSessionOrTheTunnelWithError8NamingIt`, `TestEveryCellOfTheControlConnectionTable` |
| L2TP-23 | If the M bit is not set, an unrecognized AVP MUST be ignored; the control message must then continue to be processed as if the AVP had not been present | rfc2661 sec 4.1 | done | vbng #560, `avp.go`'s unknown AVP rule: M clear is ignored and the message processed; `TestAnUnknownAvpWithMClearIsIgnored` |
| L2TP-24 | The M bit should only be defined for AVPs which are absolutely crucial to proper operation of the session or tunnel; when an adequate alternative to the M bit exists it should be utilized (for example an AVP in a request and a corresponding AVP expected in the reply) | rfc2661 sec 4.2 | done | vbng #560, `avp.go` sends an rfc2661 AVP with the M value 4.4 gives it and an AVP of any other RFC with M clear, so no new AVP is sent with M set; `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestNoAvpFromAnotherRfcIsSentWithMSet` |
| L2TP-25 | Use of the M bit with new AVPs (those not defined in rfc2661) MUST provide the ability to configure the associated feature off, such that the AVP is either not sent, or sent with the M bit not set | rfc2661 sec 4.2 | done | vbng #560, no AVP outside rfc2661 4.4 is sent with M set, so no leaf turns M off; `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestNoAvpFromAnotherRfcIsSentWithMSet` |
| L2TP-26 | The H bit MUST only be set if a shared secret exists between the LAC and LNS; the shared secret is the same secret that is used for tunnel authentication | rfc2661 sec 4.3 | done | vbng #560, `hide.go` sets H only on a tunnel with a secret, the secret of tunnel authentication, and on the proxy authentication AVPs alone by `avp-hiding`; `TestHBitIsSetOnlyWhenTheTunnelHasASecret`, `TestAvpHidingNoneHidesNothing`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways" (the PAP password hidden and read back by the LNS) |
| L2TP-27 | If the H bit is set in any AVP of a control message, a Random Vector AVP must also be present in the message and MUST precede the first AVP having an H bit of 1 | rfc2661 sec 4.3 | done | vbng #560, `hide.go` and `avp.go` place one Random Vector AVP of 16 random octets before the first hidden AVP of a message; `TestOneRandomVectorPrecedesTheFirstHiddenAvp`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Random Vector) |
| L2TP-28 | A hidden value is first encoded in the Hidden AVP Subformat: a 2 octet Length of Original Value, the Original Attribute Value, then optional random Padding (MAY); padding does not alter the Length of Original Attribute Value field but does alter the length of the resulting AVP | rfc2661 sec 4.3 | done | vbng #560, `hide.go` builds the Hidden AVP Subformat and sends no padding; a received value with padding is cut to its Length of Original Value; `TestHidingFollowsThe43ChainSegmentBySegment`, `TestAHiddenValueWithPaddingIsUnhiddenToItsOriginalLength` |
| L2TP-29 | Hiding: an MD5 hash over the 2 octet Attribute number of the AVP, the shared secret and the random vector is XORed with the first 16 octet (or less) segment of the subformat; each further 16 octet segment is XORed with MD5 over the shared secret followed by the previous XOR result; a subformat shorter than 16 octets is transformed as if padded to 16 but only the octets present are modified and the AVP length is not altered | rfc2661 sec 4.3 | done | vbng #560, `hide.go` runs the MD5 and XOR chain of 4.3 segment by segment; `TestHidingFollowsThe43ChainSegmentBySegment`, `TestAHiddenValueWithPaddingIsUnhiddenToItsOriginalLength` |
| L2TP-30 | The Random Vector AVP must be placed in the message by the sender before any hidden AVPs; the same random vector may be used for more than one hidden AVP in the message; if a different random vector is used for subsequent AVPs a new Random Vector AVP must be placed before the first AVP to which it applies | rfc2661 sec 4.3 | done | vbng #560, one Random Vector per message that hides anything, before the first hidden AVP; `TestOneRandomVectorPrecedesTheFirstHiddenAvp`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Random Vector) |
| L2TP-31 | On receipt, the random vector is taken from the last Random Vector AVP encountered in the message prior to the AVP to be unhidden, and the hiding process is reversed to yield the original value | rfc2661 sec 4.3, 4.4.1 | done | vbng #560, `hide.go` unhides every hidden AVP received on a tunnel with a secret with the last Random Vector before it; `TestUnhidingUsesTheLastRandomVectorBeforeTheAvp` |
| L2TP-32 | The Message Type AVP (type 0, a 2 octet unsigned integer, Length 8) MUST be the first AVP in a message, immediately following the control message header | rfc2661 sec 4.4.1 | done | vbng #560, `avp.go` writes the Message Type AVP first and reads the type from the first AVP; `TestTheMessageTypeAvpIsFirstWithMSetAndHClear`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Message Type) |
| L2TP-33 | If the M bit is set within the Message Type AVP and the Message Type is unknown to the implementation, the tunnel MUST be cleared; if the M bit is not set, the implementation may ignore an unknown message type | rfc2661 sec 4.4.1 | done | vbng #560, `avp.go` and `tunnel.go`: an unknown type with M clear is acknowledged and ignored, with M set the tunnel is cleared with a StopCCN; `TestAnUnknownMessageTypeClearsTheTunnelOnlyWithMSet`, `TestAnUnknownMandatoryMessageTypeClearsTheTunnel`; tests/45-l2tp-lac "A CSURQ From The LNS Is Acknowledged And No CSUN Follows" (type 28 with M clear, unknown until vbng #563) |
| L2TP-34 | In the Message Type AVP the M bit MUST be set to 1 for all message types defined in rfc2661 and the H bit MUST be 0 | rfc2661 sec 4.4.1 | done | vbng #560, the Message Type AVP is written with Length 8, M set and H clear; `TestTheMessageTypeAvpIsFirstWithMSetAndHClear`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Message Type) |
| L2TP-35 | Random Vector AVP (type 36): a random octet string of arbitrary length, at least 16 octets recommended; it MUST precede the first AVP with the H bit set; its M bit MUST be set to 1; it MUST NOT be hidden; more than one may appear in a message, a hidden AVP using the one most closely preceding it | rfc2661 sec 4.4.1 | done | vbng #560, the Random Vector AVP is sent with M set and never hidden, and a hidden AVP is unhidden with the one most closely before it; `TestOneRandomVectorPrecedesTheFirstHiddenAvp`, `TestUnhidingUsesTheLastRandomVectorBeforeTheAvp`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Random Vector) |
| L2TP-36 | Result Code AVP (type 1, in CDN and StopCCN): a 2 octet Result Code, an optional 2 octet Error Code and an optional Error Message, their presence indicated by the AVP Length (8, 10, or 10 plus the message length); it MUST NOT be hidden and its M bit MUST be set to 1 | rfc2661 sec 4.4.2 | done | vbng #560, `avp.go` writes and reads the Result Code AVP in its three lengths, M set and never hidden; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Result Code), `TestAReceivedResult2IsReadWithItsErrorCode`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" (a Result Code with an Error Code and a message read from the LNS) |
| L2TP-37 | Human readable text in all error messages MUST be provided in the UTF-8 charset using the Default Language | rfc2661 sec 4.4.2 | done | vbng #560, `result.go`: every Error Message we send is UTF-8 text, and a received one is made valid UTF-8 before it is logged; `TestEveryErrorMessageWeSendIsUtf8`, `TestAPeersNamesAreKeptAsValidUtf8` |
| L2TP-38 | StopCCN Result Codes are 1 general request to clear control connection, 2 general error (Error Code indicates the problem), 3 control channel already exists, 4 requester is not authorized to establish a control channel, 5 protocol version of the requester is not supported (Error Code indicates highest version supported), 6 requester is being shut down, 7 finite state machine error; 0 is reserved | rfc2661 sec 4.4.2 | done | vbng #560, `result.go` holds the StopCCN codes 1 to 7, each row cited to 4.4.2, and `tunnel.go` sends from it; `TestTheResultAndErrorCodeTableIsRfc2661s`, `TestEveryCellOfTheControlConnectionTable`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" (result 2 received) |
| L2TP-39 | CDN Result Codes are 1 loss of carrier, 2 disconnected for the reason indicated in error code, 3 administrative reasons, 4 lack of appropriate facilities (temporary), 5 lack of appropriate facilities (permanent), 6 invalid destination, 7 no carrier detected, 8 busy signal, 9 lack of a dial tone, 10 call not established within time allotted by LAC, 11 call connected but no appropriate framing detected; 0 is reserved | rfc2661 sec 4.4.2 | done | vbng #560, `result.go` holds the CDN codes 1 to 11 and `call.go` sends from it and reads a received code into the terminate cause; `TestTheResultAndErrorCodeTableIsRfc2661s`, `TestEveryCellOfTheLacIncomingCallTable`, `TestACdnFromTheLnsEndsTheSessionAndIsNotAnswered`. The reserved 0 is what bngblaster sends and reads Lost Service (ADR 0084 point 10): tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause"; no oracle on the rig sends a CDN with a chosen code |
| L2TP-40 | General Error Codes are 0 no general error, 1 no control connection exists yet for this LAC-LNS pair, 2 length is wrong, 3 a field value out of range or a reserved field non-zero, 4 insufficient resources to handle this operation now, 5 the Session ID is invalid in this context, 6 a generic vendor-specific error occurred in the LAC, 7 try another, 8 shutdown due to receipt of an unknown AVP with the M bit set; if a reply indicates a general error in its Result Code, the General Error value should be examined | rfc2661 sec 4.4.2 | done | vbng #560, `result.go` holds the general error codes 0 to 8 and the error code of a received result 2 is read; `TestTheResultAndErrorCodeTableIsRfc2661s`, `TestAReceivedResult2IsReadWithItsErrorCode`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" (result 2 with error 4 received) |
| L2TP-41 | On Error Code 7 (try another), if the LAC is aware of other possible LNS destinations, it should try one of them | rfc2661 sec 4.4.2 | done | vbng #560, `select.go`: a StopCCN or CDN that answers our SCCRQ or ICRQ moves the session to the next candidate whatever its code, error 7 included (rows R1, R3 and R6); `TestAReceivedError7MovesTheSessionToTheNextLns`, `TestACdnForOurIcrqMovesOnlyThatSessionToTheNextLns` |
| L2TP-42 | With Error Code 8 the Error Message SHOULD contain the attribute of the offending AVP in (human readable) text form | rfc2661 sec 4.4.2 | done | vbng #560, error 8 is sent with the AVP's vendor and type as the Error Message; `TestAnUnknownAvpWithMSetEndsTheSessionOrTheTunnelWithError8NamingIt` |
| L2TP-43 | When a General Error Code of 6 is used, additional information about the error SHOULD be included in the Error Message field | rfc2661 sec 4.4.2 | done | vbng #560, `result.go`: general error 6 is sent only with an Error Message that names the event (rows S14, S15 and S17); `TestTheResultAndErrorCodeTableIsRfc2661s`, `TestAMessageWithoutARequiredAvpEndsWithError6NamingIt` |
| L2TP-44 | Protocol Version AVP (type 2, in SCCRQ and SCCRP): Ver 1, Rev 0 (not the version number of the message header); it MUST NOT be hidden; its M bit MUST be set to 1; Length 8 | rfc2661 sec 4.4.3 | done | vbng #560, `avp.go` and `tunnel.go`: Ver 1 Rev 0 in our SCCRQ, a peer's other version ends the attempt with a StopCCN, result 5; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Protocol Version), `TestAPeerWithAnotherProtocolVersionEndsTheAttempt`, `TestTheSccrqCarriesWhatSection61RequiresAndOurOptions` |
| L2TP-45 | Framing Capabilities AVP (type 3, in SCCRQ and SCCRP): a 32 bit mask, bit A asynchronous framing supported, bit S synchronous framing supported, the rest reserved; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.3 | done | vbng #560, `tunnel.go` sends Framing Capabilities with the sync and async bits both set; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Framing Capabilities), `TestFramingCapabilitiesIsSentWithBothBits` |
| L2TP-46 | A peer MUST NOT request an incoming or outgoing call with a Framing Type AVP specifying a value not advertised in the Framing Capabilities AVP it received during control connection establishment; attempts to do so will result in the call being rejected | rfc2661 sec 4.4.3 | done | vbng #560, `call.go` sends Framing Type sync in the ICCN and sends no call to an LNS whose SCCRP does not advertise sync, the session moving to the next candidate (reading 25); `TestTheIccnsFramingTypeIsSync`, `TestFramingCapabilitiesIsSentWithBothBits`, `TestAnLnsWithoutSyncFramingIsNotSentTheCall` |
| L2TP-47 | Bearer Capabilities AVP (type 4, in SCCRQ and SCCRP): a 32 bit mask, bit A analog access supported, bit D digital access supported; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.3 | done | vbng #560, `tunnel.go` sends Bearer Capabilities with neither bit set; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Bearer Capabilities), `TestBearerCapabilitiesIsSentWithNeitherBit` |
| L2TP-48 | The Bearer Capabilities AVP MUST be present if the sender can place outgoing calls when requested | rfc2661 sec 4.4.3 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-49 | An LNS should not request an outgoing call specifying a value in the Bearer Type AVP for a device type not advertised in the Bearer Capabilities AVP it received from the LAC; attempts to do so will result in the call being rejected | rfc2661 sec 4.4.3 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-50 | An LNS that cannot act as an LAC as well should set the A and D bits of the Bearer Capabilities AVP to 0, or should not send the AVP at all; an LNS that can also act as an LAC and place outgoing calls should set A or D as appropriate | rfc2661 sec 4.4.3 | done | vbng #560, nothing here places an outgoing call, so neither bit is set; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Bearer Capabilities), `TestBearerCapabilitiesIsSentWithNeitherBit` |
| L2TP-51 | The recipient of a SCCRQ must check whether a SCCRQ has been sent to the peer, and if so must compare its Tie Breaker value with the received one; the lower value wins and the loser MUST silently discard its tunnel; where a tie breaker is present on both sides and the values are equal, both sides MUST discard their tunnels | rfc2661 sec 4.4.3 | done | vbng #560, `tunnel.go` applies 4.4.3's rules to a peer's SCCRQ that collides with our tunnel to it: the lower value wins, equal values discard both, the loser is discarded silently; `TestTieBreakerRulesOf443`, `TestAnSccrqCollisionIsResolvedByTheTieBreaker`, `TestAPeersSccrqCollidesWithOurTunnelToIt` |
| L2TP-52 | If a tie breaker is received and an outstanding SCCRQ had no tie breaker value, the initiator which included the Tie Breaker AVP wins; if neither side issues a tie breaker, two separate tunnels are opened | rfc2661 sec 4.4.3 | done | vbng #560, one present wins over none and none on either side leaves two tunnels; `TestTieBreakerRulesOf443` |
| L2TP-53 | Tie Breaker AVP (type 5, in SCCRQ): an 8 octet value; it MUST NOT be hidden; its M bit MUST be set to 0; Length 14 | rfc2661 sec 4.4.3 | done | vbng #560, Tie Breaker, 8 random octets with M clear, in every SCCRQ; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Tie Breaker), `TestTheSccrqCarriesWhatSection61RequiresAndOurOptions`, `TestTieBreakerRulesOf443` |
| L2TP-54 | Firmware Revision AVP (type 6, in SCCRQ and SCCRP): a 2 octet unsigned integer in a vendor specific format (the revision of the L2TP software module may be reported); may be hidden; its M bit MUST be set to 0; Length 8 | rfc2661 sec 4.4.3 | done | vbng #560, Firmware Revision is the build's major version times 256 plus its minor, 0 for a build with none (reading 26); `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Firmware Revision), `TestFirmwareRevisionIsMajorTimes256PlusMinor` |
| L2TP-55 | Host Name AVP (type 7, in SCCRQ and SCCRP): arbitrary length but MUST be at least 1 octet; the name should be as broadly unique as possible; it MUST NOT be hidden; its M bit MUST be set to 1 | rfc2661 sec 4.4.3 | done | `avp.go` Host Name; the profile's host-name or the set's Tunnel-Client-Auth-ID in the SCCRQ, a peer entry's host-name held against the SCCRQ (`TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestHostNameIsMandatory`, `TestClientAuthIdReplacesTheHostName`, `TestAPeerEntrysHostNameAndSecretHoldItsTunnels`); tests/47-l2tp-radius "Tunnel-Client-Auth-ID Is The Host Name Of The SCCRQ" (vbng #562) |
| L2TP-56 | Vendor Name AVP (type 8, in SCCRQ and SCCRP): human readable text MUST be provided in the UTF-8 charset using the Default Language; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.3 | done | vbng #560, Vendor Name is "veesix ::networks" with M clear, and a peer's is kept as `peer-vendor-name` after it is made valid UTF-8; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Vendor Name), `TestVendorNameIsTheBrand`, `TestAPeersNamesAreKeptAsValidUtf8`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" (`peer-vendor-name` read) |
| L2TP-57 | Assigned Tunnel ID AVP (type 9, in SCCRQ, SCCRP and StopCCN): a 2 octet non-zero unsigned integer; may be hidden; its M bit MUST be set to 1; Length 8 | rfc2661 sec 4.4.3 | done | vbng #560, `tunnel.go` allocates the tunnel id random and non-zero, unique per network instance and local address, and quarantines it after release; a peer's Assigned Tunnel ID of 0 is refused, result 2 and error 3; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Assigned Tunnel ID), `TestAllocatedIdsAreRandomNonZeroAndQuarantined`, `TestTunnelAuthenticationAsTheInitiator` (the case "S13 the Assigned Tunnel ID is 0") |
| L2TP-58 | The peer MUST place the Assigned Tunnel ID value in the Tunnel ID header field of all control and data messages that it subsequently transmits over the associated tunnel | rfc2661 sec 4.4.3 | done | vbng #561, both roles: `header.go` writes the peer's Assigned Tunnel ID in every control message and the L2tpTunnel carries it to the UP, whose transmit nodes write it in every data message; `TestEveryMessageCarriesThePeersAssignedIds`, `TestEntitiesCarryBothIdsAndThePeersIdChangesInPlace`, `TestL2tpTunnelIsOneUpsert` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-59 | Before the Assigned Tunnel ID AVP is received from a peer, messages MUST be sent to that peer with a Tunnel ID value of 0 in the header of all control messages | rfc2661 sec 4.4.3 | done | vbng #561: our SCCRQ carries tunnel id zero, every message after the SCCRP the peer's id, and a peer's tunnel id zero message is taken by the tunnel group's filter and placed by the component; `TestMessagesBeforeThePeersIdIsLearnedCarryZero`, `TestATunnelIdZeroArrivalIsMatchedByPeerAndAssignedTunnelId`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-60 | In the StopCCN the Assigned Tunnel ID AVP MUST be the same as the Assigned Tunnel ID AVP first sent to the receiving peer, so the peer can identify the tunnel even if a StopCCN is sent before an Assigned Tunnel ID AVP is received | rfc2661 sec 4.4.3 | done | vbng #560, `tunnel.go` sends a StopCCN with the Assigned Tunnel ID first sent, and `component.go` matches a received one with tunnel id zero by the circuit, the peer's address and port and the AVP inside (reading 3); `TestStopCcnAndCdnCarryTheAssignedIdFirstSent`, `TestAStopCcnWithTunnelIdZeroIsMatchedByPeerAndAssignedTunnelId` |
| L2TP-61 | Receive Window Size AVP (type 10, in SCCRQ and SCCRP): a 2 octet unsigned integer; if absent, the peer must assume a Window Size of 4 for its transmit window; the remote peer may send the specified number of control messages before it must wait for an acknowledgment; it MUST NOT be hidden; its M bit MUST be set to 1; Length 8 | rfc2661 sec 4.4.3 | done | vbng #560, Receive Window Size is sent from `receive-window`, default 4; `channel.go` never exceeds the peer's value and assumes 4 when the AVP is absent; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Receive Window Size), `TestThePeersReceiveWindowIsNeverExceededAnd4IsAssumedWhenAbsent`, `TestTunnelProfileDefaultsAreTheSpecs`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" (`peer-receive-window` read) |
| L2TP-62 | Challenge AVP (type 11, in SCCRQ and SCCRP): one or more octets of random data; may be hidden; its M bit MUST be set to 1 | rfc2661 sec 4.4.3 | done | vbng #561, both roles: a tunnel with a secret sends a Challenge of 16 random octets with M set, in its SCCRQ as initiator and its SCCRP as responder, and one with none sends none and refuses a peer's; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Challenge), `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`, `TestAPeersChallengeIsRefusedWithoutASecret`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways"; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-63 | Challenge Response AVP (type 13, in SCCRP and SCCCN): a 16 octet CHAP-style (rfc1994) response; it MUST be present in an SCCRP or SCCCN if a challenge was received in the preceding SCCRQ or SCCRP; the ID value in the CHAP response calculation is the value of the Message Type AVP of this message (2 for an SCCRP, 3 for an SCCCN); may be hidden; its M bit MUST be set to 1; Length 22 | rfc2661 sec 4.4.3 | done | vbng #561, both roles: the 16 octet response is in the SCCRP or SCCCN that follows a Challenge, computed with the message type as the CHAP ID, and one that is absent or wrong refuses the tunnel; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Challenge Response), `TestChallengeResponseUsesTheMessageTypeAsTheChapId`, `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`, `TestAWrongChallengeResponseRefusesTheTunnel`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways"; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-64 | Q.931 Cause Code AVP (type 12, in CDN): Cause Code and Cause Msg in their native ITU encodings plus an optional ASCII Advisory Message; it MUST NOT be hidden; its M bit MUST be set to 1; Length 9 plus the advisory message | rfc2661 sec 4.4.4 | n/a | no circuit-switched bearer behind PPPoE or an IP LNS |
| L2TP-65 | Assigned Session ID AVP (type 14, in CDN, ICRP, ICRQ, OCRP, OCRQ): a 2 octet non-zero unsigned integer; may be hidden; its M bit MUST be set to 1; Length 8 | rfc2661 sec 4.4.4 | done | vbng #560, `call.go` allocates the session id random and non-zero, unique per tunnel, and quarantines it after release; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Assigned Session ID), `TestAllocatedIdsAreRandomNonZeroAndQuarantined` |
| L2TP-66 | The peer MUST place the Assigned Session ID value in the Session ID header field of all control and data messages that it subsequently transmits over the tunnel that belong to this session | rfc2661 sec 4.4.4 | done | vbng #561, both roles: `header.go` writes the peer's Assigned Session ID in every control message of the session, and the L2tpSession and the bridge member carry it to the UP, whose transmit nodes write it in every data message; `TestEveryMessageCarriesThePeersAssignedIds`, `TestIcrpCarriesTheAssignedSessionId`, `TestL2tpSessionIsOneUpsert` and `TestLacSessionBridgesBothHalvesInThePluginsOrder` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-67 | Before the Assigned Session ID AVP is received from a peer, messages MUST be sent to that peer with a Session ID of 0 in the header of all control messages | rfc2661 sec 4.4.4 | done | vbng #561: our ICRQ carries session id zero, a peer's ICRQ with session id zero is a new call, and the LNS's ICRP goes to the id the ICRQ assigned; `TestMessagesBeforeThePeersIdIsLearnedCarryZero`, `TestIcrpCarriesTheAssignedSessionId`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-68 | In the CDN the same Assigned Session ID AVP first sent to the receiving peer is used, so the peer can identify the session even if the CDN is sent before an Assigned Session ID is received | rfc2661 sec 4.4.4 | done | vbng #560, `call.go` sends a CDN with the Assigned Session ID first sent and matches a received one with session id zero on its tunnel by the AVP; `TestStopCcnAndCdnCarryTheAssignedIdFirstSent`, `TestACdnWithSessionIdZeroIsMatchedByItsAssignedSessionId` |
| L2TP-69 | Call Serial Number AVP (type 15, in ICRQ and OCRQ): a 32 bit value; Call Serial Numbers should be set to progressively increasing values, which are likely to be unique for a significant period of time across all interconnected LNSs and LACs; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.4 | done | `call.go` the Call Serial Number of the one counter, sent in the ICRQ, read by an LNS, and Acct-Tunnel-Connection in both roles' records (`TestCallSerialNumbersRiseAcrossTunnelsAndRestarts`, `TestAcctTunnelConnectionIsTheCallSerialNumber`, `TestALacSessionsRecordCarriesItsTunnelForAccounting`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-70 | Minimum BPS AVP (type 16, in OCRQ): the lowest acceptable line speed in bits per second, 32 bits; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.4 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-71 | Maximum BPS AVP (type 17, in OCRQ): the highest acceptable line speed in bits per second, 32 bits; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.4 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-72 | Bearer Type AVP (type 18, in ICRQ and OCRQ): a 32 bit mask, bit A analog channel, bit D digital channel; it is valid to set neither the A nor D bits in an ICRQ (the call was not received over a physical link); may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.4 | done | vbng #560, `call.go` sends Bearer Type with neither bit set in the ICRQ; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Bearer Type), `TestTheIcrqsBearerTypeHasNeitherBit`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-73 | Bits in the Bearer Type AVP MUST only be set by the LNS for an OCRQ if they were set in the Bearer Capabilities AVP received from the LAC during control connection establishment | rfc2661 sec 4.4.4 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-74 | Framing Type AVP (type 19, in ICCN, OCCN, OCRQ): a 32 bit mask, bit A asynchronous framing, bit S synchronous framing, the type of PPP framing negotiated for an ICCN or OCCN; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.4 | done | vbng #560, `call.go` sends Framing Type sync in the ICCN; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Framing Type), `TestTheIccnsFramingTypeIsSync`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-75 | Bits in the Framing Type AVP MUST only be set by the LNS for an OCRQ if they were set in the Framing Capabilities AVP received from the LAC during control connection establishment | rfc2661 sec 4.4.4 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-76 | Called Number AVP (type 21, in ICRQ and OCRQ): an ASCII string, the Called number for an ICRQ; may be hidden; its M bit MUST be set to 1 | rfc2661 sec 4.4.4 | done | vbng #561, both roles: a LAC sends it in the ICRQ from `called-number-format` with M set, and an LNS keeps a received one on the session's evidence and shows it in state; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Called Number), `TestNumberFormatsExpandOverTheEvidenceAndUnsetSendsNoAvp`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-77 | Calling Number AVP (type 22, in ICRQ): an ASCII string, the originating number for the incoming call; may be hidden; its M bit MUST be set to 1 | rfc2661 sec 4.4.4 | done | vbng #561, both roles: a LAC sends it in the ICRQ from `calling-number-format` with M set, and an LNS keeps a received one on the session's evidence and shows it in state; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Calling Number), `TestNumberFormatsExpandOverTheEvidenceAndUnsetSendsNoAvp`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-78 | Sub-Address AVP (type 23, in ICRQ and OCRQ): an ASCII string of additional dialing information; may be hidden; its M bit MUST be set to 1 | rfc2661 sec 4.4.4 | done | vbng #561, both roles: a LAC sends it in the ICRQ from `sub-address-format` with M set, and an LNS keeps a received one on the session's evidence and shows it in state; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Sub-Address), `TestNumberFormatsExpandOverTheEvidenceAndUnsetSendsNoAvp`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-79 | (Tx) Connect Speed AVP (type 24, in ICCN and OCCN): a 4 octet value in bits per second; with the Rx Connect Speed AVP present it is the transmit speed from the perspective of the LAC (LAC to remote system); without it the speed is assumed symmetric and is this single value; may be hidden; its M bit MUST be set to 1; Length 10 | rfc2661 sec 4.4.4 | done | vbng #561, both roles: a LAC sends it in the ICCN with M set from the profile's `tx-connect-speed`, and an LNS keeps it on the session's evidence and shows it as `tx-connect-speed`; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Tx Connect Speed), `TestConnectSpeedsComeFromTheTagElseTheProfile`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-80 | Rx Connect Speed AVP (type 38, in ICCN and OCCN): a 4 octet value in bits per second, the speed from the remote system to the LAC; may be hidden; its M bit MUST be set to 0; Length 10 | rfc2661 sec 4.4.4 | done | vbng #561, both roles: a LAC sends it in the ICCN with M clear from the profile's `rx-connect-speed`, and an LNS keeps it on the session's evidence and shows it as `rx-connect-speed`, absent when the AVP was; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Rx Connect Speed), `TestConnectSpeedsComeFromTheTagElseTheProfile`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-81 | Physical Channel ID AVP (type 25, in ICRQ and OCRP): a 4 octet vendor specific value intended for logging purposes only; may be hidden; its M bit MUST be set to 0; Length 10 | rfc2661 sec 4.4.4 | done | vbng #560, Physical Channel ID is decoded and never sent, the value being a node-local handle by nature (rule 5); `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Physical Channel ID), `TestTheIcrqCarriesNoPhysicalChannelId` |
| L2TP-82 | Private Group ID AVP (type 37, in ICCN): a string of octets of arbitrary length naming a customer group; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.4 | done | Private Group ID from the set in the ICCN, kept by an LNS on the evidence and in `TunnelAttributes`, in accounting when held and never in the Access-Request (`TestPrivateGroupIdIsSentFromTheSetAndKeptByTheLns`, `TestLnsAccessRequestCarriesNoPrivateGroupId`, `TestAnLnsSessionsAaaHintsAreItsTunnelWithoutThePrivateNames`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-83 | Sequencing Required AVP (type 39, in ICCN and OCCN): no Attribute Value field, Length 6; it MUST NOT be hidden; its M bit MUST be set to 1; it indicates to the LNS that Sequence Numbers MUST always be present on the data channel | rfc2661 sec 4.4.4 | done | vbng #561: the AVP is Length 6 with M set and never hidden; a LAC never sends it; an LNS sets `send_sequence` on the L2tpSession from the ICCN and answers it with a CDN when a member of the group cannot sequence; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Sequencing Required), `TestAnIccnWithSequencingRequiredSetsSendSequence`, `TestSequencingRequiredWithoutTheCapabilityIsAnsweredWithACdn`, `TestL2tpSessionIsOneUpsert` and `TestL2tpRefusalsByName` (internal/dataplane/vpp); perf l2tp-baseline byte check "a session that sequences (rfc2661 5.4, Sequencing Required): S 1, Ns from 0, Nr 0" (no oracle on the rig sends the AVP) |
| L2TP-84 | Initial Received LCP CONFREQ AVP (type 26, in ICCN): a copy of the body of the initial CONFREQ received by the LAC from the PPP peer, starting at the first option within the body of the LCP message; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564 with #560 and #561: `record.go` keeps the three Configure-Requests, `lac.go` sends each from its first option, M clear, and `lns.go` adopts LCP from them under ADOPT; `TestRecordKeepsTheThreeConfigureRequestsRaw`, `TestProxyLcpAvpsStartAtTheFirstOption`, `TestLcpIsAdoptedOnlyWhenBothLastRequestsSatisfyTheProfile`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" (our LAC to our LNS, the LNS reads proxy-lcp ADOPTED and the client runs LCP once) |
| L2TP-85 | Last Sent LCP CONFREQ AVP (type 27, in ICCN): a copy of the body of the final CONFREQ sent by the LAC to the client to complete LCP negotiation, starting at the first option; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564, as L2TP-84; `TestAdoptTakesLcpFromTheLastSentAndLastReceived`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-86 | Last Received LCP CONFREQ AVP (type 28, in ICCN): a copy of the body of the final CONFREQ received from the client to complete LCP negotiation, starting at the first option; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564, as L2TP-84; `TestAdoptTakesLcpFromTheLastSentAndLastReceived`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-87 | Proxy Authen Type AVP (type 29, in ICCN): a 2 octet unsigned integer, 1 textual username/password exchange, 2 PPP CHAP, 3 PPP PAP, 4 No Authentication, 5 MSCHAPv1, 0 reserved; may be hidden; its M bit MUST be set to 0; Length 8 | rfc2661 sec 4.4.5 | done | vbng #561, both roles: a LAC sends 2 for CHAP and 3 for PAP in the ICCN with M clear, and an LNS reads the type and hands on proxy authentication only for those two with every AVP 4.4.5 requires beside it; `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Proxy Authen Type), `TestProxyAuthenTypeFollowsTheLinksAuthentication`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-88 | The Proxy Authen Type AVP MUST be present if proxy authentication is to be utilized; if it is not present it is assumed that this peer cannot perform proxy authentication, requiring a restart of the authentication phase at the LNS if the client has already entered this phase with the LAC | rfc2661 sec 4.4.5 | done | vbng #561, both roles: a LAC that forwards proxy authentication sends the Type AVP, and none for a circuit with authentication NONE; an LNS whose ICCN carries no Type AVP authenticates the subscriber itself; `TestProxyAuthenTypeFollowsTheLinksAuthentication`, `TestANoneCircuitIsHandedOffWithNoProxyAuthentication`, `TestTheLnsAuthenticatesItselfWithoutAProxyAuthenType`; tests/46-l2tp-lns "LCP CHAP And PAP Complete Against pppd" (xl2tpd sends no proxy AVP) |
| L2TP-89 | Proxy Authen Name AVP (type 30, in ICCN): the name specified in the client's authentication response; it MUST be present in messages containing a Proxy Authen Type AVP with an Authen Type of 1, 2, 3 or 5; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564 with #560 and #561: `lac.go` sends the name from the link's record and `lns.go` hands it to its own AAA under ADOPT; `TestProxyAuthenticationAvpsPerTypeComeFromTheRecord`, `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back"; tests/48-l2tp-switchover "Our LAC Opens The Tunnel From The Group's Local Address" (bngblaster's LNS reads type 2 and each subscriber's name) and "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" (proxy-authentication ADOPTED) |
| L2TP-90 | Proxy Authen Challenge AVP (type 31, in ICCN): one or more octets, the CHAP challenge presented to the client by the LAC; it MUST be present for Proxy Authen Types 2 and 5; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564, as L2TP-89: the CHAP challenge the LAC presented; `TestProxyAuthenticationAvpsPerTypeComeFromTheRecord`, `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" (the LNS verified the CHAP response against it) |
| L2TP-91 | Proxy Authen ID AVP (type 32, in ICCN): a 2 octet unsigned integer whose most significant octet MUST be 0; it MUST be present for Proxy authen types 2, 3 and 5; for 2 and 5 the ID field is the byte ID value presented to the client by the LAC in its Challenge, for 3 the Identifier value of the Authenticate-Request; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564, as L2TP-89, the identifier with its high octet 0; `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestProxyAuthenticationAvpsPerTypeComeFromTheRecord`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-92 | Proxy Authen Response AVP (type 33, in ICCN): it MUST be present for Proxy authen types 1, 2, 3 and 5; for types 2 and 5 it is the response value received by the LAC, for types 1 or 3 the clear text password received from the client; in the case of cleartext passwords AVP hiding is recommended; may be hidden; its M bit MUST be set to 0 | rfc2661 sec 4.4.5 | done | vbng #564 with #560: `lac.go` sends the CHAP response or the PAP password, hidden by `hide.go` when the tunnel has a secret, and no PAP password in clear unless `proxy-authentication-cleartext` allows it; `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestAPapPasswordIsNeverSentInClearUnlessTheLeafAllows`, `TestTheProxyAuthenticationAvpsAreHiddenWhenTheTunnelHasASecret`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" (the response reached the LNS's AAA and was accepted) |
| L2TP-93 | Call Errors AVP (type 34, in WEN): a reserved field that MUST be 0 followed by six 32 bit counters (CRC Errors, Framing Errors, Hardware Overruns, Buffer Overruns, Time-out Errors, Alignment Errors); may be hidden; its M bit MUST be set to 1; Length 32 | rfc2661 sec 4.4.6 | done | vbng #560, Call Errors is in `avp.go`'s table; we send no WEN, and a received one is acknowledged, counted (drop reason `wen-received`) and applied to nothing (reading 23); `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Call Errors), `TestTheLacSendsNoWen`, `TestAReceivedWenIsAcknowledgedAndCounted` |
| L2TP-94 | ACCM AVP (type 35, in SLI): a 2 octet reserved quantity, a 4 octet Send ACCM and a 4 octet Receive ACCM; the LAC should use the send ACCM to process packets it sends on the connection and the receive ACCM to process incoming packets; the LAC defaults for both are 0xFFFFFFFF; the LAC should honor these fields unless it has specific configuration information that the requested mask must be modified; may be hidden; its M bit MUST be set to 1; Length 16 | rfc2661 sec 4.4.6 | done | vbng #560, ACCM is in `avp.go`'s table; a LAC accepts a Set-Link-Info on an established call and applies its ACCM to nothing, a PPPoE access having none (reading 23); `TestEveryAvpOf44EncodesWithItsMBitAndLength` (ACCM), `TestASetLinkInfoIsRecordedAndAppliedToNothing`. The Set-Link-Info an LNS of ours sends is L2TP-149's |
| L2TP-95 | The Tunnel and corresponding Control Connection MUST be established before an incoming or outgoing call is initiated; an L2TP Session MUST be established before L2TP can begin to tunnel PPP frames | rfc2661 sec 5.0 | done | vbng #560, the tunnel entity is applied before its first message leaves, a call opens only on an established tunnel, and the bridge member follows the acknowledged ICCN; `TestNoCallIsOpenedBeforeTheTunnelIsEstablished`, `TestTheTunnelEntityIsAppliedBeforeItsFirstMessage`, `TestTheBridgeMemberFollowsTheAcknowledgedIccn`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-96 | Multiple Sessions may exist across a single Tunnel and multiple Tunnels may exist between the same LAC and LNS, so a peer's second tunnel and further sessions are accepted | rfc2661 sec 5.0, 5.3 | done | vbng #561, both roles: a LAC puts the sessions of one key on one tunnel and opens a second when the first is full, and an LNS accepts a peer's second tunnel and further calls within `tunnel-limit` and `session-limit`; `TestSessionsOfOneKeyShareATunnel`, `TestASecondTunnelOfTheSameKeyOpensWhenTheFirstIsFull`, `TestAPeersSecondTunnelAndFurtherSessionsAreAccepted`; tests/45-l2tp-lac "A Second Session Joins The Same Tunnel"; tests/46-l2tp-lns "A Second Session Joins The Tunnel" (two calls on one tunnel from the raw sender; xl2tpd 1.3.18 cannot place the second, so PPP to the end on a second session of one tunnel is unproven on the rig) |
| L2TP-97 | The control connection is set up by a three message exchange, SCCRQ, SCCRP, SCCCN; the ZLB ACK that follows is sent if there are no further messages waiting in queue for that peer | rfc2661 sec 5.1 | done | vbng #561, both roles: `tunnel.go` runs SCCRQ, SCCRP and SCCCN as initiator and as responder, and the acknowledgement rides a queued message or is a ZLB when none is queued; `TestControlConnectionStateTable`, `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestAZlbIsSentOnlyWhenNothingIsQueued`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-98 | If a Challenge AVP is received in an SCCRQ or SCCRP, a Challenge Response AVP MUST be sent in the following SCCRP or SCCCN, respectively | rfc2661 sec 5.1.1 | done | vbng #561, both roles: a Challenge in the peer's SCCRQ is answered in our SCCRP and one in its SCCRP in our SCCCN; `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways"; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-99 | If the expected response and the response received from a peer do not match, establishment of the tunnel MUST be disallowed | rfc2661 sec 5.1.1 | done | vbng #561, both roles: a response that is absent or does not match, in the SCCRP for an initiator or the SCCCN for a responder, refuses the tunnel with a StopCCN, result 4; `TestAWrongChallengeResponseRefusesTheTunnel`, `TestAPeerEntrysHostNameAndSecretHoldItsTunnels`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways"; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" (the matching response; a wrong one is the Go tests') |
| L2TP-100 | To participate in tunnel authentication a single shared secret MUST exist between the LAC and LNS, the same secret used for AVP hiding; each side uses this same secret when acting as authenticatee as well as authenticator | rfc2661 sec 5.1.1, 9.1 | done | one secret per peer for challenge, response and hiding: the set entry's, the peer entry's, or Tunnel-Password (`TestAPeerEntrysHostNameAndSecretHoldItsTunnels`, `TestHBitIsSetOnlyWhenTheTunnelHasASecret`, `TestTunnelPasswordDecodesWithTheSecretAndTheRequestAuthenticator`); tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" (vbng #562) |
| L2TP-101 | Session establishment is directional: the LAC requests the LNS to accept a session for an incoming call with the three message exchange ICRQ, ICRP, ICCN; the ZLB ACK that follows is sent if there are no further messages waiting in queue for that peer | rfc2661 sec 5.2, 5.2.1 | done | vbng #561, both roles: `call.go` runs ICRQ, ICRP and ICCN as the LAC that requests and as the LNS that accepts, and the channel sends the ZLB when nothing is queued; `TestEveryCellOfTheLacIncomingCallTable`, `TestEveryCellOfTheLnsIncomingCallTable`, `TestAZlbIsSentWhenNothingIsQueued`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-102 | The LNS requests the LAC to accept a session for placing an outgoing call with the three message exchange OCRQ, OCRP, OCCN, then a ZLB ACK if no further messages are queued | rfc2661 sec 5.2, 5.2.2 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-103 | PPP frames from the remote system are received at the LAC, stripped of CRC, link framing and transparency bytes, encapsulated in L2TP and forwarded over the appropriate tunnel; the LNS processes the encapsulated PPP frame as if it were received on a local PPP interface | rfc2661 sec 5.3 | done | vbng #561 on vbng-vpp #51: a LAC's UP bridges every PPP frame of a handed-off session into the tunnel and back, and an LNS's UP decapsulates data to the session's table and punts every other PPP protocol to the link the frontend runs; `TestAnLnsSessionAuthenticatesThroughThePipeline`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways", "Both PPP Framing Forms Are Received" |
| L2TP-104 | The sender of a message associated with a particular session and tunnel places the Session ID and Tunnel ID specified by its peer in the header of all outgoing messages | rfc2661 sec 5.3 | done | vbng #560, `header.go` builds every control header with the peer's tunnel id and session id, and the entities carry the peer's ids for the data nodes; `TestControlHeaderCarriesThePeersTunnelAndSessionId`, `TestEveryMessageCarriesThePeersAssignedIds`, `TestL2tpTunnelIsOneUpsert` (internal/dataplane/vpp, the peer's id changed in place); perf l2tp-baseline byte check "upstream: the PPPoE client's frame behind the data header, the bridged session's peer ids 201 and 20" (vbng-vpp #51) |
| L2TP-105 | The value 0 for Session ID and Tunnel ID is special and MUST NOT be used as an Assigned Session ID or Assigned Tunnel ID | rfc2661 sec 5.3 | done | vbng #560, tunnel ids and session ids are chosen by the CP, random and never zero; `TestAssignedIdsAreRandomAndNeverZero`, `TestAReleasedIdIsQuarantined`, `TestATunnelIsNotMadeWithoutAnId` |
| L2TP-106 | Where a Session ID has not yet been assigned by the peer, the Session ID field MUST be sent as 0 and the Assigned Session ID AVP within the message MUST be used to identify the session; where the Tunnel ID has not yet been assigned by the peer, the Tunnel ID MUST be sent as 0 and the Assigned Tunnel ID AVP used to identify the tunnel | rfc2661 sec 5.3 | done | vbng #560, ids are sent as zero until the peer assigns them; `component.go` matches a tunnel id zero arrival by the circuit, the peer's address and port and the Assigned Tunnel ID inside, `call.go` a session id zero message by its Assigned Session ID; `TestIdsAreSentAsZeroUntilThePeerAssignsThem`, `TestATunnelIdZeroArrivalIsMatchedByPeerAndAssignedTunnelId`, `TestASessionIdZeroMessageIsMatchedByAssignedSessionId` |
| L2TP-107 | Each peer maintains separate sequence numbers for the control connection and for each individual data session within a tunnel | rfc2661 sec 5.4 | done | vbng #560, `channel.go` holds Ns and Nr per tunnel in that tunnel's record; the data Ns is per session on the serving UP and the CP holds none; `TestEachTunnelHasItsOwnNsAndNr`, `TestL2tpSessionIsOneUpsert` (internal/dataplane/vpp, `send_sequence` per session); perf l2tp-baseline byte check "the LNS sends data with Ns: ours carry Ns from 0" (vbng-vpp #51) |
| L2TP-108 | The data channel does not use sequence numbers to retransmit lost data messages; data messages may use them to detect lost packets and to restore the original order | rfc2661 sec 5.4 | done | vbng-vpp #51, `bng-l2tp-input4/6` parse Ns and Nr and act on neither; perf l2tp-baseline byte checks "Ns and Nr: flags 0x0802, skipped" and "a data message with S, Ns 7 and Nr 0 is bridged, neither acted on" |
| L2TP-109 | If the Sequencing Required AVP is present during session setup, sequence numbers MUST be present at all times on the data channel | rfc2661 sec 5.4 | done | vbng #561: an LNS sets `send_sequence` on the L2tpSession when the ICCN carried Sequencing Required, at the ICCN and again at Commit, the UP writes Ns on every data message while it is set, and a group with a member that cannot sequence answers the ICCN with a CDN; a LAC never sends the AVP; `TestAnIccnWithSequencingRequiredSetsSendSequence`, `TestSequencingRequiredWithoutTheCapabilityIsAnsweredWithACdn`, `TestL2tpSessionIsOneUpsert` and `TestL2tpRefusalsByName` (internal/dataplane/vpp); perf l2tp-baseline byte check "a session that sequences (rfc2661 5.4, Sequencing Required): S 1, Ns from 0, Nr 0" (unproven on the rig: no oracle sends the AVP) |
| L2TP-110 | If the Sequencing Required AVP is not present, sequencing presence is under control of the LNS, which enables and disables sequence numbers by sending a data message with or without them at any time during the life of a session, including the first data message sent | rfc2661 sec 5.4 | done | vbng #561: the control is the LNS's and ours never turns sequencing on by itself, `send_sequence` being set by the LAC's Sequencing Required and by nothing else (ADR 0069 point 6); `TestAnLnsSessionSendsNoNsUnlessTheIccnRequiredIt`, `TestAnIccnWithSequencingRequiredSetsSendSequence` |
| L2TP-111 | If the LAC receives a data message without sequence numbers present, it MUST stop sending sequence numbers in future data messages | rfc2661 sec 5.4 | done | vbng #560 on vbng-vpp #51 (ADR 0081 point 2): the plugin follows the LNS's data on a bridged session, and the component refuses a LAC tunnel on a member without `l2tp_data_sequencing`; `TestALacBindingOnAMemberWithoutDataSequencingIsRefused`; perf l2tp-baseline byte check "the LNS sends data without Ns: ours stop" (no oracle on the rig sends Ns as an LNS) |
| L2TP-112 | If the LAC receives a data message with sequence numbers present, it MUST begin sending sequence numbers in future outgoing data messages | rfc2661 sec 5.4 | done | vbng #560 on vbng-vpp #51 (ADR 0081 point 2): the plugin follows the LNS's data on a bridged session, and the component refuses a LAC tunnel on a member without `l2tp_data_sequencing`; `TestALacBindingOnAMemberWithoutDataSequencingIsRefused`; perf l2tp-baseline byte check "the LNS sends data with Ns: ours carry Ns from 0" (no oracle on the rig sends Ns as an LNS) |
| L2TP-113 | If the LNS enables sequencing after disabling it earlier in the session, the sequence number state picks up where it left off before | rfc2661 sec 5.4 | done | vbng-vpp #51, the session's Ns counter in `bng-l2tp-bridge-encap` and `bng-l2tp-encap4/6` keeps its value while the flag is clear; perf l2tp-baseline byte check "the LNS sends data with Ns again: ours continue from where they stopped" |
| L2TP-114 | It is recommended that for connections where reordering or packet loss may occur, sequence numbers always be enabled during the initial negotiation stages of PPP and disabled only when and if the risk is considered acceptable | rfc2661 sec 5.4 | done | vbng #561: the recommendation is not taken up, by ADR 0069 point 6: an LNS session sends no Ns unless the LAC's ICCN required it; `TestAnLnsSessionSendsNoNsUnlessTheIccnRequiredIt` |
| L2TP-115 | Hello control messages are injected after a specified period of time has elapsed since the last data or control message was received on a tunnel; if the Hello is not reliably delivered the tunnel is declared down and is reset | rfc2661 sec 5.5 | done | vbng #560, `tunnel.go` sends a Hello `hello-interval` after the last control datagram from the peer, data not counting (reading 20, ADR 0084 point 11), and a Hello that is not delivered clears the tunnel by exhaustion; `TestAHelloIsSentAfterTheIntervalWithNoControlMessageReceived`, `TestAnUndeliveredHelloClearsTheTunnel`, `TestTunnelProfileDefaultsAreTheSpecs` |
| L2TP-116 | Session teardown may be initiated by either the LAC or LNS and is accomplished by sending a CDN; after the last session is cleared the control connection MAY be torn down as well | rfc2661 sec 5.6 | done | vbng #561, both roles: a LAC's `Release` and an LNS's `Ending` send the CDN, a received one ends the session, and an empty tunnel is closed with a StopCCN at once or after `idle-timeout`, one we opened and one a peer opened alike (ADR 0087 point 19); `TestReleaseSendsACdn`, `TestEndingSendsACdn`, `TestAnEmptyTunnelIsClosedAfterTheIdleTimeout`, `TestATunnelAPeerOpenedIsClosedWhenItsLastCallClears`; tests/45-l2tp-lac "The Subscriber's PADT Ends The L2TP Session With A CDN"; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-117 | Control connection teardown may be initiated by either peer and is accomplished by sending a single StopCCN; the receiver of a StopCCN MUST send a ZLB ACK to acknowledge receipt and maintain enough control connection state to properly accept StopCCN retransmissions over at least a full retransmission cycle; the recommended time for a full retransmission cycle is 31 seconds | rfc2661 sec 5.7 | done | vbng #560, `tunnel.go`: a received StopCCN is acknowledged and the state kept for one full retransmission cycle of the profile's timers, 47 s at the defaults (ADR 0081 point 1); `TestAStopCcnIsAcknowledgedAndItsRetransmissionsAcceptedForOneCycle`, `TestTheRetentionIsOneFullRetransmissionCycle` |
| L2TP-118 | A StopCCN shuts down the entire tunnel and all sessions on it; it is not necessary to clear each session individually, and the receiver clears every session without CDNs | rfc2661 sec 5.7, 6.4 | done | vbng #560, a StopCCN, sent or received, ends every session of the tunnel through the one teardown routine with no CDN per session; `TestAStopCcnEndsEverySessionWithoutACdn`, `TestAStopCcnFromTheLnsEndsEverySessionOfTheTunnel`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-119 | Each peer maintains separate sequence number state for the control connection of each tunnel; Ns begins at 0 and each subsequent message is sent with the next increment, a free running counter modulo 65536 | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: Ns starts at 0 and runs modulo 65536 per tunnel; `TestNsStartsAtZeroAndWrapsAt65536` |
| L2TP-120 | A received sequence number is less than or equal to the last received number if it lies in the range of the last received number and the preceding 32767 values, inclusive; such a message is a duplicate of a message already received and is ignored from processing | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: a received Ns within the last received and the preceding 32767 values is a duplicate and is not processed; `TestTheDuplicateWindowIsThePreceding32767Values`, `TestADuplicateIsDiscardedAndAcknowledged`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-121 | Receipt of duplicate messages MUST be acknowledged by the reliable transport, either piggybacked on a message in queue or explicitly via a ZLB ACK | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: a duplicate is discarded and acknowledged, by a queued message or a ZLB; `TestADuplicateIsDiscardedAndAcknowledged`, `TestAZlbIsSentOnlyWhenNothingIsQueued`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-122 | All control messages take up one slot in the control message sequence number space, except the ZLB acknowledgement; Ns is not incremented after a ZLB message is sent | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: a ZLB takes no sequence number; `TestAZlbTakesNoSequenceNumber` |
| L2TP-123 | Nr carries the sequence number of the message the peer expects to receive next (the last Ns of a non-ZLB message received plus 1, modulo 65536); the Nr in a received ZLB is used to flush messages from the local retransmit queue, and the Nr of the next message sent is not updated by the Ns of the ZLB | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: Nr is the next Ns expected, and the Nr of a received ZLB flushes the transmit queue without moving our Nr; `TestNrIsTheNextExpectedAndAZlbsNrFlushesTheQueue` |
| L2TP-124 | The reliable transport at a receiving peer makes sure that control messages are delivered in order and without duplication to the upper level; messages arriving out of order may be queued for in-order delivery or discarded, requiring a retransmission by the peer | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: delivery is in order and once; a message ahead of the one expected is discarded and acknowledged with the current Nr, and there is no reorder queue; `TestAnOutOfOrderMessageIsDiscardedAndAcknowledged`, `TestMessagesAreDeliveredInOrderAndOnce` |
| L2TP-125 | Each tunnel maintains a queue of control messages to be transmitted; the message at the front is sent with a given Ns and held until a control message arrives whose Nr indicates its receipt; after a period without acknowledgement (a recommended default is 1 second) the message is retransmitted with the same Ns value, but the Nr value MUST be updated with the sequence number of the next expected message | rfc2661 sec 5.8 | done | vbng #560, `channel.go`: a retransmission carries the same Ns and the current Nr; `TestARetransmissionKeepsItsNsAndCarriesTheCurrentNr`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-126 | Each subsequent retransmission of a message MUST employ an exponential backoff interval (1 second, then 2, then 4, and so on); an implementation MAY place a cap upon the maximum interval between retransmissions, and this cap MUST be no less than 8 seconds per retransmission | rfc2661 sec 5.8 | done | vbng #560, `channel.go` doubles the interval from `retransmission-interval` to `retransmission-cap`, and verifier `l2tp-tunnel-profile` refuses a cap below 8; `TestTheBackoffDoublesToTheCap`, `TestACapBelowEightSecondsIsRefused`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-127 | If no peer response is detected after several retransmissions (a recommended default is 5, but SHOULD be configurable), the tunnel and all sessions within MUST be cleared | rfc2661 sec 5.8 | done | vbng #560, `channel.go` counts retransmissions sent against the count in force and gives up when the interval after the last expires (ADR 0081 point 1); the tunnel and every session on it are cleared and the peer enters its dead time; `TestTheTunnelIsClearedWhenTheIntervalAfterTheNthRetransmissionExpires`, `TestTheTwoRetransmissionCountsAreReadFromTheProfile`, `TestRetransmissionExhaustedClearsTheTunnelAndEverySessionOnIt`; tests/45-l2tp-lac "A Dead LNS Is Marked Dead And The Next Of The Set Is Tried" |
| L2TP-128 | When a tunnel is being shut down for reasons other than loss of connectivity, the state and reliable delivery mechanisms MUST be maintained and operated for the full retransmission interval after the final message exchange has occurred | rfc2661 sec 5.8, 7.1 | done | vbng #560, `tunnel.go` keeps the channel running for one full retransmission cycle after a StopCCN we sent, counted with `max-retransmissions` (ADR 0084 point 11), and the record is deleted after it; `TestTheChannelRunsForOneCycleAfterAStopCcnWeSent`, `TestTheTunnelRecordIsDeletedAfterTheCycleThatFollowsAStopCcn`, `TestTheRetentionIsOneFullRetransmissionCycle` |
| L2TP-129 | Sliding window: when peer A specifies a Receive Window Size of N in its SCCRQ or SCCRP, B is allowed up to N outstanding control messages; once N have been sent it must wait for an acknowledgment that advances the window before sending new control messages | rfc2661 sec 5.8 | done | vbng #560, `channel.go` has no more messages outstanding than the peer's Receive Window Size; `TestThePeersReceiveWindowIsNeverExceeded`, `TestFourMessagesAreSentBeforeWaiting` |
| L2TP-130 | An implementation may support a receive window of only 1 but MUST accept a window of up to 4 from its peer (have the ability to send 4 messages before backing off); a value of 0 for the Receive Window Size AVP is invalid | rfc2661 sec 5.8 | done | vbng #560, four messages can be sent before waiting and our own `receive-window` defaults to 4; a received value of 0 makes the SCCRP invalid, a StopCCN with result 2 and error 3 (row S13); `TestFourMessagesAreSentBeforeWaiting`, `TestTunnelProfileDefaultsAreTheSpecs`, `TestTunnelAuthenticationAsTheInitiator` (the case "S13 the Receive Window Size is 0") |
| L2TP-131 | When retransmitting control messages, a slow start and congestion avoidance window adjustment procedure SHOULD be utilized; the recommended procedure is Appendix A | rfc2661 sec 5.8 | done | vbng #560, `channel.go` runs slow start and congestion avoidance as Appendix A writes them; `TestSlowStartAndCongestionAvoidanceFollowAppendixA`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-132 | A peer MUST NOT withhold acknowledgment of messages as a technique for flow controlling control messages; an implementation is expected to keep up with incoming control messages, possibly responding to some with errors reflecting an inability to honor the requested action | rfc2661 sec 5.8 | done | vbng #560, `channel.go` acknowledges every message received in order, and a request that cannot be honoured is answered with a CDN or a StopCCN from `result.go`'s table; `TestAnAcknowledgementIsNeverWithheld`, `TestAnOcrqIsAnsweredWithACdn` |
| L2TP-133 | Any reserved or empty fields in control connection messages MUST be sent as 0 values | rfc2661 sec 6.0 | done | vbng #560, the builders write the reserved bits of the control header and of every AVP as zero; `TestReservedBitsAreSentAsZero`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` |
| L2TP-134 | SCCRQ, sent by either the LAC or the LNS to begin tunnel establishment, MUST contain Message Type, Protocol Version, Host Name, Framing Capabilities and Assigned Tunnel ID; it MAY contain Bearer Capabilities, Receive Window Size, Challenge, Tie Breaker, Firmware Revision and Vendor Name | rfc2661 sec 6.1 | done | vbng #561: our SCCRQ carries the required AVPs, and a peer's is held to them, a missing one refused with result 2 and error 6 naming it; `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestAnSccrqThatFailsACpSideTestIsAnsweredWithAStopCcn`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-135 | SCCRP, sent in reply to a received SCCRQ to indicate it was accepted, MUST contain Message Type, Protocol Version, Framing Capabilities, Host Name and Assigned Tunnel ID; it MAY contain Bearer Capabilities, Firmware Revision, Vendor Name, Receive Window Size, Challenge and Challenge Response | rfc2661 sec 6.2 | done | vbng #561: the SCCRP an LNS sends carries the required AVPs, with a Challenge and a Challenge Response by the peer entry's secret, and a peer's SCCRP is held to them; `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-136 | SCCCN, sent in reply to an SCCRP to complete tunnel establishment, MUST contain Message Type; it MAY contain Challenge Response | rfc2661 sec 6.3 | done | vbng #561: the SCCCN we send carries the Message Type and the Challenge Response when the SCCRP challenged, and a peer's SCCCN is held to the response when we challenged; `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`, `TestAWrongChallengeResponseRefusesTheTunnel`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-137 | StopCCN MUST contain Message Type, Assigned Tunnel ID and Result Code; the Result Code AVP gives the reason; all active sessions are implicitly cleared without any explicit call control messages; there is no explicit reply, only the implicit ACK of the reliable transport | rfc2661 sec 6.4 | done | vbng #560, `tunnel.go` builds the StopCCN with the Assigned Tunnel ID and a Result Code from `result.go`'s table and expects no reply but the channel's acknowledgement; `TestAStopCcnCarriesTheAssignedTunnelIdAndAResultCode`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-138 | A peer MUST NOT expect HELLO messages at any time or interval; the sending of HELLO messages and the policy for sending them are left up to the implementation; the receiver returns either a ZLB ACK or an (unrelated) message piggybacking the acknowledgement | rfc2661 sec 6.5 | done | vbng #564 with #560: no timer of `tunnel.go` expects a peer's Hello and `channel.go` acknowledges one that comes; `TestAPeersHelloIsAcknowledgedAndNeverExpected`; tests/48-l2tp-switchover "Killing The Leader Resumes Every Tunnel Inside The Peer's Cycle" and "No Tunnel Or Session Flapped Across The Takeover" (six tunnels whose peers send Hellos on their own schedules, bngblaster's, xl2tpd's 60 s and our own 5 s, all held) |
| L2TP-139 | Keepalives for the tunnel MAY be implemented by sending a HELLO if a period of time (a recommended default is 60 seconds, but SHOULD be configurable) has passed without receiving any message (data or control) from the peer; an undeliverable HELLO makes the reliable transport clean up the tunnel | rfc2661 sec 6.5 | done | vbng #560, `tunnel.go`: the Hello is a control message like any other, default interval 60 s, and one that is never acknowledged ends in exhaustion, which clears the tunnel; `TestAHelloIsSentAfterTheIntervalWithNoControlMessageReceived`, `TestAnUndeliveredHelloClearsTheTunnel`, `TestTunnelProfileDefaultsAreTheSpecs` |
| L2TP-140 | HELLO messages are global to the tunnel: the Session ID in a HELLO message MUST be 0, and the HELLO MUST contain Message Type | rfc2661 sec 6.5 | done | vbng #564 with #560; `TestAHelloCarriesSessionIdZeroAndTheMessageTypeOnly`; tests/48-l2tp-switchover "The LAC Group Switches Over With bngblaster's Tunnel Established" (the Hello read on the wire after the move, Session ID 0, acknowledged by bngblaster) |
| L2TP-141 | ICRQ, sent by the LAC to the LNS when an incoming call is detected, MUST contain Message Type, Assigned Session ID and Call Serial Number; it MAY contain Bearer Type, Physical Channel ID, Calling Number, Called Number and Sub-Address | rfc2661 sec 6.6 | done | vbng #561, both roles: a LAC's ICRQ carries the Assigned Session ID, the Call Serial Number, Bearer Type and the numbers its formats give, and an LNS holds a peer's ICRQ to the required AVPs and reads the rest into the call; `TestIcrqCarriesTheSessionIdTheSerialNumberAndTheNumbers`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestEveryCellOfTheLnsIncomingCallTable`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-142 | ICRP, sent by the LNS to the LAC in response to a received ICRQ to indicate that the ICRQ was successful, MUST contain Message Type and Assigned Session ID | rfc2661 sec 6.7 | done | vbng #561: an LNS answers an accepted ICRQ with an ICRP that carries the Message Type and our Assigned Session ID, written to the record first, and a LAC takes the peer's session id from it; `TestIcrpCarriesTheAssignedSessionId`, `TestEveryCellOfTheLacIncomingCallTable`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-143 | ICCN, sent by the LAC to the LNS in response to a received ICRP to indicate the call has been answered and the session should move to the established state, MUST contain Message Type, (Tx) Connect Speed and Framing Type; it MAY contain Initial Received LCP CONFREQ, Last Sent LCP CONFREQ, Last Received LCP CONFREQ, Proxy Authen Type, Proxy Authen Name, Proxy Authen Challenge, Proxy Authen ID, Proxy Authen Response, Private Group ID, Rx Connect Speed and Sequencing Required | rfc2661 sec 6.8 | done | vbng #561, both roles: a LAC's ICCN carries the connect speed, Framing Type and the proxy AVPs by their leaves, and an LNS reads the speeds, the proxy LCP and proxy authentication AVPs, the Private Group ID and Sequencing Required into the call; `TestIccnCarriesConnectSpeedFramingTypeAndTheProxyAvps`, `TestACircuitWithAuthenticationNoneSendsNoProxyAuthentication`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnIccnWithSequencingRequiredSetsSendSequence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-144 | An LNS MUST have received a Bearer Capabilities AVP during tunnel establishment from an LAC in order to request an outgoing call to that LAC; OCRQ MUST contain Message Type, Assigned Session ID, Call Serial Number, Minimum BPS, Maximum BPS, Bearer Type, Framing Type and Called Number; it MAY contain Sub-Address | rfc2661 sec 6.9 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-145 | OCRP, sent by the LAC in response to a received OCRQ, MUST contain Message Type and Assigned Session ID; it MAY contain Physical Channel ID | rfc2661 sec 6.10 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-146 | OCCN, sent by the LAC after the outgoing call has been completed, MUST contain Message Type, (Tx) Connect Speed and Framing Type; it MAY contain Rx Connect Speed and Sequencing Required | rfc2661 sec 6.11 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-147 | CDN, sent by either the LAC or LNS to request disconnection of a specific call within the tunnel, MUST contain Message Type, Result Code and Assigned Session ID; it MAY contain Q.931 Cause Code; the peer MUST clean up any resources and does not send back any indication of success or failure for such cleanup | rfc2661 sec 6.12 | done | vbng #560, `call.go` builds the CDN with a Result Code from `result.go`'s table and the Assigned Session ID, no Q.931 Cause Code; a received CDN is cleaned up through the one teardown routine with no reply (reading 18); `TestACdnCarriesAResultCodeAndTheAssignedSessionId`, `TestAReceivedCdnIsCleanedUpWithNoReply`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-148 | WEN, sent by the LAC to the LNS to indicate WAN error conditions, MUST contain Message Type and Call Errors; it should only be sent when an error occurs, and not more than once every 60 seconds; the counters are cumulative and are reset when a new call is established | rfc2661 sec 6.13 | done | vbng #560, a LAC of ours sends no WEN, having no asynchronous access; a received one is acknowledged, counted and applied to nothing (reading 23); `TestALacSendsNoWen`, `TestAReceivedWenIsAcknowledgedAndCounted` |
| L2TP-149 | SLI, sent by the LNS to the LAC to set PPP-negotiated options, MUST contain Message Type and ACCM; the options can change at any time during the life of the call, thus the LAC MUST be able to update its internal call information and behavior on an active PPP session | rfc2661 sec 6.14 | open | The LAC's half with vbng #560: `call.go` accepts a Set-Link-Info on an established call at any time, acknowledges it and hands its AVPs to the provider, which applies them to nothing (`TestASetLinkInfoIsAcceptedAndRecordedOnAnEstablishedCall`). The Set-Link-Info an LNS sends with its ACCM AVP, and the LNS's result recorded on the session, are `lcpopts.go`, vbng #563 |
| L2TP-150 | Receipt of an invalid or unrecoverable malformed control message should be logged appropriately and the control connection cleared to ensure recovery to a known state; an invalid control message is one whose Message Type is marked mandatory and is unknown, or one received in an improper sequence (an SCCCN in reply to an SCCRQ) | rfc2661 sec 7.1 | done | vbng #560, a tunnel-level message out of sequence, or of an unknown mandatory type, clears the tunnel with a StopCCN and a logged reason; a call-level one ends that call with a CDN and leaves the tunnel (reading 1); `TestATunnelMessageOutOfSequenceClearsTheTunnel`, `TestACallMessageOutOfSequenceEndsTheCallOnly`, `TestEveryCellOfTheControlConnectionTable` |
| L2TP-151 | A control message with a malformed header should be discarded | rfc2661 sec 7.1 | done | vbng #560, `header.go` discards a control message whose header is malformed and the tunnel counts it under `drops` by its reason; `TestAMalformedControlHeaderIsDiscardedAndCounted`, `TestAMalformedHeaderIsCountedAndDiscarded` |
| L2TP-152 | If a malformed AVP is received with the M bit set, the session or tunnel should be terminated with a proper Result or Error Code sent; if the M bit is not set, the AVP should be ignored (with the exception of logging a local error message) and the message accepted as if the AVP had not been received | rfc2661 sec 7.1 | done | vbng #560, `avp.go`: a malformed AVP with M set ends the tunnel or the call with a code from `result.go`'s table, one with M clear is logged and ignored and the message accepted without it; `TestAMalformedAvpIsHandledByItsMBit`, `TestAMalformedOptionalAvpIsIgnored` |
| L2TP-153 | The malformed-AVP guidance MUST NOT be considered a license to send malformed AVPs | rfc2661 sec 7.1 | done | vbng #560, the encoders write every AVP of 4.4 with its length and M value and refuse to build one outside its lengths; `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestAMessageThatCannotBeBuiltTakesNoNs` |
| L2TP-154 | Regardless of the initiator of the tunnel destruction, the reliable delivery mechanism must be allowed to run before destroying the tunnel, so that tunnel management messages are reliably delivered to the peer | rfc2661 sec 7.1 | done | vbng #560, the channel runs for one retransmission cycle after a StopCCN we sent, so the StopCCN is retransmitted until acknowledged; `TestTheChannelRunsForOneCycleAfterAStopCcnWeSent`, `TestTheRetentionIsOneFullRetransmissionCycle` |
| L2TP-155 | The control connection protocol is distinguishable between originator and receiver, not between LNS and LAC; either can be the originator, a collision can occur and is resolved by the Tie Breaker AVP | rfc2661 sec 7.2 | done | vbng #560, `tunnel.go`'s table is keyed by originator and receiver, never by LAC and LNS, and a peer's SCCRQ while ours is in wait-ctl-reply is a collision the Tie Breaker resolves; `TestAnSccrqCollisionIsResolvedByTheTieBreaker`, `TestEveryCellOfTheControlConnectionTable` (the originator's rows; the receiver's are vbng #561's rows L2TP-156 and L2TP-158) |
| L2TP-156 | Control connection, idle state: a local open request sends SCCRQ and enters wait-ctl-reply; an acceptable SCCRQ sends SCCRP and enters wait-ctl-conn; an SCCRQ that is not acceptable sends StopCCN and cleans up; a received SCCRP sends StopCCN and cleans up; a received SCCCN cleans up | rfc2661 sec 7.2.1 | done | vbng #561: the idle rows in both roles. An acceptable SCCRQ is answered with an SCCRP after its record and its entity; one that reaches the CP and fails a CP-side test is answered with a StopCCN from a tunnel kept one retention; one the UP's filter refuses, an SCCRP or an SCCCN whose tunnel id finds no tunnel, is dropped and counted there and never answered (reading 2, ADR 0080 point 1); `TestEveryCellOfTheControlConnectionTable`, `TestAnSccrqThatFailsACpSideTestIsAnsweredWithAStopCcn`, `TestAnSccrqIsNotAnsweredWithoutItsRecordAndItsEntity`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set", "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-157 | Control connection, wait-ctl-reply state: an acceptable SCCRP sends SCCCN, sends the tunnel-open event to waiting sessions and enters established; an SCCRP that is not acceptable sends StopCCN and cleans up; an SCCRQ that loses the tie-breaker cleans up and re-queues the SCCRQ for the idle state; a received SCCCN sends StopCCN and cleans up | rfc2661 sec 7.2.1 | done | `tunnel.go` wait-ctl-reply: an acceptable SCCRP sends the SCCCN, one with another version, a Host Name that is not the Tunnel-Server-Auth-ID or a failed response the StopCCN (`TestEveryCellOfTheControlConnectionTable` row S8, `TestAnSccrpWithAnotherVersionIsAnsweredWithAStopCcn`); tests/47-l2tp-radius "A Tunnel-Server-Auth-ID Mismatch Is A Failed Tunnel Authentication" (vbng #562) |
| L2TP-158 | Control connection, wait-ctl-conn state: an acceptable SCCCN sends the tunnel-open event to waiting sessions and enters established; an SCCCN that is not acceptable sends StopCCN and cleans up; a received SCCRP or SCCRQ sends StopCCN and cleans up | rfc2661 sec 7.2.1 | done | vbng #561: the wait-ctl-conn rows of a tunnel a peer opened. An acceptable SCCCN establishes it with the record written first, one that is not acceptable and an SCCRP or SCCRQ out of sequence are answered with a StopCCN, and a retransmitted SCCRQ is its duplicate; `TestEveryCellOfTheControlConnectionTable`, `TestAWrongChallengeResponseRefusesTheTunnel`, `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-159 | Control connection, established state: a local open request (new call) sends the tunnel-open event to waiting sessions; an admin tunnel close sends StopCCN and cleans up; a received SCCRQ, SCCRP or SCCCN sends StopCCN and cleans up | rfc2661 sec 7.2.1 | done | vbng #560, `tunnel.go`, the established row of 7.2.1: a new call opens on the tunnel, the `clear` action sends a StopCCN and cleans up, an SCCRQ, SCCRP or SCCCN is answered with a StopCCN; `TestEveryCellOfTheControlConnectionTable`, `TestTheClearActionSendsAStopCcnAndEndsEverySession`, `TestClearEndsEverySessionOfTheTunnelThroughTheRoutine` |
| L2TP-160 | Control connection, any state (idle, wait-ctl-reply, wait-ctl-conn, established): a received StopCCN cleans up and returns to idle | rfc2661 sec 7.2.1 | done | vbng #560, `tunnel.go`: a received StopCCN cleans up from every state an originated tunnel can be in, and one that arrives during establishment marks the peer dead; `TestEveryCellOfTheControlConnectionTable`, `TestAStopCcnDuringTheExchangeMovesTheSessionAndMarksThePeerDead`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-161 | In wait-ctl-reply the originator checks whether another connection has been requested from the same peer and, if so, handles the collision (the Tie Breaker rules) | rfc2661 sec 7.2.1 | done | vbng #560, row C8: in wait-ctl-reply a peer's SCCRQ is a collision resolved by 4.4.3's rules, and the loser is discarded silently; `TestAnSccrqCollisionIsResolvedByTheTieBreaker`, `TestAPeersSccrqCollidesWithOurTunnelToIt`, `TestEveryCellOfTheControlConnectionTable` |
| L2TP-162 | When an SCCRP is received it is examined for a compatible version; if the version of the reply is lower than the version sent in the request, the older (lower) version should be used provided it is supported; if the version is earlier and not supported, a StopCCN MUST be sent to the peer and the originator cleans up and terminates the tunnel | rfc2661 sec 7.2.1 | done | an SCCRP with another Protocol Version is answered with a StopCCN, result 5 (`TestAnSccrpWithAnotherVersionIsAnsweredWithAStopCcn`, `TestEveryCellOfTheControlConnectionTable`); the candidate fails and the next is tried, tests/47-l2tp-radius "A Tunnel-Server-Auth-ID Mismatch Is A Failed Tunnel Authentication" on the same path (vbng #562) |
| L2TP-163 | In wait-ctl-conn, upon receipt of the SCCCN the challenge response is checked; the tunnel is either established or torn down if an authorization failure is detected | rfc2661 sec 7.2.1 | done | vbng #561: a responder that challenged in its SCCRP checks the SCCCN's Challenge Response, a match establishing the tunnel and an absent or wrong one ending it with a StopCCN, result 4; `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`, `TestAWrongChallengeResponseRefusesTheTunnel`; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-164 | In the established state, in the event of a local termination the originator MUST send a StopCCN and clean up the tunnel; if it receives a StopCCN it MUST also clean up the tunnel | rfc2661 sec 7.2.1 | done | vbng #560, the `clear` action of `actions.go` sends one StopCCN, result 1, ends every session through the routine and cleans the tunnel up after the retention; `TestTheClearActionSendsAStopCcnAndEndsEverySession`, `TestClearEndsEverySessionOfTheTunnelThroughTheRoutine`, `TestEveryCellOfTheControlConnectionTable` |
| L2TP-165 | Both the LNS and LAC should be implemented such that messages related to multiple calls are not serialized and blocked | rfc2661 sec 7.3 | done | vbng #560, one goroutine per tunnel takes every message, timer and request as an item on one queue, so a call that waits blocks no other call's messages; `TestACallThatWaitsDoesNotBlockAnotherOnTheSameTunnel`, `TestTheGoroutineHandlesItemsAndTimersInOrder`; tests/45-l2tp-lac "A Second Session Joins The Same Tunnel" |
| L2TP-166 | An ICRQ is generated by the LAC when an incoming call is detected; the LAC selects a Session ID and serial number and indicates the call bearer type; Calling Number, Called Number and Subaddress may be included if they are available | rfc2661 sec 7.4 | done | vbng #561, both roles: a LAC's ICRQ carries a session id and a serial number of the CP's, Bearer Type with neither bit and the numbers its formats give, and an LNS reads what a peer's carried into the session's evidence; `TestIcrqCarriesTheSessionIdTheSerialNumberAndTheNumbers`, `TestCallSerialNumbersOnlyRiseAcrossTunnelsAndRestarts`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-167 | Modems should always indicate analog call type; ISDN calls should indicate digital when unrestricted digital service or rate adaption is used and analog if digital modems are involved | rfc2661 sec 7.4 | n/a | no circuit-switched bearer behind PPPoE or an IP LNS |
| L2TP-168 | The LNS may choose not to accept the call if no resources are available to handle more sessions, the dialed, dialing or subaddress fields do not correspond to an authorized user, or the bearer service is not authorized or supported; if it accepts it responds with an ICRP | rfc2661 sec 7.4 | done | vbng #561: an LNS answers an ICRQ with an ICRP, or with a CDN, result 4, at the tunnel profile's session limit; the numbers refuse no call (reading 24) and there is no bearer service to authorize; `TestAnIcrqOverTheSessionLimitIsAnsweredWithACdn`, `TestEveryCellOfTheLnsIncomingCallTable`, `TestAnLnsKeepsTheCallsNumbersAsEvidence` |
| L2TP-169 | If the call terminated before the LNS could accept it, a CDN is sent by the LAC to indicate this condition; when the client hangs up the LAC sends a CDN; if the LNS wishes to clear a call it sends a CDN and cleans up its session | rfc2661 sec 7.4 | done | vbng #561, both roles: a LAC sends the CDN when the access side ends, before or after the LNS accepted, and an LNS sends it from `Ending` and for a session that ends before it is installed, the entity it applied deleted with the call; `TestReleaseSendsACdn`, `TestEndingSendsACdn`, `TestAPeersCallEndedFromOurSideIsClearedWithACdn`, `TestAClientsTerminateRequestEndsTheLnsSessionWithACdn`; tests/45-l2tp-lac "The Subscriber's PADT Ends The L2TP Session With A CDN"; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-170 | LAC incoming call, idle state: bearer ring or ready to indicate incoming connection initiates the local tunnel open and enters wait-tunnel; a received ICCN, ICRP or CDN cleans up | rfc2661 sec 7.4.1 | done | vbng #560, `call.go`, the idle row of 7.4.1: the handoff's `Open` is the incoming call and finds or opens the tunnel (rows A1 and A2); `TestEveryCellOfTheLacIncomingCallTable`, `TestOpenFindsOrOpensTheTunnelAndRunsTheCall`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-171 | LAC incoming call, wait-tunnel state: a bearer line drop or local close request cleans up; the tunnel-open event sends ICRQ and enters wait-reply | rfc2661 sec 7.4.1 | done | vbng #560, `call.go`, the wait-tunnel row of 7.4.1: the tunnel-open event sends the ICRQ, and a session that ends from the access side first leaves the queue with nothing sent (rows A3 and A4); `TestEveryCellOfTheLacIncomingCallTable`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-172 | LAC incoming call, wait-reply state: an acceptable ICRP sends ICCN and enters established; an ICRP that is not acceptable sends CDN and cleans up; a received ICRQ sends CDN and cleans up; a received CDN or ICCN cleans up; a local close request or bearer line drop sends CDN and cleans up | rfc2661 sec 7.4.1 | done | vbng #560, `call.go`, the wait-reply row of 7.4.1 (rows A5 to A9): an acceptable ICRP sends the ICCN, a CDN moves the session on, a message out of sequence ends that call only with a CDN, `Release` sends a CDN; `TestEveryCellOfTheLacIncomingCallTable`, `TestACallMessageOutOfSequenceEndsTheCallOnly`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-173 | LAC incoming call, established state: a received CDN cleans up, disconnecting the call; a received ICRQ, ICRP or ICCN sends CDN and cleans up; a bearer line drop or local close request sends CDN and cleans up | rfc2661 sec 7.4.1 | done | vbng #560, `call.go`, the established row of 7.4.1 (rows A10 to A12): a received CDN cleans up and ends the PPPoE session, a message out of sequence is answered with a CDN, `Release` sends a CDN; `TestEveryCellOfTheLacIncomingCallTable`, `TestACdnFromTheLnsEndsTheSessionAndIsNotAnswered`, `TestReleaseSendsACdn`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause", "The Subscriber's PADT Ends The L2TP Session With A CDN" |
| L2TP-174 | LNS incoming call, idle state: an acceptable ICRQ sends ICRP and enters wait-connect; an ICRQ that is not acceptable sends CDN and cleans up, remaining idle; a received ICRP sends CDN and cleans up; a received ICCN cleans up | rfc2661 sec 7.4.2 | done | vbng #561: the idle rows of 7.4.2. An acceptable ICRQ is answered with an ICRP after its record; one that is not acceptable with a CDN (the session limit, a malformed AVP, a tunnel not established, no frontend, an Assigned Session ID in use); an ICRP or an ICCN for no call with a CDN, the ICCN's past the RFC's silent clean up (ADR 0070 point 7); `TestEveryCellOfTheLnsIncomingCallTable`, `TestAnIcrqOverTheSessionLimitIsAnsweredWithACdn`, `TestAnIcrqThatAssignsASessionIdAnotherCallHasIsRefused`, `TestAnIcrqIsRefusedWhenNoFrontendServesTheGroup`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-175 | LNS incoming call, wait-connect state: an acceptable ICCN prepares for data and enters established; an ICCN that is not acceptable sends CDN and cleans up; a received ICRQ or ICRP sends CDN and cleans up; a local close request sends CDN and cleans up | rfc2661 sec 7.4.2 | done | vbng #561 (ADR 0087 points 1 and 13): the wait-connect rows. An acceptable ICCN applies the L2tpSession to every member and then starts the PPP link; one that is not acceptable, and an ICRQ or ICRP that names the call, are answered with a CDN. A call has no owner before its ICCN, so the one local close of a call in wait-connect is the stall rule, a CDN, result 4, and a clean up one cycle after the peer acknowledged our ICRP; `TestEveryCellOfTheLnsIncomingCallTable`, `TestTheSessionIsPlacedBeforeTheCallIsReported`, `TestSequencingRequiredWithoutTheCapabilityIsAnsweredWithACdn`, `TestAPeersCallWhoseIcrpIsAcknowledgedAndNeverAnsweredIsClearedWithACdn`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-176 | LNS incoming call, established state: a received ICRQ, ICRP or ICCN sends CDN and cleans up; a local close request sends CDN and cleans up | rfc2661 sec 7.4.2 | done | vbng #561: the established rows. An ICRQ, ICRP or ICCN that names an established call ends that call alone with a CDN, and the local close is the frontend's `Ending`, or its own end of a session not yet installed, with the CDN of the terminate cause; `TestEveryCellOfTheLnsIncomingCallTable`, `TestEndingSendsACdn`, `TestAPeersCallEndedFromOurSideIsClearedWithACdn`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel", "The Offloaded Echo Is Answered And Its Failure Ends The Session" |
| L2TP-177 | LNS incoming call, any state (idle, wait-connect, established): a received CDN cleans up and returns to idle; clean up follows on both sides regardless of the initiator | rfc2661 sec 7.4.2 | done | vbng #561: a CDN received in any state cleans up with no CDN in answer; for an established call the session ends through the one teardown routine and its entity is deleted; `TestEveryCellOfTheLnsIncomingCallTable`, `TestACdnFromTheLacEndsTheLnsSessionWithAStop`, `TestTheFrontendIsToldOfAPeersCallsAndEndsThem`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-178 | The LAC MUST respond to the OCRQ with an OCRP once it determines that the proper facilities exist to place the call and the call is administratively authorized; once the outbound call is connected the LAC sends an OCCN indicating the final result of the call attempt | rfc2661 sec 7.5 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-179 | LAC outgoing call states: idle (acceptable OCRQ sends OCRP and opens the bearer, entering wait-cs-answer; OCRQ not acceptable sends CDN; received OCRP sends CDN; received OCCN or CDN cleans up), wait-cs-answer (bearer answer with framing detected sends OCCN and enters established; bearer failure sends CDN; received OCRQ, OCRP or OCCN sends CDN), established (received OCRQ, OCRP or OCCN sends CDN; bearer line drop or local close request sends CDN), and a received CDN in wait-cs-answer or established cleans up | rfc2661 sec 7.5.1 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-180 | In the LAC outgoing established state, if a CDN is received the telco call MUST be released via appropriate mechanisms and the session cleaned up; if the call is disconnected by the client or the called interface, a CDN MUST be sent to the LNS | rfc2661 sec 7.5.1 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-181 | LNS outgoing call states: idle (local open request initiates the local tunnel-open and enters wait-tunnel; received OCCN, OCRP or CDN cleans up), wait-tunnel (tunnel-open sends OCRQ and enters wait-reply; local close request cleans up), wait-reply (acceptable OCRP enters wait-connect; OCRP not acceptable sends CDN; received OCCN or OCRQ sends CDN), wait-connect (received OCCN enters established; received OCRQ or OCRP sends CDN), established (received OCRQ, OCRP or OCCN sends CDN), a received CDN in any state cleans up, and a local close request in wait-reply, wait-connect or established sends CDN and cleans up | rfc2661 sec 7.5.2 | n/a | no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN (Options, what follows from D1 to D10) |
| L2TP-182 | The sender of a StopCCN should wait a finite period of time for the acknowledgment of this message before releasing the control information associated with the tunnel; the recipient should send an acknowledgment of the Notification and then release the associated control information | rfc2661 sec 7.6 | done | vbng #560, `tunnel.go` keeps a stopped tunnel's state for one retransmission cycle and `record.go` deletes the record, the entity and the id's hold after it; `TestTheTunnelRecordIsDeletedAfterTheCycleThatFollowsAStopCcn`, `TestAStopCcnIsAcknowledgedAndItsRetransmissionsAcceptedForOneCycle` |
| L2TP-183 | L2TP uses the registered UDP port 1701; the entire L2TP packet, including payload and L2TP header, is sent within a UDP datagram; the initiator of a tunnel picks an available source UDP port (which may or may not be 1701) and sends to the destination address at port 1701 | rfc2661 sec 8.1 | done | vbng #564 with #558: bng_l2tp sends from port 1701 to the peer's port as initiator and responder; perf l2tp-baseline byte check (UDP source port 1701, the whole L2TP packet in the datagram); tests/48-l2tp-switchover "Our LAC Opens The Tunnel From The Group's Local Address" (our tunnel to bngblaster's LNS, port 1701 at both ends in the CP's state and on both members) |
| L2TP-184 | The recipient picks a free port on its own system (which may or may not be 1701) and sends its reply to the initiator's UDP port and address, setting its own source port to the free port it found; an initiator therefore accepts a reply whose source port is not 1701 | rfc2661 sec 8.1 | done | vbng #560 with vbng-vpp #53 (ADR 0084 point 9): a held tunnel's control punt carries its sender (shm version 4), the driver puts the port on the arrival, `tunnel.go` learns it from the SCCRP and `L2tpTunnel.peer_port` changes in place; `TestAnSccrpFromAnotherSourcePortIsAcceptedAndThePortLearned`, `TestAHeldTunnelsArrivalCarriesTheSendersPort` and `TestL2tpPeerPortChangesInPlace` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" (the learned port in state and in VPP, 1701: no oracle on the rig answers from another) |
| L2TP-185 | Once the source and destination ports and addresses are established, they MUST remain static for the life of the tunnel | rfc2661 sec 8.1 | done | vbng #564: the local address is the group's, owned by every member (ADR 0069 point 2), and the peer's address and port are on the entity every member holds; `TestL2tpTunnelIsOneUpsert`, `TestL2tpPeerPortChangesInPlace`; tests/48-l2tp-switchover "The LAC Group Switches Over With bngblaster's Tunnel Established", "The LAC Group Switches Back To up1 With bngblaster's Tunnel Established", "The LNS Group Switches Over With xl2tpd's Call Up", "Both Groups Switch Over In One Commit With Every Flow Running" (the same ids, addresses and ports at both ends after each move and after the takeover) |
| L2TP-186 | Implementors should consider the potential implication for NAT traversal before choosing an arbitrary source port for the reply | rfc2661 sec 8.1 | done | vbng #564 with #558: no arbitrary reply port is chosen, every datagram leaves from 1701 to the port the peer used; perf l2tp-baseline byte check; tests/48-l2tp-switchover "Our LAC Opens The Tunnel From The Group's Local Address" |
| L2TP-187 | The default for any L2TP implementation is that UDP checksums MUST be enabled for both control and data messages; an implementation MAY provide an option to disable UDP checksums for data messages; it is recommended that UDP checksums always be enabled on control packets | rfc2661 sec 8.1 | done | vbng-vpp #51, `bng-l2tp-cp-encap` checksums every control message, the data nodes follow the tunnel's flag on IPv4; perf l2tp-baseline byte checks of the data checksum off, in the node and by the port, and "control is always checksummed (rfc2661 8.1)" |
| L2TP-188 | An L2TP implementation running on a system which does not support L2F MUST silently discard all L2F packets (port 1701, Version field 1) | rfc2661 sec 8.1 | done | vbng #561: bng_l2tp's input drops and counts a packet whose Ver is 1 before any lookup and answers nothing, and `header.go` refuses the same; `TestAMalformedControlHeaderIsDiscardedAndCounted` (the case "L2F, Ver 1 (8.1)"); tests/46-l2tp-lns "A Packet With Another Version Is Dropped And Counted" (Ver 1 and Ver 3 from a tunnel group's peer) |
| L2TP-189 | Where the combination of the packet loss rate with the statistical exposure of VJ compression without sequence numbers or PPP reliable delivery is unacceptable, TCP header compression SHOULD NOT be used; care should be taken with loss-sensitive protocols such as compression and encryption protocols that employ history | rfc2661 sec 8.1 | done | vbng #561: the PPP engine rejects IP-Compression-Protocol on every transport, an LNS session's link included (reading 14), and negotiates no compression or encryption protocol; `TestIpcpRejectsCompressionAndDeprecatedOptions` (internal/cp/ppp); tests/46-l2tp-lns "IPCP And IPv6CP Complete Against pppd" (pppd asks for Van Jacobson compression and is rejected) |
| L2TP-190 | When operating in IP environments, L2TP MUST offer the UDP encapsulation described in 8.1 as its default configuration for IP operation | rfc2661 sec 8.2 | done | vbng #564: UDP is the only encapsulation (ADR 0079 point 1); perf l2tp-baseline byte check; tests/48-l2tp-switchover "Our LAC Opens The Tunnel From The Group's Local Address" and "The IPv6 Underlay Carries A Computed UDP Checksum" |
| L2TP-191 | The Assigned Tunnel ID and Assigned Session ID SHOULD be selected in an unpredictable manner rather than sequentially or otherwise | rfc2661 sec 9.1 | done | vbng #560, tunnel ids and session ids start at a random value, are never zero, and a released id is held out of use for one retransmission cycle; `TestAssignedIdsAreRandomAndNeverZero`, `TestAReleasedIdIsQuarantined`, `TestAllocatedIdsAreRandomNonZeroAndQuarantined` |
| L2TP-192 | If the LNS chooses to implement proxy authentication, it MUST be able to be configured off, requiring a new round of PPP authentication initiated by the LNS (which may or may not include a new round of LCP negotiation) | rfc2661 sec 9.5 | done | vbng #564 with #561: the l2tp profile's `proxy-authentication` and `proxy-lcp` at RENEGOTIATE; `TestRenegotiateRunsItsOwnAuthenticationAtTheLns`, `TestAdoptOfAuthenticationWithoutAdoptOfLcpIsRefused`; tests/48-l2tp-switchover "With Proxy Renegotiated Our LNS Runs LCP And CHAP Itself" (pppd through our LAC answers a second LCP negotiation and a second CHAP challenge, from the LNS under its own name) |
| L2TP-193 | Recommended slow start and congestion avoidance: CWND starts at one packet and SSTHRESH at the advertised receive window; in slow start (CWND below SSTHRESH) CWND grows by one packet for each ACK (explicit ZLB or piggybacked); in congestion avoidance it grows by 1/CWND for every new ACK; on a retransmission one half of CWND is saved in SSTHRESH, CWND is set to one and slow start is reentered; CWND is never allowed to exceed the advertised Receive Window Size | rfc2661 App A | done | vbng #560, `channel.go`: CWND from one and SSTHRESH from the peer's window, the growth per acknowledgement of each phase, the halving on a retransmission, CWND never over the peer's window; `TestSlowStartAndCongestionAvoidanceFollowAppendixA`, `TestThePeersReceiveWindowIsNeverExceeded`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-194 | A ZLB ACK carries the sender's current Ns (the value its next non-ZLB message will carry) and its current Nr; a duplicate of a message already seen is discarded and answered with a ZLB, and the unacknowledged reply is retransmitted on the sender's own timer with its original Ns | rfc2661 App B.1, B.2 | done | vbng #560, `channel.go`: a ZLB carries the current Ns and Nr, and our unacknowledged message is retransmitted on its own timer with its original Ns; `TestAZlbCarriesTheCurrentNsAndNr`, `TestADuplicateIsDiscardedAndAcknowledged`, `TestARetransmissionKeepsItsNsAndCarriesTheCurrentNr`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-DC-1 | The PPP Disconnect Cause Code AVP MAY be used by an L2TP host to provide PPP-specific disconnect information to its peer; it should be used in conjunction with, and not as a replacement for, the L2TP Result and Error Code AVPs | rfc3145 sec 1 | open | - |
| L2TP-DC-2 | The PPP Disconnect Cause Code AVP should not have any effect on either the functioning of the tunnel or the functioning of the PPP session; it is for informational and logging purposes only | rfc3145 sec 1 | open | - |
| L2TP-DC-3 | The AVP is valid in the CDN message only, and it MUST NOT be marked Mandatory (the M bit MUST be 0); the H bit MAY be 1 if the attribute is hidden | rfc3145 sec 2 | open | - |
| L2TP-DC-4 | The AVP is encoded with Vendor ID 0 and Attribute Type 46: a 2 octet Disconnect Code, a 2 octet Control Protocol Number, a 1 octet Direction and an optional Message; the Length of the entire attribute MUST be at least 11; if the length is more than 11 octets, the additional octets MUST contain a descriptive text in UTF-8 format that can be displayed to the user or in a log file | rfc3145 sec 2 | open | - |
| L2TP-DC-5 | The Control Protocol Number is the PPP Control Protocol number of the primary protocol known to have caused the error, if any; it may be 0 unless the Disconnect Code's description says otherwise | rfc3145 sec 2 | open | - |
| L2TP-DC-6 | Direction is 0 global error, 1 at peer, 2 at local, 3 to 255 reserved; it SHOULD be 0 unless documented otherwise in the description of the specific Disconnect Code | rfc3145 sec 2, 3 | open | - |
| L2TP-DC-7 | Global error codes are 0 no information available, 1 administrative disconnect, 2 LCP renegotiation at LNS disabled and the LAC did not send the proxy LCP information the LNS expects, 3 normal disconnection with LCP Terminate-Request sent (Direction 1 sent by peer, 2 sent by local), 4 compulsory encryption required by a PPP peer was refused by the other (Direction 1 required by local and refused by peer, 2 required by peer and refused by local); the Control Protocol Number for these errors MUST be set to 0 | rfc3145 sec 3.1 | open | - |
| L2TP-DC-8 | LCP error codes are 5 FSM Timeout (PPP event TO-), 6 no recognizable LCP packets were received, 7 Magic Number error with the link possibly looped back, 8 Echo Request timeout, 9 unexpected Endpoint-Discriminator for an existing MP bundle, 10 unexpected MRRU for an existing MP bundle, 11 unexpected Short-Sequence-Number option for an existing MP bundle, 12 compulsory call-back required by a PPP peer was refused by the other (Direction 1 or 2); the Control Protocol Number for these errors MUST be set to C021 hexadecimal (LCP) | rfc3145 sec 3.2 | open | - |
| L2TP-DC-9 | Authentication error codes are 13 FSM Timeout, 14 unexpected authenticated name for an existing MP bundle, 15 authentication protocol unacceptable (Direction 1 all local authentication protocols rejected by the peer, 2 all protocols requested by the peer unacceptable or unimplemented locally), 16 authentication failed (Direction 1 authentication of peer identity by local system, 2 authentication of local identity by peer system); the Control Protocol Number MUST correspond to the PPP Control Protocol number of the authentication protocol in use | rfc3145 sec 3.3 | open | - |
| L2TP-DC-10 | NCP error codes are 17 FSM Timeout, 18 no NCPs available or none went to Opened (Control Protocol Number may be zero only if neither peer has enabled NCPs), 19 failed to converge on acceptable addresses (Direction 1 too many Configure-Naks received from peer, 2 too many sent to peer), 20 user not permitted to use any addresses (Direction 1 local link address not acceptable to peer, 2 remote link address not acceptable to local system); the Control Protocol Number SHOULD correspond to the PPP NCP number in use | rfc3145 sec 3.4 | open | - |
| L2TP-DC-11 | Where multiple network protocols are in use, multiple copies of this AVP MAY be given to indicate failure reasons for each NCP; otherwise, if only one copy is given, the Control Protocol Number SHOULD correspond to the last (most recent) failing NCP; a receiver accepts more than one copy in a CDN | rfc3145 sec 3.4 | open | - |
| L2TP-DC-12 | The AVP MAY be sent by either the LNS or LAC | rfc3145 sec 4 | open | - |
| L2TP-DC-13 | Implementations MAY accept AVPs with Vendor ID 43 (3Com) and vendor-specific Attribute Type 46 as equivalent to this AVP, but SHOULD NOT transmit an AVP using these values | rfc3145 sec 4 | open | - |
| L2TP-DC-14 | It is inappropriate to provide distinguishing information that would inform the peer that a given authentication name is correct but the password or secret is incorrect | rfc3145 sec 5 | open | - |
| L2TP-LCP-1 | If the LCP Want Options and LCP Allow Options AVPs are supported by the LNS, they should override any suggestions for LCP options implied by the Bearer Type or Framing Type AVPs | rfc3437 sec 2 | open | - |
| L2TP-LCP-2 | These AVPs may coexist with the Proxy LCP and Proxy Authentication AVPs; if Proxy AVPs are received, the LNS may choose to accept these parameters, or renegotiate LCP with the options suggested by the rfc3437 AVPs | rfc3437 sec 2 | open | - |
| L2TP-LCP-3 | If the LAC wishes to force negotiation of LCP by the LNS, it should simply omit all Proxy AVPs during call initialization | rfc3437 sec 2 | open | - |
| L2TP-LCP-4 | By default the rfc3437 AVPs are not mandatory (M bit zero); an implementation MAY set the M bit to 1 to force the peer to discontinue the session if it does not support the AVP; this is NOT recommended unless it is known that operating without these extensions is completely unacceptable | rfc3437 sec 2 | open | - |
| L2TP-LCP-5 | If the AVPs of sections 2.1 and 2.2 are sent to the LNS, the LAC MUST be prepared to accept the AVPs defined in section 2.3 (LNS Last Sent and LNS Last Received LCP Confreq in an SLI) | rfc3437 sec 2 | open | - |
| L2TP-LCP-6 | LCP Want Options AVP (type 49, Vendor ID 0, in ICCN and OCCN, LAC to LNS): the value is identical to the information field of a PPP LCP Configure-Request packet; MAY be hidden; the M bit SHOULD be 1 if the sender does not wish to establish a connection to a peer which does not understand this extension, otherwise it MUST be 0; Length 6 plus the Configure-Request; the AVP SHOULD be present in ICCN and OCCN | rfc3437 sec 2.1 | open | - |
| L2TP-LCP-7 | The LNS should use the LCP Want Options suggestions when building its initial Configure-Request: for MRU, ACCM, PFC, ACFC and FCS-ALT the LNS SHOULD begin LCP negotiation with the value given; it MAY reduce the MRU if necessary and may add ACCM bits while negotiating | rfc3437 sec 2.1 | open | - |
| L2TP-LCP-8 | LCP Allow Options AVP (type 50, Vendor ID 0, in ICCN and OCCN, LAC to LNS): the value is identical to the information field of a PPP LCP Configure-Request packet and lists the options the LAC will allow the LNS to negotiate; MAY be hidden; the M bit SHOULD be 1 if the sender does not wish to establish a connection to a peer which does not understand this extension, otherwise it MUST be 0; the AVP MAY be present in ICCN and OCCN | rfc3437 sec 2.2 | open | - |
| L2TP-LCP-9 | If an option is not included in LCP Allow Options, the LNS can assume that the LAC does not understand how to perform that option at the link layer (and would thus Configure-Reject it); the information in this AVP should be utilized when building PPP Configure-Ack, Configure-Reject and Configure-Nak messages; a missing ACCM is assumed not applicable to the link type | rfc3437 sec 2.2 | open | - |
| L2TP-LCP-10 | The LNS may accept a reduced MRU, the ACCM bits, PFC and ACFC given in LCP Allow Options; the LNS SHOULD only accept FCS-ALT types listed there (more than one value may be present) | rfc3437 sec 2.2 | open | - |
| L2TP-LCP-11 | When LCP negotiation is completed by the LNS, a Set-Link-Info control message MUST be sent with the LNS Last Sent LCP Confreq (type 51) and LNS Last Received LCP Confreq (type 52) AVPs, of precisely the format of types 27 and 28; these AVPs MUST contain the last sent and last received (with respect to the LNS) LCP packets | rfc3437 sec 2.3 | open | - |
| L2TP-DS-1 | Upon receipt of an SCCRQ containing the Control Connection DS (CCDS) AVP, a tunnel terminator that provides no support for the CCDS AVP MUST ignore the AVP and send an SCCRP without the CCDS AVP; the initiator interprets the absence as the terminator being incapable of supporting CCDS | rfc3308 sec 3 | open | - |
| L2TP-DS-2 | Upon receipt of an SCCRP with no CCDS AVP in response to an SCCRQ that contained one, the tunnel initiator sends an SCCCN if it wants to continue, otherwise a StopCCN; that StopCCN MUST contain the Result Code 8, which indicates CCDS AVP value (47) as the reason | rfc3308 sec 3 | open | - |
| L2TP-DS-3 | A tunnel terminator that supports CCDS SHOULD use the Host Name AVP of the SCCRQ to consult its local policy and determine whether the requested PHB code is permitted on this control connection; if it is unwilling or unable to support the requested PHB code it MUST send an SCCRP containing a CCDS AVP indicating the value it is willing to use (the same value signals acceptance, a different value is a counter-offer) | rfc3308 sec 3 | open | - |
| L2TP-DS-4 | A tunnel initiator that receives an SCCRP with a CCDS AVP value other than the one it requested SHOULD check the PHB code against its own policy; if it is unwilling to use the value it MUST send a StopCCN containing the Result Code 8 | rfc3308 sec 3 | open | - |
| L2TP-DS-5 | CCDS AVP: Vendor ID 0, Attribute 47, a 16 bit PHB Code; it MAY be present in SCCRQ and SCCRP; MAY be hidden; optional (M bit not set); the length before hiding MUST be 8 octets | rfc3308 sec 3.1 | open | - |
| L2TP-DS-6 | Upon receipt of an ICRQ or OCRQ containing the Session DS (SDS) AVP, a session terminator that provides no support for the requested PHB code MUST ignore the SDS AVP and send an ICRP or OCRP without the SDS AVP | rfc3308 sec 4 | open | - |
| L2TP-DS-7 | Upon receipt of an ICRP or OCRP with no SDS AVP in response to a request that contained one, the session initiator continues session establishment if it is willing to omit SDS, otherwise it sends a CDN; that CDN MUST contain the Result Code 12, which indicates SDS AVP value (48) as the reason | rfc3308 sec 4 | open | - |
| L2TP-DS-8 | The session initiator MAY use identifiers in the Proxy Authen Name, Calling Number, Called Number and Sub-Address AVPs to let the terminator distinguish sessions for PHB policy; when the Proxy Authen Name AVP is used as a distinguisher it SHOULD be present in the ICRQ or OCRQ; the designated DS identifier(s) used for looking up the PHB code SHOULD be configurable | rfc3308 sec 4 | deferred | ADR 0078 point 10: a SHOULD, a recorded gap; reopened by an operator who needs a session PHB chosen per subscriber by rfc3308 section 4's identifiers |
| L2TP-DS-9 | A session terminator that supports SDS SHOULD use the designated DS identification AVP to consult the local policy; if it is unwilling or unable to support the requested PHB code it MUST either send a CDN containing the Result Code 12 or send an ICRP or OCRP containing an SDS AVP indicating the PHB code it is willing to use; if it supports the PHB code, session establishment MUST continue as defined in rfc2661 | rfc3308 sec 4 | open | - |
| L2TP-DS-10 | A session initiator that receives an ICRP or OCRP with an SDS AVP value other than the one requested MUST send a CDN containing the Result Code 12 if it is unwilling to use the value, and MUST proceed as indicated in rfc2661 if it is willing | rfc3308 sec 4 | open | - |
| L2TP-DS-11 | SDS AVP: Vendor ID 0, Attribute 48, a 16 bit PHB Code; it MAY be present in ICRQ, ICRP, OCRQ and OCRP; MAY be hidden; optional (M bit not set); the length before hiding MUST be 8 octets | rfc3308 sec 4.1 | open | - |
| L2TP-DS-12 | CCDS and SDS are independent: the PHB code signaled in one AVP SHOULD NOT have any implication on the PHB code signaled in the other; implementations MAY implement either or both and operators MAY enable diffserv on either or both types of connections | rfc3308 sec 5 | open | - |
| L2TP-DS-13 | The PHB code is a left-justified 16 bit field using the PHB encoding of rfc3140; upon successful establishment of a control connection or session employing the DS AVP, both LAC and LNS MUST use their own PHB-to-DSCP mappings of their present DS domains to map the PHB to a DSCP and place it in the DS field of the outer IP header of packets transmitted on the connection | rfc3308 sec 6 | open | - |
| L2TP-DS-14 | Packets arriving on a control connection or session need not be marked with the DSCP value used by the tunnel ingress node (boundary nodes may rewrite it), so the received outer DSCP is never validated against the negotiated PHB | rfc3308 sec 9 | open | - |
| L2TP-DS-15 | Result Code 8 (StopCCN: disconnecting control connection due to mismatching CCDS value) and Result Code 12 (CDN: disconnecting call due to mismatching SDS value) are assigned and are recognised on receipt | rfc3308 sec 10 | open | - |
| L2TP-AL-1 | When the LAC has received Access Line information and has determined that the session will be established with an LNS, it forwards the information in the Access Line AVPs of the ICRQ; the LAC only forwards the Access Line Information AVPs that have populated values | rfc5515 sec 3 | open | - |
| L2TP-AL-2 | When the LAC has not received any Access Line information from any of the methods, as default behavior it SHOULD establish the L2TP session without waiting for the Access Line information; in this case the LAC MUST NOT send any of the Access Line AVPs to the LNS; the LAC MAY, as local policy, wait for the information | rfc5515 sec 3 | open | - |
| L2TP-AL-3 | The LAC MUST be able to limit and/or filter which Access Line AVPs, if any, are sent to the LNS | rfc5515 sec 3 | open | - |
| L2TP-AL-4 | When the LAC may receive Access Line information from multiple sources, local policy SHOULD determine which source(s) the LAC will accept; the LAC SHOULD default to accepting ANCP-sourced parameters | rfc5515 sec 3 | deferred | ADR 0078 point 2: there is no ANCP, a recorded gap; reopened with ANCP (ADR 0060 point 13) |
| L2TP-AL-5 | If the LAC is configured to accept ANCP-sourced parameters and supports providing speed updates during the life of a session, it MUST send the Connect Speed Update Enable AVP in the ICRQ | rfc5515 sec 3 | open | - |
| L2TP-AL-6 | If the LAC is configured to only accept PPPoE vendor-specific tags, it MUST NOT send the Connect Speed Update Enable AVP in the ICRQ, since the connection speed is only sent during PPPoE discovery and no further updates will occur | rfc5515 sec 3 | open | - |
| L2TP-AL-7 | If the Access Line information changes while the session is maintained, connection speed updates MAY be sent from the LAC to the LNS in a CSUN; the same local policy SHOULD equally apply to the initial connect speeds (Tx and Rx Connect Speed, types 24 and 38) and to the connect speed updates; the CSUN MAY be sent periodically and may include more than one Connect Speed Update AVP | rfc5515 sec 4 | open | - |
| L2TP-AL-8 | During failover recovery and resynchronization the LNS MAY issue a CSURQ containing one or more Session IDs; in response the LAC MUST issue a CSUN containing a Connect Speed Update AVP for each of the Session IDs requested | rfc5515 sec 4 | open | - |
| L2TP-AL-9 | In the CSUN response to a CSURQ the LAC MUST NOT respond to unknown sessions, or to known sessions for which it did not issue a Connect Speed Update Enable AVP in the prior ICRQ | rfc5515 sec 4, 4.2 | open | - |
| L2TP-AL-10 | CSUN is Message Type 28 and CSURQ is Message Type 29, with the IETF Vendor ID 0 in the Message Type AVP; the M bit within the Message Type AVP SHOULD be clear for both, so that an endpoint that does not know the message type keeps the control connection | rfc5515 sec 4, 8.1 | open | - |
| L2TP-AL-11 | CSUN, sent by the LAC to the LNS, MUST contain Message Type and Connect Speed Update (more than one may be present); the LNS SHOULD be able to update its connection speed on an active session; the LAC MUST NOT include a Connect Speed Update AVP for a session for which it did not send a Connect Speed Update Enable AVP in the prior ICRQ | rfc5515 sec 4.1 | open | - |
| L2TP-AL-12 | CSURQ, sent by the LNS to the LAC, MUST contain Message Type and Connect Speed Update (more than one may be present); it MAY be issued at any time during the life of the tunnel and MUST only be issued for sessions on which the LNS has already received a Connect Speed Update Enable AVP in the prior ICRQ; the Current Tx Connect Speed and Current Rx Connect Speed fields MUST be set to 0 in the CSURQ | rfc5515 sec 4.2 | n/a | ADR 0078 point 4: a MAY not taken; the LNS sends no CSURQ, whose use the RFC gives is failover resynchronisation (deferred with rfc4951, ADR 0070 point 9) |
| L2TP-AL-13 | The M bit for all the Access Line AVPs SHOULD be set to 0; it MAY be set to 1 to prevent the establishment of the session if the peer LNS does not support the extensions; all the AVPs MAY be hidden; the Length before hiding is 6 plus the length of the Attribute Value; the Vendor ID is the ADSL Forum's, decimal 3561; all MAY be present in the ICRQ | rfc5515 sec 5 | open | - |
| L2TP-AL-14 | The Data-Rate AVPs (5.3 to 5.12) carry 64 bit values in bits per second; whenever a speed value fits within 32 bits, the upper 32 bits MUST be transmitted as 0s | rfc5515 sec 5 | open | - |
| L2TP-AL-15 | Agent-Circuit-Id AVP (type 1): the value MUST be greater than 1 octet and not greater than 63 octets, a UTF-8 text string; the LAC MUST treat the string as an opaque value and MUST NOT manipulate or enforce the format of the string | rfc5515 sec 5.1 | open | - |
| L2TP-AL-16 | Agent-Remote-Id AVP (type 2): the value MUST be greater than 1 octet and not greater than 63 octets, a UTF-8 text string; the LAC MUST treat the string as an opaque value and MUST NOT manipulate or enforce its format | rfc5515 sec 5.2 | open | - |
| L2TP-AL-17 | The data rate AVPs are 8 octet unsigned integers in bits per second, Length 14: Actual-Data-Rate-Upstream (129), Actual-Data-Rate-Downstream (130), Minimum-Data-Rate-Upstream (131), Minimum-Data-Rate-Downstream (132), Attainable-Data-Rate-Upstream (133), Attainable-Data-Rate-Downstream (134), Maximum-Data-Rate-Upstream (135), Maximum-Data-Rate-Downstream (136), Minimum-Data-Rate-Upstream-Low-Power (137), Minimum-Data-Rate-Downstream-Low-Power (138) | rfc5515 sec 5.3 to 5.12 | open | - |
| L2TP-AL-18 | The interleaving delay AVPs are 4 octet unsigned integers in milliseconds, Length 10: Maximum-Interleaving-Delay-Upstream (139), Actual-Interleaving-Delay-Upstream (140), Maximum-Interleaving-Delay-Downstream (141), Actual-Interleaving-Delay-Downstream (142) | rfc5515 sec 5.13 to 5.16 | open | - |
| L2TP-AL-19 | Access-Loop-Encapsulation AVP (type 144), Length 9: three 1 octet sub-fields, Data Link (0x00 ATM AAL5, 0x01 Ethernet), Encaps 1 (0x00 NA, 0x01 Untagged Ethernet, 0x02 Single-Tagged Ethernet) and Encaps 2 (0x00 NA, 0x01 PPPoA LLC, 0x02 PPPoA Null, 0x03 IPoA LLC, 0x04 IPoA Null, 0x05 to 0x08 Ethernet over AAL5 LLC or Null, with or without FCS) | rfc5515 sec 5.17 | open | - |
| L2TP-AL-20 | ANCP Access Line Type AVP (type 145), Length 10: a 1 octet Transmission System (0x01 ADSL1, 0x02 ADSL2, 0x03 ADSL2+, 0x04 VDSL1, 0x05 VDSL2, 0x06 SDSL, 0x07 UNKNOWN) followed by a 3 octet reserved field that MUST be zero | rfc5515 sec 5.18 | open | - |
| L2TP-AL-21 | IWF-Session AVP (type 254), Length 10: a 4 octet value, 0x00 IWF not performed, 0x01 IWF performed | rfc5515 sec 5.19 | open | - |
| L2TP-AL-22 | The Connect Speed Update and Connect Speed Update Enable AVPs use the IETF Vendor ID 0; their M bit SHOULD be set to 0 and MAY be set to 1 to prevent the establishment of, or tear down, the session if the peer does not support them | rfc5515 sec 6 | open | - |
| L2TP-AL-23 | Connect Speed Update AVP (type 97, in CSUN and CSURQ), for L2TPv2: a 2 octet Reserved field, a 2 octet Remote Session Id (the identifier assigned to this session by the peer), a 4 octet Current Tx Connect Speed (LAC to remote system) and a 4 octet Current Rx Connect Speed (remote system to LAC), both in bits per second from the perspective of the LAC; Length 18 | rfc5515 sec 6.1 | open | - |
| L2TP-AL-24 | Connect Speed Update Enable AVP (type 98, in ICRQ): a boolean AVP of Length 6; its presence indicates that the LAC MAY send speed updates using CSUN during the life of the session, and the LNS SHOULD query for the current connection speed via the CSURQ during failover synchronization; in its absence the LNS MUST NOT query for the current connection speed via the CSURQ during failover synchronization | rfc5515 sec 6.2 | open | - |
| L2TP-AL-25 | The Access Line information obtained from the Access Node (PPPoE vendor-specific tags, DHCP relay options, ANCP) is required to be mapped into the Access Line AVPs of Table 1; the identifiers inserted by the Access Node are unconditionally trusted and the LAC performs no validity check before forwarding them | rfc5515 sec 7, 9 | open | - |
| L2TP-FO-1 | The active and remote endpoints exchange the Failover Capability AVP in SCCRQ and SCCRP during normal control connection establishment; the remote endpoint does not initiate the failover protocol, it waits for a failure indication from the recovery endpoint | rfc4951 sec 2, 3.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-2 | The Failover Recovery Procedure is performed only if there was a control channel failure; the recovery endpoint establishes one new control connection (the recovery tunnel) for every old tunnel it wishes to recover, following the rfc2661 establishment procedures (MUST) and using the same L2TP version as the old tunnel (MUST) | rfc4951 sec 3.2, 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-3 | The SCCRQ for a recovery tunnel MUST include the Tunnel Recovery AVP to identify the old tunnel being recovered; the recovery tunnel MUST NOT include the Failover Capability AVP in its SCCRQ or SCCRP | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-4 | An endpoint SHOULD NOT send any message other than SCCRQ, SCCRP, SCCCN, StopCCN, HELLO and ZLB on the recovery tunnel | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-5 | An endpoint MUST NOT use any old Tunnel ID for the recovery tunnel; the old tunnels MUST be valid until the recovery process concludes | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-6 | An endpoint MUST use the Tie Breaker AVP in the setup of the recovery tunnel so that only a single recovery tunnel is established for an old tunnel when both endpoints fail over simultaneously; the endpoint that loses the tie should reset the Ns and Nr values as if it were a remote endpoint | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-7 | A Tie Breaker AVP used in a non recovery tunnel MUST act only within non recovery tunnels: losing a tie against a non recovery tunnel MUST NOT result in termination of any recovery tunnel | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-8 | A tie breaker received in a recovery tunnel MUST be applied only to tunnels that are recovery tunnels and are associated with the same tunnel to be recovered; it MUST NOT impact the operation of non-recovery tunnels or of recovery tunnels associated with other old tunnels | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-9 | Upon an SCCRQ with a Tunnel Recovery AVP, an endpoint validates the Recover Tunnel ID and the Recover Remote Tunnel ID and responds with an SCCRP; it MUST terminate the recovery tunnel if either ID is unknown, if the active or remote endpoint had not indicated before the failover that it was failover capable, or if the L2TP version of the recovery tunnel differs from that of the old tunnel | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-10 | If the remote endpoint accepts the recovery SCCRQ, it SHOULD include the Suggested Control Sequence AVP in the SCCRP | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-11 | To authenticate a peer during recovery tunnel establishment, an endpoint MUST follow rfc2661 sec 5.1.1 and MUST use the same secret that was used to authenticate the old tunnel; not being able to authenticate could be a reason to terminate the recovery tunnel | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-12 | If for any reason the recovery endpoint could not establish the recovery tunnel, it MUST silently clear the old tunnel and the sessions within, concluding that the recovery process has failed | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-13 | Any control packet received on the recovered tunnel before control channel reset MUST be silently discarded | rfc4951 sec 3.2.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-14 | Control channel reset: an endpoint SHOULD flush the transmit and receive windows and reset the control channel Ns and Nr on the recovered tunnel; the recovery endpoint resets upon a valid SCCRP on the recovery tunnel, the remote endpoint upon a valid SCCCN; either endpoint can tear down the recovery tunnel after the reset is complete | rfc4951 sec 3.2.2 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-15 | If the recovery endpoint did not receive the Suggested Control Sequence AVP in the SCCRP it MUST reset the Ns and Nr values to zero; if the remote endpoint opted not to send the AVP it MUST reset the Ns and Nr values to zero | rfc4951 sec 3.2.2 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-16 | An endpoint MUST prevent the establishment of new sessions until it has cleared (or marked for clearance) the sessions that were not in an established state | rfc4951 sec 3.2.2 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-17 | Data channel reset applies only to sessions using sequence numbers: the recovery endpoint sets Ns to zero and the remote endpoint continues with the Ns values it was using; if an endpoint receives n out of order but in sequence packets, it MUST set the Nr value based on the Ns value of the incoming packets; the value of n SHOULD be configurable | rfc4951 sec 3.2.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-18 | If one of the endpoints does not exhibit the capability (D bit) to reset the Nr value, data channels using sequence numbers are non recoverable; those sessions SHOULD be torn down by the recovery endpoint by sending a CDN | rfc4951 sec 3.2.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-19 | Step I: for a control channel failure, after the recovery tunnel is established, the sessions that were not in an established state MUST be silently cleared (without sending a CDN) by each endpoint | rfc4951 sec 3.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-20 | Steps II and III: an endpoint that suspects its session state is inconsistent with its peer's sends an FSQ with one Failover Session State AVP per session queried; an FSQ MUST include at least one FSS AVP; an endpoint MAY send another FSQ before getting a response to its previous ones | rfc4951 sec 3.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-21 | Before all sessions are synchronized, if an endpoint receives an ICRQ for a session in an established state, it MUST respond with a CDN whose Assigned Session ID AVP is set to its local Session ID, and clear the session that it considered established | rfc4951 sec 3.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-22 | An endpoint receiving an FSQ MUST include an FSS AVP in the FSR for each FSS AVP in the FSQ (in any order, across one or several FSRs); for each it MUST validate the Remote Session ID and whether it is paired with the Session ID given; if the FSS is not valid (the session does not exist or is paired with a different remote Session ID) the Session ID field of the FSS AVP in the FSR MUST be set to zero; the Remote Session ID in the FSR is always the Session ID received in the FSQ | rfc4951 sec 3.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-23 | When a session is discovered to be paired with a mismatching Session ID, the local session MUST NOT be cleared but marked stale, to be queried later with an FSQ | rfc4951 sec 3.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-24 | An endpoint receiving an FSR MUST, for each FSS AVP, use the Remote Session ID field to identify the local session and silently (without sending a CDN) clear the session if the Session ID in the AVP was zero; otherwise it MUST consider the session established and recovered | rfc4951 sec 3.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-25 | FSQ is Message Type 21 and FSR is Message Type 22 (Vendor ID 0); each MUST contain Message Type and Failover Session State and MAY contain Random Vector; other AVPs MUST NOT be sent in them and SHOULD be ignored on receipt; the M bit on the Message Type AVP of both MUST be set to 0 | rfc4951 sec 4.1, 4.2 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-26 | Failover Capability AVP (type 76): reserved bits, a D bit, a C bit and a 32 bit Recovery Time in milliseconds; MAY be hidden; the M bit MUST be set to 0; when the C bit is not set the D bit MUST be set, and the AVP MUST NOT be sent with both bits cleared; it MUST NOT be included in any control message other than SCCRQ and SCCRP | rfc4951 sec 5.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-27 | The Recovery Time applies only when the C bit is set: it is the time an endpoint asks its peer to wait before assuming the recovery process has failed; the timer starts when the control channel timeout (rfc2661 sec 5.8) is started and is not stopped until the endpoint successfully authenticates its peer during recovery, or a control channel message is acknowledged when there was no failover; zero means no additional time is requested | rfc4951 sec 5.1 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-28 | Tunnel Recovery AVP (type 77), L2TPv2 form: 2 reserved octets, then 2 reserved octets and a 2 octet Recover Tunnel ID (the sender's local Tunnel ID of the old tunnel), then 2 reserved octets and a 2 octet Recover Remote Tunnel ID; it MUST NOT be hidden; the M bit is set to 1; it MUST NOT be included in any control message other than the SCCRQ of a recovery tunnel | rfc4951 sec 5.2 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-29 | Suggested Control Sequence AVP (type 78): 2 reserved octets, a 2 octet Suggested Ns and a 2 octet Suggested Nr; MAY be hidden; the M bit is set to 0; if present in the SCCRP of a recovery tunnel the recovery endpoint MUST set the Ns and Nr of the recovered tunnel to the suggested values; absent, they are set to zero; it MUST NOT be included in any control message other than the SCCRP of a recovery tunnel | rfc4951 sec 5.3 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-30 | Failover Session State AVP (type 79), L2TPv2 form: 2 reserved octets, then 2 reserved octets and a 2 octet Session ID (the sender's local id), then 2 reserved octets and a 2 octet Remote Session ID; MAY be hidden; the M bit is set to 1; it MUST NOT be used in any message other than FSQ and FSR | rfc4951 sec 5.4 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-FO-31 | An endpoint MAY expose as configuration, per control connection, the control channel failover capability (C bit), the data channel failover capability (D bit) and the Recovery Time | rfc4951 sec 6 | deferred | D2: the control channel is journaled; reopened by a peer that advertises the Failover Capability AVP and an operator who needs recovery beyond the journal; no oracle on the rig implements rfc4951 |
| L2TP-RAD-1 | Multiple instances of each tunnel attribute may be included in one RADIUS packet; the attributes to be applied to any given tunnel SHOULD all contain the same value in their Tag fields, otherwise the Tag field SHOULD NOT be used | rfc2868 sec 3 | done | `internal/cp/aaa/radius` `tunnel.go`: one set per Tag 0x01 to 0x1F (`TestTunnelAttributesWithOneTagAreOneSet`); tests/47-l2tp-radius "Two Tags In One Accept Are Two Tunnel Sets" (vbng #562) |
| L2TP-RAD-2 | If the RADIUS server returns attributes describing multiple tunnels, the tunnels SHOULD be interpreted by the tunnel initiator as alternatives (the server SHOULD include a Tunnel-Preference in each set); a client that includes multiple sets of tunnel attributes in an Access-Request SHOULD give each set one Tag value and a Tunnel-Preference | rfc2868 sec 3 | done | sets sorted by Tunnel-Preference, absent last, tried as alternatives; an LNS's request sends one set with Tag 0 and no preference (`TestSetsAreSortedByPreferenceWithAbsentLast`, `TestAFailedCandidateMovesToTheNextOfItsLevelThenTheNextLevel`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`); tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" (vbng #562) |
| L2TP-RAD-3 | Tunnel-Type (64): Length always 6, a Tag octet (0x01 to 0x1F, and MUST be 0x00 if unused) and a 3 octet Value, 3 for L2TP; it MAY be included in Access-Request, Access-Accept and Accounting-Request packets | rfc2868 sec 3.1 | done | a set is usable when its Tunnel-Type has a handoff provider; every attribute we send has Tag 0 (`TestUsableSetNeedsATunnelTypeWithAProvider`, `TestEveryTunnelAttributeWeSendHasTagZero`); a terminator accepts the protocol in use (ADR 0074 amendment point 13, `TestATerminatorAcceptsTheProtocolInUseAndIgnoresTheTunnel`); tests/47-l2tp-radius "An Unusable Set Is Dropped And Counted" (vbng #562) |
| L2TP-RAD-4 | If a tunnel initiator receives an Access-Accept which contains only unknown or unsupported Tunnel-Types, it MUST behave as though an Access-Reject had been received instead | rfc2868 sec 3.1 | done | tunnel attributes and no usable set take the provider's accept-treated-as-a-reject path; no provider or no LAC binding is the pipeline's refusal (`TestAnAcceptWithNoUsableSetIsAReject`, `TestHandOffWithNoProviderOrNoLacBindingIsARefusal`); tests/47-l2tp-radius "An Accept With No Usable Set Is A Reject" (vbng #562) |
| L2TP-RAD-5 | If a tunnel terminator receives an Access-Accept which contains one or more Tunnel-Type attributes, none of which represent the tunneling protocol in use, it SHOULD behave as though an Access-Reject had been received instead | rfc2868 sec 3.1 | done | `TestATunnelSetOnAFrontendWithNoHandoffIsAReject`, `TestASessionWhoseCircuitIsATunnelGroupTakesTheSamePath` |
| L2TP-RAD-6 | Tunnel-Medium-Type (65): Length 6, a Tag octet (0x01 to 0x1F, MUST be 0x00 if unused) and a 3 octet Value from the Address Family Numbers, 1 IPv4, 2 IPv6; it MAY be included in Access-Request (as a hint) and Access-Accept | rfc2868 sec 3.2 | done | the medium agrees with the endpoint literal or is taken from it (`TestMediumTypeMustAgreeWithTheEndpointLiteral`); tests/47-l2tp-radius "An Unusable Set Is Dropped And Counted" (vbng #562) |
| L2TP-RAD-7 | Tunnel-Client-Endpoint (66): the address of the initiator end of the tunnel; it MAY be included in Access-Request and Access-Accept and SHOULD be included in Accounting-Request packets with Acct-Status-Type Start or Stop, where it is the address from which the tunnel was initiated | rfc2868 sec 3.3 | done | a set needs a Tunnel-Server-Endpoint; a Tunnel-Client-Endpoint must be an address of the set's family (provider) and the group's local address (`internal/cp/l2tp`); both endpoints in an LNS's request and in every record (`TestASetWithoutAServerEndpointIsDroppedAndCounted`, `TestATunnelIsOpenedFromTheGroupsLocalAddressOrRefused`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-8 | In the tagged string attributes (66, 67, 81, 82, 90, 91) a Tag greater than 0x00 and at most 0x1F SHOULD be interpreted as indicating which tunnel the attribute pertains to; a first octet greater than 0x1F SHOULD be interpreted as the first byte of the following String field | rfc2868 sec 3.3, 3.4, 3.6, 3.7, 3.9, 3.10 | done | Tag 0x00, or a first octet above 0x1F, is the untagged set, never a default for the tagged ones (`TestAFirstOctetAbove0x1FIsTheStringsFirstOctet`, `TestUntaggedAttributesAreASetOfTheirOwn`); tests/47-l2tp-radius "Two Tags In One Accept Are Two Tunnel Sets" (vbng #562) |
| L2TP-RAD-9 | For Tunnel-Client-Endpoint and Tunnel-Server-Endpoint with Tunnel-Medium-Type IPv4 the string is an FQDN or a dotted-decimal address: implementations MUST support the dotted-decimal format and SHOULD support the FQDN format; with IPv6 it is an FQDN or the text form of the address: implementations MUST support the preferred form and SHOULD support both the alternate text form and the FQDN format | rfc2868 sec 3.3, 3.4 | done | the dotted-decimal and IPv6 literal forms; the FQDN is the recorded gap, dropped and counted in the provider and in the l2tp component (`TestAnFqdnServerEndpointDropsTheSet`, `TestServerEndpointIsADottedDecimalOrAnIpv6Literal`, `TestAnFqdnEndpointIsDroppedAndCounted`); tests/47-l2tp-radius "An Unusable Set Is Dropped And Counted" (vbng #562) |
| L2TP-RAD-10 | Tunnel-Server-Endpoint (67): the address of the server end of the tunnel; it MAY be included in the Access-Request as a hint and MUST be included in the Access-Accept if the initiation of a tunnel is desired; it SHOULD be included in Accounting-Request packets with Acct-Status-Type Start or Stop that pertain to a tunneled session | rfc2868 sec 3.4 | done | the endpoints of `TunnelAttributes` in the Start, Interim and Stop of both roles and an LNS's Access-Request (`TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`, `TestALacSessionsRecordCarriesItsTunnelForAccounting`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-11 | Tunnel-Password (69): may only be included in an Access-Accept; Length at least 5; a Tag octet (0x01 to 0x1F indicates the tunnel, otherwise the Tag field SHOULD be ignored), a 2 octet Salt whose most significant bit MUST be set and which MUST be unique within the Access-Accept, and the encrypted String | rfc2868 sec 3.5 | done | Tunnel-Password decoded with the answering server's secret and the Request Authenticator of the request it answered, a Tag outside 0x01 to 0x1F the untagged set's (`TestTunnelPasswordDecodesWithTheSecretAndTheRequestAuthenticator`, `TestAuthenticateDecodesTheTunnelPasswordOfTheReply`); tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" (vbng #562) |
| L2TP-RAD-12 | The Tunnel-Password plaintext is a 1 octet Data-Length, the Password and Padding (MUST be present when the two are not a multiple of 16 octets, 1 to 15 octets, zero octets recommended); it MUST be encrypted before transmission as b(1) = MD5(S + R + A), c(1) = p(1) xor b(1), b(i) = MD5(S + c(i-1)), c(i) = p(i) xor b(i), with S the shared secret, R the Request Authenticator of the corresponding Access-Request and A the Salt; on receipt the process is reversed | rfc2868 sec 3.5 | done | a salt without its high bit or a Data-Length past the value drops the set by reason (`TestATunnelPasswordThatDoesNotDecodeDropsItsSet`); tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" (vbng #562) |
| L2TP-RAD-13 | Tunnel-Private-Group-ID (81): the group ID for a tunneled session, a String with no restriction on format that must be present; it MAY be included in the Access-Request, SHOULD be included in the Access-Accept if the session is to be treated as belonging to a particular private group, and SHOULD be included in Accounting-Request packets with Acct-Status-Type Start or Stop that pertain to a tunneled session | rfc2868 sec 3.6 | done | Tunnel-Private-Group-ID decoded into the set, sent as the AVP, kept by an LNS, in accounting when held and never in the Access-Request (`TestPrivateGroupIdOfTheSetIsSentAsTheAvp`, `TestLnsAccessRequestCarriesNoPrivateGroupId`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-14 | Tunnel-Assignment-ID (82): MAY be included in the Access-Accept; it is of significance only to RADIUS and the tunnel initiator and is not conveyed to the tunnel peer; the initiator MAY choose to ignore it; it SHOULD be included in Accounting-Request packets with Acct-Status-Type Start or Stop that pertain to a tunneled session | rfc2868 sec 3.7 | done | Tunnel-Assignment-ID a member of the tunnel key, never sent to the peer or in an Access-Request, in accounting when held (`TestTunnelKeyHoldsTheAssignmentIdWhenNamed`, `TestLnsAccessRequestCarriesNoPrivateGroupId`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`); tests/45-l2tp-lac "A Second Session Joins The Same Tunnel", tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-15 | A tunnel initiator that supports Tunnel-Assignment-ID should assign the session to the existing tunnel between the specified endpoints with the specified ID, should establish a new tunnel and associate the ID with it when none exists, and without the attribute assigns the session to an unnamed tunnel (established if needed and used for subsequent sessions without the attribute); the same ID may name different tunnels between different endpoints | rfc2868 sec 3.7 | done | vbng #560, `select.go`: the Assignment-ID is a member of the tunnel key of ADR 0076 point 3, so a session joins the tunnel of its endpoints and id, or opens it, and a session without one uses the unnamed tunnel; `TestTunnelKeyHoldsTheAssignmentIdWhenNamed`, `TestSessionsOfOneKeyShareATunnel`, `TestAFullTunnelOpensASecondOfTheSameKey`; tests/45-l2tp-lac "A Second Session Joins The Same Tunnel" |
| L2TP-RAD-16 | A tunnel initiator MUST NOT assign a session for which a Tunnel-Assignment-ID Attribute was not specified to a named tunnel (one that was initiated by a session specifying this attribute) | rfc2868 sec 3.7 | done | vbng #560, `select.go`: a session without an Assignment-ID never joins a named tunnel; `TestASessionWithoutAnAssignmentIdNeverJoinsANamedTunnel` |
| L2TP-RAD-17 | Tunnel-Preference (83): Length always 6, a Tag octet (MUST be 0x00 if unused) and a 3 octet Value, 0x000000 most preferred and 0xFFFFFF least; when more than one set of tunneling attributes is returned the initiator SHOULD use it to decide which tunnel to start, the numerically lowest value SHOULD be given the highest preference, and with identical values the initiator SHOULD use locally configured metrics to decide | rfc2868 sec 3.8 | done | preference levels lowest first, fewest sessions within a level, ties rotating (`TestPreferenceLevelsAreTriedLowestFirst`, `TestFewestSessionsWinsWithinALevelAndTiesRotate`); tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" (vbng #562) |
| L2TP-RAD-18 | Tunnel-Client-Auth-ID (90): the name used by the tunnel initiator during the authentication phase of tunnel establishment; it MAY be included in the Access-Request as a hint, MUST be included in the Access-Accept if an authentication name other than the default is desired, and SHOULD be included in Accounting-Request packets with Acct-Status-Type Start or Stop that pertain to a tunneled session; the name SHOULD be represented in the UTF-8 charset | rfc2868 sec 3.9 | done | Tunnel-Client-Auth-ID replaces the Host Name and is the client name of the key; an LNS names the LAC's Host Name in its request; both roles in accounting (`TestClientAuthIdReplacesTheHostName`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`, `TestALacSessionsRecordCarriesItsTunnelForAccounting`); tests/47-l2tp-radius "Tunnel-Client-Auth-ID Is The Host Name Of The SCCRQ" (vbng #562) |
| L2TP-RAD-19 | Tunnel-Server-Auth-ID (91): the name used by the tunnel terminator during the authentication phase of tunnel establishment; it MAY be included in the Access-Request as a hint, MUST be included in the Access-Accept if an authentication name other than the default is desired, and SHOULD be included in Accounting-Request packets with Acct-Status-Type Start or Stop that pertain to a tunneled session; the name SHOULD be represented in the UTF-8 charset | rfc2868 sec 3.10 | done | an SCCRP Host Name other than Tunnel-Server-Auth-ID is a failed tunnel authentication, the peer dead, the next set tried; never in an LNS's request; in accounting as the name the tunnel was opened under (`TestEveryCellOfTheControlConnectionTable` row S8, `TestLnsAccessRequestCarriesNoPrivateGroupId`); tests/47-l2tp-radius "A Tunnel-Server-Auth-ID Mismatch Is A Failed Tunnel Authentication" (vbng #562) |
| L2TP-RAD-20 | Table of attributes: Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint, Tunnel-Private-Group-ID, Tunnel-Client-Auth-ID and Tunnel-Server-Auth-ID are 0+ in Access-Request and Access-Accept and 0-1 in Accounting-Request; Tunnel-Password is 0+ in Access-Accept only; Tunnel-Assignment-ID is 0+ in Access-Accept, 0-1 in Accounting-Request and MUST NOT be in an Access-Request; Tunnel-Preference is 0+ in Access-Request and Access-Accept and MUST NOT be in an Accounting-Request; none may be present in Access-Reject or Access-Challenge | rfc2868 sec 4 | done | no tunnel attribute in a LAC's Access-Request, the point 9 list in an LNS's (no Assignment-ID), the point 10 list in accounting, each once (`TestLacAccessRequestCarriesNoTunnelAttribute`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`, `TestLnsAccessRequestCarriesNoPrivateGroupId`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-21 | The Tunnel-Password Attribute SHOULD NOT be included in Access-Accept packets which may pass through untrusted RADIUS proxies, and SHOULD NOT be returned to an unauthenticated client (an Access-Request without a verified Signature attribute) | rfc2868 sec 5 | done | Tunnel-Password used whenever the reply was accepted under the group's require-message-authenticator, never logged, in state or journaled (`TestTunnelPasswordIsNeverLoggedInStateOrJournaled`, `TestStrippedMessageAuthenticatorIsRefusedByDefault`, `TestAuthenticateDecodesTheTunnelPasswordOfTheReply`); tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" reads no secret in the state tree (vbng #562) |
| L2TP-RAD-22 | When implementing RADIUS accounting for L2TP tunneling, the Call-Serial-Number SHOULD be used in the Acct-Tunnel-Connection attribute; in auditing, User-Name, Acct-Tunnel-Connection, Tunnel-Client-Endpoint and Tunnel-Server-Endpoint are used to reconcile the NAS's Accounting-Request with the tunnel server's | rfc2867 sec 2 | done | Acct-Tunnel-Connection is the Call Serial Number in the Start, Interim, Stop and Link records of both roles and in an LNS's request; a LAC's Start waits for its tunnel (ADR 0074 amendment point 15) (`TestAcctTunnelConnectionIsTheCallSerialNumber`, `TestAHandedOffSessionsStartWaitsForItsTunnel`, `TestCallSerialNumbersRiseAcrossTunnelsAndRestarts`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes", "The Interim Carries The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-23 | Acct-Status-Type Tunnel-Start (9) MAY be used to mark the establishment of a tunnel with another node; if used, the Accounting-Request SHOULD also include User-Name, NAS-IP-Address, Acct-Delay-Time, Event-Timestamp, Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint and Acct-Tunnel-Connection | rfc2867 sec 3.1 | deferred | ADR 0074 point 11: a MAY with no subscriber, so no policy and no record path; reopened by an operator whose billing reads per-tunnel records |
| L2TP-RAD-24 | Acct-Status-Type Tunnel-Stop (10) MAY be used to mark the destruction of a tunnel to or from another node; if used, the Accounting-Request SHOULD also include User-Name, NAS-IP-Address, Acct-Delay-Time, Acct-Input-Octets, Acct-Output-Octets, Acct-Session-Id, Acct-Session-Time, Acct-Input-Packets, Acct-Output-Packets, Acct-Terminate-Cause, Acct-Multi-Session-Id, Event-Timestamp, Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint, Acct-Tunnel-Connection and Acct-Tunnel-Packets-Lost | rfc2867 sec 3.2 | deferred | ADR 0074 point 11: a MAY with no subscriber, so no policy and no record path; reopened by an operator whose billing reads per-tunnel records |
| L2TP-RAD-25 | Acct-Status-Type Tunnel-Reject (11) MAY be used to mark the rejection of the establishment of a tunnel with another node; if used, the Accounting-Request SHOULD also include User-Name, NAS-IP-Address, Acct-Delay-Time, Acct-Terminate-Cause, Event-Timestamp, Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint and Acct-Tunnel-Connection | rfc2867 sec 3.3 | deferred | ADR 0074 point 11: a MAY with no subscriber, so no policy and no record path; reopened by an operator whose billing reads per-tunnel records |
| L2TP-RAD-26 | Acct-Status-Type Tunnel-Link-Start (12) MAY be used to mark the creation of a link (an L2TP session) within a tunnel that carries multiple links; if used, the Accounting-Request SHOULD also include User-Name, NAS-IP-Address, NAS-Port, Acct-Delay-Time, Event-Timestamp, Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint and Acct-Tunnel-Connection | rfc2867 sec 3.4 | done | `tunnel-link-records` of the radius policy, default false: the Tunnel-Link-Start after the session's Start, riding on its record (`TestTunnelLinkRecordsAreSentBesideStartAndStopWhenTheLeafIsTrue`, `TestNoTunnelLinkRecordByDefault`, `TestALostTunnelLinkRecordIsRetriedAloneAndHoldsTheAcknowledgement`); NAS-Port and Acct-Multi-Session-Id are recorded gaps of research/radius.md; tests/47-l2tp-radius "Tunnel-Link Records Are Sent Only With The Leaf" (vbng #562) |
| L2TP-RAD-27 | Acct-Status-Type Tunnel-Link-Stop (13) MAY be used to mark the destruction of a tunnel link; if used, the Accounting-Request SHOULD also include User-Name, NAS-IP-Address, NAS-Port, Acct-Delay-Time, Acct-Input-Octets, Acct-Output-Octets, Acct-Session-Id, Acct-Session-Time, Acct-Input-Packets, Acct-Output-Packets, Acct-Terminate-Cause, Acct-Multi-Session-Id, Event-Timestamp, NAS-Port-Type, Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint, Acct-Tunnel-Connection and Acct-Tunnel-Packets-Lost | rfc2867 sec 3.5 | done | the Tunnel-Link-Stop after the session's Stop with its counters and cause (`TestTunnelLinkRecordsAreSentBesideStartAndStopWhenTheLeafIsTrue`, `TestNoTunnelLinkRecordByDefault`); Acct-Tunnel-Packets-Lost is L2TP-RAD-30's; tests/47-l2tp-radius "Tunnel-Link Records Are Sent Only With The Leaf" (vbng #562) |
| L2TP-RAD-28 | Acct-Status-Type Tunnel-Link-Reject (14) MAY be used to mark the rejection of the establishment of a new link in an existing tunnel; if used, the Accounting-Request SHOULD also include User-Name, NAS-IP-Address, Acct-Delay-Time, Acct-Terminate-Cause, Event-Timestamp, Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint and Acct-Tunnel-Connection | rfc2867 sec 3.6 | deferred | ADR 0074 point 11: a MAY with no subscriber, so no policy and no record path; reopened by an operator whose billing reads per-tunnel records |
| L2TP-RAD-29 | Acct-Tunnel-Connection (68): the identifier assigned to the tunnel session, a String of implementation dependent encoding (Length at least 3); it SHOULD be included in Accounting-Request packets whose Acct-Status-Type is Start, Stop or any of the tunnel values 9 to 14 | rfc2867 sec 4.1 | done | Acct-Tunnel-Connection, the Call Serial Number, in every record of both roles (`TestAcctTunnelConnectionIsTheCallSerialNumber`, `TestALacSessionsRecordCarriesItsTunnelForAccounting`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-30 | Acct-Tunnel-Packets-Lost (86): Length 6, a 4 octet count of packets lost on the link; it SHOULD be included in Accounting-Request packets whose Acct-Status-Type is Tunnel-Link-Stop | rfc2867 sec 4.2 | deferred | ADR 0074 point 10: not sent, nothing counts lost data packets when sequencing is off; reopened with a peer that requires sequencing and an operator who reads the attribute |
| L2TP-RAD-31 | In Accounting-Request packets Tunnel-Type, Tunnel-Medium-Type, Tunnel-Client-Endpoint, Tunnel-Server-Endpoint, Acct-Tunnel-Connection, Tunnel-Private-Group-ID, Tunnel-Assignment-ID and Acct-Tunnel-Packets-Lost appear zero or one time; Tunnel-Password and Tunnel-Preference MUST NOT be present; no tunnel attributes should be found in Accounting-Response packets | rfc2867 sec 5 | done | each tunnel attribute at most once per record with Tag 0; Tunnel-Password and Tunnel-Preference never sent (`TestNoAccountingRecordCarriesPasswordPreferenceOrPacketsLost`, `TestEveryTunnelAttributeWeSendHasTagZero`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| L2TP-RAD-32 | NAS authentication: the NAS authenticates the client, sends the Access-Request and receives an Access-Accept including tunnel attributes; where an L2TP tunnel is indicated the NAS brings up a control connection if none existed before and the call (ICRQ with LCP forwarding, ICRP, ICCN) | rfc2809 sec 4.1.1 | done | the pppoe frontend hands off after Admit and `lac.go` `Open` selects the LNS and runs the call (`TestHandOffInstallsTheSessionBeforeTheProviderOpens`, `TestAHandedOffSessionStartsNoNcp`, `TestOpenFindsOrOpensTheTunnelAndRunsTheCall`); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways", tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" (vbng #562) |
| L2TP-RAD-33 | If LCP renegotiation by the tunnel server is to be permitted, the NAS SHOULD NOT send an LCP CONFACK completing LCP negotiation; rather than sending an LCP CONFACK the NAS will send an LCP Configure-Request; the client MAY then renegotiate LCP and from that point all PPP packets originated from the client are encapsulated and sent to the tunnel server | rfc2809 sec 4.1.1, 4.1.2.2, 4.1.2.3, 4.2 | open | - |
| L2TP-RAD-34 | Since address assignment will occur at the tunnel server, the client and NAS MUST NOT begin NCP negotiation; NCP negotiation occurs between the client and the tunnel server | rfc2809 sec 4.1.1, 4.1.2.2, 4.1.2.3, 4.2, 9 | done | vbng #560, the pppoe frontend sends a result with tunnels to `HandOff` and starts no NCP; the client's IPCP is answered by the LNS alone; `TestAHandedOffSessionStartsNoNcp`, `TestAPppoeSubscriberIsHandedOffToAnLns`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-RAD-35 | The tunnel server MAY choose to reject or accept the call based on the Dialed Number and Dialing Number included in the ICRQ sent by the NAS | rfc2809 sec 4.1.2.2 | done | vbng #561: the MAY is not taken: an LNS accepts a call whatever its Called and Calling Number and keeps both as the session's evidence (reading 24); `TestAnLnsKeepsTheCallsNumbersAsEvidence` |
| L2TP-RAD-36 | For telephone-number based authentication the Called-Station-Id or Calling-Station-Id MAY be furnished in the User-Name attribute and a dummy value MAY be used in the User-Password or CHAP-Password attribute; the NAS sends an Access-Request containing the Calling-Station-Id and the Called-Station-Id | rfc2809 sec 4.1.2.2 | open | - |
| L2TP-RAD-37 | With telephone-number based authentication the NAS MUST NOT begin PPP authentication before bringing up the tunnel; it MAY bring up the tunnel prior to beginning LCP negotiation with the peer; PPP authentication MUST NOT occur prior to the NAS bringing up the tunnel, so L2TP authentication forwarding MUST NOT be employed | rfc2809 sec 4.1.2.2 | open | - |
| L2TP-RAD-38 | If the initial authentication is unsuccessful and the RADIUS server sends an Access-Reject, the NAS MUST send an LCP-Terminate and disconnect the user | rfc2809 sec 4.1.2.2 | done | a refused admission answers the PAP Nak or CHAP Failure and ends the link, the Reject of point 4 the same way (`TestAuthenticationFailureTerminatesTheLink`); tests/47-l2tp-radius "An Accept With No Usable Set Is A Reject" (vbng #562) |
| L2TP-RAD-39 | If the SCCRP indicates an error, or if the control connection is terminated at any future time, the NAS MUST send an LCP-Terminate and disconnect the user | rfc2809 sec 4.1.2.2 | done | vbng #560. Before the session is established: a failed handoff, an SCCRP's error included, is reported through `Ended`, the session moves to the next LNS first (reading 19) and at the end of the set the pppoe frontend sends a Terminate-Request with no verdict, then the PADT. After it (ADR 0084 point 13): a far end or a tunnel that ends an established session is answered toward the client with one LCP Terminate-Request straight ahead of the PADT, no Ack waited for. `TestAFailedHandoffSendsATerminateRequestAndNoVerdict`, `TestAnExhaustedSetEndsTheSessionThroughTheRoutine`, `TestThePadtOfAnEstablishedHandedOffSessionReachesTheRoutine` (internal/cp/pppoe, its far-end part), `TestAPppoeSubscriberIsHandedOffToAnLns`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" (exactly one Terminate-Request from the virtual MAC ahead of exactly one PADT on the wire), "A Dead LNS Is Marked Dead And The Next Of The Set Is Tried" |
| L2TP-RAD-40 | The ICRQ contains the Call Serial Number, which along with the NAS-IP-Address and Tunnel-Server-Endpoint is used to uniquely identify the call; if the reply to the ICRQ indicates an error, the NAS MUST send an LCP-Terminate and disconnect the user; if no error is indicated the NAS replies with an ICCN | rfc2809 sec 4.1.2.2 | done | vbng #560, the ICRQ carries the Call Serial Number of the one counter per CP; a CDN that answers it moves that session to the next LNS and the Terminate-Request comes when the set is exhausted (reading 19); with no error the ICCN follows; `TestACdnForOurIcrqMovesOnlyThatSessionToTheNextLns`, `TestAnExhaustedSetEndsTheSessionThroughTheRoutine`, `TestAFailedHandoffSendsATerminateRequestAndNoVerdict`, `TestIcrqCarriesTheSessionIdTheSerialNumberAndTheNumbers`; tests/45-l2tp-lac "A Dead LNS Is Marked Dead And The Next Of The Set Is Tried", "A Dead LNS Is Skipped For The Next Of The Set" |
| L2TP-RAD-41 | If a renegotiation is required, at the time it begins the NAS SHOULD NOT have sent an LCP CONFACK completing LCP negotiation, and the client and NAS MUST NOT have begun NCP negotiation | rfc2809 sec 4.1.2.2, 4.1.2.3, 4.2 | done | vbng #560, the NCP half: a handed-off session starts no NCP at the LAC; the CONFACK half is set aside by reading 17 with L2TP-RAD-33; `TestAHandedOffSessionStartsNoNcp` |
| L2TP-RAD-42 | The NAS MAY include in its initial setup notification a copy of the LCP CONFACKs sent in each direction which completed LCP negotiation; the tunnel server MAY then use this information to avoid an additional LCP negotiation | rfc2809 sec 4.1.2.2, 4.2 | done | vbng #564 with #560 and #561: the last Configure-Requests both ways are the ICCN's proxy LCP, and the LNS adopts LCP from them; `TestIccnCarriesTheProxyLcpAvpsUnderSendProxyLcp`, `TestAdoptTakesLcpFromTheLastSentAndLastReceived`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-RAD-43 | In performing the PPP authentication, the tunnel server can access its own user database, or it MAY send a RADIUS Access-Request | rfc2809 sec 4.1.2.2, 4.1.2.3, 4.2 | done | vbng #561 (ADR 0087 points 1, 2 and 5): an LNS session is admitted through the pipeline's Authenticate stage with the tunnel group circuit's subscriber profile, so its AAA is whatever that profile names, LOCAL or RADIUS, and adopted proxy credentials go to the same stage; `TestAnLnsSessionAuthenticatesThroughThePipeline`, `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`, `TestCallingStationIdIsNotSentForASessionWithNoMac`; tests/46-l2tp-lns "LCP CHAP And PAP Complete Against pppd" (LOCAL) |
| L2TP-RAD-44 | In single authentication compulsory tunneling (authentication at the tunnel server only, the tunnel chosen from the domain portion of the userID or attribute-specific processing), L2TP authentication forwarding MUST NOT be employed | rfc2809 sec 4.1.2.3 | done | vbng #560 (ADR 0081 point 4), a session admitted with authentication NONE is handed off with proxy LCP and no proxy authentication AVP, whatever `send-proxy-authentication` says; `TestANoneCircuitIsHandedOffWithNoProxyAuthentication`, `TestACircuitWithAuthenticationNoneSendsNoProxyAuthentication` |
| L2TP-RAD-45 | Where user-based tunneling via RADIUS is implemented (dual authentication, or distinct RADIUS servers at the NAS and the tunnel server), L2TP authentication forwarding SHOULD NOT be employed: it creates a vulnerability to replay attacks and fails when the two ends authenticate against different RADIUS servers or with distinct userID and password pairs | rfc2809 sec 4.2, 6.1 | done | vbng #560, `send-proxy-authentication`, default true; the operator who follows the SHOULD NOT turns it off and no proxy authentication AVP is sent (ADR 0077 point 4); `TestSendProxyAuthenticationFalseSendsNoProxyAuthenticationAvp`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" (the default: the AVPs sent and read back) |
| L2TP-RAD-46 | In the case of a client-requested termination (PPP termination), the tunnel server MUST terminate the PPP session and MUST subsequently send a Call-Clear-Request to the NAS; the NAS MUST then send a CDN to the tunnel server and will disconnect the call | rfc2809 sec 5 | done | vbng #561: the tunnel server's side. The subscriber's Terminate-Request is acknowledged and ends the PPP session through the routine at This-Layer-Finished, one `restart-timer` later or sooner on the peer's own Terminate-Ack or the LAC's CDN (ADR 0087 point 21), with the cause User Request, and the frontend's `Ending` then sends the CDN, rfc2809's Call-Clear-Request (reading 18); the NAS's side, a CDN that ends the PPPoE session, is L2TP-RAD-47's, done with vbng #560; `TestAClientsTerminateRequestEndsTheLnsSessionWithACdn`, `TestAClientsTerminateRequestIsAcknowledgedOneRestartTimeBeforeTheCdn`, `TestACdnFromTheLacInsideThePauseAfterATerminateRequestEndsTheSessionOnce`, `TestEndingSendsACdn`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-RAD-47 | The NAS MUST also respond with a CDN and disconnection if it receives a Call-Clear-Request from the tunnel server without a client-requested termination | rfc2809 sec 5 | done | vbng #560, a CDN from the LNS is acknowledged, `Ended` runs the one teardown routine and the frontend sends the PADT; no CDN answers a CDN (reading 18); `TestACdnFromTheLnsEndsTheSessionAndIsNotAnswered`, `TestAPppoeSubscriberIsHandedOffToAnLns`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-RAD-48 | In the case of a line problem or user hangup, the NAS MUST send a CDN to the tunnel server; both sides then tear down the call and the tunnel server stops accounting | rfc2809 sec 5 | done | The NAS's half with vbng #560: the subscriber's PADT ends the session through the routine, the routine reaches `Release` and the provider sends the CDN (`TestReleaseSendsTheCdn`, `TestThePadtOfAnEstablishedHandedOffSessionReachesTheRoutine`, `TestAPppoeSubscriberIsHandedOffToAnLns`; tests/45-l2tp-lac "The Subscriber's PADT Ends The L2TP Session With A CDN"). The tunnel server's half with vbng #561: a CDN from the LAC ends the LNS session through the pipeline's one routine, the entity deleted and no CDN sent in answer, and the routine stops its accounting: a session accounted with one Start from its Commit draws exactly one Stop, with the Start's Acct-Session-Id and the terminate cause the CDN's Result Code maps to, and a session its tunnel's StopCCN ended a Stop with Lost Service (`TestACdnFromTheLacEndsTheLnsSessionWithAStop`, on a recording accounting sink; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel", which runs on LOCAL AAA and reads no Stop) |
| L2TP-RAD-49 | A client bringing up an additional link through another NAS for a multilink bundle on the tunnel server MUST NOT indicate to the NAS that the link is part of a multilink bundle; a client allowed fewer channels by the tunnel RADIUS server should terminate use of the excess channels (client rules) | rfc2809 sec 6.2 | n/a | binds another party; listed for what it lets us rely on |
| L2TP-RAD-50 | Intermediate RADIUS proxies forwarding the Access-Reply MUST NOT modify tunnel attributes; a RADIUS proxy that does not support tunnel attributes MUST send an Access-Reject to the NAS (proxy rules) | rfc2809 sec 9 | n/a | binds another party; listed for what it lets us rely on |
| L2TP-RAD-51 | If tunnel attributes are present, the NAS MUST ignore any address assignment attributes sent by the RADIUS server | rfc2809 sec 9 | done | with a usable set the address assignment attributes are taken out before the reader and counted, a pool this CP lacks among them; the handoff commits no addressing (`TestAddressAttributesAreIgnoredAndCountedWithAUsableSet`, `TestHandOffCommitsWithNoAddressingNoNatAndNoMember`); tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (no record carries the Accept's Framed-IP-Address) (vbng #562) |
| L2TP-SEC-1 | All L2TP security compliant implementations MUST implement IPsec ESP for securing both L2TP control and data packets; transport mode MUST be supported; the IPsec-mandated ciphersuites including NULL encryption MUST be supported; the replay protection mechanisms of IPsec MUST be implemented; IKE SHOULD be supported | rfc3193 sec 2.1 | n/a | binds an implementation that protects L2TP with IPsec, which is outside this feature (Options, what follows from D1 to D10) |
| L2TP-SEC-2 | Whenever teardown events occur, causing the tunnel to close, the control connection teardown mechanism defined in rfc2661 must be used | rfc3193 sec 3.1 | done | vbng #561, both roles: a tunnel we close, by the `clear` action or when it is empty, is closed with a StopCCN and its state kept for the retransmission cycle after it, and a tunnel a restore withdraws sends one when the record holds the peer's id; `TestClosingATunnelSendsAStopCcnAndKeepsStateForTheCycle`, `TestTheClearActionSendsAStopCcnAndEndsEverySession`, `TestATunnelInWaitCtlConnIsWithdrawnWithAStopCcnAtARestore`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-SEC-3 | Once the L2TP tunnel is deleted by either peer, any phase 1 and phase 2 SAs which still exist as a result of the tunnel SHOULD be deleted and delete messages SHOULD be sent; a ZLB ack sent in response to a StopCCN followed by an IKE delete can be taken as acknowledgment that the peer has torn the tunnel down | rfc3193 sec 3.1 | n/a | binds an implementation that protects L2TP with IPsec, which is outside this feature (Options, what follows from D1 to D10) |
| L2TP-SEC-4 | To reduce fragmentation PPP can be given the MTU of the ingress or egress interface of the tunnel minus the overhead of the extra headers, after the L2TP tunnel has been set up and before LCP negotiations begin; the value may replace PPP's default MTU when it is lower and may be used as the initial MRU proposed in the LCP Configure-Request | rfc3193 sec 3.2 | done | vbng #561: the option is not taken. The l2tp profile's `max-mru` is the LNS link's MRU ceiling and the MRU it proposes, and nothing is derived from an interface's MTU (ADR 0075 point 9, ADR 0072 point 3); `TestLnsMruCeilingIsTheProfilesMaxMru` |
| L2TP-SEC-5 | When a packet arrives from a tunnel which requires security, L2TP MUST check that the packet was decrypted and/or authenticated by IPsec, and MUST verify that the IP addresses and UDP port values in the packet match the socket information which was used to set up the L2TP tunnel | rfc3193 sec 3.3 | n/a | binds an implementation that protects L2TP with IPsec, which is outside this feature (Options, what follows from D1 to D10) |
| L2TP-SEC-6 | The responder's port change (a dynamically assigned UDP source port) is reflected in the SCCRP sent from the responder to the initiator; the responder MAY choose a new UDP source port for the tunnel traffic and this decision MUST be made before sending the SCCRP | rfc3193 sec 4, 4.2.4 | done | vbng-vpp #51, the encap nodes send from 1701 in both roles and `bng_l2tp_tunnel_add` takes no local port, so no new source port is ever chosen; perf l2tp-baseline and l2tp6-baseline byte checks print source port 1701 on data and control |
| L2TP-SEC-7 | The responder is not required to support the ability to float its IP address and port; the initiator MUST allow the responder to float its port and SHOULD allow the responder to choose a new IP address | rfc3193 sec 4.2 | done | vbng #560 with vbng-vpp #53 (ADR 0084 point 9): an SCCRP from a source port other than 1701 is accepted and the port learned, `peer_port` changing in place; one from another address is not accepted, the note's choice, which sets the SHOULD aside; `TestSccrpFromAnotherPortIsAcceptedAndThePortLearned`, `TestSccrpFromAnotherAddressIsNotAccepted`, `TestAHeldTunnelsArrivalCarriesTheSendersPort` and `TestL2tpPeerPortChangesInPlace` (internal/dataplane/vpp) |
| L2TP-SEC-8 | Implementations requiring protection of L2TP via IPsec SHOULD NOT use a new IP address when sending the SCCRP; a responder that chooses a new IP address MUST send a StopCCN to the initiator with the Result Code set to 2 (General Error), the Error Code set to 7 (Try Another; SHOULD in sec 4, MUST in sec 4.2.3) and the error message present and containing only the ASCII encoded IP address it desires to use (dotted decimal for IPv4, rfc2373 format for IPv6); the StopCCN MUST be sent using the same address and UDP port information which the initiator used to send the SCCRQ | rfc3193 sec 4, 4.2.3 | n/a | binds an implementation that protects L2TP with IPsec, which is outside this feature (Options, what follows from D1 to D10) |
| L2TP-SEC-9 | The initiator MUST parse the result and error code information of such a StopCCN, sanity check the address and send a new SCCRQ to the new IP address contained in the error message | rfc3193 sec 4, 4.2.3 | n/a | binds an implementation that protects L2TP with IPsec, which is outside this feature (Options, what follows from D1 to D10) |
| L2TP-SEC-10 | The IPsec filter protecting the SCCRQ MUST be present before the tunnel setup messages start to flow; if the SA cannot be set up the packet MUST be dropped; mechanisms SHOULD exist such that L2TP is not retransmitting the SCCRQ while the SA is being established, the control channel retransmit mechanisms starting once the SA has been established | rfc3193 sec 4.2.2 | n/a | binds an implementation that protects L2TP with IPsec, which is outside this feature (Options, what follows from D1 to D10) |
| L2TP-V3-1 | When operating over UDP, L2TPv3 uses the same port (1701) as L2TPv2 and shares the first two octets of header format with it; the Ver field distinguishes L2TPv2 packets from L2TPv3 packets and is inspected first, before acting upon any of the other header bits (bits 1, 4, 6 and 7 have meaning in L2TPv2 only); an L2TPv2-only speaker discards a Ver 3 packet as an unknown version (L2TP-11) | rfc3931 sec 4.1.2.1, 4.7.2 | done | vbng #560, `header.go` reads Ver before any other bit and discards and counts a control header with Ver 3, as `bng-l2tp-input4/6` drop a packet (vbng-vpp #51); `TestAMalformedControlHeaderIsDiscardedAndCounted` (the case "L2TPv3, Ver 3"); perf l2tp-baseline byte check "Ver 3 (L2TPv3 over UDP): dropped, Ver is not 2" |
| L2TP-V3-2 | An L2TPv3-capable peer may probe with an SCCRQ whose Ver field is 2, which carries every L2TPv2 AVP as L2TPv2 would and the L2TPv3-specific AVPs with each M bit set to 0, so that they are ignored by an L2TPv2-only implementation; the L2TPv2-only speaker ignores those AVPs and answers as L2TPv2 | rfc3931 sec 4.7.3 | done | vbng #560, `avp.go`'s unknown AVP rule: an AVP that is not rfc2661's with M clear in a Ver 2 SCCRQ is ignored and the message accepted, and every message `header.go` builds is Ver 2; `TestAnUnknownAvpWithMClearIsIgnored`, `TestControlHeaderCarriesThePeersTunnelAndSessionId` (the built header's Ver) |
| L2TP-V3-3 | If the probing peer receives a message with the Ver field set to 2, it must assume that the peer implementation is L2TPv2-only and falls back to L2TPv2 mode; the L2TPv2-only speaker's reply therefore carries Ver 2 and the L2TPv2 header and message format | rfc3931 sec 4.7.3 | done | vbng #560, `header.go` builds every control message with Ver 2 and the L2TPv2 header, whatever was received; `TestControlHeaderCarriesThePeersTunnelAndSessionId`, `TestEveryHeaderAndAvpFieldIsInNetworkOrder` (the built header's octets) |
| L2TP-V3-4 | UDP port selection is identical to L2TPv2: control messages MUST be sent using the registered UDP port 1701 as the destination of the initiator's first message, the recipient replies to the initiator's port and address from a free port of its own, and any subsequent traffic associated with this control connection (control or data) must use these same UDP ports | rfc3931 sec 4.1.2.2 | done | vbng #561, both roles: our SCCRQ goes to port 1701 and the port the SCCRP came from is learned and held; an LNS answers the address and port its SCCRQ came from, from port 1701, and holds that port for the tunnel's control and data; `TestAnSccrpFromAnotherSourcePortIsAcceptedAndThePortLearned`, `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestAPeersSecondTunnelAndFurtherSessionsAreAccepted`, `TestL2tpPeerPortChangesInPlace` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" (no oracle on the rig uses a port other than 1701) |
| L2TP-V3-5 | An L2TPv3-only implementation MUST ignore all L2TPv2 AVPs within an SCCRQ with the Ver field set to 2, even if the M bit is set on them; L2TPv3 implementations over UDP are liberal in accepting an SCCRQ with Ver 2 or 3 (rules of the L2TPv3 peer) | rfc3931 sec 4.7.3 | n/a | binds another party; listed for what it lets us rely on |
| L2TP-TR-1 | TR-459 R-3: "The SCi protocol MUST support the communication of traffic detection and matching forwarding rules to allow the handling of subscriber traffic over the A10 interface. For example, Ethernet, MPLS, L2TP, and GTP." Binds: both (contract) | TR-459 sec 5.1 | done | vbng #561 on contract v0.15: the match is the L2tpTunnel, the L2tpSession (LNS), the bridge member of a PppoeSession (LAC) and the `L2tpTransport` of a tunnel group's circuit, each built by the CP, placed on every member of its group and programmed into bng_l2tp by the driver; `TestTunnelAndSessionEntitiesCarryTheirGroup`, `TestTheSessionIsPlacedBeforeTheCallIsReported`, `TestATunnelGroupsCircuitIsPlacedOnEveryMemberOfItsGroup` (internal/cp/access), `TestL2tpTunnelIsOneUpsert`, `TestL2tpSessionIsOneUpsert` and `TestL2tpCircuitIsOneUpsert` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-TR-2 | TR-459 R-4: "The SCi protocol MUST support the communication of forwarding rules to allow the handling of subscriber traffic over the A10 interface. For example, Ethernet, MPLS, L2TP, and GTP." Binds: both (contract) | TR-459 sec 5.1 | done | vbng #561 on contract v0.15: the forwarding rule of an LNS session is its L2tpSession with the addressing and the services Commit gives it, and of a LAC session the bridge member of its PppoeSession; `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestTheNetworkPhaseServesTheFamiliesItCan`, `TestL2tpSessionWithNoAddressIsInstalledThenAddressedInPlace` and `TestLacSessionBridgesBothHalvesInThePluginsOrder` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-TR-3 | TR-459 R-5: "The SCi protocol MUST enable the DBNG to support all the functions and services supported by a single node-based MS-BNG as documented in Table 1." (Table 1 lists LAC and LNS.) Binds: both (contract) | TR-459 sec 5.1 | done | vbng #561 on contract v0.15: both roles of Table 1 run over the SCi, the LAC since vbng #560 and the LNS now, each behind its technology in the Hello; `TestAPppoeSubscriberIsHandedOffToAnLns`, `TestAnLnsSessionAuthenticatesThroughThePipeline`, `TestAnL2tpSessionNeedsTheLnsAndHasAStatsInterval` (internal/contract), `TestCapabilitiesAdvertiseL2tpFromThePlugin` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-TR-4 | TR-459 R-6: "The SCi protocol MUST support the multiple access technologies used by functions and services required by Table 1." Binds: both (contract) | TR-459 sec 5.1 | done | vbng #560 on contract v0.15 (vbng #555) and the driver (vbng #559): `entity.go` refuses by name a tunnel whose group has a member without `ACCESS_TECHNOLOGY_L2TP_LAC` or `TRANSPORT_L2TP`, and a handed-off session reaches only a UP that advertises the LAC technology; `TestATunnelIsRefusedByNameOnAMemberWithoutTheCapability`, `TestASessionWithAHandoffMemberReachesOnlyAUpThatAdvertisesIt`, `TestCapabilitiesAdvertiseL2tpFromThePlugin` (internal/dataplane/vpp) |
| L2TP-TR-5 | TR-459 R-13: "The SCi protocol MUST be able to convey rules to DBNG-UP to determine types of control packets to be re-directed to DBNG-CP." Binds: both | TR-459 sec 5.1 | done | vbng #561 (ADR 0073 point 5, ADR 0087 point 8): the rule is the entities. A tunnel redirects its control, a tunnel group's circuit a tunnel id zero message from its peers, an LNS session its PPP that is not data or an offloaded echo. L2TP is no identity of `punt-protocol`, so the schema refuses it in a punt list and there is no verifier; `TestACoreInterfaceThatListsL2tpIsRefused` (internal/cp/access), `TestL2tpArrivalResolvesTheHandleToTheEntityId` (internal/dataplane/vpp); tests/46-l2tp-lns "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-TR-6 | TR-459 R-14: "The SCi protocol MUST support capabilities determination between the DBNG-CP and DBNG-UP." (LAC and LNS are feature flags, 6.9.1.) Binds: both | TR-459 sec 5.1 | done | vbng #560 on contract v0.15 (vbng #555) and the driver (vbng #559): the `Capabilities` bits `l2tp_data_sequencing`, `l2tp_control_rate_limit`, `l2tp_dscp_marking` and `l2tp_underlay_families` are read before a tunnel is placed and what a member lacks is refused by name; `TestATunnelIsRefusedByNameOnAMemberWithoutTheCapability`, `TestALacBindingOnAMemberWithoutDataSequencingIsRefused`, `TestCapabilitiesAdvertiseL2tpFromThePlugin` (internal/dataplane/vpp) |
| L2TP-TR-7 | TR-459 R-21: "The SCi protocol MUST be able to signal a set of packet matching rules and set of actions for each individual subscriber session from the DBNG-CP to the DBNG-UP." Binds: both | TR-459 sec 5.1 | done | vbng #561 on contract v0.15: each LNS session is one L2tpSession, its match the tunnel and the two session ids and its actions the addressing, the services, the echo offload and the link RA, applied at the ICCN and changed in place at Commit; each LAC session is its PppoeSession with the bridge member; `TestTheSessionIsPlacedBeforeTheCallIsReported`, `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestL2tpSessionWithNoAddressIsInstalledThenAddressedInPlace` and `TestL2tpSessionProgramsTheLinkRaAfterTheSession` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-TR-8 | TR-459 R-27: "The SCi protocol MUST support the ability to request and confirm the offload of PPP keep-alive generation and processing including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages from the DBNG-CP to the DBNG-UP on a per session basis." (LNS sessions, 6.5.5.3.) Binds: both | TR-459 sec 5.1 | done | vbng #561 (ADR 0087 point 12): the request is `lcp_echo_offload` on the L2tpSession, per session, which Commit sets with both magics when the profile's `echo-interval` is not zero; the confirm is the `L2TP_LNS` technology, which a UP advertises only when its dataplane offloads the echo of a terminated session, and a tunnel group is held to it on every member (reading 12). A LAC session asks for none (L2TP-TR-9); `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestAnLnsTunnelGroupIsRefusedOnAMemberWithoutTheEchoOffload`, `TestCapabilitiesAdvertiseL2tpFromThePlugin` and `TestL2tpSessionIsOneUpsert` (internal/dataplane/vpp); tests/46-l2tp-lns "The Offloaded Echo Is Answered And Its Failure Ends The Session" |
| L2TP-TR-9 | TR-459 R-28: "The SCi protocol MUST support the ability to disable offload of PPP keep-alive generation and processing including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages on a per session basis." (A LAC session must have it off, 4.5.22.) Binds: both | TR-459 sec 5.1 | done | vbng #560, the pppoe frontend's `Entity` builds a handed-off session with no echo offload and the driver refuses one that carries it; `TestAHandedOffSessionHasTheEchoOffloadOff`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" (the client's echoes answered by the LNS) |
| L2TP-TR-10 | TR-459 R-43: "In the case where the DBNG is performing LNS function, Control messages to and from LAC MUST be tunneled between DBNG-CP and DBNG-UP through the CPR interface." Binds: both | TR-459 sec 5.2 | done | vbng #564 with #561: the CP runs the channel, the UP redirects arrivals and sends what the CP gives it, through the group's serving member; `TestAControlArrivalIsDispatchedToItsTunnel`, `TestL2tpArrivalResolvesTheHandleToTheEntityId`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set"; tests/48-l2tp-switchover "The LNS Group Switches Over With xl2tpd's Call Up" (the tunnel's Hellos acknowledged through the new active member, the channel never moved) |
| L2TP-TR-11 | TR-459 R-44: "In the case where the DBNG is performing LAC function, Control messages to and from LNS MUST be tunneled between DBNG-CP and DBNG-UP through the CPR interface." Binds: both | TR-459 sec 5.2 | done | vbng #564 with #560: as L2TP-TR-10 for the LAC; `TestAControlArrivalIsDispatchedToItsTunnel`, `TestL2tpArrivalResolvesTheHandleToTheEntityId`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/48-l2tp-switchover "The LAC Group Switches Over With bngblaster's Tunnel Established" (the CP's Hello out through up2 after the move, acknowledged) |
| L2TP-TR-12 | TR-459 R-46: "The DBNG-CP MUST be able to communicate rules to the DBNG-UP to match specific control packet types and forward these to the DBNG-CP over a default CPR interface when no subscriber session context exists on the DBNG-UP" Binds: CP, UP executes | TR-459 sec 5.2 | done | vbng #561: the rule is the `L2tpTransport` of a tunnel group's circuit, rendered by the access component and placed on every member of its group. The UP redirects a tunnel id zero message to the circuit's local address from within its peers, with the circuit and the sender, and the component matches it by the circuit, the peer's address and port and the Assigned Tunnel ID; `TestATunnelGroupsCircuitIsPlacedOnEveryMemberOfItsGroup` (internal/cp/access), `TestATunnelIdZeroArrivalIsMatchedByPeerAndAssignedTunnelId`, `TestAPeersSecondTunnelAndFurtherSessionsAreAccepted`, `TestL2tpCircuitIsOneUpsert` and `TestL2tpArrivalResolvesTheHandleToTheEntityId` (internal/dataplane/vpp); tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set", "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-TR-13 | TR-459 R-47: "The DBNG-UP MUST pass access interface information (e.g., port or virtual-port on which the control traffic is received) together with the tunneled subscriber control packet to the DBNG-CP where applicable. E.g., control packets: DHCP, PPP, RA, data-trigger" Binds: UP | TR-459 sec 5.2 | done | vbng #559, `internal/dataplane/vpp/l2tp.go` resolves each punt descriptor's handle to the tunnel, session or circuit entity id and the sender of a first SCCRQ, and drops and counts what it cannot resolve; `TestL2tpArrivalResolvesTheHandleToTheEntityId`, `TestL2tpUnresolvedHandleIsDroppedAndCounted` |
| L2TP-TR-14 | TR-459 R-50: "The DBNG-CP MUST be able to send control packets to the A10 interface through the DBNG-UP" Binds: CP, UP executes | TR-459 sec 5.2 | done | vbng #560, the tunnel's control messages leave through `Pipeline.InjectEntity` to the tunnel's entity by the group's serving member, and `bng-punt-egress` hands them to `bng-l2tp-cp-encap`; `TestInjectEntityGoesThroughTheGroupsServingMember` (internal/cp/pipeline), `TestInjectAddressesL2tpEntitiesByHandle` (internal/dataplane/vpp), `TestAFailedInjectIsCountedAndRetransmitted`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-TR-15 | TR-459 R-51: "The DBNG-CP MUST be able to signal the DBNG-UP to update the forwarding action matching specific control messages from the A10 interface per subscriber" Binds: CP, UP executes | TR-459 sec 5.2 | done | vbng #560, `Established` applies the session's entity again with its bridge member, a change in place, and from there only the PADT returns to the CP; `TestEstablishedAppliesTheEntityAgainWithItsMember` (internal/cp/pipeline), `TestL2tpBridgeMemberIsAChangeInPlace` (internal/dataplane/vpp), `TestTheBridgeMemberFollowsTheAcknowledgedIccn`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-TR-16 | TR-459 R-52: "The SCi protocol MUST allow the DBNG-CP to signal DBNG-UP to redirect only specific control packets per match criteria. E.g., match criteria could be as granular as per subscriber or as general as per DBNG-UP node" Binds: both | TR-459 sec 5.2 | done | vbng #561 (ADR 0073 point 5, ADR 0087 point 8): the criteria are per entity, a tunnel's own control, a tunnel group's first messages by its local address and peers, a session's PPP control, and everything else on port 1701 is dropped and counted on the UP; `TestACoreInterfaceThatListsL2tpIsRefused` (internal/cp/access), `TestL2tpArrivalResolvesTheHandleToTheEntityId` and `TestL2tpUnresolvedHandleIsDroppedAndCounted` (internal/dataplane/vpp); tests/46-l2tp-lns "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-TR-17 | TR-459 R-53: "The CUPS protocol MUST allow the DBNG-CP to signal the DBNG-UP the priority of specific control messages per match criteria." Binds: both | TR-459 sec 5.2 | open | - |
| L2TP-TR-18 | TR-459 R-54: "The DBNG-UP MUST be able to perform rate limiting on the control packets per match criteria" Binds: UP | TR-459 sec 5.2 | done | vbng #561 on vbng-vpp #51: a redirected packet is charged to its tunnel's bucket, or its tunnel group's for a tunnel id zero message, then to bng_punt's aggregate; the rates are the leaves `control-rate` with `control-burst` and `setup-rate` with `setup-burst`, no default, each pair refused when half is set and held to the member's rate limit bit; `TestAControlRateGoesWithItsBurst`, `TestATunnelGroupHoldsWhatAdr0075Point12Lists`, `TestATunnelIsRefusedByNameOnAMemberWithoutTheCapability`, `TestAnLnsTunnelGroupIsRefusedOnAMemberWithoutTheEchoOffload`, `TestL2tpTunnelIsOneUpsert` and `TestL2tpCircuitIsOneUpsert` (internal/dataplane/vpp); tests/46-l2tp-lns "A Control Flood From One Peer Spends Its Own Bucket" |
| L2TP-TR-19 | TR-459 R-75: "The DBNG-CP MUST support PPP keep-alive processing, including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages" Binds: CP | TR-459 sec 5.4 | done | vbng #561: the echo handling is the PPP engine's, the same for every transport, and an LNS session's link runs it from LCP Opened until Commit hands the echo to the UP; a LAC runs no PPP after the handoff; `TestEchoRequestIsAnsweredInOpenedOnly` (internal/cp/ppp), `TestTimersEndALinkWhosePeerStopsAnswering`; tests/46-l2tp-lns "IPCP And IPv6CP Complete Against pppd" (pppd's own Echo-Requests answered on the session) |
| L2TP-TR-20 | TR-459 R-105: "The DBNG-UP MUST support A10 interface encapsulations." Binds: UP | TR-459 sec 5.5 | done | vbng #561 on vbng-vpp #51: bng_l2tp parses and builds the outer headers and the data header for a terminated session and for a bridged one, in both PPP framing forms on receive; perf l2tp-baseline rows "LNS decap", "LNS encap", "bridge up" and "bridge down" with their byte checks; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; tests/46-l2tp-lns "Traffic Forwards Both Ways", "Both PPP Framing Forms Are Received" |
| L2TP-TR-21 | TR-459 R-106: "The DBNG-UP MUST be able support the offload of PPP keep-alive generation and processing including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages." Binds: UP | TR-459 sec 5.5 | done | vbng #561 on vbng-vpp #51: bng_l2tp generates the Echo-Requests of an LNS session, consumes the replies, answers the peer's requests and reports a timeout as the session's event, gated by the session's group; `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestL2tpSessionIsOneUpsert`, `TestL2tpEchoGateFollowsTheGroup` and `TestL2tpKeepaliveBecomesASessionEvent` (internal/dataplane/vpp); tests/46-l2tp-lns "The Offloaded Echo Is Answered And Its Failure Ends The Session" |
| L2TP-TR-22 | TR-459 R-107: "In the case that the DBNG-UP supports PPP offload as per [R-106], this MUST be supported on a per session basis." Binds: UP | TR-459 sec 5.5 | done | vbng #561 on vbng-vpp #51: the offload is a field of each L2tpSession, off on the addressless entity of the ICCN and on from Commit with that session's interval, misses and magics; a bridged session has none; `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestL2tpSessionIsOneUpsert` and `TestL2tpSessionWithNoAddressIsInstalledThenAddressedInPlace` (internal/dataplane/vpp); tests/46-l2tp-lns "The Offloaded Echo Is Answered And Its Failure Ends The Session" |
| L2TP-TR-23 | TR-459 R-108: "A DBNG-UP MUST NOT generate offloaded keepalive messages for a session that is in backup state." Binds: UP | TR-459 sec 5.5 | done | vbng #564 with #558 and #561: bng_l2tp gates the offloaded echo by the session's group, and the driver drops a backup member's copy of a control message; `TestL2tpArrivalOfABackupGroupIsDroppedAndCounted`; tests/48-l2tp-switchover "xl2tpd's Call Is Served By The Active Member With Both Holding It" and "The LNS Group Switches Over With xl2tpd's Call Up" (the backup's echo count stands still, the active's moves, and the two trade places with the group) |
| L2TP-TR-24 | TR-459 6.4: "In case where a PPPoE session that must be tunneled over an L2TP tunnel, the DBNG-CP MUST create the PFCP session for the subscriber before the identification or the creation of the L2TP tunnel." Binds: CP | TR-459 sec 6.4 | done | `TestHandOffCommitsWithNoAddressingNoNatAndNoMember`, `TestHandOffInstallsTheSessionBeforeTheProviderOpens` |
| L2TP-U6-1 | "whenever originating a UDP packet, an IPv6 node must compute a UDP checksum over the packet and the pseudo-header" (the default: "Unlike IPv4 ... the UDP checksum is not optional") | rfc8200 sec 8.1 | done | vbng #564 with #558: over IPv6 bng_l2tp computes the checksum of every datagram, control and data; perf l2tp6-baseline byte check; tests/48-l2tp-switchover "The IPv6 Underlay Carries A Computed UDP Checksum" (every datagram both ways between our LAC and our LNS verified by tcpdump on the core; unproven against another implementation, none on the rig speaks L2TP over IPv6) |
| L2TP-U6-2 | "if that computation yields a result of zero, it must be changed to hex FFFF for placement in the UDP header" | rfc8200 sec 8.1 | done | vbng #564 with #558: a zero result is sent as 0xFFFF; perf l2tp6-baseline byte check (the checksum verifies and is never zero); tests/48-l2tp-switchover "The IPv6 Underlay Carries A Computed UDP Checksum" (no datagram on the rig with a checksum that fails or is zero; a computed zero is not forced there, the byte check is the row's proof) |
| L2TP-U6-3 | "IPv6 receivers must discard UDP packets containing a zero checksum" | rfc8200 sec 8.1; rfc6935 sec 5; rfc6936 sec 4 req 5 | done | vbng-vpp #51, `bng-l2tp-input6` drops a zero UDP checksum, which `ip6-local` lets through; perf l2tp6-baseline byte check "a zero UDP checksum is dropped and counted (rfc8200 8.1)" |
| L2TP-U6-4 | "and should log the error" (a zero checksum received on a port not in zero-checksum mode) | rfc8200 sec 8.1; rfc6936 sec 4 req 8 | done | vbng-vpp #51, the drop is counted in `bng-l2tp-input6` as "dropped, zero UDP checksum over IPv6"; perf l2tp6-baseline byte check shows the counter move |
| L2TP-U6-5 | "protocols that use UDP as a tunnel encapsulation may enable zero-checksum mode for a specific port (or set of ports) for sending and/or receiving" | rfc8200 sec 8.1; rfc6935 sec 5 | n/a | the mode is not offered (ADR 0079 point 9) |
| L2TP-U6-6 | "Any node implementing zero-checksum mode must follow the requirements specified in" rfc6936 (section 4 for the node, section 5 for the protocol) | rfc8200 sec 8.1; rfc6935 sec 5 | n/a | the mode is not offered (ADR 0079 point 9) |
| L2TP-U6-7 | "IPv6 nodes SHOULD, by default, NOT allow the zero UDP checksum method for transmission." | rfc6936 sec 4 req 2 | done | vbng #564 with #558: no zero-checksum mode exists (ADR 0079 point 10); perf l2tp6-baseline byte check; tests/48-l2tp-switchover "The IPv6 Underlay Carries A Computed UDP Checksum" |
| L2TP-U6-8 | "An IPv6 sending node MAY use a calculated RFC 2460 checksum for all datagrams that it sends. This explicitly permits an interface that supports checksum off-loading to insert an updated UDP checksum value" | rfc6936 sec 4 req 1 | done | vbng #564 with #558: the checksum is computed, or handed to the interface where it offloads (ADR 0079 point 9); perf l2tp6-baseline; tests/48-l2tp-switchover "The IPv6 Underlay Carries A Computed UDP Checksum" (veth ports, so computed in software there; the offload is measured on the hardware hosts at the tag) |
| L2TP-U6-9 | "A transported protocol with a non-tunnel payload or one that encapsulates non-IP packets MUST have a CRC or other mechanism for checking packet integrity, unless the non-IP packet is specifically designed for transmission over a lower layer that does not provide a packet integrity guarantee." | rfc6936 sec 5 req 5 | n/a | binds a protocol that enables the mode; the mode is not offered (ADR 0079 point 9) |
| L2TP-U6-10 | "unlike IPv4, fragmentation in IPv6 is performed only by source nodes, not by routers along a packet's delivery path"; "a node may use the IPv6 Fragment header to fragment the packet at the source and have it reassembled at the destination(s)" | rfc8200 sec 4.5, sec 5 | done | vbng-vpp #51, `bng-l2tp-encap6` hands an outer packet above the path MTU to `ip6-frag` as its source, counted on the tunnel; perf l2tp6-baseline byte check "a 1500 octet packet for the subscriber leaves as fragments with a Fragment header, counted on the tunnel" |
| L2TP-U6-11 | "A node must be able to accept a fragmented packet that, after reassembly, is as large as 1500 octets."; an upper layer that depends on fragmentation "should not send packets larger than 1500 octets unless it has assurance that the destination is capable of reassembling packets of that larger size" | rfc8200 sec 5 | done | vbng-vpp #51, fragments addressed to us are reassembled by VPP's local reassembly before `bng-l2tp-input6`, and the fragments we send are of the path MTU; perf l2tp6-baseline byte check of the 1500 octet packet's fragments |
| L2TP-U6-12 | "source nodes SHOULD assign each unrelated transport connection and application data stream to a new flow" | rfc6437 sec 3 | done | vbng-vpp #51, a flow label per session from the tunnel's and the session's ids; perf l2tp6-baseline byte check "one value per session, another for another session" |
| L2TP-U6-13 | "The flow label in the outer packet SHOULD be set by the sending TEP to a 20-bit value in accordance with [RFC6437]. The same flow label value MUST be used for all packets in a single user flow, as determined by the IP header fields of the inner packet." | rfc6438 sec 3 | done | vbng-vpp #51, the session's label is written on every data packet of the session, so every user flow inside it has one value; perf l2tp6-baseline byte check "one value per session, another for another session" |
| L2TP-U6-14 | "The sending TEP MAY perform stateless flow label assignment" (the text names a hash of the inner header; one label per session keeps every user flow of the session on one value) | rfc6438 sec 3 | done | vbng-vpp #51, stateless: the label is computed once at session add with no inner parse; perf l2tp6-baseline byte check "one value per session, another for another session" |
| L2TP-V6-1 | "A router MUST silently discard any received Router Solicitation messages that do not satisfy all of the following validity checks": the IP Hop Limit is 255, the ICMP checksum is valid, the ICMP Code is 0, the ICMP length is 8 or more octets, all included options have a length greater than zero, and "If the IP source address is the unspecified address, there is no source link-layer address option in the message". Binds: UP, for a solicitation received inside an L2TP session | rfc4861 sec 6.1.1 | done | vbng-vpp #57, `bng-srg-l2tp-rs` with the ND node's checks; perf l2tp-baseline byte checks: a solicitation with hop limit 254, with a checksum that does not verify, with an option of length zero and from the unspecified source with a link-layer option is each dropped "failing rfc4861 validation" |
| L2TP-V6-2 | "a router sends advertisements in response to valid solicitations received on an advertising interface. A router MAY choose to unicast the response directly to the soliciting host's address (if the solicitation's source address is not the unspecified address), but the usual case is to multicast the response to the all-nodes group. In the latter case, the interface's interval timer is reset to a new random value, as if an unsolicited advertisement had just been sent". The advertising interface of an LNS session is the session's PPP link (PP-102). Binds: UP | rfc4861 sec 6.2.6, sec 3.2 | done | vbng-vpp #57; tests/46 "A Router Solicitation Inside The Session Is Answered Within Half A Second With Every Option" on the pty and the kernel path (the answer by multicast, no other RA for five seconds after it) |
| L2TP-V6-3 | "In all cases, Router Advertisements sent in response to a Router Solicitation MUST be delayed by a random time between 0 and MAX_RA_DELAY_TIME seconds. (If a single advertisement is sent in response to multiple solicitations, the delay is relative to the first solicitation.)" MAX_RA_DELAY_TIME is .5 seconds. Binds: UP | rfc4861 sec 6.2.6, sec 10 | done | vbng-vpp #57; tests/46 "A Router Solicitation Inside The Session Is Answered Within Half A Second With Every Option" |
| L2TP-V6-4 | "consecutive Router Advertisements sent to the all-nodes multicast address MUST be rate limited to no more than one advertisement every MIN_DELAY_BETWEEN_RAS seconds." MIN_DELAY_BETWEEN_RAS is 3 seconds. Binds: UP, per session | rfc4861 sec 6.2.6, sec 10 | done | vbng-vpp #57, the floor on the session's own RA state and one solicitation a second per session taken on the worker; tests/46 "A Flood Of Solicitations Gets One Advertisement In Three Seconds And The Rest Are Counted", "One Session's Flood Does Not Delay Another Session's Answer"; perf l2tp-baseline byte check: 250 solicitations, two answers 3008 ms apart, 247 over the limit |
| L2TP-V6-5 | "when responding to a Router Solicitation or while sending the first few initial unsolicited advertisements, a router SHOULD include all options so that all information (e.g., prefixes) is propagated quickly during system initialization." Binds: UP | rfc4861 sec 6.2.3 | done | vbng-vpp #57; perf l2tp-baseline byte check of the solicited frame (MTU, RDNSS and Prefix Information options); tests/46 "A Router Solicitation Inside The Session Is Answered Within Half A Second With Every Option" (the content equal to the unsolicited RA's) |
| L2TP-V6-6 | "Router Solicitations in which the Source Address is the unspecified address MUST NOT update the router's Neighbor Cache"; such a solicitation cannot be answered by unicast (6.2.6) and is a valid solicitation when it carries no source link-layer address option (6.1.1). Binds: UP | rfc4861 sec 6.2.6, sec 6.1.1 | done | vbng-vpp #57, the plugin keeps no neighbour cache; tests/46 "A Solicitation From The Unspecified Address Is Answered" |
| L2TP-V6-7 | The Source Link-Layer Address option "SHOULD be included on link layers that have addresses" in a solicitation and is "Only used on link layers that have addresses" in an advertisement; a PPP link has none (PP-101), so the solicited RA of an L2TP session carries no such option and one received in a solicitation is not read. Binds: UP | rfc4861 sec 4.1, sec 4.2 | done | vbng-vpp #57; perf l2tp-baseline byte checks: the solicited frame has no option of type 1, and a solicitation carrying one is answered |
| L2TP-V6-8 | "A router MUST NOT send Router Advertisements out any interface that is not an advertising interface." A member whose group is backup advertises on no link of the group, so it answers no solicitation of an L2TP session. Binds: UP | rfc4861 sec 6.2.2; TR-459 sec 4.4 | done | vbng-vpp #57 and vbng #564: perf l2tp-baseline byte check, no frame while the group is backup and the solicitation counted in the link's Backup column; tests/48-l2tp-switchover "A Solicitation After A Switchover Is Answered By The New Active Member" (up4 hands it to its RA sender and the call hears the advertisement, up3, backup, hands none) |
| L2TP-V6-9 | A Router Advertisement carries "In the M and O flags: the interface's configured AdvManagedFlag and AdvOtherConfigFlag, respectively." The flags of an LNS session's link say what its DHCPv6 serves, as a PPPoE link's do (PP-110, DH6-339). Binds: CP | rfc4861 sec 6.2.3, sec 6.2.1 | done | `TestTheLinksRaSetsMWithAnAddressSourceAndOAlways`; tests/46 "The Link's RA Sets M And O For A Session With An Address Pool" |
| L2TP-V6-10 | "If the server receives the message directly from the client and the source address in the IP datagram in which the message was received is a link-local address, then the client is on the same link to which the interface over which the message was received is attached." The link of a message received inside an L2TP session is that session (PP-105, DH6-15). Binds: CP | rfc8415 sec 13.1; rfc5072 Appendix A | done | `TestInBandDhcpv6IsServedOnTheSessionsBinding`, `TestADhcpv6SourceThatIsNotThePeersLinkLocalIsDropped`; tests/46 "dhcp6c Is Given An Address And A Delegated Prefix Inside The Session" on the pty and the kernel path |
| L2TP-V6-11 | "DHCP servers use DUIDs to identify clients for the selection of configuration parameters and in the association of IAs with clients"; "Clients and servers MUST treat DUIDs as opaque values and MUST only compare DUIDs for equality"; "A binding containing information about an IA is indexed by the tuple <DUID, IA-type, IAID>". No rule of the server reads a link-layer address, and a DUID of a type that holds none (DUID-EN, DUID-UUID) is served as any other (DH6-8, DH6-14). Binds: CP | rfc8415 sec 11, sec 4.2 | done | `TestAClientWithADuidThatHoldsNoLinkLayerAddressIsServed`, `TestANewDuidOnTheSessionTakesTheBindingOver`; tests/46 "The Binding Survives A CP Restart And A Renew Is Answered" |
| L2TP-V6-12 | The Client Link-Layer Address option is a relay agent's ("DHCPv6 relay agents ... MAY include the link-layer source address of the received DHCPv6 message"); it "is not necessary in the case where the DHCPv6 server is connected to the same network link as the client". A server on a PPP link, which has no link-layer address, neither needs nor makes one. Binds: CP | rfc6939 sec 5, sec 6 | done | `TestAClientWithADuidThatHoldsNoLinkLayerAddressIsServed` (no MAC is stamped on the message; the shared server `ServePPP` reads none) |
| L2TP-V6-13 | "the server unicasts the Advertise or Reply message directly to the client using the address in the source address field from the IP datagram in which the original message was received. The Advertise or Reply message MUST be unicast through the interface on which the original message was received." The reply to a message received inside an L2TP session is sent into that session, to the client's link-local (DH6-130). Binds: CP | rfc8415 sec 18.3.10 | done | `TestInBandDhcpv6IsServedOnTheSessionsBinding` (the reply injected at the session entity from the group's link-local to the client's source); tests/46 "dhcp6c Is Given An Address And A Delegated Prefix Inside The Session" |
| L2TP-V6-14 | A Router Solicitation's source is "An IP address assigned to the sending interface, or the unspecified address"; one from a global address is a valid solicitation. Binds: UP | rfc4861 sec 4.1, sec 6.2.6 | deferred | ADR 0087 point 28: the decap looks for a solicitation in its link-local and unspecified source branches only, so one from a global source is forwarded and not answered, and no forwarded packet pays for the test. The session still gets its periodic RA. Reopened by a CPE seen soliciting from a global address |

## Options the spec leaves open, and the choice

The sentence of the text that leaves each choice is quoted in
"Appendix: the text behind each option". The ledger above is written
against the requirements only; nothing in it depends on a choice
made here.

### Decided by Brandon, 2026-12-01 (question tool)

- **D1. A tunnel belongs to exactly one SRG and its endpoint is the
  group's.** The tunnel's local address is a group-owned address
  that the active member advertises with the machinery that already
  moves the group's prefixes (ADR 0038, `SrgPrefix`); the tunnel and
  its sessions are projected to every member; the peer never sees a
  switchover. A LAC therefore holds one tunnel per (LNS, group, and
  Tunnel-Assignment-ID when RADIUS names one). This extends TR-459
  4.4, which leaves LAC and LNS resilience for further study, so it
  is documented as an extension and capability-advertised (rule 3).
  Rejected: tunnels pinned to one UP (Nokia's documented model; the
  non-resilient default rule 10 bans), and one tunnel per member
  with re-signalling (a protocol-specific HA path).
- **D2. The control channel is journaled.** A tunnel record kind in
  the journal (ADR 0031) holds the tunnel's identity, Ns, Nr and the
  unacknowledged queue, written before a message is sent or
  acknowledged ("durable before visible"). A new leader continues
  every established tunnel with the exact sequence state, with any
  peer. The cost is one journal write per control message. rfc4951
  is deferred: none of bngblaster, xl2tpd or accel-ppp implements
  it, so it could not be proven on the rig; the L2TP-FO rows carry
  the reopening condition (a peer that advertises the Failover
  Capability AVP and an operator who needs recovery beyond the
  journal). Rejected: rfc4951 alone, dropping tunnels at takeover
  (breaks ADR 0055's no flap), Ns and Nr in Redis (ADR 0031 point 3
  does not admit state whose loss ends sessions).
- **D3. One l2tp component, and the circuit seam.** One CP component
  owns the control channel, the tunnels and their entities for both
  roles. LNS: a configured tunnel group is an attachment circuit
  with an L2TP transport and an L2TP arrival (the rule 9 seam: one
  member in each oneof, capability gated), so an LNS session gets
  its `ac_id`, subscriber profile, key and group the way every other
  session does and the core keeps its shape. LAC: `AuthResult` gains
  a generic tunnel set, and the pppoe frontend hands an
  authenticated session to the l2tp component instead of going to
  IPAM and IPCP. Rejected: two frontends with a channel each, and a
  core that learns a circuitless arrival.
- **D4. The peer's timeout bounds a CP outage.** TR-459 defines no
  Hello offload, and the CP answers every Hello (R-43, R-44). A
  tunnel survives a CP outage for the peer's Hello interval plus its
  retransmission cycle (about 31 s at the recommended timers), and
  the CP takeover of ADR 0055 must fit inside that. This is a stated
  limit of the feature, unlike PPPoE and IPoE whose sessions outlive
  the CP (ADR 0003). No Ns or Nr on the UP. Rejected: a
  capability-advertised Hello responder on the UP.
- **D5. One bng_l2tp plugin.** One plugin owns the tunnel table, the
  UDP 1701 data input and the encap, with a mode per session
  (bridged to a PPPoE session, or PPP terminated) and two capability
  flags. The LAC bridge reaches bng_pppoe through next arcs by node
  name. ADR 0005's map stands; the open item in questions.md closes.
- **D6. Both underlay families in the first build.** IPv4 and IPv6
  tunnel endpoints, each with its lab cases and its performance
  rows. Brandon chose this over "IPv4 first, IPv6 capability gated",
  which was the recommendation. rfc8200's rule for the UDP checksum
  over IPv6, and rfc6935 and rfc6936 on zero checksums for tunnels,
  are not in the corpus: they are fetched and read before the
  plugin's design fixes the checksum option for IPv6 (rule 3).
- **D7. Proxy AVPs: the LAC sends, the LNS renegotiates, each a
  leaf.** LAC profile default: send the proxy LCP and proxy
  authentication AVPs (what Cisco, Juniper and wholesale LNSs
  expect; it lets the LNS skip a round). LNS profile default: do not
  trust them, run LCP and authentication itself (the safe reading of
  rfc2661 9.5, and what xl2tpd and accel-ppp do). rfc2809's SHOULD
  NOT on forwarding with user-based tunnelling (L2TP-RAD rows) is
  why the LAC leaf exists; the operator who follows rfc2809 turns
  it off.
- **D8. LNS selection: preference, then fewest sessions, with a dead
  time.** The tunnel set comes from RADIUS (rfc2868, ordered by
  Tunnel-Preference) or from a local profile. Among equal
  preferences the LNS with the fewest sessions from this CP is
  chosen, ties broken by a per-admission rotation so a fresh box
  does not load the first name. A peer that times out or refuses is
  skipped for a configurable dead time and the next in the set is
  tried (rfc2661 error code 7; the parity plan's denylist). The
  session limit per tunnel is a leaf. This is the "LNS pool
  balancing (WP10)" ADR 0065 deferred.
- **D9. All four extension RFCs are in the first build.** rfc5515
  (access line AVPs in the ICRQ, read by the LNS into the AAA
  request; no CSUN from a LAC whose line information comes from
  PPPoE tags, as its sec 3 requires), rfc3145 (the PPP Disconnect
  Cause Code in a CDN, mapped to and from the terminate cause),
  rfc3437 (LCP Want Options and Allow Options in the ICCN, the SLI
  from an LNS that honours them) and rfc3308 (the control and
  session diffserv AVPs). Brandon added rfc3437 and rfc3308 to the
  two recommended. No oracle read sends or checks the rfc3437 or
  rfc3308 AVPs, so their proof is Go tests against the RFC text
  until a peer that implements them is on the rig; the Exit section
  says so.
- **D10. Tim Raphael's osvbng-vpp 75a46a5 is not carried.** The commit
  (session teardown reorder and `sup_sw_if_index` parenting in
  `osvbng_pppoe.c`, the file that hosts v0's LAC bridge hooks) joins
  the external contributions listed in osvbng's CLAUDE.md. It is GPL
  plugin code, which osvbng-vpp cannot take (Apache-2.0, ADR 0085 point
  3); the LAC bridge and the teardown are written fresh.

### What follows from D1 to D10 without a further choice

- The tunnel ids and session ids are chosen by the CP, never by a
  UP, so they mean the same on every member (rule 5).
- Our UDP port is always 1701, as initiator and as responder. rfc2661
  8.1 allows it, bngblaster talks 1701 to 1701 only, and one fixed
  local port is what lets the punt node and the data input match on
  the destination port. The peer's port is learned from the SCCRQ
  or the SCCRP and then held for the tunnel's life (8.1); it is
  never assumed (v0 defect 18). The contract's `local_port` goes.
- An SCCRP from a source port other than 1701 is accepted (8.1;
  rfc3193 4.2 makes it a MUST for the initiator). An SCCRP from
  another address is not: rfc2661 does not provide for it. A StopCCN
  with result 2, error 7 and an address in the message (rfc3193
  4.2.3) is an ordinary StopCCN and the next LNS is tried.
- Outgoing calls do not exist here: there is no bearer to dial on.
  An OCRQ is answered with a CDN; the outgoing-call rows are n/a.
- rfc3193's IPsec rows are n/a: protecting the underlay is outside
  this feature.
- The PPP engine leaves `internal/cp/pppoe` for a package both
  frontends use, with the per-transport differences (framing, ACFC,
  PFC, the MRU ceiling, proxy input) as its inputs. research/pppoe.md
  already says the library is shared; the tree does not have it.

### The data channel

| Option | Choice | Why, and where it is set |
| --- | --- | --- |
| PPP address and control octets, transmit | Always 0xFF 0x03 before the protocol field | The only form every peer read accepts; bngblaster misparses a frame without them. Fixed, not a leaf |
| PPP address and control octets, receive | Decided per packet by looking at the first two octets (rfc1662 3.2), as the Linux kernel does; a compressed protocol field is accepted when the PPP engine agreed PFC | A peer on a pty changes form when LCP opens (xl2tpd). `ppp_hdr_skip` leaves the contract (v0 defects 25, 26) |
| ACFC and PFC in LCP, LNS role | ACFC accepted from the peer and never applied on transmit; PFC rejected | Accepting ACFC costs nothing given the receive rule; rfc2516's ban is PPPoE's and does not bind L2TP. A PPP engine input per transport |
| Length bit on data | Not sent; accepted | No peer read needs it; the kernel never sends it |
| Priority bit | Set on the PPP control frames the CP injects and on offloaded LCP echoes (rfc2661 3.1 "should"); ignored on receive | PPP control from a session already leaves the data path at the punt |
| Offset | Never sent; a received offset pad is skipped | Juniper documents up to 16 octets |
| Data sequencing, LNS role | Not enabled by us; honoured when the LAC sends Sequencing Required (Ns on every data message) | rfc2661 5.4 gives the LNS the choice; the AVP is M=1, so the alternative is refusing the call |
| Data sequencing, LAC role | Sequencing Required never sent; Ns sent while the LNS's last data message carried Ns, stopped when it did not (5.4 MUST) | Required behaviour, not a choice |
| Data sequencing, receive | Ns parsed; no reordering, no drop; Nr ignored (3.1) | 5.4 "may use". The transmit counter is per session on the serving UP and restarts at a switchover: a peer that reorders by Ns can discard until it resynchronises. Stated limit; rfc4951 3.2.3 is the standard remedy and is deferred with it. Advertised as a capability |
| UDP checksum on data | A profile leaf, on by default; always on for control. Over IPv6 always on, data and control, and a received zero is dropped (Brandon, 2026-12-02, ADR 0079 point 9): the leaf acts on IPv4 tunnels only | rfc2661 8.1: off is the option, on the recommendation. rfc8200 8.1 makes it mandatory over IPv6 and no text enables rfc6936's zero-checksum mode for L2TP (L2TP-U6 rows, "The UDP checksum and the flow label over IPv6"). v0 sent zero with no option (defect 22) |
| DF bit, outer IPv4 id | DF a profile leaf; the id is not a constant zero when DF is clear | v0 defect 23 |
| MTU | The LAC negotiates the subscriber's MRU by the pppoe profile as today and adds nothing; the tunnel overhead is the operator's core MTU to carry. The LNS's PPP MRU ceiling is an L2TP profile leaf; the MSS clamp applies to LNS sessions (ADR 0043) | rfc2661 8.1 MAY; v0 had none (defect 31) |
| CRC error to the client, WEN | Not done, not sent | No asynchronous access behind PPPoE |
| Encapsulations other than UDP | None | rfc2661 8.2 MAY |

### The UDP checksum and the flow label over IPv6

Added for vbng #543 from rfc8200, rfc6935, rfc6936, rfc6437 and
rfc6438, read in full from `specs/rfc` on 2026-12-02. The rows are
L2TP-U6-1 to L2TP-U6-14; the choices are ADR 0079 points 9 to 11.

- rfc8200 8.1 makes the checksum mandatory for a sender over IPv6
  and a zero checksum a discard at the receiver. The exception is
  for "protocols that use UDP as a tunnel encapsulation", which
  "may enable zero-checksum mode for a specific port", and a node
  that does must follow rfc6936.
- rfc6935 section 5 is the same rule as an update of rfc2460. It
  names AMT, LISP and Softwires as the cases studied. "L2TP",
  rfc2661, rfc3931 and port 1701 occur in none of rfc8200, rfc6935
  and rfc6936. rfc6936 3.4 says the update "modifies only IPv6
  nodes that implement specific protocols designed to permit
  omission of a UDP checksum".
- rfc6936 section 4 keeps the default at discard, per port, with
  transmit off by default, and its section 5 requirement 5 asks a
  protocol that carries non-IP packets for an integrity check of its
  own. An L2TPv2 data message carries PPP.
- rfc6935 section 5 says middleboxes "MUST follow requirements 9,
  10, and 11" of rfc6936 section 5, which has ten numbered
  requirements; its middlebox ones are 8, 9 and 10. A defect of the
  text, binding nobody here.
- rfc2661 8.1 does not mention IPv6 and defines no negotiation of
  the checksum.
- VPP 26.06 (c3200b88dc46): `ip6-local` accepts a UDP packet with a
  zero checksum and drops a bad non-zero one before a port node
  runs (ip6_forward.c 1521 to 1523 and 1559), so the discard of
  L2TP-U6-3 is the plugin's to make. vxlan, gtpu and geneve compute
  the outer IPv6 checksum in software with zero replaced by 0xFFFF.
- Linux 6.8: the IPv6 checksum is sent unless
  `L2TP_ATTR_UDP_ZERO_CSUM6_TX` is set and a zero is refused unless
  `L2TP_ATTR_UDP_ZERO_CSUM6_RX` is (net/l2tp/l2tp_netlink.c,
  net/ipv6/udp.c 1008); pppol2tp sets neither. accel-ppp, xl2tpd
  and bngblaster's LNS are IPv4 only; xl2tpd and bngblaster send a
  zero checksum over IPv4.
- The flow label. rfc6437 section 3 and rfc6438 section 3 are the
  two SHOULDs of L2TP-U6-12 and L2TP-U6-13. rfc6936 1.3.5 notes
  that a random label per flow needs state at a tunnel ingress and
  "this complexity may not be desirable". No L2TPv2 implementation
  read sets the outer label; Linux's l2tp code sets none.

| Option | Choice | Why |
| --- | --- | --- |
| UDP checksum over IPv6, transmit | Always computed, data and control | L2TP-U6-1, L2TP-U6-7; Linux's default |
| UDP checksum over IPv6, receive | Zero dropped and counted by bng_l2tp, non-zero verified | L2TP-U6-3; VPP does not make the discard |
| rfc6936 zero-checksum mode | Not offered | No text enables it for L2TP, the payload is PPP, no operator asked. Reopened by one who does, with rfc6936 sections 4 and 5 answered |
| Outer IPv6 flow label | One label per session from the ids, one per tunnel for control | L2TP-U6-12 to L2TP-U6-14 with no inner parse and no state |
| Outer IPv6 packet above the path MTU | Fragmented by us as the source and counted | L2TP-U6-10; the outcome of IPv4 with DF clear (ADR 0075) |

### AVPs we send

| Option | Choice | Why, and where it is set |
| --- | --- | --- |
| M bit on rfc2661 AVPs | Exactly the value rfc2661 gives each | accel-ppp refuses anything else |
| M bit on every AVP from another RFC | 0 | rfc2661 4.2, rfc5515 sec 5, rfc3437 sec 2; bngblaster and xl2tpd end the exchange on an unknown M=1 AVP |
| Unknown message type | M clear: acknowledged and ignored; M set: the tunnel is cleared | rfc2661 4.4.1 |
| Unknown AVP | M clear: ignored; M set: the session or the tunnel is cleared with result 2 and error 8 | L2TP-21 to L2TP-23; v0 defect 14 |
| Hidden AVPs, receive | Always unhidden when the tunnel has a secret | rfc2661 4.3; v0 failed the whole message (defect 13) |
| Hidden AVPs, transmit | A profile leaf, default: the proxy authentication AVPs are hidden whenever the tunnel has a secret, nothing else; no padding; one 16 octet Random Vector per message | 4.4.5 recommends hiding a cleartext password; Nokia's "sensitive". What a LAC does with a PAP password on a tunnel with no secret is ADR 0077 point 5: no proxy authentication AVP is sent for that session unless a leaf allows the cleartext |
| Tunnel authentication | A secret on the tunnel means we challenge (in the SCCRQ as initiator, in the SCCRP as responder) and require the response; no secret means no Challenge, and a peer's Challenge is refused with a StopCCN. Challenge of 16 random octets | bngblaster requires the Challenge when it holds a secret; Juniper sends it. The secret is a profile secret or Tunnel-Password |
| Host Name | A mandatory profile leaf; Tunnel-Client-Auth-ID from RADIUS overrides it | Refuse, never default, as AC-Name. v0 sent the constant "osvbng" |
| Vendor Name, Firmware Revision | "veesix ::networks" and the build's version, both M=0 | The brand rule; 4.4.3 MAY |
| Protocol Version | 1.0; a reply with another version ends the attempt | 4.4.3 |
| Framing Capabilities | Sync and async both set | What bngblaster and xl2tpd send; a peer that offers only one still matches |
| Bearer Capabilities | Sent with neither bit set | 4.4.3: a sender that places no outgoing calls sets both to 0 or omits it; present for peers that expect the AVP |
| Bearer Type in the ICRQ | Sent with neither bit set | 4.4.4 names this as valid for a call not received over a physical link |
| Framing Type in the ICCN | Sync | PPPoE carries no asynchronous framing |
| Tie Breaker | Sent in every SCCRQ, 8 random octets; the 4.4.3 rules applied on receive, and a retransmitted SCCRQ matched to its tunnel by peer and Assigned Tunnel ID | M=0, so harmless to a peer that ignores it; v0 opened a second tunnel (defect 6) |
| Receive Window Size | A profile leaf, default 4; the peer's value read and never exceeded, 4 assumed when absent | The protocol's own default; v0 never read the peer's (defect 3) |
| Tunnel and session ids | Random, non zero, unique per (instance, local address) and per tunnel, chosen by the CP, an id quarantined after release | rfc2661 9.1 SHOULD; rfc4951 3.3's least recently used hint; v0 defects 10 and 21 |
| Call Serial Number | A journaled increasing counter; also the Acct-Tunnel-Connection value | 4.4.4; rfc2867 sec 2 SHOULD |
| Calling Number, Called Number, Sub-Address | Each a profile format string over the session's evidence (the aaa component's variables); unset means the AVP is not sent | 4.4.4: the two administrators agree the content. Nothing invented (rule 8a) |
| Tx and Rx Connect Speed | The session's line rates when it has them (PPPoE tags, RADIUS), else the profile's connect-speed leaves, which the module requires | Tx Connect Speed is mandatory in the ICCN; rfc5515 sec 4 calls the value LAC local policy |
| Physical Channel ID | Not sent | A node-local handle by nature (rule 5); "logging purposes only" |
| Private Group ID | Sent when RADIUS returns Tunnel-Private-Group-ID; received by the LNS as an input to the AAA request | 4.4.4 MAY |
| Q.931 Cause Code | Not sent; ignored on receive | No circuit-switched bearer |
| Result and error codes where the text names none | One table in the design doc, each code cited to 4.4.2; a received error 7 moves to the next LNS | v0's CDN codes were off by one from 8 (defect 16) |
| rfc5515 AVPs | Agent-Circuit-Id, Agent-Remote-Id and the rates held, in the ICRQ, M=0, filtered by a profile leaf-list; no Connect Speed Update Enable from the LAC, so no CSUN, and a CSURQ naming a session we did not enable is not answered for it (sec 4.2); the LNS reads the AVPs into the AAA request and applies a CSUN's rates to the session | rfc5515 sec 3 and 4 MUSTs; bngblaster asserts the ICRQ's AVPs |
| rfc3145 AVP | Sent in every CDN that ends a PPP session for a PPP reason, one copy; read into the terminate cause | D9 |
| rfc3437 AVPs | LCP Want Options and LCP Allow Options in the ICCN from what the pppoe profile allows, M=0; an SLI carrying the LNS's result applied to nothing on a PPPoE access and recorded | D9; a PPPoE link has no ACCM to change |
| rfc3308 AVPs | Control Connection DS in the SCCRQ and SCCRP and Session DS in the ICRQ and ICRP from profile leaves; a peer that omits them is continued with (the leaf says continue or stop) | D9; the PHB to DSCP map is the operator's |

### Tunnel and session policy

| Option | Choice | Why, and where it is set |
| --- | --- | --- |
| When the LAC answers the call | The LAC negotiates LCP and authenticates first, and AAA names the LNS | rfc2661 6.6's second alternative; TR-459 4.5.22 step 9 |
| What makes a peer's SCCRQ acceptable (LNS) | It matches a configured tunnel group by network instance, local address and peer (address or prefix, and Host Name when the group names one), the group's limits are not reached and the group is served here | TR-459 4.5.24 step 2; v0 allocated state for any sender (defect 32) |
| Tunnel sharing | One tunnel per (peer, group), split further by Tunnel-Assignment-ID when RADIUS sends one; a session without the attribute never joins a named tunnel | D1; rfc2868 3.7; v0 opened one per subscriber (defect 20) |
| Session limit per tunnel, tunnel limit per peer | Profile leaves; the protocol's 65535 where unset | rfc2661 5.0 states none |
| An empty tunnel | Closed at once unless the profile's idle time says to hold it | 5.6 "typically is"; 7.6 leaves it to the implementation |
| Closing a tunnel | A StopCCN alone, no CDN per session | 5.7 |
| After a StopCCN, sent or received | The tunnel's state is kept, and acknowledgements sent, for one full retransmission cycle computed from the profile's timers | 5.7, 5.8; v0 never acknowledged one (defect 8) |
| Retransmission exhausted | The tunnel and every session on it are cleared through the one teardown routine, with accounting, and the peer enters its dead time | 5.8 MUST; v0 defect 4 |
| RADIUS and the local profile | A tunnel set from RADIUS wins over the circuit's profile; an Accept with a tunnel set on a circuit with no LAC profile, or naming no type we support, is treated as a Reject | rfc2868 3.1 (L2TP-RAD rows); nothing guessed |
| Tunnel-Server-Endpoint as an FQDN | Dotted decimal and IPv6 literals in the first build; an FQDN is refused and counted | rfc2868 3.3: MUST the first, SHOULD the second. The SHOULD is a recorded gap, reopened by an operator whose RADIUS sends names |
| Tunnel accounting | The rfc2867 attributes on the session's Start, Interim and Stop; Tunnel-Link-Start and Tunnel-Link-Stop per session behind one leaf of the radius policy; Tunnel-Start and Tunnel-Stop per tunnel deferred (Brandon, 2026-12-01, ADR 0074 points 10 and 11, replacing this table's first choice: there is no accounting profile and no record path without a subscriber) | rfc2867 MAY; v0 defined the attributes and used none |
| Where the subscriber is authenticated | At the LAC always (it is how the LNS is found); at the LNS by D7's leaf | rfc2809 sec 4 allows single and dual |
| LNS addresses | The Allocator and the subscriber profile of the tunnel group's circuit, as for a PPPoE session | D3 |

### The reliable control channel

| Option | Choice | Why, and where it is set |
| --- | --- | --- |
| Hello | Sent after the profile's interval (default 60 s) with no control message received from the peer; data is not counted and no UP reports activity per tunnel (Brandon, 2026-12-01, ADR 0070 point 4, replacing this table's first choice of a per-tunnel activity report) | rfc2661 5.5, 6.5; the recommended default. bngblaster and xl2tpd send on a fixed period, which a receiver must simply answer |
| Retransmission | First interval 1 s, doubling, cap 16 s, 5 retransmissions, each a profile leaf with the cap refused below 8 s; the count is two leaves, one for an established tunnel and one for a tunnel not yet established, both 5 (ADR 0076 point 5) | 5.8's recommended values and its floor; v0 counted the first send and read no leaf (defect 4) |
| Out of order messages | Discarded and acknowledged with the current Nr | 5.8 allows either; no queue to journal |
| ZLB timing | Piggybacked when a message is queued for the peer, else sent after a short delay (a constant of the component) | 5.1, 5.8 state no delay |
| Slow start and congestion avoidance | Appendix A as written | 5.8 SHOULD; v0's avoidance branch was slow start (defect 5) |
| Malformed control message | A malformed header is discarded and counted; an invalid message clears the tunnel with a logged reason | 7.1 |
| L2TPv3 | A packet with Ver other than 2 is discarded; v3 AVPs with M clear in a Ver 2 SCCRQ are ignored and the answer is v2 | rfc2661 3.1; rfc3931 4.7.3 |
| Structure | One owner goroutine per tunnel; nothing shared | 7.3 "should" not serialise across calls; v0 drove one channel from four goroutines with no lock (defect 2) |

### IPv6 inside an LNS session: the solicited RA and DHCPv6 (vbng #593)

Added on 2026-12-05 for vbng #593, from rfc4861 6.1.1, 6.2.1 to
6.2.6 and 10, rfc5072, rfc8415 4.2, 11, 13.1 and 18.3.10 and rfc6939
5 and 6, all in `context/research/specs/rfc/`. The rows are L2TP-V6-1
to L2TP-V6-13. The rules shared with a PPPoE link are the rows of
research/pppoe.md (PP-100 to PP-106) and research/dhcpv6-ipoe.md
(DH6-1 to DH6-233, the engine) and are not repeated.

What the tree held before the issue, read at osvbng a71de7e and
osvbng-vpp 84b87f8:

- bng_l2tp's decap already punts a UDP datagram to port 547 as a PPP
  frame that names the session (`bng_l2tp_input.c`, the rule
  bng_pppoe has, since vbng #558). The LNS frontend dropped it
  (`lnsSession.IPv6`). ADR 0087 point 16 said it did not leave the
  decap; that was wrong for DHCPv6 and right for the solicitation.
- A Router Solicitation from a link-local or unspecified source
  takes the decap's `decap6` exit into `ip6-input` on the underlay
  interface. bng_srg tells a PPP link by the PPPoE ethertype in
  front of the packet, so it never sees one from a tunnel.
- The DHCPv6 engine keys a binding by the subscriber key and keeps
  the DUID and the IAID per arm. Nothing in it reads a MAC. The
  pppoe frontend stamps one on the message and nothing reads it.
  The lease record and the `Dhcpv6Evidence` hold no MAC.
- The l2tp profile already carries the `ipv6` container the pppoe
  profile has, and the pools are the subscriber profile's.

| Point | Choice | The text that leaves it open |
| --- | --- | --- |
| DHCPv6's way to the CP | The PPP punt that exists. No punt class of its own, no contract change | rfc8415 13.1: a message with a link-local source is on the link it arrived on, which the punt's session names |
| The client's identity with no MAC | The DUID and IAID inside the session's binding, as on a PPPoE link. No Client Link-Layer Address is made up | rfc8415 11: a DUID is opaque; rfc6939 6: the option is a relay's and not needed on the client's link |
| M and O | M when the session has an IA_NA source (the subscriber profile's `ipv6-pool`, or an address or pool from AAA), O always: the pppoe rule | rfc4861 6.2.1: both are the interface's configured flags |
| A session with no SLAAC source | Served, not refused: IPv6CP opens and the addresses come by DHCPv6, as on a PPPoE link | ADR 0087 point 16 refused it only because DHCPv6 was not served |
| The answer to a solicitation | Multicast to all-nodes into the session after 0 to 0.5 s, the session's timer reset, as on a PPPoE link | rfc4861 6.2.6: "A router MAY choose to unicast the response ... but the usual case is to multicast" |
| The multicast floor | One per MIN_DELAY_BETWEEN_RAS per session. The session is the link; nothing wider shares the floor | rfc4861 6.2.6 states it per advertising interface and assumes one link per interface |
| The intake limit | One solicitation a second per session, counted on the worker, the rest dropped and counted | A mechanism of ours: a host's own retries are RTR_SOLICITATION_INTERVAL (4 s) apart |
| The oracle | pppd with the kernel's SLAAC as before, wide-dhcpv6-client (`dhcp6c`) for IA_NA and IA_PD, a scripted solicitation on the PPP interface | - |

The scope of every limit is one subscriber. v0 learned why (osvbng
#51): VPP's own RA code kept MIN_DELAY_BETWEEN_RAS per interface,
4000 QinQ subscribers on one S-VLAN shared it, and ten subscribers
took 30 seconds. rfc4861 6.2.6 assumes an interface is one link. On
an LNS each session has its own RA state in bng_srg, so the floor
and the intake limit are the session's. The same reading of the
IPoE path found a limit that is not (vbng #599).

v0 served neither inside a tunnel: its plugin sent 0x0057 to the
FIB, and IA_NA and prefix delegation were allocated and routed with
no RA or DHCPv6 sent (defect V0-L2TP-30). On PPPoE it keyed its
local leases by DUID and ignored a changed DUID on an established
session; here a new DUID or IAID on the session takes the binding
over (DH6-14).

Rule 9: the frontend calls the engine the pppoe frontend calls, and
no core file changes; the solicitation reaches bng_srg by a next
arc found by node name, so a UP with no bng_srg drops and counts
it, and a non-VPP UP answers a solicitation however it likes under
the `nd_offload` capability it already advertises. Rule 10: the
binding is in the journal and the session is on every member; a
backup member answers no solicitation (L2TP-V6-8) and the driver
drops a backup member's punt; after a switchover the new active
member's RA state answers and a Renew is served from the same
binding. The two-UP lab proof is tests/48's (vbng #564).

### Status of the ledger rows these choices close

- n/a, with the reason in the row: the outgoing call rows (L2TP-48,
  49, 70, 71, 73, 75, 102, 144, 145, 146, 178 to 181), the telephone
  bearer rows (L2TP-64, 167), the IPsec rows (L2TP-SEC-1, 3, 5, 8, 9,
  10) and the rows that bind another party (L2TP-RAD-49, 50,
  L2TP-V3-5).
- deferred, with the reopening condition in the row: L2TP-FO-1 to
  L2TP-FO-31 (D2); and, set with design/l2tp.md (vbng #549) from
  what ADR 0074 and ADR 0078 decided: L2TP-RAD-23, 24, 25, 28 and
  30, L2TP-AL-4 and L2TP-DS-8. L2TP-AL-12 is n/a by ADR 0078 point
  4. L2TP-TR-17 stays open, its reason vbng #547 (ADR 0080 point 9).
- open until its implementation issue sets it done with its tests:
  everything else, the WEN, SLI, Call Errors and ACCM rows included
  (L2TP-93, 94, 148, 149): a third party's LNS may send an SLI, and
  rfc3437 uses it.
- open with a part proven (vbng #560, ADR 0084 point 14): a row
  whose requirement binds more than the issue that reached it built
  stays open, and its evidence cell says what is proven with its
  tests and which issue holds the rest. L2TP-149 (vbng #563),
  L2TP-RAD-9, 13, 14, 20, 21 and 31 (vbng #562) and L2TP-RAD-48 and
  L2TP-TR-8 (vbng #561) are written so. The status has no "done for
  the LAC": a row is done when the whole requirement is. L2TP-RAD-48
  and L2TP-TR-8 are done with vbng #561, which proved the LNS's half
  of each.

## TR-459, the tree and the design memory: conventions

Paths in the three sections that follow are relative to the osvbng
worktree root; `context/` is osvbng-context and `vpp/` is osvbng-vpp, at
the pins named in Sources read. TR-459 is quoted from
`context/research/specs/tr-459.md`, whose text breaks some tokens
("L 2 TP", "IpoE"); the quotes close those gaps and change nothing
else.

## TR-459 on L2TP

### Where L2TP sits in the document

- LAC and LNS are MS-BNG functions the DBNG must keep. Table 1
  lists "L2TP Access Concentrator (LAC)" and "L2TP Network Server
  (LNS)", each as "PPP based wholesale retail function"
  (tr-459.md:1456-1466). Table 3 lists the A10 stack "L2TP" as
  "L2TP handoff to LTS or LNS" (tr-459.md:1592).
- Call flows: 4.5.22 LAC immediate (tr-459.md:6137-6320), 4.5.23
  LAC delayed (6325-6475), 4.5.24 LNS PPPoEv4 immediate
  (6480-6723), 4.5.25 LNS PPPoEv4 delayed (6728-6866), 4.5.26 and
  4.5.27 LNS dual stack (6871-7261), 4.5.42 to 4.5.44 terminations
  (9221-9538), Appendix A.4 (18337-18357), Appendix I.4 to I.6
  alternative delayed flows (19035-19535).
- PFCP use cases: 6.5.4 LAC (13487-13550), 6.5.5 LNS
  (13552-13615). IEs: 6.8.6 L2TP Tunnel grouped IE (17089-17132),
  6.9.3 BBF Outer Header Creation (17415-17479), 6.9.4 BBF Outer
  Header Removal (17555-17574), 6.9.10 L2TP Tunnel Endpoint
  (17708-17749), 6.9.11 L2TP Session ID (17751-17767), 6.9.12
  L2TP type (17772-17790). Feature flags LAC and LNS in the BBF UP
  Function Features (17288-17297, 17322-17328).
- TR-459.2 (CGNAT) adds nothing about L2TP beyond naming "LNS
  subscriber session" as a session kind NAT applies to and
  carrying the L2TP Tunnel IE in its traffic endpoint table
  (tr-459.2.md:1622, 1635, 1723). No later issue is in the corpus.
- TR-101 and TR-178 state no LAC or LNS requirement for a BNG.
  TR-101 only says the Access Node need not include "BRAS
  functionalities such as LAC or PTA" (tr-101.md:1122). TR-178
  mentions L2TP once, as a wholesale model (tr-178.md:1019).
- No BBF YANG file under `context/research/specs/bbf` mentions
  L2TP (`grep -il l2tp` returns nothing there).

### Who does what (the split)

- The CP runs the whole L2TP control channel. Every control
  message crosses the CPRi in both directions through the UP.
  LAC, 4.5.22 step 12: "The DBNG-CP exchanges
  Start-Control-Connection-Request (SCCRQ),
  Start-Control-Connection-Reply (SCCRP),
  Start-Control-Connection-Connected (SCCCN), and Zero-Length
  Body (ZLB) with the LNS via the DBNG-UP through the CPR
  interface." (tr-459.md:6300-6302). Step 13 says the same for
  ICRQ, ICRP, ICCN and ZLB (6303-6304). LNS, 4.5.24 steps 1, 4
  and 8 say the same toward the LAC (6694-6708).
- The redirect is per tunnel and is programmed over the SCi
  before the exchange. LAC step 10: "The DBNG-CP programs the
  redirection of the L2TP control packets coming from the LNS
  towards the DBNG-CP itself over a per-tunnel CPR interface. As
  explained in section 6.5.4, this per-tunnel CPR interface is
  programmed bidirectionally by the DBNG-CP on the DBNG-UP."
  (6295-6297). Steps 10 to 12 "would be omitted if a prior L2TP
  tunnel exists between the LAC and the LNS" (6294).
- On the LNS the first SCCRQ arrives on the default redirect
  rule, then the CP narrows it. 6.5.5: "After DBNG-UP and DBNG-CP
  association, a default PFCP rule is installed to redirect new
  L2TP control message for tunnel setup from DBNG-UP to DBNG-CP."
  (13555-13556). 4.5.24 step 2: the CP "programs the DBNG-UP
  control packet redirect rules to send L2TP control message
  towards the DBNG-CP to only accept particular tunnels"
  (6696-6698). Step 6: after the ICRQ the CP "can send a session
  establishment request to the DBNG-UP to ensure only known L2TP
  session are accepted" (6703-6705).
- The tunnel endpoint IP lives on the UP. 6.9.10: the IPv4 or
  IPv6 address is "the L2TP IPv4 local terminating address"
  (17745-17749). The CP may let the UP pick it: the CH flag is set
  "if the DBNG-UP function supports the allocation of L2TP tunnel
  IP address and the DBNG-CP function requests the DBNG-UP
  function to assign the L2TP tunnel IP to the Traffic Endpoint"
  (17737-17740). The source address of tunnelled packets "shall
  be obtained from the L2TP Tunnel Endpoint IE" (13548-13550 LAC,
  13613-13615 LNS).
- The UP matches tunnels by tunnel ID plus address. LAC: "matching
  L2TP control messages based on tunnel ID and allowing DBNG-UP
  to select the IP address for the L2TP tunnel" (13520-13522).
  LNS: "matching L2TP control messages based on tunnel ID and
  tunnel IP address" (13574-13576). The L2TP type IE splits
  control from data: "0 means l2tp data and 1 means l2tp control
  (RFC 2661 [35])" (17790).
- One PFCP session per tunnel, one per subscriber. LAC: "Each
  L2TP tunnel setup would require an individual PFCP session to
  forward L2TP control messages between DBNG-CP and DBNG-UP"
  (13513-13514). LNS: "A PFCP session for each L2TP tunnel" and
  "Individual PFCP session for each subscriber L2TP session"
  (13560-13561). 6.3 adds a PFCP-only note: "at most one redirect
  PFCP session MUST exist per Network Instance. If multiple rules
  are required for the same network instance (for example, DHCP,
  DHCPv6 and L2TP Tunnel) they are to be combined in one session"
  (12669-12671).

### LAC session, as TR-459 describes it

- PPPoE discovery, LCP and authentication run on the CP as for a
  terminated PPPoE session (4.5.22 "For Step 1 - 8, please refer
  to Section 4.5.16 Steps 1 - 8", 6290). Step 9: "The AAA
  successfully authenticates the RG and determines that
  subscriber must be tunneled to an LNS." (6292-6293).
- After ICCN the subscriber's session is modified, not replaced.
  Step 14: "the PPP data packet of the session are forwarded to
  the LNS over the L2TP tunnel; regarding the PPP control
  packets, they are also encapsulated over L2TP and sent towards
  the LNS, except the PADT packets, which are redirected to the
  DBNG-CP." (6305-6308). 6.5.4.2 says the same in PFCP terms
  (13528-13531).
- The LAC assigns no address. 4.5.23: "a LAC does not assign the
  final user address" (6465-6466). Steps 16 to 18: LCP may be
  renegotiated by the LNS, authentication may be repeated by the
  LNS, "IPCP takes place between the RG and the LNS through the
  DBNG-UP" (6311-6317).
- No keepalive on the LAC UP. "Note that LAC-UP does not handle
  any PPP LCP Keepalives at any point." (6320). A.4: "The
  remaining, PPP NCP, LCP echo requests/responses, ND, RA,
  DHCPv6, etc. are all forwarded without DBNG-CP involvement."
  (18354-18356).
- Not every PPPoE session of a subscriber is tunnelled (A.4,
  18356-18357), and the CP "cannot determine if the user should
  be terminated locally or tunnel through L2TP until
  authorization" (18339-18340).
- Delayed creation: the UP session may be delayed "until the
  moment when the tunnel is chosen or created" (6459-6460). 6.4
  binds the latest point: "In case where a PPPoE session that
  must be tunneled over an L2TP tunnel, the DBNG-CP MUST create
  the PFCP session for the subscriber before the identification
  or the creation of the L2TP tunnel." (13258-13260).
- Termination (4.5.42, 4.5.43): CDN and StopCCN travel through
  the CPRi; the subscriber's session is deleted on the UP, then,
  when no sessions remain, the tunnel's (9298-9320, 9402-9426).
  PADT stays a CP matter (9303-9304, 9407-9408).

### LNS session, as TR-459 describes it

- "The LAC DBNG-CP and DBNG-UP split is not relevant in the LNS
  call flow" (6482): the far LAC is any LAC.
- The ICRQ may carry the RFC 5515 access line AVPs (step 5,
  6702).
- Proxy LCP and proxy authentication are allowed and optional:
  steps 9 and 10 skip LCP or authentication when "the LNS had
  cached" them (6709-6714); 6.5.5 "Authentication can be sped up
  with standard L2TP LCP and authentication proxy" (13557-13558).
- PPP control inside L2TP data messages is redirected per
  session: "L2TP data packet containing PPP control message must
  be redirected to the DBNG-CP for processing" (13584).
- The data rule is programmed after authentication and address
  assignment (steps 11 to 13, 6715-6720; 6.5.5.3, 13596). It
  removes "both L2TP and PPP header in the upstream direction"
  and builds both downstream (13600-13603). It carries the "PPP
  LCP Connectivity IE: An IE to specify the LCP echo hello
  properties" (13608-13609) and the MTU "to enforce the MRU
  specified by the CPE" (13610).
- LNS session identification on the access side "may differ"
  from port, VLAN and MAC (1913-1914): the session is found by
  tunnel ID and session ID upstream and by subscriber IP
  downstream (13604-13606).
- An LNS session "may support any of IPv4 only, IPv6 only or
  dual stack connectivity" (15206).
- A UP that signals only the LNS feature is "expected to only
  support the LNS function" although "LNS is a super set of
  PPPoE" (14774-14776).

### Keepalive

- TR-459 defines no offload of the L2TP Hello. Hello is a control
  message, so by R-43 and R-44 it crosses the CPRi and the CP
  answers it. The only keepalive offload is PPP LCP echo (R-27
  to R-29, R-106 to R-108), which applies to an LNS session
  (6.5.5.3) and never to a LAC session (6320).

### Resilience

TR-459 does not define resilience for L2TP in either role. Three
statements, all in section 4.4:

- "This WT proposes a UP resiliency solution for the following
  type of access: IpoE(Local Server) and PPPoE. IpoE(Relay),
  TWAG, HAG, LAC, LTS, LNS are FFS." (tr-459.md:2087-2088).
- "The resiliency of the DBNG-UP, as the role of a LAC, is not
  defined in this document." (2142). The note before it: "The
  current version of this specification only considers the
  scenario where the subscriber session is terminated into a L3
  routed network by the DBNG-UP." (2140-2141).
- "The use of SGRP for additional use cases (such as resilience
  for PPP sessions over L2TP) is FFS" (2177).

Nothing in 4.4 says what happens to a tunnel or its sessions on a
UP switchover, and nothing says the tunnel endpoint address moves
with a group. The SGRP of 4.4.10 carries a virtual MAC, logical
ports and prefixes; it carries no network-side tunnel address.

### Requirements that bind

Verbatim. "Binds" is the party that must act.

| Id | Section | Text | Binds |
| --- | --- | --- | --- |
| R-3 | 5.1 | "The SCi protocol MUST support the communication of traffic detection and matching forwarding rules to allow the handling of subscriber traffic over the A10 interface. For example, Ethernet, MPLS, L2TP, and GTP." | both (contract) |
| R-4 | 5.1 | "The SCi protocol MUST support the communication of forwarding rules to allow the handling of subscriber traffic over the A10 interface. For example, Ethernet, MPLS, L2TP, and GTP." | both (contract) |
| R-5 | 5.1 | "The SCi protocol MUST enable the DBNG to support all the functions and services supported by a single node-based MS-BNG as documented in Table 1." (Table 1 lists LAC and LNS.) | both (contract) |
| R-6 | 5.1 | "The SCi protocol MUST support the multiple access technologies used by functions and services required by Table 1." | both (contract) |
| R-13 | 5.1 | "The SCi protocol MUST be able to convey rules to DBNG-UP to determine types of control packets to be re-directed to DBNG-CP." | both |
| R-14 | 5.1 | "The SCi protocol MUST support capabilities determination between the DBNG-CP and DBNG-UP." (LAC and LNS are feature flags, 6.9.1.) | both |
| R-21 | 5.1 | "The SCi protocol MUST be able to signal a set of packet matching rules and set of actions for each individual subscriber session from the DBNG-CP to the DBNG-UP." | both |
| R-27 | 5.1 | "The SCi protocol MUST support the ability to request and confirm the offload of PPP keep-alive generation and processing including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages from the DBNG-CP to the DBNG-UP on a per session basis." (LNS sessions, 6.5.5.3.) | both |
| R-28 | 5.1 | "The SCi protocol MUST support the ability to disable offload of PPP keep-alive generation and processing including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages on a per session basis." (A LAC session must have it off, 4.5.22.) | both |
| R-43 | 5.2 | "In the case where the DBNG is performing LNS function, Control messages to and from LAC MUST be tunneled between DBNG-CP and DBNG-UP through the CPR interface." | both |
| R-44 | 5.2 | "In the case where the DBNG is performing LAC function, Control messages to and from LNS MUST be tunneled between DBNG-CP and DBNG-UP through the CPR interface." | both |
| R-46 | 5.2 | "The DBNG-CP MUST be able to communicate rules to the DBNG-UP to match specific control packet types and forward these to the DBNG-CP over a default CPR interface when no subscriber session context exists on the DBNG-UP" | CP, UP executes |
| R-47 | 5.2 | "The DBNG-UP MUST pass access interface information (e.g., port or virtual-port on which the control traffic is received) together with the tunneled subscriber control packet to the DBNG-CP where applicable. E.g., control packets: DHCP, PPP, RA, data-trigger" | UP |
| R-50 | 5.2 | "The DBNG-CP MUST be able to send control packets to the A10 interface through the DBNG-UP" | CP, UP executes |
| R-51 | 5.2 | "The DBNG-CP MUST be able to signal the DBNG-UP to update the forwarding action matching specific control messages from the A10 interface per subscriber" | CP, UP executes |
| R-52 | 5.2 | "The SCi protocol MUST allow the DBNG-CP to signal DBNG-UP to redirect only specific control packets per match criteria. E.g., match criteria could be as granular as per subscriber or as general as per DBNG-UP node" | both |
| R-53 | 5.2 | "The CUPS protocol MUST allow the DBNG-CP to signal the DBNG-UP the priority of specific control messages per match criteria." | both |
| R-54 | 5.2 | "The DBNG-UP MUST be able to perform rate limiting on the control packets per match criteria" | UP |
| R-75 | 5.4 | "The DBNG-CP MUST support PPP keep-alive processing, including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages" | CP |
| R-105 | 5.5 | "The DBNG-UP MUST support A10 interface encapsulations." | UP |
| R-106 | 5.5 | "The DBNG-UP MUST be able support the offload of PPP keep-alive generation and processing including the generation and response to LCP Echo-Request and the processing of LCP Echo-Reply messages." | UP |
| R-107 | 5.5 | "In the case that the DBNG-UP supports PPP offload as per [R-106], this MUST be supported on a per session basis." | UP |
| R-108 | 5.5 | "A DBNG-UP MUST NOT generate offloaded keepalive messages for a session that is in backup state." | UP |
| (6.4) | 6.4 | "In case where a PPPoE session that must be tunneled over an L2TP tunnel, the DBNG-CP MUST create the PFCP session for the subscriber before the identification or the creation of the L2TP tunnel." | CP |

The resilience requirements (R-17, R-19, R-30, R-33, R-129 to
R-136, R-166) bind L2TP only if osvbng extends SGRP to it, which
TR-459 leaves FFS (above).

### Defects in the TR-459 text worth knowing

- Feature flag 7/4 reads "LNS Informs the DBNG-CP that the
  DBNG-UP supports LAC." (17293). The second line gives the
  intent: "immediate session creation model for LNS sessions".
- Appendix I.4 and I.5 cite "section 4.4.12" and "section 4.4.13
  of TR 459" "issue 1" (19201-19207, 19351-19353). Those numbers
  are from issue 1; in this issue they are 4.5.22 and 4.5.24.
- 4.5.43 step 1 says the PADT is tunnelled "through the CPRi
  interface to RG" under a heading "LAC initiated" (9407-9408);
  the direction reads as CP to RG.
- TR-459.2 cites "TR-459 section 6.5.8" for the L2TP Tunnel IE
  (tr-459.2.md:1723); here it is 6.8.6.

## What the tree already holds for L2TP

### api/proto/osvbng/up/v1/session.proto

- Header, lines 7-9: "per the porting discipline the fused
  LAC/L2TP/LNS shapes are deliberately separated here."
- `PppoeSession.lac_l2tp_session_id = 9` (lines 221-224): "When
  set, data frames bridge into this L2TP session toward the LNS
  instead of terminating locally (LAC mode; v0
  SetPPPoESessionLACTunneled)." It is an entity id string, not a
  wire id.
- `L2tpTunnel` (lines 240-252): "the L2TPv2 transport between
  this UP and a peer (LAC uplink or LNS downlink). IDs host byte
  order, as v0." Fields: `id`, `local_ip`, `peer_ip`,
  `local_tunnel_id`, `peer_tunnel_id`, `local_port`, `peer_port`,
  `df_bit`, `vrf_id`.
- `L2tpSession` (lines 254-279): `id`, `tunnel_id` (entity id),
  `local_session_id`, `peer_session_id`, `mode`
  (`MODE_PPP_TERMINATED`: "LNS: PPP terminates here; subscriber
  IPs bind to this session."; `MODE_RAW_BRIDGED`: "LAC raw: PPPoE
  frames bridge through; the LNS owns the IP."), `ppp_hdr_skip`
  ("2 = HDLC Address+Control present (default, matches every
  major LNS), 0 = ACFC compressed. Resolved once from operator
  config"), then "MODE_PPP_TERMINATED only": `addressing`,
  `services`, `lcp_echo_offload`.
- Absent from both L2TP messages: `srg_id` (IpoeSession field 7
  and PppoeSession field 12 carry it since contract v0.14),
  `ac_id`, any data sequencing field, any tunnel-level rate or
  session limit, any control redirect rule, any MTU or MRU field
  (PppoeSession has `ppp_mtu`), any `ipv6_ra` (PppoeSession field
  11).

### api/proto/osvbng/up/v1/sci.proto

- `Entity.kind` has `L2tpTunnel l2tp_tunnel = 15` and
  `L2tpSession l2tp_session = 16` (lines 53-54).

### api/proto/osvbng/up/v1/capability.proto

- `ACCESS_TECHNOLOGY_L2TP_LAC = 3`, `ACCESS_TECHNOLOGY_L2TP_LNS
  = 4` (lines 21-22), two flags as TR-459 6.9.1 has two.
- `Capabilities.dataplane` comment names `bng_l2tp` among the ADR
  0005 plugins (lines 73-75); `plugin_versions` is the map.
- The `Transport` enum (lines 26-34) has no L2TP member.

### api/proto/osvbng/up/v1/attachment.proto

- `PUNT_PROTOCOL_L2TP = 5` (line 186).
- `AttachmentCircuit.transport` (lines 23-32): vlan, vxlan,
  pseudowire, sr_mpls, handover. No L2TP member.
  `Handover.parent` (lines 144-151): port, pseudowire_headend,
  vxlan_terminator. The comment: "Adding a parent kind adds one
  member here and one entity; the stack, the arrival context, the
  Srg's logical port reference and the YANG never change."

### api/proto/osvbng/cpri/v1/cpri.proto

- `PROTOCOL_L2TP = 5` (line 108).
- `CircuitRef.arrival` (lines 39-52): vlan, vxlan, pseudowire,
  handover, `core_interface`. No L2TP arrival. `core_interface`
  is "the CoreInterface id the frame arrived on, for a
  server-originated control packet redirected from the core side
  ... ac_id is empty; the network instance is the interface's."
- `UpFrame.payload` "starts at the Ethernet header as received on
  the wire" (lines 112-113). So a punted L2TP control frame
  carries its outer IP addresses and UDP ports in the payload,
  and its arrival identity is whatever interface received it.
- `CpFrame.target` (lines 141-144): `circuit` or
  `network_instance`. The latter is "the Vrf entity id the UP
  routes the payload in ... the payload starts at the IPv4
  header, its source is an address the UP holds in that instance
  ... and the UP's FIB picks the uplink and the next hop". This
  is the existing primitive that fits R-50 for L2TP control
  toward a peer. The comment says IPv4; the driver accepts IPv4
  and IPv6 (internal/dataplane/vpp/driver.go:830-836).
- `CpFrame.protocol` (lines 148-154) describes only IP and the
  two PPPoE kinds.

### internal/contract

- session.go:14-20: `SessionClass` includes `"l2tp_tunnel"` and
  `"l2tp_session"`: both are deleted on CP state loss or a long
  fault (ADR 0026).
- session.go:25-41: `SessionTechnology` returns UNSPECIFIED for
  both: "the L2TP entities until their frontend says". They
  reach every member today, whatever its Hello advertises.
- session.go:46-54: `StatsInterval` has no L2TP arm.
- placement.go:8-23: `SessionCircuit` returns "" for "the L2TP
  entities, whose placement arrives with L2TP".
- placement.go:25-39: `SessionGroup` has no L2TP arm.
- key.go:42-45: both types are keyed by their `id`.

### internal/cp/server.go

- Lines 405-411, `nonResilientLocked`: "An entity naming no
  circuit (L2TP, which nothing produces yet) goes, as it did
  before groups." An L2TP entity is deleted on its UP's loss
  even when a group covers it. `internal/cp/member_loss_test.go`
  lines 59, 132-136 and 187 assert that.

### internal/dataplane/vpp (the driver)

- entities.go:84 and 121: `ApplyEntity` and `DeleteEntity` have
  no case for `l2tp_tunnel` or `l2tp_session`; both fall to
  `ErrNotImplemented`.
- pppoe.go:147-149: a PppoeSession with `lac_l2tp_session_id` is
  refused: "lac bridging is not implemented on this UP"
  (pppoe_test.go:165 asserts it).
- entities.go:35-42, region.go:46-55, frame.go:19-26: the three
  punt numberings map L2TP end to end (`PUNT_PROTOCOL_L2TP`,
  plugin `protoL2TP` = 4, `PROTOCOL_L2TP`).
- frame.go:70-121, `toUpFrame`: a punt on a core interface
  becomes `CircuitRef{core_interface: id}` with no `ac_id`; a
  punt on an access port becomes a `VlanArrival`; an unresolved
  `sw_if_index` is an error (rule 5). There is no L2TP-specific
  arrival: no tunnel id, no peer address, no VRF name on the
  CircuitRef.
- entities.go:672-678: punt protocols on a loopback are refused
  ("nothing arrives there").
- driver.go:604 and 621: the Hello advertises IPOE and PPPOE
  only.
- stats_test.go:59: `SessionCounters("l2tp_session", ...)`
  returns nothing, "a kind no plugin counts".

### internal/cp/access

- yang/osvbng-access.yang:90-93: `identity L2TP { base
  PUNT_PROTOCOL; description "L2TP control (rfc2661)."; }`.
- access.go:585: `"L2TP": PUNT_PROTOCOL_L2TP` in `puntByName`.
  An operator can set L2TP as a punt protocol on an access
  circuit today.
- Nothing sets L2TP on a core interface. The only writer of
  `CoreInterface.punt_protocols` is the relay rule in
  internal/cp/netinst/netinst.go:416-425, and it carries DHCP
  families only.

### internal/cp/pipeline (the core)

- pipeline.go:625-632, the `Frontend` interface: `Protocols()`,
  `AccessProtocol()`, `HandleFrame`, `Entity(sc, common)
  *upv1.Entity`, `Ending`, `LinkMTU`.
- pipeline.go:984-989, `Register`: one frontend per CPRi protocol
  (`byProto`) and one per access protocol name (`byAccess`).
- pipeline.go:1250-1280, `HandlePunt`: routes by
  `frame.protocol`; the Trigger's `SubscriberProfile` is
  `byCircuit[acID]`.
- pipeline.go:2397-2418, `subscriberKey`: keys by `ac_id`, else
  by handover, vlan or vxlan arrival, else "/" plus the client
  identity. A `core_interface` arrival has no arm.
- pipeline.go:1313-1316, `Admit`: refuses when the trigger has no
  subscriber profile ("circuit %s has no subscriber-profile").
- pipeline.go:1593-1609, `Commit`: refuses when no circuit is
  known ("install stage: punt carried no ac_id").
- pipeline.go:1735-1756, `install`: applies one session entity
  from `Frontend.Entity`, plus a NatMapping. Nothing else.
- pipeline.go:737-743, `FrameContext.Route`: the routed inject
  toward a network instance, "through the UP the frame came
  from".
- pipeline.go:2066-2069, `Pipeline.Inject`: the timer-side
  inject, by circuit, group and client MAC only.
- pipeline.go:506-523 and 530-585: `AuthRequest` and
  `AuthResult`. `AuthResult` has no tunnel field.
- seam_test.go:131 and 139: a context naming access protocol
  "L2TP" is refused at Commit and at Restore with "no frontend
  for access protocol". The seam test registers a second
  frontend with its own entity kind; it does not cover a
  frontend with no circuit, or a session that yields more than
  one entity.

### internal/arch/boundaries_test.go

- Lines 197-216: any identifier in a non-test file of
  internal/cp/pipeline that contains "dhcp", "pppoe", "relay",
  "proxy" or "l2tp" fails CI. So no L2TP-named or proxy-named
  field, type or function can enter the core.

### internal/cp/pppoe (the nearest precedent)

- One Go package holds discovery and PPP. `automaton.go` (the
  rfc1661 4.1 table, "shared by LCP and IPCP"), `lcp.go`,
  `auth.go`, `ipcp.go`, `ipv6cp.go` and `session.go` are all
  `package pppoe`. There is no `internal/cp/ppp`.
- The PPP layers hang off `pppSession` (session.go:48-115), which
  holds the PPPoE session id, the circuit, the client MAC and the
  discovery evidence. Every PPP packet leaves through
  `pppSession.send` (session.go:129-136), which calls
  `BuildSession` (a PPPoE header) and injects as
  `PROTOCOL_PPPOE_SESSION` by circuit and client MAC.
- lcp.go:14-23: the LCP option policy is rfc2516's: "The AC
  rejects PFC and ACFC (rfc2516 sec 7 ...), ACCM and
  FCS-Alternatives". The MRU is capped per rfc2516 and rfc4638.
- codec.go:250-257: a PPPoE session frame "carries no Address or
  Control field (rfc1662 3.1; research/pppoe.md, v0 defect 17: a
  PPPoE frame never has them, whatever L2TP peers do)".
- Admission order (frontend.go:803-819, session.go:150-200,
  frontend.go:901-918): LCP up, authentication, `Admit`, then
  `network()` asks the Allocator for an address and opens IPCP,
  and the entity is committed at the IPCP Configure-Ack. There
  is no branch between `Admit` and `network()` for an outcome
  other than "terminate locally".
- frontend.go:1051-1087, `Entity`: builds the PppoeSession with
  `LcpEchoOffload`; it never sets `LacL2TpSessionId`.
- yang/osvbng-pppoe.yang:80: authentication NONE exists "for the
  lab and for wholesale circuits where an LNS authenticates.
  Never the default (rule 8a)."
- api/proto/osvbng/journal/v1/journal.proto:386-389: the session
  context's `evidence` oneof has `dhcpv4` and `pppoe`. The
  PppoeEvidence arm keeps MRUs, magics, the authentication
  protocol and its outcome; it does not keep the raw LCP
  Configure-Requests or the CHAP challenge and response.

### vpp/plugins/bng_punt (osvbng-vpp)

- bng_punt_l2tp.c:6-17: "L2TPv2 punt and dispatch on UDP 1701.
  The T bit (RFC 2661 3.1) splits the two kinds of traffic ...
  T=1 control messages are the LAC/LNS signalling the CP must
  see, T=0 is subscriber data that must never reach the control
  plane and goes to the L2TPv2 dataplane instead."
- What it matches: UDP destination port 1701, IPv4 only
  (`udp_register_dst_port (vm, L2TPV2_UDP_PORT, node, 1)`, line
  224). The rewind is `sizeof (udp_header_t) + sizeof
  (ip4_header_t) + sizeof (ethernet_header_t)` plus VLANs (lines
  129-134): a fixed IPv4 header, no options, no IPv6.
- What it punts: every T=1 frame received on an interface with
  the L2TP punt enabled (`bng_punt_enabled (BNG_PUNT_PROTO_L2TP,
  sw_if_index0)`, lines 126-127). It does not look at tunnel id,
  source address or VRF. Not enabled: dropped with
  `not_enabled`.
- Data: T=0 goes to the next arc `l2tpv2-input`, resolved by node
  name at main loop entry (lines 204-218; bng_punt.c:472). The
  arc is absent today, so data frames drop with `no_l2tpv2`
  (bng_punt.h:156-161). The name is v0's node name; no plugin in
  osvbng-vpp provides it.
- Policer: one aggregate per protocol, default 500 pps and burst
  50 for L2TP (bng_punt.c:56 and 65), set by `PuntPolicer` over
  the SCi. Not per tunnel and not per peer.
- Descriptor: `bng_punt_desc_t` (bng_punt_shared.h): data offset,
  `sw_if_index`, length, protocol, timestamp. "The frame at
  data_offset starts at the Ethernet header and still carries
  its VLAN tags".
- bng_punt.h:185-189: "opaque2[0] is left alone: the L2TPv2
  plugin owns it on the LAC bridge path."
- docs/ARCHITECTURE.md:25 and 35-37 and docs/API.md:43 document
  the same.

### vpp/plugins/CLAUDE.md (the plugin guide) and the review bar

What a new `bng_l2tp` must meet, by the guide's own headings:

- "Binapi is idempotent, and a change is one call" (lines
  145-156): add of an existing object succeeds unchanged, delete
  of an absent one succeeds, a re-add is the new shape in one
  handler, "No reference counts a repeated add can inflate".
  This is root rule 12.
- "Capability/version query message in every .api" (157-158).
- "Node-local handles stay node-local" (161-166).
- "Affinity header block: every plugin's main .h states its
  flow-to-worker assumption" (142-144).
- Context B rules (lines 36-58): per-worker state, bihash values
  that name the owning worker, handoff when RSS lands a packet
  on a non-owner, never `pool_get` on a shared pool from a
  worker.
- "Cross-plugin calls go through graph next-arcs resolved by node
  name" (66-80); bng_qos is the library exception.
- "udp_register_dst_port is the trap: it can realloc the port
  table" (99-101): changes go under the barrier.
- Anti-patterns that apply directly: "Datapath gating that checks
  nothing: a global UDP port registration is not per-interface
  enablement" and "Punt enablement without receivability"
  (lines 204-222).
- "Import PRs answer the performance checklist and record
  Clocks/Packet (release build) before/after" (167-168), against
  `context/research/vpp-dataplane-performance.md`, which has no
  L2TP or tunnel passage of its own.
- vpp/CLAUDE.md: Apache-2.0, `bng_` prefix per ADR 0005, written
  for a public reader, nothing from osvbng-vpp without the bar.

### vpp/plugins/bng_pppoe (what a LAC bridge would attach to)

- Sessions are found upstream by "a bihash_8_8 keyed by (client
  MAC, session id)" (docs/ARCHITECTURE.md:43). Each session has
  an owner worker; a packet off the owner is handed off (lines
  200-208). The pool, echo vector and bihash "are written only in
  binapi" handlers (228).
- `bng-pppoe-input` decapsulates IP, answers echoes and punts PPP
  control (line 72). It has no bridge mode: nothing in the
  plugin's .api, .h or docs mentions LAC, L2TP or bridging.
- The backup gate is per group, named by the session
  (`group_gate`, docs/API.md:11).

## What the design memory already decides

- **ADR 0005** (plugin naming): the rename map has
  `osvbng-vpp-plugin-l2tp` to `bng_l2tp` (line 34). Decides the
  name. Leaves the factoring open.
- **context/questions.md** lines 8-11: "L2TP plugin factoring: v0
  fused LAC/L2TP/LNS into one plugin (a known do-not-port). Does
  osvbng keep one well-factored `bng_l2tp` with LAC/LNS capability
  flags, or split into two plugins? May amend the ADR 0005 map."
  Open. research/porting-discipline.md:33-37 says the import
  "must be a restructure, not a copy".
- **ADR 0010** (SCi and CPRi wire details) lines 57-61: "Dropped
  control frames are safe by construction: every CPRi protocol
  (DHCP, PPPoE discovery, PPP, L2TP) retransmits." Decides that
  L2TP control rides the CPRi and that drops are acceptable.
- **ADR 0017**: names L2TP in osvbng's distance to parity. Decides
  nothing.
- **ADR 0021** (resilience is not a phase) lines 110-113: "PPPoE
  and L2TP arrive in phase 2 SGRP-aware by construction: LCP echo
  offload suppressed on BACKUP (R-108) is already in the
  contract, and L2TP tunnels are journaled and projected like
  sessions, which fixes v0's unsynced L2TP state." Decides that
  tunnels are journaled and projected to every member. Does not
  say what "projected" means for a control channel or for the
  tunnel's local address.
- **ADR 0024**: names xl2tpd framing as a lesson learned on the
  rig (line 15) and as an oracle to read (line 51).
- **ADR 0026** point 2: session class is "ipoe_session,
  pppoe_session, l2tp_tunnel, l2tp_session, nat_mapping"; a UP
  deletes these on CP state loss and after the fault window.
  Decides that a tunnel is session state, not configuration.
- **ADR 0031** (runtime state ownership): the journal is the one
  durable store, record kinds are typed, "Durable before visible"
  (point 2), Redis holds only "the per-key lock, the in-flight
  admission and the offer with its timeout, the lookup indexes a
  follower keeps warm, dampening counters" (point 3), "A UP
  switchover reads nothing (RS-9)" (point 6), "UPs share
  nothing" and "What a UP derives locally (responder state, echo
  sequences, quota counters) is per UP and rebuilt from its
  entities" (point 10). Consequence line: "Every later feature
  (PPPoE, L2TP, CGNAT mappings, accounting) adds records to this
  shape or none; adding a store is an ADR."
- **ADR 0032** (frontend Entity and Ending, echo offload): point
  6 says the magics are "shared by L2tpSession's LcpEchoOffload
  field". Consequences: "the leakage test of rule 6 holds for
  PPPoE and for L2TP after it." Decides the frontend seam L2TP
  must use. Assumes one entity per session.
- **ADR 0043** (MSS clamp) lines 135-138: "a third access
  protocol (L2TP LNS) answers its PPP link's MRU and gets the
  clamp with no core change. The L2tpSession's ServiceBundle
  carries the same field."
- **ADR 0065** (load balancing) point 8: "LNS pool balancing
  (WP10)" is out of its scope and left to this work.
- **design/up-contract.md**: line 75 lists "L2tpTunnel,
  L2tpSession | Sessions (L2TP family, unfused per the porting
  discipline)". Line 149, open item: "Whether L2tpTunnel belongs
  CP-managed (current) or CPRi-negotiated end-to-end with only
  sessions programmed." Lines 190-191: "The protocol state
  machines (DHCP, PPPoE discovery and PPP, L2TP control) live
  entirely CP-side as CPRi consumers." Lines 198-200: "L2TP and
  MPLS network-side encaps satisfy R-3/R-105." Line 178 names LNS
  4.5.24 and 4.5.25 as covered by generic immediate or delayed
  timing.
- **design/cp-admission-pipeline.md**: stage 1 names "L2TP SCCRQ
  toward the LNS" as a trigger (line 22). Lines 122-125: "ipoe,
  pppoe, lac, lns are frontends implementing a narrow
  interface". Lines 131-134: "LAC note: a LAC admission runs
  stages 1 to 3 (auth decides the tunnel), then instead of stages
  4 to 5 resolves an L2tpTunnel/L2tpSession pair and installs a
  PppoeSession with lac_l2tp_session_id set; the LNS side runs
  the full pipeline with the L2TP frontend as trigger source."
  Decides the shape of the LAC outcome. Leaves open who owns the
  tunnel entity and how a session yields three entities.
- **design/access-handover-and-srg.md** lines 175-176: "An entity
  with no circuit (`l2tp_tunnel`, `l2tp_session`, which nothing
  produces yet) keeps today's behaviour, deleted, until L2TP
  brings its placement." Open, and assigned to this work.
- **design/v0-parity-plan.md**: status row line 43: "L2TP LAC and
  LNS | 30, 31, 44, 49 | L2tpTunnel and L2tpSession entities
  only". Section "L2TP LAC and LNS" (lines 267-286): v0 had "One
  tunnel per subscriber session, no sharing", "RADIUS rfc2868
  tunnel attributes are not decoded", "L2TP state is not
  HA-synced", "LNS ignores proxy-LCP and proxy-auth"; the parity
  build is "l2tp frontend on rfc2661 including hidden AVPs
  (section 4.3) and proxy-LCP/proxy-auth on the LNS; rfc2868 and
  rfc2867 tagged tunnel attributes in the RADIUS provider; tunnel
  sharing per LAC-LNS pair with session limits; failover on
  SCCRQ timeout, StopCCN and CDN with a populated denylist and
  dead time; tunnels journaled and HA-projected like sessions.
  LNS endpoint selection is part of the load balancing section.
  Exit: suites 30, 31, 44, 49." Work package row line 556: "10 |
  L2TP LAC and LNS with LNS pool balancing (layer 4) | 30, 31 |
  M3 | Open". Line 576: "bng_l2tp in WP10". HA section line 353:
  "Open: ... L2TP state".
- **design/initial-plan-and-endgoal.md** lines 36-37 and 140:
  LAC and LNS are endgoal features in "Phase 4 - service and
  transport widening (M3)".
- **design/phase1-ipoe-plan.md** lines 142-145: "l2tp frontend
  for LAC and LNS (rfc2661, rfc2868 in the RADIUS provider), both
  SGRP-aware from their first commit (... L2TP tunnels journaled
  and projected like sessions)".
- **design/cp-component-architecture.md** line 72: "Future peers
  arrive as components without touching the above: pppoe, aaa
  (RADIUS client), l2tp-lac/lns, accounting."
- **design/intended-state-and-recovery.md** line 56 repeats ADR
  0026's session class with both L2TP types.
- **design/up-node-lifecycle.md** line 131: the agent proxies
  "CPRi-selected control frames (DHCP, PPPoE, L2TP)".
- **design/qos.md** lines 624, 1329 and 1951: "L2TP's entity
  carries the same bundle and bng_l2tp will take the same
  `vl_api_bng_qos_policer_t` on its add"; "bng_l2tp's encap node
  will call the same `bng_qos_enqueue`". Decides QoS for LNS
  sessions follows bng_pppoe's pattern.
- **design/pppoe-and-radius.md**: line 111 (NONE for wholesale
  circuits an LNS authenticates); lines 1113-1114 "L2TP LNS runs
  IPv6CP over its transport with the same package and forwards
  ND and DHCPv6 to the LNS (TR-459 A.4)"; line 1387 "The tunnel
  attributes (LAC decision)" listed as not built; "Resilience
  contract (rule 10)" at line 557 is the PPPoE precedent.
- **research/pppoe.md** lines 846-852: "L2TP LNS adds a third
  frontend that runs the same PPP automaton over a different
  transport with no core change (the PPP library is a package
  the frontends share, v0's pkg/ppp split kept)". Lines 660-670
  and 745-753: the HDLC 0xff 0x03 framing difference, with
  `L2tpSession.ppp_hdr_skip` as the knob; xl2tpd's pppd "sends
  the 0xff 0x03 prefix on L2TP data frames regardless of the ACFC
  outcome" (827-830).
- **research/radius.md**: RAD-66 to RAD-70 (rfc2868) are in the
  ledger as "deferred | LAC decision" (lines 256-260). Line 617:
  Tunnel-* attributes are "counted at debug and skipped". Lines
  817-826: "the provider, not the frontend, decodes a tunnel set
  and hands it to the LAC frontend as a list of alternatives
  ordered by Tunnel-Preference"; Tunnel-Password "is the one
  attribute whose decoding needs the request's RA and the
  secret". Lines 1150-1153: "the LAC decision adds the tunnel set
  as a result field". They are not parsed today:
  `grep -n -i tunnel internal/cp/aaa/radius/*.go` finds one
  comment in das.go and no decoder.
- **research/load-balancing.md** lines 29 and 367: LNS pools are
  named and deferred to WP10. Line 427: "A second access protocol
  (L2TP's LNS side, a future one) touches no core file: the Place
  stage is called by every frontend at its trigger".
- **research/transport-composition-and-srg.md** line 239: v0's
  "L2TP state and accounting counters were never synced".
- **research/runtime-state.md** line 43: v0's opdb checkpointed
  the "LAC binding" among its session fields.
- **research/restart-survival.md** lines 301-303: "L2TP adds its
  session class and inherits all of it."
- **research/srg-admission-with-a-member-absent.md** lines
  158-159 and 246-249: the capability projection rule is "a table
  the L2TP entities join when their frontend lands"; "L2TP writes
  its own gate the same way".
- **research/up-intended-state.md** line 238: "PPPoE sessions and
  L2TP tunnels are mirrored by the same code path."
- **context/todo.md** item 21 and **handoff.md** lines 70-79:
  this research note is the next issue.

### Contradictions and stale statements

1. Which phase holds L2TP. ADR 0021 and phase1-ipoe-plan.md say
   "phase 2" beside PPPoE. initial-plan-and-endgoal.md says Phase
   4 (M3) and v0-parity-plan.md says WP10 (M3), after QoS and
   CGNAT. The plan that is being worked is the parity plan; the
   ADR's wording is older.
2. The shared PPP library. research/pppoe.md says "the PPP
   library is a package the frontends share". The tree has no
   such package: the automaton and every PPP layer are in
   `internal/cp/pppoe`, bound to `pppSession`, to `BuildSession`
   and to rfc2516's option policy. pppoe-and-radius.md line 1113
   repeats the assumption ("with the same package").
3. "Journaled and projected like sessions" (ADR 0021,
   phase1-ipoe-plan, parity plan) against the contract and the
   server: neither L2TP entity names a circuit or a group, and
   `nonResilientLocked` deletes them on a member's loss.
   access-handover-and-srg.md records the gap; the ADR text reads
   as if the shape were settled.
4. "The leakage test of rule 6 holds ... for L2TP after it" (ADR
   0032) and "no core change" (research/pppoe.md) against the
   core as built: see gap 1 below.
5. TR-459 leaves LAC and LNS resilience FFS and "not defined".
   ADR 0021 and rule 10 require a hitless switchover for every
   feature with "no protocol-specific HA path". Both cannot be
   read as "follow the standard": rule 3's extension clause
   applies ("where we extend beyond it, the extension is
   documented and capability-advertised").
6. up-contract.md still lists "CP-managed or CPRi-negotiated
   end-to-end" as open for the tunnel. TR-459 4.5.22, 4.5.24 and
   6.5.4.1 answer it: the CP runs the channel and also programs a
   per-tunnel rule on the UP. The open item predates the TR-459
   read.
7. bng_punt's data arc is named `l2tpv2-input` (v0's node name).
   ADR 0005 names the plugin `bng_l2tp` and vpp/CLAUDE.md
   requires the `bng_` prefix on symbols and commands.


## Findings behind the rule 9 and rule 10 answers

The five questions as they stood before the decisions. The "Open
decisions" at the end of each subsection are the questions that were
put to Brandon or are answered in the Options tables; they are kept
as asked, and the answers are in "No-lock-in and resilience
answers".

### 1. Does the frontend interface admit an LNS frontend and a LAC outcome without touching the core?

Not as built. Findings:

- LNS, arrival. An L2TP control frame from a LAC arrives on a
  core interface, so the CircuitRef has `core_interface` and no
  `ac_id` (frame.go:79-90). `HandlePunt` then finds no subscriber
  profile (`byCircuit[""]`, pipeline.go:1277). `Admit` refuses:
  "circuit %s has no subscriber-profile" (pipeline.go:1314-1316).
  `Commit` refuses: "install stage: punt carried no ac_id"
  (pipeline.go:1606-1609). `subscriberKey` has no arm for a core
  arrival (pipeline.go:2397-2418). `Place` resolves groups from
  the circuit's candidates (place.go:286-330).
- LNS, session context. `SessionContext.Circuit`, `MacAddress`,
  `OuterVlan` and `InnerVlan` are filled by the core from the
  admission (pipeline.go:1622-1646). An LNS session has no
  circuit, no client MAC and no VLANs. `EntityCommon` hands the
  frontend `Circuit` and `ClientMAC` (pipeline.go:603-615).
- LNS, replies. PPP toward the subscriber must be wrapped in
  L2TP and routed to the LAC. `Reply` and `ReplyAs` target the
  arrival circuit (pipeline.go:704-731). `Route` exists for a
  network instance but goes "through the UP the frame came from"
  (737-743). The timer-side `Pipeline.Inject` is by circuit and
  client MAC only (2066-2069). There is no core primitive for a
  timer-driven routed inject through a group's active member,
  which Hello, control retransmission and LCP on an LNS session
  all need.
- LNS, one protocol on the CPRi for two things. `PROTOCOL_L2TP`
  frames are tunnel control. PPP control inside L2TP data
  (TR-459 6.5.5.2) has no CPRi protocol value and no punt
  protocol value today. `byProto` maps one frontend per value.
- LAC, the outcome. The PPPoE frontend goes from `Admit`
  straight to `network()` (frontend.go:803-819). `AuthResult`
  has no tunnel set (pipeline.go:530-585) and the RADIUS provider
  skips Tunnel-* (research/radius.md:617). Adding the result
  field edits pipeline.go, a core file; every earlier AAA
  attribute did the same, and research/radius.md:1152 expects
  it. The arch test forbids "l2tp" and "proxy" in its name.
- LAC, install. `Commit` builds addressing from the binding,
  allocates NAT, plans accounting and applies one entity from
  `Frontend.Entity` (pipeline.go:1647-1756). A LAC session needs
  a PppoeSession with `lac_l2tp_session_id`, an L2tpSession, and
  an L2tpTunnel whose life is longer than one subscriber and is
  shared by many. The core has no notion of a supporting entity
  a frontend supplies, other than the NatMapping it builds
  itself. Whether `Commit` accepts an empty `Binding` was not
  proven by a test in the tree.
- LAC, two components for one session. The session's access
  protocol is "PPPOE" (`byAccess`), its ending is the PPPoE
  frontend's `Ending`, but CDN and StopCCN arrive as
  `PROTOCOL_L2TP` frames at whichever frontend owns that value
  and must end the PPPoE session.
- PPP reuse. The PPP engine is not separable today (see "What the
  tree already holds", internal/cp/pppoe). The LCP policy differs
  on L2TP: research/pppoe.md records that L2TP peers send the
  0xff 0x03 prefix, and the PPPoE layer rejects ACFC and PFC and
  caps the MRU by rfc2516.
- Journal. The evidence oneof has no L2TP arm
  (journal.proto:386-389), and there is no record kind for a
  tunnel. ADR 0031 says a new component "adds a kind".

Open decisions, as questions:

- Is a tunnel from a LAC modelled as an attachment circuit (a
  new transport or handover parent, so the LNS session has an
  `ac_id`, a subscriber profile, a group and a key through the
  existing path), or does the core learn a second kind of
  arrival with its own profile binding? Options seen: (a) a
  tunnel-backed circuit, core unchanged in shape; (b) a core
  change that lets a frontend supply the profile, the key and
  the placement; (c) the L2TP control channel as its own
  component outside the pipeline, which calls the pipeline only
  per session.
- Who owns the control channel: one L2TP component serving both
  roles and exposing "open a session on a tunnel to this peer"
  to the PPPoE frontend, or two frontends? cp-admission-
  pipeline.md says "lac, lns are frontends";
  cp-component-architecture.md says "l2tp-lac/lns".
- How does a session yield more than one entity, and who owns the
  shared tunnel entity's lifetime? Options: widen
  `Frontend.Entity` to a list; let the L2TP component apply
  tunnel entities itself through the store as reconcilers do;
  fold the tunnel fields into each session entity.
- Is the PPP engine extracted into a shared package before the
  LNS frontend (research/pppoe.md already says it is), and where
  do the per-transport differences (framing, ACFC, MRU cap,
  proxy LCP and proxy authentication input) enter?
- Where does the LAC branch sit in the PPPoE frontend, and what
  generic name does the tunnel set take in `AuthResult`?

### 2. Do the arrival and transport oneofs carry what L2TP needs, and what is portable identity?

Findings:

- Arrival. There is no L2TP arrival kind. A control frame is
  identified today only by the core interface id and by its own
  bytes. That is enough for tunnel control if the CP parses the
  outer IP and UDP headers, and it satisfies rule 5 (the id is
  the CP's entity id). It names the receiving interface, not the
  network instance; the CP must map interface to instance. An
  uplink that fails over inside one instance changes the arrival
  id while the tunnel is the same.
- Arrival for PPP inside a session (LNS) does not exist in any
  form: no punt protocol, no CPRi protocol, no arrival that
  names a tunnel and session.
- Transport. `AttachmentCircuit.transport` and `Handover.parent`
  have no L2TP member, and the `Transport` capability enum has
  none. TR-459 treats L2TP as an A10 encapsulation for LAC and as
  the access side of an LNS session (1913-1914).
- Inject. `CpFrame.network_instance` fits control toward a peer.
  The CP must then build the IP and UDP headers and so must know
  the tunnel's local address and port. `CpFrame.protocol` has no
  stated meaning for `PROTOCOL_L2TP`.
- Punt selection. Enablement is per receiving interface and per
  protocol. TR-459 wants the default rule first and then "only
  accept particular tunnels" and "only known L2TP session"
  (6696-6705), with rate limiting "per match criteria" (R-54).
  The contract has no per-tunnel or per-peer redirect rule and
  the policer is one aggregate. Nothing in the CP can enable the
  L2TP punt on a core interface today.
- Wire facts that shape identity (rfc2661, text at
  `context/research/specs/rfc/rfc2661.txt`): tunnel ids "have
  local significance only. That is, the same tunnel will be
  given different Tunnel IDs by each end of the tunnel. Tunnel ID
  in each message is that of the intended recipient" (3.1, lines
  567-570); session ids likewise (574-579). 8.1: the initiator
  "picks an available source UDP port (which may or may not be
  1701)", the recipient "picks a free port on its own system
  (which may or may not be 1701)", and "Once the source and
  destination ports and addresses are established, they MUST
  remain static for the life of the tunnel" (3763-3769).
- So the portable identity of a tunnel is the tuple (network
  instance, local address, local port, peer address, peer port,
  local tunnel id, peer tunnel id). All of it is protocol or
  operator data; none is node-local. `L2tpTunnel` carries
  exactly these fields. The portable identity of a session is
  (tunnel, local session id, peer session id); `L2tpSession`
  carries them.
- Rule 5 hazards. The tunnel id space is 16 bits per local
  address and is chosen by "us". If each UP chose ids, the ids
  would be node-local in effect and would not survive a
  switchover; the contract has the CP supply them, which keeps
  them portable. A plugin's pool index, a per-tunnel
  `sw_if_index` (v0's and upstream VPP's shape for tunnels) and
  a VRF table id must stay below the driver. `L2tpTunnel.id`
  and `L2tpSession.id` are CP entity ids and are safe.
  `local_ip` is safe only if every member of a group can hold
  that address.
- The punt node listens on destination port 1701 only. A peer
  that replies to our source port other than 1701, or a tunnel
  whose local port is not 1701, is not seen. The contract has
  `local_port` and `peer_port`, so the contract allows what the
  node cannot receive.
- IPv6 underlay: the contract's addresses are strings and TR-459
  6.9.10 has an IPv6 endpoint; the punt node is IPv4 only.

Open decisions:

- Does the contract gain a per-tunnel control redirect (TR-459's
  shape), or does the interface-wide punt stay with CP-side
  filtering? If the latter, how is R-54's per-match rate limit
  met against a spoofed SCCRQ flood on port 1701?
- What carries PPP control of an LNS session to the CP: a new
  CPRi protocol value with a tunnel and session arrival, or the
  existing L2TP value with the CP demultiplexing on the T bit?
  The second contradicts bng_punt's "T=0 ... must never reach
  the control plane".
- Is L2TP a `Handover.parent` kind (a tunnel terminator entity,
  as pseudowire_headend is), a session-level encapsulation only
  (today's shape), or both by role?
- Who chooses the local tunnel address: the CP from
  configuration (today's `local_ip`), or the UP (TR-459's CH
  bit)? Rule 5 and rule 10 point at the CP; the evidence is
  one-sided here because a UP-chosen address differs per member.
- Are local ports other than 1701 supported, and is IPv6
  underlay in scope for the first build?

### 3. Could a non-VPP UP implement what the contract asks?

Findings:

- The two entities use protocol vocabulary only: addresses,
  ports, ids, a DF bit, a network instance by id, a mode, a
  framing choice. Nothing names a VPP node, table or index.
- `ppp_hdr_skip` is the exception in spirit. Its comment says
  "the plugin reads it branch-free" and its values are a byte
  count (2 or 0), which is VPP plugin vocabulary for "HDLC
  address and control present or not". up-contract.md's modeling
  rule 8 asks for "dataplane-neutral vocabulary".
- A LAC needs the UP to bridge PPP between a PPPoE session and
  an L2TP session, keep PADT redirected, and run no LCP echo.
  An LNS needs PPP termination per session with the echo
  offload, the per-link RA and anti-spoof that PppoeSession has
  (`ipv6_ra`, `ppp_mtu`), and L2tpSession lacks those fields.
- Capability gating exists as two access technology values. No
  capability says whether data sequencing, IPv6 underlay, UDP
  checksum handling or non-1701 ports are supported.
- Counters: `SessionCounters` has no L2TP kind; accounting for
  an LNS session needs them, and RADIUS accounting for a LAC
  session needs the PPPoE session's counters while bridged.

Open decisions:

- Is the framing knob renamed and typed as an enum before any
  producer exists? The evidence is one-sided: nothing sets it
  today, so the change is free now.
- Does an LNS session reuse the PPP-link fields of PppoeSession
  (a shared message), or does L2tpSession grow them one by one?
- Which optional behaviours are capability bits and which are
  refused outright?

### 4. What policy is at risk of being hardcoded, and where does the tree put such policy?

The pattern in the tree: operator policy is a YANG profile module
owned by the component, bound to circuits or subscriber profiles
by leafref, read at admission, with "refuse, never default" for
anything unset (ADR 0030; internal/cp/pppoe/module.go;
research/pppoe.md lines 862-868). Per-subscriber overrides come
from the AAA provider as named `AuthResult` fields, ahead of the
profile. v0 parsed most L2TP knobs and used none
(v0-parity-plan.md:270-277).

Policy that must not be invented inline (rule 8a):

- LNS selection for a LAC session: from RADIUS (rfc2868 tunnel
  set, RAD-66 to RAD-70, with Tunnel-Preference and tags), from
  a local profile, or both with a precedence. Weighted or
  least-loaded choice among equal preferences is "LNS pool
  balancing (WP10)" (ADR 0065 point 8).
- Tunnel sharing: one tunnel per LAC-LNS pair, per
  Tunnel-Assignment-ID (RAD-70: "a session without the attribute
  MUST NOT be assigned to a named tunnel"), or per session as v0
  did.
- Session limits per tunnel and per peer; tunnel limits per
  peer.
- Timers and counts: Hello interval, retransmission timeout and
  cap, maximum retransmissions, receive window size, the idle
  time before an empty tunnel is closed (TR-459 4.5.42 step 9
  makes that closure "conditional"), dead time and denylist for
  a failed LNS.
- Names and secrets: the Host Name we send, the tunnel secret
  (local or Tunnel-Password), Tunnel-Client-Auth-ID and
  Tunnel-Server-Auth-ID, whether tunnel authentication is
  required, whether AVP hiding is used. Secrets fall under the
  tree's secret handling, not plain leaves.
- LNS side: which peers may open a tunnel (by address, by host
  name, by instance), which subscriber profile and PPP profile a
  tunnel's sessions get, whether proxy LCP is accepted or LCP is
  always renegotiated, whether proxy authentication is trusted
  or the subscriber is re-authenticated (TR-459 4.5.24 steps 9
  and 10 allow both).
- LAC side: whether proxy LCP and proxy authentication AVPs are
  sent, whether the RFC 5515 access line AVPs are sent.
- Data plane: DF bit, UDP checksum on data messages, data
  sequencing on or off, the HDLC framing choice
  (`ppp_hdr_skip`: "Resolved once from operator config"), the
  MTU or MRU the LAC enforces toward the subscriber.
- The local tunnel address and network instance per group.
- The punt policer rate for L2TP (a default of 500 pps exists in
  the plugin; `PuntPolicer` overrides it).

Open decisions:

- One YANG module for L2TP with tunnel-group profiles used by
  both roles, or two? Where does it bind: to the pppoe profile
  or subscriber profile for LAC, to a peer list for LNS?
- Precedence between RADIUS tunnel attributes and a local
  profile, and the behaviour when an Accept carries a tunnel set
  on a circuit not configured for LAC. RAD-67 says a tunnel
  initiator that supports none of the offered types "MUST behave
  as though an Access-Reject had been received".
- Which rfc2661 defaults are spec defaults (allowed as YANG
  defaults) and which are operator choices that must be set.

### 5. Resilience: what is an L2TP tunnel in SRG terms?

Findings:

- The standard is silent (TR-459 2087-2088, 2142, 2177). osvbng's
  own rules require an answer (rule 10, ADR 0021).
- The nearest precedent is the PPPoE resilience contract
  (design/pppoe-and-radius.md:557-571; research/pppoe.md:
  868-900). Its points: nothing is per UP; the session entity is
  placed on every member with its group; identity is the same on
  every member "because the circuit's local identity is the
  group's virtual MAC"; the offload runs on the active only; a
  UP switchover changes nothing in the session; an installed
  session survives CP failover from the session context; an
  exchange in flight at a CP restart is withdrawn, never
  resumed, because "the automaton's state and the Restart timer
  were process memory".
- What the peer knows of us is one IP address, one UDP port and
  one tunnel id per tunnel, and they "MUST remain static for the
  life of the tunnel" (rfc2661 8.1). The access side has the
  group's virtual MAC and gateway addresses to make members look
  the same (srg.proto fields 3, 7, 8). The core side has only
  "prefixes" with active and backup advertisement policy
  (`SrgPrefix`, srg.proto fields 9; ADR 0038). There is no
  group-owned core-side host address today, and
  `CoreInterface` addresses are per UP.
- State that a backup member would need for the data path to
  continue: the L2tpTunnel entity (instance, local and peer
  address and port, both tunnel ids, DF bit), every L2tpSession
  (both session ids, mode, framing, and for LNS the addressing,
  services and echo offload), for LAC the PppoeSession with its
  bridge binding, and the local tunnel address reachable through
  the new active (routing must move it, as it moves the group's
  subscriber prefixes). All of this is CP-held desired state and
  fits "projected to every member" (ADR 0031 point 10).
- State that cannot be projected under today's rules: data
  channel sequence numbers. They are per session, per direction,
  and advance per packet (rfc2661 5.4, lines 2415-2432). ADR
  0031 point 10: "UPs share nothing" and what a UP derives
  locally "is per UP and rebuilt from its entities". rfc2661 5.4
  puts enabling under the LNS's control unless the LAC sends
  Sequencing Required.
- State that lives only in the CP: the control channel's Ns and
  Nr, the retransmission queue and timers, the receive window,
  the tunnel and session FSMs, the challenge and response of
  tunnel authentication. Because the CP runs the channel (R-43,
  R-44), a UP switchover does not touch any of it. What a
  switchover does disturb is delivery: control packets in flight
  through the old active are lost and are retransmitted (ADR
  0010: every CPRi protocol retransmits), and the redirect must
  work on the new active at once. A copy of a control packet
  punted by a backup member must not be processed twice; for
  access protocols the pipeline drops the non-active member's
  copy (place.go:270-284) and bng_srg gates punts on backup
  (v0-parity-plan.md:338-339). No such gate exists for a
  core-side L2TP punt.
- The keepalive asymmetry. PPPoE's echo is offloaded, so a
  session survives a CP outage (research/pppoe.md:896-898).
  L2TP Hello is a sequenced control message (rfc2661 5.5: "if
  the Hello message is not reliably delivered then the tunnel is
  declared down and is reset"), TR-459 defines no offload for
  it, and so a tunnel survives a CP outage or takeover only as
  long as the peer's retransmission budget. ADR 0003 makes "UP
  survivability while the CP is unreachable" a first-class
  requirement; ADR 0026 point 3 has the UP "hold course" for the
  fault window. For L2TP the peer, not the UP, ends the tunnel.
- CP failover. ADR 0055 gives a warm standby that replays the
  shipped journal, "no flap and no accounting event across it"
  (v0-parity-plan.md:349-352). An established tunnel differs
  from an established PPPoE session: every later control message
  (a new ICRQ, a CDN, a Hello, an ACK) needs the current Ns and
  Nr, and those change with every control message in either
  direction. The options the tree's rules leave are: (a) journal
  Ns and Nr per message, which is "durable before visible" (ADR
  0031 point 2) at control-message rate; (b) keep them in Redis,
  which point 3 does not list and whose loss "costs
  re-establishment"; (c) do not persist them and recover the
  channel after takeover with rfc4951; (d) do not persist them
  and drop every tunnel on CP takeover, which ends every L2TP
  subscriber and contradicts the "no flap" property the other
  protocols have. A tunnel exchange in flight at the restart
  (SCCRQ sent, no SCCCN yet) matches the PPPoE precedent:
  withdraw.
- What rfc4951 is for (`context/research/specs/rfc/rfc4951.txt`,
  sections 1 to 3). It exists because, after a failover of an
  L2TP endpoint, the only dynamic state that must be right is
  the sequence numbers: "For the tunnel control channel, the
  inconsistencies in its sequence numbers can result in the
  termination of the entire tunnel." It names the two existing
  options, full synchronisation of sequence numbers to a backup
  ("adds significant performance and complexity impact") or
  re-establishing everything ("increases the 'service loss'
  time"), and adds a third. Both ends advertise a Failover
  Capability AVP in SCCRQ and SCCRP with a recovery time (3.1).
  After a control channel failure the recovering end opens a new
  "recovery tunnel" with a Tunnel Recovery AVP that names the
  old tunnel's two ids, authenticates with the old secret, and
  the two ends then reset Ns and Nr on the old tunnel, to the
  values in a Suggested Control Sequence AVP or to zero (3.2.1,
  3.2.2). Data channel sequence numbers are reset likewise
  (3.2.3). The ends then reconcile sessions with Failover
  Session Query and Response and clear what was not established
  (3.3). It covers control channel failure and combined
  control-and-data failure, not data-only failure (section 2).
  It needs the peer to implement it: the recovery tunnel is
  refused if the peer "had not indicated that it was failover
  capable". The backup endpoint is assumed to have "its database
  of active tunnels and sessions in sync" already (1.1), which
  is what the journal and the projection give. The CP and UP
  split maps onto its terms directly: a CP takeover is a control
  channel failure, a UP switchover is at most a data channel
  event.
- ADR 0026's classing of the tunnel as session state means a UP
  that outlives the fault window deletes its tunnels, and the CP
  deletes a lost UP's. With the tunnel in a group this must
  follow the group rule (R-174 split, `nonResilientLocked`), not
  the "no circuit, delete" rule that applies today.
- Placement. A session's group today comes from its circuit
  (`SessionCircuit`, `SessionGroup`, place.go). For LAC the
  subscriber's group is the PPPoE circuit's group, and the
  tunnel is shared by sessions that may sit in different groups
  with different active members. For LNS there is no access
  circuit at all, and the group must come from the tunnel's
  local address or from configuration.
- Worker ownership on one UP. All sessions of a tunnel share one
  outer 5-tuple, since addresses and ports are static (rfc2661
  8.1). RSS will land a whole tunnel on one worker, while
  bng_pppoe owns a session by the hash of its table and address
  (docs/API.md `owner_by_address`). The plugin guide requires
  the affinity statement and a handoff where the owner differs
  (vpp/plugins/CLAUDE.md lines 36-58 and 142-144). This is a
  rule 4 input, not an SRG question, but a switchover moves the
  whole load at once.

Open decisions:

- Is a tunnel a member of exactly one SRG, with its local
  address a group-owned address that follows the active member
  (a new kind of group resource beside the virtual MAC, gateway
  addresses and prefixes), so that the peer never sees the
  switchover? Options: (a) a group-owned /32 or /128 advertised
  with the group's active policy, the same machinery as
  `SrgPrefix`; (b) tunnels pinned to one UP and declared
  non-resilient, subscribers re-established through another
  tunnel on failure, which rule 10 forbids as a default; (c) one
  tunnel per member with sessions moved by re-signalling, which
  is a protocol-specific HA path and is forbidden by name.
- For LAC, must all sessions on one tunnel be in the tunnel's
  group, which makes tunnel selection depend on the session's
  group (chosen at the PADO, before AAA names the LNS)? Or is a
  tunnel per (peer, group)?
- For LNS, where does the group of a session come from, and what
  replaces the circuit in `SessionCircuit` and in the R-174
  split?
- Data sequencing: never request it and refuse or ignore it when
  the peer asks, or support it and accept a reset at switchover
  (rfc4951 3.2.3 exists for that)? The evidence leans to "off":
  it is the only per-packet state and the rules bar UP-to-UP
  sync.
- CP failover of an established tunnel: which of the four
  options above? This is the largest open point. Is rfc4951
  implemented, and what happens toward a peer that does not
  advertise it?
- Hello while the CP is unreachable: accept the peer's timeout as
  the bound, or extend the contract beyond TR-459 with a
  capability-advertised Hello responder on the UP? The second
  would need Ns and Nr on the UP and collides with "the CP runs
  the control channel".
- Which member's copy of a core-side control punt is processed,
  and where is the backup gate: in bng_srg, in the plugin, or in
  the CP by placement?
- Is the extension of SGRP to L2TP capability-advertised (rule 3)
  and by which bit?

## v0 behavior and audited defects

### v0 behavior

Read at these commits. Every `path:line` below is against them.

- osvbng (Go, docs, suites): `bbcf9e00`, branch
  fix/cgnat-lifecycle-writer. Paths with no prefix are in this repo.
- osvbng-vpp checkout: `ff25936`, branch feat/hqos-migration
  (2026-08-13). Paths prefixed `vpp:` are `plugins/...` here.
- osvbng's own `vpp/` submodule pin: `9c689fa` (2026-08-29), which
  is newer. `plugins/l2tpv2/` and
  `plugins/osvbng_punt/osvbng_punt_l2tp.c` are byte identical at
  both commits (`diff -rq` empty). `plugins/osvbng_pppoe/` differs
  and 9c689fa is the newer; the PPPoE LAC bridge lines cited as
  `vpp9c:` are from 9c689fa.
- osvbng-context (v0 design notes): `22cc2bc`.
- rfc2661 is cited from
  `context/research/specs/rfc/rfc2661.txt` as `rfc2661 <section>
  (L<line>)`.

`site/` in osvbng is untracked mkdocs output of `docs/`; it was not
audited separately.

#### Shape

Three parties (osvbng-context `design/l2tp-architecture.md:13-35`).

1. Go control plane. `pkg/l2tp/` is the protocol library: header
   codec (`header.go`), AVP codec and catalog (`avp.go`,
   `avp_catalog.go`), message builders (`messages.go`), the reliable
   control channel (`control_channel.go`), tunnel and session FSMs
   (`fsm_tunnel.go`, `fsm_session.go`), tunnel authentication
   (`challenge.go`), result codes (`result_codes.go`).
   `internal/l2tp/` is one component (`component.go:33`) that owns
   every tunnel, session, timer and the PPP stack of LNS sessions.
2. `l2tpv2` VPP plugin: data messages only. Tunnel and session
   tables, decap, encap. No AVPs, no Ns/Nr, no PPP.
3. `osvbng_punt` VPP plugin: carries control frames to Go over the
   shared-memory punt ring.

All L2TP state that matters is in Go process memory: tunnels in a
map keyed by (peer IP, local tunnel id) (`component.go:40,138-154`),
sessions in a per-tunnel map keyed by local session id
(`tunnel.go:47`), Ns/Nr, the retransmit queue and cwnd in
`ControlChannel` (`control_channel.go:69-99`). VPP holds only
addressing and ids per tunnel and per session (`vpp:l2tpv2/
l2tpv2.h:85-194`). Nothing is persisted and nothing is synced to a
peer node.

#### Control packet path

Receive is through VPP, transmit is not.

- RX. UDP/1701 is registered twice. The l2tpv2 plugin registers it
  to `l2tpv2-input` at init (`vpp:l2tpv2/l2tpv2.c:567`), although
  its README and header say it does not (`vpp:l2tpv2/README.md:30,
  144`, `l2tpv2.h:8`). `osvbng_punt_enable_l2tp` registers it again
  to `osvbng-punt-l2tp` when L2TP punt is enabled on an interface
  (`vpp:osvbng_punt/osvbng_punt_l2tp.c:238`); the later call wins.
  Go only enables L2TP punt for a VLAN range with access type `lns`
  (`pkg/autoconfig/autoconfig.go:173-177`), and an LNS group must
  not declare VLANs (`pkg/config/validate_subscriber_access_types.
  go:39`), so in both lab suites the plugin's own registration is
  the live one.
- `l2tpv2-input` sees T=1, rewinds the buffer by UDP + a 20 byte
  IPv4 header + Ethernet + VLAN tags, tags it protocol 6 and
  enqueues to `osvbng-punt-shm-tx` (`vpp:l2tpv2/l2tpv2_input.c:
  184-209`). The punt node variant does the same and gates on a
  per-interface enable (`vpp:osvbng_punt/osvbng_punt_l2tp.c:
  109-138`).
- Go reads the ring, parses the whole Ethernet frame with gopacket
  and keeps the IPv4 and UDP layers (`pkg/dataplane/shm/ingress.go:
  176-183`). The dataplane component rate limits with CPPM (500/s,
  burst 50, `pkg/cppm/cppm.go:36`) and pushes to a 1000 deep channel
  (`internal/dataplane/component.go:72,211-219`).
- One goroutine drains the channel into `Dispatch`
  (`internal/l2tp/runner.go:165-179`, `dispatch.go:24`). `Dispatch`
  handles both T=1 control and T=0 data frames that carry PPP
  control protocols for LNS sessions (`dispatch.go:43-54`).
- TX. Every packet Go originates, control messages and LNS side
  LCP, CHAP, PAP, IPCP, IPv6CP frames alike, leaves through one
  kernel UDP socket bound to `0.0.0.0:1701` inside the linux-cp
  network namespace (`cmd/osvbngd/main.go:434-444`,
  `internal/l2tp/sender_udp.go:49-65,115-120`). The `localIP` and
  `localPort` arguments are ignored; the kernel picks the source
  address and route. The socket's receive half is never used
  (`Feed` is dead code).

#### Control channel and FSMs

- One `ControlChannel` per tunnel. Send assigns Ns and queues;
  `driveSend` transmits while in-flight < cwnd
  (`control_channel.go:175-219`). cwnd starts at 1 and grows by one
  per ack up to the peer window (`:290-302`). Retransmit after 1 s,
  doubling, capped at 8 s; the channel is declared dead when
  `attempts > 5` (`:32-38,312-346`). A ZLB is sent 200 ms after an
  accepted or duplicate message if nothing piggybacked first
  (`:304-306,349-355`).
- One goroutine per tunnel ticks the channel (`runner.go:91-113`)
  and a second goroutine per tunnel sends Hello on a ticker
  (`hello.go:34-49`). LNS Hello interval comes from the profile
  (`cmd/osvbngd/main.go:425`); LAC Hello is 60 s in code
  (`lac.go:171`).
- Tunnel FSM: Idle, WaitCtlReply, WaitCtlConn, Established, Cleanup
  (`fsm_tunnel.go:14-29`). Session FSM: Idle, WaitReply,
  Established, Cleanup (`fsm_session.go:15-27`). Incoming calls
  only; OCRQ, OCRP, OCCN, WEN and SLI are named but unhandled
  (`dispatch.go:92-136`).
- Tunnel authentication: MD5(message type byte, secret, challenge)
  (`challenge.go:54-60`). The LAC challenges when AAA gave a
  Tunnel-Password (`lac.go:138-145`); the LNS answers a challenge
  when the peer policy has a secret and issues its own only when
  `challenge-required` is set (`lns.go:63-86`).
- The LNS accepts an SCCRQ only if its Host Name AVP equals a
  `peer-policies` hostname (`dispatch.go:139-152`,
  `pkg/config/l2tp/config.go:140-150`). Source IP is not checked.
- Tunnel ids come from a monotonic allocator per peer IP starting
  at 1 (`component.go:320-330`, `id_allocator.go:25-61`). Session
  ids are the lowest free id in the tunnel, from 1 (`lns.go:
  197-203`, `lac.go:293-299`). Both UDP ports are the constant 1701
  on both roles (`lac.go:151-152`, `lns.go:99-100`).

#### LAC role: how a PPPoE session becomes an L2TP session

1. The PPPoE component runs discovery, LCP and the authentication
   request with the subscriber itself. On Access-Accept it checks
   two things: the VLAN range has access type `lac`, and the reply
   has a `tunnel.type` attribute equal to `L2TP`
   (`internal/pppoe/lac.go:193-212`, `session.go:340-351`). Both
   true means LAC mode. This is the only trigger; there is no
   domain or config-only trigger.
2. The session enters `PhaseLACTunnelPending` and a PPPoE session
   is added in VPP immediately, with a placeholder client address
   `192.0.2.(sid % 254 + 1)`, MTU 1500 and MSS clamp disabled
   (`internal/pppoe/lac.go:248-292`).
3. The trigger callback, wired in main, parses the attribute map
   into tunnel candidates and calls `StartLACSession`
   (`cmd/osvbngd/main.go:446-459`, `internal/l2tp/aaa.go:42-101`,
   `lac.go:70-104`).
4. `tryLACTunnel` always creates a new tunnel: new tunnel id, new
   `Tunnel`, new runner, SCCRQ (`lac.go:111-199`). The request is
   parked in `lacPending` keyed by that tunnel (`lac.go:176-181`).
   There is no lookup of an existing tunnel to the same LNS.
5. SCCRP: learn the peer tunnel id, verify and answer challenges,
   send SCCCN, add the tunnel in VPP, then send ICRQ with only
   Assigned Session ID and Call Serial Number (`lac.go:206-326`).
6. ICRP: learn the peer session id, send ICCN, add a DECAP_RAW
   session in VPP with next node `osvbng-pppoe-lac-tx`, opaque =
   the PPPoE session's sw_if_index (`lac.go:331-401,407`). The
   reply's "sw_if_index" is the L2TP session pool index
   (`vpp:l2tpv2/l2tpv2_session.c:250-260`).
7. A `TopicL2TPLACDecision` event carries the outcome and that
   pool index back (`lac.go:412-442`). PPPoE calls
   `osvbng_pppoe_set_lac_tunnel(pppoe sw_if_index, pool index)`,
   then itself sends CHAP-Success or PAP-Ack to the subscriber,
   sets `PhaseLACTunneled` and publishes state `tunneled`
   (`internal/pppoe/lac.go:85-173`).

ICCN content: Tx Connect Speed fixed at 1 Gbit/s, Framing Type
sync, a zero Call Errors AVP and a zero ACCM AVP, and for CHAP
only: Proxy Authen Type 2, Name, Challenge, Response
(`pkg/l2tp/messages.go:172-214`, `internal/pppoe/lac.go:356-365`).
No proxy LCP AVPs are ever filled (main does not pass them,
`cmd/osvbngd/main.go:448-458`), no Proxy Authen ID, nothing for
PAP, no Calling Number or circuit information.

Candidate selection: candidates sort by Tunnel-Preference
(`aaa.go:97-99`); the first that passes local setup is used and
the function returns (`lac.go:79-97`). Later failure of that LNS
does not try the next one.

#### LNS role

1. SCCRQ creates the tunnel and replies SCCRP; SCCCN verifies the
   response and adds the tunnel in VPP (`lns.go:46-173`).
2. ICRQ allocates the session and immediately creates a DECAP_IP
   session in VPP, VRF 0, FIB-resolved egress, which allocates a
   per-session vnet interface `l2tpv2_sessionN`
   (`lns.go:179-233`, `lns_lifecycle.go:554-584`,
   `vpp:l2tpv2/l2tpv2_session.c:182-238`). ICRP follows.
3. ICCN starts PPP: new LCP, IPCP, IPv6CP, PAP and CHAP handlers
   from the shared `pkg/ppp`, LCP always asks for CHAP-MD5, LCP is
   opened from scratch (`lns.go:240-250`, `ppp.go:39-108`). The
   ICCN AVPs are not read.
4. LCP up: CHAP challenge with name "osvbng", 3 s retry, 10 tries
   (`lns_lifecycle.go:22-25,35-91`, `cmd/osvbngd/main.go:406`). The
   response is published as an AAA request on the bus with access
   type `l2tp`; the policy comes from the first subscriber group
   with access type `lns` (`lns_lifecycle.go:161-196,354-368`).
5. Accept: Framed-IP style attributes win, otherwise IPv4, IANA
   and PD are allocated from the group's profiles
   (`lns_lifecycle.go:290-306,373-491`). IPCP and IPv6CP open.
6. First NCP up: set the interface unnumbered to the service
   group's loopback, add the /32, /128 and PD routes via the plugin
   (`l2tpv2_set_session_ipv4/ipv6/delegated_prefix`), publish
   session state Active (`lns_lifecycle.go:526-633`).

#### PPP framing (0xFF03), exactly

rfc2661 5.3 (L2381-2386) says frames are stripped of "CRC, link
framing, and transparency bytes"; the RFC never mentions the
Address and Control octets. v0 treats their presence as static
per-session configuration, `ppp-framing: hdlc|compressed`, resolved
to `ppp_hdr_skip` 2 or 0 (`pkg/config/l2tp/config.go:17-48`).

| Path | Role | What v0 does |
| - | - | - |
| Go RX of punted PPP control | LNS | Strips a leading `ff 03` if present, else reads the protocol at offset 0 (`internal/l2tp/ppp.go:121-129`). Accepts both. |
| Go TX of PPP control | LNS | Never sends `ff 03`: body is protocol then packet (`ppp.go:159-170`), whatever `ppp-framing` says. |
| VPP RX, DECAP_IP | LNS | Reads the protocol at fixed offset `l2tp_len + ppp_hdr_skip`; no detection (`vpp:l2tpv2/l2tpv2_input.c:256-266`). |
| VPP TX, midchain | LNS | Rewrite contains `ff 03` iff skip is 2 (`vpp:l2tpv2/l2tpv2_output.c:91-99`). |
| VPP TX, encap-raw | LAC to LNS | PPPoE decap leaves the buffer at the protocol field (`vpp9c:osvbng_pppoe/osvbng_pppoe_decap.c:250-275`); encap-raw prepends `ff 03` iff skip is 2 (`vpp:l2tpv2/l2tpv2_encap_raw.c:163-183`). |
| VPP RX, DECAP_RAW then lac-tx | LNS to LAC | `l2tpv2-input` strips only the L2TP header and still reads a "protocol" at the skip offset for the trace; lac-tx strips `ff 03` if the first byte is `ff`, else not (`vpp9c:osvbng_pppoe/osvbng_pppoe_lac_tx.c:164-179`). Accepts both. |

On the LNS the profile or peer policy sets the value
(`cmd/osvbngd/main.go:430`). On the LAC the value is always 2: the
`TunnelSpec` default (`internal/l2tp/aaa.go:54`) is never
overridden and `ResolvePPPFramingLAC` has no caller.

The history: v0 first assumed the PPPoE shape (no `ff 03`) on the
L2TP path and LCP failed against xl2tpd's pppd, which sends the
prefix with ACFC rejected; bngblaster's LNS wanted it too (comment
at `vpp:l2tpv2/l2tpv2_encap_raw.c:153-158`). See
`context/research/pppoe.md` defect 17 and its oracle notes
(L655-670, L744-755, L827-836).

#### VPP plugin

Binapi (`vpp:l2tpv2/l2tpv2.api`): `l2tpv2_add_del_tunnel`,
`l2tpv2_add_del_session`, `l2tpv2_tunnel_dump`,
`l2tpv2_session_dump`, `l2tpv2_set_session_ipv4`,
`l2tpv2_set_session_ipv6`, `l2tpv2_set_delegated_prefix`. PPPoE
side: `osvbng_pppoe_set_lac_tunnel` (`vpp9c:osvbng_pppoe/
osvbng_pppoe.api:54-70`). Go wrappers: `pkg/southbound/vpp/
l2tp.go`, `sessions_pppoe.go:420-440`.

Tables: two `bihash_16_8`. Tunnel key (local ip, peer ip, local
tunnel id); session key (local ip, peer ip, local tunnel id, local
session id); values are pool indexes (`vpp:l2tpv2/l2tpv2.h:
217-255`). 64k session buckets, 2k tunnel buckets. A vector maps
sw_if_index to session index for DECAP_IP.

Nodes:

- `l2tpv2-input` (`vpp:l2tpv2/l2tpv2_input.c`). T=1: punt. T=0:
  version must be 2, header length from L, S and O bits, session
  lookup with addresses read from 28 bytes behind the L2TP header.
  DECAP_IP: IPv4 or IPv6 to `ip4-input` or `ip6-input` with RX
  sw_if_index set to the session interface; any other PPP protocol
  is punted to Go as protocol 6. DECAP_RAW: strip L2TP, set
  `opaque2[0]` to the session's opaque, go to the arc resolved at
  session add.
- `l2tpv2-encap-raw` (`vpp:l2tpv2/l2tpv2_encap_raw.c`): session
  pool index from `opaque2[0]`, prepend IP, UDP, a 6 byte L2TP
  header and optional `ff 03`, then `ip4-lookup` in the tunnel's
  FIB (always 0).
- DECAP_IP egress is a midchain adjacency on the per-session
  interface, stacked once at adjacency update on the peer's FIB
  entry or on a forced TX interface (`vpp:l2tpv2/l2tpv2.c:
  126-196`), with a fixup that writes IP and UDP lengths
  (`vpp:l2tpv2/l2tpv2_output.c:104-118`).
- `osvbng-pppoe-lac-tx` (`vpp9c:osvbng_pppoe/
  osvbng_pppoe_lac_tx.c`): PPPoE session from the sw_if_index in
  `opaque2[0]`, rebuild Ethernet, VLANs and PPPoE, to
  `interface-output`.
- PPPoE decap sends every frame of a session flagged
  `is_lac_tunneled` to `l2tpv2-encap-raw`, control and data alike
  (`vpp9c:osvbng_pppoe/osvbng_pppoe_decap.c:235-277`).

Data header on transmit is always flags 0x0002: no Length, no
sequence, no offset, no priority (`l2tpv2_encap_raw.c:39`,
`l2tpv2_output.c:32`). Outer IPv4 only, TTL 64, TOS 0, IP id 0,
UDP checksum 0, DF from the tunnel flag, which Go always passes
false (`internal/l2tp/component.go:400-403`).

The data nodes take no locks and allocate nothing per packet. They
are single-buffer loops with prefetch of the bucket and the pool
element.

MTU and MSS: nothing L2TP specific. No MRU negotiation aimed at
the tunnel path, no MSS clamp on LAC or LNS sessions, no MTU set on
the LNS session interface.

Counters: four node error counters on `l2tpv2-input`
(decapsulated, no session, truncated, unknown version; the last is
never incremented, `l2tpv2_input.c:135,363-365`), two on
encap-raw, three on lac-tx. No per-tunnel counters. No per-session
counters in RAW mode. In IP mode the session interface gets TX
counters from the normal output path; the input node sets the RX
sw_if_index but does not bump interface RX counters.

#### HA and restart

None. The component comment claims "HA / opdb integration"
(`internal/l2tp/component.go:28`); there is no opdb, checkpoint or
SRG code in `internal/l2tp/`. `Session.SRGName` is never assigned.
The only restart code is on the PPPoE side: a tunneled PPPoE
session persists the four L2TP ids (`pkg/models/session.go:
210-218`) and on restore asks the L2TP component for the pool
index (`internal/pppoe/setup.go:426-498`,
`internal/l2tp/component.go:236-255`). The L2TP component starts
empty after a restart, so the lookup always misses and the session
stays in `PhaseLACTunnelPending`; the code comment says retry "is
a follow-up" (`setup.go:424-425`).

#### Config surface

`pkg/config/l2tp/config.go`, documented in
`docs/configuration/l2tp.md`.

| Key | Read by code? |
| - | - |
| `l2tp.tunnel-pools.<p>.lns[].ipv4`, `.source-ipv4` | Yes, only to find a source address for a peer AAA named (`lac.go:465-491`) |
| `tunnel-pools.<p>.local-name` | No. SCCRQ Host Name is the constant "osvbng" (`main.go:406`) |
| `lns[].name`, `.secret`, `.preference`, `.vrf`, `.ppp-framing` | No |
| `profiles.<p>.hello-interval` | LNS only |
| `profiles.<p>.receive-window-size` | LNS advertisement only; default in code is 16, docs say 4 |
| `profiles.<p>.challenge-required`, `.ppp-framing` | LNS only |
| `profiles.<p>.session-limit`, `.df-bit`, `.tunnel-pool`, `.retransmit.*`, `.denylist.*`, `.proxy-lcp-mode`, `.max-attempts-per-subscriber` | No |
| `peer-policies.<n>.hostname`, `.secret`, `.profile`, `.ppp-framing` | Yes |
| `subscriber-groups.groups.<g>.l2tp.profile` | No. The LNS profile comes from the peer policy; the LAC uses none |
| access types `lac` (per VLAN range), `lns` (group level) | Yes |

The static tunnel-pool fallback the docs describe ("when AAA
returns no Tunnel-* attributes", `config.go:59-62`) does not
exist.

#### AAA attributes

Internal names in `pkg/aaa/attributes.go:55-67`, consumed by
`internal/l2tp/aaa.go:60-88`, with an optional `:<tag>` suffix.

| Attribute | Use |
| - | - |
| `tunnel.type` | Must be L2TP; also the LAC trigger |
| `tunnel.medium-type` | Compared with "IPv4", result discarded |
| `tunnel.server-endpoint` | LNS address, IPv4 literal only |
| `tunnel.client-endpoint` | Local address stored on the tunnel |
| `tunnel.password` | Tunnel secret |
| `tunnel.preference` | Sort key |
| `tunnel.assignment-id`, `tunnel.client-auth-id`, `tunnel.server-auth-id` | Parsed, never used |
| `tunnel.acct-connection`, `tunnel.acct-packets-lost` | Defined, never used |

The RADIUS provider has no rfc2868 decoding: no Tunnel-* names, no
tag handling, no Tunnel-Password decryption in
`plugins/auth/radius/`. Only the local auth provider can produce
these attributes, which is why suites 31, 44 and 49 all use it.
The RADIUS example in `docs/examples/l2tp-lac.md:133-150` cannot
work. LNS sessions consume the generic set (Framed-IP-Address,
Framed-IPv6 attributes, DNS, service group, pool overrides).

### Provenance

`git log --follow --format='%h %an %ad %s' --date=short` was run on
every file read. The owner commits as "Brandon" (squash merges) and
"BSpendlove". Claude co-author trailers exist in osvbng-vpp and are
the owner's sessions.

osvbng at `bbcf9e00`:

| File | Authors | Notes |
| - | - | - |
| `pkg/l2tp/*.go` (20 files, tests included) | Brandon | All from dae651d2, feat(l2tp) #305, 2026-05-15 |
| `internal/l2tp/*.go` (18 files) | Brandon | dae651d2; `component.go` also f7bad7bf (#324) |
| `pkg/config/l2tp/config.go` | Brandon | dae651d2 |
| `pkg/southbound/vpp/l2tp.go` | Brandon | dae651d2 |
| `pkg/handlers/show/l2tp/tunnels.go` | Brandon | - |
| `pkg/vpp/binapi/l2tpv2/*.ba.go` | Brandon, BSpendlove | Generated |
| `internal/pppoe/lac.go` | Brandon | dae651d2 and later owner commits |
| `docs/configuration/l2tp.md`, `docs/examples/l2tp-lac.md`, `l2tp-lns.md` | Brandon | dae651d2, 3b36b4d4, 5ce5f5dd |
| `tests/30-l2tp-lns/*`, `tests/31-l2tp-lac/*` | Brandon | See daemons row |
| `test-infra/xl2tpd/*` | Brandon | - |
| `tests/44-lac-vxlan-pwhe`, `tests/49-lac-evpn-pwhe` robot files | Brandon | - |
| `pkg/aaa/attributes.go`, `plugins/auth/radius/provider.go`, `pkg/autoconfig/autoconfig.go`, `pkg/dataplane/shm/ingress.go`, `pkg/southbound/vpp/punt.go`, `sessions_pppoe.go`, `pkg/ppp/phase.go`, `internal/ppp/dispatcher.go` | Brandon, BSpendlove | - |
| `internal/pppoe/session.go`, `internal/pppoe/setup.go`, `pkg/southbound/sessions.go` | Brandon, BSpendlove, **Tim Raphael** | b8f47a8e, #434 (in the list of external contributions): `AccessIfIndex` fields in lifecycle publishes, and the QoS scheduler dump types and interface methods in sessions.go. No LAC or L2TP line is his |
| `internal/pppoe/component.go` | Brandon, BSpendlove, **Tim Raphael** | Same #434 line of work; no LAC line is his |
| `tests/30-l2tp-lns/config/corerouter1/daemons`, `tests/31-l2tp-lac/config/corerouter1/daemons` | Brandon, co-author **Antonio** | `--follow` traces the copied FRR daemons file back to f6e46097 (#30), a squash with `Co-authored-by: Antonio`. Stock FRR file, not L2TP content |
| `pkg/vpp/binapi/l2tp/*.ba.go` | Brandon, co-author **Antonio** | Same squash f6e46097. These are generated bindings for upstream VPP's L2TPv3 plugin, unused by this feature |
| `cmd/osvbngd/main.go` | Brandon, BSpendlove, co-author **Antonio** | f6e46097 again; the L2TP wiring block is from dae651d2 |
| `test-infra/vpp-plugins/l2tpv2_plugin.so` | Brandon, BSpendlove, **Tim Raphael** | Binary. Rebuilt in 4b2effbf and 95e35f00 (#422, co-authored). Not source |

osvbng-vpp at `ff25936` (same content at `9c689fa`):

| File | Authors | Notes |
| - | - | - |
| `plugins/l2tpv2/*` (11 files) | BSpendlove | Subtree import db3ee54; the 21 pre-import commits (44a8ca8 to 0e47ce7) are all BSpendlove |
| `plugins/osvbng_punt/osvbng_punt_l2tp.c` | BSpendlove | Header says Apache-2.0, unlike the GPL l2tpv2 files |
| `plugins/osvbng_pppoe/osvbng_pppoe_lac_tx.c`, `osvbng_pppoe_decap.c`, `osvbng_pppoe.api`, `osvbng_pppoe_api.c`, `osvbng_pppoe.h` | BSpendlove, Brandon | Subtree import 3750b10; pre-import history owner only |
| `plugins/osvbng_pppoe/osvbng_pppoe.c` | BSpendlove, Brandon, **Tim Raphael** | 75a46a5, 2026-08-13, "parent session interfaces on the encap and harden teardown for reuse": a guard in `pppoe_update_adj`, `sup_sw_if_index` parenting, and a reordered session delete in `vnet_osvbng_pppoe_add_del_session`. That delete block also holds the owner's `lac_session_count` decrement as context. `osvbng_pppoe_set_lac_tunnel` is the owner's |

Verdict. Every file that is L2TP by name or purpose (`pkg/l2tp`,
`internal/l2tp`, the config package, the southbound wrapper, the
whole `l2tpv2` plugin, the punt L2TP node, the lac-tx node, docs,
suites 30 and 31, the xl2tpd image) is the owner's alone. No
commit by Christopher Adigun, Saphal, kbu9999 or nicko170 touches
anything read. Tim Raphael touched four Go files and one C file
that host the LAC hooks, never the hooks themselves. 75a46a5 is
not among the commits CLAUDE.md's list names for him (#426, #434,
83e99f4), but it is his code in a GPL repo: those hunks of
`osvbng_pppoe.c` cannot enter osvbng-vpp, and session teardown is
written fresh.
Antonio is not one of the five named contributors; the co-author
trailer is on one early squash and reaches nothing L2TP specific.

### Audited defects

Checked branch by branch against rfc2661. An earlier owner audit
(osvbng-context `design/dead-code-audit-2026-08.md:206-216`,
`todo.md:284-296`) and `context/design/v0-parity-plan.md:267-277`
already recorded items 4, 5, 9 (in part), 20, 26 and 27; they are
re-verified here.

Reliable delivery (rfc2661 5.8).

- **V0-L2TP-1. A ZLB advances Nr.** `Dispatch` calls
  `Channel.Recv` on every control frame before it looks for AVPs
  (`internal/l2tp/dispatch.go:76-90`); `Recv` increments `nr` when
  `ns == nr` (`pkg/l2tp/control_channel.go:251-261`). A peer's ZLB
  carries its next Ns, so it matches. rfc2661 5.8 (L2555-2565):
  the ZLB takes no sequence slot and "Nr of the next message sent
  is not be updated by the Ns of the ZLB". Consequence: the next
  real message from the peer has the Ns the ZLB used, is treated
  as a duplicate, dropped, and acknowledged. The peer believes it
  was delivered. After the first ZLB a tunnel receives, every
  later Hello, CDN, StopCCN or ICRQ from that peer is lost this
  way. Confirmed by an out-of-tree probe test against
  `ControlChannel` (Nr goes to 2 after a ZLB, the real Ns=1
  message is rejected). Session setup survives only because acks
  are usually piggybacked during the handshake. `Recv` also arms a
  ZLB in reply to a ZLB.
- **V0-L2TP-2. The control channel is shared by four goroutines
  with no lock.** The type documents single-goroutine use
  (`control_channel.go:66-68`) and the runner claims to serialise
  (`runner.go:31-34`). In fact `Tick` runs on the runner goroutine
  (`runner.go:102`), `Send` on the Hello goroutine
  (`runner.go:67-72`), `Recv` and `Send` on the punt consumer
  (`dispatch.go:77,119,166`) and `Send` on the PPPoE caller
  (`lac.go:191`). Data race on the queue, Ns, Nr and cwnd.
- **V0-L2TP-3. The peer's Receive Window Size is never read.** The
  send window is the constant 16 (`runner.go:131`);
  `SetPeerWindow` has no caller. rfc2661 4.4.3 (L1380-1382): if
  the AVP is absent assume 4; 5.8 (L2607-2617): never exceed the
  peer's window. A peer advertising 1 or 4 can be overrun.
- **V0-L2TP-4. Retransmit exhaustion does not clear the tunnel.**
  The dead callback unregisters the tunnel and tries to delete it
  in VPP (`runner.go:134-139`). It does not stop the runner or the
  Hello goroutine, release the tunnel id, touch any session, send
  StopCCN, or tell PPPoE or AAA. rfc2661 5.8 (L2597-2600): "the
  tunnel and all sessions within MUST be cleared". Consequence:
  subscribers of a dead LNS stay `tunneled` and black-holed; LNS
  subscribers stay Active with addresses held; the leaked Hello
  goroutine keeps queueing Hellos to the dead peer for the life of
  the process. The limit is also 4 retransmissions, not the 5 the
  RFC recommends and the docs state, because the first send counts
  (`control_channel.go:205,321-322`), and it is not configurable
  (`retransmit.*` unread).
- **V0-L2TP-5. Congestion avoidance is not implemented.** Both
  branches of `growCwndOnAck` add one per ack
  (`control_channel.go:290-298`). Appendix A (L4239-4243): one per
  cwnd acks above ssthresh. Low consequence.
- **V0-L2TP-6. A retransmitted SCCRQ creates another tunnel.**
  Every SCCRQ goes to `HandleSCCRQ`, which always allocates
  (`dispatch.go:63-64`, `lns.go:89-121`). There is no match on
  (peer, peer's Assigned Tunnel ID). One lost SCCRP gives the peer
  two SCCRPs with different ids and leaves a half-open tunnel with
  two goroutines until its retransmits run out, and then
  V0-L2TP-4 applies. No Tie Breaker handling (rfc2661 4.4.3
  L1219-1242); the AVP is neither sent nor read.

Teardown (rfc2661 5.6, 5.7, 6.4, 6.12, 7).

- **V0-L2TP-7. v0 never sends StopCCN or CDN.** `BuildStopCCN` and
  `BuildCDN` have no caller. rfc2661 7.2.1 (L3113-3164, L3208-3213)
  requires StopCCN on an unacceptable SCCRQ, SCCRP or SCCCN and on
  local close ("MUST send"); 7.4.1 and 7.4.2 (L3331-3351,
  L3430-3455) require CDN on an unacceptable ICRQ, ICRP or ICCN
  and on local close or line drop. Every error path only returns a
  Go error that is logged at debug (`runner.go:174-176`):
  unknown LAC hostname, missing or wrong challenge response
  (`lns.go:150-154`, `lac.go:231-239`), VPP failures
  (`lac.go:382-388`), component stop (`component.go:190-212`).
  Consequences: a PPPoE subscriber that disconnects leaves its
  L2TP session and its whole tunnel up at the LNS (no hook from
  PPPoE teardown into L2TP exists); an LNS session whose
  authentication fails or whose LCP terminates is never cleared
  toward the LAC; a failed tunnel authentication leaves the tunnel
  half open on both ends.
- **V0-L2TP-8. Received StopCCN is not acknowledged and its
  sessions are not cleared.** `HandleStopCCN` stops the runner at
  once (`lns.go:261-267`), so the ZLB that `Recv` scheduled for
  200 ms later is never sent. rfc2661 5.7 (L2495-2499): the
  receiver "MUST send a ZLB ACK" and keep state for a full
  retransmission cycle. The handler does not walk `t.Sessions`:
  no VPP session delete, no address release, no accounting stop,
  no event to PPPoE. rfc2661 6.4 (L2722-2724): all sessions are
  implicitly cleared. The following `DeleteL2TPTunnel` then fails
  with INSTANCE_IN_USE and is only logged (`component.go:426-431`).
- **V0-L2TP-9. Received CDN only edits a map.** `HandleCDN` marks
  the FSM and removes the session from the tunnel map
  (`lns.go:253-258`). rfc2661 6.12 (L2975-2977): the peer "MUST
  clean up any resources". Not done: VPP session delete
  (`DeleteL2TPSession` has no caller anywhere), route removal,
  pool release, Released lifecycle event and Accounting-Stop, CHAP
  timer stop, and on the LAC the PPPoE session (it stays
  `tunneled`, no PADT, bridge flag still set). The Result Code AVP
  is never parsed, so the reason is lost and the denylist cannot
  be fed.
- **V0-L2TP-10. Leaked VPP state breaks id reuse.** Because
  sessions are never deleted in VPP and LNS session ids are
  lowest-free, the first new ICRQ on a tunnel after any CDN gets a
  session id VPP still holds; `l2tpv2_add_del_session` returns
  TUNNEL_EXIST (`vpp:l2tpv2/l2tpv2_session.c:139-140`), `HandleICRQ`
  fails (`lns.go:224-227`) and, per V0-L2TP-7, the LAC gets no
  answer. Any LAC that keeps its tunnel across calls cannot
  redial. After an osvbngd restart the tunnel allocator restarts
  at 1 while VPP still holds tunnel 1 for that peer, so the first
  tunnel add fails the same way. Every per-session interface ever
  created stays up.
- **V0-L2TP-11. No state-machine checks on the session path.**
  `Dispatch` does not check the tunnel FSM before ICRQ, ICRP, ICCN
  or CDN (`dispatch.go:92-135`); `CanForwardSession` has no
  caller. An ICRQ on a tunnel still in WaitCtlConn (before the
  SCCCN challenge response is verified) is rejected only because
  the VPP tunnel does not exist yet. With the FSM errors there is
  again no CDN or StopCCN.

Header and AVPs (rfc2661 3.1, 4.1, 4.2, 4.3).

- **V0-L2TP-12. Reserved header bits cause a drop.**
  `header.go:109-111`. rfc2661 3.1 (L533-534): reserved bits are
  "ignored on incoming messages". The same file does not enforce
  what is required of control messages: L=1, S=1, O=0, P=0
  (L530-549). The payload slice is not cut to the Length field
  (`header.go:161-171`), so UDP trailing bytes are parsed as AVPs.
- **V0-L2TP-13. Reserved AVP bits and hidden AVPs fail the whole
  message.** `avp.go:68-70,90-92`. rfc2661 4.1 (L697-698): a
  reserved bit set means "treated as an unrecognized AVP", then
  the M bit decides. Hiding (4.3) is not implemented: a hidden AVP
  after a Random Vector is passed up still encrypted, and
  `FindFirst` returns its ciphertext as if it were the value. No
  AVP is ever sent hidden.
- **V0-L2TP-14. Unknown AVPs and unknown message types are never
  evaluated.** No code looks at the M bit of an AVP it does not
  know; `ErrorUnknownMandatoryAVP` is unused. rfc2661 4.1
  (L700-708) and 4.4.1 (L937-944): unknown M-bit AVP terminates
  the session or tunnel; unknown M-bit message type clears the
  tunnel. v0 acks the message and returns an error. Mandatory AVP
  presence is checked only for Host Name, Assigned Tunnel ID and
  Assigned Session ID. Protocol Version, Framing and Bearer
  Capabilities are never read. The first-AVP rule is not enforced
  for dispatch (an empty type falls through as type 0).
- **V0-L2TP-15. ICCN is built wrong.** `messages.go:191-200`.
  (a) Call Errors and ACCM are added to every ICCN, citing
  sections that do not exist. rfc2661 4.4.6 (L2158, L2211): Call
  Errors belongs to WEN, ACCM to SLI; 6.8 (L2850-2875) lists
  neither. An earlier build sent them with M=1 and bngblaster
  answered CDN 2/6 (`avp_catalog.go:225-228`). (b) Last Sent and
  Last Received LCP CONFREQ are emitted with M=1; the RFC says
  "MUST be set to 0" (L1967-1968, L1988-1989). (c) Proxy Authen ID
  is never sent; it "MUST be present for Proxy authen types 2, 3
  and 5" (L2114-2115), and an LNS cannot verify a CHAP response
  without the identifier. (d) PAP is never proxied
  (`internal/pppoe/lac.go:356`). (e) Tx Connect Speed is the
  constant 1,000,000,000 (`messages.go:178-181`), not the access
  rate, with no way for AAA or config to set it. (f) No Calling
  Number, Called Number or Physical Channel ID in ICRQ, so the LNS
  gets no circuit or remote id.
- **V0-L2TP-16. CDN result codes are off by one from 8 up.**
  `result_codes.go:31-33` has no dial tone = 8, timeout = 9, no
  framing = 10. rfc2661 4.4.2 (L1054-1058): busy = 8, no dial tone
  = 9, timeout = 10, no framing = 11.
- **V0-L2TP-17. Section citations are invented.** The catalog
  cites 4.4.1 to 4.4.31 for individual AVPs
  (`avp_catalog.go:14-52`); rfc2661 has 4.4.1 to 4.4.6. The
  channel cites 5.4 for ZLB and Ns/Nr; that is 5.8. `lac.go:357`
  cites "4.4.30" for Proxy Authen Type. The code was written from
  memory, which is how 1, 12, 13, 15 and 16 got in.

UDP and addressing (rfc2661 8.1, 9.1).

- **V0-L2TP-18. Peer UDP port is assumed to be 1701.** The LNS
  stores `PeerPort: 1701` and never looks at the SCCRQ source port
  (`lns.go:99-100`, `dispatch.go:154`); the LAC never adopts the
  SCCRP source port (`lac.go:151-152`). rfc2661 8.1 (L3763-3770):
  the initiator "picks an available source UDP port (which may or
  may not be 1701)", the recipient replies to it and may pick its
  own. A LAC with an ephemeral source port, or behind NAT, cannot
  bring a tunnel up; data encap uses the same wrong port.
- **V0-L2TP-19. Control source address is the kernel's choice.**
  `KernelUDPTransport.Send` ignores `localIP`
  (`sender_udp.go:115-120`) on a wildcard socket. The tunnel
  stores the SCCRQ destination or the configured source, and VPP
  encapsulates data from that address, so control and data can
  leave from different addresses whenever the tunnel address is a
  loopback. Control also bypasses VPP entirely: it needs linux-cp
  and a kernel route, cannot follow a VRF (`lns[].vrf` is unread,
  the VPP tunnel FIB is always 0, `vpp:l2tpv2/
  l2tpv2_session.c:53`), and a non-VPP UP could not provide it.
- **V0-L2TP-20. One tunnel per subscriber.** `tryLACTunnel` never
  reuses a tunnel (`lac.go:128-171`) and `lacPending` holds one
  request per tunnel. rfc2661 7.2.1 has "established, local open
  request (new call)" (L3156-3158) for exactly this. Consequences:
  three extra messages, two goroutines and a 60 s Hello per
  subscriber; at most 65,535 subscribers per LNS; real LNS tunnel
  limits are hit at once; `Tunnel-Assignment-ID` grouping and
  `session-limit` mean nothing.
- **V0-L2TP-21. Ids are sequential from 1.** `id_allocator.go:27`,
  `lns.go:198`, `lac.go:294`. rfc2661 9.1 (L3890-3894): ids
  "SHOULD be selected in an unpredictable manner rather than
  sequentially".
- **V0-L2TP-22. UDP checksum is zero on all data.**
  `vpp:l2tpv2/l2tpv2_encap_raw.c:203`, `l2tpv2_output.c:84`.
  rfc2661 8.1 (L3786-3788): checksums "MUST be enabled for both
  control and data messages" by default; off is an option.
- **V0-L2TP-23. Outer IP id is always 0 with DF clear.**
  `l2tpv2_encap_raw.c:189-191`, `l2tpv2_output.c:71-73`. With no
  MTU or MSS handling (V0-L2TP-31) full-size packets are
  fragmented after encap, and all fragments of all packets of a
  tunnel share id 0, so the far end can reassemble across
  packets.

Data channel (rfc2661 3.1, 5.4).

- **V0-L2TP-24. Data sequencing is absent.** The plugin skips Ns
  and Nr on receive and never sets S (`vpp:l2tpv2/
  l2tpv2_input.c:85-86`, `l2tpv2_encap_raw.c:39`). The Sequencing
  Required AVP (M=1) is not read. rfc2661 5.4 (L2428-2439): with
  that AVP sequence numbers "MUST be present at all times", and a
  LAC that receives sequenced data "MUST begin sending sequence
  numbers". The Length field is never sent or checked; the P bit
  is never set on LCP echoes (3.1 L542-547, a should).
- **V0-L2TP-25. Fixed-offset PPP parse on the LNS.** A session
  configured `hdlc` whose peer omits `ff 03` (or the reverse) has
  its IP packets read as an unknown protocol, punted to Go, and
  dropped there without a counter (`l2tpv2_input.c:259-317`,
  `internal/l2tp/ppp.go:130-132`). Go and lac-tx accept both
  forms; this node does not. The rfc1662 3.2 rule (a protocol
  field never starts with 0xff) costs one compare. Related: Go
  never sends `ff 03` on LNS control frames whatever the knob
  says, so the two halves of one session disagree on the wire.
- **V0-L2TP-26. LAC framing knob is dead.** `ppp-framing` on a
  tunnel-pool LNS entry or LAC profile is never applied
  (`aaa.go:54`, `ResolvePPPFramingLAC` uncalled).
- **V0-L2TP-27. Session headers assume a fixed underlay.**
  `l2tpv2-input` finds the IP header at exactly 28 bytes behind
  the L2TP header (`l2tpv2_input.c:235-237`); IP options shift it.
  The punt rewind assumes Ethernet plus VLAN flags
  (`:190-197`), so a control frame arriving over any other
  encapsulation is rewound to the wrong place.
  `l2tpv2_header_len` reads the Offset Size field before any
  length check beyond 6 bytes (`:78-93,175,218`).

Role behaviour.

- **V0-L2TP-28. No failover and no denylist.** After the SCCRQ is
  queued `StartLACSession` returns success (`lac.go:91-92`); a
  timeout, StopCCN or CDN from that LNS never tries the next
  candidate. `denylist.Add` has no caller, so `IsDenied` is always
  false. `DenylistForStopCCN` and `DenylistForCDN` are unused.
  `max-attempts-per-subscriber` is unread. The PPPoE session has
  no bring-up timer of its own for the pending phase.
- **V0-L2TP-29. The LAC answers authentication for the LNS.** The
  LAC sends CHAP-Success or PAP-Ack itself once the L2TP session
  is up (`internal/pppoe/lac.go:133-138`), before the LNS has seen
  a credential, and with no proxy LCP AVPs sent the LNS must
  restart LCP toward a client that believes it is authenticated.
  The docs promise proxy LCP (`docs/examples/l2tp-lac.md:160-163`).
- **V0-L2TP-30. The LNS ignores ICCN.** `HandleICCN` reads no AVP
  (`lns.go:240-250`): proxy LCP and proxy authentication are
  discarded, LCP always restarts, CHAP-MD5 is always demanded.
  `proxy-lcp-mode` documents `forward` as the default and is
  unread. rfc2661 9.5 (L3957-3961) requires proxy authentication
  to be configurable off, which presumes it exists. Further LNS
  gaps: it sends no LCP echo, so a dead subscriber is never
  detected; LCP down only sets a phase (`lns_lifecycle.go:48-50`);
  IANA and PD are allocated and routed but no RA or DHCPv6 is ever
  sent (osvbng-context `todo.md:142-145`); the session is
  installed in VRF 0 at ICRQ and never moved to the service
  group's VRF (`lns_lifecycle.go:567-571`); every session uses the
  first `lns` group whatever the tunnel or LAC
  (`lns_lifecycle.go:354-368`).
- **V0-L2TP-31. No MTU or MSS handling.** LAC PPPoE sessions are
  added with MTU 1500 and clamping off (`internal/pppoe/
  lac.go:288-289`); LNS sessions get neither. A 1492 byte PPPoE
  payload becomes a 1530 byte outer packet on a 1500 byte core.
  rfc2661 8.1 (L3779-3784) points at MRU negotiation for this.
  lac-tx does not check the access MTU either.
- **V0-L2TP-32. Unauthenticated resource use on the LNS.** A VPP
  interface is registered per ICRQ, before any PPP authentication
  (`lns.go:224`), with no session limit (`session-limit` unread)
  and no cleanup (V0-L2TP-9). The LAC identity check is a
  cleartext hostname compare unless `challenge-required` is set.
  Control frames and LNS PPP control share one punt protocol and
  one 500/s limiter, so an LCP echo burst can starve Hello and
  tear tunnels down.

Rules of the new tree.

- **V0-L2TP-33. Node-local handles cross the boundary.** The L2TP
  session pool index is returned in a field named `sw_if_index`
  (`vpp:l2tpv2/l2tpv2_session.c:250-260`), stored as
  `Session.SwIfIndex` (`lac.go:389-391`), published on the bus as
  `LACL2TPSessionIndex` (`lac.go:436`) and written back into the
  PPPoE plugin. The PPPoE session's sw_if_index is handed to the
  L2TP plugin as `raw_opaque`. `encap_if_index`, the tunnel index
  and a graph node name (`lacRawNextNode`, `lac.go:407`) are all
  in southbound signatures. The LNS lifecycle event carries
  `IfIndex`. Rule 5: none of these survive a move to another UP or
  a VPP restart, and `ResolveLACSessionIndex` exists only to paper
  over that (`component.go:224-255`).
- **V0-L2TP-34. Binapi is not idempotent.** Tunnel add of an
  existing key returns TUNNEL_EXIST, session add likewise, both
  deletes of an absent key return NO_SUCH_ENTRY, tunnel delete
  with sessions returns INSTANCE_IN_USE (`vpp:l2tpv2/
  l2tpv2_session.c:39-40,66-71,139-140,266-267`). There is no
  update: a changed peer session id, port or framing needs delete
  then add. `osvbng_pppoe_set_lac_tunnel` returns -1 for an
  unknown interface. Go keeps its own `installedInVPP` flag to
  avoid the errors (`component.go:390-409`). The three
  `set_session_*` calls are idempotent for the same value and
  replace in one handler for a new one, by remove then add
  (`:330-345`). `session_dump` returns the FIB index in a field
  named `decap_vrf_id` (`vpp:l2tpv2/l2tpv2_api.c:194`).
- **V0-L2TP-35. The midchain never restacks.** The adjacency is
  stacked once on the peer's FIB entry
  (`vpp:l2tpv2/l2tpv2.c:121-125,177-194`); the tunnel's embedded
  `fib_node_t` is never registered. A route change to the LAC
  black-holes every LNS session until it is recreated. The
  plugin's README lists this as a known limitation.
- **V0-L2TP-36. Invented policy in code.** The LAC PPPoE session
  gets client address `192.0.2.(sid % 254 + 1)`
  (`internal/pppoe/lac.go:277-278`), which collides across
  sessions and installs a route nobody chose. Also constants an
  operator or RADIUS should own: hostname "osvbng", vendor name
  empty, window 16, LAC Hello 60 s, CHAP 3 s by 10, framing sync
  and bearer digital, TTL 64, TOS 0, ZLB delay 200 ms, the
  welcome and failure strings.
- **V0-L2TP-37. Accounting inputs are missing.** No RX counter on
  LNS session interfaces, nothing per session in LAC mode, nothing
  per tunnel (see "VPP plugin" above). rfc2867 tunnel accounting
  (Tunnel-Start, Tunnel-Link-Start and their stops) does not exist;
  the two `tunnel.acct-*` names are placeholders.
- **V0-L2TP-38. Rule 9 and 10 answers are all no.** IPv4 underlay
  only (`vpp:l2tpv2/l2tpv2_api.c:38-42`, `dispatch.go:25`). The
  LAC bridge is welded to PPPoE by name on both sides. One
  component holds both roles, the PPP stack and the UDP socket.
  No state leaves the process; a restart or switchover loses every
  tunnel and nothing tells the peer.
- **V0-L2TP-39. Documentation states what the code does not do.**
  `docs/configuration/l2tp.md` documents eleven keys that are
  unread, a window default of 4 where the code uses 16, a RADIUS
  contract the provider cannot parse, and denylist triggers that
  match neither the code nor the RFC. The plugin README says the
  plugin does not register UDP/1701 (it does) and names messages
  `osvbng_l2tpv2_*` (they are `l2tpv2_*`, README L167-173).

Absent from v0 altogether: outgoing calls (OCRQ, OCRP, OCCN), WEN,
SLI handling (rfc2661 6.14 L3005-3009 says the LAC "MUST be able
to update"), AVP hiding, Tie Breaker, data sequencing, Length,
Offset on transmit and Priority bits, tunnel reuse, session
limits, any locally originated teardown, L2TP over IPv6, tunnels
in a VRF, RADIUS tunnel attributes and tunnel accounting, proxy
LCP in either role, PAP proxy, LNS-side IPv6 service, LCP echo
toward LNS subscribers, HA, restart recovery.

Test gaps in suites 30 and 31 (and 44, 49, which reuse 31's
shape). Every case is a bring-up or steady-state check with one
session and one tunnel. Nothing tests: any teardown in either
direction (CDN, StopCCN, subscriber disconnect, LCP terminate,
admin clear); a second session, so tunnel reuse and id reuse are
unseen; packet loss, retransmission, duplicates or a ZLB followed
by a real message; a tunnel timeout or Hello loss; LNS-side tunnel
authentication (suite 30 runs with `challenge-required: false` and
xl2tpd does not challenge) or a wrong secret; an unknown LAC
hostname; a non-1701 source port; RADIUS; PAP; hidden AVPs;
unknown AVPs; `ppp-framing: compressed`; IPv6 forwarding on the
LNS (addresses are allocated, never pinged); MTU-sized packets or
fragmentation; accounting; restart or HA; scale. Suite 30's
"Verify LNS Session Active" and suite 31's "LAC Session Is
Tunneled" are also true after the peer has gone away, by
V0-L2TP-4, 8 and 9. The three suites the legacy spec named,
lns_unknown_peer_reject, lns_v3_reject and lac_tunnel_auth_fail,
were never written (osvbng-context
`design/dead-code-audit-2026-08.md:210`).

### What the v0 lab suites assert

#### tests/30-l2tp-lns

Topology (`30-l2tp-lns.clab.yml`): `lac` (xl2tpd and pppd from
Debian 12, image `veesixnetworks/xl2tpd:local`, 10.10.0.2/30) to
`corerouter1` (FRR 8.4.1, OSPF, static route for 100.64.0.0/16) to
`bng1` (osvbng as LNS, eth1 10.20.0.2/30, loop100 100.64.0.1 and
2001:db8:1::1). xl2tpd is the LAC oracle and its pppd is the
subscriber. bngblaster is not used: it cannot act as a LAC
(`test-infra/xl2tpd/README.md:9-11`).

Oracle config (`config/lac/`): `xl2tpd.conf` has one `[lac lns]`
section, `lns = 10.20.0.2`, `require chap = yes`, `require
authentication = yes`, `length bit = yes`, `autodial = yes`,
`redial = yes`. `options.xl2tpd`: `require-chap`, PAP, EAP and
MS-CHAP refused, `noccp`, `mtu 1410`, `mru 1410`, `name user1`,
`ipcp-accept-local`, `ipcp-accept-remote`, `usepeerdns`.
`chap-secrets`: user1, password test. `l2tp-secrets`: `* * shared`
(unused, no tunnel challenge is configured). The entrypoint
addresses eth1, waits for the LNS to answer ping, starts xl2tpd
and writes `c lns` to its control pipe.

BNG config (`config/bng1/osvbng.yaml`): one `lns` group with
`aaa-policy` (authenticate true), local auth with `allow_all:
true`, peer policy hostname "lac", secret "shared", profile with
window 16, Hello 60 s, `challenge-required: false`,
`proxy-lcp-mode: forward` (unread). IPv4 pool 100.64.0.0/16, IANA
2001:db8:1::/64, PD /56 from 2001:db8:2::/40.

| Case | Proves |
| - | - |
| Verify BNG Is Healthy | osvbng started |
| Verify VPP Is Running | `show version` answers |
| Verify L2TPv2 Plugin Loaded | `show plugins` lists l2tpv2 |
| Verify ppp0 Comes Up On LAC | Within 90 s pppd has an IPv4 in 100.64.0.x: SCCRQ to ICCN, LCP, CHAP, IPCP all completed against xl2tpd |
| Verify LNS Session Active | The API lists exactly one session with state active and access type l2tp |
| Verify L2TP Tunnel In osvbng API | `/api/show/l2tp/tunnels` contains Established, Role LNS, PeerHostname lac |
| Verify Subscriber Got IP From Local Pool | Session row has Username user1 and an address in 100.64 |
| Verify Per-Session VPP Interface | `show l2tpv2 session` says `mode ip`; `l2tpv2_session0` exists and is unnumbered to loop100 |
| Verify Dataplane Ping LNS Gateway | 3 pings from ppp0 to 100.64.0.1: decap, local delivery, midchain encap |
| Verify Dataplane Ping BNG Loopback | 3 pings to 10.254.0.1 |
| Verify Dataplane Transit Through BNG | 3 pings to 10.254.0.2 on corerouter1: forwarding both ways through the LNS |

#### tests/31-l2tp-lac

Topology (`31-l2tp-lac.clab.yml`): `subscribers` (bngblaster
0.9.30) has two links to `bng1` (osvbng as LAC): eth1 is the
PPPoE access, eth2 is the L2TP backbone 10.0.0.0/30. bngblaster is
both the PPPoE client oracle and the LNS oracle in one process.
`corerouter1` hangs off bng1 eth3 and takes no part.

Oracle config (`config/subscribers/config-l2tp-lac.json`): network
interface eth2 10.0.0.2/30 gateway 10.0.0.1; access eth1 PPPoE,
1:1 VLANs outer 200 inner 1-10; PPP CHAP, username
`wholesale-ppp-username`, password `wholesale-password`; IPCP and
IP6CP on; access line `agent-remote-id` `user{session-global}`;
one `l2tp-server` at 10.0.0.2 with secret "shared", window 16,
Hello 60; one session.

BNG config (`config/bng1/osvbng.yaml`): group `pppoe-lac`, VLANs
200-210 with access type `lac`; AAA policy `format:
$agent-remote-id$`, `authenticate: false`; local auth with
`allow_all: false`; tunnel pool with `source-ipv4: 10.0.0.1`. The
case "Provision Local User" creates user1 with `tunnel.type` L2TP,
`tunnel.medium-type` IPv4, `tunnel.server-endpoint` 10.0.0.2,
`tunnel.password` shared.

| Case | Proves |
| - | - |
| Verify BNG Is Healthy, Verify VPP Is Running | Start-up |
| Provision Local User With Tunnel Attributes | The lookup key is the remote id, not the PPP username: the PPP username is absent from the local database |
| Establish LAC Subscriber Session | Within 60 s one session has state tunneled |
| Verify Tunnel In osvbng API | The sessions output contains "tunneled" and 10.0.0.2 |
| Verify L2TP Tunnel Established On LNS | bngblaster `l2tp-tunnels` state Established: SCCRQ, SCCRP, SCCCN with challenge authentication in both directions |
| Verify L2TP Session Established On LNS | bngblaster `l2tp-sessions` state Established: bngblaster accepted v0's ICCN and proxy CHAP AVPs |
| Verify Subscriber Got IP From LNS | bngblaster's PPPoE session has an IPv4: LCP and IPCP ran end to end across the bridge |
| Verify L2TP Data Flowed | bngblaster tunnel counters `data-packets-rx` and `-tx` are both above zero |
| Verify Show L2TP Tunnels | Established, Role LAC, PeerIP 10.0.0.2 |
| Verify Subscriber Session Has L2TP Binding | The session row has an L2TP object with LocalTunnelID 1 and PeerTunnelID 1 |

Suites 44-lac-vxlan-pwhe and 49-lac-evpn-pwhe repeat the suite 31
cases with the PPPoE access arriving over a pseudowire headend,
and add a transport binding check and "Verify Traffic Rides The
Access Tunnel". They assert nothing more about L2TP.

Notes for the new oracles. bngblaster as LNS rejects an ICCN with
an unknown M-bit AVP (CDN 2/6) and one with no Tx Connect Speed
(CDN 2) (`pkg/l2tp/avp_catalog.go:225-228`,
`messages.go:174-177`); it accepted v0's ICCN without Proxy Authen
ID. xl2tpd's pppd sends `ff 03` on every data frame and needs the
LNS to accept it. xl2tpd uses source port 1701 and does not
challenge unless told to, so it hid V0-L2TP-18 and left the LNS
authentication path unrun.

## Oracles and real equipment

Every claim below cites a file and line, or a document and heading.
"not found" means the sources read do not say. Nothing here is from
memory. All sources are study only.

Source key (paths shortened in the citations):

- BB: a local checkout of `bngblaster`, tag `0.9.30`, HEAD
  `f6831b0cf4cec1b36fbb4653c19c638fda1b99df`. Code paths are under
  `code/bngblaster/src/`, docs under `docsrc/sources/`.
- XL: xl2tpd `v1.3.18`, commit
  `a713b98c51aaadd1f598be2ad6f580b514814974` (git describe prints
  `debian/1.3.18-1`), cloned from github.com/xelerance/xl2tpd. This
  is the version Debian 12 ships (sources.debian.org API: bookworm
  = 1.3.18-1), and the v0 image is `debian:12-slim` plus the
  `xl2tpd` and `ppp` packages
  (`osvbng/test-infra/xl2tpd/Dockerfile:5-9`). The ppp package in
  bookworm is 2.4.9-1+1.1 (same API). pppd source was not read.
- LK: Linux v6.8, `net/l2tp/l2tp_ppp.c`, `net/l2tp/l2tp_core.c`,
  `drivers/net/ppp/ppp_async.c` (raw.githubusercontent.com,
  torvalds/linux, tag v6.8).
- AP: a local checkout of `accel-ppp-ng`, HEAD
  `3e30d9b74073bfa7af37434874a30d8c3275b598` (no tag), paths under
  `accel-pppd/`.
- RFC: `context/research/specs/rfc/rfc2661.txt`, `rfc1662.txt`.
- V0: a local checkout of `osvbng` (the v0 suites and image).
- VD: `context/research/specs/l2tp/*.md` (vendor material).

### What the specs say on the compared points

- PPP frame content. rfc2661 5.3 (not 5.4): "PPP frames from the
  remote system are received at the LAC, stripped of CRC, link
  framing, and transparency bytes, encapsulated in L2TP". The text
  does not say whether the Address and Control octets are part of
  "link framing". rfc2661 has no other sentence on it (grep for
  "Address and Control", "0xff", "HDLC" finds only the 5.3 text and
  the rfc1662 reference).
- Address and Control on receive. rfc1662 3.2,
  Address-and-Control-Field-Compression: "On reception, the Address
  and Control fields are decompressed by examining the first two
  octets. If they contain the values 0xff and 0x03, they are
  assumed to be the Address and Control fields. If not, it is
  assumed that the fields were compressed and were not
  transmitted."
- Header bits. rfc2661 3.1: L "MUST be set to 1 for control
  messages"; S "MUST be set to 1 for control messages"; O "MUST be
  set to 0 (zero) for control messages"; on data all three are
  optional. "In data messages, Nr is reserved and, if present (as
  indicated by the S-bit), MUST be ignored upon receipt."
- Data sequencing. rfc2661 5.4: with Sequencing Required "sequence
  numbers MUST be present at all times"; otherwise "sequencing
  presence is under control of the LNS", and the LAC "MUST stop
  sending" or "MUST begin sending" to follow what the LNS sends.
- UDP ports. rfc2661 8.1: the initiator "picks an available source
  UDP port (which may or may not be 1701), and sends to the desired
  destination address at port 1701. The recipient picks a free port
  on its own system (which may or may not be 1701), and sends its
  reply to the initiator's UDP port and address".
- Hello. rfc2661 5.5: sent "after a specified period of time has
  elapsed since the last data or control message was received on a
  tunnel". No default value is given.
- Retransmission. rfc2661 5.8: "a recommended default is 1 second";
  "MUST employ an exponential backoff interval"; a cap "MUST be no
  less than 8 seconds"; retries "a recommended default is 5, but
  SHOULD be configurable".
- Receive window. rfc2661 5.8: an implementation "MUST accept a
  window of up to 4 from its peer"; "A value of 0 for the Receive
  Window Size AVP is invalid."
- Tunnel authentication. rfc2661 5.1.1: optional; "If a Challenge
  AVP is received in an SCCRQ or SCCRP, a Challenge Response AVP
  MUST be sent in the following SCCRP or SCCCN".
- Unknown mandatory AVP. rfc2661 4.2: "Receipt of an unknown AVP
  that has the M-bit set is catastrophic to the session or tunnel
  it is associated with."
- Proxy LCP and auth. rfc2661 4.4.5: the information "may be used
  to initiate the PPP LCP and authentication systems on the LNS,
  allowing PPP to continue without renegotiation of LCP. Note that
  the LNS policy may be to enter an additional round of LCP
  negotiation and/or authentication if the LAC is not trusted."
  The proxy LCP AVPs carry "The M-bit for this AVP MUST be set to
  0."
- Message Type. rfc2661 4.4.1: "The Message Type AVP MUST be the
  first AVP in a message".

### bngblaster

Version: 0.9.30 (BB above). The v0 lab image is the same version
(`veesixnetworks/bngblaster:0.9.30`,
V0 `tests/31-l2tp-lac/31-l2tp-lac.clab.yml`).

Roles. LNS only. The doc says it "can emulate L2TPv2 (RFC2661) LNS
servers to be able to test the L2TPv2 LAC functionality"
(BB `access/l2tp.rst:6-8`). There is no LAC mode. The only control
messages `bbl_l2tp_send` is ever called with are ZLB, SCCRP,
StopCCN, HELLO, ICRP, CDN and CSURQ (`bbl_l2tp.c:147, 402, 734-739,
878, 900, 977, 1430, 1478, 1546`), and the encoder has cases for
SCCRP, StopCCN, ICRP, CDN and CSURQ only
(`bbl_l2tp_avp.c:750-896`). It never sends SCCRQ, SCCCN, ICRQ or
ICCN. The issue text "bngblaster's LNS and LAC behaviour" is wrong
on this point. The v0 image README says the same: "bngblaster does
not support acting as an L2TPv2 LAC"
(V0 `test-infra/xl2tpd/README.md`). The PPPoE client side of the
same process plays the subscriber behind the LAC under test.

Transport.

- UDP source and destination are both fixed at 1701 on everything
  it sends, control (`bbl_l2tp.c:465-466`), data
  (`bbl_l2tp.c:550-551`) and stream traffic
  (`bbl_stream.c:914-915`). It does not reply to the initiator's
  source port.
- It decodes a packet as L2TP only when destination and source
  port are both 1701 (`bbl_protocols.c:3396-3399`). An SCCRQ from
  any other source port is never seen by the L2TP code.
- Tunnel lookup for SCCRQ retries is by peer IP and peer tunnel id
  (`bbl_l2tp.c:631-650`).

Control channel.

- Sends T, L, S set and version 2 on control
  (`bbl_protocols.c:1555-1561, 1568`). On receive a control message
  without L or without S is a decode error
  (`bbl_protocols.c:4213-4215, 4233-4235`).
- The first AVP must have vendor 0 and type 0: the decoder skips
  the first AVP's flags and length, requires the next four octets
  to be zero and reads the message type
  (`bbl_protocols.c:4260-4265`). The M bit of the Message Type AVP
  is not checked.
- Ns and Nr: in-order test is `nr == ns` (`bbl_l2tp.c:1137`);
  duplicates get a ZLB (`bbl_l2tp.c:1227-1242`); out-of-order
  messages are counted and dropped, not queued
  (`bbl_l2tp.c:1243-1252`). Nr is rewritten at send time on every
  transmit including retransmits (`bbl_l2tp.c:336-337`).
- Retransmit: backoff is `1 << (retries - 1)` seconds, so 1, 2, 4,
  8, 16 with no cap (`bbl_l2tp.c:322`). After `max-retry`
  retransmissions (default 5, `bbl_config.c:4421-4425`) it sends
  StopCCN result 2 error 6 "max retry" (`bbl_l2tp.c:341-350`).
- Congestion: rfc2661 appendix A slow start by default, or fixed
  window 1 ("slow"), or the peer's full window ("aggressive")
  (`bbl_l2tp.c:1156-1193`, BB `configuration/lns.rst:20-27`).
- Receive window: advertises `receive-window-size`, default 16
  (`bbl_config.c:4415-4419`, `bbl_l2tp_avp.c:805-815`). Assumes the
  peer's window is 4 until told (`bbl_l2tp.c:604`).
- Hello: default 30 s (`bbl_config.c:4462-4466`; 0 is accepted by
  the parser and disables it, the doc says range 1 - 65535). It is
  a fixed period counted from tunnel establishment, sent only when
  the transmit queue is empty, and not reset by received traffic
  (`bbl_l2tp.c:399-404`). There is no separate receive timeout.
- Tunnel setup timeout 30 s in Wait-Control-Connection
  (`bbl_l2tp.c:390-397`).

AVPs sent, in order (`bbl_l2tp_avp.c:738-896`).

- SCCRP: Message Type, Protocol Version (0x0100), Framing
  Capabilities (3, A and S), Bearer Capabilities (1), Firmware
  Revision (1, M=0), Host Name, Vendor Name ("bngblaster", M=0),
  Assigned Tunnel ID, Receive Window Size, then Challenge and
  Challenge Response when a secret is configured. All others M=1.
- ICRP: Message Type, Assigned Session ID. Nothing else.
- HELLO: Message Type only.
- StopCCN: Message Type, Assigned Tunnel ID, Result Code (error
  code and message only when the error code is non-zero,
  `bbl_l2tp_avp.c:115-124`).
- CDN: Message Type, Assigned Session ID, Result Code, then the
  rfc3145 PPP Disconnect Cause AVP when a disconnect code is set
  (`bbl_l2tp_avp.c:860-877`).
- CSURQ: Message Type with M=0, then one Connect Speed Update AVP
  per requested session (`bbl_l2tp_avp.c:741-743, 878-893`).
- ZLB: header only.
- Tie Breaker is neither sent nor recognised (no case in
  `bbl_l2tp_avp_decode_tunnel`, `bbl_l2tp_avp.c:519-636`; being
  M=0 it is logged and skipped).

AVPs required or rejected on receive.

- SCCRQ must carry Assigned Tunnel ID and Host Name, else it is
  dropped with no reply (`bbl_l2tp.c:623-628`). Protocol Version,
  when present, must be 0x0100 (`bbl_l2tp_avp.c:523-531`). Framing
  and Bearer Capabilities are not required.
- An unknown AVP with M=1, IETF or any vendor, fails the decode
  (`bbl_l2tp_avp.c:436-449, 478-484, 622-642`). The effect depends
  on the message: SCCRQ is dropped silently
  (`bbl_l2tp.c:617-622`); SCCCN gets StopCCN result 2 error 6
  "decode error" (`bbl_l2tp.c:761-769`); ICRQ is dropped silently
  with no CDN (`bbl_l2tp.c:847-850`); ICCN gets CDN result 2 error
  6 (`bbl_l2tp.c:896-902`). It never uses error code 8.
- Unknown AVPs with M=0 are logged and skipped.

Tunnel authentication (`bbl_l2tp.c:692-727, 771-799`).

- With `secret` configured the SCCRQ must contain a Challenge. If
  it does not, bngblaster answers StopCCN result 2 error 6 "missing
  challenge". It then always sends its own Challenge in the SCCRP
  and checks the Challenge Response in the SCCCN.
- With no secret configured, an SCCRQ that carries a Challenge is
  refused with StopCCN "no challenge expected".
- So tunnel authentication is all or nothing per `l2tp-server`
  entry, and one-way authentication cannot be exercised.

Hidden AVPs. It decodes hidden AVPs when a Random Vector precedes
them and a secret is configured (`bbl_l2tp_avp.c:173-241, 255-263,
509-517`). It never sends one ("Currently we do not support to
hide (H) AVP values", `bbl_l2tp_avp.c:64`). A hidden AVP in CSUN
fails the decode (`bbl_l2tp_avp.c:668-670`).

Data plane.

- Transmit: T=0, version 2, no S ever. L is set only with
  `data-length: true`, O (with offset 0) only with
  `data-offset: true`, P only on non-IP packets with
  `data-control-priority: true` (`bbl_l2tp.c:554-565`,
  `bbl_protocols.c:1562-1566`, BB `configuration/lns.rst:32-41`).
  Defaults are all false, so the default data header is 6 octets.
- Transmit framing: it always writes 0xFF 0x03 before the two
  octet protocol field (`bbl_protocols.c:1601-1605`). No ACFC, no
  PFC.
- Receive framing: it skips two octets without looking at them and
  reads the next two as the protocol
  (`bbl_protocols.c:4281-4283`). A frame sent without 0xFF 0x03 is
  misparsed. It does not accept both forms.
- Receive header: L, S and O are all parsed, a non-zero offset pad
  is skipped (`bbl_protocols.c:4205-4252`). Ns on data is read and
  ignored.
- Sequencing Required in ICCN is recorded and never acted on
  (`bbl_l2tp_avp.c:370-372`; no other reader of
  `data_sequencing`).

PPP on the LNS side (`bbl_l2tp.c:941-1077`).

- LCP: it answers Echo-Request with Echo-Reply and answers
  Terminate-Request with a CDN (PPP disconnect code 3). It never
  sends a Configure-Request and ignores one it receives. It cannot
  renegotiate LCP. The LAC must have finished LCP with the client.
- Proxy LCP AVPs (26, 27, 28) are accepted and ignored ("Currently
  not needed", `bbl_l2tp_avp.c:373-377`).
- Proxy auth AVPs (29 to 33) are parsed and stored
  (`bbl_l2tp_avp.c:378-420`) and never verified.
- Authentication: any PAP packet gets a PAP Ack and any CHAP
  packet gets a CHAP Success. Credentials are not checked. The
  reply message is "BNG Blaster L2TP LNS <tunnel>:<session>"
  (`bbl_l2tp.h:21`, `bbl_l2tp.c:981-1000`).
- The PPPoE client side binds itself to the LNS session only when
  it receives that reply message in a PAP Ack or CHAP Success
  (`bbl_access.c:779-819, 838-839, 917-918`). The LNS sends it
  only in answer to a PAP or CHAP packet that arrived over the
  tunnel. Session traffic through the tunnel depends on that
  binding (`bbl_stream.c:154`, `bbl_stream.c:877-883`).
- IPCP: mock addresses; IP6CP: acked with interface id 1. IPv6
  session traffic is not supported for L2TP sessions
  (`bbl_access.c:807-812`).
- `lcp-padding` pads the LCP packets the LNS sends
  (`bbl_l2tp.c:969`).

rfc5515. Agent-Circuit-Id and Agent-Remote-Id (vendor 3561) in
ICRQ are stored (`bbl_l2tp_avp.c:451-466`). Connect Speed Update
Enable is honoured, CSUN updates the stored speeds
(`bbl_l2tp_avp.c:432-435, 653-720`), CSURQ can be sent from the
control socket (BB `access/l2tp.rst:317-323`).

Config knobs (`l2tp-server` list, `bbl_config.c:4362-4472`,
BB `configuration/lns.rst`): `name`, `address`, `secret`,
`client-auth-id` (match on the LAC's Host Name so several servers
can share an address, `bbl_l2tp.c:653-654`), `receive-window-size`
(16), `max-retry` (5), `congestion-mode` (default), `hello-interval`
(30), `data-control-priority`, `data-length`, `data-offset`,
`control-tos`, `data-control-tos`, `lcp-padding`.

Test hooks (control socket, `bbl_ctrl.c:244-248`,
BB `api/l2tp.rst`).

- `l2tp-tunnels`: per tunnel `state`, `server-name`,
  `server-address`, `tunnel-id`, `peer-tunnel-id`, `peer-name`,
  `peer-address`, `peer-vendor`, `secret`, control rx, rx-dup,
  rx-out-of-order, tx, tx-retry counters, data rx and tx counters
  (`bbl_l2tp.c:1568-1584`).
- `l2tp-sessions [tunnel-id N] [session-id N]`: `state`, ids,
  `peer-proxy-auth-type`, `peer-proxy-auth-name`,
  `peer-proxy-auth-response` (shown for PAP only, "0x..."
  otherwise), `peer-called-number`, `peer-calling-number`,
  `peer-sub-address`, `peer-tx-bps`, `peer-rx-bps`, `peer-ari`,
  `peer-aci`, data and IPv4 data counters
  (`bbl_l2tp.c:1284-1315`). The same object appears under `l2tp`
  in `session-info` (`bbl_session.c:1338-1390`).
- `l2tp-csurq tunnel-id N sessions [..]`.
- `l2tp-tunnel-terminate tunnel-id N [result-code] [error-code]
  [error-message]` sends StopCCN (default result 1).
- `l2tp-session-terminate session-id N [result-code] [error-code]
  [error-message] [disconnect-code] [disconnect-protocol]
  [disconnect-direction] [disconnect-message]` sends CDN (default
  result 2); `session-id` here is the bngblaster PPPoE session id
  (`bbl_l2tp.c:1500-1511`).
- Final report: tunnels, tunnels-established, sessions, and the
  control and data counters (`bbl_stats.c:843-855`).
- Not exposed: the Challenge, the proxy LCP AVP contents, Bearer
  and Framing Type, Call Serial Number, the header bits the LAC
  used.

### xl2tpd

Version: 1.3.18 (XL above), with Debian's pppd 2.4.9.

Roles. LAC and LNS, by config section (`[lac name]`, `[lns name]`,
XL `file.c:1579, 1591`). It has no PPPoE side. As a LAC it is its
own PPP client: it starts a local pppd per call
(XL `control.c:863-942`). It cannot relay a third party's PPP
session, so it never has proxy LCP or proxy auth state to send.

How v0 used it. As LAC and PPP client toward a v0 LNS only, in
suite 30 (V0 `tests/30-l2tp-lns/30-l2tp-lns.clab.yml`, node `lac`).
Suite 31, the v0 LAC suite, used bngblaster as subscriber and LNS
(V0 `tests/31-l2tp-lac/README.md`). xl2tpd was never used as an
LNS in v0.

The v0 oracle config (V0 `tests/30-l2tp-lns/config/lac/`).

- `xl2tpd.conf`: `[lac lns]`, `lns = 10.20.0.2`,
  `require chap = yes`, `require authentication = yes`,
  `name = xl2tpd-lac`, `length bit = yes`, redial and autodial.
  There is no `challenge = yes`, no `hidden bit`, no
  `force userspace`, no `hostname`.
- `l2tp-secrets`: `* * shared`.
- `options.xl2tpd` (pppd): `ipcp-accept-local`,
  `ipcp-accept-remote`, `refuse-eap`, `refuse-pap`,
  `refuse-mschap`, `refuse-mschap-v2`, `require-chap`, `noccp`,
  `noauth`, `idle 1800`, `mtu 1410`, `mru 1410`, `defaultroute`,
  `usepeerdns`, `debug`, `connect-delay 5000`, `name user1`. It
  does not set `noaccomp` or `nopcomp`.
- The entrypoint dials once with `c lns` on the control pipe
  (V0 `test-infra/xl2tpd/entrypoint.sh`).
- Because `challenge` was not set, the xl2tpd LAC put no Challenge
  in its SCCRQ (XL `control.c:263-284`). The v0 LNS ran
  `challenge-required: false` (V0
  `tests/30-l2tp-lns/config/bng1/osvbng.yaml:25`). Tunnel
  authentication was not exercised by suite 30.

Transport.

- One UDP socket bound to `port` (default 1701,
  XL `file.c:43`, `network.c:45-62`). As LAC it therefore sends the
  SCCRQ from source port 1701. As LNS it replies from 1701 to the
  address and port the packet came from (XL `network.c:661`,
  `network.c:365-367`), so it accepts a peer on any source port.
- In kernel mode it opens a second UDP socket per tunnel, bound to
  the same port and connected to the peer (XL `network.c:738-786`).

Control channel.

- Sends T, L, F (the S bit), version 2 (XL `control.c:112`).
  Requires T, L and S on receive (XL `control.c:1257-1280`).
- Ns must equal the expected value; an old Ns gets a ZLB, a future
  Ns is dropped (XL `control.c:1205-1243`). No reorder queue.
- Retransmit: delay `1 << (retries - 1)` seconds, no cap applied
  (XL `network.c:265-275`). A `cap backoff` option is parsed
  (XL `file.c:388, 1623`) and never read anywhere else. Max
  retries default 5 (XL `l2tp.h:115`, `file.c:53`), then the
  tunnel is closed (XL `network.c:235-262`). The acked test is a
  plain less-than of Ns against the peer's last Nr, which is not
  wrap safe (XL `network.c:225`).
- Receive window: default 4 (XL `l2tp.h:120`, `file.c:96, 147`),
  option `tunnel rws`.
- Hello: 60 s, compile time, not configurable (XL `l2tp.h:70`). It
  is a fixed period that reschedules itself
  (XL `control.c:122-147`), started when the tunnel comes up
  (XL `control.c:627-633, 672-678`). It is not reset by received
  traffic.
- First AVP must be Message Type, else the tunnel is closed
  (XL `avp.c:1689-1696`).

AVPs sent, in order.

- SCCRQ (XL `control.c:242-285`): Message Type, [Random Vector if
  `hidden bit`], Protocol Version, Framing Capabilities (async and
  sync, XL `xl2tpd.c:928`), Bearer Capabilities, Firmware Revision
  (0x0690, M=0), Host Name, Vendor Name ("xelerance.com", M=0),
  Assigned Tunnel ID, Receive Window Size, [Challenge if
  `challenge = yes`]. No Tie Breaker ("FIXME: Tie breaker",
  XL `control.c:251`).
- SCCRP (XL `control.c:461-514`): the same list, then Challenge
  Response when the peer challenged, then Challenge when
  `challenge = yes`. Note the order: Response before Challenge;
  bngblaster sends Challenge before Response.
- SCCCN (XL `control.c:606-614`): Message Type, [Random Vector],
  [Challenge Response].
- ICRQ as LAC (XL `control.c:312-327`): Message Type, [Random
  Vector], Assigned Session ID, Call Serial Number, Bearer Type
  (value 0). No Calling Number, Called Number or Physical Channel
  ID.
- ICRP as LNS (XL `control.c:791-809`): Message Type, [Random
  Vector], Assigned Session ID.
- ICCN as LAC (XL `control.c:834-852`): Message Type, [Random
  Vector], Tx Connect Speed (default 10000000,
  XL `l2tp.h:122`), Framing Type (sync if the peer offered sync),
  Rx Connect Speed (M=0). No proxy LCP, no proxy auth ("We don't
  need any kind of proxy PPP stuff", XL `control.c:846`). No
  Sequencing Required ("We don't have sequencing code",
  XL `control.c:850`).
- HELLO: Message Type only (XL `control.c:131`).

AVPs on receive.

- The vendor id of a received AVP is never read. The only uses of
  the field are on transmit and in the hidden AVP copy
  (grep `vendorid`: XL `avpsend.c:32`, `aaa.c:385, 508`). Dispatch
  is by attribute number alone (XL `avp.c:1657, 1749, 1771`). A
  vendor AVP whose type is 0 to 39 is handled as the IETF AVP of
  that number. bngblaster defines the access line AVPs it reads as
  vendor 3561 type 1 (Agent Circuit ID) and type 2 (Agent Remote
  ID) (BB `bbl_protocols.h:37, 516-517`), so an xl2tpd LNS would
  hand them to its Result Code and Protocol Version handlers. Its
  Result Code handler returns 0 with "not appropriate ...
  Ignoring" outside StopCCN and CDN (XL `avp.c:463-471`). The
  Protocol Version case and the rfc5515 text itself were not
  read.
- Attribute above 39 with M=1: the call or tunnel is closed with
  error "mandatory attribute %d cannot be handled"
  (XL `avp.c:1657-1670`). With M=0 it is skipped.
- Known attribute with no handler and M=1: the message is refused
  (XL `avp.c:1749-1760`). Attributes with no handler: Tie Breaker
  (5), Q.931 Cause (12), Min and Max BPS, the three proxy LCP AVPs
  (26, 27, 28), Call Errors (34), Private Group ID (37)
  (XL `avp.c:23-65`). The proxy LCP AVPs are M=0 by rfc2661 4.4.5,
  so they are skipped.
- Proxy auth AVPs 29 to 33 and ACCM go to `ignore_avp`
  (XL `avp.c:54-60, 378`): accepted, ignored.
- As LNS it therefore never honours proxy LCP or proxy auth. It
  starts a fresh pppd on ICCN (XL `control.c:976-1024`), which
  negotiates LCP and authenticates from scratch.

Tunnel authentication. Off unless `challenge = yes` in the
section (XL `control.c:263, 487`). It answers a peer's Challenge
when it has a secret for that peer (XL `control.c:481-486,
592-613`) and fails the tunnel when it has none
(XL `control.c:595-602`). Secrets come from `l2tp-secrets`.

Hidden AVPs. `hidden bit = yes` (default no, XL `file.c:100, 149`)
adds a Random Vector AVP to its messages
(XL `control.c:243-247` and the same block in each message), but
the only AVP it would hide, Assigned Session ID, is hidden only in
a `TEST_HIDDEN` build (XL `control.c:318-322, 797-801`). The Debian
build flags do not define it (XL `debian/rules`). On receive it
decrypts hidden AVPs (XL `avp.c:1717-1745`).

Data plane. There are two data paths, chosen at start.

- The Debian build defines `USE_KERNEL` (XL `debian/rules`,
  `Makefile:68`). At start xl2tpd tries to open an
  `AF_PPPOX`/`PX_PROTO_OL2TP` socket. If that works it uses the
  kernel data path, otherwise the pty path
  (XL `network.c:104-125`). `force userspace = yes` selects the
  pty path. The v0 config did not set it, so the v0 oracle's data
  path depended on whether the host kernel offered `l2tp_ppp` to
  the container. `lsmod` on the dev box listed no l2tp module when
  this note was written; whether it autoloads was not checked.
- Pty path, transmit. pppd runs on a pty with the kernel's async
  PPP line discipline. xl2tpd reads the byte stream, removes the
  flag octets and the escapes, drops the last two octets (the FCS)
  and sends what is left as the L2TP payload
  (XL `call.c:91-206`, the FCS drop at `call.c:164-167`). So the
  payload is whatever the async driver emitted between the flags.
  LK `ppp_async_encode` puts 0xFF 0x03 first unless ACFC was
  negotiated, and always on LCP (LK `ppp_async.c:561-569`). It
  also drops the leading zero octet of the protocol when PFC was
  negotiated (LK `ppp_async.c:579-581`). So on the pty path the
  wire carries 0xFF 0x03 unless the LNS under test agreed to ACFC,
  and a one octet protocol field if it agreed to PFC. The FCS is
  never on the wire.
- Pty path, receive. xl2tpd takes the L2TP payload as is, appends
  an FCS, adds flags and escapes, and writes it to the pty
  (XL `control.c:1669-1698`, `add_fcs` at `control.c:89-104`).
  LK `process_input_packet` then accepts both forms: if the first
  octet is 0xFF it requires 0x03 and strips both, else it carries
  on (LK `ppp_async.c:785-792`).
- Pty path, header bits. L is set only with `length bit = yes`
  (XL `control.c:301, 307, 729`, `call.c:63-75`); default no. The
  v0 config set it. Sequence numbers are never sent: the call's
  flow bits are initialised to 0 (XL `call.c:560, 571`) and the
  man page says of `flow bits` "The feature to use sequence
  numbers in sessions is currently broken and does not function"
  (XL `doc/xl2tpd.conf.5:197-200`). The offset field is never sent
  (XL `call.c:54-56`).
- Pty path, receive header. L, S and O are parsed
  (XL `control.c:1349-1370, 1415-1488`). With L set the length
  must equal the datagram length (XL `control.c:1402-1410`). With
  S set a loose order check drops packets it judges old
  (XL `control.c:1509-1546`).
- Kernel path. xl2tpd hands the session to the kernel through a
  PPPoL2TP socket and starts pppd with `plugin pppol2tp.so`
  (XL `xl2tpd.c:417-466`). Framing and header bits are then the
  Linux kernel's, next section. `length bit` has no effect there.

What pppd needs. On the pty path xl2tpd starts
`/usr/sbin/pppd <pty> passive nodetach ...` plus `refuse-*`,
`require-*`, `name`, `debug` and `file <pppoptfile>` derived from
the section (XL `xl2tpd.c:404, 494`, `control.c:863-942`). On the
kernel path it adds `plugin pppol2tp.so pppol2tp <fd>`, and in LNS
role `pppol2tp_lns_mode pppol2tp_tunnel_id N pppol2tp_session_id
N` (XL `xl2tpd.c:449-465`). pppd's own defaults for ACFC and PFC
were not read (pppd source not in scope): not found. The v0 suite
README records that the v0 LNS kept "ACFC=off so HDLC prefix stays
on the wire" (V0 `tests/30-l2tp-lns/README.md:41-42`), and v0 made
the framing a static per-session setting, `ppp-framing: hdlc` or
`compressed`, "Resolved once at session-cre[ation]"
(V0 `docs/configuration/l2tp.md:57`).

Observables. xl2tpd has a control pipe
(`/var/run/xl2tpd/l2tp-control`: connect, disconnect, hangup,
status, add and remove sections, XL `l2tp.h:42-59`) and logs. It
has no JSON report. Suite 30 asserted only on the LAC's `ppp0`
address and pings (V0 `tests/30-l2tp-lns/30-l2tp-lns.robot:58-62,
95-125`).

### Linux kernel pppol2tp (v6.8)

The kernel owns the data path only. Control messages stay in user
space.

- Receive framing, `pppol2tp_recv`: "If the first two bytes are
  0xFF03, consider that it is the PPP's Address and Control fields
  and skip them. The L2TP module has always worked this way,
  although, in theory, the use of these fields should be
  negotiated and handled at the PPP layer."
  (LK `l2tp_ppp.c:212-234`). Both forms are accepted, per packet,
  whatever LCP negotiated.
- Transmit framing, `pppol2tp_xmit`: it always pushes two octets
  and writes `PPP_ALLSTATIONS`, `PPP_UI` (LK `l2tp_ppp.c:345-374`).
  `pppol2tp_sendmsg` does the same (LK `l2tp_ppp.c:293-307`). The
  kernel never sends a data frame without 0xFF 0x03.
- Transmit header, `l2tp_build_l2tpv2_header`: flags are version 2
  plus S when `send_seq` is on. L, O and P are never set. With S
  the Nr field is written as 0 (LK `l2tp_core.c:928-952`).
- Receive header, `l2tp_udp_recv_core` and `l2tp_recv_common`: L
  is skipped when present (LK `l2tp_core.c:840-843`), Ns is read
  when S is set (LK `l2tp_core.c:667-676`), the offset pad is
  skipped when O is set (LK `l2tp_core.c:729-734`).
- Sequencing, `l2tp_recv_common`: in LAC mode the session turns
  `send_seq` on when a data packet arrives with S and off when one
  arrives without (LK `l2tp_core.c:693-697, 714-717`). This is the
  rfc2661 5.4 rule. In LNS mode with `send_seq` on, a packet
  without S is discarded, as is any packet without S when
  `recv_seq` is on (LK `l2tp_core.c:702-707, 718-723`).

### accel-ppp

Version: HEAD 3e30d9b (AP above).

Roles. LNS by default. It can also open tunnels and sessions as a
LAC from its CLI: `l2tp create tunnel ... mode lac` and
`l2tp create session` (AP `ctrl/l2tp/l2tp.c:4771-4775,
5105-5110`). The LAC side was not exercised here.

Data path. It uses the Linux kernel: a netlink tunnel and session
(AP `ctrl/l2tp/netlink.c:42-46, 68-72`) and PPPoL2TP socket
options `PPPOL2TP_SO_LNSMODE`, `SENDSEQ`, `RECVSEQ`, `REORDERTO`
(AP `ctrl/l2tp/l2tp.c:1973-1999`). Data framing and header bits
are the kernel's, previous section.

Defaults (AP `ctrl/l2tp/l2tp.c:72-97`, AP `accel-ppp.conf.5`
[l2tp] section lines 707-779).

- `hello-interval` 60 s (`l2tp.c:89`).
- `rtimeout` 1 s, doubling, `rtimeout-cap` 16 s, `retransmit` 5
  (`l2tp.c:74-76, 2127, 2148-2149`). The man page notes the cap
  "must be no less than 8 (though accel-ppp doesn't enforce this
  rule)".
- `recv-window` 16, maximum 32768 (`l2tp.c:70, 72`). A peer that
  sends no Receive Window Size AVP is assumed to have 4
  (`l2tp.c:61`).
- `timeout` 60 s for tunnel and session establishment
  (`l2tp.c:85`).
- `ppp-max-mtu` 1420 (`l2tp.c:73`).
- `dataseq` allow (`l2tp.c:95`): no sequence numbers unless the
  peer sends Sequencing Required (`l2tp.c:1508-1510, 3603-3605`).
  Other values: deny, prefer, require.
- `hide-avps` 0 (`l2tp.c:79`).
- `use-ephemeral-ports` 0 (`l2tp.c:84`). The man page: "When this
  option is deactivated, the destination port of the incoming
  request (SCCRQ) is used as source port for the reply (SCCRP)."
  With it set the tunnel socket binds port 0
  (`l2tp.c:2886-2889`). Either way the reply goes to the SCCRQ's
  source address and port, as rfc2661 8.1 requires
  (`l2tp.c:2891` passes the SCCRQ's source address to the tunnel
  allocation, `l2tp.c:1638-1643` connects the socket to it). When
  accel-ppp is the initiator it leaves the peer port unset until
  the reply arrives ("the source port that will be used by the
  peer isn't known yet", `l2tp.c:1639-1642`), so it accepts an
  SCCRP from any source port.
- `avp_permissive` 0 (`l2tp.c:80`).

AVPs.

- SCCRP order: Message Type, Protocol Version, Host Name, Framing
  Capabilities, Assigned Tunnel ID, Vendor Name ("accel-ppp",
  M=0), Receive Window Size, then Challenge material
  (`l2tp.c:2346-2374`). No Bearer Capabilities and no Firmware
  Revision. The order differs from both bngblaster and xl2tpd.
- SCCRQ must carry Protocol Version 0x0100 and Framing
  Capabilities, else it is dropped (`l2tp.c:2870-2882`).
- M bit policing. A received IETF AVP whose M bit differs from the
  dictionary value is a decode error unless `avp_permissive`
  (AP `ctrl/l2tp/packet.c:403-410`). The dictionary pins M=1 on
  Host Name, Protocol Version, Framing and Bearer Capabilities,
  Assigned Tunnel ID, Receive Window Size, Challenge, Assigned
  Session ID, Call Serial Number, Bearer Type, Framing Type,
  Calling and Called Number, Tx Speed, and M=0 on Tie Breaker,
  Firmware Revision, Vendor Name, Rx Speed, Physical Channel ID,
  Private Group ID, the proxy LCP and proxy auth AVPs
  (AP `ctrl/l2tp/dict/dictionary.rfc2661`). The H bit is policed
  the same way (`packet.c:412-419`).
- Unknown IETF AVP with M=1: decode error unless `avp_permissive`
  (`packet.c:393-401`). In ICCN an unknown mandatory attribute
  disconnects the session with result 2 error 8
  (`l2tp.c:3608-3622`).
- Any AVP with a non-zero vendor id is skipped, whatever its M bit
  (`packet.c:391-392`).
- Proxy LCP and proxy auth AVPs in ICCN are accepted and not used
  (`l2tp.c:3591-3600`). As LNS it negotiates PPP itself.
- As LAC its ICRQ is Assigned Session ID and Call Serial Number
  (0), and its ICCN is Tx Speed (1000), Framing Type (3) and
  optionally Sequencing Required (`l2tp.c:2457-2470, 2530-2560`).
  It sends no proxy AVPs.
- Tie Breaker: no handling found in `l2tp.c`.

Tunnel authentication. With `secret` set it sends a Challenge and
checks the response (`l2tp.c:328-353, 460-490`). When the peer
sent no Challenge it logs "no Challenge sent by peer" and carries
on (`l2tp.c:420-425`). It does not require the peer to challenge,
unlike bngblaster.

### Vendor material

Standing of the ten files in VD:

- First party vendor documentation: `juniper-l2tp-subscriber-
  access-overview.md`, `nokia-sr-l2tp.md`, `rtbrick-l2tp-
  training.md`, `cisco-l2tp-synopsis.md`.
- First party source with our own summary on top: `cisco-asr9000-
  bng-geo-redundancy.md` and `nokia-7750-pppoe-mc-redundancy.md`
  each open with an "Architecture summary (Veesix gloss)". Claims
  below cite the vendor text sections, not the gloss.
- First party source, but the saved page is a paraphrase:
  `nokia-acg-l2tp-lns.md` says of itself "WebFetch returned a
  heavily summarized rendering of this page; treat sections marked
  SUMMARY as paraphrased rather than verbatim" (line 4). Its
  numbers are pointers until checked against the Nokia page.
- Secondary: `53bits-l2tp-tunnel-establishment.md` and
  `53bits-lac-wholesale-pppoe-l2tp-freeradius.md` (a community
  blog, one Cisco IOS debug capture and one Cisco 7200 lab
  config), and `ze-l2tpv2-implementation-guide.md` (another
  project's implementation guide, "Derived exclusively from RFC
  2661, RFC 3931 ... and the Linux kernel L2TP subsystem
  documentation", line 6-8). The ze guide was read in sections 2,
  3.4, 3.5, 15 to 18, 22, 23, 24.18 to 24.22, 26.10 and appendix
  C; the rest by heading only.

#### Cisco

- `cisco-l2tp-synopsis.md` is a dial-in VPDN case study. It gives
  no timer defaults, no AVP lists, no RADIUS attribute lists and
  no authentication defaults: not found. It says only that LNSs
  "can balance the calls equally between them, or the LNSs can be
  designated as being primary or backup only" (line 214).
- Redundancy, IOS XR 7.9 (`cisco-asr9000-bng-geo-redundancy.md`).
  PPPoE LAC geo redundancy "is supported only with Multi-chassis
  Link Aggregation (MC-LAG) based access networks (active-standby
  mode) and RFC4951 compliant L2TP Network Server (LNS)" (lines
  66-68). Tunnels are per SRG per LNS, "set up on both primary and
  subordinate nodes. By default, the tunnel is down on the
  subordinate and gets activated upon switchover", and "The L2TP
  tunnel attributes and negotiated parameters are also
  synchronized" (lines 190-199). A per-SRG `l2tp-source-ip` keeps
  SRGs on separate tunnels (lines 201-209). On switchover the
  subordinate "places the tunnel in re-sync state to recover the
  tunnel sequence number (Ns and Nr)" and "After the tunnel
  recovery, the LAC gets the sequence number from the LNS"; "For
  LNS, this switchover appears to be a convergence event where the
  tunnel has flapped" (lines 219-228). The doc does not name the
  rfc4951 AVPs; the note that it is the Tunnel Recovery AVP and
  FSQ/FSR (lines 230-233) is our gloss.
- Claims that rest only on the 53bits pages (secondary, one
  capture, one lab):
  - AVPs a wholesale LAC sent to a Cisco LNS. ICRQ: Assigned Call
    ID, Serial Number, Bearer Type digital(1), Calling Number
    "BBEUXXXXXXXX", Physical Channel ID (tunnel-establishment
    lines 134-140). ICCN: Framing Type sync(1), Connect Speed
    8103000, Initial LCPREQ, Last Sent LCPREQ, Last Rx LCPREQ,
    Proxy Auth Type 2, Proxy Auth Name, Proxy Auth Chal, Proxy
    Auth ID, Proxy Auth Resp, Rx Speed 1247000 (lines 220-238).
    The LAC's vendor is not stated.
  - Control header flags shown as "flg TLS, ver 2" (lines 134,
    218, 220).
  - The "Open sock" line shows the LNS address with port 1701 and
    the LAC address with port 1701 (line 198): both ports 1701.
  - Data sequencing "default tx disabled", "default rx disabled";
    "UDP checksum ignore is enabled" (lines 183-186).
  - LNS config `lcp renegotiation on-mismatch`,
    `l2tp tunnel password`, `terminate-from hostname`,
    `local name` (freeradius page lines 119-129). So this LNS
    takes proxy LCP and renegotiates only on mismatch, by
    configuration.
  - LAC RADIUS reply for the realm: Service-Type Outbound-User,
    Tunnel-Type L2TP, Tunnel-Medium-Type IP,
    Tunnel-Client-Auth-ID, Tunnel-Server-Auth-ID, Tunnel-Password,
    Tunnel-Server-Endpoint (lines 196-203).
- Hello, retransmit, receive window defaults, AVP hiding default,
  sessions per tunnel, Tunnel-Preference handling, rfc5515: not
  found.

#### Juniper (Junos, MX)

All from `juniper-l2tp-subscriber-access-overview.md`.

- Retransmission: the interval starts at
  `minimum-retransmission-interval` and "doubles the interval
  between each successive retransmission up to a maximum of 16
  seconds" (line 129). Counts are separate for established and
  not-established tunnels (`retransmission-count-established`,
  `retransmission-count-not-established`, line 128). At the
  maximum count "the tunnel and all its sessions are cleared"
  (line 136). The default values are not in the saved page: not
  found. For ISSU the doc recommends a peer LNS count "set to 16
  or higher" (line 169).
- Hello interval and receive window defaults: not found.
- Tunnel authentication: "When a shared secret is configured in
  either the tunnel profile or the RADIUS attribute
  Tunnel-Password [69] ... The LAC includes the Challenge AVP in
  the SCCRQ message" (line 94). The LNS checks "the hostname and
  the tunnel password" (line 110).
- LAC behaviour: "The LAC negotiates on behalf of the LNS; this is
  known as proxy LCP", then proxy authentication, then "forwards
  the results of the LCP negotiations and authentication to the
  LNS" (lines 88-97). The LAC supports only PPPoE subscribers
  (line 14).
- LNS and proxy LCP: "If they are enabled and present, the LNS
  accepts the proxy LCP and the proxy authentication data"; if
  acceptable it "places LCP on the LNS in opened state without
  renegotiation"; "When the proxy LCP is not present or not
  acceptable, the LNS negotiates LCP with the peer. When LCP
  renegotiation is enabled on the LNS, the LNS ignores any
  pre-negotiated LCP parameters and renegotiates both the LCP
  parameters and PPP authentication" (lines 114-118).
- Offset pad: "The router always supports packets that have an
  offset pad field of up to 16 bytes" and may discard larger
  (line 101).
- CDN from the LAC carries PPP Disconnect Cause Code (AVP 46)
  with code 0 (line 103).
- RADIUS: tunnel characteristics come from a tunnel profile or
  "RADIUS tunnel attributes and vendor-specific attributes", and
  the Tunnel-Group VSA [26-64] can apply a profile (line 28). The
  LNS sends Tunnel-Type (64), Tunnel-Medium-Type (65),
  Tunnel-Client-Endpoint (66), Tunnel-Server-Endpoint (67),
  Acct-Tunnel-Connection (68), Tunnel-Assignment-Id (82),
  Tunnel-Client-Auth-Id (90), Tunnel-Server-Auth-Id (91) in
  Access-Request from 17.4R1 (lines 36-47). Virtual-Router VSA
  [26-1] picks the LNS routing instance (line 32).
- Redundancy: only unified ISSU is described. During it the LAC
  "completes any L2TP negotiations that are in progress but
  rejects any new negotiations" (line 51) and "does not respond
  to control messages from the LNS" (line 169). Chassis
  redundancy and rfc4951: not found.
- Calling Number format, connect speed AVPs, rfc5515, AVP hiding,
  LNS selection and weighting, sessions per tunnel: not found in
  this page.

#### Nokia 7750 SR

From `nokia-sr-l2tp.md` unless marked.

- Data framing on the LNS: with proxy LCP, "PPP frames with and
  without address and control field (0xFF03) in the PPP header are
  accepted. LCP frames without 0xFF03 are also accepted as valid
  frames" (line 285).
- LNS proxy: `proxy-lcp` lets the LNS "bypass the LCP negotiation
  and immediately start the authentication state";
  `proxy-authentication` lets it skip authentication. "If the
  proxy LCP information conflicts from the LNS configuration, then
  the LNS forces the client to re-start LCP negotiation." Listed
  cases where LCP is not restarted: MRU missing or magic number
  missing in LastTxLcpConfReq, ACCM 0 present, ACFC present in
  both (lines 280-285). Failed proxy authentication restarts LCP
  (line 287).
- LNS selection and failover on the LAC. RADIUS returns a tagged
  list of tunnels: Tunnel-Type, Tunnel-Medium-Type,
  Tunnel-Client-Auth-Id, Tunnel-Assignment-Id,
  Tunnel-Client-Endpoint, Tunnel-Server-Endpoint, Tunnel-Password,
  tags 1 to 4 in the example (lines 33-65). On failure another
  tunnel or peer is tried (line 68).
- Peer denylist: a peer is denylisted on SCCRQ or SCCCN timeout
  and on a timeout of any control message in an established
  tunnel; never on an explicit result code (lines 74-77, 115).
  Timeout means no acknowledgement after `max-retries-established`
  or `max-retries-not-established` retries (line 79).
- Tunnel denylist: optional triggers are CDN result codes 2, 4, 5,
  6 received and 10 sent, and StopCCN result codes 1, 2, 4, 5, 6
  (lines 87-105), selected with `tunnel-selection-blacklist
  add-tunnel on <reason>` (lines 125-133). Existing sessions on a
  denylisted tunnel are kept (line 114).
- Denylist timers: `max-time 1..60 (minutes)`, `max-list-length`
  (lines 165-170). With tunnel probing a denylisted tunnel serves
  one session after its time expires and leaves the list only if
  that session comes up (lines 155-159). "The exception is when
  all tunnel specs evaluate into a denylisted item. Then, a
  denylist item (tunnel) is tried" (line 70).
- Preference: `next-attempt same-preference-level |
  next-preference-level` (lines 137-151).
- LNS result codes: at the session limit the LNS sends CDN result
  4 or 5; `replace-result-code` rewrites 4, 5, 6 to 2 because
  "Certain third-party LAC implementations trigger tunnel failover
  only when they receive Result Code 2" (lines 260-275).
- DF bit: the LAC "sends all L2TP packets with the DF bit set to
  1" by default; VSA Alc-Tunnel-DF-bit (line 25).
- A `show router l2tp tunnel detail` sample shows the per tunnel
  parameters: UDP Port 1701 and Remote UDP Port 1701, Preference,
  Receive Window 64, Hello Interval 300, Idle TO 5, Destruct TO
  60, Max Retr Estab 5, Max Retr Not Estab 5, Session Limit 32767,
  AVP Hiding "sensitive", Challenge "never" (lines 220-228). These
  are one tunnel's values in an example, not stated defaults. A
  peer is "defined by an ip-address/port combination" (line 19).
- Defaults from the paraphrased ACG page (pointer only):
  "Hello messages ... configurable 60-3600 second intervals,
  default 60. Failed acknowledgment triggers retransmission with
  exponential backoff (1, 2, 4, 8, 8, 8 seconds using default 5
  max retries)" (`nokia-acg-l2tp-lns.md` line 95). The same page
  lists the ICCN from the LAC as "Framing Type, TX/RX Connect
  Speed, and optional LCP/authentication parameters" (line 46),
  the LNS option `challenge always` (line 39), and LTS VSAs
  Alc-Tunnel-Serv-Id with Tunnel-Assignment-Id as group and tunnel
  name (lines 67-71).
- Other VSAs named: Alc-Tunnel-Acct-Policy (line 667),
  Alc-LAC-Fragmentation (line 573), Alc-Steering-Profile
  (line 393).
- Accounting: Acct-Tunnel-Connection "uniquely identifies an L2TP
  session" and is computed the same way on LAC and LNS (line 658).
- Redundancy: "Non-hitless multichassis LAC resiliency". Hosts
  are synchronised by MCS, but "there is no tunnel state preserved
  across redundant LAC nodes" (line 340). On an access failure the
  old node sends CDN and the new node sends PADT; sessions restart
  on an existing or new tunnel (lines 334-336, 350-353). On a node
  failure the LNS keeps the stale sessions until "the old L2TP
  tunnel (L2TP Hello) or the session (PPP LCP echo) expire", and
  "the LNS must maintain double the amount of failed sessions"
  (lines 340, 357-362). "The L2TP tunnel carrying the sessions
  must always be terminated on the multichassis active LAC"
  (line 338). rfc4951 is not mentioned in the vendor text.
- Calling Number format, rfc5515, Tunnel-Preference attribute by
  name: not found.

#### RtBrick (RBFS)

All from `rtbrick-l2tp-training.md`.

- Roles: LAC only. "RBFS does currently not support the LNS
  functionality" (line 37).
- Values shown by `show l2tp tunnel` on a lab LAC with no timers
  configured: Hello Interval 30 seconds, local Receive Window 8,
  Session Limit 100 (configured), Preference 0 (lines 218-230).
  The peer in that output is bngblaster: Vendor "bngblaster",
  Firmware 1, Framing SYNC,ASYNC, Bearer DIGITAL, Receive Window
  16 (lines 233-238), which matches the bngblaster SCCRP above.
- Session output: Call Serial Number, TX Speed and RX Speed
  1000000000 bps, "CSUN: disabled" (lines 195-198).
- LNS selection: an `l2tp-pool` lists LNS entries with server
  address, client address and secret (lines 79-96). The profile
  defines "the LNS selection algorithm and tunnel and session
  timers" and `session-limit` (lines 99-110). A tunnel is created
  per pool entry and shown INACTIVE until used (lines 210-211,
  245). Sessions are spread across tunnels of equal preference in
  the example (lines 259-262, 313-316). The algorithm itself is
  not described: not found.
- RADIUS: "Tunnel-Client-Endpoint, Tunnel-Server-Endpoint,
  Tunnel-Password, and Tunnel-Preference as described in RFC 2868"
  (line 285). "RBFS does not support FQDN format for IP addresses
  and no Tunnel-Medium-Type other than IPv4" (line 287).
  Tunnel-Client-Auth-ID and Tunnel-Server-Auth-ID appear as tunnel
  fields (lines 224-225).
- Tunnel history shows StopCCN and CDN causes (lines 268-279).
- Retransmit values, tunnel authentication default, AVP hiding,
  proxy AVPs sent, Calling Number format, redundancy: not found.

#### The ze guide (secondary)

- It states that the LAC removes the "HDLC Address field (0xFF)"
  and "HDLC Control field (0x03)" before encapsulation
  (lines 1475-1476, again at 1881). This rests on that guide
  alone and is contradicted by every primary source read here:
  bngblaster, the Linux kernel and xl2tpd on the pty path all
  transmit 0xFF 0x03 (see their sections). Do not take the ze
  claim into the design.
- It repeats accel-ppp's defaults as its own (receive window 16,
  hello 60 s, retransmit cap 16 s, ppp-max-mtu 1420, lines
  2301-2308) and says "Do not hardcode port 1701 for the peer"
  (line 2085). Those agree with AP and rfc2661 8.1.

### Vendor material added for the dataplane ADRs (vbng #543)

Read on 2026-12-02 from the vendors' public documentation and from
source, none checked on a device. Nokia's infocenter pages refused
the fetch, so its "L2TP over IPv6" and CPM filter statements were
not read first hand and are not relied on. Not found at all:
shaping or queues on a Junos LAC subscriber, QoS on a LAC session
for the ASR 9000 or Huawei, a UDP checksum knob for L2TP over IPv6
from any vendor, IPv6 tunnel transport on IOS, how RtBrick, vMX or
VSR spread a tunnel over workers.

QoS on a session the LAC tunnels:

- Cisco IOS XE 17, "QoS Classification, Policing, and Marking on a
  LAC" (cisco.com, ios/config/17-x/qos, m_qos-class-lac): per
  session, classified on "the IP type of service (ToS) bits in an
  embedded IP packet", policed and marked. "Class-based queueing and
  class-based shaping are not supported."
- Nokia SR OS, TPSDA guide, "L2TP" (documentation.nokia.com, sr
  25-3, tpsda, layer-2-tunnel-protocol-l2tp): LAC hosts carry an
  sla-profile and a sub-profile; `report-rate` lists
  `agg-rate-limit`, `scheduler` and `policer` as sources of the
  rate a LAC host reports; downstream classification is on the
  subscriber packet's DSCP unless `use-ingress-l2tp-dscp` makes it
  the outer header's.
- RtBrick, HQoS guide (rtbrick.com techdocs, hqos_intro): upstream
  a tunnelled subscriber is treated "similar to any other locally
  terminated subscriber" (classifier, policer, statistics);
  downstream the classifier is the IPv4 TOS mapped to the tunnel
  and the queueing is the subscriber profile's.
- Juniper, "CoS for L2TP LAC subscriber interfaces" (juniper.net,
  cos-hierarchical, cos-subscriber-access-l2tp): classifiers and
  rewrite rules on the LAC session, a Layer 3 classifier on the
  inner header "so that tunneled and terminated subscribers have
  the same behavior"; IPv4 firewall filters apply to the session.
- v0 applied nothing and kept no per-session counter for a bridged
  session. accel-ppp has no PPPoE to L2TP bridge.

Rate limiting of L2TP control toward the control plane:

- Junos DDoS protection (juniper.net, security-services,
  subscriber-management-ddos-protection): a protocol group `l2tp`
  with an aggregate and per packet type policers (cdn, hello, iccn,
  icrq, scccn, sccrq, stopccn, unclassified), in packets per
  second; not per peer or per tunnel.
- Cisco IOS XR LPTS (cisco.com, asr9k-r7-9, implementing-lpts):
  static policers per flow type per line card; the one L2TPv2 flow
  type seen is `L2TPv2-fragment`.
- Nokia distributed CPU protection (documentation.nokia.com, acg
  23-7-2, c044-dist-cpu-protect): the protocol list has no L2TP.
  Nokia's CUPS BNG-UP runs "L2TP control plane signaling running on
  the BNG-UP", so its L2TP control is not redirected to the CP.

One outer 5-tuple:

- Junos `forwarding-options enhanced-hash-key family inet
  l2tp-tunnel-session-identifier` (juniper.net,
  hash-computation-mpcs-understanding) and SR OS `configure system
  load-balancing l2tp-load-balancing` (documentation.nokia.com, sr
  25-3, interface-configuration, lag) add the tunnel id and session
  id to the hash of LAG and ECMP in hardware. Juniper "does not
  recommend enabling this option by default" because port 1701 may
  carry something else. The IPv6 flow label is in Junos's default
  hash from 18.3R1.
- Linux hashes an L2TPv2 tunnel as one flow (its dissector looks
  inside L2TPv3 over IP only). DPDK defines `RTE_ETH_RSS_L2TPV2`;
  which drivers implement it was not read.
- No implementation read varies the UDP source port per session,
  which rfc2661 8.1 rules out (L2TP-185). VPP's vxlan and gtpu do
  it for their own protocols; its WireGuard and IPsec pin a peer or
  an SA to a thread and hand off.

### Where they differ

Implementations read from source. A cell with no evidence is "-".

| Point | rfc2661 text | bngblaster 0.9.30 (LNS) | xl2tpd 1.3.18 | Linux 6.8 pppol2tp | accel-ppp |
|---|---|---|---|---|---|
| PPP address/control on data tx | not stated; 5.3 strips "CRC, link framing, and transparency bytes" | always 0xFF 0x03 (`bbl_protocols.c:1601-1603`) | pty: present unless ACFC negotiated, always on LCP (`ppp_async.c:564`); kernel: always | always (`pppol2tp_xmit`) | always (kernel) |
| PPP address/control on data rx | rfc1662 3.2: examine first two octets | skips two octets unchecked (`bbl_protocols.c:4281`); frame without them is misparsed | pty: passed to pppd, both accepted (`ppp_async.c:787-792`); kernel: both | both, per packet (`pppol2tp_recv`) | both (kernel) |
| PPP protocol field compression | - | never sent, not handled | pty: follows LCP (`ppp_async.c:580`) | - | - |
| FCS on the wire | stripped (5.3) | none | none (`call.c:164-167`) | none | none |
| L bit on data tx | optional (3.1) | off; `data-length` turns it on | pty: off; `length bit = yes` turns it on (v0 set it); kernel: never | never (`l2tp_build_l2tpv2_header`) | never (kernel) |
| L bit on data rx | - | accepted | accepted, length must match | accepted | accepted |
| Sequence numbers on data tx | LNS decides unless Sequencing Required (5.4) | never | never (`call.c:571`, man "broken") | only with `send_seq`; LAC mode follows the LNS | off unless peer sends Sequencing Required (`dataseq` allow) |
| Sequence numbers on data rx | Nr ignored (3.1) | parsed, ignored | parsed, loose order check | parsed; dropped if absent when required | kernel |
| Sequencing Required AVP | M=1 (4.4.4) | stored, not acted on | never sent; accepted | - | honoured unless `dataseq=deny` |
| Offset on data tx | optional (3.1) | off; `data-offset` sends O with size 0 | never | never | never |
| Offset on data rx | - | pad skipped | size read, pad skipped | pad skipped | kernel |
| Control source port as responder | may or may not be 1701; reply to initiator's port (8.1) | 1701, and sends to 1701 not to the initiator's port (`bbl_l2tp.c:465-466`) | 1701, sends to initiator's port | - | SCCRQ's destination port; ephemeral with `use-ephemeral-ports` |
| Accepts initiator on a port other than 1701 | yes (8.1) | no (`bbl_protocols.c:3396-3397`) | yes | - | yes |
| Source port as initiator | any (8.1) | no LAC role | 1701 | - | - |
| Hello default | no value (5.5) | 30 s | 60 s, fixed | - | 60 s |
| Hello timer reset by received traffic | yes (5.5) | no, fixed period | no, fixed period | - | - |
| Retransmit first interval | 1 s recommended (5.8) | 1 s | 1 s | - | 1 s |
| Retransmit cap | optional, at least 8 s (5.8) | none (16 s reached at retry 5) | none (`cap backoff` unused) | - | 16 s |
| Max retransmits | 5 recommended (5.8) | 5 | 5 | - | 5 |
| Receive window default | must accept 4 (5.8) | 16; assumes peer 4 | 4 | - | 16; assumes peer 4 |
| Tunnel auth | optional (5.1.1) | secret set: peer MUST challenge, else StopCCN; no secret: a Challenge is refused | only with `challenge = yes`; answers a challenge if it has a secret | - | challenges if secret set; peer need not challenge |
| Challenge and Response order in SCCRP | - | Challenge, then Response | Response, then Challenge | - | - |
| Hidden AVPs | optional (4.3) | decodes, never sends | decodes; sends Random Vector but hides nothing in the Debian build | - | off by default (`hide-avps`) |
| Proxy LCP honoured as LNS | LNS policy (4.4.5) | ignored; never negotiates LCP at all | ignored; always renegotiates | - | ignored; negotiates itself |
| Proxy auth honoured as LNS | LNS policy (4.4.5) | stored, never checked; acks any PAP or CHAP | ignored; pppd authenticates again | - | accepted, not used |
| Proxy AVPs sent as LAC | optional (6.8) | no LAC role | never | - | never |
| Unknown AVP with M=1 | tear down tunnel or session (4.2) | SCCRQ and ICRQ dropped silently; SCCCN gets StopCCN 2/6; ICCN gets CDN 2/6 | closes tunnel or call | - | message refused; ICCN gets CDN 2/8; off with `avp_permissive` |
| Known AVP with wrong M bit | - | not checked | not checked | - | refused unless `avp_permissive` |
| Vendor AVP (vendor id not 0) | - | BBF 3561 ACI and ARI stored; others skipped unless M=1 | vendor id never read; dispatched by type number | - | skipped whatever M says |
| Tie Breaker | optional, M=0 (4.4.3) | not sent, skipped | not sent, skipped | - | no handling found |
| SCCRP AVP order after Message Type | not ordered | ProtoVer, FramingCap, BearerCap, FwRev, HostName, VendorName, TunnelID, RWS | [RandomVector], ProtoVer, FramingCap, BearerCap, FwRev, HostName, VendorName, TunnelID, RWS | - | ProtoVer, HostName, FramingCap, TunnelID, VendorName, RWS |

Vendors, from VD. "(2nd)" marks a claim that rests on a secondary
or paraphrased file.

| Point | Cisco | Juniper MX | Nokia 7750 SR | RtBrick |
|---|---|---|---|---|
| PPP address/control on data rx | - | - | LNS accepts frames with and without 0xFF03 | - |
| Data sequencing | off by default on one IOS LNS (2nd) | - | - | - |
| Offset on data rx | - | pad up to 16 octets always supported | - | - |
| LNS control source port | 1701 to LAC 1701 in one capture (2nd) | - | 1701 both ends in a show sample | - |
| Hello default | - | - | 60 s, range 60-3600 (2nd); 300 in a show sample | 30 s shown on a lab LAC |
| Retransmit | - | doubles from the configured minimum, cap 16 s; default not found | 1, 2, 4, 8, 8, 8 with 5 retries (2nd); separate counts for established and not | - |
| Receive window | - | - | 64 in a show sample | 8 shown on a lab LAC |
| Tunnel auth | `l2tp tunnel password` in a lab config (2nd) | LAC sends Challenge in SCCRQ when a secret is configured | Challenge "never" in a show sample; `challenge always` option (2nd) | pool secret; behaviour not found |
| Hidden AVPs | - | - | AVP Hiding "sensitive" in a show sample | - |
| Proxy LCP honoured as LNS | `lcp renegotiation on-mismatch` in a lab config (2nd) | accepted if enabled and acceptable; an LCP renegotiation setting overrides | `proxy-lcp` accepts; conflict restarts LCP | no LNS role |
| Proxy AVPs sent as LAC | seen from a wholesale LAC of unknown make (2nd) | yes, LCP results and authentication | - | - |
| Sessions per tunnel | - | - | 32767 in a show sample | `session-limit` configurable |
| LNS selection | balance equally or primary and backup | - | preference levels, peer and tunnel denylist 1..60 min, probing | pool, preference, algorithm not described |
| Chassis redundancy for the LAC | stateful sync plus rfc4951 LNS required | ISSU only in this page | non-hitless; no tunnel state preserved | - |

### What this means for the test suites

Which oracle can play which role.

- LNS for an osvbng LAC suite: bngblaster (its only L2TP role, and it
  also plays the PPPoE subscriber in the same process). xl2tpd
  with pppd and accel-ppp can also be an LNS; v0 never used either
  that way.
- LAC, and PPP client behind it, for an osvbng LNS suite: xl2tpd with
  pppd. bngblaster cannot (no LAC code). accel-ppp has a CLI
  driven LAC mode that was not exercised.
- No oracle read here sends proxy LCP or proxy authentication
  AVPs as a LAC (xl2tpd `control.c:846`, accel-ppp
  `l2tp.c:2530-2560`). An LNS suite built on these oracles cannot
  prove proxy LCP or proxy authentication acceptance. Only vendor
  LACs are documented as sending them (Juniper line 97; the 53bits
  capture).
- No oracle read here renegotiates LCP as an LNS toward a relayed
  subscriber the way a vendor LNS can: bngblaster never sends an
  LCP Configure-Request. xl2tpd as LNS always starts LCP from
  scratch, so it is the only one that exercises the renegotiation
  path of a LAC.

What a LAC suite against bngblaster can assert.

- Tunnel and session state, tunnel ids, the LAC's Host Name and
  Vendor Name, the secret in use, control retry, duplicate and
  out-of-order counters, data packet counters per tunnel and per
  session.
- Per session what the LAC put in ICRQ and ICCN: proxy auth type
  and name (and the response for PAP only), Called Number, Calling
  Number, Sub-Address, Tx and Rx connect speed, the rfc5515
  Agent-Circuit-Id and Agent-Remote-Id.
- rfc5515 CSUN handling by reading `peer-tx-bps` and `peer-rx-bps`
  after a line rate change, and CSURQ sent on demand.
- LNS initiated teardown with chosen result, error and rfc3145
  disconnect codes, for the tunnel and for one session.
- Each data header shape the LAC must accept from an LNS: plain,
  with L, with O and offset 0, with P on control frames.
- Control channel behaviour under loss, using the congestion modes
  and the retry counter.

What it cannot assert.

- That the proxied credentials are correct: bngblaster acks any
  PAP or CHAP packet and never verifies.
- The contents of the proxy LCP AVPs: ignored and not exposed.
- Bearer Type, Framing Type, Call Serial Number, Physical Channel
  ID: parsed, not exposed.
- Data sequencing: bngblaster never sends S and never checks Ns.
- Hidden AVPs from the LNS, a tunnel with a secret where the LAC
  does not challenge, a tunnel where only one side authenticates,
  an LNS that replies from another port, tie breaker handling, an
  LNS that renegotiates LCP, IPv6 session traffic through the
  tunnel.

What an LNS suite against xl2tpd can assert.

- That a tunnel and a session come up from a LAC that sends the
  minimal AVP set (no Calling Number, Bearer Type 0, no proxy
  AVPs, no Tie Breaker), with or without a Challenge
  (`challenge = yes`), and that full LCP, CHAP or PAP, IPCP and
  IPv6CP complete against a real pppd.
- Dataplane in both directions by pinging through `ppp0`.
- Framing variants, but only if the data path is pinned. With
  `force userspace = yes` the frames follow what pppd negotiated,
  so ACFC and PFC can be exercised and `length bit` controls L.
  On the kernel path every frame carries 0xFF 0x03 and never L.
  v0 pinned neither, so its suite 30 tested whichever path the
  host gave it.
- It has no structured report. Assertions are on the osvbng side, on
  `ppp0`, and on logs.

What it cannot assert: proxy LCP or proxy auth, data sequencing,
rfc5515 AVPs, hidden AVPs carrying real values, tie breaker,
session scale (one pppd per call), a LAC on a source port other
than 1701.

Interop findings. These state what the sources require of a peer.
They are not design decisions.

1. Data transmit. Every implementation read sends 0xFF 0x03 before
   the PPP protocol field, with one exception: xl2tpd on the pty
   path omits it once ACFC is negotiated. bngblaster as LNS
   requires it on what it receives, because it skips two octets
   without looking. A LAC that relays PPPoE frames, which carry no
   address and control octets, must add them to reach bngblaster.
   The Linux kernel, pppd on a pty and the Nokia LNS accept both
   forms. Sending 0xFF 0x03 is the only form accepted by all of
   them.
2. Data receive. A peer may send either form and can change with
   LCP: xl2tpd on the pty path does. The Linux kernel and rfc1662
   3.2 decide per packet by looking at the first two octets. v0
   decided once per session from config; that cannot follow an
   xl2tpd peer whose framing changes when LCP opens. Protocol
   field compression can also appear from a pty based peer if the
   LNS agrees to it in LCP.
3. Data header. Peers send the 6 octet header by default
   (bngblaster, kernel, xl2tpd). They may send L (xl2tpd with
   `length bit`, bngblaster with `data-length`), O with offset 0
   (bngblaster with `data-offset`), P (bngblaster) and S (kernel
   with `send_seq`, accel-ppp with `dataseq` prefer or require). A
   receiver must parse all of them. Juniper documents accepting an
   offset pad of up to 16 octets. No peer read requires L, S or O
   on what it receives. The kernel in LAC mode follows the LNS on
   S, and in LNS mode with `send_seq` on it drops data without S.
4. UDP ports. bngblaster only talks 1701 to 1701: it ignores an
   SCCRQ from any other source port and sends its replies to port
   1701 regardless of where the SCCRQ came from. A LAC that
   follows rfc2661 8.1 and picks another source port gets no
   answer from bngblaster. xl2tpd and accel-ppp answer to the
   initiator's port. accel-ppp can answer from an ephemeral port,
   which rfc2661 8.1 allows, so an initiator must accept an SCCRP
   whose source port is not 1701.
5. Tunnel authentication. With a secret configured bngblaster
   refuses an SCCRQ that has no Challenge, and with none it
   refuses one that has. Juniper's LAC sends the Challenge
   whenever a secret is configured. xl2tpd sends one only with
   `challenge = yes`, and accel-ppp does not insist that the peer
   challenges. A responder must cope with a peer that does not
   challenge even though both hold the secret (xl2tpd default),
   and an initiator that holds a secret must challenge to reach
   bngblaster.
6. M bits. accel-ppp refuses a message whose known AVPs carry an M
   bit different from the rfc2661 value (Firmware Revision, Vendor
   Name, Rx Connect Speed, Tie Breaker, proxy LCP and proxy auth
   AVPs must be M=0; the core AVPs M=1). bngblaster and xl2tpd do
   not check. Sending the rfc2661 values exactly is the only
   choice all three accept.
7. Vendor and extension AVPs. bngblaster and xl2tpd end the
   exchange on an unknown AVP with M=1; bngblaster does it
   silently for SCCRQ and ICRQ, so the sender sees only a timeout.
   xl2tpd ignores the vendor id and dispatches vendor AVPs by type
   number, so the rfc5515 AVPs sent to it land in the wrong
   handlers. accel-ppp skips every vendor AVP. Vendor and rfc5515
   AVPs must be sent with M=0, and the xl2tpd behaviour means an
   LNS suite cannot use xl2tpd to check them.
8. AVP order. Only "Message Type first" is relied on (bngblaster
   decoder, xl2tpd `avp.c:1689`). The three implementations order
   the rest of SCCRP differently, and xl2tpd puts Challenge
   Response before Challenge where bngblaster does the reverse. A
   receiver must not depend on order. A Random Vector AVP may
   appear in any xl2tpd message with `hidden bit` on, even though
   nothing is hidden.
9. Timers. Hello defaults seen: 30 s (bngblaster, RtBrick lab),
   60 s (xl2tpd, accel-ppp, Nokia per the paraphrased page).
   bngblaster and xl2tpd send Hello on a fixed period whatever
   traffic flows, so a peer sees Hellos on a busy tunnel.
   Retransmission is 1 s doubling everywhere; the cap is none
   (bngblaster, xl2tpd, so 16 s is reached), 16 s (accel-ppp,
   Juniper) or 8 s (Nokia per the paraphrased page); 5 retries
   everywhere a default is stated. Receive window defaults seen:
   4 (xl2tpd), 8 (RtBrick), 16 (bngblaster, accel-ppp), 64 (a
   Nokia sample). Both open implementations that track it assume 4
   when the AVP is absent.
10. Proxy LCP and authentication. A LAC meets three LNS
    behaviours: accept and continue (Juniper, Nokia, Cisco config
    when it matches), renegotiate LCP and authentication from
    scratch (xl2tpd and accel-ppp always; Juniper, Nokia and Cisco
    on mismatch or by setting), and never negotiate (bngblaster).
    With bngblaster the subscriber gets its PAP Ack or CHAP
    Success from the LNS only if a PAP or CHAP packet reaches the
    LNS over the tunnel, and bngblaster's own session to tunnel
    binding and its tunnelled session traffic depend on that reply
    message reaching the PPPoE client.
11. Failover signals from an LNS. Nokia's LNS reports "no room"
    with CDN result 4 or 5 and offers a rewrite to 2 for LACs that
    only fail over on 2. Nokia's LAC denylists a peer only on
    timeout and a tunnel on configured CDN and StopCCN codes, for
    1 to 60 minutes. bngblaster can inject any CDN or StopCCN code
    from its control socket, so these paths are testable.
12. Redundancy. The two vendor models documented are opposite.
    Cisco syncs tunnel and session state to the standby and
    resyncs Ns and Nr with the LNS, which must support rfc4951.
    Nokia keeps no tunnel state across the pair: sessions are
    reset with PADT and re-established, and after a node failure
    the LNS holds stale sessions until its Hello or LCP echo times
    out. None of bngblaster, xl2tpd or accel-ppp was found to
    implement rfc4951 (no reference in the L2TP sources read), so
    no oracle here can play the rfc4951 LNS that the Cisco model
    needs.

## No-lock-in and resilience answers

The findings behind each answer, with their citations, are in "TR-459
on L2TP" and "What the tree already holds". The answers below are
what D1 to D10 make of them.

- A second access protocol (rule 9, question 1). L2TP is the third,
  and it is the first that shows the core is not yet neutral: Admit,
  Commit, Place and `subscriberKey` assume a circuit, install applies
  one entity, the timer-side inject is by circuit and client MAC, and
  the PPP engine lives inside the pppoe frontend. D3 answers without
  changing the core's shape: an LNS session arrives on a circuit (the
  tunnel group, with an L2TP transport and arrival), so the profile,
  the key and the placement come the existing way; the l2tp component
  owns the tunnel entities and applies them itself, as the
  reconcilers apply theirs, so a session still yields one entity
  through `Frontend.Entity` (an L2tpSession for LNS, the PppoeSession
  with its bridge reference for LAC) and the supporting tunnel goes
  before the session in the apply, as every supporting entity does.
  What the core does gain, each generic and each needed by any later
  tunnelled access: a tunnel set on `AuthResult` (named without
  "l2tp" or "proxy", which internal/arch forbids there), a routed
  inject from a timer toward a network instance through a group's
  serving member, and nothing else. What the pppoe frontend gains: a
  branch after Admit for "this subscriber is handed off", and the
  retention of the LCP Configure-Requests and the authentication
  exchange until that branch is passed, for the proxy AVPs. The PPP
  engine's extraction is its own PR before the LNS frontend. A fourth
  access protocol that runs PPP (PPPoA, a second tunnel protocol)
  then touches no core file and no PPP code.
- A second transport (question 2). L2TP is two things: an A10
  encapsulation for a LAC session, and the access transport of an LNS
  session. As the latter it joins `AttachmentCircuit.transport` and
  `CircuitRef.arrival` beside vlan, vxlan, pseudowire and handover,
  and the `Transport` capability enum, which is the seam rule 9
  names. A tunnel group over a VXLAN or pseudowire core changes
  nothing here: the tunnel is routed in a network instance and the
  underlay is the instance's business. v0's suites 44 and 49 (LAC
  behind VXLAN and EVPN pseudowire headends) are the proof cases: the
  PPPoE circuit's transport and the LAC outcome are independent.
- A non-VPP UP (question 3). The contract asks a UP for: a tunnel
  (instance, local and peer address, peer port, both tunnel ids, DF,
  checksum), a session (both session ids, bridged to a named PPPoE
  session or PPP terminated with the PPP link fields the PppoeSession
  already has), the redirect of control messages for the tunnels the
  CP names, PPP control of a terminated session redirected with a
  tunnel and session arrival, data activity per tunnel, and counters.
  All of it is protocol vocabulary. `ppp_hdr_skip`, a byte count the
  plugin "reads branch-free", leaves the contract: the receive rule
  is per packet and needs no knob. Data sequencing, each underlay
  family and the rfc3308 marking are capability bits; a UP without
  one is refused the tunnel by name, never worked around.
- Hardcoded policy (question 4). Nothing L2TP specific is a constant
  except what the protocol fixes (port 1701, the M bit of each
  rfc2661 AVP, Appendix A). Operator policy is one YANG module owned
  by the l2tp component in the ADR 0030 shape: tunnel profiles
  (timers, window, limits, hiding, proxy leaves, checksum, DF, DSCP,
  the AVP formats and filters, the Host Name, the secret through the
  tree's secret handling), LNS tunnel groups (instance, the group's
  local address, the peers allowed, the profile, the subscriber
  profile) and LAC tunnel sets (peers with preference, bound from the
  pppoe or subscriber profile). Per-subscriber choice comes from
  RADIUS as the rfc2868 tunnel set, decoded in the provider
  (research/radius.md, RAD-66 to RAD-70) and ahead of the profile.
  Leaves whose default is the protocol's own recommendation have it
  as the YANG default (Hello 60 s, retransmission 1 s, 5 and 16 s,
  window 4, checksum on); leaves with no spec default (Host Name,
  connect speed, the peers) are mandatory or the AVP is not sent. A
  tunnel set on a circuit with no LAC profile is a Reject, never a
  guess.
- Resilience (rule 10, question 5). TR-459 4.4 says LAC, LTS and LNS
  resilience is for further study and that SGRP for "PPP sessions
  over L2TP" is too. Rule 10 requires it, so what follows is an
  extension beyond the standard, documented as one and
  capability-advertised (rule 3), built from the group machinery that
  exists and adding no protocol-specific path.
  - What the component projects. The L2tpTunnel entity carries its
    group and is placed on every member of it; so is every
    L2tpSession, and for a LAC session the PppoeSession with its
    bridge reference. The tunnel's local address is a resource of
    the group (D1): every member holds it, the active member
    advertises it by the group's active policy and the backup by its
    backup policy, exactly as a subscriber prefix. Tunnel ids,
    session ids, addresses and the peer's port are protocol or
    operator data and the same on every member (rule 5); no pool
    index, interface index or table id leaves the driver.
  - What changes on SGRP state change. Nothing in a tunnel or a
    session. The backup holds the same entities with its gate
    closed: it forwards nothing, generates no LCP echo for an LNS
    session (R-108), and punts no control message. The control
    channel does not move, because the CP runs it (R-43, R-44): Ns,
    Nr and the retransmission queue are untouched by a UP
    switchover. Control messages in flight through the old active
    are lost and retransmitted by whoever sent them (ADR 0010); the
    CP sends through the group's serving member. A control message
    that reaches a backup member is dropped at its gate, so the CP
    never sees a copy twice. For a LAC the session's group is the
    PPPoE circuit's, chosen at the PADO before AAA names the LNS,
    which is why the tunnel is per (LNS, group): every session on a
    tunnel moves with it. For an LNS the group is the tunnel
    group's, by configuration.
  - What does not survive a switchover: the data channel's Ns, when
    a peer has asked for sequencing. It is the one per-packet state,
    ADR 0031 point 10 bars UP-to-UP sync, and the new active starts
    from zero. With sequencing off, which is every oracle's and
    every documented vendor's default, the switchover is hitless.
    Recorded as a limit and advertised.
  - What survives CP failover. The tunnel record (D2) holds the
    tunnel's identity, its authentication outcome, the peer's window,
    Ns, Nr and the unacknowledged queue; the session context gains
    an l2tp evidence arm with the session ids, the Call Serial
    Number and, for LNS, what the pppoe arm holds for a PPP link.
    The new leader replays them, re-arms Hello and retransmission
    timers from the record and continues. A tunnel still in SCCRQ,
    SCCRP or SCCCN at the restart is withdrawn, never resumed, and a
    session still in ICRQ, ICRP or ICCN likewise, as the PPPoE
    precedent withdraws an LCP in flight: the peer's retransmission
    finds no tunnel and starts again.
  - The stated limit (D4). The CP answers Hello. If no leader
    acknowledges within the peer's retransmission cycle after its
    Hello, about 31 s at the recommended timers, the peer clears the
    tunnel and every session on it. ADR 0055's takeover must fit
    inside that; a CP outage longer than it ends L2TP subscribers
    where PPPoE and IPoE subscribers stay up. ADR 0026's fault
    window still applies to the UP's own entities.
  - The member lost. `nonResilientLocked` deletes an entity with no
    circuit today. With the group on the tunnel and the session, an
    L2TP entity follows the group rule of ADR 0046 like any other,
    and the "no circuit, delete" arm has nothing left to catch.
  - The exit test. A two-UP group with a LAC tunnel and an LNS
    tunnel group, a switchover in both directions with the peer's
    tunnel and sessions never leaving Established, flows verified,
    and a CP takeover with a Hello answered by the new leader.
- The seam changes, in one sentence each. The contract: the group
  and the checksum on L2tpTunnel, `local_port` and `ppp_hdr_skip`
  removed, the PPP link fields on L2tpSession, an L2TP member in the
  transport and arrival oneofs and the capability enum, a per-tunnel
  control redirect, a CPRi protocol for PPP inside a session, a
  tunnel-address resource on the Srg. The core: the tunnel set on
  AuthResult and the routed timer inject. The journal: the tunnel
  record kind and the l2tp evidence arm. bng_punt: the L2TP node
  matches both families, filters by the tunnels the CP named with a
  default rule for a tunnel group's first SCCRQ, polices per match
  (R-52, R-54), and hands data to a bng_l2tp arc, not to
  `l2tpv2-input`.

## ADRs this note needs

Each is written, with a grilling where the decision is new, before
the work it governs. D1 to D10 are their starting points.

The design doc is written (vbng #549, 2026-12-03): design/l2tp.md
maps every row above and ADR 0081 records where it changed an ADR.
Where it went past this note: `max-retransmissions` counts
retransmissions sent, so our own cycle is 47 s at the defaults and
the "31 s" in this note is the peer's earliest; a LAC follows the
LNS's sequencing in the plugin; the Call Serial Number is one
counter per CP; a NONE circuit is handed off with no proxy
authentication; the option rows on the connect speeds ("RADIUS"),
the Private Group ID ("an input to the AAA request"), the tunnel
key, "a profile secret", "the PHB to DSCP map is the operator's"
and the LNS applying a CSUN's rates are read as the later ADRs have
them (the doc's readings 4 to 9). The suites are tests/45 to
tests/48. No peer on the rig speaks L2TP over IPv6, so that
underlay joins the list of what is proven only between our own two
ends.

Items 6 and 7 are written (vbng #543, 2026-12-02): ADR 0079 and
ADR 0080, which completes the twelve. Where they went past this
note: bng_l2tp owns the one input on UDP 1701 and bng_punt loses its
L2TP node, so the "seam changes" sentence on bng_punt above is
stale (the filter and the per-tunnel rate limit are bng_l2tp's, the
ring and the aggregate stay bng_punt's); a backup member forwards
the data that arrives and only the offloaded echo is gated, which
amends ADR 0069 point 5; a packet is worked on the arriving worker
and handed off only for a session with a policer, a scheduler or a
transmit Ns, with one worker per unpoliced tunnel as the stated
limit; the IPv6 checksum is always on, with a flow label per
session and source fragmentation; a handed-off session carries the
QoS of a terminated one and none of the profile's L3 services
(answering ADR 0074 point 8); control is rate limited per tunnel
and per tunnel group above the protocol's aggregate, each bucket
with one owner thread; TR-459 R-53 is a recorded gap of the whole
punt path (vbng #547). "Data activity per tunnel" in the non-VPP
answer above was already withdrawn by ADR 0070 point 4.

Items 8 to 12 are written (vbng #539, 2026-12-01): ADR 0074, 0075,
0076, 0077 and 0078 in that order. Where they went past this note:
untagged RADIUS attributes are a set of their own and an unusable
set is dropped, with a Reject only when none is left (0074); the
per-tunnel accounting records are deferred, since accounting has no
profile and no record without a subscriber (0074); the LNS sends the
tunnel attributes in its Access-Request (0074); the LNS tunnel group
is an access circuit with an L2TP handover parent, and a circuit is a
LAC by a three-leaf binding that also names the network instance
(0075); a tunnel's secret is per peer, not on the profile (0075); the
tunnel key holds the tunnel profile and the client name, the
retransmission count is two leaves, the dead list is the component's
memory and a set whose peers are all dead tries the soonest (0076);
the pppoe frontend holds the authentication reply until the L2TP
session is up, and ADOPT at the LNS means adopt when the proxy data
satisfies the profile (0077); the pppoe frontend parses the whole
TR-101 line set, which this note assumed was held and is not, and
rfc3308 is two DSCP leaves signalled as rfc3140 codes, rfc3140
fetched into `specs/rfc` for it (0078). Open for the plugin ADR,
found here: which service attributes (a policer, a scheduler) a
handed-off LAC session can carry (0074 point 8).

Items 1 to 5 are written (vbng #533, 2026-12-01): ADR 0069, 0070,
0071, 0072 and 0073 in that order. Where they went past this note:
the tunnel address is a generic Srg local address, one per group,
instance and family (0069); a restored tunnel takes one forward
resynchronisation, because the journal's group commit and ADR 0055's
asynchronous shipping can leave the record behind the peer (0070);
Hello is sent on control silence alone (0070); a LAC session is one
entity, installed before the tunnel is found as L2TP-TR-24 requires
and then changed in place (0071, 0073); the LAC seam is a
pipeline-owned handoff by tunnel type (0071); control messages and
PPP frames are addressed to the tunnel and session entities on the
CPRi and the UP builds the outer headers, so the "routed timer
inject" of the answers above is an entity-addressed one (0071,
0073); the PPP leaves are a shared YANG grouping (0072).

1. L2TP resilience: the tunnel in one group, the group-owned tunnel
   address, what is projected, the sequencing limit, and the
   statement that this extends TR-459 4.4. Amends ADR 0021's
   sentence on L2TP and ADR 0028's Srg shape. (D1)
2. The control channel in the journal: the tunnel record, what is
   written before which message, the withdraw rule for exchanges in
   flight, the Hello bound, rfc4951 deferred. Adds a kind under ADR
   0031; touches ADR 0055. (D2, D4)
3. The l2tp component and the pipeline: one component, the tunnel
   group as a circuit, the LAC branch in the pppoe frontend, the
   tunnel set on AuthResult, the routed timer inject, who applies
   the tunnel entity. Amends cp-admission-pipeline.md's LAC note and
   closes up-contract.md's open item on CP-managed tunnels. (D3)
4. The PPP engine as a shared package with its per-transport inputs.
5. The contract for L2TP: the changes of "The seam changes" above,
   as one minor contract version if additive and a deliberate
   breaking change where `local_port` and `ppp_hdr_skip` go (nothing
   produces either entity today).
6. bng_l2tp's dataplane shape: one plugin, node names, the bridge to
   bng_pppoe by next arc, worker ownership for a tunnel that is one
   outer 5-tuple, idempotent binapi (rule 12), the backup gate, both
   families, the checksum, measured Clocks/Packet. (D5, D6)
7. The core-side punt: enablement for a tunnel group's address, the
   per-tunnel filter and policer, the backup member's copy.
8. The RADIUS tunnel attributes: the rfc2868 decoder with tags and
   Tunnel-Password, the Reject rule, rfc2867 accounting. Closes
   RAD-66 to RAD-70.
9. The osvbng-l2tp YANG module in the ADR 0030 shape.
10. LNS selection, tunnel sharing, limits, dead time. Closes ADR
    0065 point 8's deferral. (D8)
11. Proxy LCP and proxy authentication per role, with what the pppoe
    frontend retains to send them, and the rfc3437 AVPs. (D7, D9)
12. The extension set: rfc5515, rfc3145 and rfc3308 behaviour and
    their leaves. (D9)

Stale statements the ADRs correct as they land: ADR 0021 and
phase1-ipoe-plan.md put L2TP in "phase 2" where the plan being
worked has it in WP10 (M3); research/pppoe.md and
pppoe-and-radius.md speak of a shared PPP package that does not
exist yet; ADR 0032 and research/pppoe.md say L2TP needs no core
change, which holds only with ADR 3 above; bng_punt names v0's
`l2tpv2-input`.

## Exit

This issue (vbng #530) closes on this note merged in osvbng-context
and the pin moved in osvbng. No code.

What closes the L2TP work the note feeds, by name, so the design doc
can map every ledger id to one of these:

- Go, the l2tp component: a test per rule of rfc2661 5.8 and
  Appendix A (the ZLB that does not advance Nr, the duplicate that
  is acknowledged, the window never exceeded, slow start and
  avoidance, the cap's floor, exhaustion clearing the tunnel and
  every session); a test per cell of the 7.2.1, 7.4.1 and 7.4.2
  state tables; the AVP codec per AVP of 4.4 with its M and H rules,
  hiding with the prose hash of 4.3, the unknown AVP and unknown
  message rules; the tie breaker cases; tunnel authentication with
  the CHAP ID per message; the journal test that a restored tunnel
  continues with the same Ns and Nr and that an exchange in flight
  is withdrawn; rfc5515, rfc3145, rfc3437 and rfc3308 each against
  its RFC's text; the rfc2868 decoder with tags, Tunnel-Password
  and the Reject rule.
- Go, the pipeline: the seam test extended with a frontend whose
  circuit is a tunnel group and with a session handed off after
  Admit; the routed timer inject; the tunnel set through AuthResult.
- osvbng-vpp: bng_l2tp's unit and perf rows for decap, encap and the
  LAC bridge in both families, release build, against the bar of
  research/vpp-dataplane-performance.md.
- Lab, Robot: tests/<nn>-l2tp-lac (v0 suite 31 ported and widened:
  bngblaster as PPPoE client and LNS, a second session on the same
  tunnel, the ICRQ's AVPs read back from bngblaster, tunnel
  authentication, an LNS-initiated CDN and StopCCN with chosen
  codes ending the PPPoE session with a PADT and an accounting
  stop, the subscriber's PADT ending the L2TP session, the dead LNS
  and the next in the set, loss on the control channel by
  bngblaster's congestion modes); tests/<nn>-l2tp-lns (v0 suite 30
  ported: xl2tpd and pppd as LAC and client with the data path
  pinned by `force userspace`, once each way, so both framing forms
  are received; LCP, CHAP, IPCP and IPv6CP; teardown from each
  end; a second session); tests/<nn>-l2tp-radius (the tunnel set
  from FreeRADIUS, preference, tags, Tunnel-Password); a two-UP
  suite with a LAC tunnel and an LNS tunnel group: a switchover in
  both directions with the peer's tunnel and sessions staying
  Established and sessions-flapped 0, and a CP takeover across an
  established tunnel with the next Hello answered; each of these
  with an IPv6 underlay case; v0 suites 44 and 49 (LAC behind VXLAN
  and EVPN pseudowire headends) when their transports are ported.
- What no oracle on the rig can prove, to be stated in the design
  doc and not claimed: proxy LCP and proxy authentication accepted
  by a real LNS (bngblaster ignores the first and acks any
  credentials), an LNS that renegotiates LCP toward a relayed
  subscriber other than xl2tpd's, data sequencing, the rfc3437 and
  rfc3308 AVPs against a peer that implements them, a LAC on a
  source port other than 1701. A vendor LNS on the bench is what
  closes these.

## Appendix: the text behind each option

Each entry is the section and the sentence that leaves the choice.
No choice is made here.

### rfc2661, the header and the data channel

- **Length field on data messages.** rfc2661 sec 3.1: "If the Length
  (L) bit is 1, the Length field is present. This bit MUST be set to
  1 for control messages." Also: "while optional on data messages,
  the Length, Ns, and Nr fields marked as optional below, are
  required to be present on all control messages."
- **Priority bit on data messages.** rfc2661 sec 3.1: "If the
  Priority (P) bit is 1, this data message should receive
  preferential treatment in its local queuing and transmission. LCP
  echo requests used as a keepalive for the link, for instance,
  should generally be sent with this bit set to 1."
- **Offset field on data messages.** rfc2661 sec 3.1: "If the Offset
  (O) bit is 1, the Offset Size field is present." and "Actual data
  within the offset padding is undefined."
- **Sequence numbers on data messages, requested by the LAC.**
  rfc2661 sec 5.4: "The LAC may request that sequence numbers be
  present in data messages via the Sequencing Required AVP".
- **Sequence numbers on data messages, enabled by the LNS.** rfc2661
  sec 5.4: "If this AVP is not present, sequencing presence is under
  control of the LNS." and "The LNS may initiate disabling of
  sequencing at any time during the session (including the first
  data message sent)." and "It is recommended that for connections
  where reordering or packet loss may occur, sequence numbers always
  be enabled during the initial negotiation stages of PPP and
  disabled only when and if the risk is considered acceptable."
- **What a receiver does with data sequence numbers.** rfc2661 sec
  5.4: "data messages may use sequence numbers to detect lost packets
  and/or restore the original sequence of packets that may have been
  reordered during transport."
- **Signalling loss to the PPP client.** rfc2661 sec 8.1: "Where the
  LAC and PPP client are physically distinct, the analogous signaling
  MAY be accomplished by sending a packet with a CRC error to the PPP
  client."
- **UDP checksum on data messages.** rfc2661 sec 8.1: "An L2TP
  implementation MAY provide an option to disable UDP checksums for
  data messages. It is recommended that UDP checksums always be
  enabled on control packets."
- **MRU negotiated by the LAC.** rfc2661 sec 8.1: "A LAC
  implementation MAY cause its LCP to negotiate for a specific MRU,
  which could optimize for LAC environments in which the MTU's of the
  path over which the L2TP packets are likely to travel have a
  consistent value."
- **Encapsulations other than UDP.** rfc2661 sec 8.2: "Other
  configurations (perhaps corresponding to a compressed header
  format) MAY be defined and made available as a configurable
  option."

### rfc2661, UDP ports

- **Initiator source port.** rfc2661 sec 8.1: "The initiator of an
  L2TP tunnel picks an available source UDP port (which may or may
  not be 1701), and sends to the desired destination address at port
  1701."
- **Recipient source port on the SCCRP.** rfc2661 sec 8.1: "The
  recipient picks a free port on its own system (which may or may not
  be 1701), and sends its reply to the initiator's UDP port and
  address, setting its own source port to the free port it found."
  and "Implementors should consider the potential implication of this
  before before choosing an arbitrary source port."

### rfc2661, AVPs

- **Unknown message type without the M bit.** rfc2661 sec 4.4.1: "If
  the M-bit is not set, then the implementation may ignore an unknown
  message type."
- **M bit on AVPs not defined in rfc2661.** rfc2661 sec 4.2: "Use of
  the M-bit with new AVPs (those not defined in this document) MUST
  provide the ability to configure the associated feature off, such
  that the AVP is either not sent, or sent with the M-bit not set."
- **Which AVPs are hidden.** rfc2661 sec 4.3: "This feature can be
  used to hide sensitive control message data such as user passwords
  or user IDs." Each AVP of sec 4.4 says either "This AVP may be
  hidden (the H-bit may be 0 or 1)" or "This AVP MUST NOT be hidden".
  Sec 4.4.5: "It may be desirable to employ AVP hiding for obscuring
  the cleartext name." and "In the case of cleartext passwords, AVP
  hiding is recommended."
- **Padding of a hidden value.** rfc2661 sec 4.3: "To mask the size
  of the data being hidden, the resulting subformat MAY be padded as
  shown above."
- **Random Vector length and reuse.** rfc2661 sec 4.4.1: "The Random
  Octet String may be of arbitrary length, although a random vector
  of at least 16 octets is recommended." Sec 4.3: "The same random
  vector may be used for more than one hidden AVP in the same
  message."
- **Result Code, Error Code and Error Message sent.** rfc2661 sec
  4.4.2: "An optional Error Message can follow the Error Code field."
  Sec 7.1: "the session or tunnel should be terminated with a proper
  Result or Error Code sent." The state tables of sec 7.2.1, 7.4.1
  and 7.4.2 say "Send StopCCN" and "Send CDN" without naming a code.
- **Reaction to error code 7.** rfc2661 sec 4.4.2: "Try another. If
  LAC is aware of other possible LNS destinations, it should try one
  of them."
- **Framing Capabilities advertised.** rfc2661 sec 4.4.3: "If bit A
  is set, asynchronous framing is supported. If bit S is set,
  synchronous framing is supported." No text names the bits for a
  PPPoE access.
- **Bearer Capabilities advertised.** rfc2661 sec 4.4.3: "an LNS that
  cannot act as an LAC as well will not support hardware devices for
  handling incoming and outgoing calls and should therefore set the A
  and D bits of this AVP to 0, or should not send the AVP at all."
  Sec 6.1 and 6.2 list Bearer Capabilities under "MAY be present".
- **Bearer Type in the ICRQ.** rfc2661 sec 6.6 lists Bearer Type
  under "MAY be present". Sec 4.4.4: "It is valid to set neither the
  A nor D bits in an ICRQ. Such a setting may indicate that the call
  was not received over a physical link (e.g if the LAC and PPP are
  located in the same subsystem)."
- **Framing Type in the ICCN, and its use by the LNS.** rfc2661 sec
  4.4.4: "the type of PPP framing negotiated for an OCCN or ICCN. The
  framing type MAY be used as an indication to PPP on the LNS as to
  what link options to use for LCP negotiation".
- **Tie Breaker.** rfc2661 sec 6.1 lists Tie Breaker under "MAY be
  present". Sec 4.4.3: "If neither side issues a tie breaker, then
  two separate tunnels are opened."
- **Host Name content.** rfc2661 sec 4.4.3: "This name should be as
  broadly unique as possible; for hosts participating in DNS
  [RFC1034], a hostname with fully qualified domain would be
  appropriate."
- **Firmware Revision and Vendor Name.** rfc2661 sec 6.1 and 6.2 list
  both under "MAY be present". Sec 4.4.3: "the revision of the L2TP
  software module may be reported instead." and "a vendor specific
  (possibly human readable) string describing the type of LAC or LNS
  being used."
- **Receive Window Size advertised.** rfc2661 sec 4.4.3: "If absent,
  the peer must assume a Window Size of 4 for its transmit window."
  Sec 5.8: "An implementation may support a receive window of only 1
  (i.e., by sending out a Receive Window Size AVP with a value of 1),
  but MUST accept a window of up to 4 from its peer".
- **Assigned Tunnel ID and Assigned Session ID allocation.** rfc2661
  sec 9.1: "The Assigned Tunnel ID and Assigned Session ID (See
  Section 4.4.3) SHOULD be selected in an unpredictable manner rather
  than sequentially or otherwise."
- **Call Serial Number allocation.** rfc2661 sec 4.4.4: "Call Serial
  Numbers should be set to progressively increasing values, which are
  likely to be unique for a significant period of time across all
  interconnected LNSs and LACs."
- **Calling Number, Called Number and Sub-Address content.** rfc2661
  sec 6.6 lists all three under "MAY be present". Sec 4.4.4: "Contact
  between the administrator of the LAC and the LNS may be necessary
  to coordinate interpretation of the value needed in this AVP." Sec
  7.4: "Calling Number, Called Number, and Subaddress may be included
  in the message if they are available from the telephone network."
- **Tx and Rx Connect Speed values.** rfc2661 sec 4.4.4: "encodes the
  speed of the facility chosen for the connection attempt." and "When
  the optional Rx Connect Speed AVP is NOT present, the connection
  speed between the remote system and LAC is assumed to be symmetric
  and is represented by the single value in this AVP." No text names
  the value for a PPPoE access; rfc5515 sec 4 says the values "are
  based on LAC local policy."
- **Physical Channel ID.** rfc2661 sec 6.6 lists it under "MAY be
  present". Sec 4.4.4: "encodes the vendor specific physical channel
  number used for a call" and "intended to be used for logging
  purposes only."
- **Private Group ID.** rfc2661 sec 4.4.4: "A LAC MAY determine the
  Private Group ID from a RADIUS response, local configuration, or
  some other source." and "The LNS MAY treat the PPP session as well
  as network traffic through this session in a special manner
  determined by the peer."
- **Q.931 Cause Code in a CDN.** rfc2661 sec 6.12 lists it under "MAY
  be present".

### rfc2661, tunnel and session policy

- **Tunnel authentication.** rfc2661 sec 5.1.1: "L2TP incorporates a
  simple, optional, CHAP-like [RFC1994] tunnel authentication system
  during control connection establishment. If an LAC or LNS wishes to
  authenticate the identity of the peer it is contacting or being
  contacted by, a Challenge AVP is included in the SCCRQ or SCCRP
  message." Sec 9.1: "The tunnel endpoints may optionally perform an
  authentication procedure of one another during tunnel
  establishment."
- **Challenge length.** rfc2661 sec 4.4.3: "The Challenge is one or
  more octets of random data."
- **What makes an SCCRQ, SCCRP, SCCCN, ICRQ, ICRP or ICCN
  acceptable.** rfc2661 sec 7.2.1, 7.4.1 and 7.4.2 use "acceptable"
  and "not acceptable" as events without defining them. Sec 7.4: "The
  LNS may choose not to accept the call if: No resources are
  available to handle more sessions; The dialed, dialing, or
  subaddress fields do not correspond to an authorized user; The
  bearer service is not authorized or supported".
- **Protocol version in the SCCRP.** rfc2661 sec 7.2.1: "If the
  version of the reply is lower than the version sent in the request,
  the older (lower) version should be used provided it is supported."
- **When the LAC answers the call and where LCP and authentication
  run.** rfc2661 sec 6.6: "The LAC may defer answering the call until
  it has received an ICRP from the LNS indicating that the session
  should be established." and "Alternatively, the LAC may answer the
  call, negotiate LCP and PPP authentication, and use the information
  gained to choose the LNS."
- **Proxy LCP and proxy authentication AVPs sent by the LAC.** rfc2661
  sec 4.4.5: "In this case, these AVPs may be included to indicate
  the link properties the remote system initially requested,
  properties the remote system and LAC ultimately negotiated, as well
  as PPP authentication information sent and received by the LAC."
  Sec 6.8 lists all eight under "MAY be present". Sec 9.5: "L2TP
  defines AVPs that MAY be exchanged during session establishment to
  provide forwarding of PPP authentication information".
- **Proxy AVPs accepted or LCP and authentication renegotiated at the
  LNS.** rfc2661 sec 4.4.5: "This information may be used to initiate
  the PPP LCP and authentication systems on the LNS, allowing PPP to
  continue without renegotiation of LCP. Note that the LNS policy may
  be to enter an additional round of LCP negotiation and/or
  authentication if the LAC is not trusted." Sec 9.5: "If the LNS
  chooses to implement proxy authentication, it MUST be able to be
  configured off, requiring a new round a PPP authentication
  initiated by the LNS (which may or may not include a new round of
  LCP negotiation)."
- **Sessions per tunnel and tunnels per peer.** rfc2661 sec 5.0:
  "Multiple Sessions may exist across a single Tunnel and multiple
  Tunnels may exist between the same LAC and LNS." No limit is
  stated.
- **Tearing the tunnel down after the last session.** rfc2661 sec
  5.6: "After the last session is cleared, the control connection MAY
  be torn down as well (and typically is)." Sec 7.6: "When to release
  a tunnel is an implementation issue and is not specified in this
  document. A particular implementation may use whatever policy is
  appropriate for determining when to release a control connection.
  Some implementations may leave a tunnel open for a period of time
  or perhaps indefinitely after the last session for that tunnel is
  cleared. Others may choose to disconnect the tunnel immediately
  after the last user connection on the tunnel disconnects."
- **Clearing sessions one by one or by StopCCN.** rfc2661 sec 5.7:
  "An implementation may shut down an entire tunnel and all sessions
  on the tunnel by sending the StopCCN. Thus, it is not necessary to
  clear each session individually when tearing down the whole
  tunnel."
- **StopCCN wait period.** rfc2661 sec 5.7: "maintain enough control
  connection state to properly accept StopCCN retransmissions over at
  least a full retransmission cycle (in case the ZLB ACK is lost).
  The recommended time for a full retransmission cycle is 31
  seconds". Sec 7.6: "The sender of this Notification should wait a
  finite period of time for the acknowledgment of this message before
  releasing the control information associated with the tunnel."
- **WEN.** rfc2661 sec 6.13: "This message should only be sent when
  an error occurs, and not more than once every 60 seconds." No text
  requires a LAC to send it.
- **ACCM from an SLI.** rfc2661 sec 4.4.6: "The LAC should honor
  these fields unless it has specific configuration information to
  indicate that the requested mask must be modified to permit
  operation."
- **Implementation structure.** rfc2661 sec 7.3: "both the LNS and
  LAC should be implemented with multi-threaded architectures such
  that messages related to multiple calls are not serialized and
  blocked."

### rfc2661, the reliable control channel

- **Hello.** rfc2661 sec 6.5: "The sending of HELLO messages and the
  policy for sending them are left up to the implementation. A peer
  MUST NOT expect HELLO messages at any time or interval." and
  "Keepalives for the tunnel MAY be implemented by sending a HELLO if
  a period of time (a recommended default is 60 seconds, but SHOULD
  be configurable) has passed without receiving any message (data or
  control) from the peer."
- **Retransmission timer.** rfc2661 sec 5.8: "After a period of time
  (a recommended default is 1 second) passes without acknowledgement,
  the message is retransmitted."
- **Retransmission interval cap.** rfc2661 sec 5.8: "An
  implementation MAY place a cap upon the maximum interval between
  retransmissions. This cap MUST be no less than 8 seconds per
  retransmission."
- **Retransmission count.** rfc2661 sec 5.8: "If no peer response is
  detected after several retransmissions, (a recommended default is
  5, but SHOULD be configurable), the tunnel and all sessions within
  MUST be cleared."
- **Out of order control messages.** rfc2661 sec 5.8: "Messages
  arriving out of order may be queued for in-order delivery when the
  missing messages are received, or they may be discarded requiring a
  retransmission by the peer."
- **ZLB ACK timing.** rfc2661 sec 5.1: "The ZLB ACK is sent if there
  are no further messages waiting in queue for that peer." Sec 5.8:
  "This acknowledgement may either piggybacked on a message in queue,
  or explicitly via a ZLB ACK." No delay before an explicit ZLB is
  stated.
- **Slow start and congestion avoidance.** rfc2661 sec 5.8: "When
  retransmitting control messages, a slow start and congestion
  avoidance window adjustment procedure SHOULD be utilized. The
  recommended procedure for this is described in Appendix A."
  Appendix A: "it is recommended that a slow start and congestion
  avoidance method be used to transmit control packets."
- **Malformed and invalid control messages.** rfc2661 sec 7.1:
  "Receipt of an invalid or unrecoverable malformed control message
  should be logged appropriately and the control connection cleared
  to ensure recovery to a known state." and "A control message with a
  malformed header should be discarded." and "It is impossible to
  list all potential malformations of a given message and give advice
  for each."

### rfc3145

- **Sending the PPP Disconnect Cause Code AVP.** rfc3145 sec 1: "an
  additional Attribute Value Pair (AVP), called PPP Disconnect Cause
  Code, that MAY be used by an L2TP host to provide PPP-specific
  disconnect information to its peer." Sec 4: "This AVP MAY may be
  sent by either the LNS or LAC."
- **The descriptive text.** rfc3145 sec 2: "If the length is more
  than 11 octets, the additional octets MUST contain a descriptive
  text in UTF-8 [3] format that can be displayed to the user or in a
  log file."
- **One copy or one per NCP.** rfc3145 sec 3.4: "Where multiple
  network protocols are in use, multiple copies of this AVP MAY be
  given to indicate failure reasons for each NCP."
- **Hiding it.** rfc3145 sec 2: "Hidden (H) bit: MAY be 1 if the
  attribute is hidden."
- **The 3Com draft form.** rfc3145 sec 4: "Implementations MAY accept
  AVPs with these values as equivalent to the message described in
  this document, but SHOULD NOT transmit an AVP using these values."

### rfc3437

- **Sending LCP Want Options and LCP Allow Options.** rfc3437 sec 2:
  "The LAC may utilize the following AVPs within an ICCN or OCCN
  message in order to influence the LNS to negotiate LCP in a
  specific manner." Sec 2.1: "The AVP SHOULD be present in the
  following messages: ICCN, OCCN". Sec 2.2: "The AVP MAY be present
  in the following messages: ICCN, OCCN".
- **Their M bit.** rfc3437 sec 2: "if an implementation needs to
  strongly enforce adherence to the options defined within the AVPs,
  it MAY set the M-bit to 1, thus forcing the peer to discontinue the
  session if it does not support this AVP. This is NOT recommended
  unless it is known that the result of operating without these
  extensions is completely unacceptable."
- **Proxy AVPs beside them at the LNS.** rfc3437 sec 2: "If Proxy
  AVPs are received, the LNS may choose to accept these parameters,
  or renegotiate LCP with the options suggested by the AVPs defined
  in this document."
- **Forcing LCP at the LNS.** rfc3437 sec 2: "If the LAC wishes to
  force negotiation of LCP by the LNS, it should simply omit all
  Proxy AVPs during call initialization."
- **What the LNS does with the suggested values.** rfc3437 sec 2.1:
  the MRU row of the table (its columns run together in the file)
  reads "LNS SHOULD begin LCP negotiation ... with this value.
  However, it MAY reduce MRU if necessary." Sec 2.2: "LNS may accept
  reduction MRU as requested." and "LNS may accept PFC." and "LNS may
  accept ACFC."

### rfc3308

- **Implementing and enabling either DS AVP.** rfc3308 sec 5:
  "Implementations MAY choose to implement either or both DS AVPs,
  and operations MAY choose to enable diffserv on either or both
  types of connections."
- **Continuing without the peer's support.** rfc3308 sec 3: "if the
  tunnel initiator wants to continue tunnel establishment it sends an
  SCCCN. Otherwise, it sends a StopCCN to the tunnel terminator to
  end the connection." Sec 4: "if the session initiator is willing to
  omit employing SDS AVP it continues session establishment as
  defined in [RFC 2661]. Otherwise, it sends a CDN".
- **Refusing a PHB code as session terminator.** rfc3308 sec 4: "the
  session terminator MUST do one of the following: 1) Send a CDN
  message containing the Result Code 12 that indicates SDS AVP value
  (48) as the reason for sending the CDN. 2) Send an Incoming-Call-
  Reply (ICRP) or Outgoing-Call-Reply (OCRP) message containing an
  SDS AVP indicating the PHB code the terminator is willing to use
  for the session."
- **The identifier the PHB policy is looked up by.** rfc3308 sec 4:
  "the session initiator MAY use the identifier or a combination of
  identifiers embedded in AVPs such as Proxy Authen Name AVP, Calling
  Number AVP, Called Number AVP, and Sub-Address AVP." and "The
  designated DS identifier(s) used for looking up the PHB code SHOULD
  be configurable."
- **PHB to DSCP mapping.** rfc3308 sec 7: "The requirements or rules
  of each service and DSCP mapping are set through administrative
  policy mechanisms which are outside the scope of this document."

### rfc5515

- **Using the Access Line AVPs at all.** rfc5515 sec 1: "The L2TP
  AVPs defined in this document MAY be used with either an L2TPv2
  [RFC2661] or L2TPv3 [RFC3931] implementation."
- **Waiting for access line information.** rfc5515 sec 3: "as default
  behavior the LAC SHOULD establish the L2TP session without waiting
  for the Access Line information." and "The LAC MAY, as local
  policy, wait for the Access Line information from one or more of
  the methods before forwarding the information in the Access Line
  L2TP AVPs to the LNS."
- **Which AVPs are sent.** rfc5515 sec 3: "The LAC MUST be able to
  limit and/or filter which AVPs, if any, are sent to the LNS."
- **Which source wins.** rfc5515 sec 3: "Local policy SHOULD
  determine which source(s) the LAC will accept. The LAC SHOULD
  default to accepting ANCP-sourced parameters."
- **Their M bit.** rfc5515 sec 5: "The M bit for all the AVPs defined
  in this document SHOULD be set to 0 to allow for backwards
  compatibility with LNSs that do not support the Access Line
  Information AVP extensions hereby defined. However, if it is
  desired to prevent the establishment of the L2TP session if the
  peer LNS does not support the Access Line Information AVP
  extensions, the M bit MAY be set to 1."
- **Hiding them.** rfc5515 sec 5: "All the AVPs defined in this
  document MAY be hidden (the H bit MAY be 0 or 1)."
- **Connect speed values and updates.** rfc5515 sec 4: "The values
  established in the Connect Speed Update AVP (as well as the values
  for the initial Tx/Rx Connect Speeds AVPs) are based on LAC local
  policy." and "connection speed updates MAY be sent from the LAC to
  the LNS" and "The CSUN message MAY be sent periodically to the LNS
  based on local policy and may include more than one Connect Speed
  Update AVP."
- **CSURQ from the LNS.** rfc5515 sec 4: "the LNS MAY issue a
  Connect-Speed-Update-Request (CSURQ) message". Sec 4.2: "It MAY be
  issued at any time during the life of the tunnel".

### rfc4951

- **Implementing failover, and for which channel.** rfc4951 sec 3.1:
  "The Failover Capability AVP, defined in Section 5.1, allows an
  endpoint to specify if it is control and/or data channel failover
  capable and the time allowed for the recovery for the tunnel." Sec
  6: "An L2TP endpoint MAY expose the following configuration
  parameters to be specified for control connections: Control Channel
  Failover Capability ... Data Channel Failover Capability ...
  Recovery Time".
- **Which tunnels are recovered.** rfc4951 sec 3.2: "The selection of
  the tunnels to be recovered is implementation specific."
- **Failure detection.** rfc4951 sec 2: "This document assumes that
  the actual detection of a failure in the backup endpoint is done in
  an implementation-specific way."
- **Suggested Control Sequence AVP.** rfc4951 sec 3.2.1: "If the
  remote endpoint accepts the SCCRQ, it SHOULD include the Suggested
  Control Sequence AVP". Sec 3.2.2: "If the remote endpoint opted to
  not send the SCS AVP then it MUST reset the Ns and Nr values to
  zero."
- **Recovery tunnel teardown.** rfc4951 sec 3.2.2: "Either endpoint
  can tear down the recovery tunnel after the control channel reset
  procedure is complete."
- **The n of the data channel reset.** rfc4951 sec 3.2.3: "The value
  of 'n' SHOULD be configurable."
- **Which sessions are queried.** rfc4951 sec 3.3: "Both endpoints
  MAY identify the sessions that might have been in inconsistent
  states, perhaps based on data channel inactivity." and "These
  messages are used when one endpoint determines or suspects in an
  implementation specific manner that its session state could be
  inconsistent with that of its peer's."
- **FSQ and FSR batching.** rfc4951 sec 3.3: "An endpoint MAY send
  another FSQ message before getting a response for its previous
  FSQs." and "An endpoint could respond to multiple FSQs using one
  FSR message, or it could respond one FSQ with multiple FSRs."
- **Session ID reuse after a failover.** rfc4951 sec 3.3: "Use of a
  least recently used Session ID for the new sessions could help
  reduce this symptom during failover."
- **Who may recover a tunnel.** rfc4951 sec 8: "an endpoint may be
  configured with the possible set of recovery endpoints that could
  recover a tunnel, and use of Suggested Control Sequence AVP when
  recovering a tunnel."

### rfc2868, rfc2867, rfc2809

- **Honouring Tunnel-Assignment-ID.** rfc2868 sec 3.7: "The tunnel
  initiator receiving this attribute MAY choose to ignore it and
  assign the session to an arbitrary multiplexed or non-multiplexed
  tunnel between the desired endpoints." and "any semantic given to a
  particular ID string is a matter left to local configuration in the
  tunnel initiator."
- **Equal Tunnel-Preference values.** rfc2868 sec 3.8: "The values
  assigned to two or more instances of the Tunnel-Preference
  Attribute within a given Access-Accept packet MAY be identical. In
  this case, the tunnel initiator SHOULD use locally configured
  metrics to decide which set of attributes to use."
- **Tunnel attributes as hints in the Access-Request.** rfc2868 sec
  3.1: "It MAY be included in Access-Request, Access-Accept and
  Accounting-Request packets." Sec 3.2, 3.4, 3.8, 3.9, 3.10 allow the
  same for their attributes, "as a hint to the RADIUS server".
- **FQDN endpoints.** rfc2868 sec 3.3 and 3.4: "Conformant
  implementations MUST support the dotted-decimal format and SHOULD
  support the FQDN format for IP addresses."
- **Tunnel-Password padding.** rfc2868 sec 3.5: "It is recommended
  that zero octets (0x00) be used for padding."
- **Tunnel accounting records.** rfc2867 sec 3.1 to 3.6: each of
  Tunnel-Start, Tunnel-Stop, Tunnel-Reject, Tunnel-Link-Start,
  Tunnel-Link-Stop and Tunnel-Link-Reject "MAY be used".
- **Acct-Tunnel-Connection encoding.** rfc2867 sec 4.1: "to fully
  identify an L2TP tunnel connection, the L2TP Tunnel ID and Call ID
  might be encoded in this field. The exact encoding of this field is
  implementation dependent." Sec 2: "the Call-Serial-Number SHOULD be
  used in the Acct-Tunnel-Connection attribute."
- **Where the subscriber is authenticated.** rfc2809 sec 4:
  "RADIUS-based compulsory tunneling can support both single
  authentication, where the user is authenticated at the NAS or
  tunnel server, or dual authentication, where the user is
  authenticated at both the NAS and the tunnel server."
- **How the tunnel is selected.** rfc2809 sec 3.1: "static tunneling,
  where all users are automatically tunneled to a given endpoint, and
  realm-based tunneling, where the tunnel endpoint is determined from
  the realm portion of the userID. User-based tunneling as provided
  by integration of RADIUS and tunnel protocols".
- **LCP forwarding or renegotiation.** rfc2809 sec 4.1.1: "The NAS
  will typically employ LCP forwarding, although it is also possible
  for the tunnel server to renegotiate LCP." Sec 4.1.2.2: "the NAS
  MAY in its initial setup notification include a copy of the LCP
  CONFACKs sent in each direction which completed LCP negotiation.
  The tunnel server MAY then use this information to avoid an
  additional LCP negotiation."
- **Tunnel before LCP.** rfc2809 sec 4.1.2.2: "If timing permits, the
  NAS MAY bring up the tunnel prior to beginning LCP negotiation with
  the peer."
- **Authentication source at the tunnel server.** rfc2809 sec 4.2:
  "the tunnel server can access its own user database, or it MAY send
  a RADIUS Access-Request."
- **Accepting on the numbers.** rfc2809 sec 4.1.2.2: "the tunnel
  server MAY choose to reject or accept the call based on the Dialed
  Number and Dialing Number included in the L2TP Incoming-Call-
  Request packet sent by the NAS."

### rfc3193 and rfc3931

- **Responder port and address float.** rfc3193 sec 4.2: "The
  responder is not required to support the ability to float its IP
  address and port. However, the initiator MUST allow the responder
  to float its port and SHOULD allow the responder to choose a new IP
  address". Sec 4.2.4: "The responder MAY choose a new UDP source
  port to use for L2TP tunnel traffic."
- **MTU given to PPP.** rfc3193 sec 3.2: "If the MTU value of the
  ingress/egress interface for the tunnel is less than PPP's default
  MTU, it may replace the value being used. This value may also be
  used as the initial value proposed for the MRU in the LCP config
  req."
- **L2TPv3 on the same port.** rfc3931 sec 4.7.2: "If an
  implementation is capable of operating in L2TPv2 or L2TPv3 modes,
  it is possible to automatically detect whether a peer can support
  L2TPv2 or L2TPv3 and operate accordingly."
