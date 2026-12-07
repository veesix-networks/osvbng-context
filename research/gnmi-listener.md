# Research note: the gNMI listener's authentication stance and the CLI's configuration verbs (v0 suites 21, 27 and 28 as gNMI equivalents)

Written before implementation, per ADR 0024.

- Issue: vbng #380
- Phase 1 step or work package: work package 1 of
  design/v0-parity-plan.md, its last open item (the gNMI equivalents
  of v0 21-cli-openapi, 27-api-pagination and 28-northbound-api-tls)
- Feeds ADRs: none new. Every decision below sits inside ADR 0019
  (gNMI with token and TLS authentication, the internal gRPC config
  service mirroring the transaction verbs for the CLI) and ADR 0044
  point 10 (the CLI as a gNMI client, the configuration verbs later);
  the decisions are recorded here and in design/cp-config-and-
  reconcile.md "Frontends" and design/operational-state.md "The CLI"

## Question

Nothing in the lab proves the management plane the way v0's three
REST suites did, and two of the three cannot be proven yet because
the product lacks the surface. The listener has TLS and credentials
(`-gnmi-cert`, `-gnmi-key`, `-gnmi-users`; the chart's two Secrets)
and tests/21-k3s-install proves one Get through them (HLM-24), but no
suite proves the refusals v0 28 proved (plaintext off loopback, no
credentials, a wrong password, an untrusted CA at the client), the
listener verifies nothing about its client although gNMI 3.1 says
connections are mutually authenticated, and `auth.go` authorizes a
known username with no password at all, which is 3.1's username-only
rule applied without the mutual authentication it assumes: anyone
who learns an operator's username reads and writes the configuration
over the TLS listener. The CLI (`cmd/osvbng`, ADR 0044 point 10) has
show, watch and the actions but no configuration verb, so v0 21's
flow (a candidate, a set, a commit, a discard, a second candidate
refused) has no client to run it, while the datastore's Enter,
Candidate, Diff, Validate, Commit and Discard are called by nothing
but their tests. v0 27's walk of 50 sessions through pages has no
pagination to port (gNMI has none); its equivalent is the whole
subscribers tree once, which OS-40 promises and tests/18 asserts at
ten sessions only. Without this issue the operator's two ways in, the
CLI and a controller over gNMI, are unproven against the refusals a
hardened listener must make, and the CLI cannot configure.

## Sources read

- gNMI specification (specs/gnmi/gnmi-specification.md, fetched
  2026-10-16): 3.1 Session Security, Authentication and RPC
  Authorization (TLS mandatory with no fallback, TLS 1.2 or newer
  SHOULD, new connections mutually authenticated by X.509, username
  and password in the metadata when the target authenticates RPCs,
  username with password authenticated and authorized, username alone
  authorized); 3.4.7 error handling (Unauthenticated (16) when the
  client's metadata requires authentication and it fails,
  PermissionDenied (7) for a path the client may not modify); 3.3.1
  the GetRequest; 3.5.1.1 and 3.5.1.2 (the SubscriptionList modes,
  ONCE); 2.8 extensions.
- gNMI Authentication and Encryption, version 0.1.1 of 2019-07-26
  (specs/gnmi/gnmi-authentication.md, fetched 2026-11-11 for this
  note; the document 3.1 points to): the requirements on the target
  (an installable X.509 PEM certificate and key; certificates valid
  on both sides and authentication by the gRPC-contained user and
  password or by the CN of the client certificate; username and
  password accepted; a username accepted for authorization against
  the device's AAA; one gRPC endpoint for every operation, each client
  on its own channel with its own credentials); Encryption (TLS 1.2,
  the channel encrypted before it is usable, establishment fails when
  encryption cannot be negotiated, fallback prohibited, certificate
  based validation of the connecting management system against an
  operator-installed bundle, a process to rotate the key and
  certificate); Credentials and Authentication (configuration
  operations carry username and password in the metadata of each
  message and need a Read-Write user); Telemetry Authentication
  (Subscribe needs the credentials in its metadata, each telemetry
  message is not re-authenticated, Get and Subscribe allowed for a
  Read-Only user).
- rfc6241 8.3.1 (the candidate as a copy of running), 8.3.4.2
  (discard-changes), from the datastore's own citations in
  `internal/cp/config/datastore.go`.
- ADR 0019 (frontends: gNMI first with token and TLS, the internal
  gRPC config service mirroring the transaction verbs for the CLI and
  the controller, no frontend bypasses the transaction, the CLI a
  frontend and not a second config path); ADR 0044 point 10 (the CLI
  a gNMI client, the configuration verbs later over the config
  service) and point 6 (OS-40); ADR 0050 point 12 (the chart: loopback
  plaintext by default, TLS behind a Service with the two Secrets).
- design/cp-config-and-reconcile.md: the transaction verbs table
  (Enter, Set and Delete, Diff, Validate, Commit, Discard, Rollback),
  "Frontends" (the config gRPC service one to one with the verbs for
  the CLI and the controller's tooling, never on the SCi; the CLI a
  client of it with completion and help from the schema), "Open
  items" (per-principal candidates chosen, revisited if the controller
  wants a shared staging area); design/operational-state.md "The CLI"
  (the pieces, the schema in the client, the connection mirroring
  auth.go, show, watch, the actions), "The Action RPC on the mi
  service" (the principal from the same metadata as a Set).
