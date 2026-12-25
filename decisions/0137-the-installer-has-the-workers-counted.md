# ADR 0137 - The installer has the workers counted

- Status: Accepted
- Date: 2026-12-25
- Deciders: Brandon
- Amends: ADR 0136 point 5 (an unset `workers` is 0)

## Context

ADR 0136 puts a user plane's workers beside its cards and lets `workers` be
`AUTO`. Unset it stayed 0, because a container lab or a guest that asked for
nothing must not have every CPU polled. A host set up by `osvbng install` did
ask: it was given the CPUs that are the user plane's own. Its operator still had
one busy main thread and no workers until they found the setting.

Brandon, 2026-12-25, asked whether the installer should set `AUTO`: yes.

## Decision

1. A node may say what an unset `workers` means on it. `OSVBNG_AUTO_WORKERS=true`
   in its settings is as many as `AUTO` counts. Anything else is none, as before.
2. `osvbng install` writes it for every host with a user plane.
3. What the configuration gives wins, 0 included. The contract therefore tells
   a 0 the operator wrote from a leaf they left unset (`workers_given`, v0.36).
4. The node gives no number. How many is the control plane's to say or the
   machine's to count (ADR 0048 point 5).

## Consequences

- A box, a pair, and a user plane whose control plane is elsewhere behave the
  same, since nothing is committed anywhere on their behalf.
- The configuration does not show the workers of a host that counts its own.
  `osvbng show workers` does.

## Requirements

| Id | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| PLACE-8 | An installed host counts the workers nobody configured | open | osvbng `TestANodeCountsTheWorkersNobodyGave`, tests/56-host-packages |
| PLACE-9 | A `workers` the operator gave wins, 0 included | open | osvbng `TestANodeCountsTheWorkersNobodyGave` |

## Alternatives considered

- **The installer commits `AUTO` as the first configuration.** The first
  configuration an operator writes would then change a launch setting, and a
  commit with its own `workers` would be refused until a dataplane restart was
  acknowledged, on a host whose dataplane never ran. A user plane with its
  control plane elsewhere would get nothing.
- **`AUTO` for every unset `workers`.** Refused in ADR 0136 for the labs.
