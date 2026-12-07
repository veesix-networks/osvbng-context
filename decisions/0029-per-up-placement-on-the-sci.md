# ADR 0029 - Per-UP placement on the SCi

- Status: Accepted (2026-10-16, Brandon: "go" on step 2 slice C)
- Date: 2026-10-16
- Deciders: Brandon

## Context

Until step 2 every entity the CP journaled went to every UP of the
shard: the desired state was one set, and an association's full sync
was that set. A resilience group breaks this. The same `Srg` id must
be ACTIVE on one member and BACKUP on the other (ADR 0028, TR-459
4.4.10), a core interface belongs to the UP whose port it names, and
a circuit on a logical port exists only on the UPs that have that
port. The reconcilers need to say where an entity goes, and the
journal, the sync, the audit and a replay after a CP restart must all
agree on the answer.

v0 had no notion of placement at all: every southbound object went to
the one UP it knew, and HA was added as a second copy of that path.

## Decision

**The SCi `Apply` carries an optional `logical_up`; a batch with it
set is placed on that UP only, a batch without it is shard-wide, and
a placement shadows the shard-wide entity with the same key for that
UP.**

- The CP keeps the shard-wide set and one map per UP. A UP's desired
  state is the shard-wide set with its own placements on top; the
  full sync, the digest audit and the fault-window session drop all
  use that one union.
- Placement is journaled with the batch, so a replay and a replica
  rebuild the same per-UP maps. The wire batch to a UP never carries
  the field: the UP it reaches is the placement.
- A shard-wide upsert or deletion whose key a UP has a placement for
  is not sent to that UP. The placement wins until it is removed.
- A UP with nothing placed is not a placed UP; the reconcilers'
  removal pass runs over the placed UPs, so the map is dropped when
  its last placement goes.
- Reconcilers choose the placement from configuration: the access
  module places a circuit on every UP configured with its port and
  the group on each member with that member's requested state;
  network-instances places VRFs shard-wide and core interfaces on the
  UP they name.

## Consequences

- A switchover is two placements of the same group id with the states
  swapped, in ADR 0028's order; no entity type learns about HA.
- The empty logical UP keeps today's behavior, so the mock UP and the
  single-UP lab are unchanged.
- Placement is per logical UP, not per node: a UP that comes back
  under the same logical id gets the same placements, which is the
  identity rule 5 asks for.
- Load balancing of subscribers across UPs (design/v0-parity-plan.md,
  load balancing section) will be a placement decision by a CP
  component; the mechanism is in place, the policy is not decided.

## Alternatives considered

- **A target list on every entity:** every entity type carries where
  it goes, and every reconciler and the driver see it. Rejected: the
  UP has no use for it, it leaks CP topology into the contract, and
  every type pays for it.
- **One journal per UP:** clean separation, but shard-wide entities
  are then journaled N times and the audit over the shared set
  becomes N audits. Rejected for the duplication.
- **Groups as the only placed type:** special-cases the Srg while the
  core interface and the circuit have the same need. Rejected.

## Amendment (2026-10-29, vbng #275): a session reaches the UPs that hold its circuit

tests/20-restart-survival put a subscriber on a circuit of one UP's
port that no other UP has, in a two-UP shard. The session, placed
shard-wide like every session (ADR 0028, rule 10), went to the other
UP too. That UP could never program it: the session stayed pending on
its retry, every audit found the digests apart, and the UP was fully
resynced at every audit interval. Brandon chose to amend this ADR
(2026-10-29).

- A UP's desired state is the shard-wide set it reaches, with its own
  placements on top. A shard-wide session-class entity that names a
  circuit (`ac_id`) reaches a UP only when that UP holds the circuit,
  shard-wide or placed. An entity naming no circuit reaches every UP,
  as before.
- The full sync, the digest audit and the apply fan-out share the one
  rule (`reachesLocked` in internal/cp/server.go), as they share the
  shadowing rule above. A deletion still goes to every UP the key is
  not shadowed on: deleting what a UP never held is a no-op there.
- Hot standby is unchanged: every member of a group holds the group's
  circuits, so every grouped session still reaches every member.
- The R-174 split already left a session on another UP's circuit
  alone (ADR 0046 point 1, amendment point 3); this applies the same
  reading to the projection.
