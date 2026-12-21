# ADR 0088 - What v1.0.0 covers and how one box is packaged: every v0 feature area, the pair's control plane failover, two images with a compose file

- Status: Accepted (2026-12-05, Brandon: six questions through the
  question tool); point 4's compose file is for evaluation, not
  production, since ADR 0126
- Date: 2026-12-05
- Deciders: Brandon
- Amends: ADR 0086 ("Packaging without Kubernetes" is decided here),
  ADR 0008 (the single-box packaging it left open)

## Context

The new code replaces the existing osvbng as v1.0.0 (ADR 0085), and
a working replacement is wanted soon. Three things were open. The
parity plan's work package 11 (VXLAN, EVPN type-3, the pseudowire
headend, L2GW) has nothing built. The existing osvbng runs as a pair
of boxes with no Kubernetes, and control plane failover here exists
on Kubernetes only (ADR 0055, vbng #591). And the charts are the
only installer (ADR 0086).

The existing osvbng ships one image holding its daemon, VPP and FRR,
which was hard to operate: no part restarts without the others. A
compose file for the two programs raised a worry about the punt path
between them. It does not change with the packaging: a punted packet
goes from VPP to the UP agent over shared memory inside the UP
container, then to the CP over gRPC, in every shape (ADR 0086 rule
1), and every lab suite already runs the two as two containers. The
real risk of plain docker is the dataplane's own needs: a DPDK NIC,
hugepages and CPU pinning are proven on k3s pods only (tests/23,
tests/44).

## Decision

**v1.0.0 leaves out nothing the existing osvbng does.**

1. **Work package 11 is built before v1.0.0, all of it**: VXLAN,
   EVPN type-3, the pseudowire headend and L2GW, each from its
   research note.
2. **Of the L2TP remainder, vbng #562 (the RADIUS tunnel attributes)
   and vbng #564 (tests/48, the switchover) gate v1.0.0.** vbng #563
   (the extension AVPs) and vbng #594 (several tunnel groups at one
   address) follow publication.
3. **Control plane failover on a pair without Kubernetes gates
   v1.0.0** (vbng #591: research, ADR, build).
4. **One box and the pair are packaged as the two images with a
   supported compose file.** The CP and the UP stay separate
   containers; no combined image is built. The compose file gives
   the UP host networking, hugepages and its NIC, and it is called
   supported only once a hardware suite on the X520 host proves it.
5. **The order after vbng #593**: vbng #599 (a defect in the shipped
   IPoE path, the solicited RA on a QinQ circuit, ahead of every new
   feature), then vbng #562, vbng #564, vbng #591,
   work package 11, then the publication sessions of todo.md item 35
   (the rename, the DCO check, the packaging of point 4 with its
   suite, the release workflow, the publication).

## Consequences

- v1.0.0 is further away than a release without work package 11
  would be; no operator of the existing osvbng loses a feature by
  moving.
- A new hardware suite and a compose file are owed before
  publication. Native packages and a combined image are not built.
- A defect in a shipped path found on the way goes ahead of the
  queue, as vbng #599 does.

## Alternatives considered

- **v1.0.0 without work package 11, or with L2GW and VXLAN only:**
  sooner, with features missing for those who run them today.
- **The pair's control plane failover after v1.0.0:** the existing
  pair could not move to a release whose CP is a single point.
- **k3s on every single box:** proven today, but ADR 0086 says an
  orchestrator is not a requirement.
- **A combined image:** closest to the existing install and the
  shape that made it hard to operate.
- **Native packages and systemd:** no docker on the dataplane path,
  at the cost of package builds of VPP, a repository and an upgrade
  path.

## Amendment (2026-12-06, vbng #607): the compose file as built, proven on the ConnectX host

Point 4 said the compose file is supported once a hardware suite on
the X520 host proves it. The X520 host had no route when the file was
built, and Brandon decided (the question tool, 2026-12-06) that the
proof on the ConnectX host stands for what it covers.

1. **The file is `deploy/box`**: `docker-compose.yml` (the CP, Redis,
   one UP), its settings as the variables of `.env`, the overlay
   `nic-mlx5.yml` and the operator's page. `deploy/compose` stays the
   software rig with its mock UP.
2. **Supported means proven by tests/49-box-compose on hw-mlx5**: a
   ConnectX port through DPDK and a kernel interface under af_packet.
   A vfio-pci port (the Intel families) under compose is neither
   described nor called supported until a suite on the X520 host
   proves it; it then gets its overlay beside the mlx5 one.
3. **A UP with no device plugin names a DPDK port by its PCI
   address**: `dpdk-ports=access0:0000:01:00.0`. ADR 0052 point 2
   stands: the node binds a role to a device and the address never
   leaves the driver. A value that is not an address is a resource
   name, as before.
4. **The UP is on the host's network, unprivileged**, with
   NET_ADMIN, SYS_ADMIN, IPC_LOCK, SYS_NICE and NET_RAW, the devices
   `/dev/net/tun` and `/dev/vhost-net` (VPP's kernel mirror), the
   verbs devices for a ConnectX port, the CPUs of `OSVBNG_CPUS` and
   without Docker's AppArmor profile, which denies the mount a named
   network namespace is. The kernel mirror and FRR stay in a
   namespace of the container's making, not the host's.
5. **The CP is on Docker's bridge**, the SCi and the CPRi published on
   the host's loopback only, since neither carries TLS yet. gNMI is
   the CP container's loopback listener, reached by `docker compose
   exec cp osvbng`.
6. **The order is the CP, the configuration, then the UP**, so the
   first VPP is launched with the configuration's launch settings
   and no dataplane restart is owed.
7. **A container restart is a supported operation**: the UP's
   entrypoint removes the namespace name a restarted container
   inherits with no namespace bound to it. A restart of the CP leaves
   VPP running; a restart of the UP ends its VPP, and the next one is
   reprogrammed from the mirror on the UP's volume.

Found on the way and decided the same day: a port on a kernel
interface has a new random MAC in every VPP life (vbng #608); it will
take its kernel interface's own MAC. Until then the neighbour on such
a port must re-resolve, which a router does and bngblaster does not.
