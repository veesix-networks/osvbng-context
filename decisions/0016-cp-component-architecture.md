# ADR 0016 - CP component architecture: components on a scalable bus, Redis-backed shared state

- Status: Accepted
- Date: 2026-08-09
- Deciders: Brandon

## Context

The first CP feature work (DHCP establishment, admission pipeline
skeleton) landed as directly-wired Go: the CPRi punt hook called a
pipeline struct which called an allocator, all in one process, glued
in main. Brandon rejected the shape (2026-08-09): v0's base
architecture, components with a managed lifecycle, providers behind
interfaces, an event bus between components, a cache layer, was
better, and osvbng had used none of it. The rejection came with a scale
requirement v0 never had: components must be separable into their own
processes later (which an in-process-only bus forecloses), and the CP
must be able to run more than one instance (which process-memory
session state forecloses).

ADR 0011 chose a per-shard embedded pebble journal as the session
store. That decision was about durability and recovery; it said
nothing about SHARED runtime state between CP instances, because one
instance per shard was assumed.

## Decision

**The CP is built as components communicating over an event bus, with
shared runtime state in Redis.**

- **Components** own one domain each (ipoe, pppoe, aaa, ipam, the
  pipeline core, cpri intake) and implement a managed lifecycle
  (init, start, stop, health), v0's component model carried forward.
  A component's only coupling to another component is events and
  provider interfaces, never direct struct calls across domains.
- **The bus is an abstraction with pluggable transport.** In-process
  transport is the default deployment TODAY, but every event that
  crosses a component boundary is defined as a serializable, versioned
  message from day one, so pointing the bus at an external broker
  (NATS or Redis Streams; Brandon picks when separation first
  happens) splits components into separate processes without
  reworking the components themselves. The bus rule: if losing the
  message must not lose subscriber state, the state transition rides
  the journal, and the event is the notification, not the record.
- **Providers** are the swappable behavior behind stages: the static
  pool and the future RADIUS IPAM are providers of the Address stage;
  local accept-all and RADIUS are providers of Authenticate. v0's
  provider registry pattern, typed by stage interface.
- **Redis is the CP's shared runtime state**: leases, in-flight
  admissions, per-subscriber serialization locks, punt-rate
  dampening counters, anything a second CP instance must see live.
  The pebble journal REMAINS the durable record per ADR 0011 (this
  ADR amends, does not supersede it): journal = what must survive a
  restart and replays; Redis = what must be visible across instances
  now and can be rebuilt from the journal if lost.

## Consequences

- The pipeline/ipoe/ipam code just written is re-cast as the first
  three components; the work is repackaging, not rewrite, and the
  admission pipeline design doc stages stay the domain map.
- Every cross-component call becomes an explicit event or provider
  interface, which costs some ceremony on day one and buys the
  separation option Brandon required.
- Redis becomes a deployment dependency of the CP (single instance in
  the dev rig; the k3s chart runs one). Failure stance: Redis down
  means no NEW admissions (existing sessions ride the journal and the
  UP's survivability), which is the same stance as CP-down and is
  acceptable by ADR 0003's survivability rule.
- Detailed component boundaries, event taxonomy, lifecycle contract
  and the migration of existing code:
  context/design/cp-component-architecture.md.

## Alternatives considered

- **Keep direct wiring, refactor when scale demands:** rejected by
  Brandon; the bus and state boundaries are exactly the things that
  cannot be retrofitted cheaply, and v0 already proved the component
  model's worth.
- **External broker from day one:** an operational dependency before
  any deployment needs it; the abstraction buys the same option
  without the ops cost now.
- **Redis as the durable store too (drop pebble):** loses ADR 0011's
  local-first recovery and makes Redis a single point of data loss;
  cache-plus-journal keeps each tool at its job.
