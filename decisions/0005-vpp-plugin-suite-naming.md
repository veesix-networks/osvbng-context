# ADR 0005 - VPP plugin suite naming: bng_ prefix, product names for standalone services

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

The eleven v0 plugin repos carry osvbng_ prefixes on repo names, file
names, .api definitions, messages, C symbols and vppctl commands (23 to
718 occurrences per plugin). ADR 0004 consolidates them into this
monorepo, and the rename happens exactly once at import, never in-place
in v0, because .api message renames are a hard break for CP bindings.
Bare feature names collide with upstream VPP (pppoe, l2tp, nat44-ed,
det44 are taken). Candidates considered: uniform `dbng_` (TR-459
flavored), uniform `vx_` (brand), and `bng_` with standalone products
outside the prefix.

## Decision

**Subscriber-BNG plugins and platform infra take the `bng_` prefix;
services deployed standalone take their product name bare.** The plugin name
is simultaneously the directory name, .api file name, API message
prefix, C symbol prefix and vppctl command namespace
(`bng_pppoe.api`, `bng_pppoe_session_add`, `show bng_punt
registrations`).

The rename map:

| v0 repo | osvbng plugin |
| --- | --- |
| osvbng-vpp-plugin-pppoe-control | `bng_pppoe` |
| osvbng-vpp-plugin-ipoe | `bng_ipoe` |
| osvbng-vpp-plugin-l2tp | `bng_l2tp` |
| osvbng-vpp-plugin-qos | `bng_qos` |
| osvbng-vpp-plugin-srg | `bng_srg` |
| osvbng-vpp-plugin-punt | `bng_punt` |
| osvbng-vpp-plugin-tunnel | `bng_tunnel` |
| osvbng-vpp-plugin-cgnat | `cgnat` |
| osvbng-vpp-plugin-l2gw | `l2gw` |
| osvbng-vpp-plugin-fib-control | not ported |
| osvbng-vpp-plugin-template | retired, becomes the plugin skeleton |

The rule behind the split: `cgnat` and `l2gw` are products deployable
without BNG subscriber machinery, so their plugin names must not imply
BNG coupling. Neither collides upstream.

fib-control is excluded because it is dead code in v0: its wrapper
methods in `pkg/southbound/vpp/addressing.go` (AddAdjacencyWithRewrite,
AddHostRoute, DeleteHostRoute and async variants) have zero callers
(verified 2026-08-08) even though the .so ships enabled. If osvbng ever
needs CP-owned adjacency programming it gets designed against the UP
contract on its own merits.

## Consequences

- A CGNAT-only deployment still loads `bng_punt` and `bng_tunnel` as
  platform infra; accepted inconsistency, the alternative (uniform
  prefix everywhere) was rejected on taste and the infra plugins are
  operator-invisible next to the service plugins.
- Repo names, CI jobs, docs and vppctl output all become greppable by
  one of three stable prefixes: `bng_`, `cgnat`, `l2gw`.
- The v0 plugin repos are archived after import (ADR 0004); v0 keeps
  the osvbng_ names until end of life, so the two trees never share
  plugin ABI or API names, which prevents accidental cross-loading.

## Alternatives considered

- **Uniform `dbng_` (TR-459 Multi-Service DBNG framing):** standards
  -flavored and self-describing, but Brandon prefers `bng_`, and the
  mixed map preserves the standalone-product story more directly.
- **Uniform `vx_` (brand prefix):** neutral and short but describes the
  vendor, not the thing; weakest in vppctl output.
- **Bare feature names:** collide with upstream VPP now (pppoe, l2tp)
  and unpredictably later.
