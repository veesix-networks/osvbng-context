# Research note: subscriber load balancing across user planes (TR-459 4.4, R-70 to R-74; work package 7)

Written before implementation, per ADR 0024.

- Issue: vbng #482
- Phase 1 step or work package: WP7 (design/v0-parity-plan.md, the
  load balancing section and the WP7 row); the CLAUDE.md open
  decisions queue entry "subscriber load balancing"
- Feeds ADRs: 0065

## Question

Two or more user planes under one CP must share the subscribers of
one access network so that every member forwards in normal operation,
a user plane added to the estate takes a share, and the operator is
not the one choosing every group's active member by hand. Today a
resilience group is every circuit of a logical port (the pipeline's
placement view keys the group by the circuit's port, `profilesView`
in internal/cp/pipeline/pipeline.go; bng_srg refuses a circuit that
is already in another group, bng_srg.c `bng_srg_add_del`), and its
active member is the operator's `active-member` leaf or the
Promoter's answer to a fault (ADR 0038 point 9, ADR 0046 point 2).
Who is blocked: an operator whose two user planes share one
aggregation handoff, the common small-ISP shape, can make only one of
them forward; the other idles until a failure, a third user plane
adds no capacity to that segment, and TR-459 4.4.8's requirement
that the sessions of one logical port can be grouped into different
SGRPs is not met. The parity plan proposed five layers (access-side
placement, group placement, CP shards, LNS pools, server-side
spread); this note reads the specification for what each layer rests
on and recommends what the ADR decides now and what it defers with a
reopening condition.

## Sources read

