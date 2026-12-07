# ADR 0003 - Single-node colocated deployment first, distribution-agnostic Kubernetes

- Status: Superseded by 0086 (Kubernetes is one packaging, not the
  only deployment model; what still holds is carried there)
- Date: 2026-08-08
- Deciders: Brandon

## Context

TR-459 separation must not force distributed infrastructure on small
operators. The realistic adoption path: a company starts with one box (or a
few), and only later distributes BNG user planes across sites, at which point
the control plane moves central. The dataplane needs DPDK in Kubernetes
(hugepages, SR-IOV or vfio NICs via Multus, static CPU pinning), which every
conformant distribution can provide but which shapes node prerequisites.
The distribution question (k3s, RKE2, kubeadm, OpenShift SNO, Talos) was
open.

## Decision

**The first deployment target is one Kubernetes node running the CP and UP
colocated, as separate deployables.** Scaling out is a scheduling change,
never a repackaging: UPs spread to more nodes and sites, the CP moves to a
central cluster, and the same charts and images apply throughout. Three
binding rules:

- CP and UP are separate artifacts from day one. SCi and CPRi always cross
  the gRPC boundary, whether that is localhost on a shared node or a WAN.
- **The product targets vanilla conformant Kubernetes APIs only** (plus the
  standard dataplane add-ons: Multus, SR-IOV device plugin, hugepage and CPU
  manager configuration). No distro-specific APIs or operators, ever.
- **k3s is the supported reference distribution for the single-node
  deployment**; RKE2 is the documented alternative where CIS hardening or
  FIPS is required. Customers with an existing conformant cluster bring
  their own.

k3s over RKE2 as the reference because the single-node BNG is
appliance-shaped: single binary install, smallest control-plane overhead
(leaving cores and memory for VPP workers), embedded datastore, and the
charts carry to RKE2 unchanged since they are siblings. The primary CNI
barely matters for us; dataplane NICs bypass it via Multus secondary
interfaces.

## Consequences

- UP survivability while the CP is unreachable is a first-class requirement
  from the start; a WAN will eventually sit between them, and the colocated
  deployment must not quietly depend on localhost latency or availability.
- Node prerequisites (hugepages, isolated cores, SR-IOV VFs, Multus) become
  a documented, scripted bootstrap; this is the install-experience surface
  small operators judge us on.
- CI eventually exercises the reference path on k3s in a VM, mirroring v0's
  containerlab discipline.
- The session store must run acceptably on one node (no mandatory
  three-node quorum for the entry deployment) yet scale to a central
  cluster; this constrains the session-store ADR.
- Sizing guidance ships per deployment shape: entry single node, N x UP
  sites with central CP, and HA pairs within a site.

## Alternatives considered

- **Deep integration with one distribution (RKE2-only or OpenShift SNO):**
  rejected; narrows the market and adds subscription weight (SNO) for no
  dataplane benefit.
- **A non-Kubernetes single-box mode (systemd or compose, like v0):**
  rejected; a second deployment model to maintain forever, and k3s makes
  single-node Kubernetes cheap enough to be the only model.
- **Talos as an appliance OS:** attractive if we ever ship a hardware or
  image appliance; revisit then, not a base requirement now.

## Amendment (2026-08-08): cluster roles and the cattle principle

Two cluster roles exist and must not be conflated:

- **BNG node clusters**: deliberately single-node, per-node, disposable.
  k3s on sqlite (kine) is the reference; sqlite's single-server limit
  costs nothing because these clusters never grow. HA between BNG nodes
  is application-level (SRG, virtual MAC, session sync, the v0 model),
  never a two-node k8s cluster (two-node etcd has no fault tolerance).
- **The central CP cluster** (distribution phase): where CP pods scale
  horizontally. Needs a multi-node cluster with an HA datastore:
  etcd-backed k3s (`--cluster-init`, sqlite migrates automatically),
  RKE2, or the customer's existing conformant/managed cluster.
  "Bring your own cluster for the CP" is the expected case.

UP nodes are cattle: stateless, image-provisioned, never backed up, all
authoritative state CP-side, enrolled and assigned by the CP. The full
lifecycle (logical UPs, ZTP, NIC role policy, spares) is
`../design/up-node-lifecycle.md`.
