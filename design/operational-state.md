# Operational state (phase 1 step 7)

Living design for ADR 0044 (operational state served from per-component
providers over the model, changed by the owner's event, acted on
through YANG actions, read by one metrics component and one CLI), built
from research/operational-state.md (OS-1 to OS-40). Six issues land it
in order: vbng #227 (this document's first cut: the provider contract,
the gNMI frontend's assembly, the re-export from the applied
generation, `system/components`, the user-plane and port state, the
rig's convergence assertion), #228 (the subscribers tree and
tests/gnmi.robot), #229 (the access and radius state, the drops lists,
the UP shows), #230 (the actions), #231 (the metrics component), #232
(the CLI). Each extends this document with what it closes.

## The problem

Every component declared its `config false` tree and nothing serves it
(research/operational-state.md "What exists and what is built"): Get of
type STATE answered empty by a stub, a `config false` path under ALL
answered empty, Subscribe diffed the running configuration alone, and
`Driver.Status`, computed on every reconcile run, had no reader. An
operator could not see whether the instance was converged or whether a
UP had drifted without the CP's log, and the lab read the product
through `vppctl` and log greps. TR-459 R-58 and R-61 are MUSTs.

## The pieces

| Piece | Where | Ledger |
| --- | --- | --- |
| The provider contract, the view a provider writes through, the registration | `internal/cp/config/state.go` (`StateProvider`, `View`, `Registration.State`) | OS-1, OS-18, OS-22 |
| The assembly: re-exports from the applied generation, then the providers, under one prefix | `internal/cp/config/state.go` (`Component.State`) | OS-19, OS-21, OS-34 |
| The tree's state side: a state-only encoding, a diff and a graft at a prefix | `internal/cp/config/tree.go`, `codec.go` | OS-16, OS-20 |
| Get of type STATE, OPERATIONAL and ALL over the assembly | `internal/cp/gnmi/server.go` | OS-1, OS-18 |
| Subscribe over state: ONCE, ON_CHANGE from `state.changed`, SAMPLE, TARGET_DEFINED by the `counters` name | `internal/cp/gnmi/subscribe.go` | OS-2, OS-11 to OS-17, OS-35 |
| The `state.changed` event | `internal/cp/bus/topics.go`, `api/proto/osvbng/events/v1/events.proto` | OS-2 |
| `system/components` and `system/state/converged` | `osvbng-system`, `internal/cp/config/state.go` (the config component's own provider) | OS-24 |
| The user-plane state and the port's link | `osvbng-user-planes`, `internal/cp/userplanes/state.go`, `internal/cp/server.go` (the source) | OS-25, OS-26 |
| The rig's convergence assertion | `deploy/compose/check.sh` | OS-24 |
| The lab's gNMI reader | `tests/gnmi.robot` (first keywords with #227, the suite with #228) | OS-21, OS-26 |
| The core's read side for the block providers, the subscribers provider, the counters from the fold with `collected-at`, `stats-interval`, `state.changed` per entry | `internal/cp/pipeline/state.go`, `accounting.go`, `mss.go` | OS-6, OS-7, OS-9, OS-10, OS-23, OS-28, OS-40 |
| The lease blocks | `internal/cp/ipam/state.go` | OS-29 |
| The `dhcpv4`, `dhcpv6`, `pppoe` and `accounting` blocks | `internal/cp/ipoe/state.go`, `internal/cp/pppoe/state.go`, `internal/cp/aaa/radius/state.go` | OS-23 |
| The counters Notification's timestamp | `internal/cp/gnmi/notify.go` | OS-10, OS-16 |
| The lab's subscriber keywords and the show-path checklist's model cases | `tests/gnmi.robot`, `tests/lib/gnmi-watch.sh`, `tests/lib/gnmi-updates.py`, suites 01, 03, 04, 10, 11 | OS-21, OS-28, OS-40 |
| The members' reported state and the group's requested states, `state.changed` per group | `osvbng-access`, `internal/cp/access/state.go` (the provider and the StatusReport consumer) | OS-27 |
| The RADIUS server, group and policy counters, `dead-since`, the radius drops | `osvbng-radius`, `internal/cp/aaa/radius/state.go` | OS-38 |
| The pools' `allocated` and `free` | `internal/cp/ipam/state.go` | OS-38 |
| The ipoe profile's `servers/server[address]`, the frontends' and the core's `statistics/state/counters` and `drops` | `osvbng-ipoe`, `osvbng-pppoe`, `osvbng-subscriber-management`, `internal/cp/{ipoe,pppoe,pipeline}/state.go` | OS-38 |
| The UP's `desired-generation` | `osvbng-user-planes`, `internal/cp/userplanes/state.go` | OS-25 |
| The UP shows on `osvbng-show`: `srg`, `pppoe-sessions`, `pppoe-groups` (`pppoe-interfaces` until contract v0.14), `errors`, `punt` (vbng #301) | `api/proto/osvbng/up/v1/routing.proto` (the show kinds), `internal/cp/show.go`, `internal/agent`, `internal/dataplane/vpp/show.go` | OS-39 |
| The actions | #230 | OS-30 to OS-33 |
| The metrics component, the session counts | `internal/cp/metrics`, `internal/cp/pipeline/state.go` (`statistics/sessions`), `cmd/osvbng-cp` (`--metrics-listen`) | OS-36 |
| The CLI: show as a tree or a schema-derived table, the views as data, watch, the verbs over the Action RPC | `cmd/osvbng`, `internal/cli`, `internal/cp/builtin`, `docker/Dockerfile` | OS-37 |

## The provider contract

ADR 0044 point 1: no second tree. A component serves the `config false`
nodes its modules declare from the memory it already holds, at read
time, for the request in hand. The contract, in `internal/cp/config`:

```go
// StateProvider serves one config false subtree at read time.
type StateProvider interface {
    // Prefix is the subtree the provider answers for, a path with no
    // keys (/user-planes, /system, /subscriber-management/subscribers).
    Prefix() Path
    // Provide fills the view with the state under prefix, which is
    // Prefix() or a path below it (an entry, a state container, one
    // leaf); a provider may fill more than asked and the frontend
    // encodes what the request named. It runs on the reader's
    // goroutine with no lock a packet path waits on (OS-35).
    Provide(ctx context.Context, prefix Path, v *View) error
}
```

`View` is the only writer of state. It wraps the tree being assembled
and exposes `Set(path, lexical)`, `Merge(path, object)` (a JSON-shaped
Go value with plain names, the way a provider renders a struct),
`Delete(path)` (a resource that is absent has no state, OS-19),
`Entries(list)` (the entries the re-export pass created, so a provider
iterates what is applied rather than what is running), and what the
config component knows that state may need: `Staged()` (the
dataplane-restart changes awaiting their restart, UPS-17),
`Components()` and `Converged()` (the drivers' status, CFG-46), so the
system module's provider renders `system/components` without a
reference to the config component at registration time. The
configuration verbs keep refusing writes into `state`
(tree.go: SetLexical, MergeJSON); the view's writes are unexported tree
methods, so nothing but a provider in an assembly can create a state
node, and nothing stores the result (RS-7, rfc8342 5.3 "does not
persist"). A value that violates its leaf's type is refused by the
same parser configuration goes through (OS-20): the provider's error
is logged with the path and the leaf is omitted, never emitted wrong.

Registration carries the providers beside the modules, verifiers,
classifiers and reconcilers (`Registration.State []StateProvider`), so
a component owns its state from its first commit as it owns its schema
(ADR 0019, rule 7). The config component checks at construction that
every provider's prefix resolves in the schema and names a node that
has `config false` descendants.

## The assembly

`Component.State(ctx, base, prefixes)` is what every reader calls: the
gNMI frontend for a Get, a ONCE, a sample and a change; the metrics
component (#231) for a scrape. `base` is nil for a state-only read or
a clone of running for a read that returns configuration and state
together. For every prefix, in this order:

1. **The re-exports from the applied generation** (ADR 0044 point 2,
   OS-19). For each registered component, the generation its driver
   reports applied (`Driver.Status.Generation`) is looked up in the
   datastore's retained history; the config component walks that
   generation's tree under the prefix and, for every node whose
   module the component owns and which has a `config` and a `state`
   container, copies the `config` leaves into `state`, defaults
   materialised (rfc8342 5.3: the value in use is the default when
   nothing is set). The list entries on the way are created in the
   view with their keys. A node whose owner reports no applied
   generation yet, or a generation the history no longer retains (a
   component fifty generations behind has a last-error that says
   why), gets no re-export: nothing is in use. The running tree while
   a reconcile is pending is never the source.
2. **The providers** whose prefix covers the request or lies under it,
   each called with the narrower of the two paths. A provider adds
   its leaves and may delete a `state` container for a resource that
   is absent.

The owner of a node is the component whose registration carries the
module that instantiates it (`Schema.moduleOf`, the augmenting module
for augmented nodes), so ipam's pools under `/subscriber-management`
re-export from ipam's applied generation and the core's service
profiles from the core's. The map from module to component is built
at construction and the top-level nodes a component's modules touch
are its roots, the prefixes its `state.changed` names when its applied
generation moves.

The sensitive leaf (OS-34) needs nothing new: the extension sits on
the grouping both containers use, so the state re-export of
`secret-key` carries `osvbng:sensitive` and is read as the
configuration leaf is, as stored by a principal that may write it
(ADR 0061's amendment of 2026-12-02; the frontend's redact walk is
gone).

Encoding a state-only read skips every `config true` node but the
keys of the list entries on the path (`Tree.EncodeStateJSON`): a
`user-plane` entry reads as `{"name": "up-1", "state": {...}}` so the
entry stays identifiable in RFC 7951 JSON, and the `config` container
and its OpenConfig key mirror never appear in a STATE answer. The
OPERATIONAL type (gNMI 3.3.1: "read-only data related to software
processes operating on the device, or external interactions") is the
state-only encoding without the re-exported leaves: a `state` leaf
whose name a sibling `config` leaf carries is derived from
configuration and is skipped. ALL encodes the running clone with the
state filled in, defaults in use for the configuration leaves.

## The tree's state side

Three additions to `Tree`, all used by the frontend and the assembly
and none by a configuration transaction:

- `EncodeStateJSON(p, ietf, operational)`: the filtered encoding above.
- `DiffAt(o, p)`: the changes that turn `t` into `o` under `p` alone,
  the same `Change` list `Diff` produces, so a stream's ON_CHANGE over
  one entry costs one entry (OS-16: one Update per leaf; a list entry
  present on one side only is one Create or Delete at the entry,
  OS-13).
- `Graft(p, from)`: replaces the subtree at `p` in `t` with a copy of
  `from`'s subtree at `p` (absent in `from` deletes it in `t`), how a
  stream's view takes a re-read prefix.

## Get

`Server.Get` (gNMI 3.3) per path, after the target check and the
encoding check:

- `CONFIG`: running, as before (CFG-11 to CFG-13); a `config false`
  path answers an empty response, there is nothing of that type.
- `STATE`: the assembly over an empty base at the path, encoded
  state-only; `OPERATIONAL`: the same without the re-exports.
- `ALL` (the default): the assembly over a clone of running at the
  path, encoded with defaults. A `config false` path under ALL is
  served from the same assembly (the stub at server.go:160-162 is
  gone).

An absent node (a UP not configured, a state container pruned, a
subtree nothing provides) is NotFound, as CFG-13 has it for an absent
configuration node; a path that names a node of another type (a
configuration leaf under STATE, a re-export under OPERATIONAL) is
absent too. One Notification per path, the timestamp the time of the
read (OS-10's collection time arrives with the counters in #228: the
Notification of a session's counters carries `collected-at`).

## Subscribe

`subscriptions.serve` keeps the shape of CFG-26 to CFG-34 and gains the
state side (OS-2, OS-11 to OS-17, OS-35):

- **The view.** A stream holds `view`, the tree it last told the
  collector about: a clone of running with the state assembled under
  every subscribed path. The initial updates (ONCE and STREAM alike)
  are `leafUpdates` over the view, then `sync_response` (OS-14;
  `updates_only` sends it first).
- **Events.** The frontend subscribes to `config.committed` as before
  and to `state.changed` (the owner's event, ADR 0044 point 3, carrying
  the changed path prefix). Each event is fanned out to every stream's
  channel without blocking; a stream whose channel is full loses the
  event and its next heartbeat or sample resends current values
  (OS-35, the rule telemetry already lived by at subscribe.go:76-85).
- **ON_CHANGE.** On a commit the stream rebuilds the whole view (a
  commit is an operator's act, rare) and emits `view.Diff(fresh)`
  filtered to its paths. On a `state.changed` with prefix Q, for every
  subscribed path W where one of Q and W is a prefix of the other, the
  stream assembles the longer of the two over a clone of running into
  a fresh tree, emits `view.DiffAt(fresh, R)`, and grafts the fresh
  subtree into its view. A removed entry is one delete at the entry;
  a removed leaf is a delete, or the default as an update where the
  schema has one (CFG-33). A subscription to a path that does not
  exist yet (a UP not yet configured, a session not yet admitted,
  OS-15) sends nothing at sync and emits when an owner's event names
  it: the prefix relation covers both directions, so the event for
  the entry wakes the subscription to a leaf under it. A change under
  a want whose mode is SAMPLE is not delivered on change (gNMI
  3.5.1.5.2: a SAMPLE subscription is sent every sample interval and
  nothing else), which the commit path did not honour before this
  step.
- **SAMPLE.** Every `sample_interval` the stream rebuilds the view for
  its SAMPLE paths and sends every leaf, `suppress_redundant` dropping
  the unchanged ones against what was last sent, `heartbeat_interval`
  resending regardless; an interval below the floor is
  InvalidArgument and 0 asks for the floor (CFG-30, OS-12).
- **TARGET_DEFINED** (OS-17, ADR 0044 point 3). The target decides per
  leaf by the one convention every counter block in our modules
  carries: a leaf under a container named `counters` is a counter and
  is sampled; every other leaf is event driven and is delivered on
  change. A TARGET_DEFINED path is therefore two wants in one: its
  counters leaves on the sample ticker at the target's floor with the
  request's `suppress_redundant` and `heartbeat_interval`, the rest on
  the change path with the counters leaves filtered out. A
  `sample_interval` on a TARGET_DEFINED subscription is refused with
  InvalidArgument (gNMI 3.5.1.5.2: it is the target's to choose). The
  convention is a name, not a schema extension; a module that names a
  counters block anything else gets ON_CHANGE for it, which is correct
  and only costlier.
- **Timestamps.** A Notification carries the time of the read, except
  the Updates under a `counters` container that holds a `collected-at`
  leaf: those go in a Notification of their own per container whose
  timestamp is that leaf's value (OS-10), so the four leaves and the
  collection time of one report share one Notification (OS-16) and a
  sample over many sessions is one Notification per session's report
  (`notify.go`, "The subscribers tree" below).
- **POLL** stays Unimplemented (CFG-31).

## The `state.changed` event

`bus.TopicStateChanged` ("osvbng:events:state:changed") carries
`events.StateChanged{path}`, the changed prefix in the tree's string
form (`/user-planes/user-plane[name=up-1]`), Key the owning component.
The owner publishes it once, after its memory is updated, for the
narrowest prefix that covers the change: an entry for a session or a
UP, a group, a component. Publishers in #227:

- The config component, from the driver's status hook: after every
  run, `/system/components/component[name=<c>]` and `/system/state`
  (converged may have moved); when the applied generation advanced,
  every root the component's modules touch (its re-exports changed).
- `cp.Server`, for `/user-planes/user-plane[name=<up>]`: when a
  StatusReport is stored, when an association begins (after the Hello
  is accepted) and ends, and after every audit.

- The pipeline (#228), for `/subscriber-management/subscribers/
  subscriber[id=<id>]`: when an admission record is first written and
  when it is withdrawn, when a session is committed and when a family
  joins it, after every SessionStatsReport it keeps (the counters
  moved), when the routine ends the session, and when an accounting
  acknowledgement rewrites or deletes the context. The forwarding
  member moves on a commit, which rebuilds every stream's view, so the
  switchover needs no event of its own.

- The access component (#229), for `/access/resilience-groups/
  resilience-group[name=<g>]`: its StatusReport consumer (the bus
  handler that also runs the Promoter) compares every member's
  SrgStatus with the last one it saw for that UP and publishes once
  per group whose operational state, condition or detail moved, and
  once per group a UP held state for when the UP's association ends
  (cp.Server publishes TopicUpStatus with a nil report then, so the
  consumer forgets the UP). The requested states follow the commit
  that changed them (the view is rebuilt) and the access component's
  roots when its applied generation moves.
- The radius provider (#229), for the server's entry: when a server
  is marked dead or alive (`dead-since` moved). A counter never
  publishes: the counters are sampled (TARGET_DEFINED) or read, and
  an event per request would be the write storm the ADR rejected.

Each publishes from its own memory and never from the frontend
re-reading another component's topics (rule 6).

## `system/components` and `system/state/converged`

`osvbng-system` gains, beside the `state` container's re-exports, a
`converged` leaf in `system/state` and a `config false` `components`
container holding `component[name]/state` with `applied-generation`,
`desired-generation` (`vt:generation`), `last-diff-size` (uint32),
`last-error` (string, absent when empty), `last-run-at`
(`vt:timestamp`, absent until the first run), `runs` and `failures`
(uint64): `Driver.Status` as it is (CFG-46), read, not recomputed
(ADR 0044 point 6, OS-24). The system component's provider at
`/system` renders them from the view's `Components()` and
`Converged()`, every driver at the running generation with an empty
diff; the config component stays generic and knows no module. The
components list is one place to read convergence; a per-module
applied-generation leaf was rejected in the ADR because convergence
would need a walk of every root.

## The user-plane state and the port's link

`osvbng-user-planes` gains in `user-plane[name]/state`: `associated`
(boolean), `association-epoch` (uint64, the CP's epoch of this
association, ADR 0010), `dataplane` (string, the Hello's dataplane
name), a `capabilities` container with the Hello's capabilities the
CP's gates read (`contract-version`, `agent-version`, the leaf-lists
`access-technology`, `transport` and `routing-protocol` as the
contract's enum names without their prefix, the booleans `ipv6`,
`nd-offload`, `lcp-echo-offload`, `server-cpri`, `srg-virtual-mac`,
and `max-sessions`; the plugin versions, the hardware inventory and
the NAT modes stay on the wire until a CP decision reads them),
`applied-generation`,
`dataplane-epoch`, `mirror-generation` (ADR 0022 point 4: per-UP
drift against `system/components`), `last-audit-clean` (boolean),
`last-audit-at` (`vt:timestamp`), `pending-dataplane-restart`
(boolean, UPS-17). `ports/port[name]/state` gains `link-up` (boolean)
and `speed-mbps` (uint32) from the StatusReport's PortStatus (TR-459
R-35).

The source is `cp.Server`, which already holds the last StatusReport,
the Hello's capabilities and the audit outcome per association
(server.go), behind a `userplanes.Source` interface it implements.
The provider at `/user-planes` iterates the entries the re-export pass
created and, for each:

- A UP that is not associated has no `state` (OS-19, rfc8342 5.3.2:
  configuration for a missing resource does not appear in operational;
  ADR 0044 point 2 and issue #227's done-when say so in words). The
  provider deletes the re-exported container and the ports' state
  containers. `associated` is therefore true whenever a UP's state
  exists; the leaf is kept so a reader waits on a value, not on an
  absence.
- An associated UP carries the association and Hello leaves at once
  and the report leaves once a StatusReport has arrived; before the
  first report they are not in use and absent. The audit leaves are
  absent until the first audit of the association. The agent reports
  after every live Apply batch (whose generation is the applied one,
  refused entities or not) and after a retry converges (the mirror's
  generation applied when nothing is left pending), beside
  association, epoch change and adoption (UPS-15), so the drift
  leaves follow placement. The mirror's generation is the one it has
  been brought to: the highest an entity was written at, or the
  applied generation when that is later (osvbng #965). A deletion
  writes no record to take a generation from, and a batch is applied
  only once it was mirrored, so the applied generation carries its
  deletions. Counted from the puts alone it stayed below the applied
  generation for good once subscribers had left, on a user plane that
  was converged, and a retry that converged then set the applied
  generation back to it. The two are equal on a converged user plane
  and the mirror is ahead only while a batch is mirrored and not yet
  applied; what is refused is `refused-entities`, not a gap between
  them.
  `desired-generation` (#229; Brandon, 2026-10-25) is the shard's SCi
  generation, the newest Apply the server journaled for any UP of the
  shard: what every associated UP is being driven towards, read beside
  `applied-generation` and `mirror-generation` to see how far behind
  this UP is. It is the same number on every UP of the shard, on
  purpose: a placement is one generation, whoever it reached.
- `pending-dataplane-restart` is true while a staged change awaits
  its acknowledgement (UPS-17), the restart itself (ADR 0022 point
  3). Since ADR 0048 point 7 the UP says so: its StatusReport carries
  `dataplane_restart_pending`, true while the launch settings it holds
  differ from those its running dataplane launched with, and the leaf
  reads that bit. The first design compared the staged commit's time
  with when the CP first saw the UP's dataplane epoch; it read false
  on every first deploy (the dataplane began before the UP held the
  settings) and true forever on a UP that refused them, and it went
  with the CP's epoch-start record (design/intended-state-and-
  recovery.md "Launch settings").
- A port the UP did not report (a configured port the UP does not
  hold) keeps its re-exports and has no link leaves.

## The subscribers tree (#228)

`subscriber-management/subscribers/subscriber[id]/state` is the
journal's records read back (design/subscriber-management.md "The
subscribers tree"; ADR 0044 points 1, 3 and 4). Five providers share
the prefix `/subscriber-management/subscribers`, the core's first and
the blocks after it, because a block fills an entry the core created
and an entry the core does not know has no state.

**The core's read side.** The pipeline holds its sessions, its
admissions in flight and its endings whose Stop is pending, all
mutated under one mutex the punt path also takes. `Pipeline.Record(id)`
and `Pipeline.EachRecord(fn)` are the read API the block providers
use: a `Record` is the session id, the subscriber key and the session
context (nil for an admission that has no context yet), handed to the
caller under the mutex for one call and never retained, so a provider
reads a handful of fields and merges its block while a punt waits a
few microseconds at most, and no context is cloned (a clone of 48k
records per provider per read is what the benchmark ruled out). The
block providers are built after the config component because they
need its datastore, so the config component takes them through
`Component.AddProviders`, checked as `Registration.State` is, before
it starts; main adds them in the order above.

**The core's entry.** The pipeline's provider renders one entry per
session it holds, from the record and what it derives (RS-7):

- `status`: ADMITTING for a key with an admission record and no
  context (the entry carries `id`, `status` and `circuit` alone, the
  rest is not known yet); ESTABLISHED for a session on the index;
  TERMINATING for a STOP_PENDING context whose session the routine
  has ended (ADR 0033 point 5): the entry lives until the Stop's
  acknowledgement deletes the record, its `accounting/state/
  terminate-cause` says why, and its counters are the Stop's. A
  subscriber back under the same key meanwhile is one ESTABLISHED
  entry, the live session ahead of the ending.
- `access-protocol`, `circuit`, `mac-address`, `username`,
  `subscriber-profile`, `aaa-policy`, `service-profile`,
  `ipv4-address` and `established-at` from the context as Commit
  captured them.
- `resilience-group` and `forwarding-member` from the circuit's
  placement in the running configuration (the profiles view the core
  already renders per generation): the group whose members' logical
  ports carry the circuit's port and its configured active member, or
  the one holder of an ungrouped circuit's port with no group. Both
  are derived at read time, never written to the record (the context's
  `resilience_group` field stays empty; DH4-28). Every member of a
  group holds every session and the tree is the CP's, so a Backup
  member's sessions read exactly as the Active's with the same
  `forwarding-member` (OS-28, OS-40); a switchover changes that one
  leaf per session, emitted by the commit path.
- `counters`: the forwarding member's last SessionStatsReport folded
  as accounting folds it (ADR 0044 point 4, OS-6, OS-7, OS-9): the
  context's folded baseline plus the contributing member's last report
  less its base, never below the floor, the same `total` the interim
  and the Stop carry, both families summed as RAD-47 sums them
  (`in-` is what the subscriber sent, rx on the UP; `out-` what
  reached it). `collected-at` is the UP's clock on that report
  (`up_local_time_ns`, R-115), kept per member beside the counters
  (`acctClocks.collectedAt`). Between a switchover and its fold the
  contributor is still the old member and the block reads its last
  push with its time, exactly what an interim would send then; the
  fold moves it. A session no member has reported yet has no
  `counters` container (rfc8342 5.3: nothing is in use). A TERMINATING
  entry's counters are the ending's clocks, the Stop's total.

**`stats-interval`.** The service profile gains `stats-interval`
(uint32 seconds, range 10 to max, default 60): the operational push
cadence, folded into the entity's `stats_interval_seconds` with the
interim interval and the idle timeout as the smallest of the three
(ADR 0033 point 6 amended by ADR 0044 point 4), read from the running
profile at install as the clamp is. With the default a session with no
accounting and no idle timeout still reports every minute and the
`ServiceBundle` is never nil; the floor keeps a profile from asking
the UP for sub-10-second pushes of 48k sessions. The lab's suites set
10 where a case waits for two reports.

**The blocks.** Each from its own component, each iterating the core's
records narrowed to the entry a request names:

- `ipv4-lease` and `ipv6-lease` (ipam, OS-29): the binding the
  allocator holds for the record's subscriber key, rendered from
  `Allocator.Lookup`: address, pool (empty for a static address on its
  own mask), status OFFERED or BOUND, the absolute expiry, T1 and T2;
  the `ia-na` and `ia-pd` arms with the IAID, the DUID as hex,
  OFFERED, BOUND or RETIRED, preferred-until, expires-at, T1 and T2.
  An arm the key does not hold is absent; an ADMITTING entry whose
  offer is reserved shows it OFFERED. The next hop rfc8987 4.4 asks
  for is the `dhcpv6/state/link-local` leaf beside it.
- `dhcpv4` and `dhcpv6` (ipoe): the evidence arms of the context,
  each absent when the family was not admitted.
- `pppoe` (pppoe): the evidence arm, every leaf of
  `pppoe-session-state`, absent for a session of another protocol.
- `accounting` (radius): `session-id` (the Acct-Session-Id), `state`
  (NONE for UNSPECIFIED), `username` (the Accept's, else the policy's,
  the rule the Accounting-Request applies), `interim-interval`, and
  `terminate-cause` once STOP_PENDING, the journal enum's name without
  its prefix. On every entry with a context, NONE included.

Nothing in any block is a node-local identity (OS-23): the entry is
the session id, the circuit and the ports are role names, the UPs are
logical names, and the dataplane's handles never reach the records.

**The Notification timestamp.** The gNMI frontend groups the Updates
it is about to send by the `counters` container above them when that
container holds a `collected-at` leaf: each group is one Notification
whose timestamp is that leaf, the rest one Notification at the time of
the read (`notify.go`, used by Subscribe's initial updates, changes,
samples and heartbeats, and by Get for a path at or under such a
container). gNMI 3.5.2.3: the timestamp is when the value was
collected, not sent.

**The lab.** `tests/gnmi.robot` gains the subscriber keywords: the
entries of a Get over the list, one entry's leaf, a wait on a leaf,
the counters block, and a watch (`gnmi-watch.sh` runs gnmic subscribe
ON_CHANGE in the background, `gnmi-updates.py` lists the leaf updates
it wrote). The show-path checklist's model cases: tests/01 "The
Sessions Are Listed Over gNMI" (every blaster session ESTABLISHED
with its address, its arms and up-lab-1 forwarding); tests/04 and
tests/11 "The Session's Counters Increase In The State Tree" (two
reads an interval apart, in-packets and collected-at both move);
tests/03 and tests/10 "Every Session's Forwarding Member Moves With
The Switchover" and "... Moves Back" (a watch opened before the move
holds one forwarding-member update per session naming the new
active, and a Get agrees). The dataplane reads those cases replaced
stay where the checklist says they stay.

**The benchmark.** `BenchmarkSubscribersProvider` renders the list
from a synthetic 50k-session pipeline through the real assembly; the
cost it measures is the Get of the whole tree the ADR accepts as one
large response, and the per-entry cost of a narrowed read.

## The access and radius state, the drops lists and the UP shows (#229)

ADR 0044 points 5, 6 and 7; OS-27, OS-38, OS-39. What the four
`Counters()` maps held, the members' reported group state and the
dataplane's own counters, each where the ADR puts it.

### The members' state (OS-27)

`osvbng-access` gains the grouping `member-state`, used by
`resilience-group[name]/members/member[user-plane]/state` beside the
re-exported `member-config`:

- `requested-state` (ACTIVE, BACKUP, TRACK_LOGICAL_PORT): what the CP
  placed for this member, read from the Srg entity the server holds
  for the UP (`Placer.PlacedEntity`, one map lookup), never derived
  from the configuration: during a CP-managed switchover (4.5.47.2)
  both members are requested ACTIVE for a moment and the leaf says so.
  Absent while the group is not placed on the member (the UP is not
  associated or the reconcile has not run).
- `operational-state` (ACTIVE, BACKUP), `condition` (UP, NOT_READY,
  ERROR, DOWN) and `detail` (the member's reason, a 6.9.22 prefix
  condition among them): the member's last SrgStatus for the group as
  cp.Server keeps it (`Statuses.UpStatus`), the same report the
  Promoter and the switchover read. Absent before the first report
  and when the UP is not associated: nothing is in use.

The group's requested active member is the re-exported `state/active-
member` the group already has, which the Promoter's commit moves too
(ADR 0038 point 9); "requested versus operational per member" of
design/access-handover-and-srg.md is the member's two leaves side by
side. The provider is registered at `/access` and iterates the group
and member entries the re-export pass created.

`state.changed` per group comes from the access component's own
StatusReport consumer (promote.go: the one bus handler on
TopicUpStatus, which runs the Promoter after it), keeping per UP the
SrgStatus it last saw per group and publishing the group's entry when
any of the three leaves moved; a UP whose association ended is
forgotten and its groups published once, from the nil report
cp.Server publishes on TopicUpStatus at that moment (bus/topics.go
says so). Across a switchover an ON_CHANGE watch on the group sees
each member's `operational-state` move as the members report it, in
the 4.5.47.2 order, which tests/03 and tests/10 assert.

### The RADIUS state (OS-38)

The server's `state` was declared at step 4 and its counters lived in
the provider's map keyed "group/address/name". The provider at
`/subscriber-management/aaa` now renders, per server entry the
re-export created: `dead-since` (absent while live), and under
`counters` every leaf the schema declares, the map's keys being the
leaf names already (`access-requests`, `accounting-responses`,
`invalid-authenticator`, ...), plus three the transport counted and
the schema lacked, added now: `socket-errors` (a send the kernel
refused, or a socket that could not be opened), `unmatched-replies` (a
reply whose Identifier nobody waits for, rfc2865 sec 3's silent
discard) and `status-server-probes` (rfc5997 probes sent). The
`unknown-attributes` leaf moves from the provider's own map to the
server that sent the Accept. The group's `counters/refused` (every
server dead) and `counters/queue-overflow` (the identifier space is
per server, so the group's leaf is the sum over its servers; each
server's own count is under its entry) and the policy's `radius/state/
counters/refused` render from the same map. A server never sent to
has an empty `counters` container: a leaf is absent until it counted
(the same for the frontends' containers below; the relay's per-server
counters are the exception, a fixed struct rendered whole, zeros
included). The five Accept anomalies the
provider counted for itself (a Framed-Route it could not parse, a
Framed-IP-Netmask without an address, a Filter-Id shadowed by
Veesix-Service-Profile, a truncated DSL Forum attribute, an
Acct-Interim-Interval floored at 60) are attributes dropped on the
floor and become `aaa/radius/drops/drop[reason]/state/count`.
`Counters()` is gone; the tests read the provider's state through the
assembly.

### The pools (OS-38)

`ipv4-pool`, `ipv6-pool` and `pd-pool` declared `allocated` and `free`
at step 3. The ipam provider, one per pool kind at `/subscriber-
management/<kind>s`, counts per pool from the allocator's in-use index
(every address or prefix a lease holds, offered or bound, including
RETIRED arms the client still holds) and, for `free`, the range or
prefix size less the allocated and the addresses a DECLINE withholds
(rfc2131 4.3.3), saturating at zero: a free count is what a new lease
can take now. An IPv6 pool's size is capped at 2^32 in the leaf, which
is the uint32 the schema chose at step 3 for a figure no deployment
reaches. Static addresses that borrow a pool's defaults are not in the
pool's range and count nowhere.

### The ipoe profile's servers, the frontends' counters, the drops lists (OS-38)

**The servers list.** `ipv4/config/server` and `ipv6/config/server`
were leaf-lists; each becomes a `servers/server[address]` list beside
the family's `config` and `state` (ADR 0044 consequences: "the ipoe
profile gains a server list where it had a leaf-list"), `ordered-by
user`, `address` the key with the family's address type, `config`
holding the address alone, `state` re-exporting it and adding the
relay's per-server counters of design/dhcpv4-relay-and-proxy.md
"Counters" (DH4-64): `counters/forwarded` (requests sent to this
server), `counters/replies` (replies from it matched to a
transaction), `counters/timeouts` (transactions this server never
answered within transaction-timeout, counted when the key's next
transaction begins and finds the earlier one aged out with this server
unanswered, the point where the store learns it; a server that is
silent while another answers is counted on the client's next exchange,
not at the reply) and `last-reply-at` (absent until the first reply). The `dhcpv4-mode` and `dhcpv6-mode` verifiers move
their check to the list (required under RELAY and PROXY, refused under
SERVER). The lab configs of suites 14 and 16 and the unit fixtures take
the new shape; osvbng-ipoe is 0.9.0.

**The counters containers.** The ADR's "a frontend's refusals under
its `state/counters`" is realised as `<module root>/statistics/state/
counters` (`/subscriber-management/ipoe/statistics`, `/subscriber-
management/pppoe/statistics`, `/subscriber-management/statistics` for
the core): YM-11 pairs every `state` container with a `config` one and
the frontends' containers have no configuration of their own, so the
leaves sit in a `config false` container of their own whose `state`
needs no sibling. The container is named `counters`, so TARGET_DEFINED
samples it. The closed set per module is the module's schema, each
leaf described with the meaning the code comment held; the code counts
by the leaf's name (`f.count("dhcpv4-offers")`), so there is no
translation table and a counted name the schema does not know is
refused by the view and logged (OS-20), which the unit tests catch:

- ipoe: `dhcpv4-offers`, `dhcpv4-acks`, `dhcpv4-naks`,
  `dhcpv4-relayed-offers`, `dhcpv4-relayed-acks`, `dhcpv4-relayed-naks`,
  `dhcpv4-releases`, `dhcpv4-declines`, `dhcpv4-proxy-answered-locally`,
  `dhcpv4-option-82-inserted`, `dhcpv4-forward-failures`,
  `dhcpv6-advertises`, `dhcpv6-replies`, `dhcpv6-relayed-advertises`,
  `dhcpv6-relayed-replies`, `dhcpv6-releases`, `dhcpv6-declines`,
  `dhcpv6-proxy-answered-locally`, `dhcpv6-proxy-retired`,
  `dhcpv6-relay-options-inserted`, `dhcpv6-forward-failures`,
  `install-failures`, `inject-failures`, `grant-failures`,
  `bind-failures`, `sessions-ended`, `ipv4-families-ended`,
  `ipv6-families-ended`, `request-truncated` (ADR 0128).
- pppoe: `pado-sent`, `pads-sent`, `pads-repeated`,
  `pads-service-name-errors`, `padt-received`, `padt-sent`,
  `padt-answered-goodbye`, `sessions-installed`, `sessions-rebuilt`,
  `client-restarts`, `protocol-rejects`, `terminate-requests-received`,
  `ipcp-rejected-by-peer`, `ipv6cp-rejected-by-peer`, `ipv6cp-opened`,
  `dhcpv6-advertises`, `dhcpv6-replies`, `ncp-finished`,
  `goodbye-terminate-requests`, `goodbye-padts`,
  `goodbye-padts-after-ack`, `goodbye-none`, `install-failures`,
  `inject-failures`, `dhcpv6-releases`, `dhcpv6-declines`,
  `request-truncated` (ADR 0128; the six the
  first list lacked were counted by the frontend already and surfaced
  by the source-scanning test).
- the core: `keepalive-timeouts`, `stops-from-final-report`,
  `stops-from-baseline-no-report`, `stops-from-baseline-bound-passed`,
  `stops-waiting-final-report`, `stats-query-failures`,
  `stats-queries-for-missing-push`, `baseline-folds`,
  `baseline-folds-without-answer`, `counter-resets-folded`,
  `stats-from-backup-kept`, `idle-verdicts-withheld`.

**The drops lists.** Every open-ended discard reason (a refusal by
reason, a dropped frame by reason, a parse failure, an ignored event)
is `<module root>/drops/drop[reason]/state/count`, the reason the short
string the code already used (`f.drop("malformed padi")`), with the
one rule that a reason never embeds a name (the profile, the circuit,
the server): "refused: ipoe profile X serves no ipv4" became "refused:
profile serves no ipv4" and the name stays in the log line, so the
list's cardinality is the code's, not the deployment's. A drop
publishes no `state.changed`: the list is read by Get or sampled, and
a TARGET_DEFINED watch treats `count` as event driven and sees it on
its heartbeat, which the schema's description says. The four modules
with a list are the core, ipoe, pppoe and radius.

### The UP shows (OS-39, ADR 0044 point 5)

The dataplane's own counters are shows on the `osvbng-show` origin, keyed
by user-plane as the routing shows are, the driver's dump passed
through as JSON and never a control input (ADR 0038 point 8). The SCi
gains four kinds on `RoutingShowQuery.Kind` (KIND_SRG,
KIND_PPPOE_SESSIONS, KIND_PPPOE_INTERFACES, KIND_ERRORS): the message
keeps its name because a rename is a breaking change the v0 contract
does not take, and the comment says it carries every show. The agent
answers a routing kind through the routing stack as before and a
dataplane kind through `Dataplane.Show(ctx, kind)`, a new method of
the agent's dataplane interface the mock answers with fixed JSON and
the VPP driver with:

- `srg`: `bng_srg_dump`, one object per group: `name`, `virtual_mac`,
  `active`, `interfaces`, `gateways` and the plugin's counters
  (`arp_replied`, `arp_dropped_backup`, `na_replied`,
  `na_dropped_backup`, `announced`, `na_sent`, `announce_skipped`,
  `mac_adds`, `mac_removes`), the columns `show bng srg` prints.
- `pppoe-sessions`: `bng_pppoe_session_dump`, one object per session:
  the wire identity (`session_id`, `client_mac`, `local_mac`, the
  tags), the addresses and prefixes, `mtu`, `mss4`, `mss6`, the echo
  offload (`enabled`, `interval`, `max_missed`, `missed`, `timed_out`,
  `sent`, `timeouts_reported`, `tx_magic`, `rx_magic`) and the
  counters per family. The plugin's `encap_sw_if_index` is resolved to
  the circuit id and the port's role name at the driver's edge (rule
  5) and the index never leaves; `session_index` never leaves either.
  The plugin gains `echo_sent` and `echo_timeouts_reported` in
  `bng_pppoe_session_details` (osvbng-vpp, api 1.3), the two figures
  `show bng_pppoe sessions` prints that the dump lacked.
- `pppoe-groups` (`pppoe-interfaces` until contract v0.14, when the
  gate moved from the port to the session's group, ADR 0065 point 4):
  `bng_pppoe_group_dump` (osvbng-vpp api 2.0: one details per group the
  plugin has been told of), one object: `backup`, the groups held
  backup by resilience group id (sorted, `[]` for none), and `groups`,
  every group with its name, gate and session count. Group names are
  the CP's own, so nothing is resolved (rule 5).
- `errors`: the dataplane's node error counters from VPP's stats
  segment (`/err/<node>/<reason>`, summed across workers, zero rows
  omitted as `show errors` omits them), one object per row: `node`,
  `reason`, `count`. The stats segment and not `cli_inband`, because
  the CLI truncates the reason column (the lab's gotcha) and a parsed
  table is v0's way of reading VPP. Two things the segment taught the
  first lab run: VPP 26.06 publishes each `/err/` name as a symlink
  into the node's counter vector, which govpp resolves to one simple
  counter per worker (not an error stat), and the `reason` is what the
  segment names the counter: for a node whose error table carries a
  name beside the description (`vlib_error_desc_t`, every bng plugin
  node but bng_srg's ND node) it is the short name (`no_session`,
  `ip6_spoofed`, `mss_clamped`, `echo_replied`), for a legacy table
  the description text (`l3 mac mismatch`, `RA or redirect from the
  subscriber side, dropped`). The names are the stable identifiers;
  the descriptions stay in the plugins' docs and the CLI. The driver
  renders `statseg { socket-name <run-dir>/stats.sock }` into
  startup.conf and takes a `stats` setting for an adopted VPP (default
  /run/vpp/stats.sock), connecting per show and closing after it.
- `punt` (vbng #301, ADR 0010 amendment point 12): the UP's punt leg
  between the rings and the CPRi stream, the driver's own counters
  with no plugin call: `punted`, `queue_drops` (the oldest shed from a
  full queue), `queue_depth`, `queue_capacity`, `queue_high_water`
  (what `punt-queue` is sized from), `translate_failed`,
  `backup_drops`, `injected`, `inject_drops`, `inject_held` (frames
  held for an L2TP tunnel or session not applied yet, ADR 0087's
  amendment of 2026-12-14), `events_forwarded`,
  `events_unknown`. bng_punt's rows in `errors` say what reached the
  ring; this says what left it. tests/19 asserts `queue_drops` is 0.

A UP that is not associated, an unknown kind, a dataplane without the
plugin and a full queue are errors by name (Unavailable on the Get), as
for the routing shows. The lab reads the srg show in tests/03 where
`SRG State In VPP Should Be` read vppctl and the timing is not
sub-second (`SRG Show State Should Be`; the activation timing cases
keep the CLI, a gnmic run is seconds), the errors show behind `VPP
Node Error Count` everywhere (the suites name the counters as the
segment does), and the two PPPoE shows once in tests/10.

### The lab (#229)

tests/osvbng.robot's `SRG State`, `SRG Condition` and `Port Link` read
the tree through tests/gnmi.robot instead of the CP's "up status" log
line: every suite that waited on a member's state now waits on the
model. tests/gnmi.robot gains `Member State`, `Member Leaf`, `Wait For
Member State`, `Group Active Member`, `Show` (one Get on the show
origin, the value decoded), `Show Rows Matching`, `Pool State`, `Pool
Should Hold`, `Server State`, `Relay Server State`, `Counters Of`,
`Counter Of`, `Drop Count` and `Watch First Update Of` (the position
of a leaf's update in a watch, what orders two members' moves);
lib/gnmi-updates.py prints the update's own keyed Path
(`member[user-plane=up-lab-2]/state/operational-state`) so a watch
over a list tells its entries apart. The cases: tests/03 and tests/10
"The Members' Operational State Moves With The Switchover" and "...
Moves Back" (a watch on the groups opened before the move carries each
member's `operational-state` update and a Get agrees, up2 ACTIVE
before up1 BACKUP each way); tests/03 "The srg And errors Shows Answer
On osvbng-show" and tests/10 "The PPPoE Shows Answer On osvbng-show";
tests/04 "The Pool's Allocated And Free Follow The Leases" (the three
pools read 1 allocated after the dual-stack admission, the release
case reads them whole again); tests/11 "The Frontend's Counters And
The Server's Count The Admission" (`dhcpv4-offers`, `dhcpv4-acks`, the
server's `access-requests` and `access-accepts`, the policy's `refused`
from the DEV-2 case, the ipoe drops list's "refused: authenticate");
tests/13 "The Dead Server Shows dead-since And Its Counters"
(FreeRADIUS paused and dead-time 5 in the suite's config, a new
subscriber's admission runs the schedule, the server's `dead-since`
set and `timeout-access-requests` moved, the group's `refused` moved;
FreeRADIUS back and the dead-time over, the next subscriber is
accepted and `dead-since` is gone); tests/14 "The Relay's Per-Server
Counters Count The Forward And The Reply" (both Kea servers show
`forwarded` equal and `replies` above zero with `last-reply-at` in both
families, nothing timed out; placed before the suite's CP restarts,
which start the counters over).

## The operator's actions (#230)

ADR 0044 point 8; research/operational-state.md options 5 and 6. No
operator action existed: a session could not be ended by hand, a
pending Start or Stop sat in the RADIUS provider's queue until a
server answered, the relay's bindings on a circuit had no clear
(rfc8987 4.4 O-2), and the SrgAnnounce Action the SCi carries was never
sent. v0's clear scanned every session and reported intent (osvbng
`oper/subscriber/clear.go:50-77`); here every action reports its
outcome from the records (OS-32).

### The four actions in the schema (OS-31)

Each is an rfc7950 7.15 `action` on the node it acts on, with `input`
and `output`, so the schema is the one description, Capabilities
advertises the module that carries it, the CLI (#232) derives the verb
from it and NETCONF at M2 invokes it natively. rfc7950 7.15 allows an
action under a config false node and under a keyed list; rfc8342 6.2
says it is invoked in the context of the operational state datastore
and the node MUST exist there.

| Action | Input | Output | Does |
| --- | --- | --- | --- |
| `subscriber-management/subscribers/subscriber[id]/clear` (osvbng-subscriber-management 0.6.0) | `message` (string, recorded in the audit line) | `outcome`: TERMINATING or DELETED | The one terminate routine with cause Admin Reset (rfc2866 5.10 value 6, journal `TERMINATE_CAUSE_ADMIN_RESET`): the admission withdrawn, the lease released, the entity deleted on every member, the frontend's goodbye (a PADT for PPPoE), the Stop with Admin-Reset. The answer is what the records say after the routine: TERMINATING for an accounted session whose Stop is pending (the entry lives until the acknowledgement deletes it), DELETED for a session with no accounting or an ADMITTING attempt. An entry that is already TERMINATING answers TERMINATING with nothing to end. |
| `access/circuits/circuit[id]/clear-sessions` (osvbng-access 0.5.0) | `message` | `sessions-ended` (uint32), `bindings-released` (uint32) | Every session and every admission in flight on the circuit through the routine with Admin Reset, in key order, each under its key's lock; then every frontend that holds relay or proxy bindings for a circuit releases those it holds with no session (rfc8987 O-2 "all bindings on a port"): the ipoe frontend ends the DHCPv4 and DHCPv6 transaction records of the circuit in the shard's Redis (the offer an attempt reserved went with the admission). A circuit with nothing on it answers zeros, not an error. A commit that removes the circuit runs the same routine for it (ADR 0110, `Pipeline.OnCommitted`, TestACommitThatRemovesACircuitEndsItsSessions). |
| `subscriber-management/subscribers/subscriber[id]/state/accounting/clear` (osvbng-radius 0.3.0) | `message` | `dropped`: START or STOP | Gives up a pending Start or Stop (ADR 0033 points 4 and 5): the provider drops every queued record of the Acct-Session-Id (a send in flight finishes and its acknowledgement is stale, counted as such); a STOP_PENDING context is deleted from the journal and the TERMINATING entry goes (the Stop's acknowledgement would have done the same); a START_PENDING session stays up with its accounting state NONE from then on, unaccounted (the server never heard of it, so it will not hear of its end either; an operator who wants the server told clears the session). A session that is STARTED, or NONE, has nothing pending and the action fails with FailedPrecondition. Logged as "accounting given up". |
| `access/resilience-groups/resilience-group[name]/announce` (osvbng-access 0.5.0) | `message` | `announced-to` (leaf-list of user-plane names) | The SrgAnnounce Action (srg.proto) to every member whose last StatusReport holds the group ACTIVE: the member re-announces every gateway it holds for the group per encapsulation, the same frames and pacing as its activation announce (ADR 0037). A group no member holds active fails with FailedPrecondition. The `addresses` field of SrgAnnounce stays empty: every gateway of the group. |
| `user-planes/user-plane[name]/restart-dataplane` (osvbng-user-planes 0.5.0, ADR 0049, vbng #324) | `message`, `acknowledge-disruption` (boolean) | `dataplane-epoch` (uint64), `pending-dataplane-restart` (boolean) | Restarts the UP's dataplane so a staged launch setting takes (ADR 0048 point 8). Unavailable for a UP not associated; FailedPrecondition for one whose Hello lacks `dataplane_restart` (DPR-3), and for one that forwards without the acknowledgement: a group its last StatusReport holds ACTIVE or an ungrouped circuit placed on it, named in the refusal (DPR-2). Sends the `DataplaneRestart` Action; the agent calls `Dataplane.RestartDataplane`, the VPP driver SIGTERMs the pid its attached VPP gives in `control_ping_reply` (SIGKILL after 10 s) and ends the attachment, the next Run launches with the held settings (DPR-5). Answers when a StatusReport carries a newer dataplane epoch than the one before the send, with that report's pending bit (DPR-6); none within the action timeout is DeadlineExceeded. The answer comes in about 4 s on the lab, before linux-cp has mirrored the routing stack's routes back into the new VPP; a check of forwarding waits for the routes as after a kill (tests/02). |

The accounting action sits at `state/accounting/clear` because the
radius module's `accounting` container is an augment of the entry's
`state` container; the ADR's `accounting/clear` is that node. Not an
action: a switchover (the `active-member` leaf, a commit), a lease
clear apart from its session (an IPoE lease is the session), a PPPoE
re-announce (ADR 0035 point 3).

### The loader and the handler contract

`config.Load` keeps action nodes instead of dropping them with rpc and
notification: an `action` is a goyang entry with an RPC block whose
parent is a data node (an `rpc` is a module's direct child and stays
refused, YM-14's family). Actions are held beside the data tree
(`Schema.Actions()`, `Schema.Action(path)`), never in the child map, so
no data path, Get, Set or state assembly ever sees them; the
conventions check them as data nodes (described, lowercase, input and
output of described leaves and leaf-lists, enums UPPER_CASE). The
schema path of an action is the node's path with the action's name as
its last element.

```go
// ActionHandler runs one action of the schema (ADR 0044 point 8).
type ActionHandler interface {
    // Action is the schema path of the action, keys omitted
    // (/access/circuits/circuit/clear-sessions).
    Action() Path
    // Invoke runs the action on the node the call's path names. The
    // caller resolved the path, checked the node exists in the
    // operational state (rfc8342 6.2) and decoded the input against
    // the action's input leaves; the output is encoded against its
    // output leaves.
    Invoke(ctx context.Context, call ActionCall) (map[string]any, error)
}

// ActionCall is one invocation: the keyed path of the action, the
// input as plain JSON-shaped values, the principal (for the log line
// a handler writes of its own).
type ActionCall struct {
    Path      Path
    Input     map[string]any
    Principal string
}
```

Handlers register as providers do: `Registration.Actions` for a
component whose handler exists at registration, `Component.AddActions`
for one built after the config component (the pipeline's two, the
radius module's one, the access module's one, all built over the
pipeline or the association server in main). The config component
refuses a handler whose path names no action in the schema, and an
action with no handler is refused at invocation with Unimplemented, so
a module cannot advertise an action it does not serve. The handlers
live with their domain (rule 6): `pipeline.ClearAction` and
`pipeline.ClearCircuitAction` (the core owns the records and the
routine; the circuit's action is the access module's node and the
core's behaviour, as ADR 0044 point 8 places it), `radius.ClearAccountingAction`
(over `Pipeline.ClearAccounting`, which owns the record's transition,
and the provider's `Drop`), `access.AnnounceAction` (over the server's
`Announce`). Frontends that hold bindings for a circuit implement the
optional `pipeline.CircuitClearer` (`ClearCircuit(ctx, acID) (released
int, err)`), which the core calls after the endings; a frontend without
bindings implements nothing (rule 9: the pppoe frontend is untouched).

### The Action RPC on the mi service (OS-33)

`osvbng.mi.v1.ManagementService` is the gRPC service beside gNMI that
ADR 0019 gives the transaction verbs for the CLI and the controller;
its first RPC is `Action(ActionRequest) returns (ActionResponse)`:
`path` is the keyed path of the action in the datastore's string form
(`/access/circuits/circuit[id=ac-1]/clear-sessions`), `input` the
RFC 7951 JSON object of the input leaves (empty for none), `output` the
JSON object of the output leaves. The gnmi package serves it on the
same listener as the gNMI service, under the same credentials and TLS
(auth.go, CFG-6, CFG-7): the token or username of the metadata is the
principal, as for a Set. The steps and their codes:

1. Authenticate (Unauthenticated), the target field has no place here
   (the connection is the instance's).
2. Parse the path (InvalidArgument), resolve its parent as a data
   node and its last element as that node's action (InvalidArgument:
   the schema has no such action).
3. The node MUST exist in the operational state (rfc8342 6.2): the
   frontend assembles the state under the node's path as a Get of type
   ALL would and looks the node up; absent is NotFound. A subscriber
   entry exists when the pipeline holds its record, a circuit or a
   group when running holds it.
4. Decode the input against the action's input leaves (InvalidArgument
   for an unknown leaf or a value the type refuses), invoke the
   handler with the principal, encode the output against the output
   leaves. A handler's error is the status it carries, else Internal;
   FailedPrecondition is the handler's answer for an action that has
   nothing to act on (nothing pending, no active member).
5. The audit line, on every path out: `action` with `principal`,
   `frontend` ("mi"), `target` (the keyed path), `message` (the input's)
   and `outcome` (the output object, or the error). Every operator
   action is logged, the same line for a refusal (the house rule: every
   state-changing action is audit-logged; design/cp-config-and-reconcile.md
   "Datastore and transactions").

The RPC is one per action by design (rfc7950 7.15.2: only one action
per invocation); there is no batch.

### The announce on the UP (rule 10)

The agent consumes `CpMessage.action` for the first time: an
`SrgAnnounce` goes to `Dataplane.AnnounceSrg(ctx, srgID)`; the VPP
driver runs the activation's `announceSrg` for the group (the entries
from its circuits, `bng_srg_announce`, paced by the plugin), refusing a
group it does not hold or holds backup (the plugin refuses too, ADR
0037 point 4); the mock logs it. An action the dataplane refuses is a
log line on the UP, never a NACK on the stream: the Action is consumed
once (sci.proto) and the CP's answer is which members it was sent to.
The association server's `Announce(logicalUP, srgID)` queues the
Action on the stream loop as the StatsQuery and the show queries are
queued; a UP that is not associated is an error the handler reports.

Resilience contract (rule 10): the clear runs the one routine, so a
session ends the same way whichever member forwards it (the entity
deleted on every member, the Stop from the forwarding member's final
report); the circuit's clear and the accounting clear touch records,
not members; the announce goes to the active members only, by their
own reports, and a backup member gets nothing. Nothing here survives
a CP failover because nothing is stored: an action in flight at the
failover is answered Unavailable by the connection's end and the
operator repeats it.

### The lab (#230)

`tests/lib/gnmi-action.sh` invokes the RPC with grpcurl from the pinned
container in the CP's netns, the proto from the repo's `api/proto` as
the descriptor source (no reflection on the listener); `tests/gnmi.robot`
gains `Invoke Action` (the output decoded, a refused action a failure
with the status) and `Invoke Action Should Fail`. The cases:

- tests/06 "The Operator's Clear Ends The Session With A Stop
  Carrying Admin Reset": the subscriber's clear on the entry read from
  the tree answers TERMINATING, the CP logs the PPPoE ending with cause
  6 and the Stop's acknowledgement, the detail file holds
  `Acct-Terminate-Cause = Admin-Reset`, the session is gone from VPP.
- tests/06 "The Cleared Session Is Deleted From The Tree ON_CHANGE": a
  watch on the subscribers list opened before the clear carries the
  entry's `status` update TERMINATING and then the delete at the entry
  (OS-13) once the Stop is acknowledged.
- tests/14 "The Circuit's Clear Releases The Relay Bindings": on the
  proxied scripted circuit, the scripted client's session and a second
  client's DISCOVER left at its OFFER (an ADMITTING entry with the
  offer reserved and a transaction in Redis); the circuit's clear
  answers two sessions ended and at least one binding released, the
  circuit has no entry in the tree, the session count in VPP drops by
  one, and the scripted client re-establishes for the cases after.
- tests/13 "The Accounting Clear Gives Up A Pending Stop": with
  FreeRADIUS's accounting port dropped in its network namespace (a
  paused container queues the retried Stop in its socket and answers
  it on unpause, which would hide the result) the client's ending
  leaves a TERMINATING entry and a Stop retrying; the accounting clear
  answers STOP, the entry is gone, and with the port open again no
  Stop for that Acct-Session-Id reaches the detail file. The dropped
  Stops time the server out, so the case ends by bringing a subscriber
  online, whose answered request marks the server alive for the next
  case.
- tests/03 "The Announce Action Sends The Group's Announcement": with
  the group active on up1, the announce answers `announced-to`
  up-lab-1 alone, up1 logs "srg announced" again with the activation's
  entry count and the bridge capture holds the rfc5227 ARP Announcement
  of the gateway from the virtual MAC, one per encapsulation; up2's
  count is unchanged.

## The metrics component (#231)

ADR 0044 point 9; research/operational-state.md option 7 (a); OS-36.
An operator with Prometheus has nothing to scrape: no endpoint on the
CP or the UP. v0's exporter polled about 40 show handlers every 10 s
whether anyone scraped or not (osvbng bbcf9e00 pkg/telemetry/show.go:
116-119, 131-205) and labelled per-session series by sw_if_index
(pkg/southbound/sessions.go:101-111); v0 ADR 0009 records 117 percent
CPU at 48k subscribers and a 192k-series incident. Decided with
Brandon (2026-10-27, three questions, every recommendation taken): the
session count is a list in the model, the label allowlist extends to
the other list keys whose size is configuration's or code's, and the
listener binds loopback by default.

### The session counts in the model

A scrape that counted the subscribers list would assemble it: the
core's provider alone renders 50k entries in about 660 ms and 1.5 GB
of allocation (`BenchmarkSubscribersProvider`, Ryzen 9 9900X), with
four block providers on top, every scrape interval. That is v0's 10 s
poll moved to the scrape. Instead the count is a node of the model
the core renders in one pass, and gNMI and the scrape read the same
leaf:

```
subscriber-management/statistics/sessions/
  session-count[status access-protocol resilience-group user-plane]/
    state/{status, access-protocol, resilience-group, user-plane, count}
```

One entry per distinct combination the subscribers list holds now,
`count` the number of entries with it: `status` the entry's status,
`access-protocol` the identity's name, `resilience-group` and
`user-plane` the entry's `resilience-group` and `forwarding-member`.
An entry that lacks a leaf counts under the empty string for that key
(an ADMITTING entry knows only its status and circuit; a session on an
ungrouped circuit has no group), so the keys are plain strings and the
counts are exactly a group-by over the list: the sum of every `count`
is the list's length. The core renders it under its mutex in one pass
over the sessions, the endings and the admissions in the precedence
`refs` uses, a map increment per record and no per-entry JSON (the
same order of work as the snapshot `refs` already takes under the
mutex). osvbng-subscriber-management 0.7.0.

### The collector

`internal/cp/metrics` is a component (rule 7) with its own listener:
`Start` binds and serves `GET /metrics` over HTTP, `Stop` shuts the
server down. The handler is client_golang's promhttp over a registry
holding the collector and the Go and process collectors (the CP's own
CPU and memory, the figure v0's incident was found by). The collector
is unchecked (`Describe` sends nothing): the families follow the
tree. `Collect` makes one call to `config.Component.State` with the
prefixes below and turns the tree into samples; there is no goroutine,
no ticker and no cache, so nothing is collected between scrapes and
every value is the providers' answer at the scrape. The subscribers
list is never a prefix, and `/access/resilience-groups` rather than
`/access` keeps the circuits' re-export (one per subscriber on a 1:1
VLAN) out of the scrape.

The families are declared as data, one source per node of the model:

| Source (the node walked) | Labels | Prefix |
| --- | --- | --- |
| `/system` | - | `osvbng_system` |
| `/system/components/component` | component | `osvbng_component` |
| `/user-planes/user-plane` | user_plane | `osvbng_user_plane` |
| `/user-planes/user-plane/ports/port` | user_plane, port | `osvbng_user_plane_port` |
| `/access/resilience-groups/resilience-group/members/member` | resilience_group, user_plane | `osvbng_resilience_group_member` |
| `/subscriber-management/statistics/sessions/session-count` | status, access_protocol, resilience_group, user_plane | `osvbng_subscriber_sessions` |
| `/subscriber-management/statistics`, `/drops/drop` | reason (drops) | `osvbng_subscriber_management`, `..._drops` |
| `/subscriber-management/ipoe/statistics`, `/drops/drop` | reason (drops) | `osvbng_ipoe`, `osvbng_ipoe_drops` |
| `/subscriber-management/ipoe/profiles/profile/ipv4/servers/server` (and ipv6) | ipoe_profile, server | `osvbng_ipoe_ipv4_server`, `osvbng_ipoe_ipv6_server` |
| `/subscriber-management/pppoe/statistics`, `/drops/drop` | reason (drops) | `osvbng_pppoe`, `osvbng_pppoe_drops` |
| `/subscriber-management/aaa/radius/server-groups/server-group` | server_group | `osvbng_radius_server_group` |
| `.../server-group/servers/server` | server_group, server | `osvbng_radius_server` |
| `/subscriber-management/aaa/radius/drops/drop` | reason | `osvbng_radius_drops` |
| `/subscriber-management/aaa/policies/policy/radius` | policy | `osvbng_aaa_policy_radius` |
| `/subscriber-management/ipv4-pools/ipv4-pool` (ipv6, pd) | pool, network_instance | `osvbng_ipv4_pool`, `osvbng_ipv6_pool`, `osvbng_pd_pool` |

Under each source node's `state` container:

- every leaf of a `counters` container is a counter,
  `<prefix>_<leaf>_total` (the names in snake case), so a counter a
  module adds is exported with no metrics code;
- the other leaves are named by the source: the operational ones
  (`converged`, `associated`, `link-up`, `allocated`, `free`, the
  generations, `dead-since`, `last-reply-at`, ...) as gauges, a drop's
  and a component's monotonic leaves (`count`, `runs`, `failures`) as
  counters, and the session `count` as a gauge named the prefix
  itself; a re-exported configuration leaf is not a metric;
- the value follows the leaf's YANG type: an integer as itself, a
  boolean 1 or 0, a `vt:timestamp` (nanoseconds) as
  `<name>_timestamp_seconds`, an enumeration as an OpenMetrics state
  set (one series per value the schema declares, labelled
  `<leaf>=<value>`, 1 for the current one: the members'
  `requested-state`, `operational-state` and `condition`); strings
  are not metrics;
- an absent leaf is an absent series (rfc8342 5.3: nothing is in
  use), never a zero;
- the HELP text is the leaf's YANG description.

### The labels

A label is only ever a key of a list on a source's path, named for
the list (the member's `user-plane` key as `user_plane`, the
server's `address` as `server`); the pool's `network_instance` is the
one label read from a leaf, the pool's reference to its instance, the
only place the model ties a count to an instance. The allowed lists
are user-plane, port, component, resilience-group, member,
session-count, server-group, server, policy, profile (the ipoe
profile), the pools and drop: every one sized by the configuration
or by the code, never by the subscribers. `subscriber`, `circuit`
and the local `user` list are not on any source's path, so a session
id, a MAC, an address or a username cannot become a label by
construction, and a test walks the sources against the allowlist. A
drop's `reason` never embeds a name (#229), so its cardinality is the
code's.

### The listener

`--metrics-listen` on osvbng-cp, default `127.0.0.1:9502` (deny by
default, as gNMI's listener is), empty to disable; plain HTTP with no
authentication, as Prometheus scrapes, serving aggregates only. The
compose rig and the lab keep the default and scrape from inside the
CP's network namespace; the chart passes the pod address when it
exists. main declares the flag and registers the component (rule 6).

### Verification

- Unit (`internal/cp/metrics`): `TestScrapeFamiliesAndLabels` (the
  names, the types and the label names of every family from a
  config component with stub providers), `TestNoSessionLabels` (the
  sources against the allowlist, and a scrape with sessions present
  carries no session id, MAC, address or username anywhere in the
  exposition), `TestScrapeEqualsTheProviders` (every sample equals
  the leaf the same assembly answers for that path, and a provider
  that moved between two scrapes moves the sample), `TestScrapeLint`
  (client_golang's promlint, which is what `promtool check metrics`
  runs), `TestNothingBetweenScrapes` (the providers are called once
  per scrape and never otherwise), and the listener's start, serve
  and stop. `internal/cp/pipeline` `TestSessionCountsGroupTheList`
  (the counts list against a group-by of the subscribers list with a
  session, an admission and an ending).
- Rig: `make rig-check` scrapes once from the CP's network namespace
  with the pinned `prom/prometheus` image (wget and promtool), runs
  `promtool check metrics` on the body and compares the sum of
  `osvbng_subscriber_sessions` with the subscribers list over gNMI.
- Lab: tests/04 "The Scrape Matches The Tree": with the dual-stack
  session up, the scrape passes promtool, `osvbng_subscriber_sessions`
  sums to the subscribers list's length with the entry's labels, the
  pools' `allocated` and `free` equal `Pool State`, and no sample
  carries the session id, the MAC or the address.

### Resilience (rule 10)

Nothing is projected and nothing is stored. A group's switchover moves
the session counts from one `user_plane` label to the other as each
session's `forwarding-member` moves, and the members' state sets as
they report; a CP replica that takes over answers the first scrape
from what it rebuilt, and the counters restart with the process as
Prometheus counters do (a reset Prometheus' `rate` handles).

## The CLI (#232)

ADR 0044 point 10; research/operational-state.md option 8 (a); OS-37.
An operator reads the tree with gnmic and a path, and runs an action
with grpcurl and the proto: there is no CLI. v0's CLI reshaped state in
the client (osvbng bbcf9e00 `cmd/osvbngcli/render_qos.go:192-231`) and
fell back to a sw_if_index where a name was missing (`:215`), one of
three timings of the same fact (v0 defect 8). Here the CLI is one more
gNMI and mi client: it renders what the CP answers and computes
nothing.

### The pieces

| Piece | Where |
| --- | --- |
| The wiring: the built-in modules, the arguments, the exit code | `cmd/osvbng` |
| The built-in module list, shared with yangtree | `internal/cp/builtin` (`Modules()`) |
| The connection: plaintext to loopback, TLS with a CA, the bearer token | `internal/cli/conn.go` |
| `show`: the Get, the tree, the table, the views as data | `internal/cli/show.go`, `render.go`, `views.go` |
| `watch`: Subscribe STREAM ON_CHANGE, one line per update | `internal/cli/watch.go` |
| `clear` and `announce`: the verbs as data over the Action RPC | `internal/cli/action.go` |
| Source order of a node's children | `internal/yangtree` (`Children`, the order the tree diagram prints) |
| The image | `docker/Dockerfile` (`/usr/bin/osvbng` beside yangtree) |

### The schema in the client

The CLI loads the modules built into the CP (`builtin.Modules()`, the
list yangtree printed from; `config.Load` with the conventions) and
renders against that schema. It ships in the CP image, so the client
and the server are one build; an operator who runs it elsewhere runs
the CP's version. A new module is added to that one list beside its
registration in `cmd/osvbng-cp`, and its lists render as tables and its
containers as trees with no CLI code. A path the client's schema does
not know is refused before the call, as the server would refuse it.

### The connection

The CP's own rule mirrored (auth.go, CFG-6, CFG-7): `-addr` (default
127.0.0.1:9339) to a loopback address with no `-ca` is the dev mode,
plaintext and no credentials (the CP's `-gnmi-insecure-loopback`
listener is NoAuth); any other address, or `-ca <file>`, is TLS,
verified against the CA file or the system roots, `-server-name`
overriding the name checked. `-token-file <file>` sends the token as
`authorization: Bearer` on every RPC; gRPC refuses a token over
plaintext, and so does the CLI before it dials. The token is read from
a file, never an argument, so it never shows in a process list.
`-cert <file>` and `-key <file>` (research/gnmi-listener.md Options 8,
GL-19) present the CLI's own certificate to a listener that requires
one (`-gnmi-client-ca`, Options 1); the pair needs TLS as the token
does. With a client certificate and no token the CLI still names its
principal: `-user <name>` sends the username metadata alone, which the
CP authorizes only on a mutually authenticated connection (GL-6).

### show

`osvbng show <path>` is one Get of type STATE (gNMI 3.3.1), encoding
JSON (plain names, an identityref by its bare name), at the path:

- **A list** (the last element names a list and carries no keys) is a
  table: one row per entry; the columns are the entry's keys, then the
  leaves and leaf-lists directly under its `state` container in source
  order (the entry's direct leaves for a list with no `state`), less a
  `state` leaf that repeats a key. A leaf-list joins its values with
  commas; a leaf the answer lacks is `-`. A list the CP answers
  NotFound for has no entries (an empty list is an absent node, OS-19)
  and prints the header alone.
- **A list in the middle of the path with no keys** reads every entry
  of it (gNMI 2.2.2.1's wildcard, which the CP does not serve): the
  CLI gets the path up to and including that list and walks the
  answer; each wildcarded list contributes its key columns first,
  named after the list for a single key
  (`/access/resilience-groups/resilience-group/members/member` has
  `resilience-group` and `user-plane`). This is layout of one answer,
  not a second read.
- **Anything else** is a tree: `name: value` per leaf, a container's
  name with its children indented, `list[key=value]` per entry, in the
  schema's source order (the order `yangtree` prints).
- **A path with the `osvbng-show` origin** (`osvbng-show:/srg[user-plane=up-1]`)
  is the UP's show passed through (ADR 0044 point 5) and prints the
  driver's JSON indented: it has no schema to render against.

`osvbng show <view>` names a view, a column selection declared as data
in `views.go`: a list path and the columns to print, each the name of
a derived column or a path relative to the entry's `state`
(`counters/in-octets`). A view never filters, sorts, joins or sums;
the unit test fails a view whose path does not resolve or whose column
is not a leaf under the entry. The six views:

| View | Path | Columns |
| --- | --- | --- |
| `subscribers` | `/subscriber-management/subscribers/subscriber` | id, access-protocol, status, circuit, username, mac-address, ipv4-address, resilience-group, forwarding-member, established-at |
| `srg` | `/access/resilience-groups/resilience-group/members/member` | resilience-group, user-plane, requested-state, operational-state, condition, detail |
| `user-planes` | `/user-planes/user-plane` | name, associated, dataplane, applied-generation, mirror-generation, desired-generation, last-audit-clean, pending-dataplane-restart |
| `pools` | `/subscriber-management/ipv4-pools/ipv4-pool`, `ipv6-pools/ipv6-pool`, `pd-pools/pd-pool` | name, prefix, network-instance, resilience-group, allocated, free |
| `radius` | `/subscriber-management/aaa/radius/server-groups/server-group/servers/server` | server-group, address, auth-port, acct-port, dead-since, counters/access-requests, counters/access-accepts, counters/access-rejects, counters/timeout-access-requests, counters/accounting-requests, counters/accounting-responses |
| `components` | `/system/components/component` | name, applied-generation, desired-generation, last-diff-size, runs, failures, last-error |

A view with several tables (`pools`) prints each under its list's
name. `osvbng show` with no argument lists the views.

### watch

`osvbng watch <path>` opens a Subscribe STREAM with one ON_CHANGE
subscription at the path, encoding JSON, and prints one line per
Update (`<time> <path> <value>`, the Notification's timestamp in
RFC 3339, the prefix and the update's path joined), one per delete
(`<time> <path> deleted`) and `sync` at the `sync_response` (OS-14).
It runs until interrupted or the stream ends; a stream error is the
exit code.

### clear and announce

The verbs are data in `action.go`, each a word pair, the action's
keyless schema path and the key its argument fills:

| Verb | Action |
| --- | --- |
| `osvbng clear subscriber <id>` | `/subscriber-management/subscribers/subscriber[id]/clear` |
| `osvbng clear circuit <id>` | `/access/circuits/circuit[id]/clear-sessions` |
| `osvbng announce <group>` | `/access/resilience-groups/resilience-group[name]/announce` |

`-m <message>` fills the input's `message`, recorded in the CP's audit
line. One Action call per invocation (rfc7950 7.15.2); the output
object prints as a tree (`outcome: TERMINATING`, `announced-to:
up-lab-1`); a refusal prints the status and exits non-zero. The unit
test fails a verb whose path names no action in the built-in schema.
The accounting clear has no verb in this issue; it stays on the RPC.

### configure, set, delete, diff, commit and discard (#380)

research/gnmi-listener.md Options 3 to 7 (GL-13 to GL-18, GL-21); ADR
0019's config service built as the mi service's transaction verbs
(design/cp-config-and-reconcile.md "Frontends"). Each verb is one
process and one RPC; the candidate lives in the CP under the
principal the metadata names (`local` on the dev listener), so a
sequence of commands is one transaction:

| Verb | RPC | Effect |
| --- | --- | --- |
| `osvbng configure` | Enter | opens the principal's candidate as a copy of running; a second configure by the same principal is refused naming the open candidate's base generation (GL-15) |
| `osvbng set <path> <value>` | Edit (the RPC is named apart from gNMI's Set, which the same server type serves) | a leaf takes the bare value, typed by the built-in schema into the JSON the CP applies (a number unquoted, a boolean, else a string); a container or list entry takes a JSON document (Options 6) |
| `osvbng delete <path>` | Delete | removes the node from the candidate |
| `osvbng diff` | Diff | the candidate against running, one line per change with its impact class |
| `osvbng commit [-m text] [-acknowledge class]...` | Commit | the same validate and impact gate as a Set (GL-14, GL-18); answers the generation; a candidate whose base is no longer running is refused (GL-16); the candidate is kept on a refusal so the operator fixes and retries |
| `osvbng discard` | Discard | drops the candidate, running untouched (GL-17) |
| `osvbng help` | - | the usage, exit 0 (GL-21) |

No timeout on the candidate (Options 5): it goes at commit, discard
or the CP's restart. The confirmed commit stays on gNMI's extension
(Options 7). A refusal prints the status and exits 1 as the actions
do.

### Verification

- Unit (`internal/cli`): the renderer over the built-in schema with
  golden tables and trees (`testdata/*.golden`): the subscribers list,
  the members across groups, an empty list, a leaf-list column, an
  entry as a tree, every view's path and columns against the schema,
  every verb against the schema's actions; the client against an
  in-process gNMI and mi server over plaintext loopback and over TLS
  with a token (the request's type, encoding, path and metadata), the
  refused token over plaintext, watch's lines from a stream with
  updates, a delete and the sync, an action's output and a refusal.
- Rig: `deploy/compose/check.sh` runs `osvbng show components` and
  `osvbng show user-planes` in the CP container and finds every
  component and the mock UP associated.
- Lab, beside the gnmic cases that stay the oracle (point 11):
  tests/01 "The CLI Lists The Sessions" (the subscribers view has one
  row per entry of the list over gnmic, the same ids and addresses);
  tests/03 "The CLI Shows The Group's Members" (the srg view's rows
  for the group carry the members' operational state as the tree
  does, before and after the switchover); tests/06 "The CLI's Clear
  Ends The Session" (`osvbng clear subscriber` answers TERMINATING and
  the entry goes); tests/14 "The CLI's Circuit Clear Ends Its Sessions"
  (`osvbng clear circuit` answers the sessions ended); tests/03 "The
  CLI's Announce Sends The Group's Announcement" (`osvbng announce`
  answers the active member).

### Landed (#232, vbng #258)

As designed, with the decisions Brandon took on 2026-10-27 (four
questions, every recommendation): the schema stays built in, the token
file is the only credential, a wildcarded middle list is walked in the
client (no wildcard Get in the CP), and the accounting clear has no
verb. Found and fixed in the same PR: the CP answered NotFound for a
Get of a bare list path under STATE (`/user-planes/user-plane`),
because the re-export walk anchored at the list node and read it as an
entry; `renderReexports` now renders each entry of a list anchor. The
yangtree renderer printed nodes several modules augment into one
container in goyang's map order; augments now sort by module, then
line, which is also the CLI's column order. tests/lib/nd-client.py took
the circuit's periodic RA as an RS answer and failed tests/03's unicast
case once; for an RS it now waits for the unicast answer.

### Resilience (rule 10)

Nothing is projected or stored. The CLI reads what the CP answers, so
a switchover shows as the members' state and every session's
forwarding member move in the next read; after a CP failover the next
call reaches the replica that took over and reads what it rebuilt.

## The rig

`deploy/compose/check.sh` asserts convergence over gNMI instead of
the CP's log (migration step 6 of design/cp-config-and-reconcile.md):
after the configuration Set, a Get of `/system/state/converged` is
waited on until it reads true, `/system/components` lists every
registered component at the running generation with a zero diff, and
the mock UP's `/user-planes/user-plane[name=up-compose-1]/state` reads
`associated` true with `applied-generation` equal to its
`mirror-generation` (the UP's generations are the SCi's, the entities
the CP placed, as the UP last reported them; ADR 0022 point 4). The
log greps for "component converged" go.

## The lab

`tests/gnmi.robot` is the lab's gNMI reader (ADR 0044 point 11): gnmic
from the pinned container in the CP's netns, as configure-cp.sh and
show-cp.sh run it. #227 lands the keywords tests/02-recovery needs
(`Get State`, `State Leaf`, `Wait For State Leaf`); #228 lands the
subscriber keywords and ports the show-path checklist's cases.
tests/02-recovery gains "The Tree Is Rebuilt After A CP Kill": after
the CP restart, `system/state/converged` reads true, every component
in `system/components` reports the running generation, and the UP's
state reads associated, its applied generation equal to its mirror
generation, its access port's link up and a clean audit, all through
gnmic (OS-21: the tree is rebuilt from the drivers' runs and the UP's
first reports, nothing was stored).

## Resilience contract (rule 10)

Nothing here is projected to a UP and nothing changes on a group state
change. The state is computed at read time from what each component
holds; a CP replica that takes over rebuilds the same answers from its
drivers' runs and the UPs' first reports after they re-associate, and
a collector that reconnects gets initial updates and a `sync_response`
as gNMI defines (OS-21). Every UP of a group shows under its own name;
the group's per-member state (#229) and every session's forwarding
member (#228) are the leaves a switchover moves.

## Ledger mapping

| Id | Where | Test |
| --- | --- | --- |
| OS-1 | `StateProvider`, `Component.State`, Get STATE, OPERATIONAL and ALL | TestGetStateOperationalAndAll, TestStateAssemblyReExportsAndProviders |
| OS-2 | `TopicStateChanged`, ON_CHANGE and SAMPLE over state | TestSubscribeStateOnChangeFromStateChanged, TestSubscribeStateSampleAndTargetDefined |
| OS-11 | ON_CHANGE initial updates, then changes, heartbeat | TestSubscribeStateOnChangeFromStateChanged |
| OS-12 | SAMPLE over state with the floor and suppress_redundant | TestSubscribeStateSampleAndTargetDefined |
| OS-13 | the delete at the entry when the prefix is gone | TestSubscribeStateOnChangeFromStateChanged |
| OS-14 | sync_response after the initial state updates | TestSubscribeStateOnChangeFromStateChanged |
| OS-15 | a subscription to an entry that appears later | TestSubscribeStateEntryThatAppearsLater |
| OS-16 | one Update per leaf from `DiffAt` and `leafUpdates` | TestTreeDiffAtAndGraft, TestSubscribeStateOnChangeFromStateChanged |
| OS-17 | TARGET_DEFINED by the `counters` name, the refused sample_interval | TestSubscribeStateSampleAndTargetDefined |
| OS-18 | the type filter: STATE, OPERATIONAL, ALL, CONFIG | TestGetStateOperationalAndAll |
| OS-19 | the re-export from the applied generation, the absent resource | TestStateAssemblyReExportsAndProviders, TestUserPlaneStateFromTheServer |
| OS-20 | a provider value refused by the leaf's type is omitted and logged | TestViewRefusesWhatTheSchemaRefuses |
| OS-21 | nothing stored: the assembly is recomputed per read; the lab's rebuilt tree | TestStateAssemblyReExportsAndProviders; tests/02-recovery The Tree Is Rebuilt After A CP Kill |
| OS-22 | providers read component memory (the drivers' status, the server's association) | TestComponentsStateFromDriverStatus, TestUserPlaneStateFromTheServer |
| OS-24 | `system/components`, `system/state/converged`, the rig's assertion | TestComponentsStateFromDriverStatus; deploy/compose/check.sh |
| OS-25 | applied-generation, dataplane-epoch, mirror-generation on the UP | TestUserPlaneStateFromTheServer |
| OS-26 | pending-dataplane-restart from the UP's report (ADR 0048 point 7) | TestPendingDataplaneRestart; tests/02-recovery The Staged Commit Shows Pending Dataplane Restart Until Acknowledged |
| OS-34 | the sensitive re-export read as stored (ADR 0061's amendment of 2026-12-02) | TestGetStateOperationalAndAll |
| OS-35 | a slow stream loses the state batch, the publisher never waits | TestSlowSubscriberLosesTheBatchNotTheCommit |
| OS-6 | the push on `stats-interval`, StatsQuery untouched by a read | TestStatsIntervalFoldsIntoThePush, TestSubscribersCountersAreTheFoldedLastReport |
| OS-7 | the counters block from the forwarding member's last report with `collected-at` | TestSubscribersCountersAreTheFoldedLastReport; tests/04 and tests/11 The Session's Counters Increase In The State Tree |
| OS-9 | the block folded as accounting folds it across a switchover | TestSubscribersCountersAreTheFoldedLastReport |
| OS-10 | `collected-at` and the Notification timestamp from it | TestCountersNotificationCarriesTheCollectionTime |
| OS-23 | no node-local identity in any entry or block | TestSubscribersStateFromTheRecords, TestLeaseBlocksFromTheRecords, TestDhcpBlocksFromTheEvidence, TestPppoeBlockFromTheEvidence, TestAccountingBlockFromTheContext |
| OS-28 | `resilience-group` and `forwarding-member` from the placement | TestSubscribersStateFromTheRecords; tests/03 and tests/10 Every Session's Forwarding Member Moves With The Switchover |
| OS-29 | the lease blocks with the arms, the identifiers and the lifetimes | TestLeaseBlocksFromTheRecords |
| OS-40 | every session once, the same on a backup member, no active-only view | TestSubscribersStateFromTheRecords; tests/03 Every Session's Forwarding Member Moves Back |
| OS-25 | `desired-generation` beside the applied and mirror generations | TestUserPlaneStateFromTheServer |
| OS-27 | the members' `requested-state`, `operational-state`, `condition`, `detail`; `state.changed` per group | TestMembersStateFromTheReports, TestGroupStateChangedPerReport; tests/03 and tests/10 The Members' Operational State Moves With The Switchover |
| OS-38 | the server, group and policy counters with `dead-since`, the pools' occupancy, the servers list, the counters containers, the drops lists, the Counters() methods gone | TestServerCountersAndDeadSince, TestRadiusDropsAndPolicyRefused, TestPoolOccupancy, TestRelayServersState, TestFrontendCountersAndDrops, TestPppoeCountersAndDrops, TestCoreCountersAndDrops; tests/13 The Dead Server Shows dead-since And Its Counters; tests/14 The Relay's Per-Server Counters Count The Forward And The Reply; tests/04 The Pool's Allocated And Free Follow The Leases |
| OS-39 | the four UP shows as the driver's dumps passed through, errors by name | TestShowRoundTrip, TestDataplaneShows, TestSrgShow, TestPppoeShows, TestErrorsShow; tests/03 The srg And errors Shows Answer On osvbng-show |
| OS-30 | the circuit's clear-sessions: every session and admission of the circuit, the frontends' bindings released | TestClearCircuitEndsSessionsAndReleasesBindings, TestIpoeClearCircuitEndsTheTransactions; tests/14 The Circuit's Clear Releases The Relay Bindings |
| OS-31 | the action nodes kept by the loader, the RPC resolving the node in the operational state, NotFound for an absent node | TestLoaderKeepsActionsOutOfTheDataTree, TestActionRPCAuthAuditAndNotFound |
| OS-32 | the clear through the routine with Admin Reset, the outcome from the records | TestClearActionEndsThroughTheRoutine, TestClearAccountingGivesUpStartOrStop, TestAnnounceActionGoesToTheActiveMembers; tests/06 The Operator's Clear Ends The Session With A Stop Carrying Admin Reset; tests/13 The Accounting Clear Gives Up A Pending Stop; tests/03 The Announce Action Sends The Group's Announcement |
| OS-33 | the audit line with principal, frontend, target and outcome on every path out | TestActionRPCAuthAuditAndNotFound |
| OS-36 | the collector over the assembly, the session counts in the model, the label allowlist | TestScrapeFamiliesAndLabels, TestNoSessionLabels, TestScrapeEqualsTheProviders, TestScrapeLint, TestNothingBetweenScrapes, TestSessionCountsGroupTheList; deploy/compose/check.sh; tests/04 The Scrape Matches The Tree |
| OS-37 | the CLI over gNMI and the Action RPC: nothing computed, tables and trees from the schema, views and verbs as data | TestTablesFromTheSchema, TestTreeInSourceOrder, TestViewsAgainstTheSchema, TestVerbsAgainstTheSchema, TestClientOverTLSWithToken, TestWatchLines, TestActionVerbs; deploy/compose/check.sh; tests/01 The CLI Lists The Sessions; tests/03 The CLI Shows The Group's Members |
| OS-3, OS-4 | deferred (NETCONF, RESTCONF) | - |
| GL-1, GL-2, GL-4, GL-5 | `ListenerCredentials`, `StaticAuth` (auth.go) | TestListenerCredentialsRules, TestAuthentication; tests/26-gnmi-tls |
| GL-3, GL-6, GL-7, GL-8 | the client CA (`-gnmi-client-ca`, the chart's `gnmi.clientCASecretName`), `StaticAuth` reading the peer's verified chain | TestClientCertificate; tests/26-gnmi-tls |
| GL-11, GL-22 | the authenticator on Subscribe; the refusal's audit line | TestAuthentication; tests/26-gnmi-tls |
| GL-13 to GL-18 | the mi service's Enter, Edit, Delete, Diff, Validate, Commit, Discard (`internal/cp/gnmi/transaction.go`) | TestTransactionVerbs; tests/27-cli-config |
| GL-19, GL-21 | `-cert`, `-key`, `-user` on `osvbng` (conn.go); the help | TestDialWithAClientCertificate, TestConfigureVerbs; tests/26-gnmi-tls, tests/27-cli-config |
| GL-20 | the subscribers tree whole through Get and Subscribe ONCE at 50 sessions | tests/28-gnmi-subscribers |

## Open until the implementation issues

- The lab case "The Staged Commit Shows Pending Dataplane Restart
  Until Acknowledged" needs a leaf some module classifies
  `dataplane-restart`; none exists (the launch settings table in
  design/intended-state-and-recovery.md names candidates: workers,
  buffers, heap, DPDK devices, plugin set, none modelled and none
  carried to the UP). The leaf's logic is proven by TestPendingDataplaneRestart
  with a test classifier; the case lands with the first such leaf.
- A SAMPLE over `/subscriber-management/subscribers` at 48k sessions
  rebuilds the whole list per tick; `BenchmarkSubscribersProvider`
  bounds it (the figure is in vbng #228's PR). A collector that wants
  one session samples one entry.
- The plugin-wide figures `show bng_pppoe sessions` prints in its
  header (keepalive events sent, events with no listener, activation
  echoes sent) have no API and are not in the `pppoe-sessions` show;
  the per-session echo figures and the errors rows cover what the
  suites assert. A `bng_pppoe_stats_get` is one message in osvbng-vpp
  when a reader wants them.
