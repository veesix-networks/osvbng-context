# Research note: operational state, the show surface and the operator's actions (step 7, the management plane's read side)

Written before implementation, per ADR 0024.

- Issue: vbng #224
- Phase 1 step or work package: step 7 (design/phase1-ipoe-plan.md), the next M1 step after work package 4
- Feeds ADRs: 0044 (operational state: sources, delivery, actions, readers)

## Question

Every component declared its `config false` tree (YM-11, YM-23) and
nothing fills it: gNMI Get with type STATE answers empty, a Get of a
`state` path under ALL answers empty, Subscribe watches the running
configuration alone, and the subscribers list, the lease blocks, the
RADIUS per-server counters, the pool occupancy, the group's per-member
state and every component's applied generation exist as schema and as
process memory with no path between them. An operator who wants to
know whether a subscriber is up reads the CP's log or runs `vppctl` on
a UP, which is what every lab suite does today (tests/osvbng.robot) and
what v0's 187 show paths were built to avoid. TR-459 R-58 and R-61
are MUSTs on the management interface; without step 7 the product
has configuration without observation, and the actions the handovers
deferred here (the clear of a session, a lease or a pending accounting
record; rfc8987 O-2 for the relay) have no surface at all. This note
reads the sources, ledgers the requirements, lists what exists and
what is built, and puts the open shapes to the ADR 0044 grill: where
each block's values come from, push or pull from the UP's reports, how
an action is expressed against the model, where the Prometheus reader
and the CLI sit.

## Sources read

- TR-459 (research/specs/tr-459.md): 5.3 Management Interface
  requirements, R-57 to R-63 (transactional configuration on YANG;
  operational state retrieval on a YANG data model, in XML via
  NETCONF, in JSON via RESTCONF as a SHOULD; publishing of state at a
  configurable cadence or on event on a YANG data model, via NETCONF,
  via RESTCONF as a SHOULD); 4.5.46 DBNG subscriber statistics (the
  two use cases, accounting and real-time collection for "displaying
  show command output in a terminal"; the push method on a timer and
  the polling method, the polling method required by both use cases
  and the push optional; the final report in the deletion response;
  "it is up to the DBNG-CP to elaborate the statistics received ...
  to formulate the correct reporting to the accounting and
  operational systems"); 5.4 R-95 to R-101 (query a particular
  session's statistics, use queries and reports for accounting and
  operational purposes, acknowledge periodic reports, the Stop after
  deletion aligned with the latest statistics). 6.8.1 is the PFCP
  Session Establishment Request (Create PDR, PDI, Create Traffic
  Endpoint); the UP's reports on our SCi are reports.proto, not PFCP
  (ADR 0006, 0010), so 6.8.1 binds nothing here beyond what 4.5.46
  says about when a report is sent.
- TR-459.2 (research/specs/tr-459.2.md): 5.4 Management Interface
  requirements are NAT pool and policy provisioning (R-39, R-40);
  section 6's note that prefix advertisement is provisioned through
  the Mi. Nothing on state beyond TR-459's.
- gNMI specification (research/specs/gnmi/gnmi-specification.md): 3.3
  Get and 3.3.1 the type field (CONFIG, STATE as the `config false`
  set, OPERATIONAL; unspecified returns all three); 3.4 Set (the
  order delete, replace, update; a transaction; nothing in 3.4 names
  `config false` paths as settable, and 3.3.1 defines STATE as "read-
  only data on the target"); 3.5 Subscribe (updates are independent,
  no aggregation unless the schema marks and the client asks, one
  leaf per Update); 3.5.1.2 SubscriptionList (mode, prefix,
  allow_aggregation, use_models, updates_only); 3.5.1.3 (a path that
  does not exist yet MUST NOT close the RPC); 3.5.1.5.1 ONCE,
  3.5.1.5.2 STREAM (ON_CHANGE with heartbeat; SAMPLE with
  sample_interval, suppress_redundant, heartbeat, the InvalidArgument
  for an unsupportable interval, 0 as the lowest supported;
  TARGET_DEFINED per leaf, event-driven leaves ON_CHANGE and counters
  SAMPLE), 3.5.1.5.3 POLL; 3.5.2.1 bundling (one timestamp per
  Notification; counters and events with precise timestamps MUST NOT
  be obscured by bundling); 3.5.2.3 (the Notification timestamp is
  the collection or event time; deletes for removed nodes, required
  in ON_CHANGE; sync_response; updates_only); 3.5.2.4 the behavior
  table (a path that does not exist yet sends nothing, UNIMPLEMENTED
  for an unimplemented path); 3.5.2.5 atomic containers.
- rfc8342 NMDA (research/specs/rfc/rfc8342.txt): 5.3 the operational
  state datastore (all `config true` and `config false` nodes; the
  value in use; what is not in use SHOULD be omitted; semantic
  constraints MAY be violated, syntactic MUST NOT; does not persist
  across reboots); 5.3.1 remnant configuration; 5.3.2 missing
  resources (configuration for an absent resource stays in intended
  and does not appear in operational); 5.3.3 system-controlled
  resources; 6.2 actions are invoked in the context of operational
  and the node MUST exist.
- rfc7950 (research/specs/rfc/rfc7950.txt): 7.14 the rpc statement,
  7.15 the action statement (tied to a container or list node, input
  and output, never under a keyless list).
- rfc8987 (research/specs/rfc/rfc8987.txt): 4.4 O-1 (view the active
  delegated prefixes with client identifier, next hop, connected
  interface, remaining lifetimes), O-2 (clear bindings for an
  individual lease, a client, or all bindings on a port), O-3 (time
  synchronization).
- OpenConfig style guide (research/specs/openconfig/openconfig-style-
  guide.md): modeling operational state (the config and state
  containers in every subtree); the oc-ext:telemetry-on-change
  marking in openconfig-interfaces.yang as the OpenConfig way of
  saying which leaves are event-driven (read for the TARGET_DEFINED
  option, not adopted).
- research/yang-modeling.md YM-11, YM-12, YM-22, YM-23 and the
  loader's two rules for `config false` lists (design/subscriber-
  management.md "The subscribers tree").
