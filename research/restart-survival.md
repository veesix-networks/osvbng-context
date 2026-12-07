# Research note: restart survival (CP restart, a UP restart inside its group, both)

Written before implementation, per ADR 0024.

- Issue: vbng #270
- Phase 1 step or work package: step 9 of design/phase1-ipoe-plan.md
  ("restart survival (CP restart with lease takeover, one UP restart
  inside the group, both) with the journal and UP epochs", suites 32
  and 15), the last open item of phase 1
- Feeds ADRs: ADR 0046 (R-174 by group membership, promotion on
  member loss, R-173 deletes the groups, counter resets by dataplane
  epoch); amends ADR 0026 and ADR 0033
- Implementation issues: vbng #272, #273, #274, #275; research #276

## Question

Three things can restart under a live subscriber: the CP, one UP of a
resilience group (its agent, its VPP, or the whole member with or
without its mirror), and both at once. Each must keep every subscriber
online that the specification lets us keep, and end cleanly, with its
accounting, every one it does not. Pieces exist: the journal and
Restore on the CP (ADR 0011, 0031), the UP's mirror and adoption (ADR
0022), state epochs and fault windows (ADR 0026), the accounting
lifecycle with STOP_PENDING and the baseline fold (ADR 0033), and
suites 02, 09, 13 and 14. Nobody had set out from the specs what each
restart must preserve on the two-UP group, for every session kind, and
where the code falls short. It falls short in four places (ADR 0046
context): one member's state loss or fault drops every session of the
shard, a dead active member is never switched away from, R-173 leaves
the groups and their prefixes behind, and a counter reset the CP did
not see is never folded. Phase 1 cannot close until those are fixed
and proven on the two-UP group with v0 15 and 32 as the yardstick.

## Sources read

