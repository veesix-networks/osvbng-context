# ADR 0014 - Dataplane driver model: one entity-shaped interface for every southbound

- Status: Accepted
- Date: 2026-08-09
- Deciders: Brandon

## Context

The UP agent must drive more than one dataplane over its lifetime: the
mock (tests and the software-integration rig), VPP (first real target),
and eventually kernel or hardware dataplanes (the plan's "driveable
anywhere"). v0 had a southbound interface and it still welded the
system to VPP, because the interface was verb-shaped: one method per
feature (EnableARPPunt, AddHostRoute, dozens more), each carrying
VPP-isms like sw_if_index in its signature. Every feature widened the
interface, every widening leaked the dataplane upward, and no second
implementation was ever plausible.

Brandon raised the question directly during the AC-programming work
(2026-08-09): should the dataplane implement a generic interface all
southbounds follow? This ADR records the answer already being built,
so the decision outlives the session that made it.

## Decision

**Every southbound implements `internal/dataplane.Driver`, an
entity-shaped interface that never grows per feature:**

```go
type Driver interface {
    agent.Dataplane            // ApplyEntity, DeleteEntity, Punts, Inject
    Run(ctx context.Context) error
}
```

- **Vocabulary is the contract, not the dataplane.** The interface
  speaks SCi entities and CPRi frames only. A new capability is a new
  entity type in the contract (a minor, additive change per the
  modeling rules), never a new method here. Drivers reconcile desired
  state; they do not expose feature verbs.
- **Lifecycle is part of the interface.** Run owns one connection
  lifetime, whatever that means for the driver (a shared memory attach
  for VPP, a parked goroutine for the mock), so no caller ever
  special-cases which drivers need running.
- **Construction is uniform and opaque.** `dataplane.Open(log, name,
  config)` is the only factory; config is a driver-defined string the
  agent passes through without reading. Adding a dataplane is a case
  in Open plus a package below it, and changes nothing above.
- **Honesty is required, not optional.** A driver that cannot program
  an entity returns an error the agent reports as APPLY_RESULT_ERROR;
  accepting state it did not program is forbidden. Capability gating
  at Hello is how a CP avoids asking for what a dataplane cannot do.
- **The boundary is mechanically enforced.** internal/arch fails CI if
  anything outside internal/dataplane imports a concrete driver, or if
  anything outside the VPP driver imports govpp or the generated
  bindings. The rule is a red build, not a convention.

Driver-specific surface (the VPP driver's Capabilities(), its binapi
client) stays on the concrete type. Generalizing capability
advertisement into Driver waits for a second real dataplane, when what
is actually common becomes visible (foundational rule 1: no
speculative abstraction).

## Consequences

- The agent binary and everything above it are dataplane-agnostic in
  the checkable sense: today cmd/osvbng-up contains one occurrence of
  the string "vpp", in flag help text.
- Reconcile logic concentrates per driver, testable against a fake of
  its own narrow API surface (the VPP driver's apiClient), so entity
  tests assert exact programming call sequences without a dataplane.
- The interface cannot express dataplane-specific fast paths by
  design; anything that seems to need one is either a contract gap
  (fix the contract) or belongs inside the driver.
- A second real dataplane will surface pressure points (capability
  advertisement, operational state reads); those become contract or
  interface changes decided then, with this ADR as the baseline.

## Alternatives considered

- **v0's verb-shaped southbound (method per feature):** proven to leak
  the dataplane through every signature and to grow without bound;
  this is the shape the arch test exists to prevent returning.
- **A driver interface per service (punt driver, session driver,
  QoS driver):** finer-grained, but multiplies boundaries to police
  and invites cross-driver ordering contracts; the entity model
  already serializes through one reconcile path.
- **Plugins out of process (gRPC drivers, ADR 0007 style):** the ADR
  0007 plugin architecture covers CP-side policy, where isolation
  pays; a dataplane driver sits on the punt path, where a process hop
  per frame does not.
