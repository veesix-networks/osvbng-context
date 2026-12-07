# ADR 0030 - YANG modeling strategy: OpenConfig structure, TR-459 vocabulary, profiles, v6n roots

- Status: Accepted (2026-10-17, Brandon: "1. yes I agree" to the native OpenConfig structure)
- Date: 2026-10-17
- Deciders: Brandon

## Context

The CP's YANG modules are the datastore schema, the gNMI surface,
the reconciler contract and the operational state tree at once (ADR
0019). Three modules exist (system, access, network-instances),
written one at a time in an IETF-ish shape: lists directly under a
container, lowercase enums, a choice for the core interface kind, no
operational state yet. Step 3 adds the subscriber management modules
and every later step adds protocols, transports and services. Shape
chosen now is shape every later module lands in, and a change of
shape later moves every path a controller, a lab suite and a
reconciler knows. Brandon also intends to propose an open BNG and
subscriber management model to OpenConfig, which has none, carved
out of ours rather than written twice. research/yang-modeling.md
read RFC 8407 and 8342, the OpenConfig style guide and models, BBF
TR-383's subscriber and sub-interface modules, Nokia, Cisco and
Juniper's subscriber configuration, and v0's config structs, and
recorded a requirement ledger (YM-1 to YM-24). This ADR decides.

## Decision

**The v6n modules adopt OpenConfig's structural conventions
natively, speak TR-459's vocabulary, reach subscriber configuration
only through named profiles, and sit under a fixed set of roots of
which `user-planes`, placement and impact classes are ours alone.**

1. **Structure (YM-10 to YM-15).** Every list is wrapped in a
   container holding nothing else; every data-bearing container has
   a `config` container and a `config false` `state` container, the
   state container re-exporting the config leaves and adding the
   operational ones; a list key is a leafref to the key leaf inside
   `config`; data nodes are defined in groupings with one `xxx-top`
   grouping per module. The datastore treats the key leaf and
   `config/<key>` as one value: a Set that omits one gets it from the
   other, a mismatch is refused.
2. **Language (YM-5, YM-9, YM-13, YM-14, YM-16, YM-17).** No must,
   when, choice, presence or if-feature. Cross-node rules are Go
   verifiers named by `osvbng:validate`. Enumerations and identities
   are UPPER_CASE_WITH_UNDERSCORES; identities wherever another
   module may add a value (access protocols, handover parents,
   profile kinds). Defaults only where the product needs an
   operational value, each with its reason in the description.
   Patterns in RE2. A `osvbng:version` semantic version per module.
3. **Roots.** `system` and `network-instances` shaped after
   OpenConfig's models of those names (core interfaces become a
   network instance's interfaces, with a v6n augment for the UP and
   the loopback or uplink kind); `user-planes` (UP inventory,
   logical ports, placement per ADR 0029); `access` (circuits with
   the composed handover of ADR 0028, resilience groups);
   `subscriber-management` (per-protocol profile lists, address
   pools, subscriber AAA reusing openconfig-aaa's server-group
   groupings, service profiles, session defaults, and the
   `subscribers` state tree); `qos`, `nat` and `relay-agent` after
   the OpenConfig models of those names as they arrive. No
   `interfaces` root: a CP's ports are logical ports per UP.
4. **Profiles, never inline policy (YM-18, YM-19).** Subscribers are
   not configuration. A circuit, group or protocol references a
   default profile by leafref; AAA may select another by name with
   one documented precedence per profile kind; a session with no
   applicable profile is refused. No variable templating in
   profiles.
5. **Extension points (YM-20 to YM-22).** A new access protocol,
   transport or service is one new module: an identity, its profile
   list, its session state leaves, augmenting the fixed roots. The
   resilience vocabulary (logical port, resilience group, requested
   state, backup strategy) sits where the behavior attaches, in the
   first revision of every module.
6. **Enforcement (YM-24).** The config package checks the structural
   and language rules at module load and fails startup on a breach,
   as it already does for must and when; the check has a unit test
   per rule. pyang is not added to CI.
7. **Migration.** system, access and network-instances are rewritten
   to this shape in one PR with their verifiers, reconcilers, the
   compose document and the lab configurations, before step 3's
   first module. The three Robot suites prove the same things after
   as before.
8. **The public carve-out.** After step 4 has run two access
   protocols and RADIUS against these modules, `subscriber-
   management`, `access` without placement, the resilience group and
   `subscribers` are proposed as `openconfig-bng-*` modules in
   OpenConfig's namespace and style with a documented mapping from
   `osvbng-*`. `user-planes`, placement and impact classes stay v6n.

## Consequences

- Paths grow by one element (`config` or `state`) and lists by one
  wrapper. Every reconciler decode, lab fixture and gnmic command in
  the tree changes once, in the migration PR.
- Step 7's operational state has its home from day one: the `state`
  containers, filled from the UP's reports and the components'
  state, with applied-generation reporting beside them.
- The OpenConfig key pattern needs datastore support (one rule in
  the config package) and a convention check that did not exist.
- The public proposal becomes a carve-out with a mapping, not a
  second model; OpenConfig's reviewers see their own conventions.
- Our enums change case and the core interface `kind` choice becomes
  a `type` identity, both breaking for any existing configuration
  document (the lab's and the compose rig's, both in the tree).
- `user-planes` is a root with no standard to lean on; its design is
  ours and documented in cp-config-and-reconcile.md.

## Alternatives considered

- **NMDA-combined trees per RFC 8407 4.23.1, OpenConfig carved out
  later as a translation:** the IETF's current guidance, fewer path
  elements. Rejected because the split cannot be retrofitted and the
  carve-out would be a second model to maintain against the first.
- **Keep the current IETF-ish shape and add state trees at step 7:**
  least work now. Rejected: it is the ad hoc shape rule 9 warns
  against, and step 3 would triple the surface to migrate.
- **Adopt OpenConfig's models wholesale, including `interfaces`:**
  rejected because OpenConfig models one device; a CP's interfaces
  are per UP and placement has no OpenConfig vocabulary.
- **Juniper-style variable templating in profiles:** rejected under
  rule 8a; a profile stays data, overrides come from AAA by name.
- **pyang --lint in CI:** rejected for the Python toolchain and the
  minutes policy; the Go loader check is the gate.
