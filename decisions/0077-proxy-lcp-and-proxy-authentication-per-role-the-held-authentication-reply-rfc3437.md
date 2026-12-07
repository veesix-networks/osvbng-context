# ADR 0077 - Proxy LCP and proxy authentication per role, the held authentication reply, and rfc3437

- Status: Accepted (2026-12-01, Brandon: D7 and D9 of
  research/l2tp.md and Q8, Q16, Q18, Q22, Q23 and Q27 of the
  grilling for vbng #539, through the question tool, every
  recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0081 point 4 (point 4: a circuit whose pppoe
  profile is NONE sends no proxy authentication AVP); ADR 0084
  points 1, 2 and 11 (point 2 stands against the lab oracle's limit;
  a failed handoff ends with Lost Service, and the held Ack carries
  the first request's Identifier; point 5: a PAP password is
  withheld on a tunnel with a secret whose profile hides nothing);
  ADR 0084 point 13 (point 3: only the PADT returns to the CP, as
  written, but the LAC does send one PPP frame of its own after the
  handoff, the LCP Terminate-Request ahead of the PADT when the far
  end ends the session)
- Issue: vbng #539
- Research: research/l2tp.md, "Tunnel and session policy", "AVPs we
  send", the appendix on rfc2661 4.4.5 and 9.5, rfc3437 and rfc2809,
  "Where they differ"
- Ledger: L2TP-LCP-1 to L2TP-LCP-11, L2TP-RAD-32 to L2TP-RAD-34,
  L2TP-RAD-39, L2TP-RAD-42 to L2TP-RAD-45, L2TP-TR-19, L2TP-TR-22

## Context

A LAC has negotiated LCP and authenticated the subscriber before it
knows the LNS (rfc2661 6.6; TR-459 4.5.22). rfc2661 4.4.5 lets it
pass what it did in the ICCN, the proxy AVPs, and lets the LNS use
them or run its own round; 9.5 says an LNS that implements proxy
authentication "MUST be able to be configured off". D7 fixed the
defaults: the LAC sends, the LNS renegotiates, each a leaf.

The tree cannot send them today. The pppoe frontend keeps the parsed
options of its last Configure-Request and none of the raw packets,
drops the peer's Configure-Requests once answered, and passes the
PAP password and the CHAP response to Admit as local variables. It
sends the PAP Ack or CHAP Success the moment Admit returns, before
anything else happens. v0 held that reply until the L2TP session was
up, sent proxy authentication for CHAP only and no proxy LCP.

No oracle on the rig sends proxy AVPs (xl2tpd never does, bngblaster
has no LAC role) and none that receives them uses them (bngblaster
ignores the first and acknowledges any credentials). TR-459 says the
LAC's UP handles no LCP keepalive at any point once the session is
tunnelled.

## Decision

**The LAC retains the LCP and authentication exchange, holds the
subscriber's authentication reply until the L2TP session is up, and
sends the proxy AVPs by leaf. The LNS renegotiates by default and
adopts by leaf, only when what it was sent is acceptable. rfc3437 is
sent by the LAC and honoured by the LNS when it negotiates.**

1. **What the pppoe frontend retains.** The first Configure-Request
   received, the last sent and the last received, as raw packets, and
   the authentication type, name, challenge, identifier and response.
   The PPP engine gives the record back (ADR 0072 point 3). It is
   kept in memory only and dropped once the ICCN is acknowledged: a
   session still in its exchange at a takeover is withdrawn (ADR 0070
   point 5), so nothing of it is ever restored.
2. **The held reply.** For a session whose result carries a tunnel
   set, the frontend does not answer the authentication when Admit
   returns. It sends the PAP Ack or CHAP Success when the provider
   reports the session established, which is after the ICCN is
   acknowledged and the bridge is applied (ADR 0071 point 4), so the
   client's first NCP packet reaches the LNS. A PAP request
   retransmitted meanwhile is ignored. On a failed handoff the
   frontend sends a Terminate-Request and no verdict (L2TP-RAD-39):
   the credentials were not wrong. The frontend starts no NCP for
   such a session (L2TP-RAD-34).
3. **After the handoff the LAC runs no PPP for the session.** The
   LCP echo offload is off (R-28), the engine's link is released, and
   every PPP frame is bridged. Only the PADT returns to the CP. What
   the LNS renegotiates is not seen by the LAC.
4. **The LAC sends, by leaf** (D7). `send-proxy-lcp`, default true:
   Initial Received, Last Sent and Last Received LCP CONFREQ in the
   ICCN. `send-proxy-authentication`, default true: Proxy Authen
   Type, Name, Challenge, ID and Response. Both leaves are on the
   tunnel profile. The operator who follows rfc2809's SHOULD NOT for
   user-based tunnelling (L2TP-RAD-45) turns the second off.
5. **A cleartext password.** The proxy authentication AVPs are hidden
   whenever the tunnel has a secret. For a PAP subscriber on a tunnel
   with none, the Response would be the password in clear, so by
   default no proxy authentication AVP is sent for that session;
   proxy LCP still is, and the LNS authenticates the subscriber
   itself. `proxy-authentication-cleartext`, default false, allows
   it.
6. **The LNS's two leaves**, on the l2tp profile: `proxy-lcp` and
   `proxy-authentication`, each RENEGOTIATE (the default) or ADOPT.
   The verifier refuses ADOPT of authentication without ADOPT of
   LCP: a renegotiated LCP voids the authentication that ran under
   the old one.
7. **ADOPT means adopt when acceptable.** LCP is adopted when the
   Last Sent and Last Received Configure-Requests are present and
   satisfy the l2tp profile: an MRU within the ceiling, an
   authentication protocol the profile allows, a magic number.
   Otherwise the LNS renegotiates LCP and authenticates itself, as
   Juniper, Nokia, Cisco's "on-mismatch" and TR-459 4.5.24 step 9
   do. Adopted LCP with the LNS's own authentication is possible for
   CHAP alone, where the LNS sends a fresh challenge; a PAP client
   that was acknowledged will not send its request again, so for PAP
   the LNS renegotiates LCP.
8. **Adopted authentication** goes to the LNS's own AAA as the
   credentials of the subscriber: the proxy challenge and response as
   CHAP-Challenge and CHAP-Password, or the proxy response as the
   User-Password. A rejection ends the session with a CDN and the
   rfc3145 code for a failed authentication (ADR 0078). There is no
   second attempt by renegotiation.
9. **rfc3437 at the LAC** (D9). LCP Want Options and LCP Allow
   Options are sent in the ICCN with the M bit clear, by the
   `send-lcp-options` leaf, default true. On a PPPoE access both
   hold the MRU the pppoe profile allows and nothing else: rfc2516
   bans ACFC and PFC and the link has no ACCM and no FCS. A
   Set-Link-Info with the LNS's result is accepted (L2TP-LCP-5),
   recorded on the session's state and applied to nothing.
10. **rfc3437 at the LNS.** When the LNS negotiates LCP and the ICCN
    carried Want or Allow Options, it starts from the wanted values
    and accepts what is allowed, within its own profile (L2TP-LCP-7,
    9, 10), and sends the Set-Link-Info with its last sent and last
    received Configure-Requests when LCP opens (L2TP-LCP-11). It
    sends none when the ICCN carried neither AVP.
11. **Proof.** The Go tests cover each rule against the RFC text and
    a peer model. The two-UP L2TP suite gains a case with our LAC in
    front of our LNS in ADOPT, the only rig that exercises adoption.
    A vendor LAC against our ADOPT, and a vendor LNS that adopts our
    proxy AVPs, stay unproven until one is on the bench, and the
    design doc says so.

### The five questions

- A second access protocol: the held reply and the retained record
  are behind the pipeline's handoff and the PPP engine's interface;
  a later PPP frontend gets both without L2TP code.
- A second transport: nothing here names an underlay.
- A non-VPP UP: the one thing asked of a UP is the echo offload off
  for a handed-off session, which R-28 already requires.
- Hardcoded policy: every behaviour that the two roles' operators
  may disagree on is a leaf, and the defaults are D7's. What ADOPT
  accepts is the profile's own PPP policy, not a second list.
- Backup here, active elsewhere: the retained record and the held
  reply live on the CP for the seconds of an exchange. A UP
  switchover during it loses frames that are retransmitted. A CP
  takeover during it withdraws the session.

## Consequences

- The pppoe frontend gains a state between "authenticated" and
  "answered", and its authentication timers must not expire a held
  session. The PPP engine gains the raw record and the proxy input.
- A LAC session's setup time, as the client sees it, now includes the
  tunnel and the call.
- An LNS that only adopts gets nothing to adopt from a PAP subscriber
  on a secretless tunnel, and refuses. The operator sets a secret or
  the cleartext leaf.
- research/pppoe.md gains the rows for the held reply.

## Alternatives considered

- **Reply at once:** no new state; the client runs out its IPCP
  Configure-Requests toward a LAC that has no NCP while a dead LNS is
  timed out.
- **Defer ADOPT:** the LNS always renegotiates until a vendor LAC is
  on the bench; rfc2661 9.5 is met trivially and a wholesale LNS pays
  a second round for every session.
- **ADOPT strict, unacceptable data refused:** an operator who wants
  both behaviours needs two circuits.
- **Restart LCP when the adopted authentication is rejected:**
  Nokia's behaviour; the client answers with the same credentials.
- **Refuse a PAP session on a secretless tunnel, or send the
  password in clear by default:** breaks PAP wholesale to an LNS
  with no tunnel authentication, or a password readable on the core.
- **The retained record in the journal:** state for an exchange that
  a takeover withdraws anyway.
