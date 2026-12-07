# ADR 0044 - Operational state is served from per-component providers over the model, changed by the owner's event, acted on through YANG actions, read by one Prometheus component and one CLI

- Status: Accepted (2026-10-25, Brandon, twelve questions in three rounds, every recommendation taken)
- Date: 2026-10-25
- Deciders: Brandon
- Amended by: ADR 0061's amendment of 2026-12-02 (point 2's
  "Sensitive leaves pass through the same redaction as
  configuration": neither is redacted; the re-export reads as the
  configuration leaf does, as stored)

## Context

Every component declared its `config false` tree (ADR 0030, YM-11,
YM-23) and nothing fills it. gNMI Get with type STATE answers empty by
a stub that names this step, a `config false` path under ALL answers
empty, Subscribe diffs the running configuration alone, and the
subscribers list, the lease blocks, the RADIUS counters, the pools'
occupancy, the groups' per-member state and every component's applied
generation exist as schema and as process memory with no path between
them. The lab observes the product through `vppctl` and the CP's log
(the show-path checklist in research/operational-state.md), as v0's
187 show paths were built to avoid. TR-459 R-58 and R-61 are MUSTs:
operational state retrieval on the YANG model, publishing at a
configurable cadence or on event. 4.5.46 makes the statistics the
CP's elaboration of the UP's reports, the poll required and the push
optional. rfc8342 says what "in use" means and that an action is
invoked on an existing node of operational state. gNMI has no
operation verb. v0 paid for state computed in handlers, per-request
dataplane walks, a 10 s polling exporter, node-local identities on
the wire, active-only views and fire-and-forget actions (ten audited
defects, research/operational-state.md). RS-14 and ADR 0031 point 9
already say operational reads come from derived memory and the UP's
reports, never a store scan. The handovers since step 4 defer three
operator actions to this step. research/operational-state.md read the
sources and ledgered OS-1 to OS-40.

## Decision

**No second tree. Each component provides its `config false`
subtrees from the memory it already holds, at read time; the config
component renders every `state` container's re-exported leaves from
the generation the owner reports applied. ON_CHANGE learns of a change
from one `state.changed` event the owner publishes after updating its
memory, carrying the changed path prefix. A session's counters are the
last report of its forwarding member, folded as accounting folds them;
no read touches the SCi. The UP's own counters are shows on the
`osvbng-show` origin, never leaves. Operator actions are rfc7950
`action` nodes on the node they act on, invoked by one Action RPC on
the mi service, audit-logged, reporting the outcome. Prometheus is a
scrape-driven component over the same providers with no session
series. The CLI is a gNMI client whose tables come from the schema.**

1. **Providers, no second tree** (OS-1, OS-18, OS-21, OS-22). A
   component registers a state provider for the subtrees its module
   declares: `Provide(prefix) (*Tree, error)` builds the subtree from
   the component's derived memory (the pipeline's sessions map, ipam's
   indexes, the radius transport's counts, the server's last
   StatusReport per association, the reconcile drivers' Status) for
   the request in hand, lazily per entry. The frontend assembles a Get
   (type STATE, OPERATIONAL or ALL), a ONCE and every sample by
   calling the providers whose prefix the request covers. Nothing
   writes into `state` (the tree keeps refusing it) and nothing stores
   the operational tree (RS-7, rfc8342 5.3 "does not persist").
2. **The re-export is the applied generation** (OS-19, OS-34). The
   config component renders the configuration leaves every `state`
   container re-exports from the generation the owning component
   reports applied (`Driver.Status.Generation`, held in the datastore's
   history), not from running while a reconcile is pending; a resource
   that is absent (a UP not associated) has no `state`. Sensitive
   leaves pass through the same redaction as configuration. No
   component writes a re-export by hand.
3. **`state.changed` from the owner** (OS-2, OS-11, OS-13, OS-14,
   OS-15, OS-35). After updating its memory the owning component
   publishes one bus event carrying the changed path prefix (a
   subscriber entry, a group, a component, a UP). The frontend
   re-reads that prefix through the provider and emits, per stream,
   the diff against what the stream last sent for the prefix, or a
   delete at the entry when the prefix is gone; a stream that cannot
   keep up loses the batch and recovers on its heartbeat, as commits
   do today. A subscription to a path that does not exist yet stays
   open and emits when the owner's event names it. TARGET_DEFINED maps
   a container named `counters` to SAMPLE and every other leaf to
   ON_CHANGE (OS-17), a convention of the name every counter block in
   our modules already carries, not a schema extension.
