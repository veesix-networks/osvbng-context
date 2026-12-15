# Initial plan and endgoal

Living doc. Governs sequencing until superseded; cites ADRs 0001, 0004,
0085 and 0086 and
builds on `research/v1-lessons-and-tr459-direction.md`. Inputs fixed with
Brandon 2026-08-08: the first milestone terminates IPoE AND PPPoE together,
standalone CGNAT ships after BNG works, v0 goes maintenance-only, and the
first deployment target is a greenfield small ISP on a single node.

Status 2026-10-16: reopened by ADR 0018 after the ADR 0017 wind-down.
The phases below stand, with one insertion: the management plane (ADR
0019: config datastore, component-owned YANG, reconcilers, gNMI) is the
first M1 work item and precedes protocol breadth. ADR 0021 removes HA
from M2's deliverable list: resilience is an exit criterion of every
step from the first forwarding test, never a milestone of its own. The
near-term order at the end of this doc is historical; `todo.md` is the
live order.

Status 2026-12-05: ADR 0086 supersedes ADR 0003. Where a phase below
names a k3s node, a pod or a k3s bootstrap, Kubernetes is one packaging
of that step, not a requirement of it. The HA pair of M2 has its user
plane side built; its control plane failover without Kubernetes is open
work (ADR 0086).

Status 2026-12-15: that failover is built (ADR 0090: a lease from two
of three voters, the other CP and a witness), and so are the host
packages, the installer, the in-place update and the VM image (ADR
0098, ADR 0100). m2-acceptance.md's ACC-2 and ACC-13 prove them.

## Endgoal

A TR-459 disaggregated BNG platform where an operator can start on one
box running the control plane and the user plane, add a second box as an
HA pair, and grow to more sites or to distributed user planes with a
central control plane without repackaging (ADR 0086), open source under
AGPL-3.0-or-later and free to run (ADR 0085).

### Access technology x transport matrix

The attachment-circuit abstraction is what keeps this matrix orthogonal:
each access technology binds to an attachment circuit, each transport is a
way an attachment circuit reaches the UP. New transport, every access tech
gains it; not N x M implementations.

Access technologies:

- IPoE (DHCPv4, DHCPv6 IA_NA/IA_PD, SLAAC/ND, dual stack)
- PPPoE (PADI/PADO discovery, LCP, PAP/CHAP, IPCP/IPv6CP, dual stack)
- LAC (L2TPv2 tunneling subscribers toward wholesale LNS)
- LNS (terminating wholesale L2TPv2 sessions)
- L2 gateway (the v0 l2gw access-provider NNI model)

Transports an attachment circuit rides:

- untagged
- dot1q
- qinq (S/C VLAN tuple is line identity, per v0 convention)
- VXLAN (including EVPN-signaled dynamic VTEPs, as v0 proved)
- pseudowires / PWHE
- SR-MPLS

### Service scope

CP services: session lifecycle including the TR-459 packet-triggered
establishment methods (v0 implemented only the flows it needed; osvbng designs
from the spec call flows, see `../research/specs/tr-459.md`), DHCPv4/v6
server and relay, ARP/ND/RA handling, AAA (RADIUS auth, accounting,
CoA/Disconnect), QoS policy, CGNAT control (PBA and deterministic; TR-459.2
CP-centric vs UP-centric model is an open question), address pool
management, per-UP FRR routing orchestration (BGP, OSPF, IS-IS, LDP;
MPLS/L3VPN to v0 parity later).

Management surface (TR-459 Mi): standards-based from the design stage, not
bolted on: gNMI telemetry and NETCONF/YANG configuration alongside
Prometheus metrics and the CLI/API config tree.

UP features (the VPP plugin suite, imported and genericized): steering and
encap/decap for every transport above, session dataplane (IPoE/PPPoE/L2TP),
QoS enforcement (policing, shaping, HQoS), NAT dataplane, punt/inject,
virtual MAC / SRG, counters and telemetry, capability advertisement.

