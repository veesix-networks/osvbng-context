# ADR 0012 - VPP built from pinned source with a maintained patch queue

- Status: Accepted
- Date: 2026-08-08
- Deciders: Brandon

## Context

v0 consumed prebuilt VPP packages pinned to exact versions. That pin
discipline existed because ABI drift between package rebuilds caused
silent plugin crashes, but it also meant upstream VPP bugs could never
be fixed at the source: every VPP issue became a workaround in osvbng v0
code or a wait for upstream. The VyOS precedent
(vyos-vpp-patches, see reference-repos.md) shows the working middle
path: pinned upstream plus a reviewed patch series applied at build,
a fork-without-forking.

## Decision

**osvbng builds VPP itself, from the pinned upstream tag (currently
v26.06), with a patch queue in `up/vpp/patches/` applied in order
before the build.** The bng_/cgnat/l2gw plugins build against that
exact patched tree in the same pipeline, so dataplane and plugins are
one versioned artifact set and the v0 ABI-drift class is structurally
gone.

- Patches are first-class tree citizens: numbered
  (`NNNN-short-name.patch`), reviewed like code, each with a header
  block stating the problem it fixes, the upstream issue/gerrit link,
  and an Upstream-Status (submitted, merged-in-future-release,
  local-only with justification).
- **Upstream-first policy:** fixes that can go to fd.io go to fd.io
  (VPP is Apache-2.0; contributing dataplane fixes discloses nothing
  of osvbng and shrinks the queue on every bump). Local-only patches
  need a stated reason.
- VPP version bumps re-apply the queue: drop what merged upstream,
  rebase what did not; the bump PR lists the disposition of every
  patch. A bump is not done until the queue is clean and the plugins
  rebuild.
- Builds run on the remote build machine per the standing rule (never
  locally); the build script clones the pin, applies the queue,
  builds VPP and plugins, and emits the UP image plus artifacts.
  CI never compiles VPP (minutes policy).

## Consequences

- Upstream VPP bugs become patches with provenance instead of
  workarounds buried in our code; when 26.06 misbehaves, we fix
  26.06.
- We own rebase cost at every VPP bump, bounded by the
  upstream-first policy keeping the queue short.
- The UP image is fully reproducible from (VPP tag, patch queue,
  plugin tree), which the qualified-hardware and support story both
  need: a customer report names one artifact hash, not a matrix of
  package versions.
- The `refs/vpp` study clone (reference-repos.md) doubles as the
  rebase workbench.

## Amendment (2026-08-08): build host is this workstation, containerized

v0's remote build machine no longer exists (the QEMU dev VM is gone,
and osvbng writes its pipeline fresh rather than porting that VM's
provisioning scripts). Decision: **builds run on
Brandon's workstation inside a build container** (VPP deps + ccache
volume; docker run produces the artifact set), after the 2026-08-08
disk cleanup freed the workspace (~42G available). The pipeline stays
host-agnostic so a dedicated build box can take over later by running
the same container. CI still never compiles VPP.

## Alternatives considered

- **Prebuilt fd.io/distro packages (v0's model):** cannot patch,
  ABI surprises between rebuilds, bugs wait on upstream cadence.
- **A real fork of VPP:** drifts irrecoverably within a few
  releases; the patch queue forces every divergence to stay small,
  named and justified.
- **Vendoring VPP into the monorepo:** bloats the tree with Apache
  code we do not modify wholesale; the pin plus queue conveys the
  same information in kilobytes.
