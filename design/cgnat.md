# CGNAT as a BNG service (work package 9; ADR 0062)

Living design for ADR 0062's four issues, written section by section
as each lands: vbng #455 (the plugin core with PBA for IPoE), #456
(PPPoE, ICMP, hairpinning, fragments), #457 (deterministic mode, the
network instances and the bypass) and #458 (IPFIX from the CP and the
standalone UP); a fifth section for vbng #461 (the per-worker
open-addressing session tables, ADR 0064). Research: research/cgnat.md (CGN-1 to CGN-102); the
options that note records are the leaves below and this document does
not repeat their reasoning. A row closes in its research note with the
test the mapping below names, never with this document. Each section
states the tree, the contract and the plugin as they stood when it
was written; a later section's changes to them are marked where they
land (the inside-prefix list key and the deterministic leaves in the
third section; the collectors, the static mappings, the launch profile
and the group's advertised prefixes in the fourth).

The record this augments is design/subscriber-management.md (the
service profile as what an admitted session is given),
design/cp-admission-pipeline.md (stage 5 resolves the block, stage 6
emits the mapping beside the session) and design/qos.md (the owner
worker, the handoff and the budget method the plugin inherits). A
pool reaches a session the way a policer does (ADR 0060 point 6): the
services stage resolves it from the profile and the AAA layer, the nat
component allocates the block before install, install emits the
NatMapping as a supporting entity of the session to every member, and
no frontend file knows it exists.

Two readings of the ADR were settled by Brandon on 2026-11-21 in the
#455 session, through the question tool, before any code: point 14's
rest ring after a state loss is read with rfc6888 REQ-8 b's exception
(a port rests for `port-reuse-timeout` after a restart or a resize
except to the flow whose keyed first choice it is, so an established
flow resumes on its next packet and only a probed second choice waits),
and point 1's ICMP code 1 reply is bounded at one per mapping per
second, fixed, with no leaf until an operator asks.

## The plugin core with PBA for IPoE (issue #455; ADR 0062 points 1, 3 to 8, 10, 11, 14 to 16)

### The problem

A subscriber on osvbng forwards with its own address: nothing
translates, the contract's NatPool, NatMapping and NatBypass have had
nothing behind them since 2026-10-23, and an ISP without a public IPv4
address per subscriber cannot run on it (the second M2 bullet). v0's
plugin wedged the dataplane on a shared session pool (5daa688),
stalled every worker on a barrier'd expiry walk, handed every packet
to a descheduled owner, tracked no in-use ports and carried
`sw_if_index` on every mapping (research/cgnat.md, defects 1 to 5, 13,
14, 16 to 19); each is refused here by construction and proven by a
named test.

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The pools: `nat/pools/pool[name]` (the leaves of ADR 0062 point 3, the behaviours of point 4, the instances of point 9, `max-sessions` of point 11, the rfc7659 state), the verifier | `osvbng-nat`, `internal/cp/nat` | CGN-1 to CGN-3, CGN-11, CGN-29 to CGN-32, CGN-34, CGN-35, CGN-37, CGN-40 to CGN-45, CGN-47, CGN-56, CGN-57, CGN-89, CGN-90 |
| The service profile's `nat` container: `pool` (leafref) | `osvbng-nat` augment of `osvbng-subscriber-management`, `internal/cp/nat` | CGN-9 |
| The PBA allocator: paired pooling, the per-address block bitmap rebuilt from the journal, the second block from the same address, exhaustion refusing admission | `internal/cp/nat` (allocator.go) | CGN-8, CGN-10, CGN-14, CGN-15, CGN-19, CGN-21, CGN-38, CGN-101, CGN-102 |
| The pool key: a 64-bit secret generated at the pool's first commit, journaled as a pool record, carried on NatPool, never in state | `internal/cp/nat` (keys.go), `api/proto/osvbng/journal/v1` | CGN-40, CGN-67 |
| The pool reconciler: NatPool and NatBypass to every UP whose tree names an instance the pool names, gated on `nat_modes` | `internal/cp/nat` (module.go) | CGN-1 to CGN-3, CGN-101 |
| The services stage: the pool from the profile with the AAA layer over it; install emitting NatMapping beside the session; terminate releasing the block; the IPv4 arm leaving releasing it; the CoA re-running services for a pool change | `internal/cp/pipeline` (nat.go beside qos.go) | CGN-8, CGN-9, CGN-19, CGN-25, CGN-27 |
| The AAA layer: Veesix-Nat-Pool (26/66471/4) in an Accept and a CoA, the context's `aaa_nat_pool`, the CoA-mutable set | `internal/cp/aaa/radius`, `api/proto/osvbng/journal/v1`, `internal/cp/pipeline` (dynauth.go) | CGN-9 |
| The exhaustion event: TYPE_NAT_PORTS_EXHAUSTED from the UP, the next block from the same address when the pool allows, the mapping re-asserted | `api/proto/osvbng/up/v1`, `internal/cp/pipeline`, `internal/cp/nat` | CGN-21, CGN-38 |
| The contract: NatMapping keyed by instance and inside address with one or more blocks, NatPool in the RFCs' vocabulary with the key and `max_sessions`, NatBypass as the pool's destination set, the draft fields deleted, `nat_modes` from the plugin, NatCounters on the stats report, NatPoolStatus on the status report | `api/proto/osvbng/up/v1` | CGN-7, CGN-23, CGN-24, CGN-89, CGN-99, CGN-100 |
| The capability gate: a profile naming a pool on a member without CP_CENTRIC refuses the admission; the driver refuses by name | `internal/cp/pipeline`, `internal/dataplane/vpp` | CGN-6 (the model advertised), CGN-19 |
| The driver: NatPool to the pool upsert with the instances resolved to tables, NatMapping to the one mapping upsert keyed by (fib, address) with the circuit's port for the owner's NUMA set, NatBypass held for issue 3, nothing for a re-assert, the counters to the stats report, the pool status | `internal/dataplane/vpp` (nat.go, client_nat.go) | CGN-99, CGN-100, CGN-102 |
| cgnat: the per-worker tables, the two owner tables, the interrupt delivery, the keyed port choice, lazy expiry, the TCP state machine, EIM and EIF, the handoff, `max-sessions` and the resize, the counters, the capability query | osvbng-vpp `plugins/cgnat` | CGN-25, CGN-28, CGN-31, CGN-32, CGN-35, CGN-38, CGN-41 to CGN-45, CGN-47, CGN-50, CGN-54 to CGN-57, CGN-92, CGN-93, CGN-96 to CGN-99 |
| The counters: per thread per mapping and per pool, summed in the dumps, on the stats report and the pool status, in the subscribers and pools trees | osvbng-vpp, `internal/dataplane/vpp`, `internal/agent`, `internal/cp/pipeline`, `internal/cp/nat` | CGN-89, CGN-91 |
| The measurement: `make vpp-perf` scenarios (1), (2), (4), (5) and (7) on hw-x520 and hw-mlx5 | osvbng-vpp `perf/cgnat-baseline.sh` | CGN-94 (the 1 pps row), CGN-98 |
| The lab: tests/36-cgnat-ipoe; tests/03, 10, 11, 18, 21, 32 green on the same images | `tests/` | the exit |

### The tree

```
nat                                                 osvbng-nat
  pools
    pool[name]
      config: name, id (uint32, the IPFIX natInstanceID, mandatory,
              unique), description,
              mode (PBA | DETERMINISTIC, default PBA; DETERMINISTIC
                refused at commit until issue 3),
              outside-network-instance (leafref, mandatory),
              block-size (uint16 1..64512, mandatory; divides the
                port range),
              max-blocks-per-subscriber (uint8 1..16, default 1),
              max-sessions-per-subscriber (uint32, mandatory),
              session-rate-limit (uint32, new sessions per second
                per subscriber; unset, none),
              max-sessions (uint32, mandatory; entity-disruptive),
              port-reuse-timeout (uint32 seconds, default 120),
              port-range-start (uint16 1024..65535, default 1024),
              port-range-end (uint16 1024..65535, default 65535),
              filtering (ENDPOINT_INDEPENDENT | ADDRESS_DEPENDENT,
                default ENDPOINT_INDEPENDENT),
              resilience-group, active-policy, backup-policy
                (osvbng-ipam's three, the same validator)
      inside-prefixes/inside-prefix[network-instance prefix]
                (keyed by the prefix alone until issue 3)
        config: prefix (ipv4-prefix), network-instance (leafref,
                mandatory)
      outside-prefixes/outside-prefix[prefix]
        config: prefix (ipv4-prefix), excluded (leaf-list of
                ipv4-address inside the prefix)
      timeouts
        config: udp (uint32 120..max, default 300),
                tcp-established (7440..max, default 7440),
                tcp-transitory (240..max, default 240),
                icmp (60..max, default 60)
      deterministic
        config: dynamic-factor, max-ports, algorithm (SEQUENTIAL)
                (present, read by issue 3)
      no-translate-destinations
        destination[prefix]
          config: prefix, port-start, port-end
                (the entity only; matching in issue 3)
      state: the config leaves applied, plus
             addresses (the usable outside addresses), blocks-total,
             blocks-allocated, subscribers, usage-percent (rfc7659
             3.3.6: allocated ports over available), port-key-set
             (boolean, never the key),
             user-planes/user-plane[name]/state (the UP's last
               status): sessions, max-sessions, translations-in2out,
               translations-out2in, sessions-created,
               sessions-expired, port-exhaustion-drops,
               session-limit-drops, rate-limit-drops, handoffs,
               handoff-congestion-drops, no-mapping-drops

subscriber-management
  service-profiles/service-profile[name]
    nat                                              osvbng-nat, by augment
      config: pool (leafref)
      state:  the same, applied

  subscribers/subscriber[id]/state
    counters
      + nat                                          osvbng-nat, by augment
          pool, blocks/block[outside-address, port-start] (port-end),
          active-sessions, ports-in-use, translations-in2out,
          translations-out2in, port-exhaustion-drops,
          session-limit-drops (from the forwarding member's last
          report)

  statistics/counters
    + nat-pool-refused, nat-pool-exhausted               osvbng-nat, by augment
```

The vocabulary is the RFCs' (rfc4787 4.1 and 5, rfc7857 4 to 6,
rfc6888 3): `filtering` is an identityref with the two identities of
ADR 0062 point 4; address-and-port-dependent filtering is not offered
and `address-pooling` has no leaf because paired is the only
behaviour. The timeouts' minimums are the floors of CGN-44, CGN-56 and
CGN-59 in the schema's `range`, so a value below a floor is refused by
the type, and the defaults are VPP's (`lib/lib.h` 48 to 66). Nothing
is derived: the block size, the limits and the capacity are the
operator's (rule 8a), and the usable block count per address is shown
in state from the range and the size.

What the verifier refuses at commit (`osvbng:validate "nat-pool"`):

- `mode` DETERMINISTIC, or a `deterministic` container with a leaf
  set under PBA: the mode arrives with issue 3 and a value that would
  be ignored is a contradiction (the username-format stance).
- a `block-size` that does not divide `port-range-end - port-range-
  start + 1`, or a range whose end is below its start: TR-459.2
  Appendix I's dimensioning, v0 defect 14's 256 MiB bitmap.
- an outside prefix shared with another pool, or an outside address
  that is a gateway address of a resilience group or an interface
  address of the outside instance: the DPO would shadow it.
- an `excluded` address outside its prefix; a pool whose excluded list
  leaves no address.
- an inside prefix naming an instance that does not exist is the
  leafref's own refusal; two pools whose inside prefixes overlap in
  one instance are allowed (as built, 2026-11-22, and decided by
  Brandon on 2026-11-23 in the third section's reading 1: the pool a
  session translates in is named by its profile or the Accept, never
  found by its inside address, issue 4's static mapping names its own
  pool, so the overlap names nothing twice; a pool `cgn-small` over
  the same access prefix as `cgn-1` is how tests/36 proves the second
  pool and the CoA).
- `max-sessions` below the block count a UP could hold is not refused
  (a small capacity is a choice); zero is refused by the range.
- a `resilience-group` without both policies, or a policy without the
  group: osvbng-ipam's `pool-resilience-group` rule, reused.

`osvbng:validate "nat-service-profile"` refuses a service profile whose
`nat/config/pool` names no pool (the leafref's refusal, named by the
module).

Impact classes (`classify`): `max-sessions` is EntityDisruptive with
the text "pool P: max-sessions changes the per-worker session pools
on every user plane: the pool's translation sessions are cleared and
re-created by traffic, every flow resuming with the same outside port
(ADR 0062 point 11)"; `outside-network-instance`, an inside prefix's
instance, `block-size`, the port range and an outside prefix leaving
are EntityDisruptive for the pool's mappings (the blocks allocated
under the old shape are invalid and the pool's sessions are ended by
the pool's re-shape on the UP); every other leaf (the timeouts, the
filtering, the limits, the reuse timeout, an outside prefix joining,
the policies) is Hitless: the UP takes the new values in place on the
pool upsert. A pool a service profile names cannot be deleted (the
leafref).

### The nat component (`internal/cp/nat`)

A config component in the ADR 0019 shape (cp-config-and-reconcile.md):
the module, the verifiers above, the classifier, one reconciler, the
allocator and the key store. Unlike qos it projects an entity per pool
to many UPs and holds per-session state of its own (the blocks), which
is why the allocator is here and not in the pipeline.

The view (`nat.View`, read by the pipeline's `profilesView` on every
commit): the pools by name as the contract's `NatPool` message with
their inside instances, each service profile's pool name, and the
pools' instance sets. The pipeline's `serviceProfile` carries the
resolved pool name (`natPool`), read from the view when the profiles
view is rebuilt.

The reconciler (`pools`): projects every pool as a `NatPool` entity,
and its `no-translate-destinations` as a `NatBypass` entity named by
the pool, to every user plane of the committed tree whose
network-instances the pool names (the inside instances and the
outside instance are placed on a UP when the tree gives that UP an
interface in them, or when the instance is the default, which every UP
holds), the scheduler-profiles reconciler's diff shape: an unchanged
pool sends nothing (CGN-99), one gone from the tree is deleted. A UP
that has associated without NAT_MODE_CP_CENTRIC in `nat_modes` receives
none and the component stays unconverged naming it (ADR 0057 point 7's
shape); a UP that has not associated is placed and its apply result
says the rest. The pool entity carries the key (below), so the
reconciler asks the key store before it renders.

The key store (`keys.go`): a `KIND_NAT_POOL` journal record per pool
name, `{name, port_key, created_at}`, appended once at the first
commit that holds the pool and replayed at startup; the key is
`crypto/rand`'s 64 bits. A pool deleted and re-created gets a new key
(its blocks were released with it). The key never appears in state, a
log line or a dump; `port-key-set` says one exists.

The allocator (`allocator.go`), one writer per subscriber key under
the pipeline's key lock (ADR 0013's lesson, the pipeline's lock):

- `Allocate(pool, instance, inside, sessionID, acID)`: the mapping
  for the session if one is journaled (idempotent by session id: a
  retried Commit allocates nothing), else the first free block of the
  first outside address with a free block, in address then block
  order, over the pool's usable addresses (the prefixes less the
  excluded list); none left refuses with `ErrPoolExhausted`, which the
  pipeline logs with the pool and counts (`nat-pool-exhausted`, the
  Addresses Exhausted event of CGN-80, exported by issue 4). The
  mapping record (`KIND_NAT_MAPPING`, key the session id: pool,
  instance, inside address, the blocks, allocated_at per block, the
  circuit) is appended before the entity is applied, so a CP that
  dies between them restores the block and re-asserts the entity.
- `Extend(sessionID)`: the next free block of the same outside address
  (TR-459.2 3.3.3; rfc7857 4's address pooling), refused when the
  pool's `max-blocks-per-subscriber` is reached or the address has no
  block left (counted, the subscriber is never moved); the record
  rewritten.
- `Release(sessionID)`: the blocks back to the bitmap, the record
  deleted, each block's release logged (TR-459.2 4.1.3 step 5).
- `Lookup(sessionID)`: the mapping as the contract carries it.
- `Rebuild()` at startup replays `KIND_NAT_MAPPING` into the bitmaps
  and the mappings by session; a record naming a pool the tree no
  longer holds is kept in memory as orphaned and released by the
  pipeline's restore when its session is withdrawn (ADR 0022: the
  journal is the truth, the tree the shape).

Blocks are `(outside address, port_start, port_end)`; block i of an
address is `port-range-start + i * block-size` to `+ block-size - 1`.
The bitmap per address is `blocks-per-address` bits. Nothing here
knows a worker, a table or a handle (rule 5).

### The services stage, the AAA layer and the CoA

