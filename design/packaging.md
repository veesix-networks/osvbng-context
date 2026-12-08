# Packages, the release bundle, updates and the installer

Design for osvbng #549, satisfying ADR 0098, from
research/packaging-install-update.md (the PKG, INS, UPD and IMG
ledger). A living document: "As built" says what exists, "To build"
what does not yet.

## The pieces and their order

ADR 0098 point 12: the Debian move, the packages, the bundle and
`osvbng update`, the installer, the VM image, the docs.

| Piece | State | Where |
| --- | --- | --- |
| Debian 13 as the base of the VPP build and the UP image | Built, in suite proof | osvbng-vpp `build/`, osvbng `docker/Dockerfile.up` |
| The four debs | Built, installed on a VM by hand | osvbng `deploy/deb/` |
| The bundle format, its signature, the release tool | Built, unit tested | osvbng `internal/bundle`, `cmd/bundle` |
| `osvbng update plan, apply, rollback, status` | Built, unit tested, run on a VM by hand | osvbng `internal/hostupdate` |
| release.yml builds the debs and the signed bundle | Written, not run | osvbng `.github/workflows/release.yml` |
| The CP's data format stamp | To build | the CP's store |
| `osvbng install` | To build | - |
| The VM image | To build | - |
| The VM suite (install, update, rollback, in Robot) | To build | - |

## As built

### The Debian move

osvbng-vpp's builder is `FROM debian:13`; the image tag and the work
and ccache volumes carry `debian13` in their names
(`osvbng-vpp-builder:v26.06-debian13`, `osvbng-vpp-work-debian13`,
`osvbng-vpp-ccache-debian13`). `make install-dep` of VPP v26.06 runs
on trixie unchanged.

Each VPP deb is repacked at the end of the build with
`+osvbng<yyyymmddhhmm>.<commit>` appended to its version: the UTC
time and short hash of the last osvbng-vpp commit that touched
`patches/`, `plugins/` or `build/` (`build_revision` in
`build/builder.sh`, the repack in `build/inner-build.sh`). The
exact-version `Depends` between the debs are rewritten with it. The
version VPP reports (`show version`) is untouched.

The UP image is `FROM debian:13` with FRR `10.7.1-0~deb13u1` from
FRR's trixie repository. VPP's postinst is told to skip
`sysctl --system` (`VPP_INSTALL_SKIP_SYSCTL`): Debian's sysctl exits
non-zero where the container build cannot write the hugepage keys,
which Ubuntu's did not.

### The packages

`deploy/deb/build.sh <version> <out>` builds four debs with
`dpkg-deb`:

| Package | Version | Holds | Depends |
| --- | --- | --- | --- |
| `osvbng` | the release | `/usr/bin/osvbng`, `/usr/bin/yangtree` | - |
| `osvbng-cp` | the release | `/usr/bin/osvbng-cp`, `osvbng-cp.service`, `/etc/osvbng/cp.env` | `osvbng (=)`, `redis-server` |
| `osvbng-up` | the release | `/usr/bin/osvbng-up` | `osvbng-dataplane` |
| `osvbng-dataplane` | its content | `/usr/lib/osvbng/up-supervisor` (docker/up-entrypoint.sh, the same file), `/usr/bin/frr-restart`, `/usr/share/osvbng/frr-daemons`, `osvbng-up.service`, `/etc/osvbng/up.env`, a preinst that masks and stops `vpp.service` and `frr.service` | the VPP debs and `frr`, `frr-pythontools` at exact versions |

`osvbng-dataplane`'s version is the later of two revisions, both
`yyyymmddhhmm.hash`: when its own inputs last changed (the
supervisor, FRR's files, the unit, `up.env`, the preinst, the FRR pin
in `deploy/deb/frr-version`) and the VPP debs' build revision. A
release that changes none of them ships the same package, so the
update plan shows no user plane restart. The build needs the commit's
full history and refuses a shallow one.

Files under `/etc` are conffiles. No maintainer script starts, stops
or restarts a daemon, and none calls `systemctl daemon-reload`: the
update tool does, after dpkg.

`osvbng-up.service`: `ExecStartPre` copies our `frr-daemons` over
`/etc/frr/daemons` (the frr package's conffile; ours runs the daemons
in the `dataplane` namespace under `frr-restart`); `ExecStart` is the
supervisor; `EnvironmentFile=/etc/osvbng/up.env`. The CPUs are the
unit's `CPUAffinity`, written as a drop-in: the supervisor reads its
own affinity as it reads the container's cpuset.

