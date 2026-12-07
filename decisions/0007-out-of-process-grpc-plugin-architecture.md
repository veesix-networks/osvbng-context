# ADR 0007 - Out-of-process gRPC plugin architecture for application extensibility

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

v0's application plugins (`plugins/`, e.g. the Prometheus exporter and the
community cgnat-http-exporter) compile into the tree: a plugin is Go
only, is built with the tree at the tree's version, and a fault in it
is a fault in the BNG. v0 also lacked properly defined extension points:
plugins grew wherever they landed. Operators and partners should be
able to extend the product against a contract, without building the
tree. The concern raised: is out-of-process worth the
cross-container networking latency on UP nodes?

## Decision

**Application extensibility is out-of-process over gRPC, against a
published, versioned plugin API proto, at explicitly defined hook
points.** Plugins are separate containers deployed alongside the CP or UP
(operator-written in any language, or optional features the project
ships). The pattern is industry-proven (Terraform providers, Envoy
ext_proc, Vault plugins).

The hook taxonomy is what makes latency a non-issue by construction:

- **Blocking CP hooks** (policy augmentation: AAA decision enrichment,
  DHCP option manipulation, session admission): millisecond budget
  against flows that already contain RADIUS round trips; localhost gRPC
  is 50-200us. Every blocking hook declares a timeout and a fail-open or
  fail-closed stance in its contract so a dead plugin degrades
  predictably.
- **Streaming/async hooks** (CP and UP): session lifecycle events,
  accounting, counters, CGNAT logging (TR-459.2 NAT block allocation
  logs are the flagship use case). Backpressured, batched under storm
  load.
- **Per-packet hooks are never offered.** Packet-path extensibility is
  VPP plugin territory (ADR 0005 suite), first-party only. Nothing
  latency-critical crosses the plugin boundary.

Invariants:

- UP-side plugin apps are consumers of streams, never writers to the
  dataplane. Anything wanting to change network state goes through the
  CP's config surface as an ordinary client (one writer per dataplane,
  per the up-node-lifecycle doc).
- On UP nodes, plugin apps are resource-fenced by the chart: non-isolated
  cores only, hard limits, so they cannot steal cycles from VPP workers.
- Plugins declare their subscriptions and hook registrations in a
  manifest; CP/UP advertise hook API versions, mirroring the UP
  capability-handshake pattern.
- Crash isolation is a product guarantee: a misbehaving plugin cannot
  take the BNG down.

A thin SDK (proto plus Go and Python helpers plus conformance tests)
ships with the plugin API so third parties build against the contract,
never the source.

## Consequences

- Extensibility gains crash isolation and language freedom over v0's
  compile-in model.
- The plugin API proto is a public surface (plugin authors build
  against it) and needs the same versioning discipline as the UP
  contract.
- Optional features can ship as plugins, published as images like the
  product's own (ADR 0008), without forking the core.
- Hook points must be designed deliberately per subsystem as they land;
  the taxonomy above is the gate for accepting new ones.

## Alternatives considered

- **Compile-in plugins (v0 model):** Go only, tied to the tree's build
  and version, no crash isolation, no defined hook points.
- **Go plugin .so loading:** exact-toolchain fragility, exposes
  internals, Go-only, no crash isolation.
- **Embedded scripting (Lua/WASM in-process):** viable for tiny hooks
  but weaker isolation, new security surface, and does not give
  customers real-language ecosystems; revisit for micro-hooks if gRPC
  round trips ever measurably matter.
