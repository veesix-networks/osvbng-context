# ADR 0084 - The l2tp component and the LAC as built, fourteen decisions: the sender on a held tunnel's punt, a failed journal write ends the tunnel, one last-resort try when every LNS is dead, the tunnel limit per LNS address, Lost Service for a handoff that failed, a Terminate-Request ahead of the PADT when the far end ends an established session

- Status: Accepted (2026-12-05, Brandon: fourteen questions of the
  session for vbng #560, through the question tool, every
  recommendation taken; points 13 and 14 after the design memory
  found L2TP-RAD-39's second half unmet and nine rows only partly
  built)
- Date: 2026-12-05
- Deciders: Brandon
- Issue: vbng #560
- Research: research/l2tp.md; design/l2tp.md, the "As built (osvbng
  #560)" lists
- Amends: ADR 0070 point 5 (a resumed tunnel runs under the profile
  the tree holds now, and holds its secret only when the configured
  sets give one back); ADR 0073 point 4 and ADR 0080 point 5 (the
  arrival and the punt descriptor of a held tunnel's control message
  carry the sender's address and port, not the handle alone); ADR
  0071 point 5 and ADR 0077 point 3 (a far end that ended an
  established session is answered toward the client with one LCP
  Terminate-Request ahead of the PADT, not the PADT alone). Reads,
  without changing their text: ADR 0070 points 2 and 4, ADR 0075
  points 6, 11, 12 and 13, ADR 0076 points 4, 6 and 7, ADR 0077
  points 2 and 5, ADR 0078 point 7, ADR 0079 point 14
- Ledger: L2TP-38 to L2TP-40, L2TP-115, L2TP-128, L2TP-184,
  L2TP-SEC-7, L2TP-RAD-39, L2TP-RAD-40

## Context

vbng #560 built the l2tp component and the LAC from design/l2tp.md
and ran tests/45-l2tp-lac against bngblaster. The build met twelve
places where the ADRs and the design gave no rule, gave one that
could be read two ways, or gave one that could not be built. Each
was built the way that loses no subscriber silently and invents the
least, and each was then put to Brandon with its facts. Writing the
design memory then found two more, points 13 and 14.

The goodbye of an established session. rfc2809 4.1.2.2
(L2TP-RAD-39): "if the control connection is terminated at any
future time, the NAS MUST send an LCP-Terminate and disconnect the
user". ADR 0071 point 5 has the frontend's Ending send "the PADT"
for a far end that ended, and ADR 0077 point 3 says that after the
handoff the LAC "runs no PPP for the session" and "Only the PADT
returns to the CP". Built so, an established session whose call or
tunnel ended got a PADT and no Terminate-Request, and no reading of
design/l2tp.md set the MUST aside as readings 17 to 19 do for its
neighbours.

The partial rows. Nine ids of vbng #560's list bind more than the
issue built: the design's mapping had named for each a test of a
file a later issue owns. The ledger's status has no "done for the
LAC".

The oracle. bngblaster's PPPoE client binds to its own LNS session
only when the PAP Ack or CHAP Success it receives carries the reply
message its LNS writes, and its LNS writes that only in answer to an
authentication packet that came through the tunnel (bbl_access.c).
ADR 0077 point 2 has the LAC send the held reply itself, as v0 did,
so no such packet crosses the tunnel. Unbound, bngblaster sends no
session traffic through the tunnel and refuses
`l2tp-session-terminate`, the command that sends a CDN with chosen
codes.

The peer's port. rfc2661 8.1 lets an LNS answer from a port of its
choosing, and L2TP-184 and L2TP-SEC-7 have the initiator accept it.
ADR 0073 point 4 gave the arrival of a held tunnel "the tunnel's
entity id" and kept "the peer's address and port" for a first SCCRQ;
ADR 0080 point 5 gave the descriptor "the plugin's handle of the
tunnel, or of the circuit with the peer's address and port for a
first SCCRQ". Built so, the CP was never told where an SCCRP came
from, `peer_port` stayed zero and the UP sent to 1701 for ever.

The restore. ADR 0070 point 1 keeps no secret in the tunnel record
and the record holds the tunnel profile's name, not its leaves. ADR
0070 point 5 says an established tunnel "resumes from its record",
and design/l2tp.md said a tunnel "runs under the leaves it was
opened with". Neither can hold across a takeover without journaling
a secret or a copy of the profile.

The rest are rules nobody had written: what ends a handoff that
never completed, what a failed journal write does to a tunnel, how
often an all-dead set is tried, what "per peer" counts, which PHBs
are standard, what a tunnel group without an instance means, and
what a Result Code of 0 reads as.

## Decision

**The fourteen are decided as below, and the code of vbng #560,
with vbng-vpp #53 for point 9, is what they describe.**

1. **The lab's CDN case runs on the CDN bngblaster sends itself, and
   ADR 0077 point 2 stands.** The LAC keeps sending the held reply.
   tests/45-l2tp-lac "An LNS CDN Ends The PPPoE Session With A PADT
   And A Stop Carrying The Cause" stops a session at bngblaster: the
   client's Terminate-Request is bridged to the LNS, which answers
   with a CDN, Result Code 0, and the case proves the PADT, the
   cause, the acknowledgement and that no CDN answers a CDN. A CDN
   with chosen codes and the rfc3145 cause are proven by Go tests
   against the RFC's text. The limit is the oracle's and is recorded
   in design/l2tp.md "The lab": session traffic through the tunnel
   is proven on the PPP frames the bridge carries and on the
   plugin's counters, not on bngblaster's verified flows.
2. **A handoff that fails, and a handed-off session a restore must
   end, end with Lost Service.** design/l2tp.md had a set exhausted
   "`Ended` with the cause" and named none. LOST_SERVICE is what the
   pppoe frontend already uses for a session it could not install
   after an accepted credential: the credentials were not wrong
   (L2TP-RAD-39) and the subscriber did not ask. The same cause ends
   a session whose `Established` was refused, whose install failed
   inside `HandOff`, and one a restore finds with no l2tp evidence
   or with a tunnel that did not resume.
3. **When every LNS of a set is dead, one is tried, once.** ADR 0076
   point 7: "the one whose dead time ends soonest is tried". A
   session takes that one candidate as its last resort; when it
   fails too the set is exhausted and the session ends by point 2.
   The session does not walk the dead list a second time.
4. **A journal write that fails ends the tunnel at once.** ADR 0070
   point 2 orders every write before its send and says nothing of a
   write that fails. The tunnel sends nothing it could not record,
   ends with nothing sent, deletes its entity and its record, and
   every session on it ends with Lost Service; a call still in its
   exchange is a failed candidate with no dead time. A retry was the
   alternative: it holds a tunnel whose record and wire state may
   already differ.
5. **A resumed tunnel reads its profile by name and takes its secret
   from the configured sets when they agree.** This amends ADR 0070
   point 5. The profile of a resumed tunnel is the tunnel profile
   the running tree holds under the name in the record, so a leaf
   changed before a takeover applies after it; a record whose
   profile is gone is removed with its entity and its sessions end.
   The secret is rebuilt when every configured set entry that would
   open this tunnel (the LNS address, the client name, the
   assignment id) names the same one. Otherwise the tunnel resumes
   with no secret: it sends no proxy authentication AVP for a new
   session, since it could not hide one. A tunnel whose secret came
   from a RADIUS Tunnel-Password is in that case until vbng #562
   keeps what names it; that limit is vbng #562's to close.
6. **The tunnel limit per peer counts the tunnels to one LNS address
   in one network instance.** ADR 0076 point 4: "up to the profile's
   tunnel limit per peer". The count is every tunnel this CP holds
   to that address in that instance, whatever its key and its
   resilience group, which is the peer as ADR 0076 point 6 names one
   for the dead time.
7. **The standard PHBs are the class selectors, the twelve AF
   codepoints and EF.** ADR 0078 point 7: each DSCP leaf "names a
   standard PHB by its recommended codepoint". The verifier accepts
   CS0 to CS7, AF11 to AF43 and EF, the PHBs whose texts the corpus
   holds (rfc2474, rfc2597, rfc3246, listed in rfc4594). VOICE-ADMIT
   (rfc5865) and LE (rfc8622) are refused until vbng #563 fetches
   the two RFCs and adds them; no codepoint is accepted from memory
   (rule 3).
8. **A tunnel group with no handover network instance is refused.**
   ADR 0075 point 12 requires "a local address in the handover's
   instance" and does not say what an unset instance is. It is not
   read as the default instance: the verifier refuses the circuit by
   name.
9. **A held tunnel's control punt carries its sender, and the fix
   lands with vbng #560.** This amends ADR 0073 point 4 and ADR 0080
   point 5. `L2tpArrival` for a control message of a held tunnel is
   the tunnel's entity id with `peer_address` and `peer_port`, as a
   tunnel id zero arrival has them; a session's PPP frame still
   carries none. bng_l2tp writes the sender in front of the message
   for a tunnel's punt as it did for a circuit's (vbng-vpp #53), the
   punt's shared memory protocol is version 4, and the driver
   refuses a plugin of another version. The tunnel learns the port
   from the SCCRP and the L2tpTunnel changes in place.
10. **A received CDN with Result Code 0 reads Lost Service.**
    rfc2661 4.4.2 reserves 0 and bngblaster sends it. The design's
    rule already says 1 and 7 are LOST_CARRIER, 3 is ADMIN_RESET and
    "every other code" is LOST_SERVICE; 0 is one of the others and
    the CDN is not treated as malformed.
11. **Eight readings stand as built.**
    (a) A dead peer that answers a last-resort try stays on the dead
    list until its dead time runs out (ADR 0076 points 6 and 7 name
    no early removal).
    (b) A PAP session on a tunnel that has a secret and a profile
    with `avp-hiding` NONE gets no proxy authentication AVP unless
    `proxy-authentication-cleartext` is true: ADR 0077 point 5
    speaks of a tunnel with no secret, and here the password would
    be in clear all the same.
    (c) The Hello timer is reset by any well formed control datagram
    from the peer, a ZLB and a duplicate included (ADR 0070 point 4,
    "no control message received").
    (d) The retention after any StopCCN is counted with
    `max-retransmissions`, not the not-established count, so a
    StopCCN we sent is retransmitted for as long as the state is
    kept (L2TP-128).
    (e) An Assigned Tunnel ID of 0 in an SCCRP is a value out of
    range: a StopCCN, result 2 and error 3 (row S13).
    (f) A received WEN is counted as the drop reason `wen-received`,
    the tree having no counter leaf for it.
    (g) The entity of a handed-off session keeps its policers, its
    downstream scheduler and its stats push and drops the clamp and
    every other service (ADR 0079 point 14).
    (h) A PAP request repeated while the reply is held is ignored,
    and the Ack sent at the handoff carries the Identifier of the
    first request (ADR 0077 point 2).
12. **The core asks a provider for a circuit's sets, the LOCAL
    user's set rides the aaa component, and the module's
    enumerations stand.** ADR 0075 point 11's precedence is built
    with no protocol in the core: a handoff provider may implement
    `CircuitTunnels`, and the pipeline asks it only when the answer
    named no set. A LOCAL user's set (ADR 0075 point 6) is handed to
    the aaa component's LOCAL identity by a function the l2tp
    component supplies, since only that identity knows it answered:
    a seam keyed by username in the core would hand a RADIUS user
    the set of a LOCAL user of the same name. The enumerations ADR
    0075 point 13 left as "enumeration" are: role LAC and LNS;
    tunnel state IDLE, WAIT_CTL_REPLY, WAIT_CTL_CONN and
    ESTABLISHED; dead peer reason RETRANSMISSION_EXHAUSTED,
    STOPPED_DURING_ESTABLISHMENT and AUTHENTICATION_FAILED; the
    subscriber's `proxy-lcp` and `proxy-authentication` SENT,
    NOT_SENT, ADOPTED and RENEGOTIATED.
13. **When the far end ends an established session, the LAC sends
    one LCP Terminate-Request straight ahead of the PADT.** This
    amends ADR 0071 point 5 and ADR 0077 point 3. A handed-off
    session that was established at the far end and ends for any
    reason but the client's own PADT (a CDN, a StopCCN, a tunnel
    cleared or exhausted, an administrative end) is told goodbye
    with one Terminate-Request and then the PADT, which is rfc2809
    4.1.2.2's "MUST send an LCP-Terminate and disconnect the user".
    The Terminate-Request is sent once and its Ack is not waited
    for: the LCP was the far end's, so an Ack would be bridged to a
    call that is gone. ADR 0077 point 3 stands for what returns to
    the CP, which is still the PADT alone; what it no longer says is
    that the LAC sends no PPP frame of its own after the handoff.
    ADR 0071 point 5's "whose frontend Ending sends the PADT" reads
    "sends one Terminate-Request and the PADT". A client's own PADT
    is answered with nothing, as before (rfc2516 5.5). L2TP-RAD-39
    is done with it.
14. **A row is done only with its whole requirement proven, and the
    nine partial rows move to the issues that build the rest.**
    L2TP-149 goes to vbng #563 (the Set-Link-Info an LNS sends);
    L2TP-RAD-9, 13, 14, 20, 21 and 31 to vbng #562 (the attribute
    decoder and the request and accounting sides); L2TP-RAD-48 and
    L2TP-TR-8 to vbng #561 (the LNS's half). Each stays `open` in
    research/l2tp.md with what vbng #560 proved in its evidence
    cell. No status is added to the ledger's four.

