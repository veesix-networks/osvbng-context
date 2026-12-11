# UP contract (SCi + CPRi) v0 draft

Living doc for `api/proto/osvbng/up/v1` and `api/proto/osvbng/cpri/v1`. Phase 0 kernel
artifact (initial plan). Status: v0 draft for iteration; no codegen until
the build system lands. Governing decisions: ADR 0006 (interface roles),
ADR 0005 (plugin naming), the porting discipline, and the research note's
"kernel" section.

## Modeling rules

1. **Desired state, not verbs.** The CP asserts entities; the UP
   reconciles. No add/delete RPC pairs, no call-ordering contracts. The
   only imperative surface is `Action` (consumed-once events like SRG
   announce bursts), kept deliberately rare.
2. **No dataplane handles on the wire.** v0 leaked sw_if_index through
   every southbound signature and paid for it in HA (ifindexes are
   node-local). Entities carry CP-allocated stable string ids; the agent
   owns id-to-handle mapping.
3. **References by id.** Sessions reference ACs, bundles reference named
   policies (QosPolicy, Acl, NatPool), so policy edits re-resolve without
   rewriting sessions.
4. **AAA never crosses the SCi.** The UP sees resolved outcomes
   (ServiceBundle), never RADIUS attributes.
5. **Capability-gated.** The UP advertises technologies, transports, NAT
   modes and limits at Hello; the CP refuses or degrades what cannot be
   placed.
6. **Generations, not clocks.** Ordering and resume ride a per-shard
   monotonic generation; audit compares digests at generations.
7. **Adding an entity type or field is minor; changing one is major.**
   Breaking-change checks arrive with the build system (buf).
8. **Dataplane-neutral vocabulary (added 2026-08-08).** v0's southbound
   leaked VPP-only terms and logic until VPP was irreplaceable; the
   contract is the line that prevents the rerun. If a field name or
   concept only makes sense to a VPP engineer, rename it to state the
   INTENT and let the driver own the mechanism (worked example:
   lcp_pair became kernel_mirror). The studied counter-example is
   VyOS's config-model-to-renderer split
   (context/research/reference-repos.md): the model never speaks
   backend vocabulary, so backends stay swappable. Review question for
   every contract change: could a SONiC or hardware UP implement this
   field without reading VPP docs?

## Reconciliation flows

- **Steady state:** `Apply` batches in generation order; per-entity
  `EntityStatus` reports (OK, PENDING_DEPENDENCY, REJECTED, ERROR).
  Dependency resolution is UP-internal retry, so the CP never sequences
  applies around references.
- **Agent restart / new UP:** `Hello` carries the last applied
  generation; the CP either resumes incrementally or runs mark-and-sweep
  (`SyncBegin` ... entities ... `SyncEnd`, sweep removes everything not
  re-asserted). UP restart, HA standby programming and N+2 rebalance are
  all this one mechanism.
- **Placement (ADR 0029):** an `Apply` with `logical_up` set is placed
  on that UP only; a UP's desired state is the shard-wide set with
  its own placements on top, and a placement shadows the shard-wide
  entity with the same key. The wire never carries the field. A
  resilience group is the same id placed per member with that
  member's requested state.
- **Audit:** per-type digests over canonical encodings; mismatch scopes
  a dump-and-diff to one entity type.

## Entity inventory and v0 lineage

| Entity | Replaces (v0 southbound) |
| --- | --- |
| DataplanePort | (new: up-node-lifecycle NIC roles) |
| Vrf, CoreInterface | Interfaces, Tables, Addressing residue |
| AttachmentCircuit.ipv6_ra, Srg.gateway_ipv6_addresses (ADR 0041; Ipv6RaProfile and MulticastRoute deleted at contract v0.5) | IPv6, Multicast |
| AttachmentCircuit + transports | SubinterfaceParams, vxlan/pw binding |
| PuntPolicer, TriggerRange | Punt, L2GWTriggerSVLANRange |
| L2gwCircuit | L2GW |
| QosPolicy, SchedulerProfile, Acl | Sessions.ApplyQoS/Scheduler, Policy |
| IpoeSession, PppoeSession | Sessions (IPoE/PPPoE families) |
| L2tpTunnel, L2tpSession (the LNS session), PppoeSession.handoff (the LAC session), AttachmentCircuit's l2tp transport, Srg.local_addresses (contract v0.15, ADR 0073) | Sessions (L2TP family, unfused per the porting discipline) |
| NatPool, NatMapping, NatBypass | CGNATDataplane |
| Srg (+ SrgAnnounce action) | SRGDataplane |

