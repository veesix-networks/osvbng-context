# ADR 0136 - The workers are beside the cards, and follow the machine

- Status: Accepted
- Date: 2026-12-25
- Deciders: Brandon
- Amends: ADR 0048 point 5 (a user plane refuses more workers than it has
  CPUs for), ADR 0050 point 8 (the workers are the first CPUs of the set)

## Context

osvbng #933. VPP gives receive queues to its workers in turn and does not look
at which CPU socket either is on. A user plane given the CPUs of two sockets,
with its cards in one, was slower than one given the first socket's alone: on a
ConnectX-5, 128 byte packets, six workers beside the card carried 25.0 million
a second to subscribers with a rate limit each, and those six with six more on
the other socket 17.8. It was so for each of the six kinds of traffic tried.
bng_qos already works a subscriber's limit, shaper and CGNAT on their port's
socket, so such a packet crossed twice.

A machine also changes. A virtual machine is given more CPUs or fewer, a server
gets a second processor or a card in another slot. The worker count was a
number in the configuration, and a user plane with fewer CPUs than it asked for
refused it and did not start.

Brandon, 2026-12-25: "We must fix this and automatically ensure rx placement
when possible including when someone reduces or increase socket count or cpu
count eg on a hardware upgrade or kvm or resource bump."

## Decision

1. The user plane decides where its workers run, from the machine as it is at
   each start of the dataplane. Nothing of it is configured or kept past that
   life, but in the record of what the life started with.
2. A worker runs only on a socket that one of the user plane's cards is in,
   while such a socket has a CPU to give. With cards in several sockets each
   gives a worker in its turn. CPUs left over are the agent's to use.
3. Each port has a receive queue for each worker of its own socket and none for
   the others. What a card does not spread is handed to the same workers.
4. `workers` is what is wanted. Where the machine has fewer CPUs beside its
   cards, or fewer hugepages than the workers' packet buffers take, the user
   plane runs with as many as it can, and `host-findings` has
   `fewer-workers-than-configured`. It does not refuse to start for it. A
   second socket needs a buffer pool of its own, so the hugepages count as much
   as the CPUs. A `packet-buffers` the operator set is refused when it does not
   fit, as before.
5. `workers` may be `AUTO`: one worker a core of those sockets, with a CPU left
   for the agent. Unset stays 0, the main thread forwarding: a lab or a guest
   that asked for nothing must not have every CPU polled.
6. A machine that does not say which socket a card is in, or has one, is placed
   as before.

## What it does not do

- A subscriber who arrives by a card in one socket and leaves by a card in the
  other crosses once. That is cabling: a core port in each socket.
- An L2TP call at the LNS, and CGNAT for traffic with no access port, belong to
  no port. Their worker is chosen over all of them, so with cards in two sockets
  half cross.
- It does not follow a change while the dataplane runs. VPP fixes its threads
  when it starts, and a machine, a guest or a container is given other CPUs by
  starting it again.

## Consequences

- Handing a user plane every CPU of a server is safe, and no slower than handing
  it the right ones.
- A user plane told to have more workers than its card's socket has CPUs has
  fewer than before, and carries more.

## Requirements

| Id | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| PLACE-1 | Workers only on the cards' sockets while those have CPUs | open | osvbng `TestWorkersArePlacedBesideTheCards`, tests/82-card-spread |
| PLACE-2 | Cards in two sockets share the workers | open | the same |
| PLACE-3 | Fewer CPUs or hugepages than workers need starts and is said | open | the same, `TestLaunchRunsWithTheCPUsThereAre`, `TestWorkersStopAtTheMemory` |
| PLACE-4 | AUTO follows the CPUs given | open | the same |
| PLACE-5 | A machine that names no socket is placed as before | open | the same |
| PLACE-6 | A port's queues are its own socket's workers' | open | `TestStartupConfKeepsAPortToItsSocket`, tests/82-card-spread |
| PLACE-7 | Measured with a card in each socket | open | needs the hardware |

## Alternatives considered

- **Warn and leave it to the operator** (osvbng #934). It is what was there for
  a few hours. The right answer is known to the user plane, so it takes it.
- **Refuse a count the machine cannot place.** A machine given less would not
  come up at all, which is worse than one that carries less and says so.
- **AUTO as the default.** Every container lab and every guest on kernel
  interfaces would poll all the CPUs it is given.
