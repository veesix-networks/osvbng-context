# v0 lessons and the TR-459 direction

Distilled from the osvbng kickoff discussions (2026-08-08). This is research, not
decision: each section that hardens becomes an ADR.

## Why an osvbng

v0 proved the product (BNG on VPP with Go control logic, HA pairs, plugin
ecosystem) but bakes in three assumptions osvbng removes:

- **Monolith deployment.** Control logic and dataplane ship together, so you
  cannot scale or place them independently, and every southbound is in-process.
- **BNG-centric layering.** Services (CGNAT, QoS, l2gw) attach to subscriber
  state, so standalone CGNAT without BNG session machinery is impossible.
- **Imperative dataplane programming.** `pkg/southbound` is imperative Go
  interfaces leaking VPP handles (sw_if_index in types); HA restore,
  interface-deletion cleanup and cross-peer ifindex bugs were all symptoms of
  call-ordering state instead of reconciled desired state.

## Target architecture (TR-459 CUPS)

- **DBNG-CP**: Kubernetes-native, horizontally scalable set of controllers
  over a replicated session store, sharded by UP or SRG with lease-based
  ownership (session churn rules out naive multi-writer).
- **DBNG-UP**: thin agent colocated with the dataplane. VPP first (v0's
  `pkg/southbound/vpp` is roughly 80 percent of this agent already), later
  SONiC/SAI, Cisco Service Layer, Broadcom SDK. UPs may live outside the
  cluster (bare metal VPP, hardware) while the CP stays in k8s.
- **Three interfaces**, mapping TR-459:
  - SCi (state control): our own gRPC/protobuf contract first, PFCP with BBF
    extensions as a CP-side adapter later for interop with commercial UPs.
  - CPRi (control packet redirect): the punt/inject path as its own
    bidirectional channel with per-protocol registration, attachment-circuit
    identity carried as metadata, separate backpressure from state
    programming (PPPoE storms are latency-sensitive).
  - Mi (management): the config/show tree, CP-side.

### The kernel: a desired-state UP contract

The single highest-leverage artifact is a versioned, serializable definition
of what a user plane holds: attachment circuits, sessions, steering, QoS,
NAT, MPLS, counters. The CP computes desired state per UP; the UP agent
reconciles its dataplane against it. Stable logical keys only, never
dataplane handles; the agent owns the logical-key to sw_if_index mapping.
This makes UP restart (reconcile from scratch), HA standby (same state on a
second UP), N+2 (rebalance shards to a spare) and audit (diff loop) fall out
of one mechanism.

### Layering: attachment circuits unbundle the services

Define a generic attachment circuit (physical port, dot1q, qinq tuple,
pseudowire, VXLAN binding). Services attach to attachment circuits and
prefixes, never to subscriber sessions. BNG subscriber management becomes one
producer of attachment circuits among peers (bng, cgnat, l2gw, lac/lns), all
CP-side plugins emitting desired UP state. This is what makes CGNAT-only
deployments a first-class product.

### Capability advertisement

Not all UPs can do all features (SONiC does QinQ steering and counters, never
PPPoE termination). The UP declares capabilities at association; the CP
refuses or degrades config it cannot place. PFCP's UP Function Features is
the precedent; our handshake needs the same and it doubles as the plugin
version/feature query.

### HA under CUPS

- CP HA becomes boring: stateless-ish controllers over the store, standard
  k8s failover. Sharding is the one real design constraint.
- UP HA stays hard and stays close to v0: SRG becomes a CP-managed object
  spanning UPs; virtual MAC and route-driven failover carry over. Desired
  state upgrades 1+1 to N+2: standby capacity is which spare UP gets an SRG's
  state, with pre-program vs program-on-failover as a per-SRG policy knob.

### Routing placement (open)

Subscriber pool routes must be advertised from where traffic lands, the UP.
Candidates: FRR colocated per-UP (CP pushes pool config down, closest to
v0's internal/routing, local convergence, agent becomes dataplane plus FRR
shim) vs CP-central routing injecting next-hops toward UPs. Leaning per-UP
FRR for v2.0.

### Cloud native mechanics (mostly solved territory)

UP pods: Multus plus SR-IOV device plugin or vfio, hugepages, CPU manager
static pinning, DaemonSet on labeled dataplane nodes. CP: Deployments with
HPA. The SCi association and CPRi tunnel are the only CP-to-UP wiring, so UP
placement is location-agnostic by construction.

## VPP plugin suite: generic DBNG-UP for VPP

The eleven v0 plugin repos plus a thin agent are a product in their own
right: a generic TR-459 DBNG-UP anyone's CP can drive, which is the same
statement as any BNG can use the plugins. Findings and direction:

- Consolidate the separate plugin repos into one UP tree: one VPP version
  pin, one CI matrix, one release artifact set per VPP release. v0's ABI pain
  (wipe-release, exact package pinning, silent crashes) is largely eleven
  repos tracking one VPP independently.
- Rename with a short neutral prefix (upstream VPP owns pppoe, nat44-ed,
  det44, so bare feature names collide). CGNAT should sit outside any
  bng prefix to keep the unbundling honest. osvbng occurrence counts per
  plugin run 23 to 718 including file and .api message names: mechanical,
  but a hard API break for CP bindings, so rename exactly once at osvbng import,
  never in-place in v0.
- Genericize behavior, not just names: no hardcoded /var/run/osvbng paths,
  every runtime parameter via .api or startup.conf, punt/redirect targets
  registered dynamically by whichever CP connects, capability/version query
  message per plugin. The documented binAPI becomes the UP contract.
- Licensing: this note argued Apache-2.0 for the plugins, and the
  plugin suite is Apache-2.0 in osvbng-vpp (ADR 0025, ADR 0085).

## Authorship audit of v0 (2026-08-08, facts)

- All eleven osvbng-vpp-plugin-* repos: solely Brandon (git shortlog
  verified).
- v0 main repo: Brandon ~386 commits plus four external contributors, GPL, no
  CLA. Christopher Adigun #130 (one Dockerfile line), Saphal #251 (dev VM
  scripts), kbu9999 #301 (49 lines parent-interface promisc in
  pkg/southbound/vpp/interfaces.go, the one likely port target), nicko170
  #284 (community cgnat-http-exporter plugin, self-contained). How a
  ported file with external work is marked is ADR 0085 point 2.

## Target scope sketch (input to the initial plan)

Access technologies times transports, the endgoal matrix:

- Access: IPoE, PPPoE, LAC, LNS.
- Transports an attachment circuit can ride: untagged, dot1q, qinq, VXLAN,
  pseudowires, SR-MPLS.
- CP service scope: DHCPv4/v6 (server and relay), ARP/ND/RA, AAA (RADIUS,
  CoA), session lifecycle, QoS policy, CGNAT control, routing via FRR.
- UP feature scope: the plugin suite above plus steering, QoS enforcement,
  NAT dataplane, counters/telemetry.

## Sequencing (strangler, not big bang)

1. UP state model protobuf: attachment circuits, sessions, steering, QoS,
   NAT, MPLS, counters, capability discovery, reconcile/audit verbs. Pure
   design, forces every layering question into the open.
2. Wrap v0's southbound behind that contract in-process to flush out every
   place handler code cheats past the abstraction, with v0's test suites
   still green.
3. Split the punt path onto CPRi.
4. Cut the process boundary: UP agent as its own binary, then its own pod.
   De facto TR-459 with one UP.
5. Refactor the CP into producer/consumer plugins over attachment circuits;
   standalone CGNAT falls out here.
6. Multi-UP, N+2 SRG placement, PFCP adapter, as the market pulls.
