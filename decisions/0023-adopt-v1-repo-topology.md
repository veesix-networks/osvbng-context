# ADR 0023 - Adopt the v0 three-repo workflow: osvbng-vpp and osvbng-context as submodules

- Status: Superseded by 0025 (same day; the workflow is kept, the repos are new)
- Date: 2026-10-16
- Deciders: Brandon
- Supersedes: 0005 (restored by 0025)
- Amends: 0004, 0012, 0013

## Context

v0 settled its repository workflow in osvbng-context ADR 0001: three
public repos, with the main repo consuming the other two as
submodules. osvbng-vpp holds every VPP plugin plus the containerized
build that produces VPP and the plugins as one versioned artifact
set, with a patch queue and a Clocks/Packet rig. osvbng-context holds
ADRs, design notes, the working rules, the queue and the spec corpus.
`git clone --recursive` yields code, plugins and decisions in one
working set. Brandon's instruction on 2026-10-16: osvbng takes advantage
of that workflow and of everything fixed in v0 since, rather than
carrying its own copies.

osvbng's copies have already diverged. `up/vpp/build` differs from
osvbng-vpp's pipeline in every script; `up/vpp/plugins/bng_punt` is
a renamed fork of osvbng_punt whose API message set is identical
(capabilities, enable/disable, policer, registration and stats dumps)
and whose shared-memory layout differs in a handful of fields.
osvbng-vpp has moved on: its punt plugin now carries the versioned
header and the one-ring-per-thread layout that the osvbng fork was made
for, and it holds fixes osvbng lacks (punt enablement resolved through
the session interface, session interfaces parented on their
encapsulation, the HQoS S-VLAN aggregate tier). The eight other
plugins osvbng planned to import one by one are already there, built
together, with history.

Both shared repos are public. osvbng-vpp has an external contributor
(an af_packet TPID fix). osvbng consumes the suite as a built artifact
over binapi and shared memory, never by copying source into this
tree, so none of that repository's source enters it.

## Decision

**osvbng adopts v0's topology. osvbng-vpp is the VPP build and plugin
suite for osvbng, consumed as the `vpp/` submodule and its artifact set;
osvbng-context is consumed as the `context/v1` submodule for v0's
design memory, spec corpus and dataplane notes. All VPP plugin and
build work lands in osvbng-vpp. osvbng carries no plugin source and no
VPP build pipeline of its own.**

- `up/vpp` is removed: the build scripts, the patch queue copy, the
  perf rig copy and the bng_punt fork. `make vpp-build`, `vpp-dev`
  and `vpp-perf` delegate to the submodule; `Dockerfile.up` installs
  the debs from `vpp/dist`.
- Plugin names stay `osvbng_*`. ADR 0005's `bng_` rename map is
  superseded; v0 and osvbng drive the same suite, so the prefix is not
  worth the churn.
- Go bindings are generated from osvbng-vpp's build artifacts, into
  the same place ADR 0013 chose (`internal/dataplane/vpp/binapi`),
  from the `.api.json` the submodule's pipeline produces at the pinned
  commit. The driver speaks osvbng_punt's shared-memory protocol and
  refuses a version it was not built for, as today.
- Anything osvbng needs from a plugin is a versioned, capability-
  advertised addition to osvbng-vpp, made by PR there, under its
  public-repo rules. The "plugins serve any control plane" rule in
  osvbng-vpp's guide is now load-bearing: v0 and osvbng drive the same
  suite. The osvbng additions to the plugin guide (node-local handles stay
  node-local, the affinity header, the layout) go into osvbng-vpp's
  CLAUDE.md by PR; `up/vpp/plugins/CLAUDE.md` goes with the fork.
- osvbng's own `context/` stays in this repo (ADR 0001). osvbng docs cite
  v0 designs and the shared spec corpus by path under `context/v1/`,
  and osvbng's duplicate RFC texts are retired in favor of that corpus as
  they are touched.
- Submodules are pinned by commit and bumped deliberately, with the
  v0 `bump-submodules` discipline: a plugin change merges in
  osvbng-vpp first, then the pin moves here, then the lab proves the
  pair.

## Consequences

- One plugin suite, fixed once. The eight plugin imports in the
  parity plan become pin bumps and driver work.
- The migration is phase 1 step 0b, before the config component: add
  the submodules, delete `up/vpp`, redirect the Makefile and
  Dockerfile, regenerate the bindings, adapt the driver's shared-
  memory client to osvbng_punt's header, and run the layer-3 lab
  green again. Any bng_punt delta worth keeping (the descriptor
  layout, the egress ring header) is offered to osvbng-vpp by PR
  before the fork is deleted, not copied silently.
- Plugin work is public from now on. The public-repository rules
  apply to every osvbng-vpp PR: no internal references, nothing that
  reads as machine-generated, project voice. osvbng-vpp needs a
  LICENSE file, Apache-2.0.
- The lab build script reads `vpp/dist`; the perf rig is the
  submodule's.
- v0 is in maintenance, so a plugin protocol change made for osvbng that
  v0's Go client cannot read (the shared-memory layout, for instance)
  is versioned and v0 moves its pin when it is ready, never forced.

## Alternatives considered

- **Keep the in-tree fork (today):** rejected by Brandon; two diverging
  copies of the suite, every fix made twice.
- **A new osvbng-vpp repo:** rejected; a third copy of the same suite
  with none of the history or fixes.
- **Moving osvbng's design memory into osvbng-context now:** rejected;
  the two ADR series would collide.