### The five questions

- A second access protocol: points 2 and 12 are the handoff's and
  name no protocol; `CircuitTunnels` is asked of every provider, by
  tunnel type. The seam test hands off under a type that is not
  L2TP's.
- A second transport: nothing here touches the underlay but point
  9, which is the L2TP arrival's own member of the oneof.
- A non-VPP UP: point 9 asks a UP to say where a tunnel's control
  message came from, which any UDP receiver knows. The version of
  the shared memory is the VPP driver's own.
- Hardcoded policy: points 3, 4 and 10 are rules with one sensible
  answer and no leaf. Point 7's list is the standards' and grows by
  reading them. Points 6 and 8 fix what an existing leaf means.
- Backup here, active elsewhere: the sender of point 9 is the
  peer's and means the same on every member. Points 4 and 5 are the
  CP's: a takeover resumes every established tunnel whose profile
  still exists, and what point 5 costs is one tunnel's proxy
  authentication for new sessions, never a session that was up.

## Consequences

- vbng #560's PR carries the osvbng-vpp pin of #53 and a driver that
  reads shm version 4; an agent and a plugin built apart refuse each
  other by name, as at every version step.
- tests/45-l2tp-lac proves no chosen CDN code and no rfc3145 cause.
  vbng #563, which reads the rfc3145 AVP, can prove on this oracle
  the one AVP bngblaster sends with its own CDN (code 3, Direction
  1) and no other.
