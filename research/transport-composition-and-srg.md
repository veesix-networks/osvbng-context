# Research note: transport composition and the resilient Srg (contract v0.2)

Written before implementation, per ADR 0024. Phase 1 step 2.

- Issue: to be opened from the feature template when the note is
  reviewed (osvbng, "Phase 1 step 2")
- Phase 1 step or work package: 2
- Feeds ADRs: ADR 0021 (resilience on every feature; this note
  realizes its "Srg gains the spec's information at contract v0.2"
  bullet), ADR 0026 (fault window as a switchover trigger); a new ADR
  for the handover model and the Srg wire shape is written with the
  design doc

## Question

Step 2 must let a circuit's handover be described as a parent plus
an encapsulation stack (a port, later a pseudowire headend or a
VXLAN terminator, carrying zero, one or two tags with TPIDs), and
must give the Srg entity the resilience information TR-459 4.4.10
lists so that two UPs can hold one subscriber group with one of them
active, and a CP-managed switchover moves forwarding between them
without the subscriber noticing. Without the first, every later
transport (VXLAN, pseudowire, SR-MPLS, tags inside any of them)
reopens the contract and the YANG (rule 9, question 2); v0's model
could not say "tags inside a VXLAN" at all. Without the second,
sessions arriving at step 3 have no group to be tagged with, which
is the bolt-on ADR 0021 forbids. The step's exit (phase1-ipoe-plan):
the three handover shapes forward statically on the active UP, a
CP-managed switchover moves forwarding to the other UP, suite 24 VRF
isolation.

## Sources read

- TR-459 Issue 2 (`research/specs/tr-459.md`): 2.3 definition of
  Logical Port; 4.4 and 4.4.1 to 4.4.11 (active and backup state,
  subscriber groups, mapping to UPs, switchover triggers, virtual
  MAC, UP independent actions, SGRP and logical port relationship,
  logical port resilience groups, resilience information attributed
  to the SGRP, partial state, prefixes); 4.5.47 to 4.5.47.4
  (resilient session establishment, CP-managed switchover, track
  logical port establishment, independent UP switchover); 6.2.2 ARP
  and NS rules; 6.7.5.2 logical port report; 6.7.6, 6.7.6.1, 6.7.6.2
  BBF SGRP create, modify, delete; 6.7.7 UP subscriber prefix and
  prefix tags; 6.9.2 Logical Port IE; requirements R-17, R-19, R-33,
  R-35, R-41, R-94, R-117, R-119, R-129 to R-131, R-138 to R-140.
