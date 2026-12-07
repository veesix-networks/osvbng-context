# Research note: configuration datastore and gNMI frontend (management plane)

Written 2026-10-16 before implementation, per ADR 0024. Feeds phase 1
step 1 (osvbng issue 60) and is the first requirement ledger in the
tree; it sets the shape every later note follows.

- Issue: osvbng#60
- Phase 1 step: 1
- Feeds ADRs: 0019 (decided), 0022 (decided); no new ADR expected

## Question

The CP needs one configuration datastore that operators and a
controller drive over gNMI, with candidate, commit, generations,
rollback and confirmed commit, that keeps running always valid, and
that every component's reconcilers realize with an impact class per
diff. Without it nothing in phase 1 can be configured: today the CP
has flags and a seed file, no tree, no rollback and no way to say
whether what runs is what was asked for.

## Sources read

Read in full from the corpus on 2026-10-16, cited by section below:

- TR-459 Issue 2, section 5.3 (R-57 to R-63) and 5.4 (R-76, R-77).
- gNMI specification (openconfig reference, fetched 2026-10-16 into
  `specs/gnmi/gnmi-specification.md`): 2.2.2 paths and 2.2.2.1 path
  target, 2.3.1 JSON and JSON_IETF, 2.5 error handling, 2.6 schema
  models, 2.8 extensions, 3.1 security, 3.2 Capabilities, 3.3 Get
  including 3.3.4 behavior table, 3.4 Set including 3.4.3
  transactions, 3.4.4 modes, 3.4.6 delete, 3.4.7 error handling,
  3.5 Subscribe including 3.5.1.5 modes and 3.5.2 updates.
- RFC 6241 (NETCONF) 8.3 candidate, 8.4 confirmed commit, 8.5
  rollback-on-error: the semantic reference for our transaction
  verbs; NETCONF itself is M2 (ADR 0019).
- RFC 8342 (NMDA) 5.1 conventional datastores, 5.3 operational
  state including 5.3.1 remnant and 5.3.2 missing resources.
- RFC 7950 (YANG 1.1) 5.6.5 implementing a module, 7.17 augment,
  7.19 extension, 7.20.1 feature, 7.21.1 config, 8.1 constraints on
  data, 8.3 constraint enforcement model.
- RFC 7951 (JSON encoding of YANG data), whole document, for the
  JSON_IETF encoding rules.

## Requirement ledger

