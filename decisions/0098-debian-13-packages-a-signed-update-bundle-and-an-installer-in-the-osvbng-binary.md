# ADR 0098 - Debian 13 packages, a signed update bundle and an installer in the osvbng binary

- Status: Accepted; points 4 and 9 amended by ADR 0126 (the bundle
  carries its dependencies, and install and update are offline)
- Date: 2026-12-08
- Deciders: Brandon

## Context

osvbng v1 is published as container images, charts and the CLI (ADR
0093). There is nothing to install on bare metal or as a VM, and no
way to move a running box to the next version. v0 had a VM image, an
installer and a signed upgrade, and each failed its users:
research/packaging-install-update.md records how, from the code. The
image was uploaded by hand and missing from releases; the installer
was a full-screen bash wizard behind `curl | bash` that hung at its
first prompt, with unbounded steps, no log and no resume; the upgrade
swapped osvbng's own files and could never touch VPP or FRR, restarted
VPP for any plugin change, and its VM suite never ran in CI.

The same note lists what a v1 box consists of and nine facts that
shape the packaging: the dataplane is already a set of debs with the
plugins inside, those debs carry no osvbng version, installing the
`vpp` deb starts a stock `vpp.service`, the agent restart that keeps
subscribers up is proven only under the image's supervisor loop, the
CP's stores have no format version, and neither daemon gives a host
tool a readiness answer.

Brandon's requirements (the note's INS and UPD rows): an install of a
handful of steps that never freezes, with a timeout, progress, a log
and a clear error per step, resumable, proven by an automated install
through a pty in CI; patch and minor versions applied in place with
no manual step, each with a dry run, a rollback and a health check
that rolls back by itself; subscribers up across a UP update that does
not change the dataplane.

## Decision

Brandon decided each point on 2026-12-08 (the question tool, two
rounds, after the research note).

1. **The base distribution is Debian 13 (trixie), amd64, and it is the
   only one.** The VPP builder image and the UP image move from Ubuntu
   24.04 to Debian 13 in this work, so a host and a container run the
   same debs and there is one userland to prove. The builder gets a
   new image tag and new work and ccache volumes, never the Ubuntu
   ones rebuilt in place. FRR 10.7.1 is published for trixie
   (`10.7.1-0~deb13u1`) and VPP 26.06's build knows the release. No
   package ships until the nightly's every suite and the hardware runs
   are green on the Debian images.

2. **The unit of install is a deb, and package boundaries are restart
   boundaries.** Built by release.yml with `dpkg-deb`, no debhelper:

   - `osvbng`: the CLI (with `install` and `update`), `yangtree`, the
     release public keys.
   - `osvbng-cp`: `osvbng-cp`, `osvbng-cp.service`, `/etc/osvbng/cp.env`.
     Depends on Debian's `redis-server`.
   - `osvbng-up`: the agent binary and nothing else.
   - `osvbng-dataplane`: the UP's supervisor (the script the image runs
     as its entrypoint, one file for both), `osvbng-up.service`,
     `/etc/osvbng/up.env`, FRR's `daemons` file and restart script.
     Depends on the VPP debs and on `frr` and `frr-pythontools`, each
     at one exact version.
   - The VPP debs (`libvppinfra`, `vpp`, `vpp-plugin-core`,
     `vpp-plugin-dpdk`), whose version gains an osvbng part: the date
     and short hash of the last osvbng-vpp commit that touched
     `patches/`, `plugins/` or `build/`. Two releases with the same
     dataplane have the same VPP debs, and dpkg sees a changed one as
     newer.

   A maintainer script never starts, stops or restarts a daemon.
   `osvbng-dataplane` masks `vpp.service` and `frr.service` before
   their debs are unpacked: the agent launches VPP (ADR 0015) and the
   supervisor starts FRR (ADR 0038), on a host as in the image.

3. **`osvbng-up.service` runs the supervisor, not the agent.** Its main
   process is the respawn loop, so an agent that exits is started
   again with VPP untouched in the unit's control group, which is the
   shape `make lab-sync` and tests/49 already prove. Stopping or
   restarting the unit stops the whole user plane, as restarting the
   UP container does.