- research/config-datastore.md CFG-6, CFG-7 (the TLS and credential
  rows this note refines) and its "Authentication for the dev rig"
  option (the loopback-only plaintext listener, never a default, never
  set by the chart).
- The code at d362150: `internal/cp/gnmi/auth.go` (StaticAuth,
  NoAuth, ListenerCredentials), `listener.go` (Setup, LoadStaticAuth),
  `server.go` Set (the one-shot Transaction, SetOptions, the
  commit-confirmed extension), `action.go` (the mi service's Action
  under the same authenticator), `internal/cli/conn.go` (plaintext to
  loopback with no CA, TLS otherwise, the bearer token from a file),
  `cli.go` (the verbs), `internal/cp/config/datastore.go` (Enter,
  Candidate, Discard, Diff, Validate, Commit, Transaction, the errors
  ErrNoCandidate, ErrCandidateExists, ErrConflict, ErrInvalid,
  ErrImpact), grpc-go v1.83.0 `credentials/tls.go` (MinVersion 1.2
  applied when the config sets none), `deploy/helm/osvbng-cp`
  (gnmi.tlsSecretName, gnmi.usersSecretName, the fail when one is set
  without the other), tests/21-k3s-install "gNMI Behind The Service
  Requires TLS And Credentials", tests/gnmi.robot and tests/lib/
  gnmi-get.sh.
- v0 at main: tests/21-cli-openapi, tests/27-api-pagination,
  tests/28-northbound-api-tls (the cases ported in shape below).
- TR-459 was searched for Mi transport security: it says nothing
  beyond what ADR 0006 already carries (gNMI as the Mi frontend).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| GL-1 | The session between client and target MUST be encrypted with TLS; a target or client MUST NOT fall back to an unencrypted session; channel establishment fails when encryption cannot be negotiated | gNMI 3.1; gnmi-authentication Encryption | done | internal/cp/gnmi TestListenerCredentialsRules, TestSetupRules; tests/26-gnmi-tls "The Listeners Serve TLS Off Loopback", "Plaintext Off Loopback Is Refused" |