### The bundle

`internal/bundle`. A tar of `manifest.json`, `debs/<file>`,
`hooks/pre`, `hooks/post`. The manifest: `schema` (1), `version`,
`base` ("debian13"), `arch`, `data_format`, `packages` (name,
version, file, sha256), `hooks` (the two digests). `Extract` refuses
an entry outside that layout, a non-regular file, a second manifest,
a file the manifest lacks or the bundle lacks, and any digest that
does not match.

The signature is Ed25519 over the line `osvbng release bundle v1`
and the SHA-256 of the bundle's bytes, base64, in `<bundle>.sig`.
`Verify` passes when any trusted key made it. Trusted keys are the
ones compiled into the binary (`internal/bundle/keys.go`) and every
`/etc/osvbng/release-keys/*.pub`. The directory is not populated by a
package: it is for a rotated key or a self-builder's own. This is
narrower than ADR 0098 point 8's wording ("installed under"), since a
built-in key needs no file.

`cmd/bundle keygen` prints a pair. `cmd/bundle create` reads the
private key from `OSVBNG_RELEASE_KEY` and never writes an unsigned
bundle. FRR's debs come from `deploy/deb/fetch-frr.sh`, which lets
apt in a `debian:13` container resolve what an install of the pinned
FRR takes from FRR's repository: `frr`, `frr-pythontools` and
`libyang3`.

### osvbng update

`internal/hostupdate`, wired in `cmd/osvbng` before the CLI's own
verbs (it is not a client of the CP). State in
`/var/lib/osvbng/update`: `journal.json`, `staging/`,
`current.bundle` and `previous.bundle` with their signatures.

A host's role is which of `osvbng-cp` and `osvbng-up` dpkg holds.
From a bundle it takes `osvbng` always, `osvbng-cp` on a control
plane, and every other package on a user plane. A package whose
installed version differs is a change; the restart follows from the
changed names: `osvbng-cp` the control plane, `osvbng-up` the agent,
anything else the user plane (which subsumes the agent).

`apply`: verify, extract and check, compare with dpkg, refuse a user
plane restart without `--restart-dataplane` (exit 3), pre hook,
journal `started`, mask `vpp.service` and `frr.service` when the user
plane changes, one `dpkg --install --force-confold --force-downgrade`
of the changed debs, `systemctl daemon-reload`, journal `installed`,
the restarts with their health checks, keep the bundle (current
becomes previous), journal `completed`, post hook. Any failure after
the journal's first write reinstalls the bundle kept as current and
ends `rolled-back`, or `rollback-failed` when that fails too or no
bundle is kept. An apply over a journal that is neither `completed`
nor `rolled-back` is refused.

Health, each bounded at 60 s and polled each second:

- The control plane: `systemctl is-active osvbng-cp.service`, then
  `osvbng show /system/state/converged` answering true.
- An agent update: SIGTERM to `osvbng-up` (`pkill -x`), then a new
  agent process, the line "dataplane epoch started" in the unit's
  journal since the signal, and VPP's process (`pgrep -x vpp_main`)
  the same as before. A changed VPP process ends the wait at once.
- A user plane restart: `systemctl restart osvbng-up.service`, then
  VPP running, an agent, and the same journal line.

`rollback` reinstalls `previous.bundle` (or `current.bundle` after an
update that stopped half way), refuses when the bundle's
`data_format` is lower than the stamp in `/var/lib/osvbng-cp/FORMAT`,
and swaps the two kept bundles, so a second rollback goes forward.

Every command runs through one seam (`System.Run`) with a timeout:
queries 30 s, dpkg 10 min, a restart 2 min, a hook 5 min.

## Proven on the test VM (2026-12-08, by hand)

Debian 13 genericcloud under KVM on the dev box, 4 vCPU, 6 GB, two
extra virtio NICs as `access0` and `core0` under af_packet, the bundle
signed with a throwaway key in `/etc/osvbng/release-keys`. Each line
is a claim the research note listed as unproven.

- `apt-get install ./debs/*.deb` with the two units masked first
  installs all eleven debs and their Debian dependencies; `vpp` and
  `frr` stay masked and inactive; nothing of osvbng is started.