4. **An update is one signed bundle per release.**
   `osvbng-<version>-debian13-amd64.bundle` is a tar of every deb the
   release installs (FRR's included, at the tested version, so neither
   install nor update needs a third-party repository), a manifest
   (the version, each deb's name, version and SHA-256, the CP's data
   format, the hooks' hashes) and optional `pre` and `post` hooks. A
   detached Ed25519 signature over the bundle's bytes ships beside it.
   Both are assets of the GitHub release, uploaded by release.yml.
   There is no apt repository: `apt upgrade` would be a second update
   path with no health check and no rollback.

5. **`osvbng update plan|apply|rollback|status` applies it**, as root
   on the box, keeping what worked in v0's runner:

   - Verify the signature before anything else; a bundle that fails is
     refused and nothing is staged.
   - `plan` does everything short of change: verify, unpack to a
     staging directory, check every hash, compare each deb with dpkg's
     database, report drift (`dpkg --verify`), and say what restarts.
     The restart follows from which packages change: `osvbng-cp`
     restarts the CP; `osvbng-up` respawns the agent and VPP keeps
     forwarding; `osvbng-dataplane`, a VPP deb or an FRR deb restarts
     the user plane and forwarding stops for it.
   - `apply` refuses a user plane restart without `--restart-dataplane`
     (ADR 0049: only the operator restarts the dataplane). On a member
     of a resilience group the plan shows the box's groups and their
     state, so the operator moves the group first.
   - A journal records each stage. An apply that did not finish is
     shown by `status`, and the next apply is refused until it is
     rolled back.
   - The previous release's bundle is kept on the box. Rollback, by
     command or by a failed health check, reinstalls its debs with the
     downgrade allowed and performs the same restarts.
   - Hooks run from the verified bundle, before the first change and
     after the commit. A failed `pre` ends the apply unchanged; a
     failed `post` is an error the status shows, not a rollback.
   - Every command the tool runs has a timeout.

6. **Health is read from outside the daemons.** For the CP: the unit
   active and `/system/components` answering ready over gNMI on
   loopback. For the UP: the supervisor's unit active, the agent's
   executable the new one, its "dataplane epoch started" line after
   the respawn, and, when the plan promised no user plane restart,
   VPP's PID unchanged. Sixty seconds, then rollback. A readiness
   answer from the agent itself is a later change in the agent.

7. **The CP's data directory gets a format stamp now.** A CP refuses to
   start on a stamp newer than it knows. A rollback keeps the data and
   reinstalls the older programs; it is refused when the older
   bundle's format is lower than the stamp on disk, unless the newer
   bundle's hook converts back. No snapshot of the data is restored,
   so no session admitted during an update is lost to a rollback.

8. **Release keys.** A new Ed25519 key pair; the public key is
   compiled into `osvbng` and installed under
   `/etc/osvbng/release-keys/`, where every `*.pub` is trusted: a
   second key there is the rotation v0 lacked, and a self-builder's
   own key goes there. The private key is a secret of the osvbng
   repository that only release.yml reads; its custody is Brandon's.

9. **The installer is `osvbng install`, line prompts.** One question
   per line with a default, read from the terminal it was started on,
   usable on a serial console. It asks what `deploy/box/env.example`
   holds and no more: the role (CP and UP, UP only, CP only), the node
   id and logical UP, the CP's address for a UP alone, each NIC's role
   and whether it is a DPDK port or a kernel interface, VPP's CPUs,
   the hugepage size and count. `--answers <file>` supplies them all
   and asks nothing. Steps: preflight, verify the bundle, the
   distribution's own dependencies, the debs, host preparation (a GRUB
   drop-in for hugepages and isolated CPUs, kernel modules, the vfio
   binding), the two environment files, the units, a final check.
   Each step has a timeout, prints progress, appends to
   `/var/log/osvbng/install.log` and on failure names itself, the
   reason and the log. Answers and completed steps are kept in a state
   file, so a rerun asks nothing twice and repeats nothing done. When
   the kernel command line changed, the installer says a reboot is
   needed, and a oneshot unit finishes the install after it.

10. **The VM image is a by-product of the installer.** release.yml
    boots Debian 13's cloud image under KVM, runs `osvbng install`
    with an answers file that stops before the node's own settings,
    and uploads the result as `osvbng-<version>-debian13-amd64.qcow2`.
    Whoever boots it runs `osvbng install` for the node step. It ships
    in the first release that has the packages, the update tool and
    the installer.

11. **Proof.** The wizard is driven through a pty in a Go test of the
    PR gate, over an executor that records the commands (the prompts,
    the timeouts, the resume). The real install and the updates run in
    a VM under KVM as a Robot suite, on the nightly and the release:
    install through the serial console, update with subscribers online
    and VPP's PID unchanged, dry run, rollback, a failed health check
    rolling back by itself.

12. **Order of build**: the Debian move (builder, UP image, the
    suites green), the packages, the bundle and `osvbng update`, the
    installer, the VM image, each in release.yml, then the docs'
    install and update pages. Containers and Helm update by image tag
    as before.

