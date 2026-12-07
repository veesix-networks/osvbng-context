# ADR 0019 - Configuration is a YANG datastore with transactional commits and observed-state reconcilers

- Status: Accepted; amended by ADR 0050 (persistence is one Secret per generation, not one custom resource per instance) and by ADR 0061 (the NETCONF frontend the Frontends bullet schedules at M2 is a Go frontend over this datastore; the alternatives entry on sysrepo and netopeer2, "revisited at M2", is decided there: rejected)
- Date: 2026-10-16
- Deciders: Brandon

## Context

The CP needs one source of configuration truth that operators and a
central controller drive over standard protocols, that supports
rollback, and whose intent provably matches the running in-memory
state of every component and of the UP.

TR-459 section 5.3 requires YANG-modeled transactional configuration
and operational state on the Mi (R-57, R-58, R-61), NETCONF for state
retrieval and publication (R-59, R-62) and NETCONF on the DBNG-CP for
EMS integration (R-76). RESTCONF is SHOULD (R-60, R-63, R-77). The
Mi data models themselves are left for future study in the spec.

ADR 0006 chose gNMI and NETCONF/YANG for the Mi and kept the SCi as the
protobuf contract. ADR 0011 scoped operator config out of the journal
as "versioned, small, separate". Neither said where the datastore
lives or how a commit becomes running state.

Prior art studied (`research/config-model-prior-art.md`): Cilium's
BGP control plane (Apache-2.0) keeps intent in Kubernetes objects,
derives per-node config in the operator, and reconciles in the agent
with priority-ordered reconcilers, a coalescing signal channel and
exponential backoff. Each reconciler diffs desired against its own
last-applied cache, not against the live router, so drift inside the
router is invisible to it. Model-driven network operating systems
settle the other half of the problem the same way: one schema
assembled from feature-owned YANG modules, and one candidate-and-
commit transaction that every management interface goes through.

The osvbng UP agent already reconciles SCi desired state against observed
dataplane state with epochs and restart detection (PRs 43 and 47).
That is the stronger pattern, and it is the one the CP adopts for its
own configuration.

## Decision

**One config component owns the datastore. The schema is assembled
from YANG modules each component owns. Every northbound is a frontend
over the same transaction. Committed configuration is realized by
per-component reconcilers that diff desired state against observed
state, and an instance is converged only when every component reports
the running generation applied with an empty diff.**

- **Schema assembly.** Each component embeds its YANG modules and
  registers them with the config component at construction. goyang
  parses and merges them into one schema at startup; a module that
  fails to load fails startup. One shared types module, one
  extensions module holding the minimum set (a validator hook, a
  one-line help, a sensitive marker). The assembled schema is this
  product's Mi data model, under an osvbng namespace; BBF models are
  consulted where they exist and never copied blind.
- **Datastore and transactions.** Candidate and running are both
  schema-valid trees. A transaction is enter, edit by path, validate,
  commit or discard. Validation is schema first, then every affected
  component's verifier against the whole candidate, before anything
  is applied. A commit is atomic and receives a monotonically
  increasing config generation. Rollback is a new commit of an earlier
  generation's tree: components carry no undo logic, only forward
  reconcile. Confirmed commit (automatic rollback unless confirmed
  within a timer) is a datastore feature available to every frontend,
  because a BNG config error can cut the operator's own path.
- **Persistence.** Committed generations persist outside the CP
  process where every CP replica sees them, as a Kubernetes custom
  resource holding the running tree and a retained history. This is
  the same posture as ADR 0011's Leases: a vanilla API the CP already
  depends on, GitOps-friendly, and readable by the controller. Config
  holds operator intent only, never per-subscriber records, so the
  object size limit is not reached in practice; if a tree ever
  approaches it, the split is per-component resources, decided then.
- **Frontends.** gNMI first: Capabilities, Get, Set, Subscribe with
  ON_CHANGE and SAMPLE, honoring the path target field so a controller
  addresses instances, with token and TLS authentication. An internal
  gRPC config service mirrors the transaction verbs for the CLI and
  the controller. NETCONF (R-76, a MUST) is a later frontend over the
  same datastore, scheduled at M2 and not before, and the gap is
  recorded until then. RESTCONF is deferred. No frontend bypasses the
  transaction; the CLI is a frontend, not a second config path.
- **Realization.** A commit publishes a `config.committed` event with
  its generation on the bus (ADR 0016). Each component runs its
  reconcilers in priority order against the committed tree. A
  reconciler observes its live state (and, for dataplane-facing
  items, the UP's reported state over the SCi) and applies the diff.
  Signals coalesce into one pending run, failures retry with backoff,
  and a periodic resync runs the same reconcile with no signal so
  drift is repaired without an operator noticing it first. The SCi
  desired-state rendering of ADR 0015 becomes a reconciler of this
  tree; the UP agent's convergent reconcile is unchanged.
- **Operational state.** Config-false YANG trees are owned by the same
  components, fed from component state, the journal, Redis and the
  UP's StatusReport and StatsQuery, and served by gNMI Get and
  Subscribe. Every component reports the config generation it has
  applied, so "intent matches running" is observable, not assumed.

## Consequences

- A config component and a gNMI frontend land before M1 protocol
  breadth. Every component gains a YANG module, a verifier and
  reconcilers: ceremony paid once, at construction time.
- The CLI becomes a thin frontend. There is no second configuration
  path to keep consistent.
- The CP chart gains a custom resource definition for config
  persistence. Redis stays rebuildable runtime state (ADR 0016) and
  the journal stays per-shard subscriber state (ADR 0011); neither
  holds configuration.
- NETCONF is deferred to M2. Until then TR-459 R-76 is an open MUST,
  recorded in the contract status, not hidden.
- ADR 0006 is amended on ordering: gNMI first, NETCONF at M2. ADR
  0011's "separate concern" for operator config is this ADR.
- Detailed mechanics, interfaces and the migration of current code:
  `design/cp-config-and-reconcile.md`.

## Alternatives considered

- **Plain config files on a volume:** rejected. No transactions, no
  multi-replica visibility, no controller path.
- **Kubernetes custom resources as the only northbound, Cilium style:**
  rejected. TR-459 and the controller need gNMI and NETCONF; custom
  resources are the persistence behind the datastore, not the API.
- **gNMI on the SCi:** rejected in ADR 0006; the rationale stands.
- **Reconcile against a last-applied cache (Cilium):** rejected. It
  hides drift and restart gaps; observed state is the point of the
  exercise.
- **Adopt a NETCONF/YANG stack such as sysrepo and netopeer2:**
  rejected for now. A C dependency and a second datastore outside the
  component model. Revisited at M2 when NETCONF is scheduled, against
  a Go implementation over our own datastore.
