# Research note: QoS and HQoS per subscriber (policing, shaping, the three-tier hierarchy, RADIUS and CoA)

Written before implementation, per ADR 0024.

- Issue: vbng #425
- Phase 1 step or work package: work package 8 of
  design/v0-parity-plan.md (QoS/HQoS and CoA-driven reprogramming),
  the first M2 bullet
- Feeds ADRs: a new ADR for the shape (the entities behind the
  contract's QosPolicy and SchedulerProfile, where the rates live in
  the tree, the worker model of the three tiers, the CoA-mutable
  set), grilled and written in the session

## Question

A subscriber on osvbng today forwards at line rate: nothing polices
upstream, nothing shapes downstream, and the service profile carries
no rate. The contract has carried `QosPolicy` and `SchedulerProfile`
since 2026-10-23 with nothing behind them, and the `qos_scheduler`
capability bit is read by no code. An ISP cannot sell a 100 Mbit/s
plan on it, cannot protect a 10 Gbit/s access port from one
subscriber, and cannot change a subscriber's rate from its policy
server without the subscriber reconnecting. This note reads what the
standards require of a BNG user plane (TR-459 R-24, TR-178 7.1 and
TR-101 5.2 for the hierarchy, rfc2697 and rfc2698 for the policer,
the RADIUS sources for how a rate reaches a session), what VPP 26.06
provides at source (a policer, no scheduler), what v0 built and where
it went wrong (rates applied at creation only, a CoA that touched
nothing, re-apply as a silent no-op, an aggregate tier built on
per-packet atomics), and settles the options the ADR decides: the
policer algorithms offered, where policing runs when a session is not
an interface, which worker owns a subscriber's buckets and queues,
how the port and S-VLAN tiers stay single-writer, where the rates
live in the tree and on the wire, and what a CoA may change.

## Sources read

Standards (all under `research/specs/`):

- `tr-459.md` (TR-459 Issue 2): 4.1.1 (the MS-BNG function table,
  lines 1420 to 1474: PEP "Subscriber filters and QoS rules", QoS
  "QoS enforcement" against TR-101, TR-177, TR-178); 4.2.2 (the UP
  performs forwarding, traffic management and policy enforcement:
  "Layer 2 and Layer 3 QoS marking, header modification ... filtering
  rules, and QoS rules", 1755 to 1762); 4.2.3.1 (QoS policy templates
  as Mi configuration, 1801 to 1807); 4.4.1 (a backup "fully
  implements all aspects of the subscriber state ... allocation of
  forwarding, scheduling, and accounting resources exactly as if it
  were the active", 2143 to 2166); 4.4.10 (partial state: QoS rules
  stored and installed on switchover, 2335 to 2350); 4.5 preamble and
  6.5.1 (per-subscriber control packet management needs immediate
  creation, 2418 to 2422, 13205 to 13214); 4.5.33 (subscriber session
  modification from a CoA, the UP modified only when it needs an
  update, strict order on the same IE, 8360 to 8428); 5.1 (R-21 to
  R-24 and the text above R-24 citing TR-178 7.1.4 and 7.1.6, 10662 to
  10687; Table 5's "Apply QoS and Filter(s)" on every data rule both
  directions, 10490 to 10660); 5.2 (R-53, R-54 control packet rate
  limiting per match criteria, 10779 to 10789); 5.8 R-166 (the same
  QER on the backup, 11117); 6 (the QER beside PDR, FAR and URR,
  11620 to 11633; Table 17's mandatory IEs 7, 14, 18, 26, 27, 28, 94,
  109, 12294 to 12386; no QER row in Tables 9, 11, 20 to 23; no QoS
  flag in Table 34). TS 29.244 (the IE encodings) is not on disk.
- `tr-459.2.md`: QoS appears in the acronym list only (line 443).
- `tr-178.md` (TR-178 Issue 2, fetched 2026-11-17 for this note):
  4.2.3 (TR-101's hierarchical scheduling assumes one BNG with
  complete knowledge of the downstream congestion points, 1108 to
  1129); 4.4.3 and 4.4.3.1 (an edge or standalone MS-BNG models every
  downstream blocking point and shapes, a central one in a hierarchy
  rate limits only "to avoid the latency of cascaded shaping
  instances", 2206 to 2254; line 2266: an Internet access instance
  "may simplify ... to rate limiting best effort traffic only");
  7.1.1.2 R-288 (policy modified via RADIUS CoA without tearing down
  the session, 3769 to 3771); 7.1.1.6 R-297 and R-298 (QoS policy per
  subscriber: "queuing, shaping and policing ... on both ingress and
  egress"; ANCP SHOULD, 3815 to 3825); 7.1.2 R-300 to R-304 (class to
  PCP, PW TC, DEI and MPLS DE marking, 3842 to 3858); 7.1.2.1 R-305 to
  R-307 (ingress policing per session MUST, per C-VID, S-VID and
  S-C-VID pair MUST, per virtual port per user SHOULD, 3860 to 3868);
  7.1.4 R-318 to R-325 (H-QoS MUST, per EFP shaping, classification,
  a class to a queue with a minimum guarantee that may be zero,
  forwarding behaviours, per class queuing within the shaped
  instance, work-conserving scheduling, a configured set of EFPs
  shaped or rate limited, 3899 to 3931); 7.1.5 (the EFP: untagged,
  single or double tagged classification on a customer-facing
  interface, 3935 to 4042); 7.1.6 R-342 and R-344 (policies manually
  configured and set through the policy control interaction at
  session creation: "AAA will be used to download the configuration",
  4042 to 4060), R-345 to R-348 (PCP and DSCP to MPLS TC), R-349 and
  R-350 (a 1-rate-3-color rfc2697 and a 2-rate-3-color rfc2698
  policer per EFP and CoS, 4064 to 4068); 7.2.1 and 7.3.1 R-375,
  R-376, R-381 (virtual ports for a hierarchical deployment).
- `tr-101.md` (TR-101 Issue 2, fetched 2026-11-17): 3.3 R-64 to R-73
  (the access node's classes, queues, strict priority and weighted
  scheduling, the queue table, 2004 to 2062); 3.9.4 and 3.9.6 R-157,
  R-159, R-165 to R-167 and Tables 4 and 5 (the line rates: 32-bit
  kbps in the tag, Vendor-Id 3561 in the Access-Request and the
  Accounting-Request, never the Accept, 2901 to 3177); 5.1 R-190 to
  R-195 (S-VID and S-C-VID to session mappings, 3252 to 3264); 5.2
  R-196 to R-207 (3-level hierarchical scheduling MUST, 4-level
  SHOULD; the root a physical port MUST and a group of ports SHOULD;
  the second and third levels by S-VID groups or C-VID ranges under an
  S-VID; the access loop and the session by VLAN, line id, IP address
  or PPPoE session; class to PCP and drop precedence; line rates not
  additive across sessions on one line, 3269 to 3336); 5.2.1 R-208 to
  R-210 (ingress policing per user MUST, per VLAN MUST, per group of
  flows SHOULD, 3337 to 3343); 6.3.2.3.1 R-276 to R-279 (shaper
  adjustment for multicast, 4043 to 4062).
