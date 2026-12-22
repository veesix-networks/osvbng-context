# CP configuration datastore and reconcile model

Living design for ADR 0019. Satisfies ADR 0006 (Mi is gNMI and
NETCONF/YANG), ADR 0016 (components on a bus) and ADR 0018 (management
plane is M1-critical). Prior art and what was rejected from it:
`research/config-model-prior-art.md`.

## Problem

Operator intent has to live in one place, be changed transactionally
with rollback, be driven by a central controller over standard
protocols, and provably match the running state of every CP component
and of the UP. Today the CP has flags and a static pool in `main`, no
config tree, no rollback and no way to say whether what runs is what
was asked for.

## Position in the CP

`config` is a component (ADR 0016) like ipoe or ipam. It owns the
datastore and the schema; it publishes `config.committed` on the bus;
it exposes the transaction API that every frontend uses. Frontends
(gnmi, the internal config gRPC service, the CLI, later netconf) are
components too, with no state of their own.

```
 operator / controller
   |  gNMI        |  gRPC config service   |  CLI (later NETCONF)
   v              v                        v
 +----------------------------------------------------------+
 |  config component                                        |
 |   schema (goyang, assembled from component modules)      |
 |   candidate ---validate---> commit (generation N)        |
 |   running tree, persisted as a custom resource           |
 +----------------------------------------------------------+
   | config.committed{generation}            (bus, ADR 0016)
   v
 ipoe / ipam / aaa / sci-render / ... : reconcilers
   observe live state  ->  diff  ->  apply  ->  report generation
   |
   v  SCi desired state (ADR 0015 rendering is one reconciler)
 UP agent convergent reconcile (unchanged)
```

## Schema assembly

- Each component ships `yang/` beside its Go code, embedded with
  `go:embed`, and passes its modules to the config component in its
  constructor. Rule 6 holds: the schema for ipoe lives in ipoe.
- The config component loads every module with goyang at startup and
  resolves imports across them. A module that fails to parse, or that
  uses an extension nothing declares, fails startup with the module
  and line named. There is no partial schema.
- Two shared modules: `osvbng-types` (typedefs and groupings only, no
  tree nodes) and `osvbng-extensions` (the extension statements below).
  Each product module owns one of the fixed roots or augments one
  (`system`, `user-planes`, `network-instances`, `access`,
  `subscriber-management`, and `qos`, `nat`, `relay-agent` as they
  arrive; ADR 0030), so the tree stays navigable and the roots are a
  decision, not an accident.
- The modeling conventions are ADR 0030's, OpenConfig's structure
  applied natively: every list sits alone in a wrapper container,
  every data-bearing container and list entry carries a `config`
  container and a `config false` `state` container that re-exports
  the config leaves, a list key is a leafref to the same-named leaf
  inside `config`, identifiers are lowercase with hyphens, enums and
  identities UPPER_CASE, no must, when, choice, presence or
  if-feature, every node described, every module versioned with
  `osvbng:version`. The config component loads with `WithConventions`,
  so a module that breaks a rule fails startup naming the rule
  (research/yang-modeling.md YM-1 to YM-17, YM-24).
- The key pattern is one value in the datastore: an entry created by
  its path is born with `config/<key>`, a Set body that carries the
  key only inside `config` names the entry, and a mismatching
  `config/<key>` is refused. Writes to a `state` container are
  refused; state is filled from the components' applied state and
  the UP's reports (step 7).
- Extensions, kept to the minimum that bridges schema to Go:
  `osvbng:validate <name>` (a registered Go validator for a leaf or
  container), `osvbng:help "<one line>"` (CLI and gNMI description
  summary; `description` carries the long text), `osvbng:sensitive`
  (never echoed in config output, logs or events), `osvbng:version
  "<semver>"` (the module's semantic version, moved with its content;
  required, ADR 0030). New extensions need a sentence in this file
  saying what behavior they declare.
- Namespace `urn:v6n:osvbng:<module>` (Brandon, 2026-10-16: an identifier that never changes, so the short form the company keeps, not the brand), prefix `osvbng-<module>`.
  Revision dates are real dates; a module's revision changes when its
  tree changes, and gNMI Capabilities reports them.

## Datastore and transactions

| Verb | Effect |
| --- | --- |
| Enter | Opens a candidate as a copy of running for one principal. Candidates are per principal, not global; two operators editing at once see a conflict at commit, not a merged surprise. |
| Set, Delete | Edit the candidate by schema path. Values are typed against the schema at edit time. |
| Diff | The candidate against running, as paths and values. |
| Validate | Schema validation, then each affected component's verifier over the whole candidate tree. Verifiers are pure: they read the candidate and return errors naming paths; they never touch live state. |
| Commit | Validate, then atomically make the candidate running under a new generation, persist it, publish `config.committed`. Fails as a whole or not at all. |
| Commit confirmed `<timer>` | As commit, and schedules an automatic rollback to the previous generation unless Confirm arrives first. |
| Discard | Drops the candidate. |
| Rollback `<generation>` | Opens a candidate equal to that generation's tree and commits it as a new generation. Nothing in a component ever runs backwards. |

Generations are the only version identity. A generation records the
principal, the frontend, the timestamp and the diff from its
predecessor, so `show config history` and the controller's audit need
nothing else. Every state-changing action is audit-logged.

## Persistence

Under Kubernetes each generation is one Secret of type
`veesix.net/config-generation`, named `<instance>-gen-<number>`,
labelled with the instance, holding the gzipped `Record` (ADR 0050
point 2, amending ADR 0019: one object holding the tree and its
history exceeds the API's 1.5 MiB request limit, and the tree carries
sensitive leaves that the distributions encrypt at rest only as
Secrets). Save creates, Confirm patches, Load lists by label,
retention deletes the oldest beyond the count; a generation over
1 MiB fails its commit. The config component is the only writer; a
later CP replica reads the same objects, which is what makes a CP
failover carry configuration. The client is a minimal one in the
store's package (ADR 0050 point 3). `-config-store file|kubernetes`
selects the store.

As built (vbng #330): `config.Kubernetes` in persist_kubernetes.go
and the client in kube.go. The Secret's one data key `record` holds
the gzipped JSON `Record`; the label is `osvbng.veesix.net/config-instance`
with the instance from `-config-instance` (default `osvbng-cp`, at most
38 characters so the name stays a 63 character label);
`-config-retain` (default 50) is the retention for either store. Save
creates and then prunes by the numbers Load learned, without a list;
a failed delete keeps the generation saved, logs, and retries at the
next commit. Confirm is a get and a merge patch of the data. Load
lists by label in pages of ten and sorts by number. The size refusal
reads "generation N is B bytes gzipped, over the 1048576 byte limit
of one Secret".

Bootstrap order on an empty store: `-config-seed` names a tree the
chart renders from its values; it is committed as generation 1
(principal `bootstrap`) through the same commit path, so there is
never a tree that did not go through validation, and ignored once a
generation exists (ADR 0050 point 4). As built: `Datastore.SeedFile`
in seed.go, called in main before anything is built over the
datastore; the seed acknowledges every impact class, since an empty
store has nothing to disrupt and a dataplane-restart leaf stages as a
first gNMI commit would. The lab's JSON trees (tests/<nn>/config/cp)
seed as they are.

Outside Kubernetes (the compose rig, the containerlab suites, bare
metal) the generations are files: `config.File` keeps one JSON record per generation under
the CP data directory beside the journal, written to a temporary
file, fsynced and renamed, with the retention pruned on save. It
exists because configuration places entities (ADR 0029): a CP that
restarted on memory persistence came back with an empty running tree
and swept every circuit off its UPs. The journal is runtime state and
may be lost without the configuration going with it (tests/02-recovery
cp-state-loss wipes the journal and keeps config/).

What persistence does not hold: per-subscriber records, leases,
in-flight admissions, counters. Those are the journal (ADR 0011) and
Redis (ADR 0016). If a config tree ever approaches the object size
limit the fix is per-component resources, decided when it happens.

## Reconcilers

The contract every component implements for its slice of the tree:

```go
// Reconciler realizes one slice of committed configuration against
// the component's live state. Observe reads what is running; Reconcile
// computes and applies the difference between the committed tree and
// that observation. Neither may cache "what I applied last time" as a
// substitute for observing: the point is to repair drift, including
// drift from a restart, a crashed apply or a hand edit on the UP.
type Reconciler interface {
    Name() string
    Priority() int              // lower runs first within a component
    Observe(ctx) (Observed, error)
    Reconcile(ctx, committed Tree, observed Observed) error
}
```

- The config component drives the runs. A `config.committed` event
  sets a one-slot signal per component; a run in progress finishes,
  then one more run happens, however many commits arrived meanwhile.
  This is the Cilium coalescing shape and it is correct for us: the
  latest generation is the only one that matters.
- A failed run retries with exponential backoff and a cap. Reconcilers
  return joined errors so one bad item does not hide the next.
- A periodic resync (minutes, configurable) runs every reconciler with
  no signal. This is what turns "we applied it once" into "it is
  still so". The UP agent's convergent reconcile is this loop one
  layer down.
- Each component reports `applied-generation` and the size of its last
  diff into its operational state. An instance is converged when
  every component reports the running generation and a last diff of
  zero. That is the observable definition of "intent matches
  running".
- Ordering across components is by event, not by a global priority
  list: a component that needs another's result subscribes to that
  component's event (for example sci-render runs after ipam has
  settled pools), which keeps the ADR 0016 rule that components are
  coupled only by events and provider interfaces.

