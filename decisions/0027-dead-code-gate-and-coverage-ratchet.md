# ADR 0027 - Dead-code gate and a coverage ratchet toward 100 percent

- Status: Accepted (2026-10-16, Brandon: "ratchet makes sense");
  point 3 amended by 0063 (2026-11-24: `cover-check` leaves `make ci`
  and hosted CI; the nightly on the dev box runner checks both
  columns with every lab profile and opens the baseline bump as a PR)
- Date: 2026-10-16
- Deciders: Brandon
- Supersedes: the "Coverage policy: meaningful, not 100 percent"
  section of design/testing-strategy.md (that doc is edited in the
  same change; the rest of it stands)

## Context

The testing strategy set 85 percent as the working bar for kernel
packages and said a regression gate would arrive once numbers
stabilized. Nothing enforced any of it: `make cover` measured two
packages, CI measured none, and the bar lived in prose. Measured on
2026-10-16 over the whole tree, with every test in the tree counting
toward every package:

| Package | Statements covered |
| --- | --- |
| cmd/osvbng-cp, cmd/osvbng-up | 0 |
| internal/dataplane, mock, settings | 0 |
| internal/dataplane/vpp | 64 |
| internal/cp/ipoe, cp/pipeline, contract | 66 to 72 |
| internal/cp, cp/gnmi, cp/component, cp/system | 77 to 84 |
| internal/agent, cp/config, cp/dhcpv4, cpri, journal | 85 to 88 |
| internal/cp/bus | 96 |
| internal/cp/ipam, internal/logging | 100 |

