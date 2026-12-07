# ADR 0054 - HTTP AAA: a fixed versioned JSON contract of ours over https, the same AuthResult and the same accounting lifecycle, the aaa service dispatching accounting by policy

- Status: Accepted (2026-11-11, Brandon: grilled in ten questions,
  every recommendation taken)
- Date: 2026-11-11
- Deciders: Brandon
- Issue: vbng #378

## Context

An operator whose subscriber truth lives behind an API, not a RADIUS
server, has no provider in osvbng (research/http-aaa.md, Question). v0
shipped `subscriber.auth.http` for the v1.0.0 demo (osvbng #58:
remove RADIUS as the middleman in front of an OSS/BSS API) and the
parity plan carries it as work package 3's last M1 item. What the
provider sends and reads is the thing an operator integrates against
for the life of the product, so it is a stack decision, not a
session's choice (rule 8a).

v0's shape was an arbitrary document read by a JSONPath subset of its
own: an allowed condition of one path equal to one string, attribute
mappings from a path to an internal name, and twelve attributes each
guessed at three to five field names (`ip`, `ip_address`,
`framed_ip_address`, `subscriber.ipv4.address`, ...), every value a
string re-parsed downstream; accounting was three fire-and-forget
POSTs to per-event URLs with the errors dropped; `http://` with basic
or bearer credentials and `insecure_skip_verify` were leaves; the
proxy came from the process environment. research/http-aaa.md audits
ten defects.

The pipeline has one Authenticate stage provider (the aaa Service,
dispatching by the policy's identity) and one Accounting provider
(`Pipeline.SetAccounting`, the RADIUS provider today; ADR 0033 point
3). The accounting lifecycle is the core's and provider-independent:
the record's transitions, the Start at Commit, the interim
generation, the Stop after the final report, the fold across a
switchover, the retry forever; a provider only sends and reports
acknowledgements.

## Decision

**The HTTP provider speaks a fixed, versioned JSON document of ours
over https only: one POST to `<url>/authenticate` per admission, read
onto the same AuthResult the RADIUS reader fills, and one POST to
`<url>/accounting` per lifecycle event through the ADR 0033
lifecycle, acknowledged by a 2xx. Nothing is mapped, templated or
guessed; a reply the CP cannot honour refuses the admission by name.
The aaa Service becomes the pipeline's one Accounting provider and
dispatches to the RADIUS or HTTP sender by the policy's selection.**

1. **The contract is ours** (research/http-aaa.md Decisions 2, 9;
   HTA-1 to HTA-7, HTA-14 to HTA-18, HTA-27, HTA-28). Both documents
   carry `version` 1; a reply with another version is refused by
   name. The request names the admission as the pipeline knows it
   (`nas_identifier`, `policy`, `username`, `access_protocol`,
   `circuit`, `client_mac`, the tags, the evidence, the PPP
   credential as PAP's password or CHAP's id, challenge and response,
   `acct_session_id`); nothing node-local (rule 5), no IPoE password
   placeholder, no subscriber profile. The reply carries `accept`,
   `reason` and the AuthResult's fields by name in snake_case, typed;
   a pool or profile the configuration lacks, an address that does
   not parse, a wrong Content-Type or a body past 64 KiB refuses the
   admission; an unknown field is counted and skipped so a server may
   run ahead of the CP. The accounting document carries `event`
   (start, interim, stop), the session's identity and addresses as
   bound, the fold's counters, `established_at`, `event_at`, `delay`
   and `sent_at`, and `terminate_cause` on a stop; a record is
   idempotent by (`acct_session_id`, `event`, `event_at`), which is
   what lets the client retry a POST under rfc9110 9.2.2. No
   Accounting-On equivalent: sessions survive a CP restart and the
   server learns every life from its start and stop. The JSON
   grammar is rfc8259's (UTF-8, no BOM sent, one stripped, unique
   names required, integers only); the document is specified in
   design/http-aaa.md and is the thing an operator writes a server
   to. A field a server needs later is version 2.
2. **https only, trust in the tree** (Decisions 4, 5; HTA-9 to
   HTA-13, HTA-19 to HTA-22, HTA-30). The url's pattern admits
   `https` alone; no leaf disables verification (rfc6750 5.3 MUST);
   `ca-certificate`, `client-certificate` and `client-key` are PEM
   leaves (the key `osvbng:sensitive`, the pair both or neither and
   parsed at commit), unset trust meaning the image's roots; the
   minimum version is TLS 1.2 with the toolchain's suites and SNI
   from the host; `authentication` NONE, BASIC or BEARER with
   `username`, `password` and `token` (the last two sensitive) sent
   preemptively on every request; no proxy from the environment; no
   redirect followed.
