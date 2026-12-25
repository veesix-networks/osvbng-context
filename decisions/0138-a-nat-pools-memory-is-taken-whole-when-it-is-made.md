# ADR 0138 - A NAT pool's memory is taken whole when it is made, off VPP's heap

- Status: Accepted
- Date: 2026-12-25
- Deciders: Brandon
- Amends: ADR 0064 point 5 (the endpoint and reverse tables stay bihashes,
  sized by a startup knob), ADR 0062 point 11 (a pool's capacity)

## Context

osvbng #938. How many NAT sessions a user plane holds was asked and could not be
answered. Reading and measuring said this:

- A pool's sessions were taken from VPP's main heap when the pool was made.
  VPP aborts when that heap is full, 4 GB unless set. A pool of 40 million
  sessions ended the dataplane at its commit, and would have at every start
  after, since the configuration has it.
- The endpoint entries and the two tables that find them were on the same heap
  and grew with the traffic, beside the subscribers and the routes.
- A worker's share of 65,536 mappings, an eighth each with eight workers, is
  8,192, and subscribers fall on workers by a hash: near 65,000 of them some
  worker is full before the user plane is.
- A pool's change ended its sessions one after the other with the workers
  stopped, and gave them gigabytes of new tables with the workers stopped.
- A block more for one subscriber walked every endpoint entry of the worker.

VPP's own NAT keeps its sessions on the main heap as well.

Brandon, 2026-12-25: "I wonder if vpp shouldn't use main heap for cgnat
sessions?"; and that this is for 1.2.0.

## Decision

1. All that a pool's `max-sessions` can need is mapped and written when the pool
   is made or resized: the sessions, the endpoint entries, and the tables that
   find both. None of it is on VPP's heap, and no traffic takes more.
2. A pool that needs more than the machine has free, less 512 MB for everything
   else, is refused by the answer to the message that made it, and the user
   plane says how many sessions and how much memory. A container's own limit
   counts as the machine's.
3. The memory is taken beside the traffic. With the workers stopped, pointers
   change, the pool's mappings are emptied, and the sessions of the worker's
   other pools are entered in the tables they share.
4. The endpoint tables are open addressing as the session tables are, eight bytes
   a slot, a pair for each pool on each worker.
5. A user plane holds 262,144 mappings. What bounds them before that is the heap
   their ports take, 15 bytes a port: a quarter of the heap is theirs, and a
   mapping past it is refused.
6. The plugin's startup setting `max-sessions` is gone. The pools say it.

## Consequences

- A session costs about 440 bytes and is paid for at the commit, whether it is
  used or not. An operator who writes a large `max-sessions` to be safe gives
  that memory away; before, they were risking the dataplane.
- A dataplane that starts makes its pools again and writes their memory before
  they forward: 1 s for 8 million sessions, 5.8 s for 40 million, on the lab's
  2.2 GHz servers. This is on the path of a restart, and is bounded by what the
  operator asked for.
- `heap-size` no longer has to be raised for CGNAT.

## Requirements

| Id | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| NATM-1 | A pool the machine has no memory for is refused and the dataplane runs on | open | osvbng-vpp docs/PERF.md, osvbng `TestNatPoolOverTheAPI` |
| NATM-2 | No traffic takes memory of VPP's heap | open | the same |
| NATM-3 | A full pool refuses new sessions, counts them, and the others go on | open | osvbng tests/hw/qualify.py `nat` |
| NATM-4 | Ten million sessions of 61,440 subscribers are held and forwarded | open | the same, docs/hardware/results |

## Alternatives considered

- **A larger heap for a user plane with CGNAT.** The number would have to follow
  `max-sessions`, the subscribers and the routes together, and a wrong one is
  still an abort.
- **A limit on `max-sessions` in the model.** It would be a guess at a machine
  nobody has seen.
- **Memory taken as sessions come.** Where it runs out is then the kernel's
  choice of a process to kill.
