# Research note: the HTTP authentication and accounting provider (the aaa component's fourth identity)

Written before implementation, per ADR 0024.

- Issue: vbng #378
- Phase 1 step or work package: work package 3 (AAA) of
  design/v0-parity-plan.md, its last open M1 item, in the order
  Brandon set on 2026-11-11 (#374, then the HTTP provider, then the
  gNMI equivalents of v0 21, 27 and 28)
- Feeds ADRs: one, if the provider lands: the reply contract an
  operator integrates against is a stack decision (the request and
  reply documents, their version, what an HTTP status means, how
  accounting rides the ADR 0033 lifecycle over HTTP). ADR 0033 (the
  lifecycle is the core's, the provider only sends) and ADR 0031 (one
  record, one writer) are unchanged and bind this provider

## Question

An operator whose subscriber truth lives behind an API, not a RADIUS
server, has no provider in osvbng: the aaa component offers LOCAL,
ACCEPT_ALL and RADIUS (`internal/cp/aaa/service.go` New;
`internal/cp/aaa/radius`). v0 shipped `subscriber.auth.http` for
exactly that operator (osvbng #58, Brandon, 2026-02-01: "This solves
the need to run a RADIUS infrastructure, while keeping similar
authentication patterns, tight integration into existing OSS/BSS
systems ... consolidating the need for RADIUS being a middleman since
typically most deployments will integrate a workflow from their
OSS/BSS to provision southbound via a database which RADIUS connects
to"), and the parity plan carries it as a provider (v0-parity-plan.md
"What is not in scope for parity": "v0's HTTP auth provider is
carried as a provider"). Nobody outside veesix has asked for it by
name; the ask is the product's own (a greenfield small ISP at M2 has
a billing system with an API before it has a RADIUS server) and v0's
demo motive. Whether that makes it M1 is the first decision of this
note, put to Brandon, not assumed.

What the provider must do, if it lands: answer the Authenticate stage
for a policy whose provider is HTTP by one POST to the operator's
endpoint carrying what the pipeline knows of the admission (the
username the policy built, the circuit, the tags, the evidence, the
credential a PPP peer offered, the Acct-Session-Id), read the reply
onto the same AuthResult the RADIUS reader and the local user fill
(service profile, static addresses, pools, timers, DNS, routes,
Class), refuse by name what it cannot honour (rule 8a), and, if
decided, send the session's Start, Interim and Stop as further POSTs
through the one accounting lifecycle of ADR 0033, acknowledged by the
server's status. The client binds like the RADIUS socket does
(research/radius-vrf.md Decisions 1 and 5: `bind-interface` and
`source-address`, a device of the CP's own namespace, refused by name
when absent), trusts the server by a configured CA or the image's
roots, and keeps its credentials under `osvbng:sensitive`.

What breaks without it: the operator above runs a RADIUS server as a
shim in front of the API, which v0's issue names as the thing to
remove; and work package 3 stays open.

## Sources read

- rfc9110 (HTTP Semantics; specs/rfc/rfc9110.txt, fetched
  2026-11-11): 8.3 Content-Type (a sender SHOULD generate it), 9.2.1
  safe methods, 9.2.2 idempotent methods (a client SHOULD NOT
  automatically retry a non-idempotent request unless it knows the
  semantics are idempotent, and SHOULD NOT retry a failed automatic
  retry), 9.3.3 POST, 10.2.3 Retry-After (delay-seconds or an
  HTTP-date, with 503), 11.1 the authentication scheme framework,
  11.2 token68, 11.6.2 Authorization (a proxy MUST NOT modify it),
  12.5.1 Accept, 15.3.1 200 (for POST, the status of or results from
  the action), 15.4 redirection (a user agent MAY follow; automatic
  redirection of an unsafe method "needs to be done with care"; when
  following, Authorization is among the fields to remove), 15.5 4xx
  (400, 401 with a WWW-Authenticate challenge, 403 "the client SHOULD
  NOT automatically repeat the request with the same credentials",
  413, 415, 422), 15.6 5xx (503 with an optional Retry-After).
- rfc8259 (JSON; specs/rfc/rfc8259.txt): 2 grammar, 4 objects (names
  SHOULD be unique; duplicates are unpredictable), 6 numbers (integers
  within [-(2^53)+1, (2^53)-1] are interoperable), 7 strings, 8.1
  encoding (MUST be UTF-8 between systems; MUST NOT add a BOM; a
  parser MAY ignore one), 9 parsers (MUST accept all conforming texts;
  may set limits on size, depth, numbers and strings), 10 generators
  (MUST strictly conform).
- rfc9535 (JSONPath; specs/rfc/rfc9535.txt): 1.4 overview, 2.1
  syntax and semantics (a query MUST be well formed and valid, an
  implementation MUST raise an error otherwise and MUST NOT silently
  malfunction), 2.3 selectors, 4 security considerations (injection,
  availability attacks on naive descendant evaluation, unpredictable
  behaviour on duplicate names). Read to decide whether the reply is
  read by path at all (Options, 2): it is not.
- rfc8446 (TLS 1.3; specs/rfc/rfc8446.txt): 4.3.2 CertificateRequest,
  4.4.2.2 server certificate selection (clients SHOULD send
  server_name), 4.4.2.3 client certificate selection, 4.4.2.4
  receiving a certificate (an empty Certificate MUST abort; MD5 MUST
  abort; SHA-1 RECOMMENDED abort; validation per rfc5280), 9.1 and
  9.2 mandatory cipher suites and extensions, Appendix D backward
  compatibility (D.1 negotiating with an older server, D.5: no RC4,
  nothing under 112 bits, no SSL, prefer forward-secret AEAD suites
  with older versions).
- rfc7617 (Basic; specs/rfc/rfc7617.txt, fetched 2026-11-11 because
  rfc9110 11.1 defers the scheme to it): 2 (user-pass = user-id ":"
  password, base64 into token68; user-id MUST NOT contain a colon;
  neither MUST contain control characters), 2.2 (a client MAY send
  the credentials preemptively), 4 (cleartext over the carrier;
  SHOULD NOT be used without HTTPS).
