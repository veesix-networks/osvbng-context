# Raft leader election, leader leases, and etcd failure tolerance

Source: https://raft.github.io/raft.pdf
Source: https://github.com/ongardie/dissertation (clients/clients.tex; rendered: stanford.pdf)
Source: https://github.com/etcd-io/website/blob/main/content/en/docs/v3.5/faq.md (rendered: https://etcd.io/docs/v3.5/faq/)
Source: https://github.com/etcd-io/website/blob/main/content/en/docs/v3.5/learning/design-learner.md (rendered: https://etcd.io/docs/v3.5/learning/design-learner/)
Fetched: 2026-12-06

Papers: Diego Ongaro and John Ousterhout, "In Search of an Understandable
Consensus Algorithm (Extended Version)"; Diego Ongaro, "Consensus: Bridging
Theory and Practice", PhD dissertation, Stanford University, 2014. The paper is
quoted from the PDF's text layer; the dissertation from its LaTeX source
(chapter 6 "Client interaction", so the section numbers below are the
dissertation's 6.x). The symbol rendered in the paper as "much less than" is
written here as "<<".

## Raft extended paper

### 5.1 Raft basics

A Raft cluster contains several servers; five is a typical number, which allows
the system to tolerate two failures. At any given time each server is in one of
three states: leader, follower, or candidate. In normal operation there is
exactly one leader and all of the other servers are followers.

### 5.2 Leader election

Raft uses a heartbeat mechanism to trigger leader election. When servers start
up, they begin as followers. A server remains in follower state as long as it
receives valid RPCs from a leader or candidate. Leaders send periodic heartbeats
(AppendEntries RPCs that carry no log entries) to all followers in order to
maintain their authority. If a follower receives no communication over a period
of time called the election timeout, then it assumes there is no viable leader
and begins an election to choose a new leader.

A candidate wins an election if it receives votes from a majority of the
servers in the full cluster for the same term. Each server will vote for at
most one candidate in a given term, on a first-come-first-served basis (note:
Section 5.4 adds an additional restriction on votes). The majority rule ensures
that at most one candidate can win the election for a particular term (the
Election Safety Property in Figure 3). Once a candidate wins an election, it
becomes leader. It then sends heartbeat messages to all of the other servers to
establish its authority and prevent new elections.

Raft uses randomized election timeouts to ensure that split votes are rare and
that they are resolved quickly. To prevent split votes in the first place,
election timeouts are chosen randomly from a fixed interval (e.g., 150-300ms).
This spreads out the servers so that in most cases only a single server will
time out; it wins the election and sends heartbeats before any other servers
time out.

### 5.6 Timing and availability

One of our requirements for Raft is that safety must not depend on timing: the
system must not produce incorrect results just because some event happens more
quickly or slowly than expected. However, availability (the ability of the
system to respond to clients in a timely manner) must inevitably depend on
timing. For example, if message exchanges take longer than the typical time
between server crashes, candidates will not stay up long enough to win an
election; without a steady leader, Raft cannot make progress.

Leader election is the aspect of Raft where timing is most critical. Raft will
be able to elect and maintain a steady leader as long as the system satisfies
the following timing requirement:

```
broadcastTime << electionTimeout << MTBF
```

In this inequality broadcastTime is the average time it takes a server to send
RPCs in parallel to every server in the cluster and receive their responses;
electionTimeout is the election timeout described in Section 5.2; and MTBF is
the average time between failures for a single server. The broadcast time
should be an order of magnitude less than the election timeout so that leaders
can reliably send the heartbeat messages required to keep followers from
starting elections; given the randomized approach used for election timeouts,
this inequality also makes split votes unlikely. The election timeout should be
a few orders of magnitude less than MTBF so that the system makes steady
progress. When the leader crashes, the system will be unavailable for roughly
the election timeout; we would like this to represent only a small fraction of
overall time.

The broadcast time and MTBF are properties of the underlying system, while the
election timeout is something we must choose. Raft's RPCs typically require the
recipient to persist information to stable storage, so the broadcast time may
range from 0.5ms to 20ms, depending on storage technology. As a result, the
election timeout is likely to be somewhere between 10ms and 500ms. Typical
server MTBFs are several months or more, which easily satisfies the timing
requirement.

### 6 Cluster membership changes

In order to avoid availability gaps, Raft introduces an additional phase before
the configuration change, in which the new servers join the cluster as
non-voting members (the leader replicates log entries to them, but they are not
considered for majorities).

### 8 Client interaction

Read-only operations can be handled without writing anything into the log.
However, with no additional measures, this would run the risk of returning
stale data, since the leader responding to the request might have been
superseded by a newer leader of which it is unaware. Linearizable reads must
not return stale data, and Raft needs two extra precautions to guarantee this
without using the log. First, a leader must have the latest information on
which entries are committed. ... Second, a leader must check whether it has been
deposed before processing a read-only request (its information may be stale if
a more recent leader has been elected). Raft handles this by having the leader
exchange heartbeat messages with a majority of the cluster before responding to
read-only requests. Alternatively, the leader could rely on the heartbeat
mechanism to provide a form of lease [9], but this would rely on timing for
safety (it assumes bounded clock skew).

## Ongaro dissertation, chapter 6 "Client interaction"

### 6.2 Routing requests to the leader

Leaders: A server might be in the leader state, but if it isn't the current
leader, it could be needlessly delaying client requests. For example, suppose a
leader is partitioned from the rest of the cluster, but it can still
communicate with a particular client. Without additional mechanism, it could
delay a request from that client forever, being unable to replicate a log entry
to any other servers. Meanwhile, there might be another leader of a newer term
that is able to communicate with a majority of the cluster and would be able to
commit the client's request. Thus, a leader in Raft steps down if an election
timeout elapses without a successful round of heartbeats to a majority of its
cluster; this allows clients to retry their requests with another server.

### 6.4 Processing read-only queries more efficiently

However, without additional precautions, bypassing the log could lead to stale
results for read-only queries. For example, a leader might be partitioned from
the rest of the cluster, and the rest of the cluster might have elected a new
leader and committed new entries to the Raft log. If the partitioned leader
responded to a read-only query without consulting the other servers, it would
return stale results, which are not linearizable.

3. The leader needs to make sure it hasn't been superseded by a newer leader of
which it is unaware. It issues a new round of heartbeats and waits for their
acknowledgments from a majority of the cluster. Once these acknowledgments are
received, the leader knows that there could not have existed a leader for a
greater term at the moment it sent the heartbeats. Thus, the readIndex was, at
the time, the largest commit index ever seen by any server in the cluster.

### 6.4.1 Using clocks to reduce messaging for read-only queries

Up until now, the approach to read-only queries presented has provided
linearizability in an asynchronous model (where clocks, processors, and
messages can all operate at arbitrary speeds). This level of safety requires
communication to achieve: it requires a round of heartbeats to half the cluster
for each batch of read-only queries, which adds latency to the queries. The
remainder of this section explores an alternative in which read-only queries
would avoid sending messages altogether by relying on clocks. LogCabin does not
currently implement this alternative, and we do not recommend using it unless
necessary to meet performance requirements.

Figure 6.3 caption (lease mechanism for read-only queries): To use clocks
instead of messages for read-only queries, the leader would use the normal
heartbeat mechanism to maintain a lease. Once the leader's heartbeats were
acknowledged by a majority of the cluster, it would extends its lease to
start + (election timeout / clock drift bound), since the followers shouldn't
time out before then. While the leader held its lease, it would service
read-only queries without communication.

To use clocks instead of messages for read-only queries, the normal heartbeat
mechanism would provide a form of lease [Gray:1989]. Once the leader's
heartbeats were acknowledged by a majority of the cluster, the leader would
assume that no other server will become leader for about an election timeout,
and it could extend its lease accordingly (see Figure 6.3). The leader would
then reply to read-only queries during that period without any additional
communication. (The leadership transfer mechanism presented in Chapter 3 allows
the leader to be replaced early; a leader would need to expire its lease before
transferring leadership.)

The lease approach assumes a bound on clock drift across servers (over a given
time period, no server's clock increases more than this bound times any other).
Discovering and maintaining this bound might present operational challenges
(e.g., due to scheduling and garbage collection pauses, virtual machine
migrations, or clock rate adjustments for time synchronization). If the
assumptions are violated, the system could return arbitrarily stale
information.

Fortunately, a simple extension can improve the guarantee provided to clients,
so that even under asynchronous assumptions (even if clocks were to
misbehave), each client would see the replicated state machine progress
monotonically (sequential consistency).

## etcd v3.5 FAQ

### Why an odd number of cluster members?

An etcd cluster needs a majority of nodes, a quorum, to agree on updates to the
cluster state. For a cluster with n members, quorum is (n/2)+1. For any
odd-sized cluster, adding one node will always increase the number of nodes
necessary for quorum. Although adding a node to an odd-sized cluster appears
better since there are more machines, the fault tolerance is worse since
exactly the same number of nodes may fail without losing quorum but there are
more nodes that can fail. If the cluster is in a state where it can't tolerate
any more failures, adding a node before removing nodes is dangerous because if
the new node fails to register with the cluster (e.g., the address is
misconfigured), quorum will be permanently lost.

### What is failure tolerance?

An etcd cluster operates so long as a member quorum can be established. If
quorum is lost through transient network failures (e.g., partitions), etcd
automatically and safely resumes once the network recovers and restores quorum;
Raft enforces cluster consistency. For power loss, etcd persists the Raft log
to disk; etcd replays the log to the point of failure and resumes cluster
participation. For permanent hardware failure, the node may be removed from the
cluster through runtime reconfiguration.

It is recommended to have an odd number of members in a cluster. An odd-size
cluster tolerates the same number of failures as an even-size cluster but with
fewer nodes. The difference can be seen by comparing even and odd sized
clusters:

| Cluster Size | Majority | Failure Tolerance |
|:-:|:-:|:-:|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 6 | 4 | 2 |
| 7 | 4 | 3 |
| 8 | 5 | 3 |
| 9 | 5 | 4 |

Adding a member to bring the size of cluster up to an even number doesn't buy
additional fault tolerance. Likewise, during a network partition, an odd number
of members guarantees that there will always be a majority partition that can
continue to operate and be the source of truth when the partition ends.

### Should I add a member before removing an unhealthy member?

etcd employs distributed consensus based on a quorum model; (n/2)+1 members, a
majority, must agree on a proposal before it can be committed to the cluster.
These proposals include key-value updates and membership changes. This model
totally avoids any possibility of split brain inconsistency. The downside is
permanent quorum loss is catastrophic.

## etcd v3.5, "etcd learner design"

### Background, 2.1 Leader isolation

What if the leader becomes isolated from the rest of the cluster? Leader
monitors progress of each follower. When leader loses connectivity from the
quorum, it reverts back to follower which will affect the cluster availability
(see Figure 3).

### Background, 2.3 Cluster Split 2+2

If the cluster is 2-and-2 partitioned, then neither of partition maintains the
quorum of 3. In this case, leadership election happens (see Figure 5).

### Raft Learner

In order to mitigate such availability gaps in the previous section, Raft
section 4.2.1 introduces a new node state "Learner", which joins the cluster as
a non-voting member until it catches up to leader's logs.

### Raft Learner, Features in v3.4

An operator should do the minimum amount of work possible to add a new learner
node. member add --learner command to add a new learner, which joins cluster as
a non-voting member but still receives all data from leader (see Figure 10).

When a learner has caught up with leader's progress, the learner can be
promoted to a voting member using member promote API, which then counts towards
the quorum (see Figure 11).

Learner only serves as a standby node until promoted: Leadership cannot be
transferred to learner. Learner rejects client reads and writes (client
balancer should not route requests to learner). Which means learner does not
need issue Read Index requests to leader.

In addition, etcd limits the total number of learners that a cluster can have,
and avoids overloading the leader with log replication. Learner never promotes
itself. While etcd provides learner status information and safety checks,
cluster operator must make the final decision whether to promote learner or
not.

### Appendix: Learner Implementation in v3.4

This learner node can neither vote nor count as quorum.

etcd server must not transfer leadership to learner, since it may still lag
behind and does not count as quorum. etcd server limits the number of learners
that cluster can have to one: the more learners we have, the more data the
leader has to propagate.
