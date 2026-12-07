# ADR 0090 - A pair's CP leads by a lease from two of three voters; the witness is osvbng-cp; the generations travel in the journal

- Status: Accepted (2026-12-06, Brandon, through the question tool:
  the witness and two of three, the witness as a mode of osvbng-cp, the
  generations in the journal, one Redis per box)
- Date: 2026-12-06
- Deciders: Brandon
- Issue: vbng #591
- Amends: ADR 0055 (a second lock backend beside the Lease), ADR 0086
  (closes "control plane failover without Kubernetes is not built")

## Context

A compact pair (ADR 0086 shape (b)) has a resilient user plane and a
single control plane: leader election has one backend, the
Kubernetes Lease, and two boxes share no API. Losing the CP's box
leaves the other UP forwarding for the fault window with no new
admissions until the box returns. research/cp-pair-lock.md read how
two-node systems elsewhere decide (votequorum's `two_node` with
fencing, qdevice and qnetd, VRRP, Patroni's DCS, Raft, PaxosLease)
and ledgered CPP-1 to CPP-15. Three facts shaped the decision:

- Two votes cannot decide a cut link. Every safe two-node design
  either fences (powers the other box off) or brings a third vote;
  the ones that do neither run both sides active (RFC 9568 6.4.2,
  keepalived, v0's `ACTIVE_SOLO`). Here both sides active means one
  address pool handed out twice.
- A third vote that is the only lock holder (a Kubernetes API or a
  DCS on a third host) makes that host a single point of failure:
  when it is down the leader cannot renew and exits. A third vote
  among three keeps the pair running when the witness is down.
- ADR 0055's takeover needs nothing from Kubernetes but the lock and
  the configuration generations: the journal shipping, the follower
  and the restore are the same on a pair.

## Decision

**On a pair, each CP and a witness are the three voters of a
PaxosLease-style majority lease: a CP leads while two of the three
have granted it a lease it still holds by its own clock. The witness
is `osvbng-cp` in witness mode. The configuration generations are
journal records, so the shipping carries them. Each box's CP uses its
own Redis.**

1. **The backend** (CPP-1 to CPP-3). `-lease pair` beside `none` and
   `kubernetes`, with `-lease-voters` naming the other two voters
   (`host:port`, the peer CP and the witness) and `-lease-vote-listen`
   (default `:9504`) where this CP serves its own vote, from the
   moment it starts, following or leading. The durations are the
   existing `-lease-duration`, `-lease-renew-deadline` and
   `-lease-retry-period` with the same defaults (15 s, 10 s, 2 s) and
   validation. The lease's name is ADR 0055's `<instance>-<shard>`,
   so one witness serves several pairs.
2. **A voter** (CPP-4, CPP-5). Per lease name it keeps a holder and
   an expiry in memory and the highest term it has seen in a file. A
   request names the candidate, the lease and the term it holds (zero
   while acquiring). It is granted when the voter has no holder, its
   holder's grant has expired, or the candidate is the holder; the
   expiry is LeaseDuration from the instant the voter received it. A
   refusal names the holder. Every answer carries the voter's highest
   term, and a request's term above it is written to the file before
   the answer. A voter refuses every request for the longest lease it
   has ever been started with after it starts (PaxosLease's restart
   rule; the longest is kept in the same file, so a voter restarted
   with a shorter `-lease-duration` still outlasts its old grants)
   and refuses a request whose duration exceeds its own
   `-lease-duration`. A grant is to a candidate's name and a random
   instance per process: another process under the same name is
   refused while it holds, so two CPs started with one
   `-replica-name` never both lead. A release from the holding
   instance clears it.
3. **The candidate** (CPP-3, CPP-4, CPP-6, CPP-7). A round sends the
   request to the three voters at once (its own in process) and
   counts grants; the lease is held until the instant before the
   round was sent plus LeaseDuration. An acquisition's round ends as
   soon as its outcome is known (a majority granted, or no longer
   reachable), so a dead voter does not hold it to its wait; a
   renewal hears all three. Acquisition is two rounds: the
   first gathers grants and terms, the second carries the highest
   term plus one; the candidate leads once a majority granted the
   second. A round short of a majority releases what it got and
   retries after RetryPeriod with ADR 0055's jitter, giving back what
   it got even when its own context was cancelled. Renewal is a round
   with the held term every RetryPeriod. The lead ends RenewDeadline
   after the start of the last granted round, checked before every
   round and woken at that instant, so a process paused past it has
   lost whatever a later round grants; a voter answering a term above
   the held one has seen another acquisition and ends the lead too.
   A pair requires LeaseDuration at least RenewDeadline plus
   RetryPeriod and at most an hour (the vote carries milliseconds in
   32 bits). A leader that has lost cuts its SCi and CPRi streams at
   once, with no grace, then ends as ADR 0055 point 6 says (exit 2).
   A graceful stop releases on every voter after the critical path
   (CPP-8). The voters list may not name one voter twice or this CP's
   own vote, which would count one grant twice. The holder a follower
   dials for shipping is the one a refusal named. The candidate
   presents the Lease candidate's surface to main (Acquire, Renew,
   Release, State, the collector), so the gate, the takeover, the
   shipping and the deposed leader's exit are ADR 0055's unchanged.
4. **The term** is the second round's term, written into `ship_term`
   at the takeover as the Lease's transitions count is (ADR 0055
   point 4). Any later majority holds a voter that stored it, so a
   later acquisition's term is greater.