- `design/up-contract.md` (modeling rules 1 to 8, "port names are the
  HA-portable identity", open items), `design/cp-component-
  architecture.md` (UP redundancy and the arbiter), ADR 0021, ADR
  0026, `design/phase1-ipoe-plan.md` (contract v0.2 section).
- Current contract: `api/proto/osvbng/up/v1/attachment.proto`
  (transport oneof: vlan, vxlan, pseudowire, sr_mpls),
  `srg.proto` (Srg with state, virtual_mac, ac_ids, gateways,
  prefixes; SrgAnnounce), `cpri.proto` (CircuitRef arrival oneof),
  `capability.proto` (transports, srg_virtual_mac).
- osvbng-vpp `plugins/osvbng_srg` API and source (what the existing
  plugin does and does not do).
- rfc5227 (`research/specs/rfc/rfc5227.txt`, added 2026-10-19 for ADR
  0037): 1.1 (the ARP Probe and ARP Announcement), 2.3 (announcing),
  2.4 (ongoing conflict detection: what a host MUST do with a frame
  that claims its address from another MAC), section 3 (why a
  Request, not a Reply); rfc826 (`rfc826.txt`) packet reception.
- rfc792 (`research/specs/rfc/rfc792.txt`, added 2026-10-23 for #182):
  the Echo or Echo Reply message (type 8 the request, 0 the reply,
  the reply formed by reversing the addresses), the only ICMP a
  gateway answers for a subscriber; TR-459 R-109 names it beside ARP.
- v0 survey at osvbng bbcf9e00 (section "v0 behavior").
- Not read: IEEE 802.1Q and 802.1ad text; TR-459 R-138 and R-139
  name them and the driver programs VPP sub-interface flags, which
  the step 0 lab already proved for dot1q and qinq.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| TRS-1 | A logical port is an opaque name for an entity Ethernet traffic is received on; it does not contain S-tag or C-tag values, which are signaled explicitly | TR-459 2.3, 6.9.2 | done | TestComposedHandoverShapes; the access YANG tags under the circuit, never on the port |
| TRS-2 | VID values 1 to 4093 on a logical port per 802.1Q MUST be filterable; stacked VLANs per 802.1ad likewise | TR-459 R-138, R-139 | done | TestComposedHandoverRefusals (vid range), TestApplyQinqCircuitProgramsSubifAndPunts, TestSubifSpecShapes |
| TRS-3 | The handover is a parent plus an encapsulation stack of zero, one or two tags with TPIDs; the arrival context mirrors it; an untagged circuit rides its parent | ADR 0021, up-contract.md open items, phase1 plan | done | TestComposedHandoverShapes, TestUntaggedCircuitRidesTheParent, TestLegacyVlanConvertsToTheSameHandover |
| TRS-4 | A second parent kind (pseudowire headend, VXLAN terminator) and a tag stack inside it are expressible without a contract or YANG change beyond the parent's own entity (rule 9, question 2) | rule 9 | open | - |
| TRS-5 | A UP advertises the transports and parent kinds it implements and the CP refuses what cannot be placed | up-contract.md rule 5, capability.proto | open | - |
| SRG-1 | The SCi MUST program subscriber groups: create, update, delete | TR-459 R-19 | done | TestSrgApplyStateAndVirtualMac, TestSrgMacOrPortChangeRecreates, TestPlacementPerLogicalUp |
| SRG-2 | Sessions are tagged with their SGRP at establishment; every resilience action is at the group, never the session; a different SGRP per session within a logical port MUST be possible | TR-459 4.4.3, R-94 | open | - |
| SRG-3 | One virtual MAC per SGRP, allocated by the CP, the same for every session in the group on whichever UP is active; it MUST be the source of gateway ARP and NA replies | TR-459 4.4.6, 6.2.2 | done | TestSrgApplyStateAndVirtualMac (secondary MAC on the members); the bng_srg-arp node in osvbng-vpp sources the reply; tests/03-srg-switchover (one virtual MAC answers on whichever member is active) |
| SRG-4 | The SGRP carries its requested state: Active, Backup or Track Logical Port | TR-459 4.4.10, 6.7.6 | done | TestSrgApplyStateAndVirtualMac, TestRenderPlacesCircuitsAndGroupsPerUP |
| SRG-5 | The SGRP carries its associated logical port(s); exactly one and mandatory when the state is Track Logical Port; sessions must then establish on those ports or be rejected | TR-459 4.4.10, 6.7.6 | done | TestSrgMembershipFollowsCircuits, TestSrgRefusals |
| SRG-6 | The SGRP carries its backup strategy, full or partial; partial only when the UP advertised the capability, else the UP rejects the group with an error | TR-459 4.4.10, 4.4.10.1, 6.7.6 | done | TestSrgRefusals (partial refused by a UP without the capability) |
| SRG-7 | The SGRP carries its prefixes with, per prefix, the network instance, whether to advertise when backup, and the routing policy references for active and for backup | TR-459 4.4.10, 6.7.7 | done | TestPoolPrefixesProjectToEveryMember (vbng #179: SrgPrefix with vrf_id, advertise_when_backup, active_policy and backup_policy projected from the pool bound to the group, ADR 0038 point 4) |
| SRG-8 | The UP holds the actions for active and for backup irrespective of its current state | TR-459 4.4.7, 4.4.10 | done | TestSrgApplyStateAndVirtualMac (backup then active on the same entity) |
| SRG-9 | Gateway ARP and NA on a circuit in an SGRP are answered only when the group is active, with the virtual MAC, and dropped when backup | TR-459 6.2.2 | done | bng_srg-arp node in osvbng-vpp (replies from the virtual MAC when active, drops when backup); tests/03-srg-switchover "Subscribers Come Online Through up1" and "Traffic Crosses up2 While It Is Active" (the subscriber keeps its gateway MAC across the move) |
| SRG-10 | A backup UP fully implements session state (forwarding, scheduling, accounting) unless partial state was allowed; it MUST NOT generate offloaded control packets | TR-459 4.4.1, R-108 | done | TestBackupGroupPuntsAreDropped; tests/03-srg-switchover "Backup Member Punts Nothing" and "Sessions Are Installed On The Backup Member" |
| SRG-11 | Modify changes only the state and the flags; a change of virtual MAC, id or logical port is a delete followed by a create on every member | TR-459 6.7.6.1, 6.7.6.2 | done | TestSrgMacOrPortChangeRecreates, TestImpactClasses |
| SRG-12 | On delete the CP SHOULD terminate the group's sessions first when the group is active; a UP that still holds sessions or prefixes for a deleted group deletes them locally and reports not-ready until done | TR-459 6.7.6.2 | open | - |
| SRG-13 | The UP MUST signal SGRP operational and error conditions to the CP | TR-459 R-33, R-119 | done | TestSrgStatusesReachTheCp, TestSrgOperationalFromStatusReport |
| SRG-14 | The UP MUST report logical port status as soon as it changes, throttled only; the CP derives the desired resilience state from it | TR-459 R-35, R-117, 6.7.5.2 | done | TestPortStatusesReachTheCp (PortStatus on every report and at once on the port callback), TestWatchLinksMapsHostInterfacesToPorts (the kernel carrier of a host port), TestPromoteOnPortDown (the CP's decision from it, vbng #193); observed: tests/03 "Active Member Holds Its Group Backup When Its Port Fails And Needs No CP" (the port down in the CP's status line within the wait) |
| SRG-15 | Logical port resilience groups are CP configuration known before the first session, so the CP knows where backup state goes | TR-459 4.4.9, ADR 0021 | done | TestRenderPlacesCircuitsAndGroupsPerUP, TestVerifiersRefuse |
| SRG-16 | CP-managed switchover: activate the backup member, then set the previous active to backup; the two steps MAY overlap when speed is preferred over loss | TR-459 4.5.47.2 | done | TestSwitchoverOrder, TestPlacementShadowsSharedEntities, TestSrgActivationAnnouncesSessions; tests/03-srg-switchover "Switchover To up2 Activates The New Member First" and "Switchover Back To up1" |
| SRG-17 | Forwarding state for a resilient group is installed on every member before failover (hot standby); the lab proves a CP-managed switchover is hitless for the sessions a step brought online | TR-459 R-128, R-132, ADR 0021 | done | TestPlacementPerLogicalUp (every member gets the sessions); tests/03-srg-switchover "Sessions Are Installed On The Backup Member", "Traffic Crosses up2 While It Is Active", "No Session Flapped And Every Flow Is Verified" (sessions-flapped 0, violated flows 0 across both moves) |
| SRG-18 | A long connectivity fault detected by the CP is a switchover trigger | TR-459 4.4.5 trigger 9, ADR 0026 | done | internal/cp TestUpLostOnStateLossAndFault; internal/cp/access TestPromoteOnStateLossRegardlessOfLeaf (vbng #272, ADR 0046 point 2) |
| SRG-19 | Independent UP switchover on logical port state with Track Logical Port, and the prefix advertisement that follows it | TR-459 4.4.7, 4.5.47.4 | done | TestTrackedGroupFollowsItsPortLink, TestTrackingRequestsEveryMember (vbng #193, ADR 0038 point 9, research/routing.md RT-7 to RT-10: tracking on the port's kernel carrier at the driver edge, decided where the link event lands); observed: tests/03 "Under Track Logical Port The Members Swap On Their Ports Alone" (the bridge ports swapped in both orders, the members swap with no CP action) |
| SRG-20 | SGRPs assign prefixes to a UP without resilience, pulled back when unused | TR-459 4.4.11, R-17 | deferred | Assignment by configuration at step 8 (a pool bound to a group, ADR 0038 point 4; research/routing.md RT-1, RT-18); dynamic pull-back deferred by ADR 0065 point 8 (research/load-balancing.md LB-14: a session's address is its group's and the prefix follows the group's active; reopened by a pool that must serve several groups) |
| SRG-21 | Multiple logical ports in one SGRP for CP-driven bulk switchover | TR-459 R-140 (SHOULD) | open | - |
| SRG-22 | The activation announce is an ARP Announcement of an address the BNG owns: an ARP Request, broadcast, sender hardware address the virtual MAC, sender and target protocol address the gateway address, target hardware address zero; a frame whose sender IP is the subscriber's own with another MAC is a conflicting ARP packet the subscriber MUST act on, so the announce never carries it; one announcement per encapsulation per gateway, paced at one vlib frame per tick per group, never from a backup; the responder never answers the group's own announcement (ADR 0037) | rfc5227 1.1, 2.4, section 3; rfc826 packet reception; TR-459 4.5.47.2, 6.2.2 | done | TestAnnounceEntriesAreGatewaysPerEncapsulation, TestSrgActivationAnnouncesSessions; bng_srg's announce process and responder branch in osvbng-vpp; tests/03-srg-switchover "Switchover To up2 Announces The Sessions At Once" and "Switchover Back To up1 Announces The Sessions At Once" (three frames on the access bridge within 90 ms of the group reading active, the upstream counted on the new member within 80 ms, both directions) |
| SRG-23 | The DBNG-UP MUST reply to ARP and ICMP destined for the IPv4 gateway address, and a backup UP generates no offloaded control packets: an ICMP echo request (rfc792 type 8) for the group's gateway is answered by the active member alone; a backup member, whose port no longer carries the virtual MAC, refuses the flooded request at ethernet-input, so no reply sourced from the virtual MAC leaves a backup's port when the access network floods for the MAC (ADR 0037 point 8: no gate needed, the one written was withdrawn as unreachable) | TR-459 R-108, R-109, 4.4.6, 6.2.2; rfc792 Echo or Echo Reply Message | done | tests/03-srg-switchover "The Gateway Answers A Ping From The Active Member Only", "The Gateway Answers A Ping From up2 Only" and "The Gateway Answers A Ping From up1 Only Again" (the bridge forgetting the virtual MAC under the pings, one reply per request at every session, the backup's ethernet-input "l3 mac mismatch" count moving); tests/10-pppoe-switchover the same over PPPoE; tests/09's gateway pings on a one-member group |
| SRG-24 | The entire network considers one DBNG-UP active for a subscriber session at a time, and the DBNG's MAC toward a subscriber is the group's virtual MAC whichever member is active: a member on which the group is backup sends no frame from the virtual MAC, the downstream it still receives while the core converges included, so a learning access network never sees the MAC on a backup's port (ADR 0083 points 1 to 3: bng_srg's gate on the interface output arc) | TR-459 sec 4.4, 4.4.1, 4.4.6 | done | tests/37-cgnat-pppoe "The Old Member Sends Nothing From The Virtual MAC Once It Is Backup" |
| SRG-25 | A CP managed switchover activates the new member first and each member indicates its link's forwarding state to the access network by a mapping left to the UP: on a learning access network the active member announces again once every member the CP stood down reports the group backup, PPPoE sessions included, so the network's last word on the MAC is the active member's (ADR 0083 points 4 and 5) | TR-459 sec 4.5.47.2 steps 2, 5, 6, 8 | done | `TestASwitchoverClosesWithTheActiveMembersAnnounce`, `TestAnnounceSrgAnnouncesThePPPoESessionsToo`; tests/37-cgnat-pppoe "A Switchover To up2 Keeps The Translated Source With Bounded Loss" |

## Options the spec leaves open, and the choice

- **Handover model.** A new `Handover` transport in the
  AttachmentCircuit oneof: `parent` (a oneof of `port` naming a
  DataplanePort, `pseudowire_headend` and `vxlan_terminator` naming
  entities that arrive with their own steps) plus `repeated Tag
  stack`, outermost first, at most two. A `Tag` is `vid` (1 to 4094,
  TRS-2's 802.1Q range), `any` (wildcard, allowed on the innermost
  tag only, the v0 subscriber shape), and `tpid` (DOT1Q, DOT1AD;
  unset means 802.1ad for the outer tag of a two-tag stack and
  802.1Q otherwise, which is TR-459's R-139 wording and v0's
  default). An empty stack is an untagged circuit riding its parent
  (TRS-3, today's behavior). The three existing transport members
  stay accepted until the v1.0 freeze and are converted to the
  composed form at the driver's edge, so step 2 changes no lab
  fixture by force; rule 7 makes this a minor revision.
- **Arrival mirrors it.** `CircuitRef` gains `HandoverArrival`
  (parent reference plus the observed tags with TPIDs); the driver
  emits only the arrival kinds whose parents it advertises (TRS-5).
- **Logical port.** TR-459's logical port is our parent: a
  DataplanePort name today, a pseudowire headend or VXLAN terminator
  id later. It never carries tags (TRS-1). The Srg's logical port
  field is therefore a parent reference, and a logical port
  resilience group in the access YANG is a set of (UP, parent) pairs
  that are resilient for each other (SRG-15).
- **Srg wire shape at v0.2.** `requested_state` (ACTIVE, BACKUP,
  TRACK_LOGICAL_PORT) replaces today's `state`, which conflated what
  the CP asked with what the UP is; `virtual_mac` stays mandatory
  for a resilient group (v0 made it mandatory too, and 6.2.2 needs
  it); `logical_ports` (parent references; exactly one under
  TRACK_LOGICAL_PORT, SRG-5); `backup_strategy` (FULL, PARTIAL;
  SRG-6); `prefixes` becomes `repeated SrgPrefix` with `prefix`,
  `vrf_id`, `advertise_when_backup`, `active_policy`,
  `backup_policy` (policy names resolved by the routing entity at
  step 8, SRG-7); `gateway_ipv4_addresses` and `gateway_ipv6_
  addresses` stay (6.2.2 keys the reply on them); `ac_ids` is
  dropped: a circuit belongs to a group through its parent being in
  the group's logical ports, and a session through its own `srg_id`
  (SRG-2). Modify rules (SRG-11) are enforced by the datastore's
  impact classifier: a virtual MAC, id or logical port change is
  entity-disruptive and the reconciler realizes it as delete then
  create on every member.
- **Operational state.** StatusReport gains `SrgStatus{srg_id,
  operational_state, condition, detail}` (SRG-13) next to the
  existing `PortStatus` (SRG-14); the UP sends it on every change
  and the CP's operational tree shows requested versus operational
  per member. Under TRACK_LOGICAL_PORT the operational state is the
  UP's own; under ACTIVE and BACKUP it follows the request once
  applied.
- **Switchover procedure.** The CP flips the backup member to ACTIVE
  first, waits for its SrgStatus, then flips the old active to
  BACKUP (SRG-16), with a per-group option to overlap the two for
  speed. The UP on becoming active installs any partial state, adds
  the virtual MAC to the group's parents and sends the GARP and NA
  burst (`SrgAnnounce` stays, now driven by the UP on its own
  transition rather than a separate CP action, because the UP knows
  the moment it is active; the CP action remains for an operator-
  requested re-announce). On becoming backup it removes the virtual
  MAC and stops answering (SRG-9).
- **Backup strategy at step 2.** FULL only; the UP advertises no
  partial-state capability, so the CP refuses PARTIAL (SRG-6). The
  shape is in the entity so a later UP can offer it.
- **The dataplane side of SRG-3 and SRG-9.** osvbng's `osvbng_srg`
  plugin adds and removes the virtual MAC as a secondary hardware
  address on the member ports (refcounted) and sends GARP bursts; it
  does not answer ARP or NA, v0 answered those in the control plane
  from punted frames. osvbng's contract says ARP and ND never punt and
  the UP answers locally, gated by state. So the imported `bng_srg`
  must grow a gateway ARP and NA responder on the group's circuits
  (a feature node ahead of VPP's own arp-reply) that answers with
  the virtual MAC when active and drops when backup, for the gateway
  addresses the Srg carries. This is the one new dataplane piece of
  step 2 and goes through the plugin review bar in osvbng-vpp. Frames
  addressed to the virtual MAC are accepted by VPP's ethernet-input
  through the secondary address list, which is what v0's plugin
  relied on and its suites proved on af_packet.
- **Where sessions get their group.** A circuit's group is derived
  from its parent's membership in a logical port resilience group;
  the admission pipeline stamps `srg_id` on the session at step 3
  from the circuit it arrived on. Different groups per session on
  one port (R-94) are a policy decision the pipeline can make later;
  the derivation is the default, not a constraint.
- **Downstream at step 2.** TR-459 moves downstream traffic by
  prefix advertisement, which is step 8. At step 2 the lab's core
  side is a Linux router between the subscriber's network side and
  both UPs, and the suite moves its static route when it switches
  the group over, standing in for what step 8's advertisement does.
  The note records this so the step 2 exit is not read as proving
  downstream convergence.

## v0 behavior and audited defects

osvbng v0 at bbcf9e00 (survey file references).

What v0 did:

- Access was two layers: operator interfaces with sub-interfaces,
  and `subscriber_groups.<name>.vlans[]` ranges (svlan, cvlan,
  parent-interface) from which autoconfig derived one VPP
  sub-interface per S-VLAN with inner-any matching. Shapes: dot1q,
  exact qinq, inner-any qinq, VXLAN (VxlanAddDelTunnelV3), a
  pseudowire headend as a loopback bound to a VXLAN transport with
  the `osvbng_tunnel` plugin, and LAG parents.
- HA: one peer, SRGs with a virtual MAC, priority and preempt,
  interface list, networks, GARP settings; a priority election with
  the lower node id as tie break; sessions checkpointed to the peer
  over gRPC into `ha_synced_*` opdb namespaces; promotion restored
  them from the database; switchover drove sync, dataplane (vMAC on
  the hardware port, GARP flood) and routing (vtysh) in order.
- The HA suites used a containerlab `bridge` node on a host Linux
  bridge so one bngblaster access interface reached both BNGs, FRR
  on a core router with OSPF to each BNG and iBGP for prefixes, and
  asserted "hitless" as `sessions-flapped == 0` plus stream flows
  re-verified after `stream-reset`, polled for up to 150 seconds.

Defects the rewrite must not reproduce (v0 survey, file references in
the survey):

1. The circuit was identified by the VPP name `parent.svlan`, and an
   exact C-VLAN was not its own circuit, only a classification key.
   The composed handover makes the circuit the CP's entity with its
   full stack, and the driver tags it with the contract id (step 1b
   adoption).
2. Untagged access was impossible (VLAN 0 rejected), only one access
   parent was allowed, the TPID was per group not per circuit, the
   inner TPID was fixed, and tags on a VXLAN without a pseudowire
   headend could not be modelled. The composed form expresses all of
   these.
3. The SRG had no requested state, no backup strategy, no per-prefix
   advertise-when-backup or policy, no logical port concept: the
   state was elected between peers with priorities. osvbng is CP-
   arbitrated with the spec's fields (ADR 0021).
4. Sync gated on a single node-wide active flag, so mixed roles
   across groups were wrong. osvbng projects per group through the
   journal.
5. L2TP state and accounting counters were never synced; the standby
   restored sessions from the database on promotion instead of
   holding them installed; restore used only the first interface of
   the group; demotion left sessions programmed with only the vMAC
   withdrawn. osvbng pre-installs on every member (SRG-17) and the Srg
   state gates behavior in place.
6. Routing on switchover was imperative vtysh writes, and withdraw
   left the Null0 static behind. osvbng's routing is entities at step 8.
7. Link tracking lowered a priority and relied on the peer
   preempting; a tracked port down on a lone standby promoted it.
   osvbng separates the requested state from the UP's operational state
   and reports port status to the CP (SRG-14), with TRACK_LOGICAL_
   PORT as the only UP-decided mode (SRG-19, step 8).

## Oracles and real equipment

- bngblaster 0.9.30: `sessions-flapped` in the JSON report is the
  no-renegotiation assertion; `stream-reset` followed by re-verified
  flows proves traffic after the move; the `violated-flows-*`
  counters from the recovery suite give an outage bound v0 never
  measured. Session traffic keeps the gateway MAC it learned, so a
  switchover that changed the MAC would show as a flap.
- containerlab `kind: bridge` on a host Linux bridge connects one
  access interface to both UPs; the bridge's MAC table is what the
  GARP burst updates. The core side is a Linux container acting as
  router with static routes the suite moves (above); FRR arrives at
  step 8.
- VPP: a sub-interface shares its parent's hardware address;
  secondary addresses added with `vnet_hw_interface_add_del_mac_
  address` are accepted by ethernet-input on L3 interfaces, which is
  how the virtual MAC is received. ARP replies are sourced from the
  receiving interface's hardware address, so a responder that uses
  the virtual MAC must be ours (bng_srg). Confirmed against VPP
  26.06 during the plugin review before it is relied on.
- The osvbng_srg plugin's API: `srg_add_del(name, virtual_mac,
  sw_if_indices)`, `srg_set_state(is_active)`, `srg_send_garp
  (entries)`, counters. It is the starting point for bng_srg, with
  the responder added and sw_if_index kept inside the driver (rule
  5).

## No-lock-in and resilience answers

- A second access protocol: the handover and the Srg are protocol-
  free; PPPoE sessions carry `srg_id` the same way and the circuit
  shape is identical.
- A second transport: a new parent kind is a new entity and one
  member of the parent oneof; the tag stack, the arrival context,
  the Srg's logical port reference and the resilience group
  configuration do not change. This is the question step 2 exists to
  answer yes.
- A non-VPP UP: nothing in the handover or the Srg names a VPP
  object; the driver maps parents and stacks to its own objects and
  the virtual MAC mechanism is behind the driver boundary.
- Hardcoded policy: TPID defaults follow R-139 and are per circuit;
  the switchover overlap is per group; the downstream stand-in is a
  lab script, not product behavior. Nothing else is chosen for the
  operator.
- Resilience (rule 10): the Srg is the resilience contract. Every
  circuit on a group's logical ports is projected to every member;
  the state change flips the gate and the virtual MAC in place with
  nothing reinstalled; both survive CP failover through the journal
  and the UP's mirror (the Srg is a mirrored entity like any other,
  so a VPP restart on the backup comes back as backup).

## Exit

- Contract v0.2: the composed transport and arrival, the Srg fields
  and SrgStatus, with `make proto-breaking` advisory only on the
  removed `ac_ids` and renamed `state` (v0 draft; recorded in the
  ADR).
- Go: driver tests for the three handover shapes from the composed
  form (untagged, dot1q, qinq exact and inner-any, with TPIDs) and
  conversion of the legacy members; Srg apply, state flip, virtual
  MAC add and remove, gateway responder gating with the fake plugin;
  CP tests for the switchover order and SrgStatus handling; access
  and network-instances YANG module tests with the resilience group.
- Lab: `tests/03-srg-switchover` (name per the plan's suite
  numbering, or the ported suite 37 id) on a two-UP topology with a
  bridge: the three shapes forward statically on the active member,
  a CP-managed switchover over gNMI moves forwarding with
  `sessions-flapped == 0` and bounded violated flows, in both
  directions; `tests/02-recovery` extended with "VPP kill on the
  backup member" (comes back as backup) and the hitless-redeploy
  placeholder replaced by a punt protocol change on a circuit; suite
  24's VRF isolation port.
- Ledger rows TRS-1 to 5 and SRG-1 to 18, 21 marked done with those
  tests; SRG-19 and SRG-20 stay deferred to step 8 with their shape
  landed.