| GL-2 | The target and client SHOULD implement TLS 1.2 or newer | gNMI 3.1; gnmi-authentication Encryption (TLS 1.2) | done | tests/26-gnmi-tls "The Session Negotiates TLS 1.3 And A Client Held To 1.1 Is Refused" (the floor is grpc-go's, credentials/tls.go at v1.83.0) |
| GL-3 | New connections are mutually authenticated: the client validates the target's certificate (an untrusted CA refused at the client) and the target validates the client's against an operator-installed bundle | gNMI 3.1; gnmi-authentication Requirements, Encryption | done | internal/cp/gnmi TestClientCertificate; tests/26-gnmi-tls "An Untrusted CA At The Client Is Refused", "A Client Without A Certificate Is Refused At The Handshake", "Another CA's Client Certificate Is Refused" |
| GL-4 | When the target authenticates RPCs the client MUST supply a username and password in the metadata of each RPC, and the target MUST authenticate the RPC per its local functionality; a missing credential is Unauthenticated | gNMI 3.1, 3.4.7 | done | internal/cp/gnmi TestAuthentication; tests/26-gnmi-tls "No Credentials Is Refused", "A Password User Reads Through TLS", "A Token Reads Through TLS" |
| GL-5 | Username with password: the target MUST authenticate and authorize; a wrong password is Unauthenticated | gNMI 3.1, 3.4.7 | done | internal/cp/gnmi TestAuthentication, TestStaticAuthRefusalsAndUsernameOnly; tests/26-gnmi-tls "A Wrong Password Is Refused", "A Wrong Token Is Refused" |
| GL-6 | Username alone: the target MUST authorize the RPC; this presumes the connection authenticated the client (GL-3), so a username without a password is authorized only on a connection that presented a verified client certificate and is Unauthenticated otherwise | gNMI 3.1 read with gnmi-authentication Requirements (authentication by the user and password or by the client certificate) | done | internal/cp/gnmi TestStaticAuthRefusalsAndUsernameOnly, TestClientCertificate; tests/26-gnmi-tls "A Username Alone Is Refused Without A Client Certificate", "The Bundle's Certificate Authorizes A Username Alone" |
| GL-7 | The target allows installation of an X.509 PEM certificate and private key for the server side, and of a certificate bundle for validating clients | gnmi-authentication Requirements, Encryption | done | internal/cp/gnmi TestClientCertificate, TestSetupRules; scripts/check-helm.sh (gnmi.clientCASecretName rendered, refused without the pair); tests/26-gnmi-tls (the two listeners) |
| GL-8 | Authentication is by the gRPC-contained user and password or by the client certificate; osvbng chooses the metadata as the one source of the principal and the client certificate as the connection's authentication, never as a principal (Options 1) | gnmi-authentication Requirements | done | internal/cp/gnmi TestClientCertificate (the generation records the metadata's principal); tests/26-gnmi-tls "The Bundle's Certificate Authorizes A Username Alone" |
| GL-9 | One gRPC endpoint serves every operation; each client opens its own channel with its own credentials | gnmi-authentication Requirements | done | the gNMI and mi services on one listener (`internal/cp/gnmi` Register); each lab client its own channel (tests/gnmi.robot) |
| GL-10 | The target supports a process to rotate the key and certificate bundle | gnmi-authentication Encryption | done | the chart's Secrets and a rollout: tests/21-k3s-install "gNMI Behind The Service Requires TLS And Credentials" upgrades a running CP into a new pair (HLM-24) |
| GL-11 | Subscribe RPCs carry the credentials in their metadata; the messages of an authenticated stream are not re-authenticated | gnmi-authentication Telemetry Authentication | done | tests/26-gnmi-tls "A Subscribe Carries Its Credentials Once" |
| GL-12 | Configuration changes require a user with Read-Write permission; Get and Subscribe are allowed for Read-Only or Read-Write users | gnmi-authentication Credentials, Telemetry | deferred | no role model in the phase 1 user store (every principal is read-write); the read-only user arrives with the AAA directory authenticator (listener.go LoadStaticAuth's note); recorded in Options 1 |
| GL-13 | The internal gRPC config service mirrors the transaction verbs one to one for the CLI and the controller's tooling, under the gNMI listener's credentials and TLS, never on the SCi | ADR 0019 Frontends; design/cp-config-and-reconcile.md Frontends | done | internal/cp/gnmi TestTransactionVerbs; internal/cli TestConfigureVerbs; tests/27-cli-config |
| GL-14 | No frontend bypasses the transaction: the CLI edits a candidate and commits it through the same validate and impact gate as a gNMI Set | ADR 0019 Decision; design/cp-config-and-reconcile.md transaction verbs | done | internal/cp/gnmi TestTransactionVerbs (an invalid candidate and an unacknowledged impact refused at commit); tests/27-cli-config "A Disruptive Change Needs Its Acknowledgement" |
| GL-15 | A candidate is a copy of running opened for one principal; a second Enter by the same principal is refused | rfc6241 8.3.1; design/cp-config-and-reconcile.md Enter | done | internal/cp/gnmi TestTransactionVerbs; tests/27-cli-config "A Second Configure By The Same Principal Is Refused" |
| GL-16 | Two principals editing at once conflict at commit, never a merged surprise: a candidate whose base is no longer running is refused | design/cp-config-and-reconcile.md Enter, Commit | done | internal/cp/gnmi TestTransactionVerbs; tests/27-cli-config "Another Principal's Candidate Is Refused At Commit Once Running Moved" |
| GL-17 | Discard drops the candidate and leaves running untouched | rfc6241 8.3.4.2; design/cp-config-and-reconcile.md Discard | done | internal/cp/gnmi TestTransactionVerbs; tests/27-cli-config "A Set And Discard Leaves Running Unchanged" |
| GL-18 | A commit records the principal, the frontend, the message and the acknowledged impact classes as a gNMI Set does (CFG-45) | ADR 0022; design/cp-config-and-reconcile.md Commit | done | internal/cp/gnmi TestTransactionVerbs; internal/cli TestConfigureVerbs; tests/27-cli-config "A Disruptive Change Needs Its Acknowledgement", "The Generations Record The Principal And The Frontend" |
| GL-19 | The CLI is authenticated by token and TLS from day one, and under a client CA presents its own certificate | design/v0-parity-plan.md Platform; GL-3 | done | internal/cli TestDialWithAClientCertificate, TestClientOverTLSWithToken; tests/26-gnmi-tls "The CLI Reads Over TLS With A Token", "The CLI Presents Its Certificate And Names Its User" |
| GL-20 | A Get of the subscribers tree and a Subscribe ONCE of it return every session the shard holds, once, at v0 27's scale (50 dual-stack sessions) | ADR 0044 point 6 (OS-40); vbng #380 | done | tests/28-gnmi-subscribers "One Get Lists Every Session Once", "One Subscribe ONCE Lists Every Session Once", "The CLI Lists Fifty Rows" |
| GL-21 | The CLI's help lists every verb with its arguments and exits 0 | vbng #380 (v0 21 "CLI Help Shows Generated Command Groups") | done | internal/cli TestConfigureVerbs; tests/27-cli-config "The Help Lists Every Verb" |
| GL-22 | An authentication or authorization refusal is audit-logged with the principal attempted, the frontend and the outcome, never the credential | ADR 0044 point 8 (OS-33 for the actions); secrets are never logged | done | tests/26-gnmi-tls "Every Refusal Is On The Audit Line Without The Secret" |

## Options the spec leaves open, and the choice

Grilled on 2026-11-11 in nine questions over three rounds through
the question tool; every recommendation was taken.

1. **A client certificate beside the users (GL-3, GL-6, GL-8).**
   gNMI 3.1 says connections are mutually authenticated; the
   reference allows the principal from the metadata or from the
   client certificate's CN. The listener today verifies nothing about
   the client, and username-only is accepted for any known name.
   Chosen: an optional client CA (`-gnmi-client-ca <pem>`, the chart's
   `gnmi.clientCASecretName`, a Secret whose key `ca.crt` is the
   bundle). With it set the listener requires and verifies a client
   certificate (RequireAndVerifyClientCert); the metadata still names
   the principal (a token or a username); a username without a
   password is authorized only when the connection presented a
   verified client certificate, and is Unauthenticated on any other
   connection, which closes the bypass. The CN is never a principal:
   one source of identity, no naming rule to document. Rejected: the
   CN as principal (a second principal source for no client that
   needs it); no client certificate at all (the mutual sentence of
   3.1 left as a deviation and the bypass closed by requiring a
   password only). Deferred: read-only users (GL-12).
2. **The TLS floor (GL-2).** Chosen: 1.2, the specification's words
   and grpc-go's own floor, so no controller is refused; the suite
   asserts a modern client negotiates 1.3 and a 1.1 client is
   refused. Rejected: 1.3 on the listener and the CLI (v0 28's
   assertion; one line each, but a controller stuck on 1.2 refused
   for no stated reason).
3. **The CLI's configuration path (GL-13, GL-14).** Chosen: the
   designed one. `osvbng.mi.v1.ManagementService` gains the transaction
   verbs one to one (Enter, Edit, Delete, Diff, Validate, Commit,
   Discard, Edit named apart from gNMI's Set on the same server;
   Rollback stays a later verb, nothing asks for it on the
   CLI yet), the principal from the same metadata as a Set, served by
   the gnmi package on the one listener; `osvbng` gains `configure`,
   `set <path> <value>`, `delete <path>`, `diff`, `commit [-m] [-acknowledge]`
   and `discard`, each a one-shot command, the candidate held in the
   CP under the principal. Rejected: a local candidate file in the
   CLI committed by one gNMI Set (no CP change, but no second
   candidate to refuse, the datastore's candidates dead code, the
   designed config service unbuilt).
4. **The second candidate (GL-15, GL-16).** v0 had one global lock
   (409 on a second session). Chosen: per principal, as the design
   doc already chose: the same principal's second `configure` is
   refused naming the open candidate's base generation, another
   principal opens its own and is refused at commit if running moved
   under it. No design change, no ADR. Rejected: a global lock (v0's
   shape; a dead CLI holds everyone until a discard).
5. **The candidate's lifetime.** Chosen: none. It lives until commit,
   discard or the CP's restart (candidates are process memory, never
   persisted); `osvbng discard` is the one way out. Rejected: an idle
   timeout (a policy value nobody asked for, rule 8a, and a surprise
   discard mid-edit).
