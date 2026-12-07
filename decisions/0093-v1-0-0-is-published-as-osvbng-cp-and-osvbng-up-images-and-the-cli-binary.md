# ADR 0093 - v1.0.0 is published as the osvbng-cp and osvbng-up images and the CLI binary

- Status: Accepted
- Date: 2026-12-07
- Deciders: Brandon

## Context

ADR 0085 point 7 said the image keeps osvbng's Docker Hub name,
`veesixnetworks/osvbng`. That name holds v0's one image today: its
daemon, VPP and FRR together, pulled by every v0 deployment, `latest`
included. ADR 0088 point 4 then made v1.0.0 two images, the control
plane and the user plane, with no combined image. One name cannot hold
both without tags that mean different programs, and v0's users pulling
`latest` would move from the monolith to half of a split product
without being told.

Item 35 of todo.md also left open how binaries are published outside
containers. Nothing today builds or supports an install without
containers. A container costs the dataplane nothing per packet: the UP
runs on the host's network and a DPDK port is bound to vfio-pci on the
host and passed in as a device, so VPP polls the NIC itself. The case
for an install without Docker is operators who run none, not speed. A
virtual machine image would add a hypervisor under the dataplane.

## Decision

**v1.0.0 is published as two new image names and the CLI binary.**

1. **Images.** The control plane is `veesixnetworks/osvbng-cp` and the
   user plane `veesixnetworks/osvbng-up` on Docker Hub, with the same
   names under ghcr.io. `veesixnetworks/osvbng` keeps v0's tags and
   gets no v1 tag. This amends ADR 0085 point 7.
2. **The CLI.** The `osvbng` command line client is published as a
   linux amd64 binary on each GitHub release, for use away from the
   box. `osvbng-cp` and `osvbng-up` are not published as binaries: the
   UP needs VPP and FRR beside it, and the images are the supported
   way to run both (ADR 0088 point 4).
3. **Packages next.** `.deb` packages for the control plane and the
   user plane, with systemd units, beside the VPP packages osvbng-vpp
   already builds, are the first work after publication, from their
   own research note and ADR and proven by a suite on bare metal. A
   virtual machine image, if one is wanted, is built from them.

## Consequences

- A v0 deployment pulling `veesixnetworks/osvbng:latest` keeps getting
  v0. Moving to v1.0.0 is a deliberate change of image names, which
  the release notes say.
- The release workflow pushes two images to two registries, the charts
  to ghcr.io and one binary to the release.
- Until the packages exist, an operator without containers has no
  supported install. That is stated in the README.

## Alternatives considered

- **Both images under `veesixnetworks/osvbng`, told apart by tag
  (`cp-1.0.0`, `up-1.0.0`):** one repository, but `latest` has no
  meaning and v0 and v1 tags share one list.
- **The UP keeps `veesixnetworks/osvbng`, the CP is `osvbng-cp`:** the
  UP is closest to v0's image, but a v0 user's `latest` would still
  move silently to a different program.
- **Tarballs of every binary:** an `osvbng-up` binary does not run
  without VPP and FRR installed and configured beside it.
- **Packages before v1.0.0:** a research note, an ADR, the packaging
  and a bare-metal suite ahead of publication, for a path no current
  user is blocked on.
