# ADR 0063 - Two development cycles: a minutes-long loop on a standing lab per change, the full lab, coverage and hardware cycle nightly and on release

- Status: Accepted (2026-11-24, Brandon, at the end of the CGNAT issue
  4 session; the shape as he stated it, the points below as built)
- Date: 2026-11-24
- Deciders: Brandon
- Amends: 0024 (point 6, the merge gate), 0027 (point 3, where the
  ratchet runs), 0053 (the dev box joins the runners, perf on release)

## Context

ADR 0024 point 6 set the merge gate as the lab suites on self-hosted
runners, a green per-PR tier required to merge, and ADR 0027 point 3
put the coverage ratchet on every PR with the full column checked on
the box after a lab run. In practice, by the four CGNAT sessions of
November 2026, a change cost this:

- tests/build-images.sh rebuilt both images for every source fix,
  minutes each, because the only way a binary reached a lab was an
  image.
- Every suite run deployed its topology, ran every case from the
  start and destroyed the lab: ten to twenty minutes for a suite,
  whatever the one case the fix was for.
- The ratchet refused a lab profile from a build older than a file it
  covers, so a one-line fix in a file a lab profile covers forced
  every suite whose profile the full column needs to run again
  before `make ci` would pass (the kernelnet row alone needs 24 and
  31). The coverage of a branch a reconciler goroutine reaches by
  timing flipped between runs and hosted CI's run decided (vbng #468
  failed by 0.12 percent on a baseline written from a lucky run).
- The merge gate as written in CLAUDE.md (every covering suite green
  beside the issue's own, the hardware perf inside every budget row,
  the debug build before the hardware) made a day of a change that
  was minutes of editing. vbng #471 merged with suites 36 to 40, 21,
  24 and 31 not rerun on its final images, by Brandon's decision on
  the day, which is this ADR's origin.
- Hosted CI ran 11.5 of its 15 minutes on #468, the ratchet's
  instrumented unit run inside it.

v0 had no lab gate on a PR at all and no coverage number; the labs
were run by hand before a merge when the author thought of it. ADR
0024 over-corrected into a per-PR tier that was never built as a
runner tier and was carried by the sessions instead, by hand, suite
by suite. Neither extreme is the one wanted: the rig that proves a
change must be minutes away, and the rig that proves a release must
be the whole thing, and they are not the same rig.

## Decision

**Two cycles. The development cycle is edit, `go build` on the host,
the binaries copied into a standing lab's containers and the
processes restarted, the one Robot case that proves the change, and
the unit tests of the package touched: under five minutes, every
change. A PR merges on hosted CI green plus the issue's own cases
green on the standing lab. The release cycle is every suite, the full
coverage column, the hardware perf and the debug build, run nightly
on main and on a release tag by the dev box as a self-hosted runner,
and never per PR.**