Deliberately absent:

- **Routes/FIB entities.** Subscriber reachability derives from session
  entities inside the UP; core routing rides per-UP FRR (pending routing
  ADR). v0's fib-control adjacency surface is dead code (ADR 0005).
- **Statistics.** Telemetry is gNMI (ADR 0006); the contract carries only
  what reconciliation needs (status, digests, counts).
- **v0's LoadInterfaces/Dump* surface.** Reads for shows/state go via
  gNMI operational state, not the SCi.

## CPRi notes

Separate stream, separate backpressure (storms must not head-of-line
block state programming). Circuit identity is metadata (`CircuitRef`)
including raw port/VLAN arrival context, so trigger punts that precede
any AC carry everything session establishment needs (TR-459
packet-triggered methods). Punt selection is SCi desired state; CPRi only
moves frames. Punt policers are day-one (management-link sizing).

**Driver punt boundary (fixed with Brandon 2026-08-08).** v0 never
abstracted the node-internal punt leg: control logic consumed VPP's
punt/SHM socket format directly, welding the punt path to VPP forever.
osvbng inverts it: the agent's Dataplane driver interface grows
`Punts() <-chan UpFrame` and `Inject(CpFrame)`, and the DRIVER
translates its dataplane's punt mechanism into contract form at its
edge: VPP punt-socket headers (sw_if_index and friends) become
CircuitRef inside the VPP driver, never past it. The node-internal
transport (VPP punt socket, memif, whatever a future dataplane offers)
is the driver's private business; the bng_punt-to-driver header is a
small VERSIONED node-internal protocol, ours on both ends but still
versioned. The agent only consumes the driver's channel and calls
Inject; nothing outside the driver ever touches a punt socket. The
Mock driver ships the same shape for tests. Implemented in
internal/agent (Dataplane.Punts/Inject, ForwardPunts) and wired in
cmd/osvbng-up; the VPP driver fills in the translation.

