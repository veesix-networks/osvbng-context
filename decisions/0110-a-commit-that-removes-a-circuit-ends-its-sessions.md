# ADR 0110 - A commit that removes a circuit ends its sessions

- Status: Accepted
- Date: 2026-12-14
- Deciders: Brandon

## Context

Nothing said what happens to the sessions of a circuit when a commit
deletes the circuit. What happened (osvbng #659, found by a lab case
that removed its own circuit under a live session): the control plane
kept every session of the circuit established, and placed them on no
user plane, since placement reads the circuit from the running
configuration. The subscriber forwarded nowhere and was accounted as
online. A session with a DHCP lease ended when the lease ran out. A
session a Router Solicitation started (ADR 0105) has no lease, and its
probe runs on a user plane that no longer had it, so it held its /64
until the circuit came back.

On the user plane the circuit's sub-interface was deleted with the
sessions still on it. For a session with a SLAAC prefix the RA link in
bng_srg (ADR 0104 point 2) stayed on a deleted interface, the session's
own delete named that interface and was refused, and the member was
resynced at every audit for good.

Brandon decided (2026-12-14, the question tool): the commit ends the
sessions. Refusing the commit, and leaving the sessions to their
timers, were the other candidates.

## Decision

**A circuit that leaves the running configuration takes its sessions
and its attempts in flight with it, ended with Admin Reset through
the routine the circuit's `clear-sessions` action uses.**

1. **In the core, for every access protocol.** The pipeline hears each
   committed generation and clears every circuit that its sessions or
   admissions name and the generation no longer has
   (`Pipeline.OnCommitted`, `ClearCircuit`): the accounting Stop with
   Admin Reset (rfc2866 5.10 value 6), the leases and prefixes freed,
   the entities deleted on every member of the group, the frontends'
   bindings for the circuit released. No frontend has a path of its
   own.

2. **A user plane takes what is keyed by the circuit's interface out
   with the circuit.** The circuit's delete and its sessions' deletes
   reach a member in either order. The driver removes the RA links of
   the circuit's sessions before the sub-interface, as it does the
   punts, the filter and the circuit's own RA parameters, so nothing in
   a plugin names an interface index VPP will reuse and a session's
   later delete finds no link (rule 12).

3. **An ending that is refused is retried by the next commit.** A
   session the lock or the store would not end stays on record, and
   the operator's `clear` ends it meanwhile.

## Consequences

- Deleting a circuit is the disruptive change it reads as: its
  subscribers go offline at the commit and their Stops are sent. The
  docs say so beside the circuit's settings.
- A circuit renamed in one commit is a delete and an add: its sessions
  end and the subscribers come back on the new name.
- A control plane that restarts onto a configuration without a
  circuit its journal's sessions name ends them at its first commit,
  not at the restart.
- The commit's impact report does not count the sessions it ends.

## Alternatives considered

- **Refuse the commit while the circuit has sessions:** safer against
  a slip, but a commit's validity would depend on runtime state, which
  no verifier does, and the operator's intent in deleting a circuit is
  not in doubt.
- **Leave the sessions to their timers:** what happened before. A
  subscriber forwarded nowhere and billed as online until a lease ran
  out, and a session with no lease never ended.
- **End them in each frontend:** four copies of one rule, and the
  core already holds every session's circuit.

## Amendment (2026-12-26, osvbng #808): the commit must be acknowledged

Deleting a circuit is classed `entity-disruptive`, naming the circuit,
as a change to its handover and the deletion of an address pool are. A
commit that removes one is refused until the class is acknowledged.
This was left out on 2026-12-14 because it changes what an operator
types; Brandon put it in 1.2.0 on 2026-12-26.

- The class is the change's, not the moment's: a circuit with no
  session on it asks for the acknowledgement as well, since no
  commit's validity depends on runtime state (the first alternative
  above).
- Only the deletion of the circuit's own entry is classed here. Adding
  a circuit stays hitless.
- A script that deletes circuits acknowledges the class from 1.2.0 on.