- research/runtime-state.md RS-7 and RS-14 (operational reads from
  derived in-memory state and the UP's reports, never a store scan),
  ADR 0031 points 4 and 9 (derived never stored; show output is out of
  the journal).
- ADR 0019 (operational state fed from component state, the journal,
  Redis and the UP's reports, served by gNMI Get and Subscribe; every
  component reports its applied generation), design/cp-config-and-
  reconcile.md "Reconcilers" (applied-generation and last diff size
  into operational state), "Operational state" (ON_CHANGE for events,
  SAMPLE for counters, Prometheus alongside), "Frontends" (the CLI is a
  client), migration steps 5 (custom resource) and 6 (Subscribe,
  applied-generation, the convergence assertion in the rig).
- ADR 0022 point 4 (the UP's applied generation, dataplane epoch and
  mirror generation in operational state as per-UP drift) and
  research/up-intended-state.md UPS-17 (a pending dataplane restart
  shown in the CP's operational state at step 7).
- ADR 0038 point 8 and design/routing.md "On-demand show" (peer detail
  as a show on the `osvbng-show` origin, never polled, never a control
  input), the pattern a UP-local read follows.
- design/subscriber-management.md "The subscribers tree" and "The
  journal's records"; design/pppoe-and-radius.md (the `pppoe` and
  `accounting` blocks fill at step 7; the per-server counters as the
  provider's Counters() until then; the clear of a session's
  accounting as the step 7 action); design/dhcpv6-ipoe.md and
  research/dhcpv6-ipoe.md DH6-214, DH6-215 (the `ipv6-lease` block;
  the clear is step 7's action); design/dhcpv4-relay-and-proxy.md
  "Counters" and "Open until the implementation" (the relay counters
  in Counters(); the per-server state leaves and the show of the
  transaction records are step 7's).
- The code at osvbng origin/main 053c456, surveyed for this note:
  internal/cp/gnmi (server.go:140-147 the STATE and OPERATIONAL Get
  stub, 160-162 a `config false` path answers empty; subscribe.go:
  46-86 ON_CHANGE as the diff of consecutive running trees on
  TopicConfigCommitted, 146-153 POLL Unimplemented, 240-242
  TARGET_DEFINED mapped to ON_CHANGE, 243-267 SAMPLE, heartbeat and
  the 1 s floor, 415-429 suppress_redundant; show.go:16-79 the
  `osvbng-show` origin), internal/cp/config (tree.go:368-370 writes
  into `state` refused; reconcile.go:49-58 `Driver.Status` "what a
  component reports into operational state (CFG-46)"; component.go:
  221-240 `Statuses()` and `Converged()` with no reader), the 14 YANG
  modules (the state-only leaves listed under "What exists" below),
  internal/journal (Replay per kind, no query API), internal/cp/
  pipeline (sessions, admissions, drops, stopping maps; accounting.go:
  88-105 and 341-420 the per-session fold of SessionStatsReport;
  pipeline.go:848 Counters(), 1507-1524 Sessions()), internal/cp/ipam
  (allocator.go:59-65 the indexes), internal/cp/aaa/radius
  (provider.go:216-237 Counters(), "the operator-visible form arrives
  with the state tree at step 7"), internal/cp/server.go (52-53,
  631-643 the last StatusReport per association republished as
  TopicUpStatus; 779-795 SrgOperational), internal/cp/bus/topics.go
  (five topics), api/proto/osvbng/up/v1 (reports.proto, sci.proto:
  94-105 StatsQuery and Action, srg.proto:92-125 SrgStatus and
  SrgAnnounce), internal/dataplane/vpp (client_srg.go:70-93 SrgDump
  reads name, vmac and is_active; the bng_srg counters in the binapi
  never cross the SCi), deploy/compose (gnmic 0.49.0 ad hoc in
  check.sh; no Prometheus, no gnmic container).
- The lab at the same commit, every observation the suites make:
  tests/common.robot (Execute VPP Command :134, the log readers
  :82-132), tests/osvbng.robot (the VPP CLI and log keywords cited in
  "Oracles" below), tests/tcpsyn.robot, tests/lib/show-cp.sh (the one
  gNMI Get, suite 12) and tests/lib/configure-cp.sh (gNMI Set).
- osvbng v0 at bbcf9e00: pkg/handlers/show (handler.go, paths/paths.go,
  subscriber/, interfaces/, ha/, qos/, dhcp/, system/), plugins/
  northbound/api (api.go, handlers.go), pkg/handlers/pagination,
  internal/subscriber/component.go, plugins/exporter/prometheus and
  pkg/telemetry (show.go, cardinality.go, metrics/shim.go), cmd/
  osvbngcli (api_client.go, shell.go, render_qos.go), pkg/handlers/
  oper (paths/paths.go, subscriber/clear.go, ha/switchover.go),
  internal/gateway/component.go, pkg/models/session.go, docs/
  architecture/TELEMETRY.md, v0 ADR 0009 (telemetry registry),
  tests/01-smoke/01-smoke.robot and tests/sessions.robot.
- Not read: gNOI (the OpenConfig operations services; no corpus copy,
  and the actions here are modelled in YANG, option 6); RESTCONF
  rfc8040 (deferred with NETCONF, OS-4); the Prometheus exposition
  format beyond what client_golang implements.

## Requirement ledger

Ledger ids OS-n. The gNMI mechanics the frontend already implements
for the configuration tree are CFG-26 to CFG-34 and CFG-46 in
research/config-datastore.md; the rows below are the same mechanics
applied to the `config false` trees plus what the state itself must
satisfy. `make ledger-check` enforces the shape.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| OS-1 | The Management Interface MUST support operational state retrieval based on a YANG data model: every `config false` node the schema declares is readable by gNMI Get (type STATE, OPERATIONAL and ALL) with its value in use | TR-459 R-58; gNMI 3.3.1 | done | internal/cp/gnmi TestGetStateOperationalAndAll; internal/cp/config TestStateAssemblyReExportsAndProviders (the providers of #228 and #229 fill the remaining subtrees) |
| OS-2 | The Management Interface MUST support publishing of state information at a configurable cadence (SAMPLE) or on event (ON_CHANGE) based on the YANG data model | TR-459 R-61; gNMI 3.5.1.5.2 | done | internal/cp/gnmi TestSubscribeStateOnChangeFromStateChanged, TestSubscribeStateSampleAndTargetDefined |
| OS-3 | Operational state retrieval and publishing in XML via NETCONF (MUST) | TR-459 R-59, R-62 | done | ADR 0061, vbng #443: get over the state assembly in XML, internal/cp/netconf TestOperations; tests/34-netconf "Get Returns The Subscribers With Their State" (retrieval, R-59); publication (R-62) with vbng #448: internal/cp/netconf TestPeriodicPush, TestOnChangePush; tests/35-netconf-notifications "A Periodic Push Carries The Subscribers Tree At Its Cadence" |
| OS-4 | Operational state retrieval and publishing in JSON via RESTCONF (SHOULD) | TR-459 R-60, R-63 | deferred | RESTCONF deferred with NETCONF (ADR 0019); gNMI JSON_IETF serves the JSON case today |
| OS-5 | Transactional configuration from the CP to the UPs on a YANG data model (MUST) | TR-459 R-57 | n/a | the configuration side, CFG-1 to CFG-48 and ADR 0019; listed because R-57 to R-63 are one section |
| OS-6 | The CP MUST be able to query the UP for the statistics of a particular session, and the polling method is required for both the accounting and the operational use cases | TR-459 R-95, R-97, 4.5.46 | done | internal/cp/pipeline TestStatsIntervalFoldsIntoThePush (the push on `stats-interval`), TestSubscribersCountersAreTheFoldedLastReport (a read sends no StatsQuery) |
| OS-7 | The CP MUST be able to utilize the periodic statistics reports for operational purposes: the last report of the forwarding member is the session's counters in the state tree, with the UP's collection time beside them | TR-459 R-99, R-115; gNMI 3.5.2.3 | done | internal/cp/pipeline TestSubscribersCountersAreTheFoldedLastReport; tests/04 and tests/11 "The Session's Counters Increase In The State Tree" |
| OS-8 | The CP MUST acknowledge periodic reports | TR-459 R-98 | n/a | the SCi stream carries the report; the acknowledgement is the transport's (ADR 0010); listed because 4.5.46 reads as one flow |
| OS-9 | Statistics in the state tree are the CP's elaboration of the UP's reports: one session has one counter set whatever member reported it, folded across a switchover as accounting folds it | TR-459 4.5.46 ("it is up to the DBNG-CP to elaborate the statistics"); ADR 0033 point 6 | done | internal/cp/pipeline TestSubscribersCountersAreTheFoldedLastReport (the block across a switchover and its fold) |
| OS-10 | A session's counters carry the time they were collected at, and the Notification timestamp of an update MUST be the collection or event time, never the send time | gNMI 3.5.2.3; TR-459 R-115 | done | internal/cp/gnmi TestCountersNotificationCarriesTheCollectionTime |
| OS-11 | STREAM ON_CHANGE over a state path: initial updates for every matching path, then only changes; heartbeat_interval re-sends regardless | gNMI 3.5.1.5.2; CFG-29 for the configuration tree | done | internal/cp/gnmi TestSubscribeStateOnChangeFromStateChanged |
| OS-12 | STREAM SAMPLE over a state path: every sample_interval, suppress_redundant and heartbeat honored, an interval below the floor refused with InvalidArgument, 0 the lowest supported | gNMI 3.5.1.5.2; CFG-30 | done | internal/cp/gnmi TestSubscribeStateSampleAndTargetDefined, TestSubscribeSampleAndErrors |
| OS-13 | A node removed from the state tree (a session ended, a lease released, a UP gone) MUST be signalled by a delete in ON_CHANGE; a list entry's removal MAY be one delete at the entry | gNMI 3.5.2.3; CFG-33 | done | internal/cp/gnmi TestSubscribeStateOnChangeFromStateChanged (one delete at the removed entry); internal/cp/config TestTreeDiffAtAndGraft |
| OS-14 | After the initial updates a sync_response true MUST be sent; with updates_only it is the first message | gNMI 3.5.2.3; CFG-34 | done | internal/cp/gnmi TestSubscribeStateOnChangeFromStateChanged, TestSubscribeStateSampleAndTargetDefined (updates_only) |
| OS-15 | A subscription to a syntactically valid state path that does not exist yet (a session not yet admitted, a UP not yet associated) MUST NOT close the RPC; the target monitors for its existence and sends updates when it appears | gNMI 3.5.1.3, 3.5.2.4 | done | internal/cp/gnmi TestSubscribeStateEntryThatAppearsLater |
| OS-16 | Updates MUST NOT aggregate values unless the schema marks the node and the client asks; one Update per leaf; several Updates MAY share one Notification when they share one collection time (a session's counters from one report) | gNMI 3.5, 3.5.2.1; CFG-32 | done | internal/cp/config TestTreeDiffAtAndGraft; internal/cp/gnmi TestSubscribeStateOnChangeFromStateChanged (one Update per leaf); internal/cp/gnmi TestCountersNotificationCarriesTheCollectionTime (the four leaves of one report share one Notification) |
| OS-17 | TARGET_DEFINED chooses per leaf: event-driven leaves ON_CHANGE, counters SAMPLE; a sample_interval in a TARGET_DEFINED request SHOULD be refused | gNMI 3.5.1.5.2 | done | internal/cp/gnmi TestSubscribeStateSampleAndTargetDefined |
| OS-18 | Get with type STATE or OPERATIONAL returns the `config false` set; type unspecified returns configuration and state together | gNMI 3.3.1 | done | internal/cp/gnmi TestGetStateOperationalAndAll (OPERATIONAL is the set without the re-exports, gNMI 3.3.1's "related to software processes"); internal/cp/config TestEncodeStateJSONFilters |
| OS-19 | A `state` container's re-exported configuration leaves are the values in use: the generation the owning component has applied, not the running generation while a reconcile is pending; configuration for a resource that is absent (a UP not associated) is omitted from operational | rfc8342 5.3, 5.3.2; ADR 0019 | done | internal/cp/config TestStateAssemblyReExportsAndProviders (the held generation, the unretained one); internal/cp/userplanes TestUserPlaneStateFromTheServer (no state for an unassociated UP) |
| OS-20 | Operational values never violate a syntactic constraint of the schema (type, range, pattern, hierarchy); a value that would is not returned and is counted | rfc8342 5.3 | done | internal/cp/config TestViewRefusesWhatTheSchemaRefuses (the refused value leaves no leaf; the provider's error is logged) |
| OS-21 | The operational state does not persist across restarts: the tree is rebuilt from the journal's replay and the UPs' reports, never stored | rfc8342 5.3; RS-7; ADR 0031 points 4 and 9 | done | internal/cp/config TestStateAssemblyReExportsAndProviders (nothing kept between two reads); tests/02-recovery The Tree Is Rebuilt After A CP Kill |
| OS-22 | Operational reads are served from derived in-memory state and the UP's last reports, never from a scan of the journal or Redis on the request path | RS-14; ADR 0019 | done | internal/cp/system TestComponentsStateFromDriverStatus (the drivers' status); internal/cp/userplanes TestUserPlaneStateFromTheServer (the server's last report) |
| OS-23 | Nothing in the state tree is a node-local identity: sessions by session id, circuits and ports by role name, UPs by logical name, groups by name; a dataplane handle never appears | rule 5; design/up-contract.md | done | internal/cp/pipeline TestSubscribersStateFromTheRecords; internal/cp/ipam TestLeaseBlocksFromTheRecords; internal/cp/ipoe TestDhcpBlocksFromTheEvidence; internal/cp/pppoe TestPppoeBlockFromTheEvidence; internal/cp/aaa/radius TestAccountingBlockFromTheContext |
| OS-24 | Every component reports the configuration generation it has applied and the size of its last diff into operational state; an instance is converged when every component reports the running generation and a last diff of zero | ADR 0019; design/cp-config-and-reconcile.md "Reconcilers"; CFG-46 | done | internal/cp/system TestComponentsStateFromDriverStatus; deploy/compose/check.sh (convergence over gNMI, migration step 6); tests/02-recovery The Tree Is Rebuilt After A CP Kill |
| OS-25 | Each UP's applied generation, dataplane epoch and mirror generation are in operational state so per-UP drift is visible | ADR 0022 point 4; StatusReport (reports.proto:75-89) | done | internal/cp/userplanes TestUserPlaneStateFromTheServer; tests/02-recovery The Tree Is Rebuilt After A CP Kill |
| OS-26 | A pending dataplane restart (a staged change the operator has not acknowledged) is shown in the CP's operational state | UPS-17; ADR 0022.4; CFG-45 | done | internal/cp/userplanes TestPendingDataplaneRestart; tests/02-recovery The Staged Commit Shows Pending Dataplane Restart Until Acknowledged (the UP reports the bit, ADR 0048 point 7; the restart acknowledges) |
| OS-27 | The operational state of every resilience group on every member (ACTIVE or BACKUP, condition, detail) and the requested state are in the state tree at the group, from the members' StatusReports | TR-459 R-33, R-119, 4.4; YM-22; ADR 0028 | done | internal/cp/access TestMembersStateFromTheReports, TestGroupStateChangedPerReport; tests/03 and tests/10 "The Members' Operational State Moves With The Switchover" |
| OS-28 | Every session entry carries its resilience group and its forwarding member, the one leaf that changes on a switchover | YM-22; ADR 0021 | done | internal/cp/pipeline TestSubscribersStateFromTheRecords; tests/03 and tests/10 "Every Session's Forwarding Member Moves With The Switchover" |
| OS-29 | The relay SHOULD implement an interface allowing the operator to view the active delegated prefixes with the client identifier, the next hop, the connected interface and the remaining lifetimes | rfc8987 4.4 O-1; DH6-214 | done | internal/cp/ipam TestLeaseBlocksFromTheRecords |
| OS-30 | The relay SHOULD provide a method for the operator to clear active bindings for an individual lease, a client, or all bindings on a port | rfc8987 4.4 O-2; DH6-215 | done | internal/cp/pipeline TestClearCircuitEndsSessionsAndReleasesBindings; internal/cp/ipoe TestIpoeClearCircuitEndsTheTransactions; tests/14 "The Circuit's Clear Releases The Relay Bindings" (a lease apart from its session is not cleared: an IPoE lease is the session, ADR 0044 point 8) |
| OS-31 | An action is tied to the node it acts on and is invoked in the context of operational state; the node MUST exist | rfc7950 7.15; rfc8342 6.2 | done | internal/cp/config TestLoaderKeepsActionsOutOfTheDataTree, TestComponentActionHandlers; internal/cp/gnmi TestActionRPCAuthAuditAndNotFound; tests/06 "The Cleared Session Is Deleted From The Tree ON_CHANGE" (a second clear is NotFound) |
| OS-32 | The operator's clear of a session runs the one terminate routine with cause Admin Reset and reports the outcome, never the intent | RS-12; rfc2866 5.10 value 6 (RAD-50); v0 defect 9 | done | internal/cp/pipeline TestClearActionEndsThroughTheRoutine, TestClearAccountingGivesUpStartOrStop; internal/cp/access TestAnnounceActionGoesToTheActiveMembers; tests/06 "The Operator's Clear Ends The Session With A Stop Carrying Admin Reset"; tests/13 "The Accounting Clear Gives Up A Pending Stop"; tests/03 "The Announce Action Sends The Group's Announcement" |
| OS-33 | Every operator action is audit-logged with the principal, the frontend, the target and the outcome | design/cp-config-and-reconcile.md "Datastore and transactions"; every state-changing action is audit-logged | done | internal/cp/gnmi TestActionRPCAuthAuditAndNotFound; tests/06 and tests/03 read the audit line of their action |
| OS-34 | A `osvbng:sensitive` leaf is read in state as it is in configuration (the state container re-exports it): as stored, by a principal that may write it | ADR 0061's amendment of 2026-12-02 (the redaction of design/pppoe-and-radius.md taken out, vbng #541); YM-11 | done | internal/cp/gnmi TestGetStateOperationalAndAll (the state re-export of the secret reads as stored) |
| OS-35 | Telemetry never blocks a writer: a slow subscriber holds up nobody and misses no entry, being handed each changed entry once however often it changed meanwhile (osvbng #866); a state provider is never called under a pipeline or component lock that a packet path waits on | ADR 0016 bus rule; internal/cp/subscription hub.go (the fan-out both frontends share, vbng #448) | done | internal/cp/subscription TestAStreamNobodyReadsCostsTheOthersNothing, TestEveryEntryOfAWaveReachesASlowStream (the fan-out never blocks the publisher; providers run on the reader's goroutine, design/operational-state.md "The provider contract") |
| OS-36 | Prometheus is a reader of the same state, not a second collection path: no polling loop of its own, no per-session series, every label a key of the model | design/v0-parity-plan.md "Cache, operational state, Prometheus"; ADR 0006; v0 ADR 0009 | done | internal/cp/metrics TestScrapeFamiliesAndLabels, TestNoSessionLabels, TestScrapeEqualsTheProviders, TestScrapeLint, TestNothingBetweenScrapes; internal/cp/pipeline TestSessionCountsGroupTheList; deploy/compose/check.sh (promtool and the session count against the tree); tests/04 "The Scrape Matches The Tree" |
| OS-37 | The CLI's show is a gNMI client over the model: no state computed in the CLI, no second read path | ADR 0019 "the CLI is a frontend"; v0 defect 8 | done | `internal/cli` (one Get of type STATE per table or tree, views and verbs as data); `TestTablesFromTheSchema`, `TestTreeInSourceOrder`, `TestViewsAgainstTheSchema`, `TestVerbsAgainstTheSchema`, `TestClientOverTLSWithToken`, `TestWatchLines`, `TestActionVerbs`; tests/01 "The CLI Lists The Sessions", tests/03 "The CLI Shows The Group's Members" |
| OS-38 | Counters a component keeps today in its Counters() map are leaves of its module's state with a type and a description, or entries of a keyed list where the set is open-ended; no string-keyed map crosses the Mi | YM-11; rule 9 | done | internal/cp/aaa/radius TestServerCountersAndDeadSince, TestRadiusDropsAndPolicyRefused; internal/cp/ipam TestPoolOccupancy; internal/cp/ipoe TestRelayServersState, TestFrontendCountersAndDrops; internal/cp/pppoe TestPppoeCountersAndDrops; internal/cp/pipeline TestCoreCountersAndDrops; tests/04 "The Pool's Allocated And Free Follow The Leases"; tests/11 "The Frontend's Counters And The Server's Count The Admission"; tests/13 "The Dead Server Shows dead-since And Its Counters"; tests/14 "The Relay's Per-Server Counters Count The Forward And The Reply" |
| OS-39 | A state value that is per UP and dataplane-specific (a plugin's drop reasons, a node's error counters) is not modelled in the CP's tree; it is read on demand from the UP through the `osvbng-show` origin as routing peer detail is | ADR 0038 point 8; rule 9 question 3 | done | internal/cp TestShowRoundTrip; internal/agent TestDataplaneShows; internal/dataplane/vpp TestSrgShow, TestPppoeShows, TestErrorsShow; tests/03 "The srg And errors Shows Answer On osvbng-show"; tests/10 "The PPPoE Shows Answer On osvbng-show" |
| OS-40 | A member that holds a group BACKUP shows every session of the group with the same leaves as the active member, the forwarding member naming the active; the tree has no active-only view | ADR 0021; ADR 0031 point 10; v0 defect 6 | done | internal/cp/pipeline TestSubscribersStateFromTheRecords (a backup member's view is the same tree); tests/03 "Every Session's Forwarding Member Moves Back" |

## What exists and what is built

Declared and unfilled, at osvbng 053c456:

- The subscribers list (osvbng-subscriber-management.yang:463-478) with
  `subscriber-state` (319-405: id, access-protocol, status, circuit,
  resilience-group, forwarding-member, mac-address, username,
  subscriber-profile, aaa-policy, service-profile, ipv4-address,
  established-at, counters in-octets, in-packets, out-octets,
  out-packets) and its augments: `ipv4-lease` and `ipv6-lease` with
  `ia-na` and `ia-pd` (osvbng-ipam.yang:426-440), `dhcpv4` and `dhcpv6`
  (osvbng-ipoe.yang:598-606), `pppoe` (osvbng-pppoe.yang:392-394),
  `accounting` (osvbng-radius.yang:451-455: session-id, state,
  username, interim-interval, terminate-cause).
- The RADIUS server group's `refused` and `queue-overflow`, the
  server's `dead-since` and thirteen counters, the policy's `refused`
  (osvbng-radius.yang:87-100, 179-230, 303-312).
- The pools' `allocated` and `free` on ipv4, ipv6 and pd pools
  (osvbng-ipam.yang:306-316).
- Every `state` container that re-exports its `config` (every module;
  the loader enforces the pair).
- `Driver.Status{Generation, Desired, LastDiff, LastError, LastRun,
  Runs, Failures}` per component (reconcile.go:49-58), computed on
  every run, read by nothing.
- gNMI Subscribe ONCE and STREAM (ON_CHANGE, SAMPLE, heartbeat,
  suppress_redundant, updates_only, the floor) over the configuration
  tree; Get with defaults and redaction; the `osvbng-show` origin with
  three routing shows.
- On the SCi: SessionStatsReport on the session's stats interval
  (min of the interim and the idle timeout, accounting.go:188-194),
  StatsQuery, the final report before a deletion; StatusReport with
  ports, network instances, applied generation, dataplane epoch,
  mirror generation and every group's SrgStatus, kept per association
  and republished on the bus; Action with SrgAnnounce, never sent.

Not declared, built at this step:

- A path from component memory to the `config false` nodes (no state
  tree, no view, no provider interface exists; writes into `state` are
  refused by the tree and that stays so).
- Get of type STATE and OPERATIONAL (stubbed empty), ON_CHANGE driven
  by anything but a commit, TARGET_DEFINED per leaf, POLL (deferred,
  CFG-31; unchanged here).
- The group's operational leaves per member and the requested state;
  the UP's association, capabilities, convergence and epoch leaves;
  the port's link state; `system/components` with the applied
  generation; the pending dataplane restart.
- The relay's per-server counters (osvbng-ipoe.yang:218 promises them)
  and the frontends' and the pipeline's counters as leaves.
- The actions, their invocation and their audit log.
- A Prometheus reader (none on the CP or the UP), a CLI (none in
  cmd/), a gNMI client in the lab (gnmic is run ad hoc from a
  container by two shell helpers).

## Options the spec leaves open, and the choice

TR-459 says the state is on a YANG model, retrievable and published
on cadence or on change, and that statistics are the CP's elaboration
of the UP's reports; gNMI says how a subscription behaves; NMDA says
what "in use" means. None of them says where a value lives between the
component that owns it and the frontend that serves it, whether a show
pulls the UP or reads the last push, how an operator's action is
expressed, or where Prometheus and a CLI sit. These are the ADR 0044
questions, put to Brandon through the question tool with the
recommendation stated first. Decided 2026-10-25 in the ADR 0044 grill
(three rounds, twelve questions, every recommendation taken): option 1
(b) providers and no second tree; 2 (b) the owner's `state.changed`
event with TARGET_DEFINED by the `counters` name; 3 (a) the last push
with the `stats-interval` leaf; 4 (b) the UP's counters as `osvbng-show`
pass-throughs; 5 the four actions; 6 (a) YANG `action` nodes invoked by
one Action RPC on the mi service; 7 (a) the metrics component; 8 (a)
the gNMI-client CLI with named views as data; 9 `system/components`
and the user-plane drift leaves; 10 (c) named leaves plus a drops list;
11 (a) gnmic in Robot keywords; and six implementation issues in the
order ADR 0044 lists. The decision stands in ADR 0044.

1. **Where the state tree lives.** (a) A second tree held by the
   config component, every component writing its subtree on every
   change (a state datastore mirroring the config one; Subscribe
   diffs it as it diffs running); (b) no second tree: each component
   registers a state provider for the subtrees its module declares
   (`Provide(prefix Path) (*Tree, error)` building the subtree from
   its derived memory on each call), the frontend assembles a Get or
   a sample by calling the providers whose prefix the request covers,
   and the re-exported configuration leaves of every `state` container
   are rendered by the config component itself from the generation
   the owning component reports applied (OS-19), so no component
   writes a re-export by hand; (c) components write leaves into the
   frontend's cache. Against (a): 48k sessions times a stats report
   each means a write storm into a tree that nothing reads most of
   the time, and it is a second store of what the pipeline already
   holds (RS-7). Against (c): the cache becomes v0's cache with its
   staleness and its second truth (v0 defect 1). Recommendation: (b).
   It is RS-14 made literal: a read computes from what the owner
   holds, at the moment of the read, and the component keeps one
   structure, the one it already has.
2. **How ON_CHANGE learns of a state change.** (a) The frontend
   subscribes to the existing bus topics (session events, UP status,
   stats, commits) and re-reads the affected subtree; (b) the owning
   component publishes one `state.changed` event after it has updated
   its memory, carrying the changed path prefix (an entry's path for a
   session, a group's path for a role change, a component's path for
   an applied generation), and the frontend re-reads that prefix
   through the provider and emits the diff against what that stream
   last sent for the prefix, or a delete when the prefix is gone;
   (c) the component publishes the leaf values themselves. Against
   (a): the frontend would race the owner (a stats event arrives
   before the fold that uses it) and would have to know every
   component's topics, against rule 6. Against (c): the component
   learns gNMI's encoding. Recommendation: (b); the event is small,
   the read is one entry, and a slow stream reads each entry once
   when it gets there (OS-35).
   Counters are a change like any other under ON_CHANGE (a stats
   report changes four leaves at the report cadence); TARGET_DEFINED
   maps a `counters` container to SAMPLE and everything else to
   ON_CHANGE (OS-17), a convention of the container's name, not a
   schema extension, since every counter block in our modules is
   named `counters`.
3. **Counters: the last push, or a pull on read.** 4.5.46 makes the
   poll required and the push optional and names "show command output
   in a terminal" as a polling use. (a) The tree serves the last
   SessionStatsReport of the forwarding member, folded across a
   switchover as accounting folds it (OS-9), with `collected-at`
   (the UP's clock, R-115) beside the four counters; no read ever
   touches the SCi; (b) a Get or a sample of one session's `counters`
   sends a StatsQuery and waits (15 s, as the routing show does);
   (c) both: the tree serves the last push, and a `osvbng-show`
   query refreshes one session on demand. Against (b): a SAMPLE
   subscription over the subscribers tree would query every session
   on every tick, which is the 10 s polling loop v0 paid for (defect
   2) moved to the SCi. Recommendation: (a) for step 7; the
   Notification timestamp says how old the value is (OS-10) and the
   cadence is the operator's. The cadence today is min(interim, idle
   timeout), so a session with neither has no report and an empty
   `counters` container (honest under rfc8342 5.3, "not in use").
   Sub-question: add `stats-interval` to the service profile
   (seconds, default 60, floor 10) as the operational cadence folded
   into the UP's interval beside the two it has, or leave counters
   absent for a session without accounting and without an idle
   timeout. Recommendation: add the leaf; an operator who turns
   accounting off still wants to see traffic, and one leaf with a
   default is cheaper than a show that polls.
4. **UP-local counters.** The suites read `show bng srg` (Announced,
   Pending, NA sent), `show errors` rows, the echo and keepalive
   counters of `show bng_pppoe sessions`, the backup gate of `show
   bng_pppoe interfaces`. (a) Carry them over the SCi in StatusReport
   or a new report and model them in the CP's tree; (b) leave them on
   the UP and serve them through the `osvbng-show` origin as a pass-
   through of the driver's dump, one show per dataplane concern
   (`srg`, `sessions`, `errors`) keyed by user-plane, as routing peer
   detail is (ADR 0038 point 8); (c) a gNMI server on the UP agent for
   UP-local state. Against (a): every row is VPP's vocabulary (a node
   name, a plugin counter), which rule 9 question 3 forbids in the
   model, and the CP has no decision to make on any of them. Against
   (c): a second Mi endpoint per UP for M1, with its own auth and
   TLS, for a debugging read. Recommendation: (b). The CP's tree
   models what the CP owns or decides on (sessions, leases, groups
   and their members' reported state, UP association and convergence,
   ports' link); the dataplane's own counters are a show. The lab's
   checklist (Oracles) marks each read as modelled or show.
5. **Which actions, at which nodes.** The deferrals name: the clear
   of a session, of a lease, of a STOP_PENDING or START_PENDING
   accounting context; rfc8987 O-2's three scopes (a lease, a client,
   all bindings on a port); SrgAnnounce from the CP (ADR 0035 point 3
   mentions a PPPoE re-announce beside it). Candidates, each a YANG
   `action` on the node it acts on: `subscribers/subscriber[id]/clear`
   (the one routine, cause Admin Reset; O-2's "individual lease" and
   "client" for a session that holds the binding), `access/circuits/
   circuit[id]/clear-sessions` (O-2's "all bindings on a port": every
   session of the circuit through the routine), `subscribers/
   subscriber[id]/accounting/clear` (give up a pending Start or Stop
   and delete the context, logged), `access/resilience-groups/
   resilience-group[name]/announce` (the SrgAnnounce Action the SCi
   already carries). Not an action: a switchover (it is the
   `active-member` leaf, a commit), a stats refresh (option 3),
   a lease clear apart from its session (an IPoE lease is the
   session; a proxy or relay binding with no session is cleared
   through the circuit's clear, which releases the records the
   circuit holds). Recommendation: the four above.
6. **How an action is invoked.** gNMI has Get, Set and Subscribe and
   no operation verb; OpenConfig puts operations in gNOI, outside the
   model. (a) Model each action as an rfc7950 `action` on its node
   (the schema is the one description, Capabilities advertises it,
   NETCONF at M2 invokes it natively per rfc8342 6.2) and invoke it
   over our own `osvbng.mi.v1` gRPC service, an `Action(path, input
   JSON) (output JSON)` RPC beside the transaction verbs ADR 0019
   already gives that service, authenticated as gNMI is, audit-logged
   (OS-33), the CLI deriving the verbs from the schema; (b) a gNMI
   Set delete on the `config false` entry as the clear; (c) a `config
   true` intent tree (`operations/clear[session]`) committed like
   configuration; (d) gNOI-shaped services per action family. Against
   (b): the entry is read-only data (gNMI 3.3.1), the tree refuses
   writes into state by design, and a delete carries no cause and no
   scope. Against (c): an operation is not intent, it has no steady
   state to reconcile and would leave entries to garbage-collect.
   Against (d): a proto per action with no schema, and the CLI cannot
   derive anything. Recommendation: (a). The model stays the only
   surface (YM-23) and the gRPC verb is one RPC.
7. **The Prometheus reader's place.** (a) A `metrics` component in the
   CP serving `/metrics` on its own listener, collecting on scrape by
   calling the same state providers (no loop of its own), exporting
   aggregates and per-key gauges and counters whose labels are the
   model's list keys above the session (user-plane, resilience-group,
   network-instance, pool, server-group and server, access-protocol,
   status, circuit never by default), never a per-session series;
   (b) no reader in the CP: the chart runs gnmic with its prometheus
   output subscribed to the state paths; (c) the UP agent exports
   too. Against (b): a second process and a mapping file the
   operator maintains, for metric names we would rather own; it
   remains a fine choice for an operator who wants per-session series
   at their own cost, and nothing here prevents it. Against (c): the
   UP's counters are a show (option 4) and its health is the CP's
   StatusReport. Recommendation: (a), small, scrape-driven, bounded
   cardinality by construction (v0 ADR 0009's 192k-series incident
   and its 117 percent CPU at 48k subscribers are the two numbers
   that decide it).
8. **The CLI.** (a) `cmd/osvbng`, a gNMI client: `osvbng show <path>`
   renders a Get or a Subscribe ONCE as a tree, or as a table when
   the path is a list (one row per entry, the entry's `state` leaves
   as columns, from the schema); a short set of named views
   (`subscribers`, `srg`, `user-planes`, `pools`, `radius`,
   `components`) as column selections declared as data in the CLI,
   never logic; `osvbng watch <path>` streams ON_CHANGE; `osvbng clear
   subscriber <id>`, `osvbng clear circuit <id>`, `osvbng announce
   <group>` call the Action RPC; the configuration verbs come later
   over the config service (ADR 0019); (b) a REPL with completion from
   the schema. Recommendation: (a) first; (b) when configuration
   lands in the CLI. Table rendering derives from the schema so a
   new module's list needs no CLI code (rule 6).
9. **Where the applied generation and the UP's drift live.**
   `system/components/component[name]/state` with applied-generation,
   desired-generation, last-diff-size, last-error, last-run-at,
   runs, failures (Driver.Status as it is), and `system/state/
   converged`; `user-planes/user-plane[name]/state` gains associated,
   association-epoch, dataplane, capabilities (the Hello's), applied-
   generation, dataplane-epoch, mirror-generation, last-audit-clean,
   last-audit-at, pending-dataplane-restart (UPS-17: true while a
   staged change awaits the acknowledgement); `ports/port[name]/state`
   gains link-up and speed-mbps. Recommendation: as stated; the only
   question is whether the components list sits under `system` or
   each module exposes its own `applied-generation` leaf at its root.
   Recommendation: `system/components`, one place to read
   convergence.
10. **Counters() maps into the model.** (a) Every key becomes a named
    leaf under the owning node's `state` (a server's counters under
    the server, the relay's per-server counters under a new `servers/
    server[address]/state` list in the ipoe profile, a frontend's
    refusals under the frontend container's `state/counters`); (b) a
    generic `counters/counter[name]/value` list per module; (c)
    named leaves for the closed sets and a `drops/drop[reason]/state/
    count` list for the open-ended discard reasons (a reason is a
    short string the code already uses). Against (b): the model says
    nothing. Recommendation: (c); the Counters() methods retire into
    the providers, and the description of every leaf is the counter's
    meaning the code comment holds today.
11. **The lab's gNMI client.** (a) gnmic from the pinned container as
    today, wrapped in Robot keywords (`Subscribe Once`, `Get State`,
    `Wait For State`) in a new tests/gnmi.robot; (b) the product's
    CLI in the lab. Recommendation: (a) for the show-path checklist
    (the oracle must not be the product), (b) added as its own case
    when the CLI lands.

## v0 behavior and audited defects

osvbng v0 at bbcf9e00. v0's state surface was a path-keyed registry of
187 show handlers (`pkg/handlers/show/handler.go:43-47, 82-120`,
`pkg/handlers/show/paths/paths.go`) behind one REST plugin (`GET
/api/show/{path}`, `POST /api/exec/{path}`, `plugins/northbound/api/
api.go:236-272`), a plaintext gRPC gateway over the same registry
(`internal/gateway/component.go:62-63, 87-108`), a Prometheus exporter
fed by a telemetry registry that polled about 40 show handlers every
10 s (`pkg/telemetry/show.go:116-119, 131-205`), and a CLI generated
from the OpenAPI document (`cmd/osvbngcli/api_client.go:101-130`).
Eight operator actions behind `POST /api/exec` (`pkg/handlers/oper/
paths/paths.go:14-24`). The defects, each with the row above that
forbids its return:

1. **No single source; state computed in handlers.** Session lists
   and counts rescanned and re-decoded every cache blob per request
   (`internal/subscriber/component.go:110-174, 252-313`) and again
   every 10 s for telemetry (`pkg/handlers/show/subscriber/stats.go:
   15`); the HA views assembled from manager getters per request
   (`pkg/handlers/show/ha/srg.go:37-63`); `ha.srg.state` kept
   handler-private history to emit stale tuples (`ha/srg_state.go:
   47-74`). OS-22, option 1.
2. **Per-request dataplane walks.** `interfaces` joined ifmgr and the
   stats segment per call (`show/interfaces/summary.go:30-74`),
   `qos.scheduler` dumped every scheduler by binapi per call
   (`qos/scheduler.go:29-40`), `ha.srg.counters` a binapi multi-dump
   (`ha/counters.go:38-43`); one handler had a 1 s TTL (`system/
   dataplane/interfaces.go:24-27`). v0 ADR 0009 records 117 percent
   CPU at 48k subscribers. OS-22, OS-36, option 3 (a).
3. **Node-local identities on the wire.** `IfIndex` and
   `AccessIfIndex` on the session models (`pkg/models/session.go:
   47-48, 165-166`), `sw_if_index` in interface views (`interfaces/
   types.go:24, 62, 71`) and as a Prometheus label per session
   (`pkg/southbound/sessions.go:101-111`); the CLI named interfaces
   `if<index>` when the name was missing (`render_qos.go:215`). OS-23.
4. **Wrong decode.** `GetSession` decoded every session as an IPoE
   session, mis-reading PPPoE and L2TP (`component.go:176-199`), fixed
   by a second method. Typed records with a protocol arm (ADR 0031)
   and the schema's augments make the shape per protocol.
5. **No per-session counters in any show path**; accounting read
   per-interface VPP counters and detected VPP-restart regressions
   itself (`internal/aaa/accounting.go:243-264`); telemetry counters
   reset with the process. OS-7, OS-9 (the fold is accounting's, the
   tree reads it).
6. **Active-only views.** `ha.sync` populated only when the SRG was
   active (`pkg/ha/manager.go:895-905`); a standby's synced sessions
   sat in `ha_synced_*` namespaces no show listed. OS-40.
7. **Two unauthenticated surfaces** (REST and the gRPC gateway). One
   surface here, gNMI and the mi service behind the same token and
   TLS (ADR 0019).
8. **Three timings of one fact.** The CLI regrouped in the client
   (`render_qos.go:192-231`), the exporter saw a 10 s-old poll, the
   API a fresh scan. OS-36, OS-37.
9. **Fire-and-forget actions.** `subscriber.session.clear` scanned,
   published a terminate event per match and returned `terminated: N`
   as intent (`oper/subscriber/clear.go:50-77`, `component.go:
   315-325`). OS-32.
10. **Semantics drift in counts.** L2TP sessions not counted as PPP;
    only two states tallied (`component.go:285-303`). The `status`
    enumeration and `access-protocol` identity are the model's, and
    the Prometheus count is the same provider's answer.

What v0 had right and is carried: a registry keyed by path (ours is
the schema), the exporter as a reader of state rather than a
collector (ours by construction), a cardinality guard (`pkg/
telemetry/cardinality.go:12-25, 51-68`; ours is structural: no
session key is ever a label), the clear action with cause
"admin-clear" (ours Admin Reset through the one routine), and the
187 paths as the checklist of what an operator asks (design/
v0-parity-plan.md "Cache, operational state, Prometheus, show
commands"). The REST suite 01 read (`tests/01-smoke/01-smoke.robot:
54-72`, `tests/sessions.robot:18-27, 60-74`: the sessions list, its
count, which entries hold an IPv4 or IPv6 address) is the first
show-path case of the exit below.

## Oracles and real equipment

- **gnmic 0.49.0** (`ghcr.io/openconfig/gnmic`, pinned in deploy/
  compose/check.sh:19 and tests/lib/show-cp.sh) is the gNMI oracle:
  `get --type state`, `subscribe --mode once`, `subscribe --stream-
  mode on-change --heartbeat-interval`, `subscribe --stream-mode
  sample --sample-interval --suppress-redundant`, `-e json_ietf`. Its
  prometheus output is the external alternative of option 7 (b) and
  is not used.
- **Prometheus**: `promtool check metrics` on the scrape as the format
  oracle; a scrape in the compose rig and the lab compared against
  the same provider's gNMI answer.
- **The show-path checklist.** Every observation the lab makes today,
  from tests/osvbng.robot, tests/tcpsyn.robot and the suites at
  053c456, and where it reads from after step 7. "Model" names the
  tree path the Robot case reads over gNMI; "show" names a `osvbng-show`
  pass-through of the UP's dump (option 4); "stays" means the read
  stays a dataplane or oracle read because it proves the dataplane,
  not the CP.

| Read today (keyword, file:line) | Fields | After step 7 |
| --- | --- | --- |
| `show bng_ipoe sessions` (Sessions In VPP osvbng.robot:105, IPv6 Sessions In VPP :122, PD-Only :326 of suite 15) | count per prefix and VRF, IA_NA, PD | model: `subscribers/subscriber[id]/state` status ESTABLISHED, forwarding-member, ipv4-address, ipv6-lease ia-na and ia-pd, and the circuit's network instance; the VPP read stays in one dataplane case per suite (the entity is on the member) |
| `show bng_ipoe sessions` counters (IPoE Session Counters :149, RX/TX/RX6 sums :416, :604, :365, RX6 of one session :375) | rx, tx, rx6 packets | model: `subscribers/subscriber[id]/state/counters` (in-packets, out-packets, in-octets, out-octets; both families summed as accounting sums them, RAD-47) with collected-at; the sub-second activation cases of tests/03 stay on the VPP read (the report cadence is seconds, the assertion is milliseconds) |
| wire identity and clamp (tcpsyn.robot:50, :60, :71) | client and local MAC, mss, mtu | stays (the frames are crafted from the dataplane's view; the clamp values also appear as the service profile's applied `tcp-mss-clamp/state`) |
| `show bng_pppoe sessions` count and addresses (:193, 06ppp:78, 13rad:99) | count, address, vrf, same id on both members | model: `subscribers` filtered by access-protocol PPPOE; `pppoe/state` block (session id, negotiated MRU, the peer's link-local, SLAAC prefix and PD from the lease blocks) |
| echo, keepalive, activation echo counters, magics, backup gate (:221, :231, :269, :302, :278, :256, :264) | sent, missed, answered, events, gate | show: `osvbng-show:/pppoe-sessions[user-plane=..]` and `pppoe-interfaces` pass-through (option 4); the magics stay a VPP read (restart identity) |
| `show bng srg` (:311, :324, :329, :334, :341) | state, Announced, NA sent, Pending, NA replied, NA backup | model for the state: `access/resilience-groups/resilience-group[name]/members/member[user-plane]/state/operational-state` and `condition` as the CP last heard; show for the counters: `osvbng-show:/srg[user-plane=..]` |
| `show bng srg ra` (:794) | RA multicast per link | show |
| `show errors` rows (:159, :168, :246 and the direct regexps) | node error counts by reason | show: `osvbng-show:/errors[user-plane=..]`; the cases that prove a drop reason stay on the show (dataplane behavior) |
| `show ip fib`, `show ip6 fib` (:77, :563, :572) | prefix present, DPO | stays (the FIB is the dataplane) |
| `show interface` (:431, :438) | sub-interface exists, parent rx frames | model for the circuit's presence (the circuit's applied `state` and the UP's applied generation); stays for the frame counter |
| CP log "up status" (SRG State :57, SRG Condition :681, Port Link :697) | srg-1 ACTIVE or BACKUP, UP or DOWN, access0 up or down | model: the member's `operational-state` and `condition` above; `user-planes/user-plane[name]/ports/port[name]/state/link-up` |
| CP log punt (:91) | punts per logical UP and AC | model: `user-planes/user-plane[name]/state/counters/punts` and the circuit's `state/counters/punts` (a pipeline counter today) |
| CP log audit clean (:41, :49), component converged (:53), UP apply lines | generation per component and UP | model: `system/components/component[name]/state/applied-generation`, `system/state/converged`, `user-planes/user-plane[name]/state/applied-generation`, `last-audit-clean` |
| CP log session committed, installed, ended with cause, ended on the up, idle timeout, keepalive timeout dropped | lifecycle and cause | model: `status`, `established-at`, the ON_CHANGE delete of the entry; the cause rides the `accounting/state/terminate-cause` until the entry is deleted; the log lines remain the record of why |
| CP log session stats (13rad:211) | rx_packets of the final report | model: the counters block before the delete; the Stop's attributes in the RADIUS detail file remain the accounting oracle |
| CP log sessions restored, leases restored | counts | model: `system/components/component[name]/state` of the pipeline and ipam components (restored, withdrawn) |
| CP log dhcp and dhcpv6 reply, nak, release, relayed, relay dropped, admission refused and the reasons | per-message outcomes | model for the counters: the ipoe profile's `state/counters` and the relay's per-server list; the log lines remain the per-transaction record and the suites keep reading them where the assertion is one transaction's outcome |
| CP log radius access accepted, rejected, accounting acknowledged, server dead or alive | per-request outcomes, liveness | model: the server's `state` counters and `dead-since`, the group's `refused` (the leaves exist); `accounting/state/state` on the session |
| UP log vpp punt attached, dataplane epoch, dataplane adopted, cp connectivity fault, association capabilities, srg announced, routing configuration reloaded | UP lifecycle | model: `user-planes/user-plane[name]/state` associated, dataplane-epoch, capabilities, mirror-generation; the UP's own log remains the record of its adoption |
| vtysh on the UP, frr-reload delta, PIDs, the RADIUS detail file, Kea logs | routing and oracle state | stays (routing shows are already on `osvbng-show`; the rest are oracles) |
| gNMI today: Set (configure-cp.sh), one Get on `osvbng-show` (show-cp.sh, suite 12) | - | the keywords of tests/gnmi.robot replace the two shell helpers |

- **Scale as the oracle.** A ONCE subscription over `subscribers` at
  48k sessions is about 1.5 million Updates streamed; a Get of the
  same is one GetResponse (gNMI 3.3.3 warns of it). The provider
  builds entries lazily per request; the compose rig's convergence
  check and a unit benchmark over a synthetic 50k-session pipeline
  bound the cost before the lab does.

## No-lock-in and resilience answers

- **A second access protocol** adds a block to the subscriber's
  `state` by augment (the extension recipe, YM-20) and a provider for
  it; the subscribers list, the actions and the readers touch no
  protocol. The clear runs the one routine, which every frontend
  already ends through (RS-12).
- **A second transport** changes nothing: a session names its circuit
  and the circuit its handover; no tag or port appears at the
  subscriber.
- **A non-VPP UP** reports the same StatusReport and
  SessionStatsReport; the CP's tree models those alone (option 4),
  and the dataplane's own counters are a show whose answer is the
  driver's, as the routing show's answer is FRR's.
- **Hardcoded policy:** the sample floor, the stats cadence and the
  redaction are leaves or flags with stated defaults; metric
  cardinality is structural, not a threshold; the actions carry the
  cause the spec defines.
- **Resilience (rule 10):** every member of a group holds every
  session, and the tree shows every session once with its forwarding
  member (OS-28, OS-40); a switchover changes one leaf per session
  and the members' `operational-state`, emitted ON_CHANGE from the
  StatusReport that reports it; the counters fold across the move as
  accounting folds them (OS-9), so a graph does not dip. CP failover
  rebuilds the tree from the journal's replay and the UPs' first
  reports (OS-21); a subscriber that reconnects to the new CP gets
  the initial updates and a sync_response, as gNMI defines. Nothing
  in the tree is per UP except what is keyed by the UP's logical
  name.

## Exit

- Unit: the provider interface and the frontend's assembly (Get of
  type STATE and ALL over a provider, ONCE, ON_CHANGE from a
  `state.changed` event with the initial sync and a delete on
  removal, SAMPLE with the floor and suppress_redundant, TARGET_
  DEFINED per leaf, a subscription to an entry that appears later);
  the re-export from the applied generation (OS-19); redaction of a
  sensitive leaf in state (OS-34); every component's provider against
  its own memory (the pipeline's subscribers with every block, ipam's
  pools and leases, radius' servers, access' groups and members,
  userplanes' association and drift, config's components and
  convergence); the Action RPC with the audit line and the outcome;
  the metrics collector's names, labels and the absence of any
  session label; the CLI's table rendering from the schema.
- Compose rig: `make rig-check` gains the convergence assertion over
  `system/components` (migration step 6) and a Prometheus scrape.
- Lab: tests/gnmi.robot (gnmic keywords); the show-path checklist as
  Robot cases, one per "model" row above, replacing the CLI greps
  where the fact is the CP's: suite 01's sessions count and family
  presence over gNMI (v0 suite 01's read), tests/03 and tests/10 with
  the members' `operational-state` and every session's `forwarding-
  member` moving across the switchover (ON_CHANGE observed by gnmic
  during the move), tests/04 and tests/11 with the counters block
  increasing, tests/06 with the clear of a session ending it with a
  Stop whose Acct-Terminate-Cause is Admin Reset (6) in the RADIUS
  detail file and the entry deleted ON_CHANGE, tests/14 with the
  circuit's clear-sessions releasing the relay bindings (O-2),
  tests/13 with the radius server's `dead-since` and counters,
  tests/02-recovery with the tree rebuilt after a CP kill and
  `pending-dataplane-restart` true after a staged commit; a scrape of
  `/metrics` in one suite compared to the tree.
