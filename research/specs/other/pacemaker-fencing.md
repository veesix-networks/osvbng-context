# Pacemaker fencing (STONITH) and the two-node cluster

Source: https://github.com/ClusterLabs/pacemaker/blob/main/doc/sphinx/Pacemaker_Explained/fencing.rst
Source: https://github.com/ClusterLabs/pacemaker/blob/main/doc/sphinx/Pacemaker_Explained/cluster-options.rst
Source: https://github.com/ClusterLabs/pacemaker/blob/main/doc/sphinx/Clusters_from_Scratch/active-passive.rst
Source: https://github.com/ClusterLabs/pacemaker/blob/main/doc/sphinx/Clusters_from_Scratch/fencing.rst
Fetched: 2026-12-06

The reStructuredText sources of the published ClusterLabs documents
("Pacemaker Explained" and "Clusters from Scratch") on the main branch.
Passages quoted verbatim, reST markup removed.

## Pacemaker Explained, "Fencing"

### What Is Fencing?

*Fencing* is the ability to make a node unable to run resources, even when
that node is unresponsive to cluster commands.

Fencing is also known as *STONITH*, an acronym for "Shoot The Other Node In
The Head", since the most common fencing method is cutting power to the node.
Another method is "fabric fencing", cutting the node's access to some
capability required to run resources (such as network access or a shared
disk).

### Why Is Fencing Necessary?

Fencing protects your data from being corrupted by malfunctioning nodes or
unintentional concurrent access to shared resources.

Fencing protects against the "split brain" failure scenario, where cluster
nodes have lost the ability to reliably communicate with each other but are
still able to run resources. If the cluster just assumed that uncommunicative
nodes were down, then multiple instances of a resource could be started on
different nodes.

The effect of split brain depends on the resource type. For example, an IP
address brought up on two hosts on a network will cause packets to randomly be
sent to one or the other host, rendering the IP useless. For a database or
clustered file system, the effect could be much more severe, causing data
corruption or divergence.

Fencing is also used when a resource cannot otherwise be stopped. If a
resource fails to stop on a node, it cannot be started on a different node
without risking the same type of conflict as split-brain. Fencing the original
node ensures the resource can be safely started elsewhere.

### Fence Devices

Since fencing devices will be used to recover from loss of networking
connectivity to other nodes, it is essential that they do not rely on the same
network as the cluster itself, otherwise that network becomes a single point of
failure.

Since loss of a node due to power outage is indistinguishable from loss of
network connectivity to that node, it is also essential that at least one fence
device for a node does not share power with that node. For example, an
on-board IPMI controller that shares power with its host should not be used as
the sole fencing device for that host.

Since fencing is used to isolate malfunctioning nodes, no fence device should
rely on its target functioning properly. This includes, for example, devices
that ssh into a node and issue a shutdown command (such devices might be
suitable for testing, but never for production).

### Special Meta-Attributes for Fencing Resources (table rows pcmk_delay_max, pcmk_delay_base)

pcmk_delay_max (default 0s): Enable a delay of no more than the time specified
before executing fencing actions. Pacemaker derives the overall delay by taking
the value of pcmk_delay_base and adding a random delay value such that the sum
is kept below this maximum. This is sometimes used in two-node clusters to
ensure that the nodes don't fence each other at the same time.

pcmk_delay_base (default 0s): Enable a static delay before executing fencing
actions. This can be used, for example, in two-node clusters to ensure that the
nodes don't fence each other, by having separate fencing resources with
different values. The node that is fenced with the shorter delay will lose a
fencing race. The overall delay introduced by pacemaker is derived from this
value plus a random delay such that the sum is kept below the maximum delay. A
single device can have different delays per node using a host map (since
2.1.2), for example node1:0s;node2:5s.

### Fencing and Quorum

In general, a cluster partition may execute fencing only if the partition has
quorum, and the fencing-enabled cluster property is set to true. However, there
are exceptions:

* The requirements apply only to fencing initiated by Pacemaker. If an
  administrator initiates fencing using the stonith_admin command, or an
  external application such as DLM initiates fencing using Pacemaker's C API,
  the requirements do not apply.

* A cluster partition without quorum is allowed to fence any active member of
  that partition. As a corollary, this allows a no-quorum-policy of suicide to
  work.

* If the no-quorum-policy cluster property is set to ignore, then quorum is not
  required to execute fencing of any node.

## Pacemaker Explained, "Cluster-Wide Configuration" (cluster options table)

### no-quorum-policy (default stop)

What to do when the cluster does not have quorum. Allowed values:

* ignore: continue all resource management
* freeze: continue resource management, but don't recover resources from nodes
  not in the affected partition
* stop: stop all resources in the affected cluster partition
* demote: demote promotable resources and stop all other resources in the
  affected cluster partition (since 2.0.5)
* fence: fence all nodes in the affected cluster partition (since 2.1.9)
* suicide: same as fence (deprecated since 2.1.9)

### priority-fencing-delay (default 0)