Ids are CFG-n and stable. Status open until the implementation PR
names the test; `deferred` and `n/a` carry their reason.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| CFG-1 | The Mi MUST support transactional configuration based on a YANG data model | TR-459 R-57 | done | internal/cp/gnmi TestSetIsAtomicAndReportsPerOperation |
| CFG-2 | The Mi MUST support operational state retrieval based on the YANG data model | TR-459 R-58 | open | - |
| CFG-3 | Operational state MUST be publishable at configurable cadence or on event based on the YANG model | TR-459 R-61 | done | gNMI Subscribe SAMPLE and ON_CHANGE (vbng #227, #380; internal/cp/gnmi TestSubscribeFilteringAndSuppression, tests/28-gnmi-subscribers) and NETCONF publication (ADR 0061 point 12, vbng #448; internal/cp/netconf TestPeriodicPush, TestOnChangePush; tests/35-netconf-notifications "A Periodic Push Carries The Subscribers Tree At Its Cadence", "An On-Change Push Carries One Session's Arrival As A Patch"), both over internal/cp/subscription |
| CFG-4 | NETCONF for state retrieval and publication and for EMS integration | TR-459 R-59, R-62, R-76 | done | ADR 0061, vbng #443: internal/cp/netconf TestOperations, TestConfirmedCommit, TestMonitoringAndLibrary; tests/34-netconf (retrieval and configuration, R-59 and R-76); publication (R-62) is the second NETCONF issue, research/netconf.md NC-59 |
| CFG-5 | RESTCONF JSON retrieval and publication | TR-459 R-60, R-63, R-77 | deferred | SHOULD; not scheduled |
| CFG-6 | The gNMI session MUST be TLS, with no fallback to unencrypted; TLS 1.2 or newer | gNMI 3.1 | done | internal/cp/gnmi TestListenerCredentialsRules |
| CFG-7 | When username and password metadata are supplied the target MUST authenticate and authorize the RPC; username alone MUST be authorized | gNMI 3.1 | done | internal/cp/gnmi TestAuthentication |
| CFG-8 | Capabilities MUST return the gNMI service version, the supported models with revisions, and the supported encodings | gNMI 3.2, 3.2.2 | done | internal/cp/gnmi TestCapabilities |
| CFG-9 | When a client does not specify models the target SHOULD use all it supports; when it does not specify encoding, JSON MUST be used | gNMI 3.2 | done | internal/cp/gnmi TestCapabilities, TestSetThenGet (unspecified encoding reads back as JSON) |
| CFG-10 | A server MUST NOT implement more than one revision of a module | RFC 7950 5.6.5 | done | internal/cp/config TestLoadRefusals (duplicate module) |
| CFG-11 | Get MUST return one Notification per requested path, never collapsing paths, with the snapshot timestamp | gNMI 3.3.2 | done | internal/cp/gnmi TestSetThenGet (two paths, two notifications), TestSetIsAtomicAndReportsPerOperation (unset leaf returns its default) |
| CFG-12 | Get type filtering: CONFIG is config true, STATE is config false, OPERATIONAL is process and external state; unspecified type MUST return all | gNMI 3.3.1 | done | internal/cp/gnmi TestGetErrorsPerBehaviorTable (STATE answers empty until step 7 lands operational trees) |
| CFG-13 | Get MUST return InvalidArgument for a syntactically invalid path, NotFound for a valid path with no value and no default, Unimplemented for an encoding the target does not support | gNMI 3.3.1, 3.3.4 | done | internal/cp/gnmi TestGetErrorsPerBehaviorTable |
| CFG-14 | Set processes delete, then replace, then update, in message order; a path repeated within one operation MUST apply in order | gNMI 3.4 | done | internal/cp/gnmi TestSetThenGet, TestSetIsAtomicAndReportsPerOperation |
| CFG-15 | An empty SetRequest MUST NOT be an error | gNMI 3.4 | done | internal/cp/gnmi TestSetIsAtomicAndReportsPerOperation |
| CFG-16 | SetResponse MUST carry one UpdateResult per operation, in order, with op DELETE, REPLACE or UPDATE | gNMI 3.4, 3.4.2 | done | internal/cp/gnmi TestSetThenGet |
| CFG-17 | All changes in one SetRequest are one transaction: all applied or all rolled back, and state MUST NOT appear changed, nor telemetry reflect it, until accepted | gNMI 3.4.3 | done | internal/cp/config TestTransactionIsAtomic (the gNMI mapping onto Transaction is the frontend slice) |
| CFG-18 | Update or replace to a non-existent valid path MUST create it; an invalid value MUST abort the whole Set, restore the tree and report the error | gNMI 3.4.4 | done | internal/cp/config TestMergeSetGetAndKeys, TestTransactionIsAtomic |
| CFG-19 | Replace on a collection MUST remove entries not supplied; omitted leaves with a default take the default, without a default are deleted | gNMI 3.4.4 | done | internal/cp/config TestReplaceAndDeleteSemantics, TestDefaultsReportedOnRead |
| CFG-20 | Replace with a null or key-destroying value MUST be rejected with INVALID_ARGUMENT | gNMI 3.4.4 | done | internal/cp/config TestReplaceAndDeleteSemantics (the status code mapping is CFG-25) |
| CFG-21 | Update changes only the leaves given and cannot delete | gNMI 3.4.4 | done | internal/cp/config TestReplaceAndDeleteSemantics |
| CFG-22 | A path naming a subset of a list's keys, or conflicting key values, MUST be InvalidArgument | gNMI 3.4.5 | done | internal/cp/config TestResolveRefusesBadPaths, TestMergeRefusesKeyConflictAndStateAndUnknown, TestMergeSetGetAndKeys |
| CFG-23 | Delete removes children recursively, expands wildcards, and MUST silently accept a non-existent path | gNMI 3.4.6 | done | internal/cp/config TestReplaceAndDeleteSemantics |
| CFG-24 | On any failed operation nothing is applied, the SetResponse status SHOULD be Aborted, the failing UpdateResult carries its error and the others carry Aborted | gNMI 3.4.7 | done | internal/cp/gnmi TestSetIsAtomicAndReportsPerOperation |
| CFG-25 | Set error codes: Unauthenticated, PermissionDenied, InvalidArgument for unparseable path or wrong-typed value, NotFound for an invalid path, Unimplemented for an unsupported encoding | gNMI 3.4.7 | done | internal/cp/gnmi TestSetIsAtomicAndReportsPerOperation, TestAuthentication, TestGetErrorsPerBehaviorTable |
| CFG-26 | A Subscribe RPC MUST start with a SubscriptionList; a second SubscriptionList on the same RPC MUST be answered InvalidArgument without touching other RPCs | gNMI 3.5.1.1 | done | internal/cp/gnmi TestSubscribeOnceAndOnChange, TestSubscribeSampleAndErrors |
| CFG-27 | Subscribing to any syntactically valid path in supported modules MUST be allowed; a path that does not exist yet MUST NOT close the RPC | gNMI 3.5.1.3 | done | internal/cp/gnmi TestSubscribeSampleAndErrors |
| CFG-28 | ONCE: send all updates, then sync_response true, then close | gNMI 3.5.1.5.1 | done | internal/cp/gnmi TestSubscribeOnceAndOnChange |
| CFG-29 | STREAM ON_CHANGE: initial updates for all matching paths, then only on change; heartbeat_interval re-sends regardless | gNMI 3.5.1.5.2 | done | internal/cp/gnmi TestSubscribeOnceAndOnChange |
| CFG-30 | STREAM SAMPLE: send every sample_interval; reject an unsupportable interval with InvalidArgument; interval 0 means the lowest supported; suppress_redundant and heartbeat honored | gNMI 3.5.1.5.2 | done | internal/cp/gnmi TestSubscribeSampleAndErrors |
| CFG-31 | POLL subscriptions | gNMI 3.5.1.5.3 | deferred | not needed by the controller in phase 1 |
| CFG-32 | By default updates MUST NOT aggregate values; aggregation only when both the schema marks it and the client asks | gNMI 3.5 | done | internal/cp/gnmi TestSubscribeOnceAndOnChange |
| CFG-33 | Removed nodes MUST be signalled by delete in ON_CHANGE; a leaf returning to its default MUST be sent as an update with the default | gNMI 3.5.2.3 | done | internal/cp/gnmi TestSubscribeOnceAndOnChange |
| CFG-34 | After initial updates a sync_response true MUST be sent; with updates_only it is the first message | gNMI 3.5.2.3 | done | internal/cp/gnmi TestSubscribeSampleAndErrors |
| CFG-35 | Path target: the target field selects the instance; the server honors its own name and empty, and rejects others | gNMI 2.2.2.1 | done | internal/cp/gnmi TestGetErrorsPerBehaviorTable |
| CFG-36 | JSON_IETF encodes per RFC 7951: module-qualified top-level names, int64 and uint64 and decimal64 as strings, empty as [null]; JSON (plain) per gNMI 2.3.1 | gNMI 2.3.1, RFC 7951 | done | internal/cp/config TestJSONIETFRoundTrip, TestUnionFollowsJSONType |
| CFG-37 | The running datastore MUST always be a valid data tree | RFC 7950 8.1, RFC 8342 5.1.3 | done | internal/cp/config TestCandidateCommitDiscard, TestVerifiersRunOnCommit |
| CFG-38 | Validity: type constraints, all keys present, one case per choice, no nodes under a false if-feature or when, must true, leafref and unique satisfied, mandatory and min and max elements enforced | RFC 7950 8.1 | done | internal/cp/config TestTypeRestrictions, TestFeaturePruning, TestValidateMandatoryAndPresence, TestValidateElementsChoiceUniqueLeafref; must and when refused at load (TestLoadRefusals) |
| CFG-39 | Candidate is a full configuration manipulated without affecting running; commit sets running to candidate or leaves running unchanged on failure; discard resets candidate to running | RFC 6241 8.3.1, 8.3.4 | done | internal/cp/config TestCandidateCommitDiscard, TestConflictOnStaleBase, TestRollbackIsAForwardCommit |
| CFG-40 | A confirmed commit MUST revert unless confirmed within the timeout (default 600 s); a follow-up confirmed commit resets the timer; cancel-commit reverts at once; a persist token lets another session confirm; a restart before confirmation MUST restore the prior configuration | RFC 6241 8.4.1, 8.4.4, 8.4.5 | done | internal/cp/config TestConfirmedCommit |
| CFG-41 | Intended equals running for a simple implementation; operational contains config in use plus state, and a config node not in use is omitted; remnant configuration may persist briefly | RFC 8342 5.1.4, 5.3, 5.3.1 | open | - |
| CFG-42 | Configuration for missing resources stays in running and intended and does not appear in operational; validity MUST NOT depend on resource presence | RFC 8342 5.3.2 | open | - |
| CFG-43 | An augment adding mandatory config nodes to another module MUST be conditional with when | RFC 7950 7.17 | done | internal/cp/config TestLoadRefusals (augment mandatory): refused outright, since when is refused |
| CFG-44 | Extensions are used with prefix:keyword and the loader refuses an extension nothing declares | RFC 7950 7.19, ADR 0019 | done | internal/cp/config TestLoadRefusals (unknown ext) |
| CFG-45 | Every diff carries an impact class; a disruptive commit is refused without an explicit acknowledgement; dataplane-restart changes are staged | ADR 0022 | done | internal/cp/config TestImpactGate (the gNMI extension carrying the acknowledgement is the frontend slice) |
| CFG-46 | Every component reports the generation it has applied; convergence is every component at the running generation with an empty diff | ADR 0019 | done | internal/cp/config TestDriverOrdersCoalescesAndReportsConvergence, TestDriverNonzeroDiffIsNotConverged, TestComponentCommitSignalsDriversAndBus |
| CFG-47 | A commit extension carries an id the client chose; confirm, cancel and set-rollback-duration MUST name the ongoing commit and an id mismatch is InvalidArgument; without an ongoing commit they are FailedPrecondition | gnmi-commit-confirmed 3.2.1 to 3.2.4 | done | internal/cp/gnmi TestCommitConfirmedExtension |
| CFG-48 | A commit without rollback_duration defaults to 10 minutes; the configuration reverts when no confirmation arrives in time | gnmi-commit-confirmed 3.2.1 | done | internal/cp/gnmi TestCommitConfirmedExtension, internal/cp/config TestConfirmedCommit |
| CFG-49 | A commit while a rollback timer is running, or a SetRequest without the extension while one is running, is FailedPrecondition | gnmi-commit-confirmed 3.2.1 | done | internal/cp/gnmi TestCommitConfirmedExtension |
| CFG-50 | set-rollback-duration replaces the running timer with the new value; zero or absent duration is InvalidArgument | gnmi-commit-confirmed 3.2.4 | done | internal/cp/gnmi TestCommitConfirmedExtension |

## Options the spec leaves open, and the choice

- **Schema library: goyang v1.6.3.** YANG 1.1, augments, features
  through parse options, extensions kept as statements on each entry
  (the `Exts` field), deviations. It does not evaluate XPath, so
  `must` and `when` are not checked by it. Chosen because it is pure
  Go and the only maintained option; the gap is handled below.
- **Data tree: a generic schema-driven tree, not ygot codegen.** ygot
  would give JSON_IETF and gNMI path handling on generated structs,
  but every component module would need a codegen step and the
  datastore would be typed per module, against rule 9. The tree is a
  path-keyed structure validated against the goyang schema; ygot's
  type-restriction helpers (ytypes ValidateIntRestrictions and kin)
  are used without codegen.
- **must and when are refused by the loader in our modules.** RFC
  7950 8.1 requires them evaluated for a valid tree; no Go XPath
  evaluator over YANG data exists that we would trust. Our modules
  are bespoke (TR-459 leaves the Mi models for future study), so the
  loader fails startup on either statement, and cross-node rules are
  Go verifiers named by the `osvbng:validate` extension (ADR 0019).
  Implemented: type restrictions, keys, choice exclusivity,
  if-feature, leafref, unique, mandatory, min and max elements. The
  augment rule CFG-43 is enforced the same way.
- **Encodings: JSON_IETF and JSON.** gNMI makes JSON the default
  when unspecified (CFG-9), so both are served by one encoder with
  the RFC 7951 rules switched on for JSON_IETF. PROTO, BYTES and
  ASCII return Unimplemented.
- **Candidate model: per principal, not NETCONF's shared candidate.**
  RFC 6241 8.3.1 makes the candidate shared and says to lock it;
  gNMI has no candidate at all (one SetRequest is one transaction,
  CFG-17). Ours: a gNMI Set opens, applies and commits its own
  candidate; the gRPC config service and the CLI open a named
  candidate per principal, and a commit whose base generation is no
  longer running fails with a conflict instead of merging. No locks.
- **Confirmed commit follows RFC 6241 8.4 semantics with a persist
  token always.** gNMI has no sessions to tie a confirmation to, so
  every confirmed commit returns a token; confirm, follow-up and
  cancel carry it. Default timeout 600 s. A CP restart with an
  unconfirmed commit pending restores the prior generation
  (CFG-40), which the persisted generation history makes a forward
  commit.
- **Impact acknowledgement over gNMI as an extension.** gNMI 2.8
  carries extensions; the SetRequest gets a registered extension in
  the experimental id space carrying the acknowledged classes. The
  config service and CLI carry it as a field. Without it a disruptive
  Set fails with FailedPrecondition and lists the entities that would
  drop.
- **Intended equals running** (RFC 8342 5.1.4 simple case). No
  templates, no inactive nodes in phase 1.
- **Operational state served from component state trees** (ADR 0019),
  with remnant and missing-resource semantics from RFC 8342 5.3:
  a configured circuit whose port is absent stays in running and
  shows nothing in operational, and never fails validation (CFG-42).
- **Authentication for the dev rig.** gNMI 3.1 forbids falling back
  to plaintext. The compose rig and the lab run with an explicit
  `-gnmi-insecure-loopback` flag that binds to loopback only; it is
  never a default and the chart never sets it. Production is TLS with
  token or username metadata, authorized per RPC.
- **Target field** (CFG-35): the instance name from configuration;
  empty accepted; anything else rejected with InvalidArgument, so a
  misrouted controller request fails loudly.
- **Subscribe scope for phase 1**: ONCE and STREAM with ON_CHANGE and
  SAMPLE; POLL deferred (CFG-31); no aggregation marks in phase 1
  schemas, so CFG-32 is the default behavior.

## v0 behavior and audited defects

v0 (osvbng at bbcf9e00) had no YANG and no gNMI. Its configuration
was Go structs from YAML with handlers per dotted path. Defects
established by the 2026-10-16 survey, each of which this design must
not reproduce:

- Rollback always failed: versions stored only change lists, so the
  target tree was nil (`pkg/configmgr/conf.go` Rollback). Here every
  generation stores the full tree.
- No confirmed commit, no delete or modify of nodes, one candidate
  under a global lock while the docs claimed multi-session editing.
- Commits wrote a startup file nothing loaded at boot, so runtime
  changes were lost on restart. Here running is persisted per
  generation and loaded at start.
- Twelve sections were boot-time only. Here every module is live
  because realization is reconcile, not handler.
- The event bus dropped on full and had no ordering. Not this note's
  scope; ADR 0016 governs.

## Oracles and real equipment

- **gnmic** is the client oracle: not installed on the box; the lab
  will run the gnmic container image at a pinned version chosen when
  the rig lands. Known behaviors to verify against the ledger: it
  sends JSON_IETF by default for Set values, uses the path target
  field when given `--target`, and expects sync_response in ONCE
  mode.
- **A controller** (later) is a second client; nothing in phase 1
  assumes gnmic-specific behavior.
- No CPE or access equipment touches the Mi.

## No-lock-in and resilience answers

1. Second access protocol without touching this code: yes; a frontend
   component registers its own module and reconcilers, the datastore
   is schema-generic.
2. Second transport: yes; the access module's transport composition is
   data in the tree, not code in the datastore.
3. Non-VPP UP: yes; the datastore never sees a dataplane, only
   components do.
4. Hardcoded policy: none; the only fixed values are the spec
   defaults (confirm timeout 600 s, JSON default encoding), each
   recorded above.
5. Resilience: the running generation history persists where every
   CP replica reads it (ADR 0019 custom resource at step 7; memory in
   step 1); a replica that takes a shard reads the same running
   tree. Reconcilers report applied generation, so a switchover's
   convergence is visible. Nothing in the datastore is per-UP.

## Exit

- Unit suites: schema loading and extension refusal, must and when
  refusal, every validity rule in CFG-38, transaction semantics
  CFG-14 to CFG-24 and CFG-39, confirmed commit timer and token
  CFG-40, JSON and JSON_IETF encoding CFG-36, Subscribe modes
  CFG-26 to CFG-34.
- Compose rig: gnmic Capabilities, Get, Set and Subscribe ONCE
  against the CP with the access and network-instances modules;
  convergence asserted; a disruptive Set refused without the
  extension and accepted with it (CFG-45, CFG-46).
