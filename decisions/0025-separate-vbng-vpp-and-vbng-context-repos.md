# ADR 0025 - osvbng's dataplane and design memory move to their own repos: osvbng-vpp and osvbng-context

- Status: Accepted
- Date: 2026-10-16
- Deciders: Brandon
- Supersedes: 0023
- Amends: 0001 (design memory location), 0004 (monorepo scope), 0012 and 0013 (where the build and the binding inputs live)

## Context

ADR 0023 chose to consume osvbng-vpp and osvbng-context as
submodules. Brandon reopened it the same day: a lot of osvbng-vpp's
plugins are hard-coded or do not follow osvbng's standards (foundational
rules 4 and 5, the plugin guide, the performance review bar) and will
need rewriting, and inheriting them means inheriting that debt inside
the repo the product ships from. cgnat runs on a shared session pool,
ARP and ND still terminate in Go, paths and assumptions are
osvbng-specific, and the repo's GPL history with one external
contribution does not fit the Apache-2.0 license the plugin suite
carries (ADR 0085).

What v0's workflow gives us is independent of which repos hold the
code: a dataplane repo with the containerized build, the patch queue
and the perf rig; a design-memory repo shared by submodule; pins
moved deliberately. osvbng's in-tree copies were already the standards
version of both: `up/vpp` holds the bng_punt plugin that passed the
review bar and the pipeline with the osvbng headers; `context/` holds 24
ADRs and the design docs.

## Decision

**Two new private repos under veesix-networks, split from this tree
with their history, consumed by osvbng as submodules: osvbng-vpp at
`vpp/` and osvbng-context at `context/`. osvbng-vpp and osvbng-context
stay study references. Nothing is copied from osvbng-vpp without
passing the review bar.**

- **osvbng-vpp** is Apache-2.0 from its first commit (LICENSE file and
  SPDX headers), so the plugin suite carries no GPL history. It
  holds the build
  pipeline, the patch queue, the perf rig and `plugins/` with the
  `bng_` names of ADR 0005, which is back in force. Plugins enter one
  at a time from osvbng-vpp only after passing
  `vpp-dataplane-performance.md` and the plugin guide, rewritten
  where they do not; bng_punt is the first. Fixes made in osvbng-vpp
  during its maintenance life are ported deliberately, by PR, which
  the review bar demands anyway.
- **osvbng-context** is this directory with its history. Both osvbng and
  osvbng-vpp consume it at `context/`, so a plugin session reads the
  same ADRs as a control plane session. A change lands here by PR,
  then the consumers move their pins. It is published with the
  project (ADR 0085).
- **osvbng** keeps the contract, the CP, the UP agent, the driver, the
  committed bindings (generated from the osvbng-vpp submodule's build
  artifacts, ADR 0013 unchanged in substance), the lab and the
  charts. `up/vpp` is gone; `make vpp-build`, `vpp-dev` and
  `vpp-perf` delegate to the submodule; the UP image installs
  `vpp/dist`.
- Submodules are private, so CI checks them out with a repository
  secret holding a fine-grained token with read access to the two
  repos; the worktree rule gains "initialize submodules in every
  worktree".
- Both repos are private until the project is published (ADR 0085
  point 4).

## Consequences

- Clean provenance: neither new repo has a GPL commit in its
  history.
- Every ADR or design change is now two PRs (osvbng-context, then the
  pin bump). v0 accepted the same cost; the index check runs in both.
- The migration replaces issue 59's scope: split (done with this
  ADR), repo bootstrap, the osvbng side (submodules, Makefile,
  Dockerfile.up, bindings script, lab build, CI), and the lab green
  again. Reading osvbng-vpp's newer pipeline fixes into osvbng-vpp is a
  follow-up work item.
- ADR 0023's plan to adapt the driver to osvbng_punt is dropped; the
  driver keeps speaking bng_punt, which is already the versioned
  per-thread layout.

## Alternatives considered

- **osvbng-vpp as the suite (ADR 0023):** superseded, above.
- **Keep everything in the monorepo:** rejected by Brandon; the
  dataplane needs its own cadence and the design memory is shared by
  two repos now.
- **Change osvbng-vpp's license in place:** rejected; a fresh repo
  gives the same license without rewriting history.