- TR-459 Issue 2 (`specs/tr-459.md`): 4.2.1 (DBNG-CP functions,
  "DBNG-UP Selection": the CP "will be able to interact with the user
  plane selection function of the SSS and may optionally support this
  function. This feature and the interaction of this feature has not
  been specified in this document"), 4.2.1.1 (the optional SSS
  interface terminates on the CP), 4.2.4.1 (the Traffic Steering
  Function and the Subscriber Session Steering function, its selection
  criteria), 4.4 (the three synchronized items, "the entire network
  only considers one DBNG-UP as active for any one subscriber session
  at any one time", note 1 "Active/Active load balancing capability
  may potentially be feasible but is FFS", cold standby by retry
  through another UP, "it is not necessary to resort to PADO delay
  mechanism, as there is one control entity that handles the
  session", active/backup applies to a group of sessions rather than
  the UP as a whole), 4.4.1 (what a backup installs, oversubscription
  and partial state), 4.4.3 (sessions tagged with their SGRP at
  establishment, resilience actions at the SGRP level), 4.4.4 (a UP
  active for one set of SGRPs and backup for another, Figure 15), 4.4.5
  (switchover triggers, 1 operator directed), 4.4.7 (independent
  actions), 4.4.8 (SGRP and logical port relationship), 4.4.9 (CP
  logical port resilience groups configured in advance), 4.4.10 and
  4.4.10.1 (the SGRP's resilience information, partial state), 4.4.11
  (SGRPs for prefix assignment and pull-back), 4.5.47.1 steps 1 to 14,
  4.5.47.2, 5.6 R-123 to R-135, R-140, 6.3 R-173 and R-174, 6.7.6 with
  6.7.6.1 and 6.7.6.2 (the SGRP IE, the logical port rules and the
  rejection rule), 6.7.7 (the prefix IE), 6.9.2 (the Logical Port IE
  carries no S-Tag or C-Tag), R-17, R-66 to R-74 (the integrated User
  Plane Selection Function).
- TR-459.2 Issue 2 (`specs/tr-459.2.md`) 3.3.3 (contiguous subnets
  per UP to avoid fragmentation) as research/routing.md option 4
  already cites it.
- ADR 0011 (the per-shard journal, one leader per shard), ADR 0016
  (components on a bus, Redis as live state), ADR 0021 (resilience
  is never a phase, the fifth question), ADR 0028 (the Srg wire
  shape), ADR 0029 with its amendment (per-UP placement; "load
  balancing of subscribers across UPs will be a placement decision by
  a CP component; the mechanism is in place, the policy is not
  decided"), ADR 0031 (one writer per subscriber key), ADR 0033 (the
  accounting baseline per contributing member), ADR 0034 point 4 and
  ADR 0036 (the per-interface backup gate, the local MAC supplied by
  the driver), ADR 0037, ADR 0038 points 4, 5 and 9 (the pool bound to
  a group, BGP only, promotion on port down), ADR 0039 point 5 (every
  relay request to every server), ADR 0044 point 9 (the session-count
  list keyed by status, protocol, group and forwarding member), ADR
  0046 with its amendment (R-174 by group membership, promotion on
  member loss, the heartbeat), ADR 0055 (the CP's warm standby, one
  shard's leader by Lease), ADR 0062 point 17 (the shape of a
  deferral with reopening conditions), ADR 0063.
- design/cp-component-architecture.md "UP redundancy, the arbiter,
  and what Redis is NOT" (fixed with Brandon 2026-08-09:
  "active/active is multiple groups with actives spread across
  members. Same machinery, group granularity"), design/cp-admission-
  pipeline.md (the stages; stage 5 names "SRG placement"),
  design/access-handover-and-srg.md (the Srg, the driver reconciler,
  the CP srg component, the resilience contract),
  design/up-node-lifecycle.md (logical UPs, spares, N+2 as a binding
  change), design/up-contract.md "Placement (ADR 0029)",
  design/v0-parity-plan.md (the load balancing section, the WP7 row,
  the dependency line "WP2 and WP4 before WP7; WP5 before WP7"),
  design/initial-plan-and-endgoal.md (M2: an HA pair on two nodes in
  one site; M4: N+2 spare capacity and CP sharding).
- research/transport-composition-and-srg.md (SRG-1 to SRG-26, SRG-20
  deferred to this ADR), research/routing.md (RT-1, RT-17 deferred to
  this ADR, RT-18, option 4), research/srg-admission-with-a-member-
  absent.md (SGA-1 to SGA-6, the gate asks the associated members),
  research/radius.md (RAD-8, RAD-9, RAD-63: ordered failover, the dead
  time, Status-Server), research/pppoe.md (PP-2, PP-8: no PADO when
  the group is not active here), research/dhcpv4-ipoe.md (the relay's
  server list).
- The code at osvbng 01bb1b3: `profilesView`, `placement`, `isActive`,
  `HandlePunt`, `Members`, `Send` and `Reply` (internal/cp/pipeline/
  pipeline.go), `verifyActiveMembers` and the Promoter
  (internal/cp/access), `verifyBindings` (internal/cp/ipam/module.go),
  the member and group groupings of internal/cp/access/yang/osvbng-
  access.yang, the `max-sessions` capability and the user-plane list
  (internal/cp/userplanes/yang), the session-count list (internal/cp/
  pipeline/yang), the driver's Srg reconciler and its punt gate
  (internal/dataplane/vpp/srg.go, `TestBackupGroupPuntsAreDropped`),
  `IpoeSession` and `PppoeSession` (api/proto/osvbng/up/v1/session.proto:
  no group field; "the MAC a session answers with is UP-LOCAL identity
  the UP derives itself", from the circuit's group), the journal's
  `SessionContext.resilience_group`.
- The plugins at osvbng-vpp 1a39cac: bng_srg's `if_to_srg` (one group
  per circuit interface, a circuit in another group refused) and
  `hw_mac_refcount` ("several groups, or several circuits of one
  group, may share a hardware port"), bng_pppoe's
  `backup_by_sw_if_index` keyed by the session's tx port ("a group
  spans logical ports (TR-459 4.4.8)", bng_pppoe.c) and the echo
  wheel's gate.
- osvbng v0 at main: pkg/config/ha.go (`SRGConfig`: virtual MAC,
  priority 1 to 255, preempt, subscriber groups, interfaces, track
  priority decrement, networks, GARP), pkg/southbound/srg.go,
  tests/45-ha-pwhe-ipoe and tests/50-ha-evpn-pwhe (the WP7 exit suites
  the parity plan names: an HA pair over a pseudowire headend and over
  EVPN, both transport suites).
- The vendor corpus (`specs/other_vendors/`): RtBrick "PADO
  delay-based redundancy" and "N+1 redundancy with PADO and DHCP delay
  for BNG"; 5x9 Networks "vBF adaptive PADO delay", "adaptive DHCP
  offer delay", "PPPoE/IPoE session affinity to a vBF instance",
  "automated forwarding plane elasticity"; netElastic "multi-RADIUS
  failover or load balancing". The corpus holds no Nokia SRRP or
  Juniper text on subscriber group placement; nothing is claimed of
  them.

## What the specification says

TR-459 has one unit for everything resilient and everything
distributive: the subscriber group. 4.4 fixes that the whole network
considers one DBNG-UP active for a session at a time and leaves
active/active for one session FFS (note 1); 4.4.3 says the active or
backup status is set at the SGRP, communicated per SGRP, and that a
session is tagged with its SGRP at establishment; 4.4.4 says a UP may
be active for one set of SGRPs and backup for another, which is the
specification's way of using every box. 4.4.8 adds the sentence this
work package rests on: "A single logical port can host one or more
subscriber session(s). In the case where the logical port hosts more
than one subscriber session, it must be possible to group different
subscriber sessions into different SGRPs." The logical port is the
port, not a VLAN: 6.9.2's logical-port-id "should not contain S-Tag or
C-Tag values". So a group per S-VLAN, or a group per set of
subscribers on one port, is 4.4.8's case and not a second logical
port, and 6.7.6 governs it: when logical ports are associated to the
SGRP, later session setups should associate to those ports within the
SGRP, "otherwise session setup should be rejected by the DBNG-UP";
several ports under one SGRP exist to switch a bulk of ports (R-140).

Spreading sessions across UPs is therefore spreading groups' active
roles, and choosing a session's group at its establishment. R-71 to
R-74 say what a CP that integrates the User Plane Selection Function
MUST do: select the UP for a newly connecting subscriber (R-71),
identify required changes in the serving UP of an established one
(R-72), and select by a policy that may weigh AAA policy, the UPs'
current load, UPs under maintenance, topology, latency and the
placement of subscribers sharing a subnet (R-74). The interaction with
the Traffic Steering Function (R-70, R-73) "has not been specified in
this document" (4.2.1) and the SSS itself is FFS (4.2.4.1). 4.4 also
says in so many words that the PADO delay mechanism of a multi-BNG
segment is unnecessary under one control entity: the CPE is served by
the one UP the CP programs. 4.4.11 lets SGRPs carry prefixes without
resilience and lets the CP pull a prefix back when no session on that
UP uses it; TR-459.2 3.3.3 wants contiguous subnets per UP.

The code already follows the group model for resilience (ADR 0028,
0029, 0046) and the component architecture fixed in August that
active/active is "multiple groups with actives spread across members,
same machinery, group granularity". What is missing is the 4.4.8 half
(a port's sessions all belong to its one group), the choice of a
group's active member by anything but the operator's hand or a fault,
and the stated deferral of what TR-459 itself leaves open.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LB-1 | The network MUST consider exactly one DBNG-UP active for any one subscriber session at any one time; active/active for a session is FFS. A placed session is active on one member, its group's | TR-459 4.4 items 2 and 3, note 1; R-129 | done | the group's requested state per member (ADR 0028, ADR 0029); `TestSrgApplyStateAndVirtualMac`, tests/03-srg-switchover; placement changes nothing here |
| LB-2 | The active or backup status is set at the SGRP; a session is tagged with the SGRP it belongs to at establishment; every resilience action is at the SGRP, never the session | TR-459 4.4.3 | done | `SessionContext.resilience_group` from the placement view at Identify; the Srg's requested state per member; promotion and switchover per group (SRG-16, ADR 0046 point 2) |
| LB-3 | A DBNG-UP MAY be active for one set of SGRPs and backup for another at the same time; this is how capacity is spread | TR-459 4.4.4, 4.4 ("active/backup status applies to a group of subscriber sessions, rather than the DBNG-UP as a whole") | done | two groups with opposite actives on the same two members is configuration today (tests/13-radius-switchover's shape); the policy that chooses the actives is LB-8 |
| LB-4 | Where a logical port hosts more than one subscriber session it MUST be possible to group different sessions of that port into different SGRPs | TR-459 4.4.8 | done | the UP side (vbng #484: bng_srg 1.5 holds a circuit in several groups with the responders by target and the RA per group, bng_pppoe 2.0 gates by the session's group, the driver resolves a session's group and refuses an unnamed one on a port in several; design/access-handover-and-srg.md "Placement", TestTwoGroupsOnOnePort) and the CP side (vbng #485: the circuit's `resilience-groups`, the candidates per circuit, the session's group chosen at admission and carried by the record and the entity; TestCircuitResilienceGroupsVerifier, TestPlaceChoosesTheGroupWhoseActiveHasTheFewestSessions, TestACircuitInOneGroupBehavesAsBefore; tests/43-load-balancing "Subscribers Are Split Between The Groups By The Rule") |
| LB-5 | When logical ports are associated to an SGRP, subsequent session setups associate to those ports within the SGRP, otherwise the UP rejects the setup; several logical ports under one SGRP are for a bulk CP-driven switchover (SHOULD) | TR-459 6.7.6 Table 49 rules; R-140 | done | the group's `logical-port` leaf-list per member and `verifyActiveMembers`; the driver installs a session on a member only where its circuit is on the group's ports (ADR 0029 amendment, `reachesLocked`); option 1 keeps the rule |
| LB-6 | The logical port identifies the port on which Ethernet traffic is received and carries no S-Tag or C-Tag; a VLAN is not a logical port, so a group per VLAN or per set of subscribers on one port is LB-4's case | TR-459 6.9.2 | done | a circuit's handover is a parent port plus a tag stack (ADR 0028); `DataplanePort.name` is the logical port (rule 5) |
| LB-7 | A DBNG-CP with an integrated User Plane Selection Function MUST select the DBNG-UP that is to serve a newly connecting subscriber | TR-459 R-71 | done | the Place stage (vbng #485, `FrameContext.Place`, internal/cp/pipeline/place.go), called by the ipoe and pppoe frontends at every trigger before the first reply: the session's group, and so its serving UP, is chosen at admission; TestPlaceChoosesTheGroupWhoseActiveHasTheFewestSessions, TestDhcpv4OnAPortInTwoGroupsFollowsThePlacedGroup, TestDiscoveryOnAPortInTwoGroupsFollowsThePlacedGroup; tests/43-load-balancing "Subscribers Are Split Between The Groups By The Rule" |
| LB-8 | The selection MUST be by policy, which may take into account AAA policy, the UPs' current load, UPs that are unavailable (maintenance), UPs the subscriber cannot reach, network performance, and the placement of other subscribers with common attributes such as the IP subnet | TR-459 R-74 | done | the session's rule (ADR 0065 point 3, vbng #485, `chooseGroup`): the record first, then the candidate whose active member forwards the fewest sessions, weighted by `max-sessions` when every candidate's active advertises it, a candidate whose active is not associated or reports a logical port down passed over, ties by group name; the subnet criterion is the group's pool (LB-15); AAA has no say (ADR 0065 point 8); TestPlaceChoosesTheGroupWhoseActiveHasTheFewestSessions, TestPlaceWeighsByMaxSessionsWhenEveryActiveAdvertisesIt, TestPlacePassesOverAGroupWhoseActiveCannotServe, TestPlaceFollowsTheRecordBeforeTheRule. The policy that chooses a group's active member is LB-24's |
| LB-9 | The DBNG-CP MUST identify required changes in the serving DBNG-UP for an established subscriber | TR-459 R-72 | done | a change of serving UP is a group switchover (4.4.5): the fault triggers (ADR 0038 point 9, ADR 0046 point 2; TestPromoteOnMemberLoss) and the operator's `rebalance` action (ADR 0065 point 7, vbng #486, `Balancer.Rebalance`): the balanced groups recomputed in name order, the changes one generation of cp:access naming each move; TestRebalanceMovesTheBalancedGroupsInOneGeneration; tests/43 "The Active Member Of One Group Stopped Dead Promotes That Group Only", "A Rebalance After The Member Returns Moves One Group Back", "With A Member Away The Third Member Takes A Group At The Rebalance" |
| LB-10 | A DBNG-CP with an integrated User Plane Selection Function MUST communicate with a Traffic Steering Function and signal it the target DBNG-UP | TR-459 R-70, R-73; 4.2.1; 4.2.4.1 | deferred | TR-459 4.2.1: "has not been specified in this document"; the SSS is FFS; option 7 names the reopening condition |
| LB-11 | Active/Active load balancing of one session (a session active on two UPs at once, or one group with a per-session active) is FFS and MUST NOT be built as a conformant behaviour | TR-459 4.4 note 1 | n/a | not built; option 1 rejects the per-session active inside a group |
| LB-12 | With one control entity the PADO delay mechanism is not necessary: the CPE is served by the only DBNG-UP the CP programs. No PADO or DHCP offer delay knob is a load balancing mechanism here | TR-459 4.4; rfc2516 5.2 (PP-8: no PADO when the AC cannot serve) | n/a | the parity plan's "PADO delay and DHCP offer delay remain as knobs for mixed-vendor segments" is withdrawn by this note; option 7's reopening condition (a segment shared with another vendor's BNG) |
| LB-13 | By default a backup UP installs full state and reserves every resource; partial state (oversubscription) is allowed per SGRP only when the UP advertised the capability; a UP that runs out of resources on activation notifies the CP. Placement does not change the failover capacity arithmetic: under full state every member must be able to hold every session of its groups | TR-459 4.4.1, 4.4.10, 4.4.10.1 | deferred | partial state is a UP capability no UP of ours advertises (ADR 0021: honoured when advertised); the placement policy counts active sessions, not backup ones, and the ADR records that a member's `max-sessions` bounds the whole of its groups, not its active share |
| LB-14 | SGRPs assign prefixes to a UP without resilience; the CP can pull a prefix back when no session terminated on that UP uses it | TR-459 4.4.11; R-17 | deferred | a pool is bound to a group and the group's active advertises it (ADR 0038 point 4, RT-1, RT-18); under the group model a prefix follows its group's active and nothing is pulled back dynamically; a session's address is its group's pool's even when the group was chosen at admission; SRG-20 and RT-17 restated by this note, reopened by a pool that must serve several groups (option 7) |
| LB-15 | Contiguous subnets per UP, to avoid fragmentation of the routing table | TR-459.2 3.3.3; TR-459 R-74 (the placement of subscribers sharing an IP subnet) | done | a session's address comes from a pool of its own group: the profile names one pool per group per kind (the pool leaf-lists of vbng #485), the Address stage allocates from the one bound to the session's group (`pipeline.PickPool`), `verifyBindings` holds a pool for every candidate group of every circuit of the profile, and a pool of another group named by AAA refuses the admission; TestTheAllocatorTakesThePoolOfTheSessionsGroup, TestProfilePoolsCoverEveryCandidateGroup, TestPoolsFollowTheSessionsGroup; tests/43-load-balancing "Each Session's Address Is Its Group's Pool's" |
| LB-16 | Prefixes are advertised so that traffic for the group's subscribers reaches the active DBNG-UP | TR-459 R-135 | done | SrgPrefix on every member with the active and backup policy (RT-1 to RT-5, tests/03, tests/13-routing-policy); a group whose active moves by policy moves its prefixes by the path that exists |
| LB-17 | On the loss of a DBNG-UP the CP retains the resilient SGRPs, their prefixes and session contexts and switches the active ones over; a group's loss handling is per group | TR-459 R-174; 4.4.5 triggers 2 and 9 | done | ADR 0046 points 1 and 2, tests/20-restart-survival; a port with several groups loses and promotes group by group, with the Promoter unchanged |
| LB-18 | The resilient session is established on the active member after authentication, then on each backup, each request carrying the SGRP id; the group is therefore chosen before step 11, and the reply to the subscriber leaves from that group's active member | TR-459 4.5.47.1 steps 11 to 14; 4.4.3 | done | each request carries the SGRP id (`srg_id` on the session entities, contract v0.14, vbng #484) and the reply names its group (`CpFrame.srg_id`, sourced from that group's virtual MAC by the UP's `injectSourceMAC`); the Place stage chooses the group before the first reply and the core sends every reply through that group's active member (vbng #485), the PPPoE AC-Cookie carrying the group from the PADO to the PADR; TestTheReplyLeavesFromTheGroupsActiveAndTheOtherPuntIsDropped, TestDiscoveryOnAPortInTwoGroupsFollowsThePlacedGroup, TestDhcpv4OnAPortInTwoGroupsFollowsThePlacedGroup |
| LB-19 | An operator-directed trigger through the CP's management interface MAY move the active state of an SGRP to another UP | TR-459 4.4.5 trigger 1 | done | `active-member` written over gNMI or NETCONF is the switchover (tests/03); option 4 adds the rebalance action as a set of them |
| LB-20 | The CP-managed switchover activates the backup member first, then sets the previous active to backup; the steps may overlap when speed is preferred | TR-459 4.5.47.2 | done | SRG-16; every move this note proposes is this switchover |
| LB-21 | Session forwarding state MUST be able to exist on all relevant DBNG-UPs simultaneously; a backup fully implements the session | TR-459 R-132, 4.4.1 | done | hot standby by projection (ADR 0021, ADR 0029); placement never installs a session on fewer members than its group has |
| LB-22 | The CP needs the logical port resilience groups configured in advance to know where backup state goes; configuration is the mechanism, automatic reporting FFS | TR-459 4.4.9 | done | resilience groups and their members are configuration (osvbng-access); the Place stage chooses among configured groups and never invents one (rule 8a) |
| LB-23 | A placement decision names resilience groups and logical UPs, never a node-local handle; the decision is journaled with the session and survives CP failover | rule 5; ADR 0031 | done | the Place stage writes the group's name to the admission record and to `SessionContext.resilience_group` and nothing else (vbng #485); the entities carry the Srg id (vbng #484: bng_pppoe keys its gate by that name, adopted by name after an agent restart, TestPppoeGateIsCalledOnlyWhenAPortChanges); a core restored over the same journal resolves a session to its recorded group, TestPlaceFollowsTheRecordBeforeTheRule; a session reaches the members of the group it names, TestASessionReachesTheMembersOfItsGroup |
| LB-24 | No policy is invented inline: the policy set, its default and its inputs are decided by Brandon in ADR 0065 and configured by leaf; a group under the default behaves exactly as today | rule 8a; ADR 0021 | done | the group's `placement` leaf (ADR 0065 point 6 as amended 2026-11-26, vbng #486): `PINNED` the default, under which nothing changed (`verifyActiveMembers` still requires the operator's active member); `BALANCED` the Balancer's rule, every input and tie decided by Brandon in the ADR and its amendment; TestBalancedRuleWeightsAndTies, TestBalancedWriterActsOnlyOnAGroupWithoutAnActiveMember, TestPlacementVerifier; tests/43 "The CP Wrote Each Group's Active Member On Opposite Members", "The Operator's Own Active Member Stands On A Balanced Group"; tests/20 on a balanced group |
| LB-25 | Every member of the port with an active group punts the subscriber's first frame; the CP answers from the chosen group's active member only and drops the other punts of that frame with a counter; the per-key serialization makes the second punt join the first attempt | ADR 0031 (one writer per key); design/cp-admission-pipeline.md stage 2 ("later frames for the same key join the existing attempt") | done | the driver's punt gate is "a port punts unless every group of the port is backup here" (`allGroupsBackupOnPort`, vbng #484; TestBackupGroupPuntsAreDropped, TestTwoGroupsOnOnePort); the CP (vbng #485) answers through the chosen group's active member only and drops a placed subscriber's frame that another member punted, counted `punts-dropped-not-the-groups-active`; a first frame's placement is pending from its first copy to arrive, so the active member's copy lands in the same group and is the one answered (design/access-handover-and-srg.md "The CP side"); TestTheReplyLeavesFromTheGroupsActiveAndTheOtherPuntIsDropped, TestABurstOfFirstFramesIsSplitBetweenTheGroups; tests/43-load-balancing "The Other Member's Punts Were Dropped And Never Answered" |

## Options the spec leaves open, and the choice

Each with the recommendation; Brandon decides through the question
tool before ADR 0065 is written.

1. **The unit of placement.** (a) The group stays every circuit of a
   port, and the ADR adds only the policy that chooses a group's
   active member: cheap, LB-4 stays unmet, and a port's subscribers
   are one UP's. (b) Group membership moves from the port to the
   circuit: a group's member names its logical ports as today and the
   circuits of one port may belong to different groups (a circuit
   gains a `resilience-group` leaf; a port in two groups is allowed
   when their circuit sets are disjoint), so an operator splits the
   S-VLANs of a handoff across groups whose actives the CP spreads.
   LB-4 is met at the circuit, every session of a circuit still has
   one group, the session entity needs no group field (the UP derives
   the local MAC from the circuit's group as today), and the dataplane
   change is one: bng_pppoe's backup gate is keyed by the port and
   must become per circuit (the session's `encap_sw_if_index`), since
   two groups on one port now differ in state on one member; bng_srg
   already maps a circuit to one group and refcounts the virtual MAC
   per hardware port across groups. (c) A circuit may belong to
   several groups and the session's group is chosen at admission by
   policy (the Place stage proper): LB-4 at the session, needed only
   when one circuit (an N:1 S-VLAN) carries more subscribers than one
   UP should take; costs a group field on the session entities
   (additive), the driver's local MAC and announce per session's group
   instead of per circuit's, bng_srg's responder keyed by (circuit,
   gateway address), bng_pppoe's gate per group, and the IPAM check
   moving from the circuit's group to the session's. (d) A per-session
   active inside one group: TR-459 4.4 note 1's FFS; a second HA path
   (rule 10). The note recommended (b) now with (c) designed as the
   step the seam admits; Brandon chose **(c) now** (2026-11-25,
   through the question tool): a circuit may belong to several groups
   (a `resilience-groups` leaf-list on the circuit; absent, every
   group whose ports carry the circuit's port, which is today's
   behaviour for a port with one group; one name pins; several name
   the candidate set; a name whose group does not span the circuit's
   port is refused at commit), the Place stage chooses the session's
   group among the candidates, the session entities carry `srg_id`,
   and the dataplane gates key by the session's group. (d) rejected,
   (a) leaves the small-ISP shape with an idle box, (b) is (c) with
   one candidate and is not a separate step.

2. **Where the group is chosen and how the duplicate punt is
   handled.** The group must be fixed before the first reply: the
   PADO carries the group's virtual MAC as the AC's address (PP-2),
   the OFFER the group's gateway. So the Place stage runs at the
   trigger, after Identify and before Authenticate, for every
   frontend alike (the parity plan's position; R-74's AAA criterion
   cannot apply before authentication for PPPoE and is left to a
   reopening condition). The candidates are the circuit's groups whose
   active member is associated with its ports in the group up; none
   refuses the admission with the reason named. The rule (Brandon,
   2026-11-25): a subscriber key with a bound lease or a session
   context on record is placed in that record's group, so a returning
   DHCP client keeps its address and its gateway (rfc2131 INIT-REBOOT
   and RENEWING, DH4-29); otherwise the candidate whose active member
   is active for the fewest sessions, weighted by `max-sessions` when
   every candidate's active advertises it and equally otherwise, ties
   by group name. One rule and no leaf: the circuit's leaf-list is the
   pin. A hash of the subscriber key (deterministic, blind to load and
   to a member away) and a per-circuit policy leaf were the
   alternatives, rejected. The frame reaches the CP from
   every member of the port with a group active on it; the per-key
   serialization lands the second punt on the first attempt, and the
   attempt replies through its group's active member only: a frame
   punted by another member is dropped with a counter
   (`punts-dropped-not-the-group's-active`), never answered. Today's
   driver gate (a port whose group is backup punts nothing) stays for
   a port with one group and becomes "punt unless every group of the
   port is backup here" under (b). Choice: as stated.

3. **The policy that chooses a group's active member.** The group
   gains a `placement` leaf. (a) `pinned`: `active-member` is the
   operator's, as today, the default. (b) `balanced`: the CP writes
   `active-member` itself, as the Promoter already does (a
   configuration generation under principal `cp:access`, journaled,
   visible in the tree), choosing the associated member whose ports in
   the group are up and that is active for the fewest sessions,
   weighted by the member's advertised `max-sessions` when every
   member of the group advertises one and equally otherwise; ties by
   member name. It runs when a `balanced` group is created, when a
   member joins or leaves it, when the operator asks for a rebalance
   (option 4), and never on its own at steady state. (c) A hash of
   the group name across the members: deterministic and blind to
   load; rejected. (d) A `weight` leaf per user plane: machinery for a
   heterogeneous pair nobody runs; the capability is the weight until
   an operator has boxes the capability misdescribes. Choice: **(a)
   and (b), default (a).** The promotion rules (ADR 0038 point 9, ADR
   0046 point 2) are untouched under both: a fault moves the group,
   policy or not, and nothing reverts when the member returns.

4. **What moves, and when.** A session never moves alone: it moves
   with its group, by the switchover that exists (LB-20), on a fault
   or on an operator's request. (a) The CP rebalances automatically
   when the imbalance crosses a threshold: a switchover is hitless for
   its sessions (tests/03, tests/10) but costs a route convergence and
   an announce on every move, and an estate that re-shuffles itself
   is one an operator cannot reason about. (b) An operator action
   `rebalance` on the resilience-groups container: the CP recomputes
   the `balanced` groups' active members by option 3's rule and
   commits the changes, each a switchover, in one generation with the
   groups listed in the message; a `balanced` group whose member
   returned from a fault is moved back only by this action. Choice:
   **(b).** A member added to a group under (b) takes its share at
   the next rebalance, not at its join (its join is a backup joining;
   the operator decides when it carries traffic).

5. **The pool and the session's group.** A pool is bound to one group
   (ADR 0038 point 4) and a subscriber profile names one pool per
   kind, so a circuit in groups A and B needs a pool of each kind per
   group. (a) The profile's `ipv4-pool`, `ipv6-pool`, `pd-pool` and
   `slaac-pool` become leaf-lists in a module revision; the Address
   stage allocates from the named pool bound to the session's group;
   the verifier refuses a profile that leaves a candidate group of any
   of its circuits without a pool of a kind the profile names; a
   one-entry list is today's case. (b) The group names its pools and
   the profile's are ignored under a group: two places naming pools.
   (c) A pool bound to several groups: two owners of one prefix,
   against ADR 0038 point 4 and TR-459.2 3.3.3. Choice: **(a)**
   (Brandon, 2026-11-25). RADIUS's Framed-Pool naming a pool of
   another group is refused by name as an unknown pool is (RAD-62);
   the group's gateway addresses and virtual MAC are the group's, as
   today.

6. **The CP shards (the parity plan's layer 3).** Every deployment
   runs one shard (`-shard shard-0`); the shard is a Lease, a journal
   and a pipeline (ADR 0011, ADR 0055), and nothing has measured a
   pipeline near its limit (tests/19-reconnect-storm is the gauge).
   Choice: **deferred**, reopened by a measured admission rate one
   leader cannot hold, with the seam already in place (the shard id on
   every record and Lease).

7. **The rest of the proposal, each deferred with its reopening
   condition** (the ADR 0062 point 17 shape): the SSS interface
   (R-70, R-73; reopened when the BBF publishes the SSS specification
   or a customer runs a steering function); a PADO or DHCP offer
   delay (reopened by a segment shared with another vendor's BNG,
   where it is that BNG's mechanism and not ours); dynamic prefix
   pull-back, LB-14 (a session's address is its group's and the
   prefix follows the group's active; reopened by a pool that must
   serve several groups); partial state, LB-13 (reopened by a UP that
   advertises it); AAA-chosen placement, R-74's first criterion
   (reopened by an operator whose AAA must name the group; IPoE only,
   since the PADO fixes a PPPoE session's group before
   authentication); weighted or least-outstanding RADIUS
   server selection and rfc5997 beyond today's ordered failover with
   dead time and Status-Server (RAD-8, RAD-9, RAD-63; reopened by an
   operator whose servers it starves), and DHCP relay server
   selection, which ADR 0039 point 5 settled as every request to every
   server; LNS pool balancing, WP10. Choice: as stated.

8. **The exit suite and the parity plan's rows.** v0's 45 and 50 are
   HA over a pseudowire headend and over EVPN, transport suites that
   belong to WP11 and prove nothing about placement. Choice: a new
   suite on tests/03's topology (two members, one access bridge, the
   FRR core) with one N:1 circuit in two `balanced` groups, one
   active on each member, bngblaster's sessions split between the
   groups by the rule; the WP7 row's exit becomes that suite and the
   ported suites table is untouched.

## v0 behavior and audited defects

osvbng v0 has no subscriber load balancing. pkg/config/ha.go's
`SRGConfig` elects the active between the two peers by `priority` (1
to 255) with `preempt` and a `track_priority_decrement` on interface
state, per group, over the peers' own HA channel; a group is a set of
interfaces and the subscriber groups on them; the standby restored
sessions from a database (ADR 0021's context). Defects this work must
not reproduce, each already recorded elsewhere and restated here for
the ledger: (1) the peers elect the active between themselves (the CP
is the arbiter, design/cp-component-architecture.md; ADR 0046
rejected a UP-side quorum); (2) the group is an interface set, so a
port's sessions are one group's, which is LB-4 unmet in v0 too; (3) no
session carried its group as a fact of its own, so every resilience
action was per interface (4.4.3). v0's 45-ha-pwhe-ipoe and
50-ha-evpn-pwhe prove switchover over a tunnel transport and are
WP11's.

## Oracles and real equipment

- bngblaster 0.9.30 on tests/03's host bridge: a DHCPv4 DISCOVER or
  a PADI is a broadcast and reaches both members; today the backup's
  driver gate drops its punt (`TestBackupGroupPuntsAreDropped`) and
  under option 1 (b) both members punt a frame of a port with an
  active group on each, which is the duplicate option 2 handles.
  bngblaster's sessions learn the gateway MAC from the OFFER or PADO
  and keep it, so a session answered by the wrong group's member would
  show as `sessions-flapped` or as violated flows after the move;
  `vlan-mode N:1` with an S-VLAN per circuit splits one blaster's
  sessions across the two circuits of the suite. The report's
  `sessions-flapped` and `violated-flows-*` are the no-renegotiation
  and outage assertions, as in tests/03.
- The FRR core (tests/lib/frr-core.sh): each group's pool prefix is
  advertised by its active member with the group's policy, so a core
  with two groups on opposite members has one best path per prefix and
  a rebalance moves one prefix at a time; `show bgp` on the core is
  the assertion that the downstream followed each move.
- VPP (osvbng-vpp 1a39cac): a hardware port carries several secondary
  MACs, refcounted by bng_srg per (port, MAC), so two groups' virtual
  MACs on one port is a case the plugin already allows; bng_pppoe's
  gate is per port and is the one plugin change option 1 (b) names.
- Vendor behaviour in the corpus: RtBrick's and 5x9's PADO and DHCP
  offer delay is the multi-BNG mechanism TR-459 4.4 says a DBNG does
  not need; 5x9's "session affinity to a vBF instance" is a
  per-session placement of the kind option 1 (c) describes, named
  here as prior art for the reopening and not as a specification.

## No-lock-in and resilience answers

- A second access protocol (L2TP's LNS side, a future one) touches
  no core file: the Place stage is called by every frontend at its
  trigger as Identify is, and returns the group; the frontend learns
  nothing of the policy.
- A second transport: a circuit's group is a fact of the circuit, not
  of its handover; a VXLAN or pseudowire circuit joins a group as a
  VLAN one does.
- A non-VPP UP: the group field on the session entities is an
  additive contract field any UP implements (the group it names is
  an Srg the UP already holds); the gates keyed by the session's
  group are plugin matters behind the driver boundary.
- No hardcoded policy: the placement policy is a leaf with `pinned`
  the default (today's behaviour), the rebalance is an operator
  action, and every weight comes from an advertised capability or a
  recorded tie rule.
- The fifth question (rule 10): a `balanced` group is a group; its
  switchover, promotion, R-174 handling and hot standby are the ones
  tests/03, 10 and 20 prove, and placement adds no HA path. What the
  component projects: nothing new (the Srg per member with its
  requested state, as today). What changes on SGRP state change:
  nothing new. What survives CP failover: `active-member` written by
  the CP is configuration in the journal like the Promoter's, and the
  session's group is in its context record; a follower that takes
  over (ADR 0055) finds both.

## Exit

- ADR 0065 accepted and pinned; design/v0-parity-plan.md's load
  balancing section rewritten to the decision and the WP7 row's exit
  renamed; SRG-20 and RT-17 restated to LB-14.
- The implementation issues the ADR names, each in the development
  cycle (ADR 0063): the plugins (bng_srg's responder and bng_pppoe's
  gate by the session's group, `srg_id` on the session entities); the
  CP (the circuit's `resilience-groups`, the Place stage and its rule,
  the duplicate punt, the profile's pool leaf-lists, the driver's
  local MAC per session); the `placement` leaf, the `balanced` rule,
  the `rebalance` action and the suite.
- tests/43-load-balancing on tests/03's topology: one N:1 circuit in
  two `balanced` groups, the CP's actives on opposite members
  (`active-member` written by `cp:access`, one per group),
  bngblaster's sessions split between the groups by the rule (each
  with its group's gateway and virtual MAC, an address from its
  group's pool) and every session installed on both members; a
  released subscriber returning inside its lease placed in its
  record's group; a CP-managed switchover of one group both ways
  hitless for its sessions and invisible to the other group's
  (sessions-flapped 0, violated flows 0, the other group's prefix
  path unchanged on the core); the active member of one group stopped
  dead promotes that group only (R-174); `rebalance` after the member
  returns moves one group back with no session renegotiated; a third
  member added takes a group at the next `rebalance`; the duplicate
  punt counter moving and no reply from the non-chosen member.
- Unit tests: the Place stage with one and several candidates, the
  record-first rule, the weights and ties of both rules, the rebalance
  generation, the per-group gate in the driver's fake plugin, the
  duplicate punt dropped, `verifyBindings` by
  group.
