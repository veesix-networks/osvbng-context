# Research note: packages, an installer and in-place updates (distribution outside containers)

Written before implementation, per ADR 0024.

- Issue: osvbng #549
- Phase 1 step or work package: M4 distribution, the first follow-up
  of the v1.0.0 release (bare metal and a VM image)
- Feeds ADRs: 0098

## Question

osvbng v1 is published as two container images, two charts and the
CLI binary (ADR 0093). An operator who runs neither Kubernetes nor
Docker has nothing to install, and nobody has a way to move a running
box from one version to the next short of pulling new images. v0 had
all three pieces outside containers (a VM image, an installer, a
signed upgrade) and each failed its users in a way the code explains.
This note records what v0 shipped and why it failed, what a v1 box
consists of, and what an install and an update must guarantee, so the
ADR can choose the base distribution, the package format, the hosting,
the VM image's place and the installer's form.

## Sources read

- osvbng `v0` branch at e9721825: `scripts/quick-setup.sh`,
  `scripts/qemu/deploy-vm.sh`, `scripts/qemu/packer/osvbng.pkr.hcl` and
  its six provisioning scripts, `.github/workflows/qemu-build.yml`,
  `docker/osvbng.service`, `pkg/upgrade/` (runner.go, manifest.go,
  plan.go, chain.go, version.go, health.go and the outlines of stage,
  signature, snapshot, swap, supervise, drift, journal, quarantine),
  `release/artifacts.yaml`, `release-keys/README.md`,
  `tests/41-upgrade-tier-a-v2/README.md` and scenario 05.
- v0's issues and pull requests: #268 (the install hangs), #139 (the
  image missing from a release), #425 (first-time UX, open), #31 (the
  first curl pipe fix), #413 (set -e death in deploy-vm.sh), #332,
  #334, #336, #338 and #375 (the upgrade pipeline's history).
- osvbng main at ba029e57: `docker/Dockerfile`, `docker/Dockerfile.up`,
  `docker/up-entrypoint.sh`, `docker/frr-daemons`,
  `docker/frr-restart.sh`, `deploy/box/` (compose file, env.example,
  README), `.github/workflows/release.yml`, `scripts/lab-sync.sh`,
  `internal/dataplane/vpp/launch.go`, the flags of `cmd/osvbng-cp` and
  `cmd/osvbng-up`, `cmd/osvbng/main.go`.
- osvbng-vpp at 74c6ae6: `build/Dockerfile.builder`,
  `build/inner-build.sh`, `build/glue-plugins.sh`, and VPP v26.06's
  own packaging in the build tree (`src/pkg/debian/control.in`,
  `vpp.postinst`, `vpp.service`, `src/scripts/version`) with the debs
  the build leaves in `build-root`.
- ADR 0012, 0015, 0022, 0025, 0038, 0048, 0049, 0086, 0088, 0093.

Not read as text, and so not relied on: the dpkg, apt and systemd
manuals (no man pages on the build host). What this note says of them
is listed under "To prove on the test VM" and becomes true only there.

## What v0 shipped

### The VM image

Packer (`osvbng.pkr.hcl`) started from Debian 12's generic cloud
image, 20 GB, and ran six scripts as root over SSH:

- install-deps.sh: build tools and headers, a hugetlbfs line in fstab,
  a GRUB command line with 1024 2 MiB hugepages, `iommu=pt
  intel_iommu=on`, `net.ifnames=0`; cloud-init's network config
  disabled and a static netplan for eth0.
- install-vpp.sh: stock VPP from fd.io's packagecloud repository at
  `DATAPLANE_VERSION`, through `curl | bash` of packagecloud's setup
  script; `vpp.service` disabled.
- install-frr.sh: FRR from deb.frrouting.org, `frr-stable`, unpinned;
  `/etc/frr/daemons` and `frr.conf` linked into `/etc/osvbng`.
- install-osvbng.sh: `osvbngd` and `osvbngcli` into `/usr/local/bin`,
  the plugin `.so` files into VPP's plugin directory, the templates
  into `/usr/share/osvbng`, the release public key into
  `/etc/osvbng/release-keys`, upgrade state under `/var/opt/osvbng`.
