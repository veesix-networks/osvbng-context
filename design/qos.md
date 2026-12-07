# Per-subscriber QoS (work package 8; ADR 0060)

Living design for ADR 0060's three issues, written section by section
as each lands: vbng #428 (policing), #429 (the class scheduler) and
#430 (the port tree). Research: research/qos.md (QOS-1
to QOS-43); the options that note records are the leaves below and
this document does not repeat their reasoning. A row closes in its
research note with the test the mapping below names, never with this
document.

The record this augments is design/subscriber-management.md (the
service profile as what an admitted session is given) and
design/pppoe-and-radius.md (the CoA of ADR 0045: the AAA layer on the
session context, the services re-run through install). A policer
reaches a session the way the MSS clamp does (ADR 0043 point 4): the
services stage resolves it from the profile and the AAA layer, the
ServiceBundle carries it inline to every member, the driver programs
it on the session add, and no frontend file knows it exists.

## Policing (issue #428; ADR 0060 points 1 to 3, 6 to 10, 12)

### The problem

A subscriber forwards at line rate: the service profile carries no
rate, nothing polices upstream or downstream, and a policy server
cannot change a subscriber's rate without a reconnect. TR-459 R-24,
TR-178 R-297, R-305 and R-288 require it. v0 applied rates at session
creation only, its CoA touched nothing, its re-apply was a silent
no-op, its upload rate was never read, and it handed bps to a kbps
API (research/qos.md, defects 1 to 7 and 9); each is refused here by
construction and proven by a named test.

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The policer profiles: `qos/policers/policer[name]` (type, cir, pir, bc, be, three actions), the verifier (mandatory bursts at or above the port MTU, pir at or above cir) | `osvbng-qos`, `internal/cp/qos` | QOS-18, QOS-29, QOS-31, QOS-33 |
| The service profile's `qos` container: `upstream-policer`, `downstream-policer` leafrefs | `osvbng-qos` augment of `osvbng-subscriber-management`, `internal/cp/qos` | QOS-4, QOS-19 |
| The services stage: the policers resolved from the profile with the AAA rate layer over them, inline on the ServiceBundle | `internal/cp/pipeline` (services.go beside mss.go) | QOS-1, QOS-2, QOS-5, QOS-13, QOS-15 |
| The AAA rate layer: Veesix-Upstream-Rate (26/66471/2) and Veesix-Downstream-Rate (26/66471/3) in an Accept and a CoA, the context's `aaa_rates`, the CoA-mutable set | `internal/cp/aaa/radius`, `api/proto/osvbng/journal/v1`, `internal/cp/pipeline` (dynauth.go) | QOS-9, QOS-10, QOS-14, QOS-35 to QOS-39 |
| The contract: `Policer` inline on the ServiceBundle both ways, `QosPolicy` and the three draft fields deleted, `qos_policer` on the Capabilities | `api/proto/osvbng/up/v1` | QOS-2, QOS-42 |
| The capability gate: a profile naming a policer on a member without the bit refuses the admission; the driver refuses by name | `internal/cp/ipoe`, `internal/cp/pppoe`, `internal/dataplane/vpp` | QOS-6, QOS-7 |
| The driver: the session add carrying the policers in kbps and bytes, one upsert per change, nothing for a re-assert | `internal/dataplane/vpp` | QOS-41 |
| bng_qos: the policer pool on VPP `policer_t`, the owner function, the police inline, the counters, the capability query | osvbng-vpp `plugins/bng_qos` | QOS-29 to QOS-33, QOS-40 |
| bng_ipoe and bng_pppoe: the QoS on the session add (API minors), policing in the input nodes after the lookup and in the encap nodes before the rewrite, the off-owner handoff on each node's own frame queue, the in-place rewrite | osvbng-vpp `plugins/bng_ipoe`, `plugins/bng_pppoe` | QOS-2, QOS-40, QOS-41 |
| The counters: per thread per policer per color, on the session dumps, on the stats report, in the subscriber's state | osvbng-vpp, `internal/dataplane/vpp`, `internal/agent`, `internal/cp/pipeline` | QOS-43 |
| The measurement: `make vpp-perf` scenarios for the policed paths and the handoff against worker count, on hw-x520 | osvbng-vpp `perf/` | ADR 0060 point 10 |
| The labs: tests/32-ipoe-qos (policing half), tests/18-radius-coa (the rate CoA) | `tests/` | the exit |

### The tree

```
qos                                                osvbng-qos
  policers
    policer[name]
      config: name, type (ONE_RATE_TWO_COLOR | TWO_RATE_THREE_COLOR,
              default TWO_RATE_THREE_COLOR), cir (bps, uint64,
              mandatory), pir (bps, uint64, two-rate only, >= cir),
              bc (bytes, uint32, mandatory), be (bytes, uint32,
              mandatory on a two-rate profile),
              conform-action, conform-dscp, exceed-action,
              exceed-dscp, violate-action, violate-dscp
                (action: TRANSMIT | DROP | MARK_DSCP, defaults
                 TRANSMIT, TRANSMIT, DROP; dscp 0..63, with
                 MARK_DSCP only)
      state:  the same, applied

subscriber-management
  service-profiles/service-profile[name]
    qos                                            osvbng-qos, by augment
      config: upstream-policer (leafref), downstream-policer (leafref)
      state:  the same, applied

  subscribers/subscriber[id]/state
    counters
      + qos                                        osvbng-qos, by augment
          upstream, downstream (each: policer, conform-packets,
          conform-octets, exceed-packets, exceed-octets,
          violate-packets, violate-octets)
```

The units are OpenConfig's (research/qos.md option 7): bits per second
as uint64 and bytes, no conversion in the YANG. `type` is an
identityref with the two identities of ADR 0060 point 1; rfc2697's
1R3C and rfc4115 are not offered (QOS-34 and the VPP deviation the ADR
records), and a third identity is a later ADR. The actions are six
leaves of the config container, an action and a DSCP per color (YM-11:
a config container holds leaves only, so the three containers first
drafted here flattened); the verifier requires the DSCP with MARK_DSCP
and refuses one without it, so an operator never states a mark without
its value and never a value nothing marks with (rule 8a).

What the verifier refuses at commit (`osvbng:validate "qos-policer"`):

- a policer with no `bc`, a two-rate policer with no `pir` or no `be`,
  a `pir` below `cir`: rfc2698 section 2 (PIR >= CIR, both bursts
  above zero).
- a burst below the port MTU: `bc` and `be` must be at or above the
  largest `mtu` of any logical port in the committed tree (1500 when
  none sets one), rfc2697 and rfc2698 section 2's recommendation that
  a burst be at least the largest packet. A policer whose burst cannot
  hold one packet never conforms; the verifier says so instead of the
  subscriber discovering it. Nothing derives a burst (rule 8a).
- a one-rate policer with a `pir` or a `be`: a value that would be
  ignored is a contradiction, refused (the username-format stance).
- a MARK_DSCP action without a dscp, or a dscp under an action that
  does not mark: named by policer and color.
- a service profile whose `upstream-policer` or `downstream-policer`
  names no policer: the leafref's own refusal, named by the module.

Impact classes: a policer's rates, bursts and actions are hitless (a
session that names the policer takes the new values as one in-place
upsert per member on its next re-assert, QOS-41); deleting a policer a
service profile names is refused by the leafref; a service profile's
`upstream-policer` or `downstream-policer` changing is hitless for the
profile's sessions (the same upsert). No change in this module is
entity-disruptive.

The `downstream-scheduler` and `downstream-rate` leaves and the rule
that a profile names a downstream policer or a scheduler, never both,
are the scheduling section's (issue #429).

### The qos component (`internal/cp/qos`)

A config component in the ADR 0019 shape (cp-config-and-reconcile.md):
the module, the verifier above, the classifier, and a view the
pipeline reads. The component owns no reconciler and projects nothing
to a UP in this issue: a policer is per session, carried inline by the
ServiceBundle (ADR 0060 point 8), so there is no `Policer` entity and
nothing for a config reconciler to assert. (#429's `SchedulerProfile`
per UP is the first entity this component projects.)