**Dataplane epochs and resync (fixed with Brandon's queue 2026-08-09).**
A dataplane can restart underneath a live agent, and when it does the
dataplane is empty while the agent's ledger and the CP's view both say
programmed. The rule: one driver Run lifetime is one dataplane epoch,
and an epoch bump invalidates ALL programmed state.

- The driver clears its handle registry the moment a new attachment
  succeeds; nothing keyed by a dataplane handle may survive into a new
  epoch (rule 5: an index outliving a restart in a cache is the same
  bug as an index on the wire).
- The agent treats the end of a driver Run as "everything I applied is
  gone": it resets its applied generation to zero and drops the
  current SCi association, so the re-association Hello advertises
  generation 0 and the CP full-syncs. Today the CP full-syncs on every
  association anyway; the generation reset is what keeps this correct
  the day delta sync exists, so it ships now, not then.
- Reconcile then re-applies every entity through the driver, whose
  empty registry makes each apply a genuine re-program rather than a
  stale no-op.

The recovery path is therefore the SAME full-sync machinery every
other failure uses; a dataplane restart is not a special case, just
another reason the applied generation went backwards.

## Open items (iterate before freezing v1.0)

- Wire details ADR: chunking, backpressure, flow control, association
  takeover semantics, TLS/identity binding to enrollment certs.
- IP/MAC encoding: strings for v0 debuggability; measure and likely move
  to bytes for session-storm efficiency before freeze.
- UP-centric NAT mode entities (TR-459.2 3.3.2) once the model question
  settles.
- SrMplsTransport is a placeholder pending the SR design.
- QosPolicy/Acl rule fidelity vs v0 configs; HQoS tin details.
- (closed 2026-12-01, ADR 0071 and ADR 0073) L2tpTunnel is
  CP-managed: the CP runs the control channel over the CPRi and
  programs the tunnel, as TR-459 4.5.22, 4.5.24 and 6.5.4.1 have it.
  The entities' shape after ADR 0073: the group on both, the LAC
  session as a PppoeSession with a bridge member, L2tpSession as the
  LNS session. In the protos since v0.15 (vbng #555), below.
- Digest canonicalization spec (field ordering, deterministic
  serialization) must be written before audit ships.
- (done 2026-08-09) CircuitRef arrival context is now a oneof mirroring
  the transport kinds: VlanArrival (untagged = both vlans 0),
  VxlanArrival (VNI), PseudowireArrival. A UP emits only the arrival
  kinds whose transports it advertises.
- **SteeringPolicy entity (service chaining direction, fixed with
  Brandon 2026-08-08).** Steering primitives, not SFC orchestration.
  On-box chain order (SDF/ACL, QoS, NAT) is a documented contract
  guarantee, never programmable. Off-box: a SteeringPolicy referenced
  from ServiceBundle/AC, per direction, with three capability-gated
  variants: service VRF, SR policy (segment list incl. service SIDs),
  next-hop redirect. No NSH (industry outcome) unless a customer
  arrives holding an NSH network. SDN programmability is CP-side only:
  RADIUS/Mi/policy plugins (ADR 0007) select steering_policy_id at
  establishment or via CoA; external controllers never write to the UP
  (single-writer invariant). TR-459 4.2.4.1 Traffic Steering Function
  is the frame. Integrated CGNAT = ServiceBundle flag; external CGNAT =
  SteeringPolicy; migration between them is a policy change, not a
  model change.

## Establishment timing: immediate vs delayed is generic, by construction

TR-459 defines every access protocol's session creation in two variants:
immediate (program UP state early in the exchange, enrich it as the
exchange completes) and delayed (run the whole exchange over CPRi, then
program the fully-formed session once): IPoE 4.5.4/4.5.5, DHCPv6
4.5.7/4.5.8, PPPoE 4.5.16/4.5.17, LNS 4.5.24/4.5.25. The contract
expresses both without knowing the difference, which is the point:

- **Delayed** = one Apply of the complete session entity after the CP
  finishes validation. The default posture; protects UP resources from
  half-open storms.
- **Immediate** = an early Apply of a skeleton entity (MACs, AC,
  pppoe_session_id; no addressing) followed by updates as addressing
  and services resolve. Partial entities are ordinary desired state;
  punt selection on the AC keeps establishment-stage frames (PPPoE
  LCP/auth, DHCP) flowing to the CP while the skeleton exists.

The protocol state machines (DHCP, PPPoE discovery and PPP, L2TP
control) live entirely CP-side as CPRi consumers. Immediate-vs-delayed
is therefore a per-service CP policy knob deciding WHEN to Apply, inside
a protocol-generic admission pipeline (trigger, identify, authenticate,
address, install); the wire contract never grows per-method shapes. The
CP-side pipeline design gets its own doc when the CP skeleton lands
(todo).

Transport note: AttachmentCircuit is TR-459's logical port plus the
V-interface encapsulation; L2TP and MPLS network-side encaps satisfy
R-3/R-105. VXLAN and SR-MPLS as ACCESS transports go beyond the base
spec deliberately and are capability-advertised extensions.

**Ports have no access/core type, on purpose (validated with Brandon
2026-08-09).** v0 classed interfaces as access or core in config; osvbng
did not carry that split into the contract and must not grow it back.
DataplanePort is just a named NIC; access-ness is a property of the
entity placed on it (AttachmentCircuit) and core-ness likewise
(CoreInterface), and both draw port names from the same namespace. The
VXLAN and pseudowire transports reference no port at all: they
terminate on an address or a neighbor, reachable over whatever underlay
routing exists. The l2tp transport (v0.15) is the third of that
kind: an address of the circuit's group in a network instance.
Consequently a spine/leaf UP with only fabric-facing
ports is a fully valid shape: CoreInterfaces route the underlay and
every subscriber arrives on a portless transport. "access0" in examples
is operator naming convention, never contract semantics.

Two gaps this stance exposes, owed before the non-VLAN transports land:

- (closed 2026-08-09) CircuitRef arrival is transport-shaped: the
  oneof carries VLAN, VXLAN or pseudowire arrival, so trigger punts on
  any access transport can state their raw context.
- Nothing prevents a CP asserting an AttachmentCircuit and a
  CoreUplink on the same (port, vlan). Placement collision is CP
  admission's job (cp-admission-pipeline.md) and must be checked
  there, not discovered as dataplane programming errors.

**Port names are the HA-portable identity (fixed with Brandon
2026-08-08).** Modeling rule 2 says no dataplane handles on the wire,
and the reason is HA: an sw_if_index is node-local, so a subscriber tied
to one could not be programmed on the standby. The positive half of that
rule is what `port` actually names. It is never a VPP interface name
either (`TenGigabitEthernet0/1/0` differs across UPs with different
NICs): it is `DataplanePort.name`, the operator-facing role name
("access0"), and AttachmentCircuit transports reference that. Each UP
maps that name to its own local handle and keeps the mapping to
itself. The binding of a role to a device (a PCI address, a kernel
interface) is the node's, in the UP chart's values, and never crosses
the SCi (ADR 0052 point 1); the draft's `pci_address` is reserved.
Since vbng #346 the CP places one `DataplanePort { id, name, mtu }`
per configured port on its UP; a bound port forwards only once its
entity applies, a role the node binds nothing to is refused by name,
and a group's members carry one MTU per port (the access verifier).

Consequences that bind:

- An SRG spans UPs and lists ac_ids, so every AC in it must be
  programmable on both members. That holds only if both members carry
  DataplanePort entities with the SAME names for the same roles. Port
  naming is therefore part of SRG admission, not free-form per-node
  config: the CP validates that an SRG's members can resolve every port
  its ACs reference, and refuses the group otherwise.
- The same applies within one UP across restarts. sw_if_index is not
  stable across a VPP restart, so the agent's name-to-handle map is
  rebuilt on reconnect and any index-keyed cache is invalidated with it.
  An index that survives a restart in some cache is the same class of
  bug as an index on the wire.
- The UP driver's punt path obeys this too: a punt descriptor carries
  sw_if_index because that is all the dataplane knows, and the driver
  resolves it to the port name the CP would recognise before the frame
  becomes a CPRi CircuitRef. An unresolvable index is a dropped frame
  with a counter, never a guess.

## TR-459 compliance audit (2026-08-08)

v0 checked against TR-459 section 5.1 requirements (R-1 to R-41) and the
section 4.5 call flows, prompted by the concern that v0 shapes were
leaking in. Verdict: the architecture aligns (traffic detection and
forwarding state R-1/2/16, reliability R-7, extensibility R-8, liveness
R-9, punt rule programming R-13, capability determination R-14, session
status sync R-18, per-session QoS modify R-24, VRF selection R-25, the
immediate/delayed session creation split is CP-side timing our model is
agnostic to). Six gaps found, now on the iteration list:

**v0.1 status (same day):** items 1, 2, 3, 4, 6 and 7 are implemented
in the protos (reports.proto: SessionStatsReport with final-on-delete,
StatsQuery, SessionEvent, StatusReport; framed_routes; LcpEchoOffload
with R-108 gating; ACL chains; punt enums stripped of ARP/ND). Item 5
is partially implemented (Srg gained state enum, gateway addresses,
owned prefixes); richer SGRP error signaling waits for the HA design.
Wire mechanics are ADR 0010.

**v0.4 (ADR 0039, 2026-10-23):** the server CPRi. `CircuitRef.arrival`
gained `core_interface` (a server-originated control packet
redirected from an uplink, the CoreInterface's id, no ac_id), `CpFrame`
a `target` oneof with `network_instance` (the UP routes the IP payload
in that instance from an address it holds), `CoreInterface` gained
`punt_protocols` and `Capabilities` `server_cpri`. Additive on the
wire; the oneof around the existing `circuit` field is the one change
`proto-breaking` flags on the v0 draft. design/dhcpv4-relay-and-proxy.md
has the semantics.

**v0.15 (ADR 0073 with ADR 0069 point 2, ADR 0078 point 9 and ADR
0080 point 8; vbng #555, 2026-12-03):** the L2TP revision, one PR,
before any code that uses it. design/l2tp.md, "The contract", is the
change list and the semantics; what follows is the contract as it
now reads.

- **The entities carry their group and a LAC session is one entity.**
  `L2tpTunnel` has `srg_id`, `data_checksum`, an optional
  `control_dscp`, and `control_rate` with `control_burst`; our port
  is 1701 and is not carried; `peer_tunnel_id` and `peer_port` are
  zero until learned and change in place. `L2tpSession` is the LNS's
  session only: `ac_id` (the tunnel group's circuit), `srg_id`,
  `ppp_mtu`, `ipv6_ra`, `send_sequence`, an optional `session_dscp`,
  beside the `lcp_echo_offload` it already had. `PppoeSession` has
  `oneof handoff` with one member, `L2tpBridge l2tp`: the tunnel's
  entity id, both session ids and an optional `session_dscp`. A
  second handoff protocol is a second member.
- **The transport and the arrival** (the rule 9 seam, one member
  each). `AttachmentCircuit.transport` has `L2tpTransport l2tp`: the
  network instance, the local address, the peers' prefixes and
  `setup_rate` with `setup_burst`. `CircuitRef.arrival` has
  `L2tpArrival l2tp`: the tunnel's and the session's entity ids, and
  for a tunnel id zero message the circuit in `ac_id` with the peer's
  address and port. `Transport` has `TRANSPORT_L2TP`.
- **The redirect is implied.** A UP redirects the control of every
  tunnel it holds and the first SCCRQ that matches an L2TP-transport
  circuit, and nothing else on port 1701. `PUNT_PROTOCOL_L2TP` stays
  in the enum as the name of the node's aggregate `PuntPolicer` and
  is refused in a circuit's and a core interface's `punt_protocols`.
- **The CPRi addresses entities.** `PROTOCOL_L2TP` is tunnel control
  with the payload at the L2TP header both ways; `PROTOCOL_PPP` is
  new, the payload at the PPP protocol field both ways.
  `CpFrame.target` has `tunnel_entity` and `session_entity`; the UP
  builds everything outside the payload from the entity it holds.
  `UpFrame.payload` therefore starts where its protocol says, no
  longer always at the Ethernet header.
- **The group's local address.** `Srg.local_addresses`, a repeated
  `SrgLocalAddress` (`address`, `network_instance`,
  `advertise_when_backup`, `active_policy`, `backup_policy`). Not
  named for L2TP.
- **Capabilities.** `srg_local_addresses`, `l2tp_data_sequencing`,
  `l2tp_control_rate_limit`, `l2tp_dscp_marking` and the repeated
  `l2tp_underlay_families`, beside `TRANSPORT_L2TP` and the two
  `ACCESS_TECHNOLOGY_L2TP_*` values. An entity that needs one a UP
  lacks is refused by name.
- **Counters.** No field: an `L2tpSession` is reported in a
  `SessionStatsReport` like the other session kinds, and a handed-off
  session as the `PppoeSession` it is.

What the build chose where the table left a type open, each the
plainest reading. The two DSCP fields are proto3 `optional uint32`,
because codepoint 0 is a value and absent means nothing is marked.
The four rate and burst fields are `uint32`, packets per second and
packets, as the leaves are, with both zero meaning that level does
not exist. `l2tp_underlay_families` is a repeated `IpFamily`, a new
enum of IPV4 and IPV6 in capability.proto: routing.proto's
`AddressFamily` is BGP's AFI and SAFI pair and says something else.
`SrgLocalAddress` names its instance `network_instance`, as the
table has it, where the older `SrgPrefix` says `vrf_id`; both are
the Vrf entity id, empty for the default instance.

The breaks. `make proto-breaking` prints five lines for the four
removals ADR 0073 point 10 records (`L2tpTunnel.local_port`,
`L2tpSession.mode`, `L2tpSession.ppp_hdr_skip`,
`PppoeSession.lac_l2tp_session_id`): the fifth is the nested enum
`L2tpSession.Mode`, the type of the removed `mode`, which has no
other reader and cannot be reserved by name. The four numbers and
names are reserved.

Until each is built, every UP refuses by name. The VPP driver and
the mock refuse an `l2tp_tunnel` and an `l2tp_session`, a
`PppoeSession` with a handoff member, a circuit with the l2tp
transport, and a `CpFrame` addressed to a tunnel or a session
entity, and advertise none of their capabilities. The refusals
leave with the issues that hold each thing: the driver's with osvbng
#559, the mock's with vbng #560. The group's local address is held
since vbng #556: `srg_local_addresses` is bng_srg's own answer
(api 1.6) on the VPP driver and true on the mock, a member whose
plugin lacks it still refuses the group by name, and the address is
a receive entry in the instance's table with its host route handed
to the routing stack as an advertise-only prefix of the group
(design/l2tp.md, "The contract", as built). The refusal of `PUNT_PROTOCOL_L2TP`
on an interface is not one of these: it stays.

1. **Session statistics and usage reporting (R-22, R-23, R-37 to R-41,
   flow 4.5.46): the big one.** Accounting needs per-session v4/v6
   counters via CP query (interim polling), UP push on timer, final
   stats returned at session delete, and volume quota/threshold
   triggers for credit control. The contract has none of it. This is
   session-lifecycle data and belongs on the SCi; ADR 0006's "telemetry
   is gNMI" holds for operator observability, refined by amendment to
   exclude accounting-grade session stats.
2. **Framed routes (R-15).** SubscriberAddressing carries address and
   delegated prefix but not arbitrary per-subscriber access routes
   (RADIUS Framed-Route). Add repeated framed_routes.
3. **PPP keepalive offload (R-27 to R-29, R-106 to R-108).** LCP echo
   generation and monitoring offloaded to the UP, per session, with
   capability advertisement and a session-down report path. v0 never
   had it (CP-side echoes do not scale to storms). R-108's rule carries
   into the model: offloaded keepalives MUST NOT run for sessions in
   backup state, so the knob is SRG-state-aware.
4. **UP-initiated status reporting (R-35, R-36; switchover triggers
   4.4.5).** No way for the UP to report logical port link state or
   network-instance health today. Add a Status message to the UpMessage
   stream (DataplanePort oper state at minimum): CP-managed SRG
   switchover depends on it.
5. **SGRP depth (R-17, R-19, R-30, R-33; sections 4.4.8 to 4.4.11).**
   Srg carries MAC, ACs and an active bool; TR-459's subscriber group
   also owns IP prefix bindings (for advertisement moves), richer state
   than a bool, and operational/error signaling. Grow the entity with
   the HA design.
6. **ACL chaining (R-34, R-116).** ServiceBundle holds one ACL per
   direction (a v0 shape that did leak in); make it an ordered list,
   applied after SDF filters per R-116.
7. **ARP/ND never cross the CPRi; the UP is the only responder (R-109,
   R-110, section 6.2.2; product rule fixed with Brandon 2026-08-08).**
   Refined by ADR 0105 (Brandon, 2026-12-11): the UP is still the
   only responder, and on a circuit that lists `ND_RS` a copy of a
   Router Solicitation it has answered crosses the CPRi as what may
   start a session. Nothing else of ARP or ND does.
   v0 punted all ARP/ND to the CP forever: a confirmed do-not-port
   shape. The osvbng rule is absolute: ARP and IPv6 ND are NEVER punted.
   Before a session is installed they are dropped at the UP; once a
   session is installed the UP answers locally (ARP for the IPv4
   gateway, NS/NA for the IPv6 gateway, RS via the offloaded RA
   profile, gateway ICMP/ICMPv6 echo), gated exactly per 6.2.2: reply
   only when a matching session exists AND the linked SGRP is active,
   advertise the SGRP virtual MAC, drop when standby (this is what
   makes a standby UP invisible with zero extra machinery). Spec-legal:
   6.2.2 allows punt-or-drop per PDR and we choose drop. Conscious
   consequence: SLAAC-only session establishment (flow 4.5.10, RS as
   the trigger) is unsupported by policy; sessions establish via
   DHCPv4, DHCPv6, PPPoE or data-trigger. The l2gw ANY_TRIGGER
   first-frame snoop may still deliver an ARP frame as a trigger
   payload on armed S-VLAN ranges; that is circuit discovery, not ARP
   handling. Contract: ARP/ND removed from the punt and CPRi protocol
   enums so the v0 behavior is inexpressible; SGRP carries gateway
   addresses (folds into gap 5).

   Corollary, fixed with Brandon 2026-08-08: **there is no
   subscriber-side ARP/ND cache; the session IS the neighbor entry.**
   The IP-to-MAC binding comes exclusively from the control exchange
   (DHCP, IPCP, DHCPv6); downstream adjacency and the responder both
   derive from the session entity, and received ARP/NA/NS packets NEVER
   create or update bindings: that is the anti-spoofing guarantee (no
   gratuitous-ARP poisoning between subscribers). This is why the
   contract has no Neighbor entity for the access side and never grows
   one. Core-side uplinks are ordinary ARP/ND with a cache (VPP
   ip-neighbor plus FRR), correctly. If IPoE liveness probing (ARP ping
   / NS probe) is ever offered it is probe-only: a reply matching the
   installed binding refreshes liveness, nothing is learned: the IPv4
   sibling of offloaded LCP echo, same backup-state suppression
   (R-108).

Conscious exclusions, not gaps: GTP/A10 access, TWAG, Hybrid Access,
Public Wi-Fi flows (out of the endgoal matrix); Lawful Intercept
(R-20, flows 4.5.32) is on the roadmap, needs its own ADR before
any design.
