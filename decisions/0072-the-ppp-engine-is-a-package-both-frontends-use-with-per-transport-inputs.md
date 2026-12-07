# ADR 0072 - The PPP engine is a package both frontends use, with per-transport inputs

- Status: Accepted (2026-12-01, Brandon: Q9 and Q14 of the grilling
  for vbng #533, through the question tool, the recommendation
  taken)
- Amended by: ADR 0082 (point 3: which inputs exist from the
  extraction on; point 4: the PPP_AUTHENTICATION identities are
  osvbng-ppp's, a stored identity of the earlier module is read by
  name, `max-payload` moves ahead of the PPP leaves)
- Date: 2026-12-01
- Deciders: Brandon
- Issue: vbng #533
- Research: research/l2tp.md, "What follows from D1 to D10" and the
  data channel table; research/pppoe.md
- Ledger: L2TP-87 to L2TP-92, L2TP-LCP-7, L2TP-LCP-10, L2TP-TR-19,
  L2TP-TR-21 to L2TP-TR-23

## Context

An LNS session runs the same PPP as a PPPoE session: the rfc1661
automaton, LCP, PAP and CHAP, IPCP, IPv6CP, the echo. research/
pppoe.md says "the PPP library is a package the frontends share" and
design/pppoe-and-radius.md repeats it. The tree has no such package:
the automaton and every PPP layer are in `internal/cp/pppoe`, bound
to its session type, to its entity builder and to rfc2516's option
policy. Without the split the l2tp component either imports the
pppoe frontend or copies nine thousand lines.

The two transports differ in a small, known set of points
(research/l2tp.md, the data channel table). rfc2516 caps the MRU and
bans ACFC and PFC; the ban is PPPoE's and does not bind L2TP. An
L2TP peer sends 0xFF 0x03 or not, per packet. An LNS can be handed
the LAC's LCP and authentication as proxy AVPs (rfc2661 4.4.5), and
a LAC must have kept them to send them. The operator's PPP leaves
(authentication, the echo and restart timers and counters) sit in
osvbng-pppoe's `profile-config` grouping, and every PPPoE suite's
config seed is written against that tree.

## Decision

**The PPP engine moves to `internal/cp/ppp`, a package that knows no
transport. It sees PPP frames from the protocol field onward and
takes what differs per transport as inputs. Its operator leaves are
a YANG grouping the pppoe profile and the l2tp tunnel group both
use.**

1. **What moves.** The automaton, LCP, authentication, IPCP, IPv6CP,
   the echo handling, their option codecs and the PPP link evidence
   the journal keeps. What stays in pppoe: discovery, the PPPoE
   header, rfc2516's policy, the session entity and the frontend.
2. **The boundary is the PPP frame.** The engine receives and emits
   frames that start at the PPP protocol field. A frontend adds its
   own encapsulation: the pppoe frontend its PPPoE header, the l2tp
   component nothing, since the UP adds the L2TP data header and the
   address and control octets (ADR 0073).
3. **Per-transport inputs**, given when a link is created: the MRU
   ceiling (rfc2516's for PPPoE, a profile leaf for an LNS); the
   ACFC and PFC policy (PPPoE rejects both; an LNS accepts ACFC from
   the peer, never applies it on transmit, and rejects PFC); the
   link MTU of ADR 0043; and the proxy input, the last
   Configure-Requests sent and received and the authentication
   exchange, with whether to adopt or renegotiate them (D7; its
   policy has its own ADR). The engine also gives back the same
   record of a link it negotiated, which is what a LAC sends.
4. **The leaves are a grouping.** The ppp package owns a YANG
   grouping of the PPP leaves with their present names. osvbng-pppoe's
   profile uses it, so the PPPoE tree and every suite seed stay as
   they are; the l2tp tunnel group uses it too. Leaves that are
   PPPoE's alone (ac-name, the service names, max-payload) stay in
   osvbng-pppoe.
5. **A refactor, on its own.** The extraction is one PR with no
   behaviour change, before any LNS code. The unit tests move with
   the code, the PPPoE suites are its proof, the rows of
   research/pppoe.md keep their ids and only their evidence paths
   move. Session contexts already in a journal stay readable.

### The five questions

- A second access protocol: this is what makes a third PPP-carrying
  access touch no PPP code.
- A second transport: the engine has no transport; the inputs are
  the whole difference.
- A non-VPP UP: the engine is CP code. The echo offload it hands the
  UP is the existing LcpEchoOffload.
- Hardcoded policy: the per-transport inputs are protocol facts or
  profile leaves; nothing new is a constant.
- Backup here, active elsewhere: the engine holds no per-member
  state; the offloaded echo stays gated by the group (R-108).

## Consequences

- One refactor PR across `internal/cp/pppoe` and the new package,
  with the coverage baseline moving between the two packages.
- research/pppoe.md's and pppoe-and-radius.md's "shared package"
  becomes true; until the PR lands they name this ADR.
- The l2tp component depends on ppp and never on pppoe.

## Alternatives considered

- **The l2tp component imports pppoe:** an access frontend as a
  library of another, and rfc2516's policy applied to L2TP.
- **A framer interface inside the engine:** the engine would learn
  transports; the frontends already own their encapsulation.
- **One ppp-profile list both reference:** one place for PPP policy,
  at the price of moving PPPoE configuration and rewriting every
  seed.
- **The tunnel group references a pppoe profile:** an LNS would
  carry AC-Name and Service-Name leaves that mean nothing to it.
