# CP component architecture

Living doc; satisfies ADR 0016, composes with the admission pipeline
design (cp-admission-pipeline.md supplies the stage semantics; this
doc supplies the runtime shape those stages execute in). The
structural reference is v0's base architecture: components, lifecycle,
providers, event bus, cache. What osvbng adds is the scale requirement:
separable components, multi-instance CP.

## The v0 map, carried forward (studied 2026-08-09, real files)

| v0 concept | v0 location (verified) | osvbng form |
| - | - | - |
| Component | pkg/component/component.go: Component{Name,Start,Stop}, ReadyNotifier, ReadinessReporter | same interface family, carried as-is |
| Recovery lifecycle | pkg/component/base.go: NotReady, Restoring, Ready, Draining; punt handlers refuse new sessions until restored | carried: components that replay state gate admission during Restoring |
| Orchestrator | pkg/component/orchestrator.go: Register/RegisterPlugin, ordered Start, WaitReady with plugin timeout, ReadinessSnapshot for the ops API | carried, plus supervised restart |
| Providers | pkg/provider + per-protocol (pkg/dhcp4/provider.go DHCPProvider, registry.go) | stage provider interfaces (IPAM, Auth, DHCP handling); static pool and RADIUS are peers |
| Event bus | pkg/events: Bus{Publish,Subscribe,SubscribeAll}, typed events, topics ALREADY namespaced ("osvbng:events:session:lifecycle"), local/ in-proc impl | same Bus interface; topics osvbng:events:*; local transport now, broker (NATS or Redis Streams, Brandon picks) behind the same interface at first separation |
| Cache | pkg/cache/cache.go: Cache{Set,Get,GetAll,Delete,Scan,Incr,Decr,Expire}, memory/ impl; the interface IS the Redis surface | identical interface; memory impl for tests/dev, Redis impl for deployments |
| Protocol split | pkg/dhcp4 (wire+provider) vs internal/ipoe (component) | internal/cp/dhcpv4 vs internal/cp/ipoe; v0's dhcp4 is the porting source (Brandon: in good standing, ahead of the osvbng first pass), provenance-checked, RFC-cited on the way in |

## UP redundancy, the arbiter, and what Redis is NOT (Brandon's question, 2026-08-09)

How two UPs "sync" a session: they do not sync with each other and
they do not sync through Redis. The journal is the record; the CP
projects the SAME session entities to every UP whose logical UP
carries the group's ACs, over the ordinary SCi desired-state sync that
already exists. Hot standby means the session is pre-installed on
every member before failover; failover installs nothing.

Active/standby and active/active are both the Srg entity's state
field, projected per UP: active/standby is one group active on one
member; active/active is multiple groups with actives spread across
members. Same machinery, group granularity.

The arbiter is the CP, exactly as Brandon framed it: UPs do not form a
quorum among themselves (a UP quorum would put control decisions in
the dataplane and cannot cover standalone UPs). UPs heartbeat the CP
on the SCi; the CP decides ACTIVE/BACKUP per group, flips Srg.state,
fires the SrgAnnounce action, and routing follows the active. The
CP's own authority comes from shard leadership (ADR 0011 lease), so
quorum lives CP-side. Split-brain guard is dataplane-local and does
not depend on the CP being reachable: BACKUP-state gating (TR-459
6.2.2 behaviors in srg.proto) plus route withdrawal.

