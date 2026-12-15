# Research note: load, IMIX by core count and control plane churn under traffic (the dataplane's throughput and what it costs the control plane)

Written before implementation, per ADR 0024.

- Issue: osvbng #687
- Phase 1 step or work package: none; opened by Brandon on 2026-12-15
  after port aggregation, as the next proof of the whole
- Feeds ADRs: 0112
- Status: built in part, 2026-12-15 (osvbng #689): IPoE over IPv4 with TRex; LOAD-5, LOAD-12, LOAD-16 and LOAD-19 are open, see design/load.md

## Question

osvbng publishes how many subscribers a box holds and how fast they
come up (docs/hardware/scale.md, tests/55-scale-mlx5), all of it
measured with no subscriber traffic. Nothing says what a box
forwards. Who is blocked: an operator sizing a box cannot turn a core
count into a throughput, and nobody knows whether the setup rate, or
the sessions already up, suffer while the workers are loaded. Three
things are asked for, in this order:

1. A mix of packet sizes (IMIX) that loads a box by its core count,
   with throughput stated per core so that someone on other hardware
   can run the same thing and compare.
2. That traffic with control plane churn on top (IPoE, PPPoE, L2TP as
   LAC and as LNS), and what drops.
3. A full IMIX run with no churn, up to what the lab's links allow.

The constraint that shapes all three (Brandon, 2026-12-15): a
subscriber's packet is forwarded only when its session is programmed,
so the generator brings sessions up first and then sends traffic that
matches them, over enough addresses and ports that the load reaches
every worker.

## Sources read

- RFC 1242 (`specs/rfc/rfc1242.txt`): 3.17, Throughput ("the maximum
  rate at which none of the offered frames are dropped by the
  device").
- RFC 2544 (`specs/rfc/rfc2544.txt`): 9 and 9.1 (frame sizes), 12
  (protocol addresses), 14 (bidirectional traffic), 18 (multiple
  frame sizes), 23 (trial description), 24 (trial duration), 26.1
  (throughput), 26.3 (frame loss rate).
- RFC 6985 (`specs/rfc/rfc6985.txt`): 4 (the IMIX genome), 5 (a
  custom IMIX), 6.2 (table of proportions).
- draft-ietf-bmwg-mlrsearch-11
  (`specs/rfc/draft-ietf-bmwg-mlrsearch-11.txt`): 2.2 (DUT in SUT),
  2.4 (throughput with non-zero loss), 4.6.1 (goal final trial
  duration), 4.6.3 (goal loss ratio). An Internet-Draft, read for its
  terms; nothing here claims compliance with it.
- BNG Blaster 1.3 documentation, Performance Guide and Traffic
  Streams (`specs/other/bngblaster-performance-guide.md`,
  `specs/other/bngblaster-traffic-streams.md`).
- TRex documentation, EMU sections 1 and 2 and FAQ 6.5, stateless
  sections 2.1 and 2.8 and tutorial 2.11.5, and the list of services
  in its source (`specs/other/trex-emu-excerpt.md`,
  `specs/other/trex-stateless-excerpt.md`).
- research/nic-qualification-matrix.md ("Measured: what the X520
  hashes", "Measured: what the ConnectX-5 hashes"),
  research/dataplane-port.md DPP-15 and DPP-28,
  research/vpp-dataplane-performance.md ("The budget", "Deployment
  documentation and hardware qualification", "Measurement
  discipline"), osvbng-vpp perf/README.md.
- design/test-hosts.md (nodes and cabling), osvbng
  docs/hardware/scale.md and tests/55-scale-mlx5.
- The lab nodes themselves, 2026-12-15: `lscpu` (two Xeon Gold 5120,
  14 cores a socket, two threads a core, 2.2 GHz), the ConnectX-5 on
  NUMA node 0, its port 0 up at 100G and its port 1 without carrier
  on both nodes.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LOAD-1 | Throughput is the highest offered rate at which no offered frame is lost, found by offering a rate, counting what comes back and lowering the rate on loss | rfc1242 3.17; rfc2544 26.1 | done | tests/66 "The Throughput Search Ends On A Confirmed Trial" |
| LOAD-2 | A statement of throughput carries the measured frame rate, the frame size or mix, the media's theoretical limit for it and the protocol under test | rfc2544 26.1 | done | tests/66 "IMIX Stepped Up A Minute A Step" (the result file's spec, rates and the report's "What was under test") |
| LOAD-3 | The final determination of a throughput uses trials of at least 60 seconds; a search may use shorter ones on the way | rfc2544 24 | done | tests/66 "The Throughput Search Ends On A Confirmed Trial" |
| LOAD-4 | Each trial lets the device settle: residual frames are awaited two seconds after the trial and the device given five before the next | rfc2544 23 | done | tests/66 "The Throughput Search Ends On A Confirmed Trial" (loadrig.py `trial` waits two seconds for residual frames and five before the next) |
| LOAD-5 | Each fixed size of rfc2544 9.1 that the path can carry is measured alone as well as the mix, the smallest to show the cost of a packet | rfc2544 9, 9.1 | open | - |
| LOAD-6 | A mix of sizes is reported by its sizes and proportions; where the largest size is the path's MTU the MTU is stated | rfc6985 4, 5, 6.2 | done | tests/66 "IMIX Held Steady Loses Nothing" (the mix and the mean frames in the result file and the report) |
| LOAD-7 | Bidirectional tests offer the same data rate from each direction | rfc2544 14 | done | tests/66 "IMIX Held Steady Loses Nothing" |
| LOAD-8 | Traffic is spread over many source and destination addresses, not one pair, and the spread over the workers that results is measured and reported with the figure | rfc2544 12; nic-qualification-matrix.md; DPP-28 | done | tests/66 "IMIX Held Steady Loses Nothing" (Workers Should Share The Load) |
| LOAD-9 | A loss ratio above zero accepted as a goal is named with the figure it produced, beside the zero-loss figure | draft-ietf-bmwg-mlrsearch-11 2.4, 4.6.3 | done | tests/66 "The Throughput Search Ends On A Confirmed Trial" |
| LOAD-10 | The report names what was under test beyond the product: CPU model and frequency, cores given to workers and their NUMA node, NIC and firmware, kernel, hugepage size, the generator and its version | draft-ietf-bmwg-mlrsearch-11 2.2; vpp-dataplane-performance.md "Measurement discipline" | done | tests/66 "IMIX Held Steady Loses Nothing" (node.sh context and the generator's facts in the result file) |
| LOAD-11 | Every forwarded packet of a test belongs to a session the box holds: the generator establishes the sessions by their protocol before traffic and the test fails if a flow has no session | Brandon, 2026-12-15; bng_ipoe and bng_pppoe drop a source with no session | done | tests/66 "IMIX Held Across A Large Population" |
| LOAD-12 | Throughput per core is stated for one worker and as the curve over worker counts, each path alone (IPoE and PPPoE, upstream and downstream, IPv4 and IPv6, then CGNAT, L2TP LAC and LNS), with the clocks a packet cost on that path read at the measured rate | Brandon, 2026-12-15; vpp-dataplane-performance.md "Deployment documentation and hardware qualification" | open | - |
| LOAD-13 | A generator's own ceiling is measured before it is used: a figure is a throughput of the box only where the generator alone, on the same links, forwards more without loss | bngblaster-performance-guide.md ("tested for 8 million PPS"); draft-ietf-bmwg-mlrsearch-11 2.2 | done | tests/66 "The Generator Takes Both Links At 100G"; merge.py judges every run (a trial that ran long is the generator's) |
| LOAD-14 | Under churn the loss of the sessions that stay up is measured per flow while others are set up and torn down at a stated rate, at stated fractions of the zero-loss throughput, and the setup rate is compared with the same churn without traffic | Brandon, 2026-12-15; docs/hardware/scale.md "Held under churn" | done | tests/66 "IMIX Held While Subscribers Come And Go" |
| LOAD-15 | No figure is published for a path the lab could not load to its limit; the page says which and why | CLAUDE.md "verify against reality"; docs/hardware/scale.md's own rule ("the only load figures osvbng publishes") | done | tests/66 "The Throughput Search Ends On A Confirmed Trial" (a bounded answer says so); docs/hardware/throughput.md |
| LOAD-16 | The generator's session bring-up is checked against the suites' oracle: for each protocol the box holds the same session, with the same addresses and counters moving, as with BNG Blaster's subscriber of that kind | ADR 0112; rule 3 | open | - |
| LOAD-17 | Protocol code written for the generator cites the section it implements, from the corpus | CLAUDE.md rule 3; ADR 0112 | done | tests/66 "IMIX Held Steady Loses Nothing" (trex_ipoe.py, each branch citing rfc2131) |
| LOAD-18 | Every trial of a run is written to one result file a program can read: the rate offered and received per direction and per flow group, the loss, each worker's packets and clocks per node, the control plane's setup and teardown counts, and the context of LOAD-10 with the commit under test | Brandon, 2026-12-15; rfc2544 26.1 (the reporting format) | done | tests/66 "IMIX Held Steady Loses Nothing" |
| LOAD-19 | A release's report is generated from its result files and nothing else: the throughput graph of rfc2544 26.1 (frame size against frame rate, with the media's theoretical line), the loss graph of 26.3, the curve over workers, and each figure beside the last release's | Brandon, 2026-12-15; rfc2544 26.1, 26.3 | open | - |

## Options the spec leaves open, and the choice

Brandon answered each on 2026-12-15; ADR 0112 records the decisions.
The text of an option says what was decided and, where it differs,
what had been recommended.

1. **What "per core" means.** Decided as written here. RFC 2544
   knows no cores. A worker is
   the unit an operator sets (`workers` in the launch settings), and
   a figure for one worker travels badly on its own: it depends on
   the CPU's frequency and on how much each instruction does. Three
   numbers are reported together for each path: packets a second for
   one worker at zero loss; the same for 2, 4, 8 and the most workers
   the NIC's NUMA node holds, which shows whether cores add up; and
   the clocks a packet cost on that path at that rate, summed over
   the nodes it crosses (`show runtime`), with the CPU's frequency.
   Clocks a packet times packets a second is the share of a core
   used, so a reader with another CPU has a first estimate, their
   frequency divided by our clocks, and the suite to replace the
   estimate with a measurement. The figure is per worker, never per
   hyperthread or per socket; the main thread and the agent are not
   counted.
2. **What spreads over workers is hardware, and the report says so.**
   The NIC's hash decides which worker receives a frame
   (nic-qualification-matrix.md). On the ConnectX-5 a QinQ IPoE frame
   is hashed on its inner addresses and spreads; a PPPoE session
   frame is not parsed and every one arrives on queue 0. On the X520
   neither spreads as VPP sets it. Downstream arrives from the core
   untagged and spreads on both. So "by core count" is true for
   downstream and for IPoE upstream on a ConnectX-5, and PPPoE
   upstream is one worker's throughput whatever the worker count.
   That is measured and published as it is (LOAD-8, LOAD-12), per
   NIC; changing it (a software handoff, a flow rule) is a product
   decision outside this note.
3. **The mix.** The three-size mix known as simple IMIX: 7 packets of
   64 bytes, 4 of 594 and 1 of 1518, sizes as the frame is on the
   core side, untagged. RFC 6985's genome has no letter for 594, so
   it is reported as a custom IMIX with its table (LOAD-6). The mean
   is 361.8 bytes, which is 32.7 million packets a second at 100G and
   3.27 million at 10G. Two corrections a BNG forces: on the access
   side the same packet is 8 bytes longer under two tags and 8 more
   in PPPoE, so the access link is the tighter one; and the largest
   packet is the subscriber's MTU (1492 bytes of IP for PPPoE by
   default), so it is the genome's `z` with the MTU stated and never
   a size the box would have to fragment.
4. **Loss criterion.** Decided: both. Zero loss is the throughput
   (LOAD-1). A second figure at a loss ratio of 0.5 percent stands
   beside it,
   because at tens of millions of packets a second one interrupted
   worker loses frames that say nothing of the box's capacity
   (draft-ietf-bmwg-mlrsearch-11 2.4); both are published and named
   (LOAD-9). The search is a binary search between zero and the
   link's rate with trials of 10 seconds and the answer confirmed by
   one of 60 (LOAD-3).
5. **The generator.** Three shapes were read:
   - *BNG Blaster alone.* It already brings up every subscriber kind
     the suites use, binds streams to sessions (a stream's length,
     rate, count and port iterators are per session) and reports loss
     per flow. Its documentation says it is tested to 8 million
     packets a second in its default I/O mode, that a single thread
     pair handles 10G line rate with DPDK or AF_XDP, and that both of
     those modes are experimental and absent from its release
     packages. It has no published figure near the 32 million a
     second a 100G IMIX needs in each direction.
   - *TRex alone.* Its stateless mode documents 10 to 22 million
     packets a second a core, a field engine that varies any header
     field, and an IMIX profile. Its client emulation (EMU) has DHCPv4
     and DHCPv6 clients and no PPPoE or L2TP; its FAQ says a tunnel
     plugin such as PPPoE needs framework support first. So IPoE
     could be brought up by TRex, and PPPoE and L2TP would have to be
     written.
   - *Both.* BNG Blaster holds the sessions and TRex sends the bulk
     traffic from the addresses, MACs, tags and PPPoE session ids
     those sessions were given. Nothing has to be written for any
     protocol, at the price of two tools on one port and of streams
     generated from BNG Blaster's session list.

   Decided: **TRex alone.** The recommendation had been BNG Blaster
   alone first, with TRex added only for the full 100G run. Brandon
   chose one generator with the rate for every request, and accepted
   that the session bring-up it lacks is written. What that is, from
   TRex's own source and documentation:
   - IPoE: its Python DHCPv4 service or EMU's DHCPv4 and DHCPv6
     clients exist. Whether they carry two tags, option 82 and IA_PD
     as the suites' subscribers do is checked before use.
   - PPPoE: nothing exists, neither an EMU plugin nor a Python
     service. Discovery, LCP, PAP or CHAP, IPCP, IP6CP and the answer
     to the box's LCP echo are written as a TRex service, from
     rfc2516, rfc1661, rfc1334, rfc1994, rfc1332 and rfc5072 in the
     corpus (rule 3 holds for a test's protocol code as for the
     product's).
   - L2TP: nothing exists. A LAC toward the box as LNS, and an LNS
     toward the box as LAC, each with PPP inside, from rfc2661.
   - Three things to settle on the rig before the rest is written:
     a service is Python and its setup rate is unknown, which bounds
     the churn test; a PPPoE subscriber must answer LCP echoes for as
     long as the traffic runs, in that same Python; and TRex passes
     what is not TCP or UDP to its receive path while a service
     filter is on (stateless 2.8), which may include every PPPoE data
     frame coming back.
   BNG Blaster stays the subscriber oracle of every other suite.

6. **Where the generator runs.** On the other lab node, bare metal,
   on the far ends of the box's access and core links, with its
   threads on the NIC's NUMA node. Not through the peer's tc patch to
   a 10G port, which is how tests/55 reaches BNG Blaster today and
   which caps traffic at 10G through a kernel path.

7. **Results are exported, and a release has a report** (asked for by
   Brandon, 2026-12-15). RFC 2544 already wants graphs: throughput as
   frame size against frame rate with the media's theoretical line
   (26.1), loss as offered rate against percent lost (26.3). A run
   writes one JSON file holding every trial, not only the answer of
   each search, with what LOAD-10 names and the commit under test
   (LOAD-18); the published tables and the graphs are generated from
   those files, so a figure on the page can always be traced to its
   trial (LOAD-19). The result files of the run made for a release
   are kept in the repository under the version, the report is a page
   of the docs site built from them, and it sets each figure beside
   the last release's so a regression shows. A load run for a release
   is started by Brandon with the release, as every release step is.

## v0 behavior and audited defects

v0 published no throughput figure and had no load suite with traffic;
its QoS suites (51, 52) check a shaper's rate at a few megabits.
Nothing to port and no defect to avoid, other than the absence.

## Oracles and real equipment

- **BNG Blaster** (0.9.30 and 1.0.0 in the suites; 1.3 documentation
  read). Streams are fixed-length, so the mix is three streams a
  session at 7 to 4 to 1 by rate. One stream is never split over
  transmit threads, and streams are balanced over the threads of an
  interface, so the number of sessions times streams must be well
  above the thread count. Its receive threads need the generator's
  own NIC to spread what it receives: the same hashing limits apply
  to the generator, so PPPoE frames coming back to it arrive on one
  queue and its guide says to use one receive thread there. DPDK
  mode takes the port from the kernel except on a ConnectX, which
  stays on mlx5_core. The suites' image is not built with DPDK.
- **TRex**: as read above; not run here. Its client emulation is
  not an oracle the suites have used, so what it sends is compared
  with BNG Blaster's captures of the same exchange before its
  figures are believed.
- **The lab** (design/test-hosts.md and the nodes, 2026-12-15). Each
  node has 14 cores a socket at 2.2 GHz and its ConnectX-5 on NUMA
  node 0, so 13 workers at most beside the main thread without
  crossing sockets. One 100G cable joins the nodes (L1, port 0 to
  port 0); L2, port 1 to port 1, is in the plan and not cabled: port
  1 has no carrier on either node. The other links are 10G (L3 and
  L4, X520 to X710). What that allows:
  - Today: access on the 100G link and core on a 10G link, so 10G
    each way, 3.27 million packets a second of the mix. Enough to
    find one worker's throughput and probably two; not the curve to
    13.
  - With L2 cabled: access and core each on a 100G link to the
    generator, 100G upstream and 100G downstream at once, which is
    each link full in both directions. That is the most two ports
    allow: a box with both ports as access, at 200G of subscriber
    traffic, would need two more 100G ports for its core.
  - The generator node has the same 28 cores, so whether it can
    source and sink 32 million packets a second each way is itself
    unknown until measured (LOAD-13).
- **Real equipment**: none read. No vendor's per-core figure is
  quoted, because none was found stated with its method.

## No-lock-in and resilience answers

- A second access protocol: the method is a table of paths (LOAD-12);
  a new protocol is a new row and a new subscriber config, no new
  mechanism.
- A second transport: the same; VXLAN access and the L2 gateway are
  rows once their generators exist (BNG Blaster has an A10NSP side
  for the gateway).
- A non-VPP user plane: packets a second for a worker and the curve
  apply to any dataplane; clocks a packet is VPP's own counter and is
  reported as that, not as the definition.
- Hardcoded policy: none. Worker counts, the mix and the loss goal
  are the suite's variables.
- Resilience (rule 10): throughput is measured on one user plane with
  its group active. A switchover under load is a case of the churn
  work, not of the throughput table: the flows of the sessions that
  stay up are counted across an operator's switchover at a stated
  fraction of the zero-loss rate, as tests/03 does at 10 packets a
  second.

## Exit

This issue closes with this note, its questions answered and an ADR.
The build that follows is its own issue. Its suites, by name as
planned:

- tests/66-load-mlx5, on the node with the ConnectX-5 with TRex on
  the other node: the generator's ceiling, then zero-loss and 0.5
  percent throughput for each path alone at 1, 2, 4, 8 and 13
  workers, each fixed size and the mix, with the per-worker spread
  and clocks a packet in the result file. Run by hand, never on a
  schedule, as tests/55 is. Built in this order, each a figure before
  the next starts: IPoE, where the session bring-up exists; PPPoE;
  L2TP.
- The churn cases in the same suite: a held population with traffic
  at 50 and 90 percent of its zero-loss rate while others are set up
  and torn down, for IPoE, PPPoE, LAC and LNS, and an operator's
  switchover under the same load.
- The result file and the report: a schema for the JSON a run
  writes, a generator of the tables and graphs from it, and
  docs/hardware/throughput.md beside scale.md holding only what was
  measured (LOAD-15, LOAD-18, LOAD-19).
