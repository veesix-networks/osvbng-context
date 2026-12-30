# L2TPv2 LAC and LNS (work package 10; ADR 0069 to 0080)

Design for L2TP, written before any code (vbng #549, ADR 0024 step
4). Research: research/l2tp.md (L2TP-1 to L2TP-194 and the DC, LCP,
DS, AL, FO, RAD, SEC, V3, TR and U6 groups, 394 rows); the options
that note records and the twelve ADRs decide are not argued again
here. A row closes in its research note with the test the mapping
below names, never with this document. Until an implementation issue
lands, a package, file, node, message or test named here is the name
it will have, not one that exists.

The record this builds on is design/pppoe-and-radius.md (the PPP
layers, the frontend seam, accounting), design/cp-admission-pipeline.md
(the stages a session passes), design/up-contract.md (the entities),
design/qos.md (the owner worker, the handoff and the budget method)
and design/cp-takeover.md (what a new leader does first).

What L2TP is here, in one paragraph. A LAC session is a PPPoE
session the pipeline hands off after authentication: the l2tp
component finds or opens a tunnel to the LNS AAA named, runs the
call, and the UP bridges every PPP frame between the PPPoE session
and the L2TP session. An LNS session arrives inside a tunnel from
somebody's LAC, on a tunnel group that is an attachment circuit, and
is admitted, addressed and served like a PPPoE session. The CP runs
every control channel; a UP holds tunnels and sessions as entities
and never sees Ns or Nr. A tunnel belongs to one resilience group,
its address is the group's, and a switchover is invisible to the
peer.

## Settled for this document (Brandon, 2026-12-03, through the question tool)

Six choices the ADRs left open or stated two ways, each asked with
its facts before this document was written; every recommendation was
taken. The first four change an ADR's text and are ADR 0081.

1. **`max-retransmissions` counts retransmissions sent.** A message
   is sent once and retransmitted N times, and the tunnel is cleared
   when the interval after the Nth expires. With the defaults (1 s
   doubling, cap 16 s, 5) that is 47 s: 1, 2, 4, 8, 16 and 16. A
   count of 2 is 7 s, as ADR 0076 point 5 says. bngblaster, xl2tpd,
   Juniper and Nokia count the same way. This replaces "31 s"
   wherever an ADR uses it for our own cycle: a dead LNS at the
   default counts costs 47 s (ADR 0076 Context and Consequences),
   and the state kept after a StopCCN (ADR 0070 point 2, L2TP-117,
   L2TP-128) is 47 s at the defaults. The takeover bound of ADR 0070
   point 8 stays 31 s: it is the earliest a peer on rfc2661's
   recommended timers can give up (5.7, "the recommended time for a
   full retransmission cycle is 31 seconds"), and the bound must
   hold against that peer.
2. **A LAC follows the LNS's sequencing in the plugin.** rfc2661 5.4:
   a LAC that receives data without Ns "MUST stop sending" it and
   one that receives data with Ns "MUST begin" (L2TP-111, L2TP-112).
   The CP never sees data, so the CP cannot own this. On a bridged
   session bng_l2tp's input records whether the LNS's last data
   message carried Ns and the upstream bridge sends Ns while it is
   set. The `sends Ns` field ADR 0073 point 3 put on the
   PppoeSession's bridge leaves the revision: a LAC never sends
   Sequencing Required, so the CP has nothing to set there. The
   L2tpSession's flag stays the CP's: an LNS sends Ns when the LAC's
   ICCN carried Sequencing Required (L2TP-83, L2TP-109). Detail in
   "bng_l2tp".
3. **One Call Serial Number counter per CP.** rfc2661 4.4.4 wants
   numbers "progressively increasing ... likely to be unique for a
   significant period of time across all interconnected LNSs and
   LACs", and ADR 0074 point 10 sends the number as
   Acct-Tunnel-Connection, which with the two endpoints must name
   one call, as its decimal text. ADR 0076 allows several tunnels
   between the same endpoints, so a counter per tunnel collides. The
   l2tp component holds one counter, reserved from the journal's
   metadata a block at a time. This replaces "the Call Serial Number counter" in the
   tunnel record of ADR 0070 point 1. Detail in "The journal".
4. **A LAC circuit with authentication NONE is handed off with no
   proxy authentication.** osvbng-pppoe's NONE exists "for wholesale
   circuits where an LNS authenticates". A session admitted with no
   credentials is handed off like any other; its ICCN carries proxy
   LCP by `send-proxy-lcp` and no proxy authentication AVP whatever
   `send-proxy-authentication` says (rfc2809 4.1.2.3, L2TP-RAD-44:
   with authentication at the tunnel server only, forwarding "MUST
   NOT be employed"), and there is no held reply to send. ADR 0075
   point 10's "every authenticated session" reads "every admitted
   session".
5. **The budget is deltas over bng_pppoe's rows of the same run.**
   The table is in "The measurement".
6. **A Tunnel-Link record is the session's record with the tunnel
   attributes.** Tunnel-Link-Start and Tunnel-Link-Stop carry the
   session's own accounting attribute list, the tunnel attributes of
   ADR 0074 point 10 and their Acct-Status-Type, and are sent beside
   the session's Start and Stop to the same group. NAS-Port and
   Acct-Multi-Session-Id (rfc2867 3.4 and 3.5, SHOULD) are not sent,
   as in every other record the RADIUS client builds, and are
   recorded as gaps of the client in research/radius.md, reopened by
   an operator whose billing reads them.

## Readings this document makes

Places where a ledger row, an option table and an ADR say different
things, or where a row needed a rule nobody had written. Each is
decided here from the text cited, so the mapping has one answer.
The four that go past the letter of a text (1, 2, 17 and 19), the
code tables and the lab's limits were put to Brandon on 2026-12-03
after the document was drafted, through the question tool, and
stand as written.

1. **A session message in an improper sequence ends the session, not
   the tunnel.** rfc2661 7.1 (L2TP-150) clears the control
   connection on an invalid message and gives a tunnel-level example
   (an SCCCN in reply to an SCCRQ). The call state tables of 7.4.1
   and 7.4.2 (L2TP-170 to L2TP-177) end the call on an unexpected
   ICRQ, ICRP or ICCN, most rows with a CDN and three by cleaning up
   alone. The specific table wins: a tunnel-level message out of
   sequence clears the tunnel with a StopCCN, a call-level one ends
   that call. We send the CDN in every such row, the three silent
   ones included: it tells a peer that holds state we do not, which
   ADR 0070 point 7 already decided for a session a restore lost. A
   CDN itself is never answered (reading 18).
2. **An SCCRQ the UP's filter refuses gets no StopCCN.** ADR 0080
   point 1 drops and counts a tunnel id zero message whose
   destination is not a tunnel group's address or whose source is
   outside its peers. 7.2.1's "SCCRQ not acceptable, send StopCCN"
   (L2TP-156) is met for every SCCRQ that reaches the CP and fails a
   CP-side test (the Host Name the group requires, a limit, the
   Protocol Version, tunnel authentication). An SCCRQ from an
   address nobody configured is not answered at all: answering it is
   the reflection ADR 0080 exists to stop, and TR-459 4.5.24 has the
   UP "only accept particular tunnels". The same holds for an SCCRP
   or SCCCN whose tunnel id finds no tunnel: 7.2.1's idle row sends
   a StopCCN, and the UP drops it. A member that lacks a capability
   never holds the tunnel group, so its SCCRQs are dropped the same
   way.
3. **Tunnel id zero is not only the first SCCRQ.** ADR 0080 point 1
   calls the first SCCRQ "the only control message whose header
   carries tunnel id zero". A StopCCN from a peer that gives up
   before it has our Assigned Tunnel ID also carries zero (L2TP-59,
   L2TP-60). The filter tests the id, the destination and the
   source, not the message type, so that StopCCN is redirected by
   the same rule and the CP matches it to its tunnel by the peer's
   address and port and the Assigned Tunnel ID AVP inside.
4. **The tunnel key is ADR 0076 point 3's.** D1, the note's option
   row and ADR 0069 point 1 give a shorter key (LNS, group,
   Assignment-ID). The later ADR's is the key: network instance, LNS
   address, resilience group, Tunnel-Assignment-ID when named,
   tunnel profile, client name; a second tunnel of the same key when
   the first is full (point 4).
5. **The connect speeds come from the PPPoE tag or the profile.** The
   note's option row names RADIUS as a second source; ADR 0078 point
   3 names the tag and the profile leaves, and its Context says line
   rates feed nothing else. No RADIUS attribute sets a connect speed.
6. **The LNS does not send Tunnel-Private-Group-ID, Tunnel-Preference
   or Tunnel-Server-Auth-ID in an Access-Request.** ADR 0074 point
   9's list is the list (L2TP-RAD-2, L2TP-RAD-19, the note's row on
   the Private Group ID). A Private Group ID AVP an LNS receives is
   kept on the session's evidence and sent in its accounting records
   "when held" (point 10).
7. **The Tag of a tunnel attribute we send is zero.** rfc2868 3.1:
   a Tag that is unused "MUST be zero". Our Access-Request and
   accounting records carry one tunnel, so every tagged attribute is
   sent with Tag 0x00 and Tunnel-Password is never sent (L2TP-RAD-3,
   6, 8, 31).
8. **The tunnel secret is per peer.** The note's "a profile secret"
   is ADR 0075 point 7's tunnel set entry (LAC), tunnel group peer
   entry (LNS) or Tunnel-Password.
9. **There is no PHB to DSCP map.** ADR 0078 point 7 and point 10;
   the note's row saying the map "is the operator's" is stale.
10. **PFC is rejected at an LNS, and a compressed protocol field is
    still received.** ADR 0072 point 3 rejects PFC in LCP. The
    receive rule of ADR 0079 point 4 accepts the compressed form per
    packet anyway (rfc1662 3.2), so a peer that compresses without
    agreement is not black-holed. rfc3437's Allow Options cannot
    widen the profile: "within its own profile" (ADR 0077 point 10).
11. **Hiding covers the proxy authentication AVPs or nothing.** The
    tunnel profile's `avp-hiding` leaf has two values,
    PROXY_AUTHENTICATION (the default of ADR 0075 point 3) and NONE.
    No other AVP is hidden on transmit, the Access Line AVPs
    included (L2TP-AL-13); a value that hides more joins when an
    operator names the AVP. Every hidden AVP is unhidden on receive
    when the tunnel has a secret.
12. **An LNS needs the echo offload.** TR-459's "confirm" of the
    offload (L2TP-TR-8) is the `lcp_echo_offload` capability the
    pppoe frontend already requires at the PADI. A tunnel group
    whose member lacks it is refused by name with the L2TP
    transport, not discovered per call.
13. **A peer's rfc4951 AVPs fall under the general rules.** The
    Failover Capability AVP has M clear and is ignored; a Tunnel
    Recovery AVP has M set, so an SCCRQ that carries it is answered
    with a StopCCN, result 2 and error 8 (L2TP-22, L2TP-FO rows);
    FSQ and FSR are unknown message types and follow L2TP-33.
14. **IP header compression is rejected at an LNS as at a PPPoE
    access.** rfc2661 8.1 (L2TP-189): VJ compression without
    sequencing or reliable delivery "SHOULD NOT be used". The PPP
    engine rejects IP-Compression-Protocol for every transport
    (ipcp.go today), which is not a per-transport input.
15. **The offloaded echo sets the Priority bit.** The note's option
    row sets P on the CP's PPP control frames and on offloaded
    echoes; ADR 0073 and 0080 speak of the CP's frames only. The
    plugin sets P on the LCP echoes it generates for an LNS session
    (rfc2661 3.1, L2TP-10).
16. **Rows the ADRs moved without moving their status.** L2TP-RAD-23,
    24, 25 and 28 (Tunnel-Start, Tunnel-Stop, Tunnel-Reject,
    Tunnel-Link-Reject) are deferred by ADR 0074 point 11, L2TP-AL-4
    (ANCP-sourced parameters) and L2TP-DS-8 (a session PHB per
    subscriber) are recorded gaps of ADR 0078, L2TP-AL-12's CSURQ is
    not sent (ADR 0078 point 4), L2TP-RAD-30's Packets-Lost is not
    sent (ADR 0074 point 10), and L2TP-TR-17 is open with vbng #547
    as its reason. The note's ledger still reads "open" for the
    first six; the PR that lands this document sets their status and
    reason, and the mapping below already has them.
17. **rfc2809's LCP rule is set aside for TR-459's order.** rfc2809
    4.1.2.2 (L2TP-RAD-33, L2TP-RAD-41) says a NAS "SHOULD NOT send an
    LCP CONFACK completing LCP negotiation" when the tunnel server
    may renegotiate. The LAC here completes LCP and authenticates
    first, because that is how the LNS is found (rfc2661 6.6's second
    alternative; TR-459 4.5.22 step 9). The SHOULD NOT is set aside
    for that reason, and the proxy LCP AVPs are what let the LNS
    skip its own round. Telephone-number based authentication
    (L2TP-RAD-36, 37) does not exist here: there is no dialed number
    behind a PPPoE access.

18. **A CDN is never answered with a CDN.** rfc2809 section 5
    (L2TP-RAD-46, L2TP-RAD-47) has each end "respond with a CDN" to
    the other's Call-Clear-Request, PPTP's word; the note reads it
    as "a CDN". In rfc2661 the CDN is the clear and is acknowledged
    by the channel. What the rows require is the disconnection: an
    LNS that receives a CDN ends the PPP session, a LAC that
    receives one ends the PPPoE session with a PADT, and each sends
    the CDN when the end starts on its own side.
19. **A refused call tries the next LNS before the subscriber is
    terminated.** rfc2809 4.1.2.2 (L2TP-RAD-40): on an error reply
    to the ICRQ the NAS "MUST send an LCP-Terminate". ADR 0076
    points 1 and 6 move that session to the next candidate first,
    which is what rfc2868's Tunnel-Preference and rfc2661's error 7
    ("try another") exist for. The Terminate-Request is sent when
    the set is exhausted (point 10), so the MUST is met at the end
    of the set, not at its first refusal.
20. **Only control resets the Hello timer.** L2TP-115 and L2TP-139
    let data count as liveness; ADR 0070 point 4 does not use it. A
    Hello sent on a tunnel that is carrying data is allowed by the
    rows and is what bngblaster and xl2tpd do.
21. **A control header that breaks 3.1's rules is discarded.** A
    T=1 message with L or S clear or with O or P set, or whose
    Length does not match, is a malformed header: discarded and
    counted by `header.go`, never answered (L2TP-6, 8, 9, 12,
    L2TP-151). The plugin drops what is too short to hold a header
    and a Ver other than 2 before the CP sees it.
22. **Values the peer may not send.** A Receive Window Size of 0
    (L2TP-130), a Protocol Version other than 1.0, and an AVP whose
    length is wrong for its type make the message invalid: a tunnel
    message ends the tunnel and a call message the call, with the
    codes of the table below.
23. **WEN and SLI.** We send no WEN (no asynchronous access). A WEN
    an LNS receives is acknowledged, counted and applied to nothing
    (L2TP-93, L2TP-148). An SLI a LAC receives is acknowledged; its
    ACCM is applied to nothing, a PPPoE access having no ACCM, and
    rfc3437's two AVPs are recorded on the session (L2TP-94,
    L2TP-149, L2TP-LCP-5). The SLI our LNS sends by ADR 0077 point
    10 carries the ACCM AVP 6.14 requires, with the send and receive
    ACCM of the LCP it ran: the engine negotiates none on any
    transport, so both are the default 0xFFFFFFFF.
24. **What an LNS does with the ICRQ's and ICCN's descriptive AVPs.**
    Calling Number, Called Number and Sub-Address are kept on the
    session's evidence and shown in state; no call is refused by
    them (L2TP-RAD-35, a MAY not taken) and no RADIUS attribute is
    made of them until an operator names one. Physical Channel ID
    is ignored (4.4.4: "for logging purposes only"). Bearer Type and
    Framing Type suggest nothing to our LCP, so rfc3437's AVPs have
    nothing to override (L2TP-LCP-1).
25. **Framing.** We advertise both framing bits and ask for sync in
    the ICCN (the note's option rows). An LNS whose SCCRP does not
    advertise sync cannot be sent our calls (L2TP-46): the session
    moves to the next candidate as after a refused call, and the
    tunnel is left to its idle rule.
26. **Firmware Revision** is the build's major version times 256
    plus its minor, 0 for a build with no version (L2TP-54, "a
    vendor specific format").
27. **The disconnect cause's text.** We send no Message: code 16 may
    not hint at what was wrong (L2TP-DC-14) and no other code needs
    words. A received Message is logged and shown in
    `disconnect-cause-text` after it is checked to be UTF-8
    (L2TP-DC-4).
28. **The terminator's PHB policy is its tunnel profile.** rfc3308
    section 3 (L2TP-DS-3) has the terminator consult local policy by
    the SCCRQ's Host Name. The peer entry a tunnel group matched,
    with the Host Name it requires, is what selects the circuit and
    so the tunnel profile whose `control-dscp` answers.
29. **An access line string outside the AVP's bounds is not sent.**
    rfc5515 5.1 and 5.2 bound the circuit and remote id AVPs to more
    than 1 and at most 63 octets and forbid the LAC to change the
    string (L2TP-AL-15, L2TP-AL-16). A value from the tag outside
    the bounds is counted and its AVP left out.
30. **Which line values become AVPs.** Each sub-option of the tag
    that rfc5515 section 5 defines an AVP for is sent as that AVP,
    the Access Line Type (5.18) and IWF-Session (5.19) included when
    the tag held them (L2TP-AL-20, L2TP-AL-21); a sub-option with no
    AVP there is kept as evidence and not sent.
31. **ADOPT with nothing acceptable renegotiates.** ADR 0077 point 7
    governs; its Consequences sentence that such an LNS "refuses" is
    the refusal to adopt. No LNS of ours has renegotiation disabled,
    so rfc3145's code 2 is never sent.
32. **Wire order and the contract.** Every L2TP field is in network
    order (L2TP-3). session.proto's comment "IDs host byte order, as
    v0" spoke of v0's binapi and leaves with the revision: the
    contract's ids are protobuf integers and the plugin writes them
    in network order.

Two cross-references in the ADRs are wrong and are read as follows:
ADR 0079 point 7's "a measured row (point 15)" is point 16, and ADR
0080 point 6's "(ADR 0071 point 6)" for the `CpFrame` target is ADR
0073 point 6.

## The pieces

| Piece | Where | What it holds |
| --- | --- | --- |
| The PPP engine | `internal/cp/ppp` (new, ADR 0072) | The rfc1661 automaton, LCP, PAP and CHAP, IPCP, IPv6CP, the echo handling, their option codecs, the link record a LAC forwards and an LNS adopts, the `ppp-config` and `ppp-ipv6` YANG groupings. Knows no transport |
| The l2tp component | `internal/cp/l2tp` (new, ADR 0071) | The header and AVP codec, hiding, tunnel authentication, the reliable channel, the tunnel and call state tables, the tunnel record, LNS selection and the dead list, the handoff provider (LAC), the frontend (LNS), the extension AVPs, osvbng-l2tp with its verifiers, state and actions |
| The handoff | `internal/cp/pipeline` (`handoff.go`, new) | The tunnel set on `AuthResult`, the handoff interface with providers by tunnel type, a Commit that installs with no addressing, the entity-addressed inject. Names no protocol |
| The pppoe frontend | `internal/cp/pppoe` | Discovery, the PPPoE header, rfc2516's policy, the session entity; gains the handoff branch, the held authentication reply, the bridge member on its entity and the whole TR-101 line set |
| The tunnel attributes | `internal/cp/aaa/radius` (`tunnel.go`, new) | The rfc2868 decoder with tags and Tunnel-Password, the usable test, the Reject rule, the tunnel attributes of the Access-Request and the accounting records, `tunnel-link-records` |
| The group's local address | `internal/cp/access`, osvbng-access | `local-addresses` on the resilience group, its two verifier rules, `SrgLocalAddress` on the Srg entity |
| The contract | `api/proto/osvbng/up/v1`, `api/proto/osvbng/cpri/v1` | Revision v0.15, one PR: see "The contract" |
| The journal | `api/proto/osvbng/journal/v1` | `KIND_L2TP_TUNNEL` with `L2tpTunnelRecord`, the `L2tpEvidence` arm of the session context, the line fields of `PppoeEvidence` |
| The driver | `internal/dataplane/vpp` (`l2tp.go`, new) | The tunnel and session upserts, the bridge member, the arrival and target resolution by handle, the group gate by entity, the capability bits, the counters |
| bng_l2tp | osvbng-vpp `plugins/bng_l2tp` (new, ADR 0079, ADR 0080) | The input on UDP 1701, the tables, decap, encap, both ends of the LAC bridge's arcs, the control filter and its buckets |
| bng_pppoe, bng_punt, bng_srg | osvbng-vpp | The bridge member of a session with one arc out and one node in; the L2TP node removed, a handle in the descriptor and one egress arc; the owned local address and its host route |

### `internal/cp/ppp`

The files move from `internal/cp/pppoe` with their tests and their
names (ADR 0072 point 5): `automaton.go`, `lcp.go`, `auth.go`,
`ipcp.go`, `ipv6cp.go`, and the PPP half of `codec.go` as `codec.go`
(the control packet and option codecs; the PPPoE half stays). Two
files are new:

- `link.go`: `Link`, what a frontend holds for one PPP link, created
  with the per-transport inputs of ADR 0072 point 3 as a struct
  (`Inputs`: the MRU ceiling, the ACFC and PFC policy, the link MTU
  of ADR 0043, the proxy input and whether to adopt it) and the
  profile leaves (`Config`, rendered from the grouping). It takes
  frames that start at the protocol field (`Receive`) and emits them
  through a function the frontend gives it (`Send`), and it reports
  the layer events the frontends act on today (LCP up, authenticated,
  an NCP up or finished, the link finished with its reason).
- `record.go`: `Record`, the first Configure-Request received, the
  last sent and the last received as raw packets, and the
  authentication type, name, challenge, identifier and response (ADR
  0077 point 1). `Link.Record()` gives it back; `Inputs.Proxy` takes
  one in.

What is PPPoE's and stays behind, found by reading every place the
PPP files touch the session type today: the PPPoE session id and the
client MAC on every send, the `BuildSession` call, the 1492 cap and
`max-payload` (they become the MRU ceiling input), the ban on ACFC
and PFC (the policy input), the PADT of the terminate sequence (the
frontend's Ending), and `fill`, the journal arm. `randomMagic` and
`randomBytes` move with the engine.

The groupings: `ppp-config` holds `authentication`, `echo-interval`,
`echo-misses`, `restart-timer`, `max-configure`, `max-terminate` and
`max-failure` with their present names, types and defaults;
`ppp-ipv6` holds the `ipv6` container of the pppoe profile as it is.
osvbng-pppoe's `profile-config` uses both, so `yangtree -model
osvbng-pppoe` prints the same tree before and after, which is the
refactor's schema test. They live in a module of the ppp package
with no data nodes of its own (`osvbng-ppp`).

As built (vbng #554, ADR 0082), where the lines above were too
short:

- The frontend's side of a link is one interface, `ppp.Host`, not a
  send function and a set of callbacks: `Send`, `Count` and `Drop`,
  `Authenticate` (the Authenticate stage), `Network` (the frontend
  asks the Address stage and calls `OpenIPCP` and `OpenIPv6CP`),
  `InstallIPv4` and `InstallIPv6` (before our Configure-Ack),
  `IPCPFinished`, `IPv6Refused`, `IPv6CPDown`, `IPv6` (a datagram
  with IPv6CP Opened, the in-band DHCPv6), `PeerTerminated` and
  `Finished`. The pppoe session implements it. The counter and drop
  names are the engine's and the same for every frontend.
- `Link.Receive` does the whole dispatch by PPP protocol, the
  Protocol-Reject and the phase gates included; `Link.Tick` runs
  every timer; `Link.Close`, `CloseCause` and `Reason` carry an
  ending.
- `ppp.State` is the negotiated evidence a frontend keeps on its
  record (both MRUs, both magics, the authentication protocol and
  outcome, both interface identifiers); `Link.State()` gives it and
  `ppp.Restore` makes an Opened link from it, which is the pppoe
  frontend's rebuild.
- `Inputs` holds `MRUCeiling`, `Name` (the CHAP Name) and the
  unread `Proxy` and `Adopt`; `Record` is the type alone. The ACFC
  policy and the link MTU join with their readers (ADR 0082 point
  4).
- `ppp.Leaves` is the grouping as JSON decodes it, embedded by a
  frontend in its own profile struct; `Leaves.Config()` renders it.
  `ppp.Registration()` registers the module; the PPP_AUTHENTICATION
  identities are the module's, and `max-payload` moved ahead of
  `authentication` in the pppoe profile (ADR 0082 points 1 and 3).
- `ppp.TerminateRequest` and `ppp.IsTerminateAck` are for the
  goodbye of a session a frontend holds no link for.
- The tests that need no frontend moved with the code and run on a
  recording host; the ones that need discovery, the pipeline or the
  install stay in `internal/cp/pppoe` under their names, with the
  peer's side of the wire built in the test (`pppwire_test.go`). A
  test that proved both keeps its name in both packages, so no
  ledger row of research/pppoe.md changes its evidence.
  `internal/arch` refuses the engine importing a frontend.

As built (vbng #561, ADR 0087), what the first link inside a tunnel
needed of the engine. No exported signature changed but `Inputs`,
and `internal/cp/pppoe` needed no edit:

- **`Inputs.ReceivesCompressed`** is the ACFC policy of ADR 0082
  point 4, as one field: this transport takes rfc1662 3.2's
  compressed forms per packet (ADR 0079 point 4). It has three
  readers. LCP acknowledges the peer's ACFC option and still rejects
  PFC. Our own Configure-Request carries ACFC after the Magic-Number
  (rfc1661 6.6, the option says what its sender can receive; ADR 0087
  point 9): a Configure-Reject that names it leaves it out of every
  later request of the link, and a Configure-Nak changes nothing, a
  boolean option having no value to modify. `Receive` reads a frame
  whose first octet is odd as a one octet Protocol field, whatever
  LCP agreed (reading 10). Nothing the engine sends is compressed.
  With the input false, PPPoE's, the request, the answers and the
  receive rule are byte for byte what they were.
  `TestOurRequestCarriesAcfcWhereCompressedFramesAreReceived`,
  `TestAcfcIsAcknowledgedAndPfcRejectedWhereCompressedFramesAreReceived`,
  `TestARejectedAcfcIsLeftOutOfTheNextRequest`,
  `TestANakOfAcfcRepeatsTheRequestUnchanged`,
  `TestAOneOctetProtocolFieldIsReceivedWhateverWasNegotiated`,
  `TestAPppoeLinksRequestCarriesNoAcfc`.
- **Adoption** (ADR 0077 points 6 to 8). `Inputs.Proxy` is read,
  `Inputs.Adopt` is now `AdoptLCP`, and `AdoptAuthentication` and
  `Link.Adopted()` are new. `Open` adopts LCP, and sends no LCP
  packet, when the record's Last Sent and Last Received
  Configure-Requests are both well formed and the profile would have
  agreed them. The readings of point 7 the code makes: the Last Sent
  request holds nothing but MRU, Authentication-Protocol,
  Magic-Number and, on a link that receives compressed frames, ACFC;
  a left-out MRU counts as 1500 and must lie within the ceiling; both
  requests carry a Magic-Number that is not zero and the two differ;
  the authentication is one the profile allows, and CHAP is MD5
  alone; the Last Received request is one this link would
  Configure-Ack as it stands. PAP agreed with no authentication to
  adopt renegotiates LCP. A record whose authentication protocol is
  not the one its LCP agreed has its LCP adopted and its
  authentication run again, with a fresh CHAP Challenge. Adopted
  authentication goes to `Host.Authenticate` from inside `Open` with
  no packet exchanged; a refusal closes the link with one
  Terminate-Request, the cause and reason of a refused exchange, and
  no second attempt. Authentication ADOPT without LCP ADOPT
  negotiates both: the engine does not refuse the pair, the
  `l2tp-profile` verifier does. `Adopted()` reports what `Open` did,
  and under authentication NONE its second value is false.
  `TestAdoptTakesLcpFromTheLastSentAndLastReceived`,
  `TestLcpIsAdoptedOnlyWhenBothLastRequestsSatisfyTheProfile`,
  `TestAdoptTakesALastSentRequestWithOrWithoutAcfc`,
  `TestAdoptedAuthenticationGoesToTheHostWithNoPacketExchanged`,
  `TestAdoptedLcpAuthenticatesItselfWithAFreshChallengeAndPapRenegotiates`,
  `TestRefusedAdoptedAuthenticationEndsTheLinkWithNoSecondAttempt`.
- **IPv6CP with no MAC** (ADR 0087 point 5). `IPv6.PeerMAC` may be
  nil. The identifier suggested to a peer whose own is zero or equal
  to ours is the Accept's Framed-Interface-Id, else the EUI-64 of the
  MAC, else eight random octets with the u bit zero, never zero and
  new at every open (rfc5072 4.1).
  `TestAPeerWithNoMacIsSuggestedARandomIdentifierWithTheUBitZero`.
- **No link MTU input.** The engine has no reader for one. The link
  MTU of ADR 0043 stays the frontend's `LinkMTU`, read from the
  record's peer MRU.
- **`State` and `Restore` are unchanged.** An adopted link's state
  is what a negotiated one's is, so a rebuild after a restart does
  not know the difference.

### `internal/cp/l2tp`

| File | Holds | Spec |
| --- | --- | --- |
| `header.go` | The control header: build and parse by the bits, T, L, S, Ver, the Length check | rfc2661 3.1 |
| `avp.go` | The AVP framing (M, H, reserved bits, Length, Vendor ID, Type), one encoder and decoder per AVP of 4.4 with its M value and its lengths, the Message Type first rule, the unknown AVP and unknown message rules | rfc2661 4.1, 4.2, 4.4, 6 |
| `hide.go` | Hiding and unhiding with the Random Vector | rfc2661 4.3 |
| `auth.go` | The Challenge and Challenge Response, the CHAP ID per message type, what a secret present or absent means | rfc2661 4.2, 5.1.1 |
| `channel.go` | Ns and Nr, the transmit queue, retransmission with the backoff and the two counts, the ZLB, duplicates and out of order messages, the receive window, slow start and congestion avoidance | rfc2661 5.8, Appendix A |
| `tunnel.go` | The control connection state table, the tie breaker, Hello, the StopCCN retention, the one goroutine a tunnel is | rfc2661 5.1, 5.5, 5.7, 7.2.1 |
| `call.go` | The incoming call tables for both roles, the OCRQ refusal, WEN and SLI, the allocation and quarantine of tunnel and session ids, the Call Serial Number | rfc2661 5.2, 5.6, 7.4.1, 7.4.2, 9.1 |
| `result.go` | The result and error code table, the rfc3145 table | rfc2661 4.4.2; rfc3145 |
| `record.go` | The tunnel record, what is written before what, the restore and the one forward resynchronisation | ADR 0070 |
| `select.go` | The order of a tunnel set, the tunnel key, the limits, the dead list | ADR 0076 |
| `lac.go` | The handoff provider: open, established, ended, release; the ICRQ and ICCN a LAC builds, proxy AVPs, the access line AVPs, the answer to a CSURQ, the connect speeds, the number formats | ADR 0071, 0077, 0078 |
| `lns.go` | The pipeline Frontend for the L2TP access protocol: the SCCRQ's acceptance, the call, the PPP link over `PROTOCOL_PPP`, ADOPT and RENEGOTIATE, the access line evidence and a CSUN, Entity, Ending, LinkMTU | ADR 0071, 0077 |
| `lcpopts.go` | LCP Want Options and Allow Options, the Set-Link-Info both ways | rfc3437 |
| `diffserv.go` | The two DS AVPs, the rfc3140 code of a codepoint, the terminator's and the initiator's rules | rfc3308, rfc3140 |
| `entity.go` | The L2tpTunnel and L2tpSession builders, placement of a tunnel on every member of its group, the capability refusals | ADR 0069, 0073 |
| `module.go`, `yang/osvbng-l2tp.yang` | The module, `Registration()`, the verifiers, the classifier | ADR 0075 |
| `delivery.go` | The view of the running tree the component reads: profiles, sets, tunnel groups, LAC bindings | ADR 0075 |
| `state.go`, `actions.go` | The state lists and counters, the tunnel's `clear` action | ADR 0075 point 13 |
| `component.go` | The component: start, stop, the dispatch of `PROTOCOL_L2TP` frames to tunnels, the restore | ADR 0016, 0071 |

One goroutine per tunnel owns its channel, its calls and its record
(ADR 0070 point 3). The component's dispatcher finds the tunnel of a
redirected control message by the entity the arrival names, or for a
tunnel id zero arrival by the circuit, the peer's address and port
and the Assigned Tunnel ID inside, and puts the message on that
tunnel's queue. Nothing else touches a tunnel's state: the handoff
provider, the frontend's frames, the timers and the `clear` action
all arrive as items on the same queue.

The component imports `ppp`, `pipeline`, `contract` and `config`,
never `pppoe`; `pppoe` never imports `l2tp` (ADR 0071 Consequences).
internal/arch gains both as forbidden imports beside its refusal of
"l2tp" and "proxy" in the core.

As built (vbng #560, ADR 0084), where the lines above could not be
built as written and what is left with its issue:

- **The files.** Every file of the table but `lns.go` (vbng #561),
  `lcpopts.go` and `diffserv.go` (vbng #563). `call.go` holds the
  LAC's table of 7.4.1 and the OCRQ refusal; the LNS's table of
  7.4.2 joins with `lns.go`. `tunnel.go` holds the rows a tunnel we
  originated can reach; the receiver's rows C2, C3 and C10 to C12
  join with vbng #561, each place marked by a comment. `result.go`
  holds rfc2661's table; the rfc3145 table is vbng #563's. `lac.go`
  builds no access line AVP, answers no CSURQ and reads the connect
  speeds from the profile alone: the tag's rates, the access line
  AVPs, the DS AVPs and the rfc3437 AVPs are vbng #563's. The id
  allocator and the Call Serial Number counter are in `call.go`.
- **Tunnel control does not pass the pipeline.** The text had the
  component's dispatcher take `PROTOCOL_L2TP` frames and did not say
  from where. The pipeline routes a punt to a registered Frontend,
  and its punt workers pick a worker by six octets of the payload
  that are a client MAC for every other protocol and the Session
  ID, Ns and Nr for L2TP, so one tunnel's messages would be handled
  on several workers and out of order. The CPRi handler in
  cmd/osvbng-cp therefore asks `Component.HandleFrame` first: a
  `PROTOCOL_L2TP` frame goes onto its tunnel's queue on the CPRi
  stream's own goroutine, in arrival order, and every other frame
  goes to the punt workers as before. Tunnel control is never a
  subscriber's frame and never passes Admit (ADR 0071 point 1).
- **Two kinds of goroutine.** A tunnel is one goroutine over one
  unbounded queue, as written. The handoff provider is one more, the
  component's own (`Run`), over a queue of events: `Open` and
  `Release` from the pipeline and everything a tunnel reports (a
  call established, failed or ended, a tunnel ended or deleted). It
  alone holds the sessions, the tunnels of a key and the selector,
  and it alone calls `Established`, `Ended` and the core's
  terminate. A tunnel never calls the pipeline and the pipeline
  never waits on a tunnel. The dispatch, the state tree and the
  `clear` action read the tunnels by entity id and the dead list
  under one mutex; a tunnel's own state is read from a snapshot it
  stores after every item, so no reader waits on a tunnel.
- **A call's key on a tunnel is the subscriber key and a number
  used once.** Without it a tunnel's late word about a call that is
  over could be taken for the same subscriber's next session.
- **The dispatch.** A held tunnel's arrival is matched by the
  entity id alone: the UP checked the source address. A tunnel id
  zero arrival is matched by the circuit, the peer's address, the
  port once the tunnel has learned one, and the Assigned Tunnel ID
  inside. A message that finds no tunnel is dropped and counted by
  reason, never answered. The tunnel id zero path, the collision of
  row C8 included, cannot be reached in production until a tunnel
  group's circuit is placed, which is vbng #561's: nothing renders
  an `L2tpTransport` yet.
- **Imports.** The component imports `ppp`, `pipeline` and
  `config` as written, and not `contract`: it builds its entity
  from the generated types and places it through the store the
  server gives it. It also imports `aaa` (the number formats are
  checked and expanded by the aaa component's own format code, so
  one variable means one thing in both), `netinst` (the default
  instance's name) and `dhcpv6` (the l2tp profile's ipv6 container
  is held to the hub groupings' timer and RA rules, as the pppoe
  profile's is). internal/arch refuses `l2tp` to the core and
  `TestPppoeAndL2tpNeverImportEachOther` holds the pair apart.
  `TestAPppoeSubscriberIsHandedOffToAnLns`, the real pppoe frontend
  against the real provider, lives in the l2tp package's tests,
  which the rule does not read.
- **Readings of the tunnel's rows** (ADR 0084 point 11). An
  Assigned Tunnel ID of 0 in an SCCRP is row S13, result 2 and
  error 3. The retention after any StopCCN is counted with
  `max-retransmissions`, so a StopCCN we sent is retransmitted for
  as long as the state is kept. A `clear` on a tunnel in
  wait-ctl-reply before the peer has answered ends its calls at
  once and the tunnel is removed after the retention: its StopCCN
  cannot leave behind an unacknowledged SCCRQ in a window of one. A
  received WEN is counted as the drop reason `wen-received`. A
  Set-Link-Info before its call is established is acknowledged and
  not handed over. The loser of a tie breaker is discarded silently
  and its waiting sessions move to the next candidate with no dead
  time; what becomes of the peer's SCCRQ is vbng #561's.
- **A write, an apply or a build that fails** (ADR 0084 point 4). A
  journal write that fails, an entity apply that fails, or a
  message of ours the codec refuses ends the tunnel at once with
  nothing sent: every established session ends with Lost Service,
  every call in its exchange is a failed candidate with no dead
  time, and the entity and the record are deleted.

As built (vbng #561, ADR 0087), the responder's half of the package
and the frontend:

- **The files.** `lns.go` exists: `LNS`, the pipeline Frontend of the
  access protocol "L2TP", registered for `PROTOCOL_PPP`.
  `Component.ServeLNS()` makes it and attaches it, and cmd/osvbng-cp
  registers it with the pipeline before the restore and runs its one
  second timer. It holds the PPP link of each call, ADOPT and
  RENEGOTIATE, the network phase, `Entity`, `Ending` and `LinkMTU`.
  The SCCRQ's acceptance and the call are not in it, whatever the
  table's row says: they are the tunnel side's, below. `tunnel.go`
  gained the receiver's rows C2, C3 and C10 to C12 with the state
  wait-ctl-conn, the tie breaker's other half, the responder's
  tunnel authentication, the stalled exchange and one idle rule for
  both roles. `call.go` gained the table of 7.4.2 with the state
  wait-connect, the ICRQ's and the ICCN's AVPs read into the call,
  and the subscriber key of a peer's call. `component.go` gained the
  seam to the frontend, the acceptance of an SCCRQ (the peer entry,
  the cap of ADR 0087 point 14, the tie breaker) and the restore of
  a peer's calls. `record.go` writes the circuit of a tunnel a peer
  opened and the state `WAIT_CTL_CONN`, and resumes or withdraws such
  a record. `entity.go` builds the L2tpSession the component applies
  at the ICCN and holds a tunnel group to its members' capabilities.
  `delivery.go` reads a tunnel group's peer entry by source address,
  the address IPCP gives as ours, each group's link-local and the
  l2tp profile's `ipv6` container. `state.go` shows a tunnel's
  `circuit`, `WAIT_CTL_CONN`, a subscriber's `sequencing` and the
  nine counters of "The tree". `lcpopts.go` and `diffserv.go` are
  still vbng #563's, with the access line evidence and the CSUN.
- **The seam between the tunnel side and the frontend** is one
  interface of three methods and one call back, all unexported:
  `established(call)` when a peer's ICCN was accepted and the
  L2tpSession is on every member, `ended(key, end)` when the far end
  ended an established call or its tunnel went under it, `resumed()`
  once after a restore handed over the calls it found, and
  `Component.endCall(key, cause, unheld)`, the Local Close request
  of row N9. `established` and `ended` run on the provider goroutine,
  one at a time, with no lock held; `endCall` only queues and is safe
  from a punt worker, a timer and the routine's `Ending`. A tunnel
  never calls the frontend and the frontend never touches a tunnel.
  A call in wait-connect is not the frontend's: nothing is reported
  when it fails or the LAC clears it. `ended` answers whether the
  pipeline held a session for the call, and when it did not the
  component deletes the L2tpSession it applied; every `ended` of a
  tunnel's calls is delivered before that tunnel's entity is
  deleted. With no frontend attached a tunnel still comes up and
  every ICRQ is refused (the code table, row S39).
  `TestTheFrontendIsToldOfAPeersCallsAndEndsThem`,
  `TestTheSessionIsPlacedBeforeTheCallIsReported`,
  `TestAnIcrqIsRefusedWhenNoFrontendServesTheGroup`.
- **The provider goroutine places every tunnel id zero message.**
  The CPRi stream's goroutine still puts a held tunnel's message
  straight onto its queue. A message with tunnel id zero goes to the
  provider goroutine, which alone holds the tunnels peers opened: it
  matches a duplicate to its tunnel by the instance, the peer's
  address and port and the Assigned Tunnel ID, and otherwise looks
  up the peer entry, applies the cap and the tie breaker, and makes
  the tunnel. The acceptance tests of step 1 run once there, so a
  refusal is a tunnel made only to send its StopCCN and live one
  retention.
- **The subscriber key of a peer's call** is the circuit, a slash,
  the tunnel's entity id, a dot and our session id, which is what
  the core makes of a punt whose `ac_id` is the circuit and whose
  client identity is the tunnel and the session (ADR 0087 point 2).
  The L2tpSession's entity id is the core's session id of that key,
  so the entity the pipeline builds at Commit replaces the
  component's in place.
- **Imports.** As the #560 list has them. The frontend reaches the
  pipeline through the core the component already holds;
  `TestPppoeAndL2tpNeverImportEachOther` still holds the pair apart.
- **Not passed to the frontend**, each vbng #563's: rfc3437's Want
  and Allow Options, rfc5515's Access Line AVPs, rfc3308's DS AVPs
  and the rfc3145 cause. Physical Channel ID, Bearer Type and Framing
  Type are read and kept nowhere (reading 24).

### The handoff (`internal/cp/pipeline`)

`AuthResult` gains `Tunnels []TunnelSet`, sorted by preference, an
absent preference last (ADR 0074 point 5). A `TunnelSet` is rfc2868
vocabulary: `Type`, `Medium`, `ServerEndpoint`, `ClientEndpoint`,
`Password`, `PrivateGroupID`, `AssignmentID`, `Preference`,
`ClientAuthID`, `ServerAuthID`. `Password` is never journaled and
never in state (ADR 0074 point 6).

```go
// HandoffProvider is one tunnel type's way of taking a session the
// pipeline hands off (ADR 0071 point 3). The pipeline calls Open
// after the session's entity is installed with no addressing; the
// provider answers through the Handoff it was given.
type HandoffProvider interface {
    TunnelType() uint32 // rfc2868 Tunnel-Type
    Open(h Handoff) error
    Release(key string, cause journalv1.TerminateCause)
}

// Handoff is what a provider is given and what it reports through.
type Handoff interface {
    Key() string
    Circuit() string
    ResilienceGroup() string
    Tunnels() []TunnelSet
    Link() any                    // the frontend's link record; ppp.Record for a PPP frontend
    Evidence() Evidence
    Established(member *upv1.Entity_Handoff) error
    Ended(cause journalv1.TerminateCause)
}
```

`Pipeline.RegisterHandoff(p HandoffProvider)` fills a map by tunnel
type. `FrameContext.HandOff(link any) error` is what a frontend calls
after Admit when the result carries tunnels: it refuses with the
Access-Reject path when no set has a provider or the circuit has no
LAC binding (L2TP-RAD-4), runs Commit with no addressing, no NAT and
no handoff member (L2TP-TR-24), and calls the provider's `Open`.
`Established` applies the session's entity again with the member the
provider built, a change in place, and tells the frontend through a
new optional interface, `HandedOff`, which is where the pppoe
frontend sends the held reply. `Ended` runs the one teardown routine
with the cause. A session that ends from the access side reaches
`Release` from that routine.

`Pipeline.InjectEntity(entityType, entityID, group string, protocol
cpriv1.Protocol, payload []byte) error` is the entity-addressed
inject (ADR 0071 point 6): it resolves the serving member of the
group (ADR 0067) and sends a `CpFrame` whose target is the tunnel or
session entity.

The seam test (`seam_test.go`) gains a frontend whose circuit is a
tunnel group and a frontend that hands off after Admit to a provider
registered under a tunnel type that is not 3, so nothing in it can
pass by naming L2TP.

As built (vbng #557), where the lines above could not be built as
written:

- `Established` takes no entity member. No `upv1.Entity_Handoff`
  exists: the member is a oneof of the PppoeSession, and
  internal/arch refuses the core any identifier that names it. It is
  `Established(fill func(*journalv1.SessionContext)) error`: the
  provider writes its side into its own arm of the record, as a
  frontend's fill does at Commit, the core rewrites the record and
  applies the entity again, and the frontend's `Entity` builds the
  member from the record (step 7 of the LAC session, and what "The
  pppoe frontend's changes" already says of `Entity`). A restored CP
  builds the same entity from the same record.
- `HandOff` is `HandOff(adm *Admission, link any, fill
  func(*journalv1.SessionContext)) error`: it runs Commit, which needs
  the admission and the frontend's fill. A refusal is
  `ErrHandoffRefused` with nothing installed; a repeat for an
  installed session opens nothing again.
- `HandoffProvider` gains `Serves(circuit string) bool`, which is how
  the core learns that a circuit has no LAC binding before anything
  is installed: the binding is the provider's configuration and the
  core reads none of it. `Open` returns nothing and must not call the
  Handoff back before it returns (it runs under the session's key); a
  handoff the provider cannot start is an `Ended` with the cause the
  provider chooses, so the core invents no cause.
- `Ended` returns an error, as `Established` does: both are refused
  for a session that is over, and the Handoff holds the session's
  Acct-Session-Id so a late report cannot change or end the
  subscriber's next session.
- The session context gains `handoff_tunnel_type` (field 55), the
  rfc2868 Tunnel-Type of the provider, zero for a session that
  terminates here. The teardown routine finds the provider to
  `Release` by it, so a session restored after a restart releases as
  one handed off in the same process does. `Release` is not called
  for an ending the provider reported.
- `InjectEntity` takes a kind, not a type name: `TunnelEntity` or
  `SessionEntity`, the two entity targets of the CpFrame, since the
  contract's type names name the protocol.
- A provider is handed the answer's sets of its own tunnel type, in
  the answer's order. The provider chosen is that of the first set
  whose type has one that serves the circuit.
- L2TP-RAD-5 is `refuseTunnels` in Admit: a frontend without the
  `HandedOff` interface never sees a tunnel set. The refusal is a
  sampled warning and no counter; a counter is a leaf of
  osvbng-subscriber-management and joins with vbng #562, which counts
  the dropped sets.
- osvbng-access's `circuit-resilience-groups` rule (a named group spans
  the circuit's port) now holds only for a circuit that has a port:
  the seam test's tunnel group, a circuit with no port in one named
  group, was refused by it. What a tunnel group's circuit must hold
  is ADR 0075 point 12's verifier, with vbng #560.
- The seam test's two frontends are in `handoff_test.go`, beside the
  provider they need, not in `seam_test.go`.

As built (vbng #560, ADR 0084 point 12), what the first provider
needed of the core:

- **A provider supplies a circuit's tunnel sets.** Step 1 of the LAC
  session takes the circuit's LAC binding when AAA named no set, and
  the core holds none of that configuration. A provider may
  implement `CircuitTunnels(circuit string) []TunnelSet`; in Admit,
  after Authenticate, an answer with no set takes the sets of the
  first provider that names any for the circuit, the providers
  asked lowest tunnel type first, ahead of `refuseTunnels`. The
  answer's sets, else the circuit's, never both (ADR 0075 point
  11). `TestAnAnswerWithNoSetTakesTheCircuitsFromItsProvider`, under
  tunnel types that are not 3.
- **The LOCAL user's set comes through the aaa component.**
  `aaa.Service.SetUserTunnels` takes a function from a username to
  its sets, which cmd/osvbng-cp binds to the l2tp component's view,
  and the LOCAL identity alone answers with them. It is not a core
  seam keyed by username: only the LOCAL provider knows it
  answered, and such a seam would hand a RADIUS user the set of a
  LOCAL user of the same name.
  `TestLocalUsersTunnelSetsRideTheAdmission`.
- **`Handoff` gains `ClientMAC()` and `Vlans()`.** The number
  formats expand over the username-format variables (ADR 0075 point
  5), and the client's address and the arrival's tags were not
  reachable from a Handoff. `aaa.Expand` is the one expansion both
  the username and the numbers use.
- **A handoff that never completes ends with Lost Service** (ADR
  0084 point 2). The provider chooses the cause, as the #557 list
  says, and the cause it chooses for a set exhausted, a handoff it
  cannot start, a refused or failed `Established` and a session a
  restore cannot resume is LOST_SERVICE.
- **A handed-off session reaches only a member that advertises the
  LAC.** session.proto says a session with a member "is placed only
  on a UP that advertises what the member needs", and nothing did
  it. `contract.HandoffTechnology` names the technology an entity's
  member needs and the server's reach test asks for it beside the
  session's own. `TestHandoffTechnology`,
  `TestASessionWithAHandoffMemberReachesOnlyAUpThatAdvertisesIt`.

### The pppoe frontend's changes

- After Admit, a result with tunnels goes to `HandOff` with the
  link's `ppp.Record`; the frontend starts no NCP (L2TP-RAD-34) and
  does not answer the authentication (ADR 0077 point 2). The session
  is handing off, which is the link holding its reply: a
  retransmitted PAP request is ignored and the authentication timer
  does not run.
- `HandedOff`: the PAP Ack or CHAP Success is sent, the echo offload
  stays off (R-28), the link is released and its record dropped. From
  here the frontend sees only the PADT.
- A failed handoff is `Ending` with the cause the provider gave: a
  Terminate-Request and no verdict (L2TP-RAD-39), then the PADT.
- `Entity` returns the PppoeSession with its handoff member when the
  session context's l2tp arm holds one, and with no addressing and
  no L3 service (ADR 0079 point 14).
- `codec.go` keeps every TR-101 line sub-option of the vendor tag as
  opaque evidence (ADR 0078 point 1); `PppoeEvidence` gains the
  fields. research/pppoe.md gains the rows with the issue that does
  it.

As built (vbng #560):

- **The frontend has no handing-off state of its own.** The hold is
  the PPP engine's. `ppp.Link.HoldReply`, called from inside the
  host's `Authenticate` before it returns, keeps the Ack or Success
  back, does not enter the Network-Layer phase, ignores a repeated
  request or Response and stops the phase's timer;
  `Link.SendHeldReply` sends the reply with the Identifier of the
  request that caused it (ADR 0084 point 11); closing a held link
  sends a Terminate-Request and neither verdict. Under NONE there is
  no reply and only the advance is held. An LCP renegotiation while
  the reply is held ends on the authentication phase's bound.
  `TestAHeldPapReplyIsSentOnTheHostsWordAndTheLinkDoesNotAdvance`,
  `TestAHeldChapReplyIsSentOnTheHostsWordAndTheLinkDoesNotAdvance`,
  `TestAHeldLinkClosedSendsATerminateRequestAndNoVerdict`,
  `TestNoneHoldsTheAdvanceAndHasNoReply`,
  `TestARenegotiationWhileHeldEndsOnThePhasesBound` (internal/cp/ppp).
- **`ppp.Link.Record()` exists now** (the text of "internal/cp/ppp"
  had the type alone): the three Configure-Requests LCP kept and
  the credential the Authentication phase was given, in memory
  only. The frontend holds the reply first, so the record the core
  commits reads the accepted outcome, then calls `HandOff` with the
  record by value.
- **`HandedOff`** sends the held reply and lets the link and the
  session go: from there the frontend holds nothing of the session
  in memory, as after a restart, and acts on its PADT and its
  Ending. A session handed off in an earlier CP life has no link
  and no reply to send (`TestARestoredHandedOffSessionGetsNoLink`).
- **The three ends.** A refusal (`ErrHandoffRefused`) is answered
  as a reject. An install that fails inside `HandOff` closes the
  held link with Lost Service: a Terminate-Request, no verdict, the
  PADT (ADR 0084 point 2). A handoff that fails before the session
  is established ends the same way through `Ending`. A session
  that was established at the far end and ends for any reason but
  the client's own PADT is told goodbye with one LCP
  Terminate-Request straight ahead of the PADT, with no wait for
  its Ack (ADR 0084 point 13, which amends ADR 0071 point 5 and ADR
  0077 point 3): rfc2809 4.1.2.2 has the NAS send an LCP-Terminate
  when the control connection ends "at any future time"
  (L2TP-RAD-39), and the LCP was the far end's, so an Ack would be
  bridged to a call that is gone. It is counted as
  `goodbye-terminate-requests`. The client's own PADT is answered
  with nothing (rfc2516 5.5).
  `TestThePadtOfAnEstablishedHandedOffSessionReachesTheRoutine`.
- **`Entity`** of a handed-off session carries the policers, the
  downstream scheduler and the stats push of its services and
  nothing else of them: no addressing, no clamp, no echo offload
  (ADR 0079 point 14, ADR 0084 point 11). The bridge member is the
  tunnel's entity id and both session ids from the l2tp evidence;
  `session_dscp` is not set, the evidence having no field for it
  until vbng #563.
- **The TR-101 line set is not kept here.** `codec.go` and
  `PppoeEvidence` are as they were; the last bullet above is osvbng
  #563's with the access line AVPs.
- **Found on the way and fixed apart** (vbng #587): a Commit that
  failed at the store's apply left the core holding a session the
  frontend took for not installed, so an ending could say goodbye
  twice. `sessions-installed` is counted when the core takes the
  session.
- **Not changed, and binding a LAC circuit**: the frontend refuses a
  circuit with no `unnumbered-interface`, a circuit that only hands
  off included.

### The RADIUS provider's changes

`tunnel.go` decodes attributes 64 to 69, 81 to 83 and 90, 91 into
sets by Tag (ADR 0074 point 2), keeps the Request Authenticator
until the Accept is read for Tunnel-Password (rfc2868 3.5), applies
the usable test of point 3 with a counter per reason, and turns an
Accept with tunnel attributes and no usable set into the provider's
existing "accept treated as a reject". The request side adds the
attributes of point 9 to an LNS session's Access-Request and of
point 10 to the accounting records, each from the session's l2tp
evidence. osvbng-radius gains `tunnel-link-records` on the policy and
the dropped-set counters.

As built (vbng #562, ADR 0074's amendment of 2026-12-06):

- **The session's tunnel is `TunnelAttributes`**, field 57 of the
  session context, in rfc2868 and rfc2867 terms, not the l2tp
  evidence: the l2tp component writes it (`aaa.go`: a LAC's at
  `Established`, an LNS's at its Commit) and the RADIUS provider
  reads nothing else, so a second tunnel protocol writes the same
  record (rule 9). An LNS's Access-Request hints travel as
  `pipeline.Evidence.Tunnel`, with `TunnelSet.Connection` for
  Acct-Tunnel-Connection.
- **A handed-off session's Start waits for its tunnel**: the core
  holds it from Commit until `Established` (amendment point 15).
- **A terminator follows rfc2868 3.1** (point 13): an LNS session's
  Accept naming L2TP is accepted with its tunnel attributes ignored.
- **The Tunnel-Link records ride on the session's Start and Stop**
  (point 16), and the dropped sets are reasons in osvbng-radius's drops
  list. The usable test is split as point 17 says: the client
  endpoint's group address is the l2tp component's check.
- tests/47-l2tp-radius runs blaster as the client and four LNSes with
  FreeRADIUS 3.2.7, one RADIUS user per case. blaster's LNS reads the
  Private Group ID AVP as a 32-bit integer and refuses any other
  length, so the accounting user's is four octets. "The Accounting
  Start Interim And Stop Carry The Tunnel Attributes" is two cases,
  "The Accounting Start And Stop Carry The Tunnel Attributes" and the
  slow "The Interim Carries The Tunnel Attributes".
- Tests the rows named and the build proved under other names:
  `TestAnSccrqWithAnotherHostNameThanThePeerEntrysIsRefused` is
  `TestAPeerEntrysHostNameAndSecretHoldItsTunnels`;
  `TestOneSecretAuthenticatesBothWaysAndHides` is that test with
  `TestHBitIsSetOnlyWhenTheTunnelHasASecret`;
  `TestAnSccrpHostNameOtherThanTheServerAuthIdFailsAuthentication` is
  row S8 of `TestEveryCellOfTheControlConnectionTable`;
  `TestHandOffAfterAdmitOpensTheProvider` is
  `TestHandOffInstallsTheSessionBeforeTheProviderOpens`;
  `TestCallSerialNumbersRiseAcrossTunnelsAndARestart` is
  `TestCallSerialNumbersRiseAcrossTunnelsAndRestarts`;
  `TestAClientEndpointThatIsNotTheGroupsLocalAddressIsDropped` is
  `TestATunnelIsOpenedFromTheGroupsLocalAddressOrRefused`. The
  research note's rows name the tests as built.

## The tree

osvbng-l2tp, owned by the l2tp component. `rw` nodes follow ADR 0030:
a `config` and a `state` container at each list entry, shown once
here for brevity; every `config` leaf is mirrored in `state`.

```
module: osvbng-l2tp

  augment /osvbng-sm:subscriber-management:
    +--rw l2tp
       +--ro statistics
       |  +--ro state
       |     +--ro counters
       |        +--ro tunnels-opened?              uint64
       |        +--ro tunnels-accepted?            uint64
       |        +--ro tunnels-refused?             uint64
       |        +--ro tunnels-cleared?             uint64
       |        +--ro tunnels-restored?            uint64
       |        +--ro tunnels-resynchronised?      uint64
       |        +--ro calls-opened?                uint64
       |        +--ro calls-accepted?              uint64
       |        +--ro calls-refused?               uint64
       |        +--ro calls-cleared?               uint64
       |        +--ro retransmissions?             uint64
       |        +--ro retransmissions-exhausted?   uint64
       |        +--ro duplicates-received?         uint64
       |        +--ro out-of-order-received?       uint64
       |        +--ro hellos-sent?                 uint64
       |        +--ro hellos-received?             uint64
       |        +--ro authentication-failures?     uint64
       |        +--ro handoffs-failed?             uint64
       |        +--ro peers-marked-dead?           uint64
       |        +--ro inject-failures?             uint64
       |        +--ro sessions-installed?          uint64
       |        +--ro sessions-rebuilt?            uint64
       |        +--ro install-failures?            uint64
       |        +--ro request-truncated?           uint64
       |        +--ro protocol-rejects?            uint64
       |        +--ro terminate-requests-received? uint64
       |        +--ro ipcp-rejected-by-peer?       uint64
       |        +--ro ipv6cp-rejected-by-peer?     uint64
       |        +--ro ipv6cp-opened?               uint64
       |        +--ro dhcpv6-advertises?           uint64
       |        +--ro dhcpv6-replies?              uint64
       |        +--ro ncp-finished?                uint64
       |        +--ro dhcpv6-releases?             uint64
       |        +--ro dhcpv6-declines?             uint64
       |        +--ro dhcpv6-relay-forwards?       uint64
       |        +--ro dhcpv6-forward-failures?     uint64
       |        +--ro dhcpv6-relayed-advertises?   uint64
       |        +--ro dhcpv6-relayed-replies?      uint64
       |        +--ro dhcpv6-proxy-answered-locally? uint64
       |        +--ro dhcpv6-proxy-retired?        uint64
       +--ro drops
       |  +--ro drop* [reason]
       |     +--ro reason   -> ../state/reason
       |     +--ro state
       |        +--ro reason?   string
       |        +--ro count?    uint64
       +--rw tunnel-profiles
       |  +--rw tunnel-profile* [name]
       |     +--rw name     -> ../config/name
       |     +--rw config
       |     |  +--rw name?                                vt:name
       |     |  +--rw description?                         string
       |     |  +--rw host-name                            string
       |     |  +--rw hello-interval?                      uint32
       |     |  +--rw retransmission-interval?             uint32
       |     |  +--rw retransmission-cap?                  uint32
       |     |  +--rw max-retransmissions?                 uint32
       |     |  +--rw max-retransmissions-not-established? uint32
       |     |  +--rw receive-window?                      uint16
       |     |  +--rw session-limit?                       uint32
       |     |  +--rw tunnel-limit?                        uint32
       |     |  +--rw idle-timeout?                        uint32
       |     |  +--rw dead-time?                           uint32
       |     |  +--rw data-checksum?                       boolean
       |     |  +--rw df-bit?                              boolean
       |     |  +--rw avp-hiding?                          enumeration
       |     |  +--rw control-dscp?                        inet:dscp
       |     |  +--rw session-dscp?                        inet:dscp
       |     |  +--rw dscp-unsupported?                    enumeration
       |     |  +--rw control-rate?                        uint32
       |     |  +--rw control-burst?                       uint32
       |     |  +--rw calling-number-format?               string
       |     |  +--rw called-number-format?                string
       |     |  +--rw sub-address-format?                  string
       |     |  +--rw tx-connect-speed?                    uint64
       |     |  +--rw rx-connect-speed?                    uint64
       |     |  +--rw access-line-avps*                    enumeration
       |     |  +--rw send-proxy-lcp?                      boolean
       |     |  +--rw send-proxy-authentication?           boolean
       |     |  +--rw proxy-authentication-cleartext?      boolean
       |     |  +--rw send-lcp-options?                    boolean
       |     +--ro state
       +--rw tunnel-sets
       |  +--rw tunnel-set* [name]
       |     +--rw name     -> ../config/name
       |     +--rw config
       |     |  +--rw name?          vt:name
       |     |  +--rw description?   string
       |     +--ro state
       |     +--rw tunnels
       |        +--rw tunnel* [name]
       |           +--rw name     -> ../config/name
       |           +--rw config
       |           |  +--rw name?               vt:name
       |           |  +--rw server-endpoint     inet:ip-address
       |           |  +--rw preference?         uint32
       |           |  +--rw secret?             string
       |           |  +--rw server-name?        string
       |           |  +--rw client-name?        string
       |           |  +--rw assignment-id?      string
       |           |  +--rw private-group-id?   string
       |           +--ro state
       +--rw profiles
       |  +--rw profile* [name]
       |     +--rw name     -> ../config/name
       |     +--rw config
       |     |  +--rw name?                   vt:name
       |     |  +--rw description?            string
       |     |  +--rw tunnel-profile          -> ../../../../tunnel-profiles/tunnel-profile/name
       |     |  +--rw max-mru?                uint16
       |     |  +--rw proxy-lcp?              enumeration
       |     |  +--rw proxy-authentication?   enumeration
       |     |  +--rw authentication?         identityref
       |     |  +--rw echo-interval?          uint32
       |     |  +--rw echo-misses?            uint32
       |     |  +--rw restart-timer?          uint32
       |     |  +--rw max-configure?          uint32
       |     |  +--rw max-terminate?          uint32
       |     |  +--rw max-failure?            uint32
       |     +--ro state
       |     +--rw ipv6
       +--ro tunnels
       |  +--ro tunnel* [id]
       |     +--ro id       -> ../state/id
       |     +--ro state
       |     |  +--ro id?                     string
       |     |  +--ro role?                   enumeration
       |     |  +--ro network-instance?       vt:name
       |     |  +--ro resilience-group?       vt:name
       |     |  +--ro circuit?                vt:name
       |     |  +--ro tunnel-profile?         vt:name
       |     |  +--ro local-address?          inet:ip-address
       |     |  +--ro peer-address?           inet:ip-address
       |     |  +--ro peer-port?              inet:port-number
       |     |  +--ro local-tunnel-id?        uint16
       |     |  +--ro peer-tunnel-id?         uint16
       |     |  +--ro assignment-id?          string
       |     |  +--ro local-host-name?        string
       |     |  +--ro peer-host-name?         string
       |     |  +--ro peer-vendor-name?       string
       |     |  +--ro peer-receive-window?    uint16
       |     |  +--ro authenticated?          boolean
       |     |  +--ro state?                  enumeration
       |     |  +--ro established-at?         yang:date-and-time
       |     |  +--ro sessions?               uint32
       |     |  +--ro control-dscp-agreed?    boolean
       |     |  +--ro resynchronised?         boolean
       |     |  +--ro counters
       |     |     +--ro control-sent?          uint64
       |     |     +--ro control-received?      uint64
       |     |     +--ro retransmissions?       uint64
       |     |     +--ro duplicates?            uint64
       |     |     +--ro out-of-order?          uint64
       |     |     +--ro hellos-sent?           uint64
       |     |     +--ro hellos-received?       uint64
       |     +---x clear
       |        +--ro output
       |           +--ro sessions-ended?   uint32
       +--ro dead-peers
          +--ro dead-peer* [network-instance address]
             +--ro network-instance   -> ../state/network-instance
             +--ro address            -> ../state/address
             +--ro state
                +--ro network-instance?   vt:name
                +--ro address?            inet:ip-address
                +--ro reason?             enumeration
                +--ro seconds-left?       uint32

  augment /osvbng-access:access/osvbng-access:circuits/osvbng-access:circuit/osvbng-access:config:
    +--rw l2tp-profile?   -> /osvbng-sm:subscriber-management/l2tp/profiles/profile/name
    +--rw lac
       +--rw tunnel-profile?     -> /osvbng-sm:subscriber-management/l2tp/tunnel-profiles/tunnel-profile/name
       +--rw network-instance?   -> /osvbng-ni:network-instances/network-instance/name
       +--rw tunnel-set?         -> /osvbng-sm:subscriber-management/l2tp/tunnel-sets/tunnel-set/name
  augment /osvbng-access:access/osvbng-access:circuits/osvbng-access:circuit/osvbng-access:handover/osvbng-access:config:
    +--rw network-instance?   -> /osvbng-ni:network-instances/network-instance/name
    +--rw setup-rate?         uint32
    +--rw setup-burst?        uint32
    +--rw peers
       +--rw peer* [prefix]
          +--rw prefix       inet:ip-prefix
          +--rw host-name?   string
          +--rw secret?      string
  augment /osvbng-sm:subscriber-management/osvbng-aaa:users/osvbng-aaa:user/osvbng-aaa:config:
    +--rw tunnel-set?   -> /osvbng-sm:subscriber-management/l2tp/tunnel-sets/tunnel-set/name
  augment /osvbng-sm:subscriber-management/osvbng-sm:subscribers/osvbng-sm:subscriber/osvbng-sm:state:
    +--ro l2tp
       +--ro role?                     enumeration
       +--ro tunnel?                   -> /osvbng-sm:subscriber-management/l2tp/tunnels/tunnel/id
       +--ro local-session-id?         uint16
       +--ro peer-session-id?          uint16
       +--ro call-serial-number?       uint32
       +--ro calling-number?           string
       +--ro called-number?            string
       +--ro sub-address?              string
       +--ro tx-connect-speed?         uint64
       +--ro rx-connect-speed?         uint64
       +--ro sequencing?               boolean
       +--ro session-dscp-agreed?      boolean
       +--ro proxy-lcp?                enumeration
       +--ro proxy-authentication?     enumeration
       +--ro peer-lcp-options?         string
       +--ro disconnect-cause-code?    uint16
       +--ro disconnect-cause-text?    string
       +--ro private-group-id?         string
       +--ro access-line
          +--ro agent-circuit-id?   string
          +--ro agent-remote-id?    string
          +--ro attribute* [type]
             +--ro type     uint16
             +--ro value?   string
```

The augments of `state` beside each `config` augment are left out of
the print. The module derives `identity L2TP { base
osvbng-sm:ACCESS_PROTOCOL; }` for an LNS session and `identity L2TP {
base osvbng-access:HANDOVER_PARENT; }` for a tunnel group (ADR 0075
point 1). osvbng-access itself gains, from ADR 0069:

```
  /access/resilience-groups/resilience-group/local-addresses
    +--rw local-address* [network-instance address]
       +--rw config
          +--rw network-instance        vt:name
          +--rw address                 union (vt:ipv4-address, vt:ipv6-address)
          +--rw advertise-when-backup?  boolean
          +--rw active-policy?          -> routing policy
          +--rw backup-policy?          -> routing policy
```

Leaves, defaults and what unset means (ADR 0075 points 3 and 4, with
the amendments of ADR 0076, 0077, 0078, 0079 and 0080):

| Leaf | Default | Unset or the rule | Source |
| --- | --- | --- | --- |
| `host-name` | none, mandatory | refused at commit | rfc2661 4.4.3; ADR 0075 point 4 |
| `hello-interval` | 60 s | - | rfc2661 6.5 |
| `retransmission-interval` | 1 s | - | rfc2661 5.8 |
| `retransmission-cap` | 16 s | refused below 8 | rfc2661 5.8, "MUST be no less than 8 seconds" |
| `max-retransmissions`, `max-retransmissions-not-established` | 5 and 5 | retransmissions sent, choice 1 above | rfc2661 5.8; ADR 0076 point 5 |
| `receive-window` | 4 | - | rfc2661 4.4.3 |
| `session-limit`, `tunnel-limit` | none | the protocol's 65535 | ADR 0076 point 4 |
| `idle-timeout` | none | an empty tunnel is closed at once | rfc2661 5.6; ADR 0075 point 4 |
| `dead-time` | 60 s | 0 is none | ADR 0076 point 6 |
| `data-checksum` | true | acts on IPv4 tunnels only | rfc2661 8.1; ADR 0079 point 9 |
| `df-bit` | false | - | ADR 0075 point 3 |
| `avp-hiding` | PROXY_AUTHENTICATION | NONE hides nothing | rfc2661 4.4.5; reading 11 |
| `control-dscp`, `session-dscp` | none | the AVP is not sent, nothing is marked; a value that is not a standard PHB's recommended codepoint is refused | ADR 0078 point 7 |
| `dscp-unsupported` | CONTINUE | STOP ends the tunnel or the call | ADR 0078 point 8 |
| `control-rate`, `control-burst`, `setup-rate`, `setup-burst` | none | that level does not exist; one of a pair without the other is refused | ADR 0080 point 3 |
| `calling-number-format`, `called-number-format`, `sub-address-format` | none | the AVP is not sent; an unknown variable is refused | ADR 0075 point 5 |
| `tx-connect-speed`, `rx-connect-speed` | none | required by the verifier on a profile a LAC binding names | ADR 0075 point 4; ADR 0078 point 3 |
| `access-line-avps` | none | every value held is sent | ADR 0078 point 2 |
| `send-proxy-lcp`, `send-proxy-authentication`, `send-lcp-options` | true | - | ADR 0077 points 4 and 9 |
| `proxy-authentication-cleartext` | false | - | ADR 0077 point 5 |
| `max-mru` (l2tp profile) | 1500 | PPP's default MRU, rfc1661 6.1 | ADR 0075 point 9 |
| `proxy-lcp`, `proxy-authentication` (l2tp profile) | RENEGOTIATE | ADOPT of authentication without ADOPT of LCP is refused | ADR 0077 point 6 |
| `secret` (set entry, peer entry) | none | no Challenge is sent and a peer's is refused | ADR 0075 point 7 |
| `preference` | none | tried last | ADR 0074 point 5 |

The verifiers, by the name the module's `osvbng:validate` statements
carry: `l2tp-tunnel-profile` (the cap's floor, a rate with its burst,
the DSCP values, the formats' variables), `l2tp-tunnel-group` (ADR
0075 point 12's list for an L2TP-parented circuit, with a setup rate
and its burst, and the peer prefix belonging to one circuit of an
instance and group), `l2tp-lac-binding` (both leaves present, a
local address of each of the circuit's groups in the instance, the
connect speeds on the profile), `l2tp-profile` (ADOPT's rule), and in
the access module `resilience-group-local-address` (one address per
group, instance and family; an address in one group) and
`core-punt-l2tp` (a core interface that lists L2TP is refused).
Every change in the module is hitless to sessions that exist: a
tunnel runs under the leaves it was opened with until a CP takeover
resumes it, which reads its profile again by name (ADR 0084 point
5), and the classifier says hitless for every change.

As built (vbng #560; osvbng-l2tp, revision 2026-12-05), where the
module differs from the print and the paragraphs above. The module's
own tree is `go run ./cmd/yangtree -model osvbng-l2tp`, and
`TestTheModulePrintsTheDesignsTree` holds its shape:

- **The key leafrefs are to `../config/name`**, not to
  `../state/name`, as every list with a `config` container has them
  in the other modules; the read-only lists (`tunnel`, `dead-peer`,
  `drop`) key on `../state`.
- **The types are the product's.** `vt:ipv4-address`,
  `vt:ipv6-address`, `vt:ipv4-prefix` and `vt:ipv6-prefix` in unions
  where the print has `inet:ip-address` and `inet:ip-prefix`;
  `uint8` with range 0 to 63 for the two DSCP leaves; `uint16` for
  `peer-port`; `vt:timestamp`, nanoseconds since the epoch, for
  `established-at`. No IETF module is imported.
- **`lac` is a container with `config` and `state`** augmented onto
  the circuit, beside the circuit's own `config`, not three leaves
  inside it. `l2tp-profile` stays a leaf of the circuit's `config`.
- **`peers` sits beside `tags`** under the handover, a list with its
  own `config` and `state`, keyed by the prefix; the instance and
  the setup pair are leaves of the handover's `config`.
- **`access-line` has an `attributes` wrapper** around its list, and
  each entry its `state`.
- **The LOCAL user's `tunnel-set`** is augmented at
  `/subscriber-management/aaa/users/user/config`, the aaa module's
  real path.
- **One identity `L2TP` with both bases**, `ACCESS_PROTOCOL` and
  `HANDOVER_PARENT`: YANG has no two identities of one name in a
  module.
- **The connect speeds are bounded to 32 bits** (`uint64` with range
  0 to 4294967295): the AVPs are four octets. The counts, intervals
  and limits that mean nothing at zero have a range from 1, and the
  two limits end at 65535.
- **Five verifiers of this module**, the four above and
  `l2tp-tunnel-set`: a set entry's `server-endpoint` is an address,
  held at commit as well as by the leaf's type. `l2tp-profile` also
  holds the `ipv6` container to the rules the pppoe profile's has
  (the hub groupings' timer and RA rules).
- **`l2tp-tunnel-group`** refuses a circuit with no handover
  `network-instance` (ADR 0084 point 8) and a peer prefix equal to
  one another circuit of the same instance and group holds. Two
  unequal prefixes that overlap are accepted: which circuit an
  address inside both matches is the SCCRQ's acceptance, osvbng
  #561's.
- **`control-dscp` and `session-dscp`** accept CS0 to CS7, AF11 to
  AF43 and EF; VOICE-ADMIT and LE join with vbng #563 (ADR 0084
  point 7).
- **No `core-punt-l2tp`.** The access module has no such verifier.
  L2TP in a core interface's or a circuit's punt list is refused by
  the driver and the mock by name, as since vbng #555, and a tunnel
  group's circuit with a punt protocol by `l2tp-tunnel-group`. The
  verifier is with L2TP-TR-5 and L2TP-TR-16, vbng #561's rows.
- **The classifier.** osvbng-access's own classifier called every
  change under a circuit's handover disruptive; it now answers only
  for its own leaves there (the parent, the port, the tags), so the
  leaves this module augments onto the handover are this module's
  to classify.
- **State not filled yet.** A LAC tunnel shows no `circuit` (the
  record holds none for a LAC) and no `control-dscp-agreed`; a
  subscriber shows no `sequencing`, `session-dscp-agreed`,
  `peer-lcp-options` and `access-line`, whose evidence is osvbng
  #561's and #563's. `disconnect-cause-code` and
  `disconnect-cause-text` have nothing to show on any build: the
  state tree keeps no ended session, so a received cause is in the
  log line of the ending alone. `proxy-lcp` and
  `proxy-authentication` read SENT or NOT_SENT from the evidence.
  `peer-tunnel-id`, `peer-port` and `peer-receive-window` appear
  once the SCCRP is read; `sessions` counts waiting calls too; a
  tunnel in its retention reads IDLE.
- **The enumerations** are ADR 0084 point 12's.
- **Counters.** `tunnels-cleared` counts every tunnel that leaves
  service, our own idle close included; `handoffs-failed` a session
  whose set was exhausted or could not start; `peers-marked-dead`
  once per tunnel that ended for one of the three causes. The drop
  reasons are the header's (`short`, `version`, `not-control`,
  `length-bit-clear`, `sequence-bit-clear`, `offset-bit-set`,
  `priority-bit-set`, `length-mismatch`), `wen-received`, and the
  dispatch's (`up-not-associated`, `no-l2tp-arrival`,
  `unknown-tunnel`, `tunnel-id-zero-unknown-circuit`,
  `tunnel-id-zero-unmatched`, `sccrq-not-served`,
  `endpoint-not-an-address`, `admitted: member absent`).

As built (vbng #561, ADR 0087; osvbng-l2tp 0.2.0, revision 2026-12-05,
and osvbng-access 0.11.0), what the LNS added to the two modules. The
print above holds the new leaves and `TestTheModulePrintsTheDesignsTree`
still holds its shape:

- **Ten counters of the LNS's sessions**, the PPP engine's own and
  the installs: `sessions-installed` (a session installed with its
  addressing, at the network phase), `sessions-rebuilt` (a link
  rebuilt from its record after a CP restart), `install-failures`,
  `request-truncated` (a call's kept AVPs cut at 1024 bytes, ADR
  0128), `protocol-rejects`, `terminate-requests-received`,
  `ipcp-rejected-by-peer`, `ipv6cp-rejected-by-peer`, `ipv6cp-opened`
  and `ncp-finished`. `inject-failures` now also counts a session's
  PPP frame the user plane refused. `tunnels-accepted` counts an
  SCCRP sent and `calls-accepted` an ICRP sent; `tunnels-refused`,
  `calls-refused` and `authentication-failures` count the
  responder's refusals too, a Host Name mismatch as `tunnels-refused`.
- **`l2tp-tunnel-group` refuses three more things.** A circuit whose
  peers are of both address families, since its `L2tpTransport`
  carries one local address: an operator configures one tunnel group
  per family (ADR 0087 point 10). Two peer entries of one circuit
  whose prefixes overlap, so a source address has one entry, one Host
  Name and one secret (point 11); this closes what the #560 list left
  to the SCCRQ's acceptance. Two tunnel groups that resolve to one
  local address in one network instance, since bng_l2tp keys a
  tunnel group's circuit by its table and local address (point 18);
  several tunnel groups at one address, told apart by their peers,
  is vbng #594. `TestATunnelGroupHoldsWhatAdr0075Point12Lists`,
  `TestTwoTunnelGroupsAtOneLocalAddressInOneInstanceAreRefused`.
- **The dead reason `EXCHANGE_STALLED`** (point 20) joins
  `RETRANSMISSION_EXHAUSTED`, `STOPPED_DURING_ESTABLISHMENT` and
  `AUTHENTICATION_FAILED` in `dead-peer`'s `reason`: an LNS that
  acknowledged a message of an exchange and never sent the next one,
  told apart in state from one that is unreachable.
  `TestAnLnsWhoseExchangeStalledIsShownDeadWithTheReasonExchangeStalled`.
- **State that is filled now.** A tunnel a peer opened shows its
  `circuit`, the role LNS and `WAIT_CTL_CONN` while its SCCCN is
  awaited. An LNS subscriber's `l2tp` block shows the role, the
  tunnel, both session ids, the Call Serial Number, the three numbers
  and the connect speeds when their AVPs came, `private-group-id`,
  `proxy-lcp` and `proxy-authentication` as ADOPTED or RENEGOTIATED,
  and `sequencing`. Its `access-protocol` is `osvbng-l2tp:L2TP` and it
  has no `mac-address`. No state block shows the `ppp` evidence arm
  of an LNS session (the MRUs, the magics, the authentication, the
  NCPs): the module declares none. `session-dscp-agreed`,
  `peer-lcp-options` and `access-line` stay empty until vbng #563.
  `TestTheStateTreeShowsATunnelAPeerOpened`,
  `TestAnLnsKeepsTheCallsNumbersAsEvidence`.
- **Drop reasons added.** The dispatch's `sccrq-no-peer-entry`,
  `sccrq-not-established-limit` (point 14) and `sccrq-tie-breaker`;
  `sccrq-not-served` now covers every SCCRQ no tunnel can be made
  for (a capability, no local address of the peer's family, a
  profile the tree does not hold, no tunnel id free). The frontend's:
  `dropped: frame for an unknown session`, `refused: placement`,
  `refused: lock`, a refusal that names what the tree lacks for the
  call, `refused: no frame before the link opened`, `refused:
  address`, `ipv4 refused: address`, `refused ipv6:` with its reason
  (`slaac` among them), `dropped: ipv6 datagram, dhcpv6 is not
  served on an l2tp session`, and the PPP engine's own reasons under
  the names every frontend has.
- **What an LNS needs in the tree beside its tunnel group.** The
  circuit's `unnumbered-interface` with an `ipv4-address`: the first
  is the address IPCP gives as ours, and with none the group's
  sessions have no IPv4. The resilience group's `virtual-mac`: our
  IPv6CP interface identifier is its EUI-64. A username format that
  does not rest on `mac-address`, which expands to nothing for a
  session with no MAC (point 5); `peer-id` is the PPP peer's name.
  For IPv6, a SLAAC prefix source (point 16).
- **osvbng-access 0.11.0.** `identity L2TP` is no `PUNT_PROTOCOL` any
  more, so the schema refuses it in a punt list at commit and no
  `core-punt-l2tp` verifier exists or is needed (point 8); the
  contract's `PUNT_PROTOCOL_L2TP` stays and a UP still refuses a
  circuit that lists it. A member's `logical-port` lost `min-elements
  1`: a group that holds only LNS tunnel groups lists none (ADR 0069
  point 8). No verifier was added for it: `track-logical-port`
  already refuses any count but one, and `circuit-resilience-groups`
  already refuses a port circuit in a group that does not span its
  port. `TestACoreInterfaceThatListsL2tpIsRefused`,
  `TestAGroupWithNoLogicalPortMovesByTheCpsRequestAlone`.
- **A tunnel group's circuit is rendered.** The access component
  renders a circuit whose handover parent is L2TP as an
  AttachmentCircuit with an `L2tpTransport` (the instance, the
  group's local address of the peers' family, the peer prefixes, the
  setup pair) and places it on every member of its one group,
  whatever the member's requested state. It reads the augmented
  leaves by their JSON names and imports nothing of the l2tp package.
  A tunnel group that cannot be rendered is placed nowhere and the
  reconcile returns an error that names it.
  `TestATunnelGroupsCircuitIsPlacedOnEveryMemberOfItsGroup`,
  `TestATunnelGroupThatCannotBeRenderedIsRefusedByName`.

## The contract

Revision v0.15, one PR, before the code that uses it (ADR 0073 point
10). Removed fields keep their numbers and names reserved.

| Message | Change | From |
| --- | --- | --- |
| `L2tpTunnel` | gains `srg_id`, `data_checksum`, `control_dscp` (optional), `control_rate` and `control_burst`; loses `local_port`; `peer_tunnel_id` and `peer_port` are zero until learned and change in place | ADR 0073 point 1; ADR 0078 point 9; ADR 0080 point 8 |
| `L2tpSession` | gains `ac_id`, `srg_id`, `ppp_mtu`, `ipv6_ra`, `lcp_echo_offload`, `send_sequence`, `session_dscp` (optional); loses `mode` and `ppp_hdr_skip` | ADR 0073 point 2; ADR 0078 point 9 |
| `PppoeSession` | gains `oneof handoff { L2tpBridge l2tp = 13; }` with `tunnel_id` (the entity id), `local_session_id`, `peer_session_id`, `session_dscp` (optional); loses `lac_l2tp_session_id`. No `sends Ns` field (choice 2) | ADR 0073 point 3 |
| `AttachmentCircuit.transport` | gains `L2tpTransport l2tp`: `network_instance`, `local_address`, `repeated peers` (prefixes), `setup_rate`, `setup_burst` | ADR 0073 point 4; ADR 0080 point 8 |
| `CircuitRef.arrival` | gains `L2tpArrival l2tp`: `tunnel_id`, `session_id` (the entity ids; empty for what does not apply), and for a control message, of a held tunnel or with tunnel id zero, `peer_address` and `peer_port`, the sender of the datagram; a session's PPP frame carries none | ADR 0073 point 4, amended by ADR 0084 point 9 |
| `Transport` | gains `TRANSPORT_L2TP` | ADR 0073 point 4 |
| `Protocol` | `PROTOCOL_L2TP` is tunnel control, the payload at the L2TP header both ways; gains `PROTOCOL_PPP`, the payload at the PPP protocol field both ways | ADR 0073 point 6 |
| `CpFrame.target` | gains `tunnel_entity` and `session_entity` | ADR 0073 point 6 |
| `UpFrame` | the comment on where the payload starts is per protocol | ADR 0073 Consequences |
| `Srg` | gains `repeated SrgLocalAddress local_addresses`: `address`, `network_instance`, `advertise_when_backup`, `active_policy`, `backup_policy` | ADR 0069 point 2 |
| `Capabilities` | gains `srg_local_addresses`, `l2tp_data_sequencing`, `l2tp_control_rate_limit`, `l2tp_dscp_marking`, `repeated l2tp_underlay_families`; the two `ACCESS_TECHNOLOGY_L2TP_*` values and `lcp_echo_offload` are read as they stand | ADR 0073 point 8; ADR 0080 point 8 |
| `SessionCounters` / the driver | the L2tpSession kind is counted; a handed-off session is counted as its PppoeSession | ADR 0073 point 9 |
| `PuntProtocol` | `PUNT_PROTOCOL_L2TP` stays in the enum and is refused on a core interface and on a circuit | ADR 0073 point 5 |

What a UP is refused for, by name, each a capability test in
`entity.go` before the entity is placed: a tunnel on a member without
`ACCESS_TECHNOLOGY_L2TP_LAC` or `_LNS` for its role or without
`TRANSPORT_L2TP`; a group with a local address on a member without
`srg_local_addresses`; a tunnel whose endpoint family the member
does not list; a tunnel with a DSCP or a rate on a member without
that bit; an LNS tunnel group on a member without `lcp_echo_offload`
(reading 12). Data sequencing is different, because the peer asks
for it after the tunnel exists. An LNS whose group has a member
without `l2tp_data_sequencing` answers an ICCN that carries
Sequencing Required with a CDN (the code is in the result code
table). A LAC's member without the bit cannot follow the LNS, so a
LAC binding on such a member is refused at placement.

As built (vbng #555). Every row is in the protos. `L2tpSession`
already had `lcp_echo_offload`, so that field is kept, not added.
The types the table leaves open, and why `make proto-breaking`
prints five lines for the four removals, are in
design/up-contract.md, "v0.15". Until the later issues hold them,
the VPP driver and the mock refuse each new entity, member and
target by name and advertise every new capability false; the
refusal of `PUNT_PROTOCOL_L2TP` on a circuit and a core interface is
the driver's and the mock's and stays.

As built (vbng #560), what the first component to use the entities
found:

- **An `l2tp_tunnel` and an `l2tp_session` name their group to the
  CP.** `srg_id` was on the entities and nothing on the CP read it,
  so three of the server's rules took an entity with no circuit for
  one that belongs everywhere. `contract.SessionGroup` now answers
  for both kinds. A tunnel applied shard-wide therefore reaches
  exactly the members of its group, whatever their requested state,
  and R-174's rule for a lost UP follows the group for an entity
  that names no circuit: a tunnel stays while its group has another
  member. `TestTunnelAndSessionEntitiesCarryTheirGroup`.
- **A session with a handoff member reaches only a UP that
  advertises the LAC technology** (`contract.HandoffTechnology`,
  "The handoff" above).
- **`L2tpArrival` carries the sender of a held tunnel's control
  message** (ADR 0084 point 9; the row above is corrected). The
  message's comment says so: the port is how the CP learns the one
  an LNS answered from, `L2tpTunnel.peer_port` being zero until
  then. The field numbers are as they were; only the driver's fill
  and the comment changed, with the plugin's descriptor ("The
  driver" and "bng_l2tp" below).
- **The refusals `entity.go` makes** are a LAC tunnel's: a member
  without `ACCESS_TECHNOLOGY_L2TP_LAC`, without `TRANSPORT_L2TP`,
  without the endpoint's family, without `l2tp_data_sequencing`,
  and without the marking or the rate limit bit for a profile that
  sets a DSCP or a control rate. They are tested for every member
  of the group when the tunnel is opened, before anything is
  written or placed, and not again when a session joins the tunnel
  or a member's Hello changes. A member with no association then is
  skipped and counted and takes the tunnel from its full sync. The
  refusals of an LNS tunnel group, `lcp_echo_offload` among them,
  are vbng #561's.
- **`control_dscp` is never on a tunnel and `session_dscp` never on
  a bridge yet.** Both follow the rfc3308 exchange, vbng #563's. A
  profile with a DSCP is held to `l2tp_dscp_marking` all the same.

As built (vbng #561, ADR 0087). No revision: no message, field or
number changed. What changed is what the fields mean to the two
sides:

- **`ACCESS_TECHNOLOGY_L2TP_LNS` implies the echo offload, and
  `TRANSPORT_L2TP` follows it** (point 12). The VPP driver advertises
  both only when bng_l2tp answers `control_punt`, `lns` and
  `lcp_echo_offload`. The Hello's `lcp_echo_offload` stays
  bng_pppoe's answer and is not read for L2TP. So "an LNS tunnel
  group on a member without `lcp_echo_offload`" above is a member
  without the technology, and a tunnel group's circuit is placed
  only on a member that can serve what arrives on it. A LAC's tunnel
  rides no circuit and asks for no transport.
  `TestCapabilitiesAdvertiseL2tpFromThePlugin`.
- **The refusals of a tunnel group** are tested when an SCCRQ
  arrives, for every member of the circuit's group, the backup
  included: the LNS technology, the L2TP transport, the peer's
  family in `l2tp_underlay_families`, and the marking or the rate
  limit bit for a tunnel profile that sets a DSCP or a control rate.
  Nothing can be sent without an entity on the members, so a failure
  drops the SCCRQ and counts it (`sccrq-not-served`), with no
  StopCCN (reading 2). Data sequencing is not asked of a tunnel
  group: it is held per call (row S24).
  `TestAnLnsTunnelGroupIsRefusedOnAMemberWithoutTheEchoOffload`,
  `TestAnSccrqNoTunnelCanBeMadeForIsDropped`.
- **An L2tpSession is applied twice** (point 1, which amends ADR
  0071 point 2). The component applies it at the ICCN with both
  session ids, `ac_id`, `srg_id`, the tunnel and `send_sequence`,
  and no addressing, no service and no echo offload: a UP carries
  PPP only for a session it holds. Commit applies the same entity id
  again with the addressing, the services, `ppp_mtu`, the echo
  offload and `ipv6_ra`, one upsert that changes it in place (rule
  12). An addressless session that carries a framed route, a policer
  or an enabled echo offload is refused by name, driver and mock.
- **`ac_id` names the session's punts** (point 2). The driver keeps
  `L2tpSession.ac_id`, the tunnel group's circuit, and writes it
  into `CircuitRef.ac_id` of every PPP punt the session raises,
  beside the `L2tpArrival` that names the tunnel and the session; an
  L2tpSession with no `ac_id` is refused at apply. The pipeline core
  therefore starts from the frame's circuit as for any punt.
- **What the CP reads off the entity.** `contract.SessionCircuit`
  answers an L2tpSession's `ac_id`, `contract.SessionTechnology` of
  an `l2tp_session` is `ACCESS_TECHNOLOGY_L2TP_LNS` (an `l2tp_tunnel`
  stays unspecified, a tunnel being either role's), and
  `contract.StatsInterval` reads its services, so the agent pushes
  an LNS session's counters as a PPPoE session's. An L2tpSession
  reaches a UP that advertises the LNS, holds the tunnel group's
  circuit and holds the group named, and at a member's loss it
  follows its circuit and its group (ADR 0046).
  `TestAnL2tpSessionNeedsTheLnsAndHasAStatsInterval`,
  `TestAnL2tpSessionWithAStatsIntervalIsPushed`,
  `TestAnLnsSessionReachesTheMembersThatHoldItsTunnelGroupsCircuit`.
- **The ordering key of a session arrival** (point 3).
  `contract.SessionArrivalKey` gives the tunnel's and the session's
  entity ids for an arrival that names a session, and nothing for a
  control message or any other arrival. The punt workers hash it
  when there is one and the payload octets 6 to 12 as before when
  there is not, so one session's frames keep their order and the
  rule names no protocol.
  `TestOnlyASessionArrivalHasAnOrderingKey`,
  `TestASessionsPuntsTakeOneWorkerWhateverTheirPayload`,
  `TestAnEthernetHeadedPuntIsQueuedByItsSourceAsBefore`.
- **A group with no logical port** (ADR 0069 point 8, left by the
  #556 list below). An Srg with none is accepted by the driver and
  by bng_srg, takes its gateways and local addresses as any group,
  announces nothing and holds the state the CP requested.
  `TRACK_LOGICAL_PORT` on it is refused by name and a virtual MAC is
  still required. `TestSrgWithNoLogicalPortMovesByRequestAlone`.
- **`PUNT_PROTOCOL_L2TP`** stays in the enum and is still refused on
  a circuit and a core interface by the driver and the mock; the
  tree can no longer ask for it (point 8).

As built (vbng #556), the group's local address. Brandon chose the
mechanism on 2026-12-04 through the question tool, the
recommendation taken: a receive entry, not a loopback with a kernel
mirror.

- **The tree.** `local-addresses` is in osvbng-access 0.10.0 as
  printed above. `network-instance` is a name, not a leafref,
  because it is a list key (the datastore refuses a leafref to a
  leafref as a key), as `advertised-prefixes` has it; the verifier
  refuses one no network instance holds. The addition is additive: a
  stored generation holds no `local-addresses` and loads unchanged.
- **The verifier**, `resilience-group-local-address`
  (`verifyLocalAddresses`, internal/cp/access): the instance exists,
  both policies or neither and each a policy-definition, one address
  per group, instance and family, and an address in one group. "In
  one group" is read per instance: the same address in two instances
  is two addresses, and two spellings of one IPv6 address are one.
- **The entity.** `render` puts the list on the Srg of every member
  whatever the member's requested state, the instance as the Vrf
  entity id.
- **bng_srg 1.6** (vbng-vpp #49, bng_srg_local.c).
  `bng_srg_local_address_add_del` takes the group, a table id and an
  address and adds a receive entry for the host prefix in that table
  from the plugin's own FIB source, above the routing sources. No
  interface carries the address and the kernel does not hold it, so
  only what VPP terminates answers on it: an echo request today,
  bng_l2tp's port with vbng #558. Nothing follows the group's state.
  The call is idempotent both ways, a deleted group takes its
  addresses with it, and `bng_srg_local_address_dump` serves
  adoption. The path names no next hop: a next hop equal to the
  prefix with no interface is read by VPP's FIB as a prefix that
  recurses via itself and is forced to drop, which the first lab run
  showed.
- **The driver** (internal/dataplane/vpp/srg.go). The addresses are
  programmed with the group before its state, each in this node's
  table of its instance; the table id never leaves the driver. A
  re-assert is no call and a changed set is one call per address
  that came or went, the new one first (rule 12). A group with a
  local address is refused whole by name without bng_srg's
  `local_address`, and for an instance the UP has no table for.
  `srg_local_addresses` is bng_srg's own answer. The mock holds the
  Srg with its addresses and advertises the bit.
- **The host route** (internal/agent/routing.go, `groupRoutes`). The
  agent hands each local address to the routing stack as one more of
  the group's prefixes: the /32 or /128 in the address's instance
  with its flag and both policies and `advertise_only` set. The
  stack therefore has no code of its own for a local address. The
  FRR driver renders it as an advertised prefix is rendered: a
  `network` line under the policy of the state in force, no
  blackhole static, and `no bgp network import-check` on that
  instance's BGP process, since the kernel holds no route for an
  address only VPP owns. The address's instance is one the group
  waits on before it is ready (ADR 0066).
- **Point 8 is not built here** (Brandon, 2026-12-04, the
  recommendation taken). A group with no logical port cannot exist
  yet: `logical-port` keeps `min-elements 1` and the VPP driver
  refuses a group with none. The `track-logical-port` verifier
  already refuses any count but one. Lifting `min-elements`, the
  driver's refusal and the proof of point 8's refusal land with the
  LNS tunnel group, the first thing such a group can hold (osvbng
  #561).
- **The proof.** tests/43-load-balancing, three cases: "Each Group's
  Local Address Is Held By Both Members Whatever Their State" (the
  core sends an echo to the address through each member's own link,
  the backup one included, IPv4 and IPv6), "The Core's Best Path For
  A Group's Address Is Its Active Member's" and "A Group's Local
  Address Moves With A Switchover In Both Directions". The Go tests
  are `TestGroupLocalAddressesReachEveryMember` (access),
  `TestGroupLocalAddressIsAdvertisedAsItsHostRoute` (agent) and
  `TestSrgLocalAddressesAreHeldWhateverTheState`,
  `TestSrgLocalAddressRefusals` and
  `TestAdoptionKeepsGroupLocalAddresses` (driver).
- **Found on the way.** A capability reply this agent's bindings
  cannot read never arrives as a reply, and the attachment waited
  on it for good: an agent newer than the running plugin, which is
  every `lab-sync` after a capability reply changes. Each capability
  query now ends at five seconds and the plugin is reported not
  available (`queryBounded`, `TestCapabilityQueryIsBounded`).

## The journal

Since ADR 0103 the tunnel's record holds neither its queue nor its
calls: each queued message is a `KIND_L2TP_MESSAGE` record
(`L2tpMessageRecord`: the tunnel's id, the message as sent, its Ns),
keyed `<tunnel id>/m/<Ns>`, and each call in its exchange a
`KIND_L2TP_CALL` record (`L2tpCallRecord`: the tunnel's id and the
call), keyed `<tunnel id>/c/<subscriber key>`. One write appends the
deletions of acknowledged messages, the new messages, the changed
calls and the deletions of calls that left, then the tunnel's record
(`record.go`, `write`), so a crash never keeps a tunnel record ahead
of what it counts. A restore makes each tunnel record whole from them
first (`assemble`): the queue oldest first across the wrap of the
sequence space, Ns read forward from the last message when a tunnel
record was lost behind it, anything of a tunnel with no record
removed, and a record of before ADR 0103 written again in the new
shape (`reshape`). What follows describes the record as a restore
reads it once it is whole. Tests:
`TestAMessageAndACallAreWrittenOnceWhateverTheTunnelHolds`,
`TestARestoreMakesEachTunnelRecordWholeFromItsMessagesAndCalls`, and
every restore case of `record_test.go` and `restore_test.go`, which
run over the new records.

`KIND_L2TP_TUNNEL`, keyed by the tunnel's entity id, body
`L2tpTunnelRecord` (ADR 0070 point 1): the entity id, the role, the
resilience group, the circuit (LNS) or nothing (LAC), the network
instance, both addresses, the peer's port, both tunnel ids, the
tunnel key's other members (the tunnel profile, the client name, the
assignment id), the state (established, or the exchange it is in),
the authentication outcome, the peer's Host Name, Vendor Name and
receive window, Ns, Nr, the unacknowledged queue as sent, whether the
forward resynchronisation was used, when the tunnel was established,
and the calls still in their exchange. The agreed control DSCP joins
with vbng #563. It holds no secret, no profile leaf and no Call
Serial Number counter (choice 3).

`L2tpEvidence` on the session context: the tunnel's entity id, both
session ids, the Call Serial Number, the role, whether the session
sends Ns (LNS), the agreed session DSCP, the connect speeds, the
Private Group ID, the access line values (LNS), the peer's LCP
options from a Set-Link-Info, the disconnect cause code and text
when the session ended, and for an LNS session the PPP link evidence
the pppoe arm holds today (the MRUs, the magics, the authentication
protocol and outcome, the echo values), as one shared message both
arms use (ADR 0072 point 1).

The write order is ADR 0070 point 2 and is the channel's own
discipline: `channel.go` hands a message to the inject only after
`record.go` has appended the record with the new Ns and the queued
message, and sends an acknowledgement only after the record holds
the new Nr and the message's effect.

The Call Serial Number counter is the metadata key
`l2tp/call-serial`, the top of the reserved block. The component
takes the next number from memory and, when the block is used up,
writes the key forward by one block (1024) before giving out a
number from it. A restart or a takeover starts at the stored top:
the numbers a dead leader had reserved and not used are skipped, so
the sequence only rises. The 32 bits wrap after four thousand
million calls and rfc2661 4.4.4 asks only for "a significant period".

Restore, the first act of a new leader for L2TP (ADR 0070 points 5,
6 and 8), in `component.go` after the pipeline's own restore: replay
the tunnel records; withdraw a tunnel still in its exchange (one
StopCCN when the record holds the peer's id) and delete its entity;
for every established tunnel start its goroutine from the record
with its timers re-armed and send a Hello at once; grant the one
forward resynchronisation. A session context whose l2tp evidence
names a tunnel that was withdrawn is terminated through the routine.
The dead list starts empty.

As built (vbng #560, ADR 0084 points 4 and 5):

- **`L2tpEvidence` sits beside the evidence oneof**, as field 23 of
  the session context, not as an arm of it: a LAC session is a
  PPPoE session that was handed off and carries its pppoe arm and
  this together. It holds the role, the tunnel's entity id, both
  session ids, the Call Serial Number, the connect speeds the ICCN
  carried, the Calling Number, Called Number and Sub-Address as
  sent, the Private Group ID, and what became of the proxy LCP and
  proxy authentication AVPs (sent or not sent by a LAC; adopted or
  renegotiated is the LNS's). The provider writes it when the ICCN
  is acknowledged, and the pppoe frontend's `Entity` builds the
  bridge member from it. Whether the session sends Ns, the agreed
  session DSCP, the access line values, the peer's LCP options, the
  disconnect cause and the shared PPP link message are not in it:
  they join with their readers, vbng #561 and #563.
- **The record's `Call` list.** A call is in its tunnel's record
  from the moment it is placed on the tunnel until its ICCN is
  acknowledged: the subscriber key, our session id, the peer's once
  the ICRP is read, the Call Serial Number, and whether the ICRQ
  has left. An established call is not in the list: it lives on its
  session's context, in the evidence. The list is what a restore
  withdraws (ADR 0070 point 5), with the CDN of row S35 when the
  record holds the peer's session id and nothing when the ICRQ never
  left.
- **The state** is `WAIT_CTL_REPLY`, `WAIT_CTL_CONN`, `ESTABLISHED`
  or `STOPPED`, the last being the retention after a StopCCN; a
  tunnel in idle has no record.
- **The queue** is every message that has taken an Ns and is not
  acknowledged, the ones still waiting for the window included, each
  from its L2TP header.
- **The restore.** `Component.Restore` runs after the pipeline's and
  starts nothing: the tunnels it resumed start with `Component.Run`,
  right after the components are ready, and send their Hello then,
  behind what the record's queue still held. A record that is not
  ESTABLISHED is finished inside `Restore`: its calls withdrawn, the
  StopCCN of row S34 when the record holds the peer's id, the entity
  and the record deleted, the id quarantined. A call the record
  still lists and a context also holds as established is kept. A
  handed-off session whose context holds no l2tp evidence, or names
  a tunnel that did not resume, ends through the routine with Lost
  Service. `TestATakeoverResumesAnEstablishedTunnelAndItsSessions`,
  `TestATakeoverWithdrawsACallInItsExchange`,
  `TestATakeoverWithdrawsATunnelInItsExchange`,
  `TestARestoreRemovesWhatItCannotResume`.
- **The profile and the secret across a takeover** (ADR 0084 point
  5). The record holds neither. A resumed tunnel runs under the
  tunnel profile the running tree holds under the record's name; a
  record whose profile is gone is removed with its entity and its
  sessions end. The secret is rebuilt from the configured sets when
  every entry that would open this tunnel names the same one;
  otherwise the tunnel resumes with none and sends no proxy
  authentication AVP for a new session. A tunnel whose secret was a
  RADIUS Tunnel-Password is in that case until vbng #562.
  `TestTheSecretOfAResumedTunnelIsTheOneItsSetEntriesAgreeOn`,
  `TestAResumedTunnelWithoutItsSecretSendsNoProxyAuthentication`.
- **A restored channel's acknowledgements.** After a restore the
  peer's Nr may cover messages of the record's queue that this
  process has not transmitted, the old leader having done so. The
  channel accepts such an Nr for the length of the restored queue.
- **A write that fails ends the tunnel** (ADR 0084 point 4;
  "internal/cp/l2tp" above).
- **Swept at the restore.** An L2tpTunnel entity whose record is
  gone, a crash between the record's deletion and the entity's, is
  deleted by the restore after the records are replayed and the
  handed-off sessions that name no resumed tunnel are ended: every
  `l2tp_tunnel` the server holds that no record names goes, with a
  warning. A record that cannot be resumed (its profile is gone)
  loses only its record in `resume`; its entity goes by the same
  sweep, so the tunnel is deleted after the sessions that name it,
  which the driver requires (bng_l2tp refuses a tunnel that still
  holds sessions and the agent does not retry a deletion).
  `TestARestoreRemovesATunnelEntityNoRecordNames`,
  `TestAnUnresumableTunnelsEntityGoesAfterItsSessions`.

As built (vbng #561, ADR 0087 points 1 and 4):

- **A `ppp` arm, not a shared message.** The session context's
  evidence oneof gains `PppEvidence ppp = 56`: the l2tp profile's
  name, both MRUs, both magics, the authentication protocol and
  outcome, whether IPCP and IPv6CP opened, the echo values and both
  interface identifiers. The names and types are those of the PPP
  fields of `PppoeEvidence`, which keeps its own, so no stored
  PPPoE record changes shape and the fields are named twice in the
  proto. An LNS session carries this arm and its `L2tpEvidence`
  beside the oneof, role LNS; the "one shared message both arms use"
  of the text above was not built. The frontend rebuilds a link from
  the arm with `ppp.Restore`.
- **`L2tpEvidence` gains `send_sequence`** (field 14): the ICCN
  carried Sequencing Required. For an LNS session the evidence also
  holds the tunnel's entity id, both session ids, the ICRQ's Call
  Serial Number, the three numbers and the connect speeds as
  received, the Private Group ID, and ADOPTED or RENEGOTIATED for
  the proxy LCP and the proxy authentication.
- **The record of a tunnel a peer opened** holds its circuit, role
  LNS and the state `WAIT_CTL_CONN` while the SCCCN is awaited. The
  comment of its `Call` list names 7.4.2's wait-connect: a peer's
  call is listed from its ICRP until its ICCN's effect is recorded,
  with our session id and the peer's.
- **The restore of an LNS tunnel.** The record lists only calls in
  their exchange, so a peer's established calls are read from the
  placed L2tpSession entities that name the tunnel. Each is handed
  to the frontend as a restored call with its ids and
  `send_sequence` and no AVP value; the session's own record holds
  what it needs of them. The frontend rebuilds the link of a call
  whose session the pipeline holds and ends a call it holds no
  session for with the CDN of row S35 and its entity deleted (ADR
  0087 point 1). A session on record whose call did not come back
  ends through the routine with Lost Service. A record in
  wait-ctl-conn is withdrawn with the StopCCN of row S34 after the
  sessions placed for it are deleted; a session the record still
  lists in its exchange is withdrawn with the CDN of row S35. An LNS
  record whose circuit is no longer a tunnel group is removed like
  one whose profile is gone. The secret of a resumed tunnel is its
  peer entry's. Every placed L2tpSession whose tunnel no record
  names is deleted ahead of the tunnel entities no record names.
  `TestATakeoverResumesATunnelAPeerOpenedAndItsCalls`,
  `TestATakeoverRebuildsAnLnsSessionFromItsRecord`,
  `TestATakeoverWithdrawsWhatItCannotResumeOfATunnelGroup`,
  `TestATunnelInWaitCtlConnIsWithdrawnWithAStopCcnAtARestore`,
  `TestARestoreRemovesTheSessionsOfATunnelItDoesNotResume`.
- **The window of ADR 0070 point 7 at an LNS.** An ICCN's effect is
  recorded with its acknowledgement, the next message sent or the
  ZLB 100 ms later. A CP that dies inside that time finds the call
  in its exchange at the restore and withdraws it, even where the
  session had already been committed.

## The control channel

One tunnel is one goroutine over one queue. `channel.go` is rfc2661
5.8 and Appendix A as written; what the options section of the note
chose is fixed here as the channel's behaviour:

- A message is queued, journaled with its Ns, then sent. The window
  is the smaller of the peer's Receive Window Size (4 when the AVP
  was absent, never exceeded, L2TP-129, L2TP-130) and the congestion
  window of Appendix A (L2TP-131, L2TP-193).
- The retransmission timer starts at `retransmission-interval`,
  doubles, and stops growing at `retransmission-cap`. A message is
  retransmitted `max-retransmissions` times, or
  `max-retransmissions-not-established` times while the tunnel is
  in its exchange, and the tunnel is cleared when the interval after
  the last one expires (choice 1). A retransmission carries the same
  Ns and the current Nr (L2TP-125).
- A received message whose Ns is the one expected is delivered and
  Nr moves. A duplicate is discarded and acknowledged (L2TP-121). A
  message ahead of the one expected waits for its turn, up to the
  window we advertise, and is acknowledged with the current Nr until
  then (L2TP-SPREAD-11, ADR 0131 point 6: a tunnel's messages arrive on
  several workers). What waits is not journaled: it is not
  acknowledged, so the peer sends it to a new leader again. Past the
  window it is discarded. A ZLB moves neither Ns nor Nr
  (L2TP-122, L2TP-194).
- An acknowledgement rides on the next message queued for the peer,
  or is a ZLB sent 100 ms after the message it answers when nothing
  is queued. The delay is a constant of the component: rfc2661 5.8
  states none, and it only bounds how long a piggyback is waited
  for. It is not waited at all once the peer cannot send: the
  in-order message that makes as many unacknowledged as the Receive
  Window Size we advertised is acknowledged at once, since 5.8 has
  the peer "wait for an acknowledgment that advances the window
  before sending new control messages" (osvbng #964: a window of a
  LAC's ICCNs, which we answer with nothing, waited the whole delay
  with the peer's window shut, one window every 100 ms a tunnel;
  50,000 calls over four tunnels came up at 450 a second with the
  change against 384 without). The count starts over with every
  acknowledgement that leaves. A peer still in its slow start is
  stopped by fewer, which the channel cannot see, and waits for the
  piggyback as before.
- Hello is queued after `hello-interval` with no control message
  received from the peer (ADR 0070 point 4). It carries Session ID
  0 in its header (L2TP-140) and is acknowledged like any message.
- A control message is sent through `Pipeline.InjectEntity` to the
  tunnel's entity with the payload at the L2TP header. The header's
  Tunnel ID is the peer's Assigned Tunnel ID, and 0 until it is
  known (L2TP-59); the Session ID is the peer's Assigned Session ID,
  and 0 for a tunnel message and until it is known (L2TP-67).

As built (vbng #560), the choices the text left to `channel.go`:

- **A message takes its Ns when it is queued**, not when the window
  lets it leave, so the record's queue holds every message with an
  Ns, waiting ones included, and a restore sends them in order. A
  message the codec refuses, or whose record cannot be written, is
  not queued and takes no Ns.
- **One write per received message.** The record of a new Nr is
  written by the next send, which carries the acknowledgement, or
  by the tick that sends the ZLB 100 ms later. The tunnel applies a
  delivery's effect to its own state before it sends the reply, so
  that write holds the effect, as ADR 0070 point 2 asks. A
  duplicate, a message ahead and a received ZLB write nothing.
- **A timeout retransmits the front message alone**, with the
  current Nr, with CWND back at one; the messages behind it leave
  again as the window opens.
- **Appendix A's halving at CWND 1 gives SSTHRESH 0.** The text
  says "one half of CWND" and names no floor, and none is added:
  the window then grows by congestion avoidance from one.
- **The channel has no goroutine, lock or clock.** The tunnel's
  goroutine is its only caller, passes the time to every entry
  point and arms one timer from what the channel says is next.
- **The counters** are the tunnel's `control-sent` (first
  transmissions, no ZLB), `control-received` (in-order deliveries,
  no ZLB), `retransmissions` (timer driven), `duplicates` and
  `out-of-order`.
- **Hello** (ADR 0084 point 11). The interval runs from the last
  well formed control datagram from the peer, a ZLB and a duplicate
  included, on an established tunnel only. Data does not count
  (reading 20).
- **An inject that fails** is counted (`inject-failures`) and the
  message is left to its retransmission.
- **Tunnel authentication as the initiator only.** The responder's
  half of the paragraph below, the SCCRP's Challenge and the peer
  that does not challenge, is vbng #561's.

As built (vbng #561, ADR 0087 points 13, 14 and 19), the responder's
side of the channel:

- **The responder's tunnel authentication.** A peer entry with a
  secret makes our SCCRP carry a Challenge, with the Challenge
  Response to the peer's when its SCCRQ carried one, and the SCCCN
  must answer ours: an absent or wrong response is the StopCCN of
  row S5. A peer that holds the secret and does not challenge is
  answered and challenged all the same. A peer's Challenge on an
  entry with no secret is row S7.
  `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`,
  `TestAWrongChallengeResponseRefusesTheTunnel`,
  `TestAPeersChallengeIsRefusedWithoutASecret`,
  `TestAPeerEntrysHostNameAndSecretHoldItsTunnels`.
- **Nothing answers an SCCRQ before its record and its entity.** The
  tunnel writes the record, applies the L2tpTunnel with the peer's
  id and port to every member, then sends the SCCRP or the StopCCN
  (ADR 0073 point 5). A refusal is therefore a tunnel that lives one
  retention. `TestAnSccrqIsNotAnsweredWithoutItsRecordAndItsEntity`.
- **A stalled exchange is cleared after one cycle** (point 13).
  rfc2661's retransmission covers a message that is not
  acknowledged. A peer that acknowledges our SCCRQ, SCCRP, ICRQ or
  ICRP and never sends the exchange's next message is covered by
  nothing, so the answer is given one full retransmission cycle at
  `max-retransmissions-not-established`, 7 s at a count of 2 and
  47 s at the default, counted from the peer's acknowledgement and
  armed once. A tunnel is then cleared with the StopCCN of row S42
  and kept for the retention; a call with the CDN of row S43, its
  tunnel standing. For a tunnel or a call we originated the
  candidate fails as after an exhausted exchange (ADR 0076 point 6)
  and the LNS enters its dead time with the reason
  `EXCHANGE_STALLED` (point 20). `retransmissions-exhausted` is not
  counted for a stall.
  `TestATunnelWhosePeerAcknowledgesAndNeverAnswersIsClearedWithAStopCcn`,
  `TestACallOfOursWhoseIcrqIsAcknowledgedAndNeverAnsweredIsClearedWithACdn`,
  `TestAPeersCallWhoseIcrpIsAcknowledgedAndNeverAnsweredIsClearedWithACdn`,
  `TestAnLnsThatAcknowledgesAndNeverAnswersIsMarkedDeadAndTheSessionMovesOn`,
  `TestTheGoroutineOfATunnelWhosePeerFellSilentNeverSpins`.
- **Tunnels that never established are capped per tunnel group**
  (point 14). Per tunnel group circuit, the tunnels a peer opened
  that are still held and were never established are counted:
  those in wait-ctl-conn and those kept for the retention of a
  refusal, a stall or a withdrawal. At the tunnel profile's
  `tunnel-limit`, 65535 when unset, a further SCCRQ is dropped and
  counted (`sccrq-not-established-limit`) with nothing sent, no id
  taken and nothing written. The cap is tested after the match to
  an existing tunnel, so a retransmitted SCCRQ is still its tunnel's
  duplicate, and before the tie breaker, so a dropped SCCRQ makes no
  tunnel of ours discard itself. With `tunnel-limit` 1 one refused
  SCCRQ therefore holds the circuit closed for the retention. A
  tunnel kept only for a refusal does not count toward the limit of
  row S2, which counts the tunnels in service with one peer address
  in the instance, of both roles.
  `TestATunnelGroupHoldsNoMoreUnestablishedTunnelsThanItsTunnelLimit`,
  `TestATunnelKeptForARefusalDoesNotCountTowardThePeersTunnelLimit`.
- **One idle rule for both roles** (point 19). A tunnel a peer
  opened is closed with a StopCCN when its last call clears, at once
  or after `idle-timeout`, as one we opened is. Before its first
  call it is left to the LAC and to Hello, and a resumed tunnel with
  no call takes the rule at its resume. A tunnel a peer opened never
  marks a dead peer.
  `TestATunnelAPeerOpenedIsClosedWhenItsLastCallClears`,
  `TestClosingATunnelSendsAStopCcnAndKeepsStateForTheCycle`.

The three state tables, with what this design fixes in each row, and
the result and error codes are the next three sections. Tunnel
authentication (`auth.go`): a tunnel with a secret sends a Challenge
of 16 random octets in its SCCRQ as initiator and in its SCCRP as
responder and requires the Challenge Response in the reply
(L2TP-98, L2TP-99); a tunnel with no secret sends none and answers a
peer's Challenge with a StopCCN. A responder whose peer holds the
secret and does not challenge (xl2tpd's default) still answers the
peer's SCCRQ and still challenges it. The tie breaker
(L2TP-55 to L2TP-58) is sent in every SCCRQ as 8 random octets, and
a retransmitted SCCRQ is matched to the tunnel it opened by the
peer's address and port and its Assigned Tunnel ID, never opened
twice.

Ids (`call.go`, `tunnel.go`): tunnel ids and session ids are random,
non zero, unique per network instance and local address (tunnel) and
per tunnel (session), chosen by the CP, and an id released is held
out of use for the retention of choice 1 (L2TP-191; rule 5).

## A LAC session, step by step

1. PADI to authentication as today. The group was placed at the PADO
   (ADR 0065). Admit returns a result with tunnels, from RADIUS, the
   LOCAL user's `tunnel-set` or, when AAA named none, the circuit's
   LAC binding (ADR 0075 point 11; the two never mix).
2. The pppoe frontend calls `HandOff` with its link record and holds
   the authentication reply (ADR 0077 point 2). On a circuit with no
   LAC binding, or with no set whose type has a provider, the result
   is treated as an Access-Reject.
3. Commit installs the PppoeSession on every member of the group
   with no addressing, no NAT, no handoff member and the echo
   offload off (L2TP-TR-24, R-28). Accounting starts as for any
   session.
4. The provider orders the sets (`select.go`): preference levels
   lowest first, within a level the candidate with the fewest
   sessions from this CP, ties by a rotation per admission; a
   candidate in its dead time is skipped unless every candidate is,
   in which case the one whose dead time ends soonest is tried,
   once for the session (ADR 0076 points 1, 2, 6 and 7; ADR 0084
   point 3).
5. It finds the tunnel by the key (reading 4) or opens one: the
   tunnel's local address is the group's in the binding's instance,
   of the endpoint's family, and a group with none there is the
   refusal of ADR 0069 point 3. The record is written, the
   L2tpTunnel is applied to every member, then the SCCRQ leaves.
   Sessions that arrive for a tunnel in its exchange wait on it.
6. ICRQ (the Call Serial Number of choice 3, the Calling Number,
   Called Number and Sub-Address by their formats, Bearer Type with
   neither bit, the Access Line AVPs the session holds filtered by
   `access-line-avps`, the Session DS AVP when `session-dscp` is
   set), ICRP, ICCN (Tx and Rx Connect Speed, Framing Type sync,
   the proxy LCP and proxy authentication AVPs by their leaves and
   choice 4, hidden by `avp-hiding` when the tunnel has a secret,
   withheld for a PAP password on a secretless tunnel unless
   `proxy-authentication-cleartext`, LCP Want Options and Allow
   Options by `send-lcp-options`, Private Group ID when the set has
   one).
7. When the ICCN is acknowledged the provider calls `Established`
   with the bridge member: the session context gains its l2tp arm,
   the PppoeSession is applied again with the member, and the
   frontend sends the held PAP Ack or CHAP Success. From here every
   PPP frame of the session is bridged by the UP.
8. A failed candidate (retransmission exhausted, a StopCCN during
   the exchange, failed tunnel authentication, a CDN to our ICRQ)
   moves the session to the next one; the first three put the peer
   in its dead time, the CDN does not (ADR 0076 point 6). A set
   exhausted is `Ended` with Lost Service (ADR 0084 point 2), the
   frontend sends a Terminate-Request with no verdict and the PADT,
   and accounting stops.
9. The end. A CDN or a StopCCN from the LNS, or a tunnel cleared by
   exhaustion, is `Ended`: the routine terminates the session with
   the cause read from the result code, and from the rfc3145 AVP
   once vbng #563 reads it, and the frontend's Ending sends one LCP
   Terminate-Request and then the PADT (ADR 0084 point 13). A PADT,
   a Disconnect-Request, a
   `clear-sessions` or a session timeout runs the routine, which
   calls `Release`, and the provider sends the CDN. An empty tunnel
   is closed with a StopCCN unless `idle-timeout` holds it.

As built (vbng #560, ADR 0084), step by step where the build read
the text or stopped short of it:

- **Step 1.** The circuit's set reaches Admit through the provider's
  `CircuitTunnels` and the LOCAL user's through the aaa component
  ("The handoff"). RADIUS names no set until vbng #562.
- **Step 4, the selection's readings.** The session count of an LNS
  is every session from this CP to that address in the instance,
  over all groups and tunnels, the calls waiting on a tunnel in its
  exchange included, so a burst on a fresh box is spread and not
  sent to one LNS. A set whose endpoint is not an address literal is
  never a candidate and is counted (`endpoint-not-an-address`). When
  every candidate is dead the one whose dead time ends soonest is
  given once per session; when it fails the set is exhausted. A dead
  peer that answers that try stays listed for its dead time, and one
  that fails again takes a new end. A `dead-time` of zero marks no
  peer.
- **Step 5, the limits.** A tunnel at its `session-limit` is full
  and a second of the key is opened while the tunnels to that LNS
  address in the instance, whatever their key and group, are under
  `tunnel-limit` (ADR 0084 point 6); past it the candidate is
  unavailable for this session, which moves on with no dead time.
  The capability refusals of "The contract" are made here, by name,
  before the tunnel's record is written. A tunnel that had already
  left service when it was handed the call, the provider not having
  heard yet, is no failed candidate: the session is placed on the
  same candidate again, so the subscriber of a one-LNS set does not
  fail when its handoff races the idle close of an empty tunnel.
- **Step 6, the ICRQ and the ICCN.** The tunnel adds the Assigned
  Session ID, the Call Serial Number and Bearer Type to the ICRQ
  and Framing Type to the ICCN; the provider gives the rest. The
  three numbers expand over the aaa component's username-format
  variables, and a format that expands to nothing sends no AVP, as
  an unset leaf. The connect speeds are the profile's; no Access
  Line AVP, no DS AVP and no rfc3437 AVP is sent yet (vbng #563).
  The proxy authentication AVPs are hidden when the tunnel has a
  secret and `avp-hiding` is PROXY_AUTHENTICATION. A PAP session
  gets none when the Response would travel in clear, on a tunnel
  with no secret or with `avp-hiding` NONE, unless
  `proxy-authentication-cleartext` is true (ADR 0084 point 11), and
  none on a resumed tunnel that lost its secret. Client-Auth-ID
  replaces the profile's Host Name in the SCCRQ, and Server-Auth-ID
  is held against the SCCRP's.
- **Step 7.** `Established` is given a fill, not a member ("The
  handoff", vbng #557): the provider writes the l2tp evidence, the
  core applies the entity again and the frontend sends the held
  reply. An `Established` the core refuses or cannot apply releases
  the call with a CDN, result 3, and ends the session with Lost
  Service.
- **Step 8.** What fails a candidate, beside the text's four: an
  LNS without sync framing (reading 25), a tunnel that closed under
  a waiting call, the limits of step 5, and a local failure (the
  journal, the entity, the ids, the serial counter, the AVPs). None
  of these marks the peer dead. A set exhausted, and a handoff that
  cannot start, are counted as `handoffs-failed`.
- **Step 9.** The cause of a session the far end ended is the
  Result Code's: 1 and 7 Lost Carrier, 3 Admin Reset, every other
  code Lost Service, the reserved 0 bngblaster sends included (ADR
  0084 point 10). The CDN we send carries result 1 for Lost Carrier
  and User Request and 3 for every other cause, and no rfc3145 AVP
  yet. A second `Open` for a key the provider still holds clears
  the first's call first. The `clear` action ends every session of
  the tunnel with Lost Service and answers with their count.
- **One provider goroutine.** `Established`, a record and an apply,
  runs one session at a time for every tunnel of the CP. Its rate
  has not been measured.

## An LNS session, step by step

1. A message with tunnel id zero to a tunnel group's address from
   one of its peers reaches the component with the circuit and the
   peer's address and port (ADR 0080 point 1). The component checks
   the Host Name the peer entry requires, the tunnel limit per peer
   and the Protocol Version, in that order.
2. It allocates the tunnel id, writes the record, applies the
   L2tpTunnel to every member of the circuit's group with the peer's
   id and port, then sends the SCCRP (ADR 0073 point 5), or a
   StopCCN from a tunnel that lives for one retention. The SCCCN
   completes authentication and the tunnel is established.
3. An ICRQ is accepted unless the session limit is reached or the
   group is not served; the ICRP carries our session id and the
   Session DS AVP by ADR 0078 point 8. The ICCN is read: Sequencing
   Required, the connect speeds, the proxy AVPs, the rfc3437 AVPs,
   the Private Group ID; the ICRQ's Access Line AVPs become the
   session's evidence.
4. The frontend creates the PPP link with the l2tp profile's leaves
   and inputs: `max-mru` as the ceiling, ACFC accepted and never
   applied, PFC rejected, and the proxy record with ADOPT or
   RENEGOTIATE (ADR 0077 points 6 to 8). PPP frames arrive as
   `PROTOCOL_PPP` with the session's arrival and are sent with
   `InjectEntity` to the session's entity.
5. Authentication runs through Admit as for a PPPoE session, with
   the tunnel attributes of ADR 0074 point 9 in the request. The
   subscriber key is the circuit and the tunnel's and session's ids;
   the session context carries no MAC and no VLAN (ADR 0071 point
   2). A result with tunnels is a Reject: an LNS has no handoff.
6. IPCP and IPv6CP as for PPPoE; Commit installs the L2tpSession,
   which the frontend's `Entity` builds, on every member, with the
   echo offload on. When LCP opened after a negotiation and the ICCN
   carried Want or Allow Options, the Set-Link-Info is sent (ADR
   0077 point 10).
7. The end. The PPP engine's finish, a timeout or an administrative
   end runs the routine; the frontend's Ending sends the CDN with
   the result code and the rfc3145 AVP for a PPP reason. A CDN or a
   StopCCN from the LAC, or exhaustion, terminates through the
   routine with no CDN in answer (rfc2661 has no reply to a CDN;
   L2TP-RAD-46 and 47's "respond with a CDN" is rfc2809's wording
   for the disconnect itself).

As built (vbng #561, ADR 0087), step by step where the build read
the text or could not build it as written:

- **Step 1.** The message reaches the provider goroutine ("The
  pieces"). A duplicate of an SCCRQ already answered is matched to
  its tunnel and acknowledged. Otherwise the peer entry that holds
  the source address is found (none is the drop
  `sccrq-no-peer-entry`), the cap on tunnels that never established
  is tested (point 14), then the tie breaker against a tunnel of
  ours to that peer still in wait-ctl-reply (row C8), and then the
  step's three tests in its order: the Host Name the entry requires
  (row S1, counted as `tunnels-refused`), the tunnel limit (row S2),
  the Protocol Version (row S3). After them a Challenge with no
  secret (row S7), the codec's rows S11 to S14 and an Assigned
  Tunnel ID of 0 (row S13). An SCCRQ with no Protocol Version AVP is
  row S14, a missing AVP, not row S3. The tunnel limit counts the
  tunnels in service with one peer address in the instance, of both
  roles. A tunnel group no tunnel can be made for (a member's
  capability, no local address of the peer's family, a profile the
  tree does not hold, no id free) drops the SCCRQ and sends nothing.
- **Step 2.** As written, and the refusal's tunnel is made the same
  way: the record, the entity, then the StopCCN. Tunnel
  authentication and the stalled exchange are in "The control
  channel".
- **Step 3.** An ICRQ is refused with a CDN on a tunnel that is not
  established (row S38), with no frontend attached (row S39), at the
  session limit (row S23), malformed (rows S12 to S14), with an
  Assigned Session ID of 0 or one another call of the tunnel has
  (rows S13 and S41), and with no session id free. The ICRP carries
  our session id and no Session DS AVP yet (vbng #563). The ICCN is
  read for Sequencing Required, the connect speeds, the proxy LCP
  and proxy authentication AVPs and the Private Group ID; the
  rfc3437 AVPs and the ICRQ's Access Line AVPs are not read yet
  (vbng #563). Proxy authentication is handed on only when the type
  is CHAP or PAP and every AVP rfc2661 4.4.5 requires with it came.
  When the ICCN is accepted the component applies the L2tpSession to
  every member with both session ids, the `ac_id`, the group, the
  tunnel and `send_sequence`, no addressing and the echo offload
  off, and only then tells the frontend (point 1). An entity that
  cannot be applied is the CDN of row S40. A call whose ICRP is
  acknowledged and whose ICCN never comes is cleared by the stall
  rule (row S43).
- **Step 4.** The link takes `max-mru` as its ceiling, the tunnel
  profile's `host-name` as the CHAP Name (point 7) and
  `ReceivesCompressed`: ACFC is acknowledged and asked for (point
  9), never applied, and PFC is rejected. A call whose l2tp profile
  or resilience group the tree no longer holds is ended with a CDN.
  The link opens when the call is established, except where opening
  would authenticate at once, which is adopted authentication or
  adopted LCP under authentication NONE: Admit needs a frame's
  context, so such a link opens on the session's first frame, and a
  peer that sends none within `max-configure` restart intervals is
  ended with a CDN, result 1, counted as `refused: no frame before
  the link opened` (point 17). The driver writes the session's
  `ac_id` into the circuit of every punt it raises, so a frame
  reaches the frontend through `HandlePunt` like any other, and the
  punt workers queue it by its tunnel and session (points 2 and 3).
  Frames leave through `InjectEntity` to the session's entity from a
  two octet Protocol field. A frame that names no session the
  frontend holds is dropped and counted, or rebuilds the link of a
  session on record after a restart.
- **Step 5.** The client identity is the tunnel's entity id and our
  session id, so the subscriber key is the circuit and those. The
  session has no MAC: no Calling-Station-Id is sent in the
  Access-Request or in any accounting record, and the `mac-address`
  format variable expands to nothing, so an LNS session's username
  comes from `peer-id` (point 5). The tunnel attributes of ADR 0074
  point 9 are not in the request yet (vbng #562). Adopted
  credentials go to the same Authenticate stage as the peer's own.
  `TestAnLnsSessionAuthenticatesThroughThePipeline`,
  `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`,
  `TestCallingStationIdIsNotSentForASessionWithNoMac`,
  `TestAccountingOfASessionWithNoMacCarriesNoCallingStationId`,
  `TestMacAddressVariableExpandsToNothingForASessionWithNoMac`.
- **Step 6.** Our IPCP address is the first `ipv4-address` of the
  circuit's `unnumbered-interface`; with none the session has no
  IPv4 and lives on IPv6 or is closed. IPv6 is offered when the
  profile serves it, the peer's MRU is at least 1280, every member
  advertises `ipv6` and `nd_offload` and the session has a SLAAC
  prefix source; otherwise its IPv6 half is refused and counted. Our
  interface identifier is the EUI-64 of the group's virtual MAC, and
  the one suggested to the peer is the Accept's Framed-Interface-Id
  or random (point 5). Commit runs at the first NCP's Configure-Ack
  and asserts again at the second. The entity then carries the
  addressing, the services, `ppp_mtu` (the peer's MRU), the echo
  offload with both magics when `echo-interval` is not zero, and
  with IPv6CP Opened the next hop and `ipv6_ra`: the profile's RA
  leaves and one prefix, the SLAAC /64 with A set and L clear, M and
  O clear. The UP sends that RA (point 6, "The driver"). A Router
  Solicitation is not answered and in-band DHCPv6 is not served: a
  punted IPv6 datagram is dropped and counted (point 16, vbng #593).
  The session context carries the `ppp` arm and its `L2tpEvidence`,
  role LNS. No Set-Link-Info is sent yet (vbng #563). An install the
  core refuses leaves the Configure-Ack unsent, and the peer's
  retransmitted request tries it again.
  `TestTheNetworkPhaseServesTheFamiliesItCan`,
  `TestL2tpSessionEntityCarriesTheEchoOffload`,
  `TestTheLinksRaTakesTheProfilesRouterLifetime`,
  `TestAnInstallThatFailsIsTriedAgainByThePeersRetransmission`.
- **Step 7.** `Ending` sends the CDN through the component: result 1
  for Lost Carrier and User Request, 3 for every other cause (row
  S25), and no rfc3145 AVP yet (vbng #563). A session that ends
  before Commit is ended by the frontend itself, and the component
  deletes the entity it applied with the call. A client's
  Terminate-Request does not end the session at once (point 21).
  The link acknowledges it and goes to Stopping (rfc1661 4.1), the
  frontend records that the peer asked, and the session ends, with
  the CDN, at This-Layer-Finished one `restart-timer` later: 3 to
  4 s at the default, the frontend's tick being one second. It ends
  sooner when the peer's own Terminate-Ack or the LAC's CDN arrives
  first, the CDN ending it once and with none in answer. In the
  pause the entity stays on the members and accounting runs, and a
  second Terminate-Request is acknowledged and does not extend it.
  The cause is User Request. Two limits stand. A Terminate-Request
  before LCP is Opened follows rfc1661's table, and the link keeps
  negotiating. A CP restart inside the pause loses the pause, and
  the session then ends by echo failure. A CDN or a StopCCN from
  the LAC, a `clear` and exhaustion end the session through the
  routine with no CDN in answer and no Terminate-Request, the link
  having gone with the call; the cause is read from the Result Code
  as at a LAC, and the routine's Stop carries it. The tunnel then
  takes the idle rule (point 19). The log line of an ended call or
  session, in both roles, carries `by` as its last attribute, what
  ended it. `TestEndingSendsACdn`,
  `TestAClientsTerminateRequestEndsTheLnsSessionWithACdn`,
  `TestAClientsTerminateRequestIsAcknowledgedOneRestartTimeBeforeTheCdn`,
  `TestACdnFromTheLacInsideThePauseAfterATerminateRequestEndsTheSessionOnce`,
  `TestACdnFromTheLacEndsTheLnsSessionWithAStop`,
  `TestTimersEndALinkWhosePeerStopsAnswering`,
  `TestTheEndOfAnEstablishedCallSaysWhatEndedIt`,
  `TestTheFarEndsLineKeepsItsAttributesInTheOrderTheSuitesMatch`.
- **After a CP restart** the calls come back as "The journal" says:
  a session on record has its link rebuilt with `ppp.Restore`
  (`sessions-rebuilt`), at the restore or by its first frame.
  `TestATakeoverRebuildsAnLnsSessionFromItsRecord`.
- **The punt protocol.** L2TP is no identity of `punt-protocol`
  (point 8, "The tree").

## The driver

`internal/dataplane/vpp/l2tp.go`. An L2tpTunnel, an L2tpSession and
the handoff member of a PppoeSession are each one upsert; a
re-assert that changes nothing is no call (rule 12). The driver
keeps the handle each add returned, per VPP life, and uses it for
two things that never leave it (rule 5): naming the other plugin's
object in a bridge (ADR 0079 point 5), and resolving a punt
descriptor's handle to the entity id of the arrival. A handle it
cannot resolve is dropped and counted, never sent with an empty
identity. A redirected packet whose tunnel's or circuit's group is
backup on this member is dropped and counted at the same edge that
drops a backup port's punts today (ADR 0080 point 7); the gate reads
the group from the entity.

A `CpFrame` with a tunnel or session target is written to the egress
ring with the handle and its kind; a frame for an entity the driver
does not hold is refused to the CP by name. The capability bits of
the contract table are read from bng_l2tp's capability query and
from bng_srg's for the local address; with the plugin absent every
L2TP bit is false and the entities are refused. `SessionCounters`
serves the L2tpSession kind from bng_l2tp's per-session counters.
The mock dataplane holds the same entities and refusals for the
component's Go tests.

As built (vbng #559). `internal/dataplane/vpp/l2tp.go` holds the
entities and `client_l2tp.go` the binapi, on bindings `make binapi`
made from the osvbng-vpp pin; launch.go enables `bng_l2tp_plugin.so`
under the BNG profile beside the two session plugins. What the text
left open, and where the code goes further than it:

- **The handles are one VPP life's.** A new life clears them with the
  groups and the gates; adoption after an agent restart reads the
  tunnel, session, circuit and group dumps and keeps each as an
  orphan the first apply of the same identity claims with no call. A
  bridged session's tunnel half is claimed through its PppoeSession,
  by the index bng_pppoe's dump says the access half names.
- **What changes in place and what does not.** A tunnel's table, local
  address, local id and peer address are its identity (rfc2661 8.1:
  the addresses "MUST remain static"), so an entity that changes one
  is refused by name and the CP names a new tunnel with a new entity.
  The peer's id and port once learned, DF, the checksum, the DSCP and
  the rate are the one add. An LNS session or a circuit whose key
  changes (another local id, another local address) deletes the old
  object before the new add, the subscriber's addresses being routed
  to one session at a time.
- **The LAC session.** The three calls of the plugins' order, each
  skipped when it would change nothing: a session the driver already
  holds has its index, a bridge already as wanted is not re-added, an
  access half already naming the bridge is not re-sent. The member
  leaving is the access half's add without it, then the tunnel half's
  delete; another local id is the new tunnel half, the access half
  naming it, then the old half's delete; a delete is the access half
  first. A handed-off session carrying an address, a clamp, an echo, a
  framed route or a link RA is refused by name before bng_pppoe would.
- **The gate's group.** A tunnel's control and its sessions' PPP are
  gated by the tunnel's group; a first SCCRQ by the group whose local
  addresses hold the circuit's table and address
  (`L2tpTransport.local_address` is one of them). A group the driver
  does not hold gates nothing. Dropped arrivals are `backup_drops`,
  unresolved handles `l2tp_unresolved`, both in the punt show.
- **The inject checks the protocol against the target**: a tunnel
  takes `PROTOCOL_L2TP`, a session `PROTOCOL_PPP`, anything else is
  refused by name before the ring.
- **The Hello.** Nothing L2TP without bng_l2tp's `control_punt`; the
  LAC with `lac_bridge`; the LNS and `TRANSPORT_L2TP` with `lns`; the
  four bits from the plugin. `qos_policer` and `qos_scheduler` now
  also need bng_l2tp's, since it terminates sessions.
- **The echo gate and the timeouts.** `bng_l2tp_group_set_backup`
  follows the group beside bng_pppoe's gate, one call per change; the
  keepalive event is the session's `SessionEvent` by its entity id.
- **An LNS session's `ipv6_ra` is refused by name.** bng_srg's RA
  sender frames an RA on a circuit with a MAC, and a session in a
  tunnel has neither; the CP can send its RA as PPP to the session
  entity. vbng #561 decides which, with the LNS's IPv6.
- **The MRU** of an LNS session with `ppp_mtu` unset is rfc1661 6.1's
  default, 1500.
- **The mock** records the L2TP entities and refuses what the driver
  refuses for ordering (a session or a member before its tunnel, a
  frame to an entity not held) and L2TP in a punt list. Its default
  Hello advertises no L2TP, as the compose rig drives none; a
  component test stages the bits.

As built (vbng #560, ADR 0084 point 9), what the first tunnels on a
lab found:

- **The addressless PppoeSession is accepted.** The driver refused a
  PppoeSession with no address in either family, which is exactly
  what the handoff installs first (step 3 of the LAC session).
  bng_pppoe always held such a session ("IPv4, IPv6, both, or
  neither yet"); the refusal was the driver's own and is gone. Such
  a session routes nothing and its PPP control is punted; the member
  arrives as a change in place.
- **A held tunnel's arrival carries the sender.** With shm version 3
  the descriptor of a tunnel's control message carried the handle
  alone and the sender rode only a tunnel id zero punt, so
  `L2tpArrival.peer_port` was zero for an SCCRP, the tunnel learned
  no port, the entity kept `peer_port` zero and the UP sent to 1701
  whatever the LNS had answered from. bng_l2tp now writes the sender
  in front of a tunnel's control message as it does for a circuit's
  (vbng-vpp #53), the driver reads it into `peer_address` and
  `peer_port` for both kinds, and the region's version is 4: an
  agent and a plugin of different versions refuse each other by
  name, since a version 3 message read as version 4 would take the
  L2TP header for an address.
  `TestAHeldTunnelsArrivalCarriesTheSendersPort`, in either family.
- **The learned port is one add.** The port comes back on the same
  entity and is one add on the tunnel's index, never a delete and
  an add, so the tunnel's sessions and the handle its arrivals
  resolve by stay; the same entity again is no call (rule 12).
  `TestL2tpPeerPortChangesInPlace`. On the lab the tunnel reads
  `peer-port` 1701 in state and in `show bng_l2tp tunnels`, the
  port bngblaster answers from; an LNS on another port is a Go
  test's (L2TP-184, unproven on the rig).

As built (vbng #561, ADR 0087), what the first terminated sessions
needed. The mock holds the same refusals:

- **The session's punt carries its circuit** (point 2). `ac_id` is
  the driver's own record of the session and no plugin argument: a
  PPP punt of the session leaves with `circuit.ac_id` set to it
  beside the two entity ids of the arrival, and with no peer address
  or port. An L2tpSession with no `ac_id` is refused by name. An
  apply that changes only `ac_id` is no call.
  `TestL2tpArrivalResolvesTheHandleToTheEntityId`.
- **The addressless apply** (point 1). The refusal of an L2tpSession
  with no address in either family is gone, as the PppoeSession's
  went with vbng #560. The first apply is one `bng_l2tp_session_add`
  with both ids, the group and the MRU; the second, with the
  addressing, the services and the echo, is one add on the same
  index and no delete (rule 12). An addressless session that
  carries a framed route, a policer or an enabled echo offload is
  refused by name; an MSS clamp, a scheduler, `send_sequence` and
  `session_dscp` are accepted on it.
  `TestL2tpSessionWithNoAddressIsInstalledThenAddressedInPlace`,
  `TestL2tpSessionIsOneUpsert`, `TestL2tpRefusalsByName`.
- **The link RA** (point 6; bng_srg 1.7, vbng-vpp #56). The refusal
  of `ipv6_ra` on an L2tpSession is gone. After the session's add
  the driver issues one `bng_srg_ra_config` with `l2tp_link`, the
  session's plugin index and its `srg_id`; the index never leaves
  the driver (rule 5). A re-assert is no call, a changed RA or group
  is the one add, the entity again without `ipv6_ra` is the one
  delete, and a session's delete clears its RA first, then the
  session. An unset `ipv6_ra.mtu` sends the session's `ppp_mtu`, the
  peer's negotiated MRU, a session having no interface whose IPv6
  MTU it could mean (point 15). Refused by name: `ipv6_ra` with no
  `ppp_mtu`, with no `srg_id`, with no address in either family, or
  on a bng_srg that does not answer `ra_l2tp_link`. No Hello bit
  follows `ra_l2tp_link`: `nd_offload` is what the CP reads, and the
  driver's refusal is the only line for a build without it. A failed
  RA add leaves the session programmed and is tried again by the
  next apply. `TestL2tpSessionProgramsTheLinkRaAfterTheSession`,
  `TestL2tpLinkRaFollowsTheSessionsGroupAndIdentity`,
  `TestL2tpLinkRaFailureIsRetriedAndNeverOutlivesItsSession`,
  `TestL2tpLinkRaRefusalsByName`, `TestSrgRaConfigEncodesAnL2tpLink`.
- **The adoption's one clear.** bng_srg dumps no link RA. After an
  agent restart a claimed session issues no session call and exactly
  one RA call: the add when its entity carries `ipv6_ra`, a delete
  under the adopted index when it does not. bng_l2tp gives a freed
  index to the next session, so an RA left behind would reach
  another subscriber; a PPPoE link's key is not reused that way. A
  clear that fails is issued again by the next apply or by the
  session's delete.
  `TestL2tpAdoptionClaimsTheSessionAndAssertsTheLinkRa`,
  `TestL2tpAdoptionWithoutIpv6RaClearsTheLinkRaOnce`,
  `TestL2tpAdoptionsFailedClearIsRetriedByTheApplyAndByTheDelete`,
  `TestL2tpAdoptionOnABngSrgWithoutTheL2tpLinkClearsNothing`.
- **The Hello** (point 12): the LNS technology and the L2TP
  transport need bng_l2tp's `control_punt`, `lns` and
  `lcp_echo_offload` together ("The contract").
- **A group with no logical port** is programmed with no circuit and
  moves by the CP's request alone ("The contract").
- **The mock** refuses an L2tpSession with no `ac_id`, an addressless
  one with a framed route, a policer or the echo, and `ipv6_ra`
  where the driver does, `nd_offload` standing in for
  `ra_l2tp_link`. It raises no punt of its own: a test builds the
  frame with the circuit and the arrival.
  `TestMockRefusesAnL2tpSessionWithNoCircuitOrWithServicesBeforeItsAddress`,
  `TestMockRefusesAnL2tpSessionsIpv6RaWhereTheDriverDoes`.

## bng_l2tp (osvbng-vpp)

The shape is ADR 0079's and ADR 0080's; this section fixes what they
leave to the design. Written for a public reader, Apache-2.0, every
branch citing rfc2661 or the RFC that governs it.

| File | Nodes | Job |
| --- | --- | --- |
| `bng_l2tp.h`, `bng_l2tp.c` | - | The tunnel and session pools, the bihash, the tracked forwarding object per tunnel, owner choice, the affinity header: arriving worker, handoff to the owner for stateful sessions |
| `bng_l2tp_api.c`, `bng_l2tp.api` | - | Tunnel and session upserts and deletes, the capability query, the dump, under the barrier |
| `bng_l2tp_input.c` | `bng-l2tp-input4`, `bng-l2tp-input6` | The one input on UDP 1701: the header by its bits, the lookup and the peer check, the IPv6 zero checksum drop, control to the filter and the punt, data to decap or to the bridge |
| `bng_l2tp_encap.c` | `bng-l2tp-encap4`, `bng-l2tp-encap6` | An LNS session's downstream from its DPO: the checks bng_pppoe's encap makes, the policer and scheduler on the owner, the outer headers |
| `bng_l2tp_bridge.c` | `bng-l2tp-bridge-encap` | A LAC session's upstream PPP frame from `bng-pppoe-input`: 0xFF 0x03, the data header, the outer headers |
| `bng_l2tp_cp.c` | `bng-l2tp-cp-encap` | A `CpFrame` for a tunnel (control) or a session (PPP) from `bng-punt-egress` |
| `bng_l2tp_echo.c` | a process node | The offloaded LCP echo of an LNS session, gated by the session's group |
| bng_pppoe `bng_pppoe_bridge.c` | `bng-pppoe-bridge-encap` | A LAC session's downstream PPP frame: the PPPoE header, the downstream policer and the scheduler's enqueue |

**The tables.** One bihash with a 32 octet key, so one key shape
serves both families: the fib index, the family, the local address, the
local tunnel id and the local session id, with session id zero for
the tunnel's own entry. A data packet takes one lookup, by its
session; the session entry holds the tunnel's index and the tunnel's
line is prefetched with the session's. A control packet takes one
lookup by its tunnel. A tunnel id zero packet takes none of these:
its destination and fib index are looked up in a second, small
bihash of the L2TP-transport circuits' local addresses, and its
source is tested against that circuit's peer prefixes, a vector
scanned in order (a tunnel group lists a handful of LACs).

**Decap.** The order of the checks on a data packet: Ver (dropped
and counted when not 2, L2TP-11), the lookup, the peer's address and
then its port once learned (L2TP-185), over IPv6 the zero checksum
(L2TP-U6-3), then the header's optional fields by their bits: Length
skipped, Ns and Nr skipped, the offset pad skipped (L2TP-4 to
L2TP-17). The PPP receive rule of ADR 0079 point 4. An LNS session
then runs bng_pppoe's input rules on the inner packet: the source
check against the session's addresses and prefixes, the MSS clamp,
the upstream policer on the owner, the counters, and IPv4 or IPv6 to
`ip4-input` or `ip6-input` in the session's table. An LCP echo the
offload owns is consumed; any other PPP protocol is punted as
`PROTOCOL_PPP` with the buffer at the protocol field.

**The LNS's Ns flag of a bridged session (choice 2).** The session
entry of a bridged session has one octet, written by the input when
a data message's S bit differs from it and by nothing else. The
tunnel is one 5-tuple, so one worker writes it; a rare second writer
after an RSS change writes the same value. `bng-pppoe-input` reads
the octet through the bridge member it already loads: when it is set
the frame is handed to the PppoeSession's owner, exactly as a policed
frame is, and `bng-l2tp-bridge-encap` on the owner writes Ns from
the session's counter and increments it. The counter keeps its value
while the flag is clear, so sequencing that resumes "picks up where
it left off" (rfc2661 5.4, L2TP-113). Nr is sent as zero and never
read (L2TP-16). A member without `l2tp_data_sequencing` is one whose
plugin does not do this, which is why the LAC binding is refused
there.

**Encap.** The outer header is built from the tunnel's line: the
addresses, port 1701 to the peer's port, TTL or hop limit 64, the
DSCP of the tunnel (control) or the session (data) when the exchange
agreed it, the DF bit, an IPv4 id from a per-worker counter when DF
is clear, the flow label computed at session add (ADR 0079 point
10). The packet goes to the tunnel's tracked forwarding object. Its
length is tested against the object's path MTU before the rewrite:
over it, IPv4 with DF clear goes to `ip4-frag`, IPv4 with DF set is
dropped and counted, IPv6 goes to `ip6-frag` (ADR 0079 point 11).
The UDP checksum by ADR 0079 point 9: where the output interface
offloads it the buffer's offload flags are set, otherwise it is
computed in the node, with zero sent as 0xFFFF over IPv6.

**Control (ADR 0080).** The filter is the lookup above. A redirected
packet is handed to its tunnel's or circuit's control owner when it
arrived elsewhere, charged to that bucket, then to bng_punt's
aggregate for the protocol, then written to the ring with the handle
and its kind. A bucket holds a rate and a burst as the operator set
them; a tunnel or circuit with none set has no bucket and is charged
to the aggregate alone.

**Counters.** Per worker, per session and direction as bng_pppoe's;
per tunnel for control in and out, the peer check, the unreachable
peer, the fragmented and the DF drops; node errors for everything
dropped before a tunnel is known (Ver, no tunnel and no tunnel
group, the IPv6 zero checksum, a refused bucket). Each drop reason
is one counter with a name an operator can read in the state tree.

As built (vbng #558, osvbng-vpp). The files and nodes are the table's,
with `bng_l2tp_cli.c` (the shows and the rig's CLI) and
`bng_l2tp_tx.h` (the data header and the outer headers, shared by the
four transmit nodes) beside them. What differs from the text above, and
what the text left open:

- **The bridge arcs carry the other plugin's session index and
  nothing else of it.** A bridged session is a session entry of
  bng_l2tp (`bng_l2tp_bridge_add`: the tunnel, both ids, the DSCP, the
  PppoeSession's index) and the PppoeSession names that entry
  (`bng_pppoe_session_add`, `l2tp_bridged` and `l2tp_session_index`,
  bng_pppoe 2.2). On each arc the receiving plugin's index sits in the
  buffer slot a DPO's index uses, on the buffer's first line; each
  node checks the index before it reads through it, and a deleted
  session's slot no longer says bridged. The driver's order for #559:
  the PppoeSession, the bridge add with its index, the PppoeSession
  again with the index that returned; on the way out the member first.
- **`bng-pppoe-input` does not read the Ns octet.** It cannot reach
  another plugin's session line without a symbol. It puts the
  PppoeSession's owner thread beside the index on the arc, and
  `bng-l2tp-bridge-encap` reads the octet on its own session line and
  hands the frame to that owner through its own frame queue when the
  LNS sequences. The writer of Ns is the same thread the text names.
- **A handed-off PppoeSession's bridge index sits where its MSS
  clamps would**, on the session's first line: such a session has no
  address, no clamp and no echo, and an add that names one beside the
  bridge is refused.
- **bng_punt, shm version 3.** The descriptor's two reserved fields
  are a kind (interface, L2TP tunnel, L2TP session, L2TP circuit) and
  a handle; the layout is version 2's. `PROTO_PPP` is new (6). A
  tunnel id zero arrival carries the sender in front of the message,
  20 octets (address, port, family), since no tunnel names it. An
  egress descriptor addresses a tunnel or a session by a flag with the
  handle in `sw_if_index`. `bng_punt_enable_disable` refuses L2TP and
  PPP. The driver read version 3 and dropped every arrival with a
  kind until #559 held the handles. **Version 4** (vbng-vpp #53,
  with vbng #560; ADR 0084 point 9): a held tunnel's control message
  carries the same 20 octets in front of it, the layout otherwise
  version 3's, because the tunnel names the peer's address and not
  the port an LNS chose to answer from. The driver reads version 4
  alone.
- **bng_qos 1.4, a session with no port.** The owner rule, the
  scheduler set and the dequeue all assumed an access circuit. With
  `BNG_QOS_NO_CIRCUIT` the owner is picked among every worker and the
  scheduler joins no tree; a queued buffer names its release, and an
  LNS session's is the load balance of the route to the tunnel's peer,
  entered at `ip4-load-balance` or `ip6-load-balance`. An outer packet
  that must be fragmented is not queued: it leaves unshaped, policed
  all the same.
- **The control owner is a worker picked by index**, not bng_qos's
  rule: a bucket needs one writer, not a subscriber's worker. A tunnel
  or circuit with no rate has no bucket and its control is punted
  where it arrives.
- **Nothing is announced when a group leaves backup.** The echo's
  count restarts; the group's address moves by its route, not by a
  frame.
- **The flow label is hashed from our own two ids**, which never
  change, so a peer's id learned later does not move it.
- **The path MTU is read at the restack**, and VPP walks no child of a
  route when an interface's MTU changes, so that event restacks every
  tunnel from the plugin's process.
- **A fragment leaves at TTL or hop limit 64**: VPP's fragmentation
  makes new buffers that are forwarded as transit packets and lose
  one, so an outer packet about to be fragmented is written at 65.
- **The rig sends what a control plane would** with `bng_l2tp send
  tunnel|session <index> hex ...`, which hands a control message or a
  PPP frame to `bng-l2tp-cp-encap` as `bng-punt-egress` does: the
  byte checks of a control message's checksum and of the Priority bit
  on a control plane's PPP frame need a sender and no driver writes
  the egress ring there.

Found on the way and fixed with it: `show bng_pppoe sessions` read a
table id through an unset index for a session with no address yet,
which a handed-off session always is, and VPP died.

Open after it, for the issue that needs each:

- A terminated session's decapsulated packet enters `ip4-input` or
  `ip6-input` on the interface the tunnel's packet arrived on, a core
  interface, because a session has none. Whatever a service enables
  per access interface (NAT's inside feature is the one in the tree)
  has no interface to be enabled on for an LNS subscriber. vbng #561
  decides it before an LNS session takes a service that needs one.
- The node error counters of bng_pppoe's and bng_ipoe's input and
  encap nodes count each dropped packet twice (the node and VPP's
  drop node both do). bng_l2tp's nodes and the new bridge node count
  once, as cgnat's do; the older nodes count once since vbng-vpp #52.

As built (vbng #561, ADR 0087 point 6; vbng-vpp #56). The Router
Advertisement of a terminated session is bng_srg's, and bng_l2tp
changed in no message and no node:

- **bng_srg 1.7.** `bng_srg_ra_config` gains `l2tp_link` and
  `l2tp_session_index`, bng_l2tp's index of the session, and the
  capabilities reply gains `ra_l2tp_link`. The RA state machine the
  PPPoE links have takes an L2TP session as one more link: the first
  RA at the add, the burst, then one per interval, nothing while the
  group is backup and the burst when it goes active. The link names
  its group, which may hold no circuit; the group's link-local is
  the source and its state the gate. An L2TP link requires a group
  name and an MTU that is not zero, and without bng_l2tp loaded an
  add is refused with FEATURE_DISABLED. An add of what is there
  changes nothing and sends nothing, a changed add is applied in
  place, a delete of what is absent succeeds (rule 12). No Router
  Solicitation is answered on such a link (vbng #593).
- **No packet-path node changed.** bng_srg builds the RA on the main
  thread and hands it to `bng-l2tp-cp-encap`, as a control plane's
  PPP frame is handed, with the buffer at the PPP protocol field and
  the session's index as its handle. bng_l2tp's API stays 1.0. A
  session deleted before its RA state leaves nothing dangling: the
  encap drops the frame and counts it as naming no session. The
  driver clears the RA first all the same.
- **What the rig proved.** The section "an L2TP link's Router
  Advertisement" of perf/l2tp-lib.sh ran three times on each
  underlay and every expected frame was seen: two frames at the add
  with the Priority bit, PPP 0xFF 0x03 0x0057, the group's
  link-local to ff02::1, hop limit 255, a checksum that verifies,
  the MTU, RDNSS and Prefix Information options and no Source
  Link-Layer Address option; no frame on the same add again; two on
  a change; none while the group is backup and one when it goes
  active; with the session deleted first, no frame and two counted
  by the encap. The data rows of the same runs were read on a box
  that was not quiet: no row was high in all three runs, so the
  recorded tables of the bng_l2tp PERF.md stand and no row was
  added.
- **Still open.** The first point of the list above, a terminated
  session's inner packet entering on a core interface, was not
  decided with vbng #561: no ADR of the issue names it and tests/46
  puts no per-interface service on an LNS subscriber. It is the
  research issue vbng #595.

### The measurement

Release build, `make vpp-perf` with two new scenarios,
`l2tp-baseline.sh` (IPv4 underlay) and `l2tp6-baseline.sh` (IPv6
underlay), main thread, saturated vectors, 300 octet frames,
`MEASURE_SECONDS=5`, three runs and the median, on the dev box. The
numbers are same-box relative (perf/README.md), which is why every
row is a rise over a bng_pppoe row measured in the same run and not
an absolute figure (choice 5): bng_pppoe's own rows moved two clocks
between two builds from code layout alone (its PERF.md, the MSS
clamp reading). bng_pppoe's rows at its last measurement, for
scale: decap 25.5, forward6 27.5, encap4 17.4, encap6 17.9.

| Row | Compared with | At most (clocks per packet) |
| --- | --- | --- |
| LNS decap, IPv4 underlay, inner IPv4 and inner IPv6 | `bng-pppoe-input` decap, the same inner family | plus 15 |
| LNS decap, IPv6 underlay | the same | plus 20 |
| LNS encap, IPv4 underlay, the data checksum off | `bng-pppoe-encap4` or `-encap6`, the same inner family | plus 18 (amended, see below) |
| LNS encap, IPv4 underlay, the data checksum on, computed in the node | the checksum off row | plus 60 |
| LNS encap, IPv6 underlay, the checksum computed in the node | the IPv4 checksum off row (amended, see below) | plus 60 |
| LNS encap, either family, the checksum handed to the interface | the checksum off row | plus 5 |
| the bridge upstream: `bng-pppoe-input` and `bng-l2tp-bridge-encap` together | bng_pppoe's decap plus the LNS encap row of that underlay and checksum | plus 5 |
| the bridge downstream: the input and `bng-pppoe-bridge-encap` together | the LNS decap row of that underlay plus bng_pppoe's encap | plus 5 |
| bng_pppoe's own rows on the build that has the bridge member | the build before it, the same run | plus 5 |
| the handoff, per handed-off packet | read as design/qos.md reads it: the sender's rise plus the owner's rise over the on-owner path, with `WORKERS=4` | 150 |

What each figure is made of. The decap rise is the header's bit
tests, the tunnel line's load for the peer compare and the PPP
octets test, over a lookup and a session line bng_pppoe also pays;
IPv6 adds the wider compare and the checksum's zero test. The encap
rise is a rewrite of 36 or 56 octets against PPPoE's 22, two length
fields and the IPv4 header checksum or none. The checksum row is a
sum over the 300 octet payload and grows with length, so the PERF.md
states the frame size beside it. The bridge rows are the two nodes
with nothing done twice. The handoff figure is the one qos.md set
and measured for the same mechanism.

Two figures were amended with the measured table (Brandon,
2026-12-04, through the question tool). The plain encap was set at
plus 15 and measured plus 16.6 and plus 16.0 after the transmit path
was rewritten from 109 clocks to 37.5 (one advance, the headers
composed in registers and stored as words, the IPv4 header checksum
from a partial sum per tunnel, one id per frame); what is left is the
36 octet rewrite against 22, the two lengths, the header checksum, Ns
and the DSCP, so the figure is plus 18. The IPv6 underlay's checksum
row was read over the IPv4 checksum on row, which came in at plus 32
of its 60 and so made the IPv6 row read plus 12.6 against plus 10; it
is read over the checksum off row with the same 60 as the IPv4
checksum, where it is plus 44.8 and plus 45.6. The measured table is
the bng_l2tp PERF.md in osvbng-vpp.

A row above its figure fails the osvbng-vpp merge (ADR 0079 point 16).
The seven questions of research/vpp-dataplane-performance.md are
answered in the PR. Not measured per PR: the control path and punted
PPP (control rate), and everything a NIC decides. The one worker
tunnel rate of ADR 0079 point 7 and the price of the IPv6 checksum
on real ports come from hw.yml's perf job at the tag; that job runs
the default scenario today, so the issue that adds the scenarios
adds them to the job.

Like pppoe-baseline.sh, which checks rfc2516's offsets, the two
scenarios print byte checks of what the nodes wrote and assert
nothing: the header bits, ids and ports of a data message, the PPP
frame behind it both ways, the checksum with the flag on and off and
over the IPv6 pseudo-header, the DSCP, the flow label per session,
the fragments of an oversize packet, a zero checksum and another
version dropped with their counters, the Priority bit on a CP frame
and an echo, and Ns: present after a downstream message with S,
absent after one without, continuing from its last value. The
mapping names each check by what it shows; they are the only
dataplane proof of what no oracle exercises.

## IPv6 inside an LNS session: the solicited RA and DHCPv6 (vbng #593)

ADR 0087 points 22 to 27; research/l2tp.md "IPv6 inside an LNS
session", rows L2TP-V6-1 to L2TP-V6-13. Before this issue an LNS
session's IPv6 was SLAAC from the RA the member sends by itself.

### The Router Solicitation (osvbng-vpp)

- **bng_l2tp's decap.** In `bng_l2tp_input.c` the link-local source
  branch and the unspecified source branch, and only those, look at
  the inner packet's next header: ICMPv6 type 133 with the length
  for it leaves by a new exit, `rs`. A packet with a global source
  never reaches the test. The buffer is advanced to the inner IPv6
  header, carries the session's index as `KIND_L2TP_SESSION` and its
  handle (the slots the punt uses) and goes to bng_srg's node by a
  next arc found by name at main loop enter, as the punt's is. With
  no bng_srg loaded the solicitation is dropped and counted. It is
  not policed, not handed to the session's owner and not counted as
  the session's traffic: it is never forwarded.
- **`bng-srg-l2tp-rs`, a worker node of bng_srg.** It applies the
  validity checks of rfc4861 6.1.1 the ND node applies (hop limit
  255, code 0, checksum, length, option lengths, no source
  link-layer option from the unspecified address; L2TP-V6-1), then
  the intake limit: one solicitation a second per session, in a
  per-thread array indexed by the session's index and sized under
  the barrier when an L2TP link's RA is configured. A session with
  no RA state, over its limit or invalid is dropped with its own
  counter. What passes goes to the main thread through the frame
  queue the circuit solicitations use.
- **The answer.** On the main thread the RA state is found by the
  session's index (`ra_l2tp_by_session`), gated by its group
  (nothing while backup, L2TP-V6-8), and a multicast reply is
  scheduled as for a PPPoE link: due after a random 0 to 0.5 s, not
  before 3 s after the last multicast RA of this session, folded
  into the unsolicited timer when that is sooner, the timer reset
  (L2TP-V6-2 to L2TP-V6-4). The frame is the one `ra_send_l2tp`
  builds: every option, no link-layer option, M and O from the
  link's configuration (L2TP-V6-5, L2TP-V6-7). A source link-layer
  option in the solicitation is not read. A solicitation from the
  unspecified address is answered the same way (L2TP-V6-6); the
  plugin keeps no neighbour cache.
- **The link's link-local** (ADR 0087's amendment of 2026-12-30,
  osvbng #1044). The address the link's RAs come from is no address
  of the user plane's, a session having no interface, so nothing of
  VPP's answers for it. The decap's `rs` exit therefore takes every
  inner packet for a link-local unicast address, whatever its source,
  and a Neighbor Solicitation to a multicast group, and
  `bng-srg-l2tp-rs` holds an Echo Request (rfc4443 4.1: code 0, its
  checksum, one buffer) and a Neighbor Solicitation (rfc4861 7.1.1) to
  their own validity and to ten a second a session a thread. On the
  main thread `bng_srg_ra_l2tp_answer` writes the Echo Reply or the
  Neighbor Advertisement over the request, from the group's
  link-local, and hands it to `bng-l2tp-cp-encap` for the session it
  came from. Anything else for a link-local is dropped and counted.
  Before, such a packet went on to `ip6-input` and was solicited for
  on the core port.
- **No limit is wider than a session** (ADR 0087 point 25). The
  floor and the intake limit are per session; the only shared
  things are the hand-off queue, whose overflow is counted, and the
  RA process's frame of work per wake, after which the rest is due
  again at once.
- **A freed index.** A solicitation in flight when its session is
  deleted finds no RA state, or the state of the session that took
  the index, which then gets one RA of its own early. Neither
  reaches another subscriber with the wrong content.
- **No binapi message changes.** `bng_srg_ra_config` already names
  the session. bng_srg's capabilities reply gains `rs_l2tp_link`
  (API 1.8) so a reader can tell the member answers; nothing in the
  driver waits on it. The API text that says no solicitation is
  answered on such a link is rewritten.
- **The measurement.** `l2tp-baseline.sh` and `l2tp6-baseline.sh`
  gain a row for an inner packet with a link-local source that is
  not a solicitation and a row for the solicitation into
  `bng-srg-l2tp-rs`. The existing decap rows carry a global source
  and must read as before: three runs on a quiet box, before and
  after, in bng_l2tp's docs/PERF.md.

### DHCPv6 (osvbng)

- **The path.** `lnsSession.IPv6` no longer drops. It does what the
  pppoe frontend's `ipv6Datagram` does: parse, require the source
  to be the peer's link-local from IPv6CP, validate against the
  profile's `server-duid`, build the `AddressRequest` from the
  session's key, circuit and subscriber profile with the AAA
  addressing, call the engine, and on a Reply store the
  `Dhcpv6Evidence` (DUID, IAIDs, link-local), Commit, then send. A
  Release or a Decline answers and reinstalls. What both frontends
  need is one function beside the engine, not a copy.
- **No MAC.** The message's MAC fields stay empty; nothing reads
  them (L2TP-V6-11, L2TP-V6-12). The reply is a PPP frame with
  protocol 0x0057 injected at the session entity, from the group's
  link-local to the client's (L2TP-V6-13). The delegated prefix's
  next hop is the peer's IPv6CP link-local, as today.
- **The RA.** `linkRA` sets M when the session has an IA_NA source
  and O always (L2TP-V6-9), and carries the SLAAC prefix only when
  there is one. `errNoSLAAC` and the refusal are removed: IPv6CP
  opens with no SLAAC source and the session commits without a
  prefix, as a PPPoE session does.
- **The entity.** `SubscriberAddressing` already carries the IA_NA
  address and the delegated prefix, and bng_l2tp already checks a
  source against them. No contract change.
- **State.** The l2tp counters gain `dhcpv6-advertises`,
  `dhcpv6-replies`, `dhcpv6-releases` and `dhcpv6-declines`, the
  pppoe leaves' names. The drop reason `dropped: ipv6 datagram,
  dhcpv6 is not served on an l2tp session` is gone; the pppoe
  reasons take its place.
- **Relay and proxy (ADR 0106).** An l2tp profile's ipv6 `mode` RELAY
  or PROXY relays a session's DHCPv6 as a PPPoE session's is
  (design/pppoe-and-radius.md "DHCPv6 relay and proxy inside the
  session"): from the first IPv6 address of the tunnel group
  circuit's unnumbered interface, with the circuit as the
  Interface-Id and no Client Link-Layer Address. The six
  `dhcpv6-relay-*`, `dhcpv6-relayed-*` and `dhcpv6-proxy-*` counters
  are the pppoe leaves' names.
- **After a CP restart** the rebuilt session takes its
  `Dhcpv6Evidence` from the record, as a PPPoE session does, and a
  Renew is served from the journaled binding.

### Resilience and no lock-in

The binding is journaled and the session is on every member with
its addressing. A backup member's decap sees no traffic of the
session; if it did, the group gate answers no solicitation and the
driver drops the punt. After a switchover the new active member's
RA state, programmed with the session, answers, and its first
punted Renew is served by the same engine from the same binding.
No file of the pipeline core changes, and a non-VPP UP owes only
what `nd_offload` already promises.

### The cases

tests/46-l2tp-lns, on both LACs where the path differs (pppd on a
pty and the kernel's pppol2tp):

- A Router Solicitation Inside The Session Is Answered Within Half
  A Second With Every Option
- A Solicitation From The Unspecified Address Is Answered
- A Flood Of Solicitations Gets One Advertisement In Three Seconds
  And The Rest Are Counted
- One Session's Flood Does Not Delay Another Session's Answer
- The Link's RA Sets M And O For A Session With An Address Pool
- dhcp6c Is Given An Address And A Delegated Prefix Inside The
  Session
- The Delegated Prefix Forwards Both Ways
- A Session With No SLAAC Source Is Addressed By DHCPv6 Alone
- A Release Withdraws The Delegated Prefix
- The Binding Survives A CP Restart And A Renew Is Answered

tests/48-l2tp-switchover (vbng #564) gains: A Solicitation After A
Switchover Is Answered By The New Active Member; A Renew After A
Switchover Is Served From The Same Binding.

### As built (vbng #593; vbng-vpp #57, bng_srg 1.8; osvbng-l2tp 0.3.0)

Where the build differs from the sections above, the build stands.

- **The node's order.** `bng-srg-l2tp-rs` asks the destination, the
  session's RA state, the intake limit, then the 6.1.1 checks. The
  limit comes before the checksum so that a session that floods pays
  for one validation a second. The destination is the all-routers or
  the all-nodes group, or a link-local unicast that the main thread
  holds against the group's own link-local: a circuit's solicitation
  is held to the same by `ip6-local`, and the decap asks nothing.
- **The worker reads one octet per session**, `l2tp_ra_present`,
  which the main thread stores at the RA's add and delete with no
  barrier; the hash by session index is the main thread's. Its value
  names the add, so a session that takes a freed index starts with a
  whole budget. The per-thread arrays grow under the barrier to the
  next power of two, not once a session.
- **The index is capped at 1,048,576** (ADR 0087 point 29): an RA add
  for a higher session index is refused.
- **A solicitation from a global source is not answered** (ADR 0087
  point 28, L2TP-V6-14, deferred).
- **The answer's timing at a session's start.** The RA's add sends
  two RAs at once, so the first solicitation of a new session is
  answered at that session's floor, up to three seconds later, when
  it arrives inside them. The double RA at an add is vbng #599's.
- **One function for both frontends**: `(*dhcpv6.Server).ServePPP`
  in `internal/cp/dhcpv6/ppp.go`, with the link's facts in a
  `PPPLink` and the two acts that are a frontend's (Commit, narrow)
  behind `PPPSession`. The pppoe frontend's `ipv6Datagram` is its
  admission lookup and that call. The MAC the pppoe frontend used to
  stamp on the message is gone: nothing read it.
- **A session with no SLAAC source counts no drop.** The pppoe
  frontend counts `slaac: no source` at such an install; on an LNS
  it is a session addressed by DHCPv6 alone, and tests/46 showed the
  count reading as a drop on a clean exchange.
- **A rebuilt session follows the profile as it is now** (ADR 0087
  point 30): with the profile's ipv6 disabled since the record was
  written, the rebuilt link runs no IPv6CP and serves no DHCPv6, in
  both frontends.
- **The log lines of the shared server** keep the pppoe text
  (`dhcpv6 over ppp reply`, `dhcpv6 over ppp dropped`) for both
  frontends, with no `l2tp:` prefix.
- **Measured** (bng_l2tp docs/PERF.md): no decap row moved by more
  than the spread of its own three runs, before and after on a quiet
  box; a session over its limit costs `bng-srg-l2tp-rs` 12 clocks a
  packet.
- **Proven**: tests/46 26 of 26 without the slow case twice (the
  second on the standing lab) and the CP restart case; tests/07 16
  of 16 and tests/45 16 of 16 on the same build; the rig's byte
  checks.
- **The lifecycle of the DHCPv6 arms** (vbng #601, ADR 0040's
  amendment of 2026-12-06; PP-117 and PP-118 of research/pppoe.md,
  design/pppoe-and-radius.md "The lifecycle of the DHCPv6 arms"):
  the LNS frontend answers `LinkHeld` true, so a session addressed
  by DHCPv6 alone outlives the Release, the Decline or the expiry of
  its last arm and is bound again by the client's next Solicit;
  IPv6CP down on its own releases the SLAAC prefix, the address and
  the delegated prefix in one Commit (`lnsSession.releaseIPv6`), as
  does the rebuild of a session whose profile lost its ipv6; the
  session keeps no copy of the `Dhcpv6Evidence`. The VPP driver and
  the mock hold an L2tpSession with no address with its echo
  offload, services and RA (ADR 0087's amendment of 2026-12-06),
  which also lets an IPv6-only session addressed by DHCPv6 alone hear
  its first RA: on main the driver refused it. Proven by
  `lns_dhcpv6_lifecycle_test.go` and tests/46 "A Session Addressed
  By DHCPv6 Alone Outlives Its Release And Is Bound Again", which
  fails on main's binaries at its first advertisement.
- **Open, each with its issue**: a link rebuilt after a CP restart
  serves only the NCPs its record held Opened (vbng #620); a layer
  event raised by the Restart timer cannot commit (vbng #621); the RA
  process's shared budget
  and pool scans, and the solicited RA on a QinQ circuit (osvbng
  #599); the switchover cases (vbng #564).

## The lab

Four suites, Robot, each standing-lab safe (ADR 0063), numbered
after tests/44. bngblaster is the LNS (its only L2TP role) and the
PPPoE client; the LAC is xl2tpd with pppd. Both are IPv4 only, and
so is accel-ppp, so no independent peer on the rig speaks L2TP over
IPv6: the IPv6 underlay is proven between our own LAC and our own
LNS, by the perf scenario's byte checks against rfc8200, and by Go
tests, and is listed below as unproven against another
implementation. One new image, `osvbng-xl2tpd:local`
(tests/xl2tpd/Dockerfile: xl2tpd, ppp and iproute2; the suite's
setup names the kernel modules the kernel path needs), built by
tests/build-images.sh.

| Suite | Topology | Proves |
| --- | --- | --- |
| tests/45-l2tp-lac | one CP, one UP, bngblaster as client and LNS | A session through the tunnel with PPP bridged both ways (the oracle's limit is below); a second session on the same tunnel; the ICRQ's and ICCN's AVPs read back; tunnel authentication; an LNS's own CDN, and a StopCCN with chosen codes, ending the PPPoE session with a PADT and the cause on the ended session; an unknown message type acknowledged and ignored; the PADT ending the L2TP session; a dead LNS, the next of the set and the dead peer in state; control loss with the retry counters; each data header shape from the LNS |
| tests/46-l2tp-lns | one CP, one UP, xl2tpd and pppd | A tunnel and a session from the minimal AVP set, with and without a Challenge; LCP, CHAP and PAP, IPCP and IPv6CP against pppd; traffic both ways; both PPP framing forms received (`force userspace` and the kernel path); the Length bit; the offloaded echo answered by pppd and its failure ending the session; teardown from each end; a second session; an SCCRQ from outside the group's peers and a packet with another version dropped and counted; a control flood from one peer spending its own bucket and not the node's |
| tests/47-l2tp-radius | tests/45's with FreeRADIUS 3.2.7 | The tunnel set from the Accept, preference, two tags, a dropped set, Tunnel-Password, the Reject with no usable set, the two Auth-IDs, the tunnel attributes in every accounting record, the Link records behind the leaf |
| tests/48-l2tp-switchover | four UPs and two groups on disjoint members (a LAC circuit's on up1 and up2, an LNS tunnel group's on up3 and up4), bngblaster as client and LNS, a second bngblaster and pppd as clients of our own LAC, xl2tpd as LAC, the k3s shape of tests/29 for the CP pair (as built below) | A switchover in both directions with the peer's tunnel and sessions staying Established, sessions-flapped 0 and every flow seen moving: the LAC group toward bngblaster's LNS, the LNS group from xl2tpd. Our LAC in front of our own LNS: in ADOPT over each underlay family, in RENEGOTIATE with pppd, and a switchover of both groups in one commit. A CP takeover across every established tunnel with the new leader heard by the peer inside 31 s. The rfc3437 and DS AVPs between our own ends join with vbng #563 |

v0's suites 44 and 49 (a LAC behind VXLAN and EVPN pseudowire
headends) are ported with their transports, not here.

What no oracle on the rig proves, stated and not claimed: proxy LCP
and proxy authentication accepted by a vendor LNS (bngblaster
ignores the first and acknowledges any credentials); a vendor LAC
against our ADOPT; an LNS other than xl2tpd's renegotiating LCP
toward a relayed subscriber; a LAC following an LNS that turns Ns on
and off, and an LNS sending Ns to a LAC that required it (no oracle
sends S unasked, and none is driven with sequencing here); an IPv6
underlay against another implementation (bngblaster, xl2tpd and
accel-ppp are IPv4 only; the Linux kernel's l2tp speaks IPv6 and has
no control daemon on the rig that does); the rfc3437 and rfc3308
AVPs against a peer that implements them; hidden AVPs from a vendor; a
LAC on a source port other than 1701; rfc4951. For each the proof is
the Go test against the RFC's text, and tests/48's own LAC to own
LNS where both ends are ours. A vendor LNS and LAC on the bench is
what closes them.

As built (vbng #560, ADR 0084 point 1): tests/45-l2tp-lac, sixteen
cases, with `tests/l2tp.robot` (the tunnel, subscriber, counter and
dead peer readers) and bngblaster's LNS readers in
`tests/bngblaster.robot`. It runs on a standing lab twice over, each
case making its own state and reading counters as deltas, and joins
the nightly with every other suite directory (`make lab-all`). AAA
is LOCAL, so the tunnel set is the circuit's LAC binding and a
session's terminate cause is read from the CP's own line for the
ended session; tests/47 reads the accounting records. Three
circuits on one port and one group: one to a plain LNS, one to an
LNS with a secret, one whose set names an address nothing answers
and then an LNS.

- **The oracle's limit.** bngblaster's PPPoE client binds to its
  own LNS session only when the PAP Ack or CHAP Success it receives
  carries the reply message its LNS writes, and its LNS writes that
  only in answer to an authentication packet that arrived through
  the tunnel. The LAC sends the held reply itself (ADR 0077 point 2,
  which stands), so the client stays unbound. Two things follow. No
  IP session traffic goes through the tunnel: "A Session Through
  The Tunnel Forwards Both Ways" proves the bridge on the PPP
  frames it carries, the client's IPCP, which only the LNS answers
  and with an address only the LNS hands out, and its LCP echoes,
  and on bng_l2tp's and bng_pppoe's bridge counters in both
  directions. And no CDN with chosen codes can be sent:
  `l2tp-session-terminate` refuses an unbound client.
- **The CDN case** keeps its name and runs on the CDN bngblaster's
  LNS sends by itself: a session stopped at bngblaster sends a
  Terminate-Request, the LAC bridges it, and the LNS answers with a
  CDN, Result Code 0, and no Terminate-Ack. The case proves the CDN
  ends that call alone through the routine, exactly one LCP
  Terminate-Request from the virtual MAC ahead of exactly one PADT
  on the access port (ADR 0084 point 13, L2TP-RAD-39), Lost Service
  on the ended session (ADR 0084 point 10), the
  CDN acknowledged with a ZLB and no CDN in answer (reading 18), and
  the other session and the tunnel standing. A chosen Result Code,
  Error Code and message, and the rfc3145 cause, are Go tests':
  `TestEveryCellOfTheLacIncomingCallTable`,
  `TestAReceivedResult2IsReadWithItsErrorCode`,
  `TestACdnFromTheLnsEndsTheSessionAndIsNotAnswered`. vbng #563 can
  read on this oracle the one rfc3145 AVP that CDN carries, code 3
  with Direction 1, and no other code.
- **The StopCCN case** does send chosen codes, by tunnel id: result
  2, error 4 and a message.
- **The PADT case** sends the PADT bare (`tests/lib/pppoe-padt.py`),
  since bngblaster's own stop starts with a Terminate-Request the
  LNS answers first.
- **"A CSURQ From The LNS Is Acknowledged And No CSUN Follows"** is
  this issue's lab proof of L2TP-33: until vbng #563 knows message
  type 28, bngblaster's CSURQ is the one message on the rig with an
  unknown type and M clear. bngblaster's socket shows neither the
  acknowledgement nor a CSUN, so the case reads the wire: every
  control message the LAC sends in the window is a ZLB. With
  rfc5515 read the same wire is L2TP-AL-8 and L2TP-AL-9.
- **Two dead LNS cases** where the mapping had one name under two
  rows: "A Dead LNS Is Marked Dead And The Next Of The Set Is Tried"
  (the exchange exhausted at
  `max-retransmissions-not-established` 2, seven seconds, the peer
  listed with its reason and the seconds left, the session up at
  the next LNS) and "A Dead LNS Is Skipped For The Next Of The Set"
  (a second session while the peer is dead goes to the next LNS at
  once, and the dead time is not started again).
- **Read on the wire, not from the oracle**: the header bits of the
  LNS's data in "Each Data Header Shape From The LNS Is
  Decapsulated" (the Length bit, the Offset bit with an offset of
  0, the Priority bit, one bngblaster configuration each).
  bngblaster shows no Challenge, proxy LCP AVP, Bearer Type, Framing
  Type or Call Serial Number, so those are the Go tests' beyond the
  session coming up.
- **The learned port** is asserted in state and in VPP as 1701, on
  the dev build of vbng-vpp #53.
- **Not in the suite**: an accounting Stop (LOCAL AAA; tests/47), a
  switchover (tests/48), IP traffic through the tunnel (the limit
  above; tests/48's own LNS and tests/46's pppd carry IP).

As built (vbng #561, ADR 0087): tests/46-l2tp-lns, seventeen cases,
with the readers of `tests/l2tp.robot`. It runs on a standing lab
twice over, each case making its own state (a quiet lab, or the one
session the case before left) and reading counters as deltas, and
joins the nightly with every other suite directory. AAA is LOCAL.

- **The topology.** One CP, Redis, one UP, two LACs and `core`, a
  Linux bridge in a container that joins the UP's core port and the
  LACs into one subnet and is also the host the subscribers exchange
  traffic with. xl2tpd picks its data path when it starts, so there
  are two LACs: lac1 with `force userspace`, pppd on a pty, and lac2
  on the host kernel's pppol2tp, whose peer entry holds a secret.
  The suite starts and stops xl2tpd itself; a LAC section is one
  kind of call (CHAP, PAP, the Length bit, the kernel path, the
  LAC's own Challenge). Two tunnel groups, each with its own
  resilience group and local address, since a member holds one
  tunnel group per local address (ADR 0087 point 18): `tg-lac` at
  192.0.2.1 with the two LACs as its peers, and `tg-flood` at
  192.0.2.2 with one peer, an address of the core host. The second
  group's member lists no logical port (ADR 0069 point 8).
- **The image** is `osvbng-xl2tpd:local`, debian:12-slim with xl2tpd
  1.3.18 and ppp 2.4.9, built by tests/build-images.sh. The kernel
  path needs `l2tp_core`, `l2tp_netlink` and `l2tp_ppp` on the host;
  the suite's setup loads them (tests/lib/l2tp-modules.sh), and a
  host that cannot fails the kernel case.
- **The cases**, after the four that bring the lab up ("UP Attaches
  To Its Dataplane", "Configuration Commits Over gNMI", "Attachment
  Circuits Converge", "The Member Holds The Group's Local Address"):
  "A Tunnel And A Session Come Up From The Minimal AVP Set"; "LCP
  CHAP And PAP Complete Against pppd" (CHAP with the tunnel
  profile's `host-name` as the Name, PAP for a peer that Naks CHAP);
  "IPCP And IPv6CP Complete Against pppd" (Van Jacobson rejected,
  the pool's address, IPv6CP with no MAC to derive from, then the
  RA the member sends, the SLAAC address pppd's kernel makes of it,
  its default route and IPv6 forwarded both ways); "Traffic Forwards
  Both Ways"; "A Second Session Joins The Tunnel"; "Both PPP Framing
  Forms Are Received"; "Data With The Length Bit Is Received"; "A
  Tunnel Comes Up With A Challenge"; "The Offloaded Echo Is Answered
  And Its Failure Ends The Session"; "Teardown From Each End Ends
  The Session And The Tunnel" (pppd's Terminate-Request, the LAC's
  CDN, the LAC's StopCCN, the operator's `clear`); "An SCCRQ From
  Outside The Tunnel Group's Peers Is Dropped And Counted"; "A
  Packet With Another Version Is Dropped And Counted" (Ver 1 and 3);
  "A Control Flood From One Peer Spends Its Own Bucket".
- **What the oracle cannot send** comes from
  `tests/lib/l2tp-send.py` on the core host: a first SCCRQ from an
  address outside every peer, one with another Ver, a flood of
  them, and two calls on one tunnel.
- **A second session on one tunnel is not xl2tpd's.** xl2tpd 1.3.18
  holds one call per section and one tunnel per section, and a call
  placed on an established tunnel by its number ends xl2tpd in a
  segmentation fault as the call is established. The case is made
  by the raw sender as `tg-flood`'s peer: one tunnel, two calls,
  each ICRP addressed to the id its ICRQ assigned, both sessions of
  the one tunnel on the CP and on the member, and the LNS's LCP
  Configure-Requests still arriving on the first after the second is
  up. The sender speaks no PPP, so PPP to the end on a second
  session of one tunnel is not proven on the rig.
- **The two framing forms** are read on the wire as they reach the
  member. On the userspace path pppd sends its frames without 0xFF
  0x03 once LCP agreed ACFC, its own LCP echoes included, and the
  frames with the octets are those of the session's LCP negotiation,
  so the case captures from before the call. No peer on the rig
  would send the short form unless asked, which is why the LNS asks
  (ADR 0087 point 9). On the kernel path every frame carries the
  octets.
- **xl2tpd sends no StopCCN when it is stopped.** A session it
  carried then ends on the member's echo timeout and its tunnel,
  empty, is closed by us; the suite's quiet state clears what is
  left. The LAC's StopCCN in the teardown case is its own
  disconnect.
- **xl2tpd sends no Calling Number**, so the suite finds a session
  by the one established tunnel from the LAC's address and its
  session ids.
- **The Go tests', not the suite's**: a wrong Challenge Response, a
  wrong Host Name, a peer's Challenge with no secret, a CDN with
  chosen codes, proxy LCP and proxy authentication (xl2tpd sends
  neither), Sequencing Required, hidden AVPs, a LAC on another
  source port, the stalled exchange and the cap of ADR 0087 points
  13 and 14.
- **Not in the suite**: an accounting Stop (LOCAL AAA; tests/47), a
  switchover (tests/48), an IPv6 underlay (xl2tpd is IPv4 only).

As built (vbng #564): tests/48-l2tp-switchover, twenty cases (one
slow), standing-lab safe: each case makes the state it needs with an
Ensure keyword and leaves the groups on their first members, and the
last case stops every client. AAA is LOCAL.

- **Four UPs, not two.** Every member of a group owns the group's
  local addresses whatever its state (ADR 0069 point 2). With both
  groups on the same two members, the LAC's active member also owns
  the LNS group's address as a backup, takes its own tunnel's SCCRQ
  and data as addressed to itself, and its backup copy drops the
  control (ADR 0080 point 7). Reproduced on the rig before the suite
  was written: srg-lns given up1 and up2 as well as up3 and up4, the
  pings through our own IPv4 tunnel lost 300 of 300 and both IPv6
  tunnels were cleared by retransmission exhaustion. So the groups
  sit on disjoint members, srg-lac on up1 and up2 with the access
  bridge, srg-lns on up3 and up4 with a core port alone, as a LAC and
  an LNS of one operator sit on different boxes. "Exchange members in
  one commit" became both groups switched over in one commit.
- **The core** is tests/43's FRR router with four members and a BGP
  default route to each of them in both families, which is how a LAC
  member reaches the LNS group's address through the core and back.
  The groups' local addresses and the LNS pools are advertised by
  their members with the group's policies; no route is programmed by
  hand.
- **The clients.** `subscribers` is bngblaster as client and LNS on
  ac-blaster (the oracle's limit of tests/45 stands: no IP inside its
  sessions, so its flows are the LCP echoes on the bridge, read on
  both ends' counters). `own` is a second bngblaster whose two
  sessions on ac-own and ac-own6 go to our LNS over IPv4 and IPv6,
  with IP flows both ways: the first IP carried by our LAC. It runs
  with `mac-modifier` 1, since two bngblasters on one bridge
  otherwise generate the same session MACs. `pppoe` is pppd as a
  PPPoE client on ac-pppd, the RENEGOTIATE case's. `lac` is xl2tpd
  and pppd (tests/46's files) toward srg-lns's IPv4 address, with
  dhcp6c for the Renew case.
- **bngblaster's client does not renegotiate LCP.** An LNS that sends
  a Configure-Request on a link the client holds Opened gets a
  Configure-Ack and no Configure-Request of the client's own, where
  rfc1661 4.1's RCR+ in Opened is tld, scr, sca; LCP never opens
  again. pppd does it right, so the RENEGOTIATE case is pppd's.
- **A tunnel keeps the l2tp profile it was opened under** ("The
  tree"): a commit that points the tunnel groups at the RENEGOTIATE
  profile reaches only tunnels opened after it. ac-pppd's tunnel set
  keys a tunnel of its own with an assignment id, so the case's call
  opens it after the commit and pppd's stop closes it.
- **What the cases read.** The peer's side from bngblaster's
  l2tp-tunnels and l2tp-sessions and from pppd's log; ours from the
  tree and from each member's `show bng_l2tp` and node counters. A
  move is read as the same tunnel and session ids, addresses and
  ports at both ends, no session flapped, the new active's counters
  moving (the LAC bridge both ways, the LNS echo) and the old one's
  echo count standing still, a ping or flow losing at most a second,
  and the CP's next Hello acknowledged through the new member. The
  Hello is also read on the wire with Session ID 0. The IPv6
  checksum is read by tcpdump -vv on the core's links to both active
  members. The takeover is timed from the kill to the first control
  message bngblaster's LNS takes, against the 31 s of its
  retransmission cycle.
- **Measured on the mlx5 host** (the suite twice on one standing lab, 20 of
  20 each): a move of both groups in one commit lost 0 to 3 packets
  of a 10 pps flow, a move of the LNS group none of 200 pings; the
  new leader was heard by bngblaster's LNS 17.3 and 22.1 s after the
  kill, inside the 31 s, with the Lease's 15 s and its 2 s retry
  most of it; xl2tpd's call lost none of 600 pings across the
  takeover.
- **Left for vbng #563**: the rfc3437 LCP AVPs and the DS AVPs between
  our own ends (L2TP-LCP-2, 7, 9 to 11; L2TP-DS-3, 5, 9, 11, 13),
  moved there with Brandon's decision of 2026-12-06: nothing sends
  them before that issue. Its cases join this suite.
- **Not proven, said so in the rows**: an IPv6 underlay against
  another implementation; a computed zero checksum sent as 0xFFFF on
  the rig (the perf byte check holds it); the checksum offloaded to a
  NIC (veth here).

## Resilience contract (rule 10)

- **What is projected.** The L2tpTunnel, every L2tpSession and every
  handed-off PppoeSession with its bridge member, to every member of
  the tunnel's group, with the group's local address on the Srg.
  Ids, addresses and the peer's port are the CP's or the peer's and
  mean the same on every member.
- **What changes on a group state change.** Nothing in an entity.
  The active member advertises the local address's host route by
  the group's policy and the backup by its own. A backup forwards
  the data that still arrives (ADR 0079 point 13), generates no LCP
  echo (R-108) and its copy of a control message is dropped at the
  driver (ADR 0080 point 7). The CP sends through the serving
  member; a control message lost in flight is retransmitted by its
  sender. Ns, Nr and the queue are the CP's and do not move.
- **What a switchover costs.** Nothing with data sequencing off. A
  session that sends Ns restarts its counter on the new active (ADR
  0069 point 6); a LAC session's flag of choice 2 is relearned from
  the LNS's next data message. Both are the stated limit.
- **What survives a CP takeover.** Every established tunnel whose
  tunnel profile the tree still holds (ADR 0084 point 5), from its
  record, with one forward resynchronisation, if the new leader
  acknowledges inside the peer's cycle (31 s at RFC timers). An
  exchange in flight is withdrawn. The dead list and the counters
  are lost; the Call Serial Number resumes above its last block.
- **A member lost.** The entities follow the group rule of ADR 0046
  like any session.
- **An LNS session, as built (vbng #561).** The tunnel group's
  circuit and the L2tpSession go to every member of the group,
  whatever its requested state: the session first at the ICCN with
  no address, then at Commit with its addressing, echo offload and
  link RA (ADR 0087 point 1). The RA is sent by the member whose
  group is active and by no backup, the gate being the group's state
  in bng_srg, as the echo's is in bng_l2tp. Nothing in the entity
  changes on a switchover. A CP takeover resumes the tunnel from its
  record, reads its established calls from the placed sessions and
  rebuilds each link from the session's `ppp` evidence. The
  switchover of an LNS group of two members, both ways, is proven by
  tests/48 (vbng #564).
- **The exit test** is tests/48: both directions, both roles, and
  both underlay families between our own two ends, with no
  L2TP-specific path in the switchover. Our LAC and our LNS on the
  same member at once (a tunnel whose two ends are one UP) is not a
  deployment and not a lab case. Nor is a member in both groups: it
  owns both groups' addresses, so its LAC's tunnel ends at its own
  backup copy of the LNS (tests/48's as built). The own-to-own cases
  keep the two groups on disjoint members.

## No-lock-in answers (rule 9)

- A second access protocol: a fourth frontend that runs PPP uses
  `internal/cp/ppp` and `HandOff` and touches neither the core nor
  the l2tp component. The seam test proves the handoff under a
  tunnel type that is not L2TP's.
- A second transport: a tunnel group is one more member of the
  transport and arrival oneofs behind a capability; a LAC circuit
  behind any handover takes the same three-leaf binding; the tunnel
  is routed in a network instance and what carries the instance is
  the instance's.
- A non-VPP UP: the contract asks for a tunnel, a session, a bridge
  member, the checksum rule, a DSCP, the redirect by entity with two
  rates, and the capability bits. The handles, the owner threads,
  the flow label's hash and the S bit octet are bng_l2tp's own.
- Hardcoded policy: none. The constants are the protocol's (port
  1701, each AVP's M bit, Appendix A, TTL 64) or a component's
  internal bound that no operator would set (the ZLB delay, the
  serial block). Every figure an operator or a partner could differ
  on is a leaf, and the leaves with no text behind a default have
  none.

## The state tables and the codes

The three state tables of rfc2661 section 7 and the code tables
follow, each RFC row with the ledger id it carries and what this
design fixes for it.

### The PPP disconnect cause table (rfc3145; ADR 0078 point 5)

rfc3145 defines codes 0 to 20 (its section 6). The Control Protocol
Number "may be 0 unless mentioned otherwise" and the Direction
"SHOULD be 0 unless documented otherwise" (section 2); Direction is
the sender's view, 1 at the peer and 2 local. The LNS knows the code
from the engine's own finish reason, which `ppp.Link` reports with
the event: the terminate cause alone cannot pick it, LOST_CARRIER
being the cause behind five codes. File and line are today's, in
`internal/cp/pppoe` until the engine moves. A received code above 20
changes nothing: the cause is the one the CDN's Result Code gives.

| Code | rfc3145 sec 3 | Sent when | Control Protocol Number and Direction sent | Read on receive into |
| --- | --- | --- | --- | --- |
| 0 | "No information available." (3.1) | never sent: a CDN with no PPP reason carries no cause AVP (ADR 0078 point 5, "for a PPP reason") | - | none: the cause stays the one the CDN's Result Code gives |
| 1 | "Administrative disconnect." (3.1) | LAC and LNS: the session ends with ADMIN_RESET, the operator's clear or a dynamic authorization disconnect (internal/cp/pipeline/actions.go:29, dynauth.go:178). A timeout is not administrative: at a LAC it sends no cause AVP, at an LNS it is code 3 | 0, Direction 0 | ADMIN_RESET |
| 2 | "Link Control Protocol (LCP) renegotiation at LNS disabled; LNS expects proxy LCP information, LAC did not send it." (3.1) | never sent: an LNS in ADOPT with nothing acceptable renegotiates (ADR 0077 point 7), so no LNS of ours has renegotiation disabled | - | LOST_SERVICE |
| 3 | "Normal Disconnection, LCP Terminate-Request sent. Valid Direction values are: 1: LCP Terminate-Request sent by peer 2: LCP Terminate-Request sent by local" (3.1) | LNS: the subscriber's Terminate-Request arrives (lcp.go:208, USER_REQUEST), Direction 1. LNS: our engine closes the link with a Terminate-Request for a cause no other row takes (frontend.go:1170, the default branch: IDLE_TIMEOUT, SESSION_TIMEOUT, USER_ERROR of a Code-Reject or Protocol-Reject at lcp.go:216, 231), Direction 2 | 0, Direction 1 or 2 as in Sent when | Direction 1: USER_REQUEST (as lcp.go:208). Direction 2 or 0: NAS_REQUEST (the far end closed a working link for a reason of its own) |
| 4 | "Compulsory encryption required by a PPP peer was refused by the other. Valid Direction values are: 1: Required by local; refused by peer 2: Required by peer; refused by local" (3.1) | never sent: the engine negotiates no encryption | - | USER_ERROR |
| 5 | "FSM (Finite State Machine) Timeout error. (PPP event "TO-".)" (3.2) | LNS: LCP's TO- (automaton.go:213) finishes the link with no cause set, which is LOST_CARRIER (frontend.go:886-887) | 0xc021, Direction 0 | LOST_CARRIER |
| 6 | "No recognizable LCP packets were received." (3.2) | never sent: the engine has no event apart from code 5's TO- for a peer that sent nothing | - | LOST_CARRIER |
| 7 | "LCP failure: Magic Number error; link possibly looped back." (3.2) | never sent: a looped Magic-Number is counted and the packet dropped, the link is not closed for it (lcp.go:289-303) | - | LOST_CARRIER |
| 8 | "LCP link failure: Echo Request timeout." (3.2) | LNS: the UP's keepalive timeout event of the offloaded echo ends the session with LOST_CARRIER (internal/cp/pipeline/pipeline.go:2156) | 0xc021, Direction 0 | LOST_CARRIER |
| 9 | "Peer has unexpected Endpoint-Discriminator for existing Multilink PPP (MP) bundle." (3.2) | never sent: the engine has no Multilink | - | USER_ERROR |
| 10 | "Peer has unexpected MRRU for existing MP bundle." (3.2) | never sent: the engine has no Multilink | - | USER_ERROR |
| 11 | "Peer has unexpected Short-Sequence-Number option for existing MP bundle." (3.2) | never sent: the engine has no Multilink | - | USER_ERROR |
| 12 | "Compulsory call-back required by a PPP peer was refused by the other. Valid Direction values are: 1: Required by local; refused by peer 2: Required by peer; refused by local" (3.2) | never sent: the engine negotiates no call-back | - | USER_ERROR |
| 13 | "FSM Timeout error." (3.3) | LNS: no authentication response before the CHAP Challenge count or the PAP deadline runs out (auth.go:108-120, LOST_CARRIER) | 0xc223 for CHAP, 0xc023 for PAP, the protocol LCP agreed; Direction 0 | LOST_CARRIER |
| 14 | "Peer has unexpected authenticated name for existing MP bundle." (3.3) | never sent: the engine has no Multilink | - | USER_ERROR |
| 15 | "PPP authentication failure: Authentication protocol unacceptable. Valid Direction values are: 1: All local authentication protocols were rejected by the peer. 2: All authentication protocols requested by peer were unacceptable or unimplemented locally." (3.3) | LNS: the peer Configure-Rejects our Authentication-Protocol option (lcp.go:426, USER_ERROR) or Protocol-Rejects PAP or CHAP (lcp.go:253-255, USER_ERROR), Direction 1. Direction 2 is never sent: we never authenticate ourselves to the peer, a peer's request for it is answered in LCP and closes nothing | the authentication protocol we offered last (0xc223 or 0xc023); Direction 1 | USER_ERROR (as lcp.go:426) |
| 16 | "PPP authentication failure: Authentication failed (bad name, password, or secret). Valid Direction values are: 1: Authentication of peer identity by local system. 2: Authentication of local identity by peer system." (3.3) | LNS: AAA refuses the subscriber (auth.go:215, USER_ERROR), and AAA refuses adopted proxy credentials (ADR 0077 point 8); no Message text, the same fields whatever was wrong (ADR 0078 point 5, L2TP-DC-14). Direction 2 is never sent | 0xc223 for CHAP, 0xc023 for PAP, for adopted credentials the proxy authentication type's; Direction 1 | USER_ERROR (as auth.go:215) |
| 17 | "FSM Timeout error." (3.4) | LNS: an NCP's TO- finishes it with no other NCP active, which closes the link with LOST_CARRIER (ncpFinished, frontend.go:836-842; ipv6cp.go:275) | 0x8021 or 0x8057, the NCP that finished last; Direction 0 | LOST_CARRIER |
| 18 | "No NCPs available (all disabled or rejected); no NCPs went to Opened state. (Control Protocol Number may be zero only if neither peer has enabled NCPs.)" (3.4) | LNS: the peer Protocol-Rejects IPCP with IPv6CP not active (lcp.go:233-243, then ncpFinished, LOST_CARRIER) | 0x8021 or 0x8057, the NCP rejected last; Direction 0 | LOST_CARRIER |
| 19 | "NCP failure: failed to converge on acceptable addresses. Valid Direction values are: 1: Too many Configure-Naks received from peer. 2: Too many Configure-Naks sent to peer." (3.4) | never sent: the engine has no event for non-convergence; after Max-Failure its Naks become Rejects and an NCP that never opens ends by TO-, code 17 | - | LOST_SERVICE |
| 20 | "NCP failure: user not permitted to use any addresses. Valid Direction values are: 1: Local link address not acceptable to peer. 2: Remote link address not acceptable to local system." (3.4) | LNS: the address stage refuses the session (session.go:192-194, LOST_SERVICE) | 0x8021 or 0x8057, the family refused; Direction 0, since neither listed value words a pool with nothing to give (sec 2: 0 unless documented otherwise) | LOST_SERVICE (as session.go:194) |

### The result and error codes we send (rfc2661 4.4.2)

The Result Code AVP is never hidden and has M set (L2TP-36); the
Error Message is UTF-8 (L2TP-37) and is sent only where a row says
so. Where 4.4.2 has a line for the event, that line is the code;
where it has none, result 2 with error 6 and a text that names the
event, the list's own catch-all. Row numbers have gaps: they are the
numbers the state tables cite.

| # | Situation | Message | Result | Error | Source |
| --- | --- | --- | --- | --- | --- |
| S1 | An SCCRQ without the Host Name its peer entry requires | StopCCN | 4 | - | 4.4.2 "Requester is not authorized to establish a control channel"; ADR 0075 point 8 |
| S2 | An SCCRQ over the tunnel limit per peer | StopCCN | 2 | 4 | ADR 0076 point 12; 4.4.2 "Insufficient resources to handle this operation now" (L2TP-40) |
| S3, S4 | An SCCRQ or an SCCRP whose Protocol Version is not 1.0 | StopCCN | 5 | 0x0100, the version and revision as the Protocol Version AVP writes them | 4.4.2 "Error Code indicates highest version supported"; L2TP-162 |
| S5, S6 | A Challenge Response that is absent or wrong, in the SCCCN (responder) or the SCCRP (initiator) | StopCCN | 4 | - | 5.1.1, "establishment of the tunnel MUST be disallowed" (L2TP-99); 4.4.2's one line for a failed authorization |
| S7 | A peer's Challenge when we hold no secret for it | StopCCN | 4 | - | the note's tunnel authentication row; ADR 0075 point 7 |
| S8 | The SCCRP's Host Name is not the set's Tunnel-Server-Auth-ID | StopCCN | 4 | - | ADR 0074 point 7, "a failed tunnel authentication" |
| S10 | The tie breaker lost | nothing | - | - | 4.4.3, "MUST silently discard its tunnel" (L2TP-51) |
| S11, S12 | An unknown AVP with M set, a reserved AVP bit set, a peer's Tunnel Recovery AVP | StopCCN in a tunnel message, CDN in a call message | 2 | 8, with the AVP's attribute as the Error Message | L2TP-20 to L2TP-22, L2TP-42; reading 13 |
| S13 | A known AVP of the wrong length, or with a value its type forbids (a Receive Window Size of 0) | StopCCN or CDN, as S11 | 2 | 2 for a length, 3 for a value | 4.4.2 "Length is wrong", "One of the field values was out of range"; L2TP-152; reading 22 |
| S14 | A message without an AVP section 6 requires in it | StopCCN or CDN, as S11 | 2 | 6, with the missing AVP named as the Error Message | 7.1; 4.4.2 has no line for it and error 6 is the list's own catch-all, which L2TP-43 asks to carry text |
| S15 | An unknown message type with M set (a peer's FSQ or FSR) | StopCCN | 2 | 6, with the type as the Error Message | 4.4.1, "the tunnel MUST be cleared" (L2TP-33); reading 13 |
| S16 | A tunnel message out of sequence | StopCCN | 7 | - | 4.4.2 "Finite State Machine error"; reading 1 |
| S17 | A call message out of sequence | CDN | 2 | 6, with the message and the state as the Error Message | 7.4.1, 7.4.2; reading 1. The CDN list has no state machine line |
| S18 | Retransmission exhausted | nothing | - | - | 5.8 names no message, and its retention binds a shutdown "for reasons other than loss of connectivity". The tunnel and its sessions are cleared, the entity deleted and the peer enters its dead time (ADR 0076 point 11) |
| S19, S20 | The `clear` action; an empty tunnel closed | StopCCN, no CDN per session | 1 | - | 4.4.2 "General request to clear control connection"; 5.7 |
| S21 | The component stops | nothing | - | - | A stop is a restart or a takeover and the record resumes the tunnel (ADR 0070 point 5). An operator who wants tunnels closed clears them |
| S22 | An OCRQ | CDN | 5 | - | 4.4.2 "lack of appropriate facilities being available (permanent condition)": there is no bearer to dial on |
| S23 | An ICRQ over the session limit | CDN | 4 | - | ADR 0076 point 12 (L2TP-39) |
| S24 | An ICCN with Sequencing Required where a member lacks the capability | CDN | 5 | - | as S22: a facility this LNS does not have |
| S25 | A session ended from our side, either role, for a terminate cause | CDN | 1 for LOST_CARRIER and USER_REQUEST (the subscriber's side ended it: a PADT, a Terminate-Request, an echo or FSM timeout); 3 for every other cause | - | 4.4.2 "loss of carrier", "administrative reasons". The Result Code says only whether the subscriber's side went away or we cleared the call; the PPP reason is the rfc3145 AVP's, sent beside it by the table above |
| S26 | The same before the ICRQ was sent | nothing | - | - | 7.4.1, wait-tunnel |
| S32 | The SCCRP's DS answer and `dscp-unsupported` STOP (initiator) | StopCCN | 8 | - | rfc3308 section 3 and section 10; ADR 0078 point 8 |
| S33 | The ICRP's DS answer and `dscp-unsupported` STOP (LAC) | CDN | 12 | - | rfc3308 section 4 and section 10 |
| S34 | A tunnel withdrawn from its exchange at a restore | StopCCN when the record holds the peer's id | 1 | - | ADR 0070 point 5 |
| S35 | A call withdrawn from its exchange at a restore | CDN when the record holds the peer's id | 4 | - | ADR 0070 point 5; "temporary condition": the same call can be placed again |
| S37 | A message other than a CDN for a session we do not hold | CDN, Assigned Session ID 0 | 2 | 5 | ADR 0070 point 7; 4.4.2 "The Session ID is invalid in this context" |
| S38 | An ICRQ on a tunnel that is not established | CDN | 2 | 1 | 5.0; 4.4.2 "No control connection exists yet for this LAC-LNS pair" (vbng #561) |
| S39 | An ICRQ when no frontend serves the L2TP access protocol | CDN | 5 | - | as S22 and S24: a facility this LNS does not have (vbng #561) |
| S40 | An ICCN whose L2tpSession could not be applied to the members | CDN | 4 | - | ADR 0087 point 1; "temporary condition", as S23 and S35: the same call can be placed again |
| S41 | An ICRQ whose Assigned Session ID another call of the tunnel has | CDN, Assigned Session ID 0 | 2 | 3 | 4.4.4, the id names one session; 4.4.2 "One of the field values was out of range", as S13 (vbng #561) |
| S42 | A tunnel whose peer acknowledged our SCCRQ or SCCRP and sent no SCCRP or SCCCN within one cycle | StopCCN | 1 | - | ADR 0087 point 13; the general request of S19 and S34 |
| S43 | A call whose peer acknowledged our ICRQ or ICRP and sent no ICRP or ICCN within one cycle | CDN | 4 | - | ADR 0087 point 13; "temporary condition", as S23 and S35 |

No received Result Code changes what we do: ADR 0076 point 6 decides
by which message arrived and in what state, and a denylist by code
is deferred (its point 13). rfc3308's 8 and 12 are recognised and
shown. What follows a received message:

| # | Received | State | What follows | Source |
| --- | --- | --- | --- | --- |
| R1 | StopCCN, any code | Our tunnel in its exchange (LAC) | Acknowledged, the state kept for the retention; the LNS address enters its dead time; the sessions waiting on the tunnel move to the next candidate | ADR 0076 points 1 and 6; 5.7 |
| R2 | StopCCN, any code | An established tunnel | Acknowledged and kept for the retention; every session on it ends through the routine with no CDN; no dead time | 6.4 (L2TP-118); ADR 0071 point 5 |
| R3 | CDN, any code | Answering our ICRQ (LAC) | That session moves to the next candidate; no dead time | ADR 0076 point 6 |
| R4 | CDN, any code | An established session at a LAC | The session ends through the routine and the frontend sends the PADT | ADR 0071 point 5; 7.4.1 |
| R5 | CDN, any code | A session at an LNS | The session ends through the routine | 7.4.2 |
| R6 | Error Code 7, "Try another" | In a StopCCN or CDN that answers our SCCRQ or ICRQ | R1 or R3, which already try another. On an established tunnel or session it changes nothing: the PPP that ended is not moved (ADR 0076 point 11) | 4.4.2 (L2TP-41) |

The terminate cause of a session the far end ended is read from the
rfc3145 AVP when the CDN carries one (the table above). Without one
it is read from the Result Code: 1 and 7 are LOST_CARRIER, 3 is
ADMIN_RESET, every other code and every StopCCN or cleared tunnel is
LOST_SERVICE. The code and any Error Message are logged with the
ended session. Its accounting Stop waits for the member's final
report like any other ending's (ADR 0033's amendment of 2026-12-14):
the member still holds the session's counters when the far end ends
it.

As built (vbng #560): the rfc3145 AVP is not read yet (vbng #563),
so the cause is the Result Code's. "Every other code" includes the
reserved 0, which bngblaster's LNS sends (ADR 0084 point 10). The
state tree keeps no ended session, so the code and the message are
in the ending's log line and nowhere in state. Of the rows we send,
those only the receiver of an SCCRQ, an SCCCN, an ICRQ or an ICCN
can reach (S1 to S3, S5, S23 and S24) came with vbng #561, and S32
and S33 are vbng #563's.

As built (vbng #561, ADR 0087): rows S1 to S3, S5, S23 and S24 are
sent, with S7 and S11 to S14 from the responder's side, and rows S38
to S43 are the build's own, the first four for events the table had
no row for and the last two the stalled exchange of point 13. A
Host Name mismatch (S1) is counted as `tunnels-refused`. An SCCRQ
with no Protocol Version AVP is S14, not S3. An Assigned Tunnel ID
or Assigned Session ID of 0 is S13. An ICRQ with no session id free
is answered as S23. The CDN of S25 from an LNS carries no rfc3145
AVP yet; a link that never opened for want of a first frame is
ended with result 1 (point 17), and a restored call the pipeline
holds no session for with S35 (point 1). The log line of an ended
call or session, in both roles, carries `by` as its last attribute:
`CDN` or `StopCCN` for the peer's, with its codes before it, `tunnel
cleared by the operator`, `tunnel lost, retransmission exhausted`,
`our CDN for a message that was not acceptable`, `tunnel closed
from our side` or `local failure`.
`TestTheFarEndsLineKeepsItsAttributesInTheOrderTheSuitesMatch` holds
the order of the attributes.

### The control connection (rfc2661 7.2.1)

State, Event, Action and New State are the RFC's words. The tables
do not encode timeouts (7.0): retransmission exhaustion clears a
tunnel in any state (row S18).

| # | State | Event | Action | New State | Ledger id | Here |
| --- | --- | --- | --- | --- | --- | --- |
| C1 | idle | Local Open request | Send SCCRQ | wait-ctl-reply | L2TP-156 | The request is a handed-off session that finds no tunnel of its key, or a full one (ADR 0076 points 3 and 4, reading 4). The tunnel record is written before the SCCRQ leaves (ADR 0070 point 2). The SCCRQ carries a Tie Breaker  and a Challenge when the tunnel has a secret . Its retransmission count is `max-retransmissions-not-established`, counted by choice 1 (ADR 0076 point 5) |
| C2 | idle | Receive SCCRQ, acceptable | Send SCCRP | wait-ctl-conn | L2TP-156 | Acceptable is and ADR 0076 point 12: it matches a tunnel group circuit, its limits are not reached and the group is served here; plus the CP-side tests of reading 2. It arrives by the tunnel id zero rule of ADR 0080 point 1. The record is written before the SCCRP leaves (ADR 0070 point 2). A retransmitted SCCRQ is matched to its tunnel by the peer's address, port and Assigned Tunnel ID (ADR 0080 point 1,) |
| C3 | idle | Receive SCCRQ, not acceptable | Send StopCCN, Clean up | idle | L2TP-156 | Reading 2: met for every SCCRQ that reaches the CP and fails a CP-side test (rows S1 to S3, S7 and S11 to S15). An SCCRQ the UP's filter refuses (destination not a tunnel group's address, or source outside its peers) is dropped and counted and gets no StopCCN (ADR 0080 point 1). After the StopCCN the state is kept for the retention of choice 1 (L2TP-128) |
| C4 | idle | Receive SCCRP | Send StopCCN Clean up | idle | L2TP-156 | An SCCRP whose tunnel id finds no tunnel on the UP is dropped and counted there and never reaches the CP (ADR 0080 point 1: "redirected in exactly two cases and dropped and counted in every other"). The RFC's StopCCN for it is not sent, for reading 2's reason. One that reaches a tunnel in its retention after a StopCCN is acknowledged and changes nothing (5.7, choice 1) |
| C5 | idle | Receive SCCCN | Clean up | idle | L2TP-156 | As C4: dropped at the UP when its tunnel id finds no tunnel (ADR 0080 point 1); nothing is sent, as written |
| C6 | wait-ctl-reply | Receive SCCRP, acceptable | Send SCCCN, Send tunnel-open event to waiting sessions | established | L2TP-157 | Acceptable adds to the RFC: the version (L2TP-162,), the Challenge Response when we challenged (L2TP-99), the Host Name equal to Tunnel-Server-Auth-ID when the set names one (ADR 0074 point 7), and the rfc3308 answer under `dscp-unsupported` (ADR 0078 point 8). The peer's port and tunnel id are learned here and change the L2tpTunnel in place (design/l2tp.md "The contract"). The waiting sessions are those that arrived while the exchange was in flight (ADR 0076 Context) |
| C7 | wait-ctl-reply | Receive SCCRP, not acceptable | Send StopCCN, Clean up | idle | L2TP-157 (and L2TP-162 for the version) | Rows S4, S6 to S8, S11 to S15 and S32. The peer enters its dead time when the cause is tunnel authentication (ADR 0076 point 6) and the waiting sessions move to the next LNS (ADR 0076 point 1). Retention by choice 1 |
| C8 | wait-ctl-reply | Receive SCCRQ, lose tie-breaker | Clean up, Re-queue SCCRQ for idle state | idle | L2TP-157 (the rule is L2TP-51, L2TP-52, L2TP-161) | Note line 905: "the 4.4.3 rules applied on receive"; nothing is sent (row S10). The peer's SCCRQ reaches the CP only through the tunnel id zero rule, so only when the peer's address is within a tunnel group's peers (ADR 0080 point 1); otherwise it is dropped at the UP and no collision is seen. The 7.2.1 prose points to "Section 5.8" for the collision and the rule is in 4.4.3  |
| C9 | wait-ctl-reply | Receive SCCCN | Send StopCCN Clean up | idle | L2TP-157 | Reading 1: a tunnel-level message out of sequence clears the tunnel with a StopCCN (row S16). Retention by choice 1 |
| C10 | wait-ctl-conn | Receive SCCCN, acceptable | Send tunnel-open event to waiting sessions | established | L2TP-158 (and L2TP-163 for the challenge response) | Acceptable is the Challenge Response when we challenged in the SCCRP (L2TP-63, L2TP-99). As the responder we have no sessions waiting: an LNS opens no call (7.4.2), so the event has no receiver here. The record holds "established" before the acknowledgement is sent (ADR 0070 point 2) |
| C11 | wait-ctl-conn | Receive SCCCN, not acceptable | Send StopCCN, Clean up | idle | L2TP-158, L2TP-163 | Rows S5 and S11 to S15. Retention by choice 1 |
| C12 | wait-ctl-conn | Receive SCCRP, SCCRQ | Send StopCCN, Clean up | idle | L2TP-158 | Reading 1 (row S16). A retransmission of the SCCRQ that opened this tunnel is not this row: it is a duplicate, matched by the peer's address, port and Assigned Tunnel ID and acknowledged (ADR 0080 point 1,L2TP-121) |
| C13 | established | Local Open request (new call) | Send tunnel-open event to waiting sessions | established | L2TP-159 | As written, for a tunnel below its session limit; a full tunnel is not offered and a second of the same key is opened up to the tunnel limit (ADR 0076 point 4) |
| C14 | established | Admin Tunnel Close | Send StopCCN Clean up | idle | L2TP-159, L2TP-164 | The closes are the `clear` action (ADR 0075 point 13), an empty tunnel at once or after `idle-timeout` ; rows S19 and S20; a stopping component closes nothing (row S21). A StopCCN alone, no CDN per session . The state is kept and acknowledgements are sent for one full retransmission cycle from the profile's timers, 47 s at the defaults (choice 1,L2TP-128), and the record is deleted after it (ADR 0070 point 2) |
| C15 | established | Receive SCCRQ, SCCRP, SCCCN | Send StopCCN Clean up | idle | L2TP-159 | Reading 1 (row S16). An SCCRQ with tunnel id zero from the same peer with another Assigned Tunnel ID is not this row: it is a new tunnel (L2TP-96, ADR 0080 point 1). Retention by choice 1 |
| C16 | idle wait-ctl-reply, wait-ctl-conn, established | Receive StopCCN | Clean up | idle | L2TP-160 | A ZLB is sent and the state kept for one full retransmission cycle so a retransmitted StopCCN is acknowledged (5.7, L2TP-117; choice 1: 47 s at the defaults, not 31 s). A StopCCN with tunnel id zero from a peer that never had our id is redirected by the same filter rule and matched by the peer's address, port and its Assigned Tunnel ID AVP (reading 3, L2TP-60). row R1 and R2 say what follows |

As built (vbng #561, ADR 0087), what the receiver's rows differ in.
Rows C2 and C3 run on the provider goroutine, in the order of step 1
of the LNS session; a tunnel group no tunnel can be made for drops
the SCCRQ and sends no StopCCN, the capability case of reading 2,
and the cap of point 14 drops it before any test. Row C8's other
half, "Re-queue SCCRQ for idle state", is the component's: the
peer's SCCRQ is taken as in idle only when it won outright against
every tunnel of ours to that peer still in wait-ctl-reply. Where
ours won, or the peer's SCCRQ carried no Tie Breaker, our tunnel
stands and the peer's SCCRQ is the loser's, dropped and counted
(`sccrq-tie-breaker`). On equal values ours is discarded silently
and the peer's is dropped too. Wait-ctl-conn has one exit the table
lacks, the stall of point 13 (row S42). Row C14's empty tunnel is
closed the same way in both roles, a tunnel a peer opened when its
last call clears (point 19). `TestEveryCellOfTheControlConnectionTable`,
`TestAPeersSccrqCollidesWithOurTunnelToIt`,
`TestAnSccrqThatFailsACpSideTestIsAnsweredWithAStopCcn`.

### The LAC's incoming call (rfc2661 7.4.1)

There is no bearer line. What stands in for "bearer ring" is Admit
returning a tunnel set, and for "bearer line drop" the PADT or any
access-side end.

| # | State | Event | Action | New State | Ledger id | Here |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | idle | Bearer Ring or Ready to indicate incoming conn. | Initiate local tunnel open | wait-tunnel | L2TP-170 (L2TP-166) | There is no bearer ring. "Ready to indicate incoming conn." is Admit returning a tunnel set on a circuit with a LAC binding: the LAC has completed LCP and authentication first (6.6's second alternative, L2789 to L2794; reading 17). ADR 0071 point 4's order: Commit installs the PppoeSession first, with no addressing, no NAT and no bridge member, then the provider selects the LNS (ADR 0076) and finds or opens the tunnel. The authentication reply is held (ADR 0077 point 2) |
| A2 | idle | Receive ICCN, ICRP, CDN | Clean up | idle | L2TP-170 | A CDN for a session we do not hold is acknowledged and nothing more. An ICCN or ICRP for one is answered with a CDN (row S37): ADR 0070 point 7 goes past the RFC's silent clean up on purpose, so a peer learns of a session a restore lost |
| A3 | wait-tunnel | Bearer line drop or local close request | Clean up | idle | L2TP-171 | No bearer line: what stands in is the subscriber's PADT or any access-side end, which releases the handoff and leaves the queue (ADR 0071 point 5, ADR 0076 point 10). Nothing is sent (row S26). When every LNS of the set has failed, the provider reports it and the frontend sends a Terminate-Request with no verdict (ADR 0076 points 9 and 10) |
| A4 | wait-tunnel | tunnel-open | Send ICRQ | wait-reply | L2TP-171 | As written. The session id is the CP's and random , the Call Serial Number comes from the one counter per CP (choice 3), Bearer Type is sent with neither bit set , the access line AVPs and the Session DS AVP by their leaves (ADR 0078 points 2 and 7). The record is written before the ICRQ leaves (ADR 0070 point 2) |
| A5 | wait-reply | Receive ICRP, acceptable | Send ICCN | established | L2TP-172 | The ICCN carries the connect speeds (reading 5), Framing Type sync , proxy LCP and proxy authentication by leaf (ADR 0077 points 4 and 5; choice 4 for a NONE circuit) and the rfc3437 AVPs (ADR 0077 point 9). ADR 0071 point 4 and ADR 0077 point 2 put our "established" later than the RFC's: the provider reports the session established after the ICCN is acknowledged and the entity is applied again with its bridge member, and only then is the held PAP Ack or CHAP Success sent |
| A6 | wait-reply | Receive ICRP, Not acceptable | Send CDN, Clean up | idle | L2TP-172 | Rows S12 to S14 and S33 (the rfc3308 stop under `dscp-unsupported`, ADR 0078 point 8). The session then moves to the next LNS as a failed candidate (ADR 0076 point 1) |
| A7 | wait-reply | Receive ICRQ | Send CDN Clean up | idle | L2TP-172 | Reading 1: a call-level message out of sequence ends that call with a CDN, not the tunnel (row S17) |
| A8 | wait-reply | Receive CDN ICCN | Clean up | idle | L2TP-172 | A CDN: the LNS refused this call, the session moves to the next LNS and the peer does not enter its dead time (ADR 0076 point 6; row R3). An ICCN: the call ends and, past the RFC's row, a CDN is sent (reading 1, row S17) |
| A9 | wait-reply | Local close request or Bearer line drop | Send CDN, Clean up | idle | L2TP-172 | No bearer line: the PADT or any access-side end releases the handoff and the provider sends the CDN (ADR 0071 point 5; rows S25). L2TP-169: "If the call terminated before the LNS could accept it, a CDN is sent by the LAC" |
| A10 | established | Receive CDN | Clean up | idle | L2TP-173 | The provider reports the far end ended and the pipeline terminates the session through its one teardown routine, whose frontend Ending sends the PADT (ADR 0071 point 5). An rfc3145 AVP is read into the terminate cause (ADR 0078 point 6). row R4 |
| A11 | established | Receive ICRQ, ICRP, ICCN | Send CDN, Clean up | idle | L2TP-173 | Reading 1 (row S17); then as A10 on the access side |
| A12 | established | Bearer line drop or local close request | Send CDN, Clean up | idle | L2TP-173 | No bearer line: the PADT is the only thing that returns to the CP after the handoff (ADR 0077 point 3), and it, an administrative disconnect or any other access-side end releases the handoff and the provider sends the CDN (ADR 0071 point 5; row S25). The LAC sends the rfc3145 AVP only for an administrative disconnect (ADR 0078 point 5) |

### The LNS's incoming call (rfc2661 7.4.2)

| # | State | Event | Action | New State | Ledger id | Here |
| --- | --- | --- | --- | --- | --- | --- |
| N1 | idle | Receive ICRQ, acceptable | Send ICRP | wait-connect | L2TP-174 | Acceptable: the tunnel is below the profile's session limit (ADR 0076 point 12) and the AVPs pass. The ICRP carries our random session id  and the Session DS AVP by ADR 0078 point 8. The access line AVPs are kept as the session's evidence (ADR 0078 point 4). The record is written before the ICRP leaves (ADR 0070 point 2) |
| N2 | idle | Receive ICRQ, not acceptable | Send CDN, Clean up | idle | L2TP-174 (L2TP-168) | Rows S23 (the session limit) and S12 to S14. The bearer reasons of 7.4 (L3244) are n/a: there is no bearer service to authorize |
| N3 | idle | Receive ICRP | Send CDN Clean up | idle | L2TP-174 | Reading 1 (row S17). For a session id we do not hold, row S37 |
| N4 | idle | Receive ICCN | Clean up | idle | L2TP-174 | Past the RFC's silent clean up, a CDN is sent (ADR 0070 point 7, row S37) |
| N5 | wait-connect | Receive ICCN acceptable | Prepare for data | established | L2TP-175 | "Prepare for data" is the session admitted like any session on the tunnel group's circuit (ADR 0071 point 2) and its PPP link started with the proxy input: ADOPT when acceptable, else RENEGOTIATE (ADR 0077 points 6 to 8), within the rfc3437 options (ADR 0077 point 10, reading 10). The L2tpSession sends Ns when the ICCN carried Sequencing Required (choice 2, L2TP-83, L2TP-109). A Private Group ID is kept on the evidence (reading 6) |
| N6 | wait-connect | Receive ICCN not acceptable | Send CDN, Clean up | idle | L2TP-175 | Rows S24 (Sequencing Required and a member without `l2tp_data_sequencing`) and S12 to S14. A Framing Type not in the capabilities we advertised is "rejected" by 4.4.3 (L2TP-46); we advertise both  |
| N7 | wait-connect | Receive ICRQ, ICRP | Send CDN Clean up | idle | L2TP-175 | Reading 1 (row S17). An ICRQ here means one whose header names this session; an ICRQ with session id zero is a new call (L2TP-67, row N1) |
| N8 | idle, wait-connect, established | Receive CDN | Clean up | idle | L2TP-177 | The session ends through the one teardown routine; an rfc3145 AVP is read into the terminate cause (ADR 0078 point 6); row R5. In idle nothing is held and nothing is sent, as written |
| N9 | wait-connect established | Local Close request | Send CDN, Clean up | idle | L2TP-175 (wait-connect), L2TP-176 (established) | The local closes are the PPP engine's ends, with the rfc3145 AVP beside the Result Code (ADR 0078 point 5), a failed adopted authentication (ADR 0077 point 8), an administrative disconnect and the pipeline's other causes; row S25 gives the Result Code of each. The CDN is the frontend's Ending (ADR 0071 point 2) |
| N10 | established | Receive ICRQ, ICRP, ICCN | Send CDN Clean up | idle | L2TP-176 | Reading 1 (row S17) |

As built (vbng #561, ADR 0087), what differs from the rows. Row N1's
ICRP carries no Session DS AVP and the ICRQ's Access Line AVPs are
not kept yet (vbng #563). Row N2 also refuses an ICRQ on a tunnel
that is not established (row S38), one with no frontend to serve it
(row S39), and one whose Assigned Session ID is 0 or is one another
call of the tunnel already has (rows S13 and S41: rfc2661 4.4.4 has
the id name one session, and the call that holds it is untouched).
Row N5's "Prepare for data" starts with the L2tpSession applied to
every member, with no address, and only then is the frontend told
(point 1); an apply that fails is row N6 with the CDN of row S40.
Row N9 in wait-connect has no local event: a call has no owner
before its ICCN is accepted, the frontend learning of it only then,
so nothing of ours can ask to close it. What clears such a call
from our side is the stall of point 13, a CDN and a clean up (row
S43), or its tunnel's own end. A CDN that arrives for it (row N8)
cleans up and is reported to nobody. Row N9 established is the
frontend's `Ending` or its own end of a session not yet committed,
both through the component (row S25).
`TestEveryCellOfTheLnsIncomingCallTable`,
`TestAnIcrqThatAssignsASessionIdAnotherCallHasIsRefused`,
`TestAPeersCallWhoseIcrpIsAcknowledgedAndNeverAnsweredIsClearedWithACdn`,
`TestAPeersCallEndedFromOurSideIsClearedWithACdn`.

The outgoing call tables of 7.5 are not implemented: an OCRQ is
answered with the CDN of row S22 and an OCRP or OCCN names a session
we do not hold (row S37).

## Ledger mapping

Every row of research/l2tp.md, 394 ids, each once. A row names where
the requirement lives and what closes it; every Go test and lab case
named is the implementation issue's to write, and the row stays open
in the note until it exists. `TestEveryAvpOf44EncodesWithItsMBitAndLength`
and `TestEveryExtensionAvpEncodesWithMClearAndItsLength` are
table-driven over the AVPs, and a row that cites one names its AVP.
"n/a", "deferred" and "recorded gap" rows keep the note's or the
ADR's reason. "(unproven on the rig)" marks a row whose only proof
is ours: a Go test against the RFC's text, a byte check, or our own
two ends.

As built (vbng #560). 124 of the issue's 133 ids are done in the
note with the tests below; the rows whose named tests changed are
corrected in place. Nine are not done and stay open in the note with
what is proven in their evidence cell. They bind more than this
issue built, their rows having named a test of a file a later issue
owns: L2TP-149 (the Set-Link-Info an LNS sends, `lcpopts.go`, osvbng
#563), L2TP-RAD-9, 13, 14, 20, 21 and 31 (the attribute decoder and
the request and accounting sides of `internal/cp/aaa/radius`
`tunnel.go`, vbng #562), L2TP-RAD-48 and L2TP-TR-8 (the LNS's half,
vbng #561). Brandon decided on 2026-12-05 that they move to those
issues and that nothing is marked done without its whole requirement
proven (ADR 0084 point 14); the table of "The implementation issues"
carries them so. L2TP-RAD-39 was found unmet for an established
session, which got a PADT and no LCP Terminate-Request, and is done
by ADR 0084 point 13 with the Terminate-Request.
Several tests exist under two names over one body, where two rows
named the same proof differently, among them `TestALacSendsNoWen` and
`TestTheLacSendsNoWen`, `TestAZlbIsSentOnlyWhenNothingIsQueued` and
`TestAZlbIsSentWhenNothingIsQueued`,
`TestASetLinkInfoIsRecordedAndAppliedToNothing` and
`TestASetLinkInfoIsAcceptedAndRecordedOnAnEstablishedCall`,
`TestTunnelPasswordIsNeverLoggedInStateOrJournaled` and the state
tree's test. Rows of later issues that name a driver test vbng #559
built under another name (`TestL2tpUpsertsCarryBothIds`,
`TestL2tpSessionUpsertCarriesSendSequence` and the other
`TestL2tp...Upsert...` names) are for the issue that closes each.

As built (vbng #561, ADR 0087). All of the issue's 68 ids are done in
the note with the tests and the tests/46 cases below; the rows whose
named tests the build proved under another name are corrected in
place, the driver's among them: what the rows called
`TestL2tpUpsertsCarryBothIds`,
`TestL2tpTunnelAndSessionUpsertsProgramThePlugin`,
`TestL2tpSessionUpsertCarriesSendSequence`,
`TestL2tpSessionUpsertCarriesTheEchoOffload`,
`TestL2tpTunnelUpsertCarriesTheControlRateAndBurst` and
`TestL2tpFirstSccrqArrivalCarriesTheCircuitAndThePeer` is
`TestL2tpTunnelIsOneUpsert`, `TestL2tpSessionIsOneUpsert`,
`TestLacSessionBridgesBothHalvesInThePluginsOrder`, the "no seq" row
of `TestL2tpRefusalsByName` and
`TestL2tpArrivalResolvesTheHandleToTheEntityId`, all of vbng #559's
`internal/dataplane/vpp/l2tp_test.go`. All 68 ids are done with the
issue. The two that arrived with the LAC's half proven are whole
now. L2TP-RAD-48's requirement ends with "the tunnel server stops
accounting": `TestACdnFromTheLacEndsTheLnsSessionWithAStop` runs
with a recording accounting sink and asserts one Start at Commit
and, after the LAC's CDN, exactly one Stop with the Start's
Acct-Session-Id and the cause the Result Code maps to, and Lost
Service on the Stop of a session its tunnel's StopCCN ended.
L2TP-TR-8: the request is the echo offload on the L2tpSession at
Commit and the confirm is the `L2TP_LNS` technology (ADR 0087
point 12). L2TP-TR-5 and L2TP-TR-16
are proven by the schema's refusal of L2TP in a punt list, with no
`core-punt-l2tp` verifier (point 8). The rows that name a tests/46
case passed with it on the lab, seventeen of seventeen cases twice
on one standing lab.

### rfc2661, sections 3 to 5.3 (L2TP-1 to L2TP-97)

| Id | Where | Evidence |
| --- | --- | --- |
| L2TP-1 | `channel.go`: every control message passes the transmit queue and is retransmitted until acknowledged, the count per choice 1. The bng_l2tp data nodes keep no copy of a data message and retransmit none | `TestAControlMessageIsRetransmittedUntilAcknowledged`, `TestTheTunnelIsClearedAfterTheLastRetransmissionInterval`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-2, L2TP-15, L2TP-16 | `channel.go`: Ns from zero, plus one modulo 65536 per message sent, Nr the last in-order Ns plus one, both journaled before the send (ADR 0070 point 2). Data: `bng_l2tp_encap.c` and `bng_l2tp_bridge.c` write Ns from the session's own counter while the flag is set, `bng_l2tp_input.c` parses a received Ns and ignores it and Nr (ADR 0079 point 12) | `TestNsAndNrAdvanceModulo65536FromZero`, `TestNsAndNrAreRecordedBeforeTheMessageLeaves`; perf l2tp-baseline byte check: Ns on a session that sends it, a received Ns and Nr skipped (data sequencing is unproven on the rig) |
| L2TP-3 | `header.go` and `avp.go`: every field is built and parsed in network order. `bng_l2tp_input.c`, `bng_l2tp_encap.c`, `bng_l2tp_bridge.c` and `bng_l2tp_cp.c` read and write the data header's fields in network order | `TestEveryHeaderAndAvpFieldIsInNetworkOrder`; perf l2tp-baseline byte check: the tunnel id and the session id at their offsets in network order |
| L2TP-4, L2TP-5 | `header.go`: the control header is built and parsed by its bits, T set. `bng_l2tp_input.c`, nodes `bng-l2tp-input4` and `bng-l2tp-input6`: the header is parsed by its bits, T=1 goes to the control filter of ADR 0080 and T=0 to decap (ADR 0079 point 1) | `TestControlHeaderIsParsedByItsBits`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; perf l2tp-baseline byte check: T clear on every data message sent |
| L2TP-6, L2TP-8, L2TP-12 | `header.go`: build sets L and S and writes Length, Ns and Nr on every control message, parse takes a control header only with both and checks Length against the datagram. Data: `bng_l2tp_input.c` takes Length, Ns and Nr when their bits say so, `bng_l2tp_encap.c` and `bng_l2tp_bridge.c` never write L (ADR 0079 point 4) and write S with Ns by the session's flag (ADR 0079 point 12) | `TestControlHeaderCarriesThePeersTunnelAndSessionId` (the header built with L, S, Length, Ns and Nr), `TestAMalformedControlHeaderIsDiscardedAndCounted` (L clear, S clear, a Length that does not match); tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; tests/46-l2tp-lns "Data With The Length Bit Is Received"; perf l2tp-baseline byte check: L clear on every data message sent |
| L2TP-7 | `header.go`: reserved bits are zero on build and ignored on parse. `bng_l2tp_input.c` ignores them, the transmit nodes write them zero (ADR 0079 point 1) | `TestReservedHeaderBitsAreZeroOnBuildAndIgnoredOnParse`; perf l2tp-baseline byte check: the reserved bits zero on every data message sent |
| L2TP-9, L2TP-17 | `header.go`: O is clear on every control message built. `bng_l2tp_input.c` skips a received offset pad, the transmit nodes never write an offset (ADR 0079 point 4) | `TestControlHeaderNeverCarriesAnOffset`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated" (O with offset 0; no oracle sends a pad above zero) |
| L2TP-10 | `header.go`: P is clear on every control message built. `bng_l2tp_cp.c`, node `bng-l2tp-cp-encap`, sets P on a PPP `CpFrame` for a session entity (ADR 0073 point 6), `bng_l2tp_echo.c` sets it on the offloaded echo of an LNS session (reading 15), `bng_l2tp_input.c` ignores it on receive | `TestControlHeaderHasThePriorityBitClear`; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated" (P); perf l2tp-baseline byte check: P set on a CP PPP frame and on an offloaded echo, clear on forwarded data |
| L2TP-11 | `header.go`: build writes Ver 2, parse discards and counts any other. `bng_l2tp_input.c` drops and counts Ver other than 2 before any lookup (ADR 0079 point 1) | `TestAMalformedControlHeaderIsDiscardedAndCounted` (Ver 1 and Ver 3), `TestControlHeaderCarriesThePeersTunnelAndSessionId` (Ver 2 on build); perf l2tp-baseline byte check: Ver 2 on every message sent; tests/46-l2tp-lns "A Packet With Another Version Is Dropped And Counted" |
| L2TP-13, L2TP-14, L2TP-58, L2TP-66 | `call.go` chooses our tunnel and session ids on the CP (ADR 0069 point 4) and `header.go` writes the peer's assigned ids in every control message. `entity.go` puts both ids on `L2tpTunnel`, `L2tpSession` and `PppoeSession.handoff.l2tp`, `peer_tunnel_id` changed in place when learned (ADR 0073 point 1), and the bng_l2tp transmit nodes write the peer's ids in every data message | `TestEveryMessageCarriesThePeersAssignedIds`, `TestEntitiesCarryBothIdsAndThePeersIdChangesInPlace`, `TestIcrpCarriesTheAssignedSessionId`, `TestL2tpTunnelIsOneUpsert`, `TestL2tpSessionIsOneUpsert` and `TestLacSessionBridgesBothHalvesInThePluginsOrder` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways"; perf l2tp-baseline byte check: the peer's ids in the data header |
| L2TP-18 | `avp.go`: the Message Type values of rfc2661 3.2, with 0, 5 and 13 unknown types. `tunnel.go` and `call.go` hold the tables that take them; an OCRQ is answered with a CDN by `call.go` | `TestEveryMessageTypeOf32HasItsValue`, `TestAnOcrqIsAnsweredWithACdn` |
| L2TP-19, L2TP-20 | `avp.go`: the AVP framing, M, H, four reserved bits written zero, the 10 bit Length from 6 to 1023, Vendor ID 0 and Type. A received AVP with a reserved bit set goes to the unknown AVP rule | `TestAnAvpIsFramedWithMHLengthVendorAndType`, `TestAnAvpWithAReservedBitSetIsUnrecognized` |
| L2TP-21, L2TP-22, L2TP-23, L2TP-42 | `avp.go`: the unknown AVP rule. M clear is ignored and the message processed; M set in a session's message ends that session with a CDN, in a tunnel's message ends the tunnel with a StopCCN, result 2 and error 8 with the AVP's vendor and type in the Error Message (the note's choice, reading 13) | `TestAnUnknownAvpWithMClearIsIgnored`, `TestAnUnknownAvpWithMSetEndsTheSessionOrTheTunnelWithError8NamingIt` |
| L2TP-24, L2TP-25 | `avp.go`: an rfc2661 AVP is sent with the M value 4.4 gives it, and every AVP of another RFC (`lcpopts.go`, `diffserv.go`, the access line and disconnect cause AVPs of `lac.go`) with M clear, the note's choice. No new AVP is sent with M set, so no leaf turns M off | `TestEveryAvpOf44EncodesWithItsMBitAndLength`, `TestNoAvpFromAnotherRfcIsSentWithMSet` |
| L2TP-26 | `hide.go`: H is set only on a tunnel that has a secret, the secret of tunnel authentication (reading 8), and on the proxy authentication AVPs alone by `avp-hiding` (reading 11) | `TestHBitIsSetOnlyWhenTheTunnelHasASecret`, `TestAvpHidingNoneHidesNothing` |
| L2TP-27, L2TP-30, L2TP-35 | `hide.go`: one Random Vector AVP of 16 random octets per message that hides anything, placed before the first hidden AVP, M set and never hidden (the note's choice) | `TestOneRandomVectorPrecedesTheFirstHiddenAvp`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Random Vector) |
| L2TP-28, L2TP-29 | `hide.go`: the Hidden AVP Subformat and the MD5 and XOR chain of rfc2661 4.3, segment by segment. No padding is sent, a received value with padding is cut to its Length of Original Value (unproven on the rig) | `TestHidingFollowsThe43ChainSegmentBySegment`, `TestAHiddenValueWithPaddingIsUnhiddenToItsOriginalLength` |
| L2TP-31 | `hide.go`: every hidden AVP received on a tunnel with a secret is unhidden with the last Random Vector before it in the message (reading 11) (unproven on the rig) | `TestUnhidingUsesTheLastRandomVectorBeforeTheAvp` |
| L2TP-32, L2TP-34 | `avp.go`: the Message Type first rule. The Message Type AVP is written first, Length 8, M set and H clear, and parse reads the type from the first AVP | `TestTheMessageTypeAvpIsFirstWithMSetAndHClear`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Message Type) |
| L2TP-33 | `avp.go`: the unknown message rule. An unknown type with M clear is acknowledged and ignored, with M set the tunnel is cleared by `tunnel.go` (the note's choice; reading 13 for FSQ and FSR) | `TestAnUnknownMessageTypeClearsTheTunnelOnlyWithMSet`, `TestAnUnknownMandatoryMessageTypeClearsTheTunnel`; tests/45-l2tp-lac "A CSURQ From The LNS Is Acknowledged And No CSUN Follows" (type 28 with M clear, unknown until vbng #563) |
| L2TP-36, L2TP-37 | `avp.go`: the Result Code AVP with its three lengths (8, 10, 10 plus the message), M set, never hidden. `result.go`: every Error Message we send is UTF-8 text | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Result Code), `TestEveryErrorMessageWeSendIsUtf8`, `TestAReceivedResult2IsReadWithItsErrorCode`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" (result 2, error 4 and a message read from the LNS) |
| L2TP-38, L2TP-39, L2TP-40 | `result.go`: the result and error code table, the StopCCN codes 1 to 7, the CDN codes 1 to 11 and the general error codes 0 to 8, each cited to 4.4.2. `tunnel.go` and `call.go` send from it and read the error code of a received result 2 | `TestTheResultAndErrorCodeTableIsRfc2661s`, `TestAReceivedResult2IsReadWithItsErrorCode`, `TestEveryCellOfTheLacIncomingCallTable`, `TestACdnFromTheLnsEndsTheSessionAndIsNotAnswered`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" (result 2 with error 4), "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" (the reserved 0, read Lost Service; no oracle on the rig sends a CDN with a chosen code) |
| L2TP-41 | LAC. `select.go`: a received error 7 moves the session to the next candidate of its level, then to the next level (ADR 0076 point 1; the note's choice) | `TestAReceivedError7MovesTheSessionToTheNextLns` |
| L2TP-43 | `result.go`: general error 6 is the code for an event 4.4.2 has no line for (rows S14, S15, S17 of the code table), always with an Error Message that names the event | `TestTheResultAndErrorCodeTableIsRfc2661s` |
| L2TP-44 | `avp.go`: Protocol Version, Ver 1 Rev 0, in our SCCRQ and SCCRP. `tunnel.go`: a peer's other version ends the attempt, an SCCRQ's with a StopCCN (the note's choice; reading 2) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Protocol Version), `TestAPeerWithAnotherProtocolVersionEndsTheAttempt` |
| L2TP-45 | `avp.go`: Framing Capabilities. `tunnel.go` sends it with the sync and async bits both set in the SCCRQ and SCCRP, the note's choice | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Framing Capabilities), `TestFramingCapabilitiesIsSentWithBothBits` |
| L2TP-46 | LAC: `lac.go` sends Framing Type sync in the ICCN, the note's choice. LNS: `tunnel.go` advertises both framing bits, so every Framing Type a LAC sends is one it advertised. An LNS whose SCCRP does not advertise sync is not sent the call: the session moves to the next candidate (reading 25) | `TestTheIccnsFramingTypeIsSync`, `TestFramingCapabilitiesIsSentWithBothBits`, `TestAnLnsWithoutSyncFramingIsNotSentTheCall` |
| L2TP-47, L2TP-50 | `avp.go`: Bearer Capabilities. `tunnel.go` sends it with neither bit set in both roles, the note's choice: nothing here places an outgoing call | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Bearer Capabilities), `TestBearerCapabilitiesIsSentWithNeitherBit` |
| L2TP-48 | n/a: no dial-out bearer behind PPPoE or an IP LNS | - |
| L2TP-49, L2TP-73, L2TP-75 | n/a: no dial-out bearer behind PPPoE or an IP LNS, so no OCRQ is sent. A received OCRQ still requires an answer: `call.go` answers it with a CDN | `TestAnOcrqIsAnsweredWithACdn` |
| L2TP-51, L2TP-52, L2TP-53 | `tunnel.go`: the tie breaker. Tie Breaker, 8 random octets with M clear, is sent in every SCCRQ, and the rules of 4.4.3 are applied to a received SCCRQ: the lower value wins, equal values discard both, one present wins over none, none on either side leaves two tunnels | `TestTieBreakerRulesOf443`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Tie Breaker) |
| L2TP-54, L2TP-56 | `avp.go`: Firmware Revision and Vendor Name, M clear. `tunnel.go` sends the build's version and "veesix ::networks" as UTF-8 in the SCCRQ and SCCRP (the note's choice); a peer's Vendor Name is kept as `peer-vendor-name`. Firmware Revision is the major version times 256 plus the minor, 0 for a build with none (reading 26) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Firmware Revision, Vendor Name), `TestVendorNameIsTheBrand`, `TestFirmwareRevisionIsMajorTimes256PlusMinor` |
| L2TP-55 | `avp.go`: Host Name, at least one octet, M set, never hidden. `tunnel.go` sends the tunnel profile's `host-name`, mandatory at commit (ADR 0075 point 4), or the set's `ClientAuthID` (ADR 0074 point 7), and holds the peer's against a tunnel group peer's `host-name` | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Host Name), `TestHostNameIsMandatory`, `TestAnSccrqWithAnotherHostNameThanThePeerEntrysIsRefused`; tests/47-l2tp-radius "Tunnel-Client-Auth-ID Is The Host Name Of The SCCRQ" |
| L2TP-57, L2TP-65 | `avp.go`: Assigned Tunnel ID and Assigned Session ID, 2 octets, M set. `call.go` allocates each random and non-zero, unique per instance and local address and per tunnel, and quarantines it after release (ADR 0069 point 4; the note's choice) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Assigned Tunnel ID, Assigned Session ID), `TestAllocatedIdsAreRandomNonZeroAndQuarantined` |
| L2TP-59, L2TP-67 | `tunnel.go` and `call.go`: a control message sent before the peer's Assigned Tunnel ID or Assigned Session ID is known carries zero in that header field. A received tunnel id zero message takes the filter's default rule in `bng_l2tp_input.c` (ADR 0080 point 1, reading 3) | `TestMessagesBeforeThePeersIdIsLearnedCarryZero`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-60, L2TP-68 | `tunnel.go`: a StopCCN carries the Assigned Tunnel ID first sent, and a received one with tunnel id zero is matched by the peer's address and port and the AVP inside (reading 3). `call.go`: a CDN carries the Assigned Session ID first sent, and a received one with session id zero is matched on its tunnel by the AVP | `TestStopCcnAndCdnCarryTheAssignedIdFirstSent`, `TestAStopCcnWithTunnelIdZeroIsMatchedByPeerAndAssignedTunnelId`, `TestACdnWithSessionIdZeroIsMatchedByItsAssignedSessionId` |
| L2TP-61 | `avp.go`: Receive Window Size, sent from `receive-window`, default 4. `channel.go` never has more unacknowledged messages than the peer's value and assumes 4 when the AVP is absent; the value is in the tunnel record and `peer-receive-window` | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Receive Window Size), `TestThePeersReceiveWindowIsNeverExceededAnd4IsAssumedWhenAbsent`, `TestTunnelProfileDefaultsAreTheSpecs` |
| L2TP-62, L2TP-63 | `auth.go`: a tunnel with a secret sends a Challenge of 16 random octets, in the SCCRQ as initiator and the SCCRP as responder, and requires the 16 octet response; the CHAP ID is the message type, 2 for an SCCRP and 3 for an SCCCN. With no secret no Challenge is sent and a peer's is refused (ADR 0075 point 7, reading 8) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Challenge, Challenge Response), `TestChallengeResponseUsesTheMessageTypeAsTheChapId`, `TestAPeersChallengeIsRefusedWithoutASecret`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways"; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-64 | n/a: no circuit-switched bearer behind PPPoE or an IP LNS | - |
| L2TP-69 | `call.go`: the Call Serial Number, from the one counter per CP of choice 3. LAC: sent in the ICRQ. LNS: read into `L2tpEvidence`. Both: shown as `call-serial-number` and sent as Acct-Tunnel-Connection (ADR 0074 points 9 and 10) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Call Serial Number), `TestCallSerialNumbersRiseAcrossTunnelsAndRestarts`; tests/47-l2tp-radius "The Accounting Start Interim And Stop Carry The Tunnel Attributes" |
| L2TP-70, L2TP-71 | n/a: no dial-out bearer behind PPPoE or an IP LNS; these are AVPs of an OCRQ, which is never sent | - |
| L2TP-72, L2TP-74 | `avp.go`: Bearer Type and Framing Type. LAC: `lac.go` sends Bearer Type with neither bit set in the ICRQ and Framing Type sync in the ICCN, the note's choices. LNS: both are decoded | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Bearer Type, Framing Type), `TestTheIcrqsBearerTypeHasNeitherBit`, `TestTheIccnsFramingTypeIsSync`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-76, L2TP-77, L2TP-78 | `avp.go`: Called Number, Calling Number and Sub-Address. LAC: `lac.go` sends each in the ICRQ from `called-number-format`, `calling-number-format` and `sub-address-format` over the session's evidence, and sends none for an unset leaf (ADR 0075 points 4 and 5). LNS: `lns.go` keeps the three on the session's evidence and shows them in state; no call is refused by them (reading 24) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Called Number, Calling Number, Sub-Address), `TestNumberFormatsExpandOverTheEvidenceAndUnsetSendsNoAvp`, `TestAnUnknownFormatVariableIsRefused`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-79, L2TP-80 | `avp.go`: (Tx) Connect Speed with M set and Rx Connect Speed with M clear. LAC: `lac.go` sends both in the ICCN from the PPPoE tag's rates, else `tx-connect-speed` and `rx-connect-speed` (reading 5, ADR 0078 point 3). LNS: `lns.go` keeps them on `L2tpEvidence` and the subscriber's `tx-connect-speed` and `rx-connect-speed` | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Tx Connect Speed, Rx Connect Speed), `TestConnectSpeedsComeFromTheTagElseTheProfile`, `TestALacBindingNeedsTheConnectSpeeds`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence` (both speeds on the evidence and in state); tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-81 | `avp.go`: Physical Channel ID is decoded, M clear. LAC: `lac.go` never sends it, the note's choice: the value is a node-local handle by nature (rule 5). LNS: a received one is ignored (reading 24) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Physical Channel ID), `TestTheIcrqCarriesNoPhysicalChannelId` |
| L2TP-82 | `avp.go`: Private Group ID, M clear. LAC: `lac.go` sends the set's `PrivateGroupID` in the ICCN (ADR 0074 point 7). LNS: `lns.go` keeps a received one on `L2tpEvidence` and `private-group-id`, sent in accounting when held and never in the Access-Request (reading 6) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Private Group ID), `TestPrivateGroupIdIsSentFromTheSetAndKeptByTheLns`; tests/47-l2tp-radius "The Accounting Start Interim And Stop Carry The Tunnel Attributes" |
| L2TP-83 | `avp.go`: Sequencing Required, Length 6, M set, never hidden. LAC: never sent (ADR 0069 point 6, choice 2). LNS: `lns.go` sets `L2tpSession.send_sequence` from the ICCN and `bng_l2tp_encap.c` writes Ns on every data message; a group with a member lacking `l2tp_data_sequencing` answers the ICCN with a CDN (unproven on the rig) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Sequencing Required), `TestAnIccnWithSequencingRequiredSetsSendSequence`, `TestSequencingRequiredWithoutTheCapabilityIsAnsweredWithACdn`, `TestL2tpSessionIsOneUpsert` and the "no seq" row of `TestL2tpRefusalsByName` (internal/dataplane/vpp) |
| L2TP-84, L2TP-85, L2TP-86 | `record.go` of `internal/cp/ppp` keeps the three Configure-Requests raw (ADR 0077 point 1). LAC: `lac.go` sends each body from its first option in the ICCN by `send-proxy-lcp`, M clear (point 4). LNS: `lns.go` gives them to the link as `Inputs.Proxy` and adopts or renegotiates by `proxy-lcp` (points 6 and 7) | `TestRecordKeepsTheThreeConfigureRequestsRaw` (internal/cp/ppp), `TestEveryAvpOf44EncodesWithItsMBitAndLength` (the three LCP CONFREQ AVPs), `TestProxyLcpAvpsStartAtTheFirstOption`, `TestLcpIsAdoptedOnlyWhenBothLastRequestsSatisfyTheProfile`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-87, L2TP-88 | LAC: `lac.go` sends Proxy Authen Type, 2 for CHAP and 3 for PAP, in the ICCN by `send-proxy-authentication` (ADR 0077 point 4), and no proxy authentication AVP for a circuit with authentication NONE (choice 4). LNS: `lns.go` authenticates the subscriber itself when the Type AVP is absent (ADR 0077 point 7) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Proxy Authen Type), `TestProxyAuthenTypeFollowsTheLinksAuthentication`, `TestANoneCircuitIsHandedOffWithNoProxyAuthentication`, `TestTheLnsAuthenticatesItselfWithoutAProxyAuthenType`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-89, L2TP-90, L2TP-91 | LAC: `lac.go` sends Proxy Authen Name for PAP and CHAP, Challenge for CHAP, and ID with a zero high octet, from the link's `ppp.Record` (ADR 0077 points 1 and 4). LNS: `lns.go` hands name, challenge and identifier to its own AAA under ADOPT (ADR 0077 point 8) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Proxy Authen Name, Challenge, ID), `TestProxyAuthenticationAvpsPerTypeComeFromTheRecord`, `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back"; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-92 | LAC: `lac.go` sends Proxy Authen Response, the CHAP response or the PAP password, hidden by `hide.go` when the tunnel has a secret (reading 11); a PAP session on a tunnel with no secret gets no proxy authentication AVP unless `proxy-authentication-cleartext` is true (ADR 0077 point 5). LNS: `lns.go` hands it to AAA under ADOPT (point 8) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Proxy Authen Response), `TestAPapPasswordIsNeverSentInClearUnlessTheLeafAllows`, `TestTheProxyAuthenticationAvpsAreHiddenWhenTheTunnelHasASecret`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-93 | `avp.go`: Call Errors, a zero reserved field and six counters, Length 32, M set. LAC: `call.go` sends no WEN, the note's choice: no asynchronous access behind PPPoE. LNS: a received WEN is acknowledged, counted and applied to nothing (reading 23) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (Call Errors), `TestTheLacSendsNoWen`, `TestAReceivedWenIsAcknowledgedAndCounted` |
| L2TP-94 | `avp.go`: ACCM, Length 16, M set. LAC: `call.go` accepts an SLI, `lcpopts.go` records it on the session's state and applies it to nothing: a PPPoE link has no ACCM (ADR 0077 point 9). LNS: the Set-Link-Info it sends carries the ACCM AVP with both masks 0xFFFFFFFF, the engine negotiating no ACCM (reading 23) | `TestEveryAvpOf44EncodesWithItsMBitAndLength` (ACCM), `TestASetLinkInfoIsRecordedAndAppliedToNothing`; the LNS's own Set-Link-Info is proven under L2TP-149 |
| L2TP-95 | `entity.go` places the tunnel entity before its first message leaves and before any session that names it (ADR 0071 point 1, ADR 0073 point 5); `call.go` opens a call only on an established tunnel. No PPP frame is tunnelled before the session entity is applied: the bridge member follows the acknowledged ICCN (ADR 0071 point 4) | `TestNoCallIsOpenedBeforeTheTunnelIsEstablished`, `TestTheTunnelEntityIsAppliedBeforeItsFirstMessage`, `TestTheBridgeMemberFollowsTheAcknowledgedIccn`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-96 | LAC: `select.go` puts sessions of one tunnel key on one tunnel and opens a second of the same key when the first is full (reading 4, ADR 0076 point 4). LNS: `lns.go` accepts a peer's second tunnel and further sessions within `tunnel-limit` and `session-limit` (ADR 0076 point 12) | `TestSessionsOfOneKeyShareATunnel`, `TestASecondTunnelOfTheSameKeyOpensWhenTheFirstIsFull`, `TestAPeersSecondTunnelAndFurtherSessionsAreAccepted`; tests/45-l2tp-lac "A Second Session Joins The Same Tunnel"; tests/46-l2tp-lns "A Second Session Joins The Tunnel" (two calls on one tunnel from the raw sender: xl2tpd cannot place the second) |
| L2TP-97 | `tunnel.go`: the control connection state table, SCCRQ, SCCRP, SCCCN in both roles. `channel.go`: the acknowledgement rides a queued message when there is one, else a ZLB is sent after a short delay (the note's choice) | `TestControlConnectionStateTable`, `TestAZlbIsSentOnlyWhenNothingIsQueued`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |

### rfc2661, sections 5.4 to 9 and Appendix A (L2TP-98 to L2TP-194)

| Id | Where | Evidence |
| --- | --- | --- |
| L2TP-98, L2TP-99 | `auth.go`: a Challenge received in an SCCRQ or SCCRP is answered in the SCCRP or SCCCN that follows, a secret present means we challenge and require the response (ADR 0075 point 7), and a response that does not match refuses the tunnel with a StopCCN and marks the peer dead (ADR 0076 point 6) | `TestAChallengeIsAnsweredInTheFollowingSccrpOrScccn`, `TestAWrongChallengeResponseRefusesTheTunnel`; tests/45-l2tp-lac "A Tunnel With A Secret Authenticates Both Ways"; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-100 | `auth.go` and `hide.go` take the one secret of the tunnel, as authenticatee and as authenticator and for hiding; the secret is per peer (reading 8): the tunnel set entry's `secret` (LAC), the tunnel group peer entry's `secret` (LNS) or Tunnel-Password | `TestOneSecretAuthenticatesBothWaysAndHides`; tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" |
| L2TP-101 | `call.go`: the incoming call exchange ICRQ, ICRP, ICCN, the LAC as requester from `lac.go` (ADR 0071 point 4) and the LNS as acceptor from `lns.go` (ADR 0071 point 2); `channel.go` sends the ZLB when nothing is queued for the peer | `TestEveryCellOfTheLacIncomingCallTable`, `TestEveryCellOfTheLnsIncomingCallTable`, `TestAZlbIsSentWhenNothingIsQueued`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-102, L2TP-144, L2TP-178, L2TP-179 | n/a: no dial-out bearer behind PPPoE or an IP LNS. The answer the rows still require is in `call.go`: a received OCRQ is refused with a CDN, in either role | `TestAnOcrqIsAnsweredWithACdn` |
| L2TP-103 | LAC: bng_l2tp_bridge.c `bng-l2tp-bridge-encap` sends every PPP frame of a handed-off session into the tunnel, LCP included (ADR 0079 point 5), and bng_pppoe_bridge.c `bng-pppoe-bridge-encap` rebuilds the PPPoE header downstream. LNS: bng_l2tp_input.c `bng-l2tp-input4` and `bng-l2tp-input6` apply the PPP receive rule and decap to ip4-input and ip6-input (ADR 0079 points 3 and 4); control PPP reaches `link.go` as `PROTOCOL_PPP` frames that start at the protocol field (ADR 0072 point 2) | perf l2tp-baseline byte check: the PPP frame behind the L2TP header in both directions; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways", "Both PPP Framing Forms Are Received" |
| L2TP-104 | `header.go` builds every control header with the peer's tunnel id and session id; bng_l2tp_encap.c, bng_l2tp_bridge.c and bng_l2tp_cp.c write the peer's ids from the `L2tpTunnel`, the `L2tpSession` and the `PppoeSession` handoff member (ADR 0073 points 1 and 3) | `TestControlHeaderCarriesThePeersTunnelAndSessionId`, `TestEveryMessageCarriesThePeersAssignedIds`, `TestL2tpTunnelIsOneUpsert` (internal/dataplane/vpp); perf l2tp-baseline byte check: the peer's tunnel id and session id at their offsets |
| L2TP-105, L2TP-191 | `call.go`, the id allocation and quarantine: tunnel ids and session ids are chosen by the CP (ADR 0069 point 4), random, never zero, and an id is quarantined after release | `TestAssignedIdsAreRandomAndNeverZero`, `TestAReleasedIdIsQuarantined` |
| L2TP-106 | `header.go` sends tunnel id zero and session id zero until the peer has assigned them. `component.go` matches a tunnel id zero arrival by the circuit, the peer's address and port (`L2tpArrival` `peer_address`, `peer_port`) and the Assigned Tunnel ID inside (reading 3); `call.go` matches a session id zero message by its Assigned Session ID | `TestIdsAreSentAsZeroUntilThePeerAssignsThem`, `TestATunnelIdZeroArrivalIsMatchedByPeerAndAssignedTunnelId`, `TestASessionIdZeroMessageIsMatchedByAssignedSessionId` |
| L2TP-107 | `channel.go` holds Ns and Nr per tunnel, in that tunnel's record (ADR 0070 point 1). The data Ns is per session on the serving UP, a counter the session's owner alone writes in bng_l2tp (ADR 0079 point 12, ADR 0069 point 6); the CP holds none (unproven on the rig) | `TestEachTunnelHasItsOwnNsAndNr`, `TestL2tpSessionIsOneUpsert` (internal/dataplane/vpp, `send_sequence` per session); perf l2tp-baseline byte check: the LNS sends data with Ns and ours carry Ns from 0 |
| L2TP-108 | bng_l2tp_input.c `bng-l2tp-input4` and `bng-l2tp-input6`: a received Ns is parsed and ignored, Nr ignored, nothing is reordered, dropped or retransmitted for it (ADR 0079 point 12) | `TestL2tpSessionIsOneUpsert` (internal/dataplane/vpp); perf l2tp-baseline byte check: a data message with Ns and Nr is decapsulated and neither is acted on (unproven on the rig) |
| L2TP-109 | LNS: `lns.go` reads Sequencing Required in the ICCN and sets `L2tpSession.send_sequence`, and bng_l2tp_encap.c writes Ns while the flag is set (ADR 0079 point 12); a group with a member without `l2tp_data_sequencing` answers that ICCN with a CDN. LAC: Sequencing Required is never sent (ADR 0069 point 6) (unproven on the rig) | `TestAnIccnWithSequencingRequiredSetsSendSequence`, `TestSequencingRequiredWithoutTheCapabilityIsAnsweredWithACdn`, `TestL2tpSessionIsOneUpsert` and the "no seq" row of `TestL2tpRefusalsByName` (internal/dataplane/vpp); perf l2tp-baseline byte check: Ns on every data message of a session that sends it |
| L2TP-110, L2TP-114 | LNS: `lns.go` never enables data sequencing by itself (ADR 0069 point 6); `send_sequence` is set by the LAC's Sequencing Required and by nothing else, so the recommendation of 5.4 is not taken up (unproven on the rig) | `TestAnLnsSessionSendsNoNsUnlessTheIccnRequiredIt` |
| L2TP-111, L2TP-112 | LAC, choice 2: bng_l2tp_input.c records on a bridged session whether the LNS's last data message carried Ns, and bng_l2tp_bridge.c `bng-l2tp-bridge-encap` sends Ns while it is set. `entity.go` refuses a LAC binding on a member without `l2tp_data_sequencing` (unproven on the rig) | perf l2tp-baseline byte check: Ns present upstream after a downstream message with S and absent after one without; `TestALacBindingOnAMemberWithoutDataSequencingIsRefused` |
| L2TP-113 | bng_l2tp_bridge.c `bng-l2tp-bridge-encap` and bng_l2tp_encap.c: the session's Ns counter keeps its value while the flag is clear and continues from it when sequencing resumes (choice 2); it restarts only on a new active member (ADR 0069 point 6) (unproven on the rig) | perf l2tp-baseline byte check: Ns continues from its last value after a pause |
| L2TP-115, L2TP-139 | `tunnel.go`, Hello: sent after the tunnel profile's `hello-interval` (60 s) with no control message received from the peer, data does not count (ADR 0070 point 4); a Hello that is not delivered ends in retransmission exhaustion, which clears the tunnel | `TestAHelloIsSentAfterTheIntervalWithNoControlMessageReceived`, `TestAnUndeliveredHelloClearsTheTunnel`, `TestTunnelProfileDefaultsAreTheSpecs` |
| L2TP-116, L2TP-169 | `call.go` sends and receives the CDN from either side: `lac.go` `Release` sends it when the access side ends, before or after the LNS accepted (ADR 0071 point 5, ADR 0076 point 10), `lns.go` `Ending` sends it for an LNS session (ADR 0071 point 2). `tunnel.go` closes an empty tunnel after `idle-timeout`, at once when unset (ADR 0075 point 4) | `TestReleaseSendsACdn`, `TestEndingSendsACdn`, `TestAnEmptyTunnelIsClosedAfterTheIdleTimeout`, `TestATunnelAPeerOpenedIsClosedWhenItsLastCallClears`; tests/45-l2tp-lac "The Subscriber's PADT Ends The L2TP Session With A CDN"; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-117, L2TP-128, L2TP-154, L2TP-182 | `tunnel.go`, the StopCCN retention: one StopCCN, a received one acknowledged with a ZLB, the channel kept running for one retransmission cycle after it, 47 s at the defaults (choice 1). `record.go` deletes the tunnel record after that cycle (ADR 0070 point 2) | `TestAStopCcnIsAcknowledgedAndItsRetransmissionsAcceptedForOneCycle`, `TestTheChannelRunsForOneCycleAfterAStopCcnWeSent`, `TestTheTunnelRecordIsDeletedAfterTheCycleThatFollowsAStopCcn` |
| L2TP-118 | `tunnel.go`: a StopCCN, sent or received, ends every session of the tunnel through the one teardown routine with no CDN per session (ADR 0076 point 11, ADR 0071 point 5) | `TestAStopCcnEndsEverySessionWithoutACdn`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-119, L2TP-122, L2TP-123 | `channel.go`: Ns starts at 0 and runs modulo 65536 per tunnel, a ZLB takes no sequence number, Nr is the next Ns expected, and the Nr of a received ZLB flushes the transmit queue without moving our Nr | `TestNsStartsAtZeroAndWrapsAt65536`, `TestAZlbTakesNoSequenceNumber`, `TestNrIsTheNextExpectedAndAZlbsNrFlushesTheQueue` |
| L2TP-120, L2TP-121, L2TP-194 | `channel.go`, duplicates: a received Ns within the last received and the preceding 32767 values is a duplicate, discarded and acknowledged, by a queued message or a ZLB that carries the current Ns and Nr; our unacknowledged message is retransmitted on its own timer with its original Ns | `TestTheDuplicateWindowIsThePreceding32767Values`, `TestADuplicateIsDiscardedAndAcknowledged`, `TestAZlbCarriesTheCurrentNsAndNr`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-124 | `channel.go`, out of order messages: delivery to `tunnel.go` and `call.go` is in order and once; an out of order message is held for its turn (L2TP-SPREAD-11), or past the window discarded, and acknowledged with the current Nr, and writes nothing to the record (ADR 0070 point 2) | `TestAnOutOfOrderMessageIsDiscardedAndAcknowledged`, `TestMessagesAreDeliveredInOrderAndOnce` |
| L2TP-125, L2TP-126 | `channel.go`, retransmission: the front of the transmit queue is held until an Nr covers it and is retransmitted with the same Ns and the current Nr, after `retransmission-interval` (1 s) doubling to `retransmission-cap` (16 s). `module.go` verifier `l2tp-tunnel-profile` refuses a cap below 8 | `TestARetransmissionKeepsItsNsAndCarriesTheCurrentNr`, `TestTheBackoffDoublesToTheCap`, `TestACapBelowEightSecondsIsRefused`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-127 | `channel.go` counts retransmissions sent against `max-retransmissions` or `max-retransmissions-not-established` (5 and 5) and gives up when the interval after the Nth expires (choice 1); `tunnel.go` then clears the tunnel and every session (ADR 0076 point 11) and `select.go` puts the peer in its dead time (ADR 0076 point 6) | `TestTheTunnelIsClearedWhenTheIntervalAfterTheNthRetransmissionExpires`, `TestTheTwoRetransmissionCountsAreReadFromTheProfile`; tests/45-l2tp-lac "A Dead LNS Is Marked Dead And The Next Of The Set Is Tried" |
| L2TP-129, L2TP-130 | `channel.go`, the receive window: no more messages are outstanding than the peer's Receive Window Size, 4 when the peer sent none, and four can be sent before waiting; our own `receive-window` defaults to 4. A received value of 0 makes the SCCRQ or SCCRP invalid: a StopCCN, result 2 and error 3 (reading 22, row S13) | `TestThePeersReceiveWindowIsNeverExceeded`, `TestFourMessagesAreSentBeforeWaiting`, `TestTunnelProfileDefaultsAreTheSpecs`, `TestTunnelAuthenticationAsTheInitiator` (the case "S13 the Receive Window Size is 0") |
| L2TP-131, L2TP-193 | `channel.go`, slow start and congestion avoidance, Appendix A as written: CWND from one and SSTHRESH from the peer's window, growth per acknowledgement in each phase, the halving on a retransmission, CWND never over the peer's window | `TestSlowStartAndCongestionAvoidanceFollowAppendixA`; tests/45-l2tp-lac "Loss On The Control Channel Is Recovered And The Retry Counters Move" |
| L2TP-132 | `channel.go`: an acknowledgement is never held back; every message received in order is acknowledged at once, and a request that cannot be honoured is answered with a CDN or a StopCCN from `result.go`'s table | `TestAnAcknowledgementIsNeverWithheld` |
| L2TP-133 | `header.go` and `avp.go`: the builders write the reserved bits of the control header and of every AVP as zero | `TestReservedBitsAreSentAsZero`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` |
| L2TP-134, L2TP-135, L2TP-136 | `tunnel.go` builds the SCCRQ, SCCRP and SCCCN from `avp.go`'s encoders with the AVPs 6.1 to 6.3 require: the Host Name from `host-name` or Tunnel-Client-Auth-ID (ADR 0075 point 4, ADR 0074 point 7), a Challenge and a Challenge Response when the tunnel has a secret (ADR 0075 point 7), the Control Connection DS AVP when `control-dscp` is set (ADR 0078 point 7) | `TestSccrqSccrpAndScccnCarryTheirRequiredAvps`, `TestEveryAvpOf44EncodesWithItsMBitAndLength`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-137 | `tunnel.go` builds the StopCCN with Message Type, Assigned Tunnel ID and a Result Code from `result.go`'s table, and expects no reply but the channel's acknowledgement | `TestAStopCcnCarriesTheAssignedTunnelIdAndAResultCode`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-138, L2TP-140 | `tunnel.go`, Hello: no timer expects a peer's Hello, one that arrives is acknowledged by `channel.go` with a ZLB or a queued message; our Hello carries Session ID 0 and the Message Type AVP alone | `TestAPeersHelloIsAcknowledgedAndNeverExpected`, `TestAHelloCarriesSessionIdZeroAndTheMessageTypeOnly`; tests/48-l2tp-switchover "The LAC Group Switches Over With bngblaster's Tunnel Established" (our Hello on the wire, Session ID 0) and "Killing The Leader Resumes Every Tunnel Inside The Peer's Cycle" |
| L2TP-141, L2TP-166 | LAC: `lac.go` builds the ICRQ when the handoff opens: an Assigned Session ID and a Call Serial Number from `call.go` (one counter per CP, choice 3), the Calling Number, Called Number and Sub-Address when their format leaves are set (ADR 0075 point 5), an Access Line AVP per value held (ADR 0078 point 2). LNS: `lns.go` reads them into `L2tpEvidence` | `TestIcrqCarriesTheSessionIdTheSerialNumberAndTheNumbers`, `TestCallSerialNumbersOnlyRiseAcrossTunnelsAndRestarts`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`, `TestAnLnsKeepsTheCallsNumbersAsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-142 | LNS: `call.go` answers an accepted ICRQ with an ICRP that carries Message Type and our Assigned Session ID; LAC: `call.go` takes the peer's session id from it | `TestIcrpCarriesTheAssignedSessionId`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-143 | LAC: `lac.go` builds the ICCN: the connect speeds from the PPPoE tag or the profile leaves (reading 5), Framing Type, the proxy LCP and proxy authentication AVPs by `send-proxy-lcp` and `send-proxy-authentication` (ADR 0077 points 4 and 5, choice 4), the Private Group ID when the set names one, never Sequencing Required (ADR 0069 point 6). LNS: `lns.go` reads it | `TestIccnCarriesConnectSpeedFramingTypeAndTheProxyAvps`, `TestACircuitWithAuthenticationNoneSendsNoProxyAuthentication`, `TestAPeersIcrqAndIccnAreReadIntoTheCall`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-145, L2TP-146, L2TP-180, L2TP-181 | n/a: no dial-out bearer behind PPPoE or an IP LNS; a received OCRQ is refused with a CDN | - |
| L2TP-147 | `call.go` builds the CDN with Message Type, a Result Code from `result.go`'s table, the Assigned Session ID and the PPP Disconnect Cause Code AVP (ADR 0078 point 5); the Q.931 Cause Code is not sent. A received CDN is cleaned up through the one teardown routine with no reply | `TestACdnCarriesAResultCodeAndTheAssignedSessionId`, `TestAReceivedCdnIsCleanedUpWithNoReply`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-148 | LAC: `call.go` sends no WEN (the note's option row: not done, not sent). LNS: a received WEN is acknowledged, counted and applied to nothing (reading 23) | `TestALacSendsNoWen`, `TestAReceivedWenIsAcknowledgedAndCounted` |
| L2TP-149 | LAC: `call.go` accepts a Set-Link-Info on an established call at any time and `lcpopts.go` records the LNS's result on the session (`peer-lcp-options`), applied to nothing on a PPPoE access (ADR 0077 point 9). LNS: `lcpopts.go` sends the Set-Link-Info when LCP opens (ADR 0077 point 10); it carries the ACCM AVP 6.14 requires, both masks 0xFFFFFFFF (reading 23) (unproven on the rig) | `TestASetLinkInfoIsAcceptedAndRecordedOnAnEstablishedCall` (vbng #560: accepted, acknowledged and handed to the provider, which records nothing until `lcpopts.go`), `TestAnLnsSendsTheSetLinkInfoWhenLcpOpens`, `TestTheLnssSetLinkInfoCarriesTheDefaultAccm` (vbng #563) |
| L2TP-150 | `tunnel.go`: a message whose type is unknown and mandatory, or a tunnel-level message out of sequence, clears the tunnel with a StopCCN and a logged reason; a call-level message out of sequence ends that call with a CDN in `call.go` and leaves the tunnel (reading 1) | `TestATunnelMessageOutOfSequenceClearsTheTunnel`, `TestACallMessageOutOfSequenceEndsTheCallOnly`, `TestEveryCellOfTheControlConnectionTable` |
| L2TP-151 | `header.go` parse: a control message whose header is malformed (the bits, Ver, the Length check) is discarded and counted under `drops` | `TestAMalformedControlHeaderIsDiscardedAndCounted` |
| L2TP-152, L2TP-153 | `avp.go`: a malformed AVP with M set ends the tunnel or the call with a code from `result.go`'s table, one with M clear is logged and ignored and the message accepted without it; the encoders write every AVP of 4.4 with its length and M value and nothing malformed | `TestAMalformedAvpIsHandledByItsMBit`, `TestEveryAvpOf44EncodesWithItsMBitAndLength` |
| L2TP-155, L2TP-161 | `tunnel.go`, the tie breaker: the table is keyed by originator and receiver, never by LAC and LNS, and in wait-ctl-reply an SCCRQ from the same peer is a collision resolved by the Tie Breaker AVP | `TestAnSccrqCollisionIsResolvedByTheTieBreaker`, `TestEveryCellOfTheControlConnectionTable` |
| L2TP-156 | `tunnel.go`, the idle row of 7.2.1. An SCCRQ that reaches the CP and fails a CP-side test (the Host Name, a limit, the Protocol Version, tunnel authentication, a capability) is answered with a StopCCN; one the UP's filter refuses is dropped and counted and gets none (reading 2, ADR 0080 point 1) | `TestEveryCellOfTheControlConnectionTable`, `TestAnSccrqThatFailsACpSideTestIsAnsweredWithAStopCcn`; tests/46-l2tp-lns "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-157, L2TP-162 | `tunnel.go`, the wait-ctl-reply row of 7.2.1: an acceptable SCCRP sends the SCCCN and opens the waiting calls; an SCCRP with another Protocol Version, a Host Name that is not the Tunnel-Server-Auth-ID (ADR 0074 point 7) or a failed response is answered with a StopCCN and the candidate fails (ADR 0076 point 1) | `TestEveryCellOfTheControlConnectionTable`, `TestAnSccrpWithAnotherVersionIsAnsweredWithAStopCcn`; tests/47-l2tp-radius "A Tunnel-Server-Auth-ID Mismatch Is A Failed Tunnel Authentication" |
| L2TP-158, L2TP-163 | `tunnel.go`, the wait-ctl-conn row of 7.2.1, with `auth.go` checking the Challenge Response of the SCCCN: a match establishes the tunnel, a failure tears it down with a StopCCN (ADR 0075 point 7) | `TestEveryCellOfTheControlConnectionTable`, `TestAWrongChallengeResponseRefusesTheTunnel`; tests/46-l2tp-lns "A Tunnel Comes Up With A Challenge" |
| L2TP-159, L2TP-164 | `tunnel.go`, the established row of 7.2.1: a new call opens on the tunnel, the `clear` action of `actions.go` sends a StopCCN and cleans up (ADR 0075 point 13), an SCCRQ, SCCRP or SCCCN is answered with a StopCCN, a received StopCCN cleans up | `TestEveryCellOfTheControlConnectionTable`, `TestTheClearActionSendsAStopCcnAndEndsEverySession` |
| L2TP-160 | `tunnel.go`, the any-state row of 7.2.1: a received StopCCN cleans up from every state; one that arrives during establishment marks the peer dead (ADR 0076 point 6) | `TestEveryCellOfTheControlConnectionTable`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-165 | `tunnel.go`: one goroutine per tunnel takes every message, timer and request as an item on one queue (ADR 0070 point 3), so a call that waits blocks no other call's messages | `TestACallThatWaitsDoesNotBlockAnotherOnTheSameTunnel`; tests/45-l2tp-lac "A Second Session Joins The Same Tunnel" |
| L2TP-167 | n/a: no circuit-switched bearer behind PPPoE or an IP LNS | - |
| L2TP-168 | LNS: `call.go` with `lns.go` accepts an ICRQ with an ICRP, or refuses it with a CDN and the code of `result.go`'s table when the session limit is reached (ADR 0076 point 12) | `TestAnIcrqOverTheSessionLimitIsAnsweredWithACdn`, `TestEveryCellOfTheLnsIncomingCallTable` |
| L2TP-170, L2TP-171 | LAC: `call.go`, the idle and wait-tunnel rows of 7.4.1: the handoff's `Open` is the incoming call and finds or opens the tunnel (ADR 0071 points 3 and 4), the tunnel-open event sends the ICRQ, a session that ends from the access side first leaves the queue (ADR 0076 point 10) | `TestEveryCellOfTheLacIncomingCallTable`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-172, L2TP-173 | LAC: `call.go`, the wait-reply and established rows of 7.4.1: an acceptable ICRP sends the ICCN, a received CDN cleans up, an ICRQ, ICRP or ICCN out of sequence is answered with a CDN and ends that call only (reading 1), `Release` sends a CDN | `TestEveryCellOfTheLacIncomingCallTable`, `TestACallMessageOutOfSequenceEndsTheCallOnly`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause", "The Subscriber's PADT Ends The L2TP Session With A CDN" |
| L2TP-174, L2TP-175 | LNS: `call.go`, the idle and wait-connect rows of 7.4.2: an acceptable ICRQ sends the ICRP, an acceptable ICCN starts the PPP link in `lns.go`, an ICRQ or ICCN that is not acceptable or out of sequence is answered with a CDN (reading 1). Wait-connect's one local close is the stall of ADR 0087 point 13: a call has no owner before its ICCN | `TestEveryCellOfTheLnsIncomingCallTable`, `TestAPeersCallWhoseIcrpIsAcknowledgedAndNeverAnsweredIsClearedWithACdn`, `TestAnIcrqThatAssignsASessionIdAnotherCallHasIsRefused`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-176, L2TP-177 | LNS: `call.go`, the established and any-state rows of 7.4.2: an ICRQ, ICRP or ICCN is answered with a CDN and ends that call only (reading 1), `Ending` sends a CDN, a received CDN cleans up from every state | `TestEveryCellOfTheLnsIncomingCallTable`, `TestEndingSendsACdn`, `TestAPeersCallEndedFromOurSideIsClearedWithACdn`, `TestACdnFromTheLacEndsTheLnsSessionWithAStop`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-183, L2TP-186, L2TP-190 | bng_l2tp_input.c registers UDP 1701 for IPv4 and IPv6 (ADR 0079 point 1); bng_l2tp_encap.c, bng_l2tp_bridge.c and bng_l2tp_cp.c send from port 1701 to the peer's port, as initiator and as responder (ADR 0079 point 8), so no other reply port is chosen. `L2tpTunnel` loses `local_port` (ADR 0073 point 1) | perf l2tp-baseline byte check: UDP source port 1701 and the whole L2TP packet inside the datagram; tests/48-l2tp-switchover "Our LAC Opens The Tunnel From The Group's Local Address" |
| L2TP-184 | `L2tpTunnel.peer_port` is zero until learned and changes in place (ADR 0073 point 1); bng_l2tp_input.c checks the address alone until then (ADR 0079 point 2). LAC: the arrival of a held tunnel's control message carries the sender's port (ADR 0084 point 9), `tunnel.go` accepts an SCCRP from a source port other than 1701 and learns the port (another port is unproven on the rig) | `TestAnSccrpFromAnotherSourcePortIsAcceptedAndThePortLearned`, `TestAHeldTunnelsArrivalCarriesTheSendersPort` and `TestL2tpPeerPortChangesInPlace` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" (the learned port, 1701, in state and in VPP) |
| L2TP-185 | bng_l2tp_input.c, the peer address and port check: a packet for a tunnel is from that tunnel's peer or is dropped (ADR 0079 point 2). The local address is the resilience group's, owned by every member (ADR 0069 point 2), so the endpoints stay the same across a switchover | `TestL2tpTunnelIsOneUpsert`, `TestL2tpPeerPortChangesInPlace`; tests/48-l2tp-switchover "The LAC Group Switches Over With bngblaster's Tunnel Established" and "The LNS Group Switches Over With xl2tpd's Call Up" |
| L2TP-187 | bng_l2tp_cp.c checksums every control message in both families; bng_l2tp_encap.c and bng_l2tp_bridge.c follow `L2tpTunnel.data_checksum` on an IPv4 tunnel (ADR 0079 point 9), from the tunnel profile's `data-checksum`, default true | perf l2tp-baseline byte check: the UDP checksum of a control and a data message with the flag on and off; `TestL2tpTunnelIsOneUpsert`, `TestTunnelProfileDefaultsAreTheSpecs` |
| L2TP-188 | bng_l2tp_input.c `bng-l2tp-input4` and `bng-l2tp-input6`: a packet whose Ver is not 2, L2F's 1 included, is dropped and counted (ADR 0079 point 1); `header.go` parse refuses the same | `TestAMalformedControlHeaderIsDiscardedAndCounted` (the case "L2F, Ver 1 (8.1)"); tests/46-l2tp-lns "A Packet With Another Version Is Dropped And Counted" |
| L2TP-189 | `ipcp.go` in `internal/cp/ppp` rejects IP-Compression-Protocol for every transport, an LNS session included (reading 14) | `TestIpcpRejectsCompressionAndDeprecatedOptions`; tests/46-l2tp-lns "IPCP And IPv6CP Complete Against pppd" |
| L2TP-192 | LNS: the l2tp profile's `proxy-authentication` leaf, RENEGOTIATE by default (ADR 0077 point 6); `lns.go` gives the proxy input and whether to adopt it to `link.go` (`Inputs`), and under RENEGOTIATE the link authenticates the subscriber itself (ADR 0077 point 7) | `TestRenegotiateRunsItsOwnAuthenticationAtTheLns`, `TestAdoptOfAuthenticationWithoutAdoptOfLcpIsRefused`; tests/46-l2tp-lns "LCP CHAP And PAP Complete Against pppd"; tests/48-l2tp-switchover "With Proxy Renegotiated Our LNS Runs LCP And CHAP Itself" |

### The extension RFCs, rfc3193 and rfc3931 (the DC, LCP, DS, AL, SEC and V3 groups)

| Id | Where | Evidence |
| --- | --- | --- |
| L2TP-DC-1, L2TP-DC-12 | `result.go`, the rfc3145 table: a CDN that ends a session for a PPP reason carries one cause AVP beside the Result Code, never in its place; the LNS sends it for what its PPP engine concluded, the LAC for an administrative disconnect (ADR 0078 point 5) | `TestCdnForAPppReasonCarriesOneDisconnectCauseBesideTheResultCode`, `TestLacSendsTheDisconnectCauseForAnAdministrativeDisconnectOnly` |
| L2TP-DC-2 | `result.go`: a received code is logged, kept on `L2tpEvidence`, shown in `disconnect-cause-code` and `disconnect-cause-text` and read into the terminate cause; the tunnel and the session behave as without it (ADR 0078 point 6) | `TestDisconnectCauseChangesNothingButTheRecordedCause`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause", on the one cause AVP this oracle sends: bngblaster's own CDN carries code 3 with Direction 1, and no CDN with a chosen code can be sent ("The lab", as built vbng #560), so vbng #563 proves that code read there and every other in Go |
| L2TP-DC-3 | `avp.go`, type 46: encoded in a CDN only, M clear, never hidden on transmit (ADR 0078 point 5, reading 11); a hidden one is unhidden on receive when the tunnel has a secret | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestDisconnectCauseIsNeverHiddenOnTransmit` |
| L2TP-DC-4 | `avp.go`, type 46: Vendor ID 0, the code, the Control Protocol Number, the Direction, a value shorter than the fixed fields refused; a received Message is kept as `disconnect-cause-text`. We send no Message; a received one is checked to be UTF-8 (reading 27) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestDisconnectCauseShorterThanItsFixedFieldsIsRefused` |
| L2TP-DC-5, L2TP-DC-6 | `result.go`, the rfc3145 table: the Control Protocol Number and the Direction sent per code are the table's ("The PPP disconnect cause table"), 0 and 0 where rfc3145 sec 3 names no other | `TestDisconnectCauseTableSendsEachCodeWithItsProtocolAndDirection` |
| L2TP-DC-7, L2TP-DC-8, L2TP-DC-9, L2TP-DC-10 | `result.go`, the rfc3145 table, both ways: the PPP engine event or the terminate cause to the code on transmit, the code to the terminate cause on receive, each row cited to rfc3145 sec 3 (ADR 0078 points 5 and 6) | `TestDisconnectCauseTableSendsEachCodeWithItsProtocolAndDirection`, `TestDisconnectCauseTableReadsEachCodeIntoATerminateCause`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause", for code 3 with Direction 1 alone, the cause bngblaster's own CDN carries (read into USER_REQUEST by the table above); the other codes cannot be sent by this oracle and are the Go tests' |
| L2TP-DC-11 | `result.go`: one copy is sent, for the last failing NCP when two failed; several received copies are accepted and the last is used (ADR 0078 points 5 and 6) | `TestSeveralDisconnectCausesAreAcceptedAndTheLastIsUsed` |
| L2TP-DC-13 | `avp.go`, the unknown AVP rule: the 3Com form (vendor 43, type 46) has M clear and is ignored; it is never sent (ADR 0078 point 6) | `TestThe3ComDisconnectCauseIsIgnoredAndNeverSent` |
| L2TP-DC-14 | `result.go` at the LNS: a failed authentication is code 16 with the same fields and no Message whether the name or the secret was wrong (ADR 0078 point 5) | `TestFailedAuthenticationIsCode16WithNoHintOfNameOrSecret` |
| L2TP-LCP-1 | `lns.go`, LNS: Bearer Type and Framing Type suggest nothing to our LCP, so the Want and Allow Options have nothing to override; they shape the negotiation by ADR 0077 point 10 (reading 24) | `TestWantAndAllowOptionsShapeTheLnssNegotiationWithinItsProfile` |
| L2TP-LCP-2 | `lns.go` with `lcpopts.go`, LNS: ADOPT takes acceptable proxy LCP and leaves Want and Allow Options unused; RENEGOTIATE, and ADOPT with nothing acceptable, negotiate LCP from them (ADR 0077 points 6, 7 and 10) | `TestAdoptedLcpLeavesWantAndAllowOptionsUnused`, `TestRenegotiatedLcpStartsFromTheWantedOptions`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-LCP-3 | `lac.go`, LAC: the ICCN carries no proxy AVP when `send-proxy-lcp` and `send-proxy-authentication` are both false (ADR 0077 point 4) (unproven on the rig) | `TestIccnCarriesNoProxyAvpWhenBothSendLeavesAreFalse` |
| L2TP-LCP-4, L2TP-LCP-6, L2TP-LCP-8 | `avp.go`, types 49 and 50: Vendor ID 0, M clear, the value a Configure-Request information field; `lcpopts.go` at the LAC builds both in the ICCN under `send-lcp-options` with the MRU the pppoe profile allows and nothing else (ADR 0077 point 9); the LNS parses both (unproven on the rig) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestWantAndAllowOptionsHoldTheMruThePppoeProfileAllows`, `TestSendLcpOptionsFalseSendsNeitherAvp` |
| L2TP-LCP-5 | `lcpopts.go`, LAC: a Set-Link-Info with types 51 and 52 is accepted, recorded in `peer-lcp-options` and applied to nothing (ADR 0077 point 9) (unproven on the rig) | `TestSetLinkInfoWithTheLnsResultIsRecordedAndAppliedToNothing` |
| L2TP-LCP-7 | `lcpopts.go`, LNS: when it negotiates LCP its first Configure-Request starts from the wanted values, within the l2tp profile's `max-mru` and the engine's ACFC and PFC policy (ADR 0077 point 10, reading 10) (unproven on the rig) | `TestLnsConfigureRequestStartsFromTheWantedOptionsWithinItsProfile`; tests/48-l2tp-switchover "Our LNS Renegotiates With The LAC's LCP Options And Sends The Set-Link-Info" |
| L2TP-LCP-9, L2TP-LCP-10 | `lcpopts.go`, LNS: the allowed options steer its Ack, Nak and Reject; an option not listed is treated as one the LAC cannot do; Allow Options never widen the profile, so PFC stays rejected (ADR 0077 point 10, reading 10) (unproven on the rig) | `TestLnsAcksNaksAndRejectsByTheAllowedOptions`, `TestAllowOptionsNeverWidenTheProfile`; tests/48-l2tp-switchover "Our LNS Renegotiates With The LAC's LCP Options And Sends The Set-Link-Info" |
| L2TP-LCP-11 | `lcpopts.go`, LNS: when LCP opens, a Set-Link-Info with types 51 and 52 from the link's `ppp.Record`, in the format of types 27 and 28; none when the ICCN carried neither AVP (ADR 0077 point 10) (unproven on the rig) | `TestLnsSendsSetLinkInfoWhenLcpOpensOnlyIfTheIccnCarriedTheOptions`; tests/48-l2tp-switchover "Our LNS Renegotiates With The LAC's LCP Options And Sends The Set-Link-Info" |
| L2TP-DS-1, L2TP-DS-6 | `diffserv.go`, the terminator's rule, LNS: with `control-dscp` or `session-dscp` unset the DS AVP of an SCCRQ or ICRQ is ignored and the SCCRP or ICRP carries none (ADR 0078 point 8) (unproven on the rig) | `TestTerminatorWithNoDscpLeafIgnoresTheDsAvpAndReturnsNone` |
| L2TP-DS-2, L2TP-DS-4 | `diffserv.go`, the initiator's rule, LAC: an SCCRP with no CCDS AVP or with another value continues or stops by `dscp-unsupported`; a stop is a StopCCN with result code 8; nothing is marked unless the reply agreed our value (ADR 0078 point 8) (unproven on the rig) | `TestInitiatorContinuesOrStopsByDscpUnsupported`, `TestDscpStopIsAStopCcnWithResult8OrACdnWithResult12` |
| L2TP-DS-3 | `diffserv.go`, the terminator's rule, LNS: with `control-dscp` set a requested code equal to ours is accepted and any other is answered with ours (ADR 0078 point 8). The policy consulted by the SCCRQ's Host Name is the tunnel profile of the tunnel group whose peer entry matched (reading 28) | `TestTerminatorAnswersWithItsOwnCodeUnlessTheRequestEqualsIt`; tests/48-l2tp-switchover "Our LAC And Our LNS Agree The DS Codes And Both Mark The Outer Header" |
| L2TP-DS-5, L2TP-DS-11 | `avp.go`, types 47 and 48: Vendor ID 0, M clear, length 8, a 16 bit PHB code; 47 in the SCCRQ and SCCRP, 48 in the ICRQ and ICRP (an OCRQ is refused, `call.go`); sent only when the leaf is set (ADR 0078 point 7) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestDsAvpIsSentOnlyWhenItsLeafIsSet`; tests/48-l2tp-switchover "Our LAC And Our LNS Agree The DS Codes And Both Mark The Outer Header" |
| L2TP-DS-7, L2TP-DS-10 | `diffserv.go`, the initiator's rule, LAC: an ICRP with no SDS AVP or with another value continues or stops by `dscp-unsupported`; a stop is a CDN with result code 12 (ADR 0078 point 8) (unproven on the rig) | `TestInitiatorContinuesOrStopsByDscpUnsupported`, `TestDscpStopIsAStopCcnWithResult8OrACdnWithResult12` |
| L2TP-DS-8 | recorded gap: ADR 0078 point 10 (reading 16); every session of a tunnel profile takes its `session-dscp`, no DS identifier is configurable; reopened by a session DSCP chosen per subscriber | - |
| L2TP-DS-9 | `diffserv.go`, the terminator's rule, LNS: with `session-dscp` set an equal code is accepted and any other is answered with ours in the ICRP; of the row's two answers the ICRP is the one chosen, a CDN with result code 12 is not sent as terminator (ADR 0078 point 8) | `TestTerminatorAnswersWithItsOwnCodeUnlessTheRequestEqualsIt`; tests/48-l2tp-switchover "Our LAC And Our LNS Agree The DS Codes And Both Mark The Outer Header" |
| L2TP-DS-12 | `control-dscp` and `session-dscp`: two optional leaves of the tunnel profile, each signalled and marked without the other (ADR 0078 points 7 and 8) | `TestControlAndSessionDscpAreIndependent` |
| L2TP-DS-13 | `diffserv.go`: the code is the rfc3140 case 1 code of the leaf's codepoint, with no PHB to DSCP map (ADR 0078 point 7, reading 9); `entity.go` puts `control_dscp` and `session_dscp` on the entities only when the exchange agreed our value and refuses a member without `l2tp_dscp_marking`; the bng_l2tp encap nodes (`bng-l2tp-encap4`, `bng-l2tp-encap6`, `bng-l2tp-bridge-encap`, `bng-l2tp-cp-encap`) write it to the outer header (ADR 0078 point 9, ADR 0079 point 8) | `TestPhbCodeIsTheDscpLeftJustified`, `TestDscpIsOnTheEntitiesOnlyWhenTheExchangeAgreedOurValue`, `TestTunnelWithADscpIsRefusedWithoutTheMarkingCapability`, `TestL2tpUpsertsCarryTheDscps` (vpp); perf l2tp-baseline byte check: the outer DSCP of a marked tunnel and session; tests/48-l2tp-switchover "Our LAC And Our LNS Agree The DS Codes And Both Mark The Outer Header" |
| L2TP-DS-14 | the bng_l2tp input nodes (`bng-l2tp-input4`, `bng-l2tp-input6`) and `channel.go` never read the outer DSCP of what arrives (ADR 0078 point 8) | perf l2tp-baseline: a marked session's return traffic with another DSCP is decapsulated |
| L2TP-DS-15 | `result.go`, the result code table: result code 8 in a StopCCN and 12 in a CDN are known on receipt and end the tunnel or the call as any other code does (unproven on the rig) | `TestResultCodes8And12AreKnownOnReceipt` |
| L2TP-AL-1, L2TP-AL-2 | `lac.go`, LAC: the ICRQ carries one Access Line AVP for each value the session's evidence holds and none for a value it does not; the call never waits for line information (ADR 0078 point 2) | `TestIcrqCarriesAnAccessLineAvpForEachValueHeldAndNoOther`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-AL-3 | `access-line-avps`: the tunnel profile's leaf-list filters which Access Line AVPs `lac.go` sends; unset sends every value held (ADR 0078 point 2) | `TestAccessLineAvpsLeafListFiltersTheIcrq` |
| L2TP-AL-4 | recorded gap: ADR 0078 point 2 (reading 16); the source is the PPPoE tag alone; reopened with ANCP (ADR 0060 point 13) | - |
| L2TP-AL-5, L2TP-AL-6 | `lac.go`, LAC: no Connect Speed Update Enable AVP in any ICRQ, because the source is the PPPoE tag alone and there is no ANCP (ADR 0078 point 2) | `TestIcrqNeverCarriesConnectSpeedUpdateEnable` |
| L2TP-AL-7 | `lac.go`, LAC: no CSUN is ever sent; Tx and Rx Connect Speed of the ICCN are the tag's actual data rates when held, else `tx-connect-speed` and `rx-connect-speed` (ADR 0078 points 2 and 3, reading 5) | `TestConnectSpeedsComeFromTheTagElseTheProfile`, `TestCsurqIsAcknowledgedAndAnsweredForNoSession` |
| L2TP-AL-8, L2TP-AL-9 | `lac.go`, LAC: a CSURQ is acknowledged and answered for no session, since no session was sent with Connect Speed Update Enable (ADR 0078 point 2) | `TestCsurqIsAcknowledgedAndAnsweredForNoSession`; tests/45-l2tp-lac "A CSURQ From The LNS Is Acknowledged And No CSUN Follows" |
| L2TP-AL-10 | `avp.go`: message types 28 (CSUN) and 29 (CSURQ) are known types, read whatever the M bit of their Message Type AVP; we send neither (ADR 0078 points 2 and 4) | `TestCsunAndCsurqAreKnownMessageTypes` |
| L2TP-AL-11 | `lns.go`, LNS: a CSUN updates the session's recorded `tx-connect-speed` and `rx-connect-speed` and touches nothing else; the LAC half is L2TP-AL-7's, no CSUN sent (ADR 0078 point 4) | `TestCsunUpdatesTheRecordedSpeedsAndNothingElse` |
| L2TP-AL-12 | deferred: ADR 0078 point 4 (reading 16); the LNS sends no CSURQ; reopened with rfc4951 (ADR 0070 point 9) | - |
| L2TP-AL-13 | `avp.go`, the Access Line AVPs: Vendor ID 3561, M clear, length 6 plus the value, in the ICRQ; never hidden on transmit (ADR 0078 point 2, reading 11); the LNS unhides one when the tunnel has a secret | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestAccessLineAvpsAreNeverHiddenOnTransmit` |
| L2TP-AL-14, L2TP-AL-17 | `avp.go`, types 129 to 138: 8 octet values, length 14, the upper 32 bits zero for a value that fits; the pppoe frontend's `codec.go` keeps the tag's rate sub-options as evidence, `lac.go` encodes them, `lns.go` decodes them (ADR 0078 points 1, 2 and 4) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestDataRateAvpsCarryTheUpper32BitsAsZero`, `TestVendorTagKeepsEveryLineSubOption` (pppoe) |
| L2TP-AL-15, L2TP-AL-16 | `avp.go`, types 1 and 2; `lac.go`, LAC: the circuit id and the remote id of the session's evidence are forwarded untouched, as opaque strings (ADR 0078 point 2). A value of 1 octet or of more than 63 is counted and its AVP left out (reading 29) | `TestAgentCircuitIdAndRemoteIdAreForwardedUntouched`, `TestAnAccessLineStringOutsideItsBoundsIsNotSent`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-AL-18, L2TP-AL-19 | `avp.go`, types 139 to 142 (4 octets, length 10) and 144 (three 1 octet sub-fields, length 9); the pppoe frontend's `codec.go` keeps the delays and the access loop encapsulation as evidence, `lac.go` encodes them, `lns.go` decodes them (ADR 0078 points 1, 2 and 4) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestVendorTagKeepsEveryLineSubOption` (pppoe) |
| L2TP-AL-20, L2TP-AL-21 | `avp.go`, types 145 and 254: length 10 each; `lns.go` keeps a received one in the session's `access-line` `attribute` list (ADR 0078 point 4). LAC: `lac.go` sends each when the PPPoE tag held its sub-option (reading 30) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestIcrqAccessLineAvpsBecomeTheSessionsEvidence`, `TestEveryLineSubOptionWithAnAvpIsSent` |
| L2TP-AL-22, L2TP-AL-23 | `avp.go`, types 97 and 98: Vendor ID 0; type 97 is the reserved field, the Remote Session Id and two 4 octet speeds, length 18; we send neither AVP, the LNS reads type 97 in a CSUN (ADR 0078 points 2 and 4) | `TestEveryExtensionAvpEncodesWithMClearAndItsLength`, `TestCsunUpdatesTheRecordedSpeedsAndNothingElse` |
| L2TP-AL-24 | `avp.go`, type 98, length 6: decoded in an ICRQ; `lns.go` sends no CSURQ whether it was present or absent, so the MUST NOT holds (ADR 0078 point 4); the SHOULD to query at failover synchronisation is deferred with L2TP-AL-12 | `TestLnsNeverSendsACsurq` |
| L2TP-AL-25 | the pppoe frontend's `codec.go`: every line sub-option of the vendor tag is kept as evidence in `PppoeEvidence`, opaque and unvalidated, and `lac.go` maps what is held to the AVPs of Table 1; `lns.go` keeps the AVPs of an ICRQ as evidence, shown under `access-line`, with the two ids sent to AAA (ADR 0078 points 1 and 4) | `TestVendorTagKeepsEveryLineSubOption` (pppoe), `TestIcrqAccessLineAvpsBecomeTheSessionsEvidence`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-SEC-1, L2TP-SEC-3, L2TP-SEC-5, L2TP-SEC-8, L2TP-SEC-9, L2TP-SEC-10 | n/a: binds an implementation that protects L2TP with IPsec, which is outside this feature | - |
| L2TP-SEC-2 | `tunnel.go`, both roles: a tunnel that we close is closed with a StopCCN and its state kept for the retransmission cycle after it (ADR 0070 point 2, choice 1); a withdrawn tunnel at restore sends one when the record holds the peer's id (ADR 0070 point 5) | `TestClosingATunnelSendsAStopCcnAndKeepsStateForTheCycle`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-SEC-4 | `max-mru` on the l2tp profile is the LNS's MRU ceiling and `lns.go` LinkMTU the link MTU of ADR 0043; the row's option of deriving both from the tunnel interface's MTU is not taken (the note's MTU choice; ADR 0075 point 9, ADR 0072 point 3) | `TestLnsMruCeilingIsTheProfilesMaxMru` |
| L2TP-SEC-6 | the bng_l2tp encap nodes: the source port is 1701 in both roles, so no new source port is ever chosen; `L2tpTunnel` loses `local_port` (ADR 0073 point 1, ADR 0079 point 8) | perf l2tp-baseline byte check: the outer UDP source port is 1701; `TestL2tpUpsertsCarryNoLocalPort` (vpp) |
| L2TP-SEC-7 | `tunnel.go`, LAC: an SCCRP from a source port other than 1701 is accepted and the port learned; `peer_port` on `L2tpTunnel` changes in place and the bng_l2tp input nodes check the address alone until then (ADR 0073 point 1, ADR 0079 point 2); an SCCRP from another address is not accepted (the note's choice, which sets the SHOULD aside) | `TestSccrpFromAnotherPortIsAcceptedAndThePortLearned`, `TestSccrpFromAnotherAddressIsNotAccepted`, `TestAHeldTunnelsArrivalCarriesTheSendersPort` and `TestL2tpPeerPortChangesInPlace` (vpp) |
| L2TP-V3-1 | `header.go` and the bng_l2tp input nodes: Ver is read first and a packet with Ver other than 2 is dropped and counted (ADR 0079 point 1) | `TestAMalformedControlHeaderIsDiscardedAndCounted` (the case "L2TPv3, Ver 3"); perf l2tp-baseline: a Ver 3 packet dropped and counted |
| L2TP-V3-2, L2TP-V3-3 | `avp.go`, the unknown AVP rule: an L2TPv3 AVP with M clear in a Ver 2 SCCRQ is ignored; `header.go` builds every message with Ver 2, so the answer is L2TPv2 (the note's L2TPv3 choice) | `TestAnUnknownAvpWithMClearIsIgnored` (a Ver 2 SCCRQ with AVPs that are not rfc2661's), `TestControlHeaderCarriesThePeersTunnelAndSessionId` and `TestEveryHeaderAndAvpFieldIsInNetworkOrder` (every header built is Ver 2) |
| L2TP-V3-4 | `tunnel.go` and the bng_l2tp nodes: a LAC's SCCRQ goes to port 1701, our port is 1701, the peer's port is learned from the SCCRQ or SCCRP and held for the tunnel's life, checked on every arrival (ADR 0079 points 1, 2 and 8) | `TestAnSccrpFromAnotherSourcePortIsAcceptedAndThePortLearned` (the LAC), `TestSccrqSccrpAndScccnCarryTheirRequiredAvps` (the LNS holds the port its SCCRQ came from, in the record and in state), `TestAPeersSecondTunnelAndFurtherSessionsAreAccepted` (that port on the entity), `TestL2tpPeerPortChangesInPlace` (internal/dataplane/vpp); perf l2tp-baseline byte check: the outer UDP ports; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set" |
| L2TP-V3-5 | n/a: binds another party; listed for what it lets us rely on | - |

### rfc4951, the RADIUS RFCs, TR-459 and the IPv6 underlay (the FO, RAD, TR and U6 groups)

| Id | Where | Evidence |
| --- | --- | --- |
| L2TP-FO-1, L2TP-FO-26, L2TP-FO-27, L2TP-FO-31 | deferred: ADR 0070 point 9, we send no Failover Capability AVP and have no leaf for it; reopened by a peer that advertises the AVP and an operator who needs recovery beyond the journal. `internal/cp/l2tp` `avp.go`: a peer's Failover Capability AVP has M clear and is ignored by the unknown AVP rule (reading 13) (unproven on the rig) | `TestAPeersFailoverCapabilityAvpIsIgnored` |
| L2TP-FO-2, L2TP-FO-3, L2TP-FO-4, L2TP-FO-5, L2TP-FO-6, L2TP-FO-7, L2TP-FO-8, L2TP-FO-9, L2TP-FO-10, L2TP-FO-11, L2TP-FO-12, L2TP-FO-13, L2TP-FO-14, L2TP-FO-15, L2TP-FO-16, L2TP-FO-28, L2TP-FO-29 | deferred: ADR 0070 point 9, no recovery tunnel is opened or accepted; same reopening condition. `internal/cp/l2tp` `avp.go` and `tunnel.go`: the Tunnel Recovery AVP has M set, so an SCCRQ that carries it is answered with a StopCCN, result 2 and error 8 from `result.go` (reading 13). A CP takeover is the journal's restore and one forward resynchronisation, ADR 0070 points 5 and 6 (unproven on the rig) | `TestAnSccrqWithATunnelRecoveryAvpIsAnsweredWithStopCcnResult2Error8` |
| L2TP-FO-17, L2TP-FO-18 | deferred: ADR 0070 point 9 and ADR 0069 point 6, the data channel is not reset; the transmit Ns restarts at a switchover (ADR 0079 point 12), the stated limit; same reopening condition | - |
| L2TP-FO-19, L2TP-FO-20, L2TP-FO-21, L2TP-FO-22, L2TP-FO-23, L2TP-FO-24, L2TP-FO-25, L2TP-FO-30 | deferred: ADR 0070 point 9, no session state synchronisation; same reopening condition. `internal/cp/l2tp` `avp.go`: FSQ and FSR are unknown message types and follow L2TP-33 (reading 13) (unproven on the rig) | `TestFsqAndFsrFollowTheUnknownMessageTypeRule` |
| L2TP-RAD-1, L2TP-RAD-8 | `internal/cp/aaa/radius` `tunnel.go`, the decoder (LAC): attributes with one Tag from 0x01 to 0x1F are one set, Tag 0x00 or a string whose first octet is above 0x1F is the untagged set, which is never a default for the tagged sets (ADR 0074 point 2) | `TestTunnelAttributesWithOneTagAreOneSet`, `TestAFirstOctetAbove0x1FIsTheStringsFirstOctet`, `TestUntaggedAttributesAreASetOfTheirOwn`; tests/47-l2tp-radius "Two Tags In One Accept Are Two Tunnel Sets" |
| L2TP-RAD-2 | `tunnel.go` hands the sets over sorted by Tunnel-Preference, an absent one last (ADR 0074 point 5), and `internal/cp/l2tp` `select.go` tries them as alternatives (ADR 0076 point 1). The request side: a LAC sends no tunnel attribute, an LNS sends one set with Tag zero and no Tunnel-Preference (ADR 0074 point 9, readings 6 and 7) | `TestSetsAreSortedByPreferenceWithAbsentLast`, `TestAFailedCandidateMovesToTheNextOfItsLevelThenTheNextLevel`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`; tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" |
| L2TP-RAD-3, L2TP-RAD-6 | `tunnel.go`: Tunnel-Type and Tunnel-Medium-Type decoded with their Tag; a set is usable when its type has a handoff provider (3 for L2TP) and its medium agrees with the endpoint literal or is absent (ADR 0074 point 3). The request side sends both with Tag 0x00 (reading 7) in an LNS session's Access-Request (point 9) and in the accounting records of both roles (point 10) | `TestUsableSetNeedsATunnelTypeWithAProvider`, `TestMediumTypeMustAgreeWithTheEndpointLiteral`, `TestEveryTunnelAttributeWeSendHasTagZero`; tests/47-l2tp-radius "An Unusable Set Is Dropped And Counted" |
| L2TP-RAD-4 | `tunnel.go` (LAC): an Accept with tunnel attributes and no usable set takes the provider's "accept treated as a reject" path, which goes past the row's rule (ADR 0074 point 4); the pipeline's `handoff.go` `HandOff` refuses with the Access-Reject path when no set has a provider or the circuit has no LAC binding (ADR 0071 point 3) | `TestAnAcceptWithNoUsableSetIsAReject`, `TestHandOffWithNoProviderOrNoLacBindingIsARefusal`; tests/47-l2tp-radius "An Accept With No Usable Set Is A Reject" |
| L2TP-RAD-5 | the pipeline core (LNS): a usable set that reaches a frontend with no handoff, an LNS session among them, is the same Reject (ADR 0074 point 4) | `TestATunnelSetOnAFrontendWithNoHandoffIsAReject` |
| L2TP-RAD-7, L2TP-RAD-10 | `tunnel.go`: a set needs a Tunnel-Server-Endpoint; its Tunnel-Client-Endpoint is absent or the group's local address in the tunnel's instance, another address is the refusal of ADR 0069 point 3 (ADR 0074 point 3). The request side sends both endpoints in an LNS session's Access-Request (point 9) and in the Start, Interim and Stop of both roles (point 10) | `TestASetWithoutAServerEndpointIsDroppedAndCounted`, `TestAClientEndpointThatIsNotTheGroupsLocalAddressIsDropped`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`; tests/47-l2tp-radius "The Accounting Start Interim And Stop Carry The Tunnel Attributes" |
| L2TP-RAD-9 | `tunnel.go` (LAC): the endpoint is a dotted-decimal IPv4 address or an IPv6 literal (ADR 0074 point 3). The FQDN form is a recorded gap, refused in the first build and counted (ADR 0074 points 3 and 11) | `TestServerEndpointIsADottedDecimalOrAnIpv6Literal`, `TestAnFqdnEndpointIsDroppedAndCounted` |
| L2TP-RAD-11, L2TP-RAD-12 | `tunnel.go` (LAC): Tunnel-Password decoded per rfc2868 3.5 with the secret and the Request Authenticator the exchange keeps until the Accept is read (ADR 0074 points 1 and 6); a Tag outside 0x01 to 0x1F puts it in the untagged set (point 2); a salt without its most significant bit or a Data-Length beyond the value makes the set unusable (point 3). It is the tunnel's secret (reading 8) | `TestTunnelPasswordDecodesWithTheSecretAndTheRequestAuthenticator`, `TestATunnelPasswordThatDoesNotDecodeDropsItsSet`; tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" |
| L2TP-RAD-13 | `tunnel.go` decodes Tunnel-Private-Group-ID into the set; `internal/cp/l2tp` `lac.go` sends it to the LNS as the Private Group ID AVP (ADR 0074 point 7). An LNS keeps a received one on the session's evidence and sends it in its accounting records when held, never in the Access-Request (reading 6) | `TestPrivateGroupIdOfTheSetIsSentAsTheAvp`, `TestLnsAccessRequestCarriesNoPrivateGroupId`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld` |
| L2TP-RAD-14, L2TP-RAD-15, L2TP-RAD-16 | `internal/cp/l2tp` `select.go` (LAC): Tunnel-Assignment-ID is a member of the tunnel key of ADR 0076 point 3 (reading 4); a session without it never joins a named tunnel; a full tunnel opens a second of the same key (point 4). `tunnel.go` sends it in the accounting records when held (ADR 0074 point 10) and never to the peer | `TestTunnelKeyHoldsTheAssignmentIdWhenNamed`, `TestASessionWithoutAnAssignmentIdNeverJoinsANamedTunnel`, `TestAFullTunnelOpensASecondOfTheSameKey`; tests/45-l2tp-lac "A Second Session Joins The Same Tunnel" |
| L2TP-RAD-17 | `select.go` (LAC): preference levels lowest value first, the fewest sessions within a level, ties by a rotation per admission (ADR 0076 point 1) | `TestPreferenceLevelsAreTriedLowestFirst`, `TestFewestSessionsWinsWithinALevelAndTiesRotate`; tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" |
| L2TP-RAD-18 | `lac.go`: Tunnel-Client-Auth-ID replaces the profile's Host Name for that tunnel and is the client name of the tunnel key (ADR 0074 point 7, ADR 0076 point 3). The request side: an LNS sends the LAC's Host Name as Tunnel-Client-Auth-ID in its Access-Request (point 9); both roles send it in accounting when held (point 10) | `TestClientAuthIdReplacesTheHostName`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`; tests/47-l2tp-radius "Tunnel-Client-Auth-ID Is The Host Name Of The SCCRQ" |
| L2TP-RAD-19 | `internal/cp/l2tp` `tunnel.go` (LAC): an SCCRP whose Host Name differs from Tunnel-Server-Auth-ID is a failed tunnel authentication, answered with a StopCCN; `select.go` puts the peer in its dead time and tries the next LNS (ADR 0074 point 7, ADR 0076 point 6). An LNS does not send it in an Access-Request (reading 6); accounting carries it when held | `TestAnSccrpHostNameOtherThanTheServerAuthIdFailsAuthentication`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`; tests/47-l2tp-radius "A Tunnel-Server-Auth-ID Mismatch Is A Failed Tunnel Authentication" |
| L2TP-RAD-20 | `internal/cp/aaa/radius` `tunnel.go`, the request side: no tunnel attribute in a LAC's Access-Request, the list of ADR 0074 point 9 in an LNS's (no Tunnel-Assignment-ID, reading 6), the list of point 10 in accounting, each once. A CoA or Disconnect with tunnel attributes is answered Unsupported-Attribute as today (point 12) | `TestLacAccessRequestCarriesNoTunnelAttribute`, `TestLnsAccessRequestCarriesOneTunnelSetWithTagZero`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld` |
| L2TP-RAD-21 | `tunnel.go` (LAC, the receiver): Tunnel-Password is used whenever the reply was accepted, the group's `require-message-authenticator` is the one rule, and it is never logged, in state or journaled (ADR 0074 point 6). The SHOULD NOTs bind the server and its proxies | `TestTunnelPasswordIsNeverLoggedInStateOrJournaled`, `TestStrippedMessageAuthenticatorIsRefusedByDefault` |
| L2TP-RAD-22, L2TP-RAD-29 | `internal/cp/l2tp` `call.go`: the Call Serial Number from the one counter of the CP (choice 3), kept on `L2tpEvidence`. `internal/cp/aaa/radius` `tunnel.go` sends it as Acct-Tunnel-Connection in the Start, Interim, Stop and Link records of both roles and in an LNS's Access-Request (ADR 0074 points 9 and 10) | `TestCallSerialNumbersRiseAcrossTunnelsAndARestart`, `TestAcctTunnelConnectionIsTheCallSerialNumber`; tests/47-l2tp-radius "The Accounting Start Interim And Stop Carry The Tunnel Attributes" |
| L2TP-RAD-23, L2TP-RAD-24, L2TP-RAD-25 | deferred: ADR 0074 point 11 (reading 16), no per-tunnel record is sent because none has a subscriber, a policy or a record path; reopened by an operator whose billing reads per-tunnel records | - |
| L2TP-RAD-26, L2TP-RAD-27 | `tunnel.go`, the request side, behind `tunnel-link-records` of the radius policy, default false (ADR 0074 point 10): Tunnel-Link-Start and Tunnel-Link-Stop are the session's own record with the tunnel attributes and their Acct-Status-Type, sent beside the Start and Stop to the same group (choice 6). NAS-Port and Acct-Multi-Session-Id are recorded gaps of the client in research/radius.md, reopened by an operator whose billing reads them; Acct-Tunnel-Packets-Lost is L2TP-RAD-30's | `TestTunnelLinkRecordsAreSentBesideStartAndStopWhenTheLeafIsTrue`, `TestNoTunnelLinkRecordByDefault`; tests/47-l2tp-radius "Tunnel-Link Records Are Sent Only With The Leaf" |
| L2TP-RAD-28 | deferred: ADR 0074 point 11 (reading 16), Tunnel-Link-Reject is not sent; reopened by an operator whose billing reads per-tunnel records | - |
| L2TP-RAD-30 | not sent: ADR 0074 point 10 (reading 16), nothing counts lost data packets when sequencing is off | `TestNoAccountingRecordCarriesPasswordPreferenceOrPacketsLost` |
| L2TP-RAD-31 | `tunnel.go`, the request side: each tunnel attribute at most once per Accounting-Request with Tag 0x00 (reading 7); Tunnel-Password and Tunnel-Preference never sent (ADR 0074 point 10) | `TestNoAccountingRecordCarriesPasswordPreferenceOrPacketsLost`, `TestEveryTunnelAttributeWeSendHasTagZero` |
| L2TP-RAD-32 | the pppoe frontend (LAC) calls the pipeline's `handoff.go` `HandOff` after Admit when the result carries tunnels; `internal/cp/l2tp` `lac.go` `Open` selects the LNS, finds or opens the tunnel and runs ICRQ, ICRP and ICCN with the proxy LCP AVPs (ADR 0071 points 3 and 4) | `TestHandOffAfterAdmitOpensTheProvider`, `TestOpenFindsOrOpensTheTunnelAndRunsTheCall`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" |
| L2TP-RAD-33 | set aside (LAC): reading 17, the LAC completes LCP and authenticates first because that is how the LNS is found (rfc2661 6.6, TR-459 4.5.22 step 9); the proxy LCP AVPs of `lac.go` are what let the LNS skip its own round | - |
| L2TP-RAD-34 | the pppoe frontend (LAC): after Admit a result with tunnels goes to `HandOff` and the frontend starts no NCP (ADR 0077 point 2) | `TestAHandedOffSessionStartsNoNcp`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-RAD-35 | `lns.go`, LNS: a MAY not taken: a call is accepted whatever its Called and Calling Number, which are kept as evidence (reading 24) | `TestAnLnsKeepsTheCallsNumbersAsEvidence` |
| L2TP-RAD-36, L2TP-RAD-37 | not built (LAC): reading 17, telephone-number based authentication does not exist here, there is no dialed number behind a PPPoE access | - |
| L2TP-RAD-38 | `internal/cp/ppp` `auth.go` (LAC): a refused admission answers the PAP Nak or CHAP Failure and the link ends with a Terminate-Request, then the frontend's PADT, as for any PPPoE session; the Reject of ADR 0074 point 4 takes the same path | `TestAuthenticationFailureTerminatesTheLink`; tests/47-l2tp-radius "An Accept With No Usable Set Is A Reject" |
| L2TP-RAD-39, L2TP-RAD-40 | `internal/cp/l2tp` `lac.go` reports a failed or ended handoff through `Ended`; the routine runs and the pppoe frontend's `Ending` sends a Terminate-Request with no verdict, then the PADT (ADR 0076 points 10 and 11, ADR 0077 point 2). A CDN that answers our ICRQ moves that session to the next LNS and the Terminate-Request comes when the set is exhausted (ADR 0076 points 6 and 9). The ICRQ's Call Serial Number is `call.go`'s (choice 3); with no error the LAC sends the ICCN | `TestAFailedHandoffSendsATerminateRequestAndNoVerdict`, `TestACdnForOurIcrqMovesOnlyThatSessionToTheNextLns`, `TestRetransmissionExhaustedClearsTheTunnelAndEverySessionOnIt`, `TestAnExhaustedSetEndsTheSessionThroughTheRoutine`; tests/45-l2tp-lac "An LNS StopCCN Ends Every PPPoE Session With A PADT And A Stop Carrying The Cause", "A Dead LNS Is Marked Dead And The Next Of The Set Is Tried", "A Dead LNS Is Skipped For The Next Of The Set". As built (vbng #560, ADR 0084 point 13): a session established at the far end that the far end or its tunnel ends is sent one Terminate-Request straight ahead of the PADT, which is L2TP-RAD-39's "at any future time": `TestThePadtOfAnEstablishedHandedOffSessionReachesTheRoutine` (internal/cp/pppoe, its far-end part), `TestAPppoeSubscriberIsHandedOffToAnLns`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" (exactly one Terminate-Request from the virtual MAC ahead of exactly one PADT) |
| L2TP-RAD-41 | the pppoe frontend (LAC): the CONFACK half is set aside by reading 17 as L2TP-RAD-33; the NCP half is L2TP-RAD-34's rule (ADR 0077 point 2) | `TestAHandedOffSessionStartsNoNcp` |
| L2TP-RAD-42 | `internal/cp/ppp` `record.go` keeps the first Configure-Request received, the last sent and the last received (ADR 0077 point 1); `lac.go` sends them in the ICCN under `send-proxy-lcp` (point 4); `lns.go` adopts LCP from them under `proxy-lcp` ADOPT (points 6 and 7) | `TestIccnCarriesTheProxyLcpAvpsUnderSendProxyLcp`, `TestAdoptTakesLcpFromTheLastSentAndLastReceived`; tests/48-l2tp-switchover "Our LNS Adopts What Our LAC Proxies Over Each Underlay Family" |
| L2TP-RAD-43 | `lns.go` (LNS): the session is admitted through the pipeline's Authenticate stage with its own subscriber profile, and adopted credentials go to the LNS's own AAA (ADR 0071 point 2, ADR 0077 point 8) | `TestAnLnsSessionAuthenticatesThroughThePipeline`, `TestAdoptedProxyAuthenticationReachesAaaAsTheCredentials`; tests/46-l2tp-lns "LCP CHAP And PAP Complete Against pppd" |
| L2TP-RAD-44 | `lac.go` (LAC): a session admitted with authentication NONE is handed off with proxy LCP and no proxy authentication AVP, whatever `send-proxy-authentication` says (choice 4) | `TestANoneCircuitIsHandedOffWithNoProxyAuthentication` |
| L2TP-RAD-45 | `lac.go` (LAC): `send-proxy-authentication`, default true; the operator who follows the SHOULD NOT turns it off (ADR 0077 point 4) | `TestSendProxyAuthenticationFalseSendsNoProxyAuthenticationAvp`; tests/45-l2tp-lac "The ICRQ And ICCN Carry The AVPs The LNS Reads Back" |
| L2TP-RAD-46 | `lns.go` (LNS): a client's PPP termination ends the session through the routine and the frontend's `Ending` is the CDN (ADR 0071 point 2), one Restart time after the Terminate-Request is acknowledged, at This-Layer-Finished (ADR 0087 point 21). LAC: a far end that ended is reported through `Ended` and the routine disconnects the subscriber (ADR 0071 point 5); the CDN in answer is L2TP-RAD-47's | `TestAClientsTerminateRequestEndsTheLnsSessionWithACdn`, `TestAClientsTerminateRequestIsAcknowledgedOneRestartTimeBeforeTheCdn`, `TestACdnFromTheLacInsideThePauseAfterATerminateRequestEndsTheSessionOnce`; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-RAD-47 | `lac.go` and the pipeline's `handoff.go`, LAC: a CDN from the LNS is acknowledged, `Ended` runs the one teardown routine and the frontend sends the PADT; no CDN answers a CDN (reading 18) | `TestACdnFromTheLnsEndsTheSessionAndIsNotAnswered`; tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT And A Stop Carrying The Cause" |
| L2TP-RAD-48 | the pppoe frontend's PADT ends the session through the routine, the routine reaches `lac.go` `Release` and the provider sends the CDN (LAC, ADR 0071 point 5). LNS: a received CDN ends the session through the routine, which sends the Stop | `TestReleaseSendsTheCdn`, `TestACdnFromTheLacEndsTheLnsSessionWithAStop` (one Start at Commit, and after the LAC's CDN no CDN in answer and exactly one Stop with the Start's Acct-Session-Id and the cause of the Result Code; Lost Service after a StopCCN); tests/45-l2tp-lac "The Subscriber's PADT Ends The L2TP Session With A CDN"; tests/46-l2tp-lns "Teardown From Each End Ends The Session And The Tunnel" |
| L2TP-RAD-49, L2TP-RAD-50 | n/a: binds another party (the client, a RADIUS proxy); listed for what it lets us rely on | - |
| L2TP-RAD-51 | `internal/cp/aaa/radius` `tunnel.go` (LAC): with a usable set the address assignment attributes are ignored and counted (ADR 0074 point 8); the pipeline's `handoff.go` runs Commit with no addressing and no NAT, and the entity of a handed-off session carries none (ADR 0079 point 14) | `TestAddressAttributesAreIgnoredAndCountedWithAUsableSet`, `TestHandOffCommitsWithNoAddressingNoNatAndNoMember`; tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order" |
| L2TP-TR-1, L2TP-TR-2, L2TP-TR-3, L2TP-TR-7 | the contract, revision v0.15: `L2tpTunnel`, `L2tpSession` (LNS), the `L2tpBridge` member of `PppoeSession.handoff` (LAC) and `L2tpTransport` on `AttachmentCircuit.transport` (ADR 0073 points 1 to 4). `internal/cp/l2tp` `entity.go` builds them, the driver's `l2tp.go` upserts them, bng_l2tp.c holds the tunnel and session tables (ADR 0079 point 2) | `TestTunnelAndSessionEntitiesCarryTheirGroup`, `TestTheSessionIsPlacedBeforeTheCallIsReported`, `TestATunnelGroupsCircuitIsPlacedOnEveryMemberOfItsGroup` (internal/cp/access), `TestL2tpTunnelIsOneUpsert`, `TestL2tpSessionIsOneUpsert` and `TestL2tpCircuitIsOneUpsert` (internal/dataplane/vpp); tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/46-l2tp-lns "Traffic Forwards Both Ways" |
| L2TP-TR-4, L2TP-TR-6 | the contract: `TRANSPORT_L2TP` and the `Capabilities` bits `srg_local_addresses`, `l2tp_data_sequencing`, `l2tp_control_rate_limit`, `l2tp_dscp_marking` and `l2tp_underlay_families`, with the two `ACCESS_TECHNOLOGY_L2TP_*` values read as they stand (ADR 0073 point 8, ADR 0080 point 8). `entity.go` refuses by name what a member lacks before the entity is placed; the driver's `l2tp.go` sets the bits | `TestATunnelIsRefusedByNameOnAMemberWithoutTheCapability`, `TestASessionWithAHandoffMemberReachesOnlyAUpThatAdvertisesIt`, `TestCapabilitiesAdvertiseL2tpFromThePlugin` (internal/dataplane/vpp) |
| L2TP-TR-5, L2TP-TR-16 | the redirect is implied by the entities (ADR 0073 point 5). bng_l2tp_input.c, nodes `bng-l2tp-input4` and `bng-l2tp-input6`: a T=1 packet is redirected when its tunnel id finds a tunnel or by the first SCCRQ rule, and dropped and counted otherwise; an LNS session's PPP that is not data or an offloaded echo is punted as `PROTOCOL_PPP` (ADR 0080 points 1 and 5). `PUNT_PROTOCOL_L2TP` is refused on a core interface and on a circuit by the driver and the mock, and the tree cannot ask for it: L2TP is no identity of `punt-protocol`, so the schema refuses it at commit and no verifier is written (ADR 0087 point 8) | `TestACoreInterfaceThatListsL2tpIsRefused` (internal/cp/access, the schema's refusal), `TestL2tpArrivalResolvesTheHandleToTheEntityId` (internal/dataplane/vpp); tests/46-l2tp-lns "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-TR-8 | `lcp_echo_offload` on `L2tpSession` requests the offload for an LNS session (ADR 0073 point 2); the confirm is the `ACCESS_TECHNOLOGY_L2TP_LNS` technology, which a UP advertises only when its dataplane offloads the echo of a terminated session (ADR 0087 point 12), and `entity.go` holds an LNS tunnel group to it on every member (reading 12) | `TestAnLnsTunnelGroupIsRefusedOnAMemberWithoutTheEchoOffload`, `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestCapabilitiesAdvertiseL2tpFromThePlugin` and `TestL2tpSessionIsOneUpsert` (internal/dataplane/vpp); tests/46-l2tp-lns "The Offloaded Echo Is Answered And Its Failure Ends The Session" |
| L2TP-TR-9 | the pppoe frontend's `HandedOff` (LAC): the echo offload stays off and the link is released (ADR 0077 point 3); a bridged session has no offloaded echo and none of its frames is punted (ADR 0079 point 5) | `TestAHandedOffSessionHasTheEchoOffloadOff`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-TR-10, L2TP-TR-11 | the contract: `PROTOCOL_L2TP`, the payload at the L2TP header both ways (ADR 0073 point 6). `internal/cp/l2tp` `component.go` dispatches arrivals to tunnels and `channel.go` holds Ns and Nr, none on a UP (ADR 0070 point 8). bng_l2tp_input.c punts to `bng-punt-shm-tx`; bng_l2tp_cp.c, node `bng-l2tp-cp-encap`, sends a `CpFrame` (ADR 0080 points 5 and 6). LNS for L2TP-TR-10, LAC for L2TP-TR-11 | `TestAControlArrivalIsDispatchedToItsTunnel`, `TestL2tpArrivalResolvesTheHandleToTheEntityId`; tests/46-l2tp-lns "A Tunnel And A Session Come Up From The Minimal AVP Set"; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways"; tests/48-l2tp-switchover "The LAC Group Switches Over With bngblaster's Tunnel Established" (the LAC) and "The LNS Group Switches Over With xl2tpd's Call Up" (the LNS) |
| L2TP-TR-12 | `L2tpTransport` on the tunnel group's circuit (LNS): `network_instance`, `local_address`, `peers`, `setup_rate`, `setup_burst`. bng_l2tp_input.c redirects a tunnel id zero message whose destination is the circuit's local address and whose source is within its peers, by the id, the destination and the source, never the message type (ADR 0080 point 1, readings 2 and 3); `component.go` matches it by the circuit, the peer's address and port and the Assigned Tunnel ID | `TestATunnelIdZeroArrivalIsMatchedByPeerAndAssignedTunnelId`, `TestAPeersSecondTunnelAndFurtherSessionsAreAccepted`, `TestATunnelGroupsCircuitIsPlacedOnEveryMemberOfItsGroup` (internal/cp/access), `TestL2tpArrivalResolvesTheHandleToTheEntityId` and `TestL2tpCircuitIsOneUpsert` (internal/dataplane/vpp); tests/46-l2tp-lns "An SCCRQ From Outside The Tunnel Group's Peers Is Dropped And Counted" |
| L2TP-TR-13 | `L2tpArrival` on `CircuitRef.arrival`: the tunnel's and the session's entity ids, and the peer's address and port for a tunnel id zero message (ADR 0073 point 4). The driver's `l2tp.go` resolves the descriptor's handle to the entity id and drops and counts what it cannot resolve (ADR 0080 point 5) | `TestL2tpArrivalResolvesTheHandleToTheEntityId`, `TestL2tpUnresolvedHandleIsDroppedAndCounted` |
| L2TP-TR-14 | `CpFrame.target` gains `tunnel_entity` and `session_entity` (ADR 0073 point 6); `Pipeline.InjectEntity` sends through the serving member of the group (ADR 0071 point 6); `bng-punt-egress` hands the frame to `bng-l2tp-cp-encap`, which builds the outer headers (ADR 0080 point 6) | `TestInjectEntityGoesThroughTheGroupsServingMember` (internal/cp/pipeline), `TestInjectAddressesL2tpEntitiesByHandle` (internal/dataplane/vpp), `TestAFailedInjectIsCountedAndRetransmitted`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-TR-15 | the pipeline's `handoff.go` `Established` (LAC): the session's entity is applied again with its handoff member, a change in place (ADR 0071 point 4); `bng-pppoe-input` then sends every PPP frame of the session to `bng-l2tp-bridge-encap` and only the PADT returns to the CP (ADR 0079 point 5, ADR 0077 point 3) | `TestEstablishedAppliesTheEntityAgainWithItsMember`, `TestL2tpBridgeMemberIsAChangeInPlace`; tests/45-l2tp-lac "A Session Through The Tunnel Forwards Both Ways" |
| L2TP-TR-17 | open: vbng #547, nothing in the contract signals a priority for any punt protocol and the gap is the whole punt path's (ADR 0080 point 9, reading 16) | - |
| L2TP-TR-18 | bng_l2tp_input.c, the control filter: a redirected packet is charged to its tunnel's bucket, or its tunnel group's for a first SCCRQ, on the control owner, then to bng_punt's aggregate (ADR 0080 points 2 and 4). The rates are `control_rate` and `control_burst` on `L2tpTunnel` and `setup_rate` and `setup_burst` on `L2tpTransport`, from the leaves of the same names, no default (points 3 and 8) | `TestAControlRateGoesWithItsBurst`, `TestATunnelGroupHoldsWhatAdr0075Point12Lists` (the setup pair), `TestATunnelIsRefusedByNameOnAMemberWithoutTheCapability` and `TestAnLnsTunnelGroupIsRefusedOnAMemberWithoutTheEchoOffload` (a control rate on a member without the bit, each role), `TestL2tpTunnelIsOneUpsert` and `TestL2tpCircuitIsOneUpsert` (internal/dataplane/vpp, the rate and the burst on the add); tests/46-l2tp-lns "A Control Flood From One Peer Spends Its Own Bucket" |
| L2TP-TR-19 | `internal/cp/ppp` `lcp.go`, the echo handling of the engine, run for an LNS session by the `Link` that `lns.go` holds (ADR 0072 point 1, ADR 0071 point 2); a LAC runs no PPP after the handoff (ADR 0077 point 3) | `TestEchoRequestIsAnsweredInOpenedOnly`; tests/46-l2tp-lns "IPCP And IPv6CP Complete Against pppd" |
| L2TP-TR-20 | bng_l2tp_input.c (decap, the PPP receive rule), bng_l2tp_encap.c (`bng-l2tp-encap4`, `bng-l2tp-encap6`), bng_l2tp_bridge.c (`bng-l2tp-bridge-encap`) and bng_pppoe's `bng-pppoe-bridge-encap`: the UP parses and builds the outer headers and the data header (ADR 0079 points 1, 4, 5 and 8) | perf l2tp-baseline: LNS decap, LNS encap, the bridge upstream, the bridge downstream; perf l2tp-baseline byte check: the outer IPv4, UDP and L2TP data header of an encapsulated packet; tests/45-l2tp-lac "Each Data Header Shape From The LNS Is Decapsulated"; tests/46-l2tp-lns "Both PPP Framing Forms Are Received" |
| L2TP-TR-21, L2TP-TR-22 | bng_l2tp_echo.c: the offloaded LCP echo of an LNS session, per session by `lcp_echo_offload` on its `L2tpSession`, with the Priority bit set (ADR 0079 point 3, reading 15); a bridged session has none (L2TP-TR-9) | `TestL2tpSessionEntityCarriesTheEchoOffload`, `TestL2tpSessionIsOneUpsert`, `TestL2tpEchoGateFollowsTheGroup` and `TestL2tpKeepaliveBecomesASessionEvent` (internal/dataplane/vpp); tests/46-l2tp-lns "The Offloaded Echo Is Answered And Its Failure Ends The Session" |
| L2TP-TR-23 | bng_l2tp_echo.c gates the offloaded echo of an LNS session by the session's group, as bng_pppoe's (ADR 0079 point 13); the driver's `l2tp.go` drops and counts a redirected packet whose entity's group is backup on this member (ADR 0080 point 7) | `TestL2tpArrivalOfABackupGroupIsDroppedAndCounted`; tests/48-l2tp-switchover "xl2tpd's Call Is Served By The Active Member With Both Holding It" and "The LNS Group Switches Over With xl2tpd's Call Up" |
| L2TP-TR-24 | the pipeline's `handoff.go` `HandOff` (LAC): Commit installs the PppoeSession with no addressing, no NAT and no handoff member before the provider's `Open` is called (ADR 0071 point 4) | `TestHandOffCommitsWithNoAddressingNoNatAndNoMember`, `TestHandOffInstallsTheSessionBeforeTheProviderOpens` |
| L2TP-U6-1, L2TP-U6-2, L2TP-U6-7, L2TP-U6-8 | bng_l2tp_encap.c (`bng-l2tp-encap6`), bng_l2tp_bridge.c and bng_l2tp_cp.c: over IPv6 the UDP checksum is always computed, data and control, a zero result sent as 0xFFFF, handed to the NIC where the interface offloads it; `data-checksum` acts on IPv4 tunnels only (ADR 0079 point 9) | perf l2tp6-baseline: LNS encap and the bridge upstream with the IPv6 checksum; perf l2tp6-baseline byte check: the UDP checksum of an encapsulated packet verifies over the pseudo-header and is never zero; tests/48-l2tp-switchover "The IPv6 Underlay Carries A Computed UDP Checksum" (between our own two ends; no other implementation on the rig speaks L2TP over IPv6) |
| L2TP-U6-3, L2TP-U6-4 | bng_l2tp_input.c, node `bng-l2tp-input6`: a received zero UDP checksum is dropped and counted in the node, because `ip6-local` lets it through (ADR 0079 point 9) | perf l2tp6-baseline byte check: a packet with a zero UDP checksum is dropped and the node's counter moves |
| L2TP-U6-5, L2TP-U6-6 | n/a: the mode is not offered (ADR 0079 point 9) | - |
| L2TP-U6-9 | n/a: binds a protocol that enables the mode; the mode is not offered (ADR 0079 point 9) | - |
| L2TP-U6-10, L2TP-U6-11 | bng_l2tp_encap.c: an outer IPv6 packet above the path's MTU is fragmented by us as its source through `ip6-frag` and counted; fragments addressed to us are reassembled by VPP's local reassembly before `bng-l2tp-input6` sees them (ADR 0079 point 11) | perf l2tp6-baseline byte check: an oversize packet leaves as fragments with a Fragment header and the counter moves |
| L2TP-U6-12, L2TP-U6-13, L2TP-U6-14 | bng_l2tp_encap.c and bng_l2tp_bridge.c: the outer flow label is computed once at session add from the tunnel's and the session's ids and written on every data packet of the session, with no inner parse and no state; bng_l2tp_cp.c writes a label computed from the tunnel's ids on control (ADR 0079 point 10) | perf l2tp6-baseline byte check: the flow label is one value on every data packet of a session and differs between two sessions |

### IPv6 inside an LNS session (the V6 group, vbng #593)

Thirteen ids beyond the 394 above. Every test and case named is
vbng #593's to write.

| Id | Where | Evidence |
| --- | --- | --- |
| L2TP-V6-1 | bng_srg_nd.c, node `bng-srg-l2tp-rs`: the 6.1.1 checks the ND node applies | perf l2tp-baseline byte checks: a solicitation with hop limit 254, with a bad checksum, with a zero-length option and from the unspecified address with a link-layer option is dropped and counted |
| L2TP-V6-2, L2TP-V6-3, L2TP-V6-5 | bng_l2tp_input.c (the `rs` exit), bng_srg_nd.c and bng_srg_ra.c (the reply scheduled on the session's RA state) | tests/46 "A Router Solicitation Inside The Session Is Answered Within Half A Second With Every Option"; perf l2tp-baseline byte check of the solicited frame |
| L2TP-V6-4 | bng_srg_ra.c: the floor on the session's own state; bng_srg_nd.c: the intake limit per session | tests/46 "A Flood Of Solicitations Gets One Advertisement In Three Seconds And The Rest Are Counted", "One Session's Flood Does Not Delay Another Session's Answer" |
| L2TP-V6-6 | bng_l2tp_input.c: the unspecified source branch takes the `rs` exit too | tests/46 "A Solicitation From The Unspecified Address Is Answered" |
| L2TP-V6-7 | bng_srg_ra.c `ra_send_l2tp`: no link-layer option; a received one is not read | perf l2tp-baseline byte check of the solicited frame; a solicitation carrying the option is answered |
| L2TP-V6-8 | bng_srg_ra.c: `ra_may_send` on the session's group | perf l2tp-baseline byte check: no answer while the group is backup, the drop counted; tests/48 "A Solicitation After A Switchover Is Answered By The New Active Member" (vbng #564) |
| L2TP-V6-9 | `internal/cp/l2tp` `lns.go` `linkRA` | `TestTheLinksRaSetsMWithAnAddressSourceAndOAlways`; tests/46 "The Link's RA Sets M And O For A Session With An Address Pool" |
| L2TP-V6-10, L2TP-V6-13 | `lns.go` `IPv6`: the source must be the peer's link-local, the binding is the session's, the reply is injected at the session entity to that source | `TestInBandDhcpv6IsServedOnTheSessionsBinding`, `TestADhcpv6SourceThatIsNotThePeersLinkLocalIsDropped`; tests/46 "dhcp6c Is Given An Address And A Delegated Prefix Inside The Session" |
| L2TP-V6-11, L2TP-V6-12 | `lns.go` `IPv6`: no MAC is stamped, the evidence holds the DUID and the IAIDs; the engine compares nothing else | `TestAClientWithADuidThatHoldsNoLinkLayerAddressIsServed`, `TestANewDuidOnTheSessionTakesTheBindingOver`; tests/46 "The Binding Survives A CP Restart And A Renew Is Answered" |

### One tunnel on every worker (the SPREAD group, osvbng #882, ADR 0131)

The ledger is research/l2tp-one-tunnel-every-worker.md's.

| Id | Where | Test |
|---|---|---|
| L2TP-SPREAD-1, 2 | `internal/cp/l2tp/call.go`, `idAllocator`: `newIDAllocator` for tunnel ids below 0x1000, `newSessionIDAllocator` for a bucket in the top four bits, the least used first | TestSessionIdsCarryABucketGivenEvenly, TestAllocatedIdsAreRandomNonZeroAndQuarantined |
| L2TP-SPREAD-1, the limits | `internal/cp/l2tp/delivery.go`, `renderTunnelProfile`: a limit unset or above the ids there are is that many | TestUnsetLimitsAreTheProtocols, TestTunnelProfileDefaultsAreTheSpecs |
| L2TP-SPREAD-3, 4 | osvbng-vpp `bng_l2tp.h` (the affinity statement, `slot_thread`), `bng_l2tp_spread.c`, `bng_l2tp_input.c` | tests/67-load-steady One Tunnel's Calls Reach Every Worker With The Box As LNS |
| L2TP-SPREAD-5 to 9, the cards | osvbng-vpp patch 0021: `dpdk_l2tp_spread_tables` (ConnectX), `dpdk_l2tp_spread_raw` and `_raw_two_tags` (i40e), `dpdk_l2tp_spread_call` and `_offset` (82599) | tests/82-card-spread Frames Of Every Kind Arrive On Every Worker, the kinds L2TP to the box |
| L2TP-SPREAD-5, no card | osvbng-vpp patch 0022, `ap_program`; `internal/dataplane/vpp/adopt.go`, `hostRxQueues` | TestAHostPortHasAReceiveQueueAWorker |
| L2TP-SPREAD-5, the port 1701 | `internal/kernelnet/tunnelport.go`, `RegisterL2TPPort`; `tunneloffload.go`, `TunnelPortOffloadOff`; `internal/dataplane/vpp/l2tp.go`, `cardsReadL2TP` | TestRegisterL2TPPortMakesAVxlanDeviceOnPort1701AndBringsItUp, TestTunnelPortOffloadOffClearsThatFeatureAlone, TestTheCardsAreGivenL2tpsPortOnceWhereAPortIsAConnectX |
| L2TP-SPREAD-10 | unchanged: the ports are a tunnel's for its life | TestL2tpPeerPortChangesInPlace |
| L2TP-SPREAD-11 | `internal/cp/l2tp/channel.go`, `held` and `ready`; `tunnel.go`, `datagram` | TestAMessageAheadWaitsForItsTurn |

## The implementation issues

Filed in order on 2026-12-03, each after the one before it. A row
closes with the last issue that completes its evidence, so a row
with a Go test from issue 7 and a case in tests/48 is in issue 11's
list. The 71 rows that are n/a, deferred, a recorded gap or set
aside close with no issue; L2TP-TR-17 stays open with vbng #547.

| Order | Issue | What | Ledger ids it closes |
| --- | --- | --- | --- |
| 1 | vbng #554 | The PPP engine moves to `internal/cp/ppp`, no behaviour change (ADR 0072) | none |
| 2 | vbng #555 | Contract v0.15 in one PR (ADR 0073 with 0078 and 0080) | none |
| 3 | vbng #556 | The resilience group's local address: osvbng-access, the Srg, bng_srg, the host route (ADR 0069) | none by itself |
| 4 | vbng #557 | The pipeline's handoff, the tunnel set on `AuthResult`, the entity-addressed inject (ADR 0071) | L2TP-RAD-5, L2TP-TR-24 |
| 5 | vbng #558 | bng_l2tp, the bridge in bng_pppoe, bng_punt without its L2TP node, the perf scenarios (osvbng-vpp; ADR 0079, 0080) | L2TP-108, L2TP-113, L2TP-187, L2TP-SEC-6, L2TP-U6-3, L2TP-U6-4, L2TP-U6-10 to L2TP-U6-14 |
| 6 | vbng #559 | The driver's L2TP path | L2TP-TR-13 |
| 7 | vbng #560 | The l2tp component and the LAC, osvbng-l2tp, the journal record, tests/45-l2tp-lac | L2TP-1 to L2TP-5, L2TP-7, L2TP-9, L2TP-10, L2TP-15 to L2TP-47, L2TP-50 to L2TP-54, L2TP-56, L2TP-57, L2TP-60, L2TP-61, L2TP-65, L2TP-68, L2TP-72, L2TP-74, L2TP-81, L2TP-93 to L2TP-95, L2TP-104 to L2TP-107, L2TP-111, L2TP-112, L2TP-115, L2TP-117 to L2TP-133, L2TP-137, L2TP-139, L2TP-147, L2TP-148, L2TP-150 to L2TP-155, L2TP-159 to L2TP-161, L2TP-164, L2TP-165, L2TP-170 to L2TP-173, L2TP-182, L2TP-184, L2TP-191, L2TP-193, L2TP-194, L2TP-RAD-15, L2TP-RAD-16, L2TP-RAD-34, L2TP-RAD-39 to L2TP-RAD-41, L2TP-RAD-44, L2TP-RAD-45, L2TP-RAD-47, L2TP-SEC-7, L2TP-V3-1 to L2TP-V3-3, L2TP-TR-4, L2TP-TR-6, L2TP-TR-9, L2TP-TR-14, L2TP-TR-15. Done with the issue: these 124. Moved to the issue that builds the rest (ADR 0084 point 14): L2TP-149 (#563), L2TP-RAD-9, 13, 14, 20, 21 and 31 (#562), L2TP-RAD-48 and L2TP-TR-8 (#561) |
| 8 | vbng #561 | The LNS, tests/46-l2tp-lns | L2TP-6, L2TP-8, L2TP-11 to L2TP-14, L2TP-58, L2TP-59, L2TP-62, L2TP-63, L2TP-66, L2TP-67, L2TP-76 to L2TP-80, L2TP-83, L2TP-87, L2TP-88, L2TP-96 to L2TP-99, L2TP-101, L2TP-103, L2TP-109, L2TP-110, L2TP-114, L2TP-116, L2TP-134 to L2TP-136, L2TP-141 to L2TP-143, L2TP-156, L2TP-158, L2TP-163, L2TP-166, L2TP-168, L2TP-169, L2TP-174 to L2TP-177, L2TP-188, L2TP-189, L2TP-RAD-35, L2TP-RAD-43, L2TP-RAD-46, L2TP-RAD-48, L2TP-SEC-2, L2TP-SEC-4, L2TP-V3-4, L2TP-TR-1 to L2TP-TR-3, L2TP-TR-5, L2TP-TR-7, L2TP-TR-8, L2TP-TR-12, L2TP-TR-16, L2TP-TR-18 to L2TP-TR-22. Done with the issue (ADR 0087): these 68, L2TP-RAD-48 and L2TP-TR-8 with the LNS's half |
| 9 | vbng #562 | The RADIUS tunnel attributes, tests/47-l2tp-radius (ADR 0074) | L2TP-55, L2TP-69, L2TP-82, L2TP-100, L2TP-157, L2TP-162, L2TP-RAD-1 to L2TP-RAD-4, L2TP-RAD-6 to L2TP-RAD-14, L2TP-RAD-17 to L2TP-RAD-22, L2TP-RAD-26, L2TP-RAD-27, L2TP-RAD-29, L2TP-RAD-31, L2TP-RAD-32, L2TP-RAD-38, L2TP-RAD-51. Done with the issue: these 32 (ADR 0074's amendment of 2026-12-06) |
| 10 | vbng #563 | The extension set: rfc5515, rfc3145, rfc3437, rfc3308 | L2TP-149, L2TP-DC-1 to L2TP-DC-14, L2TP-LCP-1, L2TP-LCP-3 to L2TP-LCP-6, L2TP-LCP-8, L2TP-DS-1, L2TP-DS-2, L2TP-DS-4, L2TP-DS-6, L2TP-DS-7, L2TP-DS-10, L2TP-DS-12, L2TP-DS-14, L2TP-DS-15, L2TP-AL-1 to L2TP-AL-3, L2TP-AL-5 to L2TP-AL-11, L2TP-AL-13 to L2TP-AL-25 |
| 11 | vbng #564 | tests/48-l2tp-switchover: the switchover, the takeover, our LAC against our LNS | L2TP-84 to L2TP-86, L2TP-89 to L2TP-92, L2TP-138, L2TP-140, L2TP-183, L2TP-185, L2TP-186, L2TP-190, L2TP-192, L2TP-RAD-42, L2TP-TR-10, L2TP-TR-11, L2TP-TR-23, L2TP-U6-1, L2TP-U6-2, L2TP-U6-7, L2TP-U6-8, and L2TP-V6-8 from vbng #593. Done with the issue: these 23. Moved to vbng #563, which builds the AVPs they are proven with (Brandon, 2026-12-06): L2TP-LCP-2, L2TP-LCP-7, L2TP-LCP-9 to L2TP-LCP-11, L2TP-DS-3, L2TP-DS-5, L2TP-DS-9, L2TP-DS-11, L2TP-DS-13 |

## Open until the implementation issues

- What vbng #554 to #561 built is as their "As built" lists say.
  Every package, file, node, message, leaf and test named above for
  vbng #562 to #564 is still the name it will have. An
  implementation issue that finds a better split says so in its PR
  and changes this document in the same session, as
  design/cgnat.md's "As built" sections do.
- The rfc2868 FQDN form of an endpoint is named in the "As built
  (vbng #560)" lists with the ADR that holds it. Two overlapping
  peer prefixes are refused at commit and no `core-punt-l2tp`
  verifier is written (ADR 0087 points 8 and 11), so neither is
  open.
- A Router Solicitation and DHCPv6 inside an LNS session are osvbng
  #593 (ADR 0087 points 22 to 27), designed in "IPv6 inside an LNS
  session". Until it lands an LNS session's IPv6 is SLAAC from the
  RA the UP sends by itself, and a session with no SLAAC prefix
  source has its IPv6 half refused.
- Several tunnel groups at one local address, told apart by their
  peers, are vbng #594 (ADR 0087 point 18). Until it lands the
  verifier refuses the second one.
- A terminated session's inner packet enters on a core interface, so
  a service enabled per access interface has nothing to be enabled
  on for an LNS subscriber ("bng_l2tp", "Open after it"). vbng #561
  did not decide it; the research issue is vbng #595.
- The budget's figures are set from bng_pppoe's rows and from what
  each row is made of, before any bng_l2tp code exists. A figure
  that the first measurement shows was set wrong is amended here
  with the measured table and the reason, never quietly.
- Whether VPP hands the UDP checksum to every qualified interface
  the same way was not read per NIC; the "handed to the interface"
  row is measured on the hardware hosts at the tag.
- tests/48's own LAC to own LNS cases needed the two groups on
  opposite members. Found by vbng #564 on the rig: one lab of two UPs
  cannot hold it, since a member of both groups owns both addresses,
  and the suite runs four UPs with the groups on disjoint members
  (tests/48's as built).
- tests/46's kernel path needs `l2tp_core`, `l2tp_netlink` and
  `l2tp_ppp`, which the suite's setup loads on the dev box, the
  nightly's runner; a host without them runs the userspace cases
  and fails the kernel one by name. A run of tests/46 from nothing
  on the merged images is the nightly's to make.
