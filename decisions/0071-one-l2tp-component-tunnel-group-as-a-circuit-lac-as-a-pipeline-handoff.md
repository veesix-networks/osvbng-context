# ADR 0071 - One l2tp component: the LNS tunnel group is a circuit, the LAC is a handoff the pipeline owns

- Status: Accepted (2026-12-01, Brandon: D3 of research/l2tp.md and
  Q4, Q5, Q11 and Q14 of the grilling for vbng #533, through the
  question tool, every recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0084 point 13 (point 5: for a far end that ended
  an established session the frontend's Ending sends one LCP
  Terminate-Request and then the PADT, rfc2809 4.1.2.2)
- Issue: vbng #533
- Research: research/l2tp.md, findings 1 and 2
- Amends: ADR 0032 (what "L2TP after it" costs the core),
  design/cp-admission-pipeline.md (the LAC note),
  design/up-contract.md (the open item on CP-managed tunnels)
- Ledger: L2TP-TR-10 to L2TP-TR-16, L2TP-TR-24, L2TP-RAD-3,
  L2TP-RAD-4, L2TP-RAD-7

## Context

L2TP is the third access protocol and the first that shows the core
is not yet neutral (research/l2tp.md, finding 1). An L2TP frame from
a LAC arrives on a core interface with no `ac_id`, and Admit, Commit,
Place and `subscriberKey` all assume a circuit. Install applies one
entity per session, and a LAC session needed two plus a tunnel that
outlives it. The timer-side inject is by circuit and client MAC.
`AuthResult` has no tunnel set. A CDN arrives as an L2TP frame and
must end a PPPoE session.

The design memory disagrees with itself: cp-admission-pipeline.md
says "lac, lns are frontends", cp-component-architecture.md says
"l2tp-lac/lns", ADR 0032 says the leakage test holds "for L2TP after
it", and up-contract.md still asks whether the tunnel is CP-managed.
TR-459 4.5.22, 4.5.24 and 6.5.4.1 answer the last: the CP runs the
channel and programs the UP. TR-459 6.4 adds an order: the CP "MUST
create the PFCP session for the subscriber before the identification
or the creation of the L2TP tunnel" (L2TP-TR-24).

## Decision

**One CP component, l2tp, owns the control channel, the tunnels and
their entities for both roles. An LNS tunnel group is an attachment
circuit with an L2TP transport, so an LNS session is admitted the
way every session is. A LAC session is a PPPoE session the pipeline
hands off to a provider registered by tunnel type. The core gains
three generic things and names no protocol.**

1. **The component.** `internal/cp/l2tp` holds the reliable channel,
   the tunnel and session state tables, the AVP codec, the tunnel
   records (ADR 0070), its YANG module and LNS selection. It applies
   L2tpTunnel entities itself, through placement to every member of
   the tunnel's group, as the reconcilers apply theirs; a tunnel
   goes before any session that names it, as every supporting entity
   does. Tunnel control messages are not subscriber frames: they are
   dispatched to the component by their CPRi protocol and never pass
   Admit.
2. **LNS: the tunnel group is a circuit.** A configured tunnel group
   is an attachment circuit whose transport is L2TP (ADR 0073): its
   group, network instance, the group's local address and the peers
   allowed. An LNS session therefore has an `ac_id`, a subscriber
   profile, a key and a group by the existing path. The l2tp
   component is the Frontend of the L2TP access protocol: it takes
   the PPP frames of its sessions, runs the PPP engine (ADR 0072),
   supplies the L2tpSession as its Entity and the CDN as its Ending.
   The subscriber key is the circuit and the session; the session
   context carries no MAC and no VLAN.
3. **LAC: a handoff the pipeline owns.** `AuthResult` gains a
   generic tunnel set, typed by rfc2868 Tunnel-Type and named
   without "l2tp" or "proxy", which internal/arch forbids there. The
   pipeline gains a handoff interface (open a session toward a
   tunnel set, report it established, report it ended, release it)
   with providers registered by tunnel type; l2tp registers for
   L2TP. After Admit, a frontend whose result carries a tunnel set
   calls the pipeline's handoff instead of going to IPAM and its
   NCPs. A set none of whose types has a provider, or on a circuit
   with no LAC profile, is treated as an Access-Reject (L2TP-RAD-4).
   The pppoe frontend gains that one branch and keeps the LCP
   Configure-Requests and the authentication exchange until it is
   passed, for the proxy AVPs.
4. **The order of a LAC install** (L2TP-TR-24). Commit installs the
   subscriber's PppoeSession first, with no addressing, no NAT and
   no bridge member. The provider then selects the LNS, finds or
   opens the tunnel and runs ICRQ, ICRP and ICCN. The session's
   entity is then applied again with its bridge member, a change in
   place (rule 12). A LAC session is one entity (ADR 0073).
5. **One teardown.** The provider reports a far end that ended (a
   CDN, a StopCCN, a tunnel cleared) and the pipeline terminates the
   session with that cause through its one teardown routine (ADR
   0031 point 7), whose frontend Ending sends the PADT. A session
   that ends from the access side releases its handoff, and the
   provider sends the CDN. Accounting is the pipeline's, as for any
   session.
6. **The entity-addressed inject.** The pipeline gains an inject
   from a timer addressed to a tunnel or a session entity, sent
   through the serving member of the entity's group (ADR 0067).
   Hello, control retransmission and the PPP of an LNS session use
   it. The UP builds the outer headers (ADR 0073), so the component
   carries no IP or UDP code.
7. **The seam is tested.** The pipeline's seam test gains a frontend
   whose circuit is a tunnel group and a session handed off after
   Admit. internal/arch keeps refusing "l2tp" and "proxy" in the
   core.

### The five questions

- A second access protocol: a fourth frontend that runs PPP calls
  the same handoff and touches no core file; that is why the
  interface is the pipeline's and not pppoe's.
- A second transport: an LNS circuit is one more member of the
  transport oneof; a second handoff protocol is one more provider.
  A LAC behind a VXLAN or pseudowire handover changes nothing: the
  PPPoE circuit's transport and the handoff are independent.
- A non-VPP UP: nothing here names a dataplane; the entity-addressed
  inject asks a UP only to send to something it already holds.
- Hardcoded policy: the tunnel set comes from RADIUS or a profile
  and LNS selection has its own ADR (D8). The refusals above are
  refusals, not defaults.
- Backup here, active elsewhere: the component sends through the
  serving member and holds no per-member state; the tunnel and the
  sessions are projected by ADR 0069.

## Consequences

- The core gains the tunnel set on AuthResult, the handoff interface
  with a Commit that installs a session with no binding, and the
  entity-addressed inject. Each is generic and each is needed by any
  later tunnelled access. ADR 0032's "the leakage test holds for
  L2TP after it" is true with these three and not before.
- cp-admission-pipeline.md's LAC note, cp-component-architecture.md's
  "l2tp-lac/lns" and up-contract.md's open item are corrected with
  this ADR.
- The RADIUS provider decodes the rfc2868 attributes into the tunnel
  set (its own ADR, with RAD-66 to RAD-70).
- A LAC session costs two applies of one entity, the price of
  L2TP-TR-24's order.
- The pppoe frontend and the l2tp component never import each other.

## Alternatives considered

- **Two frontends, lac and lns, a channel each:** two owners of one
  tunnel table, and a LAC that is not an access protocol at all.
- **A core that learns a circuitless arrival:** every stage gains a
  second path for one protocol.
- **A pppoe-owned interface, or pppoe importing l2tp:** less core
  change; a second PPP frontend repeats it or a second tunnel
  protocol edits pppoe.
- **Two entities for a LAC session, or Frontend.Entity returning a
  list:** two applies in an order to hold on every member, or a core
  change every frontend inherits.
- **IP packets into a network instance for control:** the existing
  primitive, at the price of an IPv4, IPv6 and UDP codec in the
  component.
