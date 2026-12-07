# Research note: <feature> (<protocol or stack area>)

Written before implementation, per ADR 0024. Copy this file to
`context/research/<feature>.md`, fill every section, and link it from
the issue. A section that does not apply says so in one line; a
section left empty blocks the feature.

- Issue: #NNN
- Phase 1 step or work package: <id>
- Feeds ADRs: <none yet, or numbers>

## Question

What this feature must do, in one paragraph, and what breaks or who
is blocked without it (rule 2).

## Sources read

The spec text, from `context/research/specs/` or `context/v1/`, by
document and section. Name what was read, not what exists. Anything
read from memory does not count (rule 3).

## Requirement ledger

Every MUST and SHOULD the sources impose on this feature, one row
each, with a stable id used by the design doc, the code comments and
the tests. Status is one of `open`, `done`, `deferred`, `n/a`;
`deferred` and `n/a` carry the reason in Evidence; `done` names the
test (a Go test function, a lab suite, or both) that proves it.
`make ledger-check` enforces the shape.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| FEAT-1 | <verbatim or near-verbatim requirement> | rfcNNNN sec X.Y | open | - |

## Options the spec leaves open, and the choice

For each option: what the spec allows, what we choose, why, and how
the choice is advertised or configured (rule 3: record the choice;
rule 8a: never invent policy inline).

## v0 behavior and audited defects

What osvbng v0 did for this feature, with file paths at a named
commit, and the defects found in the v0 surveys and audits
(`context/v1/` and `context/design/v0-parity-plan.md`). The rewrite
must not reproduce a listed defect.

## Oracles and real equipment

How the test oracles behave where it matters: bngblaster (version),
xl2tpd, Linux clients, named CPE or access equipment. Framing,
option ordering, timer defaults, anything that differs between them
and from the spec, with evidence (a capture, a source line, a doc).

## No-lock-in and resilience answers

The five questions of rule 9, answered for this feature, and the
resilience contract of rule 10: what the component projects to
backup members, what changes on SGRP state change, what survives CP
failover.

## Exit

The suites and unit tests that close the issue, by name.
