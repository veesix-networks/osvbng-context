# Load rig design (ADR 0112, osvbng #689)

Satisfies research/load-imix.md (ledger LOAD) and ADR 0112. Living
document: the sections fill as the rig is built. What is here so far
is what was tried on the lab before building.

## Tried before building (2026-12-15)

The generator node is osvbng-dut-1, the box node osvbng-dut-2; L1 and
L2 join their ConnectX-5 ports 0 and 1 (design/test-hosts.md).

**TRex runs on the generator node in a container.** TRex 3.08 from
its release archive, unpacked on the node and mounted into an Ubuntu
24.04 image with rdma-core (tests/lib/load/trex.Dockerfile). What it
took:

- Its mlx5 driver wants libmlx5's `MLX5_1.24`, so rdma-core 39
  (Ubuntu 22.04) is too old and 50 (24.04) works; the host's own
  Python 3.13 is avoided by the container.
- `port_mtu: 9000` in trex_cfg.yaml. Without it TRex asks the port
  for the device's largest receive length, 65518, and the kernel's
  mlx5 refuses an MTU beyond 9978 ("failed to set MTU to 65518").
- `--no-ofed-check --no-scapy-server`: there is no OFED, the inbox
  mlx5_core and rdma-core are used, and the Scapy GUI server does
  not start on that Python.
- The container is privileged on the host's network with
  /dev/hugepages, /sys and /dev/infiniband; the ports stay on
  mlx5_core. Ten cores of NUMA node 0 generate, one is the master
  and one the latency thread.

**The generator's ceiling (LOAD-13), through a plain forwarder.**
dpdk-testpmd from the node's VPP build in io mode on the box node,
12 queues a port on NUMA node 0, forwarding port 0 to port 1 and
back; TRex offering from both ports at once, source address and port
random in every packet, 10 seconds a step.

| Offered, each way | Frames a second, each way | Lost |
| --- | --- | --- |
| The mix, 10G to 40G | 3.27 to 13.1 million | none |
| The mix, 50G | 16.4 million | 2.3 percent, TRex's transmit queues full |
| The mix, 100G | 32.7 million | 8 percent |
| 64 bytes, 5G to 20G | 7.4 to 29.8 million | none |

So the generator and a forwarder carry about 30 million small frames
a second each way with none lost, and the limit met first is bytes,
not frames.

**Both nodes run the ConnectX-5 Ex at PCIe 3.0.** `lspci` reads
"Speed 8GT/s (downgraded), Width x16" on both: the card is a PCIe 4.0
part in a PCIe 3.0 slot. Sixteen lanes at 8 GT/s carry about 126 Gb/s
in each direction for the card's two ports together, less the
protocol's overhead. Consequences for what the lab can state:

- 100G in each direction on both ports at once, 200G through the card
  each way, cannot be reached on either node, generator or box. The
  mix is clean at 40G each way on both ports and loses at 50G.
- 100G one way through the box is within the limit: it is 100G
  received on one port and 100G sent on the other, one PCIe
  direction each. A downstream-heavy run, as a BNG's traffic is,
  fits; an equal 100G each way does not.
- Figures per worker are not touched by this: one worker saturates
  far below it.

LOAD-15 applies: no figure is published for a rate the lab could not
offer, and the page says the slot is why.

**The box in place of the forwarder, and IPoE through TRex.** The
box is deploy/box on the box node with both ConnectX-5 ports under
DPDK (access0 on L1, core0 on L2), CPUs 1 to 13 of NUMA node 0, and
tests/55's configuration: two workers, an IPoE circuit on one tag, a
static default route to the generator's core address.

- A user plane with two ConnectX ports did not start at all: the
  agent's opening check held the default buffer pool against the
  ports' receive rings and exited before it could associate. Fixed
  in osvbng #690; the rig needs that agent.
- TRex's own DHCP service sends untagged frames, so the subscriber is
  a service of ours, tests/lib/load/trex_ipoe.py: a DHCPv4 client
  behind the circuit's tags, from rfc2131. It hands TRex packet
  objects with both MACs set; given raw bytes TRex sends from the
  port's MAC to the port's configured destination and the box never
  sees a subscriber's broadcast. trex_cfg.yaml names the ports' real
  MACs, since the card delivers nothing addressed to an invented one.
- The core side is TRex's L3 mode on port 1 at the route's next hop:
  it answers the box's ARP while in service mode, and the box keeps
  the neighbour afterwards.
- 256 subscribers were bound in 1.4 seconds. Each is three streams
  upstream and three downstream, the far address and the UDP port
  random in every packet, so the two workers' queues carried the
  same count to within 0.01 percent.

First readings, 10 seconds a step, two workers, the mix, both ways
at once, counted on the ports (not yet per flow):

| Offered, each way | Lost upstream | Lost downstream |
| --- | --- | --- |
| 1 and 2 million a second | none | none |
| 3 million | 0.018 percent | 0.018 percent |
| 4 million | 0.0001 percent | 0.0001 percent |
| 6 million | 0.004 percent | 0.004 percent |
| 8 million | 0.016 percent | 0.031 percent, and TRex's own queues were full |