- `osvbng-cp.service` serves; a configuration (tests/01's) commits;
  `osvbng-up.service` holds the supervisor, FRR's daemons, the agent
  and VPP in one control group and the UP associates.
- VPP's process name is `vpp_main`.
- An update of the three Go packages: the CP and the agent replaced
  and healthy, VPP's PID unchanged, exit 0.
- dpkg replaces a running executable by rename: the old agent and CP
  ran on until the tool restarted them.
- `dpkg --verify` reports the edited `up.env` and FRR's files as
  drift.
- A release whose `osvbng-cp` exits at once: unhealthy after 60 s,
  the previous release reinstalled with the downgrade allowed, the
  database consistent, VPP's PID unchanged, journal `rolled-back`.
- A bundle with one byte changed is refused at the signature.
- `systemctl restart osvbng-up` is a user plane restart (a new VPP
  PID) and the UP re-associates; `systemctl stop` leaves no VPP, no
  FRR and no agent; a start after it comes back by itself.

Found there and fixed: no `daemon-reload` after dpkg replaced a unit
file; the rollback target after a self rollback was the release
already running; matching VPP by command line also matched a shell
that mentioned it.

Measured there: dpkg took three minutes to install the three Go debs
while the host's disk was busy with a nightly, and twelve seconds a
minute later. dpkg's timeout is ten minutes.

Not proven: an update with subscribers online, a DPDK port on a host
install, the GRUB drop-in across a kernel update.

## To build

- **The format stamp** (ADR 0098 point 7). The CP writes `FORMAT`
  (one integer) in its data directory when it creates it, refuses to
  start on a higher one, and release.yml reads the number for the
  manifest from the same constant.
- **`osvbng install`** (point 9). The same apply path as an update,
  from "nothing installed": verify, the distribution's dependencies
  through apt, the debs, then the host steps. It must keep the
  installed bundle as `current.bundle`, so the first update has
  something to roll back to (today a host installed by hand has
  not). Steps, each bounded, logged and recorded in a state file:
  preflight, bundle, packages, node answers, host preparation (the
  GRUB drop-in, modules, vfio), `cp.env` and `up.env` and the
  CPUAffinity drop-in, units, final check. The pty test drives the
  prompts over an executor that records.
- **The VM image** (point 10) and **the VM suite** (point 11): the
  hand run above as Robot cases under KVM, on the nightly and the
  release, with bngblaster on the access NIC for UPD-7.
- **The hardware suites on the Debian base** before any release
  carries packages.

## Ledger mapping

| Id | Code | Test |
| --- | --- | --- |
| PKG-1 | release.yml "Build the packages and the bundle" | the release run |
| PKG-2 | osvbng-vpp build/inner-build.sh, deploy/deb/build.sh | the VM suite |
| PKG-3 | deploy/deb/frr-version, fetch-frr.sh, the exact Depends | the VM suite |
| PKG-4 | the role rule in hostupdate.stage | TestAControlPlaneOnlyHostTakesItsOwnPackages |
| PKG-5 | the units | the VM suite |
| PKG-6 | dataplane.preinst, hostupdate.install | the VM suite |
| UPD-1 | hostupdate.Apply | TestAPatchUpdateRespawnsTheAgentAndKeepsVPP |
| UPD-2 | bundle.Verify, hostupdate.stage | TestABundleThisHostCannotUseIsRefusedBeforeAnyChange |
| UPD-3 | hostupdate.Plan | TestPlanReportsAndChangesNothing |
| UPD-4 | hostupdate.Rollback | TestADataplaneUpdateNeedsTheOperatorsWord |
| UPD-5 | hostupdate.revert | TestAnUnhealthyControlPlaneRollsBackByItself |
| UPD-6 | hooks in Apply and commit | TestHooks |
| UPD-7 | restartAndCheck's agent case | TestVPPRestartingUnderAnAgentUpdateIsAFailure, the VM suite |
| UPD-8 | ErrDataplaneRestart | TestADataplaneUpdateNeedsTheOperatorsWord |
| UPD-9 | the journal | TestAnUnfinishedUpdateBlocksTheNextUntilRolledBack |
| UPD-10 | - | the VM suite, to build |
| INS-1 to INS-8, IMG-1 | to build | to build |