1. **The standing lab.** `tests/rf-run.sh --keep` exports `KEEP_LAB=1`
   and the shared keywords honour it: on a lab whose containers are
   running, `Deploy Topology` neither wipes the CP data directory nor
   deploys, `Destroy Topology` captures the logs and leaves the lab,
   the coverage reset and harvest do nothing, and a suite-level
   fixture leaves the lab's processes alone (the teardown's
   `Stop BNG Blaster`, the bridge deletion). A case keeps every
   action of its own, so a case that stops the blaster or restarts a
   member still does. A setup keyword that does more than deploy
   (tests/18's addresses, tests/21 and 23's cluster installs,
   tests/24's VRF device) asks `Lab Is Standing` and returns. The
   rule for a new suite: setup and teardown are the deploy and the
   destroy plus idempotent steps; state a case needs is made by a
   case.
2. **Four targets are the loop.** `make lab-up suite=<nn-name>` runs
   the suite with `--keep` and without the slow cases and leaves the
   lab standing with the state its cases made. `make lab-sync` builds
   osvbng-cp, osvbng, yangtree and osvbng-up on the host, copies them into
   every running cp and up container (`docker cp`), restarts the CP
   container (its data is a host bind, so it resumes its journal) and
   sends the UP agent SIGTERM, which the entrypoint's respawn loop
   answers with the new binary while VPP keeps forwarding and the new
   agent adopts it (ADR 0022). A plugin `.so` from `make vpp-dev` is
   copied the same way and VPP restarted, since a `.so` change needs
   a VPP restart. `make lab-case suite=<nn-name> case=<name>` runs
   one case on the standing lab (Robot's `--test`, a glob). `make
   lab-down suite=<nn-name>` destroys the topology and the host
   bridges it names. The development binary is built without
   `-cover`: the development cycle measures nothing.
3. **Slow cases are tagged.** A case whose wait is over fifteen
   seconds by design (a lease's T1, a retention window, a timer
   floor, a fault window) carries `[Tags]    slow`. `lab-up` excludes
   them; `make lab` and the nightly run them. A new case with such a
   wait is tagged in the PR that adds it, and a wait is never
   shortened below what the spec or the product sets to lose the tag.
4. **The ratchet leaves the PR gate.** `make ci` no longer runs
   `cover-check`, and hosted CI no longer runs the instrumented unit
   suite. The nightly runs `make cover-check` with every suite's lab
   profile present, so the full column is checked against the
   baseline once a day on main. A measured value above the baseline
   is written by `make cover-update` and opened as a PR (`chore:
   bump the coverage baseline from the nightly of <date>`), merged
   like any other. A PR the Actions token opens starts no
   `pull_request` workflow, so the nightly dispatches ci.yml on the
   bump's branch and its checks land on the PR's head commit. A drop
   fails the nightly and is a defect to find
   in the next session, never a baseline edit. The refusal of a stale
   profile stays: on the nightly every profile is from the build it
   measures, so a refusal there is a suite that ran on the wrong
   binary. ADR 0027's ratchet is otherwise unchanged: the baseline
   moves only up, 100 is the floor once reached, markers carry
   reasons.
5. **The nightly on the dev box.** The dev box is a self-hosted
   runner of osvbng alone, in ADR 0053's shape (labels `self-hosted`,
   `osvbng-lab`), under its own runner user with the two read-only
   deploy keys. `.github/workflows/nightly.yml` runs on main at 01:00
   UTC, on a `v*` tag and by workflow_dispatch with a suite list: the
   VPP build and the images on the host from the checked-out commit,
   every suite under tests/ but the ones the hardware hosts own
   (23-hw-x520), the ratchet of point 4, the logs as an artifact for
   fourteen days, every lab destroyed afterwards whatever the
   outcome. The VPP build's work and ccache volumes are named and
   shared by every checkout on the box, so a session's `make
   vpp-build` during the nightly collides with it: the nightly window
   is the box's.
6. **Hardware on release.** hw.yml keeps the `hw` label for a PR that
   needs the NICs and its own nightly suites (22, 23), and gains the
   perf job: on a `v*` tag and by dispatch, `make vpp-perf` on both
   hosts from the release commit, the log as an artifact, the figures
   read into the as-built record by the session that cuts the
   release. The debug build with four workers (`VPP_DEV_BUILD=debug`)
   runs there too. No budget row is measured per PR any more; a
   plugin PR states which rows it touches and the release measures
   them.
7. **The merge gate** (amends ADR 0024 point 6 and ADR 0053's "the
   hardware hosts gate the merge"): hosted CI green (lint, proto
   drift and breaking, build, unit tests, dead code, arch, the ADR
   index, the ledgers, helm) plus the issue's own cases green on the
   standing lab, named in the PR body with the run's log. A PR that
   touches a shared path (the pipeline core, the driver, the agent,
   `tests/common.robot`, `tests/osvbng.robot`) also runs the suite most
   likely to break and names it. Everything else is the nightly's,
   and a red nightly on main is the first work of the next session
   (CLAUDE.md, fix what you find).

## Consequences

- A change is minutes again: the image build leaves the loop, the
  topology deploys once a day, and a case runs alone. The standing
  lab holds the state its cases made, so a later case runs on it as
  it would in the full run.
- A PR can merge with a regression a suite would have caught and the
  nightly catches it the next morning. That is the trade Brandon
  made: a day's exposure on main against a day per change. main is
  not a release; the tag is, and the tag runs the whole cycle.
- Hosted CI shortens by the instrumented unit run, the margin under
  its 15 minute limit widens, and the ratchet's timing flakes stop
  deciding a PR.
- The coverage baseline moves by the nightly's PR, read and merged by
  a session, so a bump is still reviewed evidence (ADR 0027).
- The dev box carries a runner user, its workspace and the nightly's
  hours; the shared VPP build volumes and the root volume's state
  (handoff.md, waiting on Brandon) are the two things a session has
  to know.
- A kept lab is state a session has to remember: `lab-down` before a
  suite with a different topology, and `lab-up` again after a change
  to a topology file or a config the setup binds.
- Every suite's setup is audited once for keep-safety in the PR that
  builds this; the rule in point 1 keeps the next ones safe.

## Alternatives considered

- **Keep the unit column on hosted CI and move only the full column:**
  rejected; the unit column is where the goroutine-timing flakes
  live, it costs the minutes, and the nightly checks it hours later
  on the same code.
- **Images per change through a local registry the lab pulls:**
  rejected; a registry is a second moving part and the image build
  is still the minutes the loop must lose.
- **A per-PR lab tier on the runners, as ADR 0024 wrote it:**
  rejected again, now with the figure: it is what made a day of a
  change, and a tier of "the issue's own suites" is what point 7
  already is, run by the session that can read the result.
- **Robot's own tags for every case's dependencies so any case runs
  alone on a fresh lab:** rejected; the standing lab's state is the
  dependency, made once by `lab-up`, and tagging every case's
  prerequisites is machinery nobody asked for.
- **A keep flag per suite instead of one shared switch:** rejected;
  the shared keywords are where every suite deploys and destroys,
  and one switch in them is the fewest edits and the one rule.
- **Perf per plugin PR as before:** rejected; the figures move with
  the compiler's layout between builds of the same source (handoff
  gotcha of 2026-11-24), so a per-PR figure of an intermediate binary
  proves less than the release binary's.