4. **Counters are the last push** (OS-6, OS-7, OS-9, OS-10). The
   session's `counters` block is the last SessionStatsReport of the
   forwarding member, folded across a switchover exactly as the
   accounting lifecycle folds it (ADR 0033 point 6), with
   `collected-at` from the UP's clock (R-115) beside the four leaves;
   the Notification timestamp is that collection time. The service
   profile gains `stats-interval` (seconds, default 60, floor 10),
   folded into the UP's stats interval beside the interim interval
   and the idle timeout, so a session without accounting still shows
   its traffic. StatsQuery remains the SCi's poll for accounting; no
   operational read sends one.
5. **The UP's counters are shows** (OS-39, OS-23). What the lab reads
   from `show bng srg`, `show errors`, the PPPoE echo and keepalive
   counts and the backup gate is the dataplane's vocabulary; it is
   served on the `osvbng-show` origin as `srg`, `pppoe-sessions`,
   `pppoe-interfaces` and `errors` shows keyed by user-plane, the
   driver's dump passed through as JSON, never a control input (ADR
   0038 point 8's pattern). The CP's tree models what the CP owns or
   decides on: sessions, leases, the members' reported group state,
   association and convergence, port link.
6. **Convergence and drift in the tree** (OS-24, OS-25, OS-26, OS-27,
   OS-28, OS-40). `system/components/component[name]/state` carries
   applied-generation, desired-generation, last-diff-size, last-error,
   last-run-at, runs and failures (Driver.Status as it is) and
   `system/state/converged`. `user-planes/user-plane[name]/state`
   gains associated, association-epoch, dataplane, capabilities,
   applied-generation, dataplane-epoch, mirror-generation,
   last-audit-clean, last-audit-at and pending-dataplane-restart
   (UPS-17: true while a staged change awaits its acknowledgement);
   its `ports/port[name]/state` gains link-up and speed-mbps. Every
   resilience group's `members/member[user-plane]/state` gains
   operational-state, condition and detail from the member's
   StatusReport and the group's state its requested active member.
   Every session shows once with its forwarding member, on every
   member of its group alike.
7. **Counters() maps become the model** (OS-38). Closed sets become
   typed, described leaves under the owning node's `state` (a RADIUS
   server's under the server, the relay's per-server counters under a
   new `servers/server[address]/state` list in the ipoe profile, a
   frontend's refusals under its `state/counters`); open-ended discard
   reasons become `drops/drop[reason]/state/count` per module. The
   Counters() methods retire into the providers.
8. **Four actions, as YANG actions** (OS-29 to OS-33). `subscribers/
   subscriber[id]/clear` runs the one terminate routine with cause
   Admin Reset (rfc2866 5.10 value 6) and answers when the records say
   so; `access/circuits/circuit[id]/clear-sessions` ends every session
   of the circuit through the routine and releases the relay and
   proxy bindings the circuit holds with no session (rfc8987 O-2, "all
   bindings on a port"); `subscribers/subscriber[id]/accounting/clear`
   gives up a pending Start or Stop and deletes the context, logged;
   `access/resilience-groups/resilience-group[name]/announce` sends
   the SrgAnnounce Action the SCi already carries. A switchover stays
   the `active-member` leaf. Each is an rfc7950 `action` on its node
   (the schema is the one description, Capabilities advertises it,
   NETCONF at M2 invokes it natively per rfc8342 6.2), invoked by one
   `Action(path, input) (output)` RPC on the `osvbng.mi.v1` service
   beside ADR 0019's transaction verbs, under gNMI's token and TLS,
   audit-logged with principal, frontend, target and outcome. No lease
   is cleared apart from its session: an IPoE lease is the session.
9. **Prometheus is a component** (OS-36). A `metrics` component
   serves `/metrics` on its own listener and collects on scrape by
   calling the same providers, with no loop of its own. Labels are
   the model's list keys above the session (user-plane,
   resilience-group, network-instance, pool, server-group, server,
   access-protocol, status); a session id, a MAC, an address or a
   username is never a label, by construction. An operator who wants
   per-session series runs gnmic's prometheus output against the
   state paths at their own cost.
