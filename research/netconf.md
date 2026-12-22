# Research note: the NETCONF frontend over the config datastore (TR-459 R-76; Go over our datastore or an external stack)

Written before implementation, per ADR 0024.

- Issue: vbng #442
- Phase 1 step or work package: todo.md item 7, the first M2 item
  of the management plane (ADR 0019 "Frontends": NETCONF scheduled
  at M2 and not before; design/cp-config-and-reconcile.md
  "Frontends": "a Go server over the same datastore, candidate and
  confirmed-commit mapping directly onto RFC 6241. Scheduled, not
  started")
- Feeds ADRs: ADR 0061 (accepted 2026-11-18 from this note's twelve
  options, every recommendation taken), the ADR for the
  implementation choice (a Go server
  over our datastore against sysrepo and netopeer2 against a Go
  library), the candidate model NETCONF sees, the transport and
  authentication, what the first implementation issue carries and
  what waits; it closes the CLAUDE.md open decisions queue entry
  "NETCONF frontend at M2" and revisits ADR 0019's alternatives
  section ("rejected for now ... Revisited at M2")

## Question

TR-459 makes NETCONF the one mandatory protocol on the Mi: R-76
(the DBNG-CP MUST support NETCONF for integration with EMS), R-59
(operational state retrieval in XML via NETCONF, MUST) and R-62
(publishing of state information in XML via NETCONF, MUST). osvbng
has a YANG datastore with transactions, generations, confirmed
commit and verifiers (ADR 0019, `internal/cp/config`), one frontend
over it (gNMI with the mi service's transaction verbs and the CLI,
`internal/cp/gnmi`, `cmd/osvbng`) and operational state served from
per-component providers (ADR 0044), all in JSON per rfc7951. It has
no NETCONF: no XML encoding of the tree, no SSH subsystem, no hello,
no subtree filter, no lock, and the candidate NETCONF describes (one
shared datastore the sessions lock, rfc6241 8.3.1) is not the one we
built (one candidate per principal, no locks, a conflict at commit,
CFG-4, GL-15, GL-16). ADR 0019 recorded R-76 as an open MUST and
deferred the make-or-take choice (a Go server over our datastore
against sysrepo and netopeer2) to this ADR. Without it an EMS or a
controller that speaks NETCONF, which is what TR-459 names and what
the BNG vendors ship (Oracles and real equipment below), cannot
configure or read an osvbng, and gNMI is the only standard way in. This
note reads the specifications, the code the frontend sits on, the
Go stacks that exist and the external stack, and settles what the
first implementation does, what maps onto the datastore as it is,
what the datastore must grow, and what waits with a reason.

## Sources read

Standards, all under `research/specs/`. rfc5277, 6022, 6242, 6243,
6470, 7589, 8040, 8071, 8341, 8525, 8526, 8528, 8572, 8639, 8640 and
8641 were fetched into `research/specs/rfc/` on 2026-11-18 for this
issue; rfc6241, 7950, 7951 and 8342 were already in the corpus.
rfc8072 (YANG patch, the shape of push-change-update) and rfc8650
(the RESTCONF binding of dynamic subscriptions, read to confirm that
the XML encoding of a YANG-push record is rfc7950 7.16's and nothing
more) were fetched on 2026-11-20 for the publication issue (osvbng
#448); the addendum at the end of this note is that issue's reading,
with rfc5277, 6470, 8639, 8640 and 8641 read again in full.

- rfc6241 (NETCONF 1.1): 1.2 (one session MUST, several SHOULD),
  1.3 and 3.1 (capability URIs, dependent capabilities), 1.4
  (configuration against state data, get-config against get), 2
  to 2.3 (the transport's duties: session type, reliable sequenced
  delivery, resources released with the connection, authentication
  and the NETCONF username, SSH mandatory), 3 to 3.2 (well-formed
  UTF-8 XML, malformed-message, no DTDs), 4.1 to 4.5 (rpc,
  message-id and attributes echoed, rpc-error's fields, ok,
  pipelining in order), 5.1 (running the one base datastore;
  candidate and startup by capability), 6 (subtree filtering: 6.2.1
  namespace selection and the wildcard, 6.2.2 attribute match,
  6.2.3 containment, 6.2.4 selection, 6.2.5 content match, 6.3 the
  sibling-set algorithm, 6.4.1 to 6.4.8 the examples), 7.1 to 7.9
  (get-config, edit-config with the operation attribute's five
  values, default-operation, test-option, error-option and the
  config namespace rule, copy-config, delete-config, lock with its
  three refusal conditions and lock-denied, unlock, get,
  close-session, kill-session and the confirmed commit it reverts),
  8 and 8.1 (ignore unknown capabilities; the hello exchange,
  session-id, version negotiation, base:1.1), 8.2 (:writable-
  running), 8.3 (:candidate: shared, lock before edit, commit,
  discard-changes, the candidate as source and target, outstanding
  changes discarded on unlock), 8.4 (:confirmed-commit:1.1: the 600 s
  default, follow-up resets, persist and persist-id, revert on
  session termination without persist and on reboot, cancel-commit),
  8.5 (:rollback-on-error), 8.6 (:validate:1.1 and test-only), 8.7
  (:startup), 8.8 (:url with its scheme argument), 8.9 (:xpath: the
  context, node-set result, ancestors encoded), 9 (authorization
  SHOULD; a global operation MUST NOT commit what the individual may
  not change), Appendix A (the error list: in-use, invalid-value,
  lock-denied with session-id in error-info, access-denied,
  data-exists, data-missing, operation-not-supported,
  operation-failed, partial-operation obsolete, malformed-message
  new in 1.1), Appendix C (the ietf-netconf module).
- rfc6242 (NETCONF over SSH): 3 (the SSH username is the NETCONF
  username unmodified, dropped when not XML-representable; the
  "netconf" subsystem on IANA port 830 by default, other ports
  SHOULD be configurable), 3.1 and 4.1 (hello then `]]>]]>`, chunked
  framing when both peers advertise base:1.1, else end-of-message),
  4.2 (the chunk ABNF, invalid chunk-size terminates, no buffer
  overrun), 4.3 (end-of-message), 5 (close-session: reply, close the
  channel, process nothing after), 6 (both identities verified before
  any data).
- rfc7589 (NETCONF over TLS): 1 and 2 (mutual X.509 MUST, port 6513,
  CertificateRequest), 3 (framing as rfc6242), 5 (path validation),
  6 and 7 (server identity per rfc6125, client identity and the
  cert-to-name mapping), 8 (TLS 1.2).
- rfc8071 (call home): 3.1 (C1 to C7, the client's duties), 4.1 (S1
  to S7: the server connects to 4334 or 4335, keep-alives SHOULD).
- rfc6243 (with-defaults): 2 (the three basic modes and their
  create and delete rules), 3 (the four retrieval modes), 4.1 to
  4.5.2 (the capability URI's basic-mode parameter, the
  with-defaults parameter on get, get-config and copy-config,
  invalid-value for an unsupported mode).
- rfc6022 (ietf-netconf-monitoring): 2 and 2.1.1 to 2.1.5 (the
  capabilities, datastores, schemas, sessions and statistics
  subtrees; every active session listed), 3.1 (get-schema:
  identifier, version, format; invalid-value and data-not-unique),
  5 (the module).
- rfc7950 (YANG 1.1): 5.6.4 (a NETCONF server MUST announce its
  modules through ietf-yang-library and the yang-library:1.0
  capability with revision and module-set-id), 5.6.5, 7.1.3 (the
  module namespace qualifies every identifier in XML), the XML
  encoding rules of 7.5.7 (container), 7.6.6 (leaf), 7.7.8
  (leaf-list), 7.8.5 (list), 7.9.5 (choice), 7.10.2 and 7.10.3
  (anydata), 7.11.2 (anyxml), 7.14.4 (rpc), 7.15.2 (action: the
  `<action>` element in the yang:1 namespace, the keyed path, one
  action per rpc else bad-element, output as rpc-reply children),
  7.19 (extension), 7.21.1 (config).
- rfc7951 (JSON encoding), the whole document, as what the tree
  encodes today (codec.go cites 4, 5 and 6.10).
- rfc8525 (ietf-yang-library): 1 (modules-state kept deprecated and
  SHOULD be populated for legacy clients), 3 and 4 (content-id
  changes whenever the library changes; one datastore entry per
  supported datastore).
- rfc8342 (NMDA): 5.1 to 5.1.4 (startup, candidate, running,
  intended), 5.3 (operational, "does not persist"), 6.2 (actions
  invoked in the context of operational, the node MUST exist).
- rfc8526 (NETCONF NMDA extension): 2 (an NMDA server MUST implement
  ietf-netconf-nmda, the operational datastore and ietf-yang-library
  2019-01-04, and advertise the yang-library:1.1 capability with
  revision and content-id), 3.1.1 (get-data: datastore, subtree or
  xpath filter, config-filter, max-depth, with-origin,
  with-defaults), 3.1.2 (edit-data), 3.2 (lock, unlock and validate
  augmented with a datastore; invalid-value when unsupported).
- rfc5277 (NETCONF event notifications): 1.3 (close-session during a
  subscription; other operations only with :interleave), 2.1.1
  (create-subscription: stream, filter, startTime, stopTime), 2.2.1
  (notification with eventTime), 3.1 (the notification:1.0
  capability), 3.2.2 and 3.2.3 (XML; the NETCONF stream MUST exist),
  6 (:interleave), 7 (no unauthorized content).
- rfc8639 (subscribed notifications): 1.3, 2.1 (order preserved),
  2.4 to 2.4.6 (dynamic subscriptions: establish, modify, delete,
  kill, the error yang-data), 2.5 (configured subscriptions and
  their transport augmentation), 2.6 and 2.7 (delivery after the
  reply; the state change notifications), 2.9 (ietf-subscribed-
  notifications in the YANG library with its features).
- rfc8640 (NETCONF binding for 8639 and 8641): 3 (one session never
  both 5277 and 8639; notification:1.0 not advertised without 5277),
  4 (encode-xml MUST; the NETCONF stream MUST), 5 and 6 (a dynamic
  subscription dies with its session; rfc5277 4's notification
  element), 7 (the rpc-error mapping).
- rfc8641 (YANG-push): 3.2, 3.4 (decline what cannot be served), 3.6
  (at least one selection filter), 3.7 (push-update and
  push-change-update, patch-id), 3.9 (access control on every
  update), 3.10 (on-change notifiable objects), 3.11.1
  (incomplete-update, no resequencing), 4.2 (anchor-time), 4.3.2
  (the subscription id on every record), 4.4 (modify).
- rfc8341 (NACM): 2.1 to 2.8, 3.1 to 3.3.5, 3.4.1 (no write access
  without an access control configuration except a recovery session),
  3.4.4 and 3.4.5 (every operation and every data node access
  authorized), 3.2.5 and 3.4.2 (no restricted content in rpc-error).
- rfc8040 (RESTCONF): the abstract, 1.2 (the subset of NETCONF
  functionality), 1.4 (coexistence with NETCONF), 2.1 to 2.5 (HTTPS
  with X.509), 3.1 to 3.6 (the resources).
- rfc6470 (NETCONF base notifications: netconf-config-change,
  netconf-capability-change, netconf-session-start, netconf-session-
  end, netconf-confirmed-commit), the abstract and the module.
- rfc8528 (schema mount) and rfc8572 (secure zero touch
  provisioning): abstracts, to say they do not apply.
- `tr-459.md` (TR-459 Issue 2): Table 4 (the M interface's stack:
  "NETCONF, SSH, Telnet, SNMP, ...", lines 1607 to 1645), 4.2.3.1
  (the Mi between DBNG-CP and DBNG-UP: pushing configuration,
  retrieving operational state, publishing, notification of events
  and alarms; "based upon YANG data models, but the specification of
  the required data models for the Mi is for future study", lines
  1800 to 1825), 5.3 (the Mi requirements and their preamble on XML
  and machine tools, R-57 to R-63, lines 10805 to 10831), 5.4 (R-76
  NETCONF MUST, R-77 RESTCONF SHOULD, R-78 SNMP MAY for EMS
  integration, lines 10880 to 10882).
- `tr-459.2.md` (TR-459.2 Issue 2): 5.4 "Management Interface
  requirements" (R-39 and R-40, NAT pools and policies configured on
  the UP over the Mi, lines 1346 to 1352) and the note at 6 (prefix
  advertisement by static provisioning over the Mi, line 1372).
  Nothing about the protocol beyond the acronym (line 431).
- specs/gnmi/gnmi-commit-confirmed.md 3.2.1 to 3.2.4 (what the
  datastore's confirmed commit was built against).

Design memory:

- ADR 0006 (gNMI and NETCONF/YANG on the Mi, the SCi stays the
  contract), ADR 0019 (the datastore, the frontends, "NETCONF (R-76,
  a MUST) is a later frontend over the same datastore, scheduled at
  M2", and the alternatives section rejecting sysrepo and netopeer2
  "for now ... Revisited at M2"), ADR 0044 point 8 (actions as
  rfc7950 `action` nodes "NETCONF at M2 invokes it natively per
  rfc8342 6.2") and its consequences ("The provider interface is the
  seam for NETCONF at M2 (OS-3)"), ADR 0050 points 2, 4 and 12 (one
  Secret per generation, the seed, gNMI on loopback by default and
  TLS behind a Service), ADR 0022 (impact classes and
  acknowledgement), ADR 0016 (components on a bus).
- research/config-datastore.md: CFG-4 (deferred, "M2 per ADR 0019;
  recorded as an open MUST"), CFG-5 (RESTCONF), the option
  "Candidate model: per principal, not NETCONF's shared candidate"
  and "Confirmed commit follows RFC 6241 8.4 semantics with a persist
  token always"; research/operational-state.md OS-3 and OS-4
  (deferred to the NETCONF frontend), OS-19 to OS-21 and the option
  6 text on actions and NETCONF (line 414); research/gnmi-listener.md
  (GL-1 to GL-22: the TLS floor, the optional client CA, the
  metadata principal, the username-only bypass closed, the mi
  service's transaction verbs, per-principal candidates with no
  timeout, Options 1 to 9); research/reference-repos.md (study only,
  the no-copy rule); research/porting-discipline.md "Monitoring
  surface" (v0 has no NETCONF); research/yang-modeling.md (the module
  conventions the XML encoding will follow).
- design/cp-config-and-reconcile.md "Datastore and transactions" (the
  verbs table), "Persistence", "Frontends" (gNMI, the config gRPC
  service, the CLI, "NETCONF: M2 ... Scheduled, not started"), "Open
  items" (per-principal candidates, "A candidate is one CP instance's
  memory with no timeout (Options 5); a second replica (#276) is the
  day candidates move to Redis"); design/operational-state.md (the
  provider contract, the Action RPC on the mi service, the CLI).

The code the frontend sits on, osvbng at 762f3d1 (main, read only):

- `internal/cp/config`: datastore.go (`Datastore.Enter`, `Candidate`,
  `Discard`, `Diff`, `Validate`, `Commit`, `Rollback`, `Transaction`,
  `commitTree`, `Pending`, `Confirm`, `SetTimeout`, `CancelCommit`,
  `expire`, `revert`; `CommitRequest` with Confirmed, Timeout, Token
  and ConfirmToken; the errors ErrNoCandidate, ErrCandidateExists,
  ErrConflict, ErrInvalid, ErrNoSuchGen, ErrNoPending, ErrBadToken;
  DefaultConfirmTimeout 600 s; the package comment's resilience
  contract: "Candidates and the confirmed-commit timer are process
  state and are lost with the process"), token.go (`newToken`, the
  persist token), tree.go (`Path`, `Elem`, `Node`, `Tree.Get`,
  `SetLexical`, `MergeJSON`, `ReplaceJSON`, `Delete`, `Diff`, `Graft`,
  `Clone`; the node holds lexical values and the goyang `*yang.Entry`),
  codec.go (`DecodeJSON`, `EncodeJSON`, `EncodeStateJSON`, `JSONBytes`;
  the rfc7951 rules, module-qualified names where the module changes,
  the state and operational filters of OS-18), schema.go (`Load` over
  goyang v1.6.3; the loader refuses must and when "because no trusted
  XPath evaluator over YANG data exists in Go", anydata and anyxml,
  instance-identifier and leafref predicates, duplicate top-level
  names; `Schema.Modules`, `Resolve`, `Children`, `IsConfig`,
  `LeafrefTarget`), validate.go (`Tree.Validate`), state.go
  (`StateProvider`, `View`), action.go (`ActionHandler`,
  `ActionCall`), modules.go (`BaseModules`, osvbng-extensions and
  osvbng-types; namespaces `urn:v6n:osvbng:*`), persist.go,
  persist_file.go, persist_kubernetes.go, seed.go. The 14 modules
  under `internal/cp/*/yang` carry `action` nodes in four (access,
  radius, user-planes, subscriber-management) and no `rpc` or
  `notification` statement.
- `internal/cp/gnmi`: server.go (`Options`, `StateSource`, `Server`,
  `authenticate` and its audit line, `Capabilities` listing the
  modules as "veesix ::networks" ModelData, `Get` with CONFIG, STATE,
  OPERATIONAL and ALL, `Set` as one `Datastore.Transaction` with
  delete, replace, update in order, `parseExtensions` for SetOptions
  and the commit-confirmed extension, `setFailure`, `commitAction`),
  transaction.go (`Enter`, `edit`, `Edit`, `Delete`, `Diff`,
  `Validate`, `Commit`, `Discard` of the mi service over the
  per-principal candidate, `candidateError`), convert.go (`toPath`,
  `fromPath`, `encodingOK`, `typedValue`, `applyUpdate`, `applyJSON`,
  `scalarLexical`), subscribe.go (`subscriptions` fanning
  config.committed and state.changed to every stream, `want` with
  onChange and sample, `isCounter`, `serve`: ONCE and STREAM with
  ON_CHANGE, SAMPLE, TARGET_DEFINED, heartbeat and suppress_redundant;
  a slow stream drops the batch), auth.go (`Authenticator`,
  `StaticAuth` with passwords and tokens, `peerVerified`, `NoAuth`,
  `ListenerCredentials`, `loadPool`), listener.go (`Listener` as a
  component, `Setup`, `LoadStaticAuth` and the users file's two line
  shapes), action.go (`Action` on the mi service), notify.go, show.go
  (the osvbng-show origin), redact.go.
- `api/proto/osvbng/mi/v1/mi.proto`: SetOptions (acknowledge_impact,
  message), ManagementService (Action, Enter, Edit, Delete, Diff,
  Validate, Commit, Discard; "A candidate is process memory of this
  CP instance: it goes at Commit, Discard or the instance's restart,
  and nothing persists it").
- go.mod: goyang v1.6.3, openconfig/gnmi v0.14.1, grpc v1.83.0,
  golang.org/x/net v0.55.0; no XML library beyond the standard
  library's encoding/xml, no SSH library, no XPath library.
- tests/: 33 suites, 34 the next free number; tests/rf-run.sh (the
  venv under tests/.venv with robotframework 7.4.1 alone, so a Python
  keyword library's dependency is pinned there); tests/lib/gnmi-get.sh
  (gnmic in the CP container's namespace, the shape a NETCONF client
  keyword would follow); tests/26-gnmi-tls and tests/27-cli-config
  (the suites whose cases the NETCONF suite mirrors).

Go stacks, the external stack, the oracles and the vendors: read at
source and in first-party documentation on 2026-11-18, cited in
"Options" 1, 6, 7 and 12 and in "Oracles and real equipment" below;
study only, nothing copied (research/reference-repos.md).

v0 (osvbng at main): no NETCONF, no YANG (research/porting-
discipline.md "Monitoring surface"); nothing to audit.

## Requirement ledger

Ids are NC-n and stable. `open` is what the first implementation
issue builds; `deferred` carries the reason and the issue that
takes it; `n/a` carries the reason it cannot apply to osvbng. Where the
specification says MAY and the choice matters (:startup, :url,
:xpath, with-defaults, :interleave) the choice is in "Options" and
the row records the outcome. TR-459's rows are the Mi half of
CFG-1 to CFG-5 and OS-3 and OS-4, which stay as they are in their
own ledgers; the rows here are the NETCONF path of each.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| NC-1 | The server MUST support at least one NETCONF session and SHOULD support several; a session-specific attribute affects its session only | rfc6241 1.2 | done | internal/cp/netconf TestOperations (two sessions at once); tests/34-netconf "Netconf-State Lists The Session And Its Lock" |
| NC-2 | Capability names MUST be URIs that distinguish the naming authority; a server that advertises a capability MUST support what it depends on; a peer MUST ignore a capability it does not understand; the shorthand form MUST NOT appear in the protocol | rfc6241 1.3, 3.1, 8 | done | internal/cp/netconf TestHelloAndFraming; tests/34-netconf "The Hello Advertises The Capabilities And The Modules" |
| NC-3 | The connection MUST provide reliable, sequenced delivery and indicate the session type; every resource a session holds (a lock, a subscription) MUST be released when the connection closes | rfc6241 2, 2.1 | done | internal/cp/netconf TestOperations (a dropped connection releases its lock and candidate), TestSessionOverPipe; tests/34-netconf "A CP Restart Under An Open Session Drops The Lock, The Candidate And The Unconfirmed Commit" |
| NC-4 | Connections MUST be authenticated with integrity, confidentiality and replay protection; authentication MUST produce a client identity (the NETCONF username) whose permissions the server knows and enforces for the whole session | rfc6241 2.2 | done | internal/cp/netconf TestSubsystemAndAuth, internal/cp/users TestLoadAndCheck; tests/34-netconf "A Password User And A Key User Log In And A Wrong Password Is Refused" |
| NC-5 | An implementation MUST support the SSH transport mapping | rfc6241 2.3; rfc6242 | done | internal/cp/netconf TestSubsystemAndAuth; tests/34-netconf "A Shell Request Is Refused On The NETCONF Port" |
| NC-6 | Every message MUST be well-formed XML in UTF-8; an rpc that is not SHOULD draw a malformed-message error; when no reply can be sent the server MUST terminate the session | rfc6241 3 | done | internal/cp/netconf TestErrors, TestHelloAndFraming (a malformed message ends a base:1.0 session) |
| NC-7 | Document type declarations MUST NOT appear in NETCONF content | rfc6241 3.2 | done | internal/cp/config TestDecodeXML (a DTD refused), internal/cp/netconf TestErrors |
| NC-8 | The rpc-reply MUST carry the rpc's message-id and every additional attribute of the rpc unmodified, xmlns attributes included | rfc6241 4.1, 4.2 | done | internal/cp/netconf TestHelloAndFraming (the message-id and every attribute repeated), TestErrors (the missing message-id) |
| NC-9 | An rpc-error MUST be returned when any error occurs, with error-type, error-tag, error-severity and optional error-app-tag, error-path, error-message (SHOULD carry xml:lang) and error-info; a data-model-specific error-app-tag MUST win over an implementation-specific one; no error information the client lacks the right to see | rfc6241 4.3 | done | internal/cp/netconf TestErrors |
| NC-10 | error-tag values are the Appendix A list with their error-type and error-info (lock-denied carries the holder's session-id; in-use, invalid-value, access-denied, data-exists, data-missing, operation-not-supported, operation-failed, malformed-message); partial-operation SHOULD NOT be sent; malformed-message MUST NOT be sent to a :base:1.0 client | rfc6241 4.3, Appendix A | done | internal/cp/netconf TestErrors (every constructor's error-info), TestOperations (lock-denied's session-id) |
| NC-11 | Requests MUST be processed serially and the responses sent in the order received; a client MAY pipeline | rfc6241 4.5 | done | internal/cp/netconf TestOperations (three pipelined requests answered in order) |
| NC-12 | get-config returns the configuration of the named source, whole or through a filter; get returns running configuration and state; configuration and state are never mixed into a configuration datastore | rfc6241 1.4, 5.1, 7.1, 7.7 | done | internal/cp/netconf TestOperations; tests/34-netconf "Get-Config Of Running Equals The gNMI Tree", "Get Returns The Subscribers With Their State" |
| NC-13 | edit-config applies the operation attribute's merge, replace, create (data-exists when present), delete (data-missing when absent) and remove (silent when absent) at the element that carries it, merge when absent | rfc6241 7.2 | done | internal/cp/netconf TestOperations, TestValidateAndEdgeCases; tests/34-netconf "Edit-Config On Running Is One Generation" |
| NC-14 | edit-config default-operation merge (default), replace, or none (data-missing for a level the target lacks, no parent created) | rfc6241 7.2 | done | internal/cp/netconf TestOperations, TestValidateAndEdgeCases |
| NC-15 | edit-config test-option test-then-set (default), set and test-only, accepted only when :validate:1.1 is advertised | rfc6241 7.2, 8.6.5.1 | done | internal/cp/netconf TestOperations, TestValidateAndEdgeCases |
| NC-16 | edit-config error-option stop-on-error (default), continue-on-error, and rollback-on-error when :rollback-on-error is advertised: on error the target is restored to its state at the start of the operation | rfc6241 7.2, 8.5.1, 8.5.5.1 | done | internal/cp/netconf TestOperations (the three options on the candidate and on running), TestValidateAndEdgeCases |
| NC-17 | The config parameter's contents MUST be placed in the data model's namespace and MUST follow the model's constraints | rfc6241 7.2 | done | internal/cp/config TestDecodeXML, internal/cp/netconf TestOperations (unknown-namespace, unknown-element, bad-element) |
| NC-18 | copy-config creates or replaces a whole datastore from another or from inline config; the same source and target MUST fail with invalid-value; a device MAY refuse running as a target | rfc6241 7.3 | done | internal/cp/netconf TestOperations, TestValidateAndEdgeCases |
| NC-19 | delete-config never deletes running | rfc6241 7.4 | done | internal/cp/netconf TestOperations, TestValidateAndEdgeCases |
| NC-20 | lock MUST fail when any session or entity holds a lock on the target; a granted lock MUST block every change to the target from any other session and from non-NETCONF paths; a lock MUST NOT be granted on a candidate with uncommitted changes nor on running while another session's confirmed commit is pending; the refusal is lock-denied with the holder's session-id; the lock lasts until unlock or the session's end | rfc6241 7.5, Appendix A | done | internal/cp/config TestLockBlocksEveryCommit, TestLockRefusedWhilePending, internal/cp/netconf TestOperations, TestConfirmedCommit, TestValidateAndEdgeCases, internal/cp/gnmi TestSetRefusedUnderNetconfLock; tests/34-netconf "A Second Session Is Refused The Lock And Its gNMI Set Is Refused Too" |
| NC-21 | unlock fails when the lock is not active or belongs to another session; the server MUST answer ok or rpc-error | rfc6241 7.6 | done | internal/cp/config TestLockBlocksEveryCommit, internal/cp/netconf TestOperations |
| NC-22 | close-session releases the session's locks and resources and closes the connection; requests after it are ignored; the server MUST NOT process messages received after it | rfc6241 7.8; rfc6242 5 | done | internal/cp/netconf TestOperations (close-session releases the lock and closes the channel) |
| NC-23 | kill-session aborts the target session's operations, releases its locks and closes it; the own session-id is invalid-value; a confirmed commit in progress on the killed session MUST be reverted | rfc6241 7.9 | done | internal/cp/netconf TestOperations, TestConfirmedCommit (a kill-session reverts); tests/34-netconf "Every Operation Is On The Audit Line Without The Secret" |
| NC-24 | Each peer MUST send a hello with its capabilities, at least a base capability, as soon as the connection opens and MUST NOT wait for the other's; the server's hello MUST carry a session-id, the client's MUST NOT, and a server receiving one terminates; both MUST verify a common base version and use the highest | rfc6241 8.1 | done | internal/cp/netconf TestHelloAndFraming; tests/34-netconf "The Hello Advertises The Capabilities And The Modules" |
| NC-25 | :candidate: a full configuration edited without touching running; a client MUST assume the candidate is shared unless told otherwise, so the server's semantics are stated (Options 2); commit makes the candidate running; discard-changes resets the candidate to running; the candidate is a source and target of get-config, edit-config, copy-config and validate and a target of lock and unlock | rfc6241 8.3.1, 8.3.4.1, 8.3.4.2, 8.3.5.1, 8.3.5.2 | done | internal/cp/config TestCandidateKeyAndPrincipal, internal/cp/netconf TestOperations; tests/34-netconf "Lock, Edit-Config, Validate, Commit And Unlock Create A Circuit The UP Programs", "Discard-Changes Leaves Running Unchanged" |
| NC-26 | commit: running MUST remain unchanged when not every change can be committed and MUST equal the candidate when it succeeds; when running or the candidate is locked by another session the commit MUST fail with in-use | rfc6241 8.3.4.1 | done | internal/cp/netconf TestOperations (in-use under another session's lock, the stale candidate kept); tests/34-netconf "A Stale Candidate Is Refused At Commit And Kept" |
| NC-27 | Outstanding candidate changes are discarded when the lock on the candidate is released, by unlock or by the session's failure | rfc6241 8.3.5.2 | done | internal/cp/netconf TestOperations (the candidate lock's release discards) |
| NC-28 | :confirmed-commit:1.1: a confirmed commit MUST be reverted unless a confirming commit arrives within confirm-timeout (default 600 s); a follow-up confirmed commit resets the timer; both MAY carry further changes | rfc6241 8.4.1, 8.4.5.1 | done | internal/cp/netconf TestConfirmedCommit; tests/34-netconf "A Confirmed Commit Reverts On Timeout And Is Kept When Confirmed" |
| NC-29 | Without persist, the follow-up and the confirming commit MUST come from the session that issued the confirmed commit; with persist, from any session carrying the matching persist-id | rfc6241 8.4.1, 8.4.5.1 | done | internal/cp/netconf TestConfirmedCommit; tests/34-netconf "A Confirmed Commit With Persist Is Confirmed From Another Session And Cancelled From A Third" |
| NC-30 | When the issuing session terminates before the timeout the server MUST restore the prior configuration unless persist was given; when the device reboots before the timeout it MUST restore it | rfc6241 8.4.1 | done | internal/cp/netconf TestConfirmedCommit, internal/cp/config TestConfirmedCommit (the restart revert, CFG-40); tests/34-netconf "A Confirmed Commit Reverts When Its Session Closes", "A CP Restart Under An Open Session Drops The Lock, The Candidate And The Unconfirmed Commit" |
| NC-31 | cancel-commit reverts the pending confirmed commit; without persist-id it MUST be issued on the issuing session; a persist-id MUST equal the persist value, else invalid-value | rfc6241 8.4.4.1 | done | internal/cp/netconf TestConfirmedCommit; tests/34-netconf "A Confirmed Commit With Persist Is Confirmed From Another Session And Cancelled From A Third" |
| NC-32 | :rollback-on-error advertised means the edit-config error-option rollback-on-error is honoured (NC-16) | rfc6241 8.5 | done | internal/cp/netconf TestOperations, TestValidateAndEdgeCases (rollback-on-error succeeding) |
| NC-33 | :validate:1.1 advertised means validate on a datastore or on inline config checks at least syntax, and test-option is accepted on edit-config; version 1.0 MAY be advertised beside 1.1 for old clients | rfc6241 8.6 | done | internal/cp/config TestValidateTree, internal/cp/netconf TestValidateAndEdgeCases; tests/34-netconf "Lock, Edit-Config, Validate, Commit And Unlock Create A Circuit The UP Programs" |
| NC-34 | :writable-running advertised means edit-config and copy-config accept running as a target | rfc6241 8.2 | done | internal/cp/netconf TestOperations; tests/34-netconf "Edit-Config On Running Is One Generation" |
| NC-35 | :startup: a distinct startup datastore loaded at boot, written only by copy-config from running | rfc6241 8.7 | n/a | osvbng has no startup datastore: running persists as generations and is what a CP loads at start (ADR 0019, ADR 0050 point 2); the seed is the chart's one-time bootstrap, not a datastore (Options 2) |
| NC-36 | :url: the url element as source or target, the capability URI naming the schemes | rfc6241 8.8 | n/a | no file or remote source is accepted on the Mi; the chart's seed is the one bootstrap path and the controller holds its own copies (Options 2) |
| NC-37 | :xpath: filter type xpath with a select attribute and an empty filter element; the expression MUST return a node set (else invalid-value) in the XPath 1.0 context of 8.9.1; every ancestor and identifying sibling of a result node MUST be encoded | rfc6241 8.9.1, 8.9.5.1 | deferred | no XPath 1.0 evaluator over YANG data in the tree (schema.go refuses must and when for that reason); subtree filtering is the mandatory base and what the oracles and the EMS flows need first; its own issue after the first implementation with antchfx/xpath studied (Options 6) |
| NC-38 | Subtree filtering: the filter output is the nodes the filter selects with their children; an unqualified element MUST match every namespace; at least one element MUST be present for any output; attribute match expressions MUST all match; a content match node MUST NOT nest elements and MUST carry non-whitespace text (an empty element is a selection node); the sibling-set algorithm of 6.3; no filter returns everything, an empty filter returns an empty data element | rfc6241 6.1 to 6.4.8 | done | internal/cp/config TestSubtreeFilter, internal/cp/netconf TestOperations; tests/34-netconf "A Subtree Filter Selects One Circuit" |
| NC-39 | Authorization: the implementation SHOULD provide a comprehensive authorization scheme; a global operation (commit, copy-config) MUST NOT change what the issuing user may not change | rfc6241 9 | deferred | every phase 1 principal is read-write (GL-12); the read-only role and NACM (NC-60) arrive with the AAA directory authenticator; until then the users file is the whole authorization and every authenticated user may do everything, as on gNMI |
| NC-40 | The SSH username MUST become the NETCONF username unmodified; a session whose username is not XML-representable MUST be dropped | rfc6242 3 | done | internal/cp/netconf TestSubsystemAndAuth, TestValidateAndEdgeCases (xmlSafe) |
| NC-41 | The server MUST default to serving the netconf subsystem only on TCP port 830 and SHOULD be configurable to other ports | rfc6242 3 | done | cmd/osvbng-cp TestNetconfListenerWiring (-netconf-listen, default :830), internal/cp/netconf TestSubsystemAndAuth; tests/34-netconf (every case on 830) |
| NC-42 | The hello MUST be followed by `]]>]]>`; when both peers advertise base:1.1 the chunked framing is used afterwards, else end-of-message framing with `]]>]]>` after every message | rfc6242 4.1, 4.3; rfc7589 3 | done | internal/cp/netconf TestHelloAndFraming; tests/34-netconf "The Hello Advertises The Capabilities And The Modules" (netopeer2-cli chunked) |
| NC-43 | Chunked framing follows the ABNF of 4.2 (chunk-size in decimal without leading zeros, at most 4294967295); an invalid chunk-size or a decoding error MUST terminate the session by closing the channel; the decoder MUST NOT be vulnerable to a buffer overrun | rfc6242 4.2 | done | internal/cp/netconf TestHelloAndFraming, TestValidateAndEdgeCases (the framer's partial headers) |
| NC-44 | On close-session the server SHALL reply and close the SSH channel | rfc6242 5 | done | internal/cp/netconf TestOperations (close-session closes the channel) |
| NC-45 | The client MUST verify the server's identity and the server MUST verify the client's before any configuration or state data moves | rfc6242 6; rfc6241 2.2 | done | internal/cp/netconf TestSubsystemAndAuth; tests/34-netconf "A Password User And A Key User Log In And A Wrong Password Is Refused" (the host key trusted by its value) |
| NC-46 | A NETCONF server MUST announce the modules it implements through ietf-yang-library and advertise the yang-library:1.0 capability with revision and module-set-id; an NMDA server advertises yang-library:1.1 with revision and content-id instead | rfc7950 5.6.4; rfc8525 1, 3; rfc8526 2 | done | internal/cp/netconf TestMonitoringAndLibrary, TestHelloAndFraming (the yang-library:1.0 capability) |
| NC-47 | ietf-yang-library: content-id (or the deprecated module-set-id) MUST change whenever the library changes; one datastore entry per supported datastore; modules-state SHOULD be populated for legacy clients | rfc8525 3, 4 | done | internal/cp/netconf TestMonitoringAndLibrary |
| NC-48 | ietf-netconf-monitoring: a server implementing it MUST advertise the module; capabilities MUST list every capability of the session still applicable; every schema version MUST be its own entry with yang format supported; the session list MUST include every active session; locks report locked-by-session | rfc6022 2, 2.1.1, 2.1.3, 2.1.4, 5 | done | internal/cp/netconf TestMonitoringAndLibrary; tests/34-netconf "Netconf-State Lists The Session And Its Lock" |
| NC-49 | get-schema returns the module text by identifier, version and format (yang default); invalid-value when none matches, operation-failed with data-not-unique when several do | rfc6022 3.1 | done | internal/cp/netconf TestMonitoringAndLibrary; tests/34-netconf "Get-Schema Returns The Module An EMS Can Load" |
| NC-50 | Data is encoded in XML per rfc7950's encoding rules: every identifier qualified by its module namespace; a container, leaf, leaf-list entry and list entry as an element; a choice's case nodes without a wrapping element; config false nodes under the same rules | rfc7950 7.1.3, 7.5.7, 7.6.6, 7.7.8, 7.8.5, 7.9.5 | done | internal/cp/config TestEncodeXML, TestDecodeXML; tests/34-netconf "Get-Config Of Running Equals The gNMI Tree" |
| NC-51 | anydata is encoded as an element whose children are the node set and edited whole; anyxml as an element with arbitrary XML content | rfc7950 7.10.2, 7.10.3, 7.11.2 | n/a | the loader refuses anydata and anyxml in osvbng modules (schema.go), so no data node of either kind exists; the frontend's own anydata parameters (edit-config's config, the filters) are parsed as protocol elements, not as data nodes |
| NC-52 | An action is invoked by an `<action>` element in the yang:1 namespace carrying every container and list node from the top with all key leafs, then the action's element with its input children in order; only one action per rpc, else bad-element; the output as rpc-reply children in order, else ok; the node MUST exist in operational | rfc7950 7.15.2; rfc8342 6.2 | done | internal/cp/config TestDecodeXML (DecodeAction, ActionInputLexical), internal/cp/netconf TestActions; tests/34-netconf "A Clear Action Over NETCONF Ends The Session" |
| NC-53 | rpc statements are encoded as a child of rpc with the module's namespace | rfc7950 7.14.4 | n/a | no osvbng module declares an rpc; the operations are actions on their nodes (ADR 0044 point 8) |
| NC-54 | with-defaults: a server MUST select one basic mode (report-all, trim or explicit), MUST advertise it in the capability's basic-mode parameter, MUST support the with-defaults parameter with its basic mode's value on get, get-config and copy-config, MUST return invalid-value for an unsupported mode and MUST follow its basic mode when the parameter is absent | rfc6243 2, 3, 4.1, 4.3, 4.5.1 | done | internal/cp/config TestEncodeXML (WithDefaults), internal/cp/netconf TestOperations (explicit, report-all, trim refused) |
| NC-55 | with-defaults edit rules: in explicit mode a create of a node a client set to its default MUST fail with data-exists and a create of a server-defaulted node MUST succeed; a delete of a client-set default MUST succeed; setting a node to its default MUST be accepted and kept | rfc6243 2.3.3, 4.5.2 | done | internal/cp/netconf TestOperations (create and delete on the stored tree's explicit nodes) |
| NC-56 | The Mi MUST support transactional configuration based on the YANG data model, over NETCONF | TR-459 R-57 (CFG-1's NETCONF path) | done | tests/34-netconf "Lock, Edit-Config, Validate, Commit And Unlock Create A Circuit The UP Programs", "A Disruptive Commit Needs Its Acknowledgement" |
| NC-57 | The Mi MUST support operational state retrieval based on the YANG data model, in XML via NETCONF | TR-459 R-58, R-59 (CFG-2 and OS-3's retrieval half) | done | tests/34-netconf "Get Returns The Subscribers With Their State", "Get-Config Of Running Equals The gNMI Tree" |
| NC-58 | The DBNG-CP MUST support NETCONF for integration with EMS | TR-459 R-76 (CFG-4) | done | tests/34-netconf (the suite; publication is the second issue) |
| NC-59 | The Mi MUST support publishing of state information at configurable cadence or on event, in XML via NETCONF | TR-459 R-61, R-62 (CFG-3 and OS-3's publication half) | done | ADR 0061 point 12, vbng #448: rfc8641 YANG-push over rfc8640 on the subscription package gNMI Subscribe shares; internal/cp/netconf TestPeriodicPush, TestOnChangePush, internal/cp/subscription TestStreamOnChangeSampleAndHeartbeat; tests/35-netconf-notifications "A Periodic Push Carries The Subscribers Tree At Its Cadence", "An On-Change Push Carries One Session's Arrival As A Patch" |
| NC-60 | NACM: a server MUST NOT allow write access to any role except a recovery session until an access control configuration exists; every operation and every data node access MUST be authorized; restricted content MUST NOT appear in rpc-error | rfc8341 3.4.1, 3.4.4, 3.4.5, 3.2.5, 3.4.2 | deferred | needs a user and group model the phase 1 users file does not have (GL-12); lands with the AAA directory authenticator and the read-only role, for gNMI and NETCONF together (Options 7); what a principal without write access reads of a `osvbng:sensitive` leaf is decided with it (ADR 0061's amendment of 2026-12-02: a principal that may write reads it as stored) |
| NC-61 | NMDA: an NMDA server MUST implement ietf-netconf-nmda, the operational datastore and ietf-yang-library 2019-01-04, advertise yang-library:1.1 with revision and content-id, and answer get-data on each supported datastore (invalid-value otherwise), with lock, unlock and validate augmented by a datastore parameter | rfc8526 2, 3.1.1, 3.2 | deferred | the first implementation is classic (get with config false nodes, rfc6241 1.4) because every EMS flow and oracle in this note starts there; get-data over our operational assembly is a thin addition once the XML encoder exists (Options 9) |
| NC-62 | Notifications (rfc5277): the server MUST process close-session during a subscription and MUST refuse other operations with resource-denied unless :interleave is advertised; every stream MUST be XML; the NETCONF stream MUST exist; no content the user may not view | rfc5277 1.3, 3.2.2, 3.2.3, 6.1, 7 | done | vbng #448: :interleave advertised so every operation is served on a subscribed session, the NETCONF stream in XML, no access control to apply (NC-60 deferred); internal/cp/netconf TestCreateSubscriptionAndBaseEvents; tests/35-netconf-notifications "A Create-Subscription Carries Netconf-Config-Change For A gNMI Commit" |
| NC-63 | Subscribed notifications and YANG-push over NETCONF: encode-xml MUST be supported; the NETCONF stream MUST exist; one session MUST NOT carry both a 5277 and an 8639 subscription (operation-not-supported); notification:1.0 MUST NOT be advertised without 5277 support; a dynamic subscription MUST end with its session and its modify, delete and resync MUST come on it; records in a notification element with eventTime; at least one selection filter; access control on every push-update; no resequencing, incomplete-update when records are missing | rfc8640 3 to 7; rfc8641 3.6, 3.9, 3.11.1 | done | vbng #448: internal/cp/netconf TestOneKindPerSession, TestSubscriptionDiesWithSession, TestEstablishModifyDeleteKill, TestOnChangePush (resync); tests/35-netconf-notifications "A Second Kind On One Session Is Operation-Not-Supported", "The Subscription Ends With Its Session" |
| NC-64 | NETCONF over TLS: mutual X.509 MUST be supported; the client is the TLS client; port 6513; the server MUST send CertificateRequest; path validation per rfc5280; the client checks the server per rfc6125; the server MUST derive the username by the cert-to-name mapping and terminate when none matches; TLS 1.2 MUST | rfc7589 1, 2, 5, 6, 7, 8 | deferred | SSH is the mandatory transport (NC-5) and what every oracle and EMS in this note uses first; TLS reuses the gNMI listener's certificate, key and client CA and arrives with call home when an EMS asks (Options 7) |
| NC-65 | Call home: the server initiates to the client's 4334 (SSH) or 4335 (TLS), MUST send its host key or certificate chain, MUST close when the client does not authenticate in time, SHOULD keep the connection alive | rfc8071 4.1 | deferred | no EMS has asked; the NAT-traversal case it solves is not the single-node deployment of ADR 0003 (Options 7) |
| NC-66 | RESTCONF: the Mi SHOULD support operational state retrieval and publication in JSON and the DBNG-CP SHOULD support RESTCONF for EMS integration | TR-459 R-60, R-63, R-77; rfc8040 | deferred | a SHOULD; gNMI serves the JSON case today (OS-4) and no EMS has asked; recorded in the ADR as a deliberate deferral with the reason, revisited when one does (Options 11) |
| NC-67 | Base notifications: netconf-config-change, netconf-capability-change, netconf-session-start, netconf-session-end and netconf-confirmed-commit on the NETCONF stream | rfc6470 | done | vbng #448: the four raised from generations, sessions and the datastore's confirmed-commit events, netconf-capability-change defined and never raised (the capability set is fixed for the process life); internal/cp/netconf TestCreateSubscriptionAndBaseEvents; tests/35-netconf-notifications "Session Start And End Events Name The Session", "A Confirmed Commit Event Carries Its Timeout And The Revert" |
| NC-68 | Schema mount | rfc8528 | n/a | one assembled schema (ADR 0019); nothing is mounted |
| NC-69 | Secure zero touch provisioning | rfc8572 | n/a | the chart's seed is the bootstrap (ADR 0050 point 4); a CP is not a factory-default device on a public network |
| NC-70 | rfc5277 create-subscription: the stream defaults to NETCONF and a nonexistent stream fails the request; a subtree filter is applied to the notification's content, never the wrapper, and a non-empty node set is a match; startTime when replay is not supported MUST draw operation-failed; stopTime without startTime MUST draw missing-element naming startTime; the reply is ok; a second create-subscription on a session with an active one draws operation-failed; a subscription cannot be modified and ends with its session | rfc5277 1.3, 2.1.1, 2.3, 3.2.5.2.1, 3.5, 3.6, 6.5 | done | internal/cp/netconf TestCreateSubscriptionAndBaseEvents, TestStreamFilterMatch, TestSubscriptionDiesWithSession |
| NC-71 | The notification message: a complete XML document, `notification` in urn:ietf:params:xml:ns:netconf:notification:1.0 with eventTime first (RFC 3339 with a time zone, the time the event was generated), then the event's element in its module's namespace for a top-level notification, or every container and list node from the top with all key leafs for a node-attached one; never sent before the hello and authentication | rfc5277 2.2.1, 4, 7; rfc7950 7.16.2; rfc8639 2.6; rfc8640 6 | done | internal/cp/netconf TestCreateSubscriptionAndBaseEvents, TestPeriodicPush; tests/35-netconf-notifications (every case reads the element) |
| NC-72 | :interleave: the server MUST receive, process and respond to requests on a session with an active subscription; the capability depends on :notification | rfc5277 6.1, 6.2 | done | internal/cp/netconf TestCreateSubscriptionAndBaseEvents (a get-config on the subscribed session); tests/35-netconf-notifications "A Create-Subscription Carries Netconf-Config-Change For A gNMI Commit" |
| NC-73 | rfc6470 base events: a server MUST report the events directly related to NETCONF; netconf-config-change carries changed-by (server, or username, session-id and source-host, session-id zero for a non-NETCONF session), the datastore (running) and SHOULD carry one edit per detected edit operation with target (the topmost altered node, an instance-identifier) and operation (MUST be the edit operation performed); netconf-session-start and -end carry the session parameters, -end its termination-reason (closed, killed with killed-by, dropped, timeout, bad-hello, other); netconf-confirmed-commit carries confirm-event (start, cancel, timeout, extend, complete), the session parameters except on timeout, and timeout in seconds on start and extend; netconf-capability-change carries the added, deleted and modified capability URIs | rfc6470 2.1, 2.2 | done | internal/cp/netconf TestCreateSubscriptionAndBaseEvents, internal/cp/config TestGenerationRecordsLockOwner, TestConfirmedCommitEvents; tests/35-netconf-notifications "Session Start And End Events Name The Session", "A Confirmed Commit Event Carries Its Timeout And The Revert" |
| NC-74 | rfc8639 dynamic subscriptions: establish-subscription with a stream, an optional filter, an optional stop-time (a future time when there is no replay) and an encoding (the RPC's when absent) returns the id and then streams; modify-subscription changes the filter and stop-time of the same subscriber's subscription and leaves it unchanged on error; delete-subscription stops every further message for the id, from the establishing session alone; kill-subscription MUST terminate the named dynamic subscription whichever session holds it; event records matching a newly applied filter MUST NOT be sent before the rpc-reply of the establish or modify; records are delivered in stream order; without access control every record MUST be accessible | rfc8639 2.1, 2.4.2 to 2.4.5, 2.6 | done | internal/cp/netconf TestEstablishModifyDeleteKill; tests/35-netconf-notifications "A Periodic Push Carries The Subscribers Tree At Its Cadence" (netopeer2-cli's establish-push, delete-subscription), "The Subscription Ends With Its Session" |
| NC-75 | rfc8639 errors: establish may fail with encoding-unsupported, filter-unsupported, insufficient-resources, replay-unsupported and dscp-unavailable; modify with filter-unsupported, insufficient-resources and no-such-subscription; delete and kill with no-such-subscription (a nonexistent id, another subscriber's id, a configured subscription's id); over NETCONF the reply is error-type application, the error-tag of rfc8640's table and error-app-tag module:identity, and the yang-data error-info MUST carry the hints when any are given (filter-failure-hint; period-hint and the size hints for a datastore) and SHOULD NOT repeat the reason | rfc8639 2.4.6; rfc8640 7; rfc8641 3.8, Appendix A.1 | done | internal/cp/netconf TestEstablishModifyDeleteKill (the app-tags, the period-hint and filter-failure-hint yang-data) |
| NC-76 | rfc8639 state: subscription-terminated MUST be sent to a dynamic subscription's receiver when it ends other than by stop-time or its own delete (a kill-subscription, a publisher's choice), with the reason; subscription state change notifications are never filtered or dropped; the publisher MUST list ietf-subscribed-notifications in its YANG library with its supported features; `/streams` lists every stream with its description; `/subscriptions` lists dynamic subscriptions with their receivers' counters and state until they end | rfc8639 2.7, 2.7.3, 2.8, 2.9, 3.1, 3.3 | done | internal/cp/netconf TestEstablishModifyDeleteKill (kill's subscription-terminated), TestSubscriptionsProvider; tests/35-netconf-notifications "A Second Kind On One Session Is Operation-Not-Supported", "A Periodic Push Carries The Subscribers Tree At Its Cadence" (the list) |
| NC-77 | rfc8641 datastore subscriptions: a datastore and one selection filter per subscription; periodic updates at multiples of period from anchor-time (the first update's time when absent), each a push-update whose contents equal a retrieval with the same filter, an empty push-update when nothing is selected; on-change updates as push-change-update, a YANG patch from the state the previous update reported with create for new nodes, delete for removed ones and replace for changed values; dampening-period coalescing every change of the period into one record with the values in effect at its end, a changed-and-restored node still reported; sync-on-start (default true) sending a push-update first and MUST NOT when false; excluded-change dropping the named change types; a node that does not support on-change never in an on-change update; push-update and push-change-update carry the id; patch-id a counter from 0, reset by every push-update | rfc8641 3.1, 3.3, 3.5, 3.6, 3.7, 3.9, 3.10, 4.2, 4.3.2 | done | internal/cp/subscription TestStreamDampeningCoalesces, TestStreamAnchorAndStopTime; internal/cp/netconf TestPeriodicPush, TestOnChangePush; tests/35-netconf-notifications "Dampening Coalesces A Storm", "An On-Change Push Carries One Session's Arrival As A Patch" |
| NC-78 | rfc8641 management: modify-subscription changes the filter, the period and anchor-time, or the dampening-period, parameters not included MUST remain unmodified; resync-subscription of an on-change subscription on its own session MUST be followed by a push-update or an error; the datastore errors are cant-exclude, datastore-not-subscribable, on-change-unsupported, on-change-sync-unsupported, period-unsupported, update-too-big, sync-too-big, unchanging-selection and no-such-subscription-resync, with error-tags per rfc8640 and the hints in the datastore yang-data | rfc8641 3.8, 4.4.2, 4.4.4, Appendix A; rfc8640 7 | done | internal/cp/netconf TestEstablishModifyDeleteKill (modify, resync's refusals), TestOnChangePush (resync), TestPeriodicPush (modify) |
| NC-79 | rfc8641 reliability: the update records of one subscription MUST NOT be resequenced; an update known to be missing information MUST carry incomplete-update; a publisher that creates no update record at all MUST suspend the subscription; a periodic push-update with nothing selected MUST still be sent and an on-change push-update MUST NOT be sent when nothing is selected after access control | rfc8641 3.9, 3.11.1 | done | internal/cp/subscription TestEveryEntryOfAWaveReachesASlowStream (one goroutine, one trigger waiting a prefix), internal/cp/netconf TestPeriodicPush (the empty push-update); tests/35-netconf-notifications "A Slow Subscriber Drops A Batch And Not The CP" |

## Options the spec leaves open, and the choice

Each option: what the specification allows, what exists, the
candidates, a recommendation with its reason, and how the choice is
advertised in the hello or configured. Every recommendation is a
proposal for the grill and the ADR; the decisions Brandon must take
are listed at the end of the section.

### 1. Make or take: a Go server over our datastore, sysrepo and netopeer2, or a Go library

What exists, read at source on 2026-11-18 (study only, licenses
recorded for the no-copy rule of research/reference-repos.md):

- Go clients, no server: nemith/netconf (BSD-2-Clause, v0.0.4
  2026-01-08, last commit 2026-06-15; every rfc6241 operation as a
  typed request, subtree and XPath filters, with-defaults, chunked
  and end-of-message framing in `transport/frame.go`, SSH and TLS
  transports; payloads are opaque `encoding/xml`), Juniper/go-netconf
  (BSD-2-Clause, archived 2025-04-17 pointing at nemith/netconf; its
  1.1 receive path never parses chunk headers), scrapli/scrapligo v2
  (MIT, 2026-11-12; the protocol lives in libscrapli, a Zig shared
  object loaded over purego, with the full client operation set
  including get-data and action; v1.4.x is pure Go with a regexp
  framer), netascode/go-netconf (MPL-2.0), openshift-telco/
  go-netconf-client, cisco-ie/netgonf. openconfig/gnmic and
  openconfig/lemming have no NETCONF at all.
- Go session layers with a server side and nothing above it:
  andaru/netconf (Apache-2.0, last commit 2023-03-25, no release:
  hello exchange with the session-id direction checked, both
  framings in `framing/framing.go`, no transport, no operations, no
  datastore), damianoneill/net v2 (MIT, v2.8.0 2023-01-13, last
  commit 2026-04-01: an SSH listener that answers any subsystem
  request without checking its name, hello, and `<rpc>` dispatch to
  a caller's handler; a test harness for its client; the rfc6242
  codec adapted from andaru).
- Go servers: freeconf/netconf (Apache-2.0, 4 stars, last commit
  2024-01-27, no release; get, get-config, edit-config, close and
  kill-session, create-subscription and YANG rpc and action over
  freeconf/yang's own node model; advertises base:1.1 and
  notification:1.0 only; its TODO lists candidate, startup, locking,
  test-option, error-option, rollback-on-error and serial processing
  as not done; freeconf.org's compliance page lists rfc8040 and not
  rfc6241), sonic-net/sonic-netconf-server (Apache-2.0 text, Orange
  2024; get, get-schema and close-session only although it advertises
  writable-running, xpath, startup and 1.1; end-of-message framing
  alone; bound to SONiC's translib). beluganos/netconf is cgo against
  sysrepo 0.7 with netopeer2 as the server. No Go library implements
  the candidate, lock, commit, validate or confirmed commit side of
  rfc6241.
- XML from YANG in Go: goyang parses to `yang.Entry` trees and has
  no encoder of any kind; ygot renders rfc7951 JSON and gNMI
  Notifications (`ygot/render.go`) and has no XML; freeconf/yang
  (Apache-2.0, last commit 2024-07-22) has a schema-driven XML
  writer and reader over its own meta model, not goyang's.
- The external stack: sysrepo (github.com/sysrepo/sysrepo,
  BSD-3-Clause, v5.2.27 2026-10-14), libyang (CESNET, BSD-3-Clause,
  v6.4.13 2026-10-14), libnetconf2 (BSD-3-Clause, v4.6.4 2026-10-14)
  and netopeer2 (BSD-3-Clause, 2.8.21 2026-10-14). sysrepo's
  datastores are startup, running, candidate, operational and
  factory-default (`sysrepo_types.h`); data lives in its datastore
  plugins (JSON files under the repository path by default, MongoDB
  or Redis as options) with shared memory for the IPC; there is no
  master process, a process that links libsysrepo subscribes directly
  (`sr_module_change_subscribe` with the UPDATE, CHANGE, DONE and
  ABORT events, a CHANGE callback that fails aborts the commit;
  `sr_oper_get_subscribe` for pull operational data; `sr_rpc_subscribe`
  for rpc and action; `sr_notif_send`), and sysrepo-plugind hosts
  `.so` plugins. netopeer2 implements rfc5277, 6022, 6241, 6242,
  6243, 6470, 7589, 8071, 8341, 8525, 8526, 8639, 8640 and 8641 and
  ships a private-candidate module; its capabilities come from the
  ietf-netconf features enabled in sysrepo (writable-running,
  candidate, confirmed-commit, rollback-on-error, validate, startup,
  xpath, with-defaults, yang-library), :url left to manual
  configuration; authentication and listeners are configured in
  sysrepo through ietf-netconf-server, ietf-ssh-server,
  ietf-tls-server, ietf-keystore, ietf-truststore and
  ietf-x509-cert-to-name; NACM is on by default. Bindings: Python and
  C++ from the project, no Go; the Go bindings that exist are
  hiepon/go-sysrepo (2019, the 0.7 API), its 2025 fork, and
  mattiaswal/go-sysrepo ("Very much WiP", no license). A Go CP would
  reach sysrepo through cgo against libsysrepo or through a sidecar
  speaking sysrepo's C API, and libyang would need every osvbng module
  (the loader's refusals of must and when become libyang's
  acceptance, so the two schemas could diverge).

Candidates. (a) Take netopeer2 and sysrepo: a second datastore
beside ours holding a copy of running, candidate and startup, our
config component a sysrepo application subscribing to module changes
and translating each CHANGE event into one `Transaction` (and failing
the event to abort when the transaction is refused), our state
providers behind `sr_oper_get_subscribe`, our actions behind
`sr_rpc_subscribe`, every generation also written back so sysrepo's
running tracks ours when gNMI or the CLI commit; four C libraries
with their own release train in the CP image, cgo or a sidecar on
the CP's hot restart path, the confirmed commit, the locks and the
impact acknowledgement reimplemented twice or not at all (sysrepo has
no acknowledgement gate; a disruptive edit would commit in sysrepo
and be refused by us, leaving the two runnings apart), authentication
in sysrepo's ietf-netconf-server instead of the gNMI users and client
CA (two user stores), and a component model with a C process in the
middle of it (ADR 0016: components on a bus in one Go process, split
by a broker later). It is the full protocol surface on day one,
including everything this note defers. (b) Build on a Go library:
none exists for the server side above the session layer; the two
session layers are small (framing and hello) and one is unreleased
and unmaintained since 2023; what they offer is a weekend of code we
would own anyway. (c) Build a Go frontend over our datastore and
assembly, in `internal/cp/netconf` as a component (rule 7) beside
the gnmi package: `golang.org/x/crypto/ssh` for the transport
(Options 7), `encoding/xml` plus a goyang-driven encoder and decoder
for the data (Options 6), the operations mapped onto `Datastore` and
`StateSource` as Options 2 to 5 lay out, the protocol modules
hand-coded, the two IETF state modules as providers (Options 8). The
datastore grows three things it does not have (a candidate key apart
from the principal, a global lock, an exported tree validation) and
the schema gains the IETF data modules; nothing else in the CP
changes.

Recommendation: (c). The reasons are ADR 0019's: one datastore, one
transaction every frontend goes through, one authenticator, one
process; (a) is a second datastore and a second truth whose
reconciliation with ours is the hard part of the work, and the C
dependency ADR 0019 refused stands. The cost of (c) is the protocol
code itself, which (a) would make us write anyway as the sysrepo
plugin and the write-back, and the XML encoder, which no Go library
provides and which RESTCONF's XML and any future frontend reuses.
What (c) gives up is what (a) has that this note defers (NMDA,
notifications, NACM, TLS, call home), each of which is a bounded
addition over the same seam and each of which is listed with its
reason in the ledger. The ADR records (a) as the alternative
considered and the condition that would reopen it (an EMS that needs
the full rfc8639 and rfc8341 surface before the second issue can
ship it). Rejected outright: (b), there is nothing to take; and a
hybrid that uses libyang for the XML through cgo, a C dependency for
one encoder goyang's entries describe already.

Advertised in the hello (NC-24): `urn:ietf:params:netconf:base:1.0`,
`base:1.1`, `writable-running:1.0` (Options 3), `candidate:1.0`,
`confirmed-commit:1.1`, `rollback-on-error:1.0`, `validate:1.1`,
`with-defaults:1.0?basic-mode=explicit&also-supported=report-all`
(Options 6), `yang-library:1.0?revision=2019-01-04&module-set-id=...`
(Options 8 and 9), `urn:ietf:params:xml:ns:yang:ietf-netconf-monitoring`
with its revision, `urn:v6n:osvbng:netconf:capability:commit-options:1.0`
(Options 4), and every osvbng module as `<namespace>?module=<name>&
revision=<date>` (rfc6020 5.6.4's form, which rfc7950 5.6.4 keeps
beside the library). Not advertised: `startup`, `url`, `xpath`,
`notification`, `interleave`, `yang-library:1.1`, `ietf-netconf-nmda`.
### 2. The candidate model: NETCONF's shared candidate against our per-principal candidates, and the locks

What the spec allows. rfc6241 8.3.1 says the candidate "can be shared
among multiple sessions" and that a client "MUST assume that other
sessions are able to modify the candidate configuration at the same
time" unless it "has specific information that the candidate
configuration is not shared"; 7.5 defines the lock as global on a
datastore, lasting until unlock or the session's end, refused while a
candidate holds uncommitted changes or while another session's
confirmed commit is pending; 8.3.5.2 discards outstanding candidate
changes when the candidate lock is released. Nothing in rfc6241 makes
the candidate per session or per user, and nothing forbids it; the
vendors below ship both (Junos's shared candidate and its `configure
private` candidate, IOS XR's per-session candidate, SR OS's shared
candidate with exclusive and private modes).

What we have. One candidate per principal keyed by the principal
string (`Datastore.Enter(principal)`, GL-15), opened as a copy of
running at a base generation, no lock, a conflict at commit when
running moved (`ErrConflict`, GL-16), no timeout, process memory of
one CP instance (cp-config-and-reconcile.md "Open items"). The mi
service and the CLI use it; a gNMI Set is the one-shot form
(`Datastore.Transaction`).

Candidates. (a) One shared candidate for every NETCONF session, as
8.3.1's default reading: a new datastore object, a lock to make it
usable, a commit by one session carrying another's half-typed edits,
and the per-principal CLI candidate a second kind of candidate beside
it. (b) A private candidate per NETCONF session over the datastore's
per-principal candidate, keyed `netconf/<session-id>` so two sessions
of one user never collide on `Enter`, opened lazily at the first
operation that names `<candidate/>` (a copy of running at that
moment), committed under the session's username as the generation's
principal with frontend `netconf`, discarded by discard-changes,
commit, close-session, kill-session and the release of a candidate
lock (8.3.5.2). (c) Per-user candidates shared across a user's
sessions, the CLI's key reused: two EMS connections of one service
account would edit one candidate without a lock to protect them.
Recommendation: (b). It is what the datastore does today, it is what
GL-15 and GL-16 proved on the CLI, two of the three BNG vendors
offer it as a mode, and the shared candidate's hazard (8.4.1: another
session's edits "inadvertently altered or removed") never arises. The
datastore change is one: the candidate's key and the recorded
principal come apart (`Enter(key)`, `CommitRequest.Principal`), today
`Commit` looks the candidate up by `req.Principal`. The rpc-error for
a stale candidate is `operation-failed` with error-app-tag
`candidate-stale` and the two generations in error-message; the
candidate is kept so the client inspects, discards and re-edits, as
the CLI does. It is the "specific information" 8.3.1 asks the client
to have: documented in the design doc and the user guide, and the
candidate shows as this session's in `netconf-state/datastores`
(NC-48). Rejected: an automatic rebase of a stale candidate's diff
onto the new running (Junos private semantics), a merge nobody asked
for and GL-16's "never a merged surprise".

Locks. `<lock><target><running/>` is the one lock with teeth: 7.5
makes it block "SNMP and CLI requests to modify the resource", which
here means gNMI Set, the mi service's Commit and the CLI's commit.
That is a datastore feature: `Datastore.Lock(owner string)` and
`Unlock(owner)` held in the datastore beside the candidates,
`commitTree` refusing a commit whose request does not carry the lock
owner while the lock is held (gNMI answers FailedPrecondition "locked
by netconf session N", the mi Commit the same, NETCONF `in-use` per
8.3.4.1 and `lock-denied` with the holder's session-id in error-info
per Appendix A). The lock is refused while another session's
confirmed commit is pending (7.5 third condition, `Datastore.Pending`)
and released by unlock, close-session, kill-session and the
connection's loss (2.1, NC-3). `<lock><target><candidate/>` on a
private candidate protects nothing from anyone, so it is granted
unless this session's candidate already holds uncommitted changes (7.5
second condition, honoured literally), recorded in `netconf-state`,
and its release discards the candidate's outstanding changes
(8.3.5.2). No lock timeout: 7.5 leaves the server free to close an
inactive session and the lock goes with it; a lock held by a dead
client is broken by kill-session from another session, which is the
tool 7.5 names; nothing is invented (rule 8a).

:startup and :url. Not advertised (NC-35, NC-36): running persists
as generations and is what a CP loads (ADR 0050 point 2), so a
startup datastore would be a second copy with nothing to say; a URL
source would be a second bootstrap path beside the chart's seed (ADR
0050 point 4). copy-config and delete-config therefore accept
`<candidate/>` and `<running/>` only: `copy-config` running to
candidate is `discard-changes` by another name, candidate to running
is a commit, inline `<config>` to candidate replaces the candidate's
tree whole (`Tree.ReplaceJSON` at the root, from XML), inline to
running is one `Transaction`; `delete-config` of running is refused
(7.4), of candidate it is a discard. Every other target is
`invalid-value`.

### 3. :writable-running

What the spec allows. 8.2: the capability "indicates that the device
supports direct writes to the running configuration datastore", that
is edit-config and copy-config with `<running/>` as target. A server
may advertise :candidate alone (Junos does; IOS XR does; SR OS
advertises both).

Candidates. (a) :candidate only: every EMS flow is lock, edit-config
candidate, validate, commit, unlock. (b) :writable-running as well:
an edit-config on running is one `Datastore.Transaction`, exactly the
path a gNMI Set takes (`server.go` Set), validated and committed
atomically or refused, one generation per RPC, under the running
lock. Recommendation: (b). ADR 0019's "no frontend bypasses the
transaction" is kept because the transaction is what the RPC runs;
ncclient's `edit_config` defaults its target to running and a
one-shot `netconf_config` task in Ansible writes running unless told
otherwise, so (a) would refuse the simplest client with
`invalid-value` for no gain. What (b) does not offer: a multi-RPC
edit of running (every RPC is its own commit), which is what the
candidate is for.

### 4. The confirmed commit and osvbng's commit parameters

What the spec requires. 8.4.1 and 8.4.5.1 (NC-28 to NC-31): revert
unless confirmed within confirm-timeout (600 s), the follow-up resets
the timer, persist and persist-id move the confirmation to any
session, the issuing session's termination reverts unless persist,
reboot reverts, cancel-commit reverts now; 7.9: a kill-session of the
issuing session reverts.

What we have, built against gNMI's commit-confirmed extension
(specs/gnmi/gnmi-commit-confirmed.md): `CommitRequest.Confirmed`,
`Timeout`, `ConfirmToken` (the client's id, else `newToken`), the
follow-up keeping the original revert target and resetting the timer
(`commitTree`), `Confirm(token)`, `SetTimeout`, `CancelCommit(token)`,
`expire` and `revert` as a forward commit by principal `system`, the
restart restore (CFG-40), and the gNMI server's rule that a Set with
operations is refused while a confirmed commit is pending. Our token
is always present; NETCONF's persist token is optional.

Mapping, no datastore change. `<commit><confirmed/>` without persist:
`Confirmed: true`, `Timeout: confirm-timeout`, `ConfirmToken`
generated and held on the session; the confirming `<commit/>` from
that session is `Confirm(token)` (when the session's candidate also
holds changes, a `Commit` with `Token` set, which `commitTree` treats
as the confirming commit with changes, 8.4.1 "MAY introduce
additional changes"); a follow-up `<commit><confirmed/>` is a
`Commit` with `Token` and `Confirmed`; a `<commit/>` from another
session while one is pending is `in-use` (8.3.4.1's spirit and the
gNMI rule); the session's close, kill or connection loss before
confirmation is `CancelCommit(token)` (NC-30, NC-23). With
`<persist>`: `ConfirmToken` is the persist value, the session holds
nothing, and `<persist-id>` on any session is the `Token`
(`ErrBadToken` is `invalid-value`, 8.4.4.1). `<cancel-commit>` with
or without persist-id is `CancelCommit`. Reboot: already the
datastore's (CFG-40).

The osvbng parameters. Two things every commit on osvbng carries that
rfc6241's commit has no element for: the acknowledged impact classes
(ADR 0022, CFG-45: a disruptive change is refused unless the
principal names its class) and the generation's message. gNMI carries
them as a SetOptions extension; the mi service as fields. NETCONF's
own extension mechanism is a capability (Appendix D's template):
`urn:v6n:osvbng:netconf:capability:commit-options:1.0` advertised in
the hello, with a module `osvbng-netconf` augmenting `/nc:commit/
nc:input` and `/nc:edit-config/nc:input` with `acknowledge-impact`
(a leaf-list of the impact classes) and `message`, exactly as
ietf-netconf-with-defaults augments the inputs (rfc6243 5). A commit
or a running edit-config without the acknowledgement of a disruptive
change fails `operation-failed` with error-app-tag
`impact-unacknowledged` and the entities that would drop in
error-info, the same words the gNMI FailedPrecondition carries. The
alternative, treating every NETCONF commit as acknowledging
everything, would let an EMS drop 48k sessions by a typo and
contradicts ADR 0022. Recommendation: the capability and the module.
Decision for Brandon: the capability's URN under `urn:v6n:osvbng:` (the
modules' namespace root) is proposed; nothing else in the product
has needed one.

### 5. :validate:1.1 and :rollback-on-error against Validate and the atomic commit

What the spec requires. 8.6: validate on a datastore or on inline
config "checks at least for syntax errors"; test-option on
edit-config: test-then-set (default), set, test-only. 8.5 and 7.2:
rollback-on-error restores the target to its state at the start of
the edit-config; stop-on-error aborts at the first error;
continue-on-error records every error and answers with them.

Mapping. `<validate><source><candidate/>` is `Datastore.Validate`
(schema plus every verifier); `<validate><source><config>` is the
same validation over a tree built from the XML (an exported
`Datastore.ValidateTree`, today `validate` is unexported); the
errors are one `rpc-error` each with error-path from the error's
path, as `ErrInvalid` joins them. test-option on a candidate target:
the candidate is allowed to be invalid between edits (a leafref's
target may arrive in the next edit-config), so `test-then-set`
validates what an edit can validate alone, the schema's syntax (the
tree already types every value at edit time, `Tree.SetLexical`,
`MergeJSON`), and the verifiers run at validate and commit, which is
8.6.1's "at least for syntax errors" and what Junos and SR OS do
(candidate validation at commit); `test-only` is the same test
without the set. On a running target `test-then-set` is the
`Transaction` itself: validate everything, commit, or change nothing.
error-option on a candidate: `stop-on-error` applies the edit's
operations in document order and stops at the first error with the
earlier ones applied, as 7.2 says; `rollback-on-error` applies them
to a clone of the candidate and swaps it in on success, so the
candidate is untouched on failure; `continue-on-error` applies every
operation it can and answers with every error. On running every
option yields an unchanged running, which 7.2 permits (an abort
before a commit changes nothing). Recommendation: advertise
:validate:1.1 and :rollback-on-error, map as above. Rejected:
refusing stop-on-error's partial application and silently behaving
as rollback (a client that relies on the default's documented
behaviour would see a different candidate).

### 6. XML encoding of the tree, subtree against XPath filtering, and which library does what

What the spec requires. rfc7950's XML encoding rules (NC-50): every
identifier in its module's namespace (7.1.3), a container, leaf,
leaf-list entry and list entry as an element, a choice without a
wrapping element, list keys in schema order; rfc6241 7.2: the config
contents in the model's namespace; rfc6241 6: subtree filtering with
namespace wildcard, containment, selection and content match nodes;
rfc6241 8.9: XPath 1.0 with the model's namespaces in scope.

What we have. `Tree` holds nodes with their `*yang.Entry`, lexical
values and canonical key strings; codec.go encodes and decodes
rfc7951 JSON by walking `Node` and `yang.Entry` (module-qualified
names where the module changes); `Tree.MergeJSON`, `ReplaceJSON`,
`SetLexical` and `Delete` take decoded JSON values; `Schema.Resolve`
takes a `Path`. The XML encoding is the same walk with a different
serializer: the element name is the entry's name, the namespace the
module's `urn:v6n:osvbng:*` namespace (goyang's `Entry.Namespace()`),
the value the lexical string, so a `Tree.EncodeXML(p, defaults,
filter)` beside `EncodeJSON` and a `DecodeXML` producing the same
decoded shape `MergeJSON` takes (an `encoding/xml` token stream
resolved against the schema's children, element by element, the
module from the namespace) are the two new functions; the operation
attribute of 7.2 rides the decoder as a per-element annotation the
edit-config handler consumes. Nothing in Go does this for goyang
entries (Options 1); ygot has no XML; freeconf/yang's writer is for
its own model and is Apache-2.0 study material at most.

Subtree filtering (NC-38) is a second walk: the filter's XML is
resolved against the schema the same way as config, every containment
node narrows the walk, a selection node selects a subtree, a content
match node compares the lexical value, and the output tree is encoded
with ancestors and keys per 6.3; the namespace wildcard is the
schema's rule that top-level names are unique (schema.go's refusal of
duplicate top-level names makes `xmlns=""` unambiguous). This is the
mandatory base of get and get-config and what ncclient, netopeer2-cli
and the EMS flows send.

XPath (NC-37). Candidates: (a) antchfx/xpath and antchfx/xmlquery
(MIT, v1.3.9 and v1.5.2 of 2026-10-05, both touched in 2026-11):
XPath 1.0 over an XML DOM with namespaces, without id(), key() and
document(), node values as strings, so a predicate like
`[speed-mbps > 1000]` compares strings unless the DOM is built with
canonical lexical values (ours are canonical already); evaluating
means rendering the requested subtree to a DOM first, which at 48k
sessions is the whole subscribers tree per request; (b) an evaluator
over `Node` directly, written here; (c) defer. Recommendation: (c)
for the first implementation and (a) as the study for its own issue,
after tests/34 shows which XPath forms the EMS clients actually send.
schema.go already refuses `must` and `when` for the lack of a trusted
evaluator; the day one is chosen for :xpath it is the day those
refusals are revisited, which is a YANG modeling decision (research/
yang-modeling.md) and not this issue's.

with-defaults (NC-54, NC-55). The tree distinguishes a leaf a client
set from one it did not (codec.go's `defaults` flag adds schema
defaults on the way out; the stored tree holds explicit nodes only),
which is rfc6243's `explicit` basic mode exactly; `report-all` is the
flag on; `trim` would omit set leaves equal to their default, a third
walk nobody asks for. Recommendation: advertise `with-defaults:1.0?
basic-mode=explicit&also-supported=report-all`, implement the
ietf-netconf-with-defaults augmentation on get, get-config and
copy-config, `invalid-value` for trim and report-all-tagged. gNMI Get
keeps reporting defaults in use (CFG-13); the two frontends differ
here by specification, not by choice.

Libraries, summed up: `encoding/xml` (standard library) for tokens
and namespaces, goyang `yang.Entry` for the schema walk, nothing new
in go.mod for the data path; `golang.org/x/crypto/ssh` for Options 7;
antchfx/xpath and xmlquery considered and not added until :xpath.

### 7. Transport: the SSH subsystem, the Go SSH server, authentication against the gNMI listener's users, TLS and call home

What the spec requires. rfc6242 (NC-40 to NC-45): the "netconf"
subsystem, port 830 by default and configurable, the SSH username as
the NETCONF username, both identities verified before any data,
hello then `]]>]]>`, chunked framing under base:1.1; rfc6241 2.2 and
2.3: SSH mandatory, the transport authenticates and names the
principal; rfc7589 for TLS (mutual X.509, cert-to-name, port 6513);
rfc8071 for call home (the server dials 4334 or 4335).

The Go SSH server. `golang.org/x/crypto/ssh` (BSD-3-Clause, v0.59.0
2026-11-11, last commit 2026-11-15; not in go.mod today, direct or
indirect, so one new dependency): `ssh.ServerConfig` with
`PasswordCallback`, `PublicKeyCallback` and
`KeyboardInteractiveCallback`, `NewServerConn` over a `net.Conn`,
session channels whose requests include the
generic `subsystem` request carrying the name; the server accepts
the channel, answers the request whose name is `netconf` and refuses
every other (`shell`, `exec`, `pty-req`, another subsystem), then
runs the framer over the channel. The library has no NETCONF
awareness and needs none; freeconf/netconf's ssh.go checks the
subsystem name the same way, and sonic-netconf-server does it through
gliderlabs/ssh over this library.
Recommendation: x/crypto/ssh directly, no wrapper library.

Authentication. The NETCONF username is the SSH username (NC-40) and
the datastore records it as the generation's principal, so the
principal space is the gNMI listener's: `PasswordCallback` verifies
against the users file's `user:password` entries (`StaticAuth.
Passwords`, `LoadStaticAuth`), and the token entries do not apply
(SSH has no bearer credential; a controller that holds a token uses
gNMI). Public keys: the users file has none and the spec's "local
policy" (rfc6242 6) needs one; candidates are (a) an OpenSSH
`authorized_keys` file per user under a directory the CP is given
(`-netconf-authorized-keys-dir`, the chart mounting a Secret with one
key per user), the format every operator and EMS already produces;
(b) a key column in the users file (a format of our own, rule 8a);
(c) passwords only. Recommendation: (a); the lab's EMS clients use
keys and so do operators, and the format is OpenSSH's, not ours. The
host key: `-netconf-host-key <pem>`, a chart Secret
(`netconf.hostKeySecretName`), generated once by the operator or the
chart's install documentation, never by the CP at start (a key that
changes on every pod restart would fail every client's known_hosts
and teach operators to disable host key checking). The listener:
`-netconf-listen <addr>` default `:830` when the host key is given,
off when it is not, so the compose rig and the suites that do not
need it carry nothing; no insecure mode exists because SSH has none.
Every authentication outcome goes on the audit line as the gNMI
listener's does (GL-22: the username attempted, the peer, the
outcome, never the credential), and every session start and end, lock,
commit and kill-session is audit-logged with the session-id and the
username.

TLS and call home. rfc7589 would reuse the gNMI listener's
certificate, key and client CA (`ListenerCredentials`) with the
cert-to-name mapping choosing the username from the client
certificate (rfc7589 7), which is the one place the client CA would
name a principal (GL-8 chose the metadata for gNMI; TLS NETCONF has
no metadata). rfc8071 is the server dialing the EMS. Recommendation:
both deferred (NC-64, NC-65) until an EMS asks: the single-node
deployment of ADR 0003 has no NAT between the EMS and the CP, and SSH
is what the oracles and the vendors' EMS integrations use first. The
listener's shape (one `net.Listener` per transport handing a framed
connection to the session layer) keeps TLS a second listener and call
home a dialer, both bounded.

### 8. ietf-netconf-monitoring, ietf-yang-library and get-schema

What the spec requires. rfc7950 5.6.4: a NETCONF server MUST
implement ietf-yang-library and advertise yang-library:1.0 with
revision and module-set-id (NC-46); rfc8525 keeps `/modules-state`
deprecated and SHOULD-populated and adds `/yang-library` with
content-id (NC-47); rfc6022 is optional but is how an EMS discovers
and fetches the modules (`/netconf-state/schemas`, `get-schema`,
NC-48, NC-49) and how an operator sees sessions and locks.

Mapping. Both are `config false` trees, so they are state providers
(ADR 0044 point 1) registered by the netconf component beside its
module: `/netconf-state` (capabilities from the hello builder,
datastores with the locks and the sessions' candidates, schemas from
`Schema.Modules` plus the IETF modules the frontend itself
implements, sessions from the session table, statistics from the
component's counters) and `/yang-library` plus `/modules-state`
(every module with revision, namespace and conformance; content-id
and module-set-id a hash of the sorted module list and revisions, so
it changes whenever the set does). `get-schema` returns the module
text the components embed (`Module.YANG`) and the IETF modules'
text; the format is `yang` only, `yin` is `invalid-value`. gNMI
Capabilities keeps reporting the modules as today; the two trees are
readable over gNMI too, for free, since they are providers.
Recommendation: both in the first implementation. An EMS that cannot
fetch the schema cannot build a form; monitoring is how tests/34
asserts a lock's holder. The IETF modules the frontend needs in the
assembled schema are ietf-netconf-monitoring, ietf-yang-library,
ietf-datastores, ietf-yang-types and ietf-inet-types (ietf-netconf
and ietf-netconf-with-defaults define protocol operations, not data
nodes, and are handled as protocol in the frontend, not loaded as
schema); read at 2026-11-18, none of the data modules carries `must`,
`when`, `anydata` or `anyxml` (ietf-netconf-monitoring's one `anyxml`
is get-schema's output, a protocol element), so the loader accepts
them unchanged.

### 9. NMDA: get-data or classic get

What the spec says. rfc8342 5.3 defines operational as the datastore
of what is in use; rfc8526 2 makes an NMDA server implement
ietf-netconf-nmda, the operational datastore and ietf-yang-library
2019-01-04 and advertise yang-library:1.1 (NC-61); classic NETCONF
serves state through `get` (rfc6241 1.4, 7.7) and config through
`get-config`.

What we have. The operational assembly of ADR 0044 is already NMDA-
shaped: config false nodes from providers, re-exported configuration
from the applied generation (OS-19), remnant and missing resources per
rfc8342 5.3.1 and 5.3.2, nothing persisted (OS-21); gNMI Get serves
CONFIG, STATE, OPERATIONAL and ALL from it (`Server.Get`,
`StateSource`).

Candidates. (a) Classic first: `get` is `StateSource.State` over a
clone of running (gNMI's ALL) encoded in XML through the subtree
filter; `get-config` is running or the candidate; no NMDA
capability. (b) NMDA from the first commit: get-data on `running`,
`candidate`, `operational` (and `intended`, equal to running, rfc8342
5.1.4), edit-data, the augmented lock, unlock and validate,
yang-library:1.1, ietf-origin. Recommendation: (a), NMDA deferred
(NC-61). Every oracle and every EMS flow in this note starts with
`get` and `get-config`; netopeer2 is the only NMDA-capable party in
the lab and it speaks classic too; and (b)'s extra is thin once (a)
exists (a datastore parameter on four operations over the same
assembly), so nothing in (a) is thrown away. The hello advertises
yang-library:1.0 (rfc7950 5.6.4) until then.

### 10. Notifications: R-62 by rfc5277 or by rfc8639 and rfc8641

What the spec offers. rfc5277: `create-subscription` on a stream (the
NETCONF stream MUST exist), XML notifications with eventTime, one
subscription per session, other operations only with :interleave
(NC-62); rfc6470 defines the base events an EMS wants first
(netconf-config-change with the edits, netconf-session-start and
-end, netconf-confirmed-commit, NC-67). rfc8639 with rfc8640's
binding: dynamic subscriptions by RPC (establish, modify, delete,
kill), the subscription dying with its session, the error yang-data;
rfc8641: datastore subscriptions, periodic (period, anchor-time) and
on-change (dampening, sync-on-start, push-change-update as a YANG
patch), which is R-61's "configurable cadence or on-change" verbatim
(NC-63). rfc8640 3: one session never carries both kinds, and
notification:1.0 is advertised only when rfc5277 is implemented.

What we have. gNMI Subscribe STREAM with ON_CHANGE from
`config.committed` and `state.changed` and SAMPLE on a timer
(`subscribe.go`), the diff per stream against what it last sent, the
heartbeat, a slow stream dropping a batch (OS-35). rfc8641's
on-change is that machinery with a YANG patch instead of gNMI
updates; its periodic is SAMPLE; rfc5277's config-change event is the
generation's diff.

Recommendation: defer publication to the second NETCONF issue (NC-59)
and ship both there: rfc5277 with the NETCONF stream carrying
rfc6470's events (what ncclient's `create_subscription` and every EMS
alarm feed expects) and rfc8641 YANG-push over rfc8640 for R-62's
state publication (the only standard shape for "operational state at
cadence or on change" in XML), on one `Subscription` abstraction the
gNMI frontend and the NETCONF frontend share, which rule 9 wants
anyway. The first issue ships retrieval (R-59) and configuration
(R-57, R-76) and advertises neither notification capability. Decision
for Brandon: both in the second issue (recommended) or rfc5277 alone
first.

### 11. RESTCONF (R-60, R-63, R-77, all SHOULD)

rfc8040 is "a subset of NETCONF functionality" (1.2) over HTTPS with
X.509 (2.1 to 2.5), JSON or XML, with datastore and data resources
(3.4, 3.5), entity tags for edit collision prevention (3.4.1), no
candidate, no lock, no confirmed commit. On our side it is a third
frontend over the same datastore and assembly: one `Transaction` per
PUT, POST, PATCH or DELETE, the JSON encoder we have, the XML encoder
this issue builds, the state assembly for GET, and a server-sent
events stream for notifications (rfc8040 6). Recommendation: defer
(NC-66), with the ADR recording why: every row is a SHOULD, gNMI
serves the JSON case (OS-4), no EMS or operator has asked, and the
frontend seam (Options 1 and the no-lock-in section) makes it a
bounded addition when one does. Decision for Brandon: defer
(recommended) or schedule after the notifications issue.

### 12. The Robot oracle for tests/34

What a client must drive and assert, non-interactively, in
containerlab: the hello's capabilities, lock and unlock, edit-config
into the candidate and into running, validate, commit, confirmed
commit with timeout, persist and cancel, discard-changes, get-config
with a subtree filter, get with state, get-schema, kill-session, and
later notifications. Read on 2026-11-18:

- ncclient 0.7.1 (Python, Apache-2.0, PyPI 2026-03-15, repo pushed
  2026-08-20): `manager.connect(host, port=830, username, password,
  key_filename, hostkey_verify=False, device_params={'name':
  'default'})`; `lock`, `unlock`, `edit_config(config, target,
  default_operation, test_option, error_option)`, `validate(source)`,
  `commit(confirmed, timeout, persist, persist_id)`,
  `cancel_commit(persist_id)`, `discard_changes`, `get_config(source,
  filter=('subtree', xml))` and `('xpath', expr)`, `get(filter)`,
  `get_schema(identifier, version, format)`, `copy_config`,
  `delete_config`, `kill_session`, `close_session`,
  `create_subscription` with `take_notification`, `dispatch` for a
  raw rpc (the `<action>` and any NMDA get-data), `server_capabilities`
  from the hello; base:1.1 chosen automatically when both sides
  advertise it. It is what Ansible's netcommon `netconf_config`,
  `netconf_get` and `netconf_rpc` drive (8.8.0, 2026-11-12), so
  proving against it proves the most common EMS-side automation. No
  official container image; it installs into tests/.venv as
  robotframework does (tests/rf-run.sh).
- netopeer2-cli (C, BSD-3-Clause, netopeer2 2.8.21 2026-10-14; the
  `sysrepo/netopeer2` image on Docker Hub, pushed 2025-05-16): every
  operation including `commit --confirmed --confirm-timeout --persist
  --persist-id`, `cancel-commit`, `get-config --filter-subtree`,
  `--filter-xpath`, `--defaults`, `get-schema`, `get-data`,
  `subscribe` and the rfc8639 verbs, `user-rpc --content`; scripted
  through stdin (`cli/sample_script.sh`); `knownhosts --mode skip`
  for the lab; `auth pref publickey` and `auth keys add` for key
  authentication; a password is prompted and no flag supplies it, so
  a non-interactive run authenticates by key. libnetconf2 always
  advertises base:1.1 and no switch forces 1.0.
- yangcli (yuma123 2.15, BSD-3-Clause and MIT, tarballs 2026-11-05
  and 2026-11-18): `--batch-mode`, `--run-command`, `--run-script`,
  `--user`, `--password`, `--protocols netconf1.0,netconf1.1` (the one
  client that can force end-of-message framing); no container image.
  yangcli-pro is a proprietary binary.
- Robot libraries: `robotframework-ncclient` 0.1.8 is from 2017,
  archived, without confirmed commit, subscriptions or get-schema;
  nothing else is on PyPI.
- scrapligo v2 (Go, MIT, v2.0.3 2026-11-12): the full client set over
  libscrapli's FFI, `Commit` ignoring its options so a confirmed
  commit is a raw rpc; a Go client beside our Go server would also
  test nothing we do not write.
- gnmic has no NETCONF; bngblaster has no NETCONF client or server
  (its docs and tree hold no mention) and stays the subscriber oracle
  under the lab's sessions.

Recommendation: ncclient as the oracle, in a small Python keyword
library under `tests/lib` (the shape of tests/lib/gnmi-updates.py and
the bngblaster keywords), pinned beside robotframework in
tests/rf-run.sh's venv, run from the lab host against the CP
container's published port 830 with a lab host key from a keyword
beside tests/lib/lab-certs.sh; every assertion is a Robot test case
over the XML it returns (keys, values, error-tags). netopeer2-cli in
the `sysrepo/netopeer2` image as a second node for two cases only:
the hello and chunked framing against a second independent
implementation, and key authentication (its scripted mode has no
password). yangcli is kept in reserve for a base:1.0 end-of-message
case if a unit test with a hand-written framer is judged not enough.
Rejected: the Robot ncclient library (dead, incomplete), scrapligo (a
Go client proving a Go server, and the gnmic precedent is a separate
implementation), netopeer2-cli alone (no password path, replies to
files the suite would grep).

### Decisions for Brandon

Each with the recommendation above. Asked on 2026-11-18, every
recommendation taken; ADR 0061 records them as its points 1 to 14.

1. Make or take: a Go frontend over our datastore (recommended),
   against sysrepo and netopeer2 beside the component model.
2. The candidate NETCONF sees: a private candidate per session over
   the per-principal datastore candidate (recommended), against one
   shared candidate with locks.
3. A global running lock in the datastore that gNMI and the CLI
   honour (recommended; it is what rfc6241 7.5 requires of a lock).
4. :writable-running advertised, one transaction per RPC
   (recommended), against :candidate only.
5. The osvbng commit-options capability and module for the impact
   acknowledgement and the message (recommended), against treating a
   NETCONF commit as acknowledging everything.
6. :xpath deferred to its own issue (recommended), against
   antchfx/xpath in the first implementation.
7. with-defaults advertised with basic-mode explicit and report-all
   also supported (recommended).
8. Authentication: passwords from the gNMI users file plus an
   OpenSSH authorized-keys directory for keys, the host key from a
   Secret, port 830 (recommended); TLS and call home deferred.
9. Classic get first, NMDA deferred (recommended).
10. Publication in a second issue carrying both rfc5277 with rfc6470
    and rfc8641 over rfc8640 (recommended), against rfc5277 alone.
11. RESTCONF deferred with the reason recorded (recommended).
12. ncclient as the oracle with netopeer2-cli for two cases
    (recommended).

## v0 behavior and audited defects

v0 (osvbng at main) has no NETCONF and no YANG: its northbound was a
REST API with an OpenAPI-generated CLI, Prometheus for monitoring
(research/porting-discipline.md "Monitoring surface": "v0 is
Prometheus-only with no gNMI or NETCONF"). There is nothing to port,
nothing to audit and no provenance to record (ADR 0085). The v0
defects that bear on this frontend are the ones already recorded
against the datastore and the gNMI listener, which the frontend
inherits by sitting on them: the rollback that always failed
(config-datastore.md, "v0 behavior"), the global config lock a dead
client held until its discard (gnmi-listener.md, Options 4), the
plaintext gateway always on beside TLS. Options 2 keeps the lock a
session's and releases it with the connection (rfc6241 7.5), which is
what v0's lock lacked.

## Oracles and real equipment

Clients, the detail in Options 12: ncclient 0.7.1 (Apache-2.0), the
library under Ansible netcommon 8.8.0's netconf modules; netopeer2-cli
from netopeer2 2.8.21 (BSD-3-Clause) in the `sysrepo/netopeer2`
image; yangcli from yuma123 2.15 (BSD-3-Clause); scrapligo v2.0.3
(MIT) as a Go client; no maintained Robot library. Framing: ncclient
and libnetconf2 pick base:1.1 and chunked framing whenever the server
advertises it, yangcli's `--protocols` can hold a session at 1.0, so
the end-of-message path (NC-42) is proven by yangcli or by a unit test
with a hand-written 1.0 client. Host keys: ncclient `hostkey_verify=
False`, netopeer2-cli `knownhosts --mode skip`, Ansible
`host_key_checking: false`; a lab generates one host key per run and
the suite's keywords trust it, never the skip. Passwords: ncclient and
yangcli take one on the command line or in code; netopeer2-cli
prompts and has no flag, so it authenticates by key in a script.
bngblaster (0.9.30, the subscriber oracle) has nothing to do with
NETCONF and nothing in it mentions the protocol; it keeps the
subscribers online under tests/34's `<get>` and action cases.

Real equipment, from first-party documentation fetched on 2026-11-18
(the local corpus holds no vendor NETCONF text: `vendors/` has only
nokia-conf-subscriber-mgmt.yang and `other_vendors/` names NETCONF as
a feature line for 5x9, 6WIND and netElastic). What the three BNG
operating systems do where this note had to choose:

- Cisco IOS XR (Programmability Configuration Guide, NCS 5500, 26.x,
  "Use NETCONF Protocol to Define Network Operations with Data
  Models", cisco.com): the netconf-yang agent on port 830 by `ssh
  server v2` and `netconf-yang agent ssh`, 1.0 or 1.1 at the client's
  choice since 7.3.1 ("the RPC requests begin with #<number> and end
  with ##"); the hello sample shows base:1.0, base:1.1,
  writable-running:1.0, xpath:1.0, validate:1.0 and 1.1,
  rollback-on-error:1.0 before Cisco's snip; the chapter's edit-config
  example targets `<candidate/>` then `<commit/>`, the lock example
  locks `<running/>`, with-defaults has its own section; a candidate
  per client is implied ("Commit request from other clients, and Get
  request on the candidate datastore of another client are
  rejected" during a long commit); AAA authorization gates the data
  rules and NETCONF accounting goes to syslog or TACACS+; YANG-push
  arrived in 25.3.1 over UDP notifications only, not as a NETCONF
  dynamic subscription. Confirmed commit over NETCONF, public key
  authentication and NMDA were not found on the fetched pages (not
  verified).
- Juniper Junos (NETCONF XML Management Protocol Developer Guide,
  juniper.net): `set system services netconf ssh` on 830, `ssh -p 830
  -s netconf`; the hello shows base:1.0, base:1.1 (with
  `version-1.1`), candidate:1.0, confirmed-commit:1.0, validate:1.0,
  url:1.0?scheme=http,ftp,file and the junos namespaces; no
  writable-running, no xpath, no with-defaults, no yang-library in the
  samples; chunked framing only under `rfc-compliant` plus
  `version-1.1`. The candidate is shared by default ("everyone can
  make configuration changes and commit all changes"), `<lock>` on it
  is configure-exclusive and "all changes made to the candidate are
  discarded" when the session ends or unlocks before a commit (the
  8.3.5.2 behaviour Options 2 adopts); the private candidate is the
  Junos XML extension `<open-configuration><private/>`, "created as a
  copy", "lost if the session ends", whose commit "fails ... if the
  regular candidate is locked by another user", and "the confirmed
  commit operation is not available when committing a private copy".
  Confirmed commit: `<confirmed/>` with `<confirm-timeout>`, default
  600 s, rollback by committing the previous configuration; no
  persist (confirmed-commit:1.0). Authentication: SSH's own, local
  users with a class or RADIUS and TACACS+, public keys under the
  user's `authentication`. Notifications: rfc5277 create-subscription
  with notification:1.0 and interleave:1.0, top-level filters only on
  Junos Evolved.
- Nokia SR OS (25.10 System Management Guide, NETCONF chapter,
  documentation.nokia.com): SSH subsystem on a configurable port, 830
  default, in-band or out-of-band, call home supported; the hello
  shows base:1.0, base:1.1 (chunked beside EOM), candidate:1.0,
  confirmed-commit:1.1, validate:1.0 and 1.1, startup:1.0,
  url:1.0?scheme=ftp,tftp,file, with-defaults:1.0, notification:1.0,
  interleave:1.0, yang-library:1.0, ietf-netconf-monitoring,
  ietf-netconf-nmda, ietf-datastores and ietf-origin; not supported:
  writable-running (an edit-config to running is refused "writable-
  running capability is not supported") and the xpath filter;
  rollback-on-error is accepted as an error-option and "stop-on-error
  behaves the same as a rollback-on-error" (the running-target rule
  Options 5 adopts); operational is read by `<get-data>` once NMDA is
  enabled; get-schema and YANG 1.1 `<action>` supported. The
  candidate is shared and global; locking the candidate "implicitly
  locks both the <running> and <candidate> datastores" and an
  edit-config to candidate places an implicit lock on running that
  blocks classic CLI and SNMP sets until discard or commit; the
  private candidate is a client capability `urn:nokia.com:nc:pc` sent
  in the client's hello, "created as a copy of the running
  configuration when the first RPC that requires a candidate is
  used" (the lazy opening Options 2 adopts). Confirmed commit:
  confirmed, confirm-timeout (600 s default), comment, persist,
  persist-id, cancel-commit; "any follow-up commit and the confirming
  commit must be issued on the same session" without persist.
  Authentication: `access netconf` in the local user profile or the
  RADIUS default template, public keys per user with password
  fallback, `netconf base-op-authorization lock` gating the lock.
  Notifications: rfc5277 with a log-id configured `to netconf` as a
  stream, netconf-config-change events; Nokia points at gRPC
  ON_CHANGE telemetry for change tracking.

What an EMS does with NETCONF against a BNG, from the three guides
and TR-459 4.2.3.1 and 5.3: discover the modules from the hello and
get-schema or the YANG library, lock running or the candidate,
edit-config into the candidate (or straight into running where the
vendor allows it), validate, commit, confirmed when the change can cut
its own path, with the confirming commit after a liveness check, and
unlock; read state with get and a subtree filter (the xpath filter is
absent on two of the three), subscribe to the NETCONF stream for
config-change and session events, and push YANG-push or gRPC
telemetry for counters. Every element of that flow is in the first
implementation except the subscription, which is the second issue
(Options 10). The three vendors agree on 830, SSH subsystem, base:1.1
with chunked framing, :candidate, :validate and :confirmed-commit, a
600 s default, and a private candidate as a session-scoped copy of
running; they disagree on :writable-running (Cisco yes, Juniper and
Nokia no), :xpath (Cisco yes, Juniper and Nokia no), :startup and
:url (Nokia and Juniper yes, from a boot-config lineage osvbng does not
have), and NMDA (Nokia only). The recommendations above sit inside
that agreement and take the Cisco side on :writable-running for
ncclient's and Ansible's default target.

## No-lock-in and resilience answers

Rule 9, the four questions, plus the frontend question this issue is
about:

- A second frontend touches no core, no component and no YANG module.
  The seam is the one every frontend already uses: `Datastore`
  (Enter, the candidate's tree, Validate, Commit with its
  CommitRequest, Discard, Rollback, Transaction, Confirm, SetTimeout,
  CancelCommit, Pending, History) for configuration, `StateSource`
  (the assembly over the providers, ADR 0044 point 1) for state,
  `ActionSource` for actions, `Authenticator` and the users file for
  the principal, the bus's `config.committed` and `state.changed` for
  change. The gnmi package proves the seam carries one frontend; the
  netconf package is the second, in `internal/cp/netconf`, and the
  test of the seam is that it imports `config`, `component`, `bus`
  and the IETF modules it owns and nothing from `gnmi` (the arch check
  of rule 6 can enforce that import rule). What this issue adds to the
  seam is generic, not NETCONF's: a candidate key apart from the
  recorded principal (the CLI's per-principal candidate is the case
  where the two coincide), a global lock any frontend can take and
  every commit honours (gNMI refuses a Set while a NETCONF session
  holds it; a future CLI `configure exclusive` would take it too), an
  exported tree validation, an XML codec beside the JSON one. A third
  frontend (RESTCONF, Options 11) is the same imports again with HTTP
  in place of SSH, which is why it is deferrable without a design gap.
- A second access protocol: nothing here knows one; the tree it
  encodes is whatever the components register. PPPoE's module is
  served the day it exists with no NETCONF code.
- A second transport (VXLAN, pseudowire, SR-MPLS): the same answer;
  the frontend has no transport vocabulary.
- A non-VPP UP: the frontend is CP-only and the UP never sees it; the
  Mi of TR-459 4.2.3.1 between CP and UP is the SCi here (ADR 0006).
- Hardcoded policy: the port (830, rfc6242's IANA default,
  configurable as 3 says), the confirm timeout (600 s, 8.4.1), the
  with-defaults basic mode (explicit, what the tree holds) and the
  private-candidate semantics are specification choices recorded in
  Options 2 and 6, advertised in the hello and documented; no lock
  timeout, no session idle timeout and no candidate lifetime are
  invented (rule 8a); the impact acknowledgement stays the
  operator's explicit act (ADR 0022).

Rule 10, the resilience contract. A NETCONF session holds, in the
memory of the one CP instance it connected to: the SSH connection and
its session-id, the session's private candidate (a `Datastore`
candidate, process memory with no timeout, cp-config-and-reconcile.md
"Open items"), the locks it holds, the pending confirmed commit's
timer and token when it issued one without persist, and a
subscription once the second issue lands. None of it projects to a
UP and none of it is per subscriber group; the generations it commits
persist as every frontend's do (ADR 0050 point 2) and a CP that comes
back or a replica that takes over loads them. On a CP failover or
restart: the SSH connections drop, which to the client is rfc6241
2.1's connection termination and to the server the release of every
lock and candidate (NC-3, NC-20, NC-27), so no lock survives to
block the new instance and no half-edited candidate reappears; a
confirmed commit pending without persist is reverted by the restart
restore the datastore already has (CFG-40, NC-30 "if the device
reboots"), which is the specified behaviour and what an EMS that did
not use persist expects; with persist, the same restore applies (the
timer is process memory too), which rfc6241 8.4.1 also requires on
reboot, so persist buys a client the right to confirm from another
session, never a commit that survives the CP. The EMS reconnects to
the Service and the new instance's hello carries a new session-id;
ietf-netconf-monitoring's sessions list shows only what the serving
instance holds. What the backup instance serves: with one CP replica
(today) there is no backup; with the second replica (#276), the
same generations and the same running tree, no candidate and no lock
of the other instance (they are not in Redis, by the open item's
choice), which the design doc already names as the day candidates
move to Redis; a lock shared across replicas moves with them. The
notification subscriptions of the second issue are the gNMI
Subscribe's case: a stream dies with its instance and the client
re-subscribes. There is no NETCONF-specific HA path to build or
test; tests/34's one resilience case is a CP restart under an open
session with a lock, a candidate and a pending confirmed commit,
asserting the lock is gone, the candidate is gone and running is the
pre-commit generation.

## Exit

The first implementation issue (the configuration and retrieval half
of R-76, R-57 and R-59; NC-1 to NC-34, NC-38, NC-40 to NC-50, NC-52,
NC-54 to NC-58) closes with:

- `internal/cp/config`: TestCandidateKeyAndPrincipal (a candidate
  keyed apart from the recorded principal, two keys for one
  principal), TestLockBlocksEveryCommit (a lock held by one owner
  refuses a Transaction, a Commit and a Rollback by another, and is
  released), TestLockRefusedWhilePending (the 7.5 conditions),
  TestValidateTree (the exported validation over a built tree),
  TestEncodeXML and TestDecodeXML (every node kind of the 14 modules
  round-trips through XML and equals the JSON encoding's tree;
  namespaces per module; defaults with and without; the operation
  attribute surfaces as annotations), TestSubtreeFilter (6.4.1 to
  6.4.8 reproduced over an osvbng tree).
- `internal/cp/netconf`: TestHelloAndFraming (both hellos, the
  session-id rules, end-of-message with a 1.0 client, chunked with a
  1.1 client, an invalid chunk-size closing the channel, the NC-24,
  NC-42, NC-43 cases), TestSubsystemAndAuth (a password user, a key
  user, a wrong password, a token-only user refused, `shell` and
  `exec` refused, the audit line without the secret), TestOperations
  (get-config and get with and without a filter, edit-config's five
  operations and three default-operations against candidate and
  running with data-exists and data-missing, test-option and
  error-option's three values, copy-config and delete-config on the
  two datastores and invalid-value elsewhere, lock, unlock and
  lock-denied with the holder's session-id, commit, discard-changes,
  the stale candidate's operation-failed, close-session and
  kill-session releasing locks and candidates, the own session-id
  invalid-value, pipelined requests answered in order),
  TestConfirmedCommit (confirmed, confirming, follow-up, persist and
  persist-id on another session, cancel-commit, the issuing session's
  close reverting, a kill-session reverting, another session's
  commit refused while pending), TestCommitOptions (the osvbng
  capability's acknowledge-impact and message; a disruptive commit
  refused with impact-unacknowledged naming the entities),
  TestMonitoringAndLibrary (netconf-state's capabilities, datastores
  with locks, schemas, sessions; yang-library and modules-state;
  get-schema for an osvbng module and an IETF module, invalid-value for
  an unknown one), TestActions (an action invoked through `<action>`,
  one per rpc, bad-element for two, the node's absence), TestErrors
  (every rpc-error of Appendix A the server can produce, with
  error-type, error-tag, error-path and error-info), the arch rule
  that the package imports nothing from `gnmi`.
- `internal/cp/gnmi`: TestSetRefusedUnderNetconfLock (a gNMI Set and
  an mi Commit refused while another frontend holds the running lock,
  and accepted after unlock).
- tests/34-netconf (the next free number; the shape of tests/26 and
  tests/27, the CP behind the SSH listener with a lab host key and the
  users file plus an authorized-keys directory, ncclient as the
  oracle through a Python keyword library under tests/lib pinned in
  tests/rf-run.sh's venv, netopeer2-cli as the second client for the
  hello and framing cases, Options 12): "The Hello Advertises The
  Capabilities And The Modules", "A Password User And A Key User Log
  In And A Wrong Password Is Refused", "A Shell Request Is Refused
  On The NETCONF Port", "Get-Config Of Running Equals The gNMI Tree"
  (the XML and the JSON_IETF of the same generation compared through
  the schema), "A Subtree Filter Selects One Circuit", "Get Returns
  The Subscribers With Their State" (bngblaster sessions online,
  their `state` leaves present in `<get>` and absent in
  `<get-config>`), "Lock, Edit-Config, Validate, Commit And Unlock
  Create A Circuit The UP Programs" (the EMS flow, the UP's circuit
  observed as tests/27 observes it), "Edit-Config On Running Is One
  Generation", "A Second Session Is Refused The Lock And Its gNMI Set
  Is Refused Too", "Discard-Changes Leaves Running Unchanged", "A
  Stale Candidate Is Refused At Commit And Kept", "A Confirmed Commit
  Reverts On Timeout And Is Kept When Confirmed", "A Confirmed Commit
  With Persist Is Confirmed From Another Session And Cancelled From
  A Third", "A Confirmed Commit Reverts When Its Session Closes", "A
  Disruptive Commit Needs Its Acknowledgement", "Get-Schema Returns
  The Module An EMS Can Load" (the text fed back to pyang or
  yangtree), "Netconf-State Lists The Session And Its Lock", "A
  Clear Action Over NETCONF Ends The Session" (ADR 0044 point 8's
  action through `<action>`, the blaster seeing the drop), "Every
  Operation Is On The Audit Line Without The Secret", "A CP Restart
  Under An Open Session Drops The Lock, The Candidate And The
  Unconfirmed Commit" (the rule 10 case).

The second issue (publication, NC-59, NC-62, NC-63, NC-67, Options
10) names tests/35-netconf-notifications when it is written; the
XPath, NMDA, NACM, TLS and call home deferrals (NC-37, NC-39, NC-60,
NC-61, NC-64, NC-65) each become an issue when their condition in
the ledger is met. research/config-datastore.md's CFG-4 and
research/operational-state.md's OS-3 move to done naming tests/34
when the first issue merges; `make ledger-check` holds the shape.

## Addendum: publication (vbng #448, 2026-11-20)

The second NETCONF issue, ADR 0061 point 12. The ledger rows it
adds are NC-70 to NC-79 (every MUST and SHOULD of rfc5277, 6470,
8639, 8640 and 8641 that the first note summarised in NC-59, NC-62,
NC-63 and NC-67, read again in full for this issue, with rfc8072 for
the patch and rfc7950 7.16 for the XML); this section records the
choices the specifications leave open, the shared subscription
abstraction the issue asks for, the shape of the netconf-config-change
event, what the datastore grows, the oracles' behaviour and the rule
9 and rule 10 answers. The texts are in `research/specs/rfc/`.

### The choices

- **One stream, NETCONF, discovered through rfc8639's `/streams` and
  rfc5277 3.4's `/netconf/streams`.** rfc5277 3.2.3 and rfc8640 4
  both make the NETCONF stream the one that MUST exist; rfc8639 1.4
  says its data model is used for the new operations, and `/streams`
  is where rfc8640 A.1 sends a client. The older tree
  (`/netconf/streams` in urn:ietf:params:xml:ns:netmod:notification,
  the IETF's YANG transcription of rfc5277's XSD, modules
  `notifications` and `nc-notifications` revision 2008-07-14) is
  served too, because an rfc5277 client looks there (3.2.5.1) and
  because libnetconf2, netopeer2-cli's library, crashes on a server
  that advertises :notification without listing those two modules
  in its library (its fallback appends them to an array it never
  zeroes; found on the lab's image, netopeer2 2.8.21). The issue's
  "/netconf-state/streams" names a node ietf-netconf-monitoring does
  not have. Both entries' descriptions name the four rfc6470 events
  the stream carries and the fifth it never raises.
- **Subtree filters only.** `:xpath` stays deferred (NC-37), so
  ietf-subscribed-notifications advertises the `subtree` feature and
  not `xpath`; an xpath filter in create-subscription is
  invalid-value as a get's is, and `stream-xpath-filter` or
  `datastore-xpath-filter` is unknown-element because a feature-gated
  node is not in the schema (rfc7950 7.20.1). A stream filter is a
  boolean over one event record (rfc5277 3.6, rfc8639 2.2: a
  non-empty node set matches, nothing is stripped), evaluated with
  rfc6241 6's rules on the record's XML. A datastore filter is the
  selection the frontend already has (`config.Filter`, NC-38): the
  view a subscription diffs and sends is the assembly filtered as a
  get would be, so push-update's contents equal a retrieval with the
  same filter (rfc8641 3.7).
- **Two subscribable datastores: ds:operational and ds:running.**
  Operational is the state assembly over a clone of running, what
  get returns (rfc6241 1.4 classic, rfc8342 5.3); running is the
  configuration tree alone. candidate, intended and startup are
  `datastore-not-subscribable` (rfc8641 Appendix A.1): a private
  candidate is one session's and the others do not exist here
  (NC-35, NC-61).
- **Features.** ietf-subscribed-notifications: `encode-xml` (rfc8640
  4 MUST) and `subtree`; ietf-yang-push: `on-change`. Off:
  `configured` (no configured subscriptions; a subscription is one
  session's, the day an EMS wants a publisher-initiated stream is
  the call-home day, NC-65), `replay` (no notification log; an
  rfc5277 startTime is operation-failed per 2.1.1, an rfc8639
  replay-start-time is unknown-element since the leaf is feature-
  gated), `dscp`, `qos`, `xpath`, `encode-json` (RESTCONF's,
  NC-66), `interface-designation`, `supports-vrf`. Every parameter
  of an off feature is therefore not in the schema and draws
  unknown-element, which is rfc6241 Appendix A's answer and keeps
  the if-feature identities honest (replay-unsupported is itself
  `if-feature replay`).
- **osvbng-netconf's deviations of the two modules.** `/sn:filters`
  replaced to `config false` (no preconfigured filters without
  `configured`: the list is empty operational state; it stays in the
  schema because the rpc inputs' by-reference leafrefs point into it
  and libyang refuses a module set where they dangle, so a
  `stream-filter-name` or `selection-filter-ref` is
  `filter-unsupported` instead; the two by-reference cases under
  `/sn:subscriptions` are not-supported); `/sn:subscriptions`
  replaced to `config false` (rfc8639 2.8: dynamic subscriptions
  are operational state, and with `configured` off nothing under it
  is ever configuration; an edit-config naming it is then
  unknown-element in a config tree); the two anydata filter leaves
  under `/sn:subscriptions` not-supported, the loader's NC-51 rule
  (a subscription's entry therefore lists its stream or datastore,
  trigger, encoding, stop-time and receiver counters, not its
  filter's text). The yang-library and the hello carry the
  deviations (NC-46, NC-2).
- **The period floor is the sample floor.** gNMI's lowest sample
  interval (CFG-30, `SampleFloor`, one second by default) is the one
  rate limit the CP has; a YANG-push period below it is
  `period-unsupported` with `period-hint` the floor in centiseconds
  (rfc8641 3.8). The dampening period has no floor: it bounds
  records per change, changes drive it, and inventing a minimum
  would be rule 8a. `0` is immediate, as rfc8641 4.2 says.
- **On-change notifiable nodes (rfc8641 3.10).** The convention of
  ADR 0044 point 3 and OS-17: a leaf under a `counters` container is
  sampled, never sent on change. gNMI's TARGET_DEFINED applies the
  same split; a YANG-push on-change subscription omits counters from
  push-change-update and includes them in a push-update (the
  sync-on-start and resync snapshots, which are retrievals). This
  note is the documented solution 3.10 asks for until
  Yang-Push-Notif-Cap is a standard.
- **stop-time.** Honoured for rfc8639 subscriptions: a value not in
  the future is invalid-value (rfc8639 4's leaf description); at the
  time the subscription ends and nothing is sent (2.7.3's note
  excludes stop-time from subscription-terminated; 2.7.6's
  subscription-completed is `configured` only). rfc5277's stopTime
  needs startTime and so is missing-element (2.1.1).
- **resync-subscription.** Served for an on-change subscription of
  the asking session with a push-update that resets patch-id (rfc8641
  3.7, 4.4.4); on a periodic subscription it is
  `on-change-sync-unsupported` (the identity's second case); an
  unknown or another session's id is `no-such-subscription-resync`.
- **Ending a subscription.** delete-subscription answers ok and sends
  nothing further (rfc8639 2.4.4); kill-subscription sends
  subscription-terminated with reason `no-such-subscription` to the
  receiver before the end (2.7.3 item 1), from whichever session
  asked; a session's end takes its subscriptions with it and there
  is nobody left to notify (rfc8640 5). A dynamic subscription is
  never suspended: the CP always creates the record (rfc8641 3.11.1
  mandates suspension only when it does not).
- **The slow receiver.** As gNMI Subscribe (OS-35, the bus rule of
  ADR 0016): a stream whose event queue is full loses that trigger
  with a warning line and never blocks a commit or an owner. For a
  YANG-push subscription a lost trigger loses no change, because the
  next trigger, sample or heartbeat diffs the view against a fresh
  read and reports everything since the last record, so no
  incomplete-update is ever due (the flag is implemented for a
  record the publisher knows to be short, which this design never
  produces). For an event stream subscription a lost trigger is a
  lost record; the warning line names the session and the
  subscription, and the receiver's `excluded-event-records` is not
  touched (that counter is filtering and access control, rfc8639
  2.8). Order within one subscription is kept (rfc8639 2.1, rfc8641
  3.11.1): one goroutine writes one subscription's records.
- **One kind per session (rfc8640 3).** A session records the kind
  its first accepted subscription gave it (rfc5277 or rfc8639); the
  other kind's RPC is operation-not-supported while any subscription
  of that kind lives; a session whose rfc8639 subscriptions have all
  ended may take either kind again.
- **Interleave.** `:interleave` is advertised and every operation is
  processed on a subscribed session (rfc5277 6.1, NC-72); the
  resource-denied path of 1.3 never arises. A second
  create-subscription on a session is operation-failed (6.5).
- **netconf-capability-change.** The module is implemented and the
  event is never emitted: the capability set is fixed at construction
  for the process life (ADR 0061 point 10), so no trigger exists. A
  module set that changes at runtime is the day it fires.
- **Audit.** Every notification written is one Info line
  (`netconf notification`) with the session id, the subscription id
  (0 for an rfc5277 subscription) and the event's name; every
  establish, modify, delete, kill and resync is a line as the other
  operations are (GL-22).

### The shared subscription abstraction

What `internal/cp/gnmi/subscribe.go` does today in one function, and
what the two frontends need in common: a fan-out of the two bus
events a stream reacts to (`config.committed`, `state.changed` with
its prefix), a per-stream view diffed against a fresh assembly on
each trigger (the whole view on a commit, the narrower of the event's
prefix and each subscribed path on a state change, grafted back), a
sample ticker, a heartbeat ticker, the bounded event queue that
drops under a slow receiver. The issue asks for one abstraction both
frontends import and neither owns (rule 9: a third frontend,
RESTCONF with rfc8650, is the same imports with JSON).

The package is `internal/cp/subscription`, importing `config` and
`bus` and nothing of either frontend:

- `Hub`: one per CP instance, built with the bus; subscribes to the
  two topics, fans a valueless `Event{Commit bool; Prefix
  config.Path}` to every registered stream over a channel of 64,
  dropping with a warning when full (OS-35). `Register` and
  `Unregister` are the gNMI `add` and `remove`.
- `Stream`: one subscriber's terms and loop. `Paths` (the subscribed
  prefixes: what is assembled and what a state.changed prefix is
  matched against), `OnChange`, `Sample` with `Anchor` (rfc8641
  4.2's anchor-time; zero anchors at the first sample), `Heartbeat`,
  `Dampening` (rfc8641 3.3; zero is immediate, gNMI's case), `Stop`
  (a stop-time; zero is never), `Assemble func(ctx, paths)
  (*config.Tree, error)` (the frontend's view: gNMI's `assemble`,
  NETCONF's assembly through its selection filter) and a `Sink`.
  `Run(ctx)` takes the first view, calls `Sink.Initial`, registers
  with the hub and loops: on a commit the whole view is re-read and
  diffed, on a state change the narrower prefix is re-read, diffed
  and grafted (exactly subscribe.go's two branches); under a
  dampening period the changes of every trigger are accumulated by
  path with the last operation seen and emitted once when the period
  ends, each with the value in effect then (3.3's steps 1 to 5, a
  changed-and-restored node reported); a sample tick calls
  `Sink.Sampled` with a fresh assembly of the sampled paths, a
  heartbeat tick `Sink.Heartbeat` with the whole view; the stop
  time ends the loop. Run returns when the context ends, the sink
  errs or the stop time passes.
- `Sink`: `Initial(view)`, `Changed(changes []config.Change, fresh
  *config.Tree)`, `Sampled(fresh)`, `Heartbeat(fresh)`, called from
  the stream's goroutine in order. The frontend encodes: gNMI into
  Notifications with its leaf updates, deletes and defaults
  (CFG-33), its TARGET_DEFINED counter split, suppress_redundant and
  sync_response (all of which stay in `gnmi`, applied inside its
  sink); NETCONF into push-update and push-change-update.

What stays where it is: gNMI's request parsing and refusals (CFG-26,
CFG-27, CFG-31), the want resolution, the second-SubscriptionList
answer, the Recv goroutine, `leafUpdates`, `defaultUpdate`,
`suppress`, `notifications` (notify.go); its behaviour is unchanged
and suites 28 and 26 are the proof. The NETCONF event stream (the
rfc6470 records) is the netconf package's own, not the hub's: its
records are facts the netconf server knows (its sessions, the
generations it reads from the datastore, the confirmed-commit events
the datastore publishes), fanned to the stream subscriptions of
every session through each one's filter; the hub is for datastore
views. A dampening period on a gNMI stream is a one-line addition
the day a collector asks; nothing in the package is NETCONF's.

### The netconf-config-change event's shape

From a generation (rfc6470 2.2), built when the `config.committed`
event arrives, from `Datastore.Generation(n)`:

- `changed-by`: the generation's frontend `netconf` names a session
  through the lock owner the commit recorded (`netconf/<id>`, the
  owner string every netconf commit sets, ADR 0061 point 3): by-user
  with the session's username, session-id and source-host. Any other
  frontend (gnmi, the mi service and the CLI) is by-user with the
  principal as username and session-id 0, rfc6470 2.1's non-NETCONF
  management session, no source-host. The datastore's own commit (a
  confirmed commit's revert, principal `system`, frontend
  `datastore`) is `<server/>`.
- `frontend`: the issue asks for the frontend on the event and
  rfc6470 has no leaf for it, so osvbng-netconf augments `changed-by`
  with `leaf frontend { type string; }` in the osvbng namespace: an
  extension in the module we already advertise, which is how rule 3
  wants an extension carried. A client that does not know the
  module ignores the element (rfc6241 4.3's unknown elements in
  replies; rfc7950 7.17).
- `datastore`: running, the default, written explicitly.
- `edit`: one per change of the generation (`Changes` and `Staged`,
  both changes to running): `target` the change's path as an
  instance-identifier with every node name prefixed by its module's
  prefix and the prefixes declared on the element (rfc7950 9.13.2),
  keys as `[p:key='value']`; `operation` create, replace or delete
  from the tree diff's three operations (a leaf's create or delete,
  a list entry's create or delete, a leaf's update as replace), the
  `nc:edit-operation-type` values and rfc6470's MUST that it be the
  operation performed. The diff reports a created list entry as one
  change at the entry and a created container as its leaves, so the
  targets are the entry or the leaves, within 2.2's "topmost node"
  and "SHOULD set this object to the node ... being altered".
- `eventTime`: the generation's `At`.

Example, a NETCONF session's edit-config on running, one new
circuit:

    <notification xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0">
      <eventTime>2026-11-20T10:00:00Z</eventTime>
      <netconf-config-change
          xmlns="urn:ietf:params:xml:ns:yang:ietf-netconf-notifications">
        <changed-by>
          <username>ems</username>
          <session-id>3</session-id>
          <source-host>172.31.100.1</source-host>
          <frontend xmlns="urn:v6n:osvbng:netconf">netconf</frontend>
        </changed-by>
        <datastore>running</datastore>
        <edit>
          <target xmlns:access="urn:v6n:osvbng:access">
            /access:access/access:circuits/access:circuit[access:id='ac-tagged']
          </target>
          <operation>create</operation>
        </edit>
      </netconf-config-change>
    </notification>

The other four: netconf-session-start and -end from the session
table (username, session-id, source-host; -end with
termination-reason `closed` on close-session, `killed` with
`killed-by` on kill-session, `dropped` on the connection's loss or a
write failure, `bad-hello` on a failed hello, `other` on the
server's stop), sent to every other subscribed session;
netconf-confirmed-commit from the datastore's confirmed-commit
events (below): `start` with timeout on a confirmed commit that
opens a pending one, `extend` with timeout on a follow-up or a
set-rollback-duration, `complete` on the confirming commit,
`cancel` on cancel-commit or a session's end, `timeout` on the
timer, each with the session parameters resolved from the lock owner
as for config-change (none on timeout, as the module's `when` says);
netconf-capability-change never (above).

### What the datastore and the loader grow (generic, nothing of NETCONF's)

- `Generation.LockOwner`, the `CommitRequest.LockOwner` the commit
  carried, and `lock_owner` on `events.ConfigCommitted`: the one
  frontend-neutral identity that names the requester. The netconf
  server maps its own owner strings to sessions; nothing else reads
  it.
- A confirmed-commit hook beside `onCommit`, published by the config
  component as `osvbng:events:config:confirm` carrying
  `events.ConfirmedCommit` (event start, extend, complete, cancel,
  timeout; generation; principal; frontend; lock owner; timeout
  seconds). The datastore owns the procedure (ADR 0061 point 5) and
  is the only place `timeout` is known; the gNMI extension's commits
  produce the same events, so an EMS sees a gNMI operator's confirmed
  commit too (rfc6470 2.1's MAY for non-NETCONF sessions, taken).
- `config.Module.ImportOnly` and `ModuleInfo.ImportOnly`: a module
  parsed for its typedefs, groupings, identities and extensions and
  kept for get-schema, whose data nodes are not in the tree
  (ietf-interfaces, ietf-ip, ietf-netconf-acm,
  ietf-network-instance, ietf-yang-schema-mount and ietf-restconf,
  which ietf-subscribed-notifications and ietf-yang-push import;
  ietf-network-instance's top-level `network-instances` would
  collide with ours). The YANG library lists them as import-only
  (rfc7950 5.6.5) from this flag instead of the netconf package's
  hand-kept map, and ietf-yang-types, ietf-inet-types, osvbng-types
  and osvbng-extensions move to it.
- The loader accepts `must` and `when` in a `Standard` module: they
  are the module's own constraints, honoured by the code that fills
  the nodes (the `encoding` leaf's when in rfc8639, the augment's
  when in rfc8641); the refusal stays for osvbng modules, which use
  osvbng:validate (research/config-datastore.md).

### Oracles

- ncclient 0.7.1: `create_subscription(filter, stream_name,
  start_time, stop_time)` sends rfc5277's RPC;
  `take_notification(block, timeout)` returns every `<notification>`
  the session receives, whichever RPC created the subscription (the
  session's notification queue is unconditional), as a
  `Notification` with `notification_xml`; there is no
  establish-subscription helper, so the rfc8639 and rfc8641 RPCs go
  through `dispatch` with the XML built by the keyword library, and
  their replies are read as any rpc-reply.
- netopeer2-cli (libnetconf2) in the `sysrepo/netopeer2` image, its
  `help` read on the lab's image (netopeer2 2.8.21): `subscribe`
  (create-subscription; `--filter-subtree[=<file>]`, `--stream`,
  `--begin` and `--end` for replay), `establish-sub --stream`
  (`--filter-subtree`, `--end`, `--encoding`), `establish-push
  --datastore running|startup|candidate|operational` with
  `--periodic --period <centiseconds> [--anchor-time]` or
  `--on-change [--dampening-period] [--no-sync-on-start]
  [--excluded-change <create|delete|insert|move|replace>]`,
  `modify-sub`, `modify-push --id`, `delete-sub --id`, `kill-sub
  --id`, `resync-sub --id`; a received notification is printed to its
  stdout (or `--out <file>`) as `notification (<time>)` followed by
  the XML. Scripted through stdin, the script holds the session open
  between the subscribe and the disconnect with a shell sleep around
  it, which is a keyword's detail (tests/netconf.robot).

### Rule 9 and rule 10

Rule 9: a second access protocol and a second transport touch
nothing (the frontend publishes whatever the components register);
a non-VPP UP never sees the Mi; a third frontend is a sink and a
hub registration (RESTCONF with rfc8650 is JSON in the same shape).
The hardcoded policy is the specifications': the NETCONF stream, the
subtree rules, the period floor already configured for gNMI, the
counters convention already decided (ADR 0044); no notification log
size, no subscription limit per session and no suspension threshold
are invented (rule 8a: a limit lands when a receiver needs one,
with rfc8639's `insufficient-resources` and `subscription-suspended`
to carry it).

Rule 10: a subscription is the memory of the instance and the
session that hold it (rfc5277 3.5: non-persistent, the session's
lifetime; rfc8640 5: terminated with the session); nothing of it
projects to a UP or is per subscriber group; a CP restart or
failover drops the SSH connections, every subscription ends, and the
EMS re-subscribes on the new instance, which is ADR 0061's
consequence and gNMI Subscribe's case; generations persist, so the
first netconf-config-change after a reconnect is the next commit,
and an EMS that wants the gap reads the history. tests/35's rule 10
case is "A CP Restart Ends Every Subscription And The EMS
Re-Subscribes". There is no NETCONF-specific HA path.

### Exit

The publication issue (vbng #448) closes NC-59, NC-62, NC-63, NC-67
and NC-70 to NC-79, research/config-datastore.md's CFG-3 (gNMI
Subscribe and NETCONF, R-61) and research/operational-state.md's
OS-3's publication half (R-62), with:

- `internal/cp/subscription`: TestAStreamNobodyReadsCostsTheOthersNothing,
  TestStreamOnChangeSampleAndHeartbeat (the view diffed on a commit
  and grafted on a state change, the sample and heartbeat ticks),
  TestStreamDampeningCoalesces (one record per period with the last
  value, a changed-and-restored leaf reported), TestStreamStopTime.
- `internal/cp/config`: TestGenerationRecordsLockOwner,
  TestConfirmedCommitEvents (start, extend, complete, cancel,
  timeout on the bus), TestImportOnlyModules (a module's types used
  and its data nodes absent; a colliding top-level name harmless),
  TestStandardModuleMustAndWhen.
- `internal/cp/gnmi`: its subscribe tests unchanged and green over
  the shared package.
- `internal/cp/netconf`: TestCreateSubscriptionAndBaseEvents (the
  hello's two capabilities, the stream list, create-subscription
  with and without a filter, startTime and stopTime refusals, a
  second create-subscription refused, netconf-config-change for a
  NETCONF and for a gNMI commit with the edits and the frontend,
  session-start and -end, the confirmed-commit events),
  TestEstablishModifyDeleteKill (ids, the error-app-tags and the
  yang-data hints, another session's id refused, kill from another
  session with subscription-terminated, the stream and datastore
  targets, the feature-gated parameters as unknown-element),
  TestPeriodicPush (period, anchor-time, the floor's
  period-unsupported with period-hint, an empty push-update,
  running against operational), TestOnChangePush (sync-on-start
  true and false, push-change-update's patch with create, replace
  and delete, patch-id counting and resetting on resync, the
  counters omitted, excluded-change, dampening),
  TestOneKindPerSession, TestSubscriptionDiesWithSession (the
  session's end, kill-session, the connection's loss, the server's
  stop), TestStreamFilterMatch (rfc6241 6 over event records),
  TestSubscriptionsProvider (`/streams`, `/subscriptions`, the
  counters, out-notifications).
- tests/35-netconf-notifications, the ten cases the issue names, with
  suites 28, 26, 34, 03 and 21 green beside it.
