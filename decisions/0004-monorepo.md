# ADR 0004 - Monorepo

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

The kickoff research leaned toward three repos (the CP, the UP agent
plus plugins, the protobuf contract), one per license, when a license
split between them was on the table. The CP, the UP agent and the
contract carry one license (ADR 0085), so nothing structural asks for
separate repos. v0's eleven separate VPP plugin repos also
demonstrated the cost of splitting: eleven CI setups independently tracking one VPP version, with
ABI drift causing silent crashes.

## Decision

**osvbng (veesix-networks/osvbng) is a monorepo**: the CP, the UP agent, the VPP plugin C
sources, the protobuf contract, deploy charts and docs live in this one
repository. The contract stays the internal seam: CP and UP code may only
depend on each other through the generated contract packages, enforced by
review and later by lint. Indicative layout, firmed up when the build
system lands:

- `api/proto/` contract (SCi, CPRi, capability model)
- `cmd/` + `internal/` Go: CP components and the UP agent
- `up/vpp/plugins/` the consolidated, renamed VPP plugin suite
- `deploy/` charts and the k3s bootstrap
- `tests/` robot/containerlab suites
- `context/` design memory (ADR 0001)

The eleven osvbng-vpp-plugin-* repos are archived once imported.

## Consequences

- One VPP version pin governs every plugin; one CI matrix; atomic changes
  across contract, CP and UP while the contract is young and churning.
- CI needs path filtering so docs and plugin changes do not rebuild the
  world.
- A future split (for example the contract published as a repository of
  its own) is an extraction, which is cheap; the reverse merge never is.

## Alternatives considered

- **Three repos (CP / UP / contract):** motivated by a license split
  that does not exist; adds cross-repo version coordination for zero
  isolation benefit.
- **Keep plugins in separate repos:** v0 disproved this; ABI drift pain is
  documented in the research note.
