# Research note: how a user plane's load is shared, and a capture for support (management plane and dataplane)

- Issue: osvbng #912
- Phase 1 step or work package: none, release 1.2.0
- Feeds ADRs: one to write once the two decisions below are made; amends none

## Question

Which workers read which queues, what each received, handed over and dropped,
and who shares each kind of traffic out: how does an operator read it from
osvbng and not from VPP, at no cost to a packet, and how is all of it sent to
someone who can help?

## Sources read

- osvbng #912; ADR 0038 point 8, ADR 0044 and design/operational-state.md.
- openconfig-platform-cpu, openconfig-platform-controller-card,
  openconfig-platform-pipeline-counters and openconfig-system from
  github.com/openconfig/public, read on 2026-12-24; openconfig-interfaces and
  openconfig-qos in research/specs/openconfig.
- The BBF modules in research/specs/bbf: none models a CPU or a receive queue.
- VPP v26.06's statistics memory, listed on a running user plane with a
  ConnectX-5 (below), and its binary API for `sw_interface_rx_placement_dump`.
- osvbng's `internal/dataplane/vpp/show.go`, `osvbng-user-planes.yang`,
  `reports.proto`, `routing.proto`; `/vpp-troubleshooting` for what each tool
  costs.
- v0: `git grep` of its Go tree for the same figures.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LOAD-1 | Each worker: its CPU, how many packets it takes at once, how often it polls | osvbng #912 | open | - |
| LOAD-2 | Each port: driver, firmware, its receive queues, the worker of each and what each received | osvbng #912 | open | - |
| LOAD-3 | Each kind of traffic on a port: whether the card, the kernel, software or nothing shares it out | osvbng #912 | open | - |
| LOAD-4 | What a software hand-off passed on, and dropped because a worker's queue was full | osvbng #912 | open | - |
| LOAD-5 | A card's rules asked for, given and refused | osvbng #912 | open | - |
| LOAD-6 | Every drop by its reason, and by port where the port has one | osvbng #912 | open | the `errors` show has the reasons, for the whole user plane |
| LOAD-7 | Whether the dataplane's main thread answers, and its longest stall | osvbng #912 | open | - |
| LOAD-8 | Reading any of it stops no worker and adds nothing to a packet's path | osvbng #912, CLAUDE.md rule 4 | open | - |
| LOAD-9 | No name is VPP's, and no value outlives or leaves its user plane as an identity | CLAUDE.md rules 5 and 9 | open | - |
| LOAD-10 | The difference over an interval the operator names, for each worker and queue | osvbng #912 | open | - |
| CAP-1 | One command writes one file: LOAD's state several times, versions, configuration, logs, the host, and the dataplane's own detail | osvbng #912 | open | - |
| CAP-2 | No secret is in it, by the schema and not by a list of names | osvbng #912 | open | - |
| CAP-3 | It says what it holds, and sends nothing | osvbng #912 | open | - |
| CAP-4 | No subscriber's identity is in it unless asked | osvbng #912 | open | - |
| CAP-5 | Taken under load it loses no packet | osvbng #912 | open | - |

## Where each figure is

The dataplane's statistics memory is shared: reading it takes no lock and no
barrier, so it costs the workers nothing. `show runtime` and `show errors`
stop them.

| Wanted | Where it is | Stops the workers |
| --- | --- | --- |
| Packets a worker takes at once | `/sys/vector_rate_per_worker` | no |
| How often a worker polls | `/sys/loops_per_worker`: falls as it fills | no |
| Frames, octets and errors of each queue | `/interfaces/<port>/rx_q<n>_packets` and beside it, the card's own count | no |
| Frames the card dropped with nowhere to put them | `rx-miss`, `rx-no-buf`, `rx_phy_discard_packets` | no |
| Buffers in use, for each NUMA node | `/buffer-pools/default-numa-<n>/used` | no |
| Hand-off passed on and dropped | `/err/dpdk-spread/spread` and `congestion`, and the same of the PPPoE and L2TP ones | no |
| Every drop's reason, for each worker | `/err/<node>/<reason>` | no |
| The worker of each queue | `sw_interface_rx_placement_dump` | to be measured |
| Who shares a kind of traffic out, and a card's rules | the dataplane's log, a line at start | needs a message of its own |
| The driver | `sw_interface_details` | to be measured |
| The firmware | the kernel's ethtool, where the port has a kernel interface | no |