Apply this delay to any fencing targeting the lost nodes with the highest total
resource priority in case we don't have the majority of the nodes in our
cluster partition, so that the more significant nodes potentially win any
fencing match (especially meaningful in a split-brain of a 2-node cluster). A
promoted resource instance takes the resource's priority plus 1 if the
resource's priority is not 0. Any static or random delays introduced by
pcmk_delay_base and pcmk_delay_max configured for the corresponding fencing
resources will be added to this delay. This delay should be significantly
greater than (safely twice) the maximum delay from those parameters. (since
2.0.4)

### have-watchdog / fencing-watchdog-timeout

have-watchdog: Whether watchdog integration is enabled. This is set
automatically by the cluster according to whether SBD is detected to be in use.
User-configured values are ignored. The value true is meaningful if diskless
SBD is used and fencing-watchdog-timeout is nonzero. In that case, if fencing
is required, watchdog-based self-fencing will be performed via SBD without
requiring a fencing resource explicitly configured.

fencing-watchdog-timeout (default 0): If nonzero, and the cluster detects
have-watchdog as true, then watchdog-based self-fencing will be performed via
SBD when fencing is required.

If this is set to a positive value, lost nodes are assumed to achieve
self-fencing within this much time.

If this is set to 0 (the default), the cluster will never assume watchdog-based
self-fencing.

Warning: When used, this timeout must be larger than SBD_WATCHDOG_TIMEOUT on
all nodes that use watchdog-based SBD, and Pacemaker will refuse to start on
any of those nodes where this is not true for the local value or SBD is not
active. When this is set to a negative value, SBD_WATCHDOG_TIMEOUT must be set
to the same value on all nodes that use SBD, otherwise data corruption or loss
could occur.

## Clusters from Scratch, "Create an Active/Passive Cluster", topic "Quorum"

If a cluster splits into two (or more) groups of nodes that can no longer
communicate with each other (a.k.a. *partitions*), *quorum* is used to prevent
resources from starting on more nodes than desired, which would risk data
corruption.

A cluster has quorum when more than half of all known nodes are online in the
same partition, or for the mathematically inclined, whenever the following
inequality is true:

```
total_nodes < 2 * active_nodes
```

For example, if a 5-node cluster split into 3- and 2-node paritions, the 3-node
partition would have quorum and could continue serving resources. If a 6-node
cluster split into two 3-node partitions, neither partition would have quorum;
Pacemaker's default behavior in such cases is to stop all resources, in order
to prevent data corruption.

Two-node clusters are a special case. By the above definition, a two-node
cluster would only have quorum when both nodes are running. This would make the
creation of a two-node cluster pointless. However, Corosync has the ability to
require only one node for quorum in a two-node cluster.

The pcs cluster setup command will automatically configure two_node: 1 in
corosync.conf, so a two-node cluster will "just work".

NOTE: You might wonder, "What if the nodes in a two-node cluster can't
communicate with each other? Wouldn't this two_node: 1 setting create a
split-brain scenario, in which each node has quorum separately and they both
try to manage the same cluster resources?"

As long as fencing is configured, there is no danger of this. If the nodes lose
contact with each other, each node will try to fence the other node. Resource
management is disabled until fencing succeeds; neither node is allowed to
start, stop, promote, or demote resources.

After fencing succeeds, the surviving node can safely recover any resources
that were running on the fenced node.

If the fenced node boots up and rejoins the cluster, it does not have quorum
until it can communicate with the surviving node at least once. This prevents
"fence loops," in which a node gets fenced, reboots, rejoins the cluster, and
fences the other node. This protective behavior is controlled by the
wait_for_all: 1 option, which is enabled automatically when two_node: 1 is
configured.

## Clusters from Scratch, "Configure Fencing"

### What is Fencing?

Fencing protects your data from being corrupted, and your application from
becoming unavailable, due to unintended concurrent access by rogue nodes.

Just because a node is unresponsive doesn't mean it has stopped accessing your
data. The only way to be 100% sure that your data is safe, is to use fencing to
ensure that the node is truly offline before allowing the data to be accessed
from another node.

In order to guarantee the safety of your data, fencing is enabled by default.

NOTE: It is possible to tell the cluster not to use fencing, by setting the
fencing-enabled cluster property to false ... However, this is completely
inappropriate for a production cluster. It tells the cluster to simply pretend
that failed nodes are safely powered off. Some vendors will refuse to support
clusters that have fencing disabled. Even disabling it for a test cluster means
you won't be able to test real failure scenarios.

### Choose a Fence Device

The two broad categories of fence device are power fencing, which cuts off
power to the target, and fabric fencing, which cuts off the target's access to
some critical resource, such as a shared disk or access to the local network.

Power fencing devices include:

* Intelligent power switches
* IPMI
* Hardware watchdog device (alone, or in combination with shared storage used
  as a "poison pill" mechanism)

Fabric fencing devices include:

* Shared storage that can be cut off for a target host by another host (for
  example, an external storage device that supports SCSI-3 persistent
  reservations)
* Intelligent network switches

Using IPMI as a power fencing device may seem like a good choice. However, if
the IPMI shares power and/or network access with the host (such as most onboard
IPMI controllers), a power or network failure will cause both the host and its
fencing device to fail. The cluster will be unable to recover, and must stop
all resources to avoid a possible split-brain situation.
