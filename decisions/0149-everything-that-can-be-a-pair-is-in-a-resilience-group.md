# ADR 0149 - Everything that can be a pair is in a resilience group

- Status: Accepted (Brandon, 2026-12-31 on osvbng #1072: the rule, its
  scope and what an update does; point 4 is how the rule is checked)
- Date: 2026-12-31
- Deciders: Brandon

## Context

A resilience group (TR-459 4.4, ADR 0028) is what gives a subscriber
circuit its virtual MAC, its ARP and neighbour responder, the member
that forwards for it and the routes that draw its traffic. The schema
has always let a group have one member, and a single box is run that
way by every suite.

Nothing required one. A circuit on a port in no group was accepted and
half worked:

- A circuit that matches any C-VLAN gave a home its address and never
  answered its ARP (osvbng #1062, reported from an operator's lab on
  1.2.1): the responder is the group's, and VPP's own ARP has no
  rewrite for such a sub-interface.
- A circuit with exact tags was served from the port's own MAC. Adding
  a second user plane meant moving it into a group, which changes the
  gateway's MAC under every subscriber online.
- A member committed out of a group went on serving the group's
  circuits alone, beside the members still in it (osvbng #1057).
- PPPoE refused IPv6 on such a port, the LDRA was refused, and the
  code carries a branch for "no group" in the pipeline, the frontends,
  the pool chooser and the placement, each with its own tests.

So there were two ways to deploy, and the one an operator with one box
meets first was the one that does less and cannot grow.

## Decision

1. **There is no standalone mode.** Whatever can run as a pair is
   configured in a resilience group, always: IPoE, PPPoE, L2TP (LAC
   and LNS), the L2 gateway and CGNAT. One user plane is a group of
   one member, so one user plane and two are the same configuration
   and the same code path, and going from one to two adds a member.
2. **A configuration that says otherwise is refused at commit**, with
   the circuit and the port named and what to add: a circuit whose
   port, on a user plane that holds it, is no logical port of a group
   there (a port with no circuit on it, a core port, is not asked).
   That one rule reaches every feature, since each of them serves
   through a circuit:
   - IPoE and PPPoE circuits, the circuits a LAC serves, the L2
     gateway's lines and a translator's inside circuits ride a port;
   - a circuit inside a VXLAN terminator is in the terminator's group
     and an LNS tunnel group's circuit names its one group, both
     already required (ADR 0091, ADR 0069).
   It also settles a member leaving: a user plane committed out of a
   group while it still holds the group's port with circuits on it is
   such a configuration, so the port or the circuits leave in the same
   commit.

   **A pool's group stays optional.** An address pool, a prefix pool
   and a NAT pool may name a group, which is then what advertises the
   pool and what the pool's instance must run BGP for on every member.
   A pool that names none is advertised by nothing of ours, for an
   operator who routes it statically. That is no standalone mode: the
   sessions that draw from the pool are on circuits, and every circuit
   is in a group. Requiring the binding would require BGP of a box
   that has none.
3. **A box that updates with such a configuration does not serve it.**
   Nothing is kept alive in the mode that is gone. The release's notes
   say under "Before you update" to add the group first, which is a
   commit on the release before; `osvbng update plan` refuses the
   update and names what lacks a group, so it is met before the
   restart and never after.
4. **The check is the port's, made once.** The access module's
   verifier walks the circuits and asks of each (user plane, port)
   pair that holds one whether a group lists it. The branches for
   "no group" in the pipeline, the frontends and the pool chooser are
   removed with it, since no committed configuration reaches them: a
   session's placement is its group's and nothing else.

## Consequences

- An operator on one box writes six more lines: the group, its one
  member and the port. Every guide and example carries them.
- A configuration from 1.2 with an ungrouped circuit does not commit
  on 1.3, and a box holding one refuses to update until it is
  changed. That is a break, chosen: the mode it removes gave an
  address with no service on one circuit shape.
- Rule 10 has no exception left to carry: a feature's behaviour with
  the group Backup here and Active elsewhere is its only behaviour.
- The rule is about a port that carries a circuit, and nothing else.
  A core port has no circuit on it and is in no group, as before:
  uplinks, loopbacks and core interfaces are untouched. TR-459 lets a
  port that carries subscriber sessions sit outside an SGRP; osvbng no
  longer does, by choice, and says so.

## Alternatives considered

- **Keep the ungrouped mode and document its limits** (what 1.2.3
  does). Two deployment methods to test and support, and the first
  one met is the lesser.
- **Refuse only new commits and keep serving what runs after an
  update.** Kinder on the day of the update, and it keeps the second
  mode alive for as long as anyone runs it.
- **Make a group for the operator** when a circuit has none. It
  invents a virtual MAC and a name nobody chose (rule 8a), and the
  configuration no longer says what runs.
