# ADR 0026 - SCi restart semantics follow TR-459: state epochs, a bounded fault window, deletion on peer state loss

- Status: Accepted (2026-10-16, Brandon: "lets be more TR-459"); amended by ADR 0046 (R-174 by group membership, R-173 deletes the groups)
- Date: 2026-10-16
- Deciders: Brandon
- Amends: ADR 0010 (the "CP unreachable: the UP holds course" bullet
  is now bounded by the fault window); ADR 0022 is unchanged

## Context

TR-459 Issue 2 requires, in its PFCP profile (section on the
heartbeat mechanism, R-171 to R-175):

- R-173: if the DBNG-UP detects a DBNG-CP restart from a Recovery
  Time Stamp change, or a long connectivity fault, it MUST delete its
  session contexts, release their resources, delete all SGRPs and IP
  prefixes it was programmed with and withdraw the related routes.
- R-174: if the DBNG-CP detects a DBNG-UP restart or a long
  connectivity fault, it MUST carry out the session deletion
  procedure towards external systems for the sessions on
  non-resilient SGRPs on that UP, delete those contexts, release the
  non-resilient SGRPs and prefixes, retain the resilient SGRPs and
  their sessions (they can become active elsewhere) and carry out the
  switchover for the active resilient SGRPs.
- A "long connectivity fault" is a heartbeat failure lasting Nh times
  Th, where Th SHOULD span at least 5 to 60 seconds and Nh at least 2
  to 5, chosen "on the basis of the maximum time the DBNG-UP is
  allowed to run without control". A long fault "is considered a
  non-recoverable failure which tears down the subscriber sessions".

The step 1b research note (research/up-intended-state.md, UPS-2 and
UPS-3) recorded both as deviations: ADR 0010 said the UP holds course
indefinitely while the CP is unreachable, and ADR 0022 restores a UP's
sessions from its mirror, which deleting on the CP would undo. The
reasoning was survivability (ADR 0003). On review Brandon chose to
follow the specification.

What makes that compatible with survivability is what the Recovery
Time Stamp means. In 3GPP TS 23.007 it marks a node that restarted and
lost its sessions; a peer that sees it change knows the other side
has nothing to resume. Our CP keeps its sessions through a process
restart (the journal, ADR 0011) and our UP keeps its desired state
through an agent or VPP restart (the mirror, ADR 0022). A process
restart with state intact is not the event the stamp describes.

## Decision

**Each side carries a state epoch that plays the Recovery Time Stamp
role, and the R-173 and R-174 actions are taken when it changes or
when a connectivity fault outlasts a configured window; a process
restart with state intact changes nothing.**

1. **State epochs.** The CP's epoch is created when its journal is
   created and persisted in it; the UP's when its mirror is created
   and persisted in it. Hello carries the UP's, Welcome the CP's. A
   restart that keeps the journal or the mirror keeps the epoch.
   Losing the journal, losing or wiping the mirror, or the mirror
   being moved aside as unreadable (UPS-19) produces a new epoch.
2. **UP on CP state loss (R-173).** When Welcome carries a CP epoch
   different from the one the mirror recorded for this CP, the agent
   deletes its session-class entities from the dataplane and the
   mirror before processing the sync, and will withdraw prefixes and
   drop SGRPs when those entities exist (steps 2 and 8). Session
   class is the contract's per-subscriber state: ipoe_session,
   pppoe_session, l2tp_tunnel, l2tp_session, nat_mapping.
   Infrastructure entities (ports, VRFs, core interfaces, circuits,
   policies) are configuration, re-asserted by the sync, and stay so
   that forwarding for new sessions resumes at once.
3. **UP on a long connectivity fault (R-173).** While the association
   is down the UP holds course (ADR 0010) for the fault window, then
   deletes its session-class entities the same way. The window is the
   agent's `-cp-fault-window`, default 15 minutes, operator
   configurable; the specification's suggested heartbeat ranges reach
   5 minutes and its guidance is "the maximum time the UP is allowed
   to run without control", which is the operator's call. The
   association-down detection of ADR 0010 (three missed heartbeats)
   stays as the reconnect trigger; it is not the teardown trigger.
4. **CP on UP state loss or long fault (R-174).** When a Hello carries
   a UP epoch different from the one the CP recorded for that logical
   UP, or that UP's association has been down for the fault window
   (the CP's `-up-fault-window`, same default), the CP deletes the
   session-class entities placed on that UP from its state, journaled
   as deletions so every replica and the UP's next sync agree, and
   runs the session deletion procedure towards external systems
   (accounting stop) once AAA exists at step 4. Sessions on resilient
   SGRPs are retained and switched over, per ADR 0021, when the Srg
   entity lands at step 2; until then every session is non-resilient.
5. **Observable.** Both deletions are logged with the reason and
   counted; the UP's StatusReport and the CP's audit stay the proof
   of convergence afterwards.

## Consequences

- An ordinary CP restart, a CP outage shorter than the window, an
  agent restart and a VPP crash all behave exactly as the step 1b
  recovery suite proved: nothing is deleted. The matrix gains two
  cases, CP state loss and CP away longer than the window, in which
  subscribers re-establish rather than carry zombie sessions the CP
  can never renew, account or disconnect.
- ADR 0010's "sessions are neither created nor destroyed while the CP
  is away" becomes "for the fault window". The buffer-and-reconcile
  posture for events and stats is unchanged.
- Research note rows UPS-2 and UPS-3 reopen and close against the new
  tests; the ledger no longer records a deviation.
- The mirror gains the CP epoch it last synced with; the journal
  gains per-UP epochs. Both are metadata, not entities.
- Prefix withdrawal (R-173), SGRP release and switchover (R-174) ride
  the steps that introduce prefixes and SGRPs; this ADR fixes the
  semantics they plug into.

## Alternatives considered

- **Keep the deviation (hold course indefinitely):** rejected by
  Brandon; it leaves sessions the CP cannot manage alive forever and
  diverges from the specification without a requirement that needs
  the divergence.
- **Treat every process restart as a stamp change (literal 3GPP):**
  rejected; it would make every CP upgrade an outage for every
  subscriber, which the journal and the mirror exist to prevent, and
  TS 23.007's stamp means loss of sessions, which a stateful restart
  is not.
- **Delete configuration entities too on CP state loss:** rejected;
  they are re-asserted by the sync anyway and keeping them lets new
  sessions establish the moment the CP is back.
