# PaxosLease: Diskless Paxos for Leases

Source: https://arxiv.org/abs/1209.4187 (PDF: https://arxiv.org/pdf/1209.4187)
Fetched: 2026-12-06

Marton Trencseni, Attila Gazso, Holger Reinhardt. The arXiv copy is
1209.4187v1, posted 19 Sep 2012; the paper circulated from 2010 as a Scalien
technical report. Quoted from the PDF's text layer; pseudocode reproduced as
printed (including its spelling). Typographic quotes are written as plain
double quotes and "approximately" for the tilde sign.

Note on timing: the paper states that PaxosLease needs no clock synchrony and
transmits only timespans. It does not state a clock drift bound in words. Its
proof (section 4) compares the proposer's local timer of length T with the
acceptors' timers of the same length started later, which holds only if a
timespan T measured on an acceptor does not end before the same T measured on
the proposer, that is, if clock rates are close enough over T.

## Abstract

This paper describes PaxosLease, a distributed algorithm for lease
negotiation. PaxosLease is based on Paxos, but does not require disk writes or
clock synchrony. PaxosLease is used for master lease negotation in the
open-source Keyspace and ScalienDB replicated key-value stores.

## 1 Introduction

In a highly-available distributed system, one wishes to avoid single node
failures to cause the entire system to block. Also, "restarting" the system in
case of failure may be harder than restarting a multi-threaded program. Thus,
in distributed systems, leases take the place of locks to avoid starvation. A
lease is a lock with an expiry time. If the owner of the lock fails or becomes
disconnected from the rest, its lease automatically expires and other nodes
can acquire it.

We assume the basic setup is as follows: the system consists of a set of
proposers who follow the proposer's algorithm and a set of acceptors who follow
the acceptor's algorithm. It is assumed the system is non-byzantine, i.e. the
nodes do not cheat (are not hacked) by not following their algorithm. The
number of acceptors is fixed and does not change.

A naive, majority vote type algorithm can be given which correctly solves the
distributed lease problem; correct meaning that the lease is held by no more
than one node at any time. However, this simple algorithm will frequently block
in the presence of many proposers, hence the need for a more sophisticated
approach.

The naive majority algorithm is as follows: proposers start local timeouts for
T seconds and send requests to the acceptors for the lease with timespan T. The
acceptors, upon receiving the request, start a timer for T seconds and sends an
accept message to the proposer. After the timeout, the acceptors clear their
state. If an acceptor receives a request but its state is not empty it either
does not answer or sends a reject message. To make sure only one proposer has
the lease at any time, the proposer must receive accept messages from a
majority of acceptors; then it has the lease until its local timer expires.

Paxos is a majority based algorithm, meaning a majority of the nodes have to be
up and communicating for consensus to be possible. ... In Paxos, acceptors
record their state to disk before sending responses, which guarantees that once
a value (state transition) is chosen, it is chosen at all later times; in other
words, all state machines go through the same sequence of state transitions,
whatever error conditions occur.

Unlike earlier Paxos-based distributed lease algorithms such as Fatlease [3],
PaxosLease does not make any time synchrony assumptions about local clocks of
nodes (no global synchronization is required). Also, Fatlease runs Paxos rounds
in succession for lease commands, whereas PaxosLease makes use of the temporal
nature of leases and avoids this complication altogether for a simpler and
elegant algorithm.

To acquire the lease, PaxosLease proposer nodes propose the value: "node i has
the lease", and will automatically return to the "no one has the lease" state
after the expiry time. Proposers may also extend their leases by proposing the
"node i has the lease" value again before their previous lease expires, and may
optionally release the lease before it expires.

Similar to Paxos, PaxosLease intrinsically handles all relevant failure
conditions:

1. nodes stop and restart
2. network splits
3. message loss and reordering
4. in-transit message delays

## 2 Definitions

A PaxosLease cell consists of proposers and acceptors. We assume there are n
acceptors and any number of proposers. In practice, nodes often act as
proposers and acceptors, but this is an implementation issue and does not
affect the discussion.

