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
| Debian 13 as the base of the VPP build and the UP image | Merged (osvbng-vpp #44, osvbng #551) after every lab suite and both hardware hosts' suites on it | osvbng-vpp `build/`, osvbng `docker/Dockerfile.up` |
| The four debs | Built, installed on a VM by hand | osvbng `deploy/deb/` |
| The bundle format, its signature, the release tool | Built, unit tested | osvbng `internal/bundle`, `cmd/bundle` |
| `osvbng update plan, apply, rollback, status` | Built, unit tested, run on a VM by hand | osvbng `internal/hostupdate` |
| release.yml builds the debs and the signed bundle | Written, not run | osvbng `.github/workflows/release.yml` |
| The CP's data format stamp | Built, unit tested, run against a real CP | osvbng `internal/cp/dataformat` |
| `osvbng install` | Built, unit tested with a pty, run on a VM over a terminal | osvbng `internal/hostinstall` |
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

## The format stamp, as built

`internal/cp/dataformat.Check(dir)`, called in `cmd/osvbng-cp` before
the journal opens: a directory without `FORMAT` is stamped with
`Current` (1), a stamp above it is refused ("written by a later
osvbng"), anything else that is not a positive integer is refused.
Pebble leaves the file alone in its directory (a CP started twice on
the stamped directory serves both times). The witness mode does not
stamp. release.yml passes the number to `bundle create` as a literal
beside a comment naming the constant.

## osvbng install, as built

`internal/hostinstall`, wired in `cmd/osvbng` beside `update`.

**The engine** (`engine.go`). A `Step` is a name, a time limit and a
function that is safe to run again. `Runner.Run` runs the steps not
recorded done: it prints `[n/5] name`, a dot every five seconds while
the step runs, `ok` or `FAILED`; a failure names the step, the reason
and the log and says the same command continues. A step that outlives
its limit is abandoned with "it did not finish in <limit>" whether or
not it honours its context. After each step the state file
(`/var/lib/osvbng/install-state.json`: the answers, the steps done,
the bundle they were done from) is replaced by rename. A different
bundle clears the steps and keeps the answers.

**The questions** (`wizard.go`). `Prompter.Ask` prints a question with
its default, reads one line, explains a refused answer and asks
again; input that ends is an error at that question. `Ask` fills only
the answers still empty. `ReadHost` lists the interfaces from sysfs
(name, driver, PCI address, state) and marks the one the default
route leaves by, which is shown and never offered. An interface on
`mlx5_core` is offered as a DPDK port by its PCI address or as a
kernel interface; every other one is a kernel interface. Hugepages
are asked only when a DPDK port was chosen.

**The answers** (`answers.go`): role (`box`, `cp`, `up`), `node_id`,
`logical_up`, `cp` (the control plane's address when it is not on
loopback: where a `cp` listens, where an `up` connects), `ports`
(role, device, kind), `cpus`, `hugepage_size`, `hugepages`.
`Validate` refuses by field; `--answers` reads them as JSON.

**The steps** (`steps.go`), every command through the update
package's `System` and every path under a root, so they run whole in
tests:

1. check the host and the bundle: root, the signature, the bundle's
   contents, its base and architecture against the host's, each
   kernel port's interface present, each DPDK port's device bound to
   `mlx5_core` or `vfio-pci` (any other driver is refused: binding is
   not automated).
2. install the packages: mask `vpp.service` and `frr.service` for a
   user plane, `apt-get update`, `apt-get install` of this role's
   debs from the extracted bundle, `systemctl daemon-reload`, keep
   the bundle as `current.bundle` (`Updater.KeepInstalled`).
3. write the node's settings: `up.env` whole, the `CPUAffinity`
   drop-in, and `cp.env` for a control plane alone (the SCi and the
   CPRi on the address given, gNMI on loopback).
4. prepare the host: `/etc/default/grub.d/osvbng.cfg` with
   `isolcpus=<cpus>` and the hugepage parameters, `update-grub`, a
   reboot flagged when `/proc/cmdline` lacks any of them, and
   `mlx5_ib` and `ib_uverbs` loaded now and at boot for a ConnectX
   port.
5. start the services: Redis and the control plane enabled and
   started, the update package's control plane health wait; the user
   plane enabled and not started, since its first start follows the
   first commit.

Two departures from ADR 0098 point 9, both smaller than what it
describes: no oneshot unit finishes the install after the reboot,
because nothing is left to do after it (the units are enabled and
start at boot); and the installer isolates VPP's CPUs with
`isolcpus`, the first of the two ways deploy/box's README names.

**Proven on the test VM (2026-12-09)**, a fresh Debian 13 guest, over
`ssh -tt`: the questions answered with two defaults and four typed
answers; five steps ok, the package step printing its dots; `up.env`,
the affinity drop-in and the GRUB drop-in as designed; the same
command again printing five "done earlier"; with the state removed
and standard input empty, an error at the first question and exit 1;
after a configuration commit and the reboot, `isolcpus=1-3` on the
command line, both units active, the UP associated, VPP's main thread
on CPU 1; `osvbng update status` showing the kept bundle.

## To build

- **The VM image** (ADR 0098 point 10): Debian 13's cloud image
  booted under KVM in release.yml, `osvbng install --answers` with a
  role and no node of its own is not a thing the installer has yet;
  the image needs a "packages only" run (steps 1 and 2) so whoever
  boots it runs the node's questions.
- **The VM suite** (point 11): the two hand runs as Robot cases under
  KVM, on the nightly and the release, with bngblaster on the access
  NIC for UPD-7.
- **vfio-pci binding** in the installer, with its hardware proof on
  the X520 host.
- **release.yml's bundle step** run for real, by a dispatch without
  publish.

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
| INS-1 | Runner.runOne, the limits in steps.go | TestAStepThatHangsEndsAtItsLimit |
| INS-2 | the beat in Runner.runOne | TestAStepThatHangsEndsAtItsLimit |
| INS-3 | the log in Runner.Run, `logged` | TestAnUnattendedInstallOfABox, TestAFailedStepIsContinuedByTheSameCommand |
| INS-4 | State, Runner.Run, Ask filling only empty answers | TestARerunContinuesAtTheStepThatFailed, TestAFailedStepIsContinuedByTheSameCommand |
| INS-5 | Prompter | TestPromptsOnATerminal, TestInputThatEndsIsAnErrorNotAWait |
| INS-6 | --answers | TestAnUnattendedInstallOfABox |
| INS-7 | the pty in engine_test.go | TestPromptsOnATerminal, in the PR gate |
| INS-8 | Installer.prepare, RebootNeeded | TestAnUnattendedInstallOfABox |
| IMG-1 | to build | to build |