- `rfc/rfc2697.txt` (srTCM): 2 (CIR in bytes of IP packets per
  second, CBS and EBS in bytes with at least one above zero), 3 (the
  two buckets sharing CIR, E filled from C's overflow, the
  color-blind and color-aware tests), 4 and 5 (the color in the DS
  field, the service's treatment of yellow and red).
- `rfc/rfc2698.txt` (trTCM): 2 (PIR >= CIR, PBS and CBS above zero),
  3 (independent buckets P and C, the PIR test first), 4 and 5.
- `rfc/rfc4115.txt`: 1 (why it differs from 2698: in-profile traffic
  passes one test, no PIR shaping at the CE), 2 (CIR and EIR in bits
  per second, CBS and EBS above the maximum PDU, independent), 3 (the
  strict inequality, red stays red), 4.
- `rfc/rfc4679.txt`: 3, 3.1, 3.2 (the DSL Forum VSA under 3561,
  packed sub-attributes), 3.3.3 to 3.3.16 (129 to 142: the rates "in
  bits per second", the delays in ms), 4 (the table: none in an
  Accept, 131 to 142 MUST NOT be in an Access-Request).
- `rfc/rfc2865.txt` 5.11, 5.25, 5.27, 5.28, 5.44 and `rfc2869.txt`
  5.11 (Connect-Info is a NAS report; a grep of both for rate,
  bandwidth, kbps and bits per second finds no rate attribute).
- `rfc/rfc4594.txt` (read for #429, 2026-11-18): 2.3 (the service
  classes, their loss, delay and jitter tolerance, Figure 2; the
  RECOMMENDED DSCP per class, Figure 3, lines 981 to 1051, and that
  administrators start with three or four classes), 3 (Network
  Control CS6), 4 (the user classes).
- `rfc/rfc8289.txt` (CoDel; fetched into the corpus 2026-11-18 for
  #429): 4 (the two parameters, TARGET and INTERVAL, the drop state
  and the next drop time), 4.1 (no drop that would leave less than an
  MTU in the buffer), 4.2 and 4.3 (INTERVAL SHOULD be 100 ms, TARGET
  SHOULD be 5 ms, SHOULD NOT raise TARGET for bursty lower layers),
  4.4 (a CoDel per queue in a multi-queue system, the occupancy test
  SHOULD use the total of the queues sharing the link), 4.5 (a
  configurable CoDel SHOULD default to the Internet values), 5.2 to
  5.6 (the per-queue state, the enqueue timestamp, the dequeue
  controller with the Linux re-entry rule, control_law as t +
  INTERVAL / sqrt(count), dodequeue's two tests), 5.7 (time resolution
  of at least a millisecond; bytes() may be the difference of two
  running counters).
- `rfc/rfc5176.txt` 2.3, 3, 3.6 Notes 1, 3 and 7: already ledgered as
  DA-15, DA-16, DA-18, DA-20, DA-21 and DA-25 in
  `research/coa-disconnect.md`, read there with ADR 0045 point 8 (the
  CoA-mutable set) and point 9 (the services re-run).
- `specs/openconfig/openconfig-qos.yang` with its submodules
  `openconfig-qos-elements`, `-interfaces`, `-types` and `-mem-mgmt`
  (the last four fetched 2026-11-17): the scheduler-policy list of
  sequenced schedulers typed ONE_RATE_TWO_COLOR or
  TWO_RATE_THREE_COLOR with cir and pir in bps (uint64), bc and be in
  bytes (uint32), conform, exceed and violate actions of drop or
  set-dscp, STRICT priority and input weights; interfaces with input
  and output scheduler-policy references (elements 909 to 1143, 1245
  to 1345; types 105 to 134; interfaces 683 to 800, 925 to 1072).

VPP 26.06 at source (`refs/vpp`, the study-only clone of
`scripts/fetch-refs.sh`, Apache-2.0, read and cited, never copied):

- `src/plugins/policer/policer.h` 16 to 51 (the stale lock comment,
  the TSC period, the 32-bit bucket), 63 to 89 (`policer_t`, one cache
  line, no lock field, `thread_index` as the only ownership
  mechanism), 163 to 271 (`vnet_police_packet`: plain stores to
  `last_update_time` and both buckets, single and two rate, color
  aware); `police_inlines.h` 50 to 85 (`policer_police`: the
  first-touch CAS of `thread_index`, `QOS_ACTION_HANDOFF` off-owner,
  per-thread combined counters); `policer_node.c` 77 to 83, 95, 141 to
  188, 257, 317 to 418, 504 to 805 (the four interface nodes on
  ip4-unicast before ip4-lookup, ip4-output, the L2 bitmaps, the
  handoff nodes, the classify nodes with handoff false); `policer_op.c`
  27 to 30 (add of an existing name is VALUE_EXIST), 68 to 69, 91 to
  137 (update by index rewrites the object, resets the owner, zeros
  the counters), 156 to 181, 183 to 244 (bind, the per-interface slot,
  the L2 overhead per tag count); `xlate.c` 96, 737 to 758 (pps as
  256-byte packets), 806 to 880 (the scale and the 1-token clamp), 887
  to 977 (1R2C and 1R3C single rate, 2698 and 4115 the same two-rate
  code, MEF5CF1 refused, bursts capped at 2^32-1); `policer.api` and
  `policer_types.api`; `policer_api.c` 233 to 299 (`policer_input_v2`
  and `policer_output_v2` still answer with the v0 reply ids);
  `policer.rst` 124 to 133 (VPP's 1r3c conform takes from both
  buckets, unlike rfc2697) and 203 to 208 (4115 "not implemented",
  2698 the only two-rate policer).
- `src/vnet/tm/` (tm.h 23 to 126, tm.c 73 to 282, FEATURE.yaml): a
  hardware traffic-management callback framework implemented by
  `src/drivers/octeon/port.c` alone; `src/vnet/qos/` (record, store,
  mark nodes, no queue); grep for hqos over src returns nothing and
  `src/plugins/dpdk` has no hqos directory.
- `src/vnet/ip/ip4_forward.c` 981 to 1016 and `ip6_forward.c` 620 to
  624 (the output arcs), `src/vnet/adj/adj_midchain.c` 68 to 97 and
  `adj_midchain_node.c` 220 (tunnels bypass interface-output),
  `src/vnet/interface_output.c` 536 to 668 and 1364 to 1387 (the
  interface-output arc runs only on hardware-backed interfaces),
  `src/vnet/interface/tx_queue.rst` 16 to 57 and 115 to 128 (shared tx
  queues take a driver lock; placement per thread),
  `src/vlib/buffer_node.h` 440 to 460, `src/vlib/threads.c` 1665 to
  1709 and `src/vlib/main.c` 1518 to 1528 (the frame-queue handoff
  primitive, 64 elements, drained by every worker's loop).

v0 and its plugin (GPL, read for study; `git log --follow` on every file):

- osvbng at bbcf9e00: `pkg/config/qos/qos.go` 9 to 108,
  `pkg/config/qos/aggregate.go` 18 to 211, `pkg/config/types.go` 41 to
  48, `pkg/config/servicegroup/servicegroup.go` 27 to 32,
  `pkg/svcgroup/resolver.go` 21 to 283, `pkg/svcgroup/apply.go` 44 to
  166, `pkg/southbound/policy.go` 8 to 10, `pkg/southbound/vpp/qos.go`
  3 to 286 and 337 to 400, `pkg/southbound/vpp/qos_aggregate.go` 62 to
  242, `pkg/southbound/vpp/vpp.go` 31 to 34,
  `pkg/handlers/conf/qos/aggregate.go` 44 to 188,
  `pkg/handlers/oper/qos/scheduler_set.go` 42 to 83,
  `pkg/handlers/oper/subscriber/mutate.go` 42 to 84,
  `internal/subscriber/mutation.go` 58 to 197,
  `internal/subscriber/component.go` 410 to 627,
  `internal/ipoe/setup.go` 195 to 201, `internal/ipoe/mutation.go` 62
  to 95, `internal/pppoe/setup.go` 108 to 114,
  `internal/pppoe/component.go` 1718 to 1757, `pkg/aaa/attributes.go`
  22 to 29, `plugins/auth/radius/{coa.go 300 to 540, defaults.go 77 to
  159, dictionary.go 9 to 30, provider.go 460 to 517}`,
  `plugins/auth/http/defaults.go` 101 to 112,
  `contrib/freeradius/dictionary.osvbng` 16 to 26,
  `docs/configuration/qos.md`, `docs/configuration/service-groups.md`
  17, 42 to 43, `docs/configuration/plugins/auth-radius.md` 319 to 333,
  `docs/architecture/QOS.md` 49 to 101; suites
  `tests/19-ipoe-linux-client-cake`, `tests/51-ipoe-hqos-svlan`,
  `tests/52-pppoe-hqos-svlan` (robot, clab, config, the two no-qos
  variants), `tests/hqos_check.py`, `tests/qos_checks.py`,
  `tests/23-radius-coa`; CHANGELOG entries #120, #206, #394.
- osvbng's context at 22cc2bc: `design/qos-architecture.md`,
  `design/qos-aggregates.md` (the lockless aggregate design: atomics
  in place of thread pinning, auto-attach by interface walk, the
  two-gate refund), `design/vpp-dataplane/04-workers-and-rx-queues.md`
  (one worker per RX queue, pinned), `design/cgnat-worker-model.md`
  (the subscriber as the unit of affinity, handoff only off-owner,
  the NUMA-local owner set, buffers staying on the receiving node,
  the LAG'd core side crossing once, the reverted all-packets handoff
  and why its KVM measurement does not generalise, the test plan),
  `decisions/0007-cpu-partitioning-intent-config.md` (NUMA placement
  not resolved in-process), `design/performance-and-logging.md` 138.
- osvbng-vpp at ff25936, `plugins/osvbng_qos_sched/` (every file:
  README.md, INTRODUCTION.md, FEATURE.yaml, osvbng_qos_sched.h, .c,
  .api, _api.c, _error.def, cake_shaper.h, cake_drr.h, cake_enqueue.c,
  cake_dequeue.c, cake_handoff.c, cake_hash.c, cake_cobalt.c,
  cake_overhead.c, tests/) and osvbng-vpp-plugin-qos at f4afee6
  (byte-identical src; `context/specs/{cake-scheduler, hqos-qinq,
  full-qos}/{README, DECISIONS, IMPLEMENTATION_SPEC}.md`,
  `code-reviews/PHASE2_CONCURRENCY_DECISION.md`,
  `PHASE2_CONSOLIDATED_FINDINGS.md`, `PHASE6_CRASH_REVIEW.md`).
- `plugins/osvbng_ipoe` and `plugins/osvbng_pppoe`: no policer or
  scheduler reference (v0 policed on the session interface with the
  upstream policer); `plugins/osvbng_punt` (osvbng_punt.h 60 to 63,
  135 to 138, 182 to 215: its own per-thread float bucket).

The oracles and the dictionaries:

- bngblaster 0.9.30 source (`code/bngblaster/src/bbl_access_line.h`
  12 to 54, `bbl_protocols.h` 513 to 552): the TR-101 line TLVs it
  sends; no RADIUS client (grep for radius matches two CSS files).
- FreeRADIUS 3.2.7 `share/dictionary.{mikrotik, ericsson.ab, erx,
  juniper, alcatel.sr, cisco, huawei, rfc4679}`: the vendor rate and
  profile attributes, tabulated in "Oracles and real equipment".

osvbng's own: ADR 0030 point 3 (a `qos` root after OpenConfig's model
as it arrives) and point 4 (profiles, never inline policy), ADR 0034
and 0036 (no interface per session, the DPO shape), ADR 0043 (the MSS
clamp as the pattern for a profile value projected identically to
every member), ADR 0045 points 8 to 10 (the CoA-mutable set, the
services re-run, the resilience), ADR 0047 and rule 12,
`design/cp-admission-pipeline.md` stage 5, `design/up-contract.md`
(the QosPolicy row and the open "rule fidelity" item),
`api/proto/osvbng/up/v1/policy.proto` and `session.proto` (the v0-thin
entities and the ServiceBundle's `ingress_qos_policy_id`,
`egress_qos_policy_id`, `scheduler_rate_kbps`,
`scheduler_profile_id`), `capability.proto` (`qos_scheduler`, bit 8,
read by no code), `internal/cp/pipeline/mss.go` 70 (the services
stage today: the stats interval and the MSS clamp),
`internal/cp/pipeline/pipeline.go` 1553 to 1613 (the entity built
from the context, the AAA layer over the profile),
`internal/cp/aaa/radius/accept.go` 30 to 36 and 246 to 268
(Veesix-Service-Profile 26/66471/1), `das.go` 824 (a VSA of any other
vendor in a CoA is 401), `vpp/plugins/bng_ipoe/bng_ipoe.h` 14 to 94
(the affinity statement: whichever worker RSS delivered to; the
session entry's two cache lines), `bng_ipoe_input.c` 309 to 326 and
`bng_ipoe_encap.c` 235 (the input feature before ip4-flow-classify
and the encap DPO node), `vpp/plugins/bng_pppoe/bng_pppoe.h` 12 to 26,
`vpp/plugins/CLAUDE.md` "Per-plugin requirements",
`research/vpp-dataplane-performance.md` 24 to 37 and 100 to 125 (the
ownership doctrine), `research/radius.md` RAD-29, RAD-32, RAD-64,
RAD-65 and Decisions 3, `research/coa-disconnect.md` DA-15 to DA-38.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| QOS-1 | The SCi MUST be able to set and modify QoS policy per subscriber session | TR-459 5.1 R-24 | done | TestServicesPolicers, TestChangeRates, TestServicesScheduler; tests/32 "The Profile's Rates Hold At The Receiver Both Ways", "The Shaped Rate Holds At The Receiver" |
| QOS-2 | The SCi MUST signal a set of packet matching rules and a set of actions per subscriber session; QoS is an action of the data rules in both directions, applied after decapsulation upstream and before encapsulation downstream | TR-459 5.1 R-21, Table 5 | done | TestServicesPolicers, TestServicesScheduler; tests/32 "The Profile's Rates Hold At The Receiver Both Ways"; tests/33 "Both Voice Streams Are Served Ahead Of Bulk" |
| QOS-3 | The DBNG MUST provide the MS-BNG's QoS mechanisms: scheduling, traffic shaping and traffic policing, as TR-178 7.1.4 and 7.1.6 define them | TR-459 5.1 (the text above R-24) | done | the policer half with #428 and the scheduling half with #429 (the port tree, QOS-23 and QOS-24, with #430): tests/32 "The Profile's Rates Hold At The Receiver Both Ways", "The Shaped Rate Holds At The Receiver"; tests/33 "The Shaped Rate Holds At The Subscriber" |
| QOS-4 | QoS policy templates are Mi configuration pushed to the UP; the SCi carries the per-session selection and parameters | TR-459 4.2.3.1 | done | TestPolicerVerifier, TestProfileNamesAndPolicersDecode, TestSchedulerVerifier, TestSchedulerProfilesAreProjectedPerUP; tests/32 "Configuration With Policers Commits Over gNMI", "Configuration With Schedulers Commits Over gNMI" |
| QOS-5 | The UP performs traffic management per session as instructed by the CP: L2 and L3 QoS marking, forwarding, filtering and QoS rules | TR-459 4.2.2 | done | tests/32 "Exceeding Packets Are Marked", "A One-Rate Policer Holds Its Rate And Counts The Violations", "Voice Is Served Ahead Of Bulk Under Saturation" |
| QOS-6 | The CP MUST program the same PDI, PDR, FAR, URR and QER on the backup UP as on the active for every resilient session | TR-459 5.8 R-166 | done | TestSchedulerProfilesAreProjectedPerUP; tests/32 "Both Members Hold The Same Policers For A Session", "Both Members Hold The Same Scheduler For A Session", "A Switchover To up2 Keeps Every Rate", "A Switchover Back To up1 Keeps Every Rate" |
| QOS-7 | A backup UP by default implements every aspect of the session state including scheduling resources exactly as the active does; QoS is part of the backup's complete set of characteristics | TR-459 4.4.1 | done | as QOS-6; tests/33 "Both Members Hold The Policer And The Scheduler With The Virtual MAC", "A Switchover To up2 Keeps Every Rate" |
| QOS-8 | A UP that advertised Partial State MAY store rather than install a backup session's QoS rules and MUST install them on switchover, reporting resource exhaustion to the CP | TR-459 4.4.10 | n/a | no member advertises partial state (ADR 0021, ADR 0028: every member installs the full entity); QOS-7's default is the only mode |
| QOS-9 | A RADIUS CoA that changes QoS reaches the UP as a session modification only when the UP needs an update, and the CP answers the policy server after the UP's response (DA-33) | TR-459 4.5.33 steps 1 to 3 | done | TestChangeRates; tests/18 "A Rate CoA Rewrites The Policer On Both Members With No Renegotiation"; tests/32 "A Rate CoA Moves The Shaped Rate With No Renegotiation" |
| QOS-10 | Successive modifications of the same QoS value of one session SHOULD be applied in strict order (DA-34) | TR-459 4.5.33 | done | TestChangeSuccessiveAppliesInOrder; tests/18 |
| QOS-11 | The UP MUST support Create QER, Update QER, Remove QER, QER ID, QER Correlation ID, MBR, GBR and Packet Rate (3GPP IEs 7, 14, 18, 109, 28, 26, 27, 94) | TR-459 6 Table 17 | n/a | the SCi is the protobuf contract, not PFCP (ADR 0006); the QER's intent, a per-session maximum bit rate per direction created, updated and removed with the session, is QOS-1, QOS-2 and QOS-9; TS 29.244's encodings are not on disk |
| QOS-12 | The UP MUST be able to rate limit control packets per match criteria (a subscriber, a logical port, the UP), data-trigger packets included, and the CP MUST be able to signal control message priority per match criteria | TR-459 5.2 R-53, R-54 | deferred | admission rate control is the punt path's (the contract's PuntPolicer, cp-admission-pipeline.md open item "Admission rate limiting interplay with UP-side punt policers"), not the subscriber QoS work package; tracked there |
| QOS-13 | The MS-BNG MUST support QoS policy enforcement per subscriber: queuing, shaping and policing on both ingress and egress depending on the classification | TR-178 7.1.1.6 R-297 | done | tests/32 "The Profile's Rates Hold At The Receiver Both Ways", "Voice Is Served Ahead Of Bulk Under Saturation" |
| QOS-14 | The MS-BNG MUST be able to modify the policy per subscriber via RADIUS CoA without tearing down the session | TR-178 7.1.1.2 R-288 | done | tests/32 "A Rate CoA Moves The Received Rate With No Renegotiation", "A Profile CoA Moves A Session Between Policers", "A Rate CoA Moves The Shaped Rate With No Renegotiation"; tests/18 "A Rate CoA Rewrites The Policer On Both Members With No Renegotiation" |
| QOS-15 | The MS-BNG MUST support ingress policing per subscriber session (TR-101 R-208: per user) | TR-178 7.1.2.1 R-305; TR-101 5.2.1 R-208 | done | tests/32 "The Profile's Rates Hold At The Receiver Both Ways"; tests/33 "The Upstream Rate Holds At The Core Side" |
| QOS-16 | The MS-BNG MUST support ingress policing per C-VID, S-VID and S-C-VID pair, and SHOULD per virtual port per user and per group of a user's flows | TR-178 7.1.2.1 R-306, R-307; TR-101 5.2.1 R-209, R-210 | deferred | a policer on the circuit (the EFP) rather than the session is a second binding point with no requirement behind it at M2; the circuit entity gains it when an N:1 deployment asks |
| QOS-17 | The MS-BNG MUST support H-QoS with per EFP shaping; each instance MUST classify traffic; a class MUST be assignable to a queue with a minimum bandwidth guarantee (zero allowed) and a forwarding behaviour; per class queuing within the shaped instance; class scheduling MUST be work-conserving; a configured set of EFPs MUST be shapeable or rate-limitable | TR-178 7.1.4 R-318 to R-325 | done | TestSchedulerVerifier, TestSchedulerProfilesDecode; tests/32 "The Shaped Rate Holds At The Receiver", "Voice Is Served Ahead Of Bulk Under Saturation"; tests/33 "The Shaped Rate Holds At The Subscriber", "Both Voice Streams Are Served Ahead Of Bulk" |
| QOS-18 | The MS-BNG MUST support a 1-rate-3-color (rfc2697) and a 2-rate-3-color (rfc2698) policer per EFP and per CoS within the EFP | TR-178 7.1.6 R-349, R-350 | done | TestPolicerVerifier; tests/32 "The Profile's Rates Hold At The Receiver Both Ways" (2r3c), "A One-Rate Policer Holds Its Rate And Counts The Violations" (1r2c) |
| QOS-19 | Traffic filtering and scheduling policies on an EFP MUST be manually configurable and MUST be configurable through a policy control interaction (AAA) as part of session creation | TR-178 7.1.6 R-342, R-344 | done | TestReadAcceptRates, TestServicesPolicers, TestServicesScheduler; tests/32 "A RADIUS Rate Overrides The Profile's" |
| QOS-20 | The MS-BNG MUST map 802.1Q PCP and IP DSCP to MPLS TC per EFP and set PCP and TC per EFP; MUST map IP classes to the Ethernet priority field and mark drop precedence by DEI and MPLS DE | TR-178 7.1.6 R-345 to R-348, 7.1.2 R-300 to R-304; TR-101 5.2 R-204 to R-206 | deferred | class marking on the core side (PCP, DEI, MPLS TC) is the network instance's and the label switched core's (#399), not the subscriber's policer; a policer's DSCP mark action (QOS-33) is in scope |
| QOS-21 | The MS-BNG SHOULD support ANCP to retrieve the line synchronization rate and multicast data rate for QoS profile adaptation | TR-178 7.1.1.6 R-298 | deferred | no ANCP; the line rates reach the CP in the access line TLVs (RAD-65) when a frontend parses them, and a profile adapted to them is a later feature |
| QOS-22 | A central MS-BNG in a hierarchy rate limits rather than shapes, to avoid cascaded shaping latency; an Internet-access-only scheduling instance MAY be simplified to best-effort rate limiting | TR-178 4.4.3.1, line 2266 | done | TestSchedulerVerifier (the refusal of both); tests/32 "Configuration With Schedulers Commits Over gNMI", the gold and basic profiles of the policing half |
| QOS-23 | The BNG MUST perform at least 3-level hierarchical scheduling toward the Ethernet aggregation network and SHOULD perform 4-level; the levels normally are the BNG port, the access node uplink, the access loop and a logical port or session level | TR-101 5.2 R-196, R-197 | done | R-196 with #430 (the port, the S-VLAN group and the subscriber scheduler), R-197's fourth level deferred (ADR 0060 point 13): internal/cp/qos TestPortSchedulerVerifier, TestPortSchedulersAreProjectedPerUP; tests/32 "The S-VLAN Groups Share The Port By Weight", "The Subscribers Share Their Group By Rate"; tests/33 "A Port Tree Bounds The Session Under Its S-VLAN Group" |
| QOS-24 | The BNG MUST identify the root level by a single physical port and SHOULD by a group of physical ports; the second and third levels by a group of S-VIDs or of C-VID ranges sharing an S-VID; the access loop by a C-VID, S-VID, S-C-VID pair or the line identification; the session by VLAN, line identification, IP address or PPPoE session | TR-101 5.2 R-198 to R-203 | done | with #430: R-198 the logical port by name, R-200 the S-VID group with its rate and weight, R-201 to R-203 the session's scheduler attached from its circuit; R-199 (a group of ports) deferred with the LAG root (ADR 0060 point 13): internal/cp/qos TestPortSchedulersDecode; internal/dataplane/vpp TestPortTreeOfEntityConverts, TestPortSchedulerIsOneUpsert; tests/32 "A Port Tree Commits Over gNMI And Is Hitless For The Port's Sessions", "The Subscribers Share Their Group By Rate" |
| QOS-25 | When line rate parameters arrive through PPP or DHCP, the BNG MUST NOT apply them additively when several sessions share one line | TR-101 5.2 R-207 | deferred | nothing derives a rate from a line parameter at M2 (QOS-21); the rule binds the feature that will |
| QOS-26 | A BNG supporting hierarchical scheduling MUST adjust the user-facing shapers for the multicast groups a user joins; SHOULD debit a provisioned group peak rate; MAY debit per packet | TR-101 6.3.2.3.1 R-276 to R-279 | deferred | no multicast on the UP (capability bit 11 unset); binds the multicast feature |
| QOS-27 | Access loop characteristics reach AAA under Vendor-Id 3561 in the Access-Request (0x01, 0x02, 0x81 to 0x84, 0xFE) and the Accounting-Request (all), never in an Access-Accept; 131 to 142 MUST NOT be in an Access-Request | TR-101 3.9.6 R-165 to R-167, Tables 4 and 5; rfc4679 4 | deferred | RAD-64 carries 1 and 2 today, RAD-65 defers 129 to 142 to a frontend that parses the TR-101 line sub-options; the line rates are evidence to the policy server, never a policy |
| QOS-28 | Line sync rates are 32-bit kbps in the PPPoE tag and the DHCP sub-option but "coded in bits per second" in the rfc4679 sub-attribute; the implementation chooses and records the conversion | TR-101 3.9.4 R-159; rfc4679 3.3.3 to 3.3.12 | deferred | with QOS-27 |
| QOS-29 | srTCM: CIR in bytes of IP packets per second (IP header included, link headers excluded); CBS and EBS in bytes, at least one above zero, each recommended at or above the largest packet | rfc2697 2 | done | TestPolicerVerifier; tests/32 "Configuration With Policers Commits Over gNMI", every rate read as rx-bps-l3 |
| QOS-30 | srTCM metering: buckets C and E share CIR and E fills only from C's overflow; color-blind: green if Tc >= B (decrement Tc), else yellow if Te >= B (decrement Te), else red with no decrement; color-aware restricts a yellow packet to E and leaves red as red | rfc2697 3 | done | tests/32 "A One-Rate Policer Holds Its Rate And Counts The Violations" |
| QOS-31 | trTCM: PIR MUST be >= CIR; PBS and CBS both above zero and recommended at or above the largest packet; rates in bytes of IP packets per second | rfc2698 2 | done | as QOS-29 |
| QOS-32 | trTCM metering: red if Tp < B; else yellow (decrement Tp) if Tc < B; else green (decrement both); color-aware adds the precolor to each test | rfc2698 3 | done | tests/32 "The Profile's Rates Hold At The Receiver Both Ways" |
| QOS-33 | The color is reflected in the DS field, for AF as drop precedence; a service MAY discard red, forward yellow as best effort and green with low drop probability | rfc2697 4, 5; rfc2698 4, 5 | done | tests/32 "Exceeding Packets Are Marked" |
| QOS-34 | The rfc4115 marker: CIR and EIR in bits per second with independent buckets CBS and EBS; green if Tc - B > 0 (decrement Tc), else yellow if Te - B > 0 (decrement Te), else red; in-profile traffic passes one test | rfc4115 2, 3 | n/a | not offered: TR-178 names rfc2697 and rfc2698 (QOS-18), and VPP 26.06 stores a 4115 policer as 2698 code (`policer.rst` 203 to 208), so advertising it would lie; a true 4115 is a later policer type if a customer names it |
| QOS-35 | Filter-Id names a filter list, zero or more per Accept, and MUST NOT affect protocol operation (RAD-29: it names the service profile when the VSA is absent) | rfc2865 5.11 | done | TestAcceptReaderTable; tests/32 "A Profile CoA Moves A Session Between Policers" |
| QOS-36 | No standard RADIUS attribute carries a rate limit; a per-subscriber rate from AAA is a vendor attribute, and Connect-Info (77) is a NAS report only | rfc2865 and rfc2869 (search); rfc2869 5.11 | done | TestReadAcceptRates |
| QOS-37 | In a CoA-Request every attribute is mandatory, an unsupported attribute or value draws a NAK with 401 or 407, and the change is atomic (DA-15, DA-18) | rfc5176 2.3 | done | TestCoAAttributeTable |
| QOS-38 | Filter-Id, Class and Vendor-Specific (0+), Session-Timeout and Idle-Timeout (0-1) MAY appear in a CoA-Request as authorization changes; a present value replaces every existing value of that attribute, an absent one leaves it unchanged (DA-25) | rfc5176 3.6 Note 3 | done | TestChangeRates; tests/32 "A Rate CoA Moves The Received Rate With No Renegotiation"; tests/18 "A Rate CoA On A Profile Without A Policer Is ACKed And Polices Nothing" |
| QOS-39 | A VSA in a CoA-Request serves identification or authorization change, never both at once (DA-21) | rfc5176 3.6 Note 7 | done | TestCoAAttributeTable; tests/18 "Rate Attributes In A Disconnect Are NAKed 401" |
| QOS-40 | Every piece of dataplane state has exactly one writer; the per-packet path takes no locks; flow-to-worker affinity is a design input resolved by deliberate RSS, handoff to the owner, or sharded per-direction state; a writable cache line is never shared between workers | research/vpp-dataplane-performance.md 24 to 37, 100 to 118 (rule 4) | done | the vpp-perf scenarios on hw-x520 (design/qos.md, the two measurement tables); tests/32 "Both Members Hold The Same Policers For A Session", "Both Members Hold The Same Scheduler For A Session" (the owner shown) |
| QOS-41 | Every binapi add of what exists succeeds and changes nothing, every delete of what is absent succeeds, and an add naming an existing object is its new shape in that one handler; a rate change is one call, never a delete and an add | rule 12, ADR 0047 | done | TestIpoeSessionPolicersAreOneUpsert, TestPppoeSessionPolicersAreOneUpsert, TestPolicerOfEntityConverts, TestIpoeSessionSchedulerIsOneUpsert, TestPppoeSessionSchedulerIsOneUpsert, TestSchedulerProfileChangeReappliesItsSessions, TestSchedulerOfEntityConverts; tests/18 "A Rate CoA Rewrites The Policer On Both Members With No Renegotiation"; tests/32 "A Rate CoA Moves The Shaped Rate With No Renegotiation" (the pool index kept) |
| QOS-42 | Nothing that names a port, circuit or session outside one UP is a node-local handle: the hierarchy's tiers are named by the logical port's name and the S-VLAN ids, never by sw_if_index | rule 5, ADR 0052 | done | TestQosBlockFollowsTheLastReport, TestQosBlockCarriesTheScheduler; tests/32 "The Counters Are In The Subscriber State", "The Scheduler Counters Are In The Subscriber State" |
| QOS-43 | The DBNG-UP collects per subscriber packet forwarding statistics and the DBNG-CP polls the UP for a session's statistics for operational use (debugging, show output); the QoS objects' counters (a policer's colors per direction, a scheduler's queued and dropped per class, a tier's rate and share) are readable by session and by logical port name | TR-459 4.2.2, 4.5.46 use case 2 | done | TestQosBlockFollowsTheLastReport, TestQosBlockCarriesTheScheduler, TestCapabilitiesAdvertiseQosPolicer, TestCapabilitiesAdvertiseQosScheduler; tests/32 "The Counters Are In The Subscriber State", "The Scheduler Counters Are In The Subscriber State"; tests/33 "The Scheduler Counters Are In The Subscriber State" |

## Options the spec leaves open, and the choice

Each option is stated with the choice this note recommends. The ADR
decides them, every one put to Brandon through the question tool;
nothing below is chosen inline (rule 8a).

### 1. The policer algorithms offered

TR-178 R-349 and R-350 require rfc2697 and rfc2698 (QOS-18). VPP's
`xlate.c` implements 1R2C, 1R3C (rfc2697) and 2R3C (rfc2698),
refuses MEF5CF1, and stores a 4115 request as 2698 code (`policer.rst`
203 to 208). VPP's 1r3c also deviates from rfc2697: conform takes
from both buckets, so EBS must be configured larger than CBS to get
the RFC's behaviour and VPP does not enforce it (`policer.rst` 124 to
133). v0 offered one type, 2R3C rfc2698, color-blind, with
conform/exceed/violate actions of transmit, drop or mark-and-transmit
(`qos.go` 86 to 108).

Choice: a policer profile has a `type` of ONE_RATE_TWO_COLOR (cir,
bc) or TWO_RATE_THREE_COLOR (cir, pir, bc, be), the OpenConfig
identities, default TWO_RATE_THREE_COLOR; 1R3C is not offered until
the rfc2697 deviation is either patched in our build or documented as
VPP's; rfc4115 is not offered (QOS-34). Color-blind only: nothing
precolors a subscriber's traffic before the policer (QOS-30 and
QOS-32 color-aware rows close as the color-blind branch). Actions per
color: TRANSMIT, DROP, MARK_DSCP with the value (QOS-33). The policer
is implemented by VPP's `vnet_police_packet` on `policer_t` objects we
own (option 2), so the algorithm is upstream's and not ours to get
wrong; the configuration conversion is `xlate.c`'s
`pol_logical_2_physical`, called from our plugin.

### 2. Where policing runs when a session is not an interface

v0 policed on the session interface with the upstream policer's
per-sw_if_index binding (`qos.go` 24 to 137). osvbng has no interface per
session (ADR 0034, ADR 0036): upstream a session is found by
`bng-ipoe-input` on ip4-unicast of the circuit (the bihash on circuit
and source) or by `bng-pppoe-input`, and downstream the packet
reaches `bng-ipoe-encap4` or the PPPoE encap as the DPO of the
client's host route and leaves to the port's interface-output; no
feature arc exists between the DPO and the wire. VPP's policer binds
per interface, per direction (`policer_op.c` 219 to 244), and its
classify path has no worker safety (`policer_node.c` 684, 713).

Options:

- (a) The session plugins police inside their own nodes. The session
  entry carries a policer index per direction into a pool a QoS
  library owns; `bng-ipoe-input` and `bng-pppoe-input` call
  `vnet_police_packet` after the session is found (upstream), the
  encap nodes call it before the rewrite (downstream); the actions
  are applied in place (drop, DSCP mark); counters per thread per
  session. The policer objects are ours: added, updated in place and
  deleted under the barrier by the session add's handler (QOS-41),
  with VPP's `policer.h` included for the struct and the inline and
  `xlate.c`'s conversion linked from the policer plugin's exported
  symbols. The reply-id bug of `policer_input_v2` never matters
  because no binding message is used.
- (b) A separate bng_qos plugin with its own feature nodes: possible
  upstream (a feature after bng-ipoe-input on ip4-unicast, keyed by
  the session index the input node leaves in the buffer opaque),
  impossible downstream without an arc after the DPO; rejected for
  the asymmetry and the second lookup.
- (c) The upstream policer plugin's classify path: a classify table
  per session, no owner, two workers on one bucket (`policer_node.c`
  684); rejected by QOS-40.

Choice: (a). The per-subscriber QoS state lives in a bng_qos library
(`vpp/plugins/bng_qos`: the pools, the owner choice, the handoff
nodes, the scheduler of option 4) that the session plugins link, and
the session add messages of bng_ipoe and bng_pppoe gain the QoS
parameters (the policer per direction, the scheduler reference and
rate), so a session is one call with its QoS and a rate change is one
upsert (QOS-41, ADR 0047's `replace`). TR-459 Table 5 puts QoS on the
data rule itself (QOS-2), which is this shape.

### 3. Which worker owns a subscriber's buckets

`vnet_police_packet` writes three fields with plain stores
(`policer.h` 176, 213 to 227); one policer has one writer or it is
wrong (QOS-40). Upstream, a subscriber's packets land on whichever
access-port RX queue RSS hashed their 5-tuple to, so one subscriber's
flows span workers; downstream likewise from the core port (the
affinity statements of bng_ipoe.h 22 to 30 and bng_pppoe.h 16 to 26).
VPP's own answer is `policer_police` (`police_inlines.h` 65 to 79):
the first packet claims the policer for its worker by CAS and every
later packet on another worker is handed to the owner by a frame
queue. v0's cgnat-worker-model.md argues the same for NAT: the
subscriber is the unit of affinity, the owner is chosen in the
NUMA-local worker set of the access port, handoff happens only for a
packet off its owner, and the one measurement against handoff (a
bimodal RTT on a 12-worker KVM guest at one packet per second) priced
an all-packets handoff on a descheduled vCPU, not this design.

Options:

- (a) First-touch ownership as VPP's policer does: free, but the
  owner is whichever worker saw the first packet, so a subscriber
  whose first packet arrived on the other socket is owned there for
  its lifetime, and the two directions can claim two owners.
- (b) The plugin chooses the owner at session add: a hash of the
  session index into the workers that serve the access port's RX
  queues on the port's NUMA node, the same owner for both directions
  (and for the scheduler and later CGNAT state), recorded on the
  session entry; handoff nodes per direction enqueue only off-owner
  packets (`vlib_buffer_enqueue_to_thread`, drop on congestion
  counted). The owner never crosses the SCi (rule 5): it is the
  plugin's, and a dump shows it.
- (c) Per-worker shards of one subscriber's rate (rate divided by the
  worker count, no handoff): wrong under any imbalance of the
  subscriber's flows across workers, which is the normal case for a
  single elephant flow; rejected.

Choice: (b). The ownership rule is one function in bng_qos that every
per-subscriber stateful service uses, so CGNAT's per-subscriber
state (WP9) lands on the same owner and a subscriber has one worker
for everything it owns. The handoff cost is measured on the hardware
hosts before the ADR's issues close (the exit): throughput against
worker count with (N-1)/N of packets taking one intra-socket handoff,
and the cross-socket case for the LAG'd core side.

### 4. The scheduler: what shapes downstream

VPP 26.06 ships no software scheduler: `vnet/tm` is a hardware
offload framework implemented by the octeon driver alone, `vnet/qos`
records and marks, the DPDK HQoS is gone. v0 built one
(`osvbng_qos_sched`, a CAKE derivative: tins by DSCP, 1024 flows per
tin with DRR, COBALT, triple isolation, overhead compensation, an
owner worker by first touch with handoff, a polling dequeue node on
the owner, re-injection into the output arc). TR-178 requires per
EFP shaping with class queues, a minimum guarantee per class that may
be zero, forwarding behaviours and work-conserving scheduling
(QOS-17), and allows an Internet access instance to be rate limiting
only (QOS-22); it requires no per-flow fairness and no AQM.

Options:

- (a) Rebuild v0's CAKE scheduler to the plugin guide. Its subscriber
  layer is the right ownership model but its hot path is scalar,
  allocates 4096 flows per diffserv4 subscriber eagerly (`osvbng_qos_sched.c`
  563 to 570), skips IPv6 extension headers in the hash (.h 628 to
  630), and most of it is an external contributor's work (the
  provenance below).
