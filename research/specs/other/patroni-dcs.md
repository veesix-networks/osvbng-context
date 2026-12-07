# Patroni: the DCS leader lock, its timing, and DCS failsafe mode

Source: https://github.com/patroni/patroni/blob/master/docs/README.rst
Source: https://github.com/patroni/patroni/blob/master/docs/dynamic_configuration.rst
Source: https://github.com/patroni/patroni/blob/master/docs/dcs_failsafe_mode.rst
Source: https://github.com/patroni/patroni/blob/master/docs/watchdog.rst
Source: https://github.com/patroni/patroni/blob/master/docs/faq.rst
Fetched: 2026-12-06

The reStructuredText sources of the published Patroni documentation
(patroni.readthedocs.io) on the master branch. Passages quoted verbatim, reST
markup removed.

## README, "Planning the Number of PostgreSQL Nodes"

Patroni/PostgreSQL nodes are decoupled from DCS nodes (except when Patroni
implements RAFT on its own) and therefore there is no requirement on the
minimal number of nodes. Running a cluster consisting of one primary and one
standby is perfectly fine. You can add more standby nodes later.

**2-node clusters** (primary + standby) are common and provide automatic
failover with high availability. Note that during failover, you'll temporarily
have no redundancy until the failed node rejoins.

**DCS requirements**: Your DCS (etcd, ZooKeeper, Consul) has to run with **3 or
5 nodes** for proper consensus and fault tolerance. A single DCS cluster can
store information for hundreds or thousands of Patroni clusters using different
namespace/scope combinations.

## Dynamic Configuration Settings

- loop_wait: the number of seconds the loop will sleep. Default value: 10,
  minimum possible value: 1
- ttl: the TTL to acquire the leader lock (in seconds). Think of it as the
  length of time before initiation of the automatic failover process. Default
  value: 30, minimum possible value: 20
- retry_timeout: timeout for DCS and PostgreSQL operation retries (in seconds).
  DCS or network issues shorter than this will not cause Patroni to demote the
  leader. Default value: 10, minimum possible value: 3

Warning: when changing values of loop_wait, retry_timeout, or ttl you have to
follow the rule:

```
loop_wait + 2 * retry_timeout <= ttl
```

- failsafe_mode: Enables DCS Failsafe Mode. Defaults to false.

## DCS Failsafe Mode

### The problem

Patroni is heavily relying on Distributed Configuration Store (DCS) to solve
the task of leader elections and detect network partitioning. That is, the node
is allowed to run Postgres as the primary only if it can update the leader lock
in DCS. In case the update of the leader lock fails, Postgres is immediately
demoted and started as read-only. Depending on which DCS is used, the chances
of hitting the "problem" differ. For example, with Etcd which is only used for
Patroni, chances are close to zero, while with K8s API (backed by Etcd) it
could be observed more frequently.

### Reasons for the current implementation

The leader lock update failure could be caused by two main reasons:

1. Network partitioning
2. DCS being down

In general, it is impossible to distinguish between these two from a single
node, and therefore Patroni assumes the worst case - network partitioning. In
the case of a partitioned network, other nodes of the Patroni cluster may
successfully grab the leader lock and promote Postgres to primary. In order to
avoid a split-brain, the old primary is demoted before the leader lock expires.

### DCS Failsafe Mode

We introduce a new special option, the failsafe_mode. It could be enabled only
via global dynamic configuration stored in the DCS /config key. If the failsafe
mode is enabled and the leader lock update in DCS failed due to reasons
different from the version/value/index mismatch, Postgres may continue to run
as a primary if it can access all known members of the cluster via Patroni REST
API.

### Low-level implementation details

- We introduce a new, permanent key in DCS, named /failsafe.
- The /failsafe key contains all known members of the given Patroni cluster at
  a given time.
- The current leader maintains the /failsafe key.
- The member is allowed to participate in the leader race and become the new
  leader only if it is present in the /failsafe key.
- If the cluster consists of a single node the /failsafe key will contain a
  single member.
- In the case of DCS "outage" the existing primary connects to all members
  presented in the /failsafe key via the POST /failsafe REST API and may
  continue to run as the primary if all replicas acknowledge it.
- If one of the members doesn't respond, the primary is demoted.
- Replicas are using incoming POST /failsafe REST API requests as an indicator
  that the primary is still alive. This information is cached for ttl seconds.

### F.A.Q.

- Why MUST the current primary see ALL other members? Can't we rely on quorum
  here?

  This is a great question! The problem is that the view on the quorum might be
  different from the perspective of DCS and Patroni. While DCS nodes must be
  evenly distributed across availability zones, there is no such rule for
  Patroni, and more importantly, there is no mechanism for introducing and
  enforcing such a rule. If the majority of Patroni nodes ends up in the losing
  part of the partitioned network (including primary) while minority nodes are
  in the winning part, the primary must be demoted. Only checking ALL other
  members allows detecting such a situation.

- What if node/pod gets terminated while DCS is down?

  If DCS isn't accessible, the check "are ALL other cluster members
  accessible?" is executed every cycle of the heartbeat loop (every loop_wait
  seconds). If pod/node is terminated, the check will fail and Postgres will be
  demoted to a read-only and will not recover until DCS is restored.