The SCi desired-state rendering (ADR 0015) is a reconciler of this
tree: it observes the UP's reported entities and asserts the
difference. Nothing changes in the UP agent or the contract.

## Operational state

- Each component owns `config false` subtrees in its YANG modules,
  next to its config. Sources: component memory, the journal, Redis,
  and the UP over SCi (StatusReport for health and entity status,
  StatsQuery for counters).
- Served by gNMI Get and Subscribe. ON_CHANGE for state the component
  already publishes as events (session up and down, UP association,
  applied-generation); SAMPLE at a configured interval for counters.
- Prometheus stays alongside for the operators who want it, per
  ADR 0006.
- The shape decided for step 7 is ADR 0044 (research/operational-
  state.md, OS-1 to OS-40): no second tree, per-component state
  providers read at request time, the `state` re-exports rendered
  from the applied generation, ON_CHANGE from the owner's
  `state.changed` event, counters from the forwarding member's last
  report, the UP's own counters as `osvbng-show` pass-throughs,
  convergence under `system/components`, actions as YANG `action`
  nodes behind one Action RPC on the mi service, a scrape-driven
  metrics component, the CLI as a gNMI client. Its design doc lands
  with the first implementation issue.

## Frontends

- **gNMI** (`internal/cp/gnmi`): openconfig gnmi protos. Set opens a
  transaction, applies every update, replace and delete in order,
  commits once, and returns the generation in the response. Get
  serves running and state by path. Capabilities lists the assembled
  modules with revisions. The path `target` field selects the
  instance, so one controller connection pattern fits one BNG and a
  fleet. Token plus TLS; a loopback-only unauthenticated mode for the
  dev rig and nothing else.
