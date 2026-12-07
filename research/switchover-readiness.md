# Research note: a member's readiness for a resilience group (TR-459 4.4.5 to 4.4.7, 4.5.47.2, 6.7.5.4, 6.9.18)

Written before implementation, per ADR 0024.

- Issue: vbng #496; vbng #501 for the section "The active member
  isolated, and the held switchover"
- Phase 1 step or work package: none; found by tests/43-load-balancing
  on 2026-11-26 (vbng #486's lab run), queued as todo.md item 13
- Feeds ADRs: 0066, 0067

## Question

Every writer of a group's `active-member` must move the group only
onto a member that can serve it: one that forwards the group's
upstream and attracts its downstream. Today a member counts as able
once it is associated and its logical ports in the group are reported
up (`portsUp` in internal/cp/access/promote.go, read by the Promoter,
the Balancer and, less strictly, the Place stage), and the switchover
order activates whatever member the leaf names. Neither test says the
member's routing is back, nor that its dataplane holds the group's
sessions. What breaks: a rebalance four seconds after a stopped
member's dataplane restarted moved a group onto it before its OSPF
routes and its BGP session had re-formed, and the group's upstream
was dropped for 2.4 s (24 packets a session at 10 pps) where the same
move onto a routing member lost 2. A promotion cannot know to wait,
and only an operator who reads the core's routing can. This note
finds what the specification lets a UP say about its readiness, what
osvbng already reports and ignores, and puts the options to Brandon.

## Sources read

- TR-459 Issue 2 (`specs/tr-459.md`): 4.4.4 (a UP active for one set
  of SGRPs and backup for another), 4.4.5 (the nine switchover
  triggers; 2 the failure of an entire UP, 7 "a change in the IP core
  network that isolates a DBNG-UP from the rest of the network. This
  might be detected by the DBNG-UP but could also be detected by some
  other entity that notifies the DBNG-CP from a specific network
  instance", 9 the long connectivity fault; "in cases 3 through 7, it
  is also possible for the DBNG-UP to take some immediate independent
  action"), 4.4.6, 4.4.7 (independent actions; the SGRP state on the
  UP "includes the actions to be taken when the SGRP is in active and
  in backup, irrespective of the current status"), 4.4.10, 4.5.47.2
  steps 1 to 8 and its two notes (the new member activated first,
  step 2's error "propagated back to the DBNG-CP", step 3 the
  advertisement, step 4 the confirmation, "it is left to
  implementation when reversion occurs"), 5.x R-33, R-35, R-36, R-70
  to R-74, R-117, R-118, R-119, R-129, R-135, 6.7.5.2 (the logical
  port report: "purely informational", immediate under R-129),
  6.7.5.4 with Table 48 (the Network Instance report: the
  connectivity status "reflects whether the network instance has
  connectivity to the rest of the network or is isolated", with four
  example techniques: BFD sessions to upstream routers, BGP neighbors
  not Idle, the A10 interfaces, an IPsec SA), 6.7.6 with 6.7.6.1,
  6.9.18 (the operational condition: 0 Up, 1 Down, 2 "Not-ready:
  indicates that the DBNG-UP is not-ready for state changes
  (applicable to all cases)", 3 and 4 for track-logical-port), 6.9.22
  (the error codes), 6.9.26 (connectivity status: 1 connected, 2
  isolated).
- rfc4724 section 2 (`specs/rfc/rfc4724.txt`, added with this note):
  the End-of-RIB marker "can be used by a BGP speaker to indicate to
  its peer the completion of the initial routing update after the
  session is established", recommended for convergence in general.
- FRR (`specs/frr/bgp.md`): "End-of-RIB (EOR) message", the route
  selection deferral timer, `bgp update-delay MAX-DELAY
  [ESTABLISH-WAIT]` (read-only mode until every configured peer has
  sent an explicit EOR or an implicit one, "the first keep-alive after
  BGP has reached Established", or the delay is over; off by default),
  `show bgp summary [json]`. `specs/frr/ospfv2.md`: `max-metric
  router-lsa on-startup`, `show ip ospf neighbor json`.
  `specs/frr/isis.md`: `set-overload-bit on-startup`.
- osvbng at 533427b: api/proto/osvbng/up/v1/reports.proto (`StatusReport`,
  `PortStatus`, `NetworkInstanceStatus`), srg.proto (`Srg`,
  `SrgStatus` and its `Condition`), internal/kernelnet (`Tracker`,
  `IsDynamic`), internal/routing/frr/driver.go (`InstanceStatuses`,
  `reportIfChanged`, `Run`), internal/agent (routing.go `srgStatuses`,
  `instanceStatuses`; agent.go `sendStatus`), internal/cp/access
  (promote.go, balance.go, access.go `render` and `switchoverStates`),
  internal/cp/server.go (`UpStatus`, `SrgOperational`).
- ADR 0037, ADR 0038 (points 8 and 9), ADR 0044 (point 3), ADR 0046
  with its amendments, ADR 0065 with its amendment; research/
  routing.md (RT-13, RT-14), research/restart-survival.md (RSV-14,
  RSV-26), research/load-balancing.md; design/
  access-handover-and-srg.md.
- osvbng v0 at bbcf9e00: pkg/config/ha.go, pkg/ha/srg.go,
  pkg/ha/manager.go.
- `specs/other_vendors/` (5x9, 6WIND, netElastic, RtBrick feature
  sets): searched for revert, preempt, hold time, isolation and
  tracking; nothing on a member's readiness. Not a source here.

## What the specification says

The specification gives the UP three things to say and leaves what
the CP does with them open.

1. Per group, an operational condition (R-33, R-119, 6.9.18). Value 2,
   Not-ready, "indicates that the DBNG-UP is not-ready for state
   changes" and applies to every requested state. The text does not
   say what makes a UP not ready; that is the UP's to know.
2. Per network instance, a connectivity status (R-36, R-118, 6.7.5.4,
   6.9.26): connected or isolated, reported "as soon as the status
   changes", and R-36 says what it is for: it "can be used to derive a
   desired resilience state on the DBNG-CP". How the UP decides is by
   example only (BFD, BGP neighbors, interfaces).
3. Per logical port, its status (R-35, R-117, 6.7.5.2), which is what
   the CP reads today.

Both reports are "purely informational" and do "not pose any
requirements or restrictions on the DBNG-CP". Core isolation is a
named switchover trigger (4.4.5 trigger 7) in which the UP may also
act on its own (4.4.7). The switchover call flow activates the new
member first and has it advertise before it confirms (4.5.47.2 steps
1 to 4); nothing says the CP must check the target beforehand, and
nothing forbids it. Reversion is left to the implementation.

## What osvbng reports and reads today

- `NetworkInstanceStatus{vrf_id, healthy, detail}` is in every
  StatusReport for each instance with a BGP or OSPF process on the UP
  (RT-13, done). `healthy` is `kernelnet.Tracker.Connected`: the
  instance's kernel table holds at least one route whose protocol is
  above RTPROT_STATIC. The report is sent on the edge. An instance
  with static routing only is not listed.
- The CP stores the report and reads nothing of it: ADR 0038 point 8,
  "recorded by the CP with no automatic action". No CP code reads
  `network_instances`, and the "up status" debug line does not print
  it.
- `SrgStatus.condition` is UP, ERROR (a prefix the stack could not
  place, RT-14) or DOWN (a tracked port down under ACTIVE, 4.4.7).
  `CONDITION_NOT_READY` is in the contract ("applying, or a delete
  still tearing down") and nothing produces it.
- The Promoter's target and the Balancer's candidates are the members
  with a report whose ports for the group are all up (`portsUp`). The
  Place stage's candidates are the groups whose active member passes
  the looser form of the same test. `switchoverStates` requests
  ACTIVE of the configured active member at once and holds the old
  active until the new one reports ACTIVE (or not at all under
  `overlap-switchover`).
- The Promoter decides on the event only (a port down in a report, an
  UpLost). With no target it logs "no member associated with its
  ports up to promote" and nothing looks again.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| SWR-1 | The UP MUST signal a group's operational condition to the CP, and the condition set includes Not-ready, "the DBNG-UP is not-ready for state changes", in every requested state | TR-459 R-33, R-119, 6.9.18 value 2 | done | vbng #496: the agent folds NOT_READY with its reason into each group's condition (`srgStatuses`, `notReady`, internal/agent/routing.go); TestGroupIsNotReadyUntilItsInstancesConnectAndTheRestoreIsDone; tests/43-load-balancing "The Active Member Of One Group Stopped Dead Promotes That Group Only" |
| SWR-2 | The UP MUST report a network instance's connectivity as soon as it changes, and the status reflects whether the instance has connectivity to the rest of the network or is isolated | TR-459 R-36, R-118, 6.7.5.4, 6.9.26 | done | vbng #496: connected when the table holds a dynamic route and each configured dynamic protocol has a converged neighbor (`InstanceStatuses`, `readConvergence`, internal/routing/frr/converge.go), reported on the edge and on a changed reason; TestInstanceConnectedWhenEachProtocolHasConverged, TestOspfConvergedIsANeighborInFull, TestConvergenceIsReadOnAKickOffTheCaller |
| SWR-3 | The CP can derive a desired resilience state from the network instance status: a member whose instance for a group's prefixes is isolated is not given the group's active role while another member holds it | TR-459 R-36, 4.4.5 trigger 7 | done | vbng #496: the member folds its instances into the group's condition and the CP's one rule reads it (`notReady`, internal/cp/access/ready.go); TestMemberIsReadyWhenAssociatedPortsUpAndConditionUp, TestPromotionWaitsForAReadyMember |
| SWR-4 | The DBNG MUST advertise the subscribers' prefixes so that traffic is attracted to the currently active UP: a member is made active only once it can advertise the group's prefixes to a neighbor | TR-459 R-135, 4.5.47.2 step 3 | done | vbng #496: a BGP neighbor counts once the End-of-RIB is sent as well as received (`bgpConverged`); TestBgpConvergedNeedsTheEndOfRibBothWays; tests/43-load-balancing "A Rebalance After The Member Returns Moves One Group Back" |
| SWR-5 | In a CP-managed switchover the new member is activated and confirms before the old one is set to backup, and a member that cannot take the active role is known before the old one gives it up | TR-459 4.5.47.2 steps 1 to 5 | done | vbng #501: the reconciler requests nothing while the configured member is not ready and the serving member reports ACTIVE and UP, and the member's report releases it (`holds`, `switchoverStates`, internal/cp/access/access.go; `Driver.Kick`); TestSwitchoverOntoAMemberThatIsNotReadyIsHeld, TestSwitchoverIsNotHeldWhenTheServingMemberIsNotUp, TestDriverKickRunsTheSameGenerationAgain; tests/43-load-balancing "An Operator's Switchover Onto A Member That Is Not Ready Is Held And Completes By Itself" |
| SWR-6 | On the failure of the active UP, or its lost state or fault window, the CP MUST switch the group's active role to another member; a switch that found no member able to serve is made when one becomes able, while the cause still holds | TR-459 4.4.5 triggers 2 and 9, R-174 | done | vbng #496: the promotion that found nobody ready is owed and made on a later report while its cause holds (`Promoter.owed`, `retry`, `causeHolds`); TestPromotionWaitsForAReadyMember, TestOwedPromotionIsDroppedWhenItsCauseIsGone, TestOwedPromotionIsMadeOnAnotherMembersReport |
| SWR-7 | The UP selection policy takes into account the UPs that are not available: the balanced writer passes over a member that is not ready | TR-459 R-74 | done | vbng #496: the balanced rule's candidates are the ready members (`Balancer.choose`); TestBalancedRulePassesOverAMemberThatIsNotReady; tests/43-load-balancing "A Rebalance After The Member Returns Moves One Group Back" |
| SWR-8 | A group whose members other than the active are all not ready stays where it is, and the switchover both ways on a two-UP group of ready members is unchanged | CLAUDE.md rule 10, vbng #496 exit | done | vbng #496: with no ready member nothing is written by the Promoter or the Balancer; TestBalancedRulePassesOverAMemberThatIsNotReady, TestPromotionWaitsForAReadyMember; tests/03-srg-switchover and tests/43-load-balancing switch over both ways as before |
| SWR-9 | Why a member is not ready for a group is readable in that member's operational state for the group (the condition and its detail), and it changes with a state.changed for the group | ADR 0044 point 3 (OS-27), vbng #496 exit | done | the member's `condition` and `detail` leaves carry NOT_READY and its reason, a change of either a state.changed (`publishChanges`); TestGroupStateChangedPerReport, TestAMemberActiveWhileNotReadyIsLoggedOnce; tests/43-load-balancing "The Operator's Own Active Member Stands On A Balanced Group" |
| SWR-10 | A UP reports readiness by its own means: one with static routing only, one with no routing stack and one that is not VPP are never held not ready by a signal they do not produce | CLAUDE.md rule 9, TR-459 6.7.5.4 ("for example") | done | vbng #496: an instance the stack does not report and a UP with no stack hold nothing, and the CP reads the condition alone; TestGroupWithoutARoutingStackIsNeverHeldByAnInstance, TestMemberIsReadyWhenAssociatedPortsUpAndConditionUp |
| SWR-11 | A member whose dataplane life has not finished restoring the group's entities is not ready for the group | ADR 0022, RSV-14, RSV-26 | done | vbng #496: every group is NOT_READY while the dataplane life's restore runs (`Agent.restoring`); TestGroupIsNotReadyWhileTheRestoreRuns |
| SWR-12 | A change in the core that isolates the active member from the network is a switchover trigger, and the UP may act on it without waiting for the CP | TR-459 4.4.5 trigger 7, 4.4.7 | done | vbng #501: the Promoter's third trigger on the serving member's DOWN with its ports up (`consider`, `isolated`, internal/cp/access/promote.go); the member acts on nothing by itself (ADR 0067 point 5); TestPromoteOnIsolation; tests/43-load-balancing "The Active Member's Core Cut Moves Its Group To The Ready Member" |
| SWR-13 | A BGP speaker's initial routing update to a peer is complete when it has sent the End-of-RIB marker, and the peer's when the marker is received | rfc4724 section 2 | done | vbng #496: `bgpConverged` reads `gracefulRestartInfo.endOfRibSend` and `endOfRibRecv` per family; TestBgpConvergedNeedsTheEndOfRibBothWays |
| SWR-14 | The condition Not-ready tells the CP to wait for Up or Down before it changes the SGRP, and Down is the SGRP not operational due to a failure, the core network and routing among the causes: a member whose core failed reports Down, and one that is starting reports Not-ready | TR-459 6.7.6 Table 49, 6.9.18 | done | vbng #501: DOWN for an instance that was connected in this dataplane life and is lost, NOT_READY for one not yet connected (`notReady`, `noteConnected`, internal/agent/routing.go); TestGroupIsNotReadyUntilItsInstancesConnectAndTheRestoreIsDone; tests/43-load-balancing "The Active Member's Core Cut Moves Its Group To The Ready Member" |
| SWR-15 | What the CP does when the active member is isolated from the core is the operator's policy per group, not a reflex | TR-459 4.4.5 ("the DBNG-CP can take the action"), CLAUDE.md rule 8a | done | vbng #501: the group's `promote-on-isolation` leaf, default true (osvbng-access 0.9.0); TestPromoteOnIsolation |
| SWR-16 | The network instance status is reported as soon as it changes, delayed only for throttling: the loss of an instance's connectivity does not wait for a polling period | TR-459 R-118 | done | vbng #501: a dynamic route leaving the table asks for a read, at most one a second once converged (`onRoute`, `watchConvergence`, internal/routing/frr); TestARouteRemovedAsksForAReadOnceConnected |
| SWR-17 | With the active member isolated and no other member ready the group stays where it is, and it moves when a member becomes ready while the cause still holds | TR-459 4.4.5 trigger 7, R-74, CLAUDE.md rule 10 | done | vbng #501: the promotion is owed and made or dropped by `retry` and `causeHolds`; TestIsolationWithNobodyReadyMovesNothingUntilSomebodyIs; tests/43-load-balancing "With Both Members' Cores Cut Nothing Moves" |
| SWR-18 | A group's control traffic leaves through the member that holds the active role, and every reader on the CP of the member that serves a group reads one definition | TR-459 4.5.47.2 steps 1 to 5, ADR 0065 point 3 | done | vbng #501: `contract.Serving` read by the pipeline's placements, the hold and the Promoter's triggers; TestServingIsTheMemberTheControlPlaneAsked, TestThePipelineFollowsTheMemberThatServesNotTheConfiguredLeaf, TestTriggersFollowTheServingMember; tests/43-load-balancing "An Operator's Switchover Onto A Member That Is Not Ready Is Held And Completes By Itself" |
| SWR-19 | A CP that restarts or takes over serves each group through the same member as its predecessor before any member has reported | CLAUDE.md rule 10, ADR 0055 | done | vbng #501: the orders are the journaled placed entities (`Server.PlacedEntity`, `SrgOrders`); TestServingSurvivesARestartAndOrdersCountGroupWritesOnly |

SWR-2's report exists (RT-13); the row is open here for what the
status means, which the options below change or keep.

## Options the spec leaves open, and the choice

### 1. Who says a member is ready for a group

- (a) The UP, per group: `SrgStatus.condition` is NOT_READY (6.9.18
  value 2) with the reason in `detail` while the member could not
  serve the group if made active: an instance of the group's prefixes
  isolated, the dataplane life's restore unfinished. The CP's rule is
  one line for every reader: associated, the group's ports up, the
  condition UP. No contract field is added; a value the contract
  already defines gains its 6.9.18 meaning. The reason is where the
  operational state already renders it (OS-27). A UP that knows more
  (a dataplane warming a table, a hardware FIB still programming)
  says so in the same value.
- (b) The CP, from the pieces: it reads `network_instances` and
  derives readiness for a group from the instances of the group's
  prefixes (R-36's own words). No UP change. The CP must know which
  instances a group needs, must treat an unlisted instance (static
  only, or not yet applied) correctly, cannot see the restore, and
  needs a new operational leaf to show the reason.
- (c) Both: the UP reports the condition and the CP also checks the
  instances. Two sources for one fact.

Recommendation: (a). It is the specification's own signal for this,
one predicate for three readers, and the only option that covers
SWR-11 without a new field.

### 2. What makes a network instance connected

The measured gap (below) is the evidence: today's rule turns
connected about a second before the core holds the member's paths on
a lab with six prefixes, and on a network with real tables the first
IGP route precedes BGP's convergence by far more.

- (a) Today's rule: any route from a dynamic protocol in the
  instance's kernel table.
- (b) The protocols have converged: for each dynamic protocol the CP
  configured in the instance, at least one neighbor is in its
  converged state (OSPF and OSPFv3 Full, IS-IS Up, BGP Established
  with the End-of-RIB received and sent for an address family the
  instance carries, rfc4724 section 2), and the table holds a dynamic
  route as today. "At least one" is 6.7.5.4's own reading ("if
  neighbors are Idle the network instance can be considered isolated,
  otherwise it is connected"): one dead route reflector must not hold
  a member out. The routing driver answers it; FRR 10.7.1 exposes
  every piece (below). An instance with no dynamic protocol has
  nothing to wait for.
- (c) Tracked prefixes: an operator leaf-list per network instance,
  connected while each is in the table (a default route, the RADIUS
  server's prefix). Explicit and stack-independent, says nothing about
  the member's own advertisement, and is one more thing to configure
  before a default deployment is safe.
- (d) Today's rule and a settle time: ready a configured number of
  seconds after connected. Every stack's own answer is a timer
  (`max-metric on-startup`, `update-delay`, `set-overload-bit
  on-startup`); a timer is either too short for a full table or a
  needless wait for a small one.

Recommendation: (b), with (c) left for the operator who asks for it.

### 3. What each writer does with a member that is not ready

Fixed by the issue's exit and not optional: the Promoter and the
Balancer pass over it, and the switchover order does not activate it
until it is ready, the old active staying active meanwhile with the
wait named. The Place stage is left as it is: it reads the group's
active member, and an active member that is not ready is option 4's
subject, not a takeover. Open:

- 3a. A promotion that found no ready member. (i) It is made when a
  member becomes ready and the cause still holds (the active member
  still lost, its port still down): the Promoter looks again on a
  report. Without it the gate turns "the backup booted six seconds
  ago" into an outage that lasts until an operator acts. (ii) It
  stays an event: nobody looks again, as today.
  Recommendation: (i).
- 3b. A group nobody is active for (its first activation, a site
  cold start, a group of one member). (i) Readiness gates a move
  only: when no member reports the group ACTIVE, the configured
  active member is activated whatever its readiness, since nothing
  better exists to wait for and a single user-plane with a dead
  uplink still serves its access side. (ii) It gates every
  activation: no group is active on a member without routing, and a
  site with its core down admits nobody.
  Recommendation: (i).

### 4. The active member becoming isolated (4.4.5 trigger 7)

Once the signal is trustworthy the mirror question follows: the
active member reports its instance isolated while a ready backup
exists. (a) Out of this issue: SWR-12 stays open with its own issue,
queued after #496's code, where the leaf (`promote-on-isolation`, the
sibling of `promote-on-port-down`), its default and the UP's
independent action (withdraw, stop offloaded control) are decided.
(b) In this issue, a leaf, default off. (c) In this issue, default
on. Recommendation: (a); one issue per session, and the trigger needs
its own flap and both-isolated analysis.

### Decisions (Brandon, 2026-11-26)

Five questions through the question tool in two calls, the
recommendation taken every time; ADR 0066 records them.

1. The UP says it, per group: `SrgStatus.condition` NOT_READY with
   the reason in `detail` (option 1a).
2. An instance is connected when its protocols have converged: per
   dynamic protocol configured in it at least one neighbor converged,
   BGP with the End-of-RIB received and sent (option 2b).
3. A promotion that found no ready member is made when one becomes
   ready and the cause still holds (option 3a i).
4. Readiness gates a move only: a group no member reports ACTIVE for
   has its configured active member activated whatever its readiness
   (option 3b i).
5. The active member becoming isolated (4.4.5 trigger 7, SWR-12) is
   its own issue after #496's code (option 4a): vbng #501.

## v0 behavior and audited defects

osvbng at bbcf9e00, pkg/ha. Two peers elect per SRG by priority, then
node id (`winsElection`, srg.go). Defects against this feature, none
of which the rewrite may reproduce:

1. The election runs at the first contact with the peer (`Elect` from
   manager.go's heartbeat handler) and reads priority only. Nothing
   about the node's routing, its restore or its ports enters it; a
   node that booted a second ago wins if its priority is higher.
2. `preempt` takes the group back on the first heartbeat in which the
   returning node outranks the active one (`PeerHeartbeatUpdate`):
   no hold time and no readiness, so a returning primary pulled the
   subscribers onto a box whose BGP was still down (research/
   routing.md v0 defect 3 is the same event seen from the routing
   side).
3. Tracking is interfaces only (`track_priority_decrement` per
   tracked interface down). There is no notion of core isolation.
4. A node alone goes ACTIVE_SOLO from WAITING when the peer is
   declared lost, again with no check of itself.

## Oracles and real equipment

Measured on tests/43-load-balancing's topology (three members, an FRR
10.7.1 core, OSPF point-to-point with 1 s hellos, iBGP from the
members' loopbacks with 3/9 s timers, the members advertising two
pools) with main at 533427b, 2026-11-26. up2 was stopped for 25 s
(`Stop Member`), then booted (`Boot Stopped Member`: VPP and the
agent killed, the routing daemons resumed). Seconds from the boot, two
runs:

| Event | Run 1 | Run 2 |
| --- | --- | --- |
| The CP has the association | 1.17 | 1.15 |
| The report carries both ports up and both groups BACKUP/UP: the member passes today's test | 2.82 | 2.35 |
| "dataplane epoch started, reprogrammed from mirror" on the member | 3.82 | - |
| The core's OSPF neighbor is Full | 3.46 | 2.88 |
| The first OSPF route is in the member's kernel table and in VPP's FIB: the instance turns connected, and the member reports it (8.43 and 7.88) | 8.47 | 7.89 |
| The core's BGP session to the member is Established | 8.49 | 7.90 |
| The core holds the member's path for each pool | 9.52 | 8.96 |

Read: the member is eligible under today's rule 5.6 s before it has a
route and 6.6 s before the core holds its paths, which is the window
the 2.4 s loss fell in. Today's instance status closes most of it and
leaves about one second, the BGP exchange, on the smallest possible
table. The member reports its ports up about a second before its
restore of the mirror has finished (SWR-11).

FRR 10.7.1 on a member, `show bgp neighbors <peer> json`:
`bgpState`, and under `gracefulRestartInfo` the per address family
`endOfRibSend`, `endOfRibRecv` and `endOfRibStatus.
endOfRibSentAfterUpdate`; `show bgp ipv4 unicast summary json` gives
`state` and `peerState` per peer; `show ip ospf neighbor json` gives
`converged: "Full"`. The driver already runs these shows on demand
(`RoutingShowQuery`); no ZAPI client and no BMP decoder is needed
(ADR 0038 point 8 stands). FRR pushes none of it: the driver reads on
a kernel route event and on the period its daemon watch already
runs at (`watchDaemons`), since a BGP session that carried no route
into the table leaves no kernel event when it drops.

bngblaster is not involved; the loss figures are its per-session flow
counters as tests/43 reads them.

## No-lock-in and resilience answers

- A second access protocol: nothing here is per protocol. The
  condition is the group's; the Promoter, the Balancer and the
  switchover order read groups.
- A second transport: a logical port is a parent reference of any
  kind; the instance status is per network instance, whatever carries
  it.
- A non-VPP UP: it reports NOT_READY by whatever it knows, or never
  reports it and is never held (SWR-10). The meaning of connected is
  behind the routing driver interface, so a stack other than FRR
  answers the same question its own way.
- Hardcoded policy: none intended. What connected means is option 2,
  decided and recorded; isolation as a trigger is a leaf when it is
  built (option 4); no timer is invented.
- Resilience (rule 10): the mechanism is the existing StatusReport,
  full set on every report, so a CP that takes over (ADR 0055) reads
  each member's readiness from its first report after the
  re-association and holds nothing of its own; until that report a
  member is not a target, as today. A backup member projects exactly
  what it projects now. On a state change nothing new happens on the
  UP: the condition is computed from the instance and the restore,
  not from the role. A switchover in both directions on a two-UP
  group of ready members issues the same entities in the same order
  as tests/03 proves.

## Exit

- internal/cp/access: the Promoter's target, the Balancer's
  candidates and `switchoverStates` under a not-ready member, each a
  Go test; the promotion made when a member becomes ready (if 3a is
  (i)); a group of one member activated whatever its readiness (if 3b
  is (i)).
- internal/agent and internal/routing/frr: the condition from the
  instance status and the restore; the instance status under option
  2's rule.
- tests/43-load-balancing: the rebalance issued the moment a stopped
  member's dataplane is back moves the group only once the member
  routes, within the one-second loss budget, and `Member Routes
  Again` is removed. tests/20-restart-survival and tests/03 green.

## The active member isolated, and the held switchover (vbng #501)

Added on 2026-11-27, before any code, for SWR-5 and SWR-12 and the
rows SWR-14 to SWR-19. Feeds ADR 0067.

### Question

Two things were left open by ADR 0066, and they are one design.

1. An active member that loses its core keeps the group. Its access
   port is up and its association is up, so no trigger fires, and its
   subscribers' upstream is dropped until an operator commits
   `active-member`. TR-459 names this a switchover trigger (4.4.5
   trigger 7).
2. An operator's switchover onto a member that is not ready is run as
   committed, and the group loses its upstream for as long as the
   member's routing takes. It cannot be held today: every reader in
   the pipeline core takes the group's serving member from the
   configured `active-member`, so a held group's replies would leave
   through the member that is still backup.

Both need the CP to know which member serves a group when that is not
what the configuration names, and both need the member's condition to
say whether the CP should wait or act.

### Sources read, beyond those above

- TR-459 6.7.6 Table 49, the BBF SGRP Operational Condition, read in
  full this time: "Up: indicates successful operation for SGRP on
  DBNG-UP, which includes forwarding, routing, core/access network
  and dynamic subscriber interface/context operations. Down:
  indicates SGRP is not operational due to a failure. Possible
  failures: access/core network, forwarding, routing, subscriber
  context or any reason internal to DBNG-UP. Not-ready: indicates
  that the DBNG-UP is not-ready for state changes and DBNG-CP must
  wait for operational condition of SGRP to return to either up or
  down value, to make any changes for SGRP."
- TR-459 4.4.5: "In cases 3 through 7, it is also possible for the
  DBNG-UP to take some immediate independent action". 4.4.7 then
  describes the independent action for one case only, the tagged
  logical port of an active member failing: stop offloaded control
  messages, update or withdraw the prefixes, notify the CP first. It
  says nothing of what a UP does on its own when its core is lost.
- TR-459 6.7.5.4: the third example technique, "Monitor the A10
  network interfaces, if all are down, the network instance can be
  considered isolated".
- osvbng at ec6a722: internal/cp/pipeline (place.go `forwarding`,
  `isActive`, `chooseGroup`, `sessionLoad`; pipeline.go `ReplyAs`,
  `Send`, `inject`, `forwards`, `view`; accounting.go; state.go),
  internal/cp/access (access.go `render`, `switchoverStates`,
  `wasActive`; promote.go `consider`, `OnUpLost`, `causeHolds`;
  ready.go), internal/cp/server.go (`ApplyTo`, `PlacedEntities`,
  `SrgOperational`), internal/cp/config/reconcile.go,
  internal/routing/frr (converge.go, driver.go `Run`,
  `watchDaemons`), internal/dataplane/vpp/srg.go `decide`,
  internal/agent/routing.go.
- ADR 0038 point 9, ADR 0046 (its partition consequence and
  amendment point 10), ADR 0065 point 3, ADR 0066 with its amendment.

### What the specification says

1. The condition set already separates the two cases this issue
   needs apart. Not-ready is an instruction to the CP: it "must wait"
   for Up or Down "to make any changes for SGRP". Down is a failure,
   and the text names the core network and routing among its causes.
   ADR 0066 gave NOT_READY to every case in which a member could not
   serve, which is right for a member that is starting (wait for it)
   and is against the text for a member whose core failed: the CP
   moving the group away from an active member that says Not-ready
   is a change made while it was told to wait.
2. Core isolation is a trigger on which the CP "can take the action"
   (4.4.5). Nothing obliges it to; the choice is policy.
3. The UP's own action on isolation is allowed and undefined. The
   only independent action the text specifies is the port's (4.4.7).
4. A network instance report is due "as soon as the status changes"
   and may be delayed "only for message throttling purposes" (R-118).
5. Nothing in the text says which member the CP sends a group's
   control traffic through while a switchover is in progress. 4.5.47.2
   activates the new member first and demotes the old one after the
   new one confirms; between the two the old member is still active.

### What osvbng does today

- The member reports NOT_READY with the instance's reason whatever
  its role (`srgStatuses`, computed "never from the role"). The CP
  logs nothing and moves nothing when the active member reports it:
  `Promoter.consider` acts on a port down only.
- A member that just started also reports NOT_READY under an active
  group (an agent respawned under a forwarding VPP, until its first
  read of the protocols, ADR 0066 amendment). The CP cannot tell that
  from a lost core: the condition is the same and the detail is text.
- The driver learns of a lost instance in two ways: at once when the
  table loses its last dynamic route (the kernel event's edge), and
  otherwise on the daemon watch's five second period, because the
  read on a kernel event is made only while an instance is still
  waiting to connect (driver.go `Run`: `edge || (IsDynamic &&
  d.waiting())`).
- The pipeline's serving member is `placement.active`, decoded from
  the configured leaf in a view cached per configuration generation.
  Its readers: every reply of a circuit in several groups (`ReplyAs`),
  every frame the CP originates or relays back (`Send`, `Inject`,
  `inject`), the drop of another member's punt (`Place`, `isActive`),
  the candidates and the load of the Place stage's rule
  (`chooseGroup`, `sessionLoad`), the accounting member and its fold
  (accounting.go), the forwarding member in the session's state and
  the session counts (state.go). Nothing in the pipeline reads
  `track-logical-port`: under tracking the leaf "names the member the
  CP requests active when tracking is turned off" and the pipeline
  still takes it as the serving member for what it originates.
- The CP's own orders are journaled: each member's Srg entity with
  its requested state is a KIND_APPLY record (`ApplyTo`), replayed by
  a CP that restarts or takes over, before any member has reported.
- The sci-render reconciler already has a waiting list
  (`errSwitching`, retried with capped backoff and on every commit);
  the wait for the new member's ACTIVE report uses it.
- The Promoter's triggers are keyed on the configured active member
  (`gc.ActiveMember != up` returns).

### Measured: how fast an isolated active member is known

tests/43-load-balancing's topology at ec6a722 (main's binaries by
`make lab-sync`), 2026-11-27, no subscribers. up1 active for srg-1.
The cut is made on the core router's side of up1's core link; the
time is from the cut to the CP's "up status" line for up-lab-1 that
carries NOT_READY for srg-1. OSPF 1 s hello and 4 s dead, iBGP 3/9 s,
no BFD. Two runs each.

| Cut | Run 1 | Run 2 | The reason first reported |
| --- | --- | --- | --- |
| The core's interface set down (the member's port loses its link) | 6.52 s | 5.97 s | no dynamic route (run 1), ospf has no neighbor in Full (run 2) |
| Every packet dropped both ways, the link left up | 4.88 s | 4.43 s | ospf has no neighbor in Full |
| The BGP neighbor shut on the core, OSPF left up | 4.39 s | 4.49 s | bgp has no neighbor Established with the End-of-RIB |
| The return to UP after the cut is undone | 7.13, 7.03 s | 7.42, 7.41 s | (BGP alone: 2.39, 2.38 s) |

Read:

- The CP did nothing in any run: no promotion line. The problem is as
  the issue states it.
- With the link down the member reported `core0=down` 0.3 s after the
  cut (03:21:44.606 for a cut at 03:21:44.3) and went on reporting
  srg-1 ACTIVE/UP for another six seconds. The fast signal exists and
  the connected rule does not read it. Why the kernel routes outlived
  the port's link by the OSPF dead interval on this rig was not
  read before the lab came down; it is the first thing the code
  session reads.
- Four of the six detections landed on the daemon watch's tick (the
  NOT_READY lines at 12.27, 32.25, 52.27, 12.26 and 27.27 s past the
  minute): the loss was found by the period, not by an event. On a
  network with BFD the protocol drops in milliseconds and this read
  would still wait up to five seconds.
- The whole member flips: srg-2, which up1 holds as backup, turned
  NOT_READY in the same report. That is right, and it is what keeps a
  second fault from promoting onto it.
- Both groups return together about seven seconds after the core is
  back, which is the readiness of ADR 0066 and bounds how fast a
  group could bounce.

### Options the specification leaves open

#### 5. The condition a member reports when its core is lost

- (a) NOT_READY, as now, whatever the role and whatever the history.
  One computation. Against 6.9.18 for an active member (the CP "must
  wait"), and the CP cannot tell a member that just started from one
  that failed, so a trigger on it would also fire on an agent respawn
  under an active group.
- (b) DOWN, with the instance's reason, when an instance of the
  group's prefixes that was connected in this agent life is lost;
  NOT_READY while it has not connected yet in this life, while the
  restore runs and while the group's entity is pending. Still
  computed from the instance and the restore, never from the role.
  The CP's readiness rule is unchanged (ready is UP). The two words
  then mean what the text says: NOT_READY, wait; DOWN, a failure the
  CP may act on.
- (c) A new field naming the cause. A contract change for what the
  defined values already say.

#### 6. What the CP does when the active member reports DOWN with its ports up

- (a) A leaf per group, `promote-on-isolation`, the sibling of
  `promote-on-port-down` and `promote-on-member-loss`, default true:
  the Promoter commits `active-member` to a ready member, as for the
  other two triggers, never reverting. A group whose active member
  lost its core and whose other member is ready has one sensible
  answer, and both siblings default true.
- (b) The same leaf, default false: an operator opts in. The default
  deployment keeps today's outage.
- (c) No leaf, always promote. Policy hardcoded (rule 8a).

Not options, they follow from ADR 0066 point 6: with no other member
ready nothing moves, the promotion is owed and is made when a member
becomes ready while the active member still reports DOWN, and is
dropped when the active member recovers first. Both members isolated
is that case.

#### 7. Damping

- (a) None. The move is made on the first DOWN report. What already
  bounds a flap: the detection contains the protocol's own timers,
  the target must be ready (about seven seconds after its own
  return), and a promotion never reverts, so one isolation costs at
  most one switchover of a packet or two a session.
- (b) A hold time leaf: the isolation must last so many seconds. A
  timer nobody has asked for, added to an outage that is total while
  it runs.

#### 8. The member's own action when isolated

- (a) None beyond the report. The member keeps the role it was asked
  to hold; the CP decides. An isolated member cannot know whether a
  ready member exists. If it held the group backup by itself, as it
  does for a port (4.4.7), then with both members isolated, with the
  leaf off or in a group of one the access side would go dark too:
  the offloaded PPP echoes stop, every PPPoE session drops and
  returns as a storm when the core does, where today the sessions
  stay up through the outage. Withdrawing the prefixes is moot: the
  neighbors it would withdraw from are the ones it lost.
- (b) The member holds the group backup by itself when isolated, as
  for a port.
- (c) The member holds the group backup by itself only when it is
  isolated and has also lost the CP. This is the partition of ADR
  0046: with the SCi in band the core cut takes the association with
  it, the CP promotes on member loss and the cut member stays active
  on the access side until its fault window. It trades that overlap
  against PPP sessions lost to a core blip during a CP outage, and
  belongs with ADR 0046 amendment point 10, deferred to M2.

#### 9. How fast the loss is read

- (a) As now: the edge of the last dynamic route, else the five
  second period.
- (b) A read also on the removal of a dynamic route once connected,
  no more than one a second: the protocol's own detection plus one
  vtysh read. A full table's churn costs one read a second at most.
- (c) Also 6.7.5.4's third technique: an instance none of whose
  interfaces has its port's link up is isolated at once, 0.3 s on
  this rig.

#### 10. The member that serves a group: one definition for every CP reader

- (a) The member the CP has asked: the configured active member when
  the CP has requested it ACTIVE, else the member the CP last
  requested ACTIVE and has not yet requested BACKUP. It is the
  reconciler's own decision, read from the placed Srg entities.
  Identical to today in every case but a hold. Journaled, so a CP
  that takes over knows it before any member reports. No ordering
  between the CPRi and the SCi matters. Under track-logical-port no
  member is requested ACTIVE and the configured leaf stands, as
  today.
- (b) The member that reports the group ACTIVE, the configured one
  when none or several do. The dataplane's own word, right under
  tracking too. Unknown to a CP that takes over until the members
  report, when a held group would be answered through the wrong
  member; and a punt from the new active member can reach the CP
  before its ACTIVE report on another stream, and would be dropped
  as another member's copy.
- (c) Requested first and reported under tracking. Two sources.

With (a) the hold of ADR 0066 point 4 is the reconciler not
requesting the change: the roles stay, the definition stays on the
member that holds the role, the waiting list names the group, the
member and its reason, and the next report that shows the member
ready lets the order run. The hold applies only while the member
that holds the role is itself UP: an operator moving a group off a
member that is DOWN or NOT_READY onto another that is not ready is
run as committed, since nothing is being protected. A hold ends when
the target is ready, when the operator commits the leaf back, or
when nobody reports the group ACTIVE any more (ADR 0066 point 5).
The Promoter's triggers are keyed on the same definition, so a fault
of the member that serves during a hold is still acted on.

### Decisions (Brandon, 2026-11-27)

Six questions through the question tool in two calls, the
recommendation taken every time; ADR 0067 records them.

1. DOWN when an instance that had connected in this life is lost,
   NOT_READY only while starting (option 5b). As built, "this life" is
   the dataplane's: a VPP that restarted under an active group is
   starting again and reports NOT_READY.
2. The serving member is the member the CP asked (option 10a), and
   the hold of ADR 0066 point 4 is built on it.
3. `promote-on-isolation`, default true (option 6a).
4. The member reports and acts on nothing by itself (option 8a).
5. No hold time (option 7a).
6. A read on the removal of a dynamic route, at most one a second;
   the port's link is left until the rig's six seconds are explained
   (option 9b). Explained with the code: the rig's ports are
   af_packet interfaces, which VPP keeps up without a carrier, so the
   tap and its routes stay for the OSPF dead interval; a DPDK port
   takes its tap down. Option 9c is not needed for it.

### Rule 9 and rule 10 answers for this section

- A second access protocol: nothing is per protocol. The pipeline
  core's one accessor changes its source; no frontend reads it.
- A second transport: the trigger reads a group's condition; the
  instance is whatever carries it.
- A non-VPP UP: it reports DOWN and NOT_READY by its own means or
  never does, and is never promoted away from on a signal it does not
  produce. The connected rule and its speed stay behind the routing
  driver interface.
- Hardcoded policy: the trigger is a leaf; no timer is invented.
- Resilience: the serving member under 10a is CP configuration plus
  journaled orders, so it survives a CP failover with no report; a
  backup member projects what it does now; the switchover both ways
  on ready members issues the same entities in the same order; the
  isolation trigger and the hold are the group's, with no
  protocol-specific path. The exit adds the cut of the active
  member's core on a two-UP group, both ways, and the held order.

### Exit for vbng #501

- internal/agent and internal/routing/frr: DOWN against NOT_READY by
  whether the instance had connected in this life; the read on a
  route's removal.
- internal/cp/access: the serving member as one function; the hold in
  `switchoverStates` with its waiting text; the Promoter's third
  trigger and its owed promotion; the leaf with its YANG revision.
- internal/cp/pipeline: `placement.active` from that function, the
  view refreshed when it moves, the load and the accounting fold
  across it.
- tests/43 or tests/03: the active member's core cut with its access
  up moves the group to the ready member within the loss budget; both
  cut, nothing moves; an operator's switchover onto a member that is
  not ready leaves the roles, names the wait, keeps a DHCP renewal of
  the group answered, and completes by itself; `overlap-switchover`
  does not skip the wait.
