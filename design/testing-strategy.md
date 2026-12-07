# Testing strategy

Living doc. Governs how osvbng is tested at every layer, the coverage
policy, and where each kind of test runs. Standing constraint: CI
minutes are rationed (CLAUDE.md); everything heavier than the smoke
gate runs locally, v0-style.

## Layers

1. **Unit and in-process integration (`make test`, runs in CI).**
   Go tests including full CP-to-agent association exercises over
   bufconn (see internal/agent/agent_test.go: sync, live apply, sweep,
   epoch takeover, journal recovery). Fast, deterministic, no
   containers. This layer carries the correctness burden for the
   kernel packages.
2. **Software integration (compose, local).** `deploy/compose/`: CP
   and mock-UP containers associating over a network, seeded desired
   state. Proves packaging, flags, container wiring and multi-process
   behavior without a dataplane. Grows CPRi and admission-pipeline
   rigs as they land.
3. **Dataplane integration (containerlab, local only).** The v0
   discipline carried forward: containerlab topologies under `tests/`
   with the VPP UP image, bngblaster as traffic oracle, FRR cores.
   Every suite is Robot Framework in v0's layout
   (`tests/<nn>-<name>/<nn>-<name>.robot` with shared keywords in
   `tests/common.robot`, `tests/osvbng.robot`, `tests/bngblaster.robot`,
   run by `make lab suite=<nn>-<name>`); a shell script carries no
   assertion (Brandon, 2026-10-17, after three suites landed as bash).
   The ported v0 robot suites are the M1/M2 parity yardstick (initial
   plan). Never in GitHub Actions.
4. **Soak and performance (local rigs, later).** Storm reconnect
   soaks, session-scale, punt-policer verification. Designed when M2
   hardening starts.

## The two cycles (ADR 0063)

Layer 3 runs in two cycles that are not the same rig.

- **Development, per change, under five minutes.** The lab stands:
  `make lab-up suite=<nn-name>` runs a suite with `tests/rf-run.sh
  --keep` (`KEEP_LAB=1`) and without its `slow` cases and leaves the
  topology up with the state the cases made. Then edit, `make
  lab-sync` (host-built osvbng-cp, osvbng, yangtree and osvbng-up copied
  into the running cp and up containers; the CP container restarted
  on its bound data, the UP agent sent SIGTERM so the entrypoint's
  loop respawns the new binary while VPP keeps forwarding and is
  adopted, ADR 0022; a plugin `.so` from `make vpp-dev` copied and
  VPP restarted), `make lab-case suite=<nn-name> case=<glob>` for the
  one case that proves the change, and `go test` of the package
  touched. `make lab-down suite=<nn-name>` destroys the topology and
  its host bridges. On a standing lab the shared keywords skip the
  deploy, the CP data wipe, the coverage reset and harvest and the
  suite-level teardown; a setup that does more than deploy asks `Lab
  Is Standing` and returns. A case with a wait over fifteen seconds
  by design carries `[Tags]    slow`.
- **Release, nightly on main and on a `v*` tag, never per PR.** The
  dev box is a self-hosted runner (`osvbng-lab`, ADR 0053's shape);
  `.github/workflows/nightly.yml` builds VPP and the images on the
  host from the checked-out commit, runs every suite but the
  hardware hosts' own, checks the full coverage column against the
  baseline and opens the bump as a PR, keeps the logs fourteen days
  and destroys every lab afterwards. hw.yml runs `make vpp-perf` and
  the debug build on the hardware hosts on a tag and by dispatch; the
  figures go into the as-built records by the session that cuts the
  release.
- **The merge gate** is hosted CI green plus the issue's own cases
  green on the standing lab, named in the PR body with the run's log;
  a PR on a shared path (the pipeline core, the driver, the agent,
  the shared keyword files) also runs and names the suite most likely
  to break. A red nightly on main is the first work of the next
  session.

## Coverage policy: a ratchet toward 100 percent (ADR 0027)

Dead code never merges (`make dead-check`: deadcode and staticcheck
U1000, zero findings) and per-package statement coverage never drops
below `coverage-baseline.txt` in the osvbng repo (`make cover-check`).
The baseline has a unit column and a full column that merges the lab
profiles; since ADR 0063 both are checked by the nightly on the dev
box runner with every suite's profile present, not on a PR, and the
bump `make cover-update` writes is the nightly's PR. It moves only up,
by PR; 100 is the floor once a package reaches it.

- **Everything authored counts**: kernel packages, cmd wiring, log
  paths, the VPP driver. Generated packages (`gen/`,
  `internal/dataplane/vpp/binapi/`) are excluded by path.
- **Lab runs produce coverage**: the lab images are built with
  `go build -cover` and the topology mounts a `GOCOVERDIR`, so the
  code that only runs against a dataplane is measured by the labs
  that exercise it.
- **Exclusions are markers with reasons**: `// covskip: <reason>` on
  the first line of a block that no input can reach. Never for a
  branch that is merely untested.
- **Behavior tests, still**: the ratchet counts statements, the
  reviewer reads assertions. A test that executes a line and asserts
  nothing is a review failure whatever the number says. The TR-459
  call flows and the ported v0 robot suites remain the completeness
  metric the number cannot replace.
- **Closing the gap** happens package by package in dedicated PRs,
  each from a measurement, never one giant test PR.

## Rules of thumb

- Every bug fix lands with the test that would have caught it.
- Tests assert observable behavior (dataplane contents, wire
  messages, journal records), not internals; the Mock dataplane is
  the standing conformance double for reconciliation behavior.
- Storm/scale claims need a rig, not an argument; numbers get
  recorded here with the command that produced them.
