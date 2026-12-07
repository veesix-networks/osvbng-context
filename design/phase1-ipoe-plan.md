# Phase 1: a working IPoE BNG on the osvbng framework

Fixed with Brandon 2026-10-16. Phase 1 brings one IPoE subscriber
population online on a single node, over any Ethernet handover, with
DHCPv4 and DHCPv6 in server, relay and proxy modes, AAA, IPAM and
configuration over gNMI, resilient on a two-UP subscriber group from
the first forwarding test (ADR 0021), built so that PPPoE, L2TP and
every further transport are additions to the same framework, never a
second one.
This doc orders the work; the gap analysis and the later phases are
in `v0-parity-plan.md`; the long-range plan is
`initial-plan-and-endgoal.md`, whose M1 this reshapes (IPoE first,
PPPoE second, on the same seams).

## The one rule phase 1 exists to prove: no direction lock-in

v0 locked features to the first implementation that worked: one
access protocol's assumptions in the core, VPP vocabulary in the
southbound, one handover shape in the config tree, policy hardcoded
where the design had a gap. Every later feature paid for it. Root
CLAUDE.md rule 9 states the test; this doc applies it to every step.

The five questions, asked of every phase 1 change before it merges:

1. Could a second access protocol (PPPoE, L2TP LAC or LNS) be added
   without touching this code? The seam is the pipeline frontend
   interface (`cp-admission-pipeline.md`): frontends own wire formats
   and protocol FSMs, the core owns identity, AAA, IPAM, services,
   install and terminate.
2. Could a second transport (VXLAN, pseudowire headend, SR-MPLS, and
   tags inside any of them) be added without touching this code? The
   seam is the contract: the AttachmentCircuit transport oneof, the
   CircuitRef arrival oneof, and capability gating at Hello.
3. Could a non-VPP UP implement this? The seam is the driver boundary
   (ADR 0014, 0015) and the dataplane-neutral vocabulary rule
   (`up-contract.md` modeling rule 8).
4. Is any policy hardcoded that an operator, RADIUS or a plugin should
   choose? The seam is rule 8a: the code refuses the case honestly
   until the policy is decided.
5. Does this behave correctly with the SGRP in Backup on this UP and
   Active on another, and across a switchover in both directions,
   without a protocol-specific HA path? The seam is the journal
   projection of every entity to every group member and the Srg
   entity's state (ADR 0021, TR-459 section 4.4).

A no on any question is a design gap fixed before the feature lands.

## Resilience on every step (ADR 0021)

HA is not a step. From step 2 the lab runs two UPs in one subscriber
group, the CP projects every entity to both, and each step's exit
includes a CP-managed switchover (TR-459 4.5.47.2) that is hitless
for whatever that step brought online, plus the independent UP
switchover (4.5.47.4) where the step touches logical port state or
routing. v0's HA suites are therefore exits of the steps that create
their sessions: 02 and 37 at step 3, 16 at step 4, 14 at step 6, 17 at
step 8. Every component written in phase 1 carries its resilience
contract next to its YANG, verifier and reconcilers.

## Scope

