# Access handover and the resilient Srg (phase 1 step 2)

Living design for ADR 0028 (composed handover, Srg wire shape), under
ADR 0021 (resilience on every feature), ADR 0019 (YANG and
reconcilers), ADR 0022 (mirror and adoption), ADR 0026 (fault window
as a trigger). Research: research/transport-composition-and-srg.md,
whose ledger ids this document maps to code and tests.

## The pieces

| Piece | Where | Ledger |
| --- | --- | --- |
| `Handover` transport and `HandoverArrival` | `api/proto/osvbng/up/v1/attachment.proto`, `cpri.proto` | TRS-1 to TRS-4 |
| Legacy transport conversion at the driver edge | `internal/dataplane/vpp/entities.go` (`composed()`) | TRS-3 |
| Capability: parent kinds the UP implements | `capability.proto` `Transport`, Hello | TRS-5 |
| Srg entity fields, `SrgStatus` | `srg.proto`, `reports.proto` | SRG-1, 3 to 8, 11, 13 |
| Srg reconciler in the driver (virtual MAC, the gate per group, responder programming) | `internal/dataplane/vpp/srg.go` | SRG-3, 8, 9, 10 |
| bng_srg responder and the paced ARP Announcement (ADR 0037), resolved by (circuit, target) among the circuit's groups | osvbng-vpp `plugins/bng_srg`; the driver's list in `internal/dataplane/vpp/circuits.go` announceEntries | SRG-3, 9, 22, LB-4 |
| The session's group (ADR 0065 point 4): `srg_id` on the session entities and the inject frame, the driver's local MAC, gate, punt gate and inject source per group, bng_pppoe's gate per group | `session.proto`, `cpri.proto`, `internal/dataplane/vpp/srg.go` (`sessionGroup`, `allGroupsBackupOnPort`, `injectSourceMAC`), `pppoe.go` (`gateGroup`), osvbng-vpp `plugins/bng_pppoe` | LB-2 to LB-5, LB-18, LB-23 to LB-25 ("Placement" below) |
| A backup answers no gateway ICMP echo (ADR 0037 point 8, #182): the virtual MAC leaves the port with the group's state and ethernet-input refuses unicast to it; no plugin gate | bng_srg's vmac refcount (`bng_srg.c` vmac_ref); tests/03 and tests/10 gateway ping cases with the bridge flooding | SRG-23 |
| CP switchover procedure and SrgStatus handling | `internal/cp/srg` component | SRG-13, 16, 18 |
| The port's link at the driver edge (the kernel carrier of a host port), the group following it under TRACK_LOGICAL_PORT and on an active member's port failure, PortStatus on every report (#176, ADR 0038 point 9; design/routing.md "Tracking and independent action") | `internal/dataplane/vpp/links.go`, `srg.go` (decide, followPort), `internal/kernelnet` WatchLinks | SRG-14, SRG-19, RT-7, RT-9, RT-10 |
| CP promotion on the active member's port down (`promote-on-port-down`), the `track-logical-port` leaf and its verifier | `internal/cp/access/promote.go`, `osvbng-access` | RT-19, SRG-14 |
| R-174 by group membership: a UP's state loss or fault window deletes only its non-resilient sessions; promotion on member loss (`promote-on-member-loss`) and on a lost active's new state epoch or fault window; the SCi heartbeat that declares an association down (#272, ADR 0046 points 1 and 2, ADR 0010) | `internal/cp/server.go` (`dropUpSessions`, `nonResilientLocked`, `noteAssociationEnd`, `upLost`, `persistMeta`), `internal/agent/agent.go` (`heartbeat`, `lockedStream`), `internal/cp/access/promote.go` (`OnUpLost`), `osvbng-access` | RSV-3 to RSV-6, SRG-18 |
| `access` YANG: ports, circuits (composed), logical port resilience groups | `internal/cp/access` | TRS-3, SRG-2, 15, 21 |
| `network-instances` YANG: VRFs, core interfaces | `internal/cp/netinst` | suite 24 |
| sci-render reconciler: YANG to entities, projection to every member | `internal/cp/access` reconcilers | SRG-2, 17 |
| Two-UP lab and switchover suite | `tests/03-srg-switchover`, `tests/02-recovery` | SRG-16, 17, 12 |

## Handover

A circuit's handover is a parent plus a stack:

```
Handover {
  oneof parent { string port = 1; string pseudowire_headend = 2; string vxlan_terminator = 3; }
  repeated Tag stack = 4;   // outermost first, at most two
}
Tag { uint32 vid = 1; bool any = 2; Tpid tpid = 3; }   // vid 1..4094, any on the innermost only
Tpid { TPID_UNSPECIFIED, TPID_DOT1Q, TPID_DOT1AD }
```

Rules the verifier and the driver enforce:

- Empty stack: the circuit is the parent (untagged). The parent must
  not also carry an untagged CoreInterface uplink (one L3 owner per
  parent).
- One tag: dot1q unless `tpid` says DOT1AD. Two tags: the outer
  defaults to DOT1AD (TR-459 R-139), the inner to DOT1Q; `any` is
  allowed on the inner tag only (the v0 subscriber shape, N:1 on the
  CP side by session key).
- Exact match everywhere except `any`; VPP sub-interface flags follow
  `subifSpec`, which already exists for the VLAN member.
- Two circuits on one parent must differ in their stack; the verifier
  refuses duplicates and the driver refuses what the verifier missed.
- A parent that is not a DataplanePort is refused by the driver until
  its entity exists (the capability says so first, TRS-5).

Conversion: `VlanTransport{port, outer, inner, inner_any, tpid}`
becomes `Handover{port, [outer{tpid}, inner|any]}`; `VxlanTransport`
and `PseudowireTransport` convert when their parent entities exist
and are refused until then, exactly as today.

## Srg

```
Srg {
  string id = 1; string name = 2; string virtual_mac = 3;
  RequestedState requested_state = 4;         // ACTIVE, BACKUP, TRACK_LOGICAL_PORT
  repeated string logical_ports = 5;          // parent references
  BackupStrategy backup_strategy = 6;         // FULL, PARTIAL
  repeated string gateway_ipv4_addresses = 7; repeated string gateway_ipv6_addresses = 8;
  repeated SrgPrefix prefixes = 9;
  bool overlap_switchover = 10;               // 4.5.47.2 fast variant
}
SrgPrefix { string prefix = 1; string vrf_id = 2; bool advertise_when_backup = 3; string active_policy = 4; string backup_policy = 5; }
SrgStatus { string srg_id = 1; OperationalState operational_state = 2; Condition condition = 3; string detail = 4; }
```

Driver reconciler (`srg.go`), per group:

- ACTIVE: add the virtual MAC as a secondary hardware address on
  every parent in `logical_ports` (refcounted across groups sharing a
  parent), program the responder with the gateway addresses and the
  group's circuits, hand bng_srg the announce list (ADR 0037: each
  gateway once per encapsulation the group's sessions use, as an
  rfc5227 ARP Announcement; the plugin paces it at one frame per
  second per group, the first at once, and drops it if the group goes
  backup), report `operational_state ACTIVE`.
- BACKUP: remove the virtual MAC, set the responder to drop, report
  BACKUP. From the same call no frame leaves the member from the
  virtual MAC, the downstream it still receives included (ADR 0083,
  SRG-24: bng_srg's gate on the interface output arc of the group's
  circuits and their port, `show bng srg gate`). The CP's switchover
  ends with the active member's announce once this member reports
  BACKUP (SRG-25, the reconciler's `closeSwitchovers`).
  Sessions stay installed (hot standby, SRG-10, SRG-17);
  offloaded control packets are suppressed by the R-108 gate, which
  bng_pppoe keys by the session's group (ADR 0065 point 4, the
  "Placement" section).
- TRACK_LOGICAL_PORT (#176, TR-459 4.4.7, 4.5.47.3, the 6.7.6 Table
  49 rules): active while the tracked port's link is up, backup
  otherwise, decided in the driver where the link event lands and
  reported Up-active or Up-backup (6.9.18) with no CP round trip; the
  same flag, announce and gate steps as above on each transition. The
  port's link is the kernel carrier of the host port (VPP's af_packet
  link flag is its admin state); a port with no link source is refused
  for tracking. The access network must bring up one member's port at
  a time; both up means both active.
- ACTIVE with a tagged port down (4.4.7 second paragraph): the member
  holds the group backup on its own, reported BACKUP with
  CONDITION_DOWN and the port named, withdraws its prefixes (the
  routing stack on the agent's group callback, after the report) and
  stops offloaded echoes (the gate); active again when the link
  returns with the request unchanged, or backup when the CP's
  promotion asks it.
- A change of `virtual_mac`, `id` or `logical_ports` arrives as
  delete then create (classifier, 6.7.6.1). A circuit coming or
  going on a group's port is no SGRP field: the driver changes the
  member set with bng_srg 1.3's one add over the existing group, and
  the active member's virtual MAC never leaves the circuits that stay
  (ADR 0047 amendment point 3).
- Delete with sessions still present: the driver removes the gate
  and the MAC and reports `condition NOT_READY` until its own
  sessions for the group are gone (6.7.6.2); the CP terminates them
  first in the normal path.
- Inject uses the frame's group's virtual MAC as source, or the port's
  one active group's when the frame names none (`injectSourceMAC`, the
  "Placement" section); the port MAC when no group is active.

CP `srg` component:

- Owns the Srg entities derived from the access module's resilience
  groups: one Srg per resilience group, `requested_state` per member
  from the operator's preference (the group's `active-member` leaf)
  or from an operator action (`switchover`), projected to every
  member over the SCi.