6. **The set's value form.** The mi Set carries a path and a JSON
   value as a gNMI update does and the CP types it with applyUpdate.
   Chosen: for the operator a leaf takes the bare value, typed by the
   CLI's built-in schema into JSON (a number unquoted, a boolean,
   else a string), and a container or list entry takes a JSON
   document. Rejected: JSON only (every leaf quoted and escaped in the
   shell).
7. **The commit's options (GL-18).** Chosen: `-m <message>` and
   `-acknowledge <class>` (repeatable) on `osvbng commit`, recorded on
   the generation as a Set's SetOptions are. The confirmed commit
   stays gNMI-only (the commit-confirmed extension) until an operator
   asks for it on the CLI. Rejected: confirmed commit on the CLI now
   (three more RPCs and cases this session for no stated need).
8. **The CLI under a client CA (GL-19).** Chosen: `-cert` and `-key`
   on `osvbng` beside `-ca` and `-token-file`, the pair read from files,
   and `-user <name>` for the username-only form the certificate
   authorizes (GL-6), so a certificate-holding operator needs no
   token. Rejected: gnmic alone proving the client certificate (the
   product's own client unable to reach a listener that requires
   one).
9. **No ADR.** Every point above is inside ADR 0019's "token plus
   TLS" and the config service it names; this note and the two design
   docs record the decisions.