In: DHCPv4 server, relay and proxy; DHCPv6 server, relay and proxy
with LDRA; RA; IPoE sessions in unified and independent dual-stack
modes; AAA with local and RADIUS providers (auth, accounting, CoA,
Disconnect); IPAM with pools, static assignment and per-VRF pools;
untagged, single-tagged and double-tagged handover on physical ports
(N:1 and 1:1 as v0's reference deployments name them); configuration
over gNMI with commit, history, rollback and confirmed commit;
operational state over gNMI with Prometheus; per-UP routing with pool
advertisement; restart survival of sessions; subscriber group
resilience across two UPs with virtual MAC, hot standby projection,
CP-managed and independent switchover, and prefix advertisement
following the active (TR-459 section 4.4, R-129 to R-135).

Out, but built for: PPPoE (phase 2) and L2TP (WP10, M3, in the
parity plan; ADR 0069 to 0073) on the same pipeline, SGRP-aware by
construction, VXLAN and pseudowire headend transports
(phase 3 on the same transport oneof), QoS and CGNAT (phase 2 and 3),
NETCONF (M2), partial-state backup as a UP capability (4.4.10.1;
phase 1 UPs advertise full state only).

## Contract v0.2: transport composition and the resilient Srg

Two additions, one contract revision, both before the `access` YANG
module at step 2.

The Srg entity gains the resilience information TR-459 4.4.10 lists:
requested state Active, Backup or Track Logical Port; the associated
logical port; backup strategy full or partial; per-prefix
advertise-when-backup and routing policy references for active and
backup; the active and backup actions held irrespective of state
(4.4.7). Logical port resilience groups (4.4.9) are configuration in
the access module. Sessions already reference their group; the
projection to every member is the journal's job (ADR 0011).

Today VlanTransport names a DataplanePort and tags; VxlanTransport
and PseudowireTransport are alternatives in the same oneof. Brandon's
requirement includes double-tagged circuits inside a VXLAN or
pseudowire handover, which the oneof cannot say. Before the `access`
YANG module is written (step 2), the contract gains transport
composition: a circuit's handover is a parent plus an encapsulation
stack, where the parent is a DataplanePort today and a pseudowire
headend or VXLAN terminator later, and the stack is zero, one or two
tags with TPIDs. The arrival context mirrors it. This is contract
v0.2, a minor addition under modeling rule 7, and it is what makes
question 2 answer yes for every later transport.

## Order of work

Each step names its exit test. v0's suites are the yardstick, ported
to the osvbng lab and asserting correct behavior where v0's was nominal.
The order mirrors how v0 was built and tested (suites 01, 03, 05, 07,
26, 35, 36, 23, 32 in that sequence), because that order was learned
on real deployments.

| Step | Scope | Exit |
| --- | --- | --- |
| 0 | M0 leftovers: lab verification of the L2-ignorant CP; static AC forwarding assertion with a core-side endpoint | tests/01-ipoe-punt green on the box; static AC passes traffic |
| 0b | Repository topology (ADR 0023): `vpp/` and `context/v1` submodules, `up/vpp` removed, Makefile and Dockerfile.up on the submodule's artifacts, bindings regenerated from osvbng-vpp, driver on osvbng_punt's shared-memory protocol, bng_punt deltas offered upstream, plugin guide additions merged into osvbng-vpp | tests/01-ipoe-punt green on the osvbng-vpp artifacts; no plugin source in this tree |
| 1 | Config component (ADR 0019): schema loading, transaction API, generations, rollback, confirmed commit, memory persistence; component runtime and in-process bus (ADR 0016); gNMI Capabilities, Get, Set; impact class per diff and commit acknowledgement (ADR 0022) | compose rig drives config over gnmic (make rig-check); convergence asserted; the disruptive-commit refusal is proven on the rig since step 2 (a handover change without acknowledgement) |
| 1b | UP intended state (ADR 0022, design/intended-state-and-recovery.md): local desired-state mirror, dataplane adoption on attach, VPP supervised independently of the agent, StatusReport applied generation and epoch, ADR 0010 audit digest | tests/02-recovery matrix green: CP kill, agent kill, VPP kill with the CP up and with it down, each with blaster verified flows never dropping; the hitless redeploy case landed at step 2 with the access module |
| 2 | Contract v0.2: transport composition and the resilient Srg; `access` and `network-instances` YANG modules with logical port resilience groups; sci-render reconciler; untagged, dot1q and qinq circuits from config; driver Srg support (BACKUP gating of gateway replies, virtual MAC at inject); second UP in the lab, both members of one group | the three handover shapes forward statically on the active UP; CP-managed switchover moves forwarding to the other UP; suite 24 VRF isolation |
| 3 | dhcpv4 on rfc2131, rfc2132, rfc3046 with every message type; lease lifecycle in the journal; ipam component (pools, static, per-VRF, exclusions); local AAA provider on the CP store; ipoe component as the first frontend, sessions tagged with their SGRP and projected to both UPs | suite 03 (v4 half), 36; suites 02 and 37 for IPoE (sync, graceful switchover, hitless) |
| 4 | aaa component with provider chain; RADIUS auth and accounting on rfc2865, rfc2866, rfc2869, rfc5997; attribute mapping with enforced Session-Timeout, Idle-Timeout, Acct-Interim-Interval, Framed-Route; VRF-bound RADIUS sockets; accounting continuity across switchover (counters from the active UP's reports, no duplicate Start) | suites 05, 29, 16 |
| 5 | DHCPv4 relay (giaddr, option 82 formats, server failover) and proxy (local renewals until T1) as ipoe frontend variants; proxy bindings and relay state survive switchover | suite 07 on the group |
| 6 | dhcpv6 on rfc8415 server, relay (options 18, 37, 38) and proxy; LDRA on rfc6221; RA on rfc4861 with RDNSS (rfc8106) and MTU; unified and independent dual-stack modes; RA and NA from the virtual MAC on the active only | suites 03 (v6 half), 26, 35, 14 |
| 7 | Operational state: component `config false` trees, applied-generation, gNMI Subscribe ON_CHANGE and SAMPLE, Prometheus reader, CLI show over gNMI; session counters from UP SessionStatsReport; SGRP state and per-UP role in the state tree | suite 01 equivalents for sessions and stats; show-path checklist for ipoe, ipam, aaa, interfaces, srg |
| 8 | Routing: per-UP FRR sidecar, routing entities over the SCi, PoolRoute from IPAM pools with per-SGRP active and backup policy (R-135), ZAPI and BMP feeds into StatusReport, Track Logical Port state driving independent UP switchover (4.4.7) | suite 01 (OSPF and BGP up, pool advertised by the active), 20, 17 |
| 9 | CoA and Disconnect on rfc5176 as a re-run of the Services stage; restart survival (CP restart with lease takeover, one UP restart inside the group, both) with the journal and UP epochs | suites 23 (with real reprogramming), 32, 15 |

Phase 1 is done when steps 0 to 9 are closed and a greenfield ISP
could run IPoE subscribers on one node from a Helm install.

Plugin imports ride the step that first needs them: bng_ipoe landed
when step 4's accounting needed its counters (ADR 0036, written new to
ADR 0034's shape, not imported; the M0 host-route session shape is
gone), nothing else in phase 1.

## What phase 2 and 3 add without reopening phase 1

- Phase 2: pppoe frontend and the PPP library (rfc2516, rfc1661,
  rfc1332, rfc5072, rfc1334, rfc1994, rfc4638) with LCP echo offload;
  l2tp frontend for LAC and LNS (rfc2661, rfc2868 in the RADIUS
  provider), both SGRP-aware from their first commit (LCP echo
  offload suppressed on BACKUP is already in the contract, L2TP
  tunnels journaled and projected like sessions; L2TP moved to WP10
  of the parity plan and is one l2tp component, ADR 0069 to 0073); CP-arbitrated
  placement across group members (load balancing); QoS. Each is a
  new component with its own YANG, verifier, reconcilers and
  resilience contract; no phase 1 file changes except the todo.
- Phase 3: VXLAN and pseudowire headend as new parent kinds in the
  transport composition; EVPN over the routing feeds; CGNAT and L2GW
  as peer services on circuits.

If adding any of these requires editing a phase 1 component, that is
a rule 9 failure to fix in the component, not a reason to fork it.

## Repository topology

v0 ended as three repos: osvbng (control plane), osvbng-vpp (the VPP
build with patch queue and the plugin suite, so dataplane hotfixes
ship on their own cadence) and osvbng-context (design memory as a
submodule shared by all three). osvbng today is one monorepo (ADR 0004)
with design memory in-repo (ADR 0001) and the VPP build in-tree under
up/vpp with the same containerized, patch-queued pipeline (ADR 0012).

Decided 2026-10-16 (ADR 0025, superseding ADR 0023 the same day): osvbng
adopts v0's workflow shape with new repos. osvbng-vpp (Apache-2.0 from
its first commit, the `bng_` suite rebuilt to standard one plugin at a
time) is the `vpp/` submodule; osvbng-context (this directory with its
history) is the `context/` submodule of both osvbng and osvbng-vpp;
`up/vpp` goes. osvbng-vpp and osvbng-context stay study references;
nothing enters osvbng-vpp without passing the review bar. The migration
is step 0b below.

FRR: no fork for now. The routing architecture gets real-time events
from ZAPI and BMP, both upstream interfaces, and configuration through
frr-reload or the gRPC northbound. If FRR ever needs a change, it is a
patch queue in the osvbng-vpp shape, upstream first; a fork is what a
patch queue is designed to avoid. Revisited only if the routing ADR
finds something upstream FRR cannot give.