What they say, and what they do not:

- Two workers carried 16 million packets a second of the mix in all
  with a loss in the hundredths of a percent, and the generator, not
  the box, was the first to run out at 8 million each way with 1,536
  streams. The box's knee was not reached, so there is no throughput
  figure yet.
- The small losses do not grow with the rate (3 million lost more
  than 4 million). They are the NIC's `rx_out_of_buffer`: a worker
  was away for a moment. The box's CPUs are not isolated here; the
  rig isolates them as an installed host does before a zero-loss
  figure means anything, and the 0.5 percent figure is the one this
  noise does not move (ADR 0112 point 4).
- Port counters include the neighbours' LLDP and ARP, a handful of
  frames a step. Loss per flow group comes from TRex's flow
  statistics in the build.

## As built (osvbng #689, 2026-12-15)

Everything is in osvbng under tests/lib/load and tests/66-load-mlx5.
One run is one spec file in, one result file and one report out.

| Piece | What it is |
| --- | --- |
| `trex.Dockerfile`, `trex_cfg.yaml`, `run.sh generator-up` | TRex on the peer node in a container, both ConnectX-5 ports, the ports' own MACs filled in |
| `trex_ipoe.py` | The subscriber as a TRex service: DHCPv4 behind the circuit's tags, bound and released (rfc2131 4.3.2, 4.4.1, 4.4.6, Table 5) |
| `loadrig.py` | The generator side: brings subscribers up, builds the streams, runs a profile's trials, writes every trial with its per-second samples |
| `vpp_sampler.py` | The box side: VPP's statistics through vpp_prometheus_export every second, and the per-node counters once after each trial |
| `node.sh` | The box node's CPUs cleared for the run and given back, and the node's facts |
| `merge.py` | One result file from the parts, each trial given the box's own counts, the run judged valid or not |
| `report.py` | The report, one self-contained HTML page drawn from the result file embedded in it |
| `run.sh run` | The run: clocks compared, sampler started, generator run, parts merged, report written |

**Streams.** A subscriber's index is the low octets of its MAC, and
the pool hands addresses out in order, so a run of subscribers whose
index and address rise together is one stream a size in each
direction: one variable picks the subscriber and is written into the
MAC and, by a constant, into the address; the far address and the UDP
port are random in every packet (LOAD-8). A thousand subscribers were
32 runs, thirty thousand 753. One more stream a direction carries
sequence numbers and send times at a thousand packets a second: loss
counted a frame at a time and latency, beside the ports' totals.

**Rates.** A rate is layer 1 gigabits a second each way, the access
side's longer frame setting the packet rate so neither link is asked
for more than the rate named (LOAD-7). TRex's octets include the FCS;
the wire adds 20 a frame.

**Profiles.** `steady` and `ramp` are lists of trials. `search` is
rfc2544 26.1 by binary search for each loss goal, the answer
confirmed by a trial of a minute and stepped down until one holds
(LOAD-1, LOAD-3, LOAD-9). `churn` runs the trials while other
subscribers are bound and released; TRex passes DHCP to its services
beside the load only in its software mode, so the generator is
restarted with `--software` for it, and the downstream probe, which
arrives tagged, is not counted by TRex there: the box's ports are the
count.

**Three counts** (LOAD-13, LOAD-15). The generator's ports, the box's
ports and the box's graph each count. merge.py sets them side by side
for every trial: frames the generator sent that no counter of the box
holds were lost before the box, frames the box sent that the
generator did not count were lost by the generator, and a run where
either exceeds a slack of 2,000 frames is not valid. A trial the
generator could not offer at its rate is flagged, and a search whose
answer was bounded that way says "at least".

**What the generator could not do**, found by reading the samples
against the totals: past about 12.2 million packets a second each
way (37.5 Gb/s of the mix) TRex still sends every frame of a timed
trial, only later, so a minute at 45 Gb/s took 72 seconds. The count
alone hides it; the trial's wall time is the check. And its
`queue_full` counter is retries, not shortfall.

**The box's counters, without disturbing it.** vpp_prometheus_export
reads the statistics segment, which nobody locks. `show runtime`
stops the workers at a barrier, so it is asked for only in the idle
seconds after a trial, with the counters cleared every second while
idle so they cover the trial alone. VPP counts the empty polls of a
worker that is not full in `dpdk-input`, so clocks a packet are
compared at the same load and the report says how full the input
node was.

**What a lab node needed before a figure meant anything.** Each of
these cost frames and was found by the three counts agreeing that
the box's NIC had missed them:

- The kernel's own periodic work sat on the first worker's CPU: the
  video output's polling (drm_kms_helper output_poll_execute, up to 8
  ms every 10 s) and the disk event polling took the core for
  milliseconds. A cpuset or an affinity does not move a queued work
  or a timer; taking the CPUs offline and online again does.
