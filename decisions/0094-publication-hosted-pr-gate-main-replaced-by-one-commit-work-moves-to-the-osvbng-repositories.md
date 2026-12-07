# ADR 0094 - Publication: the PR gate on hosted runners, main replaced by one commit, work moves to the osvbng repositories

- Status: Accepted; points 1 and 3 amended 2026-12-07 (below)
- Date: 2026-12-07
- Deciders: Brandon

## Context

ADR 0085 point 4 publishes the new code with a fresh history into the
osvbng repositories, the old code on a `v0` branch, when Brandon says
so. On 2026-12-07 he did, once the rename (ADR 0092), the DCO gate and
the release workflow (ADR 0093) are in and a nightly is green. Four
things about how were open.

Every workflow runs on our own runners (ADR 0053 and its amendment of
2026-11-27), because a private repository pays for hosted minutes. On
a public repository a pull request from a fork would run its code on
the dev box, which holds the labs, the build volumes and the runners
of three repositories. Hosted runners cost nothing on a public
repository. osvbng already requires approval before an external
contributor's workflows run.

osvbng's main carries a ruleset that refuses a force push and takes
changes only through a pull request and the merge queue; organisation
administrators may bypass it. Its `v0` branch is one commit behind
main (the README note of osvbng #517). osvbng-vpp's and
osvbng-context's `v0` equal their main.

## Decision

**The repositories open with the PR gate on hosted runners, main as
one fresh commit, and the work in the osvbng repositories from then
on.**

1. **CI.** In the published repositories `ci.yml`, the PR gate,
   runs on GitHub's hosted `ubuntu-latest` with no secrets. The
   nightly, `hw.yml` and `release.yml` stay on our runners and start
   only from a schedule, a push to main or a tag, a dispatch, or the
   `hw` label, which only a writer can add and which is put only on a
   pull request from a branch of the repository, never a fork's. This
   amends ADR 0053 for the published repositories; while the
   repositories are private, nothing changes.
2. **main.** Each repository's `v0` branch is first brought up to its
   main. Then main is replaced by one commit holding the new tree,
   with no parent, pushed under the administrators' bypass of the
   ruleset. The ruleset stays as it is for every later change. The
   `v0` branch keeps the old history and its releases v0.1 to v0.16.0.
3. **Where work happens.** From publication on, osvbng, osvbng-vpp
   and osvbng-context are the working repositories. The runners are
   registered there under `osvbng-` labels, the submodule URLs and
   runner labels in the tree move with them (ADR 0092 point 3 ends),
   the Docker Hub secrets of the release workflow are set there, and
   vbng, vbng-vpp and vbng-context are archived read only. References
   to their issues and pull requests ("vbng #634") stay as written.
4. **When.** After the rename, the DCO gate and the release workflow
   have merged and the closing nightly is green. The osvbng-vpp and
   osvbng-context README notes (#39, #33) merge before their `v0`
   branches move. v1.0.0 is tagged in osvbng right after main is
   replaced. The box README states that a vfio-pci port under compose
   is not yet proven; the X520 suite that proves it follows as a 1.0.x
   release.

## Consequences

- No fork's code ever reaches our hosts, and the gate costs nothing.
- The PR gate on a hosted runner does not reach `context/` and `vpp/`
  through a deploy key; once public they are fetched like any public
  submodule.
- The force push is one deliberate act per repository, by an
  administrator, recorded here; anyone with a clone of the old main
  finds the same commits on `v0`.
- The private repositories' history (issues, pull requests, reviews)
  stays readable in the archive and is not published.

## Alternatives considered

- **Every workflow on our runners with approval required:** one
  careless approval runs untrusted code on the dev box.
- **One commit on top of v0's history, through the merge queue:** no
  bypass is needed, but main's history stays v0's, which ADR 0085
  point 4 decided against.
- **The private repositories as upstream, mirrored on each release:**
  two places to keep in step, and outside contributors would send
  their pull requests somewhere the work does not happen.
- **Waiting for the X520 suite:** holds the release on one host's
  network route for a path the README can state honestly.

## Amendment of 2026-12-07: the runners moved as they were

Brandon, after publication: the runners move to the osvbng
repositories exactly as they ran for vbng, the same hosts, user,
directories, names and labels (`vbng-ci`, `vbng-lab`, `vbng-hw`), and
the PR gate stays on the dev box's `vbng-ci` runner, one per
repository, as ADR 0053's amendment of 2026-11-27 set it. Point 1's
hosted gate and point 3's `osvbng-` labels are withdrawn. A pull
request from a first-time external contributor waits for a
maintainer's approval before any workflow runs, which the osvbng
repositories already require; the `hw` label stays a writer's.
