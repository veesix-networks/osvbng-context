# Research note: CP failover on a pair of boxes without Kubernetes (the leader lock)

Written before implementation, per ADR 0024.

- Issue: vbng #591
- Phase 1 step or work package: ADR 0088 point 5, work package 11
  (the compact pair, shape (b) of ADR 0086)
- Feeds ADRs: 0090

## Question

A compact HA pair (ADR 0086 shape (b): two boxes, each running a CP
and a UP) has user plane failover today and no control plane
failover. The CP's leader election has one backend, a
coordination.k8s.io Lease (ADR 0055, `-lease kubernetes`), and a pair
has no Kubernetes API that both boxes share. So the pair runs one CP:
when its box dies, the surviving UP forwards its sessions for the
fault window (ADR 0026) and no subscriber comes online, renews or
takes a CoA until the box is back. What must hold the lock so that
the second CP takes over, and never both lead at once, on two boxes
an operator already has plus at most something cheap?

Three things a takeover needs today besides the lock are also open
on a pair: a Lease refuses the file configuration store (CPT-18), so
the follower has nowhere to read the leader's generations; Redis
holds the per-subscriber lock and the DHCP relay's transactions
(ADR 0031), and a pair has no shared Redis; and nothing packages a
pair without the charts.

## Sources read

- ADR 0055 (points 1 to 9) and design/cp-takeover.md: the candidate
  is client-go's reference algorithm over three Lease calls, and its
  safety rests on the API server's compare-and-swap
  (`resourceVersion`). A deposed leader exits at RenewDeadline (10 s)
  and the follower acquires only after LeaseDuration (15 s) without
  an observed change, so neither leads for at least 5 s. The fence
  toward the UPs is the association epoch (point 5).
- ADR 0086: the four shapes, rule 3 (nothing in the CP or UP needs
  Kubernetes; a backend is chosen by a flag), and "a second lock
  backend sits behind the same `-lease` flag".
- ADR 0011 (the journal, one writer per shard), ADR 0031 points 3 and
  5 (what Redis holds), ADR 0016 (Redis unreachable refuses new
  admissions).
- The code: `internal/cp/replica` (`candidate.go` 363 lines,
  `mode.go`, `term.go`, `state.go`, `ship_client.go`,
  `ship_server.go`), `internal/cp/lock/lock.go`,
  `internal/cp/ipoe/transactions.go` and `relay.go` (a reply with no
  transaction is dropped as "reply for an unknown transaction" and
  the client retransmits), `internal/cp/config/persist.go` (the
  `Persistence` interface: Save, Confirm, Load), `internal/journal`
  (records by kind with Delete and compaction, metadata with no
  delete), `cmd/osvbng-cp/main.go` (the gate).
- TR-459 Issue 2 (`research/specs/tr-459.md`) 5.6 R-123 (cold
  standby for CPs, MUST), R-125 (warm standby for CPs, SHOULD), R-127
  (hot, MAY). TR-459 says nothing on how redundant CPs elect.
- Two-node practice elsewhere, fetched for this note into
  `research/specs/other/`: corosync votequorum(5) (`two_node`,
  `wait_for_all`, `auto_tie_breaker`), corosync-qdevice(8) and
  corosync-qnetd(8) with the SUSE HA guide's QDevice chapter (the
  third vote), Pacemaker Explained and Clusters from Scratch on
  fencing, keepalived.conf(5) and RFC 9568 (VRRP v3), Patroni's DCS
  and failsafe mode, the Raft paper and Ongaro's dissertation 6.4.1
  (leases and the clock drift bound), etcd's failure tolerance table,
  and PaxosLease (Trencseni, Gazso, Reinhardt, arXiv 2012). Each is
  cited below by its own section names.
