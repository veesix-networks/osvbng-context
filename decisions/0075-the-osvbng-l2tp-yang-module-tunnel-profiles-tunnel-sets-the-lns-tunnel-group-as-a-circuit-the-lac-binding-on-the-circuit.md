# ADR 0075 - The osvbng-l2tp YANG module: tunnel profiles, tunnel sets, the LNS tunnel group as a circuit, the LAC binding on the circuit

- Status: Accepted (2026-12-01, Brandon: Q5 to Q7, Q27, Q29 and Q30
  of the grilling for vbng #539, through the question tool, every
  recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0061's amendment of 2026-12-02 (the consequence
  "gNMI redacts it": a tunnel secret is read as stored on both
  frontends by a principal that may write it, and is never logged);
  ADR 0079 point 9 (the data checksum leaf acts on IPv4 tunnels
  only: over IPv6 the checksum is always sent and required); ADR
  0080 point 3 (the tunnel profile gains `control-rate` and
  `control-burst`, the LNS tunnel group `setup-rate` and
  `setup-burst`, each pair optional with no default); ADR 0081 point
  4 (point 10: "every authenticated session" reads "every admitted
  session"); ADR 0084 points 8 and 12 (point 12: a tunnel group
  with no handover network instance is refused, not read as the
  default instance; points 6 and 11: who supplies a circuit's and a
  LOCAL user's set; point 13: the enumerations' values)