## Consequences

- One userland everywhere, at the cost of re-proving every suite on
  it before anything ships, and of a nightly that is red until it is.
  The Ubuntu builder volumes become garbage once the move is merged.
- VPP and FRR are updated by the same tool as osvbng, which v0 could
  not do. A plugin fix is still a user plane restart; the plan says so
  and the operator must ask for it.
- Splitting the agent from the supervisor and FRR files makes "what
  restarts" a property of the package list, with no per-file
  classification to maintain.
- The bundle redistributes FRR's debs: the release notes link FRR's
  source at the tag (GPL-2.0-or-later).
- UP health is inferred from a log line and a PID until the agent
  exposes readiness; that is a known weak point.
- The format stamp makes the first on-disk format change an explicit
  event with a hook, not a surprise at rollback.
- Release custody now includes a signing key. A release cut without
  the secret publishes no bundle.
- Debian 12, Ubuntu and arm64 are not served. Each would be a second
  builder and a second proof.

## Alternatives considered

- **Ubuntu 24.04, where everything is proven today:** recommended by
  the research for cost. Brandon chose Debian 13 after VPP's
  supported-platforms page was checked (Debian and Ubuntu LTS
  releases, no version named): one move now, with the suites re-run.
- **Both distributions:** two builders, two bundles and two proofs per
  release before the first user.
- **v0's signed tarball of files:** leaves VPP and FRR outside the
  update, the defect that defined v0's upgrade.
- **Debs alone, with or without an apt repository:** no signature
  check before change for a downloaded deb, no dry run in the
  operator's terms, no health check, no rollback the tool performs;
  a repository adds hosting, a key and unattended upgrades of a BNG.
- **A unit per daemon with the agent as main process:** systemd would
  stop VPP with the agent, or need `KillMode=process` and a second
  mechanism to stop VPP with the unit; the supervisor shape is already
  proven.
- **A snapshot of the CP's data restored on rollback:** loses the
  sessions admitted between the snapshot and the rollback.
- **A full-screen TUI:** a terminal library and a terminal that
  supports it, for the same seven questions; the serial console is
  where a BNG is installed.
- **Packer and provisioning scripts for the image:** a second copy of
  the install that drifts from the first, as v0's did.
- **cosign or Sigstore keyless:** a signing binary in the release job,
  or a trust root and network access on the box, for what one Ed25519
  verify in the standard library does.

## Amendment (2026-12-15): the installer writes nohz_full and rcu_nocbs with isolcpus

Point 9's host preparation isolated the user plane's CPUs with
`isolcpus=` alone. That keeps the scheduler's tasks off them and not
the kernel's own periodic work: a polling worker never idles, the
timers of the idle CPUs expire on its CPU and their work runs there
for milliseconds at a time, longer than a receive queue lasts, so the
NIC misses frames (design/load.md, measured on a lab node booted each
way). `osvbng install` writes `isolcpus=`, `nohz_full=` and
`rcu_nocbs=` with the same list. A kernel built without
`CONFIG_NO_HZ_FULL` ignores the second with a warning and is no worse
off than before.

Not taken: banning the CPUs in irqbalance, `kernel.numa_balancing=0`
and turning transparent hugepages off, as other dataplane installers
do. None of them was measured to cost a frame here, and each is one
more thing the installer changes on a host; they wait for a
measurement that asks for them.

## Amendment (2026-12-19, Brandon): removing the dataplane package stops the user plane and takes its devices

Point 2 says a maintainer script never starts, stops or restarts a
daemon. That is about an install and an update, where the update tool
decides what restarts. It left removal with no script at all: `apt-get
remove osvbng-dataplane` took the files from under a user plane that
went on running, and since ADR 0120 made the kernel devices of the
dataplane persistent, the `dataplane` namespace and every device in
it stayed on the host for good (osvbng #780). On a host the namespace
is the host's own; in a container it is the container's and goes with
it, so only this shape leaks.

`osvbng-dataplane` gets a `prerm` that acts on `remove` and on nothing
else: it stops and disables `osvbng-up.service` and deletes the
`dataplane` namespace, which takes every device made in it with its
addresses and routes. This is ADR 0120 point 11's "a user plane that
is stopped for good removes its own" for a packaged host: removing the
package is what stopped for good means there. An upgrade calls the
same script with another argument and it does nothing, so point 2
stands for everything but removal. A step of it that fails stops the
removal.

Not taken: deleting the namespace when the unit stops, which would
lose the devices on every restart of the unit against ADR 0120; an
`osvbng uninstall` command, which leaves `apt-get remove` as it was.
