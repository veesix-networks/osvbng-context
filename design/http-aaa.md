# HTTP AAA: the provider, its documents and the accounting dispatcher (issue #378; ADR 0054)

Living design for the aaa component's HTTP provider
(research/http-aaa.md, HTA-1 to HTA-30; ADR 0054), the fourth
AUTHENTICATION_PROVIDER identity beside LOCAL, ACCEPT_ALL and RADIUS
and the second accounting sender. This document is what an operator
writes a server to: the two resources, the three documents, what each
status means. Written 2026-11-11 with the note; the ledger mapping is
filled as the implementation lands.

## The pieces

- `osvbng-http-aaa`, the module (`internal/cp/aaa/httpaaa/yang`): the
  `HTTP` identity, the endpoints list under `aaa/http/endpoints`, the
  policy's `http` container, the endpoint's state and counters, the
  policy's counters, the module's drops list.
- `internal/cp/aaa/httpaaa`: the provider (Authenticate for the policy's
  authentication endpoint; Plan, Start, Interim, Stop, Drop, Groups,
  On and Accounts for its accounting endpoint), the documents
  (`document.go`), the reader onto the AuthResult (`reply.go`), the
  transport per endpoint (`transport.go`: the client with its dialer
  bound as the RADIUS socket is, the TLS configuration, the dead
  marking), the queue (`queue.go`, the shape of the RADIUS provider's),
  the verifiers (`module.go`), the state provider (`state.go`).
- `internal/cp/aaa`: `bind_linux.go` and `bind_other.go` move here
  from the radius package as `aaa.BindToDevice`, shared by both
  transports; the Service gains `RegisterAccounting` and implements
  `pipeline.Accounting` as the dispatcher (ADR 0054 point 4).
- `osvbng-types` gains `device-name` (moved from osvbng-radius, which now
  uses `vt:device-name`); `osvbng.journal.v1.AcctAuthentic` gains
  REMOTE.
- `pipeline.AuthRequest` gains `AccessProtocol`, the frontend's
  identity as the session context records it, so the request document
  names the protocol without inferring it from the credential arm.
- `cmd/osvbng-cp/main.go`: `httpaaa.NewProvider` registered under
  `HTTP`, both providers registered with the Service for accounting,
  `pipe.SetAccounting(authn)`, the state provider added.
- tests/25-http-aaa with tests/lib/http-aaa-server.py and
  tests/lib/http-aaa-records.sh; tests/httpaaa.robot for the
  keywords.

## The tree

```
subscriber-management
  aaa
    http                                  (osvbng-http-aaa)
      drops/drop[reason]/state            (drops-top: reply fields ignored, by reason)
      endpoints
        endpoint[name]
          config
            name, description
            url                           https-url, mandatory: the base; /authenticate and /accounting beneath
            nas-identifier                1..253, mandatory: carried as nas_identifier in every document
            timeout                       seconds, 1.., default 5: the whole exchange
            dead-time                     seconds, default 30
            source-address                vt:ipv4-address: the dialer's local address
            bind-interface                vt:device-name: SO_BINDTODEVICE before the dial
            authentication-method         NONE | BASIC | BEARER, default NONE
            username                      no colon, no control characters (rfc7617 2)
            password                      osvbng:sensitive
            token                         b64token (rfc6750 2.1), osvbng:sensitive
            ca-certificate                PEM, one or more; unset: the image's roots
            client-certificate            PEM
            client-key                    PEM, osvbng:sensitive; with client-certificate, both or neither
          state
            (the config leaves)
            dead-since                    vt:timestamp; absent when live
            counters
              authenticate-requests, accepts, rejects, unauthorized, failures, timeouts, transport-errors,
              accounting-requests, accounting-acks, accounting-failures
    policies/policy[name]
      http                                (osvbng-http-aaa augment)
        config
          authentication-endpoint         leafref; required when the provider is HTTP, refused otherwise
          accounting-endpoint             leafref; refused with ACCEPT_ALL and beside radius/accounting-group
        state
          (the config leaves)
          counters/refused
```

Verifiers: `http-policy` (the provider rule, the ACCEPT_ALL rule, at
most one accounting selection across radius and http) and
`http-endpoint` (BASIC needs username and password, BEARER needs
token, NONE carries none; the client pair both or neither and parsed
by `tls.X509KeyPair` at commit; `ca-certificate` parses as at least
one certificate). The credentials and the trust are leaves of the
config container beside the rest, not containers of their own (YM-11:
a config container holds leaves only). The URL's pattern is `https://`
followed by a host, a port and a path; a query, a fragment or a
trailing slash is refused by the pattern (the resources are appended).
Every change is hitless (`classify`): a changed endpoint is a new
transport at the next request, a policy's selections are captured at
admission.

## The documents

Every request is a POST with `Content-Type: application/json` and
`Accept: application/json`, UTF-8, no BOM, the Authorization header
preemptively when the method is not NONE. The client follows no
redirect, sends through no proxy, reads at most 64 KiB of a reply and
requires `application/json` on it.

### POST `<url>/authenticate`

Request:

```
{
  "version": 1,
  "nas_identifier": "osvbng-lab",
  "policy": "http",
  "username": "DEV-1",
  "access_protocol": "IPOE",              IPOE or PPPOE (the frontend's identity)
  "circuit": "ac-1",                      the operator's circuit id
  "client_mac": "02:00:00:00:07:01",
  "outer_vlan": 100,                      0 when the circuit has no outer tag
  "inner_vlan": 7,                        0 when none
  "evidence": {                           absent members omitted; the object omitted when empty
    "circuit_id": "eth 0/1/1:100.7",
    "remote_id": "DEV-1",
    "hostname": "cpe",
    "peer_id": "alice"
  },
  "credentials": {                        PPP only; absent for DHCP
    "protocol": "PAP", "password": "secret"
  },                                      or {"protocol": "CHAP", "id": 1, "challenge": "<base64>", "response": "<base64>"}
  "acct_session_id": "sess-ac-1-0123456789abcdef"
}
```

Reply, status 200:

```
{
  "version": 1,                           required; another value refuses the admission
  "accept": true,                         required; false is a reject
  "reason": "text",                       optional, logged at debug
  "service_profile": "gold",              a configured service profile, else refused
  "ipv4_address": "10.1.2.50",            the static address; absent: the pool decides
  "ipv4_netmask": "255.255.255.0",        ignored without ipv4_address (counted)
  "ipv4_pool": "homes",                   a configured ipv4-pool, else refused
  "dns_servers": ["9.9.9.9", "149.112.112.112"],
  "session_timeout": 86400,               seconds; 0 or absent: the profile's
  "idle_timeout": 300,
  "acct_interim_interval": 600,           floored at 60 (counted); behind the profile's leaf
  "class": ["<base64>"],                  echoed in every accounting document and Accounting-Request
  "accounting_username": "alice@isp",     the username in accounting; absent: the policy's
  "framed_routes": ["192.0.2.0/24"],      next hop the session
  "ipv6_address": "2001:db8:2::100",
  "ipv6_pool": "homes6",
  "delegated_prefix": "2001:db8:100:aa00::/56",
  "pd_pool": "pd",
  "ipv6_dns_servers": ["2001:db8::53"],
  "slaac_prefix": "2001:db8:3::/64",
  "slaac_pool": "slaac",
  "interface_id": "0011223344556677"      16 hex digits
}
```

An unknown field is counted in the module's drops list by name and
skipped. A field that does not parse (an address, a prefix, a base64
string, a hex id, a number out of range) refuses the admission by
name. An empty object with `"accept": true` is a plain accept.

Status: 200 is the reply above; 401 and 403 refuse the admission as
`unauthorized` with no dead marking; any other 4xx refuses it as a
`failure` with no dead marking; a 5xx, a timeout or a transport error
refuses it and marks the endpoint dead for `dead-time`, a 503's
delay-seconds Retry-After extending that; a 3xx is a failure (not
followed); any other 2xx is a failure (the contract says 200).

### POST `<url>/accounting`

```
{
  "version": 1,
  "event": "start",                       start, interim, stop
  "nas_identifier": "osvbng-lab",
  "acct_session_id": "sess-ac-1-0123456789abcdef",
  "policy": "http",
  "username": "DEV-1",                    the accounting username
  "access_protocol": "IPOE",
  "circuit": "ac-1",
  "client_mac": "02:00:00:00:07:01",
  "outer_vlan": 100, "inner_vlan": 7,
  "evidence": {...},                      as above
  "class": ["<base64>"],                  as received
  "authentic": "remote",                  local, radius, remote (rfc2866 5.6)
  "ipv4_address": "10.1.2.50",            the addresses bound, following the binding (#347)
  "ipv6_address": "2001:db8:2::100",
  "delegated_prefix": "2001:db8:100:aa00::/56",
  "slaac_prefix": "2001:db8:3::/64",
  "established_at": "2026-11-11T10:00:00Z",
  "event_at": "2026-11-11T10:10:00Z",     the event's instant: identifies the record with acct_session_id and event
  "sent_at": "2026-11-11T10:10:03Z",      this send
  "delay": 3,                             seconds since event_at, per send (Acct-Delay-Time)
  "input_octets": 123456, "output_octets": 654321,     interim and stop; 64-bit; both families summed
  "input_packets": 1000, "output_packets": 2000,
  "session_time": 600,                    seconds from established_at to event_at
  "terminate_cause": "USER_REQUEST"       stop only; the journal's TerminateCause name
}
```

Any 2xx acknowledges the record; the body is ignored. Anything else,
a timeout or a transport error reschedules it on the backoff (the
endpoint's `timeout` doubling to 60 s between passes, forever, a
warning per pass at the cap); a 5xx or a transport error marks the
endpoint dead for authentication too. A repeat carries the same
`acct_session_id`, `event` and `event_at` with a larger `delay` and a
new `sent_at`: the server treats it as the same record (rfc9110
9.2.2's idempotence by design). A new interim generation is a new
`event_at`. There is no `on` event.

## The provider

- The view per generation, as the RADIUS provider's: the endpoints
  (their transport kept across generations under the endpoint's
  name, rebuilt when `url`, the trust leaves, `timeout`, `source-address` or
  `bind-interface` changed), the policies' http selections, the pool
  and profile names the reader checks against, the service profiles'
  interim override.
- `Authenticate(policy, username, req)`: the policy's
  authentication endpoint; dead (now before `deadUntil`) refuses at
  once, counted `refused` on the policy; else the document is built
  and sent with the endpoint's timeout; the status is sorted as the
  table above says; the body read with the 64 KiB bound, the BOM
  stripped, decoded once into raw members (unknown counted) and once
  into the typed document; `accept` false is a reject; the AuthResult
  is filled field by field with the RADIUS reader's rules (the names
  check, the netmask rule, the interim floor).
- The transport: one `http.Client` per endpoint; `Transport` with a
  `net.Dialer` whose Control is `aaa.BindToDevice(bind-interface)` and
  whose LocalAddr is `source-address`, `TLSClientConfig` with
  MinVersion TLS 1.2, RootCAs from `ca-certificate` or nil (the
  image's roots), Certificates from the pair, `Proxy` nil,
  `ForceAttemptHTTP2`, `MaxIdleConnsPerHost` 32; `CheckRedirect`
  returning `ErrUseLastResponse`; `Timeout` the leaf. A dial error
  naming the device (ENODEV) is a `transport-errors` count with the
  reason in the log, never an unbound fallback (HTA-29).
- The dead marking: `deadSince` set on the first failure, `deadUntil`
  now plus `dead-time` (or Retry-After when larger) on every failure;
  a 2xx or a 4xx clears both; `state.changed` on the endpoint's entry
  when `dead-since` moves (ADR 0044 point 3).
- The queue: `pending{kind, sc, total, endpoint, event, nextAt,
  backoff, inFlight}` keyed by kind and Acct-Session-Id, one
  generation per kind, replaced in place, delivered on its own
  goroutine by `Pass`, the acknowledgement to the core's
  `AccountingAcked`, the backoff as the RADIUS provider's. `Run` ticks
  every second or on a wake. `Drop` removes the session's records.
- `Plan(sc, acceptInterval)`: enabled when the policy names an
  accounting endpoint; the interval the service profile's override,
  else the accept's; NasPortID empty; Authentic REMOTE when the
  policy's provider is HTTP, RADIUS when RADIUS, LOCAL otherwise.
  `Groups` returns nil and `On` is never called. `Accounts(policy)`
  is the dispatcher's question.
- Logging: debug lines with the endpoint, the username, the status,
  the reason; never a body, never a credential.

## The dispatcher (ADR 0054 point 4)

`aaa.Service` implements `pipeline.Accounting` over the providers
registered with `RegisterAccounting` in order:

| Call | Routing |
| --- | --- |
| `Plan` | the first provider whose plan is enabled |
| `Start`, `Interim`, `Stop` | the provider whose `Accounts(sc.AaaPolicy)` is true; none: nothing (the record's state never leaves NONE because Plan found none) |
| `On(group)` | every provider whose `Groups()` lists the group |
| `Groups` | the union, sorted |
| `Drop` | every provider |

The RADIUS provider gains `Accounts` (its accounting group set) and
Plan's Authentic REMOTE when the policy's provider is HTTP.

## The state

The endpoint's `state` under the entry the re-export created:
`dead-since` when dead and the closed counter set; the policy's
`http/state/counters/refused` for every policy whose provider is
HTTP; the module's drops list under `aaa/http`. The subscribers
tree's `accounting` block is the radius module's and shows the HTTP
lifecycle unchanged (the record is the core's).

## The lab

tests/25-http-aaa on tests/11's topology: the `freeradius` node
replaced by `aaa` (python:3.12-alpine, `tests/lib/http-aaa-server.py`
at 172.31.100.20:8443, TLS from the committed fixtures under
`config/aaa/tls` (a lab CA and a server certificate for 172.31.100.20,
20 years), a bearer token, the replies per username from
`config/aaa/replies.json`, every document logged as one JSON line,
accounting records appended to `/data/accounting.jsonl`). The CP's
config: the endpoint with the fixture CA inline, BEARER, two
policies (`http` with both selections on ac-1, `http-noacct` with
authentication only on ac-2 whose username the server rejects).
Cases: DEV-1 admitted dual stack with the reply's pool, session
timeout and IPv6 fields; the request document as the server logged
it (the IPoE arm: no credentials, the evidence, the tags, the
circuit, the NAS identity); DEV-2 rejected and refused by name with
the counters; the endpoint's counters and no dead-since; a wrong
token by a gNMI Set refused as unauthorized with no dead marking,
restored and admitted; the server stopped: refused by name,
dead-since set, the policy's refused counted, the server back and
the next attempt admitted; the Start, an Interim with nonzero
counters within one interval, the Stop with USER_REQUEST and counters
at least the last interim's; a CP restart with a Stop pending (the
server stopped before the RELEASE, the CP restarted, the server
started): the stop delivered after the restart with a delay; a
session surviving a CP restart with its accounting continuing.

## Resilience contract (rule 10) and no-lock-in answers (rule 9)

As research/http-aaa.md states them: nothing is projected to a UP;
the decision and the record ride the journal; a switchover sends no
request (the fold is the core's, tests/13 proves it for every
provider); a CP restart resumes the pending records; the credential
arm is the pipeline's and protocol-generic; nothing node-local is
sent; the contract is a stack decision, the leaves are the policy.

## Ledger mapping (HTA-1 to HTA-30)

As built (vbng #381); the note's rows carry the same evidence.

| Id | Where | Test |
| --- | --- | --- |
| HTA-1 | `provider.go` Authenticate (one send), `provider.go` deliver | `TestAuthenticateIsSentOnce`, `TestAccountingRetriesCarryTheSameKeyAndAGrowingDelay` |
| HTA-2 | `provider.go` deliver (one send per pass) | `TestAccountingRetriesCarryTheSameKeyAndAGrowingDelay` |
| HTA-3 | `transport.go` post (the headers), `provider.go` Authenticate (the Content-Type check) | `TestRequestHeadersAndBody`, `TestAnOversizedReplyIsRefused` |
| HTA-4 | `transport.go` open (CheckRedirect) | `TestARedirectIsNotFollowed`, `TestStatusesRefuseByNameWithTheirCounters` |
| HTA-5 | `provider.go` Authenticate | `TestStatusesRefuseByNameWithTheirCounters`; tests/25-http-aaa "A Wrong Token Is Refused As Unauthorized With No Dead Marking" |
| HTA-6 | `transport.go` markDead with Retry-After | `TestStatusesRefuseByNameWithTheirCounters`, `TestADeadEndpointRefusesAtOnceAndTheNextAttemptAfterDeadTimeProbes`; tests/25-http-aaa "The Server Stopped Refuses By Name And Marks The Endpoint Dead", "The Server Back Returns The Endpoint To Service By The Next Attempt" |
| HTA-7 | `provider.go` Authenticate (200), sendRecord (any 2xx) | `TestStatusesRefuseByNameWithTheirCounters`, `TestAccountingIsAcknowledgedByAny2xx`; tests/25-http-aaa "DEV-1 Is Accepted By The Endpoint And Takes The Reply's Pool", "DEV-2 Is Rejected By The Server And Refused By Name" |
| HTA-8 | `transport.go` post | `TestRequestHeadersAndBody`, `TestBasicAndNoneCredentials` |
| HTA-9 | `osvbng-http-aaa.yang` username and password patterns, `module.go` verifyEndpoints | `TestEndpointCredentialsAreVerified` |
| HTA-10 | `osvbng-http-aaa.yang` https-url | `TestOnlyHttpsIsAdmitted` |
| HTA-11 | `transport.go` post, the token's pattern | `TestRequestHeadersAndBody`, `TestEndpointCredentialsAreVerified`; tests/25-http-aaa "The Request Document Carries The IPoE Arm" |
| HTA-12 | `osvbng-http-aaa.yang` https-url, `transport.go` open (no InsecureSkipVerify) | `TestOnlyHttpsIsAdmitted`, `TestAnUntrustedServerIsRefused` |
| HTA-13 | `osvbng:sensitive` on token, password and client-key | tests/25-http-aaa "The Endpoint's Counters Count The Admissions" (the token is on no CP log line); internal/cp/netconf `TestSensitiveLeavesReadAsStoredAndRoundTrip` |
| HTA-14 | `transport.go` post (UTF-8, no BOM), `reply.go` readReply (the BOM stripped) | `TestRequestHeadersAndBody`, `TestABomIsStripped` |
| HTA-15 | encoding/json | `TestRequestHeadersAndBody`, `TestAReplyOffContractIsRefusedByName` |
| HTA-16 | `reply.go` readReply (the last of duplicate names, unknown fields counted) | `TestAReplyOffContractIsRefusedByName`; tests/25-http-aaa "The Reply's IPv6 Fields Become The Session's Address, Prefix And DNS" |
| HTA-17 | `document.go`, `reply.go` (integer fields, 64-bit counters) | `TestAnAcceptFillsEveryAuthResultField`, `TestAccountingDocumentsCarryTheLifecycle` |
| HTA-18 | `transport.go` post (the bound), `provider.go` Authenticate | `TestAnOversizedReplyIsRefused`, `TestAReplyThatStallsOrDropsMidBodyIsRefused` |
| HTA-19 | crypto/tls, `transport.go` open (the server name from the URL) | `TestAuthenticateOverTlsWithTheConfiguredCa`; tests/25-http-aaa "DEV-1 Is Accepted By The Endpoint And Takes The Reply's Pool" |
| HTA-20 | `transport.go` open (MinVersion TLS 1.2, the toolchain's suites) | `TestAuthenticateOverTlsWithTheConfiguredCa` |
| HTA-21 | crypto/tls, `transport.go` open (RootCAs), `module.go` trust | `TestAnUntrustedServerIsRefused`, `TestEndpointCredentialsAreVerified` |
| HTA-22 | `transport.go` open (Certificates), `module.go` clientPair | `TestAClientCertificateIsPresented`, `TestEndpointCredentialsAreVerified` |
| HTA-23 | `provider.go` Stop and sendRecord, the core's routine | tests/25-http-aaa "The Client's Release Sends A Stop With Cause User-Request And The Final Counters" |
| HTA-24 | the core's final report | tests/25-http-aaa "The Client's Release Sends A Stop With Cause User-Request And The Final Counters" |
| HTA-25 | `provider.go` Interim | `TestAccountingIsAcknowledgedByAny2xx`; tests/25-http-aaa "An Interim Carries Nonzero Counters Within One Interval" |
| HTA-26 | `provider.go` deliver and sendRecord, `aaa/accounting.go` (the dispatcher) | `TestAccountingRetriesCarryTheSameKeyAndAGrowingDelay`, `TestAnAccountingTransportErrorRetries`, `TestARecordWhoseEndpointIsGoneRetries`, `TestStopDropsAPendingStartAndDropClearsTheQueue`, `TestTheServiceDispatchesAccountingByPolicy`; tests/25-http-aaa "A Stop Pending Across A CP Restart Is Delivered After It" |
| HTA-27 | `document.go` | `TestRequestHeadersAndBody`; tests/25-http-aaa "The Request Document Carries The IPoE Arm" |
| HTA-28 | `reply.go` readReply (the names check, the parse errors) | `TestAReplyNamingAnUnknownPoolOrProfileIsRefused`, `TestAReplyOffContractIsRefusedByName`; tests/25-http-aaa "DEV-2 Is Rejected By The Server And Refused By Name" |
| HTA-29 | `aaa/bind_linux.go` BindToDevice, `transport.go` open (the dialer) | `TestBindInterfaceAbsentIsRefusedByNameOnTheDial`, `TestAChangedEndpointIsANewTransport` |
| HTA-30 | `osvbng:sensitive` on password, token and client-key, ADR 0050 point 2 unchanged | internal/cp/gnmi `TestSensitiveLeavesReadAsStored`, `TestEndpointCountersAndDeadSince` |