- Issue: vbng #539
- Research: research/l2tp.md, finding 4 ("What policy is at risk of
  being hardcoded"), the four option tables and "No-lock-in and
  resilience answers"
- Ledger: L2TP-139, L2TP-185, L2TP-187, L2TP-RAD-2, L2TP-RAD-15 to
  L2TP-RAD-19, L2TP-TR-12 to L2TP-TR-16

## Context

Every operator choice the research note found for L2TP needs a leaf,
or the code invents it (rule 8a). v0 parsed most of its L2TP keys and
read few: the Host Name was the constant "osvbng", the session limit,
the DF bit, the retransmission values and the denylist were never
read, and the static tunnel pool its documentation described did not
exist.

ADR 0030 fixes the shape: a `config` and a `state` container, named
profiles reached by leafref, no inline policy, defaults only where
the product needs a value, each with its reason, and "refuse, never
default" for the rest. The tree gives the binding pattern: a circuit
carries `pppoe-profile` and `subscriber-profile` side by side, each a
leafref augmented in by its module, and the subscriber profile is
protocol-neutral. The access module says of a circuit's
`handover/config/parent-type`: "PORT today; a new transport adds an
identity". A cross-module augment may not add a mandatory node
(CFG-43), so what a binding requires is a verifier's rule. Secrets
are `osvbng:sensitive` leaves.

ADR 0071 makes the LNS tunnel group an attachment circuit. ADR 0072
makes the PPP leaves a grouping. ADR 0069 puts the tunnel's local
address on the resilience group.

## Decision

**One module, osvbng-l2tp, owned by the l2tp component. It holds tunnel
profiles and LAC tunnel sets under `subscriber-management/l2tp`, and
reaches circuits by augment: an LNS tunnel group is a circuit whose
handover parent is L2TP, and a circuit is a LAC by a three-leaf
binding.**

1. **The roots.** `subscriber-management/l2tp` carries
   `tunnel-profiles`, `tunnel-sets`, `profiles` (the LNS's), the
   component's counters and drops, and the state lists of tunnels and
   dead peers. The module derives one ACCESS_PROTOCOL identity for an
   LNS session and one HANDOVER_PARENT identity for the tunnel group,
   and augments the subscriber's state with the session's L2TP leaves
   (YM-20). The full tree is the design doc's.
2. **The tunnel profile** holds what a tunnel runs with in either
   role: the Host Name, the Hello interval, the retransmission
   interval, cap and the two counts (ADR 0076), the receive window,
   the session limit per tunnel and the tunnel limit per peer, the
   idle time of an empty tunnel, the dead time, the data checksum,
   the DF bit, AVP hiding, the two DSCP leaves and the rule for a
   peer without them (ADR 0078), the Calling Number, Called Number
   and Sub-Address formats, the connect speed fallbacks, the access
   line AVP filter, and the LAC's proxy leaves (ADR 0077).
3. **Defaults are the protocol's.** Hello 60 s (rfc2661 6.5),
   retransmission 1 s, cap 16 s and refused below 8 s, both counts 5
   (5.8), receive window 4 (4.4.3), data checksum on (8.1, L2TP-187).
   Three defaults are the product's, each with its reason in the
   leaf: the dead time is 60 s (ADR 0076), DF is clear (IPv4's own
   behaviour: a smaller core MTU fragments the tunnel packet and the
   subscriber still passes traffic), and hiding covers the proxy
   authentication AVPs alone (rfc2661 4.4.5).
4. **No default, and refused when missing.** The Host Name is
   mandatory, as `ac-name` is: it is the operator's name on a
   partner's LNS. The connect speed leaves are required by the
   verifier on a profile a LAC binding names (Tx Connect Speed is
   mandatory in the ICCN). The limits, the idle time and the formats
   have no default: unset means the protocol's bound, a tunnel closed
   when it empties, and an AVP not sent.
5. **Formats are templates.** The number formats use the tree's
   template mechanism with the aaa component's variables, as
   `username-format` and `nas-port-id-format` do. A format that names
   an unknown variable is refused at commit.
6. **The tunnel set** is the local form of the RADIUS set: a named
   list of tunnels, each with a server endpoint (an address literal),
   a preference, and optionally a secret, a server name to verify, a
   client name, an assignment id and a private group id. Two things
   name a set: a circuit's LAC binding and a LOCAL user (a
   `tunnel-set` leaf osvbng-l2tp augments onto the user, the local form
   of the RADIUS attributes like the user's other leaves).
7. **Secrets are per peer.** A tunnel's secret sits on the tunnel set
   entry (LAC) or on the tunnel group's peer entry (LNS), a
   `osvbng:sensitive` leaf, or comes from Tunnel-Password. It is not on
   the tunnel profile, which many peers share. A secret present means
   we challenge and require the response; absent means no Challenge
   and a peer's Challenge is refused (research/l2tp.md).
8. **The LNS tunnel group is a circuit.** An access circuit whose
   `parent-type` is the module's L2TP identity. osvbng-l2tp augments
   the handover with the network instance and the peers allowed: each
   a prefix, optionally the Host Name the peer must send and its
   secret. It augments the circuit with `l2tp-profile`, a leafref
   beside `pppoe-profile`. The circuit's existing `subscriber-profile`,
   `resilience-groups` and `clear-sessions` action apply unchanged.
   The local address is not configured here: it is the group's in
   that instance (ADR 0069).
9. **The l2tp profile** is the LNS's protocol profile: the tunnel
   profile it uses, the PPP grouping of ADR 0072, the MRU ceiling,
   and `proxy-lcp` and `proxy-authentication` (ADR 0077).
10. **The LAC binding** is a container osvbng-l2tp augments onto the
    circuit: `tunnel-profile`, `network-instance` and `tunnel-set`.
    `tunnel-profile` unset means the circuit is not a LAC, and a
    tunnel set from AAA is then a Reject (ADR 0071, ADR 0074). The
    instance is the one in which every tunnel for that circuit's
    subscribers is opened, whoever named the LNS. `tunnel-set` is
    optional: every authenticated session on the circuit for which
    AAA named no set is tunnelled by it. The binding is on the
    circuit, not on the pppoe profile, so a later PPP-carrying access
    uses it unchanged.
11. **One precedence** (YM-19). The tunnel set: AAA's (RADIUS or the
    LOCAL user's), else the circuit's; never both (ADR 0076). The
    tunnel profile and the instance: the circuit's, always.
12. **The verifiers.** An L2TP-parented circuit has exactly one
    resilience group, an l2tp profile, a subscriber profile, at least
    one peer, no port, no tags, no punt protocol and no pppoe or ipoe
    profile; its group has a local address in the handover's instance
    for each family its peers use. A LAC binding has all of
    `tunnel-profile` and `network-instance`, and each group of the
    circuit has a local address in that instance. A peer prefix of
    one instance and group belongs to one circuit. A core interface
    that lists L2TP as a punt protocol is refused (ADR 0073 point 5).
13. **State and actions.** Tunnels (the key of ADR 0076, both ids,
    the peer's names and window, the state, the session count, the
    counters) and the dead peers with the time left are `config
    false`. A tunnel has a `clear` action. No secret is ever in
    state.
14. **Deferred.** A realm map (reopened by an operator who tunnels by
    domain without RADIUS); a tunnel profile or an instance named per
    subscriber by a Veesix VSA (an operator whose AAA must choose
    them); weights in a tunnel set (ADR 0076).

### The five questions

- A second access protocol: the LAC binding is the circuit's and
  names no frontend. The module is one new module that touches no
  other, as ADR 0030 point 5 requires.
- A second transport: the tunnel group is a HANDOVER_PARENT identity,
  the seam the access module left. A circuit behind a VXLAN or
  pseudowire handover takes the same LAC binding.
- A non-VPP UP: no leaf is dataplane vocabulary. The DSCP, checksum
  and DF leaves become entity fields a UP either holds or is refused
  for, by capability.
- Hardcoded policy: this module is where it stops being hardcoded.
  The three product defaults are named with their reasons.
- Backup here, active elsewhere: nothing is configured per member.
  The verifiers require the group's local address, which is what
  makes the tunnel movable.

## Consequences

- One new module with its verifiers, registered in builtin; two
  augments of the circuit, one of the handover, one of the LOCAL
  user, one of the subscriber state.
- osvbng-access gains nothing but what ADR 0069 already gave it, the
  group's local address list.
- A tunnel secret inherits the tree's secret handling as it stands.
  gNMI redacts it. NETCONF get and get-config do not redact any
  sensitive leaf today; that is a finding of this session, filed as
  its own issue, and not an L2TP matter.
- An operator configures a LAC with three leaves on a circuit and a
  profile with one mandatory leaf and two connect speeds.

## Alternatives considered

- **A tunnel-group list of its own:** keeps L2TP words out of access,
  at the price of a second place where a circuit is born.
- **The LAC binding on the subscriber profile or the pppoe profile:**
  a protocol's binding in the profile that never carries one, or a
  leaf every later PPP frontend must copy.
- **The instance on the tunnel profile or the tunnel set:** a leaf an
  LNS circuit ignores, or no instance for a RADIUS-named tunnel.
- **A realm map in the first build:** one more precedence for a need
  nobody has stated.
- **The secret on the tunnel profile:** every peer of the profile
  would share it.
- **DF set by default, or mandatory:** silent loss on a small core
  MTU, or one more required leaf in every profile.

## Amendment (2026-12-10): the receive window defaults to 16

Point 3 gave the receive window the protocol's default, 4 (rfc2661
4.4.3 is what a peer assumes when the AVP is absent, not what an
implementation should offer). tests/55's L2TP wave showed what 4
costs: a peer places four calls a tunnel at a time, and 50,000
tunnelled subscribers over four tunnels took 68 s where 16 took 52 s
and 64 and 256 no less (research/l2tp-at-scale.md M8, M9). Decided
(Brandon, 2026-12-10, through the question tool, the recommendation
taken, over 64 and over keeping 4 with a line in the docs):

15. `receive-window` defaults to 16, a product default with its reason
    in the leaf, as point 3 has the dead time's. It is what we send in
    the SCCRQ and the SCCRP; a tunnel already up keeps the window it
    was set up with. What we assume of a peer that sends none stays 4
    (L2TP-130).
