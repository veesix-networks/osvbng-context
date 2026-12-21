# ADR 0100 - The VM image serves every role and logs in on the console, and a host's vfio binding is its unit's

- Status: Accepted; the image build takes its kernel from the pinned
  snapshot since ADR 0126
- Date: 2026-12-09
- Deciders: Brandon

## Context

ADR 0098 decided the packages, the bundle, `osvbng update`, `osvbng
install` and the VM image as a by-product of the installer. Building
the last two (osvbng #559, #560, design/packaging.md) met three
questions it had not settled, each put to Brandon on 2026-12-09.

The image is built before anyone knows what the host started from it
will be, so it holds both roles' packages. `osvbng update` reads a
host's role from which of `osvbng-cp` and `osvbng-up` dpkg holds: a
control plane alone that kept the agent's package would be told to
restart an agent it never ran, and the update would roll back.

Debian's cloud image, which the image starts from, has no login of its
own: users and keys come from cloud-init. Someone who only boots the
qcow2, with no seed, cannot log in. v0's image had a default login.

ADR 0098 point 9 lists "the vfio binding" among the installer's host
preparation. A binding made by the installer is gone at the next boot
unless something makes it again, and a host set up by hand never had
it.

## Decision

1. **The image serves every role.** `osvbng install` on a host started
   from it asks the role as it does anywhere. A host that takes `cp`
   or `up` has the other role's program removed in the settings step
   (`osvbng-up` and `osvbng-dataplane`, or `osvbng-cp`), so dpkg holds
   what the host runs and `osvbng update` restarts only that. VPP's
   and FRR's packages stay, masked.

2. **The image logs in as `osvbng` with the password `osvbng`, on the
   console only, and the first login must change it.** The user has
   sudo. The password is expired when the image is made. The image's
   SSH takes keys alone, by a drop-in that sorts before cloud-init's,
   so the published password is of no use over a network. cloud-init
   still runs on first boot, so a seed's hostname, users and keys are
   taken.

3. **A host's DPDK ports are bound to vfio-pci by
   `osvbng-up.service`, at every start, not by the installer.** This
   amends ADR 0098 point 9. The installer prepares: the IOMMU on the
   kernel command line, `vfio-pci` loaded at boot. The unit's
   `ExecStartPre` binds the ports of `OSVBNG_DPDK_PORTS` that need it
   and refuses, with the reason, a port the host uses, a host with no
   IOMMU, the unsafe no-IOMMU mode and a shared IOMMU group, as the
   Helm charts' node unit does.

## Consequences

- One image for a box, a control plane and a user plane. The node
  step removes packages, which needs no archive.
- A published default password exists. It cannot be used remotely and
  cannot survive a first login, and an operator who allows SSH
  passwords must remove the drop-in knowingly.
- The binding has no state: it survives a reboot and a kernel update
  and serves a host installed by hand. A refused port fails the user
  plane's start, where the installer would have failed the install;
  the reason is in the unit's journal.
- `osvbng-dataplane` carries the bind script, so a change to it is a
  user plane restart on update.

## Alternatives considered

- **A box-only image:** a control plane or a user plane alone would be
  installed from the bundle, on a Debian the operator brings. A second
  path for the two roles a larger network starts with.
- **cloud-init only:** no published credential at all, and no way in
  for someone who boots the image without a seed. Rejected by Brandon
  as a poor first experience.
- **The default login over SSH too:** easiest first contact, and a box
  on a reachable network is open until someone logs in.
- **Root on the console with no password, set at first login:** no
  named user and nothing published; chosen against for a named user
  with sudo.
- **The installer binds and writes a boot unit of its own to rebind:**
  more state on the host for the same result, and nothing for a host
  set up by hand.
