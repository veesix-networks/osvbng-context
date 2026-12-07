# ADR 0021 - Resilience is a property of every feature from its first commit, never a phase

- Status: Accepted. The consequence on L2TP is amended by ADR 0069
  and ADR 0070 (2026-12-01): L2TP is WP10 (M3) in the plan being
  worked, not phase 2, and "journaled and projected like sessions"
  is the tunnel in one group with a group-owned endpoint address
  (ADR 0069) and the tunnel record (ADR 0070).
- Date: 2026-10-16
- Deciders: Brandon

## Context

v0 built HA half way through, for one protocol stack, then added it
to the others. It never fit: L2TP state and accounting counters were
never synced, the standby restored sessions from a database instead
of holding them, SRG restore used only the first interface, and the
routing side of failover was imperative vtysh writes outside the
rendered config. HA was called a core feature and was built as a
bolt-on, and every protocol paid for it twice.

v0 also never worked from the TR-459 resiliency model. The spec is
explicit (section 4.4 and the requirements in 5.6):

- Subscribers that share a restoration capability are placed in a
  Subscriber Group (SGRP); active or backup status is set at the
  group, and every resilience action is at the group, never the
  session (4.4.3). A session is tagged with its SGRP at
  establishment (4.4.3, call flow 4.5.47.1).
- A virtual MAC is allocated by the CP per SGRP and is the MAC for
  every session in the group on whichever UP is active (4.4.6).
- A UP may be active for some SGRPs and backup for others, and a
  backup UP may be oversubscribed (4.4.4, 4.4.10.1 partial state).
- The SGRP carries, over the SCi: the prefixes to advertise with
  per-prefix policy for active and for backup, the associated logical
  port for independent UP action, the virtual MAC, the requested
  state (Active, Backup, or Track Logical Port), and the backup
  strategy (full state or partial state) (4.4.10).
- The UP must hold the actions for both active and backup
  irrespective of its current state, so it can act alone on a
  logical port failure or an access-network signal before the CP
  instructs it (4.4.7, call flow 4.5.47.4).
- The CP needs logical port resilience groups configured in advance
  to know where backup state goes (4.4.9).
- Requirements: cold standby for CP and UP is MUST (R-123, R-124),
  warm is SHOULD (R-125, R-126), hot is MAY (R-127, R-128);
  active/backup termination of the same access network across two or
  more UPs is MUST (R-129), at logical port level and for groups not
  tied to a port (R-130, R-131); forwarding state simultaneously on
  all relevant UPs (R-132); access-network signaling taken into
  account (R-133, R-134); prefixes advertised so traffic reaches the
  active UP (R-135); lawful interception continuity across a move
  (R-136); multiple logical ports in an SGRP (R-140).

osvbng's design already chose the right shape (cp-component-architecture,
UP redundancy section): the journal is the record, the CP projects the
same session entities to every member UP, hot standby pre-installs,
the CP is the arbiter, BACKUP-state gating is dataplane-local. What
was wrong was the plan: HA sat in phase 2 as a work package.

## Decision

**Resilience is designed, built and tested on every feature from its
first commit. There is no HA work package, no HA phase, and no
feature that is "done" without its resilience behavior.**

- **Every session-bearing entity carries its SGRP** from the first
  version of the frontend that creates it, and the CP projects it to
  every member UP (R-132). Hot standby is the osvbng default (R-128);
  partial state is a UP capability the CP honors (4.4.10.1). A
  frontend that cannot say what its session does on switchover is
  not finished.
- **The Srg entity gains the spec's resilience information** at
  contract v0.2 (same change as transport composition): requested
  state Active, Backup or Track Logical Port; the associated logical
  port; backup strategy full or partial; per-prefix advertise-when-
  backup and routing policy references for active and backup; and
  the active and backup actions held irrespective of state (4.4.7,
  4.4.10).
- **Logical port resilience groups are configuration** in the access
  YANG from its first version (4.4.9), so the CP knows where backup
  state goes before the first session exists.
- **Every component states its resilience contract** next to its YANG,
  verifier and reconcilers (ADR 0019 shape): what it projects to
  backup members, what changes on SGRP state change, what survives
  CP failover through the journal (ADR 0011) and what is rebuilt from
  Redis (ADR 0016). A component without that section does not merge.
- **The lab has two UPs in a group from the first forwarding test**,
  and every step's exit includes a CP-managed switchover (4.5.47.2)
  that is hitless for the sessions that step brought online, plus
  the independent UP switchover (4.5.47.4) where the step touches
  logical port state or routing.
- **A fifth question joins rule 9**: does this behave correctly with
  the SGRP in Backup on this UP and Active on another, and across a
  switchover in both directions, without a protocol-specific HA
  path? A no is a design gap fixed before the feature.
- **CP resilience is the store, not a feature**: cold standby (R-123)
  is journal replay under lease takeover (ADR 0011); warm is the
  Redis-backed live state (ADR 0016). Nothing a component builds may
  depend on process memory surviving.

## Consequences

- Phase 1 is re-cut: the Srg entity, driver BACKUP gating and virtual
  MAC at inject, logical port resilience groups and a second lab UP
  land at step 2, before the first DHCP session, and each later step
  adds its switchover assertion. v0's HA suites (02, 14, 15, 16, 17,
  37) become exits of the steps that bring their sessions online,
  not a package of their own.
- Every step is slower to close. That is the price of never paying
  v0's bolt-on cost again, and Brandon has chosen to pay it.
- The routing design (v0-parity-plan.md) must carry per-SGRP prefix
  policy for active and backup from its first version, which the
  PoolRoute entity does.
- PPPoE and L2TP arrive in phase 2 SGRP-aware by construction: LCP
  echo offload suppressed on BACKUP (R-108) is already in the
  contract, and L2TP tunnels are journaled and projected like
  sessions, which fixes v0's unsynced L2TP state.
- Lawful interception continuity (R-136) is recorded as a
  requirement on the future LI design, not solved here.

## Alternatives considered

- **HA as a phase after the protocols work (v0's path):** rejected by
  Brandon; it is the cause of the bolt-on.
- **HA per protocol, each frontend owning its sync:** rejected; the
  journal projection makes resilience protocol-generic and a
  per-frontend path is exactly the duplication v0 ended with.
- **UP-side quorum between group members:** rejected in the component
  design; the CP is the arbiter and the spec's model is CP-managed
  with bounded independent UP action.
