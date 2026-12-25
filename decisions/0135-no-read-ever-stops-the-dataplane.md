# ADR 0135 - No read ever stops the dataplane

- Status: Accepted
- Date: 2026-12-25
- Deciders: Brandon

## Context

VPP answers an API message with every worker held at its barrier unless the
message is marked thread safe. The sessions' dumps of bng_ipoe and bng_pppoe
were marked after a box of 50,000 subscribers lost frames at each counters
read (osvbng tests/55-scale-mlx5). Nothing held the rest to it. An LNS's
sessions, an L2 gateway's lines, CGNAT's counters and most of VPP's own dumps
were read with the workers stopped, some every minute and the rest whenever
the user plane's agent restarted under traffic.

Measured on a ConnectX-5 with eight workers and 3,840 L2TP sessions, their
counters read twice a second for ten seconds:

| L2TP to the box as LNS | Lost without the reads | Lost with them |
| --- | --- | --- |
| 8 million packets a second | 1 | 872,009 |
| 16 million | 1 | 2,995,514 |
| IPoE, 16 million, whose read is marked | 0 | 1 |

The single frames are the machines' own LLDP. The reads took 14 to 16 ms each,
IPoE's as long as L2TP's.

## Decision

**No read stops a worker, for any purpose and for no length of time.** Counters
come from VPP's statistics memory, or from a message answered beside the
workers. Every message the user plane reads with is marked, ours in their
plugins and VPP's own by a patch, and what each reads is state that only the
main thread writes, a per-thread counter, or a worker's memory that never
moves. The product never runs VPP's command line.

It is held by three checks: osvbng-vpp's `make check` fails on a read of ours
that is not marked, a unit test in osvbng holds the list of reads to the code,
and a lab case asks the running VPP whether each is marked.

## Consequences

- A read may see a counter a packet behind, or one worker's share before
  another's. Nothing reads them as an instant.
- The main thread still writes the answers, so a read of every session delays
  what else that thread does, as it did.
- `vppctl` on a box with subscribers still stops forwarding for most of its
  commands. The docs say so and give osvbng's own commands instead.
- A read that cannot be made so is a design to change.

## Alternatives considered

- **Every counter from the statistics memory and no message at all.** The
  memory does not say which policer or mapping is whose, so a message is
  needed for that; once it holds no worker it can carry the counters too.
- **Shorter reads, in batches.** Each still stops every worker. It lowers what
  one read loses and not what a minute of them does.