- The kernel expires the timers of its idle CPUs on one that is
  awake (kernel/time/timer_migration.c in 6.12), and a polling worker
  is always awake. The first worker's CPU became that one, so every
  delayed work in the system was queued on it again however often it
  was shed. Traced there: conntrack's gc_worker for 5.4 ms every 61 s
  and the video output's polling for 1.1 ms every 10 s. The
  `kernel.timer_migration` sysctl off did not stop it. Keeping one of
  the system's own CPUs awake from before the user plane starts, at
  the lowest priority, did: that CPU holds the role.
- The kernel's unbound work runs on any CPU its work queues allow,
  a worker's included; `/sys/devices/virtual/workqueue/cpumask` is
  given the system's CPUs.
- A limit on system.slice took VPP's own threads off its CPUs, since
  a container is a scope of that slice: units are confined one by
  one, before the user plane starts.
- An mlx5 receive queue holds 1,024 packets (MLX-15). At 1.6 million
  packets a second a queue that is 0.6 ms: two workers at 10 Gb/s
  each way lost a few hundred frames to stalls that eight workers,
  at a quarter of that a queue, rode through.

With all of it in place five minutes at 10 Gb/s each way lost nothing
in three runs out of three, and the suite's seven cases passed.

Hyperthreading was suspected and is not the cause. The siblings of
the workers' cores are idle in every run; taken offline altogether
(`-v siblings:siblings-off`), one worker held 10.7 Gb/s each way with
zero loss against 10.1 with them idle, and 12.6 against 12.3 within
half a percent: 2 to 6 percent, inside the spread between runs.

An installed host isolates its CPUs on the kernel command line, and
`isolcpus=` alone does not keep this work off a worker's CPU.
Measured on the same node, rebooted for it (2026-12-15):

- `isolcpus=1-13`, nothing of osvbng running, one program spinning on
  CPU 5: held off 4.0 ms every 61.4 seconds and about 0.85 ms every
  10.24 seconds. The trace of that CPU names the same kernel work as
  above, run by its own bound worker: `gc_worker` of connection
  tracking, `output_poll_execute`, `disk_events_workfn`, `free_ipc`.
- `isolcpus=1-13 nohz_full=1-13 rcu_nocbs=1-13`: programs spinning on
  CPUs 2, 3, 5 and 9 for 140 seconds, no gap, the worst 0.36 ms.
- That boot, the suite's box and configuration, no `node.sh`: five
  minutes at 10 Gb/s each way lost nothing, twice. Traced for 200
  seconds, the eight workers' CPUs gave 0.19 ms in total to anything
  that was not VPP.

`osvbng install` therefore writes all three (ADR 0098's amendment).
The probes' latency in both runs averaged 6 to 7 microseconds with a
maximum of 4.1 to 4.4 ms while the box's CPUs were clean; the
generator's node was not isolated and is the suspect, not proven.
The lab nodes keep their own command line, so the suite keeps
`node.sh`.

**Figures** are in osvbng docs/hardware/throughput.md, written from
the result files: with eight workers the box held all the generator
could offer, 38.5 Gb/s of the mix each way with none lost; one worker
forwards about 8 million packets a second within half a percent of
loss at 277 clocks a packet, and two forward twice that.

**Found in the product on the way**, each fixed in its own PR:
osvbng #690 (a user plane with two ConnectX ports could not start),
#691 (its default buffer pool is beside the ports' receive rings,
ADR 0052's amendment), #692 (a restarted user plane launched VPP
again beside one still bringing its ports up, and the survivor ran
without its statistics socket).

## Ledger mapping

| Id | Where | Proof |
| --- | --- | --- |
| LOAD-1, LOAD-3, LOAD-4, LOAD-9 | loadrig.py `search`, `trial` | tests/66 "The Throughput Search Ends On A Confirmed Trial" |
| LOAD-2, LOAD-6, LOAD-10 | the result file's spec, streams, node and generator facts; report.py "What was under test" | every run's report |
| LOAD-7, LOAD-8, LOAD-11 | loadrig.py `load_streams`, `pps_for`; trex_ipoe.py | tests/66 "IMIX Held Steady Loses Nothing", "IMIX Held Across A Large Population" |
| LOAD-13, LOAD-15 | merge.py; loadrig.py `short` | every run is judged before a case reads a figure |
| LOAD-14 | loadrig.py `churn` | tests/66 "IMIX Held While Subscribers Come And Go" |
| LOAD-18, LOAD-19 | merge.py, report.py | tests/66, every case |
| LOAD-5, LOAD-12 | specs and `-v workers:N` | measured by hand for the docs page; no case asserts a figure |
| LOAD-16, LOAD-17 | trex_ipoe.py cites rfc2131 | LOAD-16 open: no case sets TRex's subscriber beside BNG Blaster's |

## Not built yet

PPPoE and L2TP bring-up for TRex, each its own issue from its RFCs;
IPv6; the check of TRex's subscriber against BNG Blaster's (LOAD-16);
a release's report set beside the last release's (LOAD-19's second
half); a generator that offers more than 37.5 Gb/s of the mix each
way, which this box with eight workers held without loss.