- Switchover: set the target ACTIVE, wait for its SrgStatus ACTIVE
  (bounded), then set the other BACKUP; with `overlap_switchover`
  both at once. Logged and counted; the operational tree shows
  requested versus operational per member: `members/member[user-
  plane]/state` carries `requested-state` from the placed Srg entity
  and `operational-state`, `condition` and `detail` from the member's
  last StatusReport, with `state.changed` per group as the reports
  arrive (vbng #229, design/operational-state.md "The members'
  state").
- A member's loss is a switchover trigger (4.4.5 triggers 2 and 9):
  see "Member loss and R-174" below (ADR 0046 points 1 and 2, #272).
- `promote-on-port-down` (#176, ADR 0038 point 9, default true): the
  Promoter in the access package, fed by the bus topic `TopicUpStatus`
  the SCi server publishes on every StatusReport, commits
  `active-member` to a member whose ports in the group are reported up
  when the active member reports one of its down, as a generation of
  its own (principal `cp:access`); the switchover above runs from it
  and nothing reverts when the port returns. Under `track-logical-port`
  every member is requested TRACK_LOGICAL_PORT and the Promoter stays
  out; the verifier refuses more than one logical port per member
  (6.7.6, R-140).

## Member loss and R-174 (ADR 0046 points 1 and 2, #272)

Three events say a member is gone or has lost its state, and the CP
answers each the same way for every access protocol (rule 10: no
protocol path).

- **The split (R-174, RSV-3, RSV-4).** On a UP's new state epoch (a
  Hello whose epoch differs from the recorded one) or its fault window
  (`WatchFaults`), `dropUpSessions` deletes, through the journal, only
  the session-class entities placed on that UP that are not resilient.
  The server decides from its own entities, under its lock and before
  the full sync of a returning UP, so a UP with a new state epoch is
  never handed a session it is about to lose: a session names its
  circuit (`ac_id` on IpoeSession, PppoeSession, NatMapping); the
  circuit is on the UP when the UP's placed AttachmentCircuit of that
  id exists; its group is the Srg placed on that UP whose
  `logical_ports` hold the circuit's handover parent (srg.proto: every
  circuit on these parents is in the group); the group is resilient
  when two or more UPs hold an Srg of that id. A session on a circuit
  of another UP is untouched; one on a circuit of this UP in no group
  or a group of one member is deleted. An entity with no circuit
  (`l2tp_tunnel`, `l2tp_session`, which nothing produces yet) keeps
  today's behaviour, deleted, until L2TP brings its placement. The
  deletions publish SessionsDropped and the pipeline ends each through
  the one routine with Lost Service and the Accounting Stop
  (`OnSessionsDropped`, R-100, R-101, RS-12). The resilient sessions
  stay in the journal and on every other member; a member returning
  with a new state epoch gets them back from its full sync like any
  new member (RSV-12, tests/20-restart-survival, vbng #294). The
  projection reads circuits the same way (ADR 0029 amendment of
  2026-10-29): a shard-wide session reaches only the UPs that hold
  its circuit, so a session on one UP's ungrouped port is never sent
  to the other members.
- **Declaring an association down (ADR 0010, RSV-6).** The server
  sends a Heartbeat every `-sci-heartbeat-interval` (default 1 s),
  hands the interval to the UP in `Welcome.heartbeat_interval_ms`, and
  ends the association when nothing has arrived from the UP for
  `-sci-heartbeat-misses` intervals (default 3); any UP message
  counts. The agent sends its own Heartbeat at that interval from a
  goroutine beside its apply loop (one send lock for the stream) and
  answers none: an echo from the loop waited behind a 5 s apply on a
  loaded disk in tests/14 and both UPs were declared down. On the CP,
  silence counts only while the receive loop waits in Recv, so a
  CP-side stall is never the UP's fault. Enforcement starts at the
  first SyncAck, so a large full sync on a slow dataplane never trips
  it.
  An association that ends by missed heartbeats is a lost member at
  once. One that ends otherwise (an agent restart, a stream error, the
  CP's own audit resync) is a lost member only if the UP has not
  re-associated within the same declaration time (interval times
  misses). Brandon, 2026-10-27, all three recommendations taken.
- **No lock across I/O in the SCi server**
  (design/cp-performance-and-logging.md rule 2). The heartbeat made a
  standing defect fatal: the server held `s.mu`, the lock of every
  punt and every SCi receive loop, across synced journal metadata
  writes (last seen every 5 s, the UP and dataplane epochs, the
  association epoch), and a 10 s fsync on a loaded box stalled them
  all. Every metadata write now goes through `persistMeta` (snapshot
  under `s.mu`, synced write outside it, `metaMu` keeping snapshot
  and write in order), and `ApplyTo` appends to the journal under a
  writer-only `applyMu` with `s.mu` around memory alone, so a journal
  stall delays the next writer, never a reader.
- **UpLost.** The server publishes `TopicUpLost` (events.UpLost:
  logical UP and reason, `association`, `state` or `fault`). The
  access component's Promoter consumes it.
- **Promotion (4.4.5 triggers 2 and 9, R-174, RSV-5, RSV-6, SRG-18).**
  For every group whose `active-member` is the lost UP and whose
  `track-logical-port` is clear, the Promoter commits `active-member`
  to the first other member that is associated with its ports in the
  group reported up, principal `cp:access`, a message naming the
  trigger; the 4.5.47.2 switchover renders from it and nothing reverts
  when the old member returns. Reason `association` acts only with
  `promote-on-member-loss` set (default true); `state` and `fault` act
  regardless of the leaf, because R-174 makes that switchover a MUST.
  With no eligible member the Promoter logs and does nothing. A
  member not yet associated is never a target. A CP shutting down ends
  every stream at once, so no member is associated when the holds
  expire and nothing is committed.
- **Absent after the CP's start (ADR 0046 point 11, osvbng #638).** An
  association that never existed in this process never ends, so a CP
  that starts on a journal, a restart or a takeover, declares for
  itself the UPs that do not come back: `holdAtStart`, called by
  `WatchFaults`, takes every UP of the journal's last-seen metadata
  that is not associated and, after `StartReconnect`
  (`contract.ReconnectCap`, the agent's redial cap, 4 s) plus the
  declaration time, publishes UpLost with reason `association` for
  each that is still absent with the same last-seen instant. The
  Promoter treats it as any lost association. This is the pair's
  whole-box loss: the active member dead with the CP that led
  (tests/60-acceptance ACC-11). The agent's half is its transport
  keepalive (`contract.Keepalive`, ADR 0010): without it the
  surviving UP stayed on the dead CP's connection and was not there
  to be promoted.

Ledger mapping (research/restart-survival.md,
research/transport-composition-and-srg.md):

| Id | Code | Test |
| --- | --- | --- |
| RSV-3 | `dropUpSessions`, `nonResilientLocked` (server.go); `OnSessionsDropped` (pipeline) | internal/cp TestUpStateLossDropsOnlyNonResilientSessions, TestFaultWindowDropsOnlyNonResilientSessions |
| RSV-4 | as RSV-3, the resilient half retained | internal/cp TestUpStateLossDropsOnlyNonResilientSessions (the group of two keeps its sessions on both members) |
| RSV-5 | `upLost` on a new state epoch and the fault window; `Promoter.OnUpLost` regardless of the leaf | internal/cp TestUpLostOnStateLossAndFault; internal/cp/access TestPromoteOnStateLossRegardlessOfLeaf |
| RSV-6 | the heartbeat and the stream-end hold (server.go `noteAssociationEnd`); the hold after a start (`holdAtStart`); the UP's heartbeat (internal/agent `heartbeat`) and its keepalive (`agent.Dial`); `Promoter.OnUpLost` with `promote-on-member-loss` | internal/cp TestMissedHeartbeatsEndTheAssociation, TestStreamEndIsLossOnlyWhenNotBack, TestUpAbsentAfterAStartIsLost, TestCpStallIsNotUpSilence; internal/agent TestAgentLeavesASilentCPForTheNextAddress; internal/agent TestHeartbeatRunsBesideAStuckApply, TestHeartbeatStopsOnAFailedSend; internal/cp/access TestPromoteOnMemberLoss |
| SRG-18 | as RSV-5 for the fault window | internal/cp TestUpLostOnStateLossAndFault; internal/cp/access TestPromoteOnStateLossRegardlessOfLeaf |

Not proven here: the lab cases (mirror wiped on either member, the
active member stopped) are tests/19 in #275; the partition case is a
known cost (ADR 0046 consequences).

## Admission with a member away (ADR 0032, 0036 and 0040 amendments of 2026-11-10, #366)

A group keeps admitting while a member is away. Each frontend's
capability gate (the DHCPv4 DISCOVER and REQUEST, the DHCPv6 Solicit,
Request and Rebind, the PPPoE PADI, the IPv6CP half of a PPPoE
session) asks the members of the circuit's group that are associated;
a member the server answers absent for is skipped, logged on the
admission by circuit and member and counted ("admitted: member
absent"); a member that is associated without the capability refuses
by name as before, including one whose Hello advertises nothing yet.
The member that returns gets the group's sessions from its full sync
like any new member (the "Member loss" section above). A member that
associates without an access technology its groups' sessions need is
not handed those sessions: `reachesLocked` reads the Hello's access
technologies and keeps an `ipoe_session` from a member naming
technologies without IPOE and a `pppoe_session` from one without
PPPOE (the server logs it once per association, "sessions withheld"),
and the member's next Hello with the technology, which the agent
sends on any capability change, carries them in its full sync. A
Hello naming no technology (the agent's before its dataplane attaches)
is handed everything, or the sweep would delete what the mirror
restored (tests/20). The Promoter reads no capabilities.

Ledger mapping (research/srg-admission-with-a-member-absent.md):

| Id | Code | Test |
| --- | --- | --- |
| SGA-1, SGA-2, SGA-3 | the gates: `Frontend.gate` (ipoe/dhcpv6.go, used by ipoe.go), `padi` (pppoe/frontend.go), `ipv6Eligible` (pppoe/session.go) | internal/cp/ipoe TestDiscoverAdmittedWithAMemberNotAssociated, TestSolicitAdmittedWithAMemberNotAssociated; internal/cp/pppoe TestPadiAdmittedWithAMemberNotAssociated, TestIpv6cpOpensWithAMemberNotAssociated; tests/03 and tests/10 "Subscribers Are Admitted With The Backup Stopped" |
| SGA-4 | the full sync at association (`entitiesForLocked`) | tests/03 and tests/10 "The Booted Backup Holds The Sessions Admitted While It Was Away", "Switchover To The Returned Backup Carries Them" |
| SGA-5 | the same gates, the present member without the capability | internal/cp/ipoe TestDiscoverRefusedWhenAMemberDoesNotAdvertiseIpoe, TestRelay6GateRefusesByName; internal/cp/pppoe TestPadiIsRefusedWithoutTheCapabilityOnEveryMember |
| SGA-6 | `reachesLocked` by access technology (server.go) | internal/cp TestSyncWithholdsSessionsOfATechnologyTheHelloLacks |

## YANG

`osvbng-access` (root `access`): `ports` (role name, description),
`circuits` (id, handover with parent and stack, punt protocols,
enabled, unnumbered core interface, resilience group reference),
`resilience-groups` (name, members as (up, parent) pairs, virtual
MAC, gateway addresses, preferred active member, overlap switchover,
advertise-when-backup, promote-on-port-down, promote-on-member-loss,
track-logical-port).
`osvbng-network-instances` (root `network-instances`): VRFs and core
interfaces as today's entities describe them.

The sci-render reconcilers in the access component turn these into
DataplanePort, AttachmentCircuit, Srg, Vrf and CoreInterface
entities and project them to the UPs that own the parents. The
compose rig's seed fixture and the lab's `state.json` are replaced by
gNMI sets against these modules (the plan's step 2 deliverable).

## Lab

`tests/03-srg-switchover`: cp, up1, up2 (both from the UP image with
their own mirrors), a containerlab `bridge` node on a host bridge
joining subscribers:eth1, up1:eth1 and up2:eth1; a `core` Linux
container routing between subscribers:eth2 and up1:eth2, up2:eth2
with a static route the suite moves on switchover (the step 8
stand-in). The suite: configure both UPs over gNMI (ports, circuits
in the three shapes, a resilience group with up1 preferred); blaster
session traffic verified on up1; switchover to up2 over gNMI; assert
`sessions-flapped == 0`, violated flows bounded, GARP seen on the
bridge, the virtual MAC moved; switch back; repeat with the fault
window trigger (stop up1's agent and VPP past the window, the CP
moves the group). `tests/02-recovery` gains "VPP kill on the backup
member comes back as backup". The port failure cases (#176) drive the
bridge side of each member's access veth (`Set Bridge Port Link`
acc-up1 and acc-up2), which clears the carrier on the member's kernel
interface: the active member holding its group backup and withdrawing
with the CP changing nothing (promote-on-port-down cleared), the CP
promoting the healthy member after the member's own flip and report
(the leaf set, the order asserted from the log times), and the tracked
group swapping on the bridge ports in both orders with no generation
committed and nothing promoted.

## Placement (ADR 0065, research/load-balancing.md LB-1 to LB-25)

The resilience group is the unit of placement, a circuit may belong
to several groups (TR-459 4.4.8) and a session is tagged with its
group at establishment (4.4.3). ADR 0065 point 9 lands it in three
issues: vbng #484 (the UP side, this section's "As built"), #485 (the
CP side: the circuit's `resilience-groups` leaf-list, the Place stage
and its rule, the duplicate punt's counter, the profile's pool
leaf-lists) and #486 (the `placement` leaf, the `balanced` rule, the
`rebalance` action, tests/43-load-balancing).

### The session's group on the wire (contract v0.14)

`IpoeSession.srg_id` and `PppoeSession.srg_id` carry the Srg entity
id of the group the CP placed the session in; `CpFrame.srg_id` carries
the group a reply belongs to, so the UP sources the frame from that
group's virtual MAC when a port carries several groups (point 3: the
reply leaves from the chosen group's active only). All three are
additive. Empty means what it meant before the field: the circuit's
one group for a session, the port's one active group for a frame; the
mock UP and a CP at an older contract keep working on a port with one
group. The pipeline core fills the session's `srg_id` from the
record's `resilience_group` (`EntityCommon.SrgID`), which is the Place
stage's choice (below), and names the group on a frame only when the
circuit's sessions are spread over several groups.

### The driver

- `sessionGroup(port, srg_id)` (`srg.go`) resolves a session's group
  among the groups this member holds on the port: the named one,
  which must be held and span the port (6.7.6's rejection rule, by
  name), or the port's one group for an empty name; an empty name on
  a port in several groups is refused by name (rule 8a: the CP must
  say which, the driver never picks). The session's local MAC is that
  group's virtual MAC whatever the group's state here (4.4.6), the
  port's own on an ungrouped port, for IPoE and PPPoE alike
  (`entities.go`, `pppoe.go`). The group's id rides the plugin calls:
  bng_pppoe's session add, bng_srg's RA listener and the PPP link's RA
  config.
- The echo gate is per group: `gateGroup` sets bng_pppoe's group
  backup or active on a group's state change and never otherwise (rule
  12), replacing the per-port gate of ADR 0034 point 4; a group's
  deletion clears its gate so the name starts active if recreated. The
  gate is adopted from `bng_pppoe_group_dump`.
- The punt gate is "a port punts unless every group of the port is
  backup on this member" (`allGroupsBackupOnPort`, `driver.go`): a
  subscriber's first frame on a port with two groups of opposite
  states here may belong to the active one, and the CP's Place stage,
  not this edge, knows which (#485 drops the other member's punt with
  `punts-dropped-not-the-groups-active`).
- The inject source (`injectSourceMAC`): the frame's group's virtual
  MAC, refused when that group is backup here; with no group named,
  the port's one active group's, the port's own when none is active,
  refused when several are.
- The activation announce lists the group's sessions' encapsulations,
  not its ports' (`announceEntries(srgID, ...)`): a circuit shared by
  two groups is announced by each with its own gateways. A session
  installed on an ungrouped port stays the port's (ADR 0034's recorded
  gap) and is announced by no group.
- A second group on a port needs bng_srg's `multi_group` capability
  (api 1.5); without it the group is refused by name.
- The show `pppoe-groups` (`RoutingShowQuery.KIND_PPPOE_GROUPS`)
  replaces `pppoe-interfaces`: every group bng_pppoe holds with its
  gate and session count, the ones held backup listed apart. The
  retired kind is answered as an unknown show.

### The plugins (vbng-vpp #42)

bng_srg 1.5 holds a circuit in several groups (`if_to_srgs`, a vec
per circuit). The groups of a circuit differ in virtual MAC and share
no gateway address, refused with `VALUE_EXIST` otherwise, so a gateway
ARP or NS resolves to one group by (circuit, target) and that group's
state decides the answer. Each group's link-local is a receive entry
in the circuit's link-local table while the circuit is in the group
and its link is up, one per group, the circuit's own address staying
VPP's: the observable of ADR 0041 point 4 (the gateway link-local
answered and the RA source, identical on every member) holds with a
mechanism that admits several. Every RA is sourced from a group's
identity: a PPP link's from its group, a listener's unicast RA and the
answer to a known solicitor from that session's group, a circuit's
unsolicited RA and the answer to an unknown solicitor once per group
active on this member. A circuit in two groups with IPv6 is therefore
two routers on one link, each advertised by the member active for it;
which hosts belong to which is the CP's placement, and a host hears
both RAs (rfc4861 6.2.4 multicasts them). bng_pppoe 2.0 interns the
session's group to a u16 on the session entry's second cache line and
keys the backup gate, the echo tick and the activation announce by
it; `bng_pppoe_interface_set_backup` and its dump are replaced by
`bng_pppoe_group_set_backup` and `bng_pppoe_group_dump`. No forwarding
node changed. The plugin docs carry the rest.

### The CP side (vbng #485)

**The candidates.** `osvbng-access` gives the circuit a
`resilience-groups` leaf-list (leafrefs to the groups). Absent, the
circuit's candidates are every group whose members' logical ports
carry its port; one name pins it; several name the set. A name whose
group does not span the port is refused at commit
(`verifyCircuitGroups`, 6.7.6). The core renders the candidates per
circuit in name order (`accessView.candidates`, place.go) and exports
them by name for another module's verifier (`pipeline.CircuitGroups`).

**The Place stage** (`FrameContext.Place(key, carried)`, place.go;
stage 2b of cp-admission-pipeline.md). A frontend calls it at its
trigger, under the key's serialization and before its first reply, and
from then on the frame is bound to the group: `Reply`, `ReplyAs` and
`Send` leave through that group's active member, `Members` and the
capability gates read that group's members, `Group` names it, and the
frame's `Allocator` stamps it on every request. The order:

1. The record: the key's session context, else its attempt in flight
   (the admission record now carries `resilience_group`), else its
   bound lease, whose pool is bound to the group (a returning DHCP
   client, rfc2131 4.3.2 and 4.4.5, DH4-29).
2. `carried`: the group an earlier step of the attempt was placed in
   where the protocol itself carried it back. PPPoE is the one user:
   rfc2516 sec 9 keeps the PADO stateless, so the group rides the
   AC-Cookie, appended after the bucket and inside the HMAC, and the
   PADR hands it back; a link past its PADS and not yet admitted is
   placed by the group its frontend session holds.
3. The rule (`chooseGroup`): among the candidates whose active member
   is associated and reports none of its logical ports in the group
   down, the one whose active member forwards the fewest sessions
   (the load below), by the fraction of `max-sessions` when every such
   candidate's active advertises it and the plain count otherwise,
   ties to the first group name. None refuses the admission naming the
   circuit and why each group was passed over (`place-refused`).

The load is the sessions by forwarding member, the key of the
session-count list (ADR 0044 point 9): the installed ones and the ones
on their way. A subscriber placed and not yet installed is a
**pending placement** (`pendingPlacement`, memory only, never
journaled): without it every subscriber of a burst would read the same
load and take the same group, and after an outage, when the whole port
returns at once, one member would get everyone, which is the case the
work package exists for. It also holds a subscriber's group between
its first frame and its admission record, in front of the lease in
step 1. It is dropped when the session is installed, when the attempt
ends, and after `pendingPlacementLife` (30 s, not a leaf) without a
frame. The load is kept per view generation and adjusted as sessions
and pending placements come and go (`sessionLoad`), so the rule costs
a map read per admission and a recount per configuration generation.
A stateless first frame (a PADI) leaves one such entry per host until
the bound; the punt policer bounds how many.

**The frame punted by another member than the placed group's active**
is refused with `ErrNotGroupsActive`, counted
`punts-dropped-not-the-groups-active` and dropped by the frontend in
silence (LB-25): one copy of a subscriber's broadcast is answered, the
one its group's active member punted. That holds for **a first frame**
too. The two CPRi streams deliver its two copies in either order; the
first to arrive is placed, by the rule if nothing says otherwise, and
its placement is pending from that instant, so when it is the
non-active member's copy it is dropped and the active member's copy,
arriving next, lands in the same group and is answered, whatever the
load has become in between. Nothing is answered twice and nothing
waits on a retransmission.

**One group, or none, is as before.** A circuit with one candidate is
placed in it with no rule, no eligibility test and no drop, its
replies leave through the punting UP and name no group (the contract's
empty `srg_id`), which is what a switchover's window needs. The
session still carries its group (4.4.3). A record written before the
session carried its group, or naming a group the circuit has left,
resolves to the circuit's one group when it has exactly one
(`placementOf`); with several candidates and no match the session is
placed nowhere and nothing is guessed.

**The session's reach** (`holdsGroupLocked`, server.go). Two groups of
one port need not have the same members, so a session that names its
group reaches the UPs that group's Srg is placed on and no other
holder of the circuit, which would refuse it by name on every apply;
R-174's test for one UP reads the named group the same way. A
session's NAT mapping names no group and follows the circuit.

**The pools** (ADR 0065 point 5). `osvbng-ipam` makes the subscriber
profile's `ipv4-pool`, `ipv6-pool`, `pd-pool` and `slaac-pool`
leaf-lists. `pipeline.PickPool` is the one choice both the core's
gates and the allocator make: of the profile's pools of a kind, the
one bound to the session's group, else the one bound to no group (the
profile of before). `verifyBindings` holds, per profile and kind: at
most one pool per group and at most one bound to none; for every
circuit bound to the profile, a pool for every candidate group, or a
pool bound to none; a circuit in no group needs a pool bound to none.
A pool the Accept or the local user names that is bound to another
group than the session's refuses the admission by name
(`refusePools`, `pool-of-another-group-refused`; rfc2869 5.18,
RAD-62), since the group was chosen before AAA ran. A leaf turned
leaf-list is not a compatible revision (rfc7950 sec 11): a stored
generation and a seed file that hold the single value are read as a
one-entry list (`Tree.MergeStored`), and a frontend's write is held to
the schema.

