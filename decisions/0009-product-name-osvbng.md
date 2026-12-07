# ADR 0009 - Product name: vBNG (veesix ::networks vBNG)

- Status: Superseded by 0092
- Date: 2026-08-08
- Deciders: Brandon

## Context

The repo was created as osvbng-v2, but v2 is a rewrite in a fresh
repository (ADR 0001), not a second version of the v1 tree, and
"osvbng" names v1: its repositories, its releases and its
deployments. The name was about to be baked into the Go module path,
proto package namespaces, chart and registry names, where renames get
expensive. v1 keeps the osvbng name.

## Decision

**The product is vBNG, branded "veesix ::networks vBNG".**

- Repository: `github.com/veesix-networks/vbng` (renamed from osvbng-v2;
  GitHub redirects old URLs).
- Go module: `github.com/veesix-networks/vbng`.
- Proto packages: `vbng.up.v1`, `vbng.cpri.v1` (renamed pre-codegen, so
  the change was free).
- osvbng remains the name of the v1 project. How the published
  repositories are named is ADR 0085 point 4.
- The VPP plugin prefix (ADR 0005 `bng_`) is unaffected.

Known tradeoff, accepted: "vBNG" is also the industry's generic term
(Cisco, Huawei, netElastic all market vBNGs), so distinctiveness always
comes from the veesix prefix. A trademark sanity check is still to do.

## Consequences

- All namespaces are settled before any codegen, CI or chart exists;
  nothing downstream ever knew the old name.
- Historical documents (ADR 0001) note the rename rather than being
  rewritten.
- Search-engine distinctiveness for a generic term is a marketing
  problem to solve with the veesix ::networks brand, not an engineering
  one.

## Alternatives considered

- **Keep osvbng-v2:** brand continuity, but it names a rewrite as a
  version of the tree it replaces.
- **Backronym (reinterpret the letters):** retrofitted, and still
  reads as v1 to anyone who knew it.
- **A standalone new brand:** maximum distinctiveness, but an invented
  name carries zero meaning to network operators; "vBNG" says exactly
  what it is.