- TR-459 Issue 2 (research/specs/tr-459.md): 4.4 intro (the CP is the
  authoritative source of subscriber state; cold standby inherent),
  4.4.1 (backup state, offloaded control packets), 4.4.3, 4.4.4,
  4.4.5 (the nine switchover triggers: 2 "Failure of an entire
  DBNG-UP", 9 "Long connectivity fault detected by the DBNG-CP", and
  "In all of the cases above, the DBNG-CP can take the action to
  change the active/backup status"), 4.4.6, 4.4.7, 4.4.9, 4.4.10,
  4.4.10.1, 4.4.11; 4.5.47.1 to 4.5.47.4 (the 4.5.47.2 note
  "It is left to implementation when reversion occurs"; 4.5.47.4 on a
  crashed active: "The DBNG-CP may detect the fault via the heartbeat
  mechanism"); 5.1 R-7, R-9, R-18, R-19, R-30, R-33, R-35; 5.4 R-95 to
  R-101; 5.5 R-102, R-108, R-115, R-117, R-119 to R-122; 5.6 R-123 to
  R-136, R-140 and the standby definitions in section 2; 5.8 R-166;
  6.3 the PFCP connectivity text and R-171 to R-175 (R-175 is the last
  requirement in the document); 6.7.5.3, 6.7.6, 6.7.6.1, 6.7.6.2,
  6.9.18. The formula after R-172 was an image and is missing from the
  conversion; nothing here depends on it.
- TR-459.2 Issue 2 (research/specs/tr-459.2.md): read for restart,
  audit and resync text; it has none. Its SGRP rows (R-25 to R-30,
  R-44) concern NAT prefixes and wait for CGNAT.
- rfc2131: 1 (the design goal "Retain DHCP client configuration across
  server reboots"), 2.1, 2.2, 3.1 step 4 ("commits the binding for the
  client to persistent storage and responds with a DHCPACK"), 3.2,
  3.7, 4.3.1, 4.3.2 (SELECTING, INIT-REBOOT with "If the DHCP server
  has no record of this client, then it MUST remain silent", RENEWING,
  REBINDING), 4.3.4, 4.4.2, 4.4.5, 4.4.6.
- rfc9915: 11, 11.2, 18.2.3, 18.2.4, 18.2.5, 18.2.10.1, 18.2.10.3,
  18.2.12, 18.2.13, 18.3.3, 18.3.4, 18.3.5 (a Rebind for an unknown
  binding: lifetimes 0 for an inappropriate address, else silence or
  NoBinding), 18.3.7, 19.4, 20.3, 21.18; compared with rfc8415 at the
  same sections. No requirement on server stable storage of bindings.
- rfc1661: 3.7, 4.1 (the Opened column: RCR, RTR, RTA, Down), 4.2,
  4.3, 4.6, 5.5, 5.8, 6.4. No keepalive interval or dead-peer timeout
  is defined; the echo is "link quality determination".
- rfc2516: 3, 4, 5.4, 5.5, 6, 7 ("It is RECOMMENDED that the Access
  Concentrator ocassionally send Echo-Request packets"), 9. Silent on
  an unknown SESSION_ID and on an AC losing state.
- rfc2866: 2 (retry with backoff, "recommended"), 4.1 (Identifier and
  Acct-Delay-Time), 5.1 (Accounting-On and Off), 5.2, 5.5 (one
  Acct-Session-Id for the Start and the Stop), 5.10 (Lost Service,
  NAS Error, NAS Reboot, Admin Reboot).
- rfc2869: 2.1 (cumulative interims, one generation in the queue, the
  fudge factor), 5.1 to 5.3, 5.16.
- rfc5080: 2.2.1 (accounting MRC, MRD and MRT SHOULD be zero: retry
  until acknowledged), 2.2.2, 2.3.1, 2.3.4, 2.10. Silent on
  Accounting-On and NAS reboot.
- rfc5176: 2.3, 3.5 (503 Session Context Not Found), 6.3. Silent on
  dynamic authorization state across a restart.
- rfc3046 2.1, 2.2, 4.0; rfc4388 1, 4.3, 4.4, 6.6, 6.7, 7 (gleaned
  relay state is lost at an access concentrator reboot; the server is
  the reliable source); rfc1542 2.4; rfc6422 (silent).
- ADR 0010, 0011, 0021, 0022, 0026, 0028, 0031, 0033, 0038, 0045;
  design/intended-state-and-recovery.md, design/access-handover-and-
  srg.md (resilience contract), research/up-intended-state.md (UPS-1 to
  UPS-20), research/runtime-state.md (RS-1 to RS-14),
  research/transport-composition-and-srg.md (SRG-18).
- osvbng at fc752d7: internal/cp/pipeline/pipeline.go `Restore`,
  accounting.go (`resumeAccounting`, `newClocks`, `OnSessionStats`,
  `foldInto`, `total`), internal/cp/server.go (`noteUpStateEpoch`,
  `dropUpSessions`, `WatchFaults`, placement in `entitiesForLocked`),
  internal/cp/access/promote.go, internal/agent/agent.go (the CP state
  epoch, `tearDownSessions`, `WatchFaults`), internal/dataplane/vpp
  adopt.go and srg.go (`announceSrg` on create and on activation),
  internal/cp/pppoe/frontend.go (the cookie key), the journal proto.
- tests/02-recovery, 03-srg-switchover, 06-pppoe-radius,
  09-pppoe-cp-restart, 10-pppoe-switchover, 13-radius-switchover,
  14-dhcp-relay-proxy, read case by case.
- osvbng v0 at bbcf9e00: tests/15-ha-failover-pppoe, 32-ipoe-opdb-
  restore, 33, 14, 16, 34, 37, tests/restart.robot, sessions.robot;
  pkg/opdb, internal/ipoe/restore.go and setup.go, internal/pppoe
  component.go and setup.go, internal/aaa accounting.go and
  component.go, pkg/ha (sync, receiver, server, manager); the fix
  history (#82, #163, #201, #226, #227, #363, #400, #451, #462, #510).

## Requirement ledger

Rows already held by another ledger are not repeated here; the matrix
below cites them (DH4-8, DH4-59, RAD-38, RAD-45, RAD-54, SRG-17,
SRG-18, UPS-1 to UPS-20, RS-3, RS-4, RS-11, RS-12).

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RSV-1 | On a CP restart detected by the state epoch, or a long connectivity fault, the UP MUST delete its session contexts and release their resources | TR-459 6.3 R-173, ADR 0026 | done | internal/agent TestCpStateLossDeletesSessionsKeepsConfig, TestFaultWindowTearsDownSessionsAndGroups; tests/02-recovery "CP State Loss", "CP Fault Window" |
| RSV-2 | In the same events the UP MUST delete all the SGRPs and IP prefixes it was programmed with and MUST withdraw promptly their routing advertisements | TR-459 6.3 R-173, ADR 0046 point 3 | done | internal/agent TestFaultWindowTearsDownSessionsAndGroups (the stack commits without the group, a refused commit retried with no CP), TestCpStateLossDeletesGroupsAndTheSyncRecreatesThem; tests/02-recovery "CP Fault Window" (the pool absent at the core while the UP holds no group), "CP State Loss" (the pool re-advertised on a new path after the sync re-creates the group) (vbng #273) |
| RSV-3 | On a UP restart (a new UP state epoch) or a long fault, the CP MUST carry out the session deletion procedure towards external systems (the Accounting Stop with the latest statistics it holds, R-100, R-101) and delete the contexts and release the resources, limited to the sessions of non-resilient SGRPs programmed on that UP | TR-459 6.3 R-174, 5.4 R-100, R-101, ADR 0046 point 1 | done | internal/cp TestUpStateLossDropsOnlyNonResilientSessions, TestFaultWindowDropsOnlyNonResilientSessions (vbng #272: through SessionsDropped and the routine's Lost Service Stop); tests/20-restart-survival (vbng #294) |
| RSV-4 | In the same events the CP MUST retain the resilient SGRPs, their prefixes and their session contexts programmed on the failed UP, since they can become active elsewhere; a group of two or more members is resilient | TR-459 6.3 R-174, ADR 0046 point 1 | done | internal/cp TestUpStateLossDropsOnlyNonResilientSessions (the group of two keeps its sessions on both members, vbng #272); tests/20-restart-survival (vbng #294) |
| RSV-5 | In the same events the CP MUST carry out the switchover of the active resilient SGRPs programmed on that UP onto other UPs | TR-459 6.3 R-174, 4.5.47.2 | done | internal/cp TestUpLostOnStateLossAndFault; internal/cp/access TestPromoteOnStateLossRegardlessOfLeaf (vbng #272); tests/20-restart-survival (vbng #294) |
| RSV-6 | The failure of an entire UP is a switchover trigger the CP acts on for the groups that UP is active for, detected by the loss of its association (the heartbeat, 4.5.47.4) | TR-459 4.4.5 trigger 2, 4.5.47.4, ADR 0046 point 2 | done | internal/cp TestMissedHeartbeatsEndTheAssociation, TestStreamEndIsLossOnlyWhenNotBack, TestCpStallIsNotUpSilence; internal/agent TestHeartbeatRunsBesideAStuckApply; internal/cp/access TestPromoteOnMemberLoss (vbng #272, `promote-on-member-loss`); tests/20-restart-survival (vbng #294) |
| RSV-7 | Cold standby for the CP MUST be supported: a CP restart, or a reschedule with its volume, replays the journal, re-associates every UP and keeps every session forwarding | TR-459 5.6 R-123, ADR 0011, ADR 0046 point 6 | done | internal/agent TestCpRestartRecoversFromJournal; tests/02-recovery "CP Kill", tests/09-pppoe-cp-restart "A CP Restart Leaves The Session Established And The Pings Running", tests/14-dhcp-relay-proxy "The CP Restarted Mid-Lease Serves The Next Proxied Renewal From The Record" |
| RSV-8 | Warm standby for the CP SHOULD and hot standby MAY be supported | TR-459 5.6 R-125, R-127 | done | ADR 0055 (research/cp-takeover.md, CPT-1 and CPT-25): warm standby built in vbng #390, #392 and #394 and proven by tests/29-cp-takeover; hot standby (MAY) not built, the restore time recorded in design/cp-performance-and-logging.md "Takeover record" |
| RSV-9 | Warm standby for UPs SHOULD and hot MAY be supported; ours is hot by default, the same session state on every member of a group | TR-459 5.6 R-126, R-128, 5.8 R-166 | done | tests/03-srg-switchover "Sessions Are Installed On The Backup Member", tests/10-pppoe-switchover "The Session Is On Both Members With The Group's Virtual MAC" |
| RSV-10 | Cold standby for UPs MUST be supported: a UP that returns with no state (a new state epoch: a replaced node, a wiped mirror) is rebuilt by its full sync, its non-resilient subscribers re-establish | TR-459 5.6 R-124, 4.4 intro, ADR 0026 | done | tests/20-restart-survival "A Wiped Mirror On The Backup Rebuilds It And Ends Only The Ungrouped Session", "The Ungrouped Subscriber Re-Establishes On The Rebuilt Member" (vbng #294) |
| RSV-11 | The SCi MUST support session status synchronization between a CP and a UP | TR-459 5.1 R-18 | done | internal/agent TestAuditFindsDriftAndResyncRepairsIt; tests/02-recovery (audit clean after every event) |
| RSV-12 | A member that rejoins its group after losing its state receives every resilient session of the group again, the same rules as the active (R-166), before it can be promoted | TR-459 5.8 R-166, 5.6 R-132 | done | tests/20-restart-survival "A Wiped Mirror On The Backup Rebuilds It And Ends Only The Ungrouped Session", "A Wiped Mirror On The Active Member Switches The Group To up2" (vbng #294) |
| RSV-13 | A member that restarts while backup comes back backup with its sessions and generates no offloaded control packets (no ARP or NA replies, no LCP echoes) | TR-459 4.4.1, 5.5 R-108 | done | tests/03-srg-switchover "VPP Killed On The Backup Comes Back As Backup With Its Routes"; tests/20-restart-survival "A VPP Kill On The Backup Comes Back Backup With The Echo Gate Held" (vbng #294) |
| RSV-14 | A member that restarts while active resumes forwarding from its mirror with its group active and announces the group once its sessions are back, so the access network relearns the virtual MAC | ADR 0022, ADR 0037, TR-459 4.4.6 | done | internal/agent TestDataplaneRestartAnnouncesActiveGroups, TestARefusedRestoreAnnounceIsNotAFailure; tests/20-restart-survival "A VPP Kill On The Active Member Comes Back Active And Announces Once Its Sessions Are Back", "A VPP Kill On The Active Member With The CP Down Keeps Every Session" (vbng #294) |
| RSV-15 | Lawful interception continuity across a move | TR-459 5.6 R-136 | n/a | no lawful interception exists (ADR 0021 consequences) |
| RSV-16 | Every interim and the Stop are cumulative since the session began, never below what the server holds, and include every member's forwarding through a counter reset, whether or not the CP saw the reset | rfc2869 2.1, TR-459 R-101, ADR 0033 point 7, ADR 0046 point 4 | done | internal/cp/pipeline TestResetByEpochFoldsWithoutThePreviousReport, TestResetByEpochWhenTheNewCountersOvertakeTheOld, TestFoldDropsABaseFromAnEarlierLife; internal/agent TestStatsPushQueryAndFinalReport TestAWipedContributorIsFoldedFromItsLastLife, TestAReinstallBeforeACpRestartIsFoldedFromTheRecord; internal/agent TestAChangeIsReportedBeforeItIsApplied (vbng #291, #292, #294); tests/20-restart-survival, every case (The Next Interims Count The Forwarding) and the Stop |
| RSV-17 | Interims keep their interval across a CP restart; overdue ones are spread, not burst | rfc2869 2.1 (interval, fudge factor), ADR 0046 point 5 | done | internal/cp/pipeline TestRestoreKeepsTheInterimCadence (vbng #291) |
| RSV-18 | No restart sends a second Start or an Accounting-On for a live session; the Acct-Session-Id of a session never changes across a restart or a switchover | rfc2866 5.5, 5.1, ADR 0033 points 4 and 8 | done | unit: TestAccountingOnOncePerEpoch; tests/06-pppoe-radius "Accounting-On Went Once At The Fresh Journal And Not On A CP Restart"; tests/20-restart-survival, every case (Accounting Should Hold: one Start per Acct-Session-Id, no new Accounting-On) (vbng #294) |
| RSV-19 | A Stop pending at a CP restart is sent after it, retried until acknowledged, with Acct-Delay-Time from the ending | rfc2866 2, 5.2, rfc5080 2.2.1, ADR 0033 point 5 | done | internal/cp/pipeline TestRestoreResumesStopPending |
| RSV-20 | A DHCPv4 binding survives a CP restart: RENEWING, REBINDING and INIT-REBOOT after it are answered from the replayed lease record with the same address | rfc2131 1, 3.1 step 4, 4.3.2, 4.4.5 | done | internal/cp/ipoe TestRenewalAfterRestartIsAnsweredFromTheLeaseRecord, internal/cp/ipam TestRestoreReplaysLeasesWithTheirInstants; tests/02-recovery "CP Kill" |
| RSV-21 | DHCPv6 IA_NA and IA_PD bindings survive a CP restart, so a Renew or Rebind after it finds its binding (no NoBinding, no zero lifetimes) | rfc9915 18.3.4, 18.3.5 | done | internal/cp/ipam TestIpv6PoolAllocatesAndRestores, TestPdPoolAllocatesAndRestores; tests/14-dhcp-relay-proxy "The CP Restarted Mid-Lease Serves The Next Proxied IPv6 Renewal From The Record" |
| RSV-22 | A PPPoE session survives a CP restart without LCP renegotiation: the offloaded echo answers and generates throughout, the context rebuilds the protocol state from the record | rfc1661 5.8, rfc2516 7, TR-459 5.1 (keepalive offload) | done | internal/cp/pppoe TestRestoredContextRebuildsTheEntityFromTheRecord, TestRestoredContextRebuildsIpv6cpFromTheRecord; tests/09-pppoe-cp-restart "A CP Restart Leaves The Session Established And The Pings Running" |
| RSV-23 | A PPPoE session survives an agent or VPP restart of its active member without renegotiation inside a real CPE's echo tolerance (tens of seconds, not v0's 300 s), and a switchover after a member loss without renegotiation | rfc1661 5.8, rfc2516 7, ADR 0035 | done | tests/20-restart-survival "A VPP Kill On The Active Member Comes Back Active And Announces Once Its Sessions Are Back", "The Active Member Stopped Dead Promotes up1 And Returns Backup" (sessions-flapped 0 at a 10 s, 3-miss LCP keepalive) (vbng #294) |
| RSV-24 | A CoA's change survives a CP restart: the context's AAA layer and the services it produced are replayed and re-asserted unchanged | rfc5176 2.3 (atomic changes), ADR 0045 | done | internal/cp/pipeline TestCommitAndRestoreKeepTheAaaLayer; tests/20-restart-survival, every case (CoA'd Service Holds) and "The Interims Continue With The CoA's Class" (vbng #294) |
| RSV-26 | A member that returns after its group was promoted away does not resume the group active from its own record: the active and backup status of an SGRP on a UP is the CP's to change, and a restart is not one of the cases in which a UP acts on its own. Once the CP's sync has reached this agent life, the restore of a new dataplane life takes each group's requested state from that sync, whether or not the dataplane was there to program it, and the member never reports the group active nor announces its virtual MAC; the mirror alone decides only for what the CP has not spoken of in this life (RSV-14 with the CP unreachable) | TR-459 4.4.5 ("the DBNG-CP can take the action to change the active/backup status for a SGRP"), 4.4.7 (independent action is cases 3 to 7, a logical port's), ADR 0003, ADR 0022 | done | internal/agent TestRestoreAfterASyncTakesTheGroupStateFromTheSync, TestRestoreOfItsOwnRefusedRecordIsNotOwedToTheCp; tests/20-restart-survival "The Active Member Stopped Dead Promotes up1 And Returns Backup"; tests/43-load-balancing "The Active Member Of One Group Stopped Dead Promotes That Group Only" (vbng #495) |
| RSV-25 | The exit: the case matrix below proven on the two-UP group, with v0 15-ha-failover-pppoe and 32-ipoe-opdb-restore as the yardstick | ADR 0021, design/phase1-ipoe-plan.md row 9, ADR 0046 point 8 | done | tests/20-restart-survival, eight cases on the two-UP group, 18 of 18 green with every other suite (vbng #294) |

## The case matrix

Rows are the restart cases on a two-UP group with the CP colocated;
columns are session kinds. A cell names the proof that exists, or the
row and issue that closes the gap. "single UP" means proven on the 01
topology without a group, where the mechanism is group-blind.

| Case | IPoE v4 | IPoE v6 | IPoE dual stack | PPPoE (dual stack) | Relay and proxy | Accounted, Stop pending | CoA'd |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CP restart, journal kept | 02 "CP Kill" (single UP); RSV-20 | 14 IPv6 proxied renewal; RSV-21 | 02 "CP Kill" (single UP, six flows) | 09 (single UP, v4); group: #275 | 14 both restart cases (two UPs; DH4-59) | RSV-19 unit; RAD-45 lab in 06; group: #275 (RSV-18) | RSV-24 unit; lab #275 |
| CP state loss or CP fault window (R-173) | 02 "CP State Loss", "CP Fault Window" (single UP, the group and its pool too, RSV-2) | as v4 | as v4 | same session-class path, unit only; the group as v4 | as v4 | journal lost: pending Stops lost with it (ADR 0011, single-node cost); fault window: Stops sent by the CP side (RSV-3) | as v4 |
| Agent restart, backup member | 02 "Agent Kill" (single UP) | 02 (single UP) | 02 (single UP) | unit TestPppoeAdoptionClaimsTheSessionsThePluginHolds | 02 mechanism | nothing sent | nothing changes |
| Agent restart, active member | #275 | #275 | #275 | #275 (RSV-23) | #275 | interims continue (#275) | #275 |
| VPP restart, backup member | 03 "VPP Killed On The Backup Comes Back As Backup With Its Routes" | 03 | 03 | #275 (RSV-13 echo gate) | 03 mechanism | backup reports are last-seen only | #275 |
| VPP restart, active member | #275 (RSV-14 announce) | #275 | #275 | #275 (RSV-23) | #275 | reset fold RSV-16 #274, lab #275 | #275 |
| Mirror wiped, backup member (new UP state epoch) | RSV-4 unit (#272: only the UP's ungrouped sessions drop); lab #275 (RSV-12) | same | same | same | same | a Stop for the ungrouped sessions only (#272) | same |
| Mirror wiped, active member | RSV-5 unit (#272: the split and the promotion regardless of the leaf); lab #275 | same | same | same | same | same | same |
| Active member dead (association lost) | RSV-6 unit (#272: the heartbeat declares it down, `promote-on-member-loss`); lab #275 | same | same | same, without renegotiation (RSV-23) | same | the fold after promotion (13 proves the fold) | same |
| CP down and VPP restart on the active (both) | 02 "VPP Kill With The CP Down" (single UP) | 02 (single UP) | 02 (single UP) | #275 | #275 | reset fold without the previous report RSV-16 #274, lab #275 | #275 |
| Ungrouped circuit, its UP's mirror wiped (non-resilient) | RSV-3 unit (#272: only that UP's ungrouped sessions); lab #275 (RSV-10) | same | same | same | same | Lost Service Stop from the latest counters (R-101) | the Stop carries the CoA'd Class |

The cells marked #275 are proven by tests/20-restart-survival (osvbng
#294) on one dual-stack IPoE session in SERVER mode, one dual-stack
PPPoE session, the CoA'd IPoE session and one IPv4 IPoE session on
an ungrouped circuit. Relay and proxy are not run there: their rows
rest on the same session and group mechanism, and tests/14's two
restart cases. The active member dead row is the member stopped
where it stands (SIGSTOP on every process) and then booted with its
mirror.

## Options the spec leaves open, and the choice

Grilled through the question tool in two rounds of four (Brandon,
2026-10-27); every recommendation was taken. ADR 0046 records them.

1. **What resilient means** (R-174 says "resilient SGRPs" and never
   defines one). A group of two or more members. A one-member group's
   sessions would wait in the journal for a UP that may never return.
2. **When the CP switches away from a dead active member.** 4.4.5
   lets the CP act on trigger 2 and 9; R-174 makes it a MUST at a new
   state epoch or the long fault. Choice: a `promote-on-member-loss`
   leaf, default true, promoting at the association's loss (three
   missed heartbeats) to an associated member with its ports up, never
   during the re-association after a CP start, never reverted; the
   R-174 switchover at a new epoch or the window regardless. Operator
   configurable (rule 8a). The partition risk is recorded in ADR 0046.
3. **When the non-resilient deletion acts.** R-174's note leaves it to
   the implementation. Immediately at a new UP state epoch; at the
   window for a fault (ADR 0026, unchanged).
4. **How a counter reset is known.** rfc2869 2.1 says interims are
   cumulative and is silent on a NAS that loses counters. The
   reporting UP's dataplane epoch on SessionStatsReport, recorded with
   the contributor's base; the record's own last mark when the CP lost
   the previous report.
5. **The interim cadence after a restart.** rfc2869 2.1 gives the
   interval and allows a fudge factor. `last_interim_at` on the
   context; overdue interims spread over the first 10 percent of the
   interval.
6. **R-173's groups and prefixes.** Deleted with the sessions, no
   deviation.
7. **CP warm standby** (R-125 SHOULD). Deferred to its own research
   issue (#276); phase 1 meets R-123 (cold) only.
8. **Reversion** (4.5.47.2 "left to implementation"). Never automatic.
9. **The PPPoE AC-Cookie key across a CP restart** (rfc2516 9 asks the
   AC to regenerate the cookie from the PADR's source; it says nothing
   about a restart). Process-local; a PADR in flight costs one PADI.
10. **Accounting-On** (rfc2866 5.1 MAY, silent on the server's
   reaction). Only at a new CP state epoch (ADR 0033 point 8): a
   restart that keeps its sessions must not tell the server they are
   gone.

## v0 behavior and audited defects

v0 (osvbng at bbcf9e00) restored from a SQLite opdb on the same node
and synced sessions to a warm standby peer (pkg/ha). Suite 32 kills
osvbngd and then VPP on one BNG with a dhclient subscriber and checks
the opdb set, the addresses and the lease file's mtime; its v6 case is
skipped for the missing unsolicited NA and its container case for the
clab veths. Suite 15 kills bng1 with five bngblaster PPPoE sessions,
waits for STANDBY_ALONE (the standby never promotes itself), forces a
switchover over the API, and checks the session and mapping counts
and the traffic. Neither asserts a flap count (only 37 does), any
accounting, a renewal after the restart, or v6 after failover; 15's
300 s LCP tolerance and 33's 600 s hide unanswered echoes.

Audited before, cited not re-derived: research/runtime-state.md (the
cache as a second store, restoreFromHASync duplicating setup, no
transaction across a session and its accounting, teardown not one
primitive); design/v0-parity-plan.md (asynchronous JSON checkpoints,
no Accounting-On, warm standby with unsynced L2TP and counters, the
first SRG interface only); v0 ADR 0003 and 0011.

Found for this note in v0's code, none of which the rewrite may
reproduce:

- D1: the accounting regress check is dead code (the baseline is
  never set), so octets go backwards after a VPP restart. Ours folds
  by the dataplane epoch (RSV-16, #274).
- D2, D3: after a promotion the new active sends no accounting and a
  Stop of zeros; the demoted node keeps sending interims and a second
  Stop. Ours: one context, one contributor, the fold (ADR 0033 point
  7, tests/13).
- D4: sessions dropped during restore never get a Stop. Ours: every
  drop goes through the one routine (RS-12).
- D5, D17: asynchronous Put racing a synchronous Delete resurrects
  rows; a SIGKILL between the ACK and the Put loses a bound session.
  Ours: durable before visible (RS-2).
- D6: lease expiry timers not re-armed after a restart. Ours: rearmed
  from absolute instants (RS-3).
- D7: VPP-only recovery doubles the per-MAC counter and refuses the
  subscriber. Ours: derived indexes rebuilt, never incremented on
  restore (RS-7).
- D8: PPPoE restore does not re-reserve addresses (duplicate IP).
  Ours: the lease record is replayed for every access protocol.
- D9 to D11: v6-only PPPoE blackholed, sessions older than 24 h
  dropped without PADT or Stop, non-Open sessions kept forever. Ours:
  no age rule; an interrupted admission is withdrawn (RS-12).
- D12, D13: the HA restore path leaves PPP in Initial (echoes
  unanswered), skips the service bindings. Ours: there is no HA
  restore path; every member holds the same entities (RSV-9).
- D14: a standby never receives sessions older than its boot; no bulk
  sync client. Ours: a rejoining member's full sync (RSV-12).
- D15: the first-bind time replaces the last renewal at failover.
  Ours: the lease record's instants.
- D16: restore ignores the node's SRG role. Ours: the mirror holds the
  group in the state it was told (RSV-13).
- D19: DHCPv4 proxy bindings memory only. Ours: the lease record's
  upstream arm (DH4-59).
- D20: a CoA's change is inert after a restart. Ours: RSV-24.

The fix history (#82, #163, #201, #400, #510 and the GARP fix) is
almost entirely a step that setupSession had and the HA path lacked;
ADR 0021's single projection is the answer to that class.

## Oracles and real equipment

- bngblaster (the version in tests/bngblaster): `sessions-flapped` is
  the flap oracle v0 used only in 37; its LCP keepalive must be set to
  a CPE's patience (tens of seconds) or an unanswered echo is never
  seen, which is how v0 15 missed D12.
- pppd (tests/pppd): `lcp-echo-interval` and `lcp-echo-failure` set
  the same way; 09 already uses it for the CP restart.
- FreeRADIUS 3.2.7: the detail file under the client's source address
  (tests/lib/radius-detail.sh) is where a second Start, an
  Accounting-On or a backwards interim shows; a FreeRADIUS with its sql
  module closes every open session of the NAS on Accounting-On (the
  accounting_onoff query), which is why one at a restart would be a
  defect, not noise.
- Linux clients: dhclient keeps its address through a server silence
  until T2 and the lease end (rfc2131 4.4.5), so a restart shorter
  than T1 proves nothing about renewal; the suite renews explicitly
  after each restart, as 02 and 14 do with the scripted client.

## No-lock-in and resilience answers

1. A second access protocol: nothing here names one. The R-174 split
   reads the context's `resilience_group`; the promotion moves a
   group; the reset fold is in the core. L2TP adds its session class
   and inherits all of it.
2. A second transport: groups and circuits are portable names (rule
   5); a member loss or a reset is transport-blind.
3. A non-VPP UP: it reports a dataplane epoch (or none, and the
   lower-than-previous check stays), keeps a mirror, and answers the
   association; nothing names VPP.
4. Hardcoded policy: promotion on member loss is a leaf (default true,
   like promote-on-port-down); the fault windows are flags (ADR 0026);
   resilient is defined by the operator's group membership.
5. Resilience (rule 10): this note is the resilience contract for
   restarts. Projected to every member: every resilient session and
   its group. On a member's state change: its groups move, nothing is
   reinstalled. Across CP failover: the journal (cold standby now,
   warm at #276).

## Exit

- vbng #272: R-174 by group and promotion on member loss (RSV-3 to
  RSV-6, SRG-18), unit tests in internal/cp and internal/cp/access.
- vbng #273: R-173 deletes the groups (RSV-2, UPS-2), unit tests in
  internal/agent and the two R-173 cases of tests/02.
- vbng #274: accounting across restarts (RSV-16, RSV-17), unit tests
  in internal/cp/pipeline.
- vbng #275: tests/20-restart-survival on the two-UP group (RSV-10,
  RSV-12 to RSV-14, RSV-18, RSV-23, RSV-25), with 02, 03, 09, 10, 13,
  14 and 18 green.
- vbng #276 (research, M2): CP warm standby (RSV-8, RS-4).