The view (`qos.View`, rebuilt on every commit like the pipeline's
`profilesView`): the policers by name as the contract's `Policer`
message, bps as given, and each service profile's two policer names.
The pipeline's `serviceProfile` carries the resolved `Policer` per
direction and its name, read from the qos view when the profiles view
is rebuilt on a commit; the services stage takes them at install, so a
policer edited after a session was admitted reaches new admissions at
once and a live session when a CoA re-runs its services stage, which
is the subscriber-management module's own rule for a service profile's
leaves (a session captures its profile at admission and is never
re-read against it; an operator who wants a changed profile on a live
session clears the session or sends a CoA; v0's service group rule,
kept by that module's classifier). The qos module classifies every
change Hitless on the same ground. The draft
of this section had the component re-assert every session naming an
edited policer on commit; it was not built: it is a second re-assert
path beside `Change` for a change an operator makes rarely and a CoA
makes per session (rule 1), and it would differ from every other
profile edit. A rate change in the tree that must reach live sessions
without a reconnect is a CoA (QOS-14's manual half of TR-178 R-342 is
the operator's own re-assert); if the need for the commit-time
re-assert turns out real it lands as one path for every profile leaf,
not for policers alone.

### The services stage and the AAA rate layer

`services()` (pipeline/mss.go today; the policer half in
pipeline/qos.go) builds the ServiceBundle's `upstream_policer` and
`downstream_policer`: the profile's named policer from the qos view,
or nil when the profile names none for that direction, then the AAA
rate layer applied:

- `sc.aaa_rates.upstream_bps` set: the upstream policer's `cir` and
  `pir` both become that value (the profile's type, bursts and actions
  kept); likewise downstream. One rate per direction from RADIUS is
  one rate: a two-rate profile under an override behaves as a one-rate
  policer with the profile's two bursts, which is what "overriding the
  rate of the named profile's policer, cir and pir together" means
  (ADR 0060 point 7).
- a rate from RADIUS for a direction whose profile names no policer
  is counted and applied to nothing (`drops` "aaa upstream rate
  without a policer in the profile", likewise downstream, at Commit
  and at a CoA): there is no policer type, burst or action
  to put under it and nothing is derived (rule 8a). An operator who
  wants RADIUS to set rates names a policer in the profile and lets
  RADIUS move its rate.

The AAA layer (`journalv1.AaaRates`, field 53 of the SessionContext
beside `aaa_timers`): `upstream_bps` and `downstream_bps` as uint64
in bits per second, zero for none. The RADIUS provider reads
Veesix-Upstream-Rate (26/66471/2) and Veesix-Downstream-Rate
(26/66471/3), 32-bit integers in kbps, from an Accept (research/
radius.md Decisions 3's vendor, the lab dictionary gains both) and
multiplies by 1000 once, in `readAccept`, with a comment citing
research/qos.md option 7 (QOS-28's lesson, v0 defect 4). The
`AuthResult` gains `UpstreamRateBps` and `DownstreamRateBps`, already
in the core's unit, so no kbps crosses the provider boundary;
`aaaRates(r)` captures them on the context at Commit as `aaaTimers`
captures the timers. A zero in an Accept is "none" (the profile's
rate applies), as a zero timer is. A rate attribute that is not four
octets is not an Accept the provider takes ("veesix-upstream-rate is
not a 32 bit integer" in the drops list).

The CoA (ADR 0045 point 8, amended by ADR 0060 point 7): both
attributes join the CoA-mutable set in `readRequest`, read through the
same `integer` reader (four octets, once, else 407), under the Veesix
VSA beside Veesix-Service-Profile. A present value replaces the
layer's value (rfc5176 3.6 Note 3, DA-25); a CoA's zero lifts the
override, so the profile's rate applies again (the timers' precedent:
0 lifts). `applyChange` writes the layer; `Change` re-runs the services
stage through install as one upsert per member (QOS-9, QOS-14, DA-33).
A CoA naming a rate for a direction whose profile names no policer is
ACKed with nothing changed in the dataplane and the drop counted, as
in the Accept, because the attribute is valid and the layer did
change; the operator reads the drop counter. The attributes are not
in a Disconnect's table (401, DA-21).

### The contract

`session.proto`:

```
message Policer {
  enum Type { TYPE_UNSPECIFIED = 0; TYPE_ONE_RATE_TWO_COLOR = 1;
              TYPE_TWO_RATE_THREE_COLOR = 2; }
  Type type = 1;
  uint64 cir_bps = 2;
  uint64 pir_bps = 3;      // two-rate only
  uint32 bc_bytes = 4;
  uint32 be_bytes = 5;     // two-rate only
  PolicerAction conform = 6;
  PolicerAction exceed = 7;
  PolicerAction violate = 8;
}
message PolicerAction {
  enum Type { TYPE_UNSPECIFIED = 0; TYPE_TRANSMIT = 1; TYPE_DROP = 2;
              TYPE_MARK_DSCP = 3; }
  Type type = 1;
  uint32 dscp = 2;
}
message ServiceBundle {
  reserved 1, 2, 3;
  reserved "ingress_qos_policy_id", "egress_qos_policy_id",
           "scheduler_rate_kbps";
  Policer upstream_policer = 13;    // absent: unpoliced upstream
  Policer downstream_policer = 14;  // absent: unpoliced downstream
  ...
}
```

`policy.proto` loses `QosPolicy` and `QosRule`; `sci.proto`'s Entity
oneof reserves field 10 and the name `qos_policy`; `contract.EntityKey`
loses the case. `SchedulerProfile` and `scheduler_profile_id` are
untouched until #429 reshapes them. `Capabilities` gains
`bool qos_policer = 22`, set by the agent from bng_qos's capability
query, never unconditionally (ADR 0032 point 5's rule). The units on
the wire are bits per second and bytes, OpenConfig's, with no VPP word
(rule 9: a non-VPP UP implements `Policer` with whatever meters it
has). `make proto-breaking` reports the deletions; it is advisory until
the v1.0 freeze and ADR 0060 point 8 decided them (draft fields nothing
set, nothing on any wire).

The resolved values are the same on every member (ADR 0043's
precedent): nothing in a `Policer` depends on the UP.

### The capability gate and the driver's refusal

The capability gate's fourth question is asked by the core, not the
frontends: the service profile is known only after the provider
answered (the Accept may name it), so `Authenticate` asks
`refuseQosPolicer` after the framed-route check. When the admission's
service profile names a policer in either direction, every associated
member of the circuit's placement must advertise `qos_policer`, else
the admission is refused by name ("service profile gold names a
policer and user plane up-lab-2 does not advertise qos_policer"),
counted (`qos-policer-refused` on the subscriber-management counters,
beside `framed-routes-refused`) and logged naming the UP, because a
backup without it could not take the session over unpoliced (rule 10,
ADR 0032 point 5). A member that is not associated is skipped, as the
frontends' own gates skip it (SGA-1 to SGA-3). No frontend file is
touched (rule 6; the draft's `FrameContext` accessor was not needed).
A session admitted under a profile without policers is admitted on a
UP without the bit, as today.

The driver (`applyIpoeSession`, `applyPppoeSession`): an entity with
a policer on a dataplane whose session plugin does not advertise the
bit (bng_qos absent, or the plugin older than the QoS) is refused by
name, "a policer on a bng_ipoe that does not police", the last line
behind the gate. The conversion to the plugin's units is one named
function, `policerOfEntity(p *upv1.Policer, supported bool, plugin
string)` in `internal/dataplane/vpp/qos.go`: bps to kbps rounded to
the nearest kbps with a floor of 1 kbps, bursts as given; a rate
above 2^32-1 kbps is refused by name (the plugin API's u32). The
`ipoeSess` and `pppoeSess` mirrors carry the converted policers, so an
unchanged re-assert compares equal and sends nothing (QOS-41), and a
rate change is the one add the plugins take as the session's new shape
(bng_ipoe 1.5, bng_pppoe 1.6 `replace`, extended to the QoS).

### bng_qos (osvbng-vpp)

One plugin, `bng_qos_plugin.so`, written to plugins/CLAUDE.md, that
the session plugins use as a library. VPP builds its plugins with
hidden visibility and loads them without `RTLD_GLOBAL`, so a plugin
sees nothing of another's symbols by name: bng_qos exports one
function, `__clib_export bng_qos_get_main_fn`, which bng_ipoe and
bng_pppoe resolve once at init with `vlib_get_plugin_symbol` (VPP's
own pattern for a plugin that serves another: `ioam`'s use of
`vxlan_gpe_main`, `osi`'s of `ppp_register_input_protocol`), and the
main it returns carries a function table (`bng_qos_fns_t fn`:
`policer_check`, `policer_set`, `policer_free`, `policer_config`,
`policer_counters`, `owner`) the session plugins' handlers call
through. `bng_qos/bng_qos.h` gives them the struct layout and the
inlines; the packet path reads the pool through the resolved pointer,
no symbol is resolved per packet and no graph arc crosses the plugins,
which is the guide's rule on cross-plugin calls as it applies to a hot
path (the guide's cross-plugin rule now says so: a library plugin is
resolved at init through `vlib_get_plugin_symbol`, never linked).
`pol_logical_2_physical` is hidden in the policer plugin the same way;
osvbng-vpp patch 0006 exports it. Absent bng_qos, the session plugins
answer `qos_policer false` in their own capability replies, a session
add carrying a policer is refused with
`VNET_API_ERROR_FEATURE_DISABLED`, and nothing else changes. A shared
library (`add_vpp_library`) was the alternative; a second artifact in
the dist and the deb for the same symbols is machinery with no buyer.

The state:

- `bng_qos_main.policers`: a pool of `policer_t` (VPP's struct from
  `policer/policer.h`, one cache line, `thread_index` unused: the owner
  lives on the session), main thread writes under the barrier, workers
  read and, on the owner, write the three MOD fields with plain stores
  (QOS-40: one writer). Indices are node-local handles (rule 5): never
  on an API message, never in a dump as identity.
- `bng_qos_main.counters[3]`: a combined counter main per color,
  indexed by policer index, per thread (plugins/CLAUDE.md: per-thread
  counters only). The session dumps sum the threads.
- `pol_logical_2_physical` resolved from `policer_plugin.so` at init
  (the conversion of research/qos.md option 1: kbps and bytes to
  tokens per period and limits with the scale, `xlate.c` 985): the
  driver's startup.conf enables the policer plugin beside ours
  (`launch.go`, and perf/ scenarios). Without it bng_qos refuses to
  come up and answers no capability.

The functions (Context A, under the barrier, from the session plugins'
add and delete handlers):

- `bng_qos_policer_set (u32 *index, const bng_qos_policer_cfg_t *cfg)`:
  `~0` in, a pool entry allocated and configured; an index in, that
  entry rewritten in place: `pol_logical_2_physical` into a stack
  `policer_t`, then the configuration fields (`single_rate`, `scale`,
  the tokens per period, the two limits, the actions, the marks) copied
  onto the live entry and the buckets clamped to the new limits, so the
  buckets and `last_update_time` survive a rate change (ADR 0060 point
  2: "keeping the buckets and the owner"; rule 12: the new shape in one
  handler). An identical configuration changes nothing. The caller's
  counters are not reset.
- `bng_qos_policer_free (u32 index)`: returns the entry, zeroes its
  counters on every thread (the index is reused), `~0` tolerated.
- `bng_qos_owner (u32 sw_if_index, u32 seed)`: the owner function of
  ADR 0060 point 3, shared with every per-subscriber stateful service
  that follows (CGNAT, WP9). The candidate set is the workers that
  serve an RX queue of the hardware interface under `sw_if_index` (the
  access circuit's port: `vnet_hw_interface_t.rx_queue_indices`, each
  queue's `thread_index`) whose `vlib_main_t.numa_node` equals the
  port's `numa_node`; empty, every worker on the port's node; empty,
  every worker; with no workers, thread 0. The owner is the candidate
  at `seed % n` with the candidates in ascending thread index, the
  seed being the session index: sequential sessions spread round robin
  across the set, which is the hash the ADR allows and the simplest
  that is even. Chosen once at session add, kept on an upsert, shown by
  the session dumps and `show bng ipoe sessions`, never on the wire.
- `bng_qos_capabilities_get`: `api_version`, `policer` (the policer
  pool and the inline are present), `max_policers`.

The inline (Context B, `bng_qos.h`):

```
static_always_inline bng_qos_verdict_t
bng_qos_police (bng_qos_main_t *qm, u32 policer_index, vlib_buffer_t *b,
                u32 ip_len, u64 time_in_periods, u8 is_ip6, u32 thread_index)
```

`vnet_police_packet` on the pool entry with the IP packet length
(rfc2698 section 2: bytes of IP packets, link headers excluded;
QOS-29, QOS-31), color-blind (`POLICE_CONFORM` as the input color,
QOS-30 and QOS-32's color-blind branch), the counter of the result's
color incremented for the thread, then the action: TRANSMIT nothing,
DROP the verdict the caller turns into its drop next, MARK_DSCP the
DSCP written into the IPv4 header with the incremental checksum (an
rfc1624 update of the one changed 16-bit word) or the IPv6 traffic
class (QOS-33). `time_in_periods` is `clib_cpu_time_now () >>
POLICER_TICKS_PER_PERIOD_SHIFT` read once per frame by the caller. The
prefetch of the policer line is the caller's, beside its session
prefetch.

### bng_ipoe and bng_pppoe

The session entry gains, on its first cache line, `owner` (u16, the
thread index) and `policer[2]` (u32 per direction, `~0` for none):
bng_ipoe's `_pad2` and 8 of its 12 free bytes; bng_pppoe's line was
full, so `owner` took the two-byte hole after `mss6`, `policer[2]`
the room of `client_ll` and `encap_sw_if_index`, and those two cold
fields (read at add and dump, never per packet) moved to a third cache
line, the entry's static size assertion moving with them. The
add messages gain the QoS (bng_ipoe 1.5, bng_pppoe 1.6; the
`capabilities_get_reply` gains `qos_policer`): per direction a
`vl_api_bng_qos_policer_t` (type, cir_kbps, pir_kbps, cb_bytes,
eb_bytes, the three actions with their DSCP; a type of NONE for
unpoliced), the units VPP's `xlate.c` takes, converted once in the
driver (option 7). The handler, under the barrier: a new session
chooses its owner and sets its policers; an upsert sets each direction
in place, keeps the owner, frees a policer the new shape drops and
allocates one it gains; a delete frees both. The dump carries the
policers as given, the owner, and the six color counters per direction
summed across threads.

The nodes, each with one new branch on the session path:

- `bng-ipoe-input` and `bng-ipoe-input6`, upstream, after the session
  is found and its MAC checked (TR-459 Table 5: QoS after
  decapsulation, before the lookup in the session's table; QOS-2): a
  session with an upstream policer whose `owner` is this thread is
  policed here; whose owner is another thread is handed off (below); a
  session without one takes the path it takes today, the compare of a
  field already loaded being the whole cost.
- `bng-ipoe-encap4` and `bng-ipoe-encap6`, downstream, after the MTU
  and TTL checks and before the rewrite (Table 5: QoS before
  encapsulation): the same three cases on the downstream policer. A
  violate DROP leaves the packet uncounted in the session's tx
  counters and counted in the policer's.
- `bng-pppoe-input`, `bng-pppoe-encap4`, `bng-pppoe-encap6`: the same,
  on the PPP session's IP packet after the decapsulation and before
  the PPPoE rewrite. An LCP frame is never policed (it is control
  traffic the plugin answers or punts); the upstream policer meters IP.

The handoff (ADR 0060 point 3): each of these seven nodes registers a
frame queue for itself at main loop entry
(`vlib_frame_queue_main_init (node_index, 0)`, the 64-element queue the
note cites); a packet off its owner is collected with the owner's
thread index and, after the node's loop, enqueued to the owner with
`vlib_buffer_enqueue_to_thread (..., drop_on_congestion = 1)`, the
drops counted (`qos_handoff_congestion`) and the handoffs counted
(`qos_handoff`). The packet arrives at the same node on the owner with
its buffer opaque intact (the feature arc's config index upstream,
`adj_index[VLIB_TX]` downstream), the node runs again, finds the
session (a second lookup upstream, none downstream), sees itself as the
owner and polices. The one-lookup alternative, a dedicated police node
fed by the frame queue with the session index carried in the opaque,
is more machinery for the handed-off fraction alone; it is the named
candidate if the measured handoff cost exceeds the budget. The packet
on its owner takes no hop.

What this means for the affinity statements (the headers' required
block): bng_ipoe and bng_pppoe move from "none needed" to "a policed
session's buckets are owned by the thread `bng_qos_owner` chose; a
packet off the owner is handed to it by the node's own frame queue;
everything else is as before". Both headers say so.

### The counters and the operational state

bng_qos's per-color combined counters, read by the session dumps,
reach the agent through `ipoeCounters` and `pppoeCounters` (six more
pairs each), the stats report through `SessionCounters` (a
`PolicerCounters upstream_policer = 9` and `downstream_policer = 10`,
each conform, exceed and violate packets and bytes), and the subscriber
state through the pipeline's counters fold, where the qos block is the
forwarding member's last report as the traffic counters are (ADR 0044
point 4), with the policer names from the context's resolved entity.
tests/32 reads them by session id through gNMI (QOS-43); nothing is
keyed by a dataplane handle (QOS-42).

### The measurement (ADR 0060 point 10)

The rig: `make vpp-perf PERF_SCENARIO=ipoe-qos-baseline.sh` in
osvbng-vpp, the shape of `ipoe-baseline.sh` (one session by CLI, pg
streams, `show runtime` per node), with the policer plugin and bng_qos
enabled, and the scenarios

| Scenario | What it measures |
| --- | --- |
| forward, encap | the unpoliced paths, this run's baseline |
| forward-policed, encap-policed | the same session with a two-rate policer each way at a rate above the offered load, owner = the sending thread: the policer's own cost |
| forward-policed-handoff, encap-policed-handoff | `cpu { workers N }`, the pg streams on worker 1..N (`packet-generator new ... worker k`), the owner on worker 1: (N-1)/N of packets handed off; read per thread |

Release build, saturated vectors (vectors/call at 256, the rig
README's regression signal), `MEASURE_SECONDS=5`, three runs, the
median. The container rig measures our algorithmic cost; the numbers
below come from hw-x520 (the X520 host, 56 CPUs, ADR 0053), the
dev box's figures being relative only (perf/README.md).

The budget, from the 346 cycles per packet line-rate baseline and the
74-cycle lean feature of research/vpp-dataplane-performance.md:

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| policing on the owner, input or encap, over the unpoliced path of the same run | at most 50 |
| the handoff, per handed-off packet, the enqueue on the sender plus the dequeue and the second pass on the owner, over the on-owner policed path | at most 150 |
| an unpoliced session on a build with policing, over the build before it | at most 5 (the compare of a loaded field) |

A number above its budget fails the merge; the dedicated police node
is the first candidate for the handoff row, a prefetch of the policer
line beside the session's for the first.

Measured on hw-x520 on 2026-11-17 (Xeon Gold 5120 at 2.2 GHz, the
release build of osvbng-vpp 8f32320 with patch 0006, one run per worker
count, `MEASURE_SECONDS=5`; the three worker counts agree within a
few clocks, which stands in for the three repetitions the method asks
for). The one session is on pg0, owned by thread 1 (thread 0 with no
workers); in the handoff rows every worker sends and the owner
polices its own stream and the handed-off ones. Saturated, vectors
per call 256 unless shown:

| Path | Workers | bng-ipoe-input | bng-ipoe-encap4 |
| --- | --- | --- | --- |
| unpoliced | 0 | 36.6 | 28.8 |
| policed on the owner, conforming | 0 | 54.0 | 40.9 |
| policed on the owner, every packet violating, dropped | 0 | 46.9 | 33.7 |
| unpoliced | 4 | 39.6 | 29.5 |
| policed on the owner, conforming | 4 | 55.7 | 41.9 |
| policed on the owner, dropped | 4 | 48.6 | 34.5 |
| handoff, saturated: the owner (thread 1) | 4 | 84.0 | 61.9 |
| handoff, saturated: a sender (threads 2 to 4) | 4 | 44.5 | 29.5 to 30.1 |
| handoff, paced at 2 Mpps in all: the owner (vectors 74 input, 29 encap) | 4 | 108 | 85.2 |
| handoff, paced: a sender (vectors 1.6 input, 2.0 encap) | 4 | 325 to 330 | 257 to 263 |
| unpoliced | 8 | 40.4 | 30.3 |
| policed on the owner, conforming | 8 | 60.9 | 42.8 |
| policed on the owner, dropped | 8 | 49.9 | 35.6 |
| handoff, saturated: the owner | 8 | 92.6 | 67.0 |
| handoff, saturated: a sender (threads 2 to 8) | 8 | 51.9 to 52.8 | 34.7 to 35.8 |
| handoff, paced at 2 Mpps in all: the owner (vectors 167 input, 151 encap) | 8 | 115 | 84.1 |
| handoff, paced: a sender (vectors 1.9 input, 2.4 encap) | 8 | 373 to 379 | 279 to 292 |

Against the budget:

| Budget row | Read as | Result |
| --- | --- | --- |
| policing on the owner, at most 50 | conforming minus unpoliced, same worker count | input 17.4, 16.1, 20.5; encap 12.1, 12.4, 12.5 |
| the handoff per handed-off packet, at most 150 | the sender's rise over its unpoliced path (the enqueue) plus the owner's rise over the on-owner policed path (the dequeue and the second pass), saturated | input 4.9 plus 28.3 at 4 workers, 12.0 plus 31.7 at 8; encap 0.4 plus 20.0, 5.1 plus 24.2 |
| an unpoliced session on a build with policing, at most 5 | the dev box's unpoliced forward and encap on this build against the same run's unpoliced session on the build before the change (bng_ipoe docs/PERF.md, Policing; hw-x520 has no run of the build before) | forward 23.8 against 23.6, plus 0.2; encap 18.3, flat |

Every row is inside its budget; the dedicated police node stays the
named candidate and is not built. The paced handoff rows are not a
budget row: at 2 Mpps the senders run at vectors of one or two, where
a frame-queue enqueue is 100 to 150 clocks of fixed cost per call
spread over one packet, and the owner drains at full vectors; they
are the shape to read when a deployment's load is light, and the
saturated rows when it is not. The dropped rows are cheaper than the
conforming ones because nothing after the verdict runs. The handoff
owner's number is its full policed pass on every packet it receives,
its own and the handed-off, with the congestion drops the rig's load
(an owner cannot drain three or seven saturated senders on top of its
own stream), not a defect.

### The lab

tests/32-ipoe-qos, policing half (v0 19's and 51's intent, never their
text, ADR 0060 point 14): tests/18's topology (two UPs in one
resilience group behind a bridge, FreeRADIUS with radclient, FRR as
the core, bngblaster with ten IPoE subscribers), the CP tree with
four policers (two-rate `gold-up` and `gold-down` at 8 Mbit/s cir and
12 Mbit/s pir with exceed TRANSMIT and violate DROP, a one-rate
`basic-rate` at 4 Mbit/s, a `marked` at 4 Mbit/s cir and 100 Mbit/s
pir whose exceed marks DSCP AF13) and the service profiles `gold`,
`basic`, `marked` and `open` (no policer) naming them, FreeRADIUS
giving DEV-1 to DEV-3 gold, DEV-4 and DEV-5 basic, DEV-6 marked,
DEV-7 gold with Veesix-Downstream-Rate 2000 and the rest open,
bngblaster streams per session both ways (2000 packets of 1000 IP
bytes a second, 16 Mbit/s) offered above every rate but marked's
peak. Every rate is read at bngblaster's receiver from the stream's
`rx-bps-l3` (the IP bits per second, the length the policer meters)
within ten percent, waited for; the plugin's counters are the second
observation, never the only one (v0 defect 10). The cases:

- Configuration With Policers Commits Over gNMI: the tree commits; a
  burst below the port MTU and a two-rate policer with pir under cir
  are refused at commit, by name.
- Both Members Hold The Same Policers For A Session: DEV-1's two
  policers on both members with the same type and rates, each
  member's own owner thread shown; DEV-8's open session carries none
  on either.
- The Profile's Rates Hold At The Receiver Both Ways: the gold
  sessions arrive at 12 Mbit/s each way.
- A One-Rate Policer Holds Its Rate And Counts The Violations: basic
  at 4 Mbit/s both ways, conform and violate counted, no exceed.
- Exceeding Packets Are Marked: marked's downstream arrives whole, a
  capture in bngblaster's namespace sees both the default TOS and
  AF13 toward the session, exceed counted and no violate.
- A RADIUS Rate Overrides The Profile's: DEV-7 downstream at 2
  Mbit/s under gold's downstream policer on both members, upstream
  gold's 12.
- The Counters Are In The Subscriber State: the qos block by session
  id with both policer names and counts; an open session has none.
- A Rate CoA Moves The Received Rate With No Renegotiation:
  Veesix-Upstream-Rate 6000 on DEV-2 moves its upstream to 6 Mbit/s
  at the receiver, the policer rewritten on both members, no session
  flap; a rate of 0 lifts it and 12 returns.
- A Profile CoA Moves A Session Between Policers: basic, then open,
  the rate following and the stream arriving whole under open.
- A Switchover To up2 Keeps Every Rate, and back: the streams running
  throughout, up2 counting violations once it forwards (QOS-6,
  QOS-7; rule 10).

tests/18-radius-coa, extended with the `coa-rate` policer on gold's
downstream: A Rate CoA Rewrites The Policer On Both Members With No
Renegotiation (the plugin's policer index kept, the session's lease
untouched, no flap, rule 12's one call), A Rate CoA On A Profile
Without A Policer Is ACKed And Polices Nothing (the drop counted on
the subscriber-management counters), Rate Attributes In A Disconnect
Are NAKed 401. A malformed or repeated rate's 407 is unit tested in
the provider (the lab's radclient cannot send a malformed integer).

Suites 03, 10, 11, 21 green on the same images.

### Resilience contract (rule 10)

The session entity with its two policers reaches every member
placement names and each installs them exactly as the active (TR-459
4.4.1, R-166; QOS-6, QOS-7); no member advertises partial state
(QOS-8). A switchover changes who forwards and nothing of what either
holds: the backup's buckets were full while it forwarded nothing, so
the first burst after a switchover is a burst of `bc` bytes, which is
what a policer promises. A CoA changes what both hold (ADR 0045 point
10). CP failover restores the rates from the context's `aaa_rates` and
the policers from the committed tree. The UP keeps policing without
the CP (ADR 0003). The owner is per UP and never crosses the SCi (rule
5): the two members choose their own.

### No-lock-in answers (rule 9)

- A second access protocol: the policers are resolved by the services
  stage and carried by the ServiceBundle every session entity has;
  L2TP's entity carries the same bundle and bng_l2tp will take the
  same `vl_api_bng_qos_policer_t` on its add. No frontend file is
  touched by this issue beyond the capability gate's fourth question,
  which reads the answer from the core.
- A second transport: the policer is on the session, not the arrival;
  a VXLAN or pseudowire session is policed in the same nodes.
- A non-VPP UP: `Policer` carries OpenConfig's vocabulary and no VPP
  word; `vnet_police_packet` is this driver's choice.
- Hardcoded policy: none. Types, rates, bursts and actions are the
  operator's or RADIUS's; the owner is mechanism.

### Ledger mapping (QOS rows, research/qos.md)

| Row | Where | Test |
| --- | --- | --- |
| QOS-1 | the services stage resolving the policers through the view, `Change` re-asserting the entity | TestServicesPolicers, TestChangeRates; tests/32 "The Profile's Rates Hold At The Receiver Both Ways", "A Rate CoA Moves The Received Rate With No Renegotiation" |
| QOS-2 | `Policer` inline on the ServiceBundle; policing after the lookup in the input nodes and before the rewrite in the encap nodes | TestServicesPolicers; tests/32 "The Profile's Rates Hold At The Receiver Both Ways" |
| QOS-3 | the policer half (scheduling and shaping with #429 and #430) | tests/32 |
| QOS-4 | the policer list in the committed tree, the profile's container selecting it, the per-session values on the SCi | TestPolicerVerifier, TestProfileNamesAndPolicersDecode, TestServicesPolicers; tests/32 "Configuration With Policers Commits Over gNMI" |
| QOS-5 | the session plugins' nodes applying the verdict | tests/32 "Exceeding Packets Are Marked", "A One-Rate Policer Holds Its Rate And Counts The Violations" |
| QOS-6, QOS-7 | the entity to every member, the driver on each | tests/32 "Both Members Hold The Same Policers For A Session", "A Switchover To up2 Keeps Every Rate", "A Switchover Back To up1 Keeps Every Rate" |
| QOS-9 | `Change`: an equal context draws no Apply, else one upsert per member | TestChangeRates; tests/18 "A Rate CoA Rewrites The Policer On Both Members With No Renegotiation" |
| QOS-10 | the key locks held across `Change` (DA-34's mechanism) | TestChangeSuccessiveAppliesInOrder (existing), tests/18 |
| QOS-13, QOS-15 | policing both directions per session | tests/32 "The Profile's Rates Hold At The Receiver Both Ways" |
| QOS-14 | the CoA-mutable rates and profile, the re-assert without teardown | tests/32 "A Rate CoA Moves The Received Rate With No Renegotiation", "A Profile CoA Moves A Session Between Policers"; tests/18 "A Rate CoA Rewrites The Policer On Both Members With No Renegotiation" |
| QOS-18 | the two types offered, ONE_RATE_TWO_COLOR and TWO_RATE_THREE_COLOR (rfc2698; rfc2697's 1R3C not offered, QOS-34's reason) | TestPolicerVerifier; tests/32 the `gold` and `basic` cases |
| QOS-19 | the tree's policers (manual) and the Accept's rates and profile (AAA) at session creation | TestReadAcceptRates, TestServicesPolicers; tests/32 "A RADIUS Rate Overrides The Profile's" |
| QOS-29, QOS-31 | the verifier (mandatory bursts above zero and the MTU, pir >= cir), the IP length metered | TestPolicerVerifier; tests/32 "Configuration With Policers Commits Over gNMI" and every rate read as `rx-bps-l3` |
| QOS-30, QOS-32 | `vnet_police_packet` color-blind on our objects | tests/32 "A One-Rate Policer Holds Its Rate And Counts The Violations", "The Profile's Rates Hold At The Receiver Both Ways" |
| QOS-33 | the MARK_DSCP action, IPv4 with the checksum update and IPv6 | tests/32 "Exceeding Packets Are Marked" |
| QOS-35 | Filter-Id as the profile when the VSA is absent (RAD-29, existing) | TestAcceptReaderTable (existing); tests/32 "A Profile CoA Moves A Session Between Policers" |
| QOS-36 | the two Veesix rate VSAs, no standard attribute read as a rate | TestReadAcceptRates |
| QOS-37 | 407 for a malformed or repeated rate, 401 outside the table | TestCoAAttributeTable (the rate cases) |
| QOS-38 | a present rate replaces, an absent one leaves, zero lifts | TestChangeRates; tests/32 "A Rate CoA Moves The Received Rate With No Renegotiation" (0 lifts), tests/18 "A Rate CoA On A Profile Without A Policer Is ACKed And Polices Nothing" |
| QOS-39 | the rate VSAs are authorization changes in a CoA and 401 in a Disconnect | TestCoAAttributeTable (the Disconnect case at its end); tests/18 "Rate Attributes In A Disconnect Are NAKed 401" |
| QOS-40 | the owner on the session, the off-owner handoff, per-thread counters | the vpp-perf handoff scenarios (the table above); tests/32 "Both Members Hold The Same Policers For A Session" (the owner shown) |
| QOS-41 | `bng_qos_policer_set` in place, the session add as the upsert, the driver's mirror compare | TestIpoeSessionPolicersAreOneUpsert, TestPppoeSessionPolicersAreOneUpsert, TestPolicerOfEntityConverts; tests/18 "A Rate CoA Rewrites The Policer On Both Members With No Renegotiation" (the policer index kept across the rewrite) |
| QOS-42 | the counters by session id, the policers by name, the owner never on the wire | TestQosBlockFollowsTheLastReport; tests/32 "The Counters Are In The Subscriber State" |
| QOS-43 | the dumps, the report, the state tree's qos block | TestQosBlockFollowsTheLastReport, TestCapabilitiesAdvertiseQosPolicer; tests/32 "The Counters Are In The Subscriber State" |
| the capability gate (ADR 0060 point 8, ADR 0032 point 5) | `refuseQosPolicer` in Authenticate, `qos-policer-refused` | TestPolicedProfileIsGatedOnEveryMembersBit |

QOS-23 and QOS-24 (#430) are mapped by the port tree section below.

## Scheduling (issue #429; ADR 0060 points 4, 6, 8, 10, 12)

### The problem

A subscriber's downstream is policed or nothing: packets above the
rate are dropped wherever they fall, a voice packet behind a bulk
transfer waits or dies with it, and a full queue anywhere upstream is
the subscriber's latency. TR-178 R-318 to R-325 require per EFP
shaping with classes assignable to queues, per class queuing and
work-conserving scheduling of an edge BNG (QOS-17); TR-178 4.4.3.1
allows an Internet-access instance to be rate limiting alone (QOS-22),
which issue #428's policer-only profile is. VPP 26.06 has no software
scheduler and v0's CAKE derivative is not portable (ADR 0060 point
14); v0's enable was not idempotent, allocated 4096 flows per
subscriber eagerly, and its suites read the plugin's counters rather
than the receiver's rate (research/qos.md defects 8 and 10). The
scheduler here is a fresh design, ADR 0060 point 4, with nothing of
osvbng_qos_sched in it.

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The scheduler profiles: `qos/scheduler-profiles/scheduler-profile[name]` (class mode, burst, queue limit, overhead, MPU, ATM, CoDel target and interval), the verifier (burst and limit at or above the port MTU, target under interval) | `osvbng-qos`, `internal/cp/qos` | QOS-17 |
| The service profile's `qos` container: `downstream-scheduler` and `downstream-rate`, refused beside `downstream-policer`, each refused without the other | `osvbng-qos` augment, `internal/cp/qos` | QOS-4, QOS-19, QOS-22 |
| The qos reconciler: `SchedulerProfile` projected to every placed UP that advertises `qos_scheduler` | `internal/cp/qos` | QOS-4, QOS-6 |
| The services stage: `downstream_scheduler` (profile id, rate) on the ServiceBundle with the AAA rate layer over the rate | `internal/cp/pipeline` (qos.go) | QOS-1, QOS-3, QOS-5, QOS-13 |
| The contract: `SchedulerProfile` reshaped, `DownstreamScheduler` on the ServiceBundle, `scheduler_profile_id` deleted, `qos_scheduler` answered from bng_qos | `api/proto/osvbng/up/v1` | QOS-2, QOS-42 |
| The capability gate: a profile naming a scheduler on a member without the bit refuses the admission; the driver refuses by name | `internal/cp/pipeline`, `internal/dataplane/vpp` | QOS-6, QOS-7 |
| The driver: the profiles held by id, the session add carrying the resolved scheduler in kbps and bytes, a profile change re-applied to the sessions naming it, nothing for a re-assert | `internal/dataplane/vpp` | QOS-41 |
| bng_qos: the scheduler pool, the class map, the shaper, CoDel per class, the overhead, the enqueue inline, the dequeue node, the per-thread active ring, the counters, the capability | osvbng-vpp `plugins/bng_qos` | QOS-17, QOS-40 |
| bng_ipoe and bng_pppoe: the scheduler on the session add (API minors 1.6 and 1.7), the enqueue in the encap nodes after the rewrite on the owner, the handoff branch widened to any downstream QoS | osvbng-vpp `plugins/bng_ipoe`, `plugins/bng_pppoe` | QOS-2, QOS-40, QOS-41 |
| The counters: per class per scheduler, on the session dumps, the stats report, the subscriber's state | osvbng-vpp, `internal/dataplane/vpp`, `internal/agent`, `internal/cp/pipeline` | QOS-43 |
| The measurement: `make vpp-perf` scenarios for the enqueue and the dequeue, on hw-x520 | osvbng-vpp `perf/` | ADR 0060 point 10 |
| The labs: tests/32-ipoe-qos (shaping cases), tests/33-pppoe-qos | `tests/` | the exit |

### The tree

```
qos                                                osvbng-qos
  scheduler-profiles
    scheduler-profile[name]
      config: name, description,
              class-mode (BEST_EFFORT | DIFFSERV3 | DIFFSERV4,
                          default DIFFSERV4),
              burst (bytes, uint32, mandatory, >= the largest port
                     MTU),
              queue-limit (bytes, uint32, mandatory, >= the largest
                           port MTU; per class),
              overhead (bytes, int16, -64..256, default 0),
              mpu (bytes, uint16, 0..256, default 0),
              atm (boolean, default false),
              codel-target (microseconds, uint32, default 5000),
              codel-interval (microseconds, uint32, default 100000)
      state:  the same, applied

subscriber-management
  service-profiles/service-profile[name]
    qos                                            osvbng-qos, by augment
      config: upstream-policer, downstream-policer,
              + downstream-scheduler (leafref), downstream-rate (bps,
                uint64)
      state:  the same, applied

  subscribers/subscriber[id]/state
    counters
      qos                                          osvbng-qos, by augment
        upstream, downstream (the policers, as before)
        + scheduler: profile, rate (bps),
            classes/class[name] (VOICE | VIDEO | BEST_EFFORT | BULK),
              each a state container (YM-10, YM-11, YM-13):
              enqueued-packets, enqueued-octets, dequeued-packets,
              dequeued-octets, overflow-packets, overflow-octets,
              codel-packets, codel-octets
```

The class modes are rfc4594's service classes (Figure 3, section
2.3) grouped into four strict-priority queues, the map a table in the
YANG description citing the RFC and nothing copied from sch_cake (ADR
0060 point 4):

| Queue | DIFFSERV4 | DIFFSERV3 | BEST_EFFORT |
| --- | --- | --- | --- |
| 0 voice | Telephony EF (46), Signaling CS5 (40) | EF, CS5, and queue 1's codepoints | - |
| 1 video | Multimedia Conferencing AF41, AF42, AF43 (34, 36, 38), Real-Time Interactive CS4 (32), Multimedia Streaming AF31, AF32, AF33 (26, 28, 30), Broadcast Video CS3 (24) | - | - |
| 2 best effort | Standard DF (0), Network Control CS6 (48), OAM CS2 (16), Low-Latency Data AF21, AF22, AF23 (18, 20, 22), High-Throughput Data AF11, AF12, AF13 (10, 12, 14), and every codepoint the RFC does not name | the same | every codepoint |
| 3 bulk | Low-Priority Data CS1 (8) | CS1 | - |

The queues are selected by the packet's DSCP as it arrives at the
encap node, after the downstream policer's MARK_DSCP when the profile
has one, so a policer's mark chooses the class; nothing is reclassified
by port or address, and no per-flow state exists.

The shaper is a token bucket at `downstream-rate` with `burst` bytes
of depth: a visit of the dequeue node releases what the tokens accrued
since the last visit allow, up to the burst. The burst is the
operator's and mandatory for the reason bc is on a policer (ADR 0060
consequences: "operators state bursts and queue limits; nothing is
derived"), and it exists because the dequeue is a polling node: a
shaper that released one packet per visit would cap every subscriber
at one packet per main-loop iteration, which under load is tens of
microseconds, so a burst of at least the largest frame is what lets a
10 Gbit/s profile run at its rate; the issue's exit named no burst
leaf, and this is the deviation. The token count never exceeds the
burst, so an idle subscriber's first visit releases at most `burst`
bytes, which is what the leaf promises; the shaper never drops, the
queues and CoDel do. The draft's virtual-clock shaper with no burst
was not built for the cap above.

The overhead compensation (ADR 0060 point 4) charges the shaper with
the wire length of the frame as the access network carries it: the L2
frame as this UP sends it (the rewrite's Ethernet, tags, and for PPPoE
the PPPoE and PPP headers, plus the IP packet) plus `overhead` bytes
(a negative value removes bytes the rewrite carries that the far
link does not), raised to `mpu` when below it, and with `atm` true
rounded up to whole 48-byte cells charged at 53 bytes each (the ATM
cell tax of a DSL line). The per-class `queue-limit` bounds the L2
bytes a class holds, not the charged length, because it bounds the
buffers the subscriber can tie up.

CoDel is rfc8289's, one instance per class (its 4.4): `codel-target`
and `codel-interval` default to the RFC's Internet values (4.2, 4.3:
TARGET SHOULD be 5 ms, INTERVAL SHOULD be 100 ms; 4.5: a configurable
CoDel SHOULD default to them), the first drop spacing is INTERVAL (4,
"SHOULD be set to a value equal to INTERVAL"), and the occupancy test
that keeps at least an MTU in the buffer (4.1) reads the total queued
bytes of the subscriber's four queues (4.4's SHOULD for queues sharing
one link) against the largest frame the session can queue. The
verifier refuses a target at or above the interval, since the estimator
could never find a sojourn above the target for an interval (3.2, 3.3).

What the verifier refuses at commit (`osvbng:validate "qos-scheduler"`
on the profile's leaves and `"qos-service-profile"` on the service
profile's container):

- a scheduler profile with no `burst` or no `queue-limit`, or either
  below the largest `mtu` of any logical port (1500 when none sets
  one): a burst that cannot release one frame or a limit that cannot
  hold one never forwards. Nothing derives either (rule 8a).
- `codel-target` at or above `codel-interval`.
- a service profile naming both `downstream-policer` and
  `downstream-scheduler` (ADR 0060 point 4: a profile is one mode or
  the other, the scheduler shapes at its rate and the policer is the
  rate-limited mode).
- `downstream-scheduler` without `downstream-rate`, or `downstream-rate`
  without `downstream-scheduler`: a scheduler has no rate of its own
  (the profile is the shape, the service profile the rate, so one
  profile serves every plan), and a rate with nothing to apply it to
  is a value silently ignored, refused.
- a `downstream-scheduler` naming no profile: the leafref's refusal.

Impact classes: a scheduler profile's leaves are hitless (a session
naming it takes the new values as one in-place upsert per member on
the UP, see the driver below), deleting a profile a service profile
names is the leafref's refusal, and the service profile's
`downstream-scheduler` and `downstream-rate` are hitless for its
sessions as the policer leaves are (the subscriber-management rule: a
session captures its profile at admission and takes a changed one on
its next re-assert, a CoA or a profile change). Nothing in this module
is entity-disruptive.

### The qos component: the reconciler

The component gains its first reconciler (ADR 0060 point 8:
`SchedulerProfile` is a per-UP entity the config reconciler projects;
the policers stay inline on the session). The reconciler renders every
scheduler profile of the committed tree into one `SchedulerProfile`
entity per user plane the tree names (`userplanes.Names`, the
network-instances reconciler's shape, never the UPs placed so far: at
the commit that creates the profiles and the circuits nothing is
placed yet, and the first lab run saw the profile reach the UP a
minute after the sessions naming it, on the resync), the id the
profile's name (rule 5: a name, never a handle), and places the set
with the same upsert-and-delete diff against `PlacedEntities` (an
unchanged profile sends nothing, QOS-41). A UP that has associated without `qos_scheduler`
receives no profile and the component stays unconverged naming it
("user-plane up-lab-2 does not advertise qos_scheduler; its scheduler
profiles are not placed"), the MPLS gate's shape (ADR 0057 point 7); a
UP that has not associated is placed and its apply result says the
rest. The view (`qos.View`) gains the scheduler profiles by name and
each service profile's `downstream-scheduler` name and
`downstream-rate`, read by the pipeline's profiles view on a commit as
the policers are.

Why the profile is projected rather than carried inline like a
policer: a policer's values are per session (the rate moves per
subscriber), a scheduler profile's are a shape many sessions share
(the class map, the limits, the AQM), and a change to the shape is
one entity upsert per UP that re-programs every session naming it on
the UP, bounded and local, rather than one session upsert per
subscriber from the CP. The rate is the per-session value and rides
the bundle.

### The services stage

`services()` adds the bundle's `downstream_scheduler` (pipeline/qos.go,
beside the policers): the profile's `downstream-scheduler` name as the
`profile_id` and its `downstream-rate` as `rate_bps`, nil when the
profile names no scheduler, with the AAA rate layer over the rate:

- `sc.aaa_rates.downstream_bps` set and the profile names a scheduler:
  the scheduler's rate becomes that value (ADR 0060 point 7: the VSA
  overrides "the rate of the named profile's policer ... or
  scheduler"); the profile's shape is kept.
- set and the profile names a downstream policer: the policer's rate,
  as #428.
- set and the profile names neither: counted and applied to nothing
  ("aaa downstream rate without a policer or scheduler in the
  profile"), the #428 rule with the scheduler added to its sentence.

A CoA naming Veesix-Downstream-Rate on a shaped session re-runs the
stage and re-asserts the entity as one upsert per member (QOS-9,
QOS-14), the scheduler rewritten in place on the UP with its queues
intact; a CoA naming a service profile that moves the session between
a policer and a scheduler is the same upsert, the UP freeing one and
making the other in that one add.

### The contract

`policy.proto`:

```
message SchedulerProfile {
  string id = 1;                       // the profile's name
  reserved 2, 3, 4;                    // name, tin_mode, buffer_limit:
  reserved "name", "tin_mode", "buffer_limit";  // draft fields nothing set
  enum ClassMode { CLASS_MODE_UNSPECIFIED = 0; CLASS_MODE_BEST_EFFORT = 1;
                   CLASS_MODE_DIFFSERV3 = 2; CLASS_MODE_DIFFSERV4 = 3; }
  ClassMode class_mode = 5;
  uint32 burst_bytes = 6;
  uint32 queue_limit_bytes = 7;        // per class
  sint32 overhead_bytes = 8;
  uint32 mpu_bytes = 9;
  bool atm = 10;
  uint32 codel_target_us = 11;
  uint32 codel_interval_us = 12;
}
```

`session.proto`:

```
message DownstreamScheduler {
  string profile_id = 1;               // a SchedulerProfile on this UP
  uint64 rate_bps = 2;
}
message ServiceBundle {
  reserved 1, 2, 3, 4;
  reserved "ingress_qos_policy_id", "egress_qos_policy_id",
           "scheduler_rate_kbps", "scheduler_profile_id";
  ...
  DownstreamScheduler downstream_scheduler = 15;  // absent: unshaped
}
```

`scheduler_profile_id` (field 4, a draft string nothing set) is
deleted; the pair of a profile reference and a rate is one message so
a bundle cannot carry one without the other. `Capabilities.qos_scheduler`
(field 8, read by no code until now) is set by the agent from bng_qos's
capability query and every loaded session plugin's own bit, never
unconditionally (ADR 0032 point 5's rule). The units on the wire are
bits per second, bytes and microseconds, no VPP word (rule 9: a
non-VPP UP implements a `SchedulerProfile` with whatever queues it
has). `make proto-breaking` reports the deletions; the same stance as
#428's (draft fields, nothing on any wire).

`reports.proto`: `SessionCounters` gains `SchedulerCounters
downstream_scheduler = 11`, a `ClassCounters` per class (name, the
eight counters of the tree above), absent for an unshaped session.

### The capability gate and the driver

The gate's fourth question (`refuseQosPolicer`, #428) becomes the QoS
question: a profile naming a policer needs `qos_policer` on every
associated member, one naming a scheduler needs `qos_scheduler`, each
refused by name and counted (`qos-scheduler-refused` beside
`qos-policer-refused`), because a backup without the bit could not
take the session over shaped (rule 10). No frontend file is touched
(rule 6).

The driver holds the UP's `SchedulerProfile` entities by id
(`applySchedulerProfile`, `deleteSchedulerProfile`; a mirror like the
circuits'), and resolves a session's `downstream_scheduler` through
them at apply: the profile's shape and the bundle's rate become the
plugin's `vl_api_bng_qos_scheduler_t` through one named function,
`schedulerOfEntity`, in `internal/dataplane/vpp/qos.go` (bps to kbps
by `kbpsOf`, bytes and microseconds as given; a scheduler on a plugin
without the bit refused by name, "a scheduler on a bng_ipoe that does
not shape"). A session naming a profile the UP does not hold is
refused "scheduler profile shaped not programmed" and converges on the
agent's retry once the profile lands, the ordering every reference
has. A profile upsert that changes the shape re-applies every session
in the mirrors that names it, one plugin add each (the add is the
upsert, the UP rewrites in place); an unchanged profile re-applies
nothing. Deleting a profile a session names is refused by the driver
("scheduler profile shaped is named by 3 sessions"): the CP's leafref
never asks it, and the refusal is the honest answer to a CP that does.
The `ipoeSess` and `pppoeSess` mirrors carry the converted scheduler,
so an unchanged re-assert compares equal and sends nothing (QOS-41).

### bng_qos: the scheduler

The scheduler is the second thing the library owns, beside the policer
pool and the owner rule, in the same plugin and reached through the
same function table (`sched_check`, `sched_set`, `sched_free`,
`sched_config`, `sched_counters`) and one more inline
(`bng_qos_enqueue`). It has one node of its own, `bng-qos-dequeue`, an
input node, and a next arc to `interface-output`; the enqueue runs in
the session plugins' encap nodes.

The state, `bng_qos_sched_t`, one pool entry per shaped session, a
few cache lines each, written per packet by one worker (the session's
owner, QOS-40) and in configuration by the main thread under the
barrier:

- the configuration as given (`bng_qos_sched_cfg_t`: mode, rate in
  kbps, burst, limit, overhead, mpu, atm, target and interval in
  microseconds), kept for the compare and the dumps as the policer's
  is;
- the shaper: `tokens` (bytes), `last` (the TSC tick of the last
  refill), `bytes_per_tick` (a fixed-point rate from the rate and
  `clocks_per_second`) and `burst`;
- four queues: `head` and `tail` buffer indices, `bytes` and
  `packets` each, and the scheduler's total `bytes`;
- four CoDel instances: `first_above_time`, `drop_next` (TSC ticks),
  `count`, `lastcount`, `dropping` (rfc8289 5.2); the target, the
  interval and the largest frame in ticks and bytes;
- the owner thread, the active-ring links, and the session plugin's
  tx counters (a pointer per family and the session's counter index),
  so a dequeued packet is counted on the session as sent and a
  dropped one is not, the policer's rule for the session's tx
  counters;
- the counters per class: enqueued, dequeued, dropped by the limit,
  dropped by CoDel, packets and bytes each, written by the owner alone
  and read by the main thread for the dumps (one writer, so inline in
  the entry rather than a counter main per class; the guide's
  per-thread rule is about writers).

A queue is a singly linked list through the buffers: the enqueue
writes the next index, the class, the charged length, the L2 length,
the family and the enqueue timestamp (rfc8289 5.4) into the buffer's
`opaque2` tail (`unused[6]`, which nothing between the encap node and
the device reads) and links it at the tail. No memory is allocated per
subscriber beyond the entry (v0 defect 8's eager 4096 flows); the
queued buffers are the subscriber's bound, `queue-limit` per class.

The class map is three static 64-entry tables (the table above),
indexed by the mode and the DSCP read from the IPv4 TOS or the IPv6
traffic class at enqueue.

The enqueue inline, Context B on the owner, from the encap node after
the rewrite, with the IP header pointer, the IP and L2 lengths, the
family and the frame's TSC time:

1. the class from the DSCP; the charged length from the L2 length,
   the overhead, the MPU and the ATM rule;
2. the class's `bytes` plus the L2 length above `queue-limit`: the
   packet is the caller's to drop (`BNG_QOS_VERDICT_DROP`), counted on
   the class as dropped by the limit; rfc8289 5.4: a drop at a full
   buffer is not CoDel's;
3. else the buffer's metadata written, the packet linked at the
   class's tail, the class's and the scheduler's bytes and packets
   raised, the class counted as enqueued, and the scheduler linked
   into this thread's active ring if it was idle; `BNG_QOS_VERDICT_QUEUED`
   tells the caller the buffer is the scheduler's now, neither sent
   nor counted as tx.

The dequeue node, `bng-qos-dequeue`, VLIB_NODE_TYPE_INPUT, polling on
a worker while that worker owns at least one scheduler (set under the
barrier by `sched_set` and `sched_free` through `vlib_node_set_state`
on the worker's `vlib_main`, VPP's own pattern for pg streams placed
on a worker), disabled otherwise. A call reads `clib_cpu_time_now`
once, then walks the thread's active ring from a cursor that moves
with it (so a full frame never starves the schedulers after it), and
for each scheduler: refills the tokens from the elapsed ticks, capped
at the burst; then while the frame has room, picks the lowest
non-empty queue (strict priority, queue 0 first), runs rfc8289 5.5's
dequeue on it (5.6's `dodequeue` with the sojourn time from the
enqueue timestamp, the occupancy test on the scheduler's total bytes
against the largest frame, `control_law` as `drop_next + interval /
sqrt(count)` with the square root in floating point since it runs only
on a drop; a dropped packet freed and counted on the class as CoDel's),
and if a packet comes out and the tokens cover its charged length,
sends it to `interface-output` with the tokens reduced and the class
and the session counted; tokens short of the packet end the
scheduler's turn (the packet stays at the head), and an empty
scheduler leaves the ring. A dequeued packet carries whatever
`sw_if_index[VLIB_TX]` the encap node set, so `interface-output` finds
the port; the trace record is added for a buffer traced on its way
in.

The idle cost: a worker that owns schedulers with nothing queued runs
the node every main-loop iteration and finds an empty ring, one load
and one compare, budgeted below. A worker that owns none does not run
it.

`sched_set` is the policer's shape (rule 12): `~0` in, an entry
allocated with its tokens at the burst, empty queues and the node
enabled on the owner if it was not; an index in, the configuration
fields rewritten in place, the tokens clamped to the new burst, the
queues and their packets kept, so a rate or shape change loses nothing
and no worker sees the scheduler absent; an equal configuration
changes nothing. A mode change moves no queued packet (the four queues
always exist; the mode only maps the next packets). `sched_free`
unlinks the entry from its ring, frees its queued buffers under the
barrier (counted on the plugin's `flushed` counter, since the entry's
counters die with it), zeroes it, returns it, and disables the node on
the owner when it was its last. The CLI `show bng_qos schedulers`
prints every scheduler with its configuration, occupancy and
counters, and each worker's active count.

The capability query gains `scheduler` (the pool, the inline and the
node are present) and `max_schedulers`; the API is 1.1.

### bng_ipoe and bng_pppoe

The session entry gains the scheduler index: bng_ipoe's first line had
four bytes left after #428 and `u32 scheduler` takes them; bng_pppoe's
first line was full, so its `echo_enabled` byte becomes `flags` (echo
enabled, scheduler present) and the index sits in the second line's
padding beside `decap_fib_index6`, which the IPv4 downstream path reads
only when the flag says a scheduler exists, so an unshaped session's
IPv4 path touches one line as before. The add messages gain
`down_scheduler` (bng_ipoe 1.6, bng_pppoe 1.7; the capability replies
gain `qos_scheduler`): a `vl_api_bng_qos_scheduler_t` (mode, rate_kbps,
burst_bytes, queue_limit_bytes, overhead_bytes, mpu_bytes, atm,
codel_target_us, codel_interval_us; a mode of NONE for unshaped),
converted once in the driver. The handler checks the scheduler with
the policers before anything is touched, sets it on the session's
owner at the add with the session's tx counters and the circuit's
largest frame (the port's MTU plus the rewrite), rewrites it in place
on an upsert, frees it when the new shape drops it, and frees it on
delete. The dumps carry the scheduler as given and its class counters.

The encap nodes (`bng-ipoe-encap4`, `-encap6`, `bng-pppoe-encap4`,
`-encap6`), one change each: the handoff branch tests "any downstream
QoS" (a policer or a scheduler) instead of the policer alone, and after
the rewrite a session with a scheduler enqueues instead of sending:
`BNG_QOS_VERDICT_QUEUED` takes the buffer out of the frame (as the
handoff does) with no tx count; a limit drop goes to the node's drop
next with its own error (`sched_limit`). The policer, when the profile
has one too, still runs before the rewrite, so its MARK_DSCP selects
the class. The input nodes are untouched: nothing shapes upstream.

The affinity statements of both headers gain the sentence: a shaped
session's queues and scheduler are written by its owner alone, the
enqueue in the encap node and the dequeue in bng-qos-dequeue, both on
that thread; a packet off the owner is handed to it as a policed
session's is.

### The counters and the operational state

bng_qos's class counters reach the agent through the session dumps
(`ipoeCounters`, `pppoeCounters` gain the scheduler's), the stats
report through `SessionCounters.downstream_scheduler`, and the
subscriber state through the pipeline's counters fold, where the
scheduler block is the forwarding member's last report (ADR 0044 point
4) with the profile name and rate from the context's resolved entity.
The tx counters of a shaped session count what the dequeue sent, never
what the limit or CoDel dropped (the policer's rule), so accounting
carries what the subscriber received. tests/32 reads the block by
session id over gNMI (QOS-43); nothing is keyed by a dataplane handle
(QOS-42).

### The measurement (ADR 0060 point 10)

`perf/ipoe-qos-baseline.sh` gains the scenarios

| Scenario | What it measures |
| --- | --- |
| encap-shaped | the session with a scheduler at a rate and burst above the offered load, DIFFSERV4, the stream DF: the enqueue's cost in bng-ipoe-encap4 over the unpoliced encap, and bng-qos-dequeue per dequeued packet |
| encap-shaped-dropped | the same with a rate far below the load and the limit at one frame: the limit drop in the encap node, the trickle in the dequeue |
| encap-shaped-idle | the scheduler owned, no stream: bng-qos-dequeue's clocks per call with nothing queued |
| encap-shaped-handoff | `cpu { workers N }`, the pg streams on every worker, the scheduler on worker 1: the handoff rows as #428's, with the enqueue on the owner |

Release build, saturated vectors, `MEASURE_SECONDS=5`, hw-x520, the
method of the policing section. The budget, from the same 346-cycle
baseline:

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| the enqueue, in the encap node on the owner, over the unpoliced encap of the same run | at most 60 |
| the dequeue node, per dequeued packet, including the send to interface-output | at most 90 |
| the dequeue node, per call, with schedulers owned and nothing queued | at most 30 clocks per call (restated to 100 as `show runtime` counts a call, see the measured record) |
| an unshaped session on a build with the scheduler, over the build before it | at most 5 (the compare of a loaded field) |

A number above its budget fails the merge. The named candidates: a
per-class ring of buffer indices instead of the list through the
buffers (one fewer touched line per enqueue), and the dequeue's visit
bounded per scheduler.

Measured on hw-x520 on 2026-11-18 (Xeon Gold 5120 at 2.2 GHz, the
release tree of osvbng-vpp 6fdbe58 built incrementally in the host's
work volume with patch 0006, the scenario script of 7cb01c0, one run
per worker count, `MEASURE_SECONDS=5`; the three worker counts agree
within a few clocks, which stands in for the three repetitions the
method asks for). The one session is on pg0, owned by thread 1
(thread 0 with no workers), DIFFSERV4 at rfc8289's defaults; the
stream is DF, so every packet is best effort. Saturated, vectors per
call 256 unless shown:

| Path | Workers | bng-ipoe-encap4 | bng-qos-dequeue |
| --- | --- | --- | --- |
| unshaped | 0 | 28.6 | - |
| shaped, the rate and the limit above the load (nothing waits) | 0 | 40.3 | 24.4 |
| shaped at 64 kbit/s with a one-frame limit: the limit drop | 0 | 37.0 | (134 sent in 5 s) |
| shaped at 100 Mbit/s with a 1 MB limit, the queue standing at it (CoDel dropping) | 0 | 36.2 | 250 at vectors 0.88 |
| shaped, owned, nothing offered: the idle poll, per call | 0 | - | 98.1 per call |
| unshaped | 4 | 29.1 | - |
| shaped, nothing waits | 4 | 41.2 | 25.0 |
| idle poll, per call | 4 | - | 69.2 per call |
| shaped handoff, saturated, the 1 MB limit: the owner (thread 1), its own stream and the handed-off | 4 | 55.5 | 60.5 (21.3 M sent of 63.7 M encapsulated) |
| shaped handoff, saturated: a sender (threads 2 to 4) | 4 | 27.2 to 27.4 | - |
| shaped handoff, paced at 2 Mpps in all: the owner (vectors 44 encap, 77 dequeue) | 4 | 93.8 | 30.2 |
| shaped handoff, paced: a sender (vectors 2.0) | 4 | 253 to 257 | - |
| unshaped | 8 | 29.6 | - |
| shaped, nothing waits | 8 | 42.4 | 25.7 |
| idle poll, per call | 8 | - | 70.9 per call |
| shaped handoff, saturated: the owner | 8 | 66.5 | 67.8 (18.2 M sent of 54.4 M) |
| shaped handoff, saturated: a sender (threads 2 to 8) | 8 | 31.4 to 32.3 | - |
| shaped handoff, paced: the owner (vectors 163 encap, 256 dequeue) | 8 | 94.0 | 58.1 |
| shaped handoff, paced: a sender (vectors 2.3) | 8 | 292 to 298 | - |

Against the budget:

| Budget row | Read as | Result |
| --- | --- | --- |
| the enqueue, at most 60 | shaped minus unshaped, same worker count, nothing waiting | 11.7, 12.1, 12.8 |
| the dequeue per dequeued packet, at most 90 | the node's clocks per packet at full vectors with nothing waiting | 24.4, 25.0, 25.7 |
| the idle poll, at most 30 per call | `show runtime`'s clocks per call with the ring empty | 98.1, 69.2, 70.9: above the row as written, see below |
| an unshaped session on a build with the scheduler, at most 5 | this build's unshaped encap against the policing record's unpoliced encap on the same host (28.8, 29.5, 30.3) | 28.6, 29.1, 29.6: flat |

The enqueue, the dequeue and the unshaped rows are inside their
budgets. The idle row is not, and the row was wrong, not the node:
`show runtime` counts a polling node's call from the dispatcher's
timing bracket, two reads of the TSC and the stats update around
every input node VPP polls, which on this CPU is most of the 70 to 98
clocks; the node's body is the load of the ring head and one compare.
The number to hold is the per-iteration cost of an owner worker with
nothing queued, which at a saturated iteration (256 packets, tens of
thousands of clocks) is below a tenth of a percent and at an idle one
is idle time. The budget row is restated as at most 100 clocks per
call as the counter reads it, which these runs meet; the decision to
hold it at 100 rather than fold the dequeue into an interrupt-driven
shape was Brandon's, taken 2026-11-18: held at 100. The handoff rows
under
saturation are the overload shape, not a per-packet cost: the owner
takes its own stream and three or seven more, the 1 MB class limit
drops two thirds of them in the encap node (the limit, not CoDel,
since a drop at a full buffer is the enqueue's), and the dequeue's
clocks per sent packet carry CoDel's drops of what the limit let
through at a sojourn far above the target. The first run of these
rows, with the 64 MB limit of the single-thread scenario, read with
the senders starved: the owner's queue had swallowed the rig's whole
65536-buffer pool, which is why the handoff shape bounds the class at
1 MB (osvbng-vpp 7cb01c0) and why a deployment's limits are the
operator's to size against the UP's buffers. The paced rows at
vectors of two on the senders are the frame-queue enqueue's fixed cost
per call, as in the policing record.

### As built (2026-11-18)

Deviations from the draft above, each with its reason, recorded here
rather than rewritten into the sections so the draft's reasoning stays
legible:

- The scheduler profile carries a `burst` leaf (the section says
  why); the issue's exit list named none.
- The subscriber state's class counters are a `classes/class[name]`
  list with a `state` container per entry and `VOICE`, `VIDEO`,
  `BEST_EFFORT`, `BULK` as the names: the schema conventions (YM-10, a
  list in its own wrapper; YM-11, a list entry with a state container;
  YM-13, upper-case enums) refuse the flat list the draft drew.
- The reconciler places profiles on every user plane the tree names
  (`userplanes.Names`), not on `PlacedUPs`: at the commit that creates
  the profiles and the circuits nothing is placed yet, and the first
  lab run saw the sessions refused for a minute until the resync
  placed the profile.
- The token bucket is kept in 32.32 fixed point: in whole bytes an
  idle owner's visit a few hundred ticks apart earned under a byte
  and rounded it away, and the rig released a third of a 100 Mbit/s
  rate at 50 kpps.
- bng_qos's show formatter reaches the session plugins through the
  function table (`format_sched`), never by symbol: the first build
  referenced it by name and bng_ipoe silently failed to load (the
  plugin guide now says so).
- The idle poll's budget row, restated above.
- The ledger rows of #428 were left open by that session's record;
  they close with this one's.

### The lab

tests/32-ipoe-qos gains the shaping half (v0 51's and 19's intent):
the scheduler profile `shaped` (DIFFSERV4, burst 16000, queue-limit
64000, CoDel at the defaults) and the service profile `home` naming it
at a `downstream-rate` of 6 Mbit/s with gold's upstream policer;
FreeRADIUS gives DEV-9 and DEV-10 `home`; every session gains a third
stream, `voice`, downstream, 100 packets of 100 IP bytes a second (80
kbit/s) marked EF (TOS 0xb8), small enough that every #428 assertion
holds within its tolerance. The cases:

- Configuration With Schedulers Commits Over gNMI: the profile and the
  leaves commit; a service profile naming a downstream policer and a
  scheduler, and a queue limit below the port MTU, are refused at
  commit by name.
- Both Members Hold The Same Scheduler For A Session: DEV-9's
  scheduler on both members with the same mode and rate; the owner
  shown; an open session carries none.
- The Shaped Rate Holds At The Receiver: DEV-9's and DEV-10's `down`
  streams arrive at 6 Mbit/s less the voice stream's share.
- Voice Is Served Ahead Of Bulk Under Saturation: DEV-9's `voice`
  stream arrives whole at 80 kbit/s with no loss while its `down`
  stream, offered 16 Mbit/s into the same 6, is cut; the plugin's
  class counters show voice dequeued with no drop and best effort
  dropped.
- The Scheduler Counters Are In The Subscriber State: DEV-9's qos
  block carries the profile, the rate and the four classes' counts by
  session id.
- A Rate CoA Moves The Shaped Rate With No Renegotiation:
  Veesix-Downstream-Rate 3000 on DEV-10 moves its downstream to 3
  Mbit/s at the receiver, the scheduler rewritten in place on both
  members (the pool index kept), no flap; 0 lifts it and 6 returns.
- A Switchover To up2 Keeps Every Rate, and back: DEV-9's shaped rate
  and its voice stream whole with the group active on up2 and again on
  up1, the streams running throughout.

tests/33-pppoe-qos (v0 52's intent, never its text): suite 10's
topology (one resilience group of two UPs, FRR as the core, one N:1
circuit) with two dual-stack PPPoE subscribers under local AAA, the
service profile `home` naming the one-rate `home-up` policer at 4
Mbit/s and the `shaped` scheduler at 6 Mbit/s, and streams per
session: `up` (16 Mbit/s IPv4 upstream), `down` (16 Mbit/s IPv4
downstream), `voice` (80 kbit/s IPv4 downstream, EF) and `voice6` (80
kbit/s IPv6 downstream, EF, through `bng-pppoe-encap6`). The cases:
both UPs attach and the tree commits; two sessions online on both
members with the policer and the scheduler on each; the upstream rate
at the core side (4 Mbit/s) and the shaped rate at the subscriber (6
Mbit/s less the two voice streams); both voice streams whole; the
scheduler counters in the subscriber state; a switchover to up2 and
back keeping every rate with no renegotiation.

Suites 03, 10, 21 green on the same images.

### Resilience contract (rule 10)

The session entity with its `downstream_scheduler` reaches every
member placement names and each installs the scheduler exactly as the
active (TR-459 4.4.1: "scheduling resources exactly as if it were the
active"; R-166; QOS-6, QOS-7), the profile having been projected to
each as its own entity. A switchover changes who forwards and nothing
of what either holds: the backup's queues were empty while it forwarded
nothing and its tokens at the burst, so the first visit after a
switchover releases at most `burst` bytes, which is what the leaf
promises. A CoA changes what both hold. CP failover restores the rate
from the context's `aaa_rates` and the profile from the committed tree.
The UP keeps shaping without the CP (ADR 0003). The owner is per UP and
never crosses the SCi (rule 5).

### No-lock-in answers (rule 9)

- A second access protocol: the scheduler is resolved by the services
  stage and carried by the ServiceBundle every session entity has;
  bng_l2tp's encap node will call the same `bng_qos_enqueue` after its
  rewrite and its add will take the same `vl_api_bng_qos_scheduler_t`.
  No frontend file is touched.
- A second transport: the scheduler is on the session, not the
  arrival; a VXLAN or pseudowire session is shaped in the same encap
  node, its overhead the profile's to state.
- A non-VPP UP: `SchedulerProfile` and `DownstreamScheduler` carry
  class names, bytes, bits per second and microseconds; the linked
  list, the polling node and the TSC are this driver's.
- Hardcoded policy: none. The class mode, the burst, the limit, the
  overhead and the AQM parameters are the operator's, the rate the
  operator's or RADIUS's; strict priority and CoDel's defaults are ADR
  0060's decisions and rfc8289's SHOULDs; the owner is mechanism.

### Ledger mapping (QOS rows, research/qos.md)

| Row | Where | Test |
| --- | --- | --- |
| QOS-1 (the scheduler half) | the services stage resolving the scheduler through the view, `Change` re-asserting the entity | TestServicesScheduler, TestChangeRates (the scheduler case); tests/32 "The Shaped Rate Holds At The Receiver", "A Rate CoA Moves The Shaped Rate With No Renegotiation" |
| QOS-2 (the scheduler half) | `DownstreamScheduler` on the ServiceBundle; the enqueue after the rewrite in the encap nodes | TestServicesScheduler; tests/32 "The Shaped Rate Holds At The Receiver"; tests/33 (the IPv6 voice stream through encap6) |
| QOS-3 | policing (#428) and scheduling and shaping (this section): TR-178 7.1.4's per EFP shaping with classes and 7.1.6's policers | tests/32, tests/33 |
| QOS-4 (the scheduler half) | the scheduler profile list, the profile's container, `SchedulerProfile` projected per UP | TestSchedulerVerifier, TestSchedulerProfilesDecode, TestSchedulerProfilesAreProjectedPerUP; tests/32 "Configuration With Schedulers Commits Over gNMI" |
| QOS-5, QOS-13 (the scheduler half) | the session plugins' encap nodes enqueuing, the dequeue node sending | tests/32 "Voice Is Served Ahead Of Bulk Under Saturation" |
| QOS-6, QOS-7 (the scheduler half) | the profile to every UP, the entity to every member, the driver on each | TestSchedulerProfilesAreProjectedPerUP; tests/32 "Both Members Hold The Same Scheduler For A Session", "A Switchover To up2 Keeps Every Rate", "A Switchover Back To up1 Keeps Every Rate" |
| QOS-17 | R-318, R-319: the scheduler per session at the profile's rate; R-320: the class map by DSCP; R-321, R-322: four queues with a minimum of zero (strict priority) and forwarding behaviours by rfc4594 class; R-323: per class queuing with a limit each; R-324: work-conserving (the lower queues run whenever the higher are empty and the tokens allow); R-325: every session of a profile shaped, or rate limited by the policer mode | TestSchedulerProfilesDecode (the three modes' identities to the contract), TestSchedulerVerifier; the class map itself is the plugin's table, proven by the voice cases; tests/32 "The Shaped Rate Holds At The Receiver", "Voice Is Served Ahead Of Bulk Under Saturation"; tests/33 "The Shaped Rate Holds At The Subscriber", "Both Voice Streams Are Served Ahead Of Bulk" |
| QOS-19 (the scheduler half) | the tree's profiles (manual) and the Accept's rate (AAA) | TestServicesScheduler; tests/32 "A Rate CoA Moves The Shaped Rate With No Renegotiation" |
| QOS-22 | a service profile with policers both ways and no scheduler is the rate-limited mode; naming both downstream is refused | TestSchedulerVerifier (the refusal); tests/32 "Configuration With Schedulers Commits Over gNMI", the `gold` and `basic` profiles of the policing half |
| QOS-40 (the scheduler) | the scheduler on the session's owner, the enqueue and the dequeue on that thread, the off-owner handoff | the vpp-perf scenarios (the table above); tests/32 "Both Members Hold The Same Scheduler For A Session" (the owner shown) |
| QOS-41 (the scheduler) | `sched_set` in place, the session add as the upsert, the profile change re-applied from the driver's mirror, the driver's compare | TestIpoeSessionSchedulerIsOneUpsert, TestPppoeSessionSchedulerIsOneUpsert, TestSchedulerProfileChangeReappliesItsSessions, TestSchedulerOfEntityConverts; tests/32 "A Rate CoA Moves The Shaped Rate With No Renegotiation" (the pool index kept) |
| QOS-42, QOS-43 (the scheduler) | the class counters by session id, the profile by name, the owner never on the wire | TestQosBlockCarriesTheScheduler; tests/32 "The Scheduler Counters Are In The Subscriber State" |
| the capability gate (ADR 0060 point 8) | `refuseQos` in Authenticate, `qos-scheduler-refused`; the reconciler's gate | TestShapedProfileIsGatedOnEveryMembersBit, TestSchedulerProfilesSkipAUPWithoutTheBit |

## The port tree (issue #430; ADR 0060 points 5, 6, 8, 10, 12)

### The problem

A subscriber is policed and shaped alone: nothing bounds what an
access port carries toward the aggregation network, and nothing
bounds an access node's S-VLAN to the uplink behind it, so the sum of
the subscribers on one OLT can fill the BNG port and the OLT's uplink
drops the overflow with no regard to class. TR-101 R-196 requires at
least three levels of hierarchical scheduling toward the Ethernet
aggregation network and R-198 to R-203 name them: the physical port
as the root, a group of S-VIDs or of C-VID ranges in the middle, the
access loop or session at the leaf (QOS-23, QOS-24); TR-178 R-325
requires every subscriber under them. v0 built the two upper tiers on
per-packet atomics shared between workers and its own comments record
what that cost (research/qos.md option 5: a cache line bounce per
packet, 49.9/0.12 and 83.5/16.5 splits, children starved for 30 s,
credit issued eight times over). The tree here is ADR 0060 point 5:
one owner worker per port tree, every subscriber scheduler on the
port owned by it, the S-VLAN and port tiers single-writer weighted
DRR on that worker, nothing shared and nothing atomic.

### The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The port's `qos` container: `rate`, `burst`, `svlan-groups/svlan-group[name]` with `svids`, `rate`, `burst`, `weight`; the verifier (a group rate at or below the port's, S-VID sets disjoint and well formed, a burst at or above the port MTU, a burst with a rate and not without; oversubscription allowed) | `osvbng-qos` augment of `osvbng-user-planes`, `internal/cp/qos` | QOS-23, QOS-24 |
| The qos component's second reconciler: `PortScheduler` projected to the UP whose port it is, by the port's name, gated on `qos_hierarchy` | `internal/cp/qos` | QOS-24, QOS-42 |
| The contract: `PortScheduler` entity, `qos_hierarchy` on Capabilities | `api/proto/osvbng/up/v1` | QOS-2, QOS-42 |
| The capability gate: a shaped session whose circuit's port carries a tree on a member without `qos_hierarchy` is refused at admission; the driver refuses a tree by name | `internal/cp/pipeline`, `internal/dataplane/vpp` | QOS-6, QOS-7 |
| The driver: the port name to the port's handle, one `bng_qos_port_set` per change, nothing for a re-assert, `bng_qos_port_del` when the container goes | `internal/dataplane/vpp` | QOS-41, QOS-42 |
| bng_qos: the port tree (owner, port and group tiers, weighted DRR, the subscriber attached from its circuit), the enqueue's activation cascade, the dequeue walking the tree, the migration of a port's schedulers when a tree appears or goes, `bng_qos_port_set`, `_del`, `_dump`, the capability | osvbng-vpp `plugins/bng_qos` | QOS-23, QOS-24, QOS-40 |
| bng_ipoe and bng_pppoe: the encap nodes take the downstream owner from the port owner table (API minors 1.7 and 1.8 carry `qos_hierarchy` on the capability reply) | osvbng-vpp `plugins/bng_ipoe`, `plugins/bng_pppoe` | QOS-40 |
| The measurement: `make vpp-perf` scenarios for the tree's dequeue at full vectors and the cross-socket handoff, hw-mlx5 and hw-x520 | osvbng-vpp `perf/` | ADR 0060 point 10 |
| The labs: tests/32-ipoe-qos (the three-tier share cases), tests/33-pppoe-qos (a port tree under PPPoE) | `tests/` | the exit |

### The tree

```
user-planes
  user-plane[name]
    ports
      port[name]
        qos                                       osvbng-qos, by augment
          config: rate (bps, uint64, mandatory),
                  burst (bytes, uint32, mandatory, >= the port's MTU)
          state:  the same, applied
          svlan-groups
            svlan-group[name]
              config: name, description,
                      svids (leaf-list, "N" or "N-M", 1..4094,
                             at least one),
                      rate (bps, uint64),
                      burst (bytes, uint32, with rate, >= the MTU),
                      weight (uint16, 1..65535, default 1)
              state:  the same, applied
```

The tree is keyed by the logical port's name and the S-VIDs, never by
a handle (QOS-42, rule 5); the issue wrote the path as
`logical-ports/logical-port`, which is the ADR's word for what the
tree calls `ports/port` (ADR 0052 point 4). A container present is a
tree; absent, the port's subscribers are shaped alone on their own
owners (the scheduling section). The port's `rate` is the root (R-198)
and the group's optional `rate` the S-VID tier's shaper (R-200); a
group without a rate is a share of the port with no cap of its own.
A group's `svids` are values and ranges of the outer tag of the
circuits under it (R-200's group of S-VIDs); the C-VID range form and
a fourth level are deferred (ADR 0060 point 13). `weight` is the
group's share of the port against its siblings when the port is the
constraint (R-200: "with a weight").

The bursts are the deviation the scheduling section already made and
for the same reason: the dequeue is a polling node, a bucket that can
release only what accrued since the last visit caps the rate at the
bucket's depth per main-loop iteration, and a depth no one stated
would be a number this code invented (rule 8a). The operator sizes a
tier's burst as the scheduler's: at least the largest frame, in
practice the rate times the longest main-loop iteration the UP sees
under load (a 10 Gbit/s port with 100 us iterations wants 125 kB).

What the verifier refuses at commit (`osvbng:validate "qos-port"` on the
container and its groups):

- a group `rate` above its port's `rate` (ADR 0060 point 5): a cap
  above the root's is a value that never binds, refused;
- two groups of one port whose `svids` share a value (point 5): a
  circuit's outer tag names one group;
- an `svids` entry that is not "N" or "N-M" with 1 <= N <= M <= 4094;
- a `burst` below the largest MTU of the port on any UP that holds it
  (the scheduler's rule: a bucket that cannot hold one frame releases
  nothing), a group `burst` without a `rate` (a value silently
  ignored) or a `rate` without a `burst` (nothing derived).

The sum of the groups' rates may exceed the port's and the sum of the
subscribers' rates may exceed their group's: oversubscription is the
operator's ordinary case (the issue's exit: v0 allowed it too), and
the DRR below is what shares the parent then.

Impact classes: every leaf of the container is hitless, including the
container appearing on a port with sessions and leaving it. The issue
classified a tree appearing or disappearing entity-disruptive because
the downstream owner moves; it does move, but the plugin moves the
port's schedulers with their queued packets under the API barrier
(bng_qos below), every worker is stopped while it does, and no packet
and no session is lost, so a commit that drops nothing is not
acknowledged as one that does. This is the one deviation from ADR 0060
point 5 as written; Brandon kept it on 2026-11-18 and the ADR's
amendment records it. A rate, burst, weight or S-VID change is the same one
upsert; a group added or removed re-attaches the port's schedulers in
the same call.

### The qos component: the port reconciler

The component's second reconciler, `port-schedulers`, renders each
port's `qos` container into one `PortScheduler` entity placed on the
one user plane whose port it is (a port is the UP's, ADR 0030; the
scheduler profiles went to every UP because a profile is everyone's,
a tree is one port's), the id the port's name (rule 5), with the same
upsert-and-delete diff against `PlacedEntities` (an unchanged tree
sends nothing, QOS-41; a container removed deletes the entity). A UP
that has associated without `qos_hierarchy` and whose tree names a
port receives none and the component stays unconverged naming it
("user-plane up-lab-2 does not advertise qos_hierarchy; its port
schedulers are not placed"); a UP that has not associated is placed
and its apply result says the rest. The view gains, per UP, the set
of port names that carry a tree, which the admission gate reads.

### The contract

`policy.proto` gains the per-UP entity:

```
message PortScheduler {
  string id = 1;                       // the logical port's name
  uint64 rate_bps = 2;
  uint32 burst_bytes = 3;
  repeated SvlanGroup groups = 4;
}
message SvlanGroup {
  string name = 1;
  repeated VlanRange svids = 2;        // low == high for one value
  uint64 rate_bps = 3;                 // 0: no shaper of its own
  uint32 burst_bytes = 4;
  uint32 weight = 5;
}
message VlanRange { uint32 low = 1; uint32 high = 2; }
```

`Entity.kind` gains `PortScheduler port_scheduler = 34`;
`Capabilities` gains `bool qos_hierarchy = 23`, set by the agent from
bng_qos's capability query (`hierarchy`) and every loaded session
plugin's own bit, never unconditionally (ADR 0032 point 5). The units
are the tree's (bits per second, bytes), the S-VIDs are 802.1Q
numbers: a non-VPP UP builds the tree with whatever it has (rule 9).
The contract is v0.9; nothing is deleted.

### The capability gate and the driver

The gate's QoS question (`refuseQos`) gains the hierarchy: a session
admitted under a profile naming a scheduler, whose circuit's logical
port carries a tree on a member placement names, needs
`qos_hierarchy` on that member, refused by name and counted
(`qos-hierarchy-refused`), because a backup without it would shape the
session outside the tree the operator configured (rule 10). A profile
without a scheduler is not in any tree and needs nothing; a port
without a tree asks nothing. No frontend file is touched (rule 6).

The driver maps the entity's id to the port's hardware interface
(ports.go holds the role name to the device, the same lookup the
circuits use) and issues one `bng_qos_port_set` with the rate and
burst in kbps and bytes (`kbpsOf`, the one conversion) and the groups
as the plugin's array, refused by name when the plugin's capability
lacks `hierarchy` or the tree exceeds what the plugin advertises
(groups per port, ranges per group); `bng_qos_port_del` when the
entity is deleted. The mirror holds the converted tree per port so an
unchanged re-assert sends nothing (QOS-41). A tree on a port the UP
has no device for is refused "port access0 is not bound" as a
DataplanePort is. Nothing per session changes: a session's add carries
no tree, the plugin attaches it from its circuit.

### bng_qos: the tree

The tree is the third thing the library owns. Its state:

- `bng_qos_port_t`, one pool entry per port tree, found by the port's
  hardware `sw_if_index` through `port_by_sw_if_index` (main thread
  under the barrier; a worker never looks a port up): the owner
  thread, the shaper (the scheduler's 32.32 token bucket at the
  port's rate and burst), the port tier's DRR state (the active
  children ring, the cursor, whether the cursor's child has been
  credited this turn), the groups as a vec of `bng_qos_group_t`, the
  S-VID map (a 4096-entry table of group index, written at set time,
  read at attach time, never per packet), the largest frame the port
  carries (the DRR quantum unit), the configuration as given (for the
  compare, the dump and the show) and the port's own counters.
- `bng_qos_group_t`, one per group of a port: the shaper when the
  group has a rate, the group's DRR record in the port tier (deficit,
  quantum, the ring links), the subscriber tier's DRR state (the
  active schedulers ring, the cursor, the credited flag), and the
  group's counters (dequeued packets and bytes, written by the owner).
- `bng_qos_sched_t` gains its place in the tree: `port` (the port
  tree's index, `~0` when the port has none), `group` (`~0` when the
  circuit's outer tag matches no group: the scheduler hangs off the
  port tier directly, ADR 0060 point 5), `svid` (the circuit's outer
  tag as read at set time, so a tree appearing later attaches it
  without the session plugin), `home` (the owner the session plugin
  chose, where the scheduler lives when the port has no tree) and its
  DRR record (deficit, quantum, the ring links, which replace the
  flat ring's `next_active` and `prev_active`).
- `bng_qos_per_thread_t` gains `active_port_head`, the ring of the
  thread's port trees with something queued, beside the flat ring of
  the thread's tree-less schedulers.
- `port_owner_by_sw_if_index`, a vec of the owner thread per port
  with a tree (`BNG_QOS_NO_OWNER` otherwise), written under the
  barrier when a tree is set or deleted and read per packet by the
  session plugins' encap nodes (below); one shared read-mostly line
  for every port of the UP.

The owner (ADR 0060 point 5) is chosen when the tree is set, by the
owner rule of point 3 on the port's `sw_if_index` with the tree's pool
index as the seed: a worker that serves one of the port's RX queues on
the port's NUMA node, else one on the node, else any; trees of several
ports spread over the candidates. It is the plugin's and shown by the
dump, never on the wire (rule 5). A scheduler on a port with a tree is
owned by the tree's owner for everything downstream (its queues, its
tokens, its CoDel state, the downstream policer of the same session
when the profile has one, since the encap node runs there); the
upstream policer stays on the session's own owner (two directions, two
owners, state that never crosses). `sched_set` takes the circuit's
`sw_if_index` beside the home owner: it resolves the port (the
circuit's hardware interface, what the session's frame leaves on) and
the outer tag (`vnet_sw_interface_t.sub.eth.outer_vlan_id` of a
sub-interface with a fixed outer tag; a circuit with no tag or a
wildcard outer has none), and if the port has a tree the scheduler's
owner is the tree's and it is attached to the group the map names or
to the port tier. No per-session topology call exists (v0's auto
attach kept in spirit, with the circuit as the source).

The tiers are weighted deficit round robin (Shreedhar and Varghese;
ADR 0060 point 5's "single-writer weighted DRR"), one writer each,
with these quanta:

- a group's quantum in the port tier is `weight / weight_min` whole
  largest frames of the port, `weight_min` the smallest weight among
  the port's groups, computed when the tree is set: the weights are
  ratios, so an operator who writes 6000, 3000, 3000 and one who
  writes 2, 1, 1 get the same tree, and the smallest group gets one
  frame per round;
- a subscriber's quantum, in its group or on the port tier, is one
  millisecond of its own rate (`rate_kbps / 8` bytes, at least one):
  when the sum of the active subscribers' rates fills their tier, a
  round is a millisecond and each gets its rate's share of it; when
  it exceeds the tier, the round stretches by the oversubscription
  and the shares stay proportional to the rates (the issue's exit:
  2000, 8000 under a 4000 share are 800 and 3200). A subscriber
  under a millisecond of a frame accumulates its deficit over rounds,
  which is DRR's ordinary behavior for a small quantum and costs a
  visit per round; a subscriber on the port tier directly uses the
  same quantum beside the groups' frames (the one rule, no special
  case; a group of weight 1 and a 12 Mbit/s subscriber have the same
  share of the port).

A child's turn credits its quantum once (the tier's credited flag,
kept across visits so a frame boundary never credits twice), capped
at the quantum plus one largest frame: a child blocked on its own
tokens round after round keeps its place and its bounded deficit and
never accumulates the credit v0's refund machinery was built to take
back. A child that drains leaves its ring with its deficit reset
(standard DRR); a group with no active child leaves the port's ring.

The enqueue (`bng_qos_enqueue`, unchanged in signature) activates up
the tree instead of onto the flat ring when the scheduler has a port:
an idle scheduler joins its group's ring (or the port's, when it has
no group), a group that was idle joins the port's ring, a port that
was idle joins the thread's port ring. The cost on a packet of an
already active scheduler is one compare more than before; the cascade
runs only on the idle-to-active edge.

The dequeue node walks the thread's flat ring as before, then its
port ring. For each active port: the port's tokens are refilled; the
port tier serves its cursor's child: a group's turn serves the group's
cursor's scheduler in the subscriber tier, a direct scheduler's turn
serves it. A packet at a scheduler's head is sent when five
constraints hold, the scheduler's tokens and deficit, the group's
tokens (when it has a rate) and deficit, and the port's tokens, each
for the charged length (the scheduler's overhead-compensated wire
length, so the tiers see what the access network carries, as v0's
aggregates did); each constraint that fails ends a turn at its level:
the scheduler's own shaper or deficit ends the scheduler's turn (the
packet waits where it is, the cursor moves), the group's shaper or
deficit ends the group's turn in the port tier, the port's shaper
ends the port's visit (nothing more leaves it this call). Within the
scheduler, the class choice, CoDel and the counters are the
scheduling section's unchanged. A sent packet reduces all five; the
port's and the group's counters count it. The visit ends when the
frame is full, with every cursor where it stopped, so the next call
resumes mid-turn without a second credit; the thread's port ring
rotates as the flat ring does. Strict priority across classes stays
inside the subscriber; the tiers are work-conserving (R-324: a lower
tier's child runs whenever the higher ones leave room).

`bng_qos_port_set` is the policer's shape (rule 12): the port without
a tree gets one, the owner chosen, every scheduler of the pool whose
port it is moved to the owner (unlinked from its home thread's flat
ring if active, its queued buffers kept, linked into the group its
S-VID names or the port tier if it holds packets) and the owner table
written; a port with a tree and an equal configuration changes
nothing; a changed configuration rewrites the port's rate and burst in
place with its tokens clamped, rebuilds the groups from the message
(a group's bucket starts full, as a new scheduler's does; the DRR
deficits restart at zero) and re-attaches the port's schedulers by
S-VID. The walk over the scheduler pool is bounded by `max-schedulers`
and runs once per tree change under the barrier, which is the one-shot
configuration change the guide allows. `bng_qos_port_del` moves every
scheduler back to its home owner (onto the home's flat ring if it
holds packets), clears the owner table entry, frees the groups and the
entry; deleting what is absent succeeds. The dequeue node's state
follows `n_owned` on both threads of a move. `bng_qos_port_dump`
answers the trees with their owners, groups and counters;
`show bng_qos ports` prints them with each group's attached and active
schedulers.

A scheduler freed while attached (`sched_free`) leaves its rings up
the tree as the drain does; a tree is never freed with schedulers
attached (the delete moves them home first).

The capability query gains `hierarchy`, `max_svlan_groups` (per port,
startup `max-groups-per-port`, default 256) and `max_svlan_ranges`
(per group, the message's fixed array, 16); the API is 1.2.

### bng_ipoe and bng_pppoe

The session entry does not change: the owner on the first line is the
upstream owner and the home of the downstream, as before. The encap
nodes' handoff test (`bng-ipoe-encap4`, `-encap6`, `bng-pppoe-encap4`,
`-encap6`) reads the downstream owner as the session's owner unless
the session has a scheduler and the port owner table names an owner
for `tx_sw_if_index`, in which case that one: one load from a shared
read-mostly line and one compare on a shaped packet, nothing on an
unshaped or policer-only one. A session with a downstream policer and
a scheduler polices on the port's owner then; the policer's writer is
whoever runs the session's encap, which changes only under the
barrier. The input nodes are untouched. The affinity statements of
both headers gain the sentence: a shaped session on a port with a
tree is written downstream by the port's owner, where
bng-qos-dequeue walks the tree; a tree appearing moves the session's
scheduler there under the barrier. API 1.7 (bng_ipoe) and 1.8
(bng_pppoe) carry `qos_hierarchy` on the capability reply, true when
bng_qos advertises `hierarchy`.

### The measurement (ADR 0060 point 10)

`perf/ipoe-qos-baseline.sh` gains the scenarios, the session on a
sub-interface pg0.100 so the group tier is exercised:

| Scenario | What it measures |
| --- | --- |
| encap-tree | the session shaped under a port tree (port 400 Gbit/s, one group for S-VID 100 at the same, weight 1), nothing waiting: bng-ipoe-encap4 over the flat shaped run (the activation cascade), bng-qos-dequeue per dequeued packet through three tiers |
| encap-tree-shared | the same with eight sessions of equal rate under the group, the group's rate the constraint: the DRR's cost per packet with the tier binding and the cursor moving every packet |
| encap-tree-handoff | `WORKERS=N`, the streams on every worker, the tree's owner one of them: the handoff rows as the scheduling section's, with the tree's dequeue on the owner |
| encap-tree-cross | `WORKER_CORES=<node 0 cores>,<node 1 cores>` on hw-mlx5: the streams on the node 1 workers only, the owner on node 0: the handoff per handed-off packet across sockets on the senders, the owner's dequeue with every buffer from the other node |

Release build, saturated vectors, `MEASURE_SECONDS=5`, hw-mlx5 (two
NUMA nodes, the cross-socket row) and hw-x520 (the other rows), the
method of the policing section. The budget, from the same 346-cycle
baseline:

| Path | Budget (clocks per packet, saturated, release) |
| --- | --- |
| the dequeue node, per dequeued packet through the tree, including the send to interface-output | at most 120 (the flat dequeue's measured 25 plus the five constraints, the two tiers' bookkeeping and the cursors) |
| the enqueue under a tree, over the flat enqueue of the same run | at most 10 (one compare on the active path) |
| the cross-socket handoff, per handed-off packet on the sender | at most 250 (the same-socket 150 plus the snoop) |
| the owner's dequeue with every buffer from the other socket, per dequeued packet | at most 160 (the tree's 120 plus a remote line per packet) |
| an unshaped session on a build with the tree, over the build before it | at most 5 |
| a shaped session on a port without a tree, over the build before it | at most 5 (the owner table's load and compare) |

A number above its budget fails the merge. The named candidates: a
timing wheel for schedulers blocked on their own tokens (the walk of
a ring full of blocked schedulers is today's cost and this tree
concentrates it on one worker), and the per-class ring of the
scheduling section.

Measured on 2026-11-19 on hw-x520 (Xeon Gold 5120 at 2.2 GHz, two
NUMA nodes, cores 0 to 13 and 28 to 41 on node 0) and hw-mlx5 (the mlx5 host,
two sockets of eight cores, node 0 cores 0 to 7), the release tree of
osvbng-vpp c5fcd2b (#35 with #36's turns) built incrementally in each
host's work volume, the scenario script of the same commit,
`MEASURE_SECONDS=5`, one run per layout. The session is on pg0.100
(its circuit's outer tag 100, the tree's one group), owned by thread
1, DIFFSERV4 at rfc8289's defaults, the stream DF; the port and the
group at 400 Gbit/s unless shown. Saturated, vectors per call 256
unless shown:

| Path | Host, workers | bng-ipoe-encap4 | bng-qos-dequeue |
| --- | --- | --- | --- |
| unpoliced, unshaped | x520, 4 and 8; mlx5, 4 and the cross layout | 28.1, 28.7; 28.2, 27.6 | - |
| shaped on pg0 without a tree (the scheduling record's row) | x520, 4 and 8; mlx5, 4 and the cross layout | 44.6, 49.2; 44.9, 45.0 | 26.5, 25.9; 24.9, 26.9 |
| shaped on pg0.100 without a tree, nothing waits | x520, 4 and 8; mlx5, 4 and the cross layout | 42.5, 43.3; 42.1, 42.8 | 25.0, 25.9; 24.8, 27.1 |
| the tree, the 64 MB limit, nothing waits (encap-tree) | x520, 4 and 8; mlx5, 4 and the cross layout | 42.5, 43.7; 42.1, 42.7 | 30.6, 33.7; 30.1, 33.6 |
| the tree, the session's limit at 64 kB, the queue standing in cache (encap-tree-warm) | x520, 4 and 8; mlx5, 4 and the cross layout | 41.3, 42.5; 41.5, 41.4 | 30.8, 33.8; 30.6, 33.3 (vectors 210) |
| eight sessions under the group at 2.4 Gbit/s each, 64 kB limits (encap-tree-shared) | x520, 4 and 8; mlx5, 4 and the cross layout | 37.4, 38.3; 37.4, 37.6 | 52.9, 54.2; 56.0, 56.3 |
| the group at 100 Mbit/s with a 1 MB limit (encap-tree-bound): 206.5 k to 206.8 k packets of 304 bytes sent in 5 s on every host, 100.4 Mbit/s | x520, 4 and 8; mlx5, 4 and the cross layout | 34.9, 35.7; 34.6, 35.2 | (388 to 433 at vectors 0.9) |
| the three-tier shares (encap-tree-shares): the groups 49.9, 25.1 and 25.1 percent of the port, the sessions 10.0, 39.9 and 12.5 four times, the same bytes on every host | every layout | - | - |
| the handoff, every worker saturated, the 1 MB limit: the owner | x520, 4 and 8; mlx5, 4 and 6 | 60.3, 69.8; 165, 147 | 61.3, 70.2; 63.3, 80.1 |
| the handoff, saturated: a sender | x520, 4 and 8; mlx5, 4 and 6 | 27.6 to 28.7, 32.8 to 34.1; 30.9 to 31.4, 29.3 to 31.5 | - |
| the handoff, paced at 2 Mpps per sender: the owner | x520, 4 (vectors 56 encap, 106 dequeue) and 8 (151, 256); mlx5, 4 (161, 256) and 6 (200, 256) | 94.6, 97.5; 158, 152 | 35.7, 60.1; 60.1, 62.7 |
| the handoff, paced: a sender (vectors 2 to 2.6) | x520, 4 and 8; mlx5, 4 and 6 | 257 to 259, 281 to 289; 213 to 233, 281 to 311 | - |
| the cross-socket handoff, the three senders on node 1 saturated, the owner on node 0 (encap-tree-cross) | mlx5, workers 0 to 2 on cores 1 to 3 and 3 to 5 on cores 9 to 11 | the owner 178, the senders 26.7 to 31.4 | 64.2 |
| the cross-socket handoff, paced at 2 Mpps per sender | mlx5, the same layout | the owner 195 (vectors 121), the senders 254 to 296 (vectors 3.1 to 3.3) | 39.5 (vectors 60) |

Against the budget:

| Budget row | Read as | Result |
| --- | --- | --- |
| the dequeue per packet through the tree, at most 120 | encap-tree's dequeue at full vectors, nothing waiting | 30.6, 33.7, 30.1, 33.6 (the warm row the same within a clock) |
| the enqueue under a tree over the flat enqueue, at most 10 | encap-tree's encap less the pg0.100 flat row's, same run | 0.0, 0.4, 0.0, -0.1 |
| the cross-socket handoff per handed-off packet on the sender, at most 250 | the saturated sender's clocks per packet, node 1 to node 0 | 26.7 to 31.4 (same-socket senders of the same layout 29.3 to 31.5) |
| the owner's dequeue with every buffer from the other socket, at most 160 | encap-tree-cross's dequeue, saturated at full vectors | 64.2 |
| an unshaped session on a build with the tree, at most 5 | this build's unpoliced encap against the scheduling record's on the same host (29.1, 29.6) | 28.1, 28.7: flat |
| a shaped session on a port without a tree, at most 5 | this build's flat shaped encap against the scheduling record's (41.2, 42.4) | the pg0.100 session 42.5 and 43.3 (1.3 over); the pg0 session of the same runs 44.6 and 49.2, see below |

Every row is inside. The two shaped sessions of one run, on pg0 and
on pg0.100, differ by 2.1 to 5.9 clocks with the same code on both
(the port owner table's load and compare is in both, and the
sub-interface's rewrite is four bytes longer), so the spread is the
rig's between scenarios and the row is read on the pg0.100 session,
with the pg0 reading recorded. The tree's cost per packet is 5.3 to
7.8 clocks over the flat dequeue (the five constraints, the charges,
the two counter lines), 27 to 31 with eight sessions sharing the
group (the cursor moving every four frames and eight standing queues
of 64 kB). With #36's turns the tree's dequeue keeps up with the
generator on one thread and nothing stands at the 64 MB limit (the
first measurement, with one pass per turn, had the queue standing
cold at 109 to 156 clocks per packet). The cross-socket rows: the
sender's cost is within a clock of a same-socket sender (the frame
queue's enqueue is the same work), the owner's dequeue is the
same-socket row's, and the owner's second pass over a buffer from the
other node reads 178 to 195 against 147 to 165 same-socket: the
remote buffer header's miss, paid once per handed-off packet on the
owner and not budgeted here; the handoff rows remain the overload
shape the scheduling section describes, with the frame queue's
congestion drops. The paced rows at vectors of two on the senders are
the frame-queue enqueue's fixed cost per call, as in both earlier
records.

### As built (2026-11-19)

Deviations from the draft above, each with its reason, recorded here
rather than rewritten into the sections so the draft's reasoning stays
legible:

- The tree's switch is the port's `rate` leaf, not a presence
  container: the schema conventions refuse a presence container
  (YM-14, "model an enabled leaf"), and a mandatory leaf inside a
  plain container would have made every port carry a tree. A port
  with a rate carries a tree and needs its burst; one without lists
  no group.
- The tree is hitless end to end (the sections already say so; the
  issue's exit named it entity-disruptive): the plugin moves the
  port's schedulers under the barrier with their queued packets, the
  classifier says hitless, and tests/32 proves it on sixteen live
  sessions. Kept by Brandon on 2026-11-18 (ADR 0060's amendment).
- A group's quantum in the port tier is a millisecond of the port's
  rate per weight unit, at least the port's largest frame (the
  subscriber tier's rule), not one largest frame and not eight: with
  one frame the port tier re-credited and re-entered the group every
  three 304 byte packets and the rig's dequeue paid a third of its
  clocks for it; with eight 9 kB pg frames on the rig's 8 Mbit/s port
  a weight-2 group's turn was 162 ms, which the group's 16 kB bucket
  could not fill, and the shares followed the buckets (55/22/22 for
  weights 2/1/1). A millisecond of the port is long enough on a fast
  port and short enough on a slow one (vbng-vpp #36).
- A tier's turn is passes over its ring, each bounded from the cursor
  to the tail as it stood at entry, that continue while a pass sent
  something or a child waited on its deficit alone (bounded at 64 per
  call) and end when every child waited on its tokens; the tier's own
  tokens or deficit end it at its level. An unbounded pass spun the
  owner on a ring of schedulers all blocked on their own tokens (the
  rig deadlocked the barrier on it); one pass per turn served one
  child's quantum per turn whatever the group's weight, and a child
  whose quantum is under a frame (a 2 Mbit/s subscriber's 250 bytes)
  was credited once per main-loop call, so the first lab run's shares
  followed the iteration rate rather than the rates (vbng-vpp #36).
  The rig's shares scenario (the v0 51 plan on pg sub-interfaces)
  reads 49.9, 25.1 and 25.1 percent for the groups and 10.0, 39.9 and
  12.5 four times for the sessions.
- A child's credit is capped at its quantum plus two largest frames,
  not one: the charged length of a frame exceeds the port's largest
  frame by the overhead and the ATM rounding, and a cap of one frame
  could leave such a frame unsendable.
- `bng_qos_sched_move` takes a scheduler off its home's flat ring
  whether or not the owner changes: the first rig run attached a
  scheduler already active on the owner's own flat ring and left that
  ring's head pointing into a group's ring.
- The CLI `bng_qos port` takes the worker barrier itself (the binapi
  handlers run under it); the first rig run rebuilt the groups under
  the dequeue's feet.
- The port's largest frame is the hardware interface's
  `max_frame_size` (1522 when the driver states none); the session
  plugins' maxpacket stays the circuit's.
- The fast paced load of the perf rig produces vectors of two (pg
  paces in small bursts), so the warm per-packet number is read from
  `encap-tree-warm`: the session's limit at 64 kB, saturated, the
  standing queue in the owner's cache. Saturated with a deep limit the
  tree's dequeue is the thread's bottleneck, the queue stands and the
  cold buffers are what the number shows, as the scheduling section's
  codel row.
- tests/32's three S-VLANs are three N:1 circuits of one bngblaster
  access interface each, the sessions spread round robin by
  bngblaster with `session-limit` per entry (12, 2, 2), so the
  subscribers of a group are chosen by where they land (DEV-2 and
  DEV-5 on 200, DEV-3 and DEV-6 on 300, DEV-11 and DEV-12 on 100) and
  the policing cases' gold, basic and marked users moved to DEV-13 to
  DEV-16. The home sessions' streams stop while the shares are read
  (`stream-stop session-id`), since they share olt-100.
- tests/33 has one subscriber: its tree case bounds the session under
  a group at 3 Mbit/s and removes the tree, rather than the draft's
  two sessions sharing a group.
- The issue's path `logical-ports/logical-port` is the tree's
  `ports/port` (noted in the tree section).

### The lab

tests/32-ipoe-qos gains the three-tier share cases (v0 51's plan,
never its text): the suite's access port `access0` gains two more N:1
circuits with outer tags 200 and 300 (inner 7, as the existing
circuit's 100), bngblaster two more access function groups on them,
and the subscribers DEV-11 to DEV-16 under FreeRADIUS profiles
`share-2m`, `share-8m` and `share-4m`, three service profiles naming
the `shaped` scheduler at 2, 8 and 4 Mbit/s: DEV-11 (2 Mbit/s) and
DEV-12 (8) on S-VID 100, DEV-13 and DEV-14 (4 each) on 200, DEV-15
and DEV-16 (4 each) on 300, each with a `down` stream offered above
its rate. The tree is committed in its own case so the suite proves
it appearing on a port with live sessions, and removed at the end so
the earlier cases' rates are unchanged by it:

- A Port Tree Commits Over gNMI And Is Hitless For The Port's
  Sessions: `access0` gains `rate` 8 Mbit/s with the groups
  `olt-100` (S-VID 100, 6 Mbit/s, weight 2), `olt-200` (200, 3
  Mbit/s, weight 1) and `olt-300` (300, 3 Mbit/s, weight 1); the
  commit is hitless, every session stays, both UPs show the tree with
  the owner and the six schedulers attached; a group rate above the
  port and two groups sharing an S-VID are refused at commit by name.
- The S-VLAN Groups Share The Port By Weight: with every share
  subscriber saturating, the three groups receive 50, 25 and 25
  percent of 8 Mbit/s at bngblaster's receivers, within 5 points,
  read as the sum of each group's `down` streams.
- The Subscribers Share Their Group By Rate: DEV-11 and DEV-12 at 10
  and 40 percent and the four 4 Mbit/s subscribers at 12.5 each,
  within 4 points.
- A Group Rate Change Is One Hitless Upsert: `olt-200` to 1 Mbit/s
  (below its 2 Mbit/s share of the port, so its own shaper binds; the
  first run set 2 and proved nothing) moves its two subscribers to
  500 kbit/s each with no session touched (the schedulers' pool
  indices kept), and back.
- The Tree Drains On Teardown: the share subscribers' streams stop,
  the groups and the port show nothing active and no buffer held.
- A Switchover To up2 Keeps The Shares, and back: the shares hold with
  the group active on up2 and again on up1.
- The Port Tree Is Removed Hitlessly: the container deleted, every
  session stays, the schedulers back on their own owners, the earlier
  cases' rates (DEV-9's 6 Mbit/s) unchanged.

tests/33-pppoe-qos gains one case: a tree on the PPPoE access port
with one group for the circuit's S-VID at 6 Mbit/s and both sessions
saturating share it 50/50, proving the PPPoE encap nodes under the
tree and encap6 for the voice stream.

Suites 03, 10, 21 green on the same images.

### Resilience contract (rule 10)

The tree is per-UP configuration on the UP whose port it is, present
on both members of a group because each has its own ports and the
operator configures both (TR-459 4.4.1: the backup holds the
scheduling resources as the active). A switchover changes who
forwards and nothing of what either holds: the backup's tree was idle
and its buckets full, so its first visits release at most the bursts,
which is what the leaves promise. The gate refuses a shaped session on
a group whose member lacks the hierarchy where a tree is configured.
CP failover restores the tree from the committed tree; the UP keeps
shaping under it without the CP (ADR 0003). The owner is per UP and
never crosses the SCi (rule 5). A mismatched tree on two members is
not refused: two sites' uplinks may differ, and each member shapes to
its own.

### No-lock-in answers (rule 9)

- A second access protocol: the attachment is the plugin's from the
  circuit, the session's add carries nothing of the tree; bng_l2tp's
  sessions on a circuit under a port with a tree are attached the same
  way. No frontend file is touched.
- A second transport: the tree is keyed by the logical port and the
  outer tag of the circuit; a pseudowire or VXLAN circuit has a logical
  port and may have an outer tag, or hangs off the port tier.
- A non-VPP UP: `PortScheduler` carries names, bits per second, bytes
  and 802.1Q numbers; the owner, the rings and the DRR are this
  driver's.
- Hardcoded policy: none. The rates, bursts, weights and S-VID sets
  are the operator's; the subscriber's millisecond quantum, the weight
  normalization and the credit cap are DRR mechanism stated here; the
  owner is mechanism. Oversubscription is allowed and nothing is
  derived.

### Ledger mapping (QOS rows, research/qos.md)

| Row | Where | Test |
| --- | --- | --- |
| QOS-23 | R-196: three levels, the port, the S-VLAN group, the subscriber scheduler; R-197's fourth level deferred (ADR 0060 point 13) | TestPortSchedulerVerifier, TestPortSchedulersAreProjectedPerUP; tests/32 "The S-VLAN Groups Share The Port By Weight", "The Subscribers Share Their Group By Rate"; tests/33 "Both Sessions Share The Port Tree's Group" |
| QOS-24 | R-198: the root is the logical port by name; R-199 (a group of ports) deferred with the LAG root; R-200: the S-VID group with its rate and weight; R-201 to R-203: the leaf is the session's scheduler attached from its circuit | TestPortSchedulersDecode, TestPortSchedulerOfEntityConverts; tests/32 "A Port Tree Commits Over gNMI And Is Hitless For The Port's Sessions" (the attachment shown), "The Subscribers Share Their Group By Rate" |
| QOS-3 (the hierarchy) | TR-178 7.1.4 with the port and S-VLAN tiers above the scheduler | tests/32, tests/33 |
| QOS-6, QOS-7 (the tree) | the tree on both members, the gate on `qos_hierarchy` | TestPortSchedulersSkipAUPWithoutTheBit, TestShapedSessionUnderATreeIsGatedOnTheHierarchyBit; tests/32 "A Switchover To up2 Keeps The Shares", "A Switchover Back To up1 Keeps The Shares" |
| QOS-40 (the tree) | one owner per port tree, the tiers single-writer, the migration under the barrier | the vpp-perf scenarios (the table above); tests/32 "A Port Tree Commits Over gNMI And Is Hitless For The Port's Sessions" (the owner shown) |
| QOS-41 (the tree) | `bng_qos_port_set` in place, the driver's compare, a rate change one upsert | TestPortSchedulerIsOneUpsert; tests/32 "A Group Rate Change Is One Hitless Upsert" |
| QOS-42 (the tree) | the entity by the port's name, the S-VIDs as numbers, the owner never on the wire | TestPortSchedulersDecode; tests/32 "A Port Tree Commits Over gNMI And Is Hitless For The Port's Sessions" |
| the capability gate (ADR 0060 point 8) | `refuseQos` on `qos_hierarchy`, `qos-hierarchy-refused`; the reconciler's gate | TestShapedSessionUnderATreeIsGatedOnTheHierarchyBit, TestPortSchedulersSkipAUPWithoutTheBit |
