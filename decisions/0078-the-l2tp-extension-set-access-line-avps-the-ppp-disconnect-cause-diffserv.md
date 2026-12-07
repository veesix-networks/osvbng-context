# ADR 0078 - The L2TP extension set: access line AVPs (rfc5515), the PPP disconnect cause (rfc3145), diffserv (rfc3308)

- Status: Accepted (2026-12-01, Brandon: D9 of research/l2tp.md and
  Q19 to Q21 of the grilling for vbng #539, through the question
  tool, every recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0084 point 7 (point 7: the standard PHBs accepted
  are the class selectors, the twelve AF codepoints and EF;
  VOICE-ADMIT and LE join with vbng #563, which fetches their RFCs)
- Issue: vbng #539
- Research: research/l2tp.md, "AVPs we send" and the appendix on
  rfc3145, rfc3308 and rfc5515; research/specs/rfc/rfc3140.txt
  (fetched for this ADR)
- Amends: ADR 0073 (two fields join its revision)
- Ledger: L2TP-AL-1 to L2TP-AL-25, L2TP-DC-1 to L2TP-DC-14,
  L2TP-DS-1 to L2TP-DS-15

## Context

D9 put four extension RFCs in the first build. rfc3437 is with the
proxy decision (ADR 0077). The other three each need facts the tree
does not hold.

rfc5515 forwards what the access node reported about the line. The
pppoe frontend keeps the Agent-Circuit-Id and the Agent-Remote-Id
from the TR-101 vendor tag and drops every other sub-option at the
codec, the rates included. So the note's "the rates held" are not
held, and its rule for Tx Connect Speed, "the session's line rates
when it has them", would always fall through to a configured figure,
which is what v0's constant 1 Gbit/s was. Line rates feed nothing
else: QoS rates come from the service profile or the Veesix rate
VSAs.

rfc3145 carries the PPP reason for a disconnect. The pipeline's
terminate causes are the rfc2866 names. rfc3308 signals a PHB per
control connection and per session; nothing in the tree marks a
control packet today, the contract's L2tpTunnel has no DSCP, and
rfc3140, which defines the PHB code, was not in the corpus.

No oracle sends or checks the rfc3308 AVPs; bngblaster stores the
rfc5515 circuit and remote id and asserts them.

## Decision

**The LAC forwards the access line facts the pppoe frontend learned,
which becomes the whole TR-101 set; the LNS keeps what it is sent as
evidence. The disconnect cause is sent by the end that ran the PPP
event and read into the terminate cause. Diffserv is two optional
DSCP leaves.**

1. **The pppoe frontend parses the TR-101 set.** Every line
   sub-option of the vendor tag (the rates, the delays, the access
   loop encapsulation) is kept as session evidence beside the two
   ids, opaque and unvalidated (L2TP-AL-25). This is a pppoe change
   made for L2TP: research/pppoe.md gains its rows and the journal's
   pppoe evidence its fields.
2. **rfc5515 at the LAC.** The ICRQ carries an Access Line AVP for
   each value the session holds and none for a value it does not
   (L2TP-AL-1, 2), M clear (L2TP-AL-13), filtered by the tunnel
   profile's leaf-list (L2TP-AL-3; unset sends all). The strings are
   forwarded untouched (L2TP-AL-15, 16). The source is the PPPoE tag
   alone, so no Connect Speed Update Enable is sent (L2TP-AL-6), no
   CSUN is ever sent, and a CSURQ is acknowledged and answered for
   no session (L2TP-AL-9). There is no ANCP, so rfc5515's "SHOULD
   default to accepting ANCP-sourced parameters" (L2TP-AL-4) is a
   recorded gap, reopened with ANCP (ADR 0060 point 13).
3. **The connect speeds.** Tx and Rx Connect Speed in the ICCN are
   the session's actual downstream and upstream data rates when the
   tag gave them, else the tunnel profile's connect speed leaves
   (ADR 0075 point 4).
4. **rfc5515 at the LNS.** The Access Line AVPs of an ICRQ are kept
   as the session's evidence: shown in state, with the circuit and
   remote id sent to AAA as they are for a PPPoE session. A CSUN
   updates the recorded speeds (L2TP-AL-11) and touches nothing
   else: no line rate shapes a subscriber. The LNS sends no CSURQ:
   the RFC ties it to failover resynchronisation, which is deferred
   with rfc4951 (ADR 0070 point 9).
5. **rfc3145, sending.** A CDN that ends a session for a PPP reason
   carries one PPP Disconnect Cause Code AVP, M clear, never hidden
   (L2TP-DC-3), beside the Result Code and never instead of it
   (L2TP-DC-1). The end that ran the PPP event sends it: the LNS for
   everything its PPP engine concluded, the LAC for an
   administrative disconnect. The table from terminate cause and
   engine event to code and direction is the design doc's, each row
   cited to rfc3145 sec 3. A failed authentication is code 16 with no
   hint of whether the name or the secret was wrong (L2TP-DC-14).
6. **rfc3145, receiving.** The code is logged, shown on the ended
   session's record and read into its terminate cause by the same
   table, so a LAC's accounting Stop says why the LNS ended the
   subscriber. It changes nothing in how the tunnel or the session
   behaves (L2TP-DC-2). More than one copy is accepted and the last
   is used (L2TP-DC-11). The 3Com form (L2TP-DC-13, a MAY) is an
   unknown AVP with M clear and is ignored.
7. **rfc3308: two DSCP leaves.** The tunnel profile has
   `control-dscp` and `session-dscp`, both optional. Each names a
   standard PHB by its recommended codepoint. It is signalled as the
   rfc3140 case 1 code of that codepoint (the DSCP left-justified,
   the other bits zero) in the Control Connection DS AVP of the SCCRQ
   and SCCRP and the Session DS AVP of the ICRQ and ICRP, and the
   same codepoint is written to the outer header of what we send on
   that connection or session (L2TP-DS-13). Unset means the AVP is
   not sent and nothing is marked. There is no PHB to DSCP map: our
   mapping of a standard PHB is its recommended codepoint.
8. **rfc3308: the peer's answer.** As terminator with the leaf set,
   a requested code equal to ours is accepted and any other is
   answered with ours (L2TP-DS-3, L2TP-DS-9). As terminator with the
   leaf unset the AVP is ignored and none is returned (L2TP-DS-1,
   L2TP-DS-6). As initiator, a reply that omits the AVP or carries
   another value is continued with or stopped by the profile's
   `dscp-unsupported` leaf, CONTINUE or STOP, default CONTINUE
   because the AVP is optional; a stop is a StopCCN with result code
   8 or a CDN with result code 12 (L2TP-DS-2, 4, 7, 10). When the
   exchange does not agree on our value nothing is marked. A received
   outer DSCP is never checked (L2TP-DS-14). The two leaves are
   independent (L2TP-DS-12).
9. **The contract.** L2tpTunnel gains the control DSCP and each
   session entity that carries L2TP data (the L2tpSession and the
   PppoeSession's L2TP bridge) gains the session DSCP, in the one
   revision of ADR 0073, whose point 8 already names the marking
   capability. The UP builds the outer header (ADR 0073 point 6), so
   the UP writes the codepoint. A UP without the capability is
   refused a tunnel that has either leaf set.
10. **Deferred.** A PHB to DSCP map, and PHB codes other than a
    standard PHB's (reopened by an operator whose domain maps a PHB
    to another codepoint); a session DSCP chosen per subscriber by
    the identifiers of rfc3308 sec 4 (L2TP-DS-8, a SHOULD, a recorded
    gap); line rates driving QoS; the rfc4679 rate attributes in
    RADIUS requests, which is a matter for research/radius.md and
    both accesses.

### The five questions

- A second access protocol: the line evidence is the frontend's; an
  IPoE circuit's option 82 could fill the same fields and the LNS
  side reads fields, not tags.
- A second transport: the DSCP is an outer header field of whatever
  the instance routes.
- A non-VPP UP: it writes a DSCP into a header it already builds,
  behind a capability.
- Hardcoded policy: the AVP filter, the two DSCPs and the continue
  or stop rule are leaves. The cause table is protocol mapping, in
  the design doc with citations.
- Backup here, active elsewhere: the DSCPs are on the projected
  entities and the same on every member. The line evidence and the
  disconnect cause are CP records.

## Consequences

- The pppoe codec and evidence grow by the TR-101 line set; the
  PPPoE suites gain a case that reads the values back.
- ADR 0073's revision gains two fields; rfc3140 joins the corpus.
- A LAC's ICRQ carries real line facts and bngblaster's LNS can
  assert them. The rfc3308 exchange is proven by Go tests against the
  RFC text and by our own LAC against our own LNS, and stated as
  unproven against a vendor.
- An operator who marks control traffic sets one leaf; no other
  control packet of the product is marked yet, which is its own
  matter.

## Alternatives considered

- **Circuit and remote id only:** no pppoe change, two AVPs, and a
  connect speed that is always a configured figure.
- **Line rates drive QoS at the LNS:** a policy path (line rate
  against profile rate) that no access has.
- **PHB codes with a map per profile:** serves non-standard PHB ids
  nobody has asked for.
- **The disconnect cause logged and never read into the terminate
  cause:** the LAC's Stop record would say only that the far end
  ended the call.
- **A CSUN from the LAC:** needs a source that changes after
  discovery, which a PPPoE tag is not.