- v0: `osvbng/pkg/ha` (`heartbeat.go`, `srg.go`, `manager.go`).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| CPP-1 | At most one CP of a pair leads at any instant, under the loss of any one box, the witness, or the link between any two of the three | ADR 0086 shape (b); ADR 0055 point 6; paxoslease.md section 3 | done | `TestTwoCandidatesNeverBothHoldAMajority`, `TestVoterGrantsOneHolderAtATime`, `TestVoterTellsInstancesOfOneNameApart`, `TestDialVotersRefusesACountedTwice`; tests/50-cp-pair "A Cut Between The Boxes Keeps The Leader" (vbng #591) |
| CPP-2 | The pair keeps or regains a leader after the loss of any one of the three voters, the witness included | ADR 0086 "Consequences"; corosync-qdevice.md (ffsplit) | done | `TestPairLosesWithoutAMajorityAtTheRenewDeadline`, `TestAcquisitionDoesNotWaitOnADeadVoter`; tests/50-cp-pair "The Witness Stopped Changes Nothing", "Killing The Leader Moves The Lead Inside Its Duration" (16.9 s after the kill, the lease 15 s) |
| CPP-3 | A CP leads only while a majority of the three voters has granted it a lease not yet expired by its own clock; a leader that cannot renew on a majority within RenewDeadline stops leading and exits | ADR 0055 points 1 and 6; paxoslease.md section 3 step 5; raft-leases-etcd.md (dissertation 6.2) | done | `TestPairLosesWithoutAMajorityAtTheRenewDeadline`, `TestPairLosesAfterAStall`; tests/50-cp-pair "A Leader Cut From Both Voters Exits And The Follower Leads" (lost 8.8 s after the cut) |
| CPP-4 | Timing uses each node's local monotonic clock only; no clock synchronisation is assumed; the holder counts its lease from the instant before it sent the request, a voter from the instant it received it; LeaseDuration greater than RenewDeadline greater than 1.2 times RetryPeriod | paxoslease.md sections 1 and 4; raft-leases-etcd.md (dissertation 6.4.1); client-go-leaderelection.md; ADR 0055 point 1 | done | `TestVoterGrantsOneHolderAtATime`, `TestPairOptionsBounds`, `TestLeaseWithFileStoreIsRefused` |
| CPP-5 | A voter that starts answers no grant for the longest lease it has been started with, so a promise it forgot in a restart cannot be given twice | paxoslease.md section 3, the note after step 5 | done | `TestVoterIsSilentAfterStart`, `TestVoterSilenceOutlastsAnEarlierLongerLease`, `TestWitnessServesVotesOnly` |
| CPP-6 | Every acquisition carries a term greater than every earlier acquisition's, stored durably by the voters that granted it; the term is ADR 0055 point 4's `ship_term` | ADR 0055 point 4 | done | `TestAcquisitionTermExceedsEveryEarlier`, `TestVoterTermSurvivesRestart`, `TestPairLosesOnALaterTerm` |
| CPP-7 | A candidate that fails to reach a majority gives back the grants it got and retries after RetryPeriod with jitter, so two candidates split one vote each do not hold each other off for LeaseDuration | client-go-leaderelection.md (JitterFactor) | done | `TestSplitVoteReleasesAndRetries`, `TestShortSecondRoundReleases`, `TestCancelledAcquireReleases` |
| CPP-8 | A graceful stop releases the lease on every voter after the critical path has ended, so the follower acquires at its next retry | ADR 0055 point 6, CPT-6 | done | `TestPairReleaseFreesEveryVoter`, `TestPairTakeoverLoadsTheShippedGeneration`; tests/50-cp-pair "A Graceful Stop Hands Over At Once" (1.7 s) |
| CPP-9 | The witness is `osvbng-cp` in witness mode: it serves votes only and keeps only its term in one file; no journal, SCi, CPRi, gNMI, Redis or configuration | Brandon 2026-12-06 (the question tool) | done | `TestWitnessServesVotesOnly`, `TestRunWitness`; tests/50-cp-pair "The Witness Serves Its Vote And Nothing Else" |
| CPP-10 | The follower holds the leader's configuration generations: each generation is a journal record of its own kind, so shipping and the snapshot carry it and a takeover loads it (`-config-store journal`) | ADR 0055 point 5, CPT-18; Brandon 2026-12-06 | done | `TestJournalStoreKeepsTheRetention`, `TestJournalStoreShipsToTheFollower`, `TestPairTakeoverLoadsTheShippedGeneration`; tests/50-cp-pair "No Session Flapped Across The Takeover" |
| CPP-11 | Each box's CP uses the Redis on its own box; a takeover costs the relay's in-flight transactions one client retransmission | ADR 0031 points 3 and 5; Brandon 2026-12-06 | done | tests/50-cp-pair (a Redis per CP) "No Session Flapped Across The Takeover" |
| CPP-12 | The replica's state shows the holder and the term as for the Lease; a metric counts the grants of the last round; a round short of a majority is logged with each voter's answer | ADR 0055 point 8, CPT-21 | done | `TestPairStateAndMetrics` |
| CPP-13 | Both CPs started together with the witness: exactly one leads, the other follows with zero lag; started without a majority reachable: neither leads | corosync-votequorum.md (wait_for_all) | done | `TestTwoCandidatesNeverBothHoldAMajority`; tests/50-cp-pair "One CP Leads And The Other Follows With Zero Lag", "Started Together Exactly One Leads" |
| CPP-14 | A pair that has lost a box and the witness together has no leader; the documented recovery is the operator restarting the survivor with `-lease none` | corosync-qdevice.md (lms, ffsplit); patroni-dcs.md (FAQ, DCS) | done | `TestNoLeaseOnTheJournalStoreLeadsFromIt`; deploy/box/README.md "A pair" |
| CPP-15 | The proof without Kubernetes: two CPs, two UPs in one group, a witness; the leader killed, the inter-box link cut with the witness reachable from both, the leader's box cut from both, the witness stopped, the old leader back; no session flaps and no second Start | ADR 0055 point 9, CPT-26 | done | tests/50-cp-pair, 15 of 15 on the mlx5 host (vbng #591) |

## Options the spec leaves open, and the choice

TR-459 asks for warm standby and leaves election to the implementer.
The options for a pair, each with its failure cases.

### The lock

1. **Two nodes, static priority (keepalived, v0).** The primary leads;
   the secondary leads when it stops hearing the primary. A cut link
   between the boxes with both alive makes both lead (keepalived-vrrp.md:
   RFC 9568 6.4.2, a Backup becomes Active when Active_Down_Timer
   fires, with no other check; keepalived.conf(5) names the "two
   simultaneous masters" and only cleans up ARP afterwards). Here
   both would allocate from the same pools, answer the same DHCP
   clients with different leases, and account the same sessions twice.
   Rejected: it breaks CPP-1 on the most ordinary fault.
2. **Two nodes with power fencing (Pacemaker `two_node`).** votequorum
   with `two_node` sets quorum artificially to 1 (corosync-votequorum.md
   "SPECIAL FEATURES"), and on a split each node tries to fence the
   other, resources stopped until fencing succeeds
   (pacemaker-fencing.md, Clusters from Scratch "Quorum"). The fence
   device must not depend on the cluster network or share power with
   its target (Pacemaker Explained "Fence Devices"), and the race is
   settled by configured delays (`pcmk_delay_base`,
   `priority-fencing-delay`). Every pair needs a reachable BMC and
   fence credentials on both boxes. votequorum's `auto_tie_breaker`
   keeps the partition with the lowest node id on a 50 percent split
   with no third party, which is safe only with fencing, since the
   other half may be alive and serving.
   Rejected: machinery a small ISP does not have, for the same
   guarantee a cheap third vote gives.
3. **An external store (etcd, Consul, Redis Sentinel, or a Kubernetes
   API on a third host).** Three etcd members tolerate one failure,
   two tolerate none (raft-leases-etcd.md, etcd's failure tolerance
   table); Sentinel needs three sentinels; Patroni runs a two-node
   PostgreSQL but its DCS "has to run with 3 or 5 nodes", and a
   primary that cannot update the leader lock demotes
   (patroni-dcs.md, README and "DCS Failsafe Mode"). Pointing `-lease
   kubernetes` at a k3s on a third host reuses the built candidate,
   but the API is then the only lock holder: when it is down the
   leader cannot renew and exits, so the third host becomes a single
   point of failure for the CP, and it needs the Secret store too.
   Rejected: a cluster to run for one key, and a worse failure mode.
4. **A third vote: two CPs and a witness, a lease from a majority of
   three (chosen, Brandon 2026-12-06).** Each of the three nodes is a
   voter; a CP leads while two of the three have granted it a lease
   it still holds by its own clock. This is the quorum device's shape
   (corosync-qnetd(8): a daemon "running outside of the cluster",
   nearly stateless, one able to serve several clusters; ffsplit
   gives its one vote to a single partition) with PaxosLease's lease
   in place of a membership protocol (paxoslease.md). The failure
   cases:
   - The leader's box dies: its grants expire at the voters after
     LeaseDuration and the follower acquires with its own vote and the
     witness's.
   - The follower's box dies: the leader renews with its own vote and
     the witness's. Nothing changes.
   - The witness dies: the leader renews with the follower's vote.
     Nothing changes; the pair is back to two votes and cannot
     survive a second fault until the witness returns (CPP-2).
   - The link between the boxes is cut and both reach the witness:
     the witness has granted the leader, so the follower gets only its
     own vote and stays a follower; the leader keeps leading. No flap.
   - The leader's box is cut from both the follower and the witness:
     it cannot renew, stops at RenewDeadline and exits; the follower
     acquires after LeaseDuration with the witness. Its UP's sessions
     stay forwarded by the fault window (ADR 0026), and the UPs that
     reach the new leader re-associate under it.
   - Both boxes restart together: neither leads until a majority
     answers (CPP-13), then exactly one acquires.
   - A box and the witness are lost together: the survivor has one
     vote and does not lead (CPP-14), as a Patroni primary that loses
     its DCS demotes and qdevice's ffsplit gives no vote without a
     qnetd connection. Its UP forwards for the fault window. The
     operator, having confirmed the other box is down, recovers by
     restarting the survivor with `-lease none`.

### The lease protocol

PaxosLease's acceptor accepts a lease for a timespan and refuses any
other proposer until it expires; a proposer holds the lease from the
last accept that makes a majority until its own timer, started
before it sent the requests, runs out, and only it knows it holds
the lease (paxoslease.md section 3, step 5 and the note after it).
Acceptors keep state in memory only; a restarted node waits the
maximum lease time before rejoining (the same note). Only timespans
cross the wire, never clock readings (sections 1 and 4). We take
that shape with one simplification and one addition:

- One round, not two. A voter's state is a holder and an expiry. A
  request from a candidate is granted when the voter is free, its
  grant expired, or the candidate already holds it; otherwise refused
  with the holder's name. Majorities of three intersect in one voter,
  and that voter promises one candidate at a time, so two candidates
  can never both hold a majority (CPP-1). PaxosLease's prepare round
  with ballot numbers orders many proposers contending at once; with
  two candidates, two that split the vote both fail, give back their
  grants and retry with jitter (CPP-7), which is the reference
  candidate's behaviour on a conflict.
- The term. The Kubernetes Lease counts `leaseTransitions` in one
  place; three voters must agree on it. A voter keeps the highest term
  it has seen in a file and returns it with every answer. Acquisition
  is two requests: the first gathers grants and terms, the second
  carries the highest plus one, and the candidate leads once a
  majority has stored it (CPP-6). Any later majority includes a voter
  that stored it.
- The clock. The holder counts LeaseDuration from the instant it sent
  the request; a voter counts it from the instant it received it, so
  the voter's expiry is never earlier in real time, up to the rate
  drift of two clocks over 15 s. PaxosLease never states that bound;
  Ongaro's dissertation 6.4.1 does for Raft's leases (the lease runs
  to start plus electionTimeout over clockDriftBound) and names what
  breaks it: GC pauses, VM migration, NTP rate changes
  (raft-leases-etcd.md). The client-go reference this CP already
  runs carries the same assumption (skew tolerated, not a skew rate).
  The leader stops at RenewDeadline (10 s), so 5 s of margin covers
  any drift a running clock has, and a pause longer than that is the
  case the exit at RenewDeadline exists for (CPP-4). Go's `time.Now`
  carries a monotonic reading, so a wall clock step moves nothing.

### Where things live on a pair

- **The configuration generations (chosen, Brandon 2026-12-06): in the
  journal.** A new `-config-store journal` keeps each generation as a
  record of a new kind keyed by its number, pruned past
  `-config-retain` with a deletion, so the existing shipping carries
  it in generation order and a snapshot includes it; the follower that
  takes over loads the running generation from its own journal. The
  journal's metadata was the first thought and has no delete, so
  retention would need one; records already have it. The rejected
  alternative was a second stream that copies the file store's files.
- **Redis (chosen, Brandon 2026-12-06): one per box**, the CP on each
  box pointed at its own. With one leader the per-subscriber lock
  never contends. A takeover loses the relay's in-flight
  transactions: a server's reply to a request the old leader relayed
  is dropped as an unknown transaction and the client retransmits
  (`internal/cp/ipoe/relay.go`), the same cost the shipping window
  already has for a lease acknowledged and not shipped (ADR 0055
  "Consequences"). No code change. A replicated Redis needs three
  sentinels for its own failover.
- **The witness (chosen, Brandon 2026-12-06): `osvbng-cp` in witness
  mode**, one image and one binary to release. It runs anywhere both
  boxes reach over IP, ideally apart from both boxes' power and
  network (SUSE's QDevice chapter asks the same of qnetd): a VM, the
  RADIUS host, a container elsewhere.
- **The voters' addresses** are flags, as the UP's CP list is: a CP
  names the other two voters; the witness names none.

## v0 behavior and audited defects

`osvbng/pkg/ha` paired two BNGs by a heartbeat over a gRPC stream
(`heartbeat.go`). On a heartbeat timeout, or no peer within the
timeout at start, `handlePeerLost` moved every group to
`ACTIVE_SOLO` (`srg.go` `PeerLost`): both boxes active on a cut link,
option 1 above. When the peer came back with both active, a node ID
comparison (`winsElection`) demoted one, after both had already
served. v0 had one CP per box with each box's sessions in its own
memory, so dual-active cost duplicate service rather than duplicate
allocation from one pool; in osvbng one journal owns the shard's pools
(ADR 0011), so the same behaviour would hand out one address twice.
The defects recorded for v0's HA sync in research/cp-takeover.md
(D12 to D15) are about state transfer, which ADR 0055's shipping
replaced, and are not reopened here.

## Oracles and real equipment

No protocol oracle is involved: the voters speak our own gRPC
service. The lab proves the lock with containerlab nodes and
iptables cuts, as tests/29 did for the Lease: two CPs and a witness
as containers, the UPs and the subscriber oracles of tests/29, and
no k3s node. The behaviours to observe are the CP's own logs and
state (`lease acquired`, `lease lost`, `/system/state/replica`), the
container restart count of a deposed leader, and the subscriber
evidence tests/29 already reads (no flap, no second Start, no
Accounting-On).

## No-lock-in and resilience answers

- A second access protocol: the lock and the generations' store know
  nothing of any protocol; a takeover is the one restore (ADR 0055).
- A second transport: untouched; nothing crosses the SCi that did not
  before.
- A non-VPP UP: untouched; the UP's only part is the CP address list
  it already has.
- Hardcoded policy: the backend, the voters, the durations and the
  witness are flags with the reference defaults; nothing about which
  box should lead is compiled in, and no priority is invented: the
  first candidate to win a majority leads and keeps leading.
- Backup here and active elsewhere: a CP takeover changes no group's
  state; the groups stay where the journal says (ADR 0055).
- What survives CP failover: what ADR 0055 says, plus the
  configuration generations, which on a pair now travel in the
  journal. The per-box Redis loses only in-flight relay transactions.

## Exit

The Go tests of the voter, the majority candidate and the journal
configuration store; `cmd/osvbng-cp/main_test.go` for the gate with the
new backend and the witness mode; tests/50-cp-pair green twice on a
standing lab: the cases of CPP-13 and CPP-15.