Not decided here, not needed: completion from the schema in the shell
(the design doc's "completion and help derived from the schema" is
the usage text and the schema-typed set for now; a shell completion
is its own issue when an operator asks), an interactive shell (v0's
`osvbngcli` prompt; one-shot verbs are what the lab and a script
drive).

## v0 behavior and audited defects

v0 (osvbng at main) had no gNMI. Its northbound was a REST API with
an OpenAPI-generated CLI (design/v0-parity-plan.md "Platform"):

- mTLS or a Unix socket and no application-level authentication: a
  valid client certificate was the whole identity, and every holder
  of one was an administrator. osvbng keeps the per-RPC principal from
  the metadata (gNMI 3.1) and the client certificate as the
  connection's authentication only (Options 1).
- A plaintext legacy gRPC gateway always on beside the TLS listener.
  osvbng has one listener; plaintext exists only on loopback behind an
  explicit flag the chart never sets.
- A global config session lock (tests/21 "Second Config Session
  Returns 409") that a dead client held until its discard. osvbng's
  candidates are per principal (Options 4).
- Pagination on the show endpoints (tests/27) with a server-side clamp
  at 1000: a client that walked pages while sessions came and went
  could miss or repeat an entry (the "total drifted mid-walk" check
  guarded it). gNMI has no pagination: the subscribers tree is one
  Get or one Subscribe ONCE of every entry once (OS-40), and
  BenchmarkSubscribersProvider holds it at 50k sessions in about a
  second.
- The CLI help and `?` completion came from the OpenAPI document
  fetched at startup with an ETag; osvbng's CLI carries the schema in the
  binary and ships in the CP image, one build for both.

## Oracles and real equipment

- gnmic 0.49.0 (the pinned lab client, tests/lib/gnmi-get.sh): `-u`
  and `-p` set the username and password metadata, `--token` the
  authorization header, `--tls-ca`, `--tls-cert` and `--tls-key` the
  trust and the client pair, `--tls-server-name` the name checked,
  `--insecure` plaintext, `--tls-min-version` and `--tls-max-version`
  the negotiation bounds; `subscribe --mode once` is the ONCE
  SubscriptionList. What gnmic sends for `-u` without `-p` (a
  username with an empty password) is read off the CP's audit line in
  tests/26; the two forms are refused alike without a client
  certificate.
- grpc-go v1.83.0: `credentials.NewTLS` applies MinVersion 1.2 when
  the config sets none; a client that offers at most 1.1 fails the
  handshake, which the gRPC client reports as Unavailable, not as a
  gNMI status.
- bngblaster 0.9.30 (the subscriber oracle for tests/28): 50 IPoE
  sessions dual stack over a 1:1 inner VLAN range under one profile,
  the shape of tests/04 with the count raised.

## No-lock-in and resilience answers

- A second access protocol: nothing here is protocol-aware; the
  subscribers tree is the pipeline's and tests/28's sessions could be
  PPPoE.
- A second transport: not touched.
- A non-VPP UP: not touched; the listener and the CLI are CP-only.
- Hardcoded policy: none. The client CA is optional and
  operator-installed; the users file is the phase 1 store; the TLS
  floor is the specification's; no candidate timeout is invented.
- Resilience (rule 10): candidates are process memory of one CP
  instance and die with it; the generations they commit persist
  (ADR 0050) and reach every replica. A second CP replica (#276) will
  see a principal's candidate on one instance only, which is the
  per-principal choice's known edge and the day the config service
  moves candidates to Redis (ADR 0016); nothing projects to a UP.

## Exit

- `internal/cp/gnmi`: TestAuthentication extended (username alone
  refused without a client certificate, GL-6), TestClientCertificate
  (a listener with a client CA refuses a connection without one and
  one from another CA, accepts one from the bundle and then
  authorizes a username alone, GL-3, GL-6, GL-8), TestTransactionVerbs
  (the seven RPCs, the second Enter refused, the conflict at commit,
  the discard, the acknowledgement gate, GL-13 to GL-18, GL-22).
- `internal/cli`: TestConfigureVerbs (the verbs over a fake mi
  service, the bare value typed by the schema, the JSON document, the
  help), TestDialWithAClientCertificate (GL-19, GL-21).
- tests/26-gnmi-tls (v0 28's shape): TLS with a password and with a
  token accepted through gnmic and through osvbng off loopback, the
  session at TLS 1.3 and a 1.1 client refused, plaintext off loopback
  refused, no credentials, a wrong password and a wrong token
  refused, an untrusted CA at the client refused, a username alone
  refused on the server-only listener, then the listener restarted
  with the client CA: no client certificate refused, another CA's
  certificate refused, the bundle's certificate accepted with a
  username alone, the CLI with -cert and -key, every refusal on the
  audit line (GL-1 to GL-8, GL-11, GL-19, GL-22).
- tests/27-cli-config (v0 21's shape): show as a table and a tree,
  configure, set a leaf and a JSON node, diff, commit and the running
  configuration changed, configure, set, discard and running
  unchanged, a second configure by the same principal refused, a
  second principal's candidate refused at commit after the first
  committed, help (GL-13 to GL-18, GL-21).
- tests/28-gnmi-subscribers (v0 27's shape): 50 dual-stack IPoE
  sessions listed whole through one Get and one Subscribe ONCE, every
  id once, the count equal to the blaster's (GL-20).
