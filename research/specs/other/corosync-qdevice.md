# corosync-qdevice(8) and corosync-qnetd(8)

Source: https://github.com/corosync/corosync-qdevice/blob/main/man/corosync-qdevice.8
Source: https://github.com/corosync/corosync-qdevice/blob/main/man/corosync-qnetd.8
Source: https://github.com/corosync/corosync/blob/main/man/votequorum_qdevice_poll.3.in
Source: https://github.com/corosync/corosync/blob/main/man/votequorum_qdevice_master_wins.3.in
Source: https://documentation.suse.com/en-us/sle-ha/15-SP7/html/SLE-HA-all/cha-ha-qdevice.html
Fetched: 2026-12-06

Man page dates: corosync-qdevice(8) 2025-10-16, corosync-qnetd(8)
2025-11-10. Passages quoted verbatim from the roff sources, formatting macros
removed. The Red Hat quorum device chapter (RHEL 9 and 10) refused automated
fetches (HTTP 403); the SUSE HA guide chapter is quoted instead as the
vendor-documentation view.

Note: neither man page has a sentence that says in words what happens when
qnetd is unreachable. The relevant statements are the ffsplit passage ("a vote
is not provided if the qnetd connection is not active") and
votequorum_qdevice_poll(3) (a device that stops polling for the timeout "will
be deemed to be dead and its votes removed from the cluster").

## corosync-qdevice(8)

### DESCRIPTION

corosync-qdevice is a daemon running on each node of a cluster. It provides a
configured number of votes to the quorum subsystem based on a third-party
arbitrator's decision. Its primary use is to allow a cluster to sustain more
node failures than standard quorum rules allow. It is recommended for clusters
with an even number of nodes and highly recommended for 2 node clusters.

### CONFIGURATION

model Specifies the model to be used. This parameter is required.
corosync-qdevice is modular and is able to support multiple different models.
The model basically defines what type of arbitrator is used. Currently only net
is supported.

timeout Specifies how often corosync-qdevice should call the
votequorum_qdevice_poll function. It is also used by the net model to adjust
its hearbeat timeout. It is recommended that you don't change this value.
Default is 10000.

sync_timeout Specifies how often corosync-qdevice should call the
votequorum_qdevice_poll function during a sync phase. It is recommended that
you don't change this value. Default is 30000.

votes The number of votes provided to the cluster by qdevice. Default is
(number_of_nodes - 1) or generally sum(votes_per_node) - 1.

quorum.device.heuristics subkey holds the configuration of the heuristics.
Heuristics are set of commands executed locally on startup, cluster membership
change, successful connect to corosync-qnetd and optionally also at regular
times. Commands are executed in parallel. When all commands finish successfully
(their return error code is zero) on time, heuristics have passed, otherwise
they have failed. The heuristics result is sent to corosync-qnetd and there
it's used in calculations to determine which partition should be quorate.

quorum.device.net subkey holds the configuration for model net.

host Specifies the IP address or host name of the qnetd server to be used. This
parameter is required.

port Specifies TCP port of qnetd server. Default is 5403.

algorithm Decision algorithm. Can be one of the ffsplit or lms. (actually there
are also test and 2nodelms, both of which are mainly for developers and
shouldn't be used for production clusters). For a description of what each
algorithm means and how the algorithms differ see their individual sections.
Default value is ffsplit.

tie_breaker can be one of lowest, highest or valid_node_id (number) values.
It's used as a fallback if qdevice has to decide between two or more equal
partitions. lowest means the partition with the lowest node id is chosen.
highest means the partition with highest node id is chosen. And valid_node_id
means that the partition containing the node with the given node id is chosen.
Default is lowest.

connect_timeout Timeout when corosync-qdevice is trying to connect to
corosync-qnetd host. Default is 0.8 * quorum.device.timeout.

keep_active_partition_tie_breaker Can be one of on or off and specifies if keep
active partition tie breaker should be used. When this option is enabled and
tie happens QNetd will prefer partition with members of previously active
(quorate) partition. This is hard-coded behavior of LMS algorithm so this
setting affects only FFSplit algorithm. Default is on.

For corosync-qdevice to work correctly, the nodelist directive has to be used
and properly configured. Also the net model requires that totem.cluster_name
option is set.

### MODEL NET ALGORITHMS

Algorithms are used to change behavior of how corosync-qnetd provides votes to
a given node/partition. Currently there are two algorithms supported.

ffsplit This one makes sense only for clusters with an even number of nodes. It
provides exactly one vote to the partition with the highest number of active
nodes. If there are two exactly similar partitions, it provides its vote to the
partition with higher score. The score is computed as
(number_of_connected_nodes + number_of_connected_nodes_with_passed_heuristics -
number_of_connected_nodes_with_failed_heuristics) If the scores are equal, the
vote is provided to partition with the most clients connected to the qnetd
server. If this number is also equal, then the tie_breaker is used. It is able
to transition its vote if the currently active partition becomes partitioned
and a non-active partition still has at least 50% of the active nodes. Because
of this, a vote is not provided if the qnetd connection is not active.

To use this algorithm it's required to set the number of votes per node to 1
(default) and the qdevice number of votes has to be also 1. This is achieved by
setting quorum.device.votes key in corosync.conf file to 1.

lms Last-man-standing. If the node is the only one left in the cluster that can
see the qnetd server then we return a vote.

If more than one node can see the qnetd server but some nodes can't see each
other then the cluster is divided up into 'partitions' based on their ring_id
and this algorithm returns a vote to the partition with highest heuristics
score (computed the same way as for the ffsplit algorithm), or if there is more
than 1 partition with equal scores, the largest active partition or, if there
is more than 1 equal partition, the partition that contains the tie_breaker
node (lowest, highest, etc). For LMS to work, the number of qdevice votes has
to be set to default (so just delete quorum.device.votes key from
corosync.conf).

### ADVANCED SETTINGS

master_wins Force enable/disable master wins. (default is model)

net_heartbeat_interval_min Minimum heartbeat timeout accepted by client in ms.
(1000)

net_heartbeat_interval_max Maximum heartbeat timeout accepted by client in ms.
(120000)

### EXAMPLE

Define qdevice with net model connecting to qnetd running on qnetd.example.org
host, using ffsplit algorithm. Heuristics is set to sync mode and executes two
commands.

```
quorum {
  provider: corosync_votequorum
  device {
    votes: 1
    model: net
    net {
      tls: on
      host: qnetd.example.org
      algorithm: ffsplit
    }
    heuristics {
      mode: sync
      exec_ping: /bin/ping -q -c 1 "www.example.org"
      exec_test_txt_exists: /usr/bin/test -f /tmp/test.txt
    }
}
```

## corosync-qnetd(8)

### DESCRIPTION

corosync-qnetd is a daemon running outside of the cluster with the purpose of
providing a vote to the corosync-qdevice model net. It's designed to support
multiple clusters and be almost configuration and state free. New clusters are
handled dynamically and no configuration file exists. It's also able to run as
non-root user - which is recommended. Connection between the corosync-qdevice
model net client can be optionally configured with TLS client certificate
checking. The communication protocol between server and client is designed to
be very simple and allow backwards compatibility.

### OPTIONS

-p TCP port to listen on. Default port is 5403.

-m Maximum simultaneous clients. The default is 0 which means no limit.

### ADVANCED SETTINGS

heartbeat_interval_min Minimum heartbeat timeout accepted by server in ms.
(1000)

heartbeat_interval_max Maximum heartbeat timeout accepted by server in ms.
(120000)

dpd_enabled Dead peer detection enabled. (on)

dpd_interval_coefficient Value is multiplied with heartbeat interval sent by
qdevice client and used as a timeout for dead peer detection. (1.5)

keep_active_partition_tie_breaker When tie happens prefer partition with
members of previously active (quorate) partition. This is hard-coded behavior
of LMS algorithm so this setting affects only FFSplit algorithm. (off)

## votequorum_qdevice_poll(3)

### DESCRIPTION

The votequorum_qdevice_poll is called by the quorum device subsystem (not
provided as part of votequorum) to tell the voting system if the quorum device
is present/active or not. If cast_vote is 1 then the votes for the device are
included in the quorum calculation, otherwise not. Current ring_id must be set
(one get in votequorum_notification_fn callback) otherwise poll is ignored. This
routine should be called at regular intervals to ensure that the device status
is always known to votequorum. If votequorum_qdevice_poll is not called for
(default) 10 seconds (or 30 seconds for sync phase) then the device will be
deemed to be dead and its votes removed from the cluster. This does not
unregister the device. The default poll time can be changed by setting the cmap
variable quorum.device.timeout for normal operation or
quorum.device.sync_timeout for synchronization phase.

## votequorum_qdevice_master_wins(3)

### DESCRIPTION

The votequorum_qdevice_master_wins informs votequorum whether or not the
currently registered qdevice subsystem supports 'master_wins' mode (default
0). This mode allows the qdevice to effectively take over the quorum
calculations of votequorum. Any node with an active qdevice that also has
master_wins set becomes quorate regardless of the node votes of the cluster. It
is left up to the qdevice subsystem itself (not part of votequorum) to
communicate across the nodes or otherwise provide some system of deciding which
nodes will be part of the quorate cluster, if any. eg They may be the set of
nodes that has access to a quorum disk.

## SUSE Linux Enterprise High Availability 15 SP7, Administration Guide, chapter 18 "QDevice and QNetd"

### 18.1 Conceptual overview

QNetd (corosync-qnetd)
A systemd service (a daemon, the "QNetd server") which is not part of the
cluster. The systemd service provides a vote to the corosync-qdevice daemon.

It allows using diskless SBD for two-node clusters.

It helps with quorum decisions for clusters with an even number of nodes under
split-brain situations, especially for two-node clusters.

FFSplit ("fifty-fifty split") is the default. It is used for clusters with an
even number of nodes. If the cluster splits into two similar partitions, this
algorithm provides one vote to one of the partitions, based on the results of
heuristics checks and other factors.

LMS ("last man standing") allows the only remaining node that can see the QNetd
server to get the votes. So this algorithm is useful when a cluster with only
one active node should remain quorate.

### 18.2 Requirements and prerequisites

In addition to the cluster nodes, you have a separate machine that will become
the QNetd server.

It is recommended for QDevice to reach the QNetd server via a different
physical network than the one that Corosync uses.

Ideally, the QNetd server should be in a separate rack than the main cluster,
or at least on a separate PSU and not in the same network segment as the
Corosync ring or rings.

### 18.3 Setting up the QNetd server

The QNetd server runs outside the cluster and can support multiple clusters (as
long as each cluster has a unique name). As such, you cannot move resources to
this server.

The QNetd server is almost "state free". Usually, you do not need to change
anything in the configuration file /etc/sysconfig/corosync-qnetd.

### 18.4 Connecting QDevice clients to the QNetd server

Important: SBD_WATCHDOG_TIMEOUT for diskless SBD and QDevice

If you use QDevice with diskless SBD, the SBD_WATCHDOG_TIMEOUT value must be
greater than QDevice's sync_timeout value, or SBD will time out and fail to
start. The default value for sync_timeout is 30 seconds.