The same pass found eight functions no product code reaches
(reported by `deadcode`), one of them also unexported and unused
(reported by staticcheck's U1000). Dead code is uncovered code that
no test can honestly cover, and it is the first thing a ratchet
toward 100 percent has to be rid of.

Two things made 100 percent seem wrong when the strategy was
written: generated code, and the parts of the tree that only run
against a real dataplane (the VPP driver's binapi client, VPP launch,
the cmd/ wiring). Both now have an answer. Generated code is not
authored here and is excluded by path. The dataplane-only code runs
in the containerlab labs on the box, and Go's build-time coverage
(`go build -cover`, `GOCOVERDIR`) lets a lab run produce profiles the
same way a unit run does.

## Decision

**Dead code never merges, and per-package statement coverage never
drops below the committed baseline. The baseline moves only upward,
by PR, and 100 is the floor once a package reaches it.**

1. **Dead-code gate.** `make dead-check` runs `deadcode ./...`
   (golang.org/x/tools) and `staticcheck -checks U1000 ./...`, both
   pinned in `make tools`, and fails on any finding. deadcode runs
   without `-test`: a function only a test reaches is dead product
   code, and counting it as covered would defeat the ratchet. The
   gate is in `make ci`.
2. **Baseline file.** `coverage-baseline.txt` at the repo root holds
   one row per package: the package path, its unit coverage and its
   full coverage, each a percentage to two decimals. Unit coverage
   is what `go test -coverpkg=./... ./...` measures. Full coverage
   merges the unit profile with the lab profiles (point 4). Both
   numbers are statement coverage over the package's own statements,
   from a profile merged by block: a block counts as covered when
   any run covered it.
3. **Ratchet.** `make cover-check` fails when any package's measured
   unit coverage is below its baseline unit column, when a package
   with statements is missing from the baseline, or when a baseline
   row names a package that no longer exists. Hosted CI runs it on
   every PR. Locally, when lab profiles are present, the full column
   is checked the same way; `make cover-check` after a lab run is the gate
   for the full column, and it runs before a push the same as
   `make ci`. A measured value above the baseline is reported, never
   a failure; the PR that raised it carries the one-line baseline
   bump (`make cover-update` rewrites the file from the last
   measurement), and review treats a bump as the test evidence it
   is. The baseline is never lowered: a test that covers a branch
   only sometimes is a nondeterministic test, fixed where it is
   found, not papered over in the baseline.
4. **Lab coverage counts.** The lab images build the agent and the
   CP with `go build -cover`, the topology mounts a `GOCOVERDIR`
   into the cp and up1 containers, and a lab run leaves its profiles
   under the measurement directory, where `make cover-check` converts them
   with `go tool covdata textfmt` and merges them with the unit
   profile. This is how the VPP driver's binapi client, the launch
   path and the cmd/ wiring reach 100. Processes must exit through
   `main` for the runtime to write counters, so the labs stop the
   agent and the CP with SIGTERM, which both already handle; a
   SIGKILL case contributes nothing and expects nothing.
5. **Exclusions.** Only the marker `// covskip: <reason>` on the
   first line of a block removes that block from the denominator,
   and only for a defensive branch no input can reach (an error a
   mocked dependency cannot return, an exhaustive switch's default).
   A reason is mandatory and the reviewer reads it. A branch that is
   merely untested gets a test, never a marker. Generated packages,
   `gen/` and `internal/dataplane/vpp/binapi/`, are excluded by path
   because they are not authored here; `go test -cover` still
   instruments them, the ratchet ignores them.
6. **Closing the gap.** Package by package, in dedicated PRs, each
   starting from a measurement: measure, write the behavior tests
   that cover what is uncovered, bump the baseline row, merge. No
   single giant test PR. The order is the coverage table above from
   the bottom, cmd/ and the dataplane selector first since they
   need the lab plumbing of point 4 anyway.
7. **osvbng-vpp** (the C plugins) follows the Go tree, with gcov in the
   VPP test harness; that is its own ADR in that repo when the Go
   tree is at 100.

## Consequences

- Every PR carries its own coverage: a new package arrives with a
  baseline row, a new branch arrives with its test or its reviewed
  marker. The coverage number is no longer a report, it is a gate.
- `make ci` gains `dead-check` and `cover-check`; `cover-check`
  re-runs the unit suite instrumented, some ten seconds, and the
  dead-code tools need a Go build the first time on a runner.
  staticcheck installs from its prebuilt release; deadcode has no
  prebuilt release and installs by `go install` behind a cache keyed
  on its pinned version, so the compile happens once per bump.
- Measurement needs `go tool covdata`, which the 1.25.0 toolchain
  the module pinned does not build on demand; the module moves to
  the current 1.25 patch.
- Eight dead functions are deleted now, with the tests that were
  their only callers.
- The 85 percent bar and the "cmd wiring and log paths excluded"
  carve-out are gone. Log paths are code; they get covered.
- Behavior tests remain the test style (testing-strategy, rules of
  thumb): the ratchet counts statements, the reviewer still reads
  what the test asserts. A test that executes a line and asserts
  nothing is a review failure whatever the number says.
- The lab-produced column can only be checked where the labs run,
  so hosted CI gates the unit column and the box gates the full
  column. A PR that only hosted CI has seen can still regress
  lab-covered code; the next `make cover-check` on the box catches it, and
  the standing rule that labs run before a push holds.

## Alternatives considered

- **Keep the 85 percent bar and add a floor gate for it:** rejected
  by Brandon; a fixed bar is a number nobody moves, a ratchet is a
  direction.
- **A single global percentage:** rejected; a big well-covered
  package hides an empty small one, and the per-package view is
  what tells a session where to work next.
- **Total coverage from lab runs committed as a profile:** rejected;
  a profile is tied to source positions and rots on the first edit.
  The baseline holds numbers, the lab produces the profile on demand.
- **Fail when measured coverage exceeds the baseline, forcing the
  bump:** rejected for now; it turns every incidental improvement
  into a required file edit and makes a flaky branch fail CI in both
  directions. Revisit if baselines are found lagging.
- **deadcode with `-test` (tests as roots):** rejected; it hides
  exactly the code the ratchet would otherwise falsely count.
- **golangci-lint with unused enabled:** rejected; one more tool
  with its own config to pin, when the two underlying checkers run
  directly in two lines.
