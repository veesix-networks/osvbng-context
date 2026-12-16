# ADR 0112 - Load is measured per worker with TRex, and every trial is exported

- Status: Accepted; point 1 and the last sentence of point 6 replaced by ADR 0116
- Date: 2026-12-15
- Deciders: Brandon

## Context

osvbng publishes how many subscribers a box holds and how fast they
come up, measured with no subscriber traffic (docs/hardware/scale.md).
Nothing says what a box forwards, so an operator cannot size one by
its cores, and nobody knows what loaded workers cost the control
plane. Brandon asked on 2026-12-15 for three things: a mix of packet
sizes that loads a box by its core count with a per-core figure that
travels across hardware, that traffic with control plane churn on
top, and a full run without churn; and for everything to be exported
so each release has graphs and a report. research/load-imix.md
(osvbng #687) read RFC 1242, RFC 2544 and RFC 6985, the generators'
documentation and the lab, and put the choices to him.

## Decision

1. **The generator is TRex, alone.** One tool with the rate for
   every request: its stateless mode documents 10 to 22 million
   packets a second a core. Its session bring-up covers DHCP only, so
   PPPoE and L2TP bring-up are written for it as part of the work,
   from the RFCs in the corpus. BNG Blaster stays the subscriber
   oracle of every other suite, and what TRex's clients send is
   checked against it before a figure is believed.
2. **Throughput per core is three numbers a path**: packets a second
   for one worker, the curve over worker counts up to what the NIC's
   NUMA node holds, and the clocks a packet cost at that rate with
   the CPU's frequency. Per worker, never per hyperthread; the main
   thread and the agent are not counted.
3. **What does not spread over workers is published as it is.** The
   NIC's hash decides the worker; PPPoE upstream arrives on one queue
   on every NIC measured, so its figure is one worker's whatever the
   count.
4. **Two loss goals, both published and named**: zero loss, which is
   RFC 1242's throughput, and 0.5 percent. A search's answer is
   confirmed by a trial of 60 seconds.
5. **The mix** is 7 packets of 64 bytes, 4 of 594 and 1 of the
   subscriber's MTU, sizes as on the core side, reported as a custom
   IMIX by RFC 6985 with its table; each fixed size of RFC 2544 9.1
   is measured alone as well.
6. **Every trial is exported.** A run writes one JSON file with every
   trial and its context; tables and graphs are generated from those
   files only. A release's result files are kept in the repository
   under its version and its report is a page of the docs site, each
   figure beside the last release's. The run for a release is started
   by Brandon with the release.
7. **The lab's second 100G link is cabled** (ConnectX-5 port 1 to
   port 1), so access and core are each a 100G link to the generator.

## Consequences

- Protocol code is written for a test tool: PPPoE discovery, LCP,
  authentication, IPCP and IP6CP, and L2TP as LAC and as LNS. It is
  held to rule 3 as the product's is.
- TRex's services are Python. Their setup rate bounds the churn
  test, a PPPoE subscriber's LCP echoes are answered there for as
  long as traffic runs, and TRex's receive filter may hand it every
  PPPoE data frame. The note lists these as the first things settled
  on the rig, before the rest is written; a limit found there is
  published with the figures, not worked around silently.
- IPoE figures come first, since its bring-up exists; PPPoE and L2TP
  follow as their bring-up is written.
- Two subscriber emulations now exist in the tests. They are kept
  honest by LOAD-16: the box must hold the same session from either.
- No figure is published for a path the lab could not load to its
  limit.

## Alternatives considered

- **BNG Blaster alone first, TRex only for the full 100G run** (the
  note's recommendation): nothing to write and sessions and traffic
  in one tool, but its documentation stops at 8 million packets a
  second, its DPDK mode is experimental, and a second generator would
  still be needed at 100G. Not taken: one generator for every figure.
- **BNG Blaster for sessions and TRex for traffic:** nothing to write
  for any protocol, but two tools on one port and streams generated
  from another tool's session list.
- **Zero loss only, or 0.5 percent only:** the first is noisy at tens
  of millions of packets a second, the second is not the RFC's
  throughput.
