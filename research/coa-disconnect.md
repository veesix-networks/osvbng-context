# Research note: CoA and Disconnect (rfc5176 dynamic authorization on the CP)

Written before implementation, per ADR 0024.

- Issue: vbng #259
- Phase 1 step or work package: step 9 of design/phase1-ipoe-plan.md ("CoA and Disconnect on rfc5176 as a re-run of the Services stage", suite 23 with real reprogramming); v0-parity-plan.md work package 3 (AAA, CoA/DM) and the CoA half of work package 8
- Feeds ADRs: ADR 0045 (the dynamic authorization server and the CoA-mutable set)

## Question

A RADIUS server cannot change or end a live session today. Nothing on
the CP listens on UDP 3799, research/radius.md deferred RAD-75 to
RAD-77 to this issue, and the only ways to end a session from outside
are the operator's clear (ADR 0044 point 8) and the protocols
themselves. An ISP's policy server raises a speed tier, lifts a
walled garden, grants more time or kicks a subscriber off by
Change-of-Authorization and Disconnect-Message (rfc5176); without them
every policy change waits for the subscriber to reconnect, which is
what TR-459 4.5.33 exists to avoid. The note settles the dynamic
authorization server (DAS): where it lives, the client table and its
secrets, the authenticators, the duplicate cache, the replay window
and the reply; how a request finds its sessions (the identification
attributes, the AND match, the multi-session and atomicity rules); the
CoA-mutable set and what every other attribute draws; a Disconnect as
the one terminate routine with Admin Reset; how the change reaches
the UPs as an entity update projected to every member of the group;
and the rule 9 and rule 10 answers. v0 had a listener that verified
no Request Authenticator, ACKed a Disconnect before ending anything,
merged CoA attributes into a map nobody read and resolved one session
per protocol frontend; the rewrite reproduces none of it.

## Sources read