- What if all members of the Patroni cluster are lost while DCS is down?

  Patroni could be configured to create the new replica from the backup even
  when the cluster doesn't have a leader. But, if the new member isn't present
  in the /failsafe key, it will not be able to grab the leader lock and
  promote.

- What will happen if the primary lost access to DCS while replicas didn't?

  The primary will execute the failsafe code and contact all known replicas.
  These replicas will use this information as an indicator that the primary is
  alive and will not start the leader race even if the leader lock in DCS has
  expired.

## Watchdog support

Having multiple PostgreSQL servers running as primary can result in
transactions lost due to diverging timelines. This situation is also called a
split-brain problem. To avoid split-brain Patroni needs to ensure PostgreSQL
will not accept any transaction commits after leader key expires in the DCS.
Under normal circumstances Patroni will try to achieve this by stopping
PostgreSQL when leader lock update fails for any reason. However, this may fail
to happen due to various reasons:

- Patroni has crashed due to a bug, out-of-memory condition or by being
  accidentally killed by a system administrator.

- Shutting down PostgreSQL is too slow.

- Patroni does not get to run due to high load on the system, the VM being
  paused by the hypervisor, or other infrastructure issues.

To guarantee correct behavior under these conditions Patroni supports watchdog
devices. Watchdog devices are software or hardware mechanisms that will reset
the whole system when they do not get a keepalive heartbeat within a specified
timeframe. This adds an additional layer of fail safe in case usual Patroni
split-brain protection mechanisms fail.

Patroni will try to activate the watchdog before promoting PostgreSQL to
primary. If watchdog activation fails and watchdog mode is required then the
node will refuse to become leader. When deciding to participate in leader
election Patroni will also check that watchdog configuration will allow it to
become leader at all. After demoting PostgreSQL (for example due to a manual
failover) Patroni will disable the watchdog again. The same happens if the
leader key is lost before PostgreSQL was promoted, for example when the
promotion is cancelled or the pre_promote script fails. Watchdog will also be
disabled while Patroni is in paused state.

By default Patroni will set up the watchdog to expire 5 seconds before TTL
expires. With the default setup of loop_wait=10 and ttl=30 this gives HA loop
at least 15 seconds (ttl - safety_margin - loop_wait) to complete before the
system gets forcefully reset. By default accessing DCS is configured to time
out after 10 seconds. This means that when DCS is unavailable, for example due
to network issues, Patroni and PostgreSQL will have at least 5 seconds (ttl -
safety_margin - loop_wait - retry_timeout) to come to a state where all client
connections are terminated.

Safety margin is the amount of time that Patroni reserves for time between
leader key update and watchdog keepalive. Patroni will try to send a keepalive
immediately after confirmation of leader key update. If Patroni process is
suspended for extended amount of time at exactly the right moment the
keepalive may be delayed for more than the safety margin without triggering the
watchdog. This results in a window of time where watchdog will not trigger
before leader key expiration, invalidating the guarantee. To be absolutely sure
that watchdog will trigger under all circumstances set up the watchdog to
expire after half of TTL by setting safety_margin to -1 to set watchdog timeout
to ttl // 2. If you need this guarantee you probably should increase ttl and/or
reduce loop_wait and retry_timeout.

## FAQ

### Comparison with other HA solutions

Why does Patroni require a separate cluster of DCS nodes while other solutions
like repmgr do not?

Software like repmgr performs communication among the nodes to decide when
actions should be taken.

Patroni on the other hand relies on the state stored in the DCS. The DCS acts
as a source of truth for Patroni to decide what it should do.

While having a separate DCS cluster can make you bloat your architecture, this
approach also makes it less likely for split-brain scenarios to happen in your
Postgres cluster.

### DCS

What occurs if I lose my DCS cluster?

The DCS is used to store basically status and the dynamic configuration of the
Patroni cluster.

They very first consequence is that all the Patroni clusters that rely on that
DCS will go to read-only mode -- unless DCS Failsafe Mode is enabled.

What occurs if I lose majority in my DCS cluster?

The DCS will become unresponsive, which will cause Patroni to demote the
current read/write Postgres node.

Remember: Patroni relies on the state of the DCS to take actions on the
cluster.

You can use the DCS Failsafe Mode to alleviate that situation.

### Configuration

What is the difference between loop_wait, retry_timeout and ttl?

Patroni performs what we call a HA cycle from time to time. On each HA cycle it
takes care of performing a series of checks on the cluster to determine its
healthiness, and depending on the status it may take actions, like failing over
to a standby.

loop_wait determines for how long, in seconds, Patroni should sleep before
performing a new cycle of HA checks.

retry_timeout sets the timeout for retry operations on the DCS and on Postgres.
For example: if the DCS is unresponsive for more than retry_timeout seconds,
Patroni might demote the primary node as a security action.

ttl sets the lease time on the leader lock in the DCS. If the current leader of
the cluster is not able to renew the lease during its HA cycles for longer than
ttl, then the lease will expire and that will trigger a leader race in the
cluster.
