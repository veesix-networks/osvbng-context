# ADR 0006 - Interface roles: SCi is the protobuf contract, gNMI is the management and telemetry plane

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

With gNMI and NETCONF/YANG committed for the CP's northbound management
surface (Mi), the question arose whether to go further and make the CP
configure the UP over gNMI, a "gNMI first-class" implementation end to
end. The competing interface is the purpose-built protobuf desired-state
contract (the kernel artifact of the whole design). TR-459 separates
these planes explicitly: Mi is management (NETCONF/YANG), SCi is a
PFCP-shaped state-control interface, because 3GPP CUPS practice learned
that session-state programming is not configuration management.

## Decision

**gNMI is first-class on every operator-facing surface; the SCi between
CP and UP stays the purpose-built protobuf desired-state contract.**

- SCi (CP to UP session/state programming): our protobuf contract with
  reconcile/audit semantics, over gRPC. Not gNMI, not PFCP natively; the
  PFCP adapter remains a later CP-side interop layer (per the kickoff
  research), and it maps far more naturally onto our contract than onto
  gNMI semantics.
- Mi (operator to CP): gNMI and NETCONF/YANG plus the CLI/API config
  tree, as already planned.
- Telemetry: **gNMI Subscribe is the first-class streaming telemetry
  surface on both CP and UP** (counters, session stats, dataplane
  health), alongside Prometheus. No bespoke stats stream in the
  contract beyond what reconciliation itself needs.
- UP management residue (log levels, feature toggles, node-level
  operational config that is genuinely management): gNMI on the UP, so
  the UP's operator-facing surface is standard even though its
  programming surface is the contract.

Rationale for keeping gNMI out of the SCi: session churn is the hottest
path (a PPPoE storm is thousands of session creates per second, each
fanning into attachment-circuit, QoS, FIB and NAT state); gNMI encodes
per-object YANG paths with per-SetRequest atomicity and has no native
desired-state reconcile, shard ownership, audit/diff or bulk-resync
concepts, so we would reinvent our reconciliation model on top of gNMI
while paying its encoding tax. No comparable system programs
per-subscriber state over gNMI; CUPS BNGs use PFCP-shaped interfaces,
and OpenConfig/gNMI lives at the router-config layer.

The honest marketing sentence survives: every surface an operator
touches speaks gNMI; the one interface that does not is internal and
latency-critical.

## Consequences

- The contract stays the single kernel artifact; gNMI work is additive
  surface, not a competing programming path, and there is never a
  second writer to the UP dataplane.
- YANG modeling discipline gets shared where cheap: operational-state
  views of contract-owned objects can be modeled for gNMI reads without
  making gNMI a write path for them.
- Telemetry pipeline design (M2's operational surface) starts from gNMI
  Subscribe plus Prometheus, giving operators gnmic/telegraf integration
  v0 never had.
- Resolves the open SCi-transport question (own gRPC contract first,
  PFCP adapter later); the remaining SCi/CPRi work is wire details
  (shapes, backpressure, association lifecycle), still queued.

## Amendment (2026-08-08): accounting-grade session statistics ride the SCi

The TR-459 audit of the contract v0 (design/up-contract.md) sharpened
the telemetry line: RADIUS accounting needs per-session counters with
final-stats-on-terminate correlation and quota thresholds (TR-459 R-22,
R-37 to R-41, flow 4.5.46). That is session-lifecycle data, not operator
observability, so it belongs on the SCi contract. gNMI remains the
first-class surface for operator telemetry; it is not the accounting
pipeline.

## Alternatives considered

- **gNMI as the SCi (CP configures UP over gNMI):** rejected; wrong
  shape for session churn, reinvents reconciliation on top of a config
  protocol, complicates the PFCP adapter, novel in the wrong way.
- **PFCP native as the SCi:** rejected for day one per the kickoff
  research; interop skin later, not the foundation.
- **Bespoke stats streaming in the contract:** rejected; gNMI Subscribe
  is the industry answer and buys operator tooling for free.
