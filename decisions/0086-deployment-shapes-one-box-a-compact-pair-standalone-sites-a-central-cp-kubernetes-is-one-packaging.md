# ADR 0086 - Deployment shapes: one box, a compact HA pair, standalone sites, a central CP; Kubernetes is one packaging, not a requirement

- Status: Accepted (2026-12-05, Brandon, through the question tool)
- Date: 2026-12-05
- Deciders: Brandon
- Supersedes: 0003
- Amended by: ADR 0090 (the pair's CP failover: two of three voters
  with a witness)

## Context

ADR 0003 made one Kubernetes node the first deployment target and
rejected a single-box mode without Kubernetes as a second model to
maintain. Since then the control plane and the user plane have been
built as ordinary programs: `osvbng-cp` leads at once with `-lease none`
and keeps its configuration generations in files under its data
directory (`-config-store file`), `osvbng-up` dials the CP addresses it
is given, and every lab suite but the two that prove the Kubernetes
packaging (tests/21-k3s-install, tests/29-cp-takeover) runs them with
no Kubernetes API anywhere. Kubernetes is used in three places only:
the Helm charts (ADR 0050), the configuration store that keeps each
generation as a Secret, and the leader-election lock of the CP warm
standby, a coordination.k8s.io Lease (ADR 0055).

Most small ISPs will run one box. The next step for them is a second
box for resilience, not a cluster. TR-459 separation must not force
distributed infrastructure, or an orchestrator, on an operator that
does not want one.

What ADR 0003 said that still holds is carried into this ADR: the CP
and the UP are separate artifacts that always speak gRPC, a UP
survives an unreachable CP, the session store runs on one node with
no quorum, and the Kubernetes packaging targets conformant APIs only.

## Decision

**Kubernetes is one way to package osvbng, not a requirement. The CP
and the UP are ordinary programs, and the project targets four
deployment shapes:**

- **(a) One box** running the control plane and the user plane
  together. This is how most small ISPs will run it.
- **(b) A compact HA pair**: two boxes, each running both.
- **(c) More sites as standalone instances**: each site has its own
  control plane and user plane, in shape (a) or (b).
- **(d) A centralised control plane** with user planes at the sites.

Binding rules, in every shape:

1. **CP and UP are separate artifacts.** SCi and CPRi always cross
   the gRPC boundary, colocated on one box or across a WAN. Moving
   from one shape to another is where the programs run and which
   addresses they are given, never a different build.
2. **A UP surviving an unreachable CP is a first-class requirement**,
   colocated or not. The colocated shapes must not depend on
   localhost latency or availability.
3. **Nothing in the CP or the UP needs Kubernetes to run.** What uses
   a Kubernetes API is a backend chosen by a flag (`-config-store`,
   `-lease`), beside one that does not.
4. **Kubernetes stays a supported packaging**: the two Helm charts
   (ADR 0050), vanilla conformant APIs only (plus the standard
   dataplane add-ons: Multus, the SR-IOV device plugin, hugepage and
   CPU manager configuration), no distro-specific API or operator.
   k3s is the reference single-node distribution; RKE2 is the
   documented alternative where CIS hardening or FIPS is required. An
   operator with a conformant cluster brings its own.
5. **Under Kubernetes, the two cluster roles of ADR 0003's amendment
   hold.** A BNG node's cluster is single-node and disposable (k3s on
   sqlite); resilience between BNG nodes is the application's (the
   resilience group, the virtual MAC, session projection), never a
   two-node Kubernetes cluster, because a two-node etcd has no fault
   tolerance. A central CP's cluster is multi-node with an HA
   datastore. UP nodes are cattle in every shape
   (design/up-node-lifecycle.md).

### What is built and what is not

- **Shape (a)** runs today, with or without Kubernetes: one CP, one
  UP, the journal on the box (ADR 0011).
