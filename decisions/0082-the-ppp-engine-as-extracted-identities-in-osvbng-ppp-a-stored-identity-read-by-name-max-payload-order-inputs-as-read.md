# ADR 0082 - The PPP engine as extracted: the authentication identities are osvbng-ppp's, a stored identity of an earlier module is read by name, max-payload moves ahead of the PPP leaves, Inputs holds what is read, the ipv6 grouping keeps its verifier's name

- Status: Accepted (2026-12-03, Brandon: four questions of the
  session for vbng #554, through the question tool, every
  recommendation taken)
- Date: 2026-12-03
- Deciders: Brandon
- Issue: vbng #554
- Research: research/pppoe.md; design/l2tp.md, "internal/cp/ppp"
- Amends: ADR 0072 point 3 (which inputs exist from the extraction
  on) and point 4 ("the PPPoE tree and every suite seed stay as they
  are": the seeds do, the tree moves one leaf, and the identities
  change module)

## Context

ADR 0072 moves the PPP engine to `internal/cp/ppp` and its operator
leaves to a YANG grouping the pppoe profile and the l2tp tunnel group
both use, in one refactor PR with no behaviour change, and says the
PPPoE tree and every suite seed stay as they are. Building it
(vbng #554) found four places where that cannot hold as written, and
one where the design names more than a PPPoE-only engine can read.

The identities. `authentication` is an identityref on
PPP_AUTHENTICATION, whose identities (CHAP_THEN_PAP, CHAP_ONLY,
PAP_ONLY, NONE) were osvbng-pppoe's. A grouping in osvbng-ppp resolves
its types in osvbng-ppp, and osvbng-pppoe imports osvbng-ppp, never the
reverse, so the identities have to be osvbng-ppp's. Every seed and
every gNMI JSON write names them bare and is unaffected. JSON_IETF
and NETCONF qualify an identity by its module (rfc7951 6.8, rfc7950
9.10.3), and the datastore stores each generation as JSON_IETF: a
stored `osvbng-pppoe:PAP_ONLY` names an identity that no longer
exists, and Open refuses the generation.

The order. In osvbng-pppoe's `profile-config`, `max-payload`, which is
PPPoE's alone, sat between `authentication` and `echo-interval`,
which both move. One `uses` cannot keep a foreign leaf between two
of its own.

The inputs. design/l2tp.md lists four members of `ppp.Inputs`: the
MRU ceiling, the ACFC and PFC policy, the link MTU of ADR 0043 and
the proxy input with whether to adopt it. With PPPoE as the only
frontend, only the ceiling is read. The engine also needs one input
the design did not list: the Name of a CHAP Challenge (rfc1994 4.1),
which was the pppoe profile's ac-name.

The verifier. The `enabled` and `server-duid` leaves of the ipv6
container carry `osvbng:validate "pppoe-ipv6"`, and the config
component refuses a verifier name two components register. The
container becomes the `ppp-ipv6` grouping, which osvbng-l2tp will use.

## Decision

**The extraction lands with five points settled as follows.**

1. **The PPP_AUTHENTICATION identities are osvbng-ppp's.** They move
   with the grouping, with their names and descriptions. A bare name
   reads as before, on every frontend. JSON_IETF reads and NETCONF
   say `osvbng-ppp:PAP_ONLY`; a write qualified `osvbng-pppoe:` is
   refused, as any identity a module does not hold.
2. **A stored identity of an earlier module is read by name.**
   `Tree.MergeStored`, the reader of a stored generation and of a
   seed file, gains a second upgrade beside vbng #485's: an
   identityref whose qualifying module no longer holds the identity
   resolves to the identity of that name under the leaf's base, when
   exactly one module derives it. A name no module derives, or one
   two modules derive, is refused as before. The next commit stores
   the current qualification. A management frontend's write never
   takes this path.
3. **`max-payload` moves ahead of `authentication`** in a pppoe
   profile's order, with the other leaves that are PPPoE's alone;
   `uses osvbng-ppp:ppp-config` follows it. `yangtree -model
   osvbng-pppoe` differs from before by that one line, in the config
   and the state container; no name, type or default changes and no
   seed changes. osvbng-pppoe is 0.4.0.
4. **Inputs holds what is read.** From the extraction on:
   `MRUCeiling`, `Name` (the CHAP Name; the AC-Name for PPPoE, the
   tunnel group's own leaf for an LNS) and, as the types the handoff
   and the LNS build on, `Proxy *Record` with `Adopt`, which nothing
   reads until the LNS. The ACFC policy and the link MTU join Inputs
   in the PR that reads them (vbng #561): until then ACFC is
   rejected for every transport, which is PPPoE's rule and the only
   transport there is, and no field exists that the engine ignores.
   PFC is rejected by both transports (ADR 0072 point 3) and is not
   an input.
5. **The `ppp-ipv6` grouping keeps `pppoe-ipv6`.** As the hub's
   `dhcpv6-server-config` grouping carries ipoe's `dhcpv6-timers`:
   the tag names the first user's verifier, and a later user checks
   its own tree with a verifier of its own name, tagged on a leaf of
   its own. osvbng-l2tp's comes with its module (vbng #560).

### The five questions

- A second access protocol: the identities and both groupings are
  no frontend's; the l2tp tunnel group uses them as they are.
- A second transport: unchanged from ADR 0072; point 4 only says
  when each input appears.
- A non-VPP UP: nothing here reaches a UP.
- Hardcoded policy: none added. ACFC stays a rejection until its
  input lands, which is the present behaviour.
- Backup here, active elsewhere: a stored generation is read the
  same on every CP replica; the engine holds no per-member state.

## Consequences

- A controller that reads a pppoe profile as JSON_IETF or over
  NETCONF sees `osvbng-ppp:` on `authentication` from this revision
  on. No deployment exists; the module revision says so.
- A CP upgraded across the change starts on its stored
  configuration. The stored form keeps the old qualification until
  the next commit.
- The reader's rule is general: any identity that later moves
  between modules is read back the same way, with no code per move.
  It cannot pick a wrong identity silently: the base scopes the
  name, and an ambiguous name is refused.
- vbng #561 adds the ACFC policy and the link MTU to Inputs with
  their behaviour and tests, and adopts `Proxy`; vbng #557 or #560
  fills a `Record` from a link.
- vbng #560 registers l2tp's own ipv6 verifier.

## Alternatives considered

- **`authentication` and its identities stay per module:** no wire
  change, at the price of the same five identities in osvbng-pppoe and
  osvbng-l2tp and a grouping of six leaves that ADR 0072 point 4 would
  have to give up.
- **Move the identities and read no old form:** a stored tree with
  an explicit `authentication` would not open. Nothing is deployed,
  but the development cycle restarts a CP on its stored tree at
  every `lab-sync`.
- **A third grouping holding `authentication` alone,** to keep the
  leaf order byte for byte: three groupings in every user for the
  position of one line.
- **Every member the design names in Inputs now:** ACFC acceptance
  is LNS behaviour built ahead of its issue, or a field the engine
  ignores.
- **Rename the verifier `ppp-ipv6`:** the name would still be the
  pppoe component's alone, since l2tp cannot register it too.
