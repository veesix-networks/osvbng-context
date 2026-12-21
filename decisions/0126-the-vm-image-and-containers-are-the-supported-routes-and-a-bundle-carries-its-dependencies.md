# ADR 0126 - The VM image and containers are the supported routes, and a bundle carries every package it needs

- Status: Accepted
- Date: 2026-12-21
- Deciders: Brandon

## Context

A host or VM installed from a release cannot be updated to a release
whose dependencies differ from its own (osvbng #851). `osvbng install`
installs the bundle's debs with `apt-get`, which takes their
dependencies from Debian's live mirror on the day of the install;
`osvbng update apply` hands only the bundle's changed debs to `dpkg`,
which installs nothing else. A release whose VPP or FRR needs a
library that is new, newer or gone cannot be applied, and two installs
of one release can hold different libraries depending on the day they
were made. tests/56-host-packages never met it: its bundles are built
from one tree with one set of dependencies. ADR 0098 point 4 put
"every deb the release installs" in the bundle and left the
dependencies to the mirror.

The VM image (ADR 0100) is made by the same install, so it has the
same hole, and the first release that ships the image and the bundle
fixes the updater every later release is reached with: if 1.1.0 ships
it as it is, every 1.1.0 install needs a manual step to reach 1.2.0.

Measured on 2026-12-21 against Debian 13's cloud image
`20261208-2686` and a snapshot of the archive of the same date, the
packages of a bundle pull twelve Debian packages that the cloud image
does not hold: `libnl-3-200` and `libnl-route-3-200` (LGPL-2.1) and
`libunwind8` for VPP; `libyang3`, `libcares2`, `libpcre2-posix3`,
`logrotate`, `lsof` and `liblsof0` for FRR; `redis-server`,
`redis-tools` and `liblzf1` for the control plane (Redis 8 under the
choice of RSALv2, SSPLv1 or AGPLv3, which Debian ships under the
AGPLv3). The image build also swaps the cloud kernel for Debian's
generic one, from the live mirror. Every one is in Debian main.

Brandon also settled where osvbng is supported (2026-12-21): a
support contract cannot cover every way an operator has set up a host
of their own, while a VM whose every package the release chose, with
the NICs passed to it, is the same everywhere.

## Decision

1. **The supported routes are the VM image and the containers.** The
   VM image runs under QEMU/KVM with the dataplane's NICs passed to it
   whole or as virtual functions; the two images run under Kubernetes
   with the charts. The compose file (`deploy/box`, ADR 0088 point 4)
   is for evaluation and labs, not production. The bundle is the
   image's own install, update and rollback, and how a VPP or FRR fix
   reaches a running VM; installing it straight onto an operator's own
   host works the same way, but that host is not a supported route,
   because what else it runs and how it was set up are not the
   release's. The docs say so where they describe each route.

2. **A bundle carries every package its debs need above the Debian
   base, and nothing else.** The release build resolves the debs'
   dependencies against the package set of the pinned cloud image and
   a snapshot of Debian's archive dated in the repository; what the
   image does not hold is downloaded from the snapshot and packed in
   the bundle beside osvbng's, VPP's and FRR's debs. The manifest
   lists each with its exact version, SHA-256 and licence. A file in
   the repository lists the packages allowed in, each with its licence
   and the package that needs it; the build fails when the resolved
   set differs from that list in either direction, so a dependency
   that appears or goes is a reviewed line, never a surprise.

3. **The bundle's packages are pinned, and only a release moves
   them.** Their versions are the snapshot's. A change of version is a
   pull request that moves the snapshot's date, which shows every
   package that changed, and the release cycle tests that exact set.
   Install and update mark every package of the bundle held, so an
   `apt upgrade` from Debian's sources never replaces one. A security
   fix in one of them is an osvbng patch release, and watching
   Debian's advisories for the bundle's packages is the project's
   duty.

4. **The base is Debian's and the operator's.** The kernel, the C
   library, OpenSSL, Python and everything else the cloud image holds
   are patched by the operator from Debian's security archive, as on
   any Debian host; the image ships the base the release was tested
   on. A bundle records the oldest version of each base package its
   debs depend on, and `osvbng update plan` refuses a host below
   those, naming the package and saying to update the Debian base
   first. It fetches nothing itself.

5. **Install and update are dpkg against the bundle, offline.** Both
   hand dpkg the bundle's debs in one call, dependencies included, and
   need no network. An update installs what changed, and removes a
   package the previous bundle carried that the new one does not and
   nothing still depends on; a rollback is the same against the kept
   bundle, so the previous release's whole set comes back. The image
   build takes the generic kernel from the same snapshot, so two
   builds of one release are the same.

6. **A setting a release adds has its default in code.** The files
   under `/etc/osvbng` are conffiles an update keeps as they were
   (`--force-confold`), so a release never depends on a new line in
   one of them. VPP's `startup.conf` is not one: the agent renders it
   at every launch from the configuration (ADR 0015), and a new
   option reaches a running user plane at its next dataplane restart,
   never in place (ADR 0022 point 3).

7. **The source of what is redistributed is published with the
   release.** The image and the bundle redistribute Debian's binaries,
   GPL ones among them. The release publishes the Debian source
   packages of everything the bundle carries, and of the image's
   base, as assets beside them (FRR's and VPP's are this project's
   submodules at the release's pins).

8. **A bundle is applied by its own updater.** The updater on a host
   is the release it runs; the bundle it is handed may be from a later
   one whose manifest or steps it does not know. So `osvbng update
   plan` and `apply` verify the signature, which does not depend on
   the bundle's layout, then take the `osvbng` command out of the
   bundle's own deb and run it with the same arguments when it is not
   the one running. Every later change to the format or the steps is
   then the later release's to make, and a host on 1.1.0 reaches any
   release after it with the command it already has. An updater reads
   every manifest layout up to its own, since a rollback hands it an
   older bundle.

9. **Proof is a lab suite** (#851): two bundles whose dependency sets
   differ, a package added, one upgraded and one removed, applied to a
   VM with subscribers online and its network cut, then rolled back,
   with the installed set checked to be exactly each bundle's; and an
   update to a bundle whose updater is newer than the host's.

This amends ADR 0098 point 4 (the bundle's contents) and point 9
(install no longer reaches the mirror), ADR 0100's image build (the
kernel from the snapshot), and ADR 0088 point 4 (compose is for
evaluation).

## Consequences

- Any release can be reached from any earlier one by `osvbng update`,
  offline, whatever its dependencies became, and what runs is what
  the cycle tested.
- The bundle grows by the twelve packages, a few megabytes.
- The project owns the security of those twelve: a Redis or libyang
  advisory needs a patch release, where before Debian's update would
  have reached the host by itself.
- A host whose base is behind is told to update it before an osvbng
  update; an update never upgrades the base itself.
- Releases depend on snapshot.debian.org being reachable from the
  build runner.
- A direct host install keeps working, but support and the docs speak
  for the image and the containers only.

## Alternatives considered

- **Keep the mirror, and run apt on update:** needs the network on a
  BNG, and installs whatever Debian holds that day, never the tested
  set.
- **An apt repository of our own:** a second update path that `apt
  upgrade` would take without a plan, a health check or a rollback
  (ADR 0098 point 4 rejected it for that reason).
- **Pin the whole base in the bundle, kernel included:** every Debian
  security fix would wait for an osvbng release, and the operator
  could not patch the host they are made to patch.
- **A/B image updates, the root filesystem replaced whole:** the most
  robust appliance design, at the cost of a partition layout, a
  bootloader and a reboot for every update; more than the problem
  needs while a bundle can carry its own dependencies.

## Amendment (2026-12-21, Brandon): what an update restarts, and what a session admitted before it holds

Three rules, from questions Brandon put while #851 was built.

1. **An update says every restart it owes.** The plan's restart
   follows the packages that change, the bundle's dependencies
   included: one the control plane needs (Redis) restarts the control
   plane, one the user plane needs restarts the user plane and needs
   `--restart-dataplane`. An agent-only update can still owe VPP a
   restart: the new agent may render `startup.conf` differently (an
   option a release added) from the same settings, and that reaches
   VPP only at its next start. The agent compares what it would render
   with the file the running VPP read and reports
   `pending-dataplane-restart` until VPP has started on it, so nothing
   an update changed waits unseen.

2. **A field a release adds has a meaning for every session it finds.**
   Sessions admitted by an earlier release are in the journal, Redis
   and the user plane's mirror without it. The code reads its absence
   safely, and the field gets a defined value for them: a default, one
   derived from what the session holds, or one read from the request
   the session keeps (osvbng #854). A rollback reads records a later
   release wrote, so an unknown field is kept and ignored, never an
   error.

3. **A release is proven against the one before it.** From 1.2.0, the
   release cycle also installs the last published release's image,
   brings subscribers of each access protocol up on it, updates to the
   candidate with them online, and checks every session holds,
   renews and accounts, then rolls back and checks again. 1.1.0 is the
   first release with a bundle and has nothing to update from;
   tests/56-host-packages proves the mechanism with bundles of one
   tree.