- **The user plane side of shape (b) exists.** Two UPs in a
  resilience group switch over hitlessly in both directions, under
  one CP (tests/10-pppoe-switchover, tests/43-load-balancing in the
  osvbng repo, and every step's exit suite, ADR 0021).
- **CP failover exists on Kubernetes only.** Leader election has one
  backend, the coordination.k8s.io Lease (`-lease kubernetes`; ADR
  0055, tests/29-cp-takeover); `-lease none` leads at once and has no
  standby. A CP started with a Lease refuses the file configuration
  store, because both replicas must read the same generations, so the
  standby also needs the Secret store. This serves shape (d) on a
  multi-node cluster.
- **Control plane failover without Kubernetes is not built, and it is
  open work, not a plan.** Shape (b) has no Kubernetes API that both
  boxes share (rule 5), so it has no lock. The CP's shared runtime
  state is in Redis (ADR 0016; the per-subscriber-key lock of ADR
  0031), and two nodes cannot hold a quorum for any lock. Shape (b)'s
  CP failover therefore needs a design, a witness or a lease that
  tolerates two nodes, with where the configuration generations and
  Redis live on a pair, and a research note (rule 11) before any
  code. The research is an osvbng issue of its own (vbng #591).
- **Packaging without Kubernetes is the container images and the
  programs' flags.** The charts are the only installer; how the
  processes are supervised and upgraded on a box without Kubernetes
  is not written.

### The five questions

- **A second access protocol.** No access protocol's code knows the
  deployment shape: frontends sit behind the pipeline and reach a UP
  only through the contract. Nothing here is touched by one.
- **A second transport.** Transports are contract entities realised
  by the driver. The shape changes where the SCi's endpoints are, not
  what crosses it.
- **A non-VPP UP.** A UP is any program that speaks the contract, in
  every shape. The node prerequisites of rule 4 (hugepages, SR-IOV)
  are VPP's and DPDK's and live in the UP chart and the node
  bootstrap, not in the CP.
- **Hardcoded policy.** The shape is the operator's choice and no
  shape is compiled in: the lock and the configuration store are
  flags, the CP addresses a UP dials are a list. The lock for a pair
  is refused honestly (there is no backend to select) until it is
  designed.
- **Backup here and active elsewhere.** The resilience group behaves
  the same in every shape, because group state, projection and
  switchover cross the SCi and nothing in them knows whether the peer
  UP is on the same box, in the same site or behind a WAN. A CP
  takeover is the one restore every CP runs at start (ADR 0055) and
  has no protocol-specific path; what differs by shape is only which
  lock names the leader, and for shape (b) that lock is the open work
  above.

## Consequences

- Designs are judged against four shapes, with shape (a) the common
  one. A feature that works only under Kubernetes is a defect unless
  it is part of the Kubernetes packaging itself.
- The session store must run acceptably on one box (no mandatory
  quorum for the entry deployment) and scale to a central CP. ADR
  0011 already holds to this.
- Node prerequisites (hugepages, isolated cores, SR-IOV VFs) are a
  documented, scripted bootstrap in every shape; under Kubernetes
  they include Multus and the device plugin.
- Sizing guidance is written per shape.
- A compact pair today has a resilient user plane and a single
  control plane: the CP runs on one box, and losing that box leaves
  the surviving UP forwarding its sessions without a CP for as long
  as the fault window allows (ADR 0026), with no new admissions,
  until the CP is back. Closing that is the open work above.
- A second lock backend, when it is designed, sits behind the same
  `-lease` flag and the same candidate. Nothing else in ADR 0055
  depends on the lock being a Kubernetes object.
- An install path for a box without Kubernetes is work this ADR
  creates and does not design.

## Alternatives considered

- **Kubernetes as the only deployment model (ADR 0003):** superseded.
  It makes an orchestrator a prerequisite for a single box, and it
  leaves the pair without a control plane lock all the same, since
  two single-node clusters share no API.
- **A two-node Kubernetes cluster for the pair:** rejected as ADR
  0003's amendment did; a two-node etcd has no fault tolerance.
- **Dropping the Kubernetes packaging:** rejected; the charts and the
  Lease are built and proven, and a central CP on an operator's
  cluster is shape (d).
- **Deciding the pair's lock here:** rejected; it is a stack feature
  and gets its research note first (rule 11).