- configure-services.sh: sysctls, `osvbng-config.service` (a oneshot
  that rendered VPP's and FRR's configuration before either started),
  a drop-in over `vpp.service` (namespace, `ExecStartPost` waiting 60 s
  for the API socket), a replacement `frr.service` (the package's unit
  made an ordering cycle with VPP's), `osvbng.service`.
- cleanup.sh.

The result was compressed to `osvbng-debian12.qcow2.gz` and uploaded
to the release by a `workflow_dispatch` job on a hosted runner without
KVM (TCG; its own header says a local build is "much faster and
preferred").

What went wrong, from the code and the issues:

- The image was not part of the release. It was a manual dispatch per
  version, so `releases/latest/download/osvbng-debian12.qcow2.gz`
  answered 404 whenever a release had no upload (#139; the answer in
  the issue: "I will continue uploading the qemu to the most recent 5
  releases").
- Nothing in the image was a package. The plugins were loose `.so`
  files built against one VPP and dropped into the directory of
  whatever `vpp` deb apt installed; FRR was whatever `frr-stable` held
  on the build day. Two images of one osvbng version could differ.
- Two network scripts were piped into a root shell at build time.

### The installer

`curl -sL https://v6n.io/osvbng | sudo bash` ran quick-setup.sh, which
installed libvirt and whiptail with apt, downloaded deploy-vm.sh from
the main branch and ran it. deploy-vm.sh (1052 lines of bash) is a
whiptail wizard on the hypervisor: pick the NICs to pass through, the
memory per NUMA node, the vCPUs, the management bridge; write GRUB,
sysctl, hugepage, THP, vfio and irqbalance settings on the host;
download the qcow2; define the VM with CPU pinning.

Why it froze (#268, "something related to curl and bash together is
causing the UI to not get past the Ok prompt"; closed by telling users
to download the script and run it):

- The wizard and the script share a standard input. Under `curl |
  bash` the shell reads its program from the pipe, so the wizard's
  keyboard is not the terminal. #31 patched it with `exec < /dev/tty`
  in January; #268 was reported in April with that line present. The
  root cause was never written down, and the remedy was documentation.
- No step has a timeout. `apt-get install` (without
  `DEBIAN_FRONTEND=noninteractive`, so a debconf prompt can wait for
  ever), `curl` of a multi-gigabyte image, `gunzip`, `update-grub`,
  `virsh define`: each runs until it returns.
- No progress. The download is a static "Downloading osvbng image..."
  infobox over a `curl --progress-bar` whose output the box hides.
- No log. A failed step leaves nothing to send to a maintainer.
- `set -eu` with no trap: an unexpected non-zero exit ends the script
  silently in the middle of the wizard (#413 was one: a host without
  SMT).
- Not resumable. Answers live in shell variables; a rerun asks
  everything again, and `create_vm` on an existing VM offers to
  destroy it.
- It always fetched `main`'s script and the `latest` image, so the
  installer and the image it installed were never versioned together.
- It installs a VM on a hypervisor. There was no bare-metal install at
  all; a bare-metal operator used the Docker unit
  (`docker/osvbng.service`, `--privileged`).

### The upgrade

`osvbngcli upgrade plan|apply|rollback|status` over a tarball
(`pkg/upgrade`, about 3,700 lines without tests, #332 to #375):

- The tarball holds a manifest (schema 2), the artifacts and optional
  pre and post hooks. Each artifact has a path, a SHA-256, a mode and
  owner, and `requires_restart` (`osvbngd`, `vpp`, `both`, `none`).
  `release/artifacts.yaml` listed them: the two binaries, nine plugin
  `.so` files, the templates.
- A detached signature over the tarball bytes (`cosign-v1-raw`: an
  ECDSA, RSA-PSS or Ed25519 signature, base64, verified in Go against
  `/etc/osvbng/release-keys/cosign.pub`). A tarball that fails is
  moved to a quarantine directory.
- `plan` is the dry run: verify, extract to a staging directory,
  cross-check every hash, report drift (a file on disk that is not
  what the previous manifest installed) and the restarts.
- `apply` is fourteen journalled stages: stage, verify, parse, drift,
  the partial-apply guard (a journal that did not end in `completed`
  or `rolled_back` refuses a new apply without `--force-retry`),
  snapshot of every file about to be replaced, pre hook, suspend the
  unit's `Restart=`, stop the daemon, swap each artifact by rename,
  regenerate VPP's and FRR's configuration and restart VPP when the
  plan needs it, start the daemon, wait for health, commit the
  manifest, prune snapshots, post hook.
- Health is systemd's ActiveState plus the daemon's own state file
  (`/run/osvbng/state`: state, a sequence that must advance, the
  version that wrote it), with a 60 s limit and a 30 s stall limit. A
  failure at or after the swap rolls back from the snapshot by itself.
- Stepwise chains: a manifest may name the one version it applies on
  top of, with that version's signed manifest inside the tarball.

What worked, and is worth keeping: the dry run that does everything
but change the box; verifying before any change; a journal that makes
an interrupted apply visible and refuses to stack another on it; a
snapshot taken before the first change and restored by the tool, not
the operator; health read from the daemon's own readiness, stamped
with the version, so the old process's last word is not taken for the
new one's; every `systemctl` call bounded by a timeout.

What did not:

- It updated osvbng's own files only (its "Tier A"). VPP, FRR and
  every other package were out of scope (the manifest parser refuses
  `deb_packages` by name as Tier B, which was never built). An update
  that needed a newer VPP was a new image.
- The plugins were separate `.so` files over a stock VPP, so a plugin
  change needed a VPP restart (#334) and nothing tied a plugin to the
  VPP ABI it was built for.
- Subscribers did not stay up. Scenario 05 gives one IPoE session 120
  s to come back after the upgrade and prints the outage; the daemon
  restart was a control plane and dataplane-driver restart in one
  process.
- The suite never ran in CI and its first scenario did not pass:
  `tests/41-upgrade-tier-a-v2/README.md` says the harness "does not
  currently reach osvbngd state=ready" (the unit's RuntimeDirectory
  was removed on stop, taking VPP's API socket; the daemon bound eth0
  into VPP whatever the configuration said) and "Local-only by design"
  because the runners had no KVM. The pipeline's correctness on a real
  systemd host rested on unit tests over a fake command runner.
- One key, no rotation ("not implemented today"); the chain
  coordinator was an interface without an implementation; the post
  hook's failure was a warning.
- The scenarios were bash scripts with assertions in them.

## What a v1 box consists of

From the images and the compose file, the things a host must hold:

| Piece | Where it comes from today | Notes for a host install |
| --- | --- | --- |
| `osvbng-cp`, `osvbng`, `yangtree` | static Go binaries, `docker/Dockerfile` | No library dependency. The CP takes flags only (listeners, `-data`, `-redis`, `-shard`); its configuration is the datastore. |
| Redis | `redis:7-alpine` beside the CP | The per-subscriber lock (ADR 0031). Nothing durable. |
| `osvbng-up` | static Go binary, `docker/Dockerfile.up` | Launches VPP itself (ADR 0015, `launch=true`), in VPP's own session, and adopts a VPP it finds running (ADR 0022). |
| VPP 26.06, patched | `make vpp-build`: nine patches (`vpp/patches`), eight osvbng plugins compiled into the tree (`glue-plugins.sh`), `make pkg-deb` in an Ubuntu 24.04 builder | Four debs are installed: `libvppinfra`, `vpp`, `vpp-plugin-core`, `vpp-plugin-dpdk`. The osvbng plugins are inside `vpp-plugin-core`. |
| FRR 10.7.1 | deb.frrouting.org, suite `frr-10.7` for noble, pinned `10.7.1-0~ubuntu24.04.1`, with `frr-pythontools` | Started by the entrypoint under watchfrr in the `dataplane` namespace, never by the agent (ADR 0038); `docker/frr-daemons` and `docker/frr-restart.sh` are ours. |
| The UP's supervisor | `docker/up-entrypoint.sh` under tini | Reads the cpuset, creates the namespace, starts FRR pinned to the main core, runs the agent in a respawn loop. An agent that exits is started again while VPP keeps forwarding. |
| Node settings | environment of the UP container (`deploy/box/env.example`) | Node id, logical UP, CPUs, ports (`role:pci-address` for DPDK, `interface:role` for a kernel interface), hugepage size and budget, log level. |
| Host preparation | `deploy/box/README.md`, by hand | Hugepages at boot; CPUs kept from the host (`isolcpus` or `CPUAffinity`); for a ConnectX port the `mlx5_ib` and `ib_uverbs` modules; for an Intel port vfio-pci and the IOMMU (not proven under compose). |
| Capabilities | compose: NET_ADMIN, SYS_ADMIN, IPC_LOCK, SYS_NICE, NET_RAW, `/dev/net/tun`, `/dev/vhost-net`, memlock unlimited | On a host the unit runs as root; the list is what a hardened unit may keep. |

Facts that shape the packaging:

1. **The VPP debs are built on Ubuntu 24.04 and every lab suite, the
   scale run and the hardware runs used that userland.**
   `Dockerfile.builder` says why: "debs built against another distro's
   glibc and library sonames do not install". Another distribution is
   a second builder, a second FRR repository and a second column of
   proof.
2. **The VPP debs carry no osvbng version.** `src/scripts/version`
   gives `26.06-release` for any build of the v26.06 tag, whatever
   patches and plugins went in. dpkg cannot tell two osvbng builds of
   VPP apart, an update cannot say whether VPP changed, and a
   dependency cannot name the build a given agent needs. The version
   needs an osvbng part (a change in osvbng-vpp's build).
3. **Installing the `vpp` deb enables and starts `vpp.service`** with
   `/etc/vpp/startup.conf`, and its postinst runs `sysctl --system`
   over an `80-vpp.conf` that sets hugepages. On an osvbng box the
   agent launches VPP, so the stock unit must never start: masked
   before the deb is unpacked, and the sysctl file overridden or the
   postinst's knob (`VPP_INSTALL_SKIP_SYSCTL`) set.
4. **The agent restart that keeps subscribers up is proven in one
   shape only**: a supervisor loop that respawns the agent, with VPP
   in its own session outside the agent's lifetime (`make lab-sync`:
   rename the new binary into place, SIGTERM the agent, wait for the
   "dataplane epoch started" line; tests/49's restart cases). A
   systemd unit whose main process is the agent would have systemd
   kill VPP with the rest of the unit's control group when the agent
   exits. The proven shape carries over if the unit's main process is
   the same supervisor.
5. **A plugin fix is a VPP restart.** The plugins are in
   `vpp-plugin-core`; VPP loads them at start. An update that changes
   the VPP debs stops forwarding for the restart (seconds, then the CP
   gives the sessions back) unless the box is one of a resilience
   group and the group is moved first. An update must say which kind
   it is before it starts.
6. **The CP's stores have no format version.** Nothing under
   `internal/cp` stamps the journal or the configuration store with a
   version, so nothing can refuse an older CP started on a newer CP's
   data. A rollback of the CP is safe only while the formats are
   unchanged; the first format change needs the stamp before it ships.
7. **Neither daemon exposes a readiness answer for a host tool.** The
   charts probe the CP's SCi port with a TCP connect and have no probe
   for the UP. What exists: the CP's gNMI state (`/system/components`,
   `/user-planes`), the agent's log line per dataplane epoch, VPP's
   PID.
8. **The CLI has no terminal dependency.** `go.mod` carries
   `golang.org/x/sys` and no TUI, pty or terminal library.
9. **The dev box has KVM** (`/dev/kvm`, the `vbng-lab` runner's host),
   so a VM can be built and booted in the release job, which v0's
   hosted runner could not.

## Requirement ledger

Brandon's requirements for this work (2026-12-08) and what the
existing ADRs impose on it.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| PKG-1 | A release publishes everything a box installs from, built by release.yml from the tag: no artifact is uploaded by hand | v0 #139 | done | release.yml dispatched without publish, run 48218375532 (2026-12-09): the debs, the signed bundle and the VM image |
| PKG-2 | The dataplane a box installs is the patched VPP with the osvbng plugins of that release, and the package system can tell one release's build from another's | fact 2, ADR 0012 | done | tests/56-host-packages (the dry run's package list) |
| PKG-3 | FRR is installed at the version the release was tested with | ADR 0038 point 2 | done | tests/56-host-packages (the install from the bundle alone) |
| PKG-4 | The CP and the UP install separately and together: one box, a pair, a UP at a site with the CP elsewhere | ADR 0086 | done | TestAControlPlaneOnlyHostTakesItsOwnPackages |
| PKG-5 | Nothing installed needs Docker or Kubernetes to run | ADR 0086 | done | tests/56-host-packages "Installing Started The Control Plane And No Dataplane" |
| PKG-6 | Installing the packages never starts a dataplane the agent did not launch | fact 3, ADR 0015 | done | tests/56-host-packages "Installing Started The Control Plane And No Dataplane" |
| INS-1 | The installer never waits without bound: every step has a timeout | Brandon, v0 #268 | done | TestAStepThatHangsEndsAtItsLimit |
| INS-2 | Every step shows progress while it runs | Brandon | done | TestAStepThatHangsEndsAtItsLimit |
| INS-3 | Every step writes to a log file, and a failure names the step, the reason and the log | Brandon | done | TestAnUnattendedInstallOfABox, TestAFailedStepIsContinuedByTheSameCommand |
| INS-4 | The installer can be interrupted at any step and rerun: a completed step is not repeated and an answer is not asked twice | Brandon | done | TestARerunContinuesAtTheStepThatFailed, TestAFailedStepIsContinuedByTheSameCommand |
| INS-5 | The installer's prompts read the terminal it was started on and work on a serial console; nothing is piped into a shell | v0 #268 | done | TestPromptsOnATerminal, TestInputThatEndsIsAnErrorNotAWait, TestAnInterruptAtAQuestionEndsTheInstall, tests/56-host-packages on the serial console |
| INS-6 | An install with every answer supplied up front asks nothing | the VM image, CI | done | TestAnUnattendedInstallOfABox |
| INS-7 | An automated install driven through a pty runs in CI | Brandon | done | TestPromptsOnATerminal, in the PR gate |
| INS-8 | A step that needs a reboot (hugepages, isolated CPUs on the kernel command line) says so, and the install continues after it | deploy/box README | done | TestAnUnattendedInstallOfABox |
| UPD-1 | A patch or minor version is applied in place by one command, with no manual step | Brandon | done | TestAPatchUpdateRespawnsTheAgentAndKeepsVPP |
| UPD-2 | An update is verified against the project's release key before anything on the box changes | v0 pkg/upgrade | done | TestABundleThisHostCannotUseIsRefusedBeforeAnyChange |
| UPD-3 | Every update has a dry run that reports the versions, what restarts and whether forwarding stops, and changes nothing | Brandon | done | TestPlanReportsAndChangesNothing |
| UPD-4 | Every update can be rolled back by one command to the version before it | Brandon | done | TestADataplaneUpdateNeedsTheOperatorsWord |
| UPD-5 | An update whose health check fails rolls back by itself | Brandon | done | TestAnUnhealthyControlPlaneRollsBackByItself |
| UPD-6 | An update carries pre and post hooks, verified with it | Brandon | done | TestHooks |
| UPD-7 | Subscribers stay up across an update that does not change the dataplane: VPP's PID is the same before and after | Brandon, ADR 0022 | done | TestVPPRestartingUnderAnAgentUpdateIsAFailure, tests/56-host-packages "An Update Replaces The Control Plane And The Agent With Subscribers Online And VPP Kept" |
| UPD-8 | An update that restarts the dataplane says so in the dry run and is refused without the operator's explicit word | ADR 0049 | done | TestADataplaneUpdateNeedsTheOperatorsWord |
| UPD-9 | An update interrupted part way is visible afterwards and the next one is refused until it is rolled back or finished | v0 pkg/upgrade | done | TestAnUnfinishedUpdateBlocksTheNextUntilRolledBack |
| UPD-10 | The update's VM suite runs in CI, on the release | v0 tests/41 README | done | the nightly, which a `v*` tag starts |
| UPD-11 | Containers and Helm keep updating by image tag | Brandon | n/a | unchanged by this work |
| IMG-1 | The VM image is built from the release's own packages by the same install code, never by a second set of scripts | v0 Packer scripts | done | TestAMachineImageIsThePackagesAndTheNodeFinishesTheInstall, tests/58-host-image |
| DEP-1 | A bundle carries every package its debs need above the cloud image, at the versions of a pinned snapshot, and nothing a reviewed list does not name | ADR 0126 point 2, osvbng #851 | done | TestTheListDecidesWhatABundleHolds, tests/56-host-packages "Every Package Of The Bundle Is Installed And Held" |
| DEP-2 | Install and update take every package from the bundle and reach no archive | ADR 0126 point 5 | done | TestAnUnattendedInstallOfABox, tests/56-host-packages "A Bundle Whose Dependencies Differ Is Applied With No Network By Its Own Update Command" |
| DEP-3 | An update adds, upgrades and removes dependencies as the new bundle says, and a rollback, by command or by itself, restores the earlier set whole | ADR 0126 point 5 | done | TestTheBundlesDependenciesAreAddedUpgradedRemovedAndRolledBack, TestAnApplyThatFailsTakesBackWhatItAdded, tests/56-host-packages "A Bundle Whose Dependencies Differ Is Applied With No Network By Its Own Update Command" |
| DEP-4 | The bundle's packages are held, so only `osvbng update` changes them | ADR 0126 point 3 | done | TestTheBundlesDependenciesAreAddedUpgradedRemovedAndRolledBack, tests/56-host-packages "Every Package Of The Bundle Is Installed And Held" |
| DEP-5 | A host whose Debian base is older than a bundle needs is refused before anything changes, naming what is missing | ADR 0126 point 4 | done | TestABaseTooOldIsRefusedBeforeAnythingChanges, tests/56-host-packages "A Bundle That Needs A Newer Debian Base Is Refused Before Anything Changes" |
| DEP-6 | A bundle is applied by its own release's update command when that release is later than the host's | ADR 0126 point 8 | done | TestALaterBundleIsHandedToItsOwnCommand, TestTheCommandHandsALaterBundleToItsOwn, tests/56-host-packages "A Bundle Whose Dependencies Differ Is Applied With No Network By Its Own Update Command" |
| DEP-7 | An agent that would start VPP with another configuration than the running one read reports a dataplane restart pending | ADR 0126 amendment point 1 | done | TestRestartPendingFollowsTheLaunchedSettings |
| DEP-8 | The source of every Debian package the image and the bundle carry is published with the release, at the versions shipped | ADR 0126 point 7 | done | release.yml "Build the VM image", deploy/deb/sources.sh |

## Options left open, and what the research says

Each is Brandon's; the ADR records the choice.

**The base distribution.** Ubuntu 24.04 LTS is what the VPP debs are
built on and what every suite has run (fact 1), and FRR publishes
10.7.1 for it. Debian 12, v0's base, has an older glibc than the
builder: the existing debs do not install there, so it means a second
VPP build and a second FRR pin per release, with no lab or hardware
proof behind it. Supporting both doubles the release's build and the
install proof. Checked on 2026-12-08: VPP's supported-platforms page
(s3-docs.fd.io, 26.06 and 27.02, identical) says "package
installation on the following recent LTS releases" of Debian and
Ubuntu and names no version; v26.06's Makefile has a branch for
trixie; deb.frrouting.org's `frr-10.7` suite holds 10.7.1 for trixie
(`10.7.1-0~deb13u1`), bookworm and noble. So Debian 13 is a builder
change and a re-proof, not a port.

**Debs, v0's signed tarballs, or debs with an update bundle.** The
dataplane is already debs and FRR comes as debs, so a tarball of loose
files would sit beside a package database that owns half the box,
which is the split that kept v0 from ever updating VPP. Debs give
dependencies that name exact versions (the agent on the VPP build it
was compiled against, the FRR pin), one database to ask what is
installed, file ownership and clean removal. Debs alone do not give
what v0's tarball did: a signature checked before anything changes
(a `.deb` downloaded from a release is unsigned), a dry run in the
operator's terms, pre and post hooks outside maintainer scripts, a
health check, a rollback the tool performs. A bundle gives those and
keeps the debs: one signed archive per release holding that release's
debs, a manifest and the hooks, applied by a tool that installs the
set with dpkg, checks health and reinstalls the previous set when the
check fails.

**Hosting.** Release assets need nothing new: release.yml already
uploads to the GitHub release. An apt repository adds a host, a
repository key and its custody, and a second update path (`apt
upgrade`) that has no health check and no rollback and would restart
nothing or everything depending on maintainer scripts; unattended
upgrades would then move a BNG without the operator. The bundle can
carry FRR's debs at the tested version (FRR is GPL, redistribution
with source offer is allowed), which removes the third-party
repository from the install and from every update; what is left to
the network is the distribution's own archive for common libraries.

**The VM image.** Built by booting the distribution's cloud image
under KVM in the release job and running the installer unattended
(INS-6, IMG-1), it is a by-product of the installer and cannot be
built before it. v0's Packer scripts duplicated the install in a
second form and drifted.

**The installer's form.** v0's failure was a full-screen wizard in
bash reading a shared standard input, with unbounded steps. A Go
installer in the `osvbng` binary is versioned with the release it
installs, can bound every step with a context, and is testable through
a pty. A line-oriented wizard (a question, a default, Enter) works on
a serial console, an IPMI serial-over-LAN session and under `script`,
and needs no new dependency (fact 8); a full-screen TUI needs a
terminal library and a terminal that supports it. What it must ask is
what `deploy/box/env.example` holds: the role (CP and UP, UP only, CP
only), the node id and logical UP, the CP's address for a UP alone,
the ports (each NIC shown with its driver, PCI address and link, given
a role and DPDK or kernel), the CPUs for VPP, the hugepage size and
count. Everything else is the configuration datastore's and is not the
installer's to ask.

## To prove on the test VM

Stated from experience, not from text read for this note; each is a
test before the design relies on it:

- dpkg replaces a running executable by rename, so a running agent
  and VPP are untouched by installing a newer deb until something
  restarts them.
- A maintainer script that restarts nothing leaves the unit running
  the old binary until the update tool acts.
- `dpkg -i` of a set at an older version, with the downgrade allowed,
  is a rollback that leaves the database consistent.
- `dpkg --verify` reports a packaged file changed on disk (drift).
- A unit whose main process is the supervisor loop keeps VPP in the
  unit's control group across an agent respawn, and stops VPP with the
  unit.
- A masked `vpp.service` stays stopped through the deb's postinst.
- Hugepages and isolated CPUs set on the kernel command line through a
  `/etc/default/grub.d` drop-in survive a kernel update.

## v0 behavior and audited defects

"What v0 shipped" above. The defects the rewrite must not reproduce:
an artifact uploaded by hand (#139); an installer that shares its
input with the shell (#268), has unbounded steps, no log and no
resume; loose plugin files over a VPP from another build; FRR
unpinned; an update that cannot touch VPP or FRR; an update suite
outside CI whose first scenario did not pass; one release key with no
rotation; lab assertions in bash scripts.

## Oracles and real equipment

The oracle for "subscribers stay up" is bngblaster's session and
traffic-flow counters across the update, as in tests/49's restart
cases, with VPP's PID read before and after. Hardware: the installer's
NIC list must show the three families the charts support (mlx5 on its
kernel driver, Intel on vfio-pci, virtio and other kernel interfaces
under af_packet). Only mlx5 and af_packet are proven outside
Kubernetes today (deploy/box README); vfio waits for the X520 host.

## No-lock-in and resilience answers

- A second access protocol or transport: untouched; the packages
  carry the programs whole.
- A non-VPP UP: the UP package depends on a dataplane package set;
  another dataplane is another dependency, and the update manifest's
  "dataplane restarts" is a property of the set, not of VPP by name.
- Hardcoded policy: whether an update may restart the dataplane is the
  operator's (UPD-8), never the tool's.
- Resilience: an update is per box. On a member of a resilience
  group, a dataplane-restarting update is safe when the group is
  active elsewhere; the dry run reports the box's groups and their
  state from the CP, and the docs give the order for a pair (backup
  member first, switch, then the other). The CP of a pair updates one
  box at a time under the lease (ADR 0090). What survives: sessions on
  the UP across an agent restart (ADR 0022); the CP's journal across a
  CP restart (ADR 0011).

## Exit

The exit of osvbng #549: the pty install test in the PR gate, and on
the test VM and in the release job an install, an update with
subscribers online, a dry run, a rollback and a failed-health
rollback, each a Robot case.
