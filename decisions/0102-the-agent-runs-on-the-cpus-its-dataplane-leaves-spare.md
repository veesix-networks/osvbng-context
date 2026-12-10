# ADR 0102 - The agent runs on the CPUs its dataplane leaves spare

- Status: Accepted
- Date: 2026-12-10
- Deciders: Brandon

## Context

The UP agent is pinned to the CPU of VPP's main thread (ADR 0050
point 8), so that it never runs on a CPU a worker polls. Since ADR
0101 it applies a batch's sessions several at a time and runs there
at nice 19, because the two had work at once and a main thread
descheduled inside a handler lost frames at the access port.

That left a lag. The dataplane held a wave of 50,000 subscribers 8 to
15 s after the control plane had answered it, and 100,000 mixed 19 to
22 s after: subscribers with an address and no forwarding.
research/agent-core.md measured tests/55-scale-mlx5 with the agent on
the main thread's CPU against a CPU of its own. On its own the
dataplane held every wave within 2 s of the answer (IPoE in 21 to 29
s against 29 to 32, PPPoE 39 to 42 against 46 to 50, with NAT 22 to
31 against 37 to 39, mixed 67 to 71 against 85 to 88), the mixed
release took 22 to 24 s against 30 to 35, and the main thread used a
third less CPU. No frame was missed at the access port in either, and
the barrier closures over 20 ms were the same in both. The agent used
the same CPU time in both: it is not short of CPU on the shared one,
it is short of the moments the main thread has it.

The operator already names the user plane's CPUs (`OSVBNG_CPUS`, the
chart's `cpus`, the unit's `CPUAffinity`) and the configuration names
the workers (ADR 0048). VPP puts the main thread on one CPU of the
set and its workers on the lowest of the others; a CPU above them is
used by nothing.

## Decision

**The agent runs on the CPUs of the user plane's set that VPP's main
thread and workers do not take, and shares the main thread's CPU only
when there are none.** There is no setting for it.

1. The entrypoint starts the agent on the main thread's CPU, as
   before: it does not know the workers, which are the control
   plane's (ADR 0048 point 5).
2. Once the VPP of an agent life exists, launched or adopted, the
   VPP driver works out the CPUs that VPP leaves (every CPU of the
   set but the main thread's and the lowest ones the workers take,
   never CPU 0 for a worker) and moves every thread of the agent to
   them, at the default priority.
3. With none left the agent stays on the main thread's CPU and yields
   it to a dataplane with workers (ADR 0101 point 6, unchanged).
4. A dataplane relaunched with other workers moves the agent again,
   back to the main thread's CPU when it leaves none.
5. Only a configured set is acted on. A driver given no `cpus` leaves
   the agent wherever it was started.
6. FRR stays on the main thread's CPU.
7. The documentation and the examples size the set as the main
   thread, the workers and one more. `deploy/box/env.example` was
   already `2-5` for two workers.

This amends ADR 0050 point 8 ("the entrypoint starts FRR and the
agent pinned to the main core") and narrows ADR 0101 point 6 to an
agent that shares the main thread's CPU.

## Consequences

- A box sized with one CPU more than the main thread and the workers
  installs sessions at the control plane's rate. A box sized as
  before behaves as before; nothing is refused and nothing needs to
  be set.
- A user plane with a spare CPU changes where its agent runs at its
  next agent start, with no change to its settings. The agent logs
  the CPUs it took.
- The spare CPU is the operator's to keep free of other work, as the
  others of the set are. Beside the control plane on the same CPU the
  agent still kept the dataplane within 2 s of the answer, and the
  answer was up to 10 s later at 100,000.
- More than one spare CPU is all the agent's and its runtime uses
  them. One was measured.
- The placement is the VPP driver's knowledge of VPP's own placement
  (src/vlib/threads.c). A VPP that placed its workers otherwise would
  put the agent on a worker's CPU; tests/55 asserts the main thread's
  CPU and the agent's, and tests/49 the workers'.
- The long barrier closures (25 to 90 ms, 3 to 6 a wave) are a
  handler's own length and are left as found: they have lost no frame
  since ADR 0101.

## Alternatives considered

- **A setting for the agent's CPU, shared by default:** one more thing
  to set on every box, and every box that does not set it keeps the
  lag.
- **Always a CPU of the set for the agent:** a two CPU box and the
  chart's default of two CPUs lose their worker or are refused.
- **Leave it shared:** the lag stays.
- **Move FRR too:** not measured, and it has no part in a session's
  install.