- An operator who changes a tunnel profile and then loses the CP
  leader finds the change applied to tunnels that were up. Without a
  takeover a tunnel keeps the leaves it was opened with.
- A deployment whose only LNS is dead costs each new session one
  last-resort cycle before it is ended, and the LNS is tried again
  by the next session.
- A journal that cannot be written closes tunnels. That is the same
  stance as every other record written before its effect (ADR 0031
  point 2).
- The docs for `control-dscp` and `session-dscp` list the accepted
  PHBs, and VOICE-ADMIT and LE are refused until vbng #563.
- A client of an established handed-off session sees a
  Terminate-Request from the LAC it never negotiated LCP options
  against at the end, and then the PADT. The frontend counts it as
  `goodbye-terminate-requests`.
- vbng #561, #562 and #563 each close more rows than their lists
  first held, and vbng #560 closes 124 of its 133.

## Alternatives considered

The options put beside each recommendation, where a question had
more than one:

- **An xl2tpd and pppd LNS node in tests/45 for IP traffic (point
  1):** a second oracle in a suite whose AVP read-back is
  bngblaster's; tests/46 brings xl2tpd with the LNS.
- **Changing ADR 0077 point 2 so the LNS's reply reaches the client
  (point 1):** changes the product for an oracle's sake.
- **Retrying a failed journal write (point 4):** a tunnel whose
  record lags what it sent cannot be resumed after a takeover.
- **The default instance for a tunnel group that names none (point
  8):** a missing leaf becomes a tunnel group in a table nobody
  chose.
- **The peer's port fixed after vbng #560 (point 9):** the LAC would
  ship unable to reach an LNS that answers from another port, with
  L2TP-184 and L2TP-SEC-7 open.
- **The PADT alone, recorded as a reading (point 13):** sets a MUST
  of rfc2809 aside where one frame meets it.