A ballot number and a lease together make up a proposal. A lease is made up of
a proposer id (who wishes to become the lease owner) and a timespan T.

Acceptors store the following state information:

1. highest ballot number promised: acceptors ignore messages whose ballot
   number is less than this
2. accepted proposal: the last proposal (ballot number and lease) accepted

There is a globally known maximal lease time M. Proposers always acquire leases
for timespans T < M.

Ballot numbers are globally unique and monotonously increasing per proposer. In
practice, this can is achieved by ballot numbers being made up of a proposer id
field, a restart counter field and a run counter field (at the most significant
end) specific to this run of the proposer. The restart counter is incremented
each time the proposer starts up and is written to stable storage.

PaxosLease preserves the lease-invariant: at any given time, there is no more
than one proposer which holds the lease.

## 3 Basic algorithm

This section describes the basic flow of the algorithm in terms of the
proposer's and acceptor's algorithm. The proposers send prepare and propose
requests, acceptors reply with prepare and propose responses. If all goes well,
it takes two round-trip times for the proposer to acquire the lease.

1. A proposer wishes to acquire the lease for T < M seconds. It generates a
ballot number [request.ballotNumber], and sends prepare request messages to a
majority of acceptors.

2. Acceptors, upon receiving a prepare request check whether the ballot number
[request.ballotNumber] is higher than their local highest ballot number
promised [state.highestPromised]. If it is lower, they either discard the
message or send a prepare response with a reject answer. If it is equal or
higher, the acceptor constructs a prepare response with an accept answer
containing the currently accepted proposal [state.acceptedProposal], which may
be empty. The acceptor sets its highest ballot number promised
[state.highestPromised] equal to the ballot number of the message
[request.ballotNumber] and sends the prepare response back to the proposer.

3. The proposer examines the prepare responses from the acceptors. If a
majority of acceptors responded with empty proposals, meaning they are open to
accept new proposals, the proposer is free to propose itself as the lease owner
for time T. It starts a timer which will expire in T seconds and sends propose
requests containing the ballot number and the lease (its proposer id and T).

```
Proposer::OnPrepareResponse()
{
if (response.ballotNumber != state.ballotNumber)
return // some other proposal
if (response.acceptedProposal == 'empty')
numOpen++
if (numOpen < majority)
return
state.timeout = T
SetTimeout(state.timeout)
request.type = ProposeRequest
request.ballotNumber = state.ballotNumber
request.proposal.proposerID = self.proposerID
request.proposal.timeout = state.timeout
Broadcast(request)
}
Proposer::OnTimeout()
{
state.ballotNumber = empty // set in Proposer::Propose()
state.leaseOwner = false
// set in Proposer::OnProposeResponse()
}
```

4. Acceptors, upon receiving a propose request check whether the ballot number
[request.ballotNumber] is higher than their highest ballot number promised
[state.highestPromised]. If it is lower, they can either discard the message or
send a propose response with a reject answer. If it is equal or higher, the
acceptor accepts the proposal: if starts a timeout which will expire in T
seconds and sets its accepted proposal to the proposal received (if it has
stored a previous proposal, it discards it). It then constructs a propose
response with an accept answer containing the ballot number
[request.ballotNumber]. After the timeout expires the acceptor resets its
accepted proposal to empty. Acceptors never reset their highest ballot number
promised, except when restarting.

5. The proposer examines the propose responses messages. If a majority of
acceptors responded accepting the proposal, the proposer has the lease until
its local timeout (started in step 3) expires. The time at which the proposer
receives the last message necessary for a majority is the time at which it
acquired the lease and may switch its internal state to "I have the lease".

```
Proposer::OnProposeResponse()
{
if (response.ballotNumber != state.ballotNumber)
return // some other proposal
numAccepted++
if (numAccepted < majority)
return
state.leaseOwner = true // I am the lease owner
}
```