**Group-scoped facts in the frontends.** The link-local a Relay-reply
toward an LDRA is sourced from, a PPP link's IPv6CP identifier and
its in-band DHCPv6 source are the session's own group's (`forGroup` in
ipoe and pppoe), resolved once the frame is placed; before that the
delivery carries the first candidate's, which is the circuit's own
while it is in one group.

Decided by Brandon on 2026-11-26 through the question tool, each kept
as built: the subscribers on their way counted in the load, held in
memory for 30 s without a frame and not a leaf; the group in the
AC-Cookie; a port the status report does not carry is not known down;
a pool bound to no group serving any group. Made in his place and
recorded here for him to overrule: a one-candidate circuit skipping
the rule, the eligibility test and the drop; the seed file read with
the stored form's upgrade; the session's reach by its group's
members; the two counters beside the ADR's (`place-refused`,
`pool-of-another-group-refused`).

### The active member by policy (vbng #486)

ADR 0065 points 6 and 7 as amended on 2026-11-26. `osvbng-access` 0.8.0
gives the group a `placement` leaf, `PINNED` (the default: the
operator's `active-member`, as before) or `BALANCED`, and the
resilience-groups container a `rebalance` action; `active-member` is
no longer mandatory in the schema and `verifyActiveMembers` requires
it, naming a member, of a pinned group. `BALANCED` with
`track-logical-port` is refused.

**The Balancer** (internal/cp/access/balance.go) is the writer. It
holds no state: what it decides is a configuration generation of
principal `cp:access` with a message naming the groups and the rule,
exactly as the Promoter's promotion is, so the sci-render reconciler
runs the 4.5.47.2 switchover from it, the journal carries it and a CP
that takes over reads it with the rest of the tree. It reads the
members through `access.Members` (the association server: the last
StatusReport, the Hello's capabilities) and the load through
`access.Load` (`Pipeline.GroupSessions`, the installed sessions by the
group they carry); main wires both, since access cannot import the
pipeline.

**The rule** (`choose`). The members that can serve are those
associated with every logical port they hold for the group reported
up, the Promoter's test. Among them the one active for the fewest
sessions: by the fraction of `max-sessions` in use when every such
member advertises one, the plain count otherwise. A tie stays with the
group's current active member, then goes to the member active for the
fewest groups, then to the first member name. A member's load is the
sessions of the groups it is active for, so the rule weighs whole
groups, which is what a switchover moves.

**The two occasions** and no other:

1. `fill`, on every committed generation and every member's report
   (TopicConfigCommitted, TopicUpStatus): a balanced group whose
   `active-member` is absent or names a user-plane that is not a
   member is given one, the groups in name order and each choice
   counted before the next is made, all in one generation. With no
   member able to serve nothing is written and the next report tries
   again; until then every member is requested backup. A group whose
   active member is a member is never touched here: a member joining,
   returning or reporting is a backup.
2. `Rebalance`, the action: every balanced group is recomputed in name
   order, the pinned groups' sessions counted on their members first
   and each balanced group's on the member it is given before the next
   is read. What changed is one generation naming each move ("srg-2
   active on up-lab-2 (was up-lab-1)"); the output is `moved` and
   `generation`. With nothing to gain no generation is written.

A group none of whose members can serve keeps what it has in both.
The decision and its commit are one step under the Balancer's lock,
and the transaction refuses a group whose active member is no longer
the one the decision read.

**Under a fault** nothing differs: the Promoter reads `active-member`
whoever wrote it, promotes by its own rules and nothing reverts when
the member returns; the returned member carries nothing until the
operator rebalances (tests/43, tests/20 on a balanced group).

**Found on the lab, solved by "Readiness" below (vbng #496).** A
member could serve by the association and its access ports, and
neither says its routing is back: a rebalance run four seconds after a
stopped member's dataplane started moved a group onto it before its
OSPF and BGP had re-formed, and that group's upstream was dropped for
2.4 s. The members that can serve are now the members that are ready.

### Ledger mapping (research/load-balancing.md)

| Id | Code | Test |
| --- | --- | --- |
| LB-1 | the group's state per member: `applySrg`, `setActive` (srg.go) | internal/dataplane/vpp TestSrgApplyStateAndVirtualMac; tests/03 and tests/10's switchover both ways |
| LB-2 | `srg_id` on the session entities (session.proto), `EntityCommon.SrgID` (pipeline.go), `sessionGroup` and the group on bng_pppoe's add, the RA listener and the link's RA (pppoe.go, entities.go); bng_pppoe's `group` on the session entry | internal/dataplane/vpp TestTwoGroupsOnOnePort, TestSrgStateMarksTheGroupsPortsBackupInThePppoePlugin, TestSrgActivationAnnouncesSessions; tests/10 "The Session Is On Both Members With The Group's Virtual MAC" |
| LB-3 | the gate per group: `gateGroup` (pppoe.go), bng_pppoe `backup_by_group` | internal/dataplane/vpp TestTwoGroupsOnOnePort (the backup group's sessions gated, the active group's not) |
| LB-4 | bng_srg `if_to_srgs`, `bng_srg_group_for4`, `bng_srg_group_for6`, `group_collision`; bng_pppoe's group index per session; `otherGroupOnPort` and the `multi_group` gate (srg.go) | internal/dataplane/vpp TestTwoGroupsOnOnePort, TestSecondGroupOnAPortNeedsMultiGroup; the circuit's `resilience-groups` and `verifyCircuitGroups` (access.go), `accessView.candidates` (place.go): internal/cp/access TestCircuitResilienceGroupsVerifier, internal/cp/pipeline TestACircuitInOneGroupBehavesAsBefore, TestCircuitGroupsNamesTheCandidates; tests/43 "Subscribers Are Split Between The Groups By The Rule" |
| LB-5 | `sessionGroup` refuses a group that does not span the port (6.7.6); `verifyActiveMembers`, `reachesLocked` as before | internal/dataplane/vpp TestTwoGroupsOnOnePort ("names one off the port") |
| LB-6 | unchanged: the handover's parent is the logical port (ADR 0028) | as before |
| LB-7, LB-8 | `FrameContext.Place`, `chooseGroup`, `sessionLoad` (place.go), called by ipoe and pppoe at every trigger; the candidates that can serve from `Store.Associated`, `Store.UpStatus` and `max-sessions` | internal/cp/pipeline TestPlaceChoosesTheGroupWhoseActiveHasTheFewestSessions, TestPlaceWeighsByMaxSessionsWhenEveryActiveAdvertisesIt, TestPlacePassesOverAGroupWhoseActiveCannotServe, TestPlaceFollowsTheRecordBeforeTheRule, TestABurstOfFirstFramesIsSplitBetweenTheGroups, TestRestoreRecordsTheGroupOfASessionAdmittedBeforeTheRecordCarriedIt; internal/cp/ipoe TestDhcpv4OnAPortInTwoGroupsFollowsThePlacedGroup; internal/cp/pppoe TestDiscoveryOnAPortInTwoGroupsFollowsThePlacedGroup; tests/43 "Subscribers Are Split Between The Groups By The Rule", "A Placed Session Keeps Its Group Across Its Renewals" |
| LB-9 | the fault triggers as before (`Promoter`); the operator's rebalance: `Balancer.Rebalance`, `rebalanceAction` (balance.go), each move a generation the reconciler's `switchoverStates` runs | internal/cp/access TestRebalanceMovesTheBalancedGroupsInOneGeneration, TestPromoteOnMemberLoss; tests/43 "The Active Member Of One Group Stopped Dead Promotes That Group Only", "A Rebalance After The Member Returns Moves One Group Back", "With A Member Away The Third Member Takes A Group At The Rebalance" |
| LB-10, LB-11, LB-12, LB-13, LB-14 | deferred or not built (ADR 0065 point 8) | - |
| LB-15 | the profile's pool leaf-lists (osvbng-ipam), `pipeline.PickPool`, the allocator's `profile4`, `profile6`, `profilePDPool` by `AddressRequest.ResilienceGroup`, `verifyBindings`, `refusePools`, `Tree.MergeStored` | internal/cp/ipam TestTheAllocatorTakesThePoolOfTheSessionsGroup, TestProfilePoolsCoverEveryCandidateGroup, TestPoolBindingVerifier; internal/cp/pipeline TestPoolsFollowTheSessionsGroup; internal/cp/config TestStoredSingleValueIsUpgradedToAOneEntryLeafList; tests/43 "Each Session's Address Is Its Group's Pool's" |
| LB-16, LB-17 | as the research note: SrgPrefix, R-174 per group (`nonResilientLocked` reads the group a session names) | as before; internal/cp TestASessionReachesTheMembersOfItsGroup; tests/43 "Both Members Peer With The Core And Each Pool Follows Its Group" |
| LB-18 | the reply from the chosen group's active: `CpFrame.srg_id` (cpri.proto), `injectSourceMAC` (srg.go, driver.go); the core names the frame's group and sends it through that group's active member (`ReplyAs`, `Send`, `Inject`, `inject` in pipeline.go), the group chosen before the first reply, carried by the PPPoE AC-Cookie to the PADR (`cookie`, `cookieValid`) | internal/dataplane/vpp TestTwoGroupsOnOnePort (the inject source per group, refused for a backup group and for no group with two active), TestSrgApplyStateAndVirtualMac; internal/cp/pipeline TestTheReplyLeavesFromTheGroupsActiveAndTheOtherPuntIsDropped; internal/cp/pppoe TestDiscoveryOnAPortInTwoGroupsFollowsThePlacedGroup; internal/cp/ipoe TestDhcpv4OnAPortInTwoGroupsFollowsThePlacedGroup; tests/43 "Both Members Forward Their Half" |
| LB-19, LB-20 | as before (`active-member`, SRG-16); on a balanced group the operator's write stands (`fill` leaves a group whose active is a member alone) and the rebalance is a set of the same switchovers | tests/03; internal/cp/access TestBalancedWriterActsOnlyOnAGroupWithoutAnActiveMember; tests/43 "A Switchover Of One Group Is Hitless And The Other Group Does Not See It", "The Operator's Own Active Member Stands On A Balanced Group" |
| LB-21 | hot standby unchanged: a session is installed whatever its group's state here, the gate holds back echoes alone | tests/03 "Sessions Are Installed On The Backup Member", tests/10 "The Session Is On Both Members With The Group's Virtual MAC" |
| LB-22 | as before | as before |
| LB-23 | `srg_id` is the Srg entity id, the name bng_pppoe keys its gate by; no handle crosses the SCi | internal/dataplane/vpp TestTwoGroupsOnOnePort, TestPppoeGateIsCalledOnlyWhenAPortChanges (the gate adopted by name); the group on the admission record and the session context, restored with the journal: internal/cp/pipeline TestPlaceFollowsTheRecordBeforeTheRule (a new core over the same journal), TestPlaceChoosesTheGroupWhoseActiveHasTheFewestSessions (the record's group); the reach by the group's members: internal/cp TestASessionReachesTheMembersOfItsGroup; tests/43 "Every Session Is On Both Members With Its Group's Virtual MAC" |
| LB-24 | no policy in the driver: an empty `srg_id` on a port in several groups is refused by name, a frame naming none with two active groups likewise; the policy is the group's `placement` leaf, `PINNED` by default and unchanged, `BALANCED` the Balancer's rule (`choose`, `assign`, `fill`), `verifyActiveMembers` | internal/dataplane/vpp TestTwoGroupsOnOnePort ("names none"); internal/cp/access TestBalancedRuleWeightsAndTies, TestBalancedWriterActsOnlyOnAGroupWithoutAnActiveMember, TestPlacementVerifier; internal/cp/pipeline TestPlaceChoosesTheGroupWhoseActiveHasTheFewestSessions (`GroupSessions`); tests/43 "The CP Wrote Each Group's Active Member On Opposite Members", "A Third Member Joins Both Groups As A Backup And A Rebalance Gives It Nothing" |
| LB-25 | `allGroupsBackupOnPort` (driver.go); `ErrNotGroupsActive` and `punts-dropped-not-the-groups-active` (place.go), a first frame's placement pending from its first copy so the active member's copy is the one answered | internal/dataplane/vpp TestBackupGroupPuntsAreDropped, TestTwoGroupsOnOnePort; internal/cp/pipeline TestTheReplyLeavesFromTheGroupsActiveAndTheOtherPuntIsDropped; tests/43 "The Other Member's Punts Were Dropped And Never Answered" |

## Readiness (ADR 0066, research/switchover-readiness.md SWR-1 to SWR-13, vbng #496)

The problem: a group's active role was moved onto a member that could
not serve it yet. A member counted as able once it was associated and
its logical ports were up, which a booted member is 2.4 to 2.8 s after
its boot, while its first route arrives at 7.9 to 8.5 s and the core
holds its paths at 9.0 to 9.5 s. A promotion or a rebalance inside
that window dropped the group's upstream until the member routed.

The member now says whether it is ready, per group, in the condition
TR-459 defines for it (6.9.18 value 2), and the writers the CP owns
read it. No contract field and no capability were added.

### The member's side

**Connected** (internal/routing/frr/converge.go; ADR 0066 point 2).
A routed network instance is connected when its kernel table holds a
route from a dynamic protocol, as before, and each dynamic protocol
the CP configured in it on this UP has at least one converged
neighbor: OSPF and OSPFv3 a neighbor in Full, BGP a neighbor
Established with the End-of-RIB marker received and sent for one
address family (rfc4724 section 2). "At least one" is 6.7.5.4's
reading: one dead route reflector holds nobody out. The reason an
instance is not connected is its `detail`, naming each protocol that
has not converged. `NetworkInstanceStatus.healthy` carries the same
answer: one definition, two reports.

A member whose zebra is not running is connected nowhere, whatever
its table and its neighbours say (ADR 0143, osvbng #981): the kernel
keeps the routes it had and ospfd and bgpd keep their neighbours
while watchfrr waits to restart a zebra that died twice, and the
member said ready through all of it. The driver takes it from its
read of the daemons, and the reason is "zebra is not running".

- What an instance waits for is read from the entities the driver
  holds (`dynamicProtocols`): an OSPF or OSPFv3 process in the VRF, a
  BGP process with at least one neighbor of its own. A BGP process
  with no neighbor (an L3VPN VRF fed by the default instance's VPN
  import, ADR 0057) waits for none; the dynamic route in its table is
  its evidence (Brandon, 2026-11-27). IS-IS has no CP module yet and
  is not read; it joins the list with its YANG.
- FRR pushes none of this. The driver reads vtysh's JSON (`show ip
  ospf [vrf X] neighbor json`, `show ipv6 ospf6 [vrf X] neighbor
  json`, `show bgp [vrf X] neighbors json`; the shapes are FRR
  10.7.1's, kept as fixtures under internal/routing/frr/testdata) on
  its own goroutine (`watchConvergence`), asked for by a kick that
  never blocks: on a kernel route event while an instance is still
  waiting, on a commit, and on the period the daemon watch already
  runs at (5 s), which is what finds a session lost with no route
  leaving the table. Once every instance has converged a full
  table's churn asks for nothing.
- A show that cannot be run and does not say why (a loaded box, a
  timeout) is not an answer: the last one stands, as the daemon watch
  holds its set. Output that is not JSON is no neighbor, and so is
  vtysh saying the daemon is not running, with that as the reason. A
  bgpd whose forwarding was preserved is the one exception, held
  through its restart (below). Until 2026-12-27 vtysh's "is not
  running", which comes with a failed exit, was taken for a show that
  could not be run, and the read from before the daemon died stood
  (osvbng #830).
- A table that loses its last dynamic route has its instance's
  neighbors read again before the instance is connected: what was
  read before is forgotten at that event, for that instance and for
  the VRFs the default instance feeds when the table is its own. A
  zebra that is killed takes every route with it and the one that
  follows puts FRR's own static routes back first, which the kernel
  marks above RTPROT_STATIC and the tracker counts as it counts
  linux-cp's dynamic source: on tests/13 the table looked connected
  on a blackhole route 0.87 s after it emptied, eight seconds before
  OSPF had a neighbor, the member reported its group UP on the old
  read for 26 ms, and the CP moved the group onto it and off again.
- An agent that just started has read nothing and reports its
  instances not connected with that reason for the moment the first
  read takes. FRR was left running (ADR 0038 point 10), so the answer
  arrives with the first kick.

**The condition** (internal/agent/routing.go `srgStatuses`,
`notReady`; ADR 0066 point 1). The agent folds what only it knows into
the dataplane's view of each group, one condition per group in the
order ERROR, DOWN, NOT_READY, UP. A group the dataplane holds UP is
NOT_READY, with the reasons joined in `detail`, while:

1. the current dataplane life's restore from the mirror has not
   returned (`restoring`, set and cleared by `OnDataplaneEpoch`, which
   asks for the report that says it is over): the group is created
   early in the restore and reported at once, about a second before
   its sessions are back;
2. the group's own Srg entity is pending, so the dataplane holds
   something other than what the CP last asked for;
3. a network instance one of the group's prefixes lives in
   (`SrgPrefix.vrf_id`, kept per group in `groupVrfs`) is reported not
   connected by the routing stack. An instance the stack does not
   report (static routing only) holds nothing back, and a UP with no
   routing stack never reports this cause.

A pending session is not a cause (Brandon, 2026-11-27): one entity the
dataplane keeps refusing would hold the member out of every promotion
of its group. The condition is computed from the instance and the
restore, never from the role, so an active and a backup member report
it alike.

### The CP's side

**One rule** (internal/cp/access/ready.go `notReady`; ADR 0066 point
3). A member is ready for a group when it is associated, every
logical port it holds for the group is reported up and its condition
for the group is UP; the function returns why not ("not associated",
the port, the condition with the member's detail, the group absent
from the report). The CP still derives nothing from
`NetworkInstanceStatus` itself.

**The Promoter** (promote.go). The target of a promotion is the first
other member that is ready. A promotion that finds none is owed
(`owed`, per group: who held the group, the trigger, the reason,
whether the member-loss leaf is needed) and `retry` looks again on
every member's report (ADR 0066 point 6). It is made when a member is
ready and its cause still holds: a lost member has not reported
again; the member that held the group still reports the port down;
the group is still on that member, not under tracking, the leaf still
set where the trigger needs it. A promotion whose cause is gone is
dropped and the group stays where it is. The memory is the process's:
a CP that takes over declares loss itself by ADR 0046's rules. The
ADR's "set of lost members" is this map; it holds a group only while
a promotion is owed, so nothing is remembered about a loss that
moved its groups or had none to move.

**The Balancer** (balance.go `choose`). The candidates are the ready
members, at the fill and at the rebalance. A group with no usable
active member has nobody to stay with: when none of its members is
ready the candidates are the members associated with their ports up,
the test as it was (ADR 0066 point 5). A group that has an active
member and no ready candidate keeps it.

**The operator's switchover** is run as committed (ADR 0066 point 4
as amended on 2026-11-27). The hold was not built: the pipeline core
reads the configured `active-member` for every reply, for the
duplicate punt and for the accounting member, so a group whose move
is held would have its control traffic sent through the member that
is still backup for as long as the hold lasts. The hold and the
pipeline following the member that holds the role are vbng #501's,
which decides what the pipeline does with a group whose active member
is not ready. Until then the member's condition and detail are in its
operational state for the operator to read before a switchover, and
the Promoter logs "member active for a group it reports not ready
for" once when a member goes from backup to active while NOT_READY
(a member's first report of an association says nothing about a
move).

**State.** Nothing was added: the member's `condition` and `detail`
leaves (OS-27) carry NOT_READY and its reason, and a change of either
is a state.changed for the group (`publishChanges`). `osvbng-access`
0.8.1 rewrites the enum's description.

### Lab

tests/43-load-balancing no longer waits for the core's routing
(`Member Routes Again` is gone). "The Active Member Of One Group
Stopped Dead Promotes That Group Only" asserts the returned member
reports NOT_READY; "A Rebalance After The Member Returns Moves One
Group Back" issues the rebalance from the moment the dataplane is
back, every second, and the first one that moves the group does so
inside the one-second budget; "The Operator's Own Active Member Stands
On A Balanced Group" reads the members' condition first (`Wait For
Member Ready`, tests/osvbng.robot), as an operator does.
tests/03-srg-switchover's "Group Is Active On up1 And Backup On up2"
waits for both members' condition to be UP before it opens its watch:
a member is NOT_READY from its first activation until its routing has
converged.

### Ledger mapping (research/switchover-readiness.md)

| Id | Code | Test |
| --- | --- | --- |
| SWR-1 | `srgStatuses`, `notReady`, `groupInstances` (internal/agent/routing.go); srg.proto's NOT_READY comment | internal/agent TestGroupIsNotReadyUntilItsInstancesConnectAndTheRestoreIsDone; tests/43 "The Active Member Of One Group Stopped Dead Promotes That Group Only" |
| SWR-2 | `InstanceStatuses`, `readConvergence`, `vrfConvergence`, `dynamicProtocols`, `watchConvergence`, `reportIfChanged` (internal/routing/frr) | internal/routing/frr TestInstanceConnectedWhenEachProtocolHasConverged, TestInstanceStatuses, TestConvergenceIsReadOnAKickOffTheCaller, TestOspfConvergedIsANeighborInFull |
| SWR-3 | `notReady` (internal/cp/access/ready.go), read by `Promoter.promote` | internal/cp/access TestMemberIsReadyWhenAssociatedPortsUpAndConditionUp, TestPromotionWaitsForAReadyMember |
| SWR-4 | `bgpConverged`: the End-of-RIB sent, so the member's advertisement has reached a neighbor before the role moves onto it | internal/routing/frr TestBgpConvergedNeedsTheEndOfRibBothWays; tests/43 "A Rebalance After The Member Returns Moves One Group Back" (the loss bound) |
| SWR-5 | see "Isolation and the held switchover" below (ADR 0067 point 8) | see below |
| SWR-6 | `Promoter.owed`, `retry`, `causeHolds` | internal/cp/access TestPromotionWaitsForAReadyMember, TestOwedPromotionIsDroppedWhenItsCauseIsGone, TestOwedPromotionIsMadeOnAnotherMembersReport |
| SWR-7 | `Balancer.choose` | internal/cp/access TestBalancedRulePassesOverAMemberThatIsNotReady; tests/43 "A Rebalance After The Member Returns Moves One Group Back" |
| SWR-8 | `choose` (a group with an active member and no ready candidate keeps it; the fallback for a group with none), `promote` (no ready member, nothing written) | internal/cp/access TestBalancedRulePassesOverAMemberThatIsNotReady, TestPromotionWaitsForAReadyMember; tests/03 and tests/43's switchovers both ways unchanged |
| SWR-9 | the member's `condition` and `detail` leaves (state.go), `publishChanges` | internal/cp/access TestMembersStateFromTheReports, TestGroupStateChangedPerReport, TestAMemberActiveWhileNotReadyIsLoggedOnce; tests/43 "The Operator's Own Active Member Stands On A Balanced Group" (`Wait For Member Ready`) |
| SWR-10 | `notReady` on both sides: an unreported instance and a UP without a stack hold nothing; the CP reads the condition alone | internal/agent TestGroupWithoutARoutingStackIsNeverHeldByAnInstance, TestGroupIsNotReadyUntilItsInstancesConnectAndTheRestoreIsDone (the statics instance); internal/cp/access TestMemberIsReadyWhenAssociatedPortsUpAndConditionUp |
| SWR-11 | `Agent.restoring` in `OnDataplaneEpoch`, the pending Srg in `notReady` | internal/agent TestGroupIsNotReadyWhileTheRestoreRuns |
| SWR-12 | see "Isolation and the held switchover" below (ADR 0067 point 2) | see below |
| SWR-13 | `bgpConverged` | internal/routing/frr TestBgpConvergedNeedsTheEndOfRibBothWays |

### Rule 9 and rule 10

Nothing is per access protocol or per transport: the condition is the
group's and the instance status the network instance's. A non-VPP UP
or another routing stack answers "connected" behind the routing
driver interface, or never says NOT_READY and is never held. No timer
and no threshold was invented: what connected means is ADR 0066 point
2. Resilience: the condition rides the StatusReport, the full set on
every report, so a CP that takes over reads each member's readiness
from its first report after the re-association and holds nothing of
its own but the owed promotions, which it rebuilds by declaring loss
itself. A switchover in both directions on a two-UP group of ready
members issues the same entities in the same order as before.

## Isolation and the held switchover (ADR 0067, research/switchover-readiness.md SWR-5, SWR-12, SWR-14 to SWR-19, vbng #501)

The problem, twice. An active member that lost its core kept the
group: its access port and its association were up, so nothing moved
and its subscribers' upstream was dropped until an operator acted
(TR-459 4.4.5 trigger 7). And an operator's switchover onto a member
that was not ready was run as committed, because holding it would
have sent the held group's replies through the member the
configuration named and the CP had not activated.

Both are built on two things: the member's condition says whether the
CP should wait or act, and the CP has one definition of the member
that serves a group.

### The member's side

**DOWN against NOT_READY** (`notReady`, `noteConnected`,
internal/agent/routing.go; ADR 0067 point 1). The agent remembers the
network instances the stack has reported connected in the dataplane
life that is running (`Agent.connected`, forgotten when a restore
starts). An instance of a group's prefixes that is in that set and is
not connected now is a lost core: the group is DOWN (6.7.6 Table 49:
"not operational due to a failure", the core network and routing
named) with "lost its connectivity" and the driver's reason. One that
was never in the set is a member still starting: NOT_READY, as are
the restore and the pending entity (6.9.18: the CP "must wait"). The
order of ADR 0066 stands and neither is computed from the role. The
dataplane life is the unit, not the agent's: a VPP that restarted
under an active group is starting again, so it reports NOT_READY and
is not taken for a lost core; whether a dataplane restart of the
active member should itself move the group is 4.4.5 trigger 3 and is
not decided here.

**A detached dataplane** (`SrgStatuses`, `detachedNow`,
internal/dataplane/vpp/srg.go; ADR 0067 amendment point 1). Between a
VPP's death and the next attachment's adoption the driver's groups
are the last life's memory, and the core's routes leave with the dead
VPP's taps before any restore has started. The driver reports every
group NOT_READY with "the dataplane is not attached" for that window,
the state as it was held, so the agent never folds a lost instance
over it. The liveness watch notices a death within three seconds
only, so the API socket is asked on each report as well. Found by
tests/20's VPP kill on the active member, which the first build
promoted away from.

**Nothing else** (ADR 0067 point 5). The member keeps the state it
was asked to hold. It does not hold the group backup, stop its
offloaded control messages or withdraw: `decide`
(internal/dataplane/vpp/srg.go) is unchanged and still acts on the
port alone.

**The read of a loss** (`onRoute`, internal/routing/frr/driver.go;
`watchConvergence`, converge.go; ADR 0067 point 6). A dynamic route
leaving a table asks for a read of the protocols, as one arriving
does while an instance waits. A protocol that loses its last neighbor
withdraws its routes, so the loss is read with the protocol's own
detection and no longer at the next five second period, which stays
as the fallback for a session that carried no route. Once every
instance has converged the reads are held `readGap` (one second)
apart, so a full table's churn costs one read a second; while an
instance is waiting every request is read at once, as before.

### The serving member

`contract.Serving` (internal/contract/serving.go; ADR 0067 point 7)
is the configured active member when the CP has requested it ACTIVE,
else the member the CP has requested ACTIVE and not yet BACKUP, else
the configured one (nothing placed, and track-logical-port). It reads
the placed Srg entities through `PlacedEntity`, which are KIND_APPLY
records, so a CP that restarts or takes over has the answer from its
journal before any member has reported, and no ordering between the
CPRi and the SCi can change it. It lives in internal/contract because
the access component and the pipeline core both read it and neither
may import the other (the access tests import the pipeline).

Readers:

- The pipeline core (`accessView.candidates`, place.go):
  `placement.active` is this answer, so `ReplyAs`, `Send`, `inject`,
  the drop of another member's punt in `Place`, `chooseGroup`'s
  candidates, the session load, the accounting member and its fold,
  and the forwarding member in state all follow the member that holds
  the role. The view is rebuilt when the configuration generation or
  `Server.SrgOrders` moved (a counter raised by every apply that
  writes or removes an Srg entity), and the session load is keyed by
  the view's `seq`, since a hold's release moves the serving member
  of sessions with no configuration generation.
- The reconciler's hold (`holds`, access.go).
- The Promoter (`triggers`, promote.go): a fault counts when it is
  the serving member's, and not when the group is already moving off
  that member onto one that is ready.

### The hold

`switchoverStates` asks `holds` first (ADR 0067 point 8). When the
serving member is not the configured one, reports the group ACTIVE
and UP, and the configured member is not ready (`notReady`,
ready.go), the reconciler renders the roles as they are and returns
"switchover in progress: waiting for <group> on <member>, held while
it is not ready: <reason>", which is the component's last error in
operational state and a log line on every run. Nothing is requested,
so `Serving` stays on the member that holds the role.
`overlap-switchover` is read after the hold and does not skip it. The
order runs on the reconcile after the member reports ready: the
Promoter's `publishChanges` calls the access driver's `Kick`
(`Component.Reconcile`, wired in main) whenever a member's report
changed a group's state, condition or detail, so the release does not
wait for the driver's backoff, which reaches thirty seconds. From
there it is the 4.5.47.2 order as before: the new member requested
ACTIVE, the old one demoted after its ACTIVE report.

The hold ends without the member becoming ready when the operator
commits the leaf back (the configured member is the serving one
again), and when the serving member stops reporting ACTIVE and UP: a
member that is itself DOWN or NOT_READY protects nothing, and with
nobody ACTIVE the configured member is activated whatever its
readiness (ADR 0066 point 5).

### The trigger

`Promoter.consider` (promote.go; ADR 0067 point 2) reads each report
of a serving member. A port of the group down is the first trigger,
as before. Otherwise `isolated`: the group's condition is DOWN, the
member still reports it ACTIVE and every port it holds for it is
reported up. ACTIVE is what tells a lost core, where the member keeps
its role, from a port that failed and came back: that member holds
the group backup by itself, and its port's return is reported before
its group follows, so for a moment it says DOWN with every port up
(found by tests/03's port cases, where the first build promoted on
it). Under
`promote-on-isolation` (osvbng-access 0.9.0, default true) the Promoter
commits `active-member` to the first ready member, message
"promote-on-isolation: <group> active on <member>, <was> reported the
group down with its ports up: <detail> (TR-459 4.4.5 trigger 7)",
log "promoted on isolation". With nobody ready the promotion is owed
(`owed`, `retry`, `causeHolds`): made when a member becomes ready
while the serving member still reports DOWN with its ports up, and
dropped when it recovers. There is no hold time. The condition is
read, never the detail.

What counts, with no hold time (ADR 0067 amendment point 3): every
loss of the serving member's converged BGP or OSPF while another
member is ready. That includes its own bgpd or ospfd killed, with
graceful restart or without, and a session that flaps after a
dataplane restart because the far end's hold time ran out during the
outage. Each moves the group once and nothing reverts; an operator
who would rather ride those clears the leaf, as tests/12-routing and
tests/20-restart-survival do.

### On the lab

tests/43-load-balancing, three cases after the third member has left,
run twice on one standing lab, 23 of 23 the second time (the first
run's one failure was the case's own assertion on the applied leaf).

- "The Active Member's Core Cut Moves Its Group To The Ready Member":
  the core router's interface to up1 is set down. up1 reports srg-1
  ACTIVE/DOWN with "the default network instance lost its
  connectivity" and the CP logs "promoted on isolation" 12 ms after
  that report. The sessions of srg-1 lost 3.6 to 3.9 s upstream and
  7.6 to 7.7 s downstream over the two runs; srg-2 lost nothing; no
  session renegotiated. The upstream figure is OSPF's four second
  dead interval. The downstream one is the lab core's BGP hold time
  of nine seconds: its next hop for up1's path still resolves through
  the management network's default route, which is why that core has
  3/9 s timers as its stand-in for BFD (ADR 0046). The case bounds
  both at twelve seconds.
- "With Both Members' Cores Cut Nothing Moves": both promotions are
  owed, no generation is written, and they are dropped when the
  serving member's core returns first.
- "An Operator's Switchover Onto A Member That Is Not Ready Is Held
  And Completes By Itself" (slow): up1's BGP session is shut on the
  core and srg-1 is committed back to it. For twenty seconds, a
  renewal of every lease, up2 stays ACTIVE, the applied active-member
  leaf stays up2, the sessions' forwarding member stays up2, no punt
  is dropped as the wrong member's and no packet is lost. The session
  restored, the switchover ran by itself with one or two packets lost
  a session.

The six seconds the research note left unexplained (the member
reported `core0=down` 0.3 s after the cut and its routes stayed for
the OSPF dead interval) are the rig's port kind. A lab port is an
af_packet host interface: VPP keeps it up when the veth loses its
carrier, so the linux-cp tap stays up and OSPF runs to its dead
interval, while the agent reads the port's link from the kernel
device. A DPDK port goes down in VPP and lcp-sync takes the tap and
its routes with it, which the read on a route's removal then catches.
TR-459 6.7.5.4's third technique (an instance with no port up is
isolated) is therefore not needed for it and stays unbuilt.
tests/03-srg-switchover and tests/20-restart-survival ran on the
change as the suites most likely to break.

### Ledger mapping (research/switchover-readiness.md)

| Id | Code | Test |
| --- | --- | --- |
| SWR-5 | `holds`, `switchoverStates`, the waiting text in `render` (internal/cp/access/access.go); `Driver.Kick`, `Component.Reconcile`, `Promoter.SetReconcile` | internal/cp/access TestSwitchoverOntoAMemberThatIsNotReadyIsHeld, TestSwitchoverIsNotHeldWhenTheServingMemberIsNotUp; internal/cp/config TestDriverKickRunsTheSameGenerationAgain; tests/43 "An Operator's Switchover Onto A Member That Is Not Ready Is Held And Completes By Itself" |
| SWR-12 | `consider`, `isolated`, `promote` (internal/cp/access/promote.go); no change in `decide` (the member acts on nothing) | internal/cp/access TestPromoteOnIsolation; tests/43 "The Active Member's Core Cut Moves Its Group To The Ready Member" |
| SWR-14 | `notReady`, `noteConnected`, `Agent.connected` (internal/agent); `detachedNow` (internal/dataplane/vpp); srg.proto's DOWN and NOT_READY comments; the enum descriptions in osvbng-access | internal/agent TestGroupIsNotReadyUntilItsInstancesConnectAndTheRestoreIsDone; internal/dataplane/vpp TestGroupsAreNotReadyWhileTheDataplaneIsDetached; tests/43 "The Active Member's Core Cut Moves Its Group To The Ready Member" |
| SWR-15 | the `promote-on-isolation` leaf, `groupConfig.PromoteOnIsolation` | internal/cp/access TestPromoteOnIsolation (the leaf cleared) |
| SWR-16 | `onRoute`, `watchConvergence`, `readGap` (internal/routing/frr) | internal/routing/frr TestARouteRemovedAsksForAReadOnceConnected |
| SWR-17 | `promote` with no ready member, `causeHolds` for promote-on-isolation | internal/cp/access TestIsolationWithNobodyReadyMovesNothingUntilSomebodyIs; tests/43 "With Both Members' Cores Cut Nothing Moves" |
| SWR-18 | `contract.Serving`; `accessView.candidates`, `profilesView.orders` and `seq`, `view` (internal/cp/pipeline); `Promoter.triggers` | internal/contract TestServingIsTheMemberTheControlPlaneAsked; internal/cp/pipeline TestThePipelineFollowsTheMemberThatServesNotTheConfiguredLeaf; internal/cp/access TestTriggersFollowTheServingMember; tests/43 "An Operator's Switchover Onto A Member That Is Not Ready Is Held And Completes By Itself" |
| SWR-19 | `Server.SrgOrders`, `PlacedEntity` over the replayed KIND_APPLY records (internal/cp/server.go) | internal/cp TestServingSurvivesARestartAndOrdersCountGroupWritesOnly |

### Rule 9 and rule 10

Nothing is per access protocol: the frontends read no part of this,
and the pipeline core's one field changed its source. Nothing is per
transport. A non-VPP UP reports DOWN and NOT_READY by its own means
or never does, and is then never promoted away from on this trigger
and never held out. The trigger is a leaf, and no timer was invented
on the CP; `readGap` is the driver's own rate limit and tunes nothing
an operator observes. Resilience: the serving member is configuration
and journaled orders and survives a CP failover with no report; the
owed promotion is process memory, rebuilt by the first report of a
member that is still DOWN; a backup member projects what it did; the
switchover both ways on ready members issues the same entities in the
same order, and the isolation trigger and the hold are the group's,
with no protocol-specific path.

## Resilience contract (rule 10)

Projected to every member: every circuit on the group's parents, the
Srg itself, every session with the group's `srg_id` (contract v0.14:
the session carries it, and takes its local MAC, its echo gate and its
announce from it on every member). On state change: the virtual MAC
and the group's gate flip in place; nothing reinstalled,
whether the CP requested the state or the member's port decided it
(#176). Across CP failover: the Srg and its requested states are
journaled configuration, the CP's promotion on port down among them;
the operational states and the port links are re-reported on
re-association; the UP's mirror holds the Srg so a VPP restart comes
back in the state it was told, and the new attachment re-reads every
port's link and follows it. With a member away the group admits on
the members that are there and the absent one catches up from its
full sync at its return (#366).