The services stage (`pipeline/nat.go`) resolves the session's pool:
the context's `aaa_nat_pool` (an Accept's or a CoA's Veesix-Nat-Pool)
when set, else the profile's `nat/config/pool`, else none. In `Commit`,
after the timers and before `fill`, a session with a pool and a bound
IPv4 address allocates (stage 5 of cp-admission-pipeline.md); a
refusal ends the admission with the error, so the frontend sends no
ACK and the UP never forwards an untranslated packet of a NAT
subscriber (TR-459.2 4.1.1 step 3). A session with a pool and no IPv4
arm (a v6-only IPoE session) allocates nothing: NAT44 translates IPv4,
and the arm joining later (Commit's second branch) allocates then.

`install` applies the session entity and its supporting entities in
one Apply (stage 6: "the session entity and any supporting
entities"): `p.entities(s, bind)` returns the frontend's entity and,
when the allocator holds a mapping for the session, the `NatMapping`
with the session's id as its id, the circuit as `ac_id` (the
placement's key, contract/placement.go), the pool, the instance, the
inside address and the blocks. `terminate` releases the block and
deletes `nat_mapping` by the same id beside the session entity; a
session that had no mapping deletes nothing extra (the deletion list
is built from the allocator's answer, never guessed). `narrow` (the
IPv4 arm leaving a dual-stack session, ADR 0040 point 2) releases the
block and deletes the mapping while the session continues on IPv6
(TR-459.2 4.1.3 step 2, CGN-27).

The AAA layer: `journalv1.SessionContext.aaa_nat_pool` (field 54), a
string naming a pool, "" for none. The RADIUS provider reads
Veesix-Nat-Pool (26/66471/4, a string) from an Accept; a name the
running configuration lacks is an Accept treated as a reject, as
Veesix-Service-Profile is ("Veesix-Nat-Pool %q names no configured
pool"). The lab dictionary gains it.

The CoA (ADR 0045 point 8, amended by ADR 0062 point 10): the
attribute joins the CoA-mutable set in `readRequest` under the Veesix
VSA, read as text (rfc2865 5: a string of one or more octets; empty or
invalid UTF-8 is 407, a second value 407, a pool the configuration
lacks 407 as a profile the configuration lacks is). `Change.NatPool`
replaces the layer's value; there is no lift: a CoA that wants the
profile's pool back names it, since the attribute is a name and a zero
has no meaning for it. `Change` re-runs the services stage: a resolved
pool that differs from the mapping's releases the old block and
allocates from the new (both logged, TR-459.2 4.1.3 step 5 and 4.1.1
step 5), and the batch carries the `NatMapping` upsert (same id, the
new block: one call per member, CGN-99); a profile without a pool
releases and the batch deletes the mapping; a profile change that
keeps the pool changes nothing of the mapping (an equal mapping is not
re-sent). A CoA whose new pool is exhausted is NAKed 407 with the
reason, the session untouched (the services stage refuses before
anything is written, as a timer refusal does). The attribute is not in
a Disconnect's table (401, DA-21).

The exhaustion event: the UP's `SessionEvent` gains
`TYPE_NAT_PORTS_EXHAUSTED` (the mapping's `session_id` resolves the
session at the driver's edge, never a handle). `OnSessionEvent` for it
takes the key lock and asks the allocator to `Extend`; a new block is
re-asserted as one mapping upsert to every member; a refusal (the
pool's maximum, the address full) is counted (`nat-pool-exhausted`'s
neighbour, the pool's `port-exhaustion-drops` from the UP). The UP
emits one event per mapping per exhaustion episode, at most one per
second per mapping (the ICMP rate's clock), so a subscriber hammering
an exhausted block is one event a second on the SCi.

The capability gate's fifth question (`refuseNat` in Authenticate,
after `refuseQos`): a profile that names a pool (the Accept's pool or
the profile's) is admitted only when every associated member placement
names advertises NAT_MODE_CP_CENTRIC in `nat_modes`, else refused by
name ("service profile P names nat pool Q and user plane U does not
advertise nat_mode CP_CENTRIC"), counted (`nat-pool-refused`) and
logged, because a backup without it could not take the session over
translated (rule 10, ADR 0032 point 5). A member that is not associated
is skipped (SGA-1 to SGA-3).

### The contract

`nat.proto` (contract v0.10):

```
message NatPool {
  string id = 1;                      // the pool's name (the tree's key)
  reserved 2, 4, 13, 14, 15, 16, 18;  // name, address_pooling, alg_bitmask,
                                      // inside_vrf_id, outside_vrf_id,
                                      // inside_prefixes (strings),
                                      // outside_interface_ids: draft fields
                                      // nothing set (ADR 0062 point 8)
  Mode mode = 3;                      // PBA, DETERMINISTIC
  Filtering filtering = 5;            // ENDPOINT_INDEPENDENT, ADDRESS_DEPENDENT;
                                      // FILTERING_ADDRESS_PORT_DEPENDENT reserved
  uint32 block_size = 6;
  uint32 max_blocks_per_subscriber = 7;
  uint32 max_sessions_per_subscriber = 8;
  uint32 port_range_start = 9;
  uint32 port_range_end = 10;
  uint32 port_reuse_timeout_seconds = 11;
  Timeouts timeouts = 12;
  repeated string outside_prefixes = 17;
  // v0.10 (ADR 0062 points 3, 7, 9, 11).
  string outside_network_instance = 19;
  message InsidePrefix { string prefix = 1; string network_instance = 2; }
  repeated InsidePrefix inside_prefixes_v2 = 20;
  uint32 nat_instance_id = 21;        // the tree's id, the IPFIX natInstanceID
  uint32 max_sessions = 22;
  uint32 session_rate_limit = 23;     // per subscriber per second; 0 none
  fixed64 port_key = 24;              // the keyed port choice's secret
  Deterministic deterministic = 25;   // issue 3 reads it
}
message NatMapping {
  string id = 1;                      // the session id (pipeline) or the
                                      // static mapping's key (issue 4)
  string pool_id = 2;
  string inside_ip = 3;
  reserved 4, 5, 6, 7;                // inside_vrf_id, outside_ip,
                                      // port_start, port_end
  string session_id = 8;              // observability only
  string ac_id = 9;                   // the placement key
  string network_instance = 10;
  repeated NatBlock blocks = 11;      // one or more (CGN-10)
}
message NatBlock { string outside_ip = 1; uint32 port_start = 2; uint32 port_end = 3; }
message NatBypass {
  string id = 1;                      // the pool's id
  reserved 2, 3;                      // prefix, vrf_id
  string pool_id = 4;
  message Destination { string prefix = 1; uint32 port_start = 2; uint32 port_end = 3; }
  repeated Destination destinations = 5;
}
```

`session.proto`: the ServiceBundle's `nat_pool_id` (9) and `nat_block`
(10) are reserved with their names and `NatBlock` moves to nat.proto
(the pipeline's entity carries nothing about NAT). `reports.proto`:
`SessionCounters` gains `NatCounters nat = 12` (active_sessions,
ports_in_use, in2out_packets, out2in_packets, port_exhaustion_drops,
session_limit_drops; absent for a session without a mapping),
`SessionEvent.Type` gains `TYPE_NAT_PORTS_EXHAUSTED = 3` (detail: the
pool id), and `StatusReport` gains `repeated NatPoolStatus nat_pools =
8` (pool_id, sessions, max_sessions and the per-pool counters of the
tree above, the full set on every report). `capability.proto`:
`nat_modes` is answered from the cgnat plugin's capability query
(CP_CENTRIC when the plugin and bng_qos are loaded, nothing
otherwise) and `max_nat_mappings` from its sizing; the enum keeps
UP_CENTRIC unbuilt. `make proto-breaking` reports the deletions; ADR
0062 point 8 decided them (draft fields nothing set, nothing on any
wire). The units on the wire are addresses, prefixes, ports and
seconds, no VPP word (rule 9).

The resolved mapping is the same on every member (rule 10): nothing in
a `NatMapping` or a `NatPool` depends on the UP.

### The capability gate and the driver

The driver (`internal/dataplane/vpp/nat.go`):

- `applyNatPool`: the inside instances' and the outside instance's
  tables resolved by name through the VRF registry ("" and the default
  instance to table 0; an instance not yet programmed refused, the
  agent's retry converging it), the outside prefixes as given, the
  behaviours, the limits, the timeouts and the key copied, and one
  `cgnat_pool_upsert`. The mirror holds the pool as sent, so a
  re-assert compares equal and sends nothing (CGN-99). A pool on a
  dataplane whose cgnat does not answer the capability is refused by
  name ("a nat pool on a dataplane without cgnat"), the last line
  behind the gate. The driver enables `cgnat-in2out` on an attachment
  circuit's sub-interface while a mapping names the circuit and
  disables it when the last one leaves (`syncNatCircuit`, one
  idempotent call per change), so a subscriber in no pool never enters
  the node (as built, 2026-11-22; the first design enabled every
  circuit while a pool was programmed and let the node's bitmap test
  decide, which the measurement priced at 43 clocks against the 5 of
  the budget row).
- `applyNatMapping`: the instance to its table, the circuit by `ac_id`
  to its port's `sw_if_index` (the owner's NUMA set, node-local,
  dropped if the circuit is not programmed: refused by name, retried),
  and one `cgnat_mapping_upsert` keyed by (table, inside address) with
  the pool, the blocks and the port's index; the mirror compares the
  whole shape, so an unchanged re-assert sends nothing and a block
  change is the one upsert the plugin applies as the mapping's new
  shape on its owner (CGN-99). The mirror also indexes mappings by
  `session_id`, which the stats report and the exhaustion event read
  (below).
- `deleteNatMapping`, `deleteNatPool`: one delete each; of what is
  absent, nothing.
- `applyNatBypass`: held in the mirror until issue 3, which programs
  it (the third section, "The destination bypass").
- Adoption (adopt.go): the pool and mapping dumps rebuild the mirror
  on reattach as the session dumps do; a mapping the dump holds that
  no entity names is deleted at the sweep.
- The stats report: `collectStats` asks `cgnat_mapping_counters` for a
  session with a mapping and fills `SessionCounters.nat`; the status
  report carries `cgnat_pool_dump`'s counters as `NatPoolStatus`.
- The exhaustion event: the plugin's `cgnat_ports_exhausted_event`
  (a binapi event the agent subscribes to, as the SRG and port events
  are) carries (table, inside address); the driver resolves it to the
  mapping's `session_id` through the mirror and raises
  `TYPE_NAT_PORTS_EXHAUSTED`; one it cannot resolve is dropped and
  counted (rule 5's drop rule).

`Capabilities.nat_modes` is CP_CENTRIC only when `cgnat_capabilities_
get` answers `cp_centric` true, which the plugin does only with
bng_qos resolved (the owner rule); `max_nat_mappings` is its
`max_mappings`.

### cgnat (osvbng-vpp)

One plugin, `cgnat_plugin.so`, written fresh to plugins/CLAUDE.md;
nothing of osvbng_cgnat is ported. Its position: `cgnat-in2out`, a
feature on `ip4-unicast` constrained after `bng-ipoe-input` and
`bng-pppoe-input` (the session plugins' filters run first, so the
packet is a session's) and before `ip4-flow-classify`'s successors;
`cgnat-out2in`, the node behind the `cgnat-outside` DPO installed on
the pool's outside prefixes in the outside table. Both leave through
`vnet_feature_next` and the inside table's lookup, never a direct
next to ip4-lookup (v0 defect 7). The owner rule is bng_qos's
(`fn.owner`), resolved at init by `vlib_get_plugin_symbol`; without
bng_qos the capability answers `cp_centric` false and every upsert is
refused with FEATURE_DISABLED.

WORKER AFFINITY (the header's statement): every mapping and every
translation session lives on one worker, the owner bng_qos chose at
the mapping's add from the access port's NUMA set, seeded by
`bng_qos_owner_seed(fib_index, inside_address)` (a new inline in
bng_qos.h that bng_ipoe and bng_pppoe adopt in issue 2 so the QoS
owner and the NAT owner coincide). A packet on its owner takes no
hop; one off it is enqueued once to the owner's copy of the same node
through that node's frame queue; nothing waits for another worker;
no worker takes a lock or a barrier.

The state, every piece with its one writer:

- `cgnat_main.pools`: a pool of `cgnat_pool_t`, main thread under the
  barrier (a pool appearing, changing or leaving is the one-shot
  change the barrier is for): the tables (inside fib indices as a
  bitmap, the outside fib index), the port range, the block size and
  its reciprocal (`mul = ceil(2^32 / block_size)`, so the block of a
  port is `((port - start) * mul) >> 32`, exact for the 16-bit range,
  one multiply where nat44-ed divides), the limits, the timeouts in
  the plugin's clock, the filtering, the key, the per-worker session
  capacity (`max_sessions / n_workers`, the remainder to the first),
  the outside prefixes with their DPO ids, and per outside prefix the
  block owner table (below).
- The in2out owner table: a `clib_bihash_8_8_t` keyed (fib index <<
  32 | inside address) whose value packs the owner thread and the
  mapping's index in that thread's pool. Written by the owner alone
  when the interrupt delivers its mapping (bihash writers lock a
  bucket, never a reader; two owners never write one key), read
  lock-free by every worker. A reader racing a stale or absent entry
  drops the packet as unmapped, which is the correct answer for a
  block whose mapping is not yet installed (ADR 0062 point 5).
- The block owner table: per outside prefix a vector of `u16` indexed
  by (address offset within the prefix, block index): two bytes per
  block, 0xffff for no mapping, written by the owner with one aligned
  store at install and cleared at the sweep's end, read with one L1
  load by out2in. 64 KB for a /24 at 512-port blocks.
- Per worker (`cgnat_per_thread_data_t`, sized at main loop entry):
  the mapping pool (fixed at enable from `max_mappings` divided), the
  session pool per pool (fixed at pool enable from its capacity, never
  `pool_get` past it: exhaustion is a counted refusal), the EIM table
  (`bihash_16_8` keyed fib, protocol, inside address, inside port,
  value the EIM entry index), the in2out session table (`bihash_16_8`
  keyed fib, protocol, inside address and port, remote address and
  port), the out2in session table (`bihash_16_8` keyed outside address
  and port, protocol, remote address and port), the reverse EIM table
  (`bihash_8_8` keyed outside address, port, protocol, for an inbound
  packet with no session under EIF), the per-protocol LRU lists (UDP,
  TCP established, TCP transitory, ICMP; `clib_dlist`), the mapping
  interrupt queue (an SPSC ring the main thread writes and this
  worker drains) and the per-thread counters. Nothing in it is read by
  another worker.
- A mapping (`cgnat_mapping_t`, the owner's): the fib index, the
  inside address, the pool, the blocks (outside address, port start,
  up to `max_blocks_per_subscriber` of them), the in-use bitmap per
  block (one bit per port), the rest ring per block (`u32 rest_until`
  per port in the plugin's seconds), the session count, the rate
  bucket, the last ICMP and event times, the head of its session list
  (`clib_dlist`), and its counters.
- A session (`cgnat_session_t`, two cache lines, the owner's): the two
  flow keys, the EIM entry, the mapping, the protocol, the TCP state
  and flags seen, `last_heard`, the LRU link, the mapping-list link,
  the counters.

The mapping lifecycle without a barrier (CGN-93): `cgnat_mapping_
upsert` on the main thread chooses the owner (or keeps the existing
owner of a mapping that exists: a block change never moves a
mapping), writes a command (add with the shape, or delete) into the
owner's ring and sets the interrupt on `cgnat-mapping-apply`, a
per-worker `VLIB_NODE_TYPE_INPUT` node in interrupt state, re-armed
after a capped batch (plugins/CLAUDE.md's coalescing rule). The owner
installs the mapping in its pool, writes the two owner tables, starts
the rest ring only when the upsert carries `rest_ports` (every port at
`now + port_reuse_timeout`, the first-choice exception below; a fresh
block is free at once, since no flow of a previous holder can be in
flight; the driver sets the flag on a re-assert after a dataplane
restart, as built 2026-11-22), and for an existing mapping applies the new
blocks in place: a block that stays keeps its bitmap and sessions, a
block that leaves has its sessions ended by the sweep and its owner
entries cleared, a block that joins is installed (one handler, no gap:
rule 12). A delete clears the owner tables first (so no new packet
arrives), then sweeps the mapping's session list (bounded by
`max_sessions_per_subscriber`, in slices of 256 per interrupt visit
with the interrupt re-armed), then frees the mapping. The main thread
answers the API as soon as the command is queued; the dump reads the
mapping back from the owner's pool through a per-worker RPC-free
snapshot (the main thread reads the owner's pool entry under no lock
for the dump's display fields, which the owner writes once at
install).

The data path on the owner, in2out (`cgnat-in2out`, Context B, the
dual loop with the next packet's buffer, the owner table bucket and
the session bucket prefetched):

1. the inside table from `sw_if_index[VLIB_TX]` (set by the session
   plugin's input node, ip4-lookup's own convention), else the
   interface's; not in the pool bitmap: `vnet_feature_next`, uncounted
   (the NAT-less row).
2. the owner table by (fib, source): a miss is a NAT-less subscriber
   in a NAT instance, passed and counted; a hit off this thread is
   collected for the handoff (the owner's second pass skips this
   step: the mapping index rides `vnet_buffer2 (b)->cgnat` across the
   frame queue).
3. the in2out session table by the 6-tuple: a hit refreshes
   `last_heard` (outbound refresh, CGN-45), advances the TCP state,
   rewrites source address and port with the incremental checksum
   update (rfc1624) of the IP and the TCP or UDP header, counts and
   leaves by `vnet_feature_next` with the TX table unchanged (the
   inside table's lookup finds the core).
4. a miss is the slow path on the same thread: a portless protocol is
   dropped and counted (its ICMP 3,2 reply is issue 2's); the
   session limit and the rate bucket checked (CGN-31, CGN-32: a drop
   counted per mapping, no eviction, CGN-38); the EIM table by (fib,
   protocol, inside address, inside port): a hit reuses the outside
   port (CGN-41), a miss picks one (the keyed choice below) or drops
   with the exhaustion counter, one ICMP code 1 per mapping per
   second (`icmp4_error_set_vector`, next `ip4-icmp-error`) and the
   exhaustion event once per episode; the lazy expiry (one look at
   the protocol's LRU head: expired, freed, its port released); the
   session created in both tables with the EIM entry's count up, the
   TCP state from the segment (a SYN opens TRANS_OUT, a non-SYN
   outbound segment opens ESTABLISHED: the mid-stream pickup of
   rfc7857 2 with rfc6146 3.5.2.2's shape, which a switchover and a
   resize need), then step 3.

out2in (`cgnat-out2in`, behind the DPO, Context B):

1. the block from the destination port by the reciprocal; a port
   outside the range, or an address in the excluded list, drops and
   counts (nothing is mapped there).
2. the block owner table: 0xffff drops as unmapped; another thread is
   the handoff (the block index rides the buffer); this thread
   continues.
3. the out2in session table by (outside address and port, protocol,
   remote address and port): a hit rewrites the destination to the
   inside address and port, refreshes nothing (CGN-45: inbound refresh
   off), advances the TCP state, sets `sw_if_index[VLIB_TX]` to the
   inside table and leaves to `ip4-lookup` through the DPO's next.
4. a miss: the reverse EIM table by (outside address and port,
   protocol): no entry drops as unmapped (a TCP SYN's 3,3 after six
   seconds is issue 2's, CGN-55); an entry under ENDPOINT_INDEPENDENT
   filtering creates the session on this owner (rfc4787 5's EIF, the
   EIM entry's count up, lazy expiry first, the session limit checked)
   and continues at 3; under ADDRESS_DEPENDENT the remote address must
   match a live session of the EIM entry (the entry keeps its remote
   addresses as a small list), else the drop counted as filtered.

The keyed port choice (ADR 0062 point 7): the slot within a block is
`clib_xxhash (pool->port_key ^ ((u64) protocol << 32 | inside_port))
% block_size`; the first block's slot is tried, then the linear probe
forward over the bitmap and the rest ring within the block, then the
next block from its own slot. A port is taken when its bit is clear
and either `now >= rest_until[port]` or the port is this flow's
first-choice slot (the REQ-8 b exception settled above). Both members
compute the same first choice from the same key, so an established
flow resumes on the new active with the same outside port; the flows
that break are those whose slot was taken by another flow on the new
member, which the lab measures as a bound. Parity is not preserved
(CGN-43). A port released by a TCP session that closed through the
state machine is reusable at once; a UDP or ICMP port, or a TCP port
freed by expiry, rests for `port_reuse_timeout` (CGN-35's exception
a).

The TCP state machine (rfc7857 2, Figure 1; rfc6146 3.5.2): CLOSED,
TRANS_OUT (outbound SYN), TRANS_IN (inbound SYN under EIF),
ESTABLISHED (the handshake seen, or a non-SYN segment that created
the session), FIN_OUT, FIN_IN, CLOSING (both FINs), with the
transitory timeout on every state but ESTABLISHED and the established
timeout there (CGN-56); a RST is translated and the session kept for
the transitory timeout (CGN-57); a RST does not refresh (CGN-45). A
UDP session takes the UDP timeout, an ICMP one the ICMP timeout.

Expiry is lazy (nat44-ed's rule, cited): on every session create the
owner looks at the oldest entry of the protocol's LRU list and frees
it if its timer has run out, else leaves it; no walker, no barrier,
constant work per create. The sweep node (`cgnat-sweep`, per worker,
interrupt) ends a withdrawn mapping's sessions and a pool's sessions
at a pool delete or resize.

`max-sessions` (point 11): the pool's capacity divided across the
workers at pool enable into the fixed per-worker session pools; the
upsert of a pool whose `max_sessions` changed is the one-shot barrier
that allocates the new pools and frees the old (the sessions with
them, the mappings and their blocks untouched), refused with
`VNET_API_ERROR_TABLE_TOO_BIG`-class detail "pool P: N sessions live
on worker W, max_sessions M gives it K" when any worker's live count
exceeds its new share, the count in the reply.

The API (`cgnat.api`, 1.0): `cgnat_capabilities_get` (api_version,
cp_centric, max_mappings, max_pools, filtering_eif, filtering_adf,
replace, counters), `cgnat_pool_upsert` (the shape above; an equal
upsert changes nothing), `cgnat_pool_del`, `cgnat_pool_dump` (the
configuration and the summed counters), `cgnat_mapping_upsert` (fib
index, inside address, pool index by id, the blocks, the access
port's sw_if_index for the owner set), `cgnat_mapping_del`,
`cgnat_mapping_dump` (filter by fib and address; the owner thread
shown as the UP's own display, never on the SCi), `cgnat_mapping_
counters` (the per-mapping counters summed), `cgnat_ports_exhausted_
event` with `want_cgnat_events`, `cgnat_destinations_set` (issue 3
reads it; accepted and stored now). Every add is an upsert, every
delete of what is absent succeeds (CGN-99). CLI: `show cgnat pools`,
`show cgnat mappings [fib] [address]`, `show cgnat sessions
[address]`. Docs: ARCHITECTURE, STATE, API, NODES, COUNTERS, PERF.

### The counters and the operational state

Per thread per mapping (the owner writes, the dump sums): active
sessions, ports in use, in2out and out2in packets and bytes,
exhaustion drops, session-limit drops, rate-limit drops. Per thread
per pool: translations per direction, sessions created and expired,
exhaustion drops, limit drops, rate drops, handoffs and congestion
drops, no-mapping drops, filtered drops, portless drops. The node
error counters carry the per-path outcomes as every node here does.

The CP's state: the subscribers tree's `nat` block from the forwarding
member's last stats report (QOS-43's shape: by session id, never a
handle), the pool's `state` from the tree, the allocator (blocks,
subscribers, usage) and each UP's last status report. `show nat pools`
and `show nat mappings` on the CLI read the same.

### The measurement (ADR 0060 point 10's method)

`vpp/perf/cgnat-baseline.sh`, ipoe-baseline.sh's shape: one IPoE
session on pg0 under a pool whose outside prefix is routed back to
pg1, the core side on pg1.

| Scenario | What it measures |
| --- | --- |
| forward | bng-ipoe-input without a pool: this run's baseline |
| in2out, out2in | the same session translated, 1 session on the owner, saturated and paced: the EIM and session lookups and the rewrite |
| in2out-1k, in2out-many, out2in-1k | the session tables at a thousand and a million (`SESSIONS_MANY`) sessions per worker (pg streams cycling the remote address and port); the ten-million row and the `perf stat` footprint wait for a host with the memory |
| first-packet, first-packet-warm | pg cycling the remote address and port so every packet is a flow's first: the create row cold (the tables never touched) and warm (the next `SESSIONS_FIRST` flows with the first held, the steady state at that many sessions per worker) |
| in2out-handoff, out2in-handoff | `WORKERS=N`, the streams on every worker, the owner on worker 1: (N-1)/N handed off; per thread |
| churn | in2out with 1000 mapping upserts and deletes per second from the API during the run: the interrupt delivery priced against v0's barrier |
| rtt | one subscriber at one packet per second over sixty seconds on the multi-worker box, the per-packet RTT from pg's timestamps; a bimodal distribution fails |
| pool-flap | the pool deleted and re-added under in2out: the one-shot barrier priced |
| forward-natless | a NAT-less session in an instance with no pool on a build with cgnat loaded, against the build before it |

Release build, saturated vectors, `MEASURE_SECONDS=5`, on hw-x520 and
hw-mlx5 (ADR 0053); the first build ran three times on each host
during the work and once after the last change, and the last run is
the table in "As built".

The budget (research/cgnat.md option 14, ADR 0062 point 6):

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| in2out on the owner, session hit, over the untranslated forward of the same run | at most 80 |
| out2in on the owner, session hit, over the same | at most 80 |
| the first packet of a flow (the create on the owner) | at most 400 as written; amended 2026-11-22 to the measured class, at most 1000 cold and at most 2100 with a million sessions held per worker (Brandon, "As built" below); restored 2026-11-25 to one figure, at most 1000 cold and with a million sessions held, by ADR 0064's tables (the fifth section; the hardware reading is the release cycle's) |
| the handoff per handed-off packet, either direction | at most 150, the bare metal host's row; the VM's figure is noted beside it |
| a NAT-less subscriber on a build with cgnat loaded, over the build before it | at most 5, met by enabling the feature only on circuits with a mapping (the node's own pass costs 43) |
| the lazy expiry per create | inside the create row |
| the lookup's footprint at 10 million sessions per worker | stated, not a clock budget |
| one subscriber at 1 pps over a minute | no bimodal RTT, no periodic stall |

The ICMP rows are issue 2's. Measured rows: see "As built" below, written
when the plugin PR's numbers are in.

### The lab

tests/36-cgnat-ipoe (v0 08, 12 and 34's intent, never their text):
tests/32's topology, sixteen IPoE subscribers authenticated by RADIUS
on the three S-VLANs behind a bridge that reaches both members of one
resilience group, the CP tree with the pool `cgn-1` (outside
100.64.0.0/29 less one excluded address, block size 256, four
blocks per subscriber at most, 2000 sessions per subscriber, 100000
sessions, port range 1024 to 65535, EIF, the timeouts' defaults, the
resilience group's policies), the pool `cgn-small` (one outside
address, block size 16, one block, for the exhaustion case) and the
profiles `nat` (cgn-1) and `nat-small`; FreeRADIUS giving DEV-1 to
DEV-12 `nat`, DEV-13 `nat-small`, DEV-14 Veesix-Nat-Pool `cgn-1` over
the open profile, the rest open. bngblaster's NAT streams (`"nat":
true`, UDP and raw TCP, bidirectional) at low rate per session, the
downstream flow learning the translated source. The FRR core routes
100.64.0.0/29 to the active member through the group's advertisement.
Cases, each named for what it proves:

- Configuration With A Nat Pool Commits Over gNMI (the verifier: a
  block size that does not divide, DETERMINISTIC, an outside prefix in
  two pools refused by name).
- Both Members Converge And The Pool Reaches Both.
- Sixteen Subscribers Come Online Translated (the streams verified
  both ways, the resolved source inside the block of the subscriber's
  mapping, read from the CP's subscribers tree).
- Both Members Hold The Same Mapping (the dump on up1 and up2, the
  owner each member's own).
- The Mapping And Its Counters Are In The Subscriber State.
- A Flap Under Traffic Leaves Exactly One Mapping.
- An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing
  (DEV-13's 16 ports, the capture on the access bridge, the counters).
- A Second Block Comes From The Same Address When The Pool Allows
  (DEV-1 opening more flows than one block, the mapping gaining a
  block on both members with the same outside address).
- A Pool CoA Moves A Session's Block (DEV-14 to `cgn-small`'s pool and
  back, both logged, the streams resuming).
- A Switchover To up2 Keeps The Translated Source With Bounded Loss
  (the resolved source before and after, the loss over the switchover
  bounded).
- A Switchover Back To up1 Keeps It.
- A CP Restart Leaves One Mapping Per Subscriber And No Orphan.
- A Dataplane Restart Leaves One Mapping Per Subscriber, The Ports
  Resting Except For Their Own Flows (the streams resume; a new flow
  on a fresh inside port probes).
- A Max-Sessions Shrink Below Live Is Refused And A Raise Is
  Acknowledged With The Flows Resuming.
- No Barrier Was Taken For A Mapping (the plugin's barrier counter, or
  `show cgnat pools`' barrier count, unchanged across the churn cases).

tests/03, 10, 11, 18, 21, 32 green on the same images.

### Resilience contract (rule 10)

The NatPool and NatBypass entities reach every UP whose tree names an
instance the pool names; a session's NatMapping reaches every member
placement names, the backup installing it with its owner tables
exactly as the active and holding no translation session; a
switchover changes who forwards and which member advertises the
pool's outside prefixes (the group's policies, as ipam's pools) and
nothing of what either holds; translation sessions are re-created by
traffic with the same outside port (the keyed choice); a CoA changes
what both hold through one upsert per member; CP failover restores
the blocks from the journal's mapping records and the pools and keys
from the tree and the pool records while the UP keeps translating; a
dataplane restart re-asserts every mapping from the agent's mirror
with the rest ring started at the restart time and the first-choice
exception. tests/36 switches both ways with the streams running.

### No-lock-in answers (rule 9)

A second access protocol: the pool is resolved by the core's services
stage and the mapping emitted by install beside whatever entity the
frontend builds; PPPoE (issue 2) touches no core file. A second
transport: the mapping is keyed by instance and address; the feature
sits on the inside interface's arc whatever encapsulation the circuit
arrived in. A non-VPP UP: the contract carries the behaviours and the
blocks in the RFCs' vocabulary; the owner, the tables and the DPO are
this driver's. Hardcoded policy: none; the only fixed numbers are the
RFCs' floors and defaults, the one-per-second ICMP and event bound
Brandon fixed, and the 256-per-visit sweep slice (a mechanism bound).

### Ledger mapping (CGN rows, research/cgnat.md)

| Row | Where | Test |
| --- | --- | --- |
| CGN-1, CGN-2, CGN-3 | the pools in the committed tree projected to the UPs whose instances they name, added and removed with the tree | TestPoolReconcilerProjectsToInstanceUPs; tests/36 "Both Members Converge And The Pool Reaches Both" |
| CGN-7 | the mapping record with the session id, the circuit, the MAC through the session context, the allocation time per block | TestAllocatorJournalsTheMapping; tests/36 "The Mapping And Its Counters Are In The Subscriber State" |
| CGN-8, CGN-9, CGN-19 | the allocator in Commit before install, the mapping beside the session entity | TestCommitEmitsNatMapping; tests/36 "Sixteen Subscribers Come Online Translated" |
| CGN-10, CGN-15, CGN-21 | `Extend` from the same address on the exhaustion event; the UP's event once per episode | TestAllocatorSecondBlockSameAddress, TestPortsExhaustedEventExtendsTheMapping; tests/36 "A Second Block Comes From The Same Address When The Pool Allows" |
| CGN-11, CGN-14 | the outside prefixes contiguous or not with the excluded list, the usage in state | TestPoolVerifier, TestAllocatorPaired; tests/36 "Configuration With A Nat Pool Commits Over gNMI" |
| CGN-12 | the allocation and release log lines (the IPFIX records are issue 4's) | TestAllocatorJournalsTheMapping |
| CGN-16, CGN-17, CGN-18 | the pool's resilience-group and policies into the group's SrgPrefix list beside ipam's | TestGroupPrefixesIncludeNatPools (access); tests/36 "A Switchover To up2 Keeps The Translated Source With Bounded Loss" |
| CGN-23 | the record's allocation time from the CP's clock (the 64-bit NTP rendering is issue 4's) | TestAllocatorJournalsTheMapping |
| CGN-24, CGN-101 | the mapping to every member, the backup's tables, the switchover with streams | tests/36 the two switchover cases |
| CGN-25 | in2out creating on a miss from the block, out2in dropping on a miss (EIF creating under an open mapping) | tests/36 "Sixteen Subscribers Come Online Translated" (both directions) |
| CGN-27 | `narrow` releasing the block when the IPv4 arm leaves | TestNarrowReleasesTheMapping |
| CGN-28 | the UDP, TCP and ICMP behaviours of the rows below | tests/36 (UDP and raw TCP streams) |
| CGN-29 | paired pooling: every block of a subscriber from one address, no `address-pooling` leaf | TestAllocatorPaired |
| CGN-30 | outside prefixes as a list, contiguous or not | TestPoolVerifier |
| CGN-31, CGN-32 | `max-sessions-per-subscriber` mandatory and `session-rate-limit` on the owner, drops counted | tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing" (the session limit case beside it) |
| CGN-34, CGN-47 | `filtering` EIF default, ADF offered, APDF absent | TestPoolVerifier; tests/36 (EIF: the downstream flow admitted to the open mapping) |
| CGN-35 | the rest ring with the TCP exception and the first-choice exception after a state loss | tests/36 "A Dataplane Restart Leaves One Mapping Per Subscriber, The Ports Resting Except For Their Own Flows" |
| CGN-37 | the tree over gNMI and NETCONF | tests/36 "Configuration With A Nat Pool Commits Over gNMI" |
| CGN-38 | the exhaustion drop, the code 1 reply once a second, no eviction, the event | tests/36 "An Exhausted Block Drops, Answers ICMP Code 1 And Evicts Nothing" |
| CGN-40, CGN-67 | the keyed port choice with the per-pool secret | TestPoolKeyGeneratedOnceAndJournaled; tests/36 the switchover cases (the same port on the new member) |
| CGN-41 | the EIM table per protocol | tests/36 "Sixteen Subscribers Come Online Translated" (one outside port per inside port across destinations) |
| CGN-42 | one session per outside port, no overloading; the system range n/a inside a block at or above 1024 | the bitmap allocator (tests/36 exhaustion case: the 17th flow refused) |
| CGN-43 | parity not preserved, recorded | this document |
| CGN-44, CGN-56, CGN-59 | the timeouts' floors as the schema's ranges | TestPoolVerifier (a value below a floor refused by the type) |
| CGN-45 | outbound refresh, inbound none, RST none | the TCP machine and the out2in path (tests/36 streams) |
| CGN-50 | no behaviour changes with load; the only load-dependent outcome a counted refusal | tests/36 exhaustion case |
| CGN-54, CGN-55, CGN-57 | the rfc7857 machine with the mid-stream pickup; the SYN rule's reply is issue 2's | tests/36 the raw TCP streams across the switchover |
| CGN-89, CGN-90, CGN-91 | the per-pool and per-mapping counters, the pool's usage in state, the mapping dump by address | TestNatBlockFollowsTheLastReport, TestPoolStateFollowsTheStatus; tests/36 "The Mapping And Its Counters Are In The Subscriber State" |
| CGN-92, CGN-96 | per-worker pools and tables, the owner's writes, no lock, no shared pool_get | the plugin's shape; the churn and handoff scenarios |
| CGN-93 | the interrupt delivery, the lazy expiry, the barrier for a pool change only | tests/36 "No Barrier Was Taken For A Mapping"; the churn scenario |
| CGN-94 | the 1 pps RTT scenario on the hardware hosts (the ICMP rows are issue 2's) | the rtt scenario |
| CGN-97 | the block owner table on out2in, the owner table on in2out, the handoff fraction measured | the handoff scenarios |
| CGN-98 | the budget rows above | the measured table |
| CGN-99 | three upserts and deletes idempotent, the driver's mirror compare | TestApplyNatMappingIsOneUpsert, TestApplyNatPoolIsOneUpsert; tests/36 "A Pool CoA Moves A Session's Block" |
| CGN-100 | the entities keyed by names and addresses, the port's index resolved at the driver's edge | TestApplyNatMappingResolvesTheCircuit (no handle on the entity) |
| CGN-102 | the allocator's rebuild, the mirror's re-assert, the dump adoption | TestAllocatorRebuildsFromJournal; tests/36 the CP restart and dataplane restart cases |
| the capability gate (ADR 0062 point 8, ADR 0032 point 5) | `refuseNat` in Authenticate, `nat-pool-refused` | TestNatProfileIsGatedOnEveryMembersMode |
| the AAA layer (ADR 0062 point 10, ADR 0045 point 8 amended) | Veesix-Nat-Pool in the Accept and the CoA, `Change.NatPool` | TestReadAcceptNatPool, TestCoAAttributeTable (the pool cases), TestChangePoolMovesBlock; tests/36 "A Pool CoA Moves A Session's Block" |
| `max-sessions` (ADR 0062 point 11) | the class, the per-worker pools, the refusal below live | TestClassifyMaxSessionsEntityDisruptive; tests/36 "A Max-Sessions Shrink Below Live Is Refused And A Raise Is Acknowledged With The Flows Resuming" |

Deferred with their reasons (ADR 0062 point 17): CGN-4, CGN-5, CGN-26
(static port forwarding), CGN-6, CGN-13, CGN-20, CGN-22 (UP-centric),
CGN-36 (PCP), CGN-46 (no dynamic external interface), CGN-49 (no
ALG). The rows of issues 2 to 4 are mapped by their sections.

### As built (2026-11-22)

The plugin is osvbng-vpp PR #37 (`plugins/cgnat`, API 1.0), measured on
both hardware hosts with `PERF_SCENARIO=cgnat-baseline.sh make
vpp-perf`, `WORKERS=4 WORKER_CORES=1-4 MEASURE_SECONDS=5
SESSIONS_MANY=1000000 SESSIONS_FIRST=1000000`, release build, VPP
26.06, one run per host after the last change (the full table with
the dev box's column and the reading of every row:
osvbng-vpp `plugins/cgnat/docs/PERF.md`).

| Path | Budget | hw-x520 | hw-mlx5 |
| --- | --- | --- | --- |
| forward, no pool programmed (the baseline of the run) | - | 44.0 | 46.5 |
| in2out on the owner, session hit, over the forward | at most 80 | 87.3, plus 43 | 95.3, plus 49 |
| out2in on the owner, session hit (the whole node) | at most 80 | 69.6 | 73.2 |
| in2out at a thousand flows / a million flows on the owner | - | 89.5 / 190 | 94.4 / 207 |
| the create, cold tables | at most 1000 (amended) | 897 | 956 |
| the create with a million sessions held on the worker | at most 2100 (amended) | 1870 | 2040 |
| the handoff per handed-off packet, in2out / out2in | at most 150 | 122 / 109 | 201 / 280 (noted) |
| a NAT-less subscriber | at most 5 | 0 (not enabled) | 0 (not enabled) |
| churn: 1000 mappings up and down five times under in2out | no barrier | 20 ms, barriers unchanged | 27 ms, barriers unchanged |
| pool-flap: the pool deleted and re-added three times under in2out | one barrier per change | 11 barriers over the run, in2out unchanged | the same |
| rtt at 1 pps over a minute, in-dataplane microseconds | one mode | min 2, median 3, p90 24, max 57 | min 9, median 16, p90 35, max 146 |
| memory, the main heap populated after the million-flow rows | stated | 2.0 GB, 3.2 GB after the create rows | 2.0 GB, 2.2 GB |

Three rows did not meet the budget as first written, and Brandon
decided each on 2026-11-21:

- The create. The budget of 400 was a hit-path reading; the create is
  the EIM lookup, two bihash adds, the expiry's look at the oldest
  session and the session line's writes, and at a million sessions
  every one of them misses the cache. The row is amended to the
  measured class (at most 1000 cold, at most 2100 at a million
  sessions per worker) and the lever, a per-worker open-addressing
  session table in place of the two bihash tables (one writer, no
  bucket lock, one line per entry), is vbng #461. The budget table
  above carries the amendment.
- The handoff. The bare metal host is inside the 150 in both
  directions; the VM is above it because three senders saturate one
  owner whose frame queue is full most of the run (congestion drops
  in the hundreds of millions) and its cross-core line transfers cost
  more than bare metal's. x520 is the row; the mlx5 figure is noted
  beside it, not a failure.
- The NAT-less subscriber. A separate feature node cannot pass a
  packet for 5 clocks (the dispatch, the two loads and
  `vnet_feature_next` are its floor, measured at 43 to 45). The
  feature is therefore enabled per circuit
  (`cgnat_interface_enable_disable`, idempotent) and the driver
  enables only the circuits that carry a mapping, so a subscriber in
  no pool never enters the node. The paragraph under "The capability
  gate and the driver" was rewritten to this.

Other readings settled while building, each marked "as built" where
the design text was changed:

- The rest ring on install. The first build rested every port of a
  mapping at install, which made 27 percent of a fresh subscriber's
  first flows fail for `port-reuse-timeout`. Brandon's reading of
  rfc6888 REQ-8 b: a fresh block is free at once, since no flow of a
  previous holder can be in flight; the rest applies after a state
  loss. `cgnat_mapping_upsert` carries `rest_ports`, the driver sets
  it on a re-assert after a dataplane restart and copies the previous
  value on a re-assert of a mapping VPP still holds. Known gap: the
  driver knows a mapping was programmed before from its own memory
  (`natEverProgrammed`), so a restart of the agent and VPP together
  re-asserts with the flag clear and the ports do not rest; the
  journal's mapping record is the durable source and the next issue
  on the plugin should read it. tests/36's dataplane restart case
  restarts VPP alone.
- Two pools over the same inside prefix are allowed (the verifier's
  refusal removed): the pool a session translates in is named by its
  profile or the Accept, never found by the inside address, and
  tests/36 proves the second pool and the CoA with `cgn-small` over
  the same access prefix as `cgn-1` (decided for good in the third
  section's reading 1).
- The in2out node's drops are counted once, by error-drop; the node's
  own counters count what it passed, translated or handed off (the
  first build counted both, which doubled every drop row).
- Ports are wire order everywhere in the plugin's tables and the
  mapping's blocks; the first build keyed the outside port in host
  order and every inbound packet missed (found by the rig's out2in
  row, fixed before the hardware runs).
- The ten-million-session row and the `perf stat` footprint were not
  run: a million sessions per worker already populates 2 GB of the
  main heap and neither host has the memory for ten million on four
  workers. The million row stands in, and the footprint is the heap
  figure above.
- The churn and show CLIs and every mapping API handler are marked
  mp safe (`.is_mp_safe`, `vl_api_set_msg_thread_safe`): a CLI or
  API handler runs under the worker barrier otherwise, which would
  have put a barrier under every mapping call without the plugin
  counting it. The barrier counter (`barriers taken by cgnat`) is
  what tests/36 "No Barrier Was Taken For A Mapping" reads.
- A packet to this node itself is never translated. The first build
  translated every packet of a mapped source, the subscriber's DHCP
  RENEW and RELEASE to the gateway with them, so the release arrived
  from the outside address and never reached the CP (tests/36's flap
  case). `cgnat-in2out` now asks, for a flow its tables miss, whether
  the inside table delivers the destination here (a receive route: the
  gateway, the DHCP server address, a loopback), or it is the all-ones
  broadcast or multicast, and passes the packet untranslated and
  counted; the hit path is unchanged and a flow to this node never
  gets a session. The flap case asserts that no translation session of
  the released subscriber names the DHCP server port.
- A CoA that moves a session to another pool is one NatMapping upsert
  from the CP, as designed, and on the UP the driver's delete and add:
  the plugin refuses a pool change in place (a mapping's blocks and
  sessions belong to one pool) rather than guess, so the driver treats
  the pool as part of the mapping's identity, like the key. The new
  pool's block is free at once.
- `show cgnat mappings` prints the ports resting beside the ports in
  use (computed on the CLI path from the rest ring and the bitmap),
  which is how tests/36's dataplane restart case sees the rest; the
  API's `ports_in_use` counts held ports only.
- The plugin's `cgnat_pool_upsert` refuses a `max-sessions` below what
  a worker holds with TABLE_TOO_BIG and logs the worker and its counts
  in VPP's log; the driver names the refused value and the reason in
  the entity status, so the CP's log says what was refused.
- A pool reshape (the max-sessions resize, a changed range or prefix
  set) re-makes the prefixes' block owner tables and then writes every
  installed mapping's blocks into them again against the new shape, so
  the flows resume on their next packet as point 11 wants; a block the
  new shape does not hold stays unowned until the CP re-asserts the
  mapping. The first build left every block unowned after a raise.
- After a state loss a flow whose keyed first choice another flow of
  the same subscriber already holds probes onto resting ports and finds
  none until the rest runs out: REQ-8 b's exception is the first
  choice's alone, and the flow that held a probed port before the loss
  cannot be told from a new one. In tests/36's block of sixteen the
  udp and tcp streams' first choices coincide for some keys, so the
  dataplane restart case asks every other subscriber's flows to resume
  and documents why. A block sized for its subscriber (the 256 of the
  main pool) makes the collision rare and the wait the rest's.
- The mapping is programmed before its session, everywhere. The one
  Apply of install carries the NatMapping first and the session entity
  second, and the agent applies every batch, sync batch and mirror
  restore in rank order: configuration, then a session's supporting
  entities (the NatMapping), then the session entities, the sender's
  order kept within a rank; deletions keep the sender's order (the
  session first). The first build applied the session first, and a
  NAT subscriber's first packets left untranslated with its private
  address (TR-459.2 4.1.1 step 3), which bngblaster recorded as the
  flow's source; after a dataplane restart the mirror's type-name
  order did the same for every session until the second pass.

## PPPoE, the one-seed owner, ICMP, hairpinning, fragments and the portless refusal (issue #456; ADR 0062 points 4, 5, 6, 16)

### The problem

After issue 1 a PPPoE subscriber is not translated (the feature is
enabled on IPoE circuits alone and the session plugins seed the QoS
owner from the session index, so a NAT subscriber's upstream may take
two hops), an ICMP error about a translated flow is dropped in both
directions (a traceroute has no first hop, PMTUD black-holes), a
packet from one subscriber to another's translated address is dropped,
a fragment has no ports to key on, and a protocol without ports is
dropped with no answer. v0 wrote the inner port into the wrong field,
classified errors from clobbered reassembly metadata, routed them to
the wrong worker, never hairpinned, and delivered fragments to the
wrong subscriber (research/cgnat.md defects 6 to 9); each is refused
here by construction and proven by a named test.

### Readings settled before the code (Brandon, 2026-11-22, through the question tool)

Six gaps the ADR left, each put with a recommendation and decided:

1. **The late IPv4 address moves the owner.** ADR 0062 point 5 seeds
   the QoS owner from (instance, IPv4 address) "when the session has
   one". A dual-stack session is often installed by its IPv6 arm
   first, so the address lands on a session change after the owner
   was chosen by the index seed. Decided: when a session gains its
   first IPv4 address (or the address changes) the session plugin
   recomputes the owner from the address seed and moves the session
   under the barrier; the policer's writer changes with the owner
   field, a scheduler that runs on the session's owner moves through
   bng_qos's `sched_move` exposed in its function table, one on a
   port tree stays on the tree's owner (ADR 0060 point 5). One hop
   always; the move is one shot per session, never on the packet
   path; a frame in flight to the old owner is re-checked there and
   handed on (the owner pass of every session node checks the owner
   again). An address that leaves (`narrow`) moves nothing.
2. **The unsolicited SYN is dropped silently** (rfc5382 REQ-4,
   CGN-55). The MUST (no answer inside six seconds) is met by never
   answering; the SHOULD (ICMP 3,3 after six seconds) would be a ring
   of dropped SYNs per worker that an attacker fills, so it joins ADR
   0062 point 17's deferral list with its reopening condition, an
   operator whose application needs the error for an unsolicited SYN.
   REQ-4 a allows the silent drop as policy.
3. **A packet whose TTL is 1 or less is passed untranslated**
   (rfc5508 7.2, rfc1812 as a router): one byte compare on the hit
   path, the field in the line already loaded; the next hop's rewrite
   discards it with a Time Exceeded that quotes the packet exactly as
   the subscriber sent it, delivered in the inside table, and no
   session is created for a traceroute probe. A translated packet
   never expires on this node, so the UP's own Time Exceeded never
   needs reverting.
4. **bng-pppoe-encap4 fragments a DF-clear packet over the MRU**
   (rfc1812 4.2.2.7; rfc4787 REQ-13 a) as bng-ipoe-encap4 does,
   through ip4-frag with the fragments looked up again in the
   session's table and encapsulated one by one; the counted drop with
   the MSS clamp as the mitigation was a PPPoE decision from before
   NAT and is replaced in this issue (a bng_pppoe minor).
5. **An origin record in the buffer reverts the errors the encap
   nodes generate.** An ICMP error the downstream encap node
   generates about a translated packet (Fragmentation Needed with DF
   set, Time Exceeded for a TTL of 1 arriving from the core) is built
   by ip4-icmp-error from the packet as it stands, with the inside
   address and port out2in wrote, which the remote cannot match to
   its socket (rfc5508 7.1.1). out2in writes the destination as the
   remote sent it (address and port) into the buffer's opaque2 tail
   and sets a buffer flag; the encap nodes, on their ICMP paths only,
   revert the destination and the checksums before ip4-icmp-error
   when the flag is set. The record and the flag live in bng_qos.h as
   a generic "what the sender addressed" record any translating peer
   may fill; there is no runtime dependency and the hit path pays two
   stores on out2in. The access MTU on the mapping (Fragmentation
   Needed only, a duplicated MTU) and an ip4-output feature on the
   core interfaces (nat44-ed's shape, every upstream packet paying
   the pass) were rejected.
6. **The IPv4 Identification of a DF-clear unfragmented datagram is
   rewritten** from the owner's own 16-bit sequence (rfc7857 10,
   rfc6864 5.3.1: a rewriter is a source of the datagrams it
   translates; the worker index in the high bits so two owners never
   share a sequence, the IP checksum updated incrementally), on that
   branch only; an atomic datagram keeps its ID (rfc6864 4.1: any
   value) and a fragment keeps the ID it arrived with, the partial
   SHOULD recorded with rfc6864's own reason (reassembly would be
   needed). out2in leaves the remote's ID alone.

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The one-seed owner: `bng_qos_owner_seed` in both session plugins at add and on the first IPv4 address, `sched_move` in bng_qos's function table, the owner shown in the dumps | osvbng-vpp `plugins/bng_qos`, `plugins/bng_ipoe`, `plugins/bng_pppoe` (API minors) | ADR 0062 point 5, ADR 0060 point 3 amended |
| cgnat on PPPoE circuits: the per-circuit enable on the circuit's sub-interface whatever the session plugin, the arc started by ip4-input on the decapsulated packet | osvbng-vpp `plugins/cgnat`, `internal/dataplane/vpp` (nat.go, no change: the enable is per circuit) | the exit |
| ICMP queries: the identifier as the port in both directions, the 60 s floor, hairpinned queries | osvbng-vpp `plugins/cgnat` | CGN-59 (the floor was issue 1's), CGN-64, CGN-66 |
| ICMP errors from outside and from inside on the owner, the inner header reverted, the outer address set, the checksums, no refresh, no mapping dropped and counted, hairpinned errors | osvbng-vpp `plugins/cgnat` (cgnat_icmp.h, the two nodes' error paths) | CGN-51, CGN-58, CGN-60 to CGN-64, CGN-66 |
| The errors the UP generates: the TTL pass in in2out, the origin record out2in writes and the encap nodes honour, PPPoE fragmenting DF-clear packets | osvbng-vpp `plugins/cgnat`, `plugins/bng_qos` (the record), `plugins/bng_ipoe`, `plugins/bng_pppoe` | CGN-52, CGN-66 |
| Hairpinning: the session flagged at create, the destination block's owner, out2in there with the external source | osvbng-vpp `plugins/cgnat` | CGN-48, CGN-64 |
| Fragments through VPP's shallow virtual reassembly, the ports from the first fragment, the per-worker table bounded | osvbng-vpp `plugins/cgnat`, the rendered startup.conf | CGN-53 |
| The portless refusal with ICMP 3,2, counted per pool and per mapping | osvbng-vpp `plugins/cgnat`, the contract's counters | ADR 0062 point 4 |
| The IPv4 ID of non-atomic datagrams | osvbng-vpp `plugins/cgnat` | CGN-68 |
| The measurement: the ICMP rows, hairpin and fragment rows, scenarios (3) and (6) on hw-x520 and hw-mlx5 | osvbng-vpp `perf/cgnat-baseline.sh` | CGN-94, CGN-98 |
| The lab: tests/37-cgnat-pppoe, tests/40-cgnat-icmp; tests/36, 07, 10, 33 green on the same images | `tests/` | the exit |

### The one-seed owner (ADR 0062 point 5; ADR 0060 point 3 amended)

bng_ipoe and bng_pppoe choose the owner at session add with
`fn.owner (encap_sw_if_index, seed)`, the seed
`bng_qos_owner_seed (fib_index, client_ip4)` when the add carries an
IPv4 address and the session index otherwise (the index seed stays for
a session without one, as before). cgnat chose the same seed from its
first commit, so the NAT mapping of the address lands on the same
worker from the same NUMA-local candidate set and the upstream takes
one hop at most: the session plugin's input node polices on the owner
and cgnat-in2out finds the mapping there. Downstream is unchanged:
out2in on the NAT owner, shaping on the tree's owner.

A session change that gives the session its first IPv4 address, or
another one, recomputes the owner from the address seed (reading 1).
The move is under the API barrier like every session change: the
policer index stays and its writer is whichever worker the session
names; a scheduler on no port tree moves through `fn.sched_move`
(bng_qos's existing move, exposed in the table and the scheduler
detached and re-inserted on the new owner's ring with its queued
packets), one on a port tree is already on the tree's owner and stays;
the session line's owner is rewritten last. A frame already queued to
the old owner is processed by its owner pass, which looks the session
up again and hands it on when the owner differs, so nothing is dropped
and nothing races. The session dumps show the owner; tests/37 reads
the policer's owner and the mapping's owner equal on both members.

The capability replies of bng_ipoe and bng_pppoe gain
`owner_by_address` (a minor each: 1.8 and 1.9) so a control plane can
tell which rule a member runs; bng_qos's table gains `sched_move`
(the shared header, no binapi change).

### cgnat on a PPPoE circuit (ADR 0062 point 13)

bng-pppoe-input is not an arc feature: it is the decapsulator, fed by
the punt dispatch, and it leaves the IPv4 payload to ip4-input at the
IP header with `sw_if_index[VLIB_TX]` the session's table and
`sw_if_index[VLIB_RX]` the circuit's sub-interface. ip4-input starts
the ip4-unicast arc on the RX interface, so cgnat-in2out enabled on
the circuit's sub-interface runs on every decapsulated packet of a
PPPoE session exactly as it runs behind bng-ipoe-input on an IPoE
circuit, with the table from the buffer. The driver's per-circuit
enable (issue 1's `syncNatCircuit`) names the circuit, not the
protocol, and needs no change; the feature's `runs_after` constraint
stays bng-ipoe-input alone (PPPoE has nothing on the arc to order
against).

The MSS clamp is inside each session plugin's input node, on the
peer's SYN before the packet leaves for the arc (ADR 0043 point 1), so
it runs before the translation by construction and not by a solver
tie (v0 defect 7); the downstream clamp is in the encap node after
out2in has translated. Every path of cgnat leaves through
`vnet_feature_next` (in2out) or the DPO's next (out2in), never a
direct next to ip4-lookup from the arc. tests/37 reads the arc back
(`show interface features` on the circuit) and proves a translated
SYN carries the clamped MSS on the core side.

### ICMP queries (rfc5508 3; rfc7857 11, 12)

An Echo Request or Reply is a flow whose port is the identifier in
both directions, as issue 1 built it (`cgnat_ports_of`): in2out maps
the identifier through the EIM entry of (table, ICMP, inside address,
identifier), external-host independent (REQ-1 a), and rewrites it
with the ICMP checksum; out2in finds the block from the identifier
and the session from (outside address, identifier, remote). The
session timer is the pool's `icmp` timeout with the 60 s floor
(REQ-2, the schema's minimum from issue 1). An inbound Echo Request
to an open identifier mapping is admitted under the pool's filtering
like a UDP datagram (rfc7857 12's clarification: the address mapping
beside the query mapping is the reverse EIM table). A hairpinned
query takes the hairpin path below (REQ-7).

The other ICMP types (rfc5508 7 REQ-10, CGN-66): Destination
Unreachable (3), Time Exceeded (11) and Parameter Problem (12) are
errors and take the error path; Echo is the query supported; Source
Quench (4) and Information Request and Reply (15, 16) are SHOULD NOT
and dropped; Redirect, Timestamp, Address Mask and Router
Advertisement and Solicitation are MAY and dropped. Every drop is
counted per pool as `icmp_unsupported_drops`. There is no
per-interface suppression policy (REQ-9's MAY): nothing asked for it.

### ICMP errors (rfc5508 4; rfc4787 REQ-12; rfc5382 REQ-9, REQ-10)

An error is an ICMP of type 3, 11 or 12 whose payload holds an IPv4
header and at least eight bytes past it, in one buffer (an error is at
most 576 bytes, rfc1812 4.3.2.3; a chained one is dropped and
counted). The validation of REQ-3 before anything is read: the ICMP
checksum over the whole message (a failure drops, REQ-3), the inner
IP header checksum (REQ-3 a), the inner transport header found past
the inner header's IHL (REQ-3 b), the inner transport checksum never
validated (REQ-3 c), the inner protocol TCP, UDP or ICMP Echo (the
identifier as the port) and anything else dropped as portless. An
ICMP extension (rfc4884) past the inner eight bytes is carried
untouched: the outer checksum is updated incrementally for the words
the translation changes, so the extension is never summed (REQ-3 d).

From outside (4.2.1 REQ-4), on `cgnat-out2in` behind the DPO: the
owner is the block owner of (inner source address, inner source port),
the inner source address first checked to lie in the DPO's prefix (an
error about an address the pool does not hold drops and counts); a
packet off its owner is handed to the owner's copy of the node like a
data packet (v0 routed errors by a content hash to the wrong worker,
AUDIT.md finding 2). On the owner the reverse EIM table of (inner
source address, inner source port, inner protocol) gives the inside
endpoint; the mapping, not a session, is the lookup (REQ-4: "active
mapping"), so an error about a flow whose session expired but whose
inside port is still mapped is delivered. No entry: dropped and
counted as `icmp_error_no_mapping_drops`. With an entry: the inner
source address and port reverted (a), the inner IP checksum updated,
the inner transport checksum left alone (REQ-3 c), the type and code
unchanged (b), the outer destination set to the inner's translated
source (c) with the outer IP checksum updated, the outer ICMP
checksum updated for the inner words that changed, `sw_if_index
[VLIB_TX]` set to the entry's table and the packet into ip4-lookup.
Nothing is refreshed or deleted (4.3 REQ-6 for a query, rfc4787
REQ-12 and rfc5382 REQ-10 for every mapping). The pool's filtering
does not apply to errors (rfc4787 REQ-12 a: the default does not
filter ICMP by source).

From inside (4.2.2 REQ-5), on `cgnat-in2out`: the owner is the in2out
owner table's for the outer source, as for any packet of the
subscriber (the handoff unchanged). On the owner: the inner
destination address must be the mapping's inside address (else
dropped and counted); the EIM table of (table, inner protocol, inside
address, inner destination port) gives the outside endpoint; absent,
dropped and counted. With an entry: the inner destination reverted
to the outside address and port (a), the inner IP checksum updated,
the type and code unchanged (b), the outer source translated to the
mapping's paired outside address (c: a NAPT uses "its own public IP
address", read as the address the subscriber is known by outside,
which is the paired address of the mapping; v0 and nat44-ed read it
the same way), the outer IP and ICMP checksums updated, then
`vnet_feature_next`. An outbound error does not refresh the flow's
session (CGN-45, REQ-6).

Hairpinned errors (5 REQ-7): after the in2out translation, an outer
destination inside the pool's outside prefixes takes the hairpin path
below to the destination block's owner, where out2in's error path
runs as for an error from outside: the inner header is reverted with
the receiver's mapping and the outer destination set to the receiver's
inside address (REQ-7 a). Both halves are the two paths above
composed; nothing is written for the hairpinned case alone.

The errors the UP generates (7.1.1, 7.2; reading 3 and 5): a TTL of 1
or less is passed untranslated by in2out, so the Time Exceeded the
core adjacency's rewrite generates quotes the packet as sent and is
delivered to the subscriber in the inside table, and the probe holds
no session; a translated upstream packet over the core interface's
MTU with DF set draws Fragmentation Needed from ip4-rewrite addressed
to the outside address, which arrives at the cgnat-outside DPO (the
UP advertises the prefix, so the error reaches the DPO in the outside
table directly or through the core) and takes the error path from
outside like any other; a downstream packet over the access MTU or
MRU with DF set, or with a TTL of 1, draws the error from the encap
node, which first reverts the destination from the origin record
out2in wrote (the address and port as the remote sent them, in the
buffer's opaque2 tail under `VNET_BUFFER_F_AVAIL1`, both named in
bng_qos.h as `bng_qos_origin_t`), so the error the remote receives
quotes the packet it sent. The record is written by out2in on every
translated packet (two stores into a line the node already writes for
the pool index) and read only on the encap nodes' ICMP paths; the flag
is set by out2in alone, so a packet that was not translated never
carries a stale record. A DF-clear packet over the access MTU or MRU
is fragmented by the encap node after the translation (reading 4),
the fragments carrying the translated header.

### Hairpinning (rfc4787 REQ-9; rfc5382 REQ-8; rfc5508 5)

At session create on the owner, in2out tests the destination against
the pool's outside prefixes (at most sixteen compares, once per flow)
and flags the session `hairpin`. On the hit path a flagged session,
after its source rewrite (so the hairpinned packet carries the
external source address and port, REQ-9 a), is handed to the
destination block's owner read from the block owner table of (outside
destination address, destination port) with the pool index in the
buffer: the same thread continues into `cgnat-out2in-owner` through a
named next, another thread through the out2in frame queue. The owner
pass of out2in skips the owner table and runs its session lookup with
the sender's outside endpoint as the remote: a session the receiver
opened to that endpoint hits, else the reverse EIM table and the
pool's filtering admit or refuse it as for an inbound packet. A block
with no owner drops and counts as unmapped. The receiver's encap node
then shapes and sends; the sender's and the receiver's counters each
count their half. A hairpinned query and a hairpinned error take the
same handoff after their own in2out step. The cost is the two owner
rows plus one handoff when the owners differ; the measurement states
it.

### Fragments (rfc4787 REQ-14; rfc6888 REQ-13's intent)

A fragment (MF set or an offset) arriving at either node is sent to
VPP's `ip4-sv-reassembly-custom-next` with the node's own index
registered as the continuation (`ip4_sv_reass_custom_register_next_
node`) and `VNET_BUFFER_F_AVAIL2` set as "visited"; shallow virtual
reassembly records the first fragment's ports in the buffer metadata
of every fragment of the datagram (`ip.reass.l4_src_port`,
`l4_dst_port`, `is_non_first_fragment`), holding an out-of-order
non-first fragment until the first arrives (REQ-14) in a per-thread
table bounded by the UP's startup configuration (`ip4-sv-reassembly
{ max-reassemblies, timeout-ms }`, the rendered startup.conf sets
them: 1024 per worker and 100 ms), so a fragment flood fills its own
table and drops, never the unfragmented path (REQ-14 a), and
unfragmented packets never enter the node. The visit happens on the
thread the fragment arrived on, before the owner is derived: in2out
could find the owner from the source alone, out2in cannot find the
block without a port, and one rule for both is simpler. Back in the
node with the flag set, the ports come from the metadata and the
fragment continues as its datagram's first would: the owner, the
session, the rewrite of the address in every fragment and of the port
in the first fragment alone (a non-first fragment has no transport
header; the first fragment's transport checksum covers the datagram
and is updated incrementally for the header words). The reassembly
node's per-thread lock is taken by fragments and the expiry walk
alone; the hot path never sees it. v0's aux table keyed by the remote
delivered fragments to the wrong subscriber behind a shared address
(A1) and its fragment pool aborted VPP (osvbng-vpp #22); neither can
recur: the key is the first fragment's and the table is VPP's with a
bound.

### The portless refusal (ADR 0062 point 4; rfc6888 REQ-1's list)

A packet of a protocol that is not TCP, UDP or ICMP from a mapped
source is dropped by in2out, counted per pool (`portless_drops`) and
per mapping (a new per-mapping counter, on the subscriber's NAT
block), and answered with ICMP Destination Unreachable, Protocol
Unreachable (3, 2) through ip4-icmp-error at the mapping's one-ICMP-
per-second bound (the same `last_icmp_at` that bounds the exhaustion
reply, Brandon's fixed bound from issue 1). Inbound, a portless packet
to an outside address drops and counts per pool, nothing answers (no
mapping can hold it). A dedicated outside address per subscriber for
these protocols is ADR 0062 point 17's deferral.

### The API and the contract

cgnat.api 1.1 (minor): the capability reply gains `icmp_errors`,
`hairpinning`, `fragments` and `portless_refusal`, all true; the pool
dump's counters gain `icmp_unsupported_drops`,
`icmp_error_no_mapping_drops`, `icmp_errors_translated`, `hairpinned`
and `fragments`; the mapping counters gain `portless_drops`. bng_ipoe
1.8 and bng_pppoe 1.9: `owner_by_address` in the capability reply.
The contract (v0.11, additive): `NatCounters` gains `portless_drops`,
`NatPoolStatus` the five pool counters; the subscribers tree's `nat`
block and the pool's `state` carry them. `NatMapping` is unchanged:
a PPPoE session's mapping is the same entity, keyed by instance and
address, placed by `ac_id` with its session.

### The measurement (ADR 0060 point 10's method)

`perf/cgnat-baseline.sh` gains the rows below, the same rig (one
session on pg0, the core on pg1), release build, saturated vectors,
on hw-x520 and hw-mlx5. The ICMP streams are pg streams with the
header written out: an echo of the in2out row's size, an error from
pg1 quoting a flow the owner holds, an error from pg0 quoting an
inbound flow.

| Scenario | What it measures | Budget |
| --- | --- | --- |
| icmp-echo | an Echo Request through in2out on the owner, the identifier mapped, over a UDP packet of the same size | at most 40 over the in2out row |
| icmp-error-out2in | a Destination Unreachable from pg1 about a translated flow: the validation, the block owner, the reverse EIM, the inner reverted, the outer rewritten | at most 120 over the in2out row |
| icmp-error-in2out | the same from the subscriber about an inbound flow | at most 120 over the in2out row |
| hairpin | a flow from the session to a second mapping's outside endpoint on the same owner: in2out, the named next, out2in | stated: the two rows plus the named next |
| fragments | a stream of two-fragment datagrams through in2out: the reassembly visit per fragment | stated per fragment |
| portless | GRE from the session: the drop and one ICMP a second | stated |
| ttl-pass | the session's packets with TTL 1: the untranslated pass | inside the no-mapping pass row |
| cross-socket (scenario 3) | hw-mlx5 with `WORKER_CORES` on both sockets, the owner on one, the senders on both: the handoff row per sender, the far socket's beside the near one's | stated, the near figure the row of record |
| beside (scenario 6) | one session saturating its owner beside a thousand mappings at one packet per second each from a paced stream cycling their sources, the thousand's in-dataplane latency from the trace split by whether their owner is the saturated worker | stated: the distribution; a second population on the other owners fails |

The measured table is "As built" below, written when the plugin PR's
numbers are in.

### The lab

tests/37-cgnat-pppoe (v0 10 and 13's intent): tests/10's topology,
two UPs in one resilience group with the virtual MAC, bngblaster's
PPPoE subscribers on the N:1 circuit, the 36 pool tree over the PPPoE
pool's prefix, LOCAL authentication naming the `nat` service profile
with the MSS clamp, NAT streams UDP and raw TCP both ways. Cases:

- Configuration With A Nat Pool Commits Over gNMI.
- Both Members Converge And The Pool Reaches Both.
- PPPoE Subscribers Come Online Translated (dual stack, the IPv4
  streams through the block, the IPv6 streams untouched).
- cgnat-in2out Is On The Circuit's Arc And The Translated SYN Carries
  The Clamped MSS (the feature listed on the circuit's ip4-unicast arc
  on both members; a SYN announcing 1460 arrives on the core side from
  the outside endpoint with 1452).
- The Policer And The Mapping Share One Owner (the session dump's
  owner thread and the mapping dump's owner thread equal on each
  member, for every translated session).
- A Session Installed By Its IPv6 Arm First Moves To The Address Owner
  (a subscriber whose IPCP is held back until after IPv6CP, read from
  the dumps before and after, the streams never stopping).
- A Switchover To up2 Keeps The Translated Source With Bounded Loss.
- A Switchover Back To up1 Keeps It.
- No Session Flapped And Every Flow Is Verified.

tests/40-cgnat-icmp (v0 54's intent plus hairpinning, EIF and ADF):
one UP, two pppd subscribers (the osvbng-pppd image with traceroute,
tcpdump and python3 added) on 1:1 circuits behind a bridge, one with
an MRU of 1400, a Linux host on the core side with two addresses and
a static route for the pool, the pool with EIF and a second commit
switching it to ADF. Cases, each named for what it proves:

- Both Subscribers Come Online Translated (a ping to the host from
  each, the identifiers mapped inside their blocks on the core
  capture).
- Traceroute Sees The UP As The First Hop And The Host As The Second
  (the UDP probes untranslated at TTL 1 with the UP's gateway address
  answering, the host's Port Unreachable about the translated probe
  reverted to the subscriber at TTL 2, no session for a probe).
- A TTL-Limited Ping Reports Time Exceeded From The UP.
- A Subscriber-Originated Port Unreachable Quotes The Outside Identity
  (the host sends to the subscriber's open mapping on a closed port;
  the capture on the core side shows the error from the outside
  address quoting the outside endpoint; Linux's ICMP rate limit
  disabled on the subscriber).
- Fragmentation Needed Reaches The Subscriber Through The NAT (the
  core link's MTU lowered on the UP, a DF ping larger than it draws
  3,4 from the UP quoting the subscriber's own packet).
- Fragmentation Needed Reaches The Host Quoting The Outside Identity
  (the host's 1400-byte DF datagram to the subscriber with the 1400
  MRU draws 3,4 from the UP with the inner destination the outside
  endpoint; the same datagram with DF clear arrives fragmented).
- (as built: the Echo with the identifier mapped is proved inside Both
  Subscribers Come Online Translated, the host's capture reading the
  outside address and an identifier inside the block.)
- A Hairpinned UDP Flow Carries The Sender's Outside Address And Port
  (the second subscriber opens a port to the host and listens; the
  first sends to its outside endpoint; the receiver sees the sender's
  outside address and a port of the sender's block).
- An Inbound Packet To An Open Mapping Is Admitted Under EIF (from
  the host's second address, which the subscriber never talked to).
- The Same Packet Is Refused Under ADF (after the commit, the filtered
  counter up, the first address still admitted).
- A GRE Packet Is Refused With ICMP Protocol Unreachable (the
  subscriber's raw GRE drawn 3,2 from the gateway, the mapping's
  portless counter up, the pool's too).
- A Fragmented Datagram Reaches The Host And Comes Back (a UDP
  datagram above the core MTU with DF clear from the subscriber,
  fragmented by the sender, both fragments translated; the reply
  fragmented by the host, both delivered).

tests/36, 07, 10 and 33 green on the same images.

### Resilience contract (rule 10)

Nothing new crosses the SCi: the mapping a backup member holds is the
same and its owner tables are written the same way, so an ICMP error,
a hairpinned flow and a fragment find the same block on the new
active after a switchover and the keyed port choice gives the same
outside endpoint; an in-flight reassembly on the old active is lost
with the fragments in it (a datagram's worth, retransmitted by the
sender). The owner move of reading 1 is each member's own, computed
from the same seed on both. tests/37 switches both ways with the
streams running.

### No-lock-in answers (rule 9)

A second access protocol: PPPoE touched no core file on the CP and
no cgnat file for the enable; the next protocol enables the feature
on its circuit's interface and seeds its owner from the same inline.
A second transport: the decapsulator sets the table and ip4-input
starts the arc; the feature is where it was. A non-VPP UP: the ICMP,
hairpin and fragment behaviours are the RFCs' and the contract carries
only counters for them; the origin record, the reassembly node and the
named next are this driver's. Hardcoded policy: the one-ICMP-per-
second bound (Brandon's, issue 1), the reassembly bound in the
rendered startup.conf (a mechanism bound, the UP's own), the unsolicited
SYN's silent drop (REQ-4 a's policy, deferred by name).

### Ledger mapping (CGN rows, research/cgnat.md)

| Row | Where | Test |
| --- | --- | --- |
| CGN-48 | the hairpin flag at create, the destination block's owner, out2in with the external source | tests/40 "A Hairpinned UDP Flow Carries The Sender's Outside Address And Port" |
| CGN-51 | no ICMP terminates a mapping or a session; errors not filtered by source; Destination Unreachable translated | tests/40 the Port Unreachable and Fragmentation Needed cases (the mapping and the session intact after) |
| CGN-52 | the encap node's Fragmentation Needed with the origin reverted (DF set) and ip4-frag (DF clear) on both session plugins | tests/40 "Fragmentation Needed Reaches The Host Quoting The Outside Identity" (both halves) |
| CGN-53 | shallow virtual reassembly on both nodes, the bound in startup.conf | tests/40 "A Fragmented Datagram Reaches The Host And Comes Back"; the fragments scenario |
| CGN-58 | type 3 translated in both directions | tests/40 the traceroute, Port Unreachable and Fragmentation Needed cases |
| CGN-59 | the identifier mapping and the floor (issue 1) | tests/40 "Both Subscribers Come Online Translated" (the Echo from the outside address with the mapped identifier) |
| CGN-60 | the ICMP and inner IP checksums verified, the inner options traversed, the inner transport checksum untouched, extensions carried | the icmp-error scenarios (a corrupted checksum dropped, counted) |
| CGN-61 | the error from outside on the owner from the inner port's block | tests/40 "Traceroute Sees The UP As The First Hop And The Host As The Second" (the hop 2 error) |
| CGN-62 | the error from inside, the outer source the paired address | tests/40 "A Subscriber-Originated Port Unreachable Quotes The Outside Identity" |
| CGN-63 | no refresh on either error path | tests/40 the Port Unreachable case (the session's timer unchanged) |
| CGN-64 | the hairpinned error through both halves | tests/40 the hairpin case (an error back from the receiver about the hairpinned flow) |
| CGN-65 | deferred (ADR 0062 point 17: rfc6888 REQ-11's code 1 is a CGN's) | - |
| CGN-66 | the type classification: 3, 11, 12 errors, Echo the query, the rest dropped and counted | the portless and icmp scenarios; tests/40 "A TTL-Limited Ping Reports Time Exceeded From The UP" |
| CGN-68 | the ID rewrite of DF-clear unfragmented datagrams from the owner's sequence | the in2out scenario with DF clear (the IDs sequential on pg1) |
| CGN-94 | the ICMP rows on the hardware hosts | the icmp-echo and icmp-error scenarios |
| CGN-55 (the reply) | the SHOULD deferred by name (reading 2) | - |
| the portless refusal (ADR 0062 point 4) | the 3,2 reply at the bound, the counters | tests/40 "A GRE Packet Is Refused With ICMP Protocol Unreachable" |
| the one-seed owner (ADR 0062 point 5) | both session plugins' seed and the move | tests/37 "The Policer And The Mapping Share One Owner", "A Session Installed By Its IPv6 Arm First Moves To The Address Owner" |

### As built (2026-11-23)

The plugin side is osvbng-vpp PR #38 (`plugins/cgnat` API 1.1, bng_qos
1.3, bng_ipoe 1.8, bng_pppoe 1.9), measured on both hardware hosts
with the issue 1 method (`WORKERS=4 WORKER_CORES=1-4 MEASURE_SECONDS=5
SESSIONS_MANY=1000000 SESSIONS_FIRST=1000000`, release build, one run
per host after the last change; the full table with the dev box's
column, the 1.0 figures beside the 1.1 ones and the reading of every
row: osvbng-vpp `plugins/cgnat/docs/PERF.md`). The osvbng side is PR
#465 (tests/37 and tests/40 beside 36, 07, 10 and 33).

| Path | Budget | hw-x520 | hw-mlx5 |
| --- | --- | --- | --- |
| forward, no pool programmed (the baseline of the run) | - | 44.8 | 48.8 |
| in2out on the owner, session hit, over the forward | at most 80 | 113, plus 68 | 111, plus 62 |
| out2in on the owner, session hit (the whole node) | at most 80 | 72.9 | 74.1 |
| icmp-echo, over the in2out row | at most 40 | 118, plus 5 | 122, plus 11 |
| icmp-error-out2in, over the in2out row | at most 120 | 134, plus 21 | 140, plus 29 |
| icmp-error-in2out, over the in2out row | at most 120 | 153, plus 40 | 159, plus 48 |
| hairpin: in2out on the sender / out2in on the destination's owner | stated | 135 / 149 | 307 / 300 |
| fragments: in2out per visit (two visits a fragment); the reassembly | stated | 66.7; 66.3 | 74.1; 69.7 |
| portless: the drop, the counters, one ICMP a second | stated | 65.0 | 66.6 |
| ttl-pass | inside the no-mapping pass row | 41.4 (44.7) | 42.2 (48.3) |
| the handoff per handed-off packet, in2out / out2in | at most 150 | 105 / 126 | 136 / 251 (noted) |
| cross-socket (scenario 3), near / far senders, in2out per handed-off packet | stated, the near figure the row | - | 242 / 141 to 207 |
| cross-socket, out2in | stated | - | 413 / 177 to 292 |
| beside (scenario 6): the thousand's sender-side in-dataplane time, median / p90, and their packets counted at their owners | stated: the distribution | 11 / 369 us, 10003 of 10003 | 14 / 411 us, 10004 of 10004 |
| the create, cold / with a million sessions held | at most 1000 / at most 2100 | 1030 / 1940 | 1100 / 2090 |
| in2out at a thousand / a million flows on the owner | - | 114 / 201 | 114 / 210 |
| churn, pool-flap, rtt, memory | as issue 1 | 21 ms, 11 barriers, median 3 us p90 12, 2.0 then 3.0 GB | 27 ms, 11 barriers, median 21 us p90 43, 2.0 then 2.5 GB |

Every budgeted row but one is inside its budget. The in2out hit path
gained 25 clocks over 1.0 (113 against 87.3 on x520) for the
classification every packet now takes (fragment, portless, ICMP query
or error, flow), the TTL compare, the hairpin flag and the IPv4
Identification rewrite of a DF-clear datagram, and stays inside the 80
over the forward. The cold create is the one row over: 1030 and 1100
against the 1000 amended in issue 1, 3 and 10 percent, with the warm
row inside its 2100; the create path itself gained one prefix compare
(the hairpin decision) beside the hit path's 25, the warm row moved 50
to 70, and the rest of the cold row's growth is the first touch of the
tables under the heap the rig now reserves at 8 GB for the handoff
rows. Brandon's decision (2026-11-23, through the question tool): the
budget stays at 1000; the row is recorded over, by 3 and 10 percent,
with this cause, and the per-worker open-addressing session table of
vbng #461 is the work that brings it back. No code change for it now.

Readings settled while building, each marked "as built" where the
design text was changed:

- `cgnat-in2out` hands off into itself. The design's owner copy of
  the node was fed by the frame queue alone, but the node is an
  ip4-unicast feature and leaves through `vnet_feature_next`, whose
  next index belongs to the arc's own node; the copy's nexts happened
  to line up in 1.0 and stopped when 1.1 added nexts, and the debug
  build's assertion in `vlib_node_runtime_get_next_frame` named it
  with four workers. The frame queue now hands off into
  `cgnat-in2out` on the owner, the buffer flagged
  (`CGNAT_BUFFER_F_HANDED_OFF`) so the owner's pass skips the owner
  table and clears the flag; `cgnat-out2in` sits behind a DPO and
  keeps its owner copy, which in2out's hairpin also names as a next.
- The rig's sleeping owner. The first 1.1 runs read the hairpin
  owner at 5000 to 15000 clocks a packet with its frame queue
  overflowing, and the far-socket owner at 3000. perf on the owner's
  thread showed epoll_wait: a worker whose pg-input has no enabled
  stream has no polling input node, so VPP's unix-epoll-input sleeps
  it between the frames its queue receives, and the wake is charged
  to the first node dispatched after. A deployed worker always polls
  its NIC; the rig keeps a worker that receives handoffs and sends
  nothing polling with one packet a second to the box's own address
  (`keep_awake`). The 1.0 handoff rows never met the case because
  every worker sent.
- Address-dependent filtering admits only addresses the subscriber
  sent to. `cgnat_session_create` noted the remote on the EIM entry's
  list for every session, an inbound-created one under
  endpoint-independent filtering included, so a pool moved to
  address-dependent filtering admitted any address that had once
  reached an open port (tests/40 "The Same Packet Is Refused Under
  ADF"). An inbound create now flags the session
  (`CGNAT_SESSION_F_INBOUND`) and notes nothing; the first outbound
  packet on it notes the remote and clears the flag (rfc4787 REQ-8 b,
  "the internal endpoint has previously sent packets to the external
  IP address"). Filtering governs what opens a session, not what holds
  one: the session the EIF case opened stands under ADF.
- Two workers in a lab are a dataplane restart. The tree's
  `dataplane.workers` is a launch setting (ADR 0048): tests/37 commits
  it with the rest, waits for `pending-dataplane-restart` on each
  member and invokes `restart-dataplane` with the acknowledgement, as
  tests/22 does; a lab's UP attaches with the default before any
  config exists.
- An untagged UPLINK takes its port's MTU. tests/40's core link MTU of
  1400 (the hop that refuses the subscriber's DF datagram) is the
  core0 port's mtu in the tree; the verifier refuses an mtu on the
  untagged uplink interface that differs from its port's.
- LOCAL authentication gives every PPPoE session one username, so
  tests/37 keys the CP's session rows by bngblaster's session number
  through the address IPCP gave it, not by the accounting username.
- The beside row's thousand carry their own MACs: pg's per-packet
  increments on a MAC range and an address range of the same length
  stay in step, and bng-ipoe-input's anti-spoof filter had dropped a
  thousand sources sent behind one MAC.
- The release build no longer runs `make install-dep`: the builder
  image bakes the dependencies at the pinned tag, and the apt run
  reached for archive.ubuntu.com every time (25 minutes in `apt-get
  update` on 2026-11-23, the hang tests/build-images.sh already
  bounds).

## Deterministic mode, the multi-instance identity and the destination bypass (issue #457; ADR 0062 points 2, 9, 16)

### The problem

After the first two issues a pool is PBA only, so an operator cannot
answer a disclosure request from configuration alone (rfc7422 2: the
mapping is a function of the inside address, no per-block log needed),
two network instances that share an inside prefix cannot both be
listed on one pool (the inside-prefix list is keyed by the prefix
alone), and a subscriber's packet to the ISP's own servers is
translated like any other (rfc6888 REQ-6 asks for a destination-based
exemption). v0 accepted deterministic configuration and programmed no
mapping for it (defect 12; suites 09 and 11 skipped with no reason),
hardcoded VRF 0 on every programming path until 2026-08-28 (defect
10), implemented its bypass as a drop route that blackholed the
subscriber (defect 11), and crash-looped at boot on a ratio that
divided to a block size of zero (defect 14). None may recur: each is
refused by construction and proven by a named test below.

### Readings settled before the code (Brandon, 2026-11-23, through the question tool)

1. **Two pools over one inside prefix in one instance are allowed,
   decided now.** Nothing ever selects a pool by inside address: a
   session's pool is its profile's or the Accept's (ADR 0062 point 8)
   and issue 4's static mapping carries its own `pool` leaf (point
   10); the UP holds one mapping per (table, address) whatever the
   pool; a deterministic pool computes its block from its own
   inside-prefix list, so an overlap names nothing twice. The YANG
   description and the verifier comment say so; tests/36 keeps
   `cgn-small` over `cgn-1`'s prefix. The handoff's deferral is
   closed.
2. **CGN-71 closes with a threshold leaf.** rfc7422 2.2's "dedicated
   alarms SHOULD be configured when some port utilization thresholds
   are fired" is `nat/pools/pool/config/utilisation-alarm-percent`,
   optional in any mode (rule 8a: no leaf, no alarm): the nat
   component logs a Warn line once when the allocator's usage crosses
   it upward and once when it clears, and the pool's state carries
   `utilisation-alarm-raised`. For a PBA pool the measure is blocks
   allocated over blocks total; for a deterministic pool the dynamic
   range's blocks over the dynamic blocks total, so the leaf is
   refused on a deterministic pool with `dynamic-factor` 0 (nothing to
   measure).

Mechanism settled by this document, not policy (each marked where it
lands): the deterministic range of a subscriber is a whole number of
blocks and rides as one `NatBlock` of several block sizes (the UP's
owner table and bitmaps work unchanged, API 1.2 accepts the shape);
the bypass is matched on the owner for a flow the session table
misses, so a bypassed flow has no session and every packet of it pays
the miss and the match (priced by a budget row); the configuration
record repeats at 00:00 UTC; the reverse function is one action at
the nat root that finds the pool from the outside address (outside
prefixes are never shared); a no-translate destination inside the
pool's outside prefixes is refused at commit (it would be hairpinned
and bypassed at once).

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The deterministic variables on the pool: `dynamic-factor` D (default 0), `max-ports` M, `algorithm` A (SEQUENTIAL); the verifier deriving C, S and the dynamic range and refusing the contradictions | `osvbng-nat`, `internal/cp/nat` (module.go, deterministic.go) | CGN-70, CGN-72 |
| The allocator's deterministic mode: the block from the inside address (rfc7422 2 step 2), the overflow block from the dynamic range by the PBA path (step 4), the allocation kind on every log line | `internal/cp/nat` (allocator.go, deterministic.go) | CGN-70, CGN-73 |
| The reverse function: `nat/reverse` as a YANG action over gNMI and NETCONF, `osvbng nat reverse` on the CLI, the inverse proved by a unit test over the forward on every algorithm offered | `osvbng-nat`, `internal/cp/nat` (reverse.go), `internal/cli` | CGN-69 |
| The configuration record: a log line at the commit that changes a deterministic pool's variables and once a day, with I, O, D, M, A and R (rfc7422 3) | `internal/cp/nat` (record.go) | CGN-72 |
| The utilisation alarm: `utilisation-alarm-percent`, the Warn line on each crossing, `utilisation-alarm-raised` in state | `osvbng-nat`, `internal/cp/nat` (allocator.go, state.go) | CGN-71 |
| The multi-instance identity: the inside-prefix list keyed by (network-instance, prefix); the mapping keyed by (instance, inside address) on the CP and (table, address) on the UP; two instances sharing a prefix on one pool with disjoint blocks | `osvbng-nat`, `internal/cp/nat`, `internal/dataplane/vpp`, osvbng-vpp `plugins/cgnat` (as built in issue 1, proved here) | CGN-74, CGN-75 |
| The destination bypass: `no-translate-destinations` matched in `cgnat-in2out` on the owner for a flow the tables miss, the packet continuing untranslated in the inside instance; `NatBypass` programmed by the driver with `cgnat_destinations_set`; the `bypassed` counter per pool | osvbng-vpp `plugins/cgnat` (API 1.2), `internal/dataplane/vpp` (nat.go), `internal/cp/nat` | CGN-33 |
| The verifier's new refusals: a ratio leaving no whole block, D and M in contradiction, a destination inside the outside prefixes, the alarm leaf on a pool with no dynamic range | `internal/cp/nat` (module.go) | v0 defect 14 |
| The measurement: the bypass, range and non-default-table scenarios on hw-x520 and hw-mlx5 | osvbng-vpp `perf/cgnat-baseline.sh` | CGN-98 |
| The lab: tests/38-cgnat-deterministic, tests/39-cgnat-vrf-bypass; tests/36, 37, 40, 10 green on the same images | `tests/` | the exit |

### The tree (what changes)

```
nat                                                 osvbng-nat
  pools
    pool[name]
      config: + utilisation-alarm-percent (uint8 1..100; unset, no
                alarm)
      inside-prefixes/inside-prefix[network-instance prefix]
                                      (was [prefix]: two instances may
                                       list the same prefix)
      deterministic
        config: dynamic-factor (uint32, default 0: no dynamic range),
                max-ports (uint16; unset, the deterministic range
                  alone),
                algorithm (SEQUENTIAL)
        state: the same, plus compression-ratio (C), ports-per-
               subscriber (S), dynamic-range-start (the first
               dynamic port of every address, absent when D is 0),
               inside-addresses (the enumeration's length)
      state: + utilisation-alarm-raised (boolean)
             blocks-total, blocks-allocated, usage-percent count the
             dynamic blocks alone for a deterministic pool (the
             deterministic ranges are fixed by configuration and
             never allocated)
  action reverse
    input: outside-address (mandatory), port (mandatory)
    output: pool, allocation (DETERMINISTIC | DYNAMIC | NONE),
            network-instance, inside-address, session-id, circuit,
            reason (text when NONE: the port is reserved, the address
            is in no pool or excluded, the slot is beyond the
            enumeration, or no live mapping holds the dynamic port)
```

`dynamic-factor` is rfc7422's D, the dynamic address pool factor
added to the compression ratio (the first draft's description called
it the ratio, which the verifier derives and never reads from the
operator). The leaf descriptions are rewritten to the RFC's words.

The variables and what the verifier derives (rfc7422 2, the
sequential algorithm; det44's forward and reverse arithmetic is the
same and is cited, not linked):

- I: the inside prefixes in (instance, prefix) order, every address
  of each prefix, the network and broadcast addresses included (a
  subscriber never holds them, but the enumeration is a function of
  the configuration alone, which is what lets an operator compute it
  by hand). N_I is their count.
- O: the usable outside addresses (the prefixes less the excluded
  list), prefix then address order. N_O is their count.
- C = ceil(N_I / N_O), the compression ratio: C consecutive inside
  addresses share one outside address.
- P = port-range-end - port-range-start + 1; R, the reserved list of
  rfc7422 step 1, is every port outside the range (the schema keeps
  port-range-start at or above 1024, so the system ports are always
  in R).
- S = floor(P / (C + D)) rounded down to a multiple of block-size:
  the ports per subscriber, a whole number of blocks so the UP's
  block owner table and bitmaps hold it unchanged. S of 0 is refused
  ("the ratio leaves fewer ports than one block": ADR 0062 point 2,
  v0 defect 14).
- The dynamic range of every address is [port-range-start + C * S,
  port-range-end]: its blocks are the PBA allocator's, block index
  C * S / block-size and above. D of 0 makes it empty.
- M: unset is S (no overflow). D > 0 requires M > S, else the dynamic
  range could never be drawn from; D = 0 requires M unset or equal to
  S, else M promises ports no range holds; M below S is refused.
  Each is a contradiction refused at commit (the username-format
  stance). A subscriber may hold floor((M - S) / block-size) overflow
  blocks; `max-blocks-per-subscriber` is not read under DETERMINISTIC
  (its description says so).
- A: SEQUENTIAL. Inside address n of the enumeration maps to outside
  address k = n div C and slot j = n mod C, ports [start + j * S,
  start + (j + 1) * S - 1]. The last outside address may have slots
  beyond N_I; they map to nothing.

The reverse: outside address a at index k of O (an address in no
pool, or excluded, is NONE), port p; p outside the range is NONE
(reserved); j = (p - start) div S; j < C is DETERMINISTIC with n =
k * C + j, NONE when n is at or beyond N_I; else the dynamic range,
DYNAMIC when a live mapping holds a block containing (a, p), NONE
otherwise with the reason that the allocation log is the record of
the past (the IPFIX record is issue 4's). For a PBA pool every port
is the dynamic case. The session id and circuit come from the live
mapping when one exists; a deterministic answer with no live mapping
still names the inside address and the instance, which is the point
of the mode.

What the verifier refuses at commit, added to the list of the first
section (`osvbng:validate "nat-pool"`):

- under DETERMINISTIC: no inside prefix, S of 0, the D and M
  contradictions above, `utilisation-alarm-percent` with D of 0;
  under PBA: a deterministic leaf set (as before: a value that would
  be ignored).
- a no-translate destination that overlaps a pool's outside prefix
  (hairpinned and bypassed at once), or a `port-end` below
  `port-start`, or one of the two ports set and the other 0.
- two pools' inside prefixes overlapping in one instance are allowed
  (reading 1); the list key is (network-instance, prefix), so one
  pool lists one prefix once per instance.

Impact classes: a change of D, M, A, an inside prefix joining or
leaving, or the block size on a deterministic pool changes every
subscriber's computed block, so each is EntityDisruptive for the
pool, as the outside prefixes' changes already are; the allocator
rebuilds every mapping's block under the new shape on the next
generation (a live session keeps the block the journal holds until
its next allocation, exactly as a PBA mapping of a changed shape does;
the classifier's text says the sessions' blocks are stale until they
re-admit). `utilisation-alarm-percent` and a destination joining or
leaving are Hitless.

### The allocator's deterministic mode (`internal/cp/nat`)

`Pool` gains `Deterministic *detShape` (nil for PBA): the enumeration
(the inside prefixes with their instance and base offset), N_I, N_O, C,
S, the first dynamic block index and the overflow block limit, all
derived once per generation in `Pools` from the committed tree.

- `Allocate` on a deterministic pool computes the block (rfc7422 2
  step 2): the inside address must lie in one of the pool's inside
  prefixes in the session's instance, else the admission is refused by
  name ("inside address A in instance N is in none of pool P's inside
  prefixes"; an operator whose ipam pool is wider than the nat pool's
  inside prefix learns it at the first session, never silently); the
  block is journaled as any block is (the record is the same shape,
  the kind follows from the pool's shape, so a record survives a pool
  reshape as an orphan exactly as a PBA record does). Nothing is
  marked in the bitmap: the deterministic ranges are not allocatable.
- `Extend` on a deterministic pool is the PBA path over the address's
  dynamic blocks alone (step 4), bounded by the overflow limit from
  M, paired as before (the same outside address). The log line of
  every allocation and release carries `allocation` DETERMINISTIC or
  DYNAMIC, which is how step 4's MUST ("log dynamically assigned port
  blocks") and step 3's "need not" are both met by one line.
- `Reallocate` (a CoA to a deterministic pool) computes; to a PBA pool
  picks; the old block released either way.
- `Occupancy` for a deterministic pool counts the dynamic blocks
  (total and allocated) and the subscribers; the deterministic ranges
  are configuration, not occupancy.
- `Reverse(address, port)` is the inverse above over the running
  generation's pools and the live mappings (one lock, a scan of the
  mappings for the dynamic case: an operator's action, never a packet
  path's).
- The alarm: after every allocation and release the pool's usage is
  compared with its threshold; a crossing upward logs "nat pool
  utilisation above threshold" with the pool, the percent and the
  threshold, a crossing downward logs the clear; `alarmRaised` per
  pool is what state renders. Evaluated per pool under the allocator's
  lock, so one line per crossing.

The configuration record (rfc7422 3, CGN-72): the reconciler, which
runs on every commit, renders every deterministic pool's variables as
one string (I per instance with its mask, O with its excluded
addresses, D, M, A, R, and the derived C, S and dynamic range) and
logs "nat deterministic configuration" when the string differs from
the last one logged for that pool (the first commit after a start
logs every deterministic pool); the nat component's `Run` (a driver
the config component starts with the rest) repeats the line for every
deterministic pool at 00:00 UTC. The line is the MUST record and the
SHOULD message of section 3 in one; the IPFIX options record is issue
4's.

### The reverse action and the CLI

`nat/reverse` is a YANG action on the nat container (rfc7950 7.15),
served by the nat component's handler through the same `Action` RPC
the circuit's clear-sessions uses, over gNMI and NETCONF alike (ADR
0044 point 8's mechanism). Input `outside-address` and `port`; output
as the tree above. The CLI gains the verb `nat reverse <address>
<port>` (internal/cli action.go: a verb whose two arguments fill the
action's input leaves rather than a list key, the first such verb,
rendered as the others are). The action is audit-logged as every
action is (OS-33).

### The multi-instance identity (ADR 0062 point 9; rfc6598 4)

Built in issue 1 and proved here: the CP keys the mapping by
(network instance, inside address) and the journal record carries the
instance; the driver resolves the instance name to this node's table
at its edge (`natTableOf`) and the plugin keys the owner table, the
EIM table and both session tables by fib index; `cgnat-in2out` reads
the table the session plugin set in `sw_if_index[VLIB_TX]`;
`cgnat-out2in` sits behind the DPO in the outside instance's table
and sets the inside table from the session before `ip4-lookup`, so
the translated packet continues in the inside instance's FIB; the
release is by session id on the CP and by (table, address) on the UP.
What this issue adds is the list key (two instances may list one
prefix on one pool), the deterministic enumeration by (instance,
prefix) (the same address in two instances is two subscribers with
disjoint blocks), and tests/39.

The inside instance's way out: a translated packet continues in the
inside FIB, so that FIB must hold a route to the destination that
leaves through the outside instance's uplink. That is ADR 0058's leak
(the inside instance imports the outside instance's export), and the
reply enters the outside instance where the DPO is. The lab configures
it; the design adds nothing to routing.

CGN-75 (rfc6598 4 and 6: shared address space never forwarded or
advertised across a provider boundary) is the operator's routing
policy on the core peers (ADR 0038's export policies), recorded here
as such; the pool advertises its outside prefixes alone.

### The destination bypass (rfc6888 REQ-6, CGN-33)

The pool's `no-translate-destinations` (at most 32, each a prefix in
the inside instance and an optional port range) reach the UP as
`NatBypass` and the driver programs them with `cgnat_destinations_set`
after the pool upsert (one call when the set differs from the mirror's,
none for an unchanged re-assert; an empty set when the entity leaves).
The plugin stores them on the pool as the 1.1 code already did and
1.2 matches them.

Where the match sits, and why (rule 4): on the owner, in
`cgnat-in2out`, for a flow the session table misses, before the
receive-route check; a linear compare of the masked destination
against each entry, then the destination port against the entry's
range when it has one. A matched packet leaves by `vnet_feature_next`
untranslated and counted (`bypassed` per pool, the node's `bypassed`
error), and no session is made, so every packet of a bypassed flow
takes the miss path and the match: the hit path of every translated
packet stays as it was (the compare would cost every packet of every
flow otherwise, which the in2out row cannot afford at 68 over the
forward). The ICMP, portless and unsupported-ICMP branches on the
owner ask the match first with no port (an entry without a port range
matches any protocol to the prefix; an entry with one matches only a
datagram whose port lies in it), so a subscriber's traceroute probe or
GRE to its ISP's server is passed, not refused. A bypassed flow's
reply is routed to the subscriber's own address inside the instance
and never meets the DPO. A destination that is also a hairpin target
cannot exist (the verifier). Hairpinning, fragments and the TTL pass
keep their order ahead of the match.

The budget prices it: a bypassed packet costs at most what a
translated one does (the hit row's 80 over the forward) with four
entries, and the 32-entry figure is stated. If the measured row fails
the budget the alternative is a pass-through session flagged on the
hit path, which costs session capacity for untranslated flows; it is
not built unless the row needs it.

### The API and the contract

cgnat.api 1.2 (minor): `cgnat_mapping_upsert` accepts a block whose
length is a whole multiple of the pool's block size and aligned to it
(the deterministic range), and the owner writes the block owner table
for every block-size slot the range spans and clears them the same
way; the keyed slot of a flow is `% n_ports` over the whole range, so
rfc7422 step 3's SHOULD (ports allocated randomly within the
subscriber's range) is the keyed choice of ADR 0062 point 7 over the
range, and a switchover keeps the port as before. The capability
reply gains `block_ranges` and `destination_bypass`, both true; the
pool dump's counters gain `bypassed`; `cgnat_pool_details` carries
the destination set back (the dump is the adoption's and the lab's
read). The pool's `n_destinations` and the match order are
documented in NODES and API.

The contract (v0.12, additive): `NatPool.Deterministic` is rewritten
to the RFC's variables (`dynamic_factor`, `max_ports`, `algorithm`;
the UP never reads it, it is carried so a dump of the pool shows the
mode's shape); `NatPoolStatus` gains `bypassed`; `NatMapping` is
unchanged (a block of several block sizes is one `NatBlock` with its
start and end, as the message always allowed). `Capabilities` is
unchanged: `nat_modes` stays CP_CENTRIC, since the UP has no mode of
its own.

### The measurement (ADR 0060 point 10's method)

New scenarios in `perf/cgnat-baseline.sh`, run on both hardware hosts
with the issue 1 and 2 rows (release build, `WORKERS=4`,
`MEASURE_SECONDS=5`):

| Scenario | What it measures |
| --- | --- |
| bypass, bypass-32 | the session's flow to a destination in the pool's no-translate set of four entries, then of thirty-two with the match last: the miss path and the compare per packet |
| in2out-range, out2in-range | the one-flow rows with the mapping's block a range of sixteen block sizes (8192 ports): the keyed slot over the range, the bitmap's size |
| first-packet-range | the create row on the range: the slot over 8192 and the probe |
| in2out-vrf, out2in-vrf | the one-flow rows with the session and the pool's inside table 100 and the outside in table 0: the table in every key |

The budget:

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| a bypassed packet on the owner, four entries, over the forward | at most 80 (a bypassed flow costs no more than a translated one) |
| the same with thirty-two entries | stated |
| in2out and out2in on the range, session hit | inside the hit rows' budgets (at most 80 over the forward) |
| the create on the range | inside the create row (at most 1000 cold, 2100 at a million) |
| in2out and out2in in a non-default table | inside the hit rows (the table is a number in the key) |
| every issue 1 and 2 row | unchanged within the run's noise |

### The lab

tests/38-cgnat-deterministic (v0 09 and 11's intent, never run there):
tests/36's topology (two UPs in one group behind the bridge, the FRR
core, FreeRADIUS, bngblaster) with two N:1 circuits, one IPoE and one
PPPoE, bngblaster running both access types in one configuration,
RADIUS authenticating both; the pool `det-1` DETERMINISTIC over the
IPoE pool's prefix and the PPPoE pool's prefix in the default
instance, outside 100.64.0.0/29 less one address, block size 64, D 2,
M above S, the group's policies, and `utilisation-alarm-percent`
unset; the profile `nat` naming it. Cases, each named for what it
proves:

- Configuration With A Deterministic Pool Commits Over gNMI (the
  verifier: a block size that leaves no whole block in the ratio, D
  above 0 with max-ports at or below S, a destination inside the
  outside prefixes, each refused by name; the pool's state shows C, S
  and the dynamic range start).
- Both Members Converge And The Pool Reaches Both (the same entity as
  a PBA pool's, the UP knowing no mode).
- The Configuration Record Was Logged At Commit (the line with I, O,
  D, M, A and R and the derived values, once).
- The Subscribers Come Online With Their Computed Blocks (every IPoE
  and PPPoE subscriber's block in the subscribers tree equals the
  block the suite computes from the pool's variables for its inside
  address, one block of S ports; both members hold it; the streams
  verify both ways with the resolved source inside it).
- The Reverse Action Names The Subscriber From An Outside Address And
  Port (over gNMI and the CLI: a port inside a subscriber's range
  answers DETERMINISTIC with the instance, the inside address and the
  live session; a port of the dynamic range nobody holds answers
  NONE; a port below the range answers NONE as reserved; an address
  in no pool answers NONE).
- An Overflow Block Comes From The Dynamic Range And Is Logged (one
  subscriber opens more flows than S; the mapping gains a block in
  the dynamic range of its own address on both members; the log line
  says DYNAMIC; the reverse action on one of its ports answers
  DYNAMIC with the session).
- A Switchover To up2 Keeps The Deterministic Source With Bounded
  Loss, A Switchover Back To up1 Keeps It (rfc7422 3.1: no record is
  written by the switchover).
- A Changed Dynamic Factor Is Acknowledged And Logs The Record Again
  (as built: D to 10 is entity-disruptive for the pool and commits
  with the acknowledgement; the record is logged once more with the
  new S and dynamic range; the live sessions keep their blocks).
- No Session Flapped And Every Flow Is Verified.

tests/39-cgnat-vrf-bypass (v0 53's intent): tests/05's shape on one UP
with three uplinks to the FRR core (core0 in the default instance,
core1 in customer-a, core2 in customer-b, the core keeping the same
three instances VRF-lite), an IPoE circuit per customer instance with
the same subscriber prefix in both (two ipam pools, one per instance,
which ipam allows), a third circuit in customer-a with a profile
without a `nat` container, bngblaster with a network side behind the
core in every instance; the pool `cgn-vrf` PBA over the shared prefix
listed once per instance, outside in the default instance, one
outside address, block size 4096 over a port range of fifteen blocks,
`utilisation-alarm-percent` 10, and `no-translate-destinations` naming
the blaster network of each customer instance (the ISP's server
inside the instance); each customer instance imports the default
instance's export (ADR 0058) so a translated packet leaves by core0
and its reply enters the default instance where the DPO is. Cases:

- Configuration With A Pool Over Two Instances Commits Over gNMI (the
  list keyed by instance and prefix; the same prefix listed twice).
- The Pool Reaches The UP With Both Inside Tables And The Destination
  Set (the dump shows two inside tables and the destination set; the
  name as built).
- One Subscriber Comes Online In Each Instance With The Same Address
  (two sessions with one inside address, one mapping each, keyed by
  their instance in the dump, with disjoint blocks).
- Traffic Flows Both Ways In Both Instances (the NAT streams of both
  verify, each resolved source inside its own block).
- A Destination In The No-Translate Set Is Reached Untranslated (a
  plain stream from each subscriber to its instance's blaster network
  verifies both ways; the capture on the core's instance interface
  shows the subscriber's own address; the pool's `bypassed` counter
  rises on the UP and in the pool state; the subscriber's translation
  sessions show no flow to it).
- A Subscriber Without A Nat Container Forwards With Its Own Address
  (the third circuit's session: no block, no mapping, the plain stream
  from its own address).
- The Utilisation Alarm Raised At The Threshold (two of fifteen
  blocks is 13 percent against 10: the Warn line once and the state
  leaf true; the threshold moved to 50 clears it, the clear line once
  and the leaf false; as built the clear is proved here by the
  threshold, not after the release).
- Releasing One Instance's Session Leaves The Other's Mapping (the
  operator clears the customer-a session; its mapping leaves the UP
  under its own table; customer-b's stays with its streams flowing;
  v0 defect 10's release under the wrong key cannot recur; the
  session returns at its DHCP renew with a fresh mapping, the lab's
  lease 120 s as built).
- Every Mapping Is Released Under Its Own Key (the blaster stopped,
  no mapping left on the UP, the pool's allocation zero).

tests/36, 37, 40 and 10 green on the same images (the issue's exit
names 05 and 31 too; 05 and 31 are run for the kernelnet coverage row
beside them, 24 and 31 as the handoff says).

### Resilience contract (rule 10)

Nothing new crosses the SCi: a deterministic mapping is the same
`NatMapping` on every member, its block a function of the
configuration both members hold, so a switchover changes who forwards
and nothing of the block (rfc7422 3.1); the overflow block is a block
like any other, journaled and projected; the bypass set rides the
pool entity to every UP the pool's instances are on; CP failover
restores the mappings from the journal and derives nothing again (the
record is the truth, the computation only ever runs at allocation).
tests/38 switches both ways with the streams running.

### No-lock-in answers (rule 9)

A second access protocol: tests/38 proves IPoE and PPPoE on one
deterministic pool with no frontend file touched; the pool is the
services stage's. A second transport: the mapping is keyed by instance
and address, the bypass by destination in the inside instance; the
feature is where it was. A non-VPP UP: the deterministic mode is the
CP's alone, the UP sees a block; the bypass is a destination set in
the RFC's words. Hardcoded policy: none; D, M, A, the threshold and
the destinations are the operator's, the enumeration order and the
00:00 UTC repeat are mechanism and documented.

### Ledger mapping (CGN rows, research/cgnat.md)

| Row | Where | Test |
| --- | --- | --- |
| CGN-33 | the destination set matched on the owner's miss path, the packet continuing untranslated, counted | tests/39 "A Destination In The No-Translate Set Is Reached Untranslated"; the bypass scenario |
| CGN-69 | `nat/reverse` and `osvbng nat reverse`, the inverse proved on SEQUENTIAL | TestReverseInvertsForward; tests/38 "The Reverse Action Names The Subscriber From An Outside Address And Port" |
| CGN-70 | the system ports outside the range, 1/(C+D) of the range per inside address rounded to whole blocks, the keyed choice within the range, the overflow block from the dynamic range logged DYNAMIC | TestDeterministicBlockFollowsTheAddress, TestDeterministicOverflowFromTheDynamicRange; tests/38 "The Subscribers Come Online With Their Computed Blocks", "An Overflow Block Comes From The Dynamic Range And Is Logged" |
| CGN-71 | `utilisation-alarm-percent`, the crossing lines, `utilisation-alarm-raised` | TestUtilisationAlarmCrossesOnce; tests/39 "The Utilisation Alarm Raised At The Threshold" |
| CGN-72 | the record line at the changing commit and daily, with I, inside mask, O, outside mask, D, M, A, R | TestDeterministicRecordAtCommitAndDaily; tests/38 "The Configuration Record Was Logged At Commit", "A Changed Dynamic Factor Is Acknowledged And Logs The Record Again" |
| CGN-73 | the same block on both members from the configuration, no record on a switchover, the overflow logged where allocated (the CP) | tests/38 the two switchover cases |
| CGN-74 | the list keyed by instance and prefix, the mapping keyed by instance on the CP and table on the UP, disjoint blocks | TestPoolVerifier (the shared prefix); tests/39 "One Subscriber Comes Online In Each Instance With The Same Address", "Releasing One Instance's Session Leaves The Other's Mapping" |
| CGN-75 | the operator's export policy on the core peers (ADR 0038); recorded, no code | this document |
| v0 defect 14 | S of 0, the D and M contradictions, refused at commit | TestPoolVerifierDeterministic; tests/38 "Configuration With A Deterministic Pool Commits Over gNMI" |
| the overlap reading | two pools over one inside prefix allowed | TestPoolVerifier (unchanged); tests/36's cgn-small |

### As built (2026-11-23)

The plugin side is osvbng-vpp PR #39 (`plugins/cgnat` API 1.2: block
ranges and the destination bypass; nothing on the hit path changed),
measured on both hardware hosts with the issue 1 method (release
build, `WORKERS=4`, one run per host after the last change; the full
table with the 1.1 and 1.0 figures in brackets and the reading of
every row: osvbng-vpp `plugins/cgnat/docs/PERF.md`). The osvbng side is
PR #468 (tests/38 and tests/39 beside 36, 37, 40 and 10).

| Path | Budget | hw-x520 | hw-mlx5 |
| --- | --- | --- | --- |
| forward, no pool programmed (the baseline of the run) | - | 44.0 | 45.4 |
| bypass: a flow to a no-translate destination, four entries with the match last, over the forward | at most 80 | 64.8, plus 21 | 66.9, plus 21 |
| bypass-32: thirty-two entries, the match last | stated | 96.2 | 97.8 |
| in2out-range / out2in-range: the mapping's block sixteen block sizes (the one-block rows beside) | inside the hit rows | 105 / 72.3 (106 / 72.8) | 110 / 73.2 (112 / 73.4) |
| first-packet-range: the cold create on the range (the one-block cold row beside) | inside the create row | 1030 (1030) | 1120 (1110) |
| in2out-vrf / out2in-vrf: the inside table 100, the outside in table 0 | inside the hit rows | 105 / 71.8 | 106 / 74.2 |
| the issue 1 and 2 rows: in2out, out2in, warm create, handoff owner in2out / out2in, churn | unchanged within noise | 106, 72.8, 1870, 155 / 140, 21 ms | 112, 73.4, 2010, 215 / 314, 27 ms |

Every budgeted row is inside its budget: a bypassed flow costs less
than half of a translated one (the session bucket's miss and a masked
compare per entry from one cache line, no session made), the range
rows sit on the one-block rows (the keyed slot is a modulo whatever
the length, the bitmap sixteen times the size), the table in every
key costs nothing measurable. The create on the range is the create
row's class and is recorded with the 1.1 cold row over its 1000, by
the same 3 and 10 percent and with the same decision (vbng #461 the
lever). The mlx5 handoff owner figures are the VM's run-to-run
variance on the cross-core rows, the bare metal host's 155 and 140
against 1.1's 158 and 142.

Readings settled while building, each marked "as built" where the
design text was changed:

- The UP's bound counts the overflow blocks. The pool entity's
  `max_blocks_per_subscriber` for a deterministic pool is one plus
  the overflow blocks the dynamic range allows (floor of (M - S) over
  the block size), not 1: the plugin refuses a mapping with more
  blocks than the pool's bound, so the overflow upsert was refused
  until the bound said so. The UP still knows no mode; the bound is a
  number as before.
- The inside-prefix list's `network-instance` key is a `vt:name`, not
  a leafref: the datastore refuses a list key that is a leafref to a
  leafref (the instance's own name is one). The verifier checks the
  instance exists at commit and refuses by name, which is the same
  refusal a leafref would have given.
- A flood draws more than one overflow block. The UP's exhaustion
  event repeats once a second while the mapping is full, and the
  second event can arrive before the first overflow block's install
  is reported back; tests/38's flood of 880 flows beside the
  streams' own ports drew one or two blocks across runs. The case
  asserts at least one block in the dynamic range of the mapping's
  own address, logged DYNAMIC, and the pool's blocks-allocated
  against the blocks it reads back, not a count of one.
- The enumeration order is by the instance's shown name, "default"
  for the empty name, then the prefix address: an instance named
  "blue" sorts before the default instance, which the empty string
  would not have done, and the record line prints the names it
  sorted by.
- The osvbng-nat module was missing from the CP's built-in module list
  since #455: the datastore loaded it through the nat component's
  registration, so configuration worked, but the CLI's schema (built
  from the list) had no `osvbng-nat` and `osvbng nat reverse` had nowhere
  to go. Added to `internal/cp/builtin` with the test that lists it.
- The contract's deterministic fields already carried rfc7422's
  names from #455; v0.12 adds only `NatPoolStatus.bypassed`, the
  pool's counter of packets passed to a no-translate destination.
- The record's reason: the line at a commit says `"reason":"changed"`,
  the daily one `"reason":"daily"`; a D change is EntityDisruptive
  for the pool (every range moves) and commits with the
  acknowledgement, after which the record is logged again with the
  new S and dynamic range (tests/38 "A Changed Dynamic Factor Is
  Acknowledged And Logs The Record Again", a case the design's list
  did not have). The live sessions keep the blocks the journal holds
  until they re-admit.
- tests/38's pool as built: D 2, M 1024, block 64 over two /24
  prefixes (512 inside addresses) and 100.64.0.0/29 less .0 (seven
  outside): C 74, S 832, R 0 to 1023, the dynamic range from 62592.
  The refusal cases: a block of 1024 over a /16 on one address ("fewer
  than one block"), D 2 with max-ports unset ("max-ports is unset"), a
  destination inside the outside prefix ("overlaps outside prefix"). tests/36's refused
  deterministic case is a /16 over three addresses with a block of
  256 for the same reading.
- tests/39's alarm clears by the threshold moving above the
  occupancy (alarm-50.json), proved in the same case ("The
  Utilisation Alarm Raised At The Threshold"), not after the release;
  the release case proves the mapping left and the other instance's
  stayed. The cleared IPoE session returns at its DHCP renew, so the
  lab's lease is 120 s (T1 at 60 s) and the case waits 120 s for the
  fresh mapping. "The Pool Reaches The UP With Both Inside Tables And
  The Destination Set" is the dump case's name as built.
- The plugin's docs are API.md, ARCHITECTURE.md and PERF.md; the
  node text the design sent to a NODES.md went into ARCHITECTURE.md,
  there being no such file.
- A bypass delete whose clear the plugin refused, or that found no
  api, had forgotten the entity before the call, so the delete's
  retry sent nothing and the plugin kept bypassing (found by the
  coverage ratchet's uncovered branch, not by a lab). The driver now
  takes the entity out of the mirror for the sync and puts it back
  when the clear did not land, the rule every other refused call
  follows (TestNatBypassRefusalsAreNamed).
- A Robot variable name is case-insensitive: a keyword's local
  `${by_user}` shadowed the suite's `${BY_USER}` in tests/38 and the
  case read an empty table. Locals carry their own names (`${flows}`).

## IPFIX logging from the CP and the standalone user plane (issue #458; ADR 0062 points 12, 13, 16)

### The problem

After the first three issues a block allocation is a journal record
and a log line and reaches no collector, so a disclosure request (who
held this outside address and port at this time; rfc6269 12, CGN-76)
cannot be answered by an operator's existing tooling, and a user plane
cannot translate without bng_ipoe or bng_pppoe loaded, so the M3
product that does translation alone (ADR 0018's unbundling, CGN-95)
has no path. v0 logged the block event at Debug with an IPFIX block
nobody consumed (defect 15), its community HTTP exporter was
at-most-once from a memory queue and is not ported, and its
`standalone` was a parsed boolean that changed nothing (defect 16).
Each is refused here by construction and proven by a named test.

### Readings settled before the code (Brandon, 2026-11-24, through the question tool)

1. **The standalone inside side is a routed instance interface, and
   there is no static circuit.** ADR 0062 points 10 and 13 named "the
   access module's static circuits (ADR 0028)"; no such thing exists
   (an access circuit carries a session protocol, ADR 0028 is the
   composed handover). The inside attachment of a standalone user
   plane is a network-instance interface in the inside instance (type
   UPLINK on a port, optional VLAN, an address), nothing new in the
   access module. The static mapping names no interface and no
   circuit (the `circuit` leaf of point 10 is not built): an interface
   is one user plane's, so a leaf naming one would place the mapping
   on one member and break the switchover rule 10 asks of tests/42.
   The mapping is placed on every user plane that holds an interface
   in its inside instance, exactly as the pool is; the driver enables
   `cgnat-in2out` on every routed interface of that instance on the
   UP and seeds the owner's NUMA set from the first of them;
   `NatMapping` gains no field, an empty `ac_id` is a static mapping.
2. **Inside resilience is routed, by group-advertised prefixes.** The
   virtual MAC gateway (bng_srg answers ARP on circuits and announces
   per session) does not reach a routed interface, so the resilience
   group gains an operator list, `advertised-prefixes/prefix
   [network-instance prefix]` with `active-policy` and
   `backup-policy`, projected as `SrgPrefix` entries beside the pools'
   (TR-459.2 R-25 to R-28: one SGRP controls both prefixes'
   advertisement). A standalone group advertises its attractor
   (0.0.0.0/0, or the operator's prefixes) into the inside instance
   towards the aggregation router and the outside prefixes to the
   core as today; a switchover moves both. No virtual MAC on a routed
   interface (R-29 is the BNG's L2 case) and nothing changes in
   bng_srg. An operator prefix is advertised and never blackholed (the
   route to it is the instance's own: the leak of ADR 0058 or a
   static); the pools' prefixes keep their blackhole static.
3. **Syslog is deferred by name.** Point 12's "the system module's
   syslog target" does not exist and rfc5424 is not in the corpus.
   IPFIX is the record and every event is a JSON log line of the CP;
   syslog joins point 17's deferrals with its condition (an operator
   whose collector is syslog) and gets its own issue with a rule 11
   note (rfc5424, rfc5426) when named.
4. **The collector carries a `source-address`, not a network
   instance.** The CP has no network instance: it reaches a collector
   through its pod network as it reaches a RADIUS server (the aaa
   module's servers have no instance leaf either). An optional
   `source-address` is the local address the exporter binds (the
   observation point the collector sees); unset binds the default.
   The deviation from point 12's words is recorded here, beside the
   deferred "RADIUS server inside a UP's network instance" of the same
   class.
5. **The backlog is bounded by a retention leaf.** Events are journal
   records kept until every collector has them; while a collector is
   unreachable the backlog would grow without bound. `nat/logging/
   config/retention` (seconds, default 86400) bounds it: an event
   older than that still unsent to a collector is dropped for it and
   counted (`dropped` in the collector's state, a Warn line), and the
   record is removed once every collector has it or it aged out
   (rfc7011 10.4.1's MUST account for dropped records, CGN-87).
6. **The CP's rate limit on the exhaustion and quota records is fixed
   at one per key per 10 seconds** (rfc8158 5.2's SHOULD, CGN-80): the
   pool for Addresses Exhausted, the outside address and protocol for
   Ports Exhausted, the inside address and instance for the quota,
   the CP's logging SampleInterval, no leaf until an operator asks (the
   shape point 1's ICMP reply was settled in). Suppressed records are
   counted in the collector's state (`suppressed`).

Mechanism settled by this document, not policy (each marked where it
lands): the event is its own journal kind (`KIND_NAT_EVENT`) written by
the allocator beside the mapping record, since a deletion record has
no body and no time and compaction folds it away; one cursor per
collector in the journal's meta so a CP restart and a failover resume
where the export stopped; the per-user quota record needs the UP to
say that the session limit was hit, which the exhaustion event did not
(cgnat API 1.3 and contract v0.13); the user plane's plugin set is a
launch setting, `profile`, since it changes startup.conf and is
therefore a pending restart like the workers; the deterministic
configuration record is an IPFIX options record under the Veesix PEN
beside its log line; one pool is one NAT instance to IPFIX
(natInstanceID and natPoolID are both the pool's `id`).

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The collectors: `nat/logging/config` (observation-domain-id, retention) and `nat/logging/collectors/collector[name]` (address, port, transport, source-address, template-refresh, reconnect-interval), the verifier, the collector's state | `osvbng-nat`, `internal/cp/nat` (module.go, logging.go) | CGN-77, CGN-81, CGN-84, CGN-86, CGN-87 |
| The event record: `KIND_NAT_EVENT` written by the allocator at every allocation, release, refusal, and by the pipeline's exhaustion handler; the recorder's configuration record as an event | `api/proto/osvbng/journal/v1`, `internal/cp/nat` (events.go, allocator.go, record.go), `internal/journal` (ReplayAfter) | CGN-76, CGN-78, CGN-80 |
| The IPFIX encoder: the message header, the template and options template sets, the five templates with their IANA and Veesix elements, variable-length strings, the sequence rule; golden messages per template | `internal/cp/nat/ipfix` | CGN-78, CGN-82, CGN-83, CGN-88 |
| The exporter: one goroutine per collector reading the journal after its cursor, UDP with the templates ahead of the data and refreshed, TCP with the templates at connect and the reconnect rule, the retention drop, the rate limit, the cursor and sequence persisted, the sweep deleting consumed events | `internal/cp/nat` (exporter.go) | CGN-77, CGN-79, CGN-80, CGN-82 to CGN-84, CGN-86, CGN-87 |
| The session-limit event: `cgnat_ports_exhausted_event` gains `reason` and `protocol` (API 1.3); `SessionEvent` gains TYPE_NAT_SESSION_LIMIT (contract v0.13); the pipeline's handler raises the quota event; the Ports Exhausted record from a refused Extend | osvbng-vpp `plugins/cgnat`, `api/proto/osvbng/up/v1`, `internal/dataplane/vpp`, `internal/cp/pipeline` (nat.go) | CGN-80 |
| The static mappings: `nat/static-mappings/static-mapping[network-instance inside-address]` (pool, description, pinned outside-address and port-start), the verifier's collision refusals, the reconciler allocating through the allocator and projecting `NatMapping` to the inside instance's UPs | `osvbng-nat`, `internal/cp/nat` (static.go) | CGN-95 |
| The driver's static path: a `NatMapping` without `ac_id` enabled on the inside instance's routed interfaces, the owner's NUMA set from the first | `internal/dataplane/vpp` (nat.go) | CGN-95, CGN-100 |
| The launch profile: `user-planes/user-plane/dataplane/config/profile` (BNG, CGNAT), `DataplaneLaunch.profile`, startup.conf's plugin set by profile, the capability advertised without the session plugins | `osvbng-user-planes`, `api/proto/osvbng/up/v1`, `internal/dataplane/vpp` (launch.go) | CGN-95 |
| The group's advertised prefixes: `access/resilience-groups/resilience-group/advertised-prefixes`, projected as `SrgPrefix` with `advertise_only`, rendered as `network` lines without a blackhole | `osvbng-access`, `internal/cp/access`, `api/proto/osvbng/up/v1`, `internal/routing/frr` | CGN-16, CGN-17 (the standalone shape) |
| The plugin without bng_ipoe: `cgnat-in2out` on a routed interface measured; the capability without bng_qos proved | osvbng-vpp `plugins/cgnat`, `perf/cgnat-baseline.sh` | CGN-95, CGN-98 |
| The lab: tests/41-cgnat-ipfix, tests/42-cgnat-standalone; tests/36 to 40 and 21 green on the same images | `tests/` | the exit |

### The tree (what changes)

```
nat                                                 osvbng-nat
  logging
    config: observation-domain-id (uint32; mandatory when a collector
              exists: rfc7011 3.1, rfc8158 5.1, the id a collector
              tells this CP apart by, the operator's since the CP has
              no stable numeric identity),
            retention (uint32 seconds, default 86400: reading 5)
    state:  the same
    collectors
      collector[name]
        config: name, address (ip-address, mandatory),
                port (uint16, default 4739: rfc7011 10.1),
                transport (UDP | TCP, mandatory; SCTP deferred, CGN-85),
                source-address (ip-address; unset, the default route's),
                template-refresh (uint32 seconds; mandatory under UDP,
                  rfc7011 8.4's configurable interval; refused under TCP
                  as a value that would be ignored),
                reconnect-interval (uint32 seconds, default 60, the
                  floor rfc7011 10.4.4 sets on the default; TCP only,
                  refused under UDP)
        state:  the config leaves applied, plus
                connected (boolean; TCP: the connection is up; UDP:
                  the socket is open),
                last-export (timestamp of the last message sent),
                cursor (uint64, the journal generation of the last
                  event sent),
                sequence (uint32, the next sequence number),
                records-sent, messages-sent, templates-sent,
                dropped (events aged out of retention for this
                  collector), suppressed (exhaustion and quota records
                  the rate limit held), send-errors, reconnects
  static-mappings
    static-mapping[network-instance inside-address]
      config: network-instance (vt:name, a list key as the pool's
                inside prefix is, verified to exist),
              inside-address (ipv4-address),
              pool (leafref, mandatory),
              description,
              outside-address (ipv4-address; unset, the allocator's
                choice),
              port-start (uint16; with outside-address, the first port
                of the pinned block; unset, the allocator's choice;
                refused without outside-address)
      state:  the same, plus blocks/block[outside-address port-start]
                (port-end), the mapping as allocated, and
              user-planes (leaf-list, the UPs it is placed on)

user-planes/user-plane/dataplane                    osvbng-user-planes
  config: + profile (BNG | CGNAT, default BNG)
  state:  + profile

access/resilience-groups/resilience-group           osvbng-access
  advertised-prefixes
    prefix[network-instance prefix]
      config: network-instance (vt:name, verified to exist),
              prefix (ip-prefix),
              active-policy, backup-policy (the pools' validator;
                both or neither)
      state:  the same
```

What the verifier refuses at commit, added to the first section's
list:

- `osvbng:validate "nat-logging"`: a collector list with
  `observation-domain-id` unset; a UDP collector without
  `template-refresh` or with `reconnect-interval`; a TCP collector
  with `template-refresh`; two collectors on one (address, port,
  transport); a `source-address` of the other family than `address`.
- `osvbng:validate "nat-static-mapping"`: an inside address outside
  every inside prefix of the pool in that instance (the mapping's
  packets would never enter the pool's `cgnat-in2out`); a pinned
  `outside-address` that is not a usable address of the pool, or a
  `port-start` that is not a block boundary of the pool's range, or a
  pinned block already pinned by another static mapping; `port-start`
  without `outside-address`; a static mapping on a deterministic pool
  with a pin (the range is computed; the pin is a contradiction); a
  network instance no `network-instances` entry holds. A static
  mapping and a live session on one (instance, inside address) are
  refused at commit when the session exists (the verifier reads the
  pipeline's live set through the nat component's view) and the
  session is refused at admission when the static mapping exists
  (the allocator's one-mapping-per-key rule names the static mapping
  in the refusal), so the UP's one mapping per (table, address) is
  never contended (ADR 0062 point 10).
- `osvbng:validate "resilience-group"` gains: an advertised prefix's
  instance that does not exist; a policy without the other; a prefix
  equal to a pool's prefix in the same instance (already advertised by
  the pool).
- `osvbng:validate "dataplane"`: a CGNAT profile on a user plane that
  any access circuit names (`handover/port` on a port of that UP, or a
  group membership): the profile loads no session plugin, so a circuit
  there could never come up; the commit says which circuit.

Impact classes: `profile` is EntityDisruptive with the text "user
plane U: profile changes the dataplane's plugin set and is applied at
its next restart (ADR 0048 point 7)", the restart-pending leaf then
true as for the workers; a collector joining, leaving or changing is
Hitless (the exporter goroutine starts, stops or reconnects);
`retention` and `observation-domain-id` are Hitless (the next message
carries the new id; a changed id is a new observation domain to a
collector, which rfc7011 8 treats as a new template scope, so the
templates are sent again). A static mapping joining or leaving is
Hitless for everything but its own address; one whose `pool` or pin
changes is a release and a new allocation (both logged and exported).
An advertised prefix joining or leaving is Hitless (one `network` line
on each member).

### The event record and the exporter (`internal/cp/nat`)

The record (`KIND_NAT_EVENT`, `NatEventRecord`): the kind of event
(ALLOCATION, DEALLOCATION, ADDRESSES_EXHAUSTED, PORTS_EXHAUSTED, QUOTA,
CONFIGURATION), the instant from the CP's clock, the pool's name and
id, the inside instance and address, the outside address, the port
range, the protocol (Ports Exhausted), the limit (the quota's
maxEntriesPerUser), and the configuration record's variables for the
CONFIGURATION kind. Keyed by a zero-padded sequence the allocator
holds in memory and restores as the highest replayed plus one, so
replay order is key order; never replaced, deleted by the sweep. The
allocator appends it in `allocate`, `Extend`, `Reallocate` and
`release` beside the mapping record and the log line (one Append per
event; the mapping record stays the restore's source and the event
record the export's), and in the two refusals that are events
(`firstFree` finding nothing: ADDRESSES_EXHAUSTED with the pool;
`Extend` refused at the subscriber's maximum or the address full:
PORTS_EXHAUSTED with the outside address and the protocol the UP
reported). The pipeline's handler of TYPE_NAT_SESSION_LIMIT appends
QUOTA through the allocator (`Quota(sessionID, protocol)`), the
Recorder appends CONFIGURATION beside its line. Nothing is written
when the tree holds no collector (`nat/logging/collectors` empty): a
deployment without IPFIX pays no journal write for it, and a collector
added later exports from the events since.

The exhaustion and quota kinds are rate-limited before they are
written (reading 6): one per key per 10 s under the allocator's lock
with a map of last instants bounded by the live mappings, the
suppressed count kept per pool and summed into every collector's
`suppressed` (the limit is the CP's, not a collector's). The UP's own
limit (one event per mapping per second) stands beneath it.

The exporter (`Exporter`): one goroutine per configured collector,
started by the reconciler when the collector joins and stopped when it
leaves or changes (a changed collector is a stop and a start: a new
transport session, templates again). Each holds its cursor (the key of
the last event sent) and its sequence number, both persisted in the
journal's meta as `nat-export-<name>` after every message, so a CP
restart or a replica taking over resumes at the cursor (the meta ships
with the journal, ADR 0055) and the sequence continues; a collector
sees a gap only where the retention dropped. The loop: wait for the
allocator's signal (a channel closed on every append), the refresh
timer (UDP) or the reconnect timer (TCP); read the events after the
cursor in batches (`Journal.ReplayAfter(kind, key, limit)`: a scan of
the snapshot from the key, then the log filtered, both in key order);
skip and count those older than `retention`; encode as many data
records as fit one message; send; advance. Over UDP (rfc7011 10.3,
CGN-86): the templates (one Template Set holding the five) are sent
twice before the first data record of a transport session and again
every `template-refresh`, a message is at most 512 octets unless the
collector's address is on a link whose MTU the CP knows (it never
does; 512 is the SHOULD when the PMTU is unknown), no withdrawal is
ever sent (8.4), and a send error is counted and the event is not
advanced past (UDP has no reconnect; the next attempt is the next
event or refresh). Over TCP (10.4, CGN-87): the exporter connects,
sends the templates, then data; a write error or a closed connection
closes the socket, counts a reconnect and waits `reconnect-interval`
before the next attempt, never more often (10.4.4's MUST NOT at the
default); a message is at most 1400 octets so a record is never
split across a send that may fail; a shutdown closes the connection
cleanly (10.4.4's SHOULD). The sequence number counts data records
per collector modulo 2^32 and is not advanced by templates (3.1,
CGN-82); the export time is the send instant and the record's own
time is observationTimeMilliseconds, which may be older by the length
of the outage (5.1 allows it; the replay case of tests/41 proves it).

The sweep: once a minute the exporter set computes the lowest cursor
across collectors and the retention boundary, and deletes every event
record below both (one Delete per record, off the admission path; the
cost is measured by tests/36's churn case running with a collector
configured in tests/41). A collector removed from the tree releases
its cursor and the sweep moves on without it.

The templates (the ids are per transport session and observation
domain, rfc7011 3.4.1 and 8; CGN-83), the IANA elements by id and the
Veesix elements under PEN 66471 (rfc7012 4, CGN-88; the enterprise bit
set in the field specifier):

| Template | Fields (IANA id, length) |
| --- | --- |
| 256 Port Block Allocation and De-allocation (rfc8158 4.6.10, natEvent 16 and 17) | observationTimeMilliseconds (323, 8), natEvent (230, 1), sourceIPv4Address (8, 4), postNATSourceIPv4Address (225, 4), portRangeStart (361, 2), portRangeEnd (362, 2), natInstanceID (463, 4), natInsideNetworkInstance (66471/1, variable) |
| 257 Addresses Exhausted (4.6.5, natEvent 3) | 323, 230, natPoolID (283, 4), natInstanceID (463, 4) |
| 258 Ports Exhausted (4.6.6, natEvent 12) | 323, 230, postNATSourceIPv4Address (225, 4), protocolIdentifier (4, 1), natInstanceID (463, 4) |
| 259 Quota Exceeded (4.6.7.3, natEvent 13) | 323, 230, natQuotaExceededEvent (466, 4; 3, maximum entries per user), maxEntriesPerUser (473, 4; the pool's max-sessions-per-subscriber), sourceIPv4Address (8, 4), natInstanceID (463, 4), natInsideNetworkInstance (66471/1, variable) |
| 260 Deterministic configuration (rfc7422 3; an Options Template, scope natInstanceID) | scope natInstanceID (463, 4); 323, natDeterministicInsidePrefixes (66471/2, variable: I with its mask per instance, `instance:prefix` comma separated), natDeterministicOutsidePrefixes (66471/3, variable: O with its mask and the excluded addresses), natDeterministicDynamicFactor (66471/4, 4: D), natDeterministicMaxPorts (66471/5, 2: M), natDeterministicAlgorithm (66471/6, 1: A, 0 SEQUENTIAL as rfc7422 3's example numbers it), natDeterministicReservedPorts (66471/7, variable: R as ranges, `1-1023,62592-65535`) |

The Veesix elements are the enterprise registry of this product
(`internal/cp/nat/ipfix/elements.go` is the one place they are
named): 1 natInsideNetworkInstance (string, the inside instance's
name, "default" for the default instance, so a collector tells two
instances' 10.1.2.3 apart; the IANA ingressVRFID is a node-local table
number and would break rule 5), 2 to 7 as above. Variable-length
strings are rfc7011 7's one-octet length form (every name here is
under 255 octets, the YANG type's bound). The timestamps are
dateTimeMilliseconds (6.1.10: milliseconds since the UNIX epoch,
64 bits). Session events (natEvent 4 and 5) and the historic 1 and 2
are never sent (rfc8158 4.3, 4.6.1; CGN-79): the UP carries no
exporter and a block is the record. No destination address or port is
ever in a record (rfc6888 REQ-12, CGN-39).

The encoder is `internal/cp/nat/ipfix`: a message builder (header,
sets, records) with no I/O, tested by golden messages per template
(`testdata/*.ipfix`, read back by a decoder the test owns) and by the
sequence rule. The transport is the exporter's.

### The session-limit event and the Ports Exhausted record

cgnat API 1.3 (minor): `cgnat_ports_exhausted_event` gains `reason`
(1 PORTS_EXHAUSTED, the mapping's blocks had no free port; 2
SESSION_LIMIT, the mapping is at `max_sessions_per_subscriber`) and
`protocol` (the IP protocol of the refused flow), raised at most once
per second per mapping whichever the reason (the one `last_event_at`),
from the in2out owner's ACTION_LIMIT branch as the exhausted branch
does. The capability reply's `exhausted_event` stays; a driver on a
1.2 plugin reads reason 0 as PORTS_EXHAUSTED (the field is new; the
agent's binapi is regenerated by `make binapi`).

Contract v0.13 (additive): `SessionEvent` gains TYPE_NAT_SESSION_LIMIT
with the pool id in `detail` and the protocol in a new `protocol`
field (the exhausted event carries it too, for the Ports Exhausted
record); `NatMapping` is unchanged (reading 1); `DataplaneLaunch`
gains `profile`; `SrgPrefix` gains `advertise_only`.

The pipeline: `onNatPortsExhausted` extends as before; a refused
Extend appends PORTS_EXHAUSTED through the allocator with the event's
protocol; `onNatSessionLimit` appends QUOTA with the pool's
max-sessions-per-subscriber under the key's lock, nothing else (the
UP dropped the flow; the limit is the operator's). Both are counted as
before.

### The static mappings (ADR 0062 points 8, 10, 13; reading 1)

The reconciler (`static-mappings`, after the pools): for every static
mapping of the committed tree, `Allocator.AllocateStatic(key, pool,
instance, inside, pin)` with key `static:<instance>/<inside>` (the
mapping record's key, as a session id is for a session's; `session_id`
empty, `ac_id` empty in the entity): a pinned block is claimed exactly
(refused by name when held by a session, the component unconverged
until the operator resolves it), an unpinned one is the first free
block as a session's; a deterministic pool computes. The mapping is
projected as a `NatMapping` entity named `static:<instance>/<inside>`
to every UP the pool's reconciler would place the pool on for that
instance (the inside instance's UPs; the default instance is every UP),
diffed as the pools are (an unchanged mapping sends nothing, CGN-99),
deleted and released when the tree drops it (both logged and
exported). A pool's reshape re-allocates its static mappings on the
next reconcile exactly as a PBA session keeps its block until it
re-admits: a static mapping has no re-admission, so the reconciler is
its re-admission, and the classifier's EntityDisruptive text for the
pool says so. The state shows the block and the UPs it is on; the
subscribers tree does not show it (it is not a subscriber).

The allocator's one-mapping-per-key rule: `Allocate` refuses a session
whose (instance, inside) a static mapping holds ("inside address A in
N is a static mapping", the admission ends as any refusal does), and
`AllocateStatic` refuses a pin or an address a session holds (the
verifier catches the configured case; this is the race of a session
admitted between the verifier and the reconcile).

The driver: a `NatMapping` with an empty `ac_id` is a static mapping:
the owner's NUMA set is the first routed interface (a `CoreInterface`
of uplink kind, by `sw_if_index` order) of the mapping's instance on
this UP, refused by name when the instance has none yet (the retry
converges it when the interface lands); `cgnat-in2out` is enabled on
every routed interface of that instance while a static mapping names
the instance and disabled when the last leaves (`syncNatInstance`, the
per-circuit rule's shape, one idempotent call per interface per
change). A loopback is never enabled (nothing arrives on it). An
interface joining the instance while mappings exist is enabled by the
same sync from `applyCoreInterface`.

### The launch profile and the plugin without the session plugins (CGN-95)

`profile` BNG (default) renders startup.conf as today; CGNAT renders
bng_punt, bng_srg, policer, bng_qos, cgnat, ping, linux-cp and the
port plugins and neither bng_ipoe nor bng_pppoe. The agent's
capability queries already treat each plugin as optional (ADR 0036
point 6): the Hello of a CGNAT user plane advertises no access
technology, `nat_modes` CP_CENTRIC (cgnat answers `cp_centric` true
with bng_qos resolved through `vlib_get_plugin_symbol`, as built in
issue 1), the routing protocols and the group. The pipeline refuses a
circuit on it at admission (no access technology) and the verifier at
commit (reading 1's refusal). The plugin's `cgnat-in2out` feature
constraint names bng-ipoe-input alone and VPP resolves the missing
name with a warning (as built in issue 2), which tests/42's VPP log
proves is a warning and not a failure.

The chart and the compose rig: the UP chart's values gain `profile`
(rendered into the user plane's tree by the operator; the chart
documents the CGNAT value), and `deploy/compose` keeps the mock UP
(the profile is the VPP driver's). tests/42 is the deployment the
standalone shape is proven on.

### The group's advertised prefixes (reading 2)

`groupPrefixes` appends, after the pools', one `SrgPrefix` per entry of
`advertised-prefixes` with `advertise_only` true and the entry's
policies; the UP renders it as a `network` line under the group's
state (the active policy active, the backup policy backup with
`advertise-when-backup`, as the pools') and installs no blackhole
static for it, so the route the instance holds (the leaked default, a
static) satisfies import-check and carries the traffic. A standalone
group's inside instance imports the outside instance's export (ADR
0058) so the default is there; tests/42 configures it.

### The measurement (ADR 0060 point 10's method)

New scenarios in `perf/cgnat-baseline.sh`, run on both hardware hosts
with every earlier row (release build, `WORKERS=4`,
`MEASURE_SECONDS=5`), the rig's startup.conf parametrised by
`PLUGINS` so the standalone rows load no bng_ipoe:

| Scenario | What it measures |
| --- | --- |
| standalone-forward | pg0 a routed interface in table 0 with an address, no bng_ipoe loaded, no pool: this run's baseline for the rows below |
| standalone-in2out, standalone-out2in | the one-flow rows on a routed interface (the mapping's `sw_if_index` the interface's): the node with no session plugin ahead of it |
| standalone-first-packet | the create on the routed interface |
| no-qos | cgnat loaded without bng_qos: the capability answers `cp_centric` false, a pool upsert is refused by name, and the forward row is unchanged (the plugin loaded and idle costs nothing) |

The budget:

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| standalone in2out and out2in over the standalone forward | inside the BNG hit rows' budgets (at most 80 over the forward); expected lower, with no bng-ipoe-input ahead |
| the standalone create | inside the create row (at most 1000 cold) |
| cgnat loaded without bng_qos, the forward | unchanged within noise |
| every issue 1 to 3 row | unchanged within the run's noise |

The exporter is not on a packet path and has no clocks row; its cost
is the journal's (two appends and a delete per block event, measured
by tests/41's churn case against tests/36's) and is stated in the
As built.

### The lab

tests/41-cgnat-ipfix (the issue's exit; v0 had no suite): tests/36's
topology (two UPs in one group behind the bridge, the FRR core,
FreeRADIUS, bngblaster with lib/udp-flows.py) plus a collector
container on the management network (osvbng-pppd:local running
tests/lib/ipfix-collector.py twice, UDP 4739 and TCP 4739: an IPFIX
decoder that learns templates from the stream and writes one JSON line
per message and per record with the export time, the sequence number,
the template id, the natEvent and every field by name). The tree holds
`observation-domain-id` 4201, `retention` 86400, two collectors
(`col-udp` UDP with `template-refresh` 10, `col-tcp` TCP with
`reconnect-interval` 5), the pools cgn-1 (blocks of 256, two blocks
per subscriber), cgn-small (one address, blocks of 16, one block,
`max-sessions-per-subscriber` 8: the quota case), cgn-tiny (one
address, two blocks of 32256, one per subscriber: the pool exhaustion
case) and det-1 (DETERMINISTIC over the access prefix, D 2: the
configuration record), and the profiles that put DEV-1 to DEV-10 on
cgn-1, DEV-11 and DEV-12 on det-1, DEV-13 on cgn-small, DEV-14 to
DEV-16 on cgn-tiny. Cases, each named for what it proves:

- Configuration With Collectors Commits Over gNMI (a UDP collector
  without template-refresh, a TCP collector with it, collectors
  without the observation domain id, each refused by name).
- Templates Arrive Ahead Of The Data Over UDP And Over TCP (both
  collectors log template sets 256 to 260 before any data record; the
  UDP collector sees them again within 10 s with no data between;
  the TCP collector once per connection).
- The Configuration Record Is Exported At Commit (the options data
  record for det-1 with I, O, D, M, A and R equal to the tree's, once
  per collector, before any subscriber).
- Every Block Allocation Is Recorded With Its Elements (sixteen online:
  one natEvent 16 per translated subscriber per collector, with
  sourceIPv4Address the subscriber's address, postNATSourceIPv4Address
  and the port range equal to the block the subscribers tree shows,
  natInstanceID the pool's id, the inside instance "default", the
  timestamp within the admission window; the UDP and TCP records
  equal field for field; det-1's subscribers' records carry the whole
  range).
- The Sequence Numbers Count Data Records Only (per collector, the
  numbers continuous across messages, the template refreshes between
  them advancing nothing).
- A Pool's Exhaustion Is Recorded And Rate-Limited (DEV-16 refused
  admission on cgn-tiny: natEvent 3 with natPoolID 4 once, the
  blaster's retries within 10 s adding none; `suppressed` in the
  collectors' state above zero; the refusal counted as before).
- A Subscriber's Exhausted Block Is Recorded Per Address And Protocol
  (DEV-13's sixteen ports flooded with UDP: the UP's event once a
  second, Extend refused at one block, natEvent 12 with
  postNATSourceIPv4Address cgn-small's address and protocolIdentifier
  17 at most once per 10 s over a 25 s flood: two or three records,
  never twenty-five).
- A Subscriber Over Its Session Limit Is Recorded As A Quota Event
  (DEV-13 opening more than 8 flows: natEvent 13 with
  natQuotaExceededEvent 3, maxEntriesPerUser 8 and its address, rate
  limited the same way; the UP's session_limit_drops rising).
- A Session's End Is Recorded As A De-allocation (DEV-1 cleared by the
  circuit's action: natEvent 17 with the same block, the timestamp at
  the release; the session's return at the renew is a new 16).
- A Switchover Writes No Record (up1 to up2 with the streams running:
  no new data record on either collector within 20 s; rfc7422 3.1 for
  det-1, the PBA block unchanged for the rest).
- Events Replay After The TCP Collector Was Unreachable (the TCP
  listener stopped; DEV-2 cleared and returned, a pool CoA on DEV-3;
  the exporter's `connected` false and `reconnects` rising at 5 s
  steps; the listener started again: within 10 s the templates then
  every missed record in order with its original timestamp older than
  the message's export time, the sequence continuing from the last
  number before the outage, at-least-once with no record missing; the
  UDP collector saw them at the time).
- A CP Restart Resumes From The Cursor (the CP restarted while the
  blaster holds its sessions: both collectors receive the templates
  again and no allocation record is repeated for a block that did not
  change; the sequence continues; a session cleared after the restart
  is recorded).
- Aged Events Are Dropped And Counted (as built: `retention` set to
  30 s by a commit while the TCP collector is stopped for 60 s and a
  session ends: the record is not sent when the collector returns, the
  collector's `dropped` is 1, the Warn line names it).
- No Session-Level Event Is Exported (neither collector saw natEvent
  1, 2, 4 or 5 in the whole run).
- No Session Flapped And Every Flow Is Verified; the churn cost (the
  journal's append and delete per event) stated from the CP's metrics
  against tests/36's run.

tests/42-cgnat-standalone (the issue's exit; v0 had no suite, its
standalone was a boolean): two UPs with `profile` CGNAT (no bng_ipoe,
no bng_pppoe; the VPP log shows the feature constraint's warning and
the plugins loaded), each with `access0` towards an aggregation FRR
router (`agg`, lib/frr-core.sh with its own frr.conf) and `core0`
towards the core FRR router; the inside instance `inside` (L3VRF) with
a routed interface on access0 per member (10.20.0.2/30 and
10.20.1.2/30 on separate links to agg), BGP in `inside` between each
member and agg, the group `srg-nat` with the two members and
`advertised-prefixes` 0.0.0.0/0 in `inside` with pref-high and
pref-low; `inside` imports the default instance's export so the
leaked default is in its FIB; the outside instance the default one
with core0 and BGP to the core as tests/36's. A Linux host
(osvbng-pppd:local, 10.20.100.10/24) behind agg with its default route
to agg; agg advertises 10.20.100.0/24 to both members and routes its
default to whichever member advertises it best. The pool `cgn-sa` PBA,
inside prefix 10.20.100.0/24 in `inside`, outside 100.64.0.0/29 in the
default instance, blocks of 1024, the group's policies; the static
mappings 10.20.100.10 pinned to 100.64.0.2 port 2048 and 10.20.100.11
unpinned; a collector as tests/41's TCP one. The internet host on the
core side as tests/40's. Cases:

- Both User Planes Attach Without The Session Plugins (the Hello
  advertises no access technology and nat_modes CP_CENTRIC; `show
  plugins` lists cgnat and bng_qos and not bng_ipoe; the VPP log has
  the constraint warning and no error).
- Configuration With Static Mappings Commits Over gNMI (a static
  mapping on an address outside the pool's inside prefix, a pin on a
  non-boundary port, a pin on an address the pool excludes, a CGNAT
  profile on a user plane an access circuit names, each refused by
  name).
- The Pool, The Mappings And The Advertised Prefix Reach Both Members
  (the pool and both mappings in both members' dumps, the pinned block
  as pinned, the other the first free; `cgnat-in2out` enabled on each
  member's inside interface and on nothing else; agg's best default
  from up1 with local preference 200 and up2 behind it; the core's
  best path to 100.64.0.0/29 from up1).
- The Static Mapping Is In The Tree's State (the block, the UPs).
- The Host Is Translated Both Ways With The Pinned Block Honoured
  (udp-tool.py from the host to the internet host: the capture on the
  core link shows 100.64.0.2 and a port in 2048 to 3071; the reply
  reaches the host; a TCP connection likewise; the mapping's counters
  on up1 rise, up2's stay at zero).
- The Allocation Records Carry No Session (the collector's natEvent 16
  for both mappings with the inside instance "inside"; the state's
  mapping has no session id).
- A Second Host Is Translated On The Unpinned Mapping (10.20.100.11 on
  the host as a second address: its flows from the other block).
- A Switchover To up2 Keeps The Translated Source With Bounded Loss
  (the active member moved by the tree: agg's default moves to up2,
  the core's path to 100.64.0.0/29 moves, a running UDP flow from the
  host resumes with the same outside port, the loss bounded as
  tests/36's; no record is written). A Switchover Back To up1 Keeps It.
- A Removed Static Mapping Releases Its Block And Is Recorded (the
  tree drops 10.20.100.11: the mapping leaves both members, natEvent
  17, the host's flows from that address no longer translate and are
  dropped as unmapped with the counter).
- A Session Plugin Is Never Needed (the UP's capability and the pool
  state after every case; `show cgnat` with no session table of a
  session plugin).

tests/36 to 40 and 21 green on the same images (the issue's exit); 24
and 31 for the kernelnet coverage row as the handoff says.

### Resilience contract (rule 10)

A static mapping is a `NatMapping` on every member of the inside
instance, its block in the journal; a switchover moves the group's
advertisements (the attractor into the inside instance, the outside
prefixes to the core) and nothing of what either member holds, so the
host's next packet is translated by the new active with the same
outside port (point 7) and no event is written (the block did not
change). CP failover restores the mappings and the exporters' cursors
from the journal (the event records and the meta ship with it) and
the export resumes at-least-once; a collector sees templates again
and no gap. A dataplane restart re-asserts the static mappings from
the agent's mirror as the sessions' are. The exporter's own loss is
what the retention says and nothing else.

### No-lock-in answers (rule 9)

A second access protocol: the exporter reads the journal, the record
is the allocator's, no frontend knows a collector exists; the static
path is the third producer of `NatMapping` beside IPoE and PPPoE and
touches no frontend file. A second transport: a static mapping is
(instance, inside address); the inside interface is any routed
interface of the instance. A non-VPP UP: the IPFIX record is built on
the CP from its own journal; the launch profile is a plugin set the
VPP driver renders and another driver ignores; `advertise_only` is a
routing instruction. Hardcoded policy: the observation domain id, the
retention, the collectors and their intervals, the advertised
prefixes and the profile are the operator's; the 10 s record limit,
the 512 and 1400 octet messages, two template copies and the 00:00
UTC repeat are mechanism and documented.

### Ledger mapping (CGN rows, research/cgnat.md)

| Row | Where | Test |
| --- | --- | --- |
| CGN-39 | no destination address or port in any template | TestTemplatesCarryNoDestination; tests/41 "Every Block Allocation Is Recorded With Its Elements" |
| CGN-76 | the allocation and de-allocation records with the CP's time at the event, replayed from the journal | TestReplayAfterReadsTheEventLogInKeyOrder, TestTcpReplaysAfterTheCollectorWasUnreachable; tests/41 "Every Block Allocation Is Recorded With Its Elements", "Events Replay After The TCP Collector Was Unreachable" |
| CGN-77 | rfc7011's header and sets, several collectors, the list in the committed tree | TestGoldenMessages, TestLoggingVerifierAndDecode; tests/41 "Templates Arrive Ahead Of The Data Over UDP And Over TCP" |
| CGN-78 | templates 256 and 257 to 259 with every mandatory element; consecutive blocks not consolidated (one record per block) | TestGoldenMessages; tests/41 "Every Block Allocation Is Recorded With Its Elements" |
| CGN-79 | natEvent 1, 2, 4, 5 never sent | tests/41 "No Session-Level Event Is Exported" |
| CGN-80 | natEvent 3 with natPoolID, 12 per address and protocol, 13 with natQuotaExceededEvent 3 and maxEntriesPerUser, each one per key per 10 s | TestUdpTemplatesAheadRefreshedAndSequence; tests/41 the three exhaustion cases |
| CGN-81 | the observation domain id in every header, the operator's | TestGoldenMessages; tests/41 "Configuration With Collectors Commits Over gNMI" |
| CGN-82 | version 10, export time, the sequence counting data records, the domain id | TestUdpTemplatesAheadRefreshedAndSequence; tests/41 "The Sequence Numbers Count Data Records Only" |
| CGN-83 | ids 256 to 260 per transport session, templates ahead of data | TestTcpReplaysAfterTheCollectorWasUnreachable; tests/41 "Templates Arrive Ahead Of The Data Over UDP And Over TCP" |
| CGN-84 | UDP: two copies before the first data record, the refresh at the interval, no withdrawal | TestUdpTemplatesAheadRefreshedAndSequence; tests/41 "Templates Arrive Ahead Of The Data Over UDP And Over TCP" |
| CGN-85 | deferred: SCTP, a collector that needs it (ADR 0062 point 17) | this document |
| CGN-86 | UDP messages at most 512 octets, the kernel's checksum, the sequence for loss detection | TestEveryEventKindHasItsTemplateAndUdpMessagesAreBounded, TestVariableLengthAndBounds; tests/41 "The Sequence Numbers Count Data Records Only" |
| CGN-87 | TCP: the exporter connects, the reconnect at the interval not more often, dropped records counted (the retention), the clean shutdown | TestTcpReplaysAfterTheCollectorWasUnreachable, TestExporterSurvivesJournalFailures, TestRetentionDropsAndCounts; tests/41 "Events Replay After The TCP Collector Was Unreachable", "Aged Events Are Dropped And Counted" |
| CGN-88 | the Veesix elements under PEN 66471 with the enterprise bit | TestGoldenMessages (the enterprise field specifier) |
| CGN-95 | the CGNAT profile, no session plugin, the static mappings through the same entity, in2out on the instance's routed interfaces | TestRenderStartupConfLaunchSettings, TestDataplaneProfileRefusedUnderACircuit, TestStaticMappingRunsOnTheInstancesRoutedInterfaces, TestStaticMappingReconciler; tests/42 "Both User Planes Restart Without The Session Plugins", "The Host Is Translated Both Ways With The Pinned Block Honoured"; the standalone scenarios |
| CGN-72 (the options record) | template 260 at the changing commit and daily | TestLoggingReconcilerConfiguresTheExporter, TestDeterministicRecordAtCommitAndDaily; tests/41 "The Configuration Record Is Exported At Commit" |
| v0 defect 15 | the record reaches a collector, at-least-once | tests/41 "Events Replay After The TCP Collector Was Unreachable" |
| v0 defect 16 (standalone) | the profile changes the plugin set and the UP translates without a session plugin | tests/42 "A Session Plugin Is Never Needed" |
| reading 2 | the group's advertised prefixes, advertise_only, no blackhole | TestGroupPrefixesIncludeAdvertised; tests/42 the switchover cases |

### As built (2026-11-24)

The plugin side is osvbng-vpp PR #40 (`plugins/cgnat` API 1.3: the
refusal event's `reason` and `protocol`, the session-limit refusal
raising it, `drop_unmapped` on the interface enable, the standalone
perf scenario), measured on both hardware hosts with the issue 1
method (release build, `WORKERS=4`, the final binary's run; the full
table with the 1.2, 1.1 and 1.0 figures in brackets and the reading
of every row: osvbng-vpp `plugins/cgnat/docs/PERF.md`). The osvbng side is
PR #471 (tests/41 and tests/42 on the final images; the earlier
suites were not rerun: Brandon moved the full lab cycle to the
release on 2026-11-24, see handoff.md).

| Path | Budget | hw-x520 | hw-mlx5 |
| --- | --- | --- | --- |
| forward, no pool programmed (the BNG baseline of the run) | - | 43.7 | 46.8 |
| standalone-forward: the routed path, no pool (ip4-input / ip4-lookup / ip4-rewrite / pg1-output) | - | 17.8 / 18.6 / 18.0 / 4.1 | 17.7 / 18.6 / 18.1 / 4.1 |
| standalone-in2out: the static mapping's session hit, the node over the BNG pass row | at most 80 over the forward | 118, plus 74 | 120, plus 73 |
| standalone-out2in (the BNG hit row beside) | inside the hit row | 72.9 (73.2) | 75.1 (75.3) |
| standalone-first-packet: the cold create on the routed interface | the create row's class (1000 cold, recorded over since 1.1) | 1050 | 1120 |
| no-qos: the second life without bng_qos, the routed path with the pool refused | the forward row unchanged | 17.8 / 18.7 / 18.2 / 4.1 | 17.7 / 18.6 / 18.2 / 4.1 |
| the issue 1 to 3 rows: in2out, out2in, ttl-pass, bypass, bypass-32, warm create | unchanged within noise | 116, 73.2, 45.3, 70.9, 96.6, 1830 | 116, 75.3, 46.1, 72.1, 97.8, 1990 |

Every budgeted row is inside its budget. The standalone nodes are the
BNG nodes doing the same work (nothing in the node asks which plugin
owns the circuit), and the path a translated packet takes is 40
clocks shorter without bng-ipoe-input and the encap node ahead and
behind it; ip4-input gains 8 for the feature arc's dispatch. The
create on the routed interface is the create row's class and is
recorded over its 1000 with the same decision as 1.1 (vbng #461 the
lever). The pass rows (ttl-pass, bypass, bypass-32) read four ways
across the four builds of 1.3 with the same source on their paths, by
up to 25 percent on a 40-clock row: the node function is large enough
that the compiler's placement of its cold blocks decides them; on the
final build they are at 1.2's figures. The structural lever is the
miss path out of the node function (vbng #461's table work is the
place), not another helper. The exporter is not on a packet path and
has no clocks row.

Readings settled while building, each marked "as built" where the
design text was changed:

- The configuration record goes to the collectors when they come. The
  pools reconcile before the collectors in the same commit (priority 0
  against 1), so a record written at the first commit found the event
  log off; the recorder keeps the pools of its last commit and which
  of them reached the export log, and the logging reconciler asks it
  to export after every configure (`Recorder.Export`, idempotent). A
  restart exports the record again, the new process having no memory
  of what reached a collector; tests/41's restart case counts it.
- A routed inside interface drops a source with no mapping. The
  plugin's rule since 1.0 passes an unmapped source (the NAT-less
  subscriber of an N:1 circuit), which on a translator's inside
  interface would have let a private source out to the core
  untranslated (tests/42's removed mapping found it). cgnat.api 1.3's
  `drop_unmapped` on the interface enable makes it the interface's
  rule, read on the owner table's miss alone; what the node itself
  receives still passes (the aggregation router's BGP to the member's
  own address); the driver sets it for the routed interfaces of an
  instance with static mappings and never for a circuit.
- An advertised-only default route is originated per neighbor
  (`neighbor X default-originate route-map <policy>`), not written as
  a network statement. The instance also learns a default (the core's,
  leaked in); a network statement for the same prefix wins best path
  over it (weight) and FRR then installs neither, which left the inside
  table with a drop default and every translated packet dropped
  (tests/42 found it after the import check was first turned off). The
  originated default carries the group's policy to the aggregation
  router and leaves what the member forwards by alone; a backup member
  without `advertise-when-backup` originates nothing. Any other
  advertised-only prefix stays a network statement with the import
  check off for the instance (neither a blackhole, which it has none
  of by design, nor a BGP-learned route satisfies the check).
- A DHCP REQUEST retransmitted after an install the core refused is
  admitted again. The IPoE frontend admitted a REQUEST only while no
  lease was bound; the refused install had bound the lease, so the
  retransmit committed the subscriber profile's defaults with no AAA
  behind them: tests/41's cgn-tiny loser came online with no NAT pool
  on its second attempt. The condition is now "nothing installed", the
  relay path's rule (TestRetransmitAfterRefusedInstallIsAdmittedAgain).
- The key store journals the forget before forgetting: a refused
  deletion kept a record a restart would have restored for a pool that
  was gone (TestPoolReconcilerProjectsToInstanceUPs).
- The sweep returns the deletions it made, not the candidates it
  found; the exporter's retention defaults to the day when the
  configuration left it unset.
- cgn-tiny's two subscribers ask together and whichever is second is
  refused: the suite names neither and reads the refusal from the
  counter and the record.
- The template messages' sequence is checked as "the data records
  before it" message by message, not as one value: the configuration
  record is a data record between the first copies and the refresh.
- The lab's core originates its default with `default-originate` and
  advertises nothing else; the aggregation router drops its management
  default. A static default on the core lost to the management
  network's kernel default and was never redistributed; the core's
  connected subnets, leaked to the inside instance and on to the
  aggregation router by both members, gave it an equal-cost path to
  the internet host through either member, so the group's default
  steered nothing; and the aggregation router's own management default
  (distance 0) beat the BGP default. tests/42's switchover found all
  three.
- containerlab's node named `host` gets no interface: in a link
  endpoint `host:ethN` is the box's own namespace. The node is
  `client`.
- `show node counters` cuts a reason at 35 characters; the suite
  matches the counter by the prefix it prints.
- Robot's variable names are case-insensitive: `${COLLECTOR}` (the
  script) was `${collector}` (the container) and the listener never
  started; `pgrep -f` on a pattern matches the shell carrying the
  pattern (`[i]pfix-collector.py`), and a wait loop doing the same
  never ends (two hours of this session).
- The unit tests' event times are relative to now: a fixed stamp
  inside the hour's retention stopped being inside it at ten o'clock.

## The per-worker open-addressing session tables (issue #461; ADR 0064, amending ADR 0062 point 5)

### The problem

The create row (the first packet of a flow on its owner) is the one
budget row the plugin has never met: 897 and 956 clocks cold on the
hardware hosts in 1.0 against the 400 written, 1870 and 2040 with a
million sessions held on the worker; amended on 2026-11-21 to at most
1000 cold and 2100 at a million, the cold row has read over the 1000
since 1.1 (1030, 1100; 946 and 1000 on the final 1.3 build, 1050 and
1120 on the routed interface). The hit rows are inside their budgets.
The create pays two `bihash_16_8` adds and the lazy expiry's two
deletes, each a bucket word, a bucket lock and a key-value page on
lines the worker last touched a million sessions ago, for a table
nobody but the owner ever reads. This section replaces the two
session tables with the per-worker open-addressing table ADR 0064
decides and brings the row back inside one figure.

### The table (osvbng-vpp `plugins/cgnat/cgnat_table.h`)

One `cgnat_table_t` per worker per direction (`in2out_table`,
`out2in_table` in `cgnat_per_thread_t`, the bihashes gone), an array
of 32-byte slots two to a cache line:

| Field | Bytes | Holds |
| --- | --- | --- |
| `key[2]` | 16 | the inside 6-tuple (`cgnat_in2out_key`) or the outside 5-tuple (`cgnat_out2in_key`), unchanged |
| `value` | 8 | the pool index in the high word, the session index in the low (`cgnat_session_value`) |
| `hash` | 4 | the key's crc32c, kept so a backward shift needs no rehash of the entries it moves |
| `used` | 4 | nonzero while the slot holds an entry; a zero slot is empty |

The hash is `clib_crc32c` over the sixteen key bytes, what
`clib_bihash_hash_16_8` computes; the home slot is the hash masked to
the table's size, a power of two at least twice the capacity it
serves. Lookup probes from the home slot until the key or an empty
slot; add probes to the first empty slot; delete finds the slot and
shifts back every following entry whose home lies outside the gap
(Knuth's algorithm R, the linear-probing deletion that leaves no
tombstones), so the table never degrades and is never rebuilt for its
own sake. The node prefetches the next packet's home line as it
prefetched the bihash bucket (`cgnat_table_prefetch`); a probe that
runs past the line's second slot reads the adjacent line, which the
hardware's adjacent-line prefetch brings in most cases.

The memory is `clib_mem_vm_alloc`'s anonymous mapping, zero from the
kernel, with transparent huge pages asked for (a random slot in a
table of tens of megabytes is a TLB miss on 4 KB pages) and every
page written at init under the pool change's barrier: left to its
first touch, as the bihash arena is, the kernel's page fault landed
on the cold create row (1180 clocks on the dev box against the
bihash's 912, the first build of this section; "As built" below), so
the pass is paid once per pool change instead. 64 MB a table at a
million sessions of capacity, 128 MB for both, against the 2 GB the
four bihashes populated at a million flows.

### The sizing

The capacity a worker's tables serve is the sum of the worker's shares
of every pool's `max-sessions`, the same shares `cgnat_pool_per_thread_t`
is sized to (`cgnat_tables_resize_thread`, called from the three paths
that change a worker's pools, all under the barrier the pool path takes
and counts: `cgnat_pool_init_thread` at a pool's create,
`cgnat_pool_free_thread` at its delete, `cgnat_pool_resize` at a
`max-sessions` change). When the summed capacity moves the two tables
are made again at their new size and the live sessions of the worker's
other pools reinserted from their own fields (a session carries both
keys' fields), the old mappings unmapped: bounded by the summed
capacity, one shot per change, no new barrier. A create is refused at
the pool's per-worker capacity before any slot is written
(`cgnat_session_create`), so a table at twice the summed capacity is
never more than half full and an add always finds an empty slot.

The startup knob `cgnat { max-sessions }` keeps sizing the EIM and
reverse bihash tables, which stay: one entry per inside endpoint, hot
at any flow count.

### The create's order

The four table lines of a create are prefetched before the work that
does not need them (`in2out_slow`, `out2in_slow`, `cgnat_session.h`):

1. The lazy expiry reads the protocol list's oldest session and, when
   its timer has run out, prefetches that session's two slots
   (`cgnat_session_prefetch_slots`) instead of freeing it at once.
2. The EIM entry is resolved (the keyed port), and with the outside
   port known the new flow's out2in home slot is prefetched; its in2out
   slot was prefetched a packet ahead by the node.
3. The expired session is freed (its two slots now on their way or
   in cache), then the session is created and its two entries added.

Nothing else on the create moves: the limits, the rate bucket, the TCP
state, the hairpin decision and the lists are as the earlier sections
describe them.

### The measurement (ADR 0060 point 10's method)

The scenarios are the first section's; the rows this work moves are
first-packet, first-packet-warm, first-packet-range and the standalone
create, with the hit rows (in2out, out2in, in2out-1k, in2out-many,
out2in-1k) and pool-flap read for a regression. The development cycle
measures on the dev box relative to the 1.3 column (first-packet 870,
first-packet-warm 1480, in2out-many 242 at 200000 flows); the hardware
rows are the release cycle's (ADR 0063), read from hw.yml's perf job.

The budget (ADR 0062 point 6, as ADR 0064 restores it):

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| the first packet of a flow (the create on the owner), cold and with a million sessions held per worker | at most 1000, one figure |
| in2out and out2in on the owner, session hit | unchanged: at most 80 over the forward |
| in2out-many: a million flows on the owner | not above the 1.3 row |
| pool-flap: the pool deleted and re-added under in2out | one barrier per change, the tables remade inside it |
| memory, the two tables at a million sessions of capacity | 128 MB per worker, populated as held |

### Resilience contract (rule 10)

Unchanged from the first section: the tables are the owner's working
state and project nothing; a backup member holds every mapping and no
session, and after a switchover a flow's first packet on the new
active creates its session with the keyed port (ADR 0062 point 7)
into a table sized the same way from the same pool `max-sessions`. A
pool change on every member remakes every member's tables under its
own barrier.

### No-lock-in answers (rule 9)

The table is the plugin's own structure behind the plugin's own
lookups; the control plane, the contract and the API see nothing of
it (cgnat.api stays at 1.3). A second access protocol, a second
transport and a non-VPP user plane are unaffected; no policy is in it.

### Ledger mapping (CGN rows, research/cgnat.md)

| Row | Where | Test |
| --- | --- | --- |
| CGN-92, CGN-93 (no lock, no barrier on a churning path) | the owner's own table, written and read by one thread; the remake under the pool path's existing barrier | the perf rig's churn and pool-flap rows, the barrier count |
| CGN-98 (the budget rows) | the create row | the perf rig's first-packet rows |

### As built (2026-11-25)

The plugin side is osvbng-vpp PR #41 (`plugins/cgnat/cgnat_table.h` and
the tables in `cgnat_per_thread_t`, cgnat.api unchanged at 1.3),
measured on the dev box against the 1.3 plugin built in the same tree
and run after it (`WORKERS=4 MEASURE_SECONDS=3 SESSIONS_MANY=200000
SESSIONS_FIRST=200000`, release build; the full rows and the reading:
osvbng-vpp `plugins/cgnat/docs/PERF.md`, "The session tables"). The
hardware rows are the release cycle's (ADR 0063: hw.yml's perf job on
the next `v*` tag), as the measurement paragraph above says; the
budget row carries ADR 0064's one figure from this session and the
release's run is what reads against it.

| Path | 1.3 | this build |
| --- | --- | --- |
| the create, cold tables (first-packet) | 912 | 621 |
| the create with 200000 sessions held (first-packet-warm) | 1510 | 834 |
| the create on a range of sixteen block sizes | 874 | 619 |
| in2out / out2in on the owner, session hit | 75.2 / 51.1 | 68.5 / 47.1 |
| in2out at a thousand / 200000 flows | 77.2 / 228 | 70.6 / 202 |
| the handoff's owner pass, in2out / out2in | 75.5 / 47.3 | 68.5 / 45.7 |
| rtt at 1 pps, median / max microseconds | 25 / 45 | 26 / 45 |
| pool-flap, the barrier count over three flaps | 17 | 17 |
| churn, 1000 mappings up and down five times | 14 ms | 14 ms |

Readings settled while building, each marked "as built" where the
design text was changed:

- The pages are written at init, not left to their first touch. The
  first build of the tables followed the bihash arena (zero pages
  populated on first touch) and the cold create read 1180 against the
  bihash's 912, the warm row already at 845: a cold run's first
  touches land on every page of a table whose home slots the hash
  scatters, and each was the kernel's page fault on the create row.
  `cgnat_table_init` writes every page under the pool change's
  barrier (64 MB a table at a million sessions of capacity) and asks
  for transparent huge pages; the cold row went to 621. ADR 0064
  point 3 and "The table" above carry the correction.
- The remake stays under the pool change's barrier. The pool API
  handlers run under the framework's barrier by design (the plugin's
  comment at `cgnat_api_init`: the mapping paths are mp safe, the pool
  paths keep the barrier they take anyway), so a prepare step ahead of
  the barrier would have gained the CLI path alone; the init pass is
  the pool change's one-shot cost and the pool-flap row's barrier
  count is unchanged.
- An expired session freed on the out2in create may be the reverse
  entry's last: the create re-reads the entry after the free and
  drops the packet as "no inside flow holds the port" when it is gone,
  as a packet to a port no flow holds is dropped (rfc5382 REQ-4 a's
  reading). On the in2out create the entry is found again or taken
  fresh after the frees, so an expired session's port is the one its
  flow's successor is given, as before.
- `show cgnat workers` prints each worker's table entries, slots and
  the capacity they serve, which is how the lab read the new tables
  (210000 for tests/36's two pools on one thread).
- The lab: tests/36-cgnat-ipoe on the images from the build, 17 of
  17, the development cycle's one suite for the plugin (ADR 0063);
  every other suite is the nightly's.

## The port space per protocol (issue #610; ADR 0062's amendment of 2026-12-06)

### The problem

tests/41 was red about one run in ten on a stream flow that received
nothing. Two causes, found by repeating the failing step on a standing
lab instead of the suite (a session stopped and started with a stream
reset every twenty seconds showed the first on the second try):

- A switchover: a subscriber's UDP and TCP flow whose keyed slots
  coincided shared one bitmap, took their ports in arrival order and
  held each other's port number on the new member (ADR 0062 point 7's
  bound, hit by the suites' own two streams).
- A session's return: bngblaster's downstream NAT flow kept the port of
  the block the session held before, an oracle race at the stream
  reset, not the product's. Beside it the returned session's new block
  had every port resting, which is the product's.

### What changed

- osvbng-vpp `plugins/cgnat`: a block's `in_use` bitmap and `rest_until`
  ring are vectors of three times the block's ports, indexed by
  `cgnat_port_index (n_ports, proto, slot)`; `cgnat_port_take` and
  `cgnat_port_release` take the protocol. The rest ring is whole
  seconds in a `u32` (`cgnat_rest_deadline`), so the three rings cost
  one and a half times the one `f64` ring they replace. Nothing on the
  hit path changed: the bitmap is touched by a create and a free only.
  This supersedes the sentences above that describe one bitmap per
  block, and the "As built" note that in tests/36's block of sixteen
  the udp and tcp streams' first choices may coincide: they no longer
  contend, and the dataplane restart case asserts every flow.
- The driver (`internal/dataplane/vpp/nat.go`): `natEver` forgets a
  mapping's id when the CP deletes the mapping, so a returning
  session's block is free at once and only a re-assert after a
  dataplane restart rests (TestNatMappingDoesNotRestAfterItsDeletion).
- `Reset Streams` (tests/bngblaster.robot) stops the upstream flows
  across the reset and starts them again, so every downstream NAT flow
  rebuilds its packet from the source its upstream flow learns next.
- tests/36 "Flows Of One Protocol That Share A First Slot May Exchange
  Ports On The New Member And No Other Flow Moves" states the bound
  that remains.

### Resilience contract (rule 10)

Unchanged in what is projected: both members hold the mapping and its
blocks and compute the same keyed slot. What a switchover keeps is now
every flow that is alone on its keyed slot within its protocol, in
both directions; flows of one protocol that share a slot may exchange
ports, the bound the tests/36 case states. Nothing here is specific to
an access protocol.

### No-lock-in answers (rule 9)

A second access protocol, a second transport and a non-VPP UP are
untouched: the contract carries blocks as port ranges and says nothing
of a bitmap. No policy is hardcoded: the per-protocol port space is
the meaning of a port, not a choice an operator makes.