Deployment shapes: single node colocated; HA pair in one site; central CP
with distributed UPs; N+2 spare-UP capacity. All from the same charts.

### Parity yardstick

osvbng is done relative to v0 when the v0 robot/containerlab suites (ported to
drive osvbng deployments) pass. bngblaster remains the traffic oracle. Every
milestone below defines done as suites passing, not features existing.

## Constraints

- v0 is maintenance-only from now: bug fixes for existing users, no new
  features. All feature effort lands here.
- Greenfield first: no v0-to-v2 migration tooling in this plan. Config
  familiarity for v0 users is a nice-to-have, not a constraint.
- Single developer plus Claude sessions; phases are sequential with small
  overlaps, and every phase leaves the tree releasable.

## Phases

### Phase 0 - contract and foundation

The kernel artifact first (sequencing step 1 of the research note):

- UP state-model protobuf: attachment circuits, sessions, steering, QoS,
  NAT, MPLS, counters; capability handshake; desired-state reconcile and
  audit verbs. Versioned with breaking-change checks from day one.
- CPRi punt/inject stream contract with per-protocol registration.
- Repo skeleton per ADR 0004 (monorepo), build system, CI.
- Import the eleven VPP plugin repos: consolidation, neutral rename (needs
  the naming ADR), removal of osvbng-hardcoded paths, capability query per
  plugin. Plugin repos archived after import.

Exit: contract reviewed against every v0 southbound interface; plugins
build against the pinned VPP in CI.

### Phase 1 - walking skeleton (M0)

Single k3s node, CP pod and UP agent pod (VPP, DPDK), SCi association with
capability handshake, desired-state reconciliation creating attachment
circuits (untagged/dot1q/qinq), CPRi carrying punted frames, per-UP FRR
container managed by the CP. Definition of done: a statically configured
attachment circuit forwards traffic end to end, and a punted control
round trip works through the CP. (Originally written as an ARP round
trip; ARP never punts in osvbng, per the up-contract audit item 7 decision
made after this plan. The DHCP discover-to-ack round trip is the same
milestone in osvbng vocabulary, and is what tests/01-ipoe-punt proves.)

### Phase 2 - first real milestone (M1): dual-stack IPoE and PPPoE online

One subscriber of each type online on the single node, together, dual
stack: DHCPv4/v6 and ARP/ND/RA for IPoE; full PPPoE stack over CPRi with
PAP/CHAP against RADIUS; accounting; pool routes advertised via FRR;
untagged, dot1q and qinq access. Definition of done: ported v0 robot
suites for IPoE and PPPoE basics pass against the osvbng single-node
deployment under bngblaster.

### Phase 3 - shippable for a greenfield small ISP (M2)

What a first production deployment needs beyond M1: QoS enforcement
(per-subscriber policing/shaping, RADIUS-driven), CGNAT as a BNG service,
CoA/Disconnect, an installable experience (k3s bootstrap script, node
prerequisites, sizing guidance), operational surface (metrics, show/oper
equivalents, structured logs), HA pair on two nodes in one site (SRG,
virtual MAC, session sync). Definition of done: a small ISP could run
production on this and survive a node failure.

### Phase 4 - service and transport widening (M3)

- Standalone CGNAT as its own product (attachment circuits from static
  config, no BNG subscriber machinery), the unbundling proof.
- LAC and LNS wholesale.
- VXLAN, pseudowire and SR-MPLS transports.
- l2gw ported onto the attachment-circuit model.

### Phase 5 - distribution (M4)

Central CP cluster, multiple UPs across sites, SRG spanning UPs, N+2 spare
capacity, bulk sync and UP replacement, CP sharding by UP/SRG with lease
takeover, UP survivability hardening for WAN separation. PFCP adapter
enters here if interop demand exists.

## Near-term order of work

1. Plugin suite naming ADR, then Phase 0 contract drafting starts.
2. Session-store ADR (single-node friendly, scales central; constrained by
   ADR 0003).
3. SCi/CPRi wire details ADR (gRPC shapes, backpressure, association).
