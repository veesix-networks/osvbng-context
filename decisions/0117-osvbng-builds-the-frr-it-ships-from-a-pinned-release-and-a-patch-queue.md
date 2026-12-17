# ADR 0117 - osvbng builds the FRR it ships, from a pinned release and a patch queue

- Status: Accepted (2026-12-17, Brandon, grilled on research/own-frr-build.md)
- Date: 2026-12-17
- Deciders: Brandon

## Context

Every user plane runs FRR beside VPP (ADR 0038). The FRR it runs is
the FRR project's own Debian package at an exact version,
10.7.1-0~deb13u1 (`deploy/deb/frr-version`, `docker/Dockerfile.up`),
installed by the UP image and fetched into the host bundle
(`deploy/deb/fetch-frr.sh`). The VM image is built from the host
packages (ADR 0100), so every shape an operator runs already carries
exactly one FRR that osvbng chose; nobody maintains their own.

That package is built without features osvbng now needs or will need
(research/own-frr-build.md, read at frr-10.7.1):

- Kernel realms read as route tags need `--enable-realms`, which no
  profile of FRR's packaging sets. Subscriber routes carrying a RADIUS
  tag to `match tag` need it (ADR 0118); a spike on the packaged FRR
  saw every realm arrive as no tag.
- Later work needs code FRR does not have: adjacency feeds for group
  tracking (IS-IS has none outside isisd), state streamed into the
  CP's gNMI, EVPN-VPWS (rfc8214).

VPP is already built by osvbng from a pinned release and a patch queue
(ADR 0012, osvbng-vpp), and that model has held.

## Decision

**osvbng builds the FRR it ships, on osvbng-vpp's model, in a new
public repository, osvbng-frr.**

1. **The build.** FRR's own Debian packaging at a pinned release tag,
   with a patch queue applied by `git apply` in a builder container on
   Debian 13, producing the debs the UP image, the host packages and
   the VM image install in place of the FRR project's package. The
   first pin is 10.7.1.
2. **The first build is FRR's packaging plus `--enable-realms` and
   nothing else.** The patch queue starts empty. A patch enters only
   when work that needs it starts, with that work's research note.
   gRPC and the other options stay as FRR's packaging sets them.
3. **The repository** is osvbng-frr, licensed GPL-2.0-or-later as FRR
   is, laid out as osvbng-vpp is (`patches/`, the builder, `dist/`),
   and consumed by osvbng as a submodule. Its patches are changes to
   GPL code and never enter osvbng-vpp, which is Apache-2.0.
4. **Following upstream.** A new point release of the pinned line
   (which carries FRR's security fixes) is taken as soon as it is
   published, by a pin PR that runs the release cycle's suites. A new
   major line is a deliberate PR that rebases the patch queue.
5. **Upstream first.** Every patch is offered to FRR, and one FRR
   accepts is dropped at the pin that brings it in.

This amends ADR 0038 point 2: the FRR in the UP image is this build,
not the FRR project's package. Point 1 (FRR per UP), point 6 (the
rendered configuration applied with frr-reload) and point 8 (the
feeds) stand.

## Consequences

- osvbng owns FRR security releases: a fix reaches operators only
  when we ship it, so point releases cannot wait for an osvbng
  release.
- A second third-party build in the release path, and the lab suites
  prove our FRR, not the FRR project's.
- The build itself carries no FRR code of ours until a patch is
  needed, so the first cost is only the builder and the pipeline.
- The door is open for the later work (tracking feeds, streaming into
  gNMI, EVPN-VPWS), each with its own note and ADR.
- Every deployment shape keeps working: the packages and the VM image
  ship this build as they ship the VPP build today.

## Alternatives considered

- **Stay on the FRR project's package:** no RADIUS tag on a subscriber
  route without inventing a carrier (the kernel metric, which also
  sets BGP's MED), and no route to the later work.
- **A hard fork of FRR:** drifts from upstream with every release and
  makes security fixes our merge work; the patch queue keeps the
  difference small and visible.
- **The FRR build inside osvbng-vpp:** one build repository for the
  user plane's stack, but GPL patches inside an Apache-2.0 repository.
- **Drop the host packages and keep only the container and the VM
  image:** buys nothing here, since the packages already ship a pinned
  FRR and the VM image is built from them.