Redis's role is therefore exactly one thing: shared LIVE state
between CP instances (leases in flight, per-subscriber admission
locks, dampening counters) so a second CP instance can serve or take
over a shard without a cold journal replay. Redis is NOT the session
record (journal), NOT the UP sync channel (SCi projection), NOT the
arbiter (leader lease). If the CP stays strict single-leader-per-
shard, Redis buys warm failover and a stateless API tier; if Brandon
later wants concurrent active CP instances per shard, Redis (behind
v0's Cache interface, which was already Redis-shaped) becomes load-
bearing. Either way the interface is the same, which is why v0's
pattern carries forward unchanged.

## Components (initial set)

- **cpri-intake**: owns the CPRi server hook; classifies punts to
  protocol events on the bus (`punt.dhcpv4`, `punt.pppoe_disc`, ...).
  Stage 1 dampening lands here.
- **ipoe**: consumes `punt.dhcpv4` (later dhcpv6), runs the RFC 2131
  exchange, drives admission via the pipeline provider interfaces,
  publishes `session.establishing/established/terminated`.
- **ipam**: Address-stage provider host; static pool now, RADIUS
  Framed-IP later. Lease state in Redis, rebuilt from the journal on
  cold start.
- **pipeline-core**: identity, per-key serialization (Redis locks),
  install/terminate through the journal store. Emits entity events.
- Future peers arrive as components without touching the above:
  pppoe, aaa (RADIUS client), l2tp (one component for LAC and LNS,
  ADR 0071), accounting.

## Events

Versioned protobuf messages (internal for now, never the SCi/CPRi
contract itself). Naming: `<domain>.<event>`. The journal-vs-bus rule
from the ADR: state transitions ride the journal; events notify.
Losing an event must never lose a subscriber.

**What happened, and what is** (osvbng #866). Most topics are a
sequence of facts, each of which counts (a session's final report, a
keepalive timeout), and a subscription buffers them in a bounded FIFO,
dropped on and counted when full. Two topics say what is instead:
`state.changed` (this prefix is to be read again) and `up:status` (the
whole of a user plane's status). There a newer event about the same
subject makes the waiting one worthless, so a subscription holds the
newest of each subject (`internal/cp/latest`), hands them over in the
order the subjects started to wait, and drops none. Its size is
bounded by the subjects there are. `bus/topics.go`, `subjects`, is the
list.

A FIFO is wrong for them at any depth, which was measured:

- Every session's stats report moves its entry, so a push interval's
  wave at 3,795 subscribers is 3,795 notices in a few milliseconds.
  Through a queue of 256 a CP with one or two CPUs lost nearly all of
  them, one with four up to 3,538, one with 24 some. A notice names
  one entry and a stream re-reads that entry alone, so nothing made
  good a lost one, and an entry that had gone stayed in the client's
  view.
- A user plane reports its status after every group of batches it
  applies, and the Promoter decoded the whole access configuration for
  each: 47 ms at 4,000 circuits. The report that says a port is down
  waited behind the ones before it, 12 seconds of them in a full
  queue of 256, and a deeper queue holds more. The groups are now read
  once a generation (`access/running.go`).

A broker transport needs the same of these topics: the last value a
subject, which NATS JetStream and Redis both have.

## What this replaces in current code

The direct wiring from PR #48's branch: main constructs pipeline and
frontend explicitly and the CPRi hook calls the pipeline. Migration:

1. component runtime + bus abstraction (in-proc transport).
2. re-cast ipoe/ipam/pipeline-core as components; main shrinks to
   component registration (rule 6 compliant by construction).
3. Redis lease/lock backends behind the existing IPAM and
   serialization interfaces; static-pool semantics unchanged.
4. broker transport when Brandon calls for the first split.

## Gateway identity: the CP is L2-ignorant (fixed with Brandon 2026-08-09)

The Srg entity is CP-managed INVENTORY projected to UPs; everything
behavioral about it is UP-local. The CP never knows any UP's MAC: it
manages hundreds of UPs, HA groups and standalones mixed, and L2
identity is a per-dataplane fact. Concretely:

- CpFrame carries the L3-up payload plus client_mac; the UP builds
  the Ethernet header at inject. Source MAC is the circuit's local
  identity: the port's own MAC on a standalone UP (zero config,
  automatic), the SRG virtual MAC when the Srg entity the UP holds
  covers the circuit (automatic across failover, both members hold
  the same entity).
- IpoeSession.local_mac is REMOVED from the contract; the UP derives
  it the same way at session-answer time.
- The first implementation had the CP building whole frames, which
  dragged a MAC into the CP and then SRG lookups, an invented
  shard-derived MAC and a mandatory one-member-SRG rule in after it.
  All four are deleted; none were decided design.

## Open items

- Broker choice at first separation: NATS vs Redis Streams (one infra
  dependency vs one more moving part; Brandon decides).
- Redis HA posture for the CP chart (single instance vs sentinel) at
  M2 hardening.
- Whether cpri-intake dampening state is Redis or per-instance (per
  -instance is safe: worst case is N times the dampening budget).
- UP-side local MAC stamping alternative (above).