- rfc6750 (Bearer; specs/rfc/rfc6750.txt, same reason): 2.1 (the
  Authorization header with the "Bearer" scheme and a b64token;
  clients SHOULD use the header, resource servers MUST support it),
  5.3 (clients MUST always use TLS with bearer tokens, MUST validate
  the certificate chain, MUST NOT leak the token).
- TR-459 (specs/tr-459.md): 4.5.46 DBNG subscriber statistics (the
  accounting start before any packet, the stop with the final
  statistics, interim by poll or push), R-95 to R-101 (the CP
  queries and uses statistics for accounting; R-100 the Accounting
  Stop MUST be generated after the session deletion procedure; R-101
  its counters SHOULD align with the latest statistics). AAA is the
  CP's in every row; nothing of this feature reaches a UP.
- osvbng at eea8dc1: `internal/cp/pipeline/pipeline.go` (AuthRequest
  454-504, AuthResult 506-549, Authenticator 554-556),
  `internal/cp/pipeline/accounting.go` (the Accounting interface
  39-50, AccountingPlan, Acknowledger, AccountingAck; planAccounting,
  tickAccounting with the On per generation, resumeAccounting),
  `internal/cp/aaa/service.go` (Provider, Register, Authenticate, the
  local user's leaves onto the AuthResult), `internal/cp/aaa/radius`
  (provider.go: the view per generation, Authenticate, Plan, the
  queue and its backoff, deliver; accept.go: the reader's table and
  the names check; accounting.go: the Accounting-Request's fields;
  request.go: the per-arm credential; bind_linux.go: the
  SO_BINDTODEVICE control; state.go: the server, group and policy
  counters; actions.go: Drop and the clear), `internal/cp/aaa/radius/
  yang/osvbng-radius.yang` (the identity, the group and server shape,
  `device-name`, the policy's radius container, `osvbng:sensitive` on
  secret-key and password), `cmd/osvbng-cp/main.go` 193-240 (the
  wiring: one Register per identity, one SetAccounting),
  `internal/cp/gnmi/redact.go`, `api/proto/osvbng/journal/v1`
  (SessionContext's accounting fields, AcctAuthentic RADIUS and
  LOCAL only).
- ADR 0031 (one record per kind, one writer), ADR 0033 (the
  lifecycle: Start at Commit, STOP_PENDING in the routine, the stop
  after the active member's final report, the baseline fold, the
  retry forever on the backoff, Accounting-On per epoch; the provider
  only sends), ADR 0044 point 7 (counters as the model), ADR 0045
  (the DAS; not touched), ADR 0050 point 2 (the config tree persists
  as a Secret because it carries sensitive leaves); research/radius.md
  (the Accept onto the AuthResult, Decisions 7 and 8, defects 5, 13);
  research/radius-vrf.md Decisions 1 to 5; design/pppoe-and-radius.md
  "The osvbng-radius module" and "Accounting on the session context";
  design/subscriber-management.md precedence.
- osvbng at main (v0), `git log --follow` on every file (Provenance
  below): plugins/auth/http (provider.go, config.go, defaults.go,
  jsonpath.go, template.go, accounting.go), pkg/netbind (netbind.go
  HTTPClient, config.go EndpointBinding), docs/configuration/plugins/
  auth-http.md, docs/configuration/provisioning.md "HTTP Auth Plugin
  Default Mappings", issue #58 and PR #59.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| HTA-1 | A client SHOULD NOT automatically retry a request with a non-idempotent method unless it knows the request's semantics are idempotent: the authenticate POST is sent once per admission and never retried by the provider (the access protocol's own retry is the retry); the accounting POST is retried only because the contract makes the record idempotent by (acct_session_id, event, event_at) | rfc9110 9.2.2 | done | `provider.go` Authenticate (one send), `provider.go` deliver; `TestAuthenticateIsSentOnce`, `TestAccountingRetriesCarryTheSameKeyAndAGrowingDelay` |
| HTA-2 | A client SHOULD NOT automatically retry a failed automatic retry: one send per pass of the accounting queue, the next on the backoff, never a nested retry | rfc9110 9.2.2 | done | `provider.go` deliver (one send per pass); `TestAccountingRetriesCarryTheSameKeyAndAGrowingDelay` |
| HTA-3 | A sender SHOULD generate Content-Type: every request carries `application/json`; a reply whose Content-Type is not `application/json` (parameters aside) is a failure by name, never parsed | rfc9110 8.3, 8.3.1 | done | `transport.go` post (the headers), `provider.go` Authenticate (the Content-Type check); `TestRequestHeadersAndBody`, `TestAnOversizedReplyIsRefused` |
| HTA-4 | Automatic redirection of an unsafe method is done with care and strips Authorization: the provider follows no redirect; a 3xx is a failure by status | rfc9110 15.4 | done | `transport.go` open (CheckRedirect); `TestARedirectIsNotFollowed`, `TestStatusesRefuseByNameWithTheirCounters` |
| HTA-5 | 401 means the credentials were refused and 403 that the client SHOULD NOT repeat with the same credentials: both refuse the admission by name, counted `unauthorized`, with no dead marking (a credential fixed by the next commit takes effect at the next admission) | rfc9110 15.5.2, 15.5.4 | done | `provider.go` Authenticate; `TestStatusesRefuseByNameWithTheirCounters`; tests/25-http-aaa "A Wrong Token Is Refused As Unauthorized With No Dead Marking" |
| HTA-6 | 503 MAY carry Retry-After as delay-seconds: an endpoint marked dead by a 5xx stays dead for the larger of its `dead-time` and a delay-seconds Retry-After; the HTTP-date form is ignored with a counter | rfc9110 15.6.4, 10.2.3 | done | `transport.go` markDead with Retry-After; `TestStatusesRefuseByNameWithTheirCounters`, `TestADeadEndpointRefusesAtOnceAndTheNextAttemptAfterDeadTimeProbes`; tests/25-http-aaa "The Server Stopped Refuses By Name And Marks The Endpoint Dead", "The Server Back Returns The Endpoint To Service By The Next Attempt" |
| HTA-7 | 200 is the status of or results from the action for a POST: the authenticate reply is 200 with the JSON document, `accept` true or false inside it; any other 2xx on authenticate is a failure by name (the contract says 200); any 2xx acknowledges an accounting record | rfc9110 15.3.1, 9.3.3 | done | `provider.go` Authenticate (200), sendRecord (any 2xx); `TestStatusesRefuseByNameWithTheirCounters`, `TestAccountingIsAcknowledgedByAny2xx`; tests/25-http-aaa "DEV-1 Is Accepted By The Endpoint And Takes The Reply's Pool", "DEV-2 Is Rejected By The Server And Refused By Name" |
| HTA-8 | The Authorization field carries the client's credentials, sent preemptively on every request | rfc9110 11.6.2; rfc7617 2.2 | done | `transport.go` post; `TestRequestHeadersAndBody`, `TestBasicAndNoneCredentials` |
| HTA-9 | Basic credentials are base64 of user-id ":" password; the user-id MUST NOT contain a colon and neither MUST contain a control character: refused by the leaf patterns at commit | rfc7617 2 | done | `osvbng-http-aaa.yang` username and password patterns, `module.go` verifyEndpoints; `TestEndpointCredentialsAreVerified` |
| HTA-10 | Basic SHOULD NOT be used without HTTPS: a plain `http` URL is refused by the schema (Options, 4), so the SHOULD holds by construction | rfc7617 4 | done | `osvbng-http-aaa.yang` https-url; `TestOnlyHttpsIsAdmitted` |
| HTA-11 | A bearer token goes in the Authorization header with the Bearer scheme as a b64token: the leaf pattern is the b64token syntax | rfc6750 2.1 | done | `transport.go` post, the token's pattern; `TestRequestHeadersAndBody`, `TestEndpointCredentialsAreVerified`; tests/25-http-aaa "The Request Document Carries The IPoE Arm" |
| HTA-12 | Clients MUST always use TLS with bearer tokens and MUST validate the certificate chain: `https` is the only scheme and no leaf disables verification | rfc6750 5.3 | done | `osvbng-http-aaa.yang` https-url, `transport.go` open (no InsecureSkipVerify); `TestOnlyHttpsIsAdmitted`, `TestAnUntrustedServerIsRefused` |
| HTA-13 | Clients MUST ensure bearer tokens are not leaked: the token is `osvbng:sensitive`, never logged, and read only by a principal that may write it (ADR 0061's amendment of 2026-12-02, vbng #541; it was redacted in Get, Subscribe and the state view before) | rfc6750 5.3; osvbng-extensions sensitive | done | `osvbng:sensitive` on token, password and client-key; tests/25-http-aaa "The Endpoint's Counters Count The Admissions" (the token is on no CP log line); internal/cp/netconf `TestSensitiveLeavesReadAsStoredAndRoundTrip` (a secret is on no log line) |
| HTA-14 | JSON between systems MUST be UTF-8 without a BOM; a parser MAY ignore a BOM: the client sends UTF-8 and strips one leading BOM from a reply | rfc8259 8.1 | done | `transport.go` post (UTF-8, no BOM), `reply.go` readReply (the BOM stripped); `TestRequestHeadersAndBody`, `TestABomIsStripped` |
| HTA-15 | A generator MUST strictly conform to the grammar; a parser MUST accept every conforming text | rfc8259 9, 10 | done | encoding/json; `TestRequestHeadersAndBody`, `TestAReplyOffContractIsRefusedByName` |
| HTA-16 | Names within an object SHOULD be unique; a reply with a duplicate name is unpredictable: the contract requires unique names and the reader takes the last, which is what the parser does | rfc8259 4 | done | `reply.go` readReply (the last of duplicate names, unknown fields counted); `TestAReplyOffContractIsRefusedByName`; tests/25-http-aaa "The Reply's IPv6 Fields Become The Session's Address, Prefix And DNS" |
| HTA-17 | Integers within [-(2^53)+1, (2^53)-1] are interoperable: every number in the contract is an integer; the counters are 64-bit and the contract says so | rfc8259 6 | done | `document.go`, `reply.go` (integer fields, 64-bit counters); `TestAnAcceptFillsEveryAuthResultField`, `TestAccountingDocumentsCarryTheLifecycle` |
| HTA-18 | A parser may set limits on size and depth: a reply body is read to 64 KiB and refused beyond it, counted | rfc8259 9 | done | `transport.go` post (the bound), `provider.go` Authenticate; `TestAnOversizedReplyIsRefused`, `TestAReplyThatStallsOrDropsMidBodyIsRefused` |
| HTA-19 | A TLS client MUST implement the 1.3 mandatory cipher suites and extensions, including server_name, and SHOULD send server_name: Go's crypto/tls at the pinned toolchain does; the SNI is the URL's host | rfc8446 9.1, 9.2, 4.4.2.2 | done | crypto/tls, `transport.go` open (the server name from the URL); `TestAuthenticateOverTlsWithTheConfiguredCa`; tests/25-http-aaa "DEV-1 Is Accepted By The Endpoint And Takes The Reply's Pool" |
| HTA-20 | No RC4, nothing under 112 bits, no SSL 2.0 or 3.0 for any version; forward-secret AEAD suites preferred with older versions: the minimum version is TLS 1.2, cipher suites are the toolchain's defaults | rfc8446 D.5, D.1 | done | `transport.go` open (MinVersion TLS 1.2, the toolchain's suites); `TestAuthenticateOverTlsWithTheConfiguredCa` |
| HTA-21 | The client MUST abort on an empty Certificate and on an MD5-signed one, SHOULD on SHA-1; the chain is validated per rfc5280 against the configured CA or the image's roots | rfc8446 4.4.2.4 | done | crypto/tls, `transport.go` open (RootCAs), `module.go` trust; `TestAnUntrustedServerIsRefused`, `TestEndpointCredentialsAreVerified` |
| HTA-22 | A server MAY request a client certificate and MAY abort without one: `client-certificate` and `client-key` (sensitive) present the certificate; both or neither | rfc8446 4.3.2, 4.4.2.3, 4.4.2.4 | done | `transport.go` open (Certificates), `module.go` clientPair; `TestAClientCertificateIsPresented`, `TestEndpointCredentialsAreVerified` |
| HTA-23 | After the session deletion procedure, with accounting enabled, the CP MUST generate the Accounting Stop: the stop event through ADR 0033 point 5, the same step of the one routine as RADIUS's | TR-459 R-100; ADR 0033 point 5 | done | `provider.go` Stop and sendRecord, the core's routine; tests/25-http-aaa "The Client's Release Sends A Stop With Cause User-Request And The Final Counters" |
| HTA-24 | The Stop's counters SHOULD align with the latest statistics the CP holds: the active member's final report, else the baseline after the bound, as the core does for every provider | TR-459 R-101; ADR 0033 point 5 | done | the core's final report; tests/25-http-aaa "The Client's Release Sends A Stop With Cause User-Request And The Final Counters" |
| HTA-25 | The CP uses the statistics reports for accounting: the interim event from the core's timer with the folded total, one generation in the queue | TR-459 R-96, R-99; ADR 0033 point 6 | done | `provider.go` Interim; `TestAccountingIsAcknowledgedByAny2xx`; tests/25-http-aaa "An Interim Carries Nonzero Counters Within One Interval" |
| HTA-26 | The core owns every transition of the accounting record and the provider only sends and reports acknowledgements; a record is retried on the backoff forever until acknowledged or cleared | ADR 0033 points 3 to 5; ADR 0031 point 1 | done | `provider.go` deliver and sendRecord, `aaa/accounting.go` (the dispatcher); `TestAccountingRetriesCarryTheSameKeyAndAGrowingDelay`, `TestAnAccountingTransportErrorRetries`, `TestARecordWhoseEndpointIsGoneRetries`, `TestStopDropsAPendingStartAndDropClearsTheQueue`, `TestTheServiceDispatchesAccountingByPolicy`; tests/25-http-aaa "A Stop Pending Across A CP Restart Is Delivered After It" |
| HTA-27 | Nothing node-local crosses the wire: the request names the circuit, the tags, the evidence and the policy's NAS-Port-Id, never a UP, a port handle or an interface | rule 5; research/radius.md RAD-24 | done | `document.go`; `TestRequestHeadersAndBody`; tests/25-http-aaa "The Request Document Carries The IPoE Arm" |
| HTA-28 | A reply naming a pool or a service profile the configuration lacks refuses the admission by name; a reply the reader cannot parse or that fails the contract refuses it too; nothing defaults | rule 8a; research/radius.md RAD-62 | done | `reply.go` readReply (the names check, the parse errors); `TestAReplyNamingAnUnknownPoolOrProfileIsRefused`, `TestAReplyOffContractIsRefusedByName`; tests/25-http-aaa "DEV-2 Is Rejected By The Server And Refused By Name" |
| HTA-29 | The client's socket binds to `bind-interface` with SO_BINDTODEVICE before its bind and to `source-address` as its local address; a device the namespace lacks is refused by name at the dial, counted, never an unbound fallback; a changed leaf is a new transport | research/radius-vrf.md RVRF-1, RVRF-3, RVRF-9, RVRF-10, Decisions 1 to 4 | done | `aaa/bind_linux.go` BindToDevice, `transport.go` open (the dialer); `TestBindInterfaceAbsentIsRefusedByNameOnTheDial`, `TestAChangedEndpointIsANewTransport` |
| HTA-30 | The endpoint's password, token and client key are `osvbng:sensitive`; the config tree that carries them persists as a Secret | osvbng-extensions sensitive; ADR 0050 point 2 | done | `osvbng:sensitive` on password, token and client-key, ADR 0050 point 2 unchanged; internal/cp/gnmi `TestSensitiveLeavesReadAsStored`, `TestEndpointCountersAndDeadSince` |

## Options the spec leaves open, and the choice

- **Whether M1 needs the provider at all, and who asks (Decisions,
  1).** The parity plan lists it as work package 3's last M1 item and
  Brandon ordered it on 2026-11-11 ahead of the gNMI equivalents of
  v0 21, 27 and 28; v0 built it for the v1.0.0 demo as the integration
  story beyond RADIUS (#58). No customer has asked by name. Three
  options: (a) build it now, in this session, as the issue was filed;
  (b) move it to M2 and take the gNMI equivalents next; (c) drop it
  from parity. Recommended: (a). It is the smallest provider of the
  three (one POST each way over a fixed document, the lifecycle
  already the core's), it closes the package, and the M2 target ("a
  greenfield small ISP") is the operator #58 describes. Put to
  Brandon first; a (b) ends this session at the note.
- **The reply contract: ours and versioned, or v0's JSONPath mappings
  (Decisions, 2).** v0 read the reply by JSONPath: an allowed
  condition of one path equal to one string, attribute mappings from
  a path to an internal attribute name, and a default list of
  twelve attributes each tried at three to five guessed paths
  (`ip_address`, `ip`, `framed_ip_address`, `subscriber.ipv4.address`,
  ...; provisioning.md "HTTP Auth Plugin Default Mappings"), every
  value a string re-parsed by its consumer. rfc9535 is 3179 lines of
  grammar and semantics with its own security section (4.1: naive
  descendant evaluation and injection); v0 implemented a dot-and-
  index subset of it in 130 lines (jsonpath.go) that is neither
  rfc9535 nor documented as a subset, which under rule 3 is a
  protocol written from memory. The alternative is a document of
  ours: field names fixed by this note, one per AuthResult field in
  snake_case, typed (addresses as strings the reader parses, timers
  and intervals as integers, Class as base64 strings, routes as
  prefix strings), a `version` integer in both directions, `accept`
  and `reason` in the reply, unknown fields ignored with a counter so
  a server may add fields ahead of the CP. An operator writes the
  server to the document, as they write it to RADIUS's dictionary;
  nothing is mapped and nothing is guessed. Recommended: ours,
  versioned, no JSONPath, no templates (v0's Go templates over the
  request let an operator rename fields, which the fixed document
  does not need). rfc9535 stays in the corpus as the reason not to
  read by path.
- **The endpoint shape and where the policy names it (Decisions,
  3).** After osvbng-radius: a module `osvbng-http-aaa` with the `HTTP`
  identity, a list `aaa/http/endpoints/endpoint[name]` (the server the
  policy selects, as a RADIUS group is), and a `policy/http` container
  with `authentication-endpoint` and `accounting-endpoint` leafrefs,
  the two leaves because LOCAL or RADIUS authentication with HTTP
  accounting, and HTTP authentication with RADIUS accounting, are
  both expressible (research/radius.md Decisions 7), a policy naming
  at most one accounting selection across the two modules (the
  verifier). The endpoint: `url` (the base, `https` only, Options 4;
  the two resources `<url>/authenticate` and `<url>/accounting`
  beneath it, so one endpoint entry serves both and the contract's
  paths are fixed), `nas-identifier` (mandatory, as the group's: the
  name the server logs and keys sessions by, since a CP's address is
  not stable, rule 5; carried in every document), `authentication-method`
  (NONE, BASIC, BEARER) with `username`, `password` and `token` (as
  built: leaves beside the rest, a config container holds leaves
  only, YM-11),
  `tls` (Options 5), `timeout`, `dead-time`, `source-address`,
  `bind-interface`. No `method` leaf (POST), no headers map, no body
  template, no per-event endpoints (v0 had all four; a fixed contract
  needs none). Alternative weighed: one URL per resource on the
  policy; rejected, the endpoint is the thing with credentials and
  trust, named once.
- **Plain http (Decisions, 4).** v0 allowed `http://`. rfc6750 5.3
  makes TLS a MUST for bearer tokens, rfc7617 4 a SHOULD NOT without
  it for Basic, and the request body carries the PPP peer's PAP
  password, which is the subscriber's secret whatever the client's
  credentials are. Options: (a) `https` only, the URL's pattern
  refusing anything else at commit; (b) both, with `http` refused
  when `authentication` is not NONE; (c) both, the operator's risk.
  Recommended: (a). An API on a cluster-local plain port is fronted
  by its ingress or mesh with a certificate the operator already
  owns; the lab runs TLS with a fixture CA, so the product's only
  path is the one proven. secure by design, no leaf to turn it off.
- **TLS trust and client identity (Decisions, 5).** The endpoint's
  trust leaves (as built, beside the rest under YM-11):
  `ca-certificate` (PEM text, one or more
  certificates; unset, the image's root store), `client-certificate`
  and `client-key` (PEM text, the key `osvbng:sensitive`; both or
  neither, verified at commit, and the pair parsed at commit so a
  mismatched key is refused by name there, not at the first
  admission), the minimum version TLS 1.2 (rfc8446 D.1: a 1.3 client
  negotiates down to a 1.2 server; D.5's floor is 1.0 but nothing
  below 1.2 has an AEAD suite the toolchain offers), cipher suites
  the toolchain's, SNI the URL's host, no `insecure-skip-verify`
  (rfc6750 5.3 MUST validate; an operator with a self-signed server
  puts its certificate in `ca-certificate`). PEM in the tree rather
  than file paths (v0's `ca_cert_file`, `cert_file`, `key_file`):
  the tree is the one source every CP replica loads (ADR 0019
  failover) and it already persists as a Secret for the RADIUS
  secrets (ADR 0050 point 2); a file path would make the
  configuration depend on a mount the chart does not render. The
  Kubernetes operator who keeps the key in a Secret of their own
  puts its PEM in the leaf by the same gNMI Set that configures the
  endpoint. Alternative weighed: a `server-name` override for SNI
  and verification; rejected under rule 1 until a deployment
  reaches a server by an address its certificate does not name.
- **Timeout, retry and dead time (Decisions, 6).** RADIUS retransmits
  on a schedule because UDP loses datagrams (rfc2865 2.5); HTTP runs
  on TCP and a lost reply is a timeout, not a lost datagram, so there
  is no schedule: `timeout` (default 5 s, the whole exchange from the
  dial to the last byte of the reply; v0's 30 s held a punt worker
  for half a minute) and one send. The authenticate POST is never
  retried (HTA-1): DHCP's DISCOVER and PPP's Authenticate-Request
  retry on the subscriber's clock, and a retry inside the stage would
  double the server's load under the storm that caused the timeout.
  A transport failure (dial, TLS, timeout, a reset) or a 5xx marks
  the endpoint dead for `dead-time` (default 30 s, as the group's)
  during which every admission under a policy naming it is refused
  at once without a request, counted `refused` on the policy as the
  group counts (v0 had no dead marking and v0's RADIUS blocked
  admissions 27 s per request during an outage, research/radius.md
  defect 13); the first admission after the dead time is the probe,
  there is no Status-Server analogue (a health URL would be a
  contract addition nobody asked for). 401 and 403 are not outages
  (HTA-5). A 4xx other than those on authenticate (400, 413, 415,
  422: the server rejects our document) is a failure by status,
  counted, no dead marking: the next admission tries again, since
  the fault is a contract mismatch the operator fixes on either side.
  Accounting: the record retries on ADR 0033's backoff forever
  (doubling from `timeout` to 60 s between passes, a log line at the
  cap) whatever the failure, 4xx included: dropping a record on a
  422 would lose it, which is v0's defect 5 by another route; the
  operator's accounting clear (ADR 0044 point 8) is the way out, as
  for RADIUS. Recommended as written.
- **Accounting over HTTP at all, and its events (Decisions, 7).** v0
  sent Start, Update and Stop as fire-and-forget POSTs to per-event
  URLs, errors logged and dropped, no delay, no retry (accounting.go
  34-146): research/radius.md defect 5 verbatim. The ADR 0033
  lifecycle is the core's and provider-independent: Plan at Commit,
  the Start queued, the interim generation, the Stop after the final
  report, the acknowledgement back through the Acknowledger. Adding
  HTTP as a second sender costs an encoder (one document for start,
  interim and stop, the `event` field naming which), the same queue
  shape as the RADIUS provider's (one pending per kind per session,
  the backoff, Drop), and a dispatcher in the aaa package: the
  pipeline holds one `Accounting` (SetAccounting) and the aaa
  Service becomes it, routing Plan, Start, Interim, Stop and Drop to
  the provider whose selection the policy names, Groups and On to
  the providers that list groups. Options: (a) authentication only
  in this issue, accounting over HTTP its own issue; (b) both now.
  Recommended: (b), because the server #58 describes wants the
  session records more than the authentication (billing lives
  there), and the lifecycle work is already done. No Accounting-On
  equivalent: rfc2866 5.1's On exists so a RADIUS server closes the
  sessions of a NAS that rebooted, and sessions survive a CP
  restart here (ADR 0033 point 8 sends it once per state epoch);
  the HTTP server learns every session's life from its start and
  stop and an `on` event would be a contract field with no consumer
  (rule 1). Acct-Authentic for an HTTP-authenticated session
  accounted over RADIUS is Remote (rfc2866 5.6 value 3): the journal
  enum gains ACCT_AUTHENTIC_REMOTE and the RADIUS Plan sets it when
  the policy's provider is HTTP; the HTTP document carries the same
  as `"authentic": "local" | "radius" | "remote"`.
- **The idempotency of the accounting POST (Decisions, 7, with
  HTA-1).** rfc9110 9.2.2 permits an automatic retry of a POST when
  the client knows the semantics are idempotent by design. The
  contract states it: a record is identified by (`acct_session_id`,
  `event`, `event_at`), a retransmission carries the same three with
  a larger `delay` (Acct-Delay-Time's analogue, rfc2866 5.2, the
  seconds since the event) and a new `sent_at`, and the server MUST
  treat a repeat as the same record. An interim generation replaced
  in the queue is a new record (a new `event_at`); the server keeps
  the latest.
- **What the request carries (Decisions, 2).** `version` 1,
  `nas_identifier`, `policy`, `username`, `access_protocol` ("IPOE",
  "PPPOE"), `circuit` (the operator's circuit id), `client_mac`,
  `outer_vlan` and `inner_vlan` (0 when the circuit has none),
  `evidence` {`circuit_id`, `remote_id`, `hostname`, `peer_id`;
  absent ones omitted}, `credentials` for a PPP peer only
  ({`protocol`: "PAP", `password`} or {`protocol`: "CHAP", `id`,
  `challenge` and `response` as base64}; a DHCP admission has none
  and no placeholder is invented, the HTTP server needs no password
  attribute, unlike rfc2865 4.1), `acct_session_id`. Nothing
  node-local (HTA-27). The subscriber profile's name is not sent:
  nothing in v0 or #58 reads it, and the policy name is (v0 sent
  `policy_name`).
- **What the reply carries (Decisions, 2).** `version` 1 (another
  value refuses the admission by name), `accept` (required; false is
  a reject, counted `rejects`, with `reason` logged at debug as
  Reply-Message is), and for an accept the AuthResult's fields by
  name: `service_profile`, `ipv4_address`, `ipv4_netmask`,
  `ipv4_pool`, `dns_servers` (ordered), `session_timeout`,
  `idle_timeout`, `acct_interim_interval` (floored at 60 with a
  counter as RAD-57, behind the service profile's leaf as RAD-53),
  `class` (base64 strings, every one echoed in the accounting
  documents and, when RADIUS accounts the session, in every
  Accounting-Request), `accounting_username`, `framed_routes`
  (prefix strings; the next hop is the session, as a 0.0.0.0 gateway
  in Framed-Route is), `ipv6_address`, `ipv6_pool`,
  `delegated_prefix`, `pd_pool`, `ipv6_dns_servers`, `slaac_prefix`,
  `slaac_pool`, `interface_id` (16 hex digits). The same precedence
  as the RADIUS reader: a pool or profile name the configuration
  lacks refuses the admission (HTA-28); a netmask without an address
  is counted and ignored; an address or prefix that does not parse
  refuses the admission by name (a RADIUS attribute of the wrong
  length does the same, RAD-19). Unknown fields are counted in the
  module's drops list and skipped (rfc2865 sec 5's stance, so a
  server may run ahead of the CP). An empty object with `accept`
  true is a plain accept, the ACCEPT_ALL shape.
- **What the accounting documents carry.** `version` 1, `event`
  ("start", "interim", "stop"), `nas_identifier`, `acct_session_id`,
  `policy`, `username` (the accounting username: the reply's, else
  the policy's), `access_protocol`, `circuit`, `client_mac`,
  `outer_vlan`, `inner_vlan` (the circuit and the tags identify the
  line; no NAS-Port-Id, which is a RADIUS policy's template),
  `evidence`, `class`, `authentic`, `ipv4_address`,
  `ipv6_address`, `delegated_prefix`, `slaac_prefix` (the addresses
  bound, following the binding as the Accounting-Request does, #347),
  `established_at` and `event_at` (RFC 3339, UTC), `delay` (seconds,
  per send), `sent_at`; on interim and stop `input_octets`,
  `output_octets`, `input_packets`, `output_packets` (64-bit, the
  fold the core computed, both families summed) and `session_time`;
  on stop `terminate_cause` (the journal enum's name without its
  prefix, as the subscribers tree shows it). The reply's status alone
  acknowledges (2xx); its body is ignored.
- **Counters and state (ADR 0044 point 7).** Per endpoint: `dead-
  since`; `authenticate-requests`, `accepts`, `rejects`,
  `unauthorized`, `failures` (a non-2xx other than 401 and 403, a
  reply off contract), `timeouts`, `transport-errors` (dial, TLS, a
  reset, the bind refused), `accounting-requests`,
  `accounting-acks`, `accounting-failures`; the module's drops list
  names the reply fields ignored by reason. Per policy under HTTP:
  `refused` (the endpoint dead, a reply refused by name).
  `state.changed` on a dead marking and its clearing, as the server's.
- **Concurrency.** The Authenticate stage runs on the punt workers
  (32, cmd/osvbng-cp/main.go), so at most 32 authenticate requests are
  in flight; the accounting queue sends each due record on its own
  goroutine as the RADIUS one does. One `http.Transport` per endpoint
  with idle connections kept per host (the toolchain's default of
  two idle connections per host would open a TLS handshake per
  request under a storm; 32 is the worker count), HTTP/2 when the
  server offers it, no proxy from the environment (a `HTTPS_PROXY`
  in the pod's environment is not a leaf and would route the
  subscriber's credentials somewhere the tree does not name). A
  changed `url`, `tls`, `source-address` or `bind-interface` is a
  new transport at the next request, the old one closed after its
  in-flight requests (RVRF-10's rule).
- **Logging.** The request and reply bodies are never logged above
  debug and the credential fields never at all: debug lines carry
  the endpoint, the username, the status and the reason.

## v0 behavior and audited defects

v0 is osvbng at main (2026-11-11). Provenance from `git log
--follow`:

| File | Authors | Note |
| --- | --- | --- |
| plugins/auth/http/provider.go, config.go, defaults.go, jsonpath.go, template.go, accounting.go | Brandon only (BSpendlove and Brandon are the same author; #59, #64, #107, #109, #217, #244, #293, #296) | nothing is ported: the contract is new and the client is written to the ledger |
| pkg/netbind (netbind.go, config.go, control.go, netns.go) | Brandon only (#293, #296, #346) | audited in research/radius-vrf.md; HTTPClient read here |
| docs/configuration/plugins/auth-http.md, docs/configuration/provisioning.md | Brandon only | - |

None of the four external contributions (Adigun, Saphal, kbu9999,
nicko170) touches any file above.

What v0 did:

- One provider at a time (`auth_provider: http`), configured under
  `plugins.subscriber.auth.http`: `endpoint` (a Go template over the
  request), `method` (POST), `timeout` (30 s), `tls` (insecure skip,
  CA, client cert and key as file paths), `auth` (basic or bearer),
  `headers` (any), `request_body.template` (a Go template, the
  default a JSON object of username, MAC, session id, tags,
  interface, access type, policy, device id and ip),
  `response.allowed_condition` (one JSONPath equal to one string;
  absent, 200 is allowed and 401 or 403 denied, any other status an
  error) and `response.attribute_mappings` (JSONPath to an internal
  attribute name), `accounting` (enabled, per-event endpoint, method
  and body template; the defaults `<endpoint>/<acct id>/accounting/
  start|update|stop`).
- The client through netbind.HTTPClient: a Dialer with the VRF
  control and the source address inside the LCP namespace, a
  Transport with `Proxy: http.ProxyFromEnvironment`, 100 idle
  connections, HTTP/2, the client timeout.
- The reply: parsed into `map[string]interface{}`, the twelve default
  attributes each tried at three to five guessed paths in a fixed
  order, then the operator's mappings; every value rendered to a
  string (floats formatted, bools as "true") and handed to the AAA
  layer as `map[string]string`, re-parsed by each consumer.
- Accounting: `StartAccounting`, `UpdateAccounting`, `StopAccounting`
  render the endpoint and body templates and POST once; every error
  returns nil after a log line; a 4xx or 5xx is a warning.

Audited defects, with evidence; the rewrite reproduces none:

1. No reply contract: the allowed condition and every attribute were
   paths guessed over an arbitrary document (defaults.go 36-137:
   `ip_address`, `ip`, `framed_ip_address`, ...), so a server that
   happened to return `"ip": "10.0.0.1"` for some other meaning
   assigned a static address, and a server whose reply used none of
   the guesses silently granted a plain accept. Ours: a fixed
   versioned document (Options, 2); a field that does not parse
   refuses by name.
2. The JSONPath subset of jsonpath.go is neither rfc9535 nor stated
   as a subset (dot and `[n]` only; a key containing a dot cannot be
   named; a malformed path stops parsing silently at the bad token,
   parsePath 109-113 and 120-122, and matches a prefix of the
   intended path). Rule 3 by name. Ours: no path language.
3. Fire-and-forget accounting (accounting.go 34-146): the Stop lost
   on any error, no delay, no retry, no queue, no acknowledgement
   read back; research/radius.md defect 5 again. Ours: the ADR 0033
   lifecycle (HTA-23 to HTA-26).
4. No dead marking and a 30 s default timeout (defaults.go 36,
   provider.go 55-57): an unreachable server held each admission's
   worker for 30 s with no refusal path (research/radius.md defect
   13's shape). Ours: 5 s and a dead time (Options, 6).
5. `insecure_skip_verify` (config.go 29) and plain `http://` with
   basic or bearer credentials, against rfc6750 5.3 and rfc7617 4;
   `Proxy: http.ProxyFromEnvironment` (netbind.go 150) sent the
   subscriber's credentials through whatever proxy the process
   environment named. Ours: https only, no skip, no proxy (Options,
   4, 5; Concurrency).
6. Every attribute a string re-parsed per consumer (provider.go
   extractAttributes; jsonpath.go ExtractString): a float 86400.5
   became the text "86400.5" and failed as a timeout downstream with
   no counter. Ours: typed fields on the AuthResult, refused at the
   reader.
7. Node-local identity in the request: `interface` (the VPP
   interface name) in the default body template and `DeviceIP`
   (defaults.go 8, template.go 14-22); rule 5. Ours: the circuit,
   the tags, the evidence, the NAS identity (HTA-27).
8. A `Content-Type` check absent on the reply: any body was parsed
   as JSON (provider.go checkAllowedCondition). Ours: HTA-3.
9. Redirects followed with Go's default policy (up to ten, the
   Authorization header dropped on a cross-host redirect by the
   toolchain), so a misconfigured URL authenticated against whatever
   the redirect named. Ours: none followed (HTA-4).
10. No lab suite exercised the provider (the issue; tests/ has no
    http auth suite; the only mention is a CLI OpenAPI output). The
    PR's evidence is a log excerpt against an ad hoc uvicorn script.
    Ours: tests/25-http-aaa.

## Oracles and real equipment

There is no HTTP AAA server to act as an oracle: the contract is
ours, so the oracle is a scripted server written to this note (a
Python `http.server` on the lab's python:3.12-alpine image, serving
TLS with a committed fixture CA, logging every document it receives
as one JSON line and appending accounting records to a file the suite
reads; the suite's knobs select the reply per username: accept with
the fixture's fields for DEV-1, reject for DEV-2). Unit tests run the
provider against `net/http/httptest`'s TLS server, which is the same
`crypto/tls` the product uses.

What the toolchain does that the note relies on (Go 1.25 as go.mod
pins): `crypto/tls` implements rfc8446 9.1 and 9.2's mandatory set
and sends server_name from the dial address; `net/http.Client`
follows redirects unless `CheckRedirect` returns `ErrUseLastResponse`;
`http.Transport` sends `Proxy` from the environment only when the
field is set; `encoding/json` takes the last of duplicate names
(rfc8259 4's "many implementations"), rejects a leading BOM (hence
HTA-14's strip), decodes integers into uint32 and uint64 fields and
refuses a fraction or an overflow with an error naming the field.

Real equipment: none to compare with. v0's behaviour against its
uvicorn script is the only prior art and is audited above.

## No-lock-in and resilience answers

- A second access protocol (rule 9, question 1): the request's
  `credentials` object is the pipeline's Credentials arm, filled by
  the frontend and read by no core file; L2TP's LNS admission adds a
  `protocol` value and nothing in the provider changes. The
  `access_protocol` field is the frontend's name as the session
  context records it.
- A second transport (question 2): the request names the circuit and
  its tags from the arrival context, whatever carries them.
- A non-VPP UP (question 3): the UP is not involved; the counters an
  interim carries are the core's fold of whatever reports the UP
  sends (ADR 0033 point 6, StatsQuery for a UP that cannot push).
- Hardcoded policy (question 4): the URL, the NAS identity, the
  credentials, the trust, the timeout and the dead time are leaves;
  the document's field set is the contract (a stack decision in the
  ADR), not policy; a reply the CP cannot honour is refused, never
  defaulted (HTA-28). The constants are the toolchain's TLS suites,
  the 64 KiB reply bound and the idle connection count, none of them
  operator policy.
- Resilience (rule 10, question 5): nothing is projected to a UP;
  the decision rides the session context in the journal as every
  provider's does (ADR 0031); the accounting record and its fold
  across a switchover are the core's (ADR 0033 point 7), so a
  switchover sends no HTTP request, exactly as it sends no RADIUS
  packet, proven for every provider by tests/13-radius-switchover; a
  CP restart resumes every START_PENDING and STOP_PENDING record
  through the provider (resumeAccounting), which the suite proves
  with a Stop pending across the restart. What survives CP failover:
  the leaves and the records; the dead marking is derived and
  starts clear.

## Exit

- `osvbng-http-aaa` module: the `HTTP` identity, the endpoints list,
  the policy's `http` container, the endpoint's state and counters,
  the policy's counters; pyang clean; the verifier (BASIC needs
  username and password, BEARER needs token, the client pair both or
  neither and parsed, at most one accounting selection per policy
  across radius and http, `https` by the URL's pattern).
- `internal/cp/aaa/http`: the provider (Authenticate and the
  Accounting half), the documents, the reader, the transport with
  the bind control shared with the radius package, the state
  provider; `internal/cp/aaa` gains the accounting dispatcher the
  pipeline is wired with. Unit tests against httptest's TLS server:
  the request document field by field for an IPoE and a PAP and a
  CHAP admission; an accept read onto every AuthResult field; a
  reject; a 401, a 403, a 500, a timeout and a connection refused
  each refused by name with its counter; the dead marking and the
  probe after it; a 3xx not followed; a wrong Content-Type, a wrong
  version, an unknown pool, an unparsable address each refused; an
  unknown field counted; the BOM stripped; the 64 KiB bound; the
  accounting documents for start, interim and stop with the delay
  growing across a retry; the acknowledgement reported to the core;
  Drop; the bind control refused by name on an absent device; the
  dispatcher routing by policy; Acct-Authentic Remote on a RADIUS
  Stop for an HTTP-authenticated session.
- tests/25-http-aaa on tests/11's topology with the scripted server
  in FreeRADIUS's place: DEV-1 admitted dual stack with the reply's
  pool, session timeout and IPv6 fields, the request document seen
  by the server with the IPoE arm (no credentials, the evidence, the
  tags, the circuit, the NAS identity); DEV-2 rejected by the server
  and refused by name with the counters; the endpoint's counters and
  no dead-since; a wrong token by a gNMI Set refused as unauthorized
  with no dead marking, restored, admitted again; the server stopped:
  the admission refused by name, `dead-since` set, the policy's
  refused counted, the server back and the probe admitting the next
  attempt; the Start, an Interim with nonzero counters within one
  interval and the Stop with cause User-Request and the final
  counters received by the server as records, the Stop's counters at
  least the last interim's; a CP restart with a Stop pending (the
  server stopped before the RELEASE, the CP restarted, the server
  back): the record delivered after the restart with a delay; the
  session surviving a CP restart with its accounting continuing.
  Green on rebuilt images; every suite 01 to 24 green.
- The ADR, the design doc section mapping every HTA row to code and
  test, v0-parity-plan.md's AAA rows closed for the package.

## Decisions (Brandon, 2026-11-11)

Put to Brandon with a recommendation through the question tool in
ten questions over three rounds, every recommendation taken, and
answered before any code; each is recorded where the option is
chosen.

1. M1 placement: built now, in this session, as the issue was filed.
2. The contract: ours, versioned (version 1 in both directions),
   fixed typed fields named after the AuthResult's, unknown fields
   counted and ignored; no JSONPath, no templates.
3. The module shape: osvbng-http-aaa with the HTTP identity, the
   endpoints list under aaa/http, the policy's http container with
   authentication-endpoint and accounting-endpoint; one url as the
   base with /authenticate and /accounting beneath it.
4. https only, refused by the url's pattern at commit; no
   insecure-skip-verify leaf.
5. TLS trust and client identity as PEM leaves in the tree
   (ca-certificate, client-certificate, client-key sensitive), the
   pair parsed at commit, minimum TLS 1.2, the toolchain's suites,
   SNI from the URL's host, no server-name override.
6. timeout 5 s, no retry of the authenticate inside the stage, a
   transport failure or 5xx a dead marking for dead-time (30 s) with
   admissions refused at once, 401 and 403 and the other 4xx no dead
   marking, accounting retried forever on the ADR 0033 backoff
   whatever the failure.
7. Accounting over HTTP in this issue through the ADR 0033 lifecycle
   with a dispatcher in the aaa Service, no on event, Acct-Authentic
   Remote for an HTTP-authenticated session accounted over RADIUS.
8. The lab's TLS as committed fixtures under tests/25 (a lab CA and a
   server certificate with their keys, 20 years).
9. The request document as proposed: no subscriber_profile, no IPoE
   password placeholder.
10. ADR 0054 for the contract and the dispatcher; design/http-aaa.md
    maps the HTA rows to code and tests.