- (b) A class scheduler per subscriber: a token-bucket shaper at the
  subscriber's rate, N class queues selected by DSCP (the diffserv3
  and diffserv4 tables, besteffort as one class), strict priority
  across classes with a per-class byte limit, CoDel per class
  (rfc8289, fetched into the corpus for #429),
  overhead compensation per profile (bytes, MPU, ATM cells), no
  per-flow state. Memory per subscriber is a few cache lines plus the
  queued buffers.
- (c) Policing only, both directions, with no scheduler at M2
  (QOS-22's allowance): the smallest build, but TR-178 R-318 to R-325
  are MUSTs on an edge BNG and v0's suites 19, 51 and 52 are the
  parity yardstick.

Choice: (b) as the M2 scheduler, with (c) as the profile's other
mode (a service profile with policers both ways and no scheduler is
valid, as v0's pure-policer template was). CAKE's flow isolation,
COBALT and triple isolation are deferred until a current need names
them, recorded in the ADR. The scheduler's enqueue runs inside the
encap node (the packet's last stop before the wire) on the owner of
the subscriber's downstream (option 5), the dequeue is an input node
enabled per worker while it owns a scheduler (v0's shape, which is
VPP's), and a dequeued packet goes to the port's interface-output.

### 5. The three tiers and their worker model

TR-101 R-196 requires three levels and R-198 to R-203 name them: the
physical port (SHOULD: a group of ports, the LAG) as the root, S-VID
groups or C-VID ranges as the middle, the access loop or session as
the leaf (QOS-23, QOS-24). v0 shipped port, S-VLAN and subscriber
(`qos-aggregates.md`), identified the port by interface name in
config and sw_if_index in the dataplane, resolved a subscriber's
S-VLAN by walking sup_sw_if_index to the outermost single tag, and
made the two upper tiers lockless by per-packet atomics on their own
cache lines: a CAS on each tier's virtual time, a fetch-add on buffer
usage, a CAS on the S-VLAN's DRR word (`osvbng_qos_sched.h` 189 to
243, `cake_shaper.h` 50 to 99, `cake_drr.h` 334 to 398), chosen over
thread pinning to keep RSS spread (hqos-qinq DECISIONS.md 180 to
190). That is the one place v0 chose atomics over ownership, and the
code records what it cost and what it got wrong: a cache line bounce
per packet per core (.h 189 to 192), a 49.9/0.12 split of two equal
children (.h 879 to 888), two of four children starved for 30 s (.h
929 to 940), 75/25 measured as 83.5/16.5 (`cake_drr.h` 176 to 180),
26409 packets of credit issued where 3304 were due (`cake_drr.h` 85
to 92). QOS-40 forbids the per-packet shared write outright.

Options for the port and S-VLAN tiers:

- (a) v0's atomics: rejected by QOS-40 and by the measured defects.
- (b) One owner worker per port tree: every subscriber scheduler on a
  port with a tree is owned by the port's owner, so the subscriber,
  S-VLAN and port tiers are one worker's state, the dequeue walks the
  tree on that worker and feeds the port's tx queue placed on the
  same worker, and the off-owner packets of every subscriber on the
  port take one handoff. This is DPDK's old HQoS model (one scheduler
  thread per port fed by rings) and satisfies QOS-40 as written. The
  cost: a port's shaped downstream is bounded by one worker (several
  Mpps, tens of Gbit/s at 1500 bytes), which is the M2 small ISP's
  10 or 25 Gbit/s access port; a second port is a second owner.
- (c) Credit batching: each worker owns its subscribers' queues and
  draws parent credit from a shared per-tier bucket once per vector,
  not per packet, so the shared line is touched once per 256 packets.
  Keeps RSS spread, but the shared write remains and the fairness of
  the tier is by vector; a documented exception to the doctrine that
  needs its own measurement, and the reason for it (a port above one
  worker's capacity) is not a current requirement.
- (d) Per-worker shards of the port rate: rejected as in option 3.

Choice: (b). The tree is rooted at the logical port (a LAG is a
logical port whose VPP parent is the bond; its members' tx queues
are the owner's to feed), the S-VLAN tier is a named group of S-VIDs
or ranges under the port with a rate and a weight (R-200), the
subscriber tier is the session's scheduler, attached by the plugin
from the session's circuit (the port is the circuit's parent, the
S-VLAN its outer tag) with no per-session topology call (v0's
auto-attach kept). A subscriber on a port without a tree is owned by
its option 3 owner for both directions; a port with a tree moves the
downstream of every subscriber on it to the port's owner (the
upstream policer stays on the subscriber's owner; two directions, two
owners, state that never crosses, the doctrine's third resolution).
Weighted DRR among children of a tier on the owner is ordinary
single-writer DRR; the per-packet CAS and the refund machinery of v0
disappear with the sharing. Oversubscription of children against a
parent is allowed, as v0 allowed. The C-VID range form of R-200 and
a fourth level (R-197) are not built until asked; the tier model
admits them as another group kind.

NUMA: the port's owner is chosen in the worker set of the port's
NUMA node; buffers stay on the node that received them, so a packet
from the other socket's core NIC crosses once (cgnat-worker-model's
bound), and the owner's dequeue to the port's tx is local. The owner
sets are the deployment's (the UP's launch settings place workers and
RX queues, ADR 0048); the plugin reads `vlib_mains[i]->numa_node`.

### 6. Where the rates live in the tree

ADR 0030 point 3 names a `qos` root after OpenConfig's model and
point 4 forbids inline policy on the subscriber. OpenConfig's qos
models a policer as a scheduler of type 1r2c or 2r3c with cir and
pir in bps (uint64), bc and be in bytes, conform, exceed and violate
actions, in a sequenced scheduler-policy applied to an interface's
input and output. Our subscriber is not an interface in the tree,
and the service profile is where a session's services are named.

Choice: a `qos` module with two profile lists and the tiers:

- `qos/policers/policer[name]`: type, cir, pir, bc, be, the three
  actions; the OpenConfig leaves and units (bps as uint64, bytes).
- `qos/scheduler-profiles/scheduler-profile[name]`: the class mode
  (BEST_EFFORT, DIFFSERV3, DIFFSERV4), per-class queue limit, the
  overhead (bytes, MPU, ATM), the AQM target and interval.
- The service profile gains a `qos` container: `upstream-policer` and
  `downstream-policer` leafrefs, `downstream-scheduler` leafref, and
  `downstream-rate` (bps) for the scheduler; a profile that names a
  scheduler and a downstream policer is refused at commit (one or the
  other shapes downstream, v0's rule). The rates a subscriber is
  given are the policer's cir and pir and the scheduler's rate;
  nothing is inline on a subscriber.
- The tiers live on the user plane's logical port, the only place a
  port exists in the tree (ADR 0030: no interfaces root):
  `user-planes/user-plane[name]/logical-ports/logical-port[name]/qos`
  with `rate` and `svlan-groups/svlan-group[name]` (the S-VID set,
  rate, weight), classified entity-disruptive for the sessions on the
  port when the tree appears or disappears and in place otherwise.

The alternative of inline rates on the service profile with no
policer list (fewer lists) was rejected by ADR 0030 point 4 and by
the CoA shape: a profile named by RADIUS is a named thing.

### 7. The units

TR-101 R-159 encodes line rates in kbps; rfc4679 says bits per second
for the same fields; VPP's API takes kbps and bursts in bytes; v0 took
policy rates in kbps and AAA rates in bps and programmed AAA rates
1000x too high until 2026-08-15 (`apply.go` 92 to 94, commit
8c6d4525). OpenConfig's leaves are bps as uint64. A RADIUS integer is
32 bits, so a bps attribute tops out at 4.29 Gbit/s.

Choice: bits per second as uint64 in the tree (OpenConfig's units,
no conversion in the YANG), kbps as a 32-bit integer in the Veesix
rate VSAs (4 Tbit/s headroom; the reader multiplies by 1000 once, in
the provider, with a comment citing this row), kbps and bytes on the
plugin API (VPP's `xlate.c` units, converted once in the driver). One
conversion per boundary, each named; never a bare number whose unit
is a convention.

### 8. How a rate reaches a session from RADIUS, and what a CoA may change

No standard attribute carries a rate (QOS-36). The dictionaries on
disk show two vendor shapes: a profile name the BNG resolves
(ERX-Qos-Profile-Name, Alc-SLA-Prof-Str, Huawei-Qos-Profile-Name,
Cisco-Policy-Up/Down) and explicit per-direction rate and burst
integers (Huawei 1 to 6, Ericsson-AB 10 to 13, Mikrotik-Rate-Limit as
a string). osvbng has the first shape today: Veesix-Service-Profile
(26/66471/1) selects the whole profile, Filter-Id when the VSA is
absent (RAD-29, Decisions 3). v0 had neither natively: an operator
regex over Cisco-AVPair mapped to internal `qos.*` names, the
upload rate was parsed and never read, and a CoA stored the
attributes without touching the dataplane.

Choice: two more Veesix VSAs, Veesix-Upstream-Rate (26/66471/2) and
Veesix-Downstream-Rate (26/66471/3), integer kbps, each overriding
the rate of the named profile's policer (its cir and pir together,
keeping the profile's burst and type) or scheduler for that session
alone; the profile VSA as today. They sit on the context's AAA layer
with the timers (ADR 0045 point 9), the services stage resolves the
AAA value over the profile's, and the entity's resolved rates reach
every member. Other vendors' rate attributes are not read (rule 8a: a
deployment that has them maps them at its RADIUS server). The CoA
mutable set of ADR 0045 point 8 gains the two rate VSAs; a CoA that
names the profile or a rate re-runs the services stage and
re-asserts the entity through install, which is one upsert per
member (QOS-9, QOS-14, QOS-41). Nothing else changes in the DAS.

### 9. The contract

The ServiceBundle carries the resolved QoS inline: an
`upstream_policer` and `downstream_policer` message (type, cir, pir,
bc, be in the plugin's units, the actions) and a `downstream_scheduler`
(the SchedulerProfile id and the rate), the same values on every
member (rule 10; the MSS clamp's precedent, ADR 0043 point 4). The
`QosPolicy` entity and the ServiceBundle's `ingress_qos_policy_id`,
`egress_qos_policy_id` and `scheduler_rate_kbps` are deleted: a
policer with per-subscriber rates is per session, not a shared
entity, and a name on the wire would make the UP resolve policy.
`SchedulerProfile` stays a per-UP entity (the class structure and
overhead a thousand sessions share) projected by the config
reconciler to every UP, and a new `PortScheduler` entity carries a
logical port's tree (rate, S-VLAN groups) by the port's name (QOS-42).
The capability gains `qos_policer` beside `qos_scheduler`; the CP
refuses a profile with a policer or scheduler on a member without
the bit (ADR 0032 point 5's pattern), and the driver refuses it too,
by name. This is a contract minor version with deletions of draft
fields never set, checked by `make proto-breaking` and decided in the
ADR.

### 10. Provenance of v0's QoS code

Two readers found an external author in the v0 QoS files whom no
provenance record named: Tim Raphael (under two commit identities,
one in osvbng and one in the plugin repos).
In osvbng-vpp his commit 83e99f4 (2026-08-13, 4221 insertions) is in
cake_dequeue.c, cake_enqueue.c, osvbng_qos_sched.c, .h, .api, _api.c,
the error def, the whole of cake_drr.h and cake_shaper.h and all of
tests/; only cake_cobalt.c, cake_handoff.c, cake_hash.c,
cake_overhead.c, FEATURE.yaml, README.md and INTRODUCTION.md have
Brandon-only history. In osvbng his commits 8c6d4525 and b8f47a8e are
in pkg/svcgroup/apply.go, pkg/southbound/sessions.go,
pkg/southbound/vpp/qos.go (the osvbng dump code), qos_aggregate.go,
internal/subscriber/component.go, docs/architecture/QOS.md,
docs/configuration/qos.md, suites 51 and 52's robot files and
configs, tests/common.robot, tests/fixtures/qos and tests/qos_checks.py
(sole author).

No file he touched is ported for this work: the policer
path has no v0 plugin code at all, the scheduler of option 4 is a
fresh design, and the suites of the exit are written from the v0
suites' intent, not their text. A later port of any of them follows
ADR 0085 point 2.

#### Studied, not ported

The first pass read his files for their defects; this one reads them
for what the rewrite should learn: the approach is studied and the
text is not copied, the treatment osvbng-vpp gets as a whole. Three
things earn it.

- A harness before a dataplane. `tests/drr_harness.c` (928 lines)
  links the DRR and shaper inlines against a clock it controls and
  runs the multi-writer paths under pthreads: seventeen checks on the
  arithmetic (refill does not forgive debt, the refill cap, quantum
  overflow, an oversized head packet, escape at zero, round tag wrap,
  a stale round rebased, rate precision, gate accuracy, credit
  proportional to weight, idempotent activation, weight accounting
  under churn) and on the races (admission, the gate under
  contention, the shared reserve's linearizability). Its header
  records the lesson that matters most: the harness asserts
  arithmetic and concurrency invariants only, because a model of the
  dispatch loop built to predict bandwidth shares was wrong by an
  order of magnitude, so shares are measured on a running VPP. The
  exit's bng_qos unit rig takes exactly that scope, the policer
  wrapper's and the class scheduler's arithmetic under a controlled
  clock and never a share prediction; a single-writer scheduler has
  no pthread cases, which is most of his harness gone.
- How a share is measured. `fairness-rig.sh` offers N schedulers
  under one oversubscribed port, each far above its own rate, from
  VPP's packet generator inside the graph so nothing upstream limits
  the offered load; paces every stream explicitly, because unpaced pg
  streams are serviced in creation order and the starved tail reads
  as dataplane unfairness; cycles frame sizes across children,
  because byte DRR must give a 256-byte child the same bytes as a
  1400-byte child; and reads the bytes that left per child.
  `perf-rig.sh` pairs an identical load through one tier and two and
  reads Clocks/Packet per node, with the caveat that a polling
  dequeue node amortizes empty polls over emitted packets, so its
  number compares only within one load profile. `churn-rig.sh`
  deletes interfaces holding queued buffers while the rest saturate
  the tree, the SIGSEGV reproducer of defect 10. The three are the
  method behind every number option 5 quotes. The hardware gates of
  ADR 0060 point 11 take the method, written fresh as `make vpp-perf`
  cases: pg-sourced and paced, mixed frame sizes, bytes per child at
  the receiver, Clocks/Packet compared within one profile, and a
  churn case against the port tree.
- What an operator sees. osvbng #434 added one view per question: a
  session's whole shaping chain (its scheduler with per-class stats,
  its S-VLAN, its port) found by session id, Acct-Session-Id or
  interface plus tags; a port's whole tree with every member's stats;
  CLI renderings with humanized rates; per-class telemetry series,
  after a regression where a missing class label collapsed eight
  tins into one series; and `tests/qos_checks.py`, a checker whose
  every input is a captured file and whose `selftest` subcommand runs
  every assertion against committed positive and negative fixtures,
  so a broken assertion fails on a laptop in seconds instead of
  mid-lab. The ledger had no observability row; QOS-43 adds it. The
  osvbng views are keyed by session and logical port name (QOS-42), never
  sw_if_index, which is the one thing his views keyed on
  (`ifindex.go`, a reverse map the rewrite does not need).

One fact for the record: every file of his in the plugin
repos carries a "Copyright 2026 Veesix Networks Ltd" header, where
the osvbng ones carry "The osvbng Authors".

### 11. Idempotency and the fewest calls

VPP's `policer_add` refuses an existing name (`policer_op.c` 27 to
30) and v0's scheduler enable refused an enabled interface
(`osvbng_qos_sched.c` 484 to 490), so v0's driver tolerated
already-exists and its oper handler did remove-then-add
(`scheduler_set.go` 70 to 77). Choice: the QoS parameters ride the
session add of bng_ipoe and bng_pppoe (both `replace`-capable since
ADR 0047), the handler updates the policer and scheduler objects in
place under the barrier (a rate change rewrites the tokens-per-period
and limits, keeps the buckets and the owner), `PortScheduler` has one
upsert message, and the driver sends nothing for an unchanged
re-assert (QOS-41).

## v0 behavior and audited defects

What v0 did (osvbng bbcf9e00, osvbng-vpp ff25936):

- Config: `qos-policies` map of 2R3C rfc2698 color-blind policers
  (cir and eir kbps, cbs and ebs bytes with derived defaults of one
  second of cir, three actions), a `scheduler {tin-mode, weight}`
  block on a policy switching egress to CAKE at the policy's cir;
  `qos-aggregates` keyed by port interface name with the level
  derived from the presence of `svlans`, rate kbps, weight 1 to 256,
  burst 10 to 150 ms; direction only from the service group's slot
  (`ingress-policy`, `egress-policy`, `upload-rate`, `download-rate`
  in bps).
- Session path: `svcgroup.Resolver` merged the default group, the
  AAA-named group and per-field AAA overrides; `ApplyToSession` ran
  once at bring-up and restore (ipoe/setup.go 195, pppoe/setup.go
  108): uRPF, ACLs, then CAKE at cir or download-rate/1000 plus an
  ingress policer, or policers both ways; named VPP policers
  `sub_<swif>_in` and `_out` bound by the name-based input and output
  messages to the session interface; teardown by the subscriber
  component on the released event.
- The plugin: the subscriber layer owner-threaded by first touch
  with handoff and a polling dequeue on the owner, re-injecting into
  ip4/ip6-output; the port and S-VLAN tiers lockless by per-packet
  atomics; auto-attach by interface walk; a versioned v2 API with a
  capabilities message.
- Suites 19, 51, 52 and the checkers, described under Oracles.

The defects, each proven in the code, none of which the rewrite may
reproduce:

1. Rates at session creation only. No path re-programmed a live
   session from RADIUS: the CoA handler decoded the attributes,
   stripped the addressing set and published a mutation
   (`coa.go` 300 to 368); the IPoE and PPPoE consumers wrote
   `sess.Attributes` and checkpointed (`ipoe/mutation.go` 62 to 95,
   `pppoe/component.go` 1718 to 1757) and never called ApplyQoS or
   ApplyScheduler. The CoA ACKed a change that did nothing. osvbng:
   ADR 0045 point 9's re-run through install, QOS-9 and QOS-14.
2. Re-apply as a silent no-op. `ApplyQoS` and `ApplyScheduler`
   returned early when the in-memory map had the sw_if_index,
   whatever the requested rate (`qos.go` 29 to 34, 200 to 205),
   against `policy.go` 8 to 10's promise of replacement; the v0 design
   note admits it (`qos-architecture.md` "Applying QoS to an interface
   that already has policers is a no-op"). osvbng: QOS-41, one upsert.
3. Dead inputs. `qos.upload-rate` and the service group's
   `upload-rate` were parsed, logged and never read (`resolver.go`
   187, 237; nothing reads `UploadRate`); the HTTP plugin's
   `rate_limit_up` and `rate_limit_down` aliases likewise. Upload was
   only ever the named ingress policy's cir. osvbng: two rate VSAs, both
   read, with a test each.
4. Units. AAA download-rate in bps handed to a kbps API, 1000x, until
   commit 8c6d4525 (2026-08-15). osvbng: option 7.
5. Driver state in process memory keyed by sw_if_index (`vpp.go` 31
   to 34), lost on restart; `ApplyQoS` did not tolerate already-exists
   on replay as the scheduler and aggregate paths did. osvbng: the UP's
   intended-state mirror and adoption (ADR 0022), identity by port
   name (QOS-42).
6. The oper scheduler-set handler dropped the policy's weight and did
   remove-then-add (`scheduler_set.go` 70 to 77), rule 12's banned
   shape; a raw sw_if_index on an operator API, rule 5's.
7. One policer type, color-blind 2R3C, no choice (`qos.go` 93 to 95);
   the osvbng index-based policer API avoided for a VPP bug still present
   in 26.06 (`policer_api.c` 250, 299). osvbng: option 1 and 2 (no
   binding message is used).
8. The aggregate tiers multi-writer by design, with the measured
   fairness and starvation defects listed in option 5, and the S-VLAN
   tier and weighted DRR added by PR #15 with no spec on disk; the
   scheduler spec's lazy allocation and IPv6 extension header walk
   accepted and never implemented; enable and create not idempotent.
9. No HA projection of schedulers: nothing in the QoS files knows an
   SRG; scheduler state was rebuilt by ApplyToSession on restore
   (`restore.go` 453). osvbng: QOS-6 and QOS-7, the entity on every
   member.
10. The suites measured the plugin's own counters over vppctl, not
    the oracle's received rate (`hqos_check.py` 18 to 23, 161 to
    211), and suite 19 asserted no rate at all; a dataplane crash
    under PPPoE churn and IPoE reconnect refusals were found while
    building 51 and 52 and left outside scope (51 robot 15 to 19).
11. An empty `service-groups:` map panicked the resolver
    (`osvbng-noqos.yaml` header); `ReverseFromSession` dead code;
    `osvbng_cake_sched_v2_dump` sent by Go to a plugin that has no
    such message.

## Oracles and real equipment

- bngblaster 0.9.30 (the lab image `veesixnetworks/bngblaster:0.9.30`)
  generates the downstream streams v0's suites measured (500 pps x
  1400 bytes per session, `config/subscribers/config.json` 10 to 66)
  and reports per-stream received rate and loss; it has no RADIUS
  client, so a RADIUS-driven rate is proven by the FreeRADIUS lab
  server's `users` file and dictionary (the Veesix dictionary of
  tests/06 and its siblings gains attributes 2 and 3) and a CoA by
  radclient as tests/18 does. It sends the TR-101 line TLVs 0x81 to
  0x8e with the unit the tag defines (kbps, R-159); no rate VSA
  concerns it.
- Measurement: a shaped rate is proven at the receiver, bngblaster's
  stream statistics upstream and downstream, within a tolerance the
  suite states, never from the plugin's own dequeue counters alone
  (v0 defect 10); the plugin's counters are a second observation.
  Share distribution across S-VLAN groups and subscribers follows
  v0's plan (port 8000, S-VLANs 6000, 3000, 3000, subscribers 2000,
  8000, 4000x4; shares 50/25/25 within 5 points and 10/40/12.5x4
  within 4 points) read from the streams.
- Throughput and the handoff cost are not measurable on the af-packet
  rig (one RX queue, no RSS, no pinning: `TESTING.md` 3 to 17 of the
  v0 plugin says the same): they run on the hardware hosts (ADR 0053,
  `design/test-hosts.md`), release build, `make vpp-perf`, with the
  numbers recorded in the design doc: Clocks/Packet of the policed
  input path, the enqueue and the dequeue, throughput against worker
  count with and without the owner handoff, the cross-socket case on
  hw-mlx5's two NUMA nodes.
- FreeRADIUS 3.2.7's dictionaries name the vendor shapes of option 8;
  no dictionary documents the value format of a string rate
  (Mikrotik-Rate-Limit), which is why none is read.
- The unit conflict of QOS-28 (TR-101 kbps against rfc4679 bps for
  the same sub-attributes) is recorded for the frontend that parses
  the line TLVs; which the access nodes send is not on disk.
- Real access equipment: none read for this note; an OLT's S-VLAN per
  PON port is the R-200 group the S-VLAN tier models, and TR-178 7.1.5
  describes the EFP forms a customer-facing port classifies.

## No-lock-in and resilience answers

Rule 9:

- A second access protocol: the policer and scheduler are resolved by
  the pipeline core's services stage from the service profile and
  the AAA layer, carried on the ServiceBundle every session entity
  has, and installed by the session plugins' add; PPPoE and IPoE take
  one path today, and L2TP's session entity carries the same bundle.
  No frontend file is touched.
- A second transport: the tiers are named by the logical port and the
  S-VID; a VXLAN or pseudowire transport is a port whose tree has no
  S-VLAN groups, or groups keyed by the arrival's tag inside the
  tunnel; the plugin attaches from the circuit's parent and outer
  tag, both already on the circuit entity (ADR 0028).
- A non-VPP UP: the contract carries OpenConfig's policer vocabulary
  (type, cir, pir, bc, be, actions) and a scheduler profile and port
  tree with no VPP word; `vnet_police_packet` is this driver's choice
  of implementation. The capability bits gate both.
- Hardcoded policy: none. The types, rates, bursts, actions, classes
  and tiers are the operator's or RADIUS's; the defaults are
  OpenConfig's identities and the schema's; the worker owner is the
  plugin's and never a policy.

Rule 10 (the resilience contract): the session entity with its QoS
reaches every member placement names, the backup installing the
policers and the scheduler exactly as the active (QOS-6, QOS-7, the
4.4.1 default; no partial state), so a switchover changes who
forwards and nothing of what either holds; the port tree is per UP
configuration projected to the UP that owns the port, present on both
members of a group because each has its own ports. A CoA changes
what both hold (ADR 0045 point 10). CP failover: the rates are on the
session context's AAA layer and the profile in the committed tree,
restored from the journal; the UP keeps policing and shaping without
the CP (ADR 0003). The exit suites switch a two-UP group both ways
with the streams running and the shaped rate holding on the new
active.

## Exit

- Unit: `internal/cp/qos` (the module, the verifiers, the profile
  lists, the SchedulerProfile and PortScheduler entities projected per
  UP), `internal/cp/pipeline` (the services stage resolving the
  policers and the scheduler, the AAA rate layer, the CoA re-run),
  `internal/cp/aaa/radius` (attributes 2 and 3 in an Accept and a
  CoA), `internal/dataplane/vpp` (the session add with QoS, the
  upsert, the port tree, the capability refusals).
- Plugin: bng_qos's unit rig for the policer wrapper and the
  scheduler's DRR and shaper arithmetic; `make vpp-perf` numbers on
  the hardware hosts for the input path with a policer, the enqueue,
  the dequeue and the handoff, before the implementation issues
  close, with the share, Clocks/Packet and churn cases built the way
  option 10's study records.
- Observability (QOS-43): the policer and scheduler counters on the
  session's and the logical port's operational state, read in the
  labs through the CP by name, with the checker's assertions proven
  against committed fixtures before a lab run.
- Labs: tests/32-ipoe-qos (v0 19 and 51's intent: rates from the
  profile proven at the receiver both directions, the three-tier
  shares, a RADIUS rate override, a switchover both ways),
  tests/33-pppoe-qos (v0 52's intent on PPPoE), and tests/18-radius-coa
  extended with a rate change and a profile change proven at the
  receiver with no session renegotiation; suites 03, 10 and 21 green
  on the same images.