Two are not there. **The clocks a packet costs** need the counters of each
node, which are off by default, and `show runtime`; a worker's vector size and
its polls say as well whether it is full. **The main thread's longest stall:**
its heartbeat in the statistics memory moves every ten seconds, so it cannot
show a stall of one. The agent already waits for the main thread on every
call, and the longest wait since the last report is the figure.

A worker that polls never idles by the kernel's count: `top` shows it at 100
percent with no traffic. A percentage "busy" needs a definition of its own, so
none is given a name until one is measured to track the rate at which packets
are lost.

## Options, and the choice

**Whose model.** OpenConfig has CPUs (openconfig-system `cpus`) as the kernel
counts them, which a polling worker reads as full; and pipeline counters for
each block of a forwarding chip, with a place for a vendor's drops. Neither has
a worker or a receive queue. Chosen: our own lists under
`/user-planes/user-plane`, `workers/worker` and, in each port, `receive-queues`
and `traffic-spread`, with `counters` containers like every other of ours, so
that the metrics and the CLI have them with nothing added. A drop's reason is
the UP's own word for it, as it is in the subscriber drops.

**How it reaches the control plane.** Options: a show of the UP's own JSON,
read when asked; or a typed report the UP sends at the cadence its counters
have. Chosen: the report. ADR 0044 serves state from what the control plane
holds, and a show has no schema, so no metrics and no on-change. It is some
tens of entries for each port and none for a subscriber. The dataplane's own
detail stays a show.

**Rates over an interval.** `osvbng show workers --interval 10s` reads twice
and prints the difference; the figures stay counters in the model.

## Measured

On a user plane with one worker at its limit: the statistics memory was listed
and read during a rate trial, the worker taking 100 packets at a time. The entries above are from
that reading; what the reads themselves cost is CAP-5's test to say.

## Two decisions for the maintainer

1. **What the capture is.** Recommended: a command of the CLI, `osvbng
   support-capture -o <file>`, that reads what any client can: the state above
   some times over, the running configuration, and one new show of each user
   plane with its host's and dataplane's detail. No operation in YANG, so
   nothing on the control plane writes a file or holds one, and what the
   operator's login may not read is not in it. A box whose control plane is
   down is covered by `osvbng support-capture --local`, the host's half alone.
2. **What it says of subscribers.** Recommended: counts and no more. With
   `--subscriber <id>` that one's entry, which the operator has to name.

Secrets are left out by the schema: a leaf marked as one is a secret wherever
it is, and the test puts a known word in each and looks for it in the file.
Logs are ours and hold usernames and MAC addresses at `debug`; the capture
replaces them with a word made from each, the same all through the file, so
that lines of one subscriber can still be told together.

## v0 behavior and audited defects

v0 had none of it: no worker, no queue and no statistics memory in its Go tree
beyond the interface counters. Nothing is ported.

## No-lock-in and resilience answers

- Another dataplane has workers or cores, queues and drops, and reports the
  same lists; one that has no workers reports none.
- No access protocol is named but in `traffic-spread`'s kinds, an enumeration
  a new protocol adds to.
- Each member of a resilience group reports its own; nothing is projected and
  a switchover moves none of it.

## Exit

- A suite that overloads one worker with a single flow and finds it, its port
  and its queue from osvbng's state alone.
- The capture under load: no packet lost, none of the secrets, no subscriber.