3. **One send, a dead time, retry forever on accounting**
   (Decisions 6; HTA-1, HTA-2, HTA-5, HTA-6, HTA-26). The
   authenticate POST goes once with `timeout` (5 s) over the whole
   exchange and is never retried by the provider: the subscriber's
   protocol retries. A transport failure or a 5xx marks the endpoint
   dead for `dead-time` (30 s, longer by a 503's delay-seconds
   Retry-After), during which every admission under a policy naming
   it is refused at once and counted; the first admission after it
   is the probe. 401 and 403 refuse by name with no dead marking (a
   fixed credential takes effect at the next admission); any other
   4xx on authenticate is a failure with no dead marking. An
   accounting record retries on the ADR 0033 backoff forever whatever
   the failure, 4xx included; the operator's accounting clear is the
   way out, as for RADIUS.
4. **The aaa Service dispatches accounting** (Decisions 7). The
   pipeline keeps one `Accounting`; the Service implements it over
   the providers registered with it: `Plan` asks the providers in
   registration order and takes the first enabled plan (the verifier
   guarantees a policy names at most one accounting selection across
   the radius and http modules); `Start`, `Interim`, `Stop` go to the
   provider that accounts the record's policy; `Groups` is the union
   and `On` goes to the provider that listed the group (the HTTP
   provider lists none); `Drop` goes to every provider. Each provider
   is built over the pipeline as its Acknowledger as today. The
   journal's `AcctAuthentic` gains REMOTE (rfc2866 5.6 value 3): the
   RADIUS Plan sets it when the policy's provider is HTTP and the
   HTTP document carries `authentic` as local, radius or remote.
5. **The module** (Decisions 3). `osvbng-http-aaa` with the `HTTP`
   identity under AUTHENTICATION_PROVIDER, the endpoints list under
   `aaa/http/endpoints` (`url`, `nas-identifier` mandatory, the
   authentication and tls containers, `timeout`, `dead-time`,
   `source-address`, `bind-interface` as research/radius-vrf.md
   Decisions 1 to 4 bind the RADIUS socket, HTA-29), the policy's
   `http` container with `authentication-endpoint` and
   `accounting-endpoint` (research/radius.md Decisions 7: LOCAL or
   RADIUS authentication with HTTP accounting and the reverse are
   both expressible), the endpoint's state (`dead-since` and the
   counters of ADR 0044 point 7) and the policy's `refused`. Every
   change is hitless: a changed endpoint is a new transport at the
   next request.

## Consequences

- An operator writes one small HTTP server to design/http-aaa.md's
  document and needs no RADIUS; an existing API is fronted by that
  server, not read in place. The contract's version is the product's
  to move.
- The aaa package gains the dispatcher and the http package; main
  wires one more identity and `SetAccounting(authn)`. The RADIUS
  provider is unchanged but for Acct-Authentic Remote.
- A reply the CP cannot honour refuses the admission rather than
  admitting with defaults, so a server written off the document
  shows up as refusals by name, counted, not as silently plain
  accepts.
- The lab gains tests/25-http-aaa with a scripted server and
  committed fixture certificates (Decisions 8).
- A cluster-local plain-http API needs its ingress or mesh in front;
  the product offers no plaintext path.

## Alternatives considered

- **v0's JSONPath mappings on rfc9535**: reads an existing API as it
  is; rejected, a 3179-line query language with its own security
  section to read twenty fields, and the guess list made silent plain
  accepts of mismatches.
- **A fixed document plus optional mappings**: two reader paths to
  test and document; rejected under rule 1.
- **http allowed with authentication NONE**: the PAP password still
  crosses in clear; rejected.
- **File paths for the certificates**: a mount the chart does not
  render, a replica needing the same files; rejected.
- **Minimum TLS 1.3**: a product stance rfc8446 D.1 does not ask
  for; rejected until a deployment needs it.
- **One immediate retry of the authenticate on a transport failure**:
  doubles load under the storm that caused it; rejected.
- **Dropping an accounting record on a 4xx**: loses the record, v0's
  defect by another route; rejected.
- **Authentication only, accounting later**: the server #58 describes
  wants the records most; rejected.
- **An on event**: no consumer; rejected.
- **A second Accounting on the pipeline core**: the routing would be
  the same dispatcher in the core; rejected, it belongs with the
  identities.
- **A server-name override and a health URL**: nothing asks for
  them; rejected under rule 1.

## Amendment (2026-11-11, as built, vbng #381)

Point 5 named the credentials and the trust as `authentication` and
`tls` containers of the endpoint's config. A config container holds
leaves only (YM-11, `internal/cp/config/conventions.go`), so they are
leaves beside the rest: `authentication-method`, `username`,
`password`, `token`, `ca-certificate`, `client-certificate` and
`client-key`. Nothing else of the point changed. The package is
`internal/cp/aaa/httpaaa` (the name `http` would shadow net/http in
every importer).