5. **The witness** (CPP-9). `osvbng-cp -lease-witness <listen>` serves
   the vote service and nothing else: no journal, SCi, CPRi, gNMI,
   metrics of a CP, Redis or configuration. Its state is the term
   file under `-data`. It runs anywhere both boxes reach, apart from
   their power and network where the operator can.
6. **The generations** (CPP-10). `-config-store journal` keeps each
   generation as a journal record of a new kind keyed by its number,
   with the store's retention as deletions; the shipping and the
   snapshot carry them and a takeover loads the running generation
   from the follower's own journal. `-lease pair` requires it;
   `-lease kubernetes` keeps requiring the Secret store (CPT-18).
7. **Redis** (CPP-11). One per box, each CP pointed at its own. No
   code changes: with one leader the per-subscriber lock does not
   contend, and a takeover costs the relay's in-flight transactions
   one client retransmission.
8. **Observable** (CPP-12). `/system/state/replica` as ADR 0055 point
   8 (role, name, holder, term, acquired-at, followers);
   `osvbng_cp_leader` and `osvbng_cp_lease_transitions_total` (the
   highest term seen) as there, and `osvbng_cp_lease_votes`, the grants
   of the last round. A round short of a majority is logged with each
   voter's answer.
9. **The recovery the lock cannot make** (CPP-14). A box and the
   witness lost together leave the survivor with one vote and no
   leader; its UP forwards for the fault window. The operator, having
   confirmed the other box is down, restarts the survivor with
   `-lease none`. deploy/box's page says so.
10. **The packaging and the proof** (CPP-13, CPP-15). deploy/box gains
    the pair's settings (the lease, the voters, the journal store) and
    the witness's one command. tests/50-cp-pair proves it without
    Kubernetes: two CPs, a witness, tests/29's UPs and oracles; the
    leader killed, the link between the boxes cut with the witness
    reachable from both, the leader cut from both, the witness
    stopped, the old leader back, a start of all three together.

## Consequences

- A pair needs a third host for the witness. It holds no subscriber
  data and needs only IP reachability from both boxes; without it a
  pair still runs, with ADR 0086's single CP behaviour.
- Safety rests on bounded clock rate drift over LeaseDuration, as the
  Lease candidate's already does: a process paused longer than the 5 s
  between RenewDeadline and LeaseDuration in the instant between a
  granted round and its next check is the case the checks cannot
  cover. Recorded, as Raft's dissertation 6.4.1 records it for leases.
- A graceful stop stops renewing at the signal and releases after the
  components have stopped, up to 13 s later, so the follower may lead
  before the release once the last grants ran out. The old leader's
  streams to the UPs are cut within 3 s of the signal and the
  association epoch fences anything after (ADR 0055 point 5).
- The journal shipping gains a keepalive (10 s, 5 s timeout) and the
  leader's ship listener permits it: a follower whose stream was
  blackholed by a cut link would otherwise wait on the dead
  connection after the link healed and never be fed again (found on
  tests/50; the Kubernetes deployment benefits the same way).
- The CP gains the vote service and the majority candidate in
  internal/cp/replica, a journal record kind, a third configuration
  store and the witness branch in main's wiring; the UP gains nothing
  (its CP address list exists).
- The witness's term file is the one durable thing it holds; losing
  it with one CP's journal at the same time could repeat a term,
  which the shipping's feed decision treats as a stale term and
  answers with a snapshot.

## Alternatives considered

- **Two nodes, static priority (keepalived, v0):** both lead on a cut
  link; rejected (CPP-1).
- **Two nodes with power fencing (votequorum `two_node`, Pacemaker):**
  a BMC and fence credentials on every pair and a fence race;
  rejected for the cheaper third vote.
- **`-lease kubernetes` against a k3s on a third host:** no new lock
  code, but the API is the only lock holder, so its outage deposes a
  healthy leader, and a cluster to run for one key; rejected.
- **etcd, Consul or Redis Sentinel on three hosts:** the same third
  host, more to run; rejected.
- **A separate witness binary:** a second artifact to release for a
  few hundred lines; rejected for a mode of osvbng-cp (Brandon).
- **PaxosLease's two phases with ballots:** ordering for many
  proposers; two candidates resolve a split by releasing and retrying
  with jitter; rejected as machinery the pair does not need.
- **Generations as journal metadata:** metadata has no delete, so
  retention would need one; records already have it.
- **A second stream copying the file store's files:** two transports
  to keep consistent; rejected (Brandon).
- **A replicated Redis:** Sentinel's own failover needs three
  sentinels, for state that lives seconds; rejected (Brandon).