Note that acceptors do not store their state to stable storage. Upon restart,
they start out in a blank state. To make sure restarting nodes do not violate
the lease invariant, nodes wait M seconds before rejoining the network. M is a
globally known maximal lease time known to all nodes, and proposers always
acquire leases for T < M seconds.

It is important to note that since all that is transmitted are timespans
(relative times), only the proposer which has the lease knows it has the lease.
It cannot tell other nodes it has the lease (similar to learn messages in
classical Paxos), since other nodes cannot know how much time these learn
messages spent in transit. Thus, only the proposer which has the lease knows it
has the lease. All the other nodes know is that they do not have the lease. In
other words, each proposer has two states regarding the lease: "I do not have
the lease and I don't know who has the lease" and "I have the lease". Of
course, nodes may send out learn messages as hints which may be used in
higher-level applications or heuristics, but this is beyond the scope of this
paper.

It is possible that a proposer cannot get a majority of acceptors to send
favorable responses in steps 3. and 5. above. In this case the proposer may
sleep for a while and then restart its algorithm at step 1. with a higher
ballot number.

## 4 Proof of lease invariance

First we give the reader an intuitive notion of why PaxosLease works. Figure 2.
(above) is a pictorial explanation: the proposer starts its timer before
sending out propose requests, acceptors only start their timer later, before
sending out propose responses, thus, if a majority of acceptors stored the
state and started timers, no other proposer will be able to get the lease
before the proposer's timer expires. No two proposers will simultaneously
believe themselves to be lease holders.

More formally, PaxosLease guarantees that if proposer i receives propose accept
messages from a majority of acceptors for its proposal with ballot number b and
timespan T at time t_now, then if it started its timer at time t_start, no
other proposer will receive a similar majority until t_end = t_start + T.

Part 1. ... However, if a sent an empty prepare response to p its state must
have been empty, its timer must have expired, thus q's timer also expired, thus
q already lost the lease. There is no overlap between p and q's lease.

## 5 Liveness

Paxos-type algorithms such as PaxosLease contain the possibility of dynamical
deadlock: two proposers can continually generate higher and higher ballot
numbers, send prepare requests to acceptors, who continually increase their
highest ballot number promised, and neither of the proposers can get acceptors
to accept their proposals. In practice, this can be worked around by proposers
waiting a small but random time before re-running their algorithm.

## 6 Extending leases

In some situations, once a proposer has the lease, it is important that it can
hold on to it beyond its original lease time. A typical case is when the lease
identifies the master node in a distributed system and it is desirable that a
node can hold on to its mastership for a long time.

To accomodate this, only the proposer's algorithm needs to be modified. In step
3., if a majority responded either with empty proposals or its existing
proposal whose lease has not yet expired, it can propose itself again as the
lease holder. This will allow the proposer to extend its lease by O(T) time.
The acceptor's algorithm does not change.

## 7 Releasing leases

To accomodate this, any proposer may at any point in time send special release
messages to acceptors which contain the ballot number of the lease they wish to
release. Before sending out the release messages, the proposer switches its
internal state from "I have the lease" to "I do not have the lease". If an
acceptor receives a release message, it checks whether its accepted ballot
number matches. If if does, it discards its state; otherwise it does nothing.

## 8 Leases for many resources

A node acting as proposer and acceptor requires no more than approximately 100
bytes of memory per PaxosLease instance, which means it can handle
approximately 10 million resource leases per gigabyte of main memory. This and
the fact that PaxosLease does not require disk syncs or time synchronization
means the algorithm may be used in a wide variety of scenarios for fine-grained
locking.

## 10 Genealogy

Fatlease, described in FaTLease: Scalable Fault-Tolerant Lease Negotiation with
Paxos [3] solves the same problem as PaxosLease, but it is more complicated as
it mimicks the multiple Paxos rounds introduced by the mentioned Google papers,
instead of simply expiring the state of acceptors, as in PaxosLease. Also,
Fatlease requires the nodes to synchronize their clocks, making it unattractive
for realworld use. PaxosLease was inspired by Fatlease and addresses the
aforementioned weaknesses.
