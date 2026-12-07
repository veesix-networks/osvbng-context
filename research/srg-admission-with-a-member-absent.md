# Research note: admission in a resilience group with a member absent (TR-459 4.4, the capability gates)

Written before implementation, per ADR 0024.

- Issue: vbng #366
- Phase 1 step or work package: step 2 (resilience groups), a defect
  of the capability gates of steps 3, 4 and 6
- Feeds ADRs: amendments of ADR 0032 (point 5), ADR 0036 (point 6),
  ADR 0040 (point 11)

## Question

A resilience group with one member down must keep admitting new
subscribers on its associated members, and a member that returns must
catch up on the sessions admitted while it was away. Today every
admission into such a group is refused: the capability gates at the
DHCPv4 DISCOVER and REQUEST (`internal/cp/ipoe/ipoe.go`), the DHCPv6
Solicit, Request and Rebind (`internal/cp/ipoe/dhcpv6.go` `gate`),
the PPPoE PADI (`internal/cp/pppoe/frontend.go` `padi`) and the IPv6CP
half of a PPPoE session (`internal/cp/pppoe/session.go`
`ipv6Eligible`) ask `Capabilities(up)` for every member the placement
names, and the server answers "absent" for a member that is not
associated (`internal/cp/server.go` `Capabilities`: "a capability a
UP cannot be asked to use is no capability"), so the gate refuses by
the absent member's name. Found on the X520 by tests/23-hw-x520
(vbng #344) with up2 stopped: `admission refused, user plane does not
advertise ipoe ... "logical_up":"up-lab-2","associated":false` for
every DISCOVER and Solicit until up2 was removed from the group. Who
is blocked: every new subscriber of a group during any outage of any
one member, which is the outage the group exists to absorb (rule 10,
ADR 0021). The existing sessions are fine (R-174, ADR 0046); only
establishment is broken.

## Sources read

- TR-459 Issue 2 (`specs/tr-459.md`): 4.4 (resiliency, the three
  aspects, cold standby by retry through "another DBNG-UP lying under
  the control of the same DBNG-CP"), 4.4.1 (what a backup installs),
  4.4.3 (sessions are tagged with the SGRP at establishment), 4.4.5
  (triggers 2 and 9), 4.4.7 (independent actions), 4.4.9, 4.4.10 and
  4.4.10.1 (backup strategy, partial state), 4.5.1 (capabilities are
  exchanged at association), 4.5.47.1 steps 1 to 14 (establishment of
  a resilient session: UP1 then UP2, each a Session Establishment
  Request carrying the SGRP id), 4.5.47.2, 5.6 R-128 to R-135, 6.3
  R-171 to R-175 (R-173 and R-174 in full), R-29.
- TR-459.2 Issue 2 (`specs/tr-459.2.md`) 4.4 (the same establishment
  with prefixes).
- ADR 0021 (resilience is never a phase), ADR 0028 (sessions are
  shard-wide), ADR 0029 and its amendment (a session reaches the UPs
  that hold its circuit), ADR 0032 point 5 (the PADI gate), ADR 0036
  point 6 (the IPoE gate), ADR 0039 point 2 (`server_cpri`), ADR
  0040 point 11 (the DHCPv6 gate), ADR 0041 and 0042 (`ipv6`,
  `nd_offload`), ADR 0046 with both amendments (R-174 by group
  membership, promotion on member loss, the heartbeat, "a member that
  comes back with a new state epoch is rebuilt by its full sync like
  any new member (TR-459 is silent on a member rejoining)").
- design/access-handover-and-srg.md "Member loss and R-174" and
  "Resilience contract"; research/restart-survival.md (RSV rows).
- The code at osvbng 0e529e1: the four gates above;
  `FrameContext.Members` and `Capabilities` (pipeline.go);
  `Server.Capabilities`, `reachesLocked`, `entitiesForLocked` and the
  Welcome's full sync (server.go); the agent's Hello, `capabilities
  Changed` and `retryPending` (internal/agent); the driver's
  refusal of a session entity whose plugin is not loaded
  (`internal/dataplane/vpp/entities.go` `applyIpoeSession`,
  `pppoe.go`); the Capabilities message (`api/proto/osvbng/up/v1/
  capability.proto`).
- The lab: tests/03-srg-switchover, tests/10-pppoe-switchover,
  tests/20-restart-survival (`Stop Member`, `Boot Stopped Member`),
  tests/23-hw-x520's PF phase.

## What the specification says

TR-459 describes establishment into a group as a sequence on the
members that are there. 4.5.47.1 step 11 sends the Session
Establishment Request to the active UP1 "after authentication", step
13 sends it to UP2 as backup; nothing in the flow, in 4.4 or in 4.4.3
("Subscriber sessions are tagged with the SGRP to which they belong
at session establishment") makes step 11 conditional on step 13
succeeding or on UP2 being reachable. 4.5.1 places the capability
exchange at association: a UP that is not associated has no
capabilities, which is the server's reading too. R-174 says what the
CP MUST do when a member is lost: retain the resilient SGRPs, their
prefixes and their session contexts, and switch the active groups
over; it says nothing about refusing new sessions, and 4.4's cold
standby paragraph has the opposite intent, subscribers "retry a new
connection through another DBNG-UP lying under the control of the
same DBNG-CP". 4.4.1 says what the member must hold once it is back:
by default a backup "fully implements all aspects of the subscriber
state", which is the catch-up. The specification is silent on a
member rejoining (ADR 0046 point 1 already records that), so the
catch-up mechanism is ours: the full sync at association delivers
every entity of the member's desired state (`entitiesForLocked`), and
it already does for a wiped member (RSV-12, tests/20).

The gates were written to rule 10's reading: a backup that cannot run
the session could not take it over. That reading is right for a
member that is there and lacks the capability (a CGNAT-only box in a
BNG group, an image without the plugin: a persistent misconfiguration
that refusing loudly makes visible from the first DISCOVER), and
wrong for a member that is not there: its absence is the fault the
group absorbs, and refusing admission turns a backup outage into a
full outage for new subscribers while the existing ones forward.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| SGA-1 | The DBNG MUST be able to support the termination of resilient connections split across two or more DBNG-UPs in an Active/Backup manner; the establishment of a resilient session is a Session Establishment Request to the active member after authentication, then one to each backup, each carrying the SGRP id, with no step conditional on another member | TR-459 R-129; 4.5.47.1 steps 11 to 14 | done | the gates ask the associated members: `TestDiscoverAdmittedWithAMemberNotAssociated`, `TestSolicitAdmittedWithAMemberNotAssociated`, `TestPadiAdmittedWithAMemberNotAssociated`, `TestIpv6cpOpensWithAMemberNotAssociated`; tests/03-srg-switchover and tests/10-pppoe-switchover "Subscribers Are Admitted With The Backup Stopped" |
| SGA-2 | A CPE with a failed path to one DBNG-UP MUST be served through another DBNG-UP under the same DBNG-CP (cold standby is inherent); with hot standby the new session is admitted on the members that are there | TR-459 4.4 second and third paragraphs; R-128 | done | as SGA-1: the subscribers come online through the active with the backup stopped dead, traffic flowing |
| SGA-3 | On a DBNG-UP loss the DBNG-CP MUST retain the resilient SGRPs, their prefixes and their session contexts and MUST switch the active ones over; nothing in R-174 refuses new sessions on the remaining members | TR-459 6.3 R-174 | done | as SGA-1 for the admission; the retention and the switchover are RSV-3 to RSV-6 |
| SGA-4 | A backup DBNG-UP MUST fully implement all aspects of the subscriber state (forwarding, scheduling, accounting) as if active, offloaded control messaging aside: a member that returns holds every session of its groups once its sync has run | TR-459 4.4.1; R-132 | done | tests/03 and tests/10 "The Booted Backup Holds The Sessions Admitted While It Was Away" (exactly the group's sessions, the released ones swept, audit clean) and "Switchover To The Returned Backup Carries Them" (every flow verified, no session renegotiated) |
| SGA-5 | Capabilities are exchanged at association; a session placed on a member MUST be one that member advertised it can run (R-29 for the echo offload; ADR 0032 point 5, 0036 point 6, 0040 point 11 extend the rule to IPoE, `server_cpri`, `ipv6` and `nd_offload`). A member that is associated without the capability refuses the admission by name | TR-459 4.5.1; R-29 | done | `TestDiscoverRefusedWhenAMemberDoesNotAdvertiseIpoe`, `TestRelay6GateRefusesByName`, `TestPadiIsRefusedWithoutTheCapabilityOnEveryMember`, the present-member halves of the SGA-1 tests |
| SGA-6 | A member that associates naming access technologies without one the group's sessions need MUST NOT be handed those sessions to refuse one by one: the CP keeps them out of that member's desired state, logs it by name, and projects them at the member's next Hello that advertises the technology; a Hello naming no technology is handed everything | ADR 0029 amendment (a session reaches the UPs that can hold it); the agent's retry and audit cost recorded at `reachesLocked`; option 3 as refined | done | `TestSyncWithholdsSessionsOfATechnologyTheHelloLacks` (`reachesLocked`, `advertisesLocked`, `withheldLocked` in internal/cp/server.go); tests/20 "The Active Member Stopped Dead Promotes up1 And Returns Backup" for the boot path |

## Options the spec leaves open, and the choice

Decided by Brandon on 2026-11-10 through the question tool, grilled
in six questions plus a confirmation, every recommendation taken;
recorded as amendments of ADR 0032 point 5, ADR 0036 point 6 and ADR
0040 point 11.

1. **Which members the gate asks.** (a) Every member the placement
   names, associated or not (today): a member down refuses every
   admission. (b) The associated members only: a member that is not
   associated is skipped, and the admission proceeds on the members
   that are there; a member that is associated and lacks the
   capability refuses by name as today. (c) The active member only:
   a backup lacking the capability is found at the projection, not
   at the admission, and a session nothing can take over is
   installed. Choice: (b). It is what 4.5.47.1 describes and what
   rule 10 asks of the gate (a backup THAT IS THERE must be able to
   take the session over); (c) loses the loud refusal of a
   misconfigured group. The absent member is logged on the admission
   (sampled) so an operator reading the CP log sees that the session
   was admitted with one member away.
2. **A member associated with an empty Hello.** The SCi usually
   associates before VPP is attached, so the first Hello of a UP life
   advertises no access technology, and the agent re-associates with
   the dataplane's capabilities once attached (`capabilitiesChanged`,
   `ErrResync`), a window of seconds. (a) Strict: associated is
   associated, and admissions during that window are refused by name
   as today (a DHCP client retransmits within seconds, rfc2131 4.1; a
   PPPoE client resends its PADI, rfc2516 5.1). (b) Treat a member
   advertising no access technology as absent. Choice: (a); (b)
   would hide the persistent case (a box with no plugin) behind the
   transient one, and the window is the same one the active member's
   own restart has today.
3. **The member that returns without the capability.** (a) Today's
   path: the full sync hands it every session of its groups, the
   driver refuses each by name ("bng_ipoe is not loaded on this
   dataplane"), the agent keeps them pending and retries every
   `RetryInterval`, and the CP's digest audit fails every interval
   with a full resync (the cost `reachesLocked` records from the
   ungrouped subscriber of tests/20). (b) `reachesLocked` excludes a
   session entity whose access technology the member's Hello does not
   advertise (IpoeSession needs IPOE, PppoeSession needs PPPOE; the
   L2TP and NAT entities are untouched until their frontends say
   what they need), the server logs the exclusion by member and
   technology once per association, and the member's next Hello with
   the technology, which the agent sends on any capability change,
   carries them in its full sync. Choice: (b), the issue's
   recommendation: the desired state of a member is what it can
   hold, as the ADR 0029 amendment already says of circuits. The
   finer capabilities (`lcp_echo_offload`, `server_cpri`, `ipv6`,
   `nd_offload`) stay with the driver's refusal at apply: a plugin
   that is loaded advertises all of them today, so the case is a
   version skew with no reproduction, and the coarse rule is the one
   with less machinery (rule 1). Refined on 2026-11-11 after
   tests/20 (Brandon, through the question tool): the rule applies to
   a Hello that names at least one access technology. The agent's
   first Hello of a life goes out before its dataplane is attached
   and names none; withholding against it had the agent's sweep
   delete the three sessions its mirror had restored and the
   re-association re-add them seconds later (tests/20 "The Active
   Member Stopped Dead Promotes up1 And Returns Backup": "up2 deleted
   entities at its boot: 5 != 2"), an outage on a member booting
   active. The Hello carries no "dataplane attached" marker and a
   VPP-only one (bng_punt in plugin_versions) would be a rule 9
   lock-in; a Hello naming no technology says nothing yet and is
   handed everything, as before, and a box that truly runs no session
   technology keeps today's pending-and-audit behaviour with its
   admissions refused loudly by the gate (option 2 holds for the
   gate). A contract flag for the attachment was the alternative,
   rejected as a contract change for this case.
4. **Promotion to a member without the capability.** The Promoter
   (ADR 0046 point 2) picks the first other member associated with
   its ports up; it does not read capabilities. A member in a BNG
   group without the plugin is refused every admission by name from
   its first DISCOVER (option 1), so the misconfiguration is visible
   long before a promotion; teaching the Promoter capabilities is
   machinery for a group that never worked. Choice: untouched,
   recorded here.
5. **Where the lab proves it.** tests/03 (IPoE dual stack) and
   tests/10 (PPPoE dual stack), each gaining cases at its end: the
   backup stopped dead (`Stop Member`, the lost-member path of ADR
   0046 that tests/20 uses), new subscribers admitted through the
   active with the CP log naming the absent member and no refusal,
   the backup booted from its disk (`Boot Stopped Member`), the
   sessions on it from its full sync and its audit clean, then a
   switchover to it carrying the sessions admitted while it was away
   with no flap. tests/20 stays the restart-survival suite; this is
   admission, so it lives with the switchover suites.

## v0 behavior and audited defects

v0 (osvbng bbcf9e00, `pkg/ha`) has no capability gate: the two nodes
are peers, a session is created on the node that received it and
replicated over the HA sync stream (`pkg/ha/sync.go`), and a session
created while the peer was down is queued in `SyncBacklog`
(`pkg/ha/backlog.go`, a ring of 10000 by default) and replayed from
the ring when the peer reconnects (`pkg/ha/server.go:121-125`, oldest
to newest). So v0 admitted with the peer down, which is the behaviour
this note restores, with two defects not to reproduce: the ring
overwrites its oldest entry when full (`Push`, `Range` clamps
`fromSeq` to the oldest it still holds), so a long outage with more
than 10000 session changes replayed a standby view with a hole, and
the receiver only logged the sequence gap
(`pkg/ha/sync_receiver.go:62-67`, "Sync sequence gap detected") and
never asked for the rest; and the live send dropped a request when
its channel was full (`pkg/ha/sync.go:111-114`, a non-blocking send)
with only the ring to repair it at the next reconnect. osvbng has neither
mechanism: the journal is the state, the full sync at association is
the whole desired state of the member (ADR 0010, ADR 0026,
`entitiesForLocked`), and there is no backlog to overflow.

## Oracles and real equipment

bngblaster 0.9.30 (the lab image, tests/build-images.sh): a DHCPv4
client retries its DISCOVER every `retry` seconds until an OFFER
(research/dhcpv4-ipoe.md, the oracle section) and a PPPoE client
resends its PADI every `discovery-timeout` (5 s default, no doubling,
bbl_tx.c:1005-1012 as research/pppoe.md records), so a refusal of a
few seconds during a member's boot window (option 2) costs the client
a retransmission, never a failed session. The X520 (tests/23) showed
the defect in the wild: with up2's VF phase over and up2 stopped,
every DISCOVER and Solicit was refused until up2 left the group,
which is why the suite's PF phase decommissions up2 (its port and its
membership) before its dual-stack case; that stays right whatever the
rule, since a decommissioned member is not a lost one.

## No-lock-in and resilience answers

- A second access protocol: the rule is in each frontend's gate as
  today (the frontend knows which capabilities its sessions need);
  the pipeline's `Members` and `Capabilities` are untouched, and L2TP
  writes its own gate the same way. The projection rule in the server
  reads the entity's type and the Hello's access technologies, a
  table the L2TP entities join when their frontend lands.
- A second transport: untouched; the gate reads members and
  capabilities, never a transport.
- A non-VPP UP: it advertises what it runs in its Hello (4.5.1); the
  gate and the projection read the Hello alone.
- Hardcoded policy: none. Which members are asked is the
  specification's reading (4.5.47.1), not an operator choice; whether
  a group may run with a member away is what a group is for.
- Resilience (rule 10): the session admitted with a member away is
  tagged with its group and placed shard-wide as every session is; it
  reaches the member at its return through the same full sync that
  rebuilds a wiped member (RSV-12), with no protocol path. Across a
  switchover in either direction nothing differs: the gate ran once,
  at admission. Across a CP failover the association table is
  rebuilt by the members' Hellos and the sessions are in the journal;
  a member that returns to a restarted CP gets its full sync as
  before. During the member's absence the group runs with one member,
  and a loss of the active then is the outage of a group of one
  (ADR 0046 point 1: nothing to promote to), as it is today.

## Exit

- Unit: `internal/cp/ipoe` the DISCOVER and the Solicit admitted
  with a member not associated and refused with a member associated
  without the capability; `internal/cp/pppoe` the PADI likewise and
  the IPv6CP half likewise; `internal/cp` the full sync of a member
  whose Hello lacks a technology excludes those sessions and its
  next Hello with it carries them.
- Lab: tests/03-srg-switchover and tests/10-pppoe-switchover, the
  cases of option 5; every suite green on the rebuilt images;
  tests/23-hw-x520 unchanged.
