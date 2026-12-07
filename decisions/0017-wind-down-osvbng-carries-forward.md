# ADR 0017 - Wind down osvbng; osvbng v0 carries the product forward

- Status: Superseded by 0018
- Date: 2026-08-16
- Deciders: Brandon

## Context

osvbng exists to rebuild the BNG as a TR-459 CUPS platform (ADRs 0003
through 0016): CP in Kubernetes, thin UP agents, services unbundled
over attachment circuits. By 2026-08 it reached M0: punt round trip,
a blaster subscriber online end to end, the L2-ignorant CP refactor,
driver-launched VPP labs, and a v0.1 UP contract.

Meanwhile osvbng v0 kept advancing as the deployed, tested product:
the plugin suite, the containerlab and bngblaster rigs, HA, HQoS,
the telemetry SDK. Carrying both full time means one person's effort
split across two codebases that duplicate every protocol surface,
and osvbng's remaining distance to production parity (AAA, PPPoE, L2TP,
CGNAT, HA, QoS, the whole show/config tree) is measured in years,
not milestones.

## Decision

**osvbng development stops. osvbng v0 is the product going forward; the
TR-459 CP/UP separation is not pursued to completion.**

What osvbng proved or clarified is carried into osvbng v0 as concepts, by
substance, through the osvbng-context working queue: reconciled
desired state at the southbound seam, services attached to circuits
rather than sessions, per-subscriber-key admission serialization,
punt-storm dampening, capability negotiation the control plane
enforces, per-protocol punt registration, and the CP performance
and logging standard (already landed there as a design note and a
session rule).

Nothing is copied from this tree into osvbng.
Concepts move as design; implementations are written fresh in the
osvbng v0 tree under its own rules. The direction of the porting
discipline (research/porting-discipline.md) inverts: v0 is no
longer a source for osvbng, and osvbng is a design reference only.

This repo stays as design memory: the ADRs, the UP contract draft,
and the research notes record what was learned, and reopening the
CUPS direction later starts here instead of from zero.

## Consequences

- One codebase gets full effort; the duplicated protocol work
  stops.
- The standalone-CGNAT and multi-UP product theses are shelved, not
  disproved. The unbundling concept survives in osvbng v0 as the
  circuits-not-sessions direction in its queue.
- The osvbng-context queue is the single tracking point for the
  carried concepts; this repo's todo stops being a working queue.
- Anything in flight here (M0 verification, component re-cast)
  stops where it stands; branches remain for reference.

## Alternatives considered

- Continue both in parallel: rejected, the effort split was already
  visible in both repos' pace and osvbng's parity gap is years wide.
- Finish osvbng and migrate off osvbng v0: rejected, it discards osvbng v0's
  maturity, test coverage and plugin ecosystem for an architecture
  whose main buyers (multi-UP, standalone services) are not pulling
  yet.