- rfc5176 (in the corpus since #43, research/specs/rfc/rfc5176.txt),
  read in full for this note: 1.1 (the security and ambiguity
  caveats), 1.3 (DAC, DAS, "silently discard" with its SHOULD log and
  count), 2.1 (Disconnect, the ACK and NAK conditions, Acct-Terminate-
  Cause 6), 2.2 (CoA, the Service-Type MUST), 2.3 (port 3799, the
  ports reversed, Code, Identifier and duplicate detection, Length,
  the Request and Response Authenticators, the secret by source
  address, all attributes mandatory, atomicity, 508), 3 (the NAS and
  session identification attributes, the match rule, the SHOULDs on
  User-Name and Acct-Session-Id, Disconnect contains identification
  only), 3.1 (Proxy-State), 3.2 (Authorize Only), 3.3 (State), 3.4
  (Message-Authenticator for requests and replies), 3.5 (Error-Cause
  and its value classes), 3.6 (the attribute tables and Notes 1 to
  7), 4 (Diameter considerations, read for the Acct-Session-Id SHOULD
  and the 508 path), 5 (IANA: the 407 and 508 values), 6.1 (untrusted
  sources, the RPF check, per-DAC secrets, authorizing sources for
  classes of sessions), 6.2 (IPsec), 6.3 (Event-Timestamp, the window,
  duplicate detection over the same window, the 300 s default), 7
  (the example traces).
- rfc5080 (fetched for this note into research/specs/rfc/rfc5080.txt):
  2.2.1 (retransmission, which applies to "Disconnect-Request, and
  CoA-Request" senders; MRD between 5 and 30 s), 2.2.2 (duplicate
  detection: cache the responses, resend without reprocessing,
  discard a duplicate still in progress, purge on a different Request
  Authenticator, an invalid Message-Authenticator never touches the
  cache, the 5 to 30 s purge), 2.3.2 (Acct-Session-Id is Text), 2.4
  (several Filter-Id are undefined), 2.8 (idle is local policy), 2.10
  (responses after retransmissions).
- rfc2865 3 (a request from a client without a shared secret MUST be
  silently discarded), 5.1, 5.11, 5.25, 5.27, 5.28; rfc2866 3 (the
  Request Authenticator over 16 zero octets, which rfc5176 2.3 points
  at), 5.10 (Acct-Terminate-Cause); rfc2869 2.1 and 5.16 (the local
  interim override and the 60 s floor), 5.3 (Event-Timestamp in
  seconds since 1970 UTC); rfc4679 3.3.1 (the DSL Forum VSAs);
  rfc6911 3.1 (Framed-IPv6-Address, which names no CoA usage).
- TR-459 Issue 2 (research/specs/tr-459.md): 1.2 (Issue 2's scope adds
  the CoA call flows), 4.1's list of the three session state change
  cases (an update "upon receiving a RADIUS Change of Authorization
  (CoA)", a deletion on "a disconnect-message initiated from the AAA
  server"), 4.4.10.1 ("when the DBNG-CP programs or updates the backup
  session state on a DBNG-UP"), 4.5.33 (subscriber session
  modification, figure 59, its three steps and the strict-order
  paragraphs), 4.5.45 (DBNG-CP initiated termination, figure 73),
  4.5.46 (the final statistics on deletion).
- Ours: research/radius.md (RAD-10, RAD-48, RAD-50, RAD-75 to RAD-77,
  the Acct-Terminate-Cause table, Decisions 3 and 8);
  design/pppoe-and-radius.md (the RADIUS reader, the step 4
  deferrals); design/cp-admission-pipeline.md (stages 5, 7 and 8, the
  frontend leakage test); ADR 0031 (points 1, 2, 5 and 7: the record
  kinds, durable before visible, one writer per key, one routine);
  ADR 0033 (points 1 to 5 and 10: the codec boundary, the context's
  accounting fields, the Stop as a step of the routine, the cause);
  ADR 0021, ADR 0028 and ADR 0029 (projection to every member,
  placement); ADR 0044 point 8 (the operator's clear, the Admin Reset
  path this reuses). The code at osvbng 471c095:
  internal/cp/pipeline/pipeline.go (Commit 1305-1417, install
  1419-1434, terminate 1585-1634, the view 932-1032 and the
  serviceProfile 877-882), pipeline/mss.go:70-72 (the services the
  entity carries today: the stats push and the MSS clamp),
  pipeline/actions.go:46-63 (Clear), aaa/radius/accept.go (the
  Access-Accept reader, Veesix-Service-Profile ahead of Filter-Id,
  the 60 s interim floor), aaa/radius/packet.go:43, 92-102 (our
  Message-Authenticator), api/proto/osvbng/journal/v1/journal.proto
  SessionContext (fields 1 to 48), api/proto/osvbng/up/v1/session.proto
  ServiceBundle (24-51), internal/cp/server.go:547-600 (Apply as one
  journal record per batch).
- osvbng v0 at bbcf9e00: plugins/auth/radius/coa.go (1-657),
  coa_stats.go (1-61), internal/subscriber/mutation.go (1-312),
  internal/ipoe/mutation.go (62-179), internal/pppoe/component.go
  (397-440, 1718-1800), tests/23-radius-coa/23-radius-coa.robot.
- Oracles: FreeRADIUS radclient at release_3_2_10-18-g822580ecfc
  (~/osvbng-dev/freeradius-server, the lab image is 3.2.7 and the
  lines read are unchanged in substance): src/main/radclient.c 50-51
  (3 retries, 5 s timeout), 130-131 and 328-329 (coa and disconnect
  to 3799), 899-905 and 1068-1096 (Message-Authenticator added only to
  Access-Request and Status-Server unless the input names it),
  1162-1240 (the reply's Message-Authenticator and the Blast-RADIUS
  warning); src/lib/radius.c 2134-2195 (rad_sign: the vector zeroed for
  CoA and Disconnect requests, the request's vector for the replies);
  src/include/radius.h 72-74. accel-ppp-ng
  accel-pppd/radius/dm_coa.c (34-56, 73-145, 147-330) and radius.c
  (578-587, 877-937) as the second implementation compared, study
  only (GPL).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| DA-1 | Disconnect-Request and CoA-Request arrive on UDP 3799; a reply goes back with the ports reversed; exactly one RADIUS packet per datagram (carries RAD-75's transport half) | rfc5176 2.1, 2.3 | done | `das.go` the socket on listen-address:port, the reply from it to the source; with no listen-address the socket on 0.0.0.0:port and the reply from the address the request was sent to (ADR 0056); `TestDasAnswersOnItsPortWithThePortsReversed`; `TestDasRepliesFromTheAddressTheRequestWasSentTo`; tests/18 "Disconnect By Acct-Session-Id Ends The Session On Both Members"; tests/29 "A CoA To The Leader Changes The IPoE Session On Both Members" |
| DA-2 | A packet with an invalid Code MUST be silently discarded (any code other than 40 and 43 at the DAS) | rfc5176 2.3 Code | done | `das.go` Code 40 or 43 only; `TestDasDiscardsAnInvalidCode` |
| DA-3 | Octets beyond Length are padding and ignored; a packet shorter than Length MUST be silently discarded; Length is 20 to 4096 | rfc5176 2.3 Length | done | `das.go` the Length checks, padding ignored; `TestDasLengthRules` |
| DA-4 | The Request Authenticator is MD5 over Code, Identifier, Length, 16 zero octets, the attributes and the secret, as for an Accounting-Request; a request whose Request Authenticator does not verify is silently discarded (our choice, options) | rfc5176 2.3 Authenticator; rfc2866 3 | done | `das.go` IsAuthenticRequest over Length octets; `TestDasVerifiesTheRequestAuthenticator`; tests/18 "A Request Under The Wrong Secret Or From A Stranger Is Silently Discarded" |
| DA-5 | The Response Authenticator is MD5 over the reply's Code, Identifier, Length, the request's Request Authenticator, the reply attributes and the secret | rfc5176 2.3 Authenticator | done | `das.go` buildReply; `TestDasReplyIsSignedFirstAndAuthentic`; every radclient case of tests/18 |
| DA-6 | The DAS MUST use the source IP address of the packet to choose the shared secret; it SHOULD configure a different secret per DAC; the secret SHOULD be as large and unguessable as a well-chosen password | rfc5176 2.3, 6.1 | done | `das.go` the client by exact source address; `TestDasChoosesTheSecretBySourceAndDiscardsUnknownSources` |
| DA-7 | Disconnect-Request and CoA-Request packets from untrusted sources MUST be silently discarded (a source with no client entry; rfc2865 3 likewise) | rfc5176 6.1; rfc2865 3 | done | `das.go` unknown-source discard; `TestDasChoosesTheSecretBySourceAndDiscardsUnknownSources`; tests/18 "A Request Under The Wrong Secret Or From A Stranger Is Silently Discarded" |
| DA-8 | The DAS MUST detect a duplicate request with the same source address, source port and Identifier within the window; a valid duplicate whose reply was sent gets the cached reply again without reprocessing; a duplicate still in progress is silently discarded; a cached entry is replaced when the Request Authenticator differs; a packet whose Message-Authenticator fails never touches the cache | rfc5176 2.3 Identifier, 6.3; rfc5080 2.2.2 | done | `das.go` the duplicate cache; `TestDasDuplicateCache`, `TestDasVerifiesTheRequestMessageAuthenticator`; tests/18 "A Retransmission Is Answered From The Cache" |
| DA-9 | The duplicate window MUST be the same as the Event-Timestamp window; 300 s is the suggested default | rfc5176 6.3 | done | `das.go` one replay-window for the cache and the timestamp; `TestDasDuplicateCache`, `TestDasEventTimestampWindow` |
| DA-10 | When Event-Timestamp is present the DAS MUST check it is within the window and silently discard the packet if not; the DAS SHOULD be configurable to discard requests without Event-Timestamp | rfc5176 6.3 | done | `das.go` the Event-Timestamp check and require-event-timestamp; `TestDasEventTimestampWindow` |
| DA-11 | A request carrying Message-Authenticator MUST have it verified (HMAC-MD5 with the Request Authenticator and the attribute both taken as 16 zero octets) and be silently discarded on mismatch; a reply's Message-Authenticator is HMAC-MD5 over the reply with the request's Request Authenticator in place, computed before the Response Authenticator | rfc5176 3.4 | done | `das.go` requestMessageAuthentic and buildReply; `TestDasVerifiesTheRequestMessageAuthenticator`, `TestDasReplyIsSignedFirstAndAuthentic` |
| DA-12 | A silently discarded packet SHOULD be loggable with its contents and SHOULD be counted | rfc5176 1.3; rfc2865 1.2 | done | `das.go` discard counters and the debug line, the state provider; `TestDasCountsEveryDiscard`; tests/18 "The Counters Are In The Tree" |
| DA-13 | Every Proxy-State of the request MUST be included in the reply, unmodified and in order; the DAS's operation MUST NOT depend on their content | rfc5176 3.1 | done | `das.go` buildReply echoes every Proxy-State in order; `TestDasEchoesProxyStateAndState` |
| DA-14 | A CoA-Request carries zero or one State; State MUST be returned unmodified in the ACK or NAK and MUST NOT be interpreted locally; State MUST NOT appear in a Disconnect-Request | rfc5176 3.3, 3.6 | done | `das.go` State echoed for a CoA-Request, 401 in a Disconnect; `TestDasEchoesProxyStateAndState`, `TestDisconnectAttributeTable` |
| DA-15 | Every attribute of a CoA-Request or Disconnect-Request MUST be treated as mandatory: an unsupported attribute or value draws a NAK, Error-Cause 401 or 407 MAY be included (carries RAD-76) | rfc5176 2.3 Attributes | done | `das.go` disconnectRequest: 401 outside the table, 404 malformed; `TestDisconnectAttributeTable`; tests/18 "An Unsupported Attribute Is NAKed 401" |
| DA-16 | The NAS and session identification attributes together MUST match at least one session else the request is NAKed; when more than one session matches every session identification attribute, the request MUST apply to all of them (carries RAD-76) | rfc5176 3 | done | `pipeline/dynauth.go` the AND match over every session; `TestDisconnectEndsEveryMatchingSession`, `TestDisconnectMatchIsAndAcrossAttributes`; tests/18 "Disconnect By User-Name And Framed-IP-Address", "An Unknown Session Is NAKed 503" |
| DA-17 | A NAS identification attribute that does not match this NAS draws a NAK with Error-Cause 403 | rfc5176 3.5 | done | `das.go` the group's NAS identity, 403; `TestDasNasIdentification`; tests/18 "A Wrong NAS-Identifier Is NAKed 403" |
| DA-18 | A CoA's changes MUST be atomic: ACK only if every matching session changed, else NAK and no session changed; a Disconnect that fails for any matching session MUST NAK and change nothing (carries RAD-76) | rfc5176 2.3 Attributes | done | `pipeline/dynauth.go` every lock before any ending; `TestDisconnectIsAtomicOnALockFailure` |
| DA-19 | A NAS that does not apply one request to several sessions MUST NAK, 508 SHOULD be included | rfc5176 2.3 | n/a | several sessions are supported (DA-16, Decisions 3); 508 is never sent |
| DA-20 | NAS and session identification attributes are used for identification only, never as authorization changes; renumbering is not done by a CoA carrying Framed-IP-Address, Framed-IPv6-Prefix or Framed-Interface-Id | rfc5176 3.6 Notes 1, 6 | done | `das.go` Framed-IP-Address and the IPv6 attributes identify only; `TestDisconnectAttributeTable`; tests/18 "Disconnect By User-Name And Framed-IP-Address" |
| DA-21 | A Vendor-Specific attribute serves identification or authorization in a CoA-Request, never both in one request | rfc5176 3.6 Note 7 | done | `das.go` the DSL Forum VSA identifies, any other vendor 401; `TestDisconnectAttributeTable` |
| DA-22 | A Disconnect-Request MUST contain only NAS and session identification attributes (plus what its table admits: Proxy-State, Message-Authenticator, Event-Timestamp, Class); anything else draws a Disconnect-NAK, 401 MAY be included | rfc5176 3, 3.6 | done | `das.go` the Disconnect table; `TestDisconnectAttributeTable`; tests/18 "An Unsupported Attribute Is NAKed 401" |
| DA-23 | Disconnect-ACK when every matched session is no longer connected and its context discarded, Disconnect-NAK when the NAS could not; the ACK MAY carry Acct-Terminate-Cause 6 Admin-Reset (carries RAD-75's Disconnect half) | rfc5176 2.1 | done | `das.go` the ACK with Acct-Terminate-Cause 6 after the routine; `TestDisconnectEndsEveryMatchingSession`, `TestDisconnectOfAnEndingSessionIsAcked`; tests/18 "Disconnect By Acct-Session-Id Ends The Session On Both Members", "Nine Sessions Remain On Both Members" |
| DA-24 | A Class in a successful Disconnect-Request SHOULD be sent unmodified in the Accounting-Stop | rfc5176 3.6 Note 4 | done | `pipeline/dynauth.go` the Class before the routine; `TestDisconnectCarriesTheClassIntoTheStop`; tests/18 "The Stop Carries Admin Reset And The Request's Class" |
| DA-25 | CoA-ACK when the NAS changed the authorizations, CoA-NAK otherwise; an authorization attribute present replaces every existing value of that attribute, one absent leaves it unchanged | rfc5176 2.2; 3.6 Note 3 | done | `pipeline/dynauth.go` Change, `das.go` the CoA table; `TestChangeReplacesWhatIsPresent`, `TestCoAAttributeTable`; tests/18 "A Service Profile Change Reaches Both Members And The Tree", "Framed-Route In A CoA Is NAKed 401" |
| DA-26 | A CoA-Request with a Service-Type of an unsupported value MUST draw a CoA-NAK, 405 SHOULD be included; Service-Type MUST NOT be in a Disconnect-Request | rfc5176 2.2, 3.2 | done | `das.go` any Service-Type in a CoA is 405; `TestCoAAttributeTable`, `TestCoAReplies`; tests/18 "A Service-Type In A CoA Is NAKed 405" |
| DA-27 | Service-Type Authorize Only: the NAS MUST NAK (never ACK), with a missing State 402, else NAK 507 with Service-Type and then an Access-Request carrying the State | rfc5176 3.2, 3.3 | deferred | Authorize Only is not supported (Decisions 7): every Service-Type draws 405 under DA-26, so no ACK is ever sent for it; re-authorization is its own issue when a customer needs it |
| DA-28 | Error-Cause classes: 2xx only in an ACK, 4xx and 5xx only in a NAK; 201 only in a Disconnect-ACK; 202 MUST NOT be sent; 502 MUST NOT be sent by a NAS; 504 only in a Disconnect-NAK; 405 never answers a Disconnect-Request (carries RAD-77's Error-Cause list) | rfc5176 3.5 | done | `das.go` the Error-Cause mapping (406 for CoA until #262); `TestErrorCauseClasses` |
| DA-29 | Attributes the table marks 0 for a request MUST NOT be present (Error-Cause in any request; Service-Type, State, NAS-Port-Type, Framed-Interface-Id in a Disconnect-Request); their presence draws a NAK 401 | rfc5176 3.6 | done | `das.go` 401 for the 3.6 table's 0 rows; `TestDisconnectAttributeTable` |
| DA-30 | A NAS implementing this specification SHOULD send Acct-Session-Id in the Access-Request so a DAC can target the session (carries RAD-77) | rfc5176 3; rfc2866 5.5 | done | `TestAccessRequestPerArm` (Acct-Session-Id on every arm, allocated at Identify, radius.md Decisions 8) |
| DA-31 | It SHOULD be possible to authorize sources of requests for classes of sessions (the RPF check's purpose on a NAS shared by providers) | rfc5176 6.1 | done | `das.go` the scope from the client's group, `pipeline/dynauth.go` the policy filter; `TestDasScopesClientsByServerGroup`, `TestDisconnectScope`; tests/18 "A Client Scoped To Another Group Sees 503" |
| DA-32 | IPsec is RECOMMENDED for the DAC to DAS path | rfc5176 6.2 | n/a | transport security is the deployment's (the listener binds a chosen address, Decisions 8); the CP terminates no IPsec, as for the RADIUS client (research/radius.md) |
| DA-33 | The policy change reaches the UP as a session modification only when the UP needs an update, and the reply reports whether the change took place | TR-459 4.5.33 steps 1 to 3; 4.1 case 2 | done | `pipeline/dynauth.go` no record and no Apply for an equal context, the reply after the batch; `TestChangeEqualIsAckedWithoutAnApply`, `TestChangeIsOneBatchAcrossSessions`; tests/18 "A CoA By User-Name Changes Every Household Session" |
| DA-34 | Successive modifications of the same information elements of one session SHOULD be applied in strict order | TR-459 4.5.33 | done | the DAS's one worker and the key locks across the change; `TestChangeSuccessiveAppliesInOrder` |
| DA-35 | A disconnect from the AAA server deletes the session state on the UP, then the CP reports the statistics for accounting | TR-459 4.1 case 3, 4.5.45 steps 2 and 3, 4.5.46 | done | the routine from the Disconnect; `TestDisconnectDeletesThenStops`; tests/18 "The Stop Carries Admin Reset And The Request's Class", "Disconnect With The Group Active On up2", "Disconnect With The Group Back On up1" |
| DA-36 | A modification of a resilient session updates the backup session state as well as the active (the CP "programs or updates the backup session state on a DBNG-UP") | TR-459 4.4.10.1; ADR 0021 | done | the batch through the store to every member; `TestChangeIsOneBatchAcrossSessions`; tests/18 "A Service Profile Change Reaches Both Members And The Tree", "A CoA With The Group Active On up2", "A CoA With The Group Back On up1" |
| DA-37 | An Acct-Interim-Interval in a CoA obeys the same rules as in the Accept: never below 60, and a locally configured value overrides it | rfc2869 2.1, 5.16 | done | `das.go` the floor, the provider's Plan over the AAA interval; `TestCoAAttributeTable`, `TestChangeInterimUnderTheProfile` |
| DA-38 | A Class received in a CoA replaces the session's Class and every later Accounting-Request carries the new value unmodified | rfc2865 5.25; rfc5176 3.6 Note 3 | done | `pipeline/dynauth.go` the Class replaced; `TestChangeClassReachesTheNextInterim`; tests/18 "The Next Interim Carries The CoA's Class" |

RAD-75, RAD-76 and RAD-77 in research/radius.md are carried over here
(RAD-75 as DA-1, DA-4, DA-23; RAD-76 as DA-15 to DA-18; RAD-77 as
DA-28, DA-30) and marked n/a there with this pointer.

## What exists, at osvbng 471c095

- The session context (journal.proto SessionContext) holds every
  identification value we ever send: `accounting_session_id` (10),
  `username` (5) and `accounting_username` (34), `mac_address` (4),
  `ipv4_address` (42), `ipv6_address` (46), `delegated_prefix` (47),
  `slaac_prefix` (48), `nas_port_id` (36, written by planAccounting,
  so a session without an accounting group holds none), the
  `auth_evidence` circuit and remote ids (17), `class` (33),
  `acct_interim_interval_seconds` (35), `service_profile` (8),
  `session_timeout_at` (12), `idle_timeout_seconds` (13).
- It does not hold the AAA layer separately from the service
  profile's: Commit resolves the provider's Session-Timeout and
  Idle-Timeout over the profile's (pipeline.go:1335-1343) and stores
  the result. A CoA that changes the service profile must know
  whether a timer came from the Accept or from the old profile, so
  the context gains the provider's values as their own fields (the
  CoA issue's first change; restore and admission write them).
- The services the entity carries are two today: the stats push
  period and the MSS clamp (mss.go:70-72), both from the service
  profile. QoS, ACL and NAT land at M2 in the same function, so a CoA
  that changes the service profile changes whatever the services
  stage resolves, then and later, with no CoA code per service.
- install (pipeline.go:1419-1434) is the one place an entity is
  applied; Store.Apply journals one record per batch
  (server.go:554-566), so a batch of several sessions' entities is
  one generation. The session context records are separate appends.
- terminate (pipeline.go:1585-1634) is the one routine; Clear
  (actions.go:46-63) already ends a session with Admin Reset and
  answers TERMINATING for one whose Stop is pending.
- The per-key lock (ADR 0031 point 5) serialises an admission, a
  renewal, a termination and an operator action on one subscriber
  key; a CoA takes the same lock.

## Options the spec leaves open, and the choice

Each was put to Brandon with a recommendation (Decisions, below).

- **Placement of the DAS (Decisions 1).** The DAS is
  `internal/cp/aaa/radius/das.go`, started with the RADIUS provider:
  the only package ADR 0033 point 1 lets import the codec. It owns
  the socket, the client table, the authenticators, the duplicate
  cache, the Event-Timestamp check, the attribute classification and
  the Error-Cause mapping. It hands the pipeline core two calls over
  protocol-generic types, `Disconnect(Match)` and `Change(Match,
  Change)`, and the core owns everything about sessions: the match
  against the records, the scope check, the per-key locks, the
  services re-run, the journal writes, the one routine. The core
  returns typed outcomes (no session, refused by capability, changed
  N, unchanged) that the DAS maps to Error-Cause. No frontend is
  touched: a PPPoE and an IPoE session take the same path (rule 9),
  and a later policy source (a gNMI action, a plugin, Diameter) calls
  the same two functions. Rejected: a component of its own (needs the
  codec outside its package, and a second owner of session lookups);
  RADIUS parsing in the core (a wire protocol in the core).
- **The client table and the scope (Decisions 2).** New config under
  the osvbng-radius module: `radius/dynamic-authorization` with
  `listen-address` (mandatory when the container exists, Decisions
  8; optional since ADR 0056), `port` (default 3799), `replay-window` (default 300 s) and
  `require-event-timestamp` (default false); and
  `clients/client[address]` with `secret-key`, `server-group` (a
  mandatory leafref) and `require-message-authenticator` (default
  false). An exact IPv4 address per client, like the servers list:
  the secret is chosen by the source address (DA-6), and a prefix
  would share one secret across sources against 6.1's SHOULD. The
  client's server group is its scope: NAS-Identifier is checked
  against that group's `nas-identifier` and NAS-IP-Address against
  the `source-address` of that group's servers (DA-17, 403), and the
  client acts only on sessions whose AAA policy names that group as
  its authentication or accounting group (DA-31). A session out of
  scope is invisible: it does not match, so a request naming only
  such sessions is a 503, never a 501 that would confirm it exists.
  This is the shared-NAS case 6.1 describes, the wholesale case where
  two ISPs' policy servers must not touch each other's subscribers.
  Rejected: v0's unscoped list with CIDR hosts (one secret for many
  sources, any client touches any session, NAS-Identifier compared
  with one global value); reusing the servers list (couples
  authentication servers and DACs, and a DAC that is not an
  authentication server could not be added).
- **Request Authenticator verification (DA-4).** rfc5176 2.3 says
  the Authenticator is "used to authenticate packets between the
  Dynamic Authorization Client and the Dynamic Authorization Server"
  and 6.1 says untrusted sources MUST be discarded, without a
  sentence saying what a mismatch does. Ours: a mismatch is silently
  discarded and counted, as FreeRADIUS does for its own CoA listener
  and as accel-ppp does (dm_coa.c:34-56, 290-293). It is the only
  proof of the secret on a request without Message-Authenticator,
  which is every request radclient sends by default.
- **Duplicate cache and replay window (Decisions 5).** One
  `replay-window`, default 300 s, is the lifetime of a cache entry
  and the Event-Timestamp tolerance (DA-9 makes them the same). The
  entry is keyed by source address, source port and Identifier, holds
  the Request Authenticator and the encoded reply, and is written
  only after both authenticators verified (DA-8: an invalid
  Message-Authenticator never touches the cache). A duplicate in
  progress is discarded; one answered gets the cached bytes; a new
  Request Authenticator on the same key replaces the entry, which is
  also what a DAC wrapping its 256 identifiers inside the window
  produces (6.3). The cache is in memory on the shard leader: a CP
  failover loses it, a DAC retransmitting across the failover has
  its CoA applied again (a replace, so harmless) or its Disconnect
  ACKed again (Decisions 6). rfc5080 2.2.2's 5 to 30 s is for
  Access-Requests and is not taken: rfc5176 6.3 ties this window to
  the timestamp window, which is minutes.
- **Event-Timestamp and Message-Authenticator defaults (Decisions
  5).** Event-Timestamp is checked whenever present (DA-10) and
  required only when `require-event-timestamp` is true;
  Message-Authenticator is verified whenever present (DA-11) and
  required only when the client's `require-message-authenticator` is
  true. radclient sends neither by default (radclient.c:899-905), and
  neither is mandatory in rfc5176. Every reply carries
  Message-Authenticator, as its first attribute: radclient warns
  without one (radclient.c:1162-1175) and a reply authenticated only
  by MD5 is what the Blast-RADIUS attack forges.
- **The identification set and the match (Decisions 6).** The DAS
  matches on exactly what our Access-Requests and Accounting-
  Requests carry, so a DAC can know every value:

  | Attribute | Matched against | Note |
  | --- | --- | --- |
  | Acct-Session-Id (44) | `accounting_session_id` | Text (rfc5080 2.3.2), exact |
  | User-Name (1) | `accounting_username` when set, else `username` | the name our accounting records carry (rfc2865 5.1), exact |
  | Framed-IP-Address (8) | `ipv4_address` | |
  | Framed-IPv6-Prefix (97) | `delegated_prefix` or `slaac_prefix` | prefix and length both |
  | Framed-IPv6-Address (168) | `ipv6_address` | rfc6911 names no CoA use; a documented extension, since we send it in accounting |
  | Calling-Station-Id (31) | `mac_address` | any of the common MAC spellings, compared as a MAC |
  | NAS-Port-Id (87) | `nas_port_id` | exact; a session without an accounting group holds none and never matches |
  | Vendor-Specific 3561 types 1, 2 | `auth_evidence` circuit id, remote id | rfc4679 3.3.1, identification only (DA-21) |
  | NAS-Identifier (32) | the client's server group's `nas-identifier` | NAS identification, 403 on mismatch |
  | NAS-IP-Address (4) | the `source-address` of a server in that group | NAS identification, 403 on mismatch |

  NAS-Port, Called-Station-Id, Acct-Multi-Session-Id,
  Chargeable-User-Identity, Framed-Interface-Id and NAS-IPv6-Address
  are never sent by us (radius.md, the Access-Request table), so a
  request carrying one draws 401: matching on a value we never
  exposed would only ever fail, and 401 tells the DAC why. Every
  session identification attribute present must match (AND, DA-16);
  at least one session identification attribute is required, else
  402. User-Name is not required although rfc5176 3 asks the DAC for
  it (a SHOULD on the sender): the scope does the work 6.1 wants it
  for.
- **Several matching sessions (Decisions 3).** Supported: every
  matching session in scope is changed or ended. The core first
  computes each session's new context and entity and runs the checks
  (the profile exists, every member's capabilities hold the
  services), then takes the key locks in sorted key order, re-checks
  that the set is unchanged, writes every context, and asserts every
  entity in one Apply batch, one generation. Any refusal before the
  writes NAKs and changes nothing (DA-18). The context records are
  separate journal appends, so a crash between them leaves some
  sessions changed; the DAC's retransmission to the restarted CP
  re-applies the same replace and converges, which is why the
  change must be a replace and not a delta. A Disconnect of several
  runs the routine for each under its lock and ACKs once every
  entity deletion is journaled; the routine cannot refuse once the
  locks are held except on a journal failure, which NAKs 506 for the
  sessions not yet ended (they stay; the ones ended stay ended, and
  the NAK carries no claim about them, which is the best a crash can
  give too).
- **When the reply leaves (Decisions 4).** At journal commit: the
  CoA-ACK after the contexts and the Apply batch are durable, the
  Disconnect-ACK after the routine journaled each entity deletion,
  before any UP's EntityStatus. This is the admission's rule (ADR
  0033 point 4: the ACK or IPCP Ack leaves at Commit, not held for
  the EntityStatus), it keeps the reply far inside the DAC's
  timeout (radclient's is 5 s, radclient.c:51), and it keeps rule 10
  simple: a member that is away receives the generation at resync
  like any other change. TR-459 4.5.33 step 3's "determines if the
  change has successfully taken place" is read as the CP's decision
  that the desired state is committed and holdable: what a member
  cannot hold is refused before the write by its capabilities (ADR
  0032 point 5), and a member's later apply failure is the
  reconciler's and the operational state's, as for an admission.
  Rejected: waiting for the active member's EntityStatus with a
  rollback on failure (a second write path for one feature, a timer
  racing the DAC's, and a rollback that is itself a change the backup
  must follow).
- **The CoA-mutable set (Decisions 4 of the second round).**

  | Attribute | Effect | Source |
  | --- | --- | --- |
  | Veesix-Service-Profile (26/66471/1) | the session's service profile; the services stage re-runs | radius.md Decisions 3 |
  | Filter-Id (11) | the same, when the VSA is absent (the Accept's rule); one value only, several are 407 (rfc5080 2.4) | rfc2865 5.11 |
  | Session-Timeout (27) | the session may run N more seconds from the CoA's receipt; 0 lifts the limit (Decisions 5 of round 2) | rfc2865 5.27 |
  | Idle-Timeout (28) | replaces the idle limit; 0 lifts it; the watermark carries on | rfc2865 5.28 |
  | Acct-Interim-Interval (85) | replaces the AAA interval, floored at 60, still under the profile's local value (DA-37); the next interim and the push period follow | rfc2869 2.1, 5.16 |
  | Class (25) | replaces every Class; the next Accounting-Request carries the new set (DA-38) | rfc2865 5.25 |
  | State (24) | echoed in the reply, never interpreted (DA-14) | rfc5176 3.3 |
  | Proxy-State (33), Message-Authenticator (80), Event-Timestamp (55) | handled by the DAS, never a change | rfc5176 3.1, 3.4, 6.3 |

  Everything else is a CoA-NAK 401 (DA-15): Framed-Route (carried
  on the entity, installed by no driver yet, ADR 0038 point 4; a CoA
  that changed it would change a list nobody reads, v0 defect 12),
  Framed-Pool, Framed-IPv6-Pool and the pool VSAs (renumbering, Note
  6), Termination-Action, Framed-MTU, NAS-Filter-Rule, Reply-Message
  (nothing can display it), the tunnel set, any other Vendor-Specific,
  EAP-Message. A known attribute with a value we cannot apply is 407:
  a service profile the configuration lacks, a Filter-Id repeated, a
  malformed integer. A CoA carrying no change at all (identification
  only) is 402. Note 3's replace semantics apply per attribute: the
  service profile and the timers of the request replace the stored
  AAA layer, then the services stage re-runs over the layers with the
  existing precedence (the AAA value over the service profile's,
  design/subscriber-management.md), so a profile change brings the
  new profile's timers only where the AAA layer set none.
- **Session-Timeout in a CoA (Decisions 5 of round 2).** From receipt:
  the deadline is the CoA's arrival plus N, written as
  `session_timeout_at` on the context, so it survives a CP restart
  and a failover like any deadline. accel-ppp does the same
  (radius.c:578-587 re-arms the timer relative to now). 0 lifts the
  limit: the attribute replaces the value, and "no time" is what
  Disconnect is for. rfc2865 5.27 defines the attribute for the
  Accept only; the CoA meaning is ours and documented in the design
  doc and the YANG description.
- **Authorize Only (Decisions 7).** Not supported at step 9: any
  Service-Type in a CoA draws CoA-NAK 405 (DA-26), so the MUST NOT
  ACK of 3.2 holds by construction. Re-authorization (the
  Access-Request with State built from the context, the Accept
  applied through the same Change) is its own issue when renumbering
  or a full re-authorization is needed.
- **Disconnect and its attributes (DA-22, DA-29).** Section 3 says a
  Disconnect-Request contains only identification attributes, and
  its table also admits Proxy-State, Message-Authenticator,
  Event-Timestamp, Class (Note 4), Reply-Message and EAP-Message. We
  accept the first four, and NAK 401 for Reply-Message (nothing can
  display it) and EAP-Message (no EAP). The table marks
  Framed-IP-Address 0 in a Disconnect-Request, against section 3's
  list and section 7's own trace "Disconnect Request with
  Framed-IP-Address"; we follow section 3 and the trace (the
  attribute identifies, which is all a Disconnect needs) and record
  the contradiction here. Framed-IPv6-Prefix, marked 0 likewise, is
  accepted on the same reading; Framed-Interface-Id and NAS-Port-Type
  are 401.
- **A Disconnect for a session already ending (Decisions 8 of round
  2).** A session whose routine ran and whose Stop is pending (its
  context STOP_PENDING, its entity gone) matches a Disconnect and
  counts as disconnected: the ACK is sent, the pending Stop keeps its
  own cause and Class. Nothing of it remains on any UP and the user
  is no longer connected (2.1). No 201: nothing is removed. A CoA
  never matches it (503).
- **The Disconnect's cause and Class (DA-23, DA-24).** The routine
  runs with Admin Reset (6), radius.md's table row; the ACK carries
  Acct-Terminate-Cause 6. A Class in the request replaces the
  context's Class before the routine writes STOP_PENDING, so the
  Stop carries it (Note 4); a Disconnect that NAKs touches nothing.
- **Error-Cause mapping (DA-28).**

  | Outcome | Reply |
  | --- | --- |
  | Every matched session changed or ended | ACK (Disconnect-ACK with Acct-Terminate-Cause 6) |
  | A CoA whose new state equals the old for every session | CoA-ACK, no Apply (TR-459 4.5.33 step 2: no update required) |
  | An attribute outside the request's set, or one the table forbids | NAK 401 |
  | No session identification attribute, or a CoA with no change | NAK 402 |
  | NAS-Identifier or NAS-IP-Address not ours for the client's group | NAK 403 |
  | A malformed attribute (bad length, not UTF-8 where Text) | NAK 404 |
  | Any Service-Type in a CoA | NAK 405 (never on a Disconnect: a Service-Type there is 401, DA-26 and DA-28) |
  | A value we cannot apply (unknown profile, Filter-Id repeated) | NAK 407 |
  | No session in scope matches | NAK 503 |
  | A member's capabilities cannot hold the new services; the work queue full; a journal refusal | NAK 506 |

  Silently discarded, counted, logged at debug with the packet: an
  unknown source, a short or malformed packet, an invalid Code, a
  Request Authenticator or Message-Authenticator that does not
  verify, a stale or missing (when required) Event-Timestamp, a
  duplicate in progress.
- **Work and backpressure.** Requests are handled in arrival order
  per key under the key lock, a bounded queue in front; overflow is a
  NAK 506 (an honest "not now", the DAC retries), never a silent drop
  that looks like a lost packet.
- **The listener (Decisions 8; amended by ADR 0056, 2026-11-13).**
  `listen-address` was mandatory when `dynamic-authorization`
  exists: no invented wildcard (rule 8a). ADR 0056 makes it optional
  for the two-replica CP of ADR 0055, whose replicas share one
  configuration and have one pod address each: unset, the listener
  binds the unspecified address and replies from the address each
  request was sent to (IP_PKTINFO), so the reply leaves from the
  address and port the DAC sent to either way. Only the shard leader
  binds it (ADR 0011); a follower holds no socket. Behind a
  Kubernetes Service the source address must survive to the pod
  (externalTrafficPolicy Local or host networking), because the
  secret is chosen by it; the chart documents this. A kernel VRF
  binding waits with VRF-bound RADIUS (v0 suite 29, radius.md
  Decisions 6).
- **The state tree (ADR 0044).** Under
  `radius/dynamic-authorization`: per client `state/counters`
  (coa-requests, coa-acks, coa-naks, disconnect-requests,
  disconnect-acks, disconnect-naks, duplicates, invalid-authenticator,
  stale-timestamps) and the NAKs by Error-Cause as a list; a top
  `drops` list for what has no client (unknown-source, malformed,
  invalid-code).

## v0 behavior and audited defects

Provenance from `git log --follow` at bbcf9e00: coa.go (Brandon,
BSpendlove: the same author), coa_stats.go, internal/subscriber/
mutation.go, internal/ipoe/mutation.go and tests/23-radius-coa (Brandon
only). None of the four external contributions touches them. Nothing is
ported; the shape kept is the codes table and the per-client counters.

What v0 did: a CoA component in the RADIUS plugin bound 3799
(coa.go:127-163), matched a client by CIDR (180-213), parsed with
layeh and checked Message-Authenticator when present (248-257), queued
to four workers (266-285); a CoA picked one target attribute in the
order Acct-Session-Id, Framed-IP-Address, User-Name,
Framed-IPv6-Address (472-508), stripped non-mutable attributes
(522-540) and published a mutation event the access frontends
answered by merging the attributes into the session's map and
checkpointing it (ipoe/mutation.go:62-95, pppoe/component.go:
1718-1758); a Disconnect ACKed with Error-Cause 201 and then
published a terminate event (370-412). Suite 23: ten IPoE sessions,
a CoA by Acct-Session-Id setting Session-Timeout 7200 asserted in the
session's attribute map, a CoA for an unknown id expecting CoA-NAK, a
Disconnect by Acct-Session-Id, nine sessions left, the FIB entry
gone, the counters.

Audited defects, with evidence; the rewrite reproduces none:

1. The Request Authenticator is never verified: radius.Parse only
   parses (layeh packet.go:43-68) and IsAuthenticRequest is never
   called, so any packet from an allowed address with any
   Authenticator is accepted when it carries no Message-Authenticator,
   which is radclient's default (DA-4).
2. The Message-Authenticator of a request is computed over the
   packet with its real Request Authenticator (coa.go:588-608);
   rfc5176 3.4 and FreeRADIUS (radius.c:2170-2173) zero it, so a
   spec-conforming signed request is discarded as forged (DA-11).
3. The reply's Message-Authenticator is computed after the Response
   Authenticator, over the packet holding it (coa.go:637-654); 3.4
   computes it first with the request's authenticator in place, so
   the signed reply fails the DAC's check and changing it afterwards
   also invalidates the Response Authenticator (DA-5, DA-11).
4. No duplicate detection at all (DA-8): every retransmission is
   processed again, and the four workers can run two copies at once.
5. The Event-Timestamp window is checked for a CoA only, never for a
   Disconnect (coa.go:314-322 against 370-412), and a missing
   timestamp always passes (DA-10).
6. A Disconnect never checks that a session exists: it ACKs with
   Error-Cause 201 before anything ends, then publishes the terminate
   (coa.go:397-411); a Disconnect for an unknown session is ACKed,
   201 is claimed for live sessions where it means residual context
   only, and the ACK precedes the deletion (DA-16, DA-23, DA-28).
7. Target resolution takes the first of four attributes and ignores
   every other identification attribute (coa.go:496-507), so a
   request with Acct-Session-Id and a wrong User-Name matches; each
   frontend then resolves one session through a single-valued index
   (pppoe/component.go:397-413), so several sessions under one
   User-Name change one at random and the rest silently not (DA-16,
   DA-18).
8. Unsupported attributes are stripped instead of NAKed
   (coa.go:337-344 then 522-540): a CoA carrying Framed-Pool or a
   Framed-IP-Address change is ACKed with the change dropped (DA-15,
   DA-20). The allowlist in mutation.go:58-70 is never applied on the
   CoA path, which calls mutateViaEventBus directly (coa.go:346).
9. Nothing is reprogrammed: the frontends merge the attributes into
   a map and checkpoint it (ipoe/mutation.go:81-95); Session-Timeout
   is not re-armed, QoS and ACL never applied (parity plan AAA; the
   suite asserts the map, not behaviour).
10. A CoA for an unknown session times out: neither frontend answers
    a mutation for a session it lacks (ipoe/mutation.go:68-70,
    pppoe/component.go:1726-1728), so the CoA waits the 10 s mutation
    timeout and NAKs 506 instead of 503 (coa.go:437-448), long after
    radclient's 5 s timeout and three retries started (DA-16, DA-28).
11. Service-Type 8 (Authenticate Only) is treated as Authorize Only
    (17) and answered 507 without the Service-Type in the NAK and
    without the Access-Request 3.2 then requires (coa.go:308-312;
    DA-26, DA-27).
12. NAS identification checks NAS-Identifier only against one global
    value and never NAS-IP-Address (coa.go:510-520); any client may
    act on any session (DA-17, DA-31).
13. CoA is protocol-specific: each access frontend subscribes to the
    mutation topic and implements it (ipoe/mutation.go,
    pppoe/component.go), so every new access protocol re-implements
    CoA (rule 9).
14. A Disconnect with a non-identification attribute is NAKed 404
    instead of 401 (coa.go:378-381) and the identification list
    admits NAS-Port-Type, which the table forbids (562-577; DA-22,
    DA-29).

accel-ppp, compared: verifies the Request Authenticator
(dm_coa.c:34-56), checks NAS identity (403) and session existence
(503) before answering, but resolves one session (radius.c:877-917),
ACKs a Disconnect before terminating (dm_coa.c:147-163), ACKs a CoA
carrying attributes it does not understand (183-252), and drops a
second request for a session with one in flight (300-303) instead of
detecting duplicates.

## Oracles and real equipment

- radclient (FreeRADIUS 3.2.7 in the lab image; source read at
  3.2.10-18): `radclient <das>:3799 coa|disconnect <secret>` with the
  attributes on stdin; Request Authenticator over zeroed octets for
  both codes (radius.c:2170-2173); no Message-Authenticator unless
  the input names it (radclient.c:899-905, 1068-1096); verifies a
  reply's Response Authenticator, and its Message-Authenticator when
  present, warning when absent or not first (1162-1240); retries 3
  times at 5 s by default (50-51) with the same Identifier and
  vector, which is what DA-8's cache answers. Event-Timestamp only
  when given (`Event-Timestamp = <epoch>`). Its output names the
  reply code and attributes, which is what the lab asserts.
- bngblaster: no RADIUS; it is the subscriber side. A CoA that
  changes the service profile is observed on the UP (the entity's
  services on both members, the MSS clamp on bngblaster's TCP SYN
  test where the profile changes it) and in the state tree; a
  Disconnect is observed as the session gone from bngblaster (PADT
  or no lease) and from both members.
- No other equipment: a real policy server is a DAC like radclient.

## No-lock-in and resilience answers

1. **A second access protocol:** the DAS and the core calls name no
   protocol; matching reads the session context, which every
   frontend fills; a change re-runs the services stage and re-asserts
   the entity through install, which asks the frontend for its
   entity kind as admission does; a Disconnect is the routine, which
   calls the frontend's Ending. PPPoE and IPoE take one path; L2TP
   adds nothing here.
2. **A second transport:** a CoA never touches the circuit, the
   encapsulation or the arrival; the entity's circuit and addressing
   are rebuilt unchanged from the context.
3. **A non-VPP UP:** the change is a session entity update over the
   SCi; a UP that cannot hold a service says so in its Capabilities
   and the CoA is refused before the write (506).
4. **Policy hardcoded:** none. Which DAC may touch which sessions is
   the client's server group; the mutable set and the reply codes are
   rfc5176's and are recorded here; timer semantics are documented;
   the service a profile carries is the operator's.
5. **Resilience (rule 10):** the change is a new context and the same
   entity re-asserted through install, so it reaches every member
   placement names, the backup as well as the active (DA-36; ADR
   0021, ADR 0028); a member that is away gets it at resync with the
   generation. With the group Backup here and Active elsewhere the
   CoA is identical: the CP holds the desired state and both members
   receive it. Across a switchover in either direction the CoA and
   the switchover serialise on nothing they share: the placement flip
   changes who forwards, the CoA changes what both hold, and the
   entity has no member-specific content. The CP-side timers
   (Session-Timeout deadline, idle watermark, interim) live on the
   context or derive from it, so a CP restart or failover keeps the
   CoA's effect (ADR 0031 points 2 and 6). A Disconnect is the
   routine, which already withdraws from every member and takes the
   Stop from the active member's final report (ADR 0033 point 5).
   There is no CoA-specific HA path.

## Exit

The two step 9 issues this note opens (Decisions 4 of round 3):

1. vbng #261, the DAS and Disconnect: the osvbng-radius `dynamic-authorization`
   container and its state, the listener, the client table, the
   authenticators, the duplicate cache, Event-Timestamp, Error-Cause,
   the match with scope, Disconnect through the routine with Admin
   Reset and the request's Class. Closes DA-1 to DA-18, DA-20 to
   DA-24, DA-28, DA-29, DA-31, DA-35. Unit tests over the codec
   (authenticators against radclient-shaped packets, the cache, the
   window, every Error-Cause row) and tests/18-radius-coa (v0 23's
   Disconnect cases on a two-UP group: Disconnect by Acct-Session-Id
   and by User-Name plus Framed-IP-Address, nine sessions left on
   both members, the Stop with Admin Reset and the request's Class,
   NAK 503 for an unknown session, NAK 403 for a wrong
   NAS-Identifier, a client scoped to another group sees 503, a
   retransmission answered from the cache, a Disconnect with the
   group backup on the other member, the counters in the tree).
2. vbng #262, CoA: the context's AAA layer as fields, the core's Change, the
   services re-run, the mutable set, multi-session atomicity.
   Closes DA-25, DA-26, DA-33, DA-34, DA-36 to DA-38. Unit tests of
   the layering and the atomicity; tests/18-radius-coa's CoA cases
   on the two-UP group: Session-Timeout by Acct-Session-Id ending the
   session at the new deadline, a service profile change visible on
   both members' entities (the MSS clamp) and in the tree, Class
   carried by the next interim, a CoA by User-Name changing several
   sessions at once, NAK 401 for Framed-Route, NAK 405 for any
   Service-Type, NAK 503 for an unknown id, and a CoA across a
   switchover in both directions with the change holding on the new
   active.

## Decisions (Brandon, 2026-10-27)

Grilled through the question tool in three rounds; every
recommendation taken. Each is recorded where the option is chosen and
in ADR 0045.

Round 1:

1. The DAS in internal/cp/aaa/radius beside the provider, calling
   protocol-generic Disconnect and Change on the pipeline core.
2. Its own client list, exact addresses with per-client secrets,
   each scoped by a mandatory server group (NAS identity checked
   against the group, sessions outside the group invisible).
3. Several matching sessions are all changed or ended, atomically.
4. The reply leaves at journal commit, capability checks first.

Round 2:

5. The CoA-mutable set: the service profile (Veesix-Service-Profile,
   Filter-Id fallback), Session-Timeout, Idle-Timeout,
   Acct-Interim-Interval, Class; everything else 401.
6. Session-Timeout from the CoA's receipt; 0 lifts the limit.
7. Authorize Only not supported: 405 for any Service-Type.
8. A Disconnect matching a session already ending is ACKed, its
   pending Stop untouched.

Round 3:

9. One replay window, default 300 s, for the duplicate cache and
   Event-Timestamp; both strict modes opt-in; every reply signed with
   Message-Authenticator first.
10. The identification set is what we send; the rest 401.
11. Two implementation issues: the DAS with Disconnect, then CoA.
12. `listen-address` mandatory, port default 3799. Amended by ADR
    0056 (2026-11-13): optional; unset, the unspecified address with
    the reply from the address the request was sent to.