- **Config gRPC service** (`api/proto/osvbng/mi/v1`): the transaction
  verbs one to one, for the CLI and for the controller's own tooling.
  Not the SCi, never on the SCi connection. Built with vbng #380
  (research/gnmi-listener.md Options 3, GL-13 to GL-18): Enter, Edit
  (named apart from gNMI's Set, which the same server serves),
  Delete, Diff, Validate, Commit and Discard on `ManagementService`,
  served by the gnmi package on the one listener under the same
  authenticator, the principal from the metadata as for a gNMI Set;
  Set and Delete carry a path and, for Set, the JSON value a gNMI
  update carries, applied by the same code; Commit carries the
  message and the acknowledged impact classes. Rollback and the
  confirmed commit stay off the service until a client asks (gNMI's
  extension serves the confirmed commit).
- **CLI**: a client of the gRPC service (`osvbng configure`, `set`,
  `delete`, `diff`, `commit`, `discard`; design/operational-state.md
  "configure, set, delete, diff, commit and discard"). Help is the
  usage text and the set's typing comes from the schema built into
  the binary, so a new component's config is settable without CLI
  code; shell completion from the schema is its own issue when an
  operator asks.
- **NETCONF**: M2, decided in ADR 0061 from research/netconf.md
  (vbng #442): a Go frontend in `internal/cp/netconf` over this
  datastore and the state assembly, built not taken; a private
  candidate per session over the per-principal candidate (the key
  comes apart from the recorded principal), a global running lock in
  the datastore that every frontend's commit honours (gNMI Set and
  the mi Commit refuse FailedPrecondition while a NETCONF session
  holds it), :writable-running as one Transaction per RPC, the
  confirmed commit on the token datastore as it is, the osvbng
  commit-options capability carrying the impact acknowledgement and
  the message, XML through a goyang-driven codec beside codec.go with
  subtree filtering, the SSH subsystem on x/crypto/ssh with the gNMI
  users file and OpenSSH authorized keys. The design is the section
  "The NETCONF frontend" below (vbng #443, configuration and
  retrieval) and "Publication" (vbng #448: rfc5277 with rfc6470's
  events and rfc8641 YANG-push over rfc8640 on the subscription
  package gNMI Subscribe shares).

## The NETCONF frontend

The problem (vbng #443): TR-459 R-76, R-57 and R-59 are open MUSTs,
and an EMS that speaks NETCONF, the one protocol TR-459 makes
mandatory on the Mi, cannot configure or read an osvbng. ADR 0061
decided the shape from research/netconf.md; this section is the
build at full depth, and the ledger mapping at its end names the code
and the test for every NC row the first issue closes (NC-1 to NC-34,
NC-38, NC-40 to NC-50, NC-52, NC-54 to NC-58) and for CFG-4 and
OS-3's retrieval half. The spec text is read from
`research/specs/rfc/` (rfc6241, 6242, 6022, 8525, 6243, 7950, 6991,
8342), never from memory (rule 3); every behavioral branch in the
code cites its section.

### The pieces

- `internal/cp/config` grows what every frontend can use and nothing
  NETCONF names: the candidate key apart from the recorded principal,
  the global running lock, the exported tree validation, the XML
  codec, the subtree filter, a lexical action input, and a `Standard`
  flag on `Module` for the IETF modules the schema gains.
- `internal/cp/netconf` is the frontend: a component (rule 7) with
  its modules (`osvbng-netconf` and the IETF modules it implements),
  two state providers (`/netconf-state`, `/yang-library` with
  `/modules-state`), the SSH listener, the framers, the session loop
  and every rfc6241 operation over the datastore's verbs, the state
  assembly (`StateSource`) and the actions (`ActionSource`). It
  imports `config`, `component`, `bus` and `users` and nothing from
  `gnmi`; `internal/arch` enforces the import rule.
- `internal/cp/users` holds the phase 1 credentials file (the
  `user:password` and `token:value:principal` lines gNMI reads
  today) so both frontends authenticate against one store without
  one importing the other. `gnmi.LoadStaticAuth` reads through it;
  nothing changes for gNMI.
- `internal/cp/gnmi` changes in one place: a Set and an mi Commit
  carry no lock owner, so the datastore refuses them while a lock is
  held and the frontend answers FailedPrecondition naming the
  holder.
- `cmd/osvbng-cp` wires four flags: `-netconf-listen` (default
  `:830`), `-netconf-host-key` (a PEM private key; the listener is
  off without it), `-netconf-authorized-keys-dir` (OpenSSH
  `authorized_keys` files, one per user, named by the user) and
  `-netconf-users` (the gNMI credentials file's `user:password`
  lines; the same file may be given to both flags). The users have
  their own flag because a file given to `-gnmi-users` makes the
  chart's plaintext loopback gNMI listener authenticate, and
  `kubectl exec <pod> -- osvbng` would need a password. A host key
  with neither `-netconf-users` nor a keys directory is refused at
  start: nothing could authenticate.
- The chart gains `netconf.hostKeySecretName` and
  `netconf.authorizedKeysSecretName` with `netconf.port`, mounted
  read-only and passed as the flags, the port on the gNMI Service's
  sibling `<release>-netconf`; deploy/helm/README.md "Operating"
  gains the NETCONF entry an EMS integrator needs, the private
  candidate semantics first (rfc6241 8.3.1's "specific information").
- tests/34-netconf proves it against ncclient and netopeer2-cli, with
  bngblaster's subscribers online under the get and action cases.

### The datastore's additions

- **The candidate key.** `Enter(key)` opens a candidate under a key;
  `Candidate.Key` is that key. `CommitRequest.Candidate` names the
  candidate a `Commit` consumes; empty, it is the principal's own
  (`req.Principal`), which is the mi service's and the CLI's case,
  so nothing there changes. A NETCONF session's key is
  `netconf/<session-id>` and its principal the SSH username: two
  sessions of one EMS account never collide on `Enter`, and the
  generation records the user.
- **The running lock.** `Lock(owner)` and `Unlock(owner)`, one
  global lock on running held in the datastore beside the candidates
  (rfc6241 7.5). `Lock` is refused with `ErrLocked{Holder}` while
  another owner holds it and with `ErrPendingConfirm` while a
  confirmed commit another owner issued is pending (7.5's third
  condition); `Unlock` by anyone but the holder is `ErrLocked`.
  `CommitRequest.LockOwner` is the requester's identity for the
  lock: `commitTree` refuses a commit, a `Transaction` and a
  `Rollback` whose `LockOwner` is not the holder while the lock is
  held, and records it on a confirmed commit so `Lock` can tell the
  issuing session from another. A system revert (`force`) is not a
  session's change and passes the lock as it passes the
  acknowledgement gate. gNMI and the mi service send no `LockOwner`,
  so a NETCONF lock blocks them, which is what 7.5 asks of "SNMP and
  CLI requests"; a future CLI `configure exclusive` takes the same
  lock with its own owner. No lock timeout exists (rule 8a):
  kill-session breaks a dead client's lock, the tool 7.5 names, and
  the connection's loss releases it (2.1).
- **The exported validation.** `ValidateTree(t)` is what `Validate`
  and `commitTree` run (the schema rules and every verifier, joined),
  exported for `<validate>` of inline config.
- **The XML codec** (`xml.go`), the same walk of `Node` and
  `yang.Entry` as codec.go with a different serializer (rfc7950
  7.1.3 and the per-statement XML encoding rules, NC-50):
  `Tree.EncodeXML(w, path)` writes the subtree at the path as
  elements, every element in its module's namespace (an `xmlns` on
  the element wherever the module changes from its parent's, the
  module's namespace from `Schema.Namespace`), a container, a leaf, a
  leaf-list entry and a list entry each one element, a list entry's
  keys first in key order then siblings by name, a choice's case
  nodes without a wrapper, the value the canonical lexical form;
  `empty` is an empty element; an identityref is the identity's name,
  bare when its module is the element's and prefixed through an
  `xmlns:<prefix>` declared on the element otherwise (rfc7950
  9.10.3). The stored tree is written as it is, which is rfc6243's
  explicit mode; `Tree.WithDefaults()` is the copy in which every
  configuration leaf absent from an existing container or entry
  carries its schema default, the report-all tree, built before the
  filter runs because rfc6243 4.5.1 has the defaults in place first.
  `Schema.DecodeXML(tokens, scope)` reads a data document from the
  root into an `XMLNode` tree resolved element by element against the
  schema (the module from the element's namespace, `ErrNoSchemaNode`
  for an element no module has, a namespace that is not the node's
  module refused), each node carrying its schema entry, its data path
  (a list entry's keys from its key children), the `operation`
  attribute of rfc6241 7.2 as an annotation, and a leaf's canonical
  value, parsed by its type at decode so a refused value is an error
  before anything is merged. The tokens are what the frontend's
  message parser read (`xml.CopyToken`), with the namespace prefixes
  the enclosing elements declared in scope, so a prefix declared on
  the `rpc` element still resolves an identityref; prefixed
  identityref text is resolved through that scope. `XMLNode.JSON()`
  renders a node's subtree as the value `MergeJSON` and `ReplaceJSON`
  take, so the edit-config walker and copy-config reuse the JSON
  merge and no second merge exists. DTDs are refused (rfc6241 3.2,
  NC-7). `Schema.DecodeAction(tokens, scope)` reads an rfc7950
  7.15.2 `<action>` document the same way and ends on the action
  node with its keyed path and its input leaves (NC-52).
  `Tree.DeleteValue` removes one leaf-list value, which an edit-config
  delete or remove on a leaf-list element names.
- **The subtree filter** (`filter.go`, rfc6241 6, NC-38).
  `config.ParseFilter(tokens)` reads a filter document; an element is a
  containment node (children, no text), a selection node (empty) or
  a content match node (text, no children; an element with both is
  refused, 6.2.5); an element without a namespace matches the node
  of that name in any module (6.2.1; top-level names are unique by
  the loader's rule, so the wildcard is unambiguous); an element the
  schema does not know matches nothing. `Tree.Filter(f)` returns a
  new tree holding what the filter selects with every ancestor and
  every list entry's keys (6.3), the sibling-set algorithm of 6.4.1
  to 6.4.8 (a containment node narrows, a selection node takes the
  subtree, content match nodes on sibling leaves all have to match
  the entry, keys named in the filter select the entry); an empty
  filter yields an empty data element and no filter yields the whole
  tree (6.1). An attribute match on anything but a namespace
  declaration matches nothing: YANG data carries no attributes
  (6.2.2 applied to a model with none).
- **Lexical action input.** `Schema.ActionInputLexical(action, in
  map[string][]string)` types the input leaves of an `<action>` from
  their XML text, the counterpart of `ActionInput` for JSON.
- **Standard modules.** `Module.Standard` marks an IETF module
  implemented as published: the ADR 0030 conventions check skips it
  (they are the rules for modules we write) and the loader's refusals
  apply as they do to every module. The IETF data modules the schema
  gains (ietf-netconf-monitoring, ietf-yang-library, ietf-datastores,
  ietf-yang-types, ietf-inet-types) carry no `must`, `when`, `anydata`
  or `anyxml` data node; ietf-netconf-monitoring's partial-lock case
  holds an instance-identifier leaf-list (`locked-node`), a type the
  loader refuses, so `osvbng-netconf` deviates the partial-lock case
  `not-supported` (rfc7950 7.20.3; rfc5717's :partial-lock is not
  implemented) and the loader sees no such leaf; goyang applies the
  deviation at `Process`. ietf-netconf and ietf-netconf-with-defaults
  are loaded so `osvbng-netconf`'s augments of `/nc:commit/nc:input`
  and `/nc:edit-config/nc:input` resolve and get-schema can hand
  their text out; they define rpc nodes only, which the loader drops
  before the data checks, so no data node of theirs exists.

### The session

One SSH connection, one `netconf` subsystem channel, one NETCONF
session (rfc6242 3): the server's hello goes out as soon as the
subsystem starts, without waiting for the client's (rfc6241 8.1,
NC-24), carrying the session-id (a counter from 1 per process life)
and the capability set of ADR 0061 point 10; the client's hello is
read under end-of-message framing, a client hello carrying a
session-id ends the session, a client without a common base version
ends it, and when both advertise base:1.1 every message after the
hellos is chunked (rfc6242 4.1, 4.2, 4.3; NC-42, NC-43). The chunk
decoder bounds every size by the ABNF (decimal digits without a
leading zero, at most 4294967295) and a fixed message limit, and a
malformed chunk header closes the channel. Requests are processed
serially and answered in order (4.5, NC-11): the loop reads one
message, dispatches it, writes the reply, reads the next, so a
pipelining client's replies come back in its order. A message that is
not well-formed XML or not an `<rpc>` draws `malformed-message`
(base:1.1) or ends the session for a base:1.0 client (NC-6, NC-10);
`rpc-reply` repeats the `message-id` and every other attribute of the
`rpc` element (4.1, 4.2, NC-8); every error is an `rpc-error` with
error-type, error-tag, error-severity and, where the operation knows
them, error-app-tag, error-path, error-message and error-info, in
Appendix A's vocabulary (NC-9, NC-10).

A session holds in process memory: its id, username, peer, the
framing, its private candidate's key (opened lazily by the first
operation that names `<candidate/>`, a copy of running at that
moment), whether it holds the running lock and whether it holds its
candidate's lock, the token of a confirmed commit it issued without
persist, and its counters for `netconf-state`. On close-session the
server answers `<ok/>`, releases the locks, discards the candidate,
cancels an unconfirmed commit it issued without persist (8.4.1, NC-30)
and closes the channel (7.8, rfc6242 5, NC-22, NC-44); kill-session
does the same to the target session from another, the own session-id
being `invalid-value` (7.9, NC-23); the connection's loss does the
same without a reply (2.1, NC-3). Every session start and end,
authentication outcome, lock, unlock, commit, refused commit and
kill-session is one audit line with the session-id, the username and
the peer, never the credential (GL-22).

### The candidate NETCONF sees

The private candidate per session (ADR 0061 point 2; rfc6241 8.3.1
allows it and Junos, IOS XR and SR OS offer it): `<candidate/>` as a
source or a target names this session's copy of running, keyed
`netconf/<session-id>`, committed under the SSH username with
frontend `netconf`. A client therefore never sees another session's
edits in its candidate, which is the "specific information" 8.3.1
asks it to have, stated here, in the user guide and in
`netconf-state/datastores`. A stale candidate (running moved since it
was opened) is refused at commit with `operation-failed`,
error-app-tag `candidate-stale` and the two generations in
error-message, and kept so the client can get-config it, discard it
and edit again (GL-16: never a merged surprise, never a rebase).
discard-changes, commit, close-session, kill-session and the release
of the candidate lock discard it (8.3.4.2, 8.3.5.2, NC-27); a lock on
the candidate is granted unless it already holds uncommitted changes
(7.5's second condition, honoured literally on the private copy) and
is recorded in `netconf-state`.

### The operations

Every operation maps onto one datastore verb or one read; the
rpc-error for each refusal is Appendix A's.

| Operation | What it does | Refusals |
| --- | --- | --- |
| get-config | `<running/>`: `Datastore.Running()`; `<candidate/>`: the session's candidate (opened if absent); through `Tree.Filter` when a subtree filter is given; `EncodeXML` with defaults per with-defaults (NC-12, NC-54) | an unknown source or an xpath filter `invalid-value` (NC-37 deferred); `with-defaults` trim or report-all-tagged `invalid-value` (rfc6243 4.5.1) |
| get | the state assembly over a clone of running (`StateSource.State`, gNMI's ALL) through the filter, `config false` nodes included (rfc6241 7.7, NC-12, NC-57) | as get-config; a filter under a prefix the schema lacks selects nothing |
| edit-config | `<candidate/>`: the walker below on the session's candidate; `<running/>`: the walker inside one `Datastore.Transaction` (ADR 0061 point 4, NC-34), validated and committed whole or nothing, one generation per RPC, the osvbng options as on commit | `data-exists`, `data-missing` per operation (NC-13, NC-14); `test-option` other than the three or `error-option` other than the three `invalid-value`; the `<config>` element missing `missing-element`; an element outside the model `unknown-element` / `unknown-namespace` with error-path (NC-17); a value the type refuses `bad-element` with error-path; on running `in-use` when locked by another session (8.3.4.1), `operation-failed` with `impact-unacknowledged` and the entities in error-info, `operation-failed` with the validation errors one rpc-error each (NC-26, NC-56) |
| copy-config | running to candidate: discard and re-open (a copy of running); candidate to running: this session's commit; inline `<config>` to candidate: the candidate's tree replaced whole (`ReplaceJSON` at the root from `XMLNode.JSON`); inline to running: one `Transaction` replacing the root (NC-18) | the same source and target `invalid-value`; a source or target that is not `<candidate/>`, `<running/>` or `<config>` `invalid-value` (:startup and :url not advertised, NC-35, NC-36 n/a); running as target refused as edit-config is |
| delete-config | `<candidate/>`: the candidate discarded and re-opened empty; `<running/>`: `invalid-value`, never (7.4, NC-19) | as copy-config for other targets |
| lock | `<running/>`: `Datastore.Lock(owner)`; `<candidate/>`: the session's candidate lock | `lock-denied` with the holder's session-id in error-info when held (NC-20); `lock-denied` with session-id 0 while another session's confirmed commit is pending (7.5) or when the private candidate holds uncommitted changes |
| unlock | `Datastore.Unlock(owner)`; the candidate lock's release discards the candidate (8.3.5.2) | `operation-failed` when not held or held by another session (7.6, NC-21) |
| commit | the session's candidate through `Datastore.Commit` with the key, the principal, frontend `netconf`, the osvbng options, and the confirmed-commit parameters of the table below (NC-25, NC-26) | no candidate open `operation-failed` (nothing to commit); `in-use` when running is locked by another session or another session's confirmed commit is pending; `candidate-stale`, `impact-unacknowledged`, the validation errors as on edit-config |
| discard-changes | the candidate discarded (8.3.4.2); absent, `<ok/>` | - |
| validate | `<candidate/>`: `Datastore.Validate(key)`; `<config>`: `ValidateTree` over a tree built from the XML; `<running/>`: `<ok/>` (running is always valid, CFG-37) | one `rpc-error` per error with error-path (NC-33) |
| cancel-commit | `Datastore.CancelCommit(token)`: the session's own token without persist-id, the persist value with (8.4.4.1, NC-31) | no pending commit `operation-failed`; a persist-id that does not match `invalid-value` |
| close-session, kill-session | as in "The session" (NC-22, NC-23) | kill-session of the own session or of no session `invalid-value` |
| get-schema | the module text by identifier and optional version, from the modules the schema holds (every component's embedded text, the IETF modules, `osvbng-netconf`), format `yang` (rfc6022 3.1, NC-49) | no match `invalid-value`; `yin` `invalid-value`; several matches `operation-failed` with `data-not-unique` |
| action | `Schema.DecodeAction`, `ActionSource.Action` for the handler, the node's existence in the assembly (rfc8342 6.2), `ActionInputLexical`, the handler, the output leaves as rpc-reply children (rfc7950 7.15.2, NC-52) | two actions in one rpc `bad-element`; a path that names no action `unknown-element`; the node absent `data-missing`; no handler `operation-not-supported` |

The confirmed commit maps onto the token datastore with no change
(ADR 0061 point 5; rfc6241 8.4; NC-28 to NC-31): `<confirmed/>`
without `<persist>` sets `Confirmed` with `Timeout` from
`<confirm-timeout>` (600 s default) and a generated `ConfirmToken`
the session keeps; the confirming `<commit/>` from that session is
`Confirm(token)` when its candidate holds nothing and a `Commit` with
`Token` when it holds changes (8.4.1 "MAY introduce additional
changes"); a follow-up `<commit><confirmed/>` is a `Commit` with
`Token` and `Confirmed`; with `<persist>` the token is the persist
value, the session keeps nothing, and `<persist-id>` on any session is
the `Token` (NC-29); `<cancel-commit>` is `CancelCommit`; the issuing
session's close, kill or connection loss before confirmation cancels
unless persist was given (NC-30); a commit from another session while
one is pending is `in-use`; the restart revert is the datastore's
(CFG-40).

The osvbng commit-options capability (ADR 0061 point 6; ADR 0022,
CFG-45): `urn:v6n:osvbng:netconf:capability:commit-options:1.0` in the
hello, and the `osvbng-netconf` module augmenting `/nc:commit/nc:input`
and `/nc:edit-config/nc:input` with `acknowledge-impact` (a
leaf-list of the impact class names) and `message`, the shape
rfc6243 5 gives with-defaults. A commit, or an edit-config or
copy-config on running, carrying a disruptive change without its
class acknowledged is `operation-failed` with error-app-tag
`impact-unacknowledged` and one `<entity>` per assessment in
error-info; an unknown class name is `invalid-value`. A NETCONF
commit never acknowledges by default.

### The edit-config walker

`edit.go` applies an edit-config document to a tree (rfc6241 7.2):
the `operation` attribute at the element that carries it, inherited
by its subtree until another, `default-operation` where none is
carried (merge by default; replace; none, under which a level the
target lacks is `data-missing` and no parent is created, NC-14).
merge of a leaf is `MergeJSON` of its value at its path; merge of a
container or a list entry is its children, each under its own
operation, never the node itself first (an entry created ahead of
its children would carry the OpenConfig key mirror, and a create on
its config container would then find data that exists); an entry
whose document holds its keys alone is created as such; a list
entry's key leaves are its identity, carried by every child's path,
and are not applied as leaves. replace is `ReplaceJSON`; create is
`data-exists` when the path exists else merge; delete is
`data-missing` when absent else `Delete`; remove is `Delete`, silent
when absent (NC-13). A leaf-list element is one value: create,
delete and remove apply to the value (`DeleteValue`), not the list,
and replace of one is the value's presence. The
`test-option` (NC-15, 8.6.5.1): `test-then-set` on a candidate target
validates what an edit can validate alone, the schema's typing at edit
time (`Tree.SetLexical`, `MergeJSON` and the key rules refuse a wrong
value before it lands), and the verifiers run at validate and commit,
as Junos and SR OS do; `test-only` applies the edit to a clone and
drops it; `set` applies without the test, which here is the same as
`test-then-set` because the typing is the parser's. On a running
target every option is the `Transaction` itself. The `error-option`
(NC-16, NC-32, 8.5): `stop-on-error` applies the operations in
document order and stops at the first error with the earlier ones
applied; `rollback-on-error` applies them to a clone and swaps it in
on success, so the candidate is untouched on failure;
`continue-on-error` applies every operation it can and answers with
every error. On running the transaction fails whole, so every option
leaves running unchanged, which 7.2 permits. with-defaults' edit
rules in explicit mode (rfc6243 4.5.2, NC-55): a create of a leaf a
client set to its default is `data-exists`, a create of a leaf the
server defaults succeeds, a delete of a client-set default succeeds,
a leaf set to its default is kept; all four are what the stored tree's
explicit-node semantics give without a special case.

### The SSH listener and authentication

`ssh.go` over `golang.org/x/crypto/ssh` (rfc6242; ADR 0061 point 9):
one `net.Listener` on `-netconf-listen`, `ssh.NewServerConn` per
connection with the host key from `-netconf-host-key`,
`PasswordCallback` against the users file's `user:password` entries
(tokens do not apply to SSH), `PublicKeyCallback` against the
`authorized_keys` file named by the user under
`-netconf-authorized-keys-dir` (OpenSSH's format, parsed by
`ssh.ParseAuthorizedKey` line by line, compared by marshaled key); no
other method and no `NoClientAuth`. A session channel's `subsystem`
request named `netconf` starts the session; `shell`, `exec`,
`pty-req`, `env` and any other subsystem are refused on the channel
and logged (rfc6242 3, NC-5, NC-41, NC-45). The SSH username is the
NETCONF username unmodified; one that XML cannot carry drops the
session (NC-40). The username is the principal every generation
records, so the principal space is gNMI's (NC-4). TLS (rfc7589) and
call home (rfc8071) stay deferred (NC-64, NC-65); the listener hands a
framed connection to the session layer, so TLS is a second listener
and call home a dialer when an EMS asks.

### The two providers and the hello

`monitoring.go` serves `/netconf-state` (rfc6022; NC-48):
`capabilities` from the hello builder; `datastores` with `running`
and its global lock (`locked-by-session`, `locked-time`) and
`candidate` with the session's candidate lock; `schemas` with one
entry per module the schema holds, format `yang`, location
`NETCONF`; `sessions` from the session table (transport
`netconf-ssh`, username, source-host, login-time, in-rpcs,
in-bad-rpcs, out-rpc-errors, out-notifications); `statistics`
(netconf-start-time, in-bad-hellos, in-sessions, dropped-sessions and
the four totals). `library.go` serves `/yang-library` (rfc8525;
NC-46, NC-47): one module-set `complete` with every module, its
revision, namespace, features (ietf-netconf's five) and deviations
(ietf-netconf-monitoring's `osvbng-netconf`), one schema `complete`,
the datastores `running`, `candidate` and `operational` on it,
`content-id` a hash of the sorted modules and revisions; and the
deprecated `/modules-state` with the same list and `module-set-id`
the same hash, for legacy clients. Both are `config false` trees
behind `Registration.State`, readable over gNMI too for free. The
hello advertises base:1.0 and 1.1, writable-running, candidate,
confirmed-commit:1.1, rollback-on-error, validate:1.1,
`with-defaults:1.0?basic-mode=explicit&also-supported=report-all`,
`yang-library:1.0?revision=2019-01-04&module-set-id=<hash>`,
`ietf-netconf-monitoring` with its revision, the osvbng commit-options
URI, and every module as `<namespace>?module=<name>&revision=<date>`
with `&features=` and `&deviations=` where they apply (rfc6020 5.6.4
kept by rfc7950 5.6.4; NC-2, NC-46); not startup, url, xpath,
yang-library:1.1 or ietf-netconf-nmda. notification:1.0 and
interleave:1.0 joined the set with publication (below).

### Publication (vbng #448)

The problem: TR-459 R-62 (state publication in XML via NETCONF, MUST)
and R-61's NETCONF path (a configurable cadence or on change) are
open, and an EMS that subscribes to a BNG's events and state over
NETCONF, as every EMS alarm feed and change tracker does, gets nothing
from an osvbng. ADR 0061 point 12 decided both rfc5277 with rfc6470's
events and rfc8641 YANG-push over rfc8640, on one subscription
abstraction shared with gNMI Subscribe; research/netconf.md's
addendum ("Addendum: publication") records the spec reading (NC-70
to NC-79) and every choice; this section is the build. The texts are
rfc5277, 6470, 8639, 8640, 8641, 8072 and 7950 7.16, read from
`research/specs/rfc/`.

**The shared package, `internal/cp/subscription`.** What
`gnmi/subscribe.go` did in one function becomes three types both
frontends import and neither owns (the addendum, "The shared
subscription abstraction"): `Hub` (one per CP, built on the bus,
fans `Event{Commit, Prefix}` to every registered stream, which holds
one trigger a prefix and never drops one, OS-35, osvbng #866),
`Stream` (the terms: `Paths`, `OnChange`, `Sample` with `Anchor`,
`Heartbeat`, `Dampening`, `Stop`, an `Assemble` func and a `Sink`;
`Run` takes the first view, calls `Initial`, registers, and loops:
a commit re-reads and diffs the whole view, a state change re-reads
the narrower of the event's prefix and each subscribed path, diffs
and grafts; under a dampening period every trigger's changes are
accumulated by path with the last operation and emitted once at the
period's end with the values then in effect; the sample tick is
anchored; the stop time ends the loop) and `Sink` (`Initial`,
`Changed`, `Sampled`, `Heartbeat`). gNMI keeps its request parsing,
want resolution, the TARGET_DEFINED counter split, suppress_redundant,
sync_response, the Recv goroutine and its encoders in a sink of its
own; its behaviour is unchanged (suites 28 and 26).

**The modules.** `internal/cp/netconf/yang` gains
ietf-netconf-notifications (rfc6470), ietf-subscribed-notifications
(rfc8639) with features `encode-xml` and `subtree`, ietf-yang-push
(rfc8641) with `on-change`, ietf-yang-patch (rfc8072), rfc5277's
`notifications` and `nc-notifications` (the create-subscription rpc
and the `/netconf/streams` tree, served by a provider: an rfc5277
client's discovery, and libnetconf2 crashes without them listed, the
addendum's first choice), and as import-only (`config.Module.ImportOnly`, new: parsed for types,
identities, groupings and extensions, kept for get-schema, no data
node in the tree) ietf-restconf, ietf-interfaces, ietf-ip,
ietf-netconf-acm, ietf-network-instance and ietf-yang-schema-mount,
which the two subscription modules import. osvbng-netconf deviates
`/sn:filters` to config false (empty; the rpc inputs' leafrefs keep
their target, libyang refuses a dangling one), `/sn:subscriptions` to config false and
the by-reference cases and the two anydata filter leaves under it
not-supported, and augments netconf-config-change's `changed-by` with
`leaf frontend`. The loader accepts `must` and `when` in a
`Standard` module. The library lists import-only modules from the
flag (the hand-kept map goes); the hello carries the two
capabilities, every module with its features and deviations.

**The NETCONF event stream (`netconf/events.go`).** The server's own
record stream, fanned to the stream subscriptions (rfc5277 and
rfc8639 stream kind) of every session through each one's subtree
filter (`netconf/match.go`, rfc6241 6 as a boolean over the record's
elements, rfc5277 3.6): netconf-config-change from the
`config.committed` event's generation (`Datastore.Generation(n)`:
changed-by from the recorded lock owner, the edits from `Changes` and
`Staged` as instance-identifiers with `operation` create, replace or
delete, the frontend in the augment; the addendum's "The
netconf-config-change event's shape"), netconf-session-start and
-end from the session table (termination-reason from the way the
session ended, killed-by on kill-session), netconf-confirmed-commit
from the datastore's new confirm events, netconf-capability-change
never (no trigger exists). Each record is one `notification` element
with eventTime (rfc5277 4, rfc7950 7.16.2), written to the session
under the framer's write lock so a stream goroutine and the reply
writer never interleave bytes; one goroutine per subscription keeps
its order (rfc8639 2.1).

**The datastore's additions.** `Generation.LockOwner` and
`lock_owner` on `events.ConfigCommitted`; an `onConfirm` hook
published by the config component as `osvbng:events:config:confirm`
with `events.ConfirmedCommit` (START, EXTEND, COMPLETE, CANCEL,
TIMEOUT; generation, principal, frontend, lock owner, timeout
seconds), fired by `commitTree` (a confirmed commit opening a pending
one, a follow-up extending it, the confirming commit), `Confirm`,
`SetTimeout`, `CancelCommit` and `expire`.

**The operations (`netconf/subscribe.go`).**

| Operation | What it does | Refusals |
| --- | --- | --- |
| create-subscription (rfc5277 2.1.1) | stream NETCONF (default), an optional subtree filter over the records; the session's kind becomes rfc5277; `<ok/>`, then records as they arise; one goroutine per subscription | an unknown stream `bad-element` (stream); an xpath filter `invalid-value` (NC-37); startTime `operation-failed` (replay not supported); stopTime without startTime `missing-element` naming startTime; a second create-subscription `operation-failed` (6.5); on an rfc8639 session `operation-not-supported` (rfc8640 3) |
| establish-subscription (rfc8639 2.4.2; rfc8641 4.4.1) | target stream (NETCONF, an optional `stream-subtree-filter`) or datastore (`ds:operational` or `ds:running`, an optional `datastore-subtree-filter`, the trigger `periodic` with period and anchor-time or `on-change` with dampening-period, sync-on-start and excluded-change); stop-time; encoding absent or `encode-xml`; the id (a counter from 1 per process life) in the reply, the stream started after the reply is written (2.6); the session's kind becomes rfc8639 | on an rfc5277 session `operation-not-supported`; an unknown stream or a datastore not subscribable `invalid-value` with app-tag `datastore-not-subscribable`; `encode-json` `invalid-value` `encoding-unsupported`; a filter that does not parse `invalid-value` `filter-unsupported` with `filter-failure-hint` in the yang-data, a referenced filter (`stream-filter-name`, `selection-filter-ref`) `filter-unsupported` too; a period under the floor `invalid-value` `period-unsupported` with `period-hint`; a stop-time not in the future `invalid-value`; a missing trigger `missing-element`; a feature-gated parameter (replay-start-time, dscp, weighting, dependency, the xpath filters) `unknown-element` |
| modify-subscription (rfc8639 2.4.3; rfc8641 4.4.2) | the filter, stop-time, period and anchor-time or dampening-period of this session's subscription; unlisted parameters unchanged; the stream restarted on the new terms after the reply, the id kept | another session's or an unknown id `invalid-value` `no-such-subscription`; the refusals of establish for the new terms |
| delete-subscription (2.4.4) | this session's subscription ends; `<ok/>`; nothing more is sent | as modify |
| kill-subscription (2.4.5) | any session's dynamic subscription ends after `subscription-terminated` (reason `no-such-subscription`, 2.7.3) is sent to its receiver | an unknown id `invalid-value` `no-such-subscription` |
| resync-subscription (rfc8641 4.4.4) | this session's on-change subscription sends a push-update and resets its patch counter | a periodic subscription `operation-not-supported` `on-change-sync-unsupported`; an unknown or another session's id `invalid-value` `no-such-subscription-resync` |

The errors are error-type application, the error-tag of rfc8640 7's
table, error-app-tag `module:identity`, and the yang-data in
error-info only when a hint rides with it (the reason is in the
app-tag). `rpcError` gains a raw error-info body for the yang-data.

**The records of a datastore subscription (`netconf/push.go`).** A
periodic subscription's `Sampled` is a push-update: `id` and
`datastore-contents` holding the filtered view encoded as get
encodes it (running: the configuration; operational: the assembly);
empty when nothing is selected (rfc8641 3.9). An on-change
subscription's `Initial` is a push-update when sync-on-start is true
and nothing when false; its `Changed` is a push-change-update: `id`
and `datastore-changes/yang-patch` with `patch-id` a counter from 0
(reset by every push-update), one `edit` per change with `edit-id`,
`operation` create, replace or delete from the diff's three
operations, `target` the rfc8040 3.5.3 data resource identifier
(`/module:node/list=key1,key2`, percent-encoded), and `value` the
node encoded from the fresh view for create and replace; changes
under a `counters` container are omitted (the 3.10 convention) and
the excluded-change types dropped; an empty patch is not sent. The
`yang-patch` container and its children are in ietf-yang-push's
namespace (rfc7950 7.13: a used grouping takes the using module's
namespace).

**The session.** `session.kind` (none, rfc5277, rfc8639) and
`session.subs` (id to subscription); `end` cancels every
subscription's context before the channel closes and the subscription
leaves the server table (rfc8640 5); `dispatch` returns an `after`
closure the loop runs once the reply is written, for the RPCs that
start a stream (rfc8639 2.6). `/netconf-state` counts
out-notifications per session and in the statistics.

**The providers (`netconf/monitoring.go`).** `/streams/stream[NETCONF]`
with its description (rfc8639 3.1) and `/netconf/streams/stream[NETCONF]`
with `replaySupport` false (rfc5277 3.4); `/subscriptions/subscription[id]`
for every live dynamic subscription with its stream or datastore,
trigger, encoding, stop-time and one receiver (`session-<id>`, state
active, sent-event-records and excluded-event-records) (3.3, 2.8).

**Audit.** One Info line per notification written (`netconf
notification`: session_id, subscription_id, event) and one per
establish, modify, delete, kill and resync as for every operation.

**The lab (tests/35-netconf-notifications).** The 34 topology.
`tests/lib/netconf.py` grows `netconf_create_subscription`,
`netconf_take_notification` (ncclient's queue, every notification the
session receives), `netconf_establish` (a raw establish-subscription
built from keyword arguments through `dispatch`), `netconf_modify`,
`netconf_delete_subscription`, `netconf_kill_subscription`,
`netconf_resync`, with a per-session queue of the notifications a
take looked past (the records of two bus topics reach a session in
no fixed order); `Start Netopeer2 Subscribed` runs netopeer2-cli in
the background from a shell script that feeds it one command at a
time (connect, forty seconds for its get-schema of every module, the
subscribe or establish-push, a hold, disconnect; a pipe fed whole is
read whole), `subscribe` writing to its `--out` file and
`establish-push` to stdout (the cli cannot write push-updates to a
file), so both see the events of the case (the image's verbs as the
addendum lists them). The ten cases are the
issue's: "A Create-Subscription Carries Netconf-Config-Change For A
gNMI Commit", "Session Start And End Events Name The Session", "A
Confirmed Commit Event Carries Its Timeout And The Revert", "A
Periodic Push Carries The Subscribers Tree At Its Cadence", "An
On-Change Push Carries One Session's Arrival As A Patch", "Dampening
Coalesces A Storm", "A Second Kind On One Session Is
Operation-Not-Supported", "The Subscription Ends With Its Session",
"A Slow Subscriber Drops A Batch And Not The CP", "A CP Restart Ends
Every Subscription And The EMS Re-Subscribes" (rule 10). Suites 28,
26, 34, 03 and 21 stay green beside it.

### The lab (tests/34-netconf)

One CP with one UP and bngblaster (the 28 topology) and a
`netopeer2-cli` node (the `sysrepo/netopeer2` image); the CP serves
gNMI on loopback for the suite's reads and NETCONF on its management
address with a host key the suite generates per run
(`tests/lib/lab-ssh.sh`: the host key, a client key for the key user,
the authorized-keys directory), the users file of tests/27 and the
keys directory bound in. ncclient 0.7.1 is pinned in tests/rf-run.sh's
venv beside robotframework and driven through
`tests/lib/netconf.py`, a Robot keyword library whose keywords
connect with the host key trusted (never `hostkey_verify=False`),
lock, edit, validate, commit with every confirmed-commit parameter,
get and get-config with a subtree filter, get-schema, dispatch a raw
rpc for `<action>`, kill a session and read the hello's
capabilities; every assertion is a Robot case over the XML it
returns. netopeer2-cli proves the hello and chunked framing against
a second implementation and key authentication (its scripted mode has
no password path). The twenty cases are the ones research/netconf.md
"Exit" names, including "A CP Restart Under An Open Session Drops The
Lock, The Candidate And The Unconfirmed Commit" (rule 10) and "Lock,
Edit-Config, Validate, Commit And Unlock Create A Circuit The UP
Programs" (the EMS flow, the UP's circuit observed as tests/27
observes it). Suites 26, 27 and 28 (the gNMI listener and the CLI's
verbs, which the lock touches), 03 and 21 stay green beside it.

### Resilience (rule 10) and no-lock-in (rule 9)

A session's candidate, locks and unconfirmed token are the memory of
the instance it connected to and die with it: rfc6241 2.1's connection
termination releases the locks and the candidate, 8.4.1's reboot
revert is CFG-40's restore, and the EMS reconnects to the Service and
sees a new session-id; generations persist as every frontend's do. The
backup replica (vbng #276) serves the same running and no other
instance's candidate or lock until candidates move to Redis, the day
"Open items" already names. There is no NETCONF-specific HA path. A
second access protocol, a second transport and a non-VPP UP touch
nothing here: the frontend encodes whatever the components register
and has no protocol or transport vocabulary. The only policy it
carries is the specification's: port 830, the 600 s default, explicit
mode, the private candidate, each advertised in the hello and
documented; no lock timeout, idle timeout or candidate lifetime is
invented. A third frontend (RESTCONF, NC-66) is the same imports with
HTTP in place of SSH.

### Ledger mapping (NC-1 to NC-34, NC-38, NC-40 to NC-50, NC-52, NC-54 to NC-58; CFG-4, OS-3)

| Id | Where | Test |
| --- | --- | --- |
| NC-1 | `netconf/session.go` (the session table, one loop per channel) | `TestOperations` (two sessions); tests/34 "Netconf-State Lists The Session And Its Lock" |
| NC-2 | `netconf/session.go` capabilities (URIs, the client's unknown ones ignored) | `TestHelloAndFraming`; tests/34 "The Hello Advertises The Capabilities And The Modules" |
| NC-3 | `netconf/session.go` end (locks, candidate and token released on the channel's loss) | `TestOperations` (a dropped connection), `TestSessionOverPipe`; tests/34 "A CP Restart Under An Open Session Drops The Lock, The Candidate And The Unconfirmed Commit" |
| NC-4 | `netconf/ssh.go` (the username as principal), `users/users.go` | `TestSubsystemAndAuth`; tests/34 "A Password User And A Key User Log In And A Wrong Password Is Refused" |
| NC-5 | `netconf/ssh.go` | `TestSubsystemAndAuth`; tests/34 "A Shell Request Is Refused On The NETCONF Port" |
| NC-6 | `netconf/rpc.go` parse (malformed-message, the base:1.0 close) | `TestErrors` |
| NC-7 | `config/xml.go` DecodeXML (a DTD refused) | `TestDecodeXML` |
| NC-8 | `netconf/rpc.go` reply (message-id and every attribute repeated) | `TestHelloAndFraming` |
| NC-9 | `netconf/rpc.go` rpcError | `TestErrors` |
| NC-10 | `netconf/rpc.go` (Appendix A's tags, error-info per tag) | `TestErrors` |
| NC-11 | `netconf/session.go` loop (serial, in order) | `TestOperations` (pipelined requests) |
| NC-12 | `netconf/operations.go` get, get-config | `TestOperations`; tests/34 "Get-Config Of Running Equals The gNMI Tree", "Get Returns The Subscribers With Their State" |
| NC-13 | `netconf/edit.go` (the five operations) | `TestOperations`, `TestValidateAndEdgeCases`; tests/34 "Edit-Config On Running Is One Generation" |
| NC-14 | `netconf/edit.go` default-operation | `TestOperations`, `TestValidateAndEdgeCases` |
| NC-15 | `netconf/edit.go` test-option | `TestOperations`, `TestValidateAndEdgeCases` |
| NC-16 | `netconf/edit.go` error-option | `TestOperations`, `TestValidateAndEdgeCases` |
| NC-17 | `config/xml.go` DecodeXML (namespace per module, the model's constraints at merge) | `TestDecodeXML`, `TestOperations` |
| NC-18 | `netconf/operations.go` copyConfig | `TestOperations` |
| NC-19 | `netconf/operations.go` deleteConfig | `TestOperations` |
| NC-20 | `config/datastore.go` Lock, commitTree; `netconf/operations.go` lock | `TestLockBlocksEveryCommit`, `TestLockRefusedWhilePending`, `TestOperations`, `gnmi.TestSetRefusedUnderNetconfLock`; tests/34 "A Second Session Is Refused The Lock And Its gNMI Set Is Refused Too" |
| NC-21 | `config/datastore.go` Unlock; `netconf/operations.go` unlock | `TestLockBlocksEveryCommit`, `TestOperations` |
| NC-22 | `netconf/session.go` closeSession | `TestOperations` |
| NC-23 | `netconf/session.go` killSession | `TestOperations`, `TestConfirmedCommit` |
| NC-24 | `netconf/session.go` hello | `TestHelloAndFraming`; tests/34 "The Hello Advertises The Capabilities And The Modules" |
| NC-25 | `netconf/session.go` candidate (lazy open, `Enter(key)`) | `TestCandidateKeyAndPrincipal`, `TestOperations`; tests/34 "Lock, Edit-Config, Validate, Commit And Unlock Create A Circuit The UP Programs" |
| NC-26 | `config/datastore.go` commitTree; `netconf/operations.go` commit (in-use) | `TestOperations`; tests/34 "A Stale Candidate Is Refused At Commit And Kept" |
| NC-27 | `netconf/operations.go` unlock (the candidate lock's release discards) | `TestOperations` |
| NC-28 | `netconf/operations.go` commit (confirmed, confirm-timeout, the follow-up) | `TestConfirmedCommit`; tests/34 "A Confirmed Commit Reverts On Timeout And Is Kept When Confirmed" |
| NC-29 | `netconf/operations.go` commit (persist, persist-id) | `TestConfirmedCommit`; tests/34 "A Confirmed Commit With Persist Is Confirmed From Another Session And Cancelled From A Third" |
| NC-30 | `netconf/session.go` end (CancelCommit without persist); `config/datastore.go` Open (CFG-40) | `TestConfirmedCommit`; tests/34 "A Confirmed Commit Reverts When Its Session Closes", "A CP Restart Under An Open Session Drops The Lock, The Candidate And The Unconfirmed Commit" |
| NC-31 | `netconf/operations.go` cancelCommit | `TestConfirmedCommit`; tests/34 "A Confirmed Commit With Persist Is Confirmed From Another Session And Cancelled From A Third" |
| NC-32 | `netconf/edit.go` rollback-on-error | `TestOperations` |
| NC-33 | `netconf/operations.go` validate; `config/datastore.go` ValidateTree | `TestValidateTree`, `TestValidateAndEdgeCases` |
| NC-34 | `netconf/edit.go` on running (one Transaction) | `TestOperations`; tests/34 "Edit-Config On Running Is One Generation" |
| NC-38 | `config/filter.go` | `TestSubtreeFilter`; tests/34 "A Subtree Filter Selects One Circuit" |
| NC-40 | `netconf/ssh.go` (the username, the XML check) | `TestSubsystemAndAuth`, `TestValidateAndEdgeCases` (xmlSafe) |
| NC-41 | `cmd/osvbng-cp/main.go` `-netconf-listen` default `:830`; `netconf/ssh.go` | `TestSubsystemAndAuth`, `cmd/osvbng-cp TestNetconfListenerWiring`; tests/34 (every case connects to 830) |
| NC-42 | `netconf/framing.go`, `netconf/session.go` hello | `TestHelloAndFraming`; tests/34 "The Hello Advertises The Capabilities And The Modules" (netopeer2-cli chunked) |
| NC-43 | `netconf/framing.go` chunked decoder | `TestHelloAndFraming`, `TestValidateAndEdgeCases` (partial headers) |
| NC-44 | `netconf/session.go` closeSession | `TestOperations` |
| NC-45 | `netconf/ssh.go` (the host key, the client authenticated before the hello) | `TestSubsystemAndAuth`; tests/34 "A Password User And A Key User Log In And A Wrong Password Is Refused" |
| NC-46 | `netconf/library.go`, `netconf/session.go` hello (yang-library:1.0) | `TestMonitoringAndLibrary`, `TestHelloAndFraming` |
| NC-47 | `netconf/library.go` (content-id, module-set-id, modules-state) | `TestMonitoringAndLibrary` |
| NC-48 | `netconf/monitoring.go` | `TestMonitoringAndLibrary`; tests/34 "Netconf-State Lists The Session And Its Lock" |
| NC-49 | `netconf/operations.go` getSchema | `TestMonitoringAndLibrary`; tests/34 "Get-Schema Returns The Module An EMS Can Load" |
| NC-50 | `config/xml.go` EncodeXML, DecodeXML | `TestEncodeXML`, `TestDecodeXML`; tests/34 "Get-Config Of Running Equals The gNMI Tree" |
| NC-52 | `config/xml.go` DecodeAction, `config/action.go` ActionInputLexical, `netconf/action.go` | `TestActions`; tests/34 "A Clear Action Over NETCONF Ends The Session" |
| NC-54 | `netconf/operations.go` withDefaults and render, `config/xml.go` WithDefaults | `TestOperations`, `TestEncodeXML` |
| NC-55 | `netconf/edit.go` create and delete on defaulted leaves | `TestOperations` |
| NC-56 | the whole frontend over `Datastore` | tests/34 "Lock, Edit-Config, Validate, Commit And Unlock Create A Circuit The UP Programs", "A Disruptive Commit Needs Its Acknowledgement" |
| NC-57 | `netconf/operations.go` get over `StateSource` | tests/34 "Get Returns The Subscribers With Their State" |
| NC-58 | the netconf component | tests/34 (the suite) |
| CFG-4 | the netconf component (retrieval and configuration; publication is the second issue) | tests/34 |
| OS-3 | `netconf/operations.go` get (the retrieval half; publication, vbng #448, below) | tests/34 "Get Returns The Subscribers With Their State" |

Publication (vbng #448; NC-59, NC-62, NC-63, NC-67, NC-70 to NC-79;
CFG-3; OS-3's publication half):

| Id | Where | Test |
| --- | --- | --- |
| NC-59 | `subscription/stream.go` (the cadence and the change trigger), `netconf/push.go` | `TestPeriodicPush`, `TestOnChangePush`; tests/35 "A Periodic Push Carries The Subscribers Tree At Its Cadence", "An On-Change Push Carries One Session's Arrival As A Patch" |
| NC-62 | `netconf/subscribe.go` createSubscription, `netconf/session.go` (close-session and every operation on a subscribed session), `netconf/events.go` (XML, the NETCONF stream) | `TestCreateSubscriptionAndBaseEvents`; tests/35 "A Create-Subscription Carries Netconf-Config-Change For A gNMI Commit" |
| NC-63 | `netconf/subscribe.go` (encode-xml, the stream, one kind per session, the session's subscriptions), `netconf/session.go` end, `netconf/rpc.go` (the yang-data error-info) | `TestOneKindPerSession`, `TestSubscriptionDiesWithSession`, `TestEstablishModifyDeleteKill`; tests/35 "A Second Kind On One Session Is Operation-Not-Supported", "The Subscription Ends With Its Session" |
| NC-67 | `netconf/events.go` (the five records) | `TestCreateSubscriptionAndBaseEvents`; tests/35 "Session Start And End Events Name The Session", "A Confirmed Commit Event Carries Its Timeout And The Revert" |
| NC-70 | `netconf/subscribe.go` createSubscription, `netconf/match.go` | `TestCreateSubscriptionAndBaseEvents`, `TestStreamFilterMatch` |
| NC-71 | `netconf/events.go` notification, `netconf/push.go` | `TestCreateSubscriptionAndBaseEvents`, `TestPeriodicPush`; tests/35 (every case reads the element) |
| NC-72 | `netconf/session.go` (the loop serves requests while streams write under the framer's lock), the hello's interleave:1.0 | `TestCreateSubscriptionAndBaseEvents` (a get on the subscribed session); tests/35 "A Create-Subscription Carries Netconf-Config-Change For A gNMI Commit" (the subscribed session keeps operating) |
| NC-73 | `netconf/events.go` (config-change from the generation and the lock owner, session-start and -end, confirmed-commit from the confirm events), `config/datastore.go` (LockOwner, the confirm hook) | `TestCreateSubscriptionAndBaseEvents`, `config.TestGenerationRecordsLockOwner`, `config.TestConfirmedCommitEvents`; tests/35 "Session Start And End Events Name The Session", "A Confirmed Commit Event Carries Its Timeout And The Revert" |
| NC-74 | `netconf/subscribe.go` establish, modify, delete, kill (the after-reply start) | `TestEstablishModifyDeleteKill`; tests/35 "The Subscription Ends With Its Session" (netopeer2-cli's establish-push) |
| NC-75 | `netconf/subscribe.go` refusals, `netconf/rpc.go` errorInfo | `TestEstablishModifyDeleteKill`, `TestPeriodicPush` (period-hint) |
| NC-76 | `netconf/subscribe.go` kill (subscription-terminated), `netconf/monitoring.go` streams and subscriptions, `netconf/modules.go` features | `TestEstablishModifyDeleteKill`, `TestSubscriptionsProvider` |
| NC-77 | `subscription/stream.go` (anchor, dampening), `netconf/push.go` (push-update, the patch, counters omitted, excluded-change, sync-on-start) | `subscription.TestStreamDampeningCoalesces`, `TestPeriodicPush`, `TestOnChangePush`; tests/35 "Dampening Coalesces A Storm" |
| NC-78 | `netconf/subscribe.go` modify and resync | `TestEstablishModifyDeleteKill`, `TestOnChangePush` (resync) |
| NC-79 | `subscription/hub.go` (one trigger waits a prefix), `subscription/stream.go` (one goroutine, a tick it is late for skipped), `netconf/push.go` (the empty push-update) | `subscription.TestEveryEntryOfAWaveReachesASlowStream`, `TestPeriodicPush`; tests/35 "A Slow Subscriber Drops A Batch And Not The CP" |
| CFG-3 | gNMI Subscribe (`gnmi/subscribe.go` over the shared package) and the netconf publication | gNMI's subscribe tests, tests/28; tests/35 |
| OS-3 (publication) | `netconf/push.go` | tests/35 "A Periodic Push Carries The Subscribers Tree At Its Cadence" |

## Testing

- Schema: every module loads, every extension resolves, every leaf
  with a validator has a validator test.
- Datastore: transaction semantics as unit tests with a memory
  persistence; commit atomicity under a failing verifier; confirmed
  commit timer; rollback produces a new generation equal to the old
  tree.
- Reconcilers: table tests of observed plus committed into expected
  applies, for each component; a drift test that mutates live state
  behind the component's back and asserts the resync repairs it.
- Convergence: the compose rig (`make up`) commits a change over gNMI
  and asserts every component reports the generation; the layer-3 lab
  asserts the UP reflects it.

## Migration of current code

1. `config` component with schema loading, memory persistence and the
   transaction API; `main` registers it, nothing else changes.
2. `osvbng-types`, `osvbng-extensions`, and the first product module:
   `access` (dataplane ports, attachment circuits) and
   `network-instances`, replacing the SCi fixtures the compose rig
   feeds today. sci-render becomes the first reconciler.
3. gNMI frontend with Capabilities, Get and Set; the compose rig
   drives config over gnmic instead of fixtures.
4. ipam and ipoe modules and reconcilers as they are re-cast into
   components (ADR 0016 migration steps 1 and 2 happen together with
   this).
5. Cluster persistence (one Secret per generation) and the seed, ADR
   0050; the file persistence of step 2 stays for the compose rig and
   the containerlab suites.
6. Subscribe ON_CHANGE and SAMPLE, applied-generation reporting, the
   convergence assertion in the rig. Done with step 7's first issue
   (vbng #227, design/operational-state.md): `system/components` and
   `system/state/converged` over gNMI, the rig reading them.

## Open items

- Per-principal candidates versus one shared candidate with locking:
  per-principal is chosen above and confirmed for the CLI on
  2026-11-11 (research/gnmi-listener.md Options 4: the same
  principal's second Enter refused, two principals conflicting at
  commit); revisit if the controller wants a shared staging area. A
  candidate is one CP instance's memory with no timeout (Options 5);
  a second replica (#276) is the day candidates move to Redis.
- Which BBF YANG modules are worth mirroring in shape for the access
  tree, if any; decided when the `access` module is written.
- History retention: decided, 50 by default, a chart value (ADR 0050
  point 2).