10. **The CLI is a gNMI client** (OS-37). `cmd/osvbng`: `osvbng show
    <path>` renders a Get or a Subscribe ONCE as a tree, or as a
    table when the path is a list, one row per entry and the entry's
    `state` leaves as columns, from the schema; named views
    (`subscribers`, `srg`, `user-planes`, `pools`, `radius`,
    `components`) are column selections declared as data, never
    logic; `osvbng watch <path>` streams ON_CHANGE; `osvbng clear
    subscriber|circuit`, `osvbng announce` call the Action RPC. The
    configuration verbs arrive later over the config service (ADR
    0019). A new module's list renders with no CLI code.
11. **The lab reads gNMI through gnmic** in Robot keywords
    (tests/gnmi.robot over the pinned container); the oracle is not
    the product. The show-path checklist of the research note names,
    for every read the suites make today, the tree path or the show
    that replaces it and the reads that stay on the dataplane because
    they prove the dataplane.

## Consequences

- Six implementation issues, one session each, in this order: (1) the
  provider interface and the frontend's assembly (Get STATE, ONCE,
  ON_CHANGE from `state.changed`, TARGET_DEFINED, the applied-
  generation re-export), `system/components`, the user-plane drift
  and port leaves, the compose rig's convergence assertion (migration
  step 6 of design/cp-config-and-reconcile.md); (2) the subscribers
  tree filled by the pipeline, ipam, ipoe, pppoe and radius providers
  with `stats-interval` and the counters fold, tests/gnmi.robot and
  the suite 01 equivalents; (3) the access and radius state (members'
  operational state, server counters, pools, the relay's per-server
  list, the drops lists) and the UP shows on `osvbng-show`; (4) the
  actions (YANG `action` nodes, the Action RPC, the audit line, the
  four actions) with the clear cases; (5) the metrics component; (6)
  the CLI. The show-path checklist cases ride 2 and 3.
- The service profile gains one leaf; the ipoe profile gains a server
  list where it had a leaf-list; four modules gain `drops` lists;
  `osvbng-system`, `osvbng-user-planes` and `osvbng-access` gain the state
  leaves of point 6; the mi service gains one RPC; the SCi gains show
  kinds beside the routing ones and nothing else (the Action message
  exists). Every change is additive.
- The provider interface is the seam for NETCONF at M2 (OS-3,
  deferred, the open MUST of ADR 0019 now covering state too): the
  same providers serve `<get>` and the same `action` nodes serve
  `<action>`.
- A Get of the whole subscribers tree at 48k sessions is one large
  response (gNMI 3.3.3); the CLI uses ONCE, and a unit benchmark over
  a synthetic 50k-session pipeline bounds the provider's cost before
  the lab does.
- The four Counters() methods and their tests go; their counters
  become leaves with tests of the providers.
- POLL stays deferred (CFG-31); RESTCONF stays deferred (OS-4).

## Alternatives considered

- **A state datastore mirroring the config one, written on every
  change:** a write storm of 48k sessions times a report each into a
  tree mostly unread, and a second copy of what the owners hold
  (RS-7); rejected.
- **A frontend cache the components write into:** v0's cache with
  its staleness and its second truth; rejected.
- **The frontend subscribing to the existing topics and re-reading:**
  races the owner's fold and couples the frontend to every
  component's topics (rule 6); rejected.
- **StatsQuery on read:** a SAMPLE over the subscribers tree becomes a
  poll of every session per tick, v0's 10 s loop moved to the SCi;
  rejected. The last push with its collection time is honest.
- **UP counters over the SCi into leaves, or a gNMI server on the UP:**
  VPP vocabulary in the model (rule 9 question 3) with no CP decision
  on any of it, or a second Mi endpoint per UP for a debugging read;
  rejected.
- **The clear as a gNMI Set delete on the `config false` entry:** the
  entry is read-only data (gNMI 3.3.1), the tree refuses writes into
  state by design, and a delete carries no cause and no scope;
  rejected. **An intent tree of operations:** an operation has no
  steady state to reconcile; rejected. **gNOI-shaped services:** a
  proto per action family outside the schema; rejected.
- **gnmic's prometheus output in the chart instead of a reader:** a
  second process and a mapping file the operator maintains, for
  metric names we would rather own; rejected as the default and kept
  as the operator's option for per-session series.
- **A REPL with completion now:** more than the show surface needs;
  it is the endpoint when configuration lands in the CLI.
- **Per-module applied-generation leaves instead of
  `system/components`:** convergence would need a walk of every
  module root; rejected.
- **Every discard reason a named leaf:** a new reason in code would be
  a schema change; **a generic counters list:** the model would say
  nothing; both rejected for the closed-leaves-plus-drops shape.
