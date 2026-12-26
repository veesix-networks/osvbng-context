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

The generator's own count of a trial is of its ports, so it holds
frames that are no stream's: what the box took for itself reads as
lost and what the box sent of its own hides a loss. The search takes
both out (osvbng #832), from the box's node counters read before and
after each trial out of its statistics memory, which costs the
workers nothing. A trial is judged by what its streams lost.

**What read as the generator's limit and was the box's**
(corrected 2026-12-16). Past about 12.2 million packets a second
each way a timed trial took longer than its time, a minute at 45
Gb/s 72 seconds, and that was written down as TRex's ceiling. It was
Ethernet flow control: mlx5 ports come up sending and obeying pause
frames, the box's ports had sent 115 million of them, and a box past
its limit was slowing the generator and losing nothing. Every figure
that read "at least, the generator's limit" was the box's limit with
no loss shown. rfc2544's throughput is what a device forwards without
losing, with nothing holding the tester back, so:

- `node.sh flow-control-off` runs at both ends before every run, and
  `node.sh pause` reads each port's pause counters before and after;
  merge.py fails a run in which either end sent one or still has
  flow control on.
- With pause off a port past its limit discards before any queue,
  which the kernel counts (`rx_discards_phy`) and VPP's rx-miss does
  not. The sampler reads it for each port a second and it is in the
  box's count; without it a ramp's lossy steps read as frames "in no
  counter of the box".
- A port with pause off must hold its whole receive buffer
  (corrected 2026-12-20, ADR 0115's amendment, osvbng #842). A
  ConnectX card cuts a port's buffer from 262,016 to 20,352 bytes
  when pause is turned off, and a half hour at 30 Gb/s each way then
  lost a few hundred frames in one or two moments with nothing on
  the workers' CPUs. That loss was first put down to the sampler
  reading `ethtool -S` every second and then to the main thread's
  link poll; neither was it (research/port-flow-control.md). The
  user plane restores the buffer on the ports it takes, and
  `node.sh flow-control-off` does on the generator's; the suite
  refuses a run on a port that holds less than the whole. The
  sampler still reads the discards only around a trial: nothing was
  gained by reading them inside one.
- Nothing else's memory shares the user plane's NUMA node while a
  run lasts (found 2026-12-20, osvbng #810). A ConnectX port writes
  what it receives into the user plane's memory, and those writes
  share that node's memory channels with everything else that
  touches memory there. When something else takes the bandwidth the
  card cannot hand frames to the host and discards them at the port,
  `rx_discards_phy` with rx-miss 0, exactly as the short buffer did.
  That was the soak's last sporadic loss, and its trigger on the lab
  was a pull request's `make ci` or a build landing on the box node:
  - Fourteen processes writing memory on the user plane's node from
    the other socket's CPUs, for thirty seconds at 30 Gb/s each way:
    143 million frames discarded a port. The same processes writing
    the other node's memory: none.
  - The repository's test binaries compiled and linked on the node
    during the soak: discards in five builds of seven. Confined to
    the other socket's CPUs and memory: none in nine. Unconfined
    with only their memory held to the other node: none in seven.
  - A lab node has three of its six memory channels a socket
    populated (DL360 Gen10, three 32 GB DIMMs a processor), so half
    the bandwidth a full one has; the card's
    `outbound_pci_stalled_wr` reads 2 to 5 per cent at 30 to 38 Gb/s
    each way with nothing else running.
  `node.sh memory-away` holds every other unit's memory, the box's
  control plane and Redis included, to the nodes the user plane is
  not on (`AllowedMemoryNodes`), whatever isolated the CPUs, and
  `node.sh restore` gives it back. A host with one node has nowhere
  to send it. What an installed host should do about it is osvbng
  #844.
- The generator's cores send apart, not in step (found 2026-12-21,
  osvbng #810, #845). With the buffer whole and the node's memory
  clear the box still discarded tens to hundreds of frames a minute
  with full-size frames at 10 Gb/s each way, a rate it forwards four
  times over with the mix, and only with traffic on both ports at
  once. It was the rig. `loadrig.py` built its streams so that every
  TRex core walked the whole subscriber lists from their start
  (`split_to_cores=False`), and the twenty cores sent their batches
  at the same instant: with full-size frames on both ports a
  megabyte reached the box at line rate, more than a ConnectX port's
  262,016 byte buffer holds while both ports drain through one PCIe
  3.0 link. Proven by switching the forwarder and then the streams,
  each 1518 octet frames at 10 Gb/s each way for 60 s after the rig's
  warm-up, the box's `rx_discards_phy` read around each run:

  | Forwarder | Lists unsplit (cores in step) | Lists split |
  | --- | --- | --- |
  | DPDK testpmd, mac forwarding, osvbng's queues and rings | 7 runs of 8 | 1 of 8 |
  | VPP alone, the same CPUs, buffers and port settings | 8 of 8 | - |
  | osvbng, the rig's own run (DHCP, warm-up, sessions) | 14 of 16, about 1,000 frames | 2 of 8, 42 frames |

  Before the forwarder was swapped, everything in osvbng was taken
  away a piece at a time and none of it moved the loss: the agent,
  FRR and the exporter frozen; the tap queues out of the workers'
  polling; the resilience group's virtual MAC; the card's virtual
  functions; 2 workers in place of 8; 1 GB hugepages in place of
  2 MB; the driver's multi-packet receive queues, compression off,
  and rings of 512 to 8,192. The streams now split the lists between
  the cores, each list the same way, so a subscriber's MAC and
  address stay paired.

  The one-port against two-port measurement written here on
  2026-12-20 (several hundred to a few thousand frames in 100 seconds
  with both ports at 40 Gb/s, 30 to 50 with one) was taken with the
  cores in step and measured these bursts as much as the slot. The
  slot's limit is real (full-size frames at 50 Gb/s each way are past
  it), and where below it a box begins to discard is to be measured
  again with the streams split. What remains, a run in eight with a
  few frames on testpmd and on osvbng alike, is the platform's and
  the generator's, not the user plane's.

  The soak has no rate of its own: it holds the mix for half an hour
  at half of what the same run's search held within half a percent
  (`${soak-share}`), its bar is no frame lost, and a host with more
  room soaks at more with nothing edited. The search's zero loss
  answer is not used: its trials failed on a single control frame the
  box rightly consumed, which put it at 17.9 Gb/s in one run and 41
  in another on the same box (#832, since fixed). The allowance of one frame in a
  hundred million, written on 2026-12-20, is gone.
- The generator's own port discarding what the box sent it read as
  the box's loss. Its discards are read around each run and any is a
  run that is not the box's figure. Two changes made it keep up to
  about 15 million packets a second each way: its ports' MTU at 2000,
  so they receive through the PMD's vectorized path as the mix's
  frames allow, and its threads the card's cores and their
  hyperthreads, 20 for 10.
- A trial's wall time is still the check that the generator kept its
  rate, less the time TRex itself takes to start and stop its
  streams, measured on the warm-up trial: with the few thousand
  streams of 65,000 subscribers that is over a second, which a ten
  second trial's allowance did not have. Where a trial is long
  enough to have them, the generator's own per-second samples are
  the check instead: the median rate through the trial against the
  rate asked.

`queue_full` is retries, not shortfall.

**Where the box's limit is** (2026-12-16, osvbng #699). With one,
two and four workers the workers are full. With six and eight they
are not: at the limit their vectors hold 5 to 11 packets of 256 and
the port discards. VPP's dpdk plugin asks every port for scattered
receive unless `no-multi-seg` is set; with it the mlx5 PMD's receive
is its scalar path (`rx burst mode: Scalar`) with a multi-segment
descriptor a packet. With `no-multi-seg` (`Vector SSE`) the same box
held 11.25, 20.5, 35.5 and 45 Gb/s each way with one, two, four and
eight workers and no loss, against 9.96, 19.8, 29.5 and 35.9, and
levelled at 27.6 million packets a second through the card with its
workers' vectors at 40 to 56: the PCIe 3.0 slot. The PMD's
multi-packet receive queue with scatter left on changed nothing.
Making single-segment receive the product's is #699.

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

`osvbng install` therefore writes all three (ADR 0098's amendment),
and since ADR 0113 `osvbng host prepare` writes them on any host.
The probes' latency in both runs averaged 6 to 7 microseconds with a
maximum of 4.1 to 4.4 ms while the scheduler gave the box's CPUs to
nothing else. That was device interrupts on the workers' CPUs: with
them moved to the host's CPUs the maximum is about 1 ms
(research/host-preparation.md, "Measured"), and the command sets
`irqaffinity=` too. The lab nodes keep their own command line, so
the suite keeps `node.sh` there and skips it with `-v prepare:no` on
a host the command prepared.

**Figures** are in osvbng docs/hardware/throughput.md, written from
the result files, and were re-measured on 2026-12-16 with flow
control off: no loss at 9.96, 19.8, 29.5, 32.3 and 35.9 Gb/s of the
mix each way with one, two, four, six and eight workers; half an
hour at 30 Gb/s each way with none lost; 65,000 subscribers, the
configuration's whole pool, bound at 230 a second and held at 30
Gb/s; subscribers coming and going at a hundred a second cost the
box nothing at 10 and 20 Gb/s, and at 30 the generator's software
mode is the limit.

**Found in the product on the way**, each fixed in its own PR:
osvbng #690 (a user plane with two ConnectX ports could not start),
#691 (its default buffer pool is beside the ports' receive rings,
ADR 0052's amendment), #692 (a restarted user plane launched VPP
again beside one still bringing its ports up, and the survivor ran
without its statistics socket).

## Corrections of 2026-12-16

**One stream for every subscriber.** The streams were first one a
run of subscribers whose MAC and address rose together. A box that
has just started answers a thousand DISCOVERs out of order, and one
run made 864 streams a direction where another made 237: TRex then
offered 93 percent of the rate asked, in bursts, and a clean box read
as one losing a hundred frames a second. A stream now carries lists,
one entry a subscriber, that the field engine steps together
(`value_list`, `op inc`, not split across cores), 16,000 subscribers
a stream to stay inside TRex's request size. Three streams a
direction for a thousand subscribers, fifteen for 65,000, the rate
asked kept exactly, and the 65,000 case clean at 10 and 20 Gb/s.

**Frames of 1518 octets** are a profile of their own
(`specs/large.json`): none lost at 30, 40 and 45 Gb/s each way, 13
percent at 50, where both ports of one card meet what a PCIe 3.0 x16
slot carries. The first run of it found osvbng #713: the default
buffer pool had no room for the transmit rings, ran dry when transmit
backed up, and left five workers of eight receiving nothing until VPP
restarted.

## Steady load with BNG Blaster (ADR 0116, osvbng #711)

tests/67-load-steady is the box of tests/66 with BNG Blaster on the
peer node in place of TRex, built from source with its DPDK I/O mode
(`veesixnetworks/bngblaster:<version>-dpdk`), three transmit and
three receive threads a port on the generator's isolated CPUs. A
case a protocol: a thousand subscribers come up, the mix runs on
every one in both directions for five minutes, and the case passes
when every session established, every flow was verified, no flow lost
a packet, the generator sent what was asked, and neither node's ports
discarded a frame. `tests/lib/load/blaster.sh` is the run and
`blaster_config.py` the configuration of each case.

| Case | Rate each way | What it is |
| --- | --- | --- |
| IPoE | 15 Gb/s | DHCPv4, one tag |
| PPPoE | 5 Gb/s | two tags, CHAP, IPCP |
| IPv6 of IPoE | 15 Gb/s | DHCPv6 address and delegated prefix, streams to both |
| IPv6 of PPPoE | 5 Gb/s | SLAAC address and DHCPv6 prefix inside PPP |
| The box as LAC | 5 Gb/s | PPPoE tunnelled to four LNSs the generator is |
| The box as LNS | 5 Gb/s | the calls of four LACs the generator is, all on the core port |

What the generator set, measured before the rates were chosen:

- It holds 6.2 million packets a second each way with none lost for a
  minute and about 8 million at most; past that its own receive
  threads drop. Over five minutes at 6.2 million one port of it
  discarded 753 frames of 1.9 billion, which is why IPoE runs at 15.
- A PPPoE case runs inside what one worker carries: no card of the
  lab hashes inside PPPoE, so the upstream half arrives on one queue.
- Its shortest stream packet is 76 octets, so the mix's 64 octet
  frame is a 94 octet one here.
- Its DPDK port stays at the driver's default MTU, a frame of 1522
  octets on a ConnectX port: behind two tags the largest packet it
  sends is four octets short of the protocol's (osvbng #712 is the
  box's own half of this).
- It sends upstream for two seconds into sessions it has released;
  the run stops traffic before it ends the test.
- Its two ports share one PCIe 3.0 slot, and cannot take a burst at
  line rate on both. The run therefore starts its traffic when every
  session is up (osvbng #891). The box holds its workers for each
  change of a session, up to 0.7 ms, and drops nothing: its rings
  keep what arrives and it sends that at line rate out of both ports.
  The generator's card discards what it cannot write to its host, and
  the suite read it as a lossy case in about half the runs. Measured
  2026-12-26: sessions coming up under traffic, 50 to 6,600 frames
  discarded a run and all within the first three seconds of 300;
  traffic after the sessions, none; 200 sessions restarted under
  traffic, 2,100 to 2,200; the streams of 200 sessions stopped and
  started with the box's sessions left alone, none; the workers held
  4 ms at a time by hand with no session changing, 33,000 a port. The
  generator's CPUs kept out of their sleep states made it six times
  fewer and not none.
- What its receive threads are too late for is not a port's discard.
  BNG Blaster 1.3.0 counts it (`rx-hw-missed` in its report) and the
  suite fails a run that has any, naming the generator.
- Its threads poll on CPUs the node isolates at boot, and so do the
  box's workers, and other processes ran on both (osvbng #891,
  2026-12-26). `isolcpus` keeps a process off a CPU by its first
  affinity alone; a unit given a cpuset may use every CPU in it, and
  `node.sh restore` had given every unit all of them after each run.
  Read from the kernel's scheduler trace: containerd on the first
  worker's CPU for up to 2.3 ms at a time; a receive thread of the
  generator without its CPU for 12.5 ms and 14,916 frames missed, in
  a case that failed; a kernel work item that an iptables call left
  on a send thread's CPU, 31 ms. So `node.sh cpus-away` moves
  everything without CPUs of its own off the polling ones on both
  nodes before a run, and `restore` leaves the CPUs isolated at boot
  out of what it gives back.
- Nothing is asked of the box's VPP while a case runs: `show
  event-logger` in the middle of one discarded 133 to 725 frames at
  the generator, by the first of these causes.

What the suite found on its first day: osvbng #715, a peer's ZLB
padded by the card dropped as malformed, each LAC tunnel standing
still at its window of 64; and osvbng #712, a ConnectX port's frame
limit of one tag.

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

PPPoE on TRex, whose client is written and not yet run on the rig
(osvbng #710); the limits of L2TP and IPv6, which ADR 0116 leaves
unmeasured; the check of TRex's subscriber against BNG Blaster's
(LOAD-16); a release's report set beside the last release's (LOAD-19's
second half) and the load leg of the release cycle (ADR 0116 points 2
and 3); single-segment receive as the product's (#699); subscribers
coming and going at 30 Gb/s and over, which needs a generator that
answers DHCP beside the load in its hardware mode; a population past
65,000, which needs a larger pool in the suite's configuration.
