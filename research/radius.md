# Research note: RADIUS authentication, authorization and accounting (the aaa component's RADIUS provider)

Written before implementation, per ADR 0024.

- Issue: vbng #141
- Phase 1 step or work package: step 4 of the phase 1 order of work, the aaa component's third authentication provider and first accounting client (v0-parity-plan.md work package 3, "AAA: provider chain, RADIUS auth/acct/CoA/DM, local provider, enforced timeouts, Framed-Route", suites 05, 06, 16, 23, 29, 36); it lands beside the pppoe frontend of research/pppoe.md and fills the accounting-stop step of the terminate routine
- Feeds ADRs: none yet. Candidates named below: the RADIUS codec (layeh.com/radius under MPL-2.0 with our own transport, or a codec of our own), the accounting state as fields of the session context record with the stop as a journaled step of the one routine (ADR 0031 point 1 names the fields, this note gives them a lifecycle), the LAC decision that reads rfc2868 (phase 2), the CoA issue that reads rfc5176; the osvbng-radius module in the ADR 0030 shape; the design doc section mapping RAD-n to code and tests; the step 4 implementation issues

## Question

Step 4 adds RADIUS as the third AUTHENTICATION_PROVIDER identity of
the aaa component and as the first accounting client. The
Authenticate stage asks a server group for the subscriber's
Access-Accept and carries its attributes on the AuthResult ahead of
the subscriber profile (Framed-IP-Address, Framed-IP-Netmask,
Framed-Pool, Session-Timeout, Idle-Timeout, Acct-Interim-Interval,
the DNS servers, the service profile); the terminate routine sends
Accounting-Stop after the UP's final SessionStatsReport; interim
accounting reports the UP's cumulative counters on the interval, and
the same reports are what the idle timeout, captured on the session
context since step 3 and never enforced, needs. Today nothing on the
CP consumes a SessionStatsReport (internal/cp/server.go:586-618
switches on EntityStatus, SyncAck, StatusReport, AuditReport and
Heartbeat and nothing else), the aaa component has LOCAL and
ACCEPT_ALL only (internal/cp/aaa/service.go:40-45), the AuthRequest
carries no credential (pipeline.go:176-183) and the routine ends at
the deletions (pipeline.go:647-667). Without this note the client is
written from memory and repeats v0 (rule 11): v0 never verified a
Response Authenticator, changed the Identifier on every retransmit,
sent a node-local sw_if_index as NAS-Port, sent interim updates
every 60 s whatever Acct-Interim-Interval said, lost an
Accounting-Stop that failed on the first pass and never sent an
Acct-Terminate-Cause. This note reads rfc2865 and rfc2866 in full,
the rfc2869 extensions the client uses, rfc4679 for the DSL Forum
VSAs the Evidence fields map to, rfc2868 and the IPv6 attribute RFCs
for the seams a later step opens, rfc5176 for the CoA seam, rfc5997
for the server probe, TR-459 on statistics across the SCi, v0's
provider with its provenance, FreeRADIUS 3.2.7 as the oracle,
bngblaster and accel-ppp as the implementations we compare with, and
the pipeline's seam, and records every requirement with a stable id,
the options chosen, the defects the rewrite must not reproduce, the
resilience answers and the exit.

## Sources read

- rfc2865 (RADIUS), in full: 1.1 (a NAS MUST treat an Access-Accept
  for an unavailable service as a reject), 1.2 (session, silently
  discard), 2 (operation: the server discards unknown clients, the
  Proxy-State rules, Access-Reject carries nothing but Reply-Message
  and Proxy-State, the Challenge round trip), 2.1, 2.2 (PAP and
  CHAP on the wire), 2.3 (proxy), 2.4 (why UDP), 2.5 (retransmission
  hints: same RA, ID and source port for a retransmit, new ones for
  any change), 2.6 (keep-alives considered harmful), 3 (packet
  format, codes, the Identifier and duplicate detection, Length
  rules, the Request and Response Authenticators, the secret, the
  source address selects the secret), 4.1 to 4.4 (the four packet
  types and what each MUST and MAY carry), 5 (attribute format,
  types, order and unknown-type rules, the Length rule, data types),
  5.1 to 5.44 (every attribute and the table), 7.1 to 7.3 (the three
  worked packets), 8 (security).
- rfc2866 (accounting), in full: 1.2, 2 (operation, retry with
  backoff, the server MUST NOT acknowledge what it did not record),
  2.1, 3 (port 1813, the accounting Request Authenticator over 16
  zero octets, the Response Authenticator), 4.1 and 4.2 (the two
  packet types, the attribute exclusions, the Identifier and
  Acct-Delay-Time note), 5 (invalid Length discards the request),
  5.1 to 5.13 (every attribute and the table).
- rfc2869 (extensions): 2.1 (interim updates: the local value MUST
  override, everything cumulative, one generation in the queue,
  jitter), 5.1 and 5.2 (gigawords), 5.3 (Event-Timestamp), 5.14
  (Message-Authenticator), 5.16 (Acct-Interim-Interval, floor 60),
  5.17 (NAS-Port-Id), 5.18 (Framed-Pool), 5.19 (the table and its
  note 1).
- rfc2868 (tunnel attributes): 3 (the tag field), 3.1 to 3.10 (every
  attribute, the Tunnel-Password hiding), 4 (the table), 5.
- rfc4679 (DSL Forum VSAs): 1, 3.1, 3.2, 3.3.1 (Agent-Circuit-Id),
  3.3.2 (Agent-Remote-Id), 3.3.3 to 3.3.18 (the line attributes), 4
  (the table), 5.
- rfc3162 2.1 to 2.6, rfc4818 3 and 4, rfc6911 3.1 to 3.6: the IPv6
  attributes the step 6 note will carry.
- rfc5176 (CoA and Disconnect), for the seam only: 2.1, 2.2, 2.3
  (port 3799, the Authenticator computed as for accounting, the
  mandatory-attribute and atomicity rules), 3 (the identification
  attributes, the SHOULD that the NAS sends Acct-Session-Id in the
  Access-Request), 3.5 (Error-Cause values), 3.6 (the table).
- rfc5997 (Status-Server), fetched into the corpus for this note: 1,
  1.1, 2 (what the packet is and is not), 2.1 and 2.2 (why Access-
  and Accounting-Requests are the wrong probe), 3 (format: the
  Access-Request authenticator, Message-Authenticator MUST), 3.1,
  4.1 (client requirements), 4.2 (server requirements).
- rfc2548 (Microsoft VSAs), fetched for the two DNS attributes:
  2.7.6 MS-Primary-DNS-Server (vendor type 28), 2.7.7
  MS-Secondary-DNS-Server (29), vendor 311 (line 52).
- TR-459 (context/research/specs/tr-459.md): 4.5.46 (DBNG subscriber
  statistics: the two use cases, push and pull, the final statistics
  in the deletion response, "it is up to the DBNG-CP to elaborate the
  statistics ... to formulate the correct reporting to the accounting
  (for example, as defined in RFC 2866)"), figures 74 and 75
  (Accounting Start, Interim, Stop placed on the call flow), 4.4.1
  (a backup UP allocates accounting resources exactly as the active),
  the DBNG-CP function list (accounting and AAA client), R-37 to
  R-40 (statistics modes), R-95 to R-101 (statistics queries and
  reports for accounting, the Accounting Stop after session deletion
  with counters aligned to the latest statistics).
- OpenConfig: openconfig-aaa.yang (the include of the radius
  submodule at line 17, the server-group config at 106-124, the
  server config with name, address and timeout at 178-201, the
  servers list keyed by address at 264-275, the radius grouping used
  at 302) and openconfig-aaa-radius.yang, copied into
  context/research/specs/openconfig/ from openconfig/public at
  60011899 (2026-10-16) for this note: auth-port default 1812 (98),
  acct-port default 1813 (105), secret-key (112), secret-key-hashed
  (119), source-address (126), retransmit-attempts (132), the state
  counters retried-access-requests, access-accepts, access-rejects
  and timeout-access-requests (144-170).
- v0 (osvbng at bbcf9e00, 2026-09-12), with provenance in the v0
  section: plugins/auth/radius/provider.go, transport.go,
  accounting.go, config.go, defaults.go, dictionary.go, paths.go,
  coa.go, coa_stats.go, aaa_fallback_gate_test.go; plugins/auth/all/
  radius.go; pkg/aaa/attributes.go, telemetry.go; internal/aaa/
  component.go, accounting.go, stats.go; plugins/auth/local/oper/
  attribute/user.go, service.go; pkg/session/id.go; pkg/config/aaa/
  policy.go; pkg/config/default.go; internal/ipoe/dhcpv4.go and
  internal/pppoe/session.go where they build the AAA request;
  internal/subscriber/mutation.go (the CoA-mutable set);
  docs/configuration/aaa.md and docs/configuration/plugins/
  auth-radius.md; tests/05-ipoe-radius, 06-pppoe-radius,
  16-ha-failover-radius-ipoe, 23-radius-coa and 29-radius-vrf (the
  robot files, the FreeRADIUS authorize and clients.conf fixtures,
  the osvbng.yaml aaa and plugin sections, the bngblaster configs).
- The library v0 used: layeh.com/radius at
  v0.0.0-20231213012653-1006025d24f8 in the module cache (go.mod:57,
  indirect): LICENSE (Mozilla Public License 2.0, sections 1.7 and
  3.3), client.go, packet.go, attribute.go (NewUserPassword), the
  rfc2869 dictionary and the generated accessors, the vendors
  directory.
- Ours: internal/cp/pipeline/pipeline.go (Binding, AddressRequest,
  Allocator, Evidence, AuthRequest, AuthResult, Authenticator,
  Admission, Admit, the admission record, Commit, install, Terminate,
  terminate, OnSessionsDropped, drainDrops, Tick, Restore,
  SessionID), internal/cp/aaa/aaa.go, service.go and
  yang/osvbng-aaa.yang, internal/cp/server.go (the UpMessage switch),
  api/proto/osvbng/up/v1/reports.proto (SessionCounters,
  SessionStatsReport, StatsQuery, SessionEvent), session.proto
  (ServiceBundle.stats_interval_seconds, SubscriberAddressing.
  framed_routes), sci.proto (session_stats and session_event on
  UpMessage, stats_query on CpMessage), api/proto/osvbng/journal/v1/
  journal.proto (SessionContext with accounting_session_id and
  accounting_baseline, Admission); context/design/
  subscriber-management.md (precedence, AAA at step 3, the
  providers, the session records and the one routine, the resilience
  contract, the extension recipe), cp-admission-pipeline.md (stages
  3, 7 and 8), v0-parity-plan.md (AAA, L2TP, HA), phase1-ipoe-plan.md
  (scope, suite 16 at step 4); ADRs 0021, 0026, 0030, 0031;
  research/pppoe.md (the credentials arm at PP-76 and the
  verification option, the AC-Name option, the exit's note on suite
  06, the seam change); research/dhcpv4-ipoe.md as the shape;
  context/handoff.md (the step 4 expectations and the deferred
  list); tests/common.robot, osvbng.robot, bngblaster.robot,
  03-srg-switchover and 02-recovery (keyword and case names for the
  exit).
- Oracles: FreeRADIUS at release_3_2_7 (694a97dd, the lab image
  freeradius/freeradius-server:3.2.7 of the v0 suites), cloned into
  refs/freeradius-server, GPL, read and cited by file and line only:
  src/lib/radius.c (rad_packet_ok, rad_verify, the reply
  Message-Authenticator rule), src/main/process.c (duplicate
  detection), src/lib/packet.c (fr_packet_cmp), src/main/detail.c
  (Acct-Delay-Time on replay), src/include/radius.h (ports),
  raddb/clients.conf and raddb/radiusd.conf.in (the BlastRADIUS
  flags, cleanup_delay), raddb/sites-available/default (module
  order, the accounting section), raddb/mods-available/detail,
  raddb/mods-config/files/authorize, src/modules/rlm_chap/rlm_chap.c,
  src/modules/rlm_pap/rlm_pap.c, share/dictionary.rfc4679,
  doc/ChangeLog (3.2.5). bngblaster 0.9.30 (f6831b0c, refs/
  bngblaster): code/bngblaster/src/bbl_config.c, bbl_tx.c,
  bbl_access.c, docs/_sources/configuration/ppp_authentication.
  accel-ppp (github.com/accel-ppp/accel-ppp at b8a3c54a, cloned into
  refs/accel-ppp, GPL, study only): accel-pppd/radius/radius.c,
  req.c, serv.c, acct.c, auth.c, dm_coa.c.
- The IANA Private Enterprise Numbers registry
  (iana.org/assignments/enterprise-numbers.txt, fetched 2026-10-18):
  66471 is registered to "veesix ::networks", contact Brandon
  Spendlove. It is the vendor id of every veesix Vendor-Specific
  attribute; v0's 32473 was the documentation range of rfc5612 and
  never ours.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RAD-1 | A NAS that does not implement a service MUST NOT implement its attributes, and MUST treat an Access-Accept authorizing an unavailable service as an Access-Reject | rfc2865 1.1 | done | `accept.go`: Service-Type other than Framed or Framed-Protocol other than PPP is a reject with the policy's counter; `TestUnsupportedServiceIsARejectWithACounter` |
| RAD-2 | A silently discarded packet SHOULD be loggable with its contents and SHOULD be counted | rfc2865 1.2; rfc2866 1.2 | done | every discard a counter and a log line (`transport.go` discardCounter, the module's per-server counters); `TestMismatchedAuthenticatorOrIdentifierIsDropped`, `TestMalformedAndUnverifiedRepliesAreDiscardedAndCounted`, `TestSocketEdgesAreCounted` |
| RAD-3 | The server silently discards a request from a client it holds no secret for, and MUST select the secret by the source IP address of the request, never by NAS-IP-Address or NAS-Identifier; the client's source address is therefore its identity to the server | rfc2865 2, 3 Administrative Note, 5.4, 5.32 | done | `source-address` per server binds the socket (`transport.go` open); `TestSocketBindsToTheSourceAddress`; tests/06-pppoe-radius "The Access-Request Carries The Table's Attributes" (from 172.31.100.10) |
| RAD-4 | An Access-Reject carries no attributes except Reply-Message and Proxy-State; Reply-Message MAY be shown to the user and MUST NOT affect protocol operation; multiple Reply-Messages keep their order | rfc2865 2, 4.3, 5.18 | done | `provider.go` Authenticate: a Reject is a refusal with its Reply-Messages logged, never read for protocol; `TestAuthenticateReadsTheAcceptAndRefusesRejectAndChallenge`, `TestReplyMessageAndProxyStateDoNotAffectOperation`; tests/06-pppoe-radius "A Wrong Password Draws An Access-Reject And Nothing Is Installed" |
| RAD-5 | A NAS that does not support challenge/response MUST treat an Access-Challenge as though it had received an Access-Reject; one that does re-sends the original request with a new ID and RA, the response as User-Password and the State unmodified, at most one State | rfc2865 2, 4.4, 5.24 | done | `provider.go` Authenticate: an Access-Challenge is treated as a Reject with its counter, State never sent; `TestAuthenticateReadsTheAcceptAndRefusesRejectAndChallenge` |
| RAD-6 | PAP: the PAP ID and password go as User-Name and User-Password; the NAS MAY include Service-Type = Framed-User and Framed-Protocol = PPP as a hint | rfc2865 2.2 | done | `request.go` the PAP arm: User-Name the Peer-ID, User-Password hidden, Service-Type Framed and Framed-Protocol PPP; `TestAccessRequestPerArm`; tests/06-pppoe-radius "A PAP Subscriber Sends Its Password Hidden As User-Password" |
| RAD-7 | CHAP: the NAS generates a random challenge (preferably 16 octets), sends the CHAP username as User-Name, the CHAP ID and response as CHAP-Password (length 19: Ident plus 16 octets), and the challenge in CHAP-Challenge or, if 16 octets, in the Request Authenticator; the server uses CHAP-Challenge when present, else the RA | rfc2865 2.2, 5.3, 5.40 | done | `request.go` the CHAP arm: the frontend's 16-octet Challenge as CHAP-Challenge, Ident plus Response as CHAP-Password, the RA its own random value; `TestAccessRequestPerArm`, `TestCodecRoundTripsTheRfc2865WorkedPackets` (7.2); tests/06-pppoe-radius "The Access-Request Carries The Table's Attributes" |
| RAD-8 | A retransmission to the same server with unchanged attributes MUST use the same Request Authenticator, Identifier and source port; a changed attribute (the User-Password hidden under another secret included) MUST use a new RA and ID; the ID MAY be per server or shared; more than 256 outstanding to one server needs more source ports | rfc2865 2.5, 4.1 | done | `transport.go` send and exchange: the same bytes to the same server, a new request to the next, one socket per server with its 256 Identifiers and the bounded wait; `TestRetransmitResendsTheSameBytes`, `TestFailoverIsANewRequestToTheNextServer`, `TestIdentifierWindowAndQueue` |
| RAD-9 | Test Access-Requests to see whether a server is alive are strongly discouraged; a NAS SHOULD NOT generate Access-Requests or Accounting-Requests solely to probe a server | rfc2865 2.6; rfc5997 2.1.1, 2.2.1 | done | the next real request is the probe after the dead time unless `status-server` is set; `TestFailoverIsANewRequestToTheNextServer`, `TestDeadTimeWithAndWithoutStatusServer` |
| RAD-10 | Default ports: 1812 authentication, 1813 accounting, 3799 Disconnect and CoA; one packet per datagram; a reply reverses the ports | rfc2865 3; rfc2866 3; rfc5176 2.3 | done | `auth-port` 1812 and `acct-port` 1813 (osvbng-radius); `TestDefaultsRangesAndImpactAreTheSpecs` |
| RAD-11 | A packet with an invalid Code is silently discarded; octets beyond Length MUST be treated as padding; a packet shorter than Length MUST be silently discarded; the minimum length is 20 and the maximum 4096 (4095 for accounting) | rfc2865 3; rfc2866 3 | done | the codec's Parse (Length 20..4096, shorter discarded, beyond Length padding) behind `packet.go` verify; `TestLengthAndPaddingRules`, `TestOversizedPacketIsRefused` |
| RAD-12 | The Request Authenticator of an Access-Request is 16 random octets that SHOULD be unpredictable and unique over the lifetime of the secret, with global and temporal uniqueness | rfc2865 3 | done | the codec's random Authenticator per packet (`radius.New`); `TestRandomAuthenticatorAndIdentifierPerPacket` |
| RAD-13 | On an Access-Accept, Access-Reject or Access-Challenge the Identifier is matched to a pending request and the Response Authenticator MUST equal MD5(Code+ID+Length+RequestAuth+Attributes+Secret); invalid packets are silently discarded | rfc2865 3, 4.2, 4.3, 4.4 | done | `packet.go` verify: the Identifier and the Response Authenticator checked, a mismatch discarded with its counter; `TestMismatchedAuthenticatorOrIdentifierIsDropped`, `TestCodecRoundTripsTheRfc2865WorkedPackets` |
| RAD-14 | The secret MUST NOT be empty and SHOULD be at least as unguessable as a well-chosen password, preferably at least 16 octets | rfc2865 3 Administrative Note | done | `secret-key` mandatory with length 1..max in osvbng-radius (the SHOULD of sixteen octets is described, not refused: the lab's secret is nine); `TestAGroupNeedsAServerASecretAndAnIdentity` |
| RAD-15 | An Access-Request SHOULD contain a User-Name, MUST contain NAS-IP-Address or NAS-Identifier or both, MUST contain exactly one of User-Password, CHAP-Password or State (MUST NOT both passwords), and SHOULD contain NAS-Port or NAS-Port-Type or both unless the NAS does not distinguish ports; other attributes are hints the server need not honour | rfc2865 4.1, 5.44 notes 1 and 2 | done | `request.go`: User-Name always, NAS-Identifier always, exactly one of User-Password or CHAP-Password, NAS-Port-Type and NAS-Port-Id; an IPoE policy without a password template refuses the admission; `TestAccessRequestPerArm`, `TestIpoeWithoutAPasswordTemplateIsRefused`; tests/11-ipoe-radius "A Policy Without A Password Template Refuses The Admission Before Any Packet" |
| RAD-16 | The Identifier MUST change whenever the attributes change and whenever a valid reply was received for a previous request, and MUST remain unchanged on a retransmission; the RA MUST change each time a new Identifier is used | rfc2865 4.1 | done | `transport.go` send: a new Identifier per request, kept across a retransmission, changed with the attributes (accounting rebuilds per send); `TestRetransmitResendsTheSameBytes`, `TestAccountingRetriesForeverWithAcctDelayTime` |
| RAD-17 | A client MUST NOT depend on the order of attributes of different types and MUST NOT require same-type attributes to be contiguous; proxies preserve same-type order | rfc2865 5 | done | `accept.go` reads by type through the codec's accessors, never by position; `TestAcceptReaderTable` |
| RAD-18 | A client MAY ignore attributes of unknown Type | rfc2865 5 | done | `accept.go`: an attribute of unknown type is counted and skipped; `TestAcceptReaderTable` |
| RAD-19 | An attribute with an invalid Length in an Access-Accept, Access-Reject or Access-Challenge: the packet MUST be treated as an Access-Reject or silently discarded; in an Access-Request the server SHOULD send Access-Reject; in an Accounting-Request the server MUST silently discard the whole request | rfc2865 5; rfc2866 5 | done | the codec's Parse refuses an attribute length outside 2..remaining and `packet.go` verify discards the reply with the malformed counter; `TestLengthAndPaddingRules` |
| RAD-20 | Text and string values never end in NUL and MAY contain embedded nulls, which clients MUST handle; a zero-length text or string MUST NOT be sent, the attribute is omitted instead; text is UTF-8 | rfc2865 5; rfc2866 5 | done | `request.go` dslForum omits an empty string and the codec never writes a NUL; `TestDslForumVsaCarriesTheEvidence` |
| RAD-21 | User-Name MUST be sent in the Access-Request if available; a User-Name in the Access-Accept SHOULD be used in every Accounting-Request of that session | rfc2865 5.1 | done | User-Name in every Access-Request; the Accept's User-Name on the context (`accounting_username`) and in every Accounting-Request; `TestAccessRequestPerArm`, `TestAccountingRequestAttributes` |
| RAD-22 | User-Password is hidden as c(i) = p(i) xor MD5(S + c(i-1)) with b1 = MD5(S + RA), the password NUL-padded to a multiple of 16, at most 128 characters, attribute length 18 to 130 | rfc2865 5.2 | done | the codec's User-Password hiding against the rfc2865 7.1 packet; `TestCodecRoundTripsTheRfc2865WorkedPackets` |
| RAD-23 | NAS-IP-Address SHOULD be unique to the NAS within the server's scope; NAS-Identifier should be unique the same way, a FQDN being suitable; either MAY be absent but not both | rfc2865 5.4, 5.32 | done | `nas-identifier` mandatory on the group, NAS-IP-Address only from `source-address` (`request.go` nasAttributes); `TestNasIdentifierAlwaysAndNasIpAddressWithSource`, `TestAGroupNeedsAServerASecretAndAnIdentity` |
| RAD-24 | NAS-Port, NAS-Port-Type and NAS-Port-Id: one of NAS-Port or NAS-Port-Type SHOULD be present, and one of NAS-Port or NAS-Port-Id SHOULD be present, if the NAS differentiates among its ports; NAS-Port-Id is text for a NAS that cannot conveniently number its ports | rfc2865 5.5, 5.41; rfc2869 5.17 | done | NAS-Port-Id from `nas-port-id-format` and NAS-Port-Type from `nas-port-type`, no NAS-Port (rule 5); `TestNasPortIdAndTypeFromThePolicy`, `TestDefaultNasPortIdPerCircuitShape`, `TestTemplatesExpandKnownVariablesOnly`; tests/06-pppoe-radius "The Access-Request Carries The Table's Attributes", tests/20-restart-survival "The Single-Tagged Circuit's NAS-Port-Id Has No Trailing Separator" |
| RAD-25 | Service-Type in an Access-Accept: a NAS MUST treat an unknown or unsupported value as though an Access-Reject had been received; in an Access-Request it is a hint | rfc2865 5.6 | done | `accept.go`: Service-Type absent or Framed passes, any other value is a reject; `TestUnsupportedServiceIsARejectWithACounter` |
| RAD-26 | Framed-Protocol MAY be used in Access-Request and Access-Accept; value 1 is PPP | rfc2865 5.7 | done | `accept.go`: Framed-Protocol absent or PPP passes; `request.go` sends PPP for the PPP arms only; `TestUnsupportedServiceIsARejectWithACounter`, `TestAccessRequestPerArm` |
| RAD-27 | Framed-IP-Address in an Access-Accept: 0xFFFFFFFF means the NAS should allow the user to select an address, 0xFFFFFFFE means the NAS should select one from its pool, any other value is the address to configure | rfc2865 5.8 | done | `accept.go`: 0xFFFFFFFE and 0xFFFFFFFF leave the allocator to decide, any other value is the static address; `TestSpecialFramedIpAddressValues` |
| RAD-28 | Framed-IP-Netmask is the netmask to configure for the user; Framed-Route is text "prefix[/len] gateway metric...", a gateway of 0.0.0.0 SHOULD mean the user's address, zero or more per Accept, and MUST NOT affect protocol operation | rfc2865 5.9, 5.22 | done | `accept.go`: Framed-IP-Netmask with an address only, Framed-Route parsed per 5.22 to the entity's framed routes with the session as next hop, installed per research/framed-route.md (FR-7 to FR-9, vbng #369); `TestSpecialFramedIpAddressValues`, `TestFramedRouteParsing` |
| RAD-29 | Filter-Id names a filter list for the user, zero or more per Accept, human readable, MUST NOT affect protocol operation | rfc2865 5.11 | done | `accept.go`: Filter-Id names the service profile when the Veesix VSA is absent, an unknown name refused; `TestAcceptReaderTable`, `TestUnknownPoolOrServiceProfileRefuses`; tests/06-pppoe-radius "Filter-Id Selects The Service Profile When The VSA Is Absent" |
| RAD-30 | State in an Access-Challenge MUST be returned unmodified in the next Access-Request and MUST NOT be interpreted; with Termination-Action RADIUS-Request the NAS MAY send a new Access-Request at termination including State | rfc2865 5.24, 5.29 | done | State is never sent and never read (`request.go`, `accept.go`); `TestAuthenticateReadsTheAcceptAndRefusesRejectAndChallenge` |
| RAD-31 | Class received in an Access-Accept SHOULD be sent unmodified to the accounting server in every Accounting-Request of the session and MUST NOT be interpreted locally | rfc2865 5.25 | done | every Class on the context (`class`) and in every Accounting-Request, never read; `TestAcceptReaderTable`, `TestAccountingRequestAttributes`; tests/06-pppoe-radius "Accounting Start Reached The Server With The Session's Identity" |
| RAD-32 | Vendor-Specific: Vendor-Id is three octets after a zero octet, the string SHOULD be vendor type, vendor length, value triples, several MAY share one attribute; a VSA MUST not affect protocol operation and a client that does not receive a desired VSA SHOULD operate without it | rfc2865 5.26 | done | `request.go` dslForum packs the DSL Forum pair into one Vendor-Specific; `accept.go` veesixProfile reads the Veesix VSA and skips other vendors; `TestDslForumVsaCarriesTheEvidence`, `TestAcceptReaderTable` |
| RAD-33 | Session-Timeout is the maximum seconds of service before termination; Idle-Timeout the maximum consecutive idle seconds; both in Access-Accept or Access-Challenge | rfc2865 5.27, 5.28 | done | Session-Timeout and Idle-Timeout ahead of the profile's on the context, the idle timeout enforced from the active member's reports (`accounting.go` idle); `TestIdleTimeoutEndsTheSessionThroughTheRoutine`; tests/06-pppoe-radius "The Veesix VSA Selects The Service Profile And An Idle Session Ends With Idle-Timeout" |
| RAD-34 | Called-Station-Id and Calling-Station-Id are site-specific strings, UTF-8 recommended, handled as undistinguished octets | rfc2865 5.30, 5.31 | done | Calling-Station-Id the client MAC as lowercase colon text; `TestAccessRequestPerArm` |
| RAD-35 | Proxy-State is added by proxies and MUST be returned unmodified by servers; its content MUST NOT affect the operation of a client | rfc2865 2, 5.33 | done | Proxy-State never sent and never read; `TestReplyMessageAndProxyStateDoNotAffectOperation` |
| RAD-36 | Attribute multiplicity per packet type is the 5.44 table: at most one each of User-Name, User-Password, CHAP-Password, NAS-IP-Address, NAS-Port, Service-Type, Framed-Protocol, Framed-IP-Address, Framed-IP-Netmask, State, Called-Station-Id, Calling-Station-Id, NAS-Identifier, CHAP-Challenge and NAS-Port-Type in a request; zero or more Filter-Id, Framed-Route, Class and Vendor-Specific in an Accept; zero Session-Timeout, Idle-Timeout, Class and Framed-Route in a request | rfc2865 5.44 | done | `request.go` emits each attribute of the table once; `TestAccessRequestPerArm` |
| RAD-37 | For each named user there should be exactly one authentication method; a user that needs several SHOULD use distinct user names | rfc2865 8 | n/a | A policy names one provider and the protocol decides the arm (PAP, CHAP or the IPoE password); no provider checks a RADIUS user against the local store or the reverse (options, "authorization-only RADIUS") |
| RAD-38 | At the start of service delivery the client sends Accounting Start, at the end Accounting Stop; it is recommended that the client continue attempting to send an Accounting-Request until acknowledged, with some form of backoff, and MAY use alternate servers after a number of tries or round robin | rfc2866 2 | done | `provider.go` queue: Start at Commit, Stop at the ending, retried on the group's schedule then the backoff forever, servers in list order; `TestAccountingRetriesForeverWithAcctDelayTime`, `TestEveryServerDeadRefusesWithTheCounter`, `TestFailoverIsANewRequestToTheNextServer` |
| RAD-39 | A server that cannot record the packet MUST NOT send an Accounting-Response; a server that does MUST; the Accounting-Response is matched by Identifier and its Response Authenticator MUST be correct, invalid packets silently discarded; no attributes are required in it | rfc2866 2, 4.1, 4.2 | done | no Accounting-Response is a retry; the Response Authenticator and the Identifier checked (`packet.go` verify); `TestAccountingRetriesForeverWithAcctDelayTime`, `TestStrippedMessageAuthenticatorIsRefusedByDefault` |
| RAD-40 | The accounting Request Authenticator is MD5(Code + Identifier + Length + 16 zero octets + attributes + secret), recomputed whenever the packet changes | rfc2866 3 | done | the codec's accounting Request Authenticator over sixteen zero octets, recomputed per send; `TestAccountingRequestAuthenticator` |
| RAD-41 | An Accounting-Request MUST NOT contain User-Password, CHAP-Password, Reply-Message or State; any attribute valid in an Access-Request or Access-Accept is otherwise valid in it | rfc2866 4.1 | done | `accounting.go`: no User-Password, CHAP-Password, Reply-Message or State; `TestAccountingRequestAttributes` |
| RAD-42 | An Accounting-Request MUST contain NAS-IP-Address or NAS-Identifier and SHOULD contain NAS-Port or NAS-Port-Type unless the NAS does not distinguish ports | rfc2866 4.1, 5.13 note 1 | done | NAS-Identifier always, NAS-Port-Type and NAS-Port-Id in every Accounting-Request; `TestAccountingRequestAttributes` |
| RAD-43 | A Framed-IP-Address in an Accounting-Request MUST be the actual address of the user, the one assigned or negotiated when the Accept carried a special value | rfc2866 4.1 | done | Framed-IP-Address the address bound at Commit (`ipv4_address` on the context); `TestAccountingRequestAttributes`; tests/06-pppoe-radius "Accounting Start Reached The Server With The Session's Identity" |
| RAD-44 | The accounting Identifier MUST change whenever the attributes change and after a valid reply, and MUST stay unchanged for an identical retransmission; updating Acct-Delay-Time changes the content and requires a new Identifier and Request Authenticator | rfc2866 4.1, 5.2 | done | every accounting send is a new packet with its own Identifier and the delay updated; `TestAccountingRetriesForeverWithAcctDelayTime` |
| RAD-45 | Acct-Status-Type is exactly one per request: Start 1, Stop 2, Interim-Update 3, Accounting-On 7, Accounting-Off 8; Accounting-On MAY mark the start of accounting (booting) and Accounting-Off the end (before a scheduled reboot) | rfc2866 5.1, 5.13 | done | `accounting.go` statuses Start 1, Stop 2, Interim-Update 3, Accounting-On 7 once per CP state epoch into journal metadata, Off never; `TestAccountingRequestAttributes`, `TestAccountingOnOncePerEpoch`, `TestAccountingOnReachesTheGroup`; tests/06-pppoe-radius "Accounting-On Went Once At The Fresh Journal And Not On A CP Restart" |
| RAD-46 | Acct-Delay-Time is how many seconds the client has been trying to send this record, so the server can place the event at arrival time minus the delay | rfc2866 5.2 | done | Acct-Delay-Time is now minus the event's instant, per send; `TestAccountingRequestAttributes`, `TestAccountingRetriesForeverWithAcctDelayTime` |
| RAD-47 | Acct-Input-Octets and Acct-Input-Packets count what was received from the port, Acct-Output-Octets and Acct-Output-Packets what was sent to it, Acct-Session-Time the seconds of service; they appear in Stop and, cumulative, in Interim-Update; Acct-Terminate-Cause only in Stop | rfc2866 5.3, 5.4, 5.7 to 5.10; rfc2869 2.1 | done | the four counters as the low 32 bits, both families summed, Acct-Session-Time from `established_at`, in Interim-Update and Stop only; `TestAccountingRequestAttributes`; tests/06-pppoe-radius "An Interim-Update Carries Nonzero Counters Within One Interval" |
| RAD-48 | Every Accounting-Request MUST have an Acct-Session-Id; Start and Stop of one session MUST carry the same one; an Access-Request MAY carry it and then the NAS MUST use that same value in the session's Accounting-Requests; it SHOULD be UTF-8 text | rfc2866 5.5 | done | Acct-Session-Id allocated at Identify on the admission record, in the Access-Request and every Accounting-Request (`accounting_session_id`); `TestStageErrorsAreNamed`, `TestAccountingRequestAttributes`, `TestAccountingLifecycleOnTheSessionContext` |
| RAD-49 | Acct-Authentic MAY say how the user was authenticated (RADIUS 1, Local 2, Remote 3); users delivered service without being authenticated SHOULD NOT generate accounting records | rfc2866 5.6 | done | Acct-Authentic RADIUS or Local from the policy's provider (`provider.go` Plan); ACCEPT_ALL never accounts (osvbng-radius verifier); `TestAcctAuthenticLocalWithoutRadiusAuthentication`, `TestAccountingIsIndependentOfTheProviderExceptAcceptAll` |
| RAD-50 | Acct-Terminate-Cause values: User Request 1, Lost Carrier 2, Lost Service 3, Idle Timeout 4, Session Timeout 5, Admin Reset 6, Admin Reboot 7, Port Error 8, NAS Error 9, NAS Request 10, NAS Reboot 11, Port Unneeded 12, Port Preempted 13, Port Suspended 14, Service Unavailable 15, Callback 16, User Error 17, Host Request 18 | rfc2866 5.10 | done | the one TerminateCause on the context sent as Acct-Terminate-Cause; `TestTerminateCausePerTrigger`, `TestTerminateCauseRidesEveryEnding`, `TestAccountingRequestAttributes`; tests/06-pppoe-radius "The Client's Terminate-Request Ends The Session With A Stop Carrying The Final Counters" |
| RAD-51 | Acct-Multi-Session-Id links related sessions and Acct-Link-Count counts the links of a multilink session | rfc2866 5.11, 5.12 | n/a | No multilink and no related sessions at step 4 (options, Acct-Multi-Session-Id) |
| RAD-52 | Accounting-Request multiplicity is the 5.13 table: exactly one Acct-Status-Type and Acct-Session-Id; at most one of Acct-Delay-Time, the four counters, Acct-Authentic, Acct-Session-Time, Acct-Terminate-Cause, NAS-Port-Type, User-Name, NAS-IP-Address, NAS-Identifier, Framed-IP-Address, Framed-IP-Netmask, Service-Type, Framed-Protocol, Called-Station-Id and Calling-Station-Id; zero or more Class, Framed-Route and Vendor-Specific; an Accounting-Response carries nothing but Proxy-State and possibly Vendor-Specific | rfc2866 5.13 | done | `accounting.go` emits each attribute once per the 5.13 table; `TestAccountingRequestAttributes` |
| RAD-53 | Acct-Interim-Interval in an Access-Accept is the interval in seconds between interim messages; a value configured locally on the NAS MUST override the Access-Accept's | rfc2869 2.1, 5.16 | done | the service profile's `acct-interim-interval` over the Accept's (`provider.go` Plan); `TestAcctAuthenticLocalWithoutRadiusAuthentication`; tests/06-pppoe-radius "The Context Captured The Accept And The Local Interim Override" |
| RAD-54 | All information in an interim message is cumulative since the beginning of the session; an Interim-Update carries all the attributes of a Stop except Acct-Terminate-Cause | rfc2869 2.1 | done | cumulative totals from the baseline (`pipeline/accounting.go` total), every Stop attribute but the cause in an Interim-Update; an interim due during a switchover's fold waits for it and the Stop after a switch back folds the old contributor's final report (vbng #192); `TestAccountingRequestAttributes`, `TestBaselineFoldsAcrossSwitchoverAndReset`, `TestInterimDueDuringASwitchoverWaitsForTheFold`, `TestStopAfterASwitchBackTakesTheContributorsFinalReport`; tests/13-radius-switchover "The Baseline Folds up1's Forwarding When up2 Reports", "The Stop After A Switchover Reports Both Members' Forwarding" |
| RAD-55 | A NAS MUST ensure that only a single generation of an interim message for a given session is in the retransmission queue at any time | rfc2869 2.1 | done | one interim generation per session in the queue, the newer replacing the waiting one; an interim due unsettled stays due and keeps its cadence rather than queueing a second (vbng #192); `TestOneInterimGenerationInFlight`, `TestInterimDueDuringASwitchoverWaitsForTheFold` |
| RAD-56 | A NAS MAY add a random delay between the interim messages of separate sessions so they do not all fire at once | rfc2869 2.1 | done | the first interim at the interval plus up to 10 percent, then every interval (`pipeline/accounting.go` newClocks); `TestInterimFromTheCoresTimer` |
| RAD-57 | Acct-Interim-Interval MUST NOT be smaller than 60 and SHOULD NOT be smaller than 600 | rfc2869 5.16 | done | the Accept's value below 60 floored with a counter (`accept.go`), the leaf's range 60..max; `TestInterimIntervalPrecedenceAndFloor`, `TestDefaultsRangesAndImpactAreTheSpecs` |
| RAD-58 | Acct-Input-Gigawords and Acct-Output-Gigawords are the number of times the 32-bit octet counters wrapped, in Stop or Interim-Update only | rfc2869 5.1, 5.2 | done | the gigawords always present as the high 32 bits; `TestGigawordsSplit`, `TestAccountingRequestAttributes` |
| RAD-59 | Event-Timestamp records the time of the event on the NAS in seconds since the epoch; at most one per Accounting-Request, none in an Access-Request | rfc2869 5.3, 5.19 | done | Event-Timestamp once per Accounting-Request with the event's instant, none in an Access-Request; `TestAccountingRequestAttributes`, `TestAccessRequestPerArm` |
| RAD-60 | Message-Authenticator (80) MAY be used in any Access-Request and MUST be used with EAP-Message; it is HMAC-MD5 over the whole packet with the attribute's own 16 octets taken as zero, keyed by the secret; in a reply the Request Authenticator of the request stands in the Authenticator field for the computation; a client receiving an Access-Accept, Access-Reject or Access-Challenge carrying one MUST calculate it and silently discard the packet on mismatch | rfc2869 5.14 | done | `packet.go` sign and verify: Message-Authenticator computed last over every Access-Request and Status-Server, verified in every reply that carries one, a stripped one refused under `require-message-authenticator`; `TestMessageAuthenticatorComputedAndVerified`, `TestStrippedMessageAuthenticatorIsRefusedByDefault` |
| RAD-61 | An Access-Request with none of User-Password, CHAP-Password, ARAP-Password or EAP-Message SHOULD contain a Message-Authenticator and MUST NOT contain more than one of those four | rfc2869 5.19 note 1 | done | Message-Authenticator rides every Access-Request and exactly one password attribute does; `TestAccessRequestPerArm` |
| RAD-62 | Framed-Pool names the pool that SHOULD be used to assign the user's address; a NAS without multiple pools should ignore it | rfc2869 5.18 | done | Framed-Pool names the pool ahead of the profile's, an unknown name refused; `TestAcceptReaderTable`, `TestUnknownPoolOrServiceProfileRefuses`; tests/06-pppoe-radius "A CHAP Subscriber Is Accepted By RADIUS Through The Second Server" |
| RAD-63 | A Status-Server packet carries an Access-Request style random Authenticator, MUST include Message-Authenticator, MAY carry NAS-Identifier and one of NAS-IP-Address or NAS-IPv6-Address and SHOULD carry nothing else; it MUST NOT be retransmitted (a new Identifier and Authenticator each time); its Identifier MUST be unique across the source port's outstanding requests; the client validates the Response Authenticator and accepts an Access-Accept on the authentication port or an Accounting-Response on the accounting port; generation SHOULD be configurable globally and per server and default to disabled; a watchdog timer SHOULD drive it | rfc5997 3, 4.1 | done | `transport.go` probe: a Status-Server with a fresh Identifier and Authenticator, Message-Authenticator and the NAS identity, never retransmitted, back in rotation on a valid reply, off by default; `TestDeadTimeWithAndWithoutStatusServer`, `TestNasIdentifierAlwaysAndNasIpAddressWithSource` |
| RAD-64 | The DSL Forum VSA is Vendor-Specific with Vendor-Id 3561 and sub-attributes packed as vendor type, vendor length, value; Agent-Circuit-Id (1) and Agent-Remote-Id (2) are strings of at most 63 octets (Vendor-Length at most 65) that MAY appear once each in an Access-Request and an Accounting-Request and never in an Accept, Reject or Challenge | rfc4679 3.1, 3.2, 3.3.1, 3.3.2, 4 | done | `request.go` dslForum: Agent-Circuit-Id 1 and Agent-Remote-Id 2 under vendor 3561, at most 63 octets each, in every Access-Request and Accounting-Request; `TestDslForumVsaCarriesTheEvidence`, `TestAccountingRequestAttributes` |
| RAD-65 | The DSL line attributes (Actual-Data-Rate-Upstream 129 to Actual-Interleaving-Delay-Downstream 142, Access-Loop-Encapsulation 144, IWF-Session 254) MAY appear once each in an Accounting-Request, and 129, 130, 144 and 254 also in an Access-Request | rfc4679 3.3.3 to 3.3.18, 4 | deferred | No access-line evidence beyond circuit id and remote id exists on the Evidence struct (pipeline.go:166-169); the line attributes land with the frontend that parses the TR-101 line sub-options, as one Evidence block and one row each in the attribute table |
| RAD-66 | Tunnel attributes carry a Tag octet: 0x01 to 0x1F groups the attributes of one tunnel, 0x00 means unused, and for the string-valued attributes a value above 0x1F is the first octet of the string; attributes of one tunnel SHOULD share a tag and alternatives SHOULD each carry a Tunnel-Preference | rfc2868 3, 3.1 to 3.10 | done | internal/cp/aaa/radius `tunnel.go`: one set per Tag 0x01 to 0x1F, the untagged attributes a set of their own, a first string octet above 0x1F the string's; Tag 0 on everything sent (ADR 0074 point 2); `TestTunnelAttributesWithOneTagAreOneSet`, `TestAFirstOctetAbove0x1FIsTheStringsFirstOctet`, `TestUntaggedAttributesAreASetOfTheirOwn`, `TestEveryTunnelAttributeWeSendHasTagZero`; tests/47-l2tp-radius "Two Tags In One Accept Are Two Tunnel Sets" (vbng #562) |
| RAD-67 | A tunnel initiator receiving an Access-Accept whose Tunnel-Types are all unknown or unsupported MUST behave as though an Access-Reject had been received; Tunnel-Type 3 is L2TP, Tunnel-Medium-Type 1 is IPv4 | rfc2868 3.1, 3.2 | done | internal/cp/aaa/radius `tunnel.go`: a set is usable when its Tunnel-Type has a handoff provider; an Accept with tunnel attributes and no usable set is treated as a reject, and a tunnel terminator rejects only when no Tunnel-Type is the protocol in use (ADR 0074 points 3 and 4, amendment point 13); `TestUsableSetNeedsATunnelTypeWithAProvider`, `TestAnAcceptWithNoUsableSetIsAReject`, `TestATerminatorAcceptsTheProtocolInUseAndIgnoresTheTunnel`; tests/47-l2tp-radius "An Accept With No Usable Set Is A Reject" (vbng #562) |
| RAD-68 | Tunnel-Server-Endpoint MUST be in the Accept if a tunnel is desired, Tunnel-Client-Endpoint and Tunnel-Server-Endpoint SHOULD be in the Start and Stop of a tunneled session; dotted-decimal MUST be supported and FQDN SHOULD | rfc2868 3.3, 3.4 | done | internal/cp/aaa/radius `tunnel.go`: a set needs a Tunnel-Server-Endpoint in dotted-decimal or IPv6 text form, the FQDN a recorded gap dropped by name; both endpoints in every record of a tunnelled session; `TestASetWithoutAServerEndpointIsDroppedAndCounted`, `TestAnFqdnServerEndpointDropsTheSet`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`; tests/47-l2tp-radius "The Accounting Start And Stop Carry The Tunnel Attributes" (vbng #562) |
| RAD-69 | Tunnel-Password appears only in an Access-Accept, hidden with a two-octet salt whose most significant bit MUST be set and which MUST be unique within the packet, b(1) = MD5(S + R + A); it SHOULD NOT be returned to a client whose request carried no verified Message-Authenticator | rfc2868 3.5, 5 | done | internal/cp/aaa/radius `tunnel.go`: Tunnel-Password decoded with the answering server's secret and the Request Authenticator of the request it answered, a bad salt or Data-Length drops the set; used whenever the reply was accepted under `require-message-authenticator` (ADR 0074 point 6); `TestTunnelPasswordDecodesWithTheSecretAndTheRequestAuthenticator`, `TestATunnelPasswordThatDoesNotDecodeDropsItsSet`, `TestAuthenticateDecodesTheTunnelPasswordOfTheReply`; tests/47-l2tp-radius "Tunnel-Password Authenticates The Tunnel" (vbng #562) |
| RAD-70 | Tunnel-Private-Group-ID, Tunnel-Assignment-ID (a session without the attribute MUST NOT be assigned to a named tunnel), Tunnel-Preference (lowest value most preferred), Tunnel-Client-Auth-ID and Tunnel-Server-Auth-ID (MUST be in the Accept when a non-default name is desired, SHOULD be in Start and Stop) | rfc2868 3.6 to 3.10 | done | internal/cp/aaa/radius `tunnel.go` decodes Private-Group-ID, Assignment-ID, Preference and both Auth-IDs into the set; sorted by preference, lowest first; the Auth-IDs and the rest in Start and Stop when held (ADR 0074 points 5, 7 and 10); `TestSetsAreSortedByPreferenceWithAbsentLast`, `TestAccountingRecordsCarryTheTunnelAttributesWhenHeld`; tests/47-l2tp-radius "The Tunnel Set From The Accept Is Tried In Preference Order", "Tunnel-Client-Auth-ID Is The Host Name Of The SCCRQ", "A Tunnel-Server-Auth-ID Mismatch Is A Failed Tunnel Authentication" (vbng #562) |
| RAD-71 | NAS-IPv6-Address and NAS-IP-Address MAY both be absent only if NAS-Identifier is present | rfc3162 2.1 | deferred | step 6 dhcpv6 (NAS-Identifier is always sent, so the rule holds by construction) |
| RAD-72 | Framed-Interface-Id MUST be sent as a hint in the Access-Request when the IPv6CP Interface-Identifier option was negotiated; Framed-IPv6-Prefix carries a zero reserved octet and a prefix length of at most 128 and may repeat; Framed-IPv6-Route is text like Framed-Route; Framed-IPv6-Pool MUST be ignored by a NAS without multiple prefix pools | rfc3162 2.2, 2.3, 2.5, 2.6 | done | `TestAcceptReadsTheIPv6Attributes` (Framed-IPv6-Prefix below /128 as the SLAAC prefix, Framed-IPv6-Pool as the SLAAC pool against the pd-pools, rfc6911 2.1 and 2.4; research/pppoe.md PP-108, PP-109), `TestFramedInterfaceIdIsTheNakSuggestion`, `TestAccessRequestPerArm` (no Framed-Interface-Id hint: a PPPoE Access-Request leaves before IPv6CP, PP-107); Framed-IPv6-Route parsed and installed per research/framed-route.md FR-5 (vbng #369) |
| RAD-73 | Delegated-IPv6-Prefix (123) may appear zero or more times in an Accept and an Accounting-Request, MUST NOT appear in other packets, and bits beyond the prefix length MUST be zero | rfc4818 3, 4 | done | `TestAcceptReadsTheIPv6Attributes`, `TestAccountingCarriesTheIPv6Addresses` (Delegated-IPv6-Prefix on every accounting record of a session holding one, none otherwise); tests/06 "The Client's Terminate-Request Ends The Session With A Stop Carrying The Final Counters" |
| RAD-74 | Framed-IPv6-Address (168) and DNS-Server-IPv6-Address (169) may repeat, the DNS addresses copied in the order received; Delegated-IPv6-Prefix-Pool (171) and Stateful-IPv6-Address-Pool (172) MUST be ignored by a NAS without such pools | rfc6911 3.1 to 3.6 | done | `TestAcceptReadsTheIPv6Attributes` (Framed-IPv6-Address, DNS-Server-IPv6-Address in order, Delegated-IPv6-Prefix-Pool and Stateful-IPv6-Address-Pool against the pools the CP holds), `TestAccountingCarriesTheIPv6Addresses`; tests/06 "RADIUS Assigns The SLAAC And Delegated Prefixes By Attribute", tests/11 |
| RAD-75 | Disconnect-Request and CoA-Request arrive on UDP 3799 with an Authenticator computed as for an Accounting-Request; a retransmission keeps the RA, Identifier and source port; a Disconnect-ACK MAY carry Acct-Terminate-Cause 6 Admin-Reset | rfc5176 2.1, 2.3 | n/a | carried over to research/coa-disconnect.md as DA-1, DA-4 and DA-23 |
| RAD-76 | Every attribute of a CoA-Request or Disconnect-Request MUST be treated as mandatory; an unsupported attribute or value draws a NAK with Error-Cause 401 or 407; changes MUST be atomic across every matched session; a NAS that cannot apply one request to several sessions MUST NAK with 508; a Disconnect-Request MUST contain only NAS and session identification attributes else a NAK with 401; the identification attributes MUST match at least one session else NAK (503) | rfc5176 2.3, 3, 3.5 | n/a | carried over to research/coa-disconnect.md as DA-15 to DA-18 |
| RAD-77 | A NAS implementing CoA SHOULD send Acct-Session-Id or Acct-Multi-Session-Id within the Access-Request so the dynamic authorization client can target the session; User-Name SHOULD be in the requests; Error-Cause values 201, 202, 401 to 407, 501 to 508 | rfc5176 3, 3.5 | n/a | carried over to research/coa-disconnect.md as DA-28 and DA-30 |
| RAD-78 | The CP MUST be able to query the UP for a session's statistics (R-95), utilize queries and periodic reports for accounting (R-96, R-99) and acknowledge periodic reports (R-98); it MAY use the periodic report as the trigger for a periodic accounting report (R-99); the push period is per session and the pull is the StatsQuery | TR-459 4.5.46, R-95 to R-99; reports.proto:34-50 | done | the UP pushes SessionStatsReport on `stats_interval_seconds` and answers StatsQuery (`agent.go`), the server publishes them on the bus, the core queries a member whose push did not come; `TestStatsPushQueryAndFinalReport`, `TestSessionEventsAndStatsReportsArePublished`, `TestInterimFromTheCoresTimer` |
| RAD-79 | Upon completion of the session deletion procedure, if accounting is enabled, the CP MUST generate the AAA Accounting Stop for the deleted session (R-100) and its counters SHOULD be aligned with the latest statistics available to the CP (R-101); the UP includes the final statistics in its response to the deletion | TR-459 4.5.46, R-100, R-101; reports.proto:34-37 (final=true before the deletion's EntityStatus) | done | the Stop after the active member's final report with its counters, and the old contributor's final after a switchover whose fold has not run, the baseline after the bound (`pipeline/accounting.go`); `TestAccountingLifecycleOnTheSessionContext`, `TestStopFromTheBaselineAfterTenSeconds`, `TestRestoreResumesStopPending`, `TestStopAfterASwitchBackTakesTheContributorsFinalReport`; tests/06-pppoe-radius "The Client's Terminate-Request Ends The Session With A Stop Carrying The Final Counters" |
| RAD-80 | The SCi reports IPv4, IPv6 or both statistics (R-38 to R-40) and SHOULD let the CP say which (R-37); a backup UP allocates accounting resources exactly as if it were active | TR-459 R-37 to R-40, 4.4.1; reports.proto:19-32 (both families always) | done | both families summed in every total; a backup member's reports kept as last seen; `TestBaselineFoldsAcrossSwitchoverAndReset`, `TestCounterArithmetic` |
| RAD-81 | The Start and Stop of one session MUST carry the same Acct-Session-Id, and the Stop is generated at the end of service delivery, upon completion of the session deletion procedure, never before: a resilient session whose active member died is not deleted (R-174), so it keeps its Acct-Session-Id, its Acct-Session-Time runs on from `established_at`, and no Stop and no second Start leaves at the promotion (appendix, the dead member) | rfc2866 2, 5.5, 5.7; TR-459 R-100, R-132 | done | the promotion is a configuration generation the pipeline sees through the placement view, no accounting path listens to UpLost (`promote.go`, `accounting.go`); tests/30-radius-failover "No Start Stop Or Access-Request Leaves For A Live Session Across The Death", "Each Stop Counts What The Subscriber Sent Through Every Member" (one Start and one Stop per Acct-Session-Id); tests/20-restart-survival "The Active Member Stopped Dead Promotes up1 And Returns Backup" |
| RAD-82 | All information in an interim is cumulative since the beginning of the session: the first interim after a promotion on member loss is never below the last one before it and counts the dead member's forwarding up to its last push (the fold at `foldBound` without an answer, the StatsQuery having no association to go through) plus the new active's since it became the contributor; what the dead member forwarded after its last push is lost, at most one push period | rfc2869 2.1; TR-459 R-99, R-101; ADR 0033 point 7 and amendment 2026-11-15 | done | `foldWithoutAssociation` (`pipeline/accounting.go`) folds the dead member's last push at the new active's first report, counted `baseline-folds-no-association`; `TestFoldAtOnceWhenTheOldActiveHasNoAssociation`, `TestBaselineFoldsAcrossSwitchoverAndReset`; tests/30-radius-failover "The Interims Continue From up2 With up1's Last Report Folded At Once" (five folds at once, none at the bound, no query failed, the interims within the 10 s allowance) |
| RAD-83 | Acct-Interim-Interval is the number of seconds between interim updates and MUST NOT be smaller than 60; the CP MAY use a periodic statistics report as the trigger of a periodic accounting report: a record at the promotion is an interim off the interval and none is sent (ADR 0033 amendment of 2026-11-15 point 3): the new active's first report folds and triggers nothing, and the next interim on the cadence is the first to count both members | rfc2869 2.1, 5.16; TR-459 R-99; ADR 0033 amendment 2026-11-15 | done | the fold sends and schedules nothing, `nextInterimAt` is the one interim clock (`pipeline/accounting.go`); `TestInterimDueDuringASwitchoverWaitsForTheFold`; tests/30-radius-failover "The Interims Continue From up2 With up1's Last Report Folded At Once" (no Interim-Update with an Event-Timestamp between the kill and the promotion) |
| RAD-84 | Upon completion of the session deletion procedure the CP MUST generate the Accounting Stop (R-100) with counters aligned to the latest statistics available to it (R-101): a session ending while its active member has no association sends the Stop at once from what the core holds; one ending while that member is associated but silent sends it at the 10 s bound; one ending after the promotion follows the new active's final report with the dead member's last push folded at once (`baseline-folds-no-association`, ADR 0033 amendment of 2026-11-15 point 4), the dead member never awaited | TR-459 R-100, R-101; rfc2866 5.3, 5.4, 5.7 to 5.9; ADR 0033 point 5 and amendment 2026-11-15 | done | `beginStop` and `completeStop` (`pipeline/accounting.go`); `TestStopFromTheBaselineAfterTenSeconds`, `TestAccountingLifecycleOnTheSessionContext`, `TestStopAfterASwitchBackTakesTheContributorsFinalReport`; tests/30-radius-failover "A Session Ending While Its Member Is Dead With Nobody To Promote To Stops At Once And Is Never Idled Out" (the Stop within 15 s with Admin-Reset, `stops-from-baseline-no-report` moved by one), "Each Stop Counts What The Subscriber Sent Through Every Member" |
| RAD-85 | Acct-Terminate-Cause says how the session was terminated and Lost Service is "service can no longer be provided": a resilient session whose member died and whose group was promoted is not terminated and carries no cause; a session whose member died with nobody promoted to is never idled out on the dead member's watermark (the verdict is withheld while the contributor has no association, ADR 0033 amendment of 2026-11-15 point 5) and one ended there by its own trigger carries that trigger's cause, the Stop at once from what the core holds | rfc2866 5.10; ADR 0032 point 3; ADR 0033 amendment 2026-11-15 | done | `idle` (`pipeline/accounting.go`) withholds the verdict while the contributor has no association, counted `idle-verdicts-withheld`; `TestIdleVerdictWithheldWhileTheContributorHasNoAssociation`, `TestTerminateCausePerTrigger`; tests/30-radius-failover "A Session Ending While Its Member Is Dead With Nobody To Promote To Stops At Once And Is Never Idled Out" (DEV-1's Idle-Timeout of 30 s passes with no Stop) |
| RAD-86 | Framed-Pool names the pool the address SHOULD be assigned from and Framed-IP-Address in an Accounting-Request MUST be the actual address of the user: the Accept's pool address is the session's on every member (R-132), stays through a failure-driven promotion and a CP-managed move back, and is the Framed-IP-Address of every interim and the Stop after them | rfc2869 5.18; rfc2866 4.1; TR-459 R-132 | done | the Accept's pool is bound at Commit and the session projected to every member (ADR 0033 point 2, RAD-43); tests/30-radius-failover "Five RADIUS Subscribers Come Online Through up1 With The Accept's Pool On Both Members", "The Active Member Stopped Dead Promotes up2 On Its Missed Heartbeats", "up1 Boots With Its Disk And Returns Backup With Every Session", "Switchover Back To up1 Over gNMI Sends No RADIUS Packet And Keeps The Addresses" (the same five radius-pool addresses under the virtual MAC on every member through every move); tests/13-radius-switchover "A RADIUS Subscriber Comes Online Through up1 With The Accept's Pool On Both Members" |
| RAD-87 | The DBNG MUST advertise prefixes so that traffic is attracted to the currently active UP (R-135), and a crashed active member is detected by the CP through the heartbeat (4.5.47.4 note): the Accept's pool prefix rides the group as a SrgPrefix, and the core's best path for it follows a promotion on member loss within the declaration time plus the render, as it follows a CP-managed move (RT-3, tests/13) | TR-459 R-135, 4.4.5 trigger 2, 4.5.47.4; ADR 0046 point 2 | done | the RADIUS pool a SrgPrefix with the active and backup policies (ADR 0038 point 5), the promotion a configuration generation the routing reconciler renders; tests/30-radius-failover "The Core Routes The RADIUS Pool To The Active Member", "The Active Member Stopped Dead Promotes up2 On Its Missed Heartbeats" (the core's best path from up2's loopback within 30 s), "Switchover Back To up1 Over gNMI Sends No RADIUS Packet And Keeps The Addresses"; tests/13-radius-switchover "The Core Routes The RADIUS Pool To The Active Member" |

## Options the spec leaves open, and the choice

- **The library (candidate ADR).** v0 used layeh.com/radius for the
  packet codec and nothing else: its transport was v0's own
  (transport.go:35-268). The library at the pinned version gives the
  packet encode and parse with the Length checks of RAD-11
  (packet.go:45-68), the Response Authenticator computation and
  check (packet.go:92-119, 147-159, RAD-13, RAD-39), the accounting
  Request Authenticator over 16 zero octets (packet.go:105-107,
  RAD-40), the User-Password hiding (attribute.go NewUserPassword,
  RAD-22), a random Identifier and Authenticator per packet
  (packet.go:28-41, RAD-12) and generated accessors for rfc2865,
  2866, 2868, 2869, 3162, 4679, 4818, 5176 and 6911 and the Microsoft
  vendor dictionary (the module's rfc* and vendors/ directories). It
  does not compute or verify Message-Authenticator (the rfc2869
  dictionary names it as octets, dictionary.rfc2869:25, and no HMAC
  helper exists outside the generated getters), and its Client dials
  a fresh socket per exchange and retries the same bytes at a fixed
  interval with no failover and no Identifier management
  (client.go:46-129), which is why v0 bypassed it. License: Mozilla
  Public License 2.0 (LICENSE in the module cache); section 3.3 lets
  a Larger Work (1.7: a combination with material that is not
  Covered Software) be distributed under terms of our choice as long
  as the library's own files stay under the MPL, which an unmodified
  dependency does. Ours: layeh.com/radius for the codec (packet,
  attributes, dictionaries, password hiding, the Response
  Authenticator), and our own transport (identifier space,
  retransmit, failover, dead time, Message-Authenticator with
  crypto/hmac over crypto/md5, the source address), which is where
  every rule in the ledger lives and what the unit tests exercise.
  The alternative, a codec of our own, is about four hundred lines
  from rfc2865 section 3 and 5 and buys independence from a
  single-maintainer module; it is not taken because the codec is the
  part the library gets right and the part we would write from the
  same text. Decided with Brandon (2026-10-18): layeh for the codec,
  our own transport; an ADR records it (Decisions, 1).
- **The Access-Request per protocol (RAD-6, RAD-7, RAD-15, RAD-21,
  RAD-61).** One table, the frontend's credentials arm deciding the
  password attribute and the protocol identity deciding the hints:

  | Attribute | IPoE (DHCPv4) | PPPoE PAP | PPPoE CHAP | Source |
  | --- | --- | --- | --- | --- |
  | User-Name (1) | the policy's username-format | the PAP Peer-ID | the CHAP Name | Service.Authenticate (service.go:125-152); for PPP the frontend's Peer-ID or Name replaces the format's product (PP-70, PP-76), see the seam |
  | User-Password (2) | the policy's `password` template, hidden (RAD-22) | the PAP password, hidden | - | the credentials arm |
  | CHAP-Password (3) | - | - | Ident plus the 16-octet Response | the credentials arm |
  | CHAP-Challenge (60) | - | - | the 16-octet Challenge the frontend generated | the credentials arm; always sent as the attribute, never folded into the RA (below) |
  | Message-Authenticator (80) | always | always | always | computed last over the finished packet |
  | NAS-Identifier (32) | the server group's `nas-identifier` | same | same | mandatory leaf, no default (below) |
  | NAS-IP-Address (4) | the server's `source-address` when set, else absent | same | same | RAD-15 is met by NAS-Identifier alone |
  | NAS-Port-Type (61) | the policy's `nas-port-type`, default Ethernet (15) | same | same | rfc2865 5.41 |
  | NAS-Port-Id (87) | the policy's `nas-port-id-format`, default `$circuit$:$svlan$.$cvlan$` | same | same | RAD-24, rule 5 (below) |
  | Service-Type (6) | Framed (2) | Framed (2) | Framed (2) | rfc2865 5.6 |
  | Framed-Protocol (7) | absent | PPP (1) | PPP (1) | rfc2865 5.7 lists no value for Ethernet or IPoE; a hint the server may ignore |
  | Calling-Station-Id (31) | the client MAC | the Host MAC | the Host MAC | lowercase, colon separated (below) |
  | Acct-Session-Id (44) | allocated at admission | same | same | RAD-48, RAD-77 (below) |
  | Vendor-Specific 3561 (26) | Agent-Circuit-Id 1 and Agent-Remote-Id 2 when the Evidence has them | same | same | RAD-64 |

  Nothing else: no NAS-Port (a 32-bit number has no meaning that
  survives a switchover, rule 5, and NAS-Port-Id satisfies RAD-24),
  no Called-Station-Id (v0 put the circuit id there,
  provider.go:391-393; rfc2865 5.30 is the number the user called
  and rfc4679 3.3.1 is the home of the circuit id), no
  Event-Timestamp (v0 sent it, provider.go:407-408; the rfc2869 5.19
  table has no Access-Request column entry for it, RAD-59), no
  Framed-IP-Address or Framed-Pool hints at step 4 (the allocator
  decides after the Accept). Which arm the request carries is the
  frontend's: the ipoe frontend passes no credential and the
  provider fills User-Password from the policy's template; the pppoe
  frontend passes PAP or CHAP (research/pppoe.md, "CHAP and PAP
  verification against the providers") and the provider never
  touches the policy's password.
- **The IPoE password (RAD-15).** DHCP has no credential and rfc2865
  4.1 admits no Access-Request without User-Password, CHAP-Password
  or State. v0 sent the policy's `password` template, hidden, and
  sent no User-Password at all when the leaf was unset
  (docs/configuration/aaa.md:18, 27-39; internal/ipoe/dhcpv4.go:
  352-354), which is a non-compliant packet FreeRADIUS answers
  anyway (rlm_pap NOOPs without a User-Password, rlm_pap.c:543-545,
  and `Auth-Type := Accept` in the suite 16, 23 and 29 fixtures
  needs no password). Ours: the policy's radius container carries
  `password`, a template over the username-format variables (the
  same verifier), and an IPoE admission under a RADIUS policy whose
  template is unset or expands to nothing is refused with a counter
  (rule 8a: no packet the spec forbids leaves the CP, and no
  invented placeholder). The suite 05 fixture (`DEFAULT
  Cleartext-Password := "secret"`, tests/05-ipoe-radius/config/
  freeradius/authorize) is the shape operators run; `$remote-id$`
  per-line passwords are the same leaf. Message-Authenticator rides
  the request regardless, so the SHOULD of RAD-61 is moot.
- **NAS-Identifier and NAS-IP-Address (RAD-3, RAD-15, RAD-23).** The
  CP's identity to the server is the secret selected by the socket's
  source address (RAD-3); NAS-Identifier is the name the server
  logs and keys sessions by. Rule 5 says the CP's identity is not a
  UP's address, and a CP pod's address is not stable across a CP
  failover either, so NAS-IP-Address cannot be the identity. Ours:
  NAS-Identifier always, from a mandatory `nas-identifier` leaf of
  the server group with no default (v0 defaulted to "osvbng",
  pkg/config/default.go:127, a name every v0 deployment then shared
  with every other); NAS-IP-Address only when the server's
  `source-address` is configured, carrying exactly that address
  (then it is true and useful for a server that keys on it, and
  absent it is not invented). research/pppoe.md made the PPPoE
  AC-Name a mandatory profile leaf and noted it as the NAS identity
  RADIUS sees; a BNG with several pppoe profiles has one NAS
  identity, so the two stay separate leaves and the AC-Name is not
  reused. Decided with Brandon (2026-10-18, Decisions, 2); the
  pppoe note's sentence now points here.
- **NAS-Port-Id, NAS-Port-Type, Calling-Station-Id (RAD-24, RAD-34,
  rule 5).** v0's NAS-Port was the access sub-interface's
  sw_if_index (provider.go:380-382, accounting.go:378-380) and its
  NAS-Port-Id default `{interface}:{svlan}.{cvlan}` carried the VPP
  interface name (config.go:30; auth-radius.md "NAS-Port-Id
  format"): both node-local, both different on the other member of
  a group. Ours: NAS-Port-Id from a `nas-port-id-format` template on
  the policy's radius container with the username-format variables
  plus `$circuit$` (the operator's circuit id, the arrival tags being
  `$svlan$` and `$cvlan$` as the username format already has them,
  service.go:158-184), default `$circuit$:$svlan$.$cvlan$`; the same
  value in every Accounting-Request of the session (captured on the
  session context, never re-rendered). NAS-Port-Type from a
  `nas-port-type` leaf on the same container, a uint32 whose
  documented values are rfc2865 5.41's list, default 15 (Ethernet);
  v0 defaulted to Virtual (5) and mapped the vendor names PPPoA to
  PPPoEoQinQ (30 to 34) that come from the IANA registry, which is
  not in the corpus (provider.go:543-594): the leaf admits any
  number so an operator may set 33 for PPPoEoVLAN, and the note does
  not cite a value it has not read. Calling-Station-Id is the client
  MAC as lowercase colon-separated text, the form v0 sent
  (net.HardwareAddr.String(), provider.go:372-374) and our logs and
  bngblaster's reports use; not a leaf (rule 1; a format leaf is one
  request away if a server needs `aabb.ccdd.eeff`).
- **Template separators (#295, Decision 9).** rfc2869 5.17 says only
  that NAS-Port-Id is UTF-8 text naming the port; the format is ours.
  The first rendering wrote every literal, so the default rendered
  `ac-solo:300.` on a single-tagged circuit and `ac-x:.` on an
  untagged one, an empty C-VLAN field for a server that splits on the
  separators (found by tests/20). v0 rendered an absent tag as 0
  (`eth0:300.0`, provider.go:525-531), which claims VLAN 0. No one
  template serves all three circuit shapes, so the rule lives in the
  shared renderer (aaa.Expand) for every template in the tree
  (username-format, password, nas-port-id-format): text between two
  variables is a separator, written only when a variable before it
  already rendered a value and the variable after it renders one;
  text before the first variable and after the last is always kept.
  The default stays `$circuit$:$svlan$.$cvlan$` and renders `ac-x`,
  `ac-x:300` and `ac-x:100.7`; an empty middle variable collapses
  with the separator after it (`$a$-$b$_$c$` is `a_c`). An operator's
  username-format follows the same rule, so `$svlan$.$cvlan$` on a
  single-tagged circuit is `300`, never `300.`. The DHCP option-82
  and DHCPv6 relay option formats in internal/cp/ipoe follow the
  same rule since vbng #316: the mechanics (Check, Expand) moved to
  internal/cp/template and each owner keeps its own variable set, so
  ipoe never sees aaa's (rule 6; Brandon, 2026-11-02).
- **CircuitID and RemoteID: the DSL Forum VSAs (RAD-64).** The
  Evidence struct carries the access node's circuit id and remote id
  from option 82 or the PPPoE vendor tag (pipeline.go:166-169;
  research/pppoe.md PP-27). rfc4679 3.3.1 and 3.3.2 define exactly
  these as Agent-Circuit-Id and Agent-Remote-Id under vendor 3561,
  one each, in Access-Request and Accounting-Request, and FreeRADIUS
  ships the dictionary (share/dictionary.rfc4679: ADSL-Forum 3561,
  ADSL-Agent-Circuit-Id 1, ADSL-Agent-Remote-Id 2). Ours: sent as
  one Vendor-Specific attribute with both sub-attributes when both
  are present, one when one is, none when none (RAD-20, no empty
  strings), in every Access-Request and Accounting-Request, each
  truncated at 63 octets with a counter (the Vendor-Length bound).
  v0 sent them only through an operator-written `request_mappings`
  entry (auth-radius.md "Request Mappings") and put the circuit id
  in Called-Station-Id by default. No custom mapping machinery at
  step 4 (v0's three tiers, defaults.go:267-368, were the escape
  hatch for attributes the code did not name; ours names them).
  Amended by ADR 0123 (2026-12-20, osvbng #833): an operator whose
  RADIUS already speaks another vendor's attributes selects an
  attribute map on the server group (research/radius-attribute-maps.md);
  the native table is unchanged and still read first.
- **Message-Authenticator, BlastRADIUS (RAD-60, RAD-61).** CVE-2024-
  3596 is the reason FreeRADIUS 3.2.5 added
  `require_message_authenticator` and `limit_proxy_state`
  (doc/ChangeLog:101-107): a client that sends Message-Authenticator
  in every Access-Request cannot have its request altered in flight,
  and clients.conf:150-156 names updating every server and setting
  the flag to yes as "the number one way to protect yourself". The
  3.2.7 default is `auto` (radiusd.conf.in:723), which flips to yes
  for a client on its first packet that carries Message-
  Authenticator without EAP-Message and does not persist across a
  restart (radiusd.conf.in:688-722); the server also always puts
  Message-Authenticator first in every reply to an Access-Request
  (src/lib/radius.c:1928-1946) and verifies the request's
  (rad_verify, radius.c:2995-3093, a mismatch silently dropped). Ours:
  every Access-Request and every Status-Server carries Message-
  Authenticator, computed last over the finished packet with the
  attribute zeroed (v0 did this, transport.go:197-201); every
  response that carries one is verified with the request's RA in
  the Authenticator field and discarded on mismatch (v0 never
  verified it, nor the Response Authenticator, transport.go:247-266;
  accel-ppp adds it only under `blast-protection`, req.c:129-136,
  and leaves a TODO on CoA, dm_coa.c:109); and a server group leaf
  `require-message-authenticator` (default true) discards an
  Access-Accept, Access-Reject or Access-Challenge without one, so a
  stripped attribute cannot downgrade the check. The default true
  was put to Brandon because it refuses a server older than
  FreeRADIUS 3.2.5 (July 2024) until the operator sets the leaf to
  false; decided true (2026-10-18, Decisions, 4), the lab's 3.2.7
  passes it. Accounting-Requests carry none
  (rfc2869 5.14 scopes it to Access packets; the accounting RA
  already covers the whole packet, RAD-40).
- **Retransmit, identifier and source port (RAD-8, RAD-16, RAD-44).**
  One UDP socket per server, bound to the server's `source-address`
  when set, opened at first use and kept (v0's deferred dial,
  transport.go:56-70, kept: an unreachable server must not stop the
  CP). The Identifier space is the socket's 256 values; a request
  holds one until its reply or its final timeout; the 257th
  outstanding request to one server waits in a queue behind the
  per-server `timeout` and is refused with a counter when it expires
  (rfc2865 2.5's second source port is the lever if a reconnect
  storm ever fills the queue in the lab, not built in advance). A
  retransmission to the same server resends the same bytes: same RA,
  same Identifier, same socket (v0 allocated a new Identifier per
  attempt, transport.go:188-189, and re-hid the User-Password under
  the next server's secret while keeping the RA, provider.go:289-291,
  both against 2.5). Moving to another server is a new request: new
  RA, new Identifier, the password re-hidden under that secret, the
  Message-Authenticator recomputed. An Accounting-Request is
  retransmitted with Acct-Delay-Time updated, so it is a new packet
  each time (new Identifier, RA recomputed, RAD-44), which is what
  accel-ppp does (acct.c:186-194, 382-399) and FreeRADIUS's own
  detail reader does when replaying (detail.c:904-922). The schedule
  per server: `timeout` (openconfig aaa-server-config, default 3 s)
  times `retransmit-attempts` (openconfig radius, default 3), the
  v0 and accel-ppp values (config.go:23-24; radius.c:28-29), no
  backoff within a server (rfc2866 2's backoff is between whole
  passes, below).
- **Server order, dead time, recovery (RAD-9, RAD-38, RAD-63).** A
  server group is an ordered list; rfc2865 2 allows failover after
  a number of tries or round robin and specifies neither. Ours:
  failover in list order (v0's shape, provider.go:281-318, and what
  an operator reads as primary and secondary), no round robin and
  no weights at step 4 (accel-ppp's backup levels and weighted least-
  loaded selection, serv.c:36-84, are machinery the lab has no need
  of). A server that answers nothing through its whole schedule is
  dead for the group's `dead-time` (default 30 s, v0's,
  config.go:25; accel-ppp's `fail-timeout` defaults to 0, no dead
  marking, serv.c:1095-1101) and skipped; dead time elapsed, the
  server is tried again by the next real request (rfc2865 2.6: the
  request is the probe), unless the server's `status-server` leaf is
  true, in which case a Status-Server packet (rfc5997 3: a
  random Authenticator, Message-Authenticator, NAS-Identifier, a new
  Identifier every send, never retransmitted) is sent at dead-time
  expiry and the server returns to rotation on a valid Access-Accept
  or Accounting-Response (4.1: any validly signed response). Off by
  default per server as rfc5997 4.1 asks; FreeRADIUS 3.2.7 answers
  Status-Server when `status_server = yes` in the site (sites-
  available/default:506 names the switch). The parity plan already
  named rfc5997 for dead detection (v0-parity-plan.md AAA). No
  threshold of failed exchanges before death (v0's `dead_threshold`
  3 counted whole failed schedules, transport.go:302-307): one full
  schedule without an answer is nine seconds of silence and is the
  signal. Every server dead: the Authenticate stage refuses the
  subscriber with the reason "radius: every server of group X is
  dead" and a counter, never accepts (rule 8a; v0's
  TestAuthenticateGatesOnUsernameFallback, aaa_fallback_gate_test.go:
  510-529, is the same stance for an unresolved identity: refuse
  rather than misrepresent), and the client retransmits its DHCP or
  PPP exchange as the pipeline's refusals already assume.
- **Secrets, source address, network instance (RAD-3, RAD-14).**
  Per server, as openconfig-aaa-radius has them (secret-key per
  server, 112; source-address per server, 126): a group has no
  secret. The secret is a string of at least one octet at commit
  (RAD-14's MUST; the SHOULD of 16 octets is a warning in the
  verifier, not a refusal, because the lab's `testing123` is nine).
  The source address is the client identity the server keys the
  secret on (RAD-3) and the value NAS-IP-Address carries. v0 suite
  29 bound the socket to a Linux VRF with SO_BINDTODEVICE in the
  dataplane netns (tests/29-radius-vrf robot, "Verify RADIUS Sockets
  Bound To MGMT-VRF Source"; auth-radius.md "VRF and Source Address
  Cascade"); the osvbng CP has no dataplane and its network instances
  are the UP's (ADR 0003, ADR 0031 point 10), so the socket binds to
  `source-address` and reachability is the platform's. A
  `bind-interface` leaf for a bare-metal CP that must egress through
  a kernel VRF is one leaf when such a CP exists (decided with
  Brandon, 2026-10-18, Decisions, 6). IPv4 servers only at step 4
  (openconfig's address is an
  ip-address and the leaf stays that type; an IPv6 server address is
  refused by the verifier until NAS-IPv6-Address lands with step 6,
  RAD-71).
- **CHAP challenge placement (RAD-7).** The frontend generates the
  16-octet challenge from crypto/rand (research/pppoe.md PP-72,
  PP-74; v0 did the same, internal/pppoe/session.go:288-290) and the
  provider carries it. rfc2865 5.40 lets a 16-octet challenge ride
  in the Request Authenticator instead; ours always sends
  CHAP-Challenge explicitly and keeps the RA an independent random
  value, because the RA must be unique per request (RAD-12) and a
  retransmit to another server reuses the challenge but not the RA.
  FreeRADIUS reads either (rlm_chap.c:110-118). CHAP-Password is the
  Ident the Response carried plus the 16-octet Response Value
  (RAD-7; v0 did this with hex round trips through a string map,
  provider.go:411-431, session.go:151-155; ours carries bytes).
- **Access-Challenge and State (RAD-5, RAD-30).** Not supported at
  step 4: an Access-Challenge is treated as an Access-Reject with
  its own counter and a log line naming the server, which is the
  MUST for a NAS without challenge/response. There is no prompt to
  put a challenge to in DHCP, and in PPP a second round would need
  the frontend to re-challenge (PP-78 is not performed). State is
  never sent (Termination-Action is not honoured, rfc2865 5.29 MAY).
  Refused by name, not silently.
- **Reply-Message, Proxy-State, unknown attributes (RAD-4, RAD-18,
  RAD-35).** Reply-Message is logged at info with the username and
  the outcome, in packet order, and does nothing else. Proxy-State
  in a response is ignored (never sent by a NAS). Attributes of
  unknown type, and known attributes outside the table's packet
  column (a Session-Timeout in an Access-Request would be ours to
  send, a User-Password in an Accept the server's mistake) are
  skipped and counted at debug (RAD-18). An attribute with an
  invalid Length in a response makes the whole packet an
  Access-Reject (RAD-19's first option: the client's view of a
  malformed Accept is "not accepted", with a counter).
- **What the Access-Accept carries onto the AuthResult, and
  precedence (RAD-1, RAD-25 to RAD-29, RAD-31, RAD-33, RAD-53,
  RAD-62).** The attribute reader is a table from attribute to
  AuthResult field; the local user's leaves fill the same fields
  (service.go:188-213), so the precedence table of subscriber-
  management.md gains no row: RADIUS's values sit where the user's
  do, ahead of the subscriber profile, and when the policy's
  provider is RADIUS the local user store is not consulted at all
  (one provider per policy; rfc2865 8, RAD-37).

  | Attribute | AuthResult field | Rule |
  | --- | --- | --- |
  | Service-Type (6) | none | absent or Framed (2) passes; any other value is an unsupported service and the Accept is treated as a reject with a counter (RAD-1, RAD-25) |
  | Framed-Protocol (7) | none | absent or PPP (1) passes; any other value is an unsupported service, same outcome (RAD-1) |
  | Framed-IP-Address (8) | IPv4Address | a real address is the static address, whatever any pool holds (precedence table); 0xFFFFFFFE and 0xFFFFFFFF both mean no static address and the allocator decides from the pool, the client's requested-address hint going through rfc2131 4.3.1's order as it does today, since for DHCP and IPCP "the user selects" and "the NAS assigns" meet at the same Offer (RAD-27); v0 decoded both as text addresses (defaults.go:328, 280-285) and would have tried to bind 255.255.255.254 |
  | Framed-IP-Netmask (9) | IPv4Netmask | the static address's mask, as the user's ipv4-netmask; ignored with a counter when no Framed-IP-Address came (RAD-28) |
  | Framed-Pool (88) | IPv4Pool | the pool name, ahead of the profile's pool; a name no pool has refuses the admission with the reason (rule 8a; a NAS that has pools does not ignore it, RAD-62) |
  | Framed-Route (22) | FramedRoutes | parsed per rfc2865 5.22 (prefix with an optional length, gateway, metrics ignored), a 0.0.0.0 gateway and the subscriber's address are both rendered as the session as next hop (RAD-28), carried to the entity's SubscriberAddressing.framed_routes (session.proto:88-91); an unparsable text is counted and skipped, the session still comes up; v0 parsed it and never installed it (v0-parity-plan.md AAA) |
  | Veesix-Service-Profile (26/66471/1) | ServiceProfile | the service profile name, ahead of the subscriber profile's; a name no profile has refuses the admission (rule 8a). Vendor 66471 is the veesix ::networks private enterprise number in the IANA registry (Sources read); vendor type 1 is the first attribute of the veesix dictionary, which the lab's FreeRADIUS loads from a `dictionary.veesix` file the suite ships. Decided with Brandon (2026-10-18, Decisions, 3) |
  | Filter-Id (11) | ServiceProfile | read when the VSA is absent, the same rule; a fixture written for a standard-only server keeps working. Both present and different: the VSA wins and the Filter-Id is counted |
  | Session-Timeout (27) | SessionTimeout | ahead of the service profile's `session-timeout`, the absolute instant computed at Commit as today (pipeline.go:589-591) |
  | Idle-Timeout (28) | IdleTimeout | ahead of the service profile's `idle-timeout`, enforced from step 4 (below) |
  | Acct-Interim-Interval (85) | AcctInterimInterval | BEHIND the service profile's `acct-interim-interval` when that leaf is set (rfc2869 2.1: a locally configured value MUST override the Accept's, RAD-53), used when the leaf is unset, floored at 60 with a counter when the server sent less (RAD-57); neither set means no interim updates |
  | MS-Primary-DNS-Server (26/311/28), MS-Secondary-DNS-Server (26/311/29) | DNS | the user's dns-server equivalent, in that order (rfc2548 2.7.6, 2.7.7; v0 defaults.go:343-344); the standard set has no IPv4 DNS attribute |
  | Class (25) | Class | opaque bytes, every instance, echoed in every Accounting-Request (RAD-31); v0 dropped it |
  | User-Name (1) | AccountingUsername | used in every Accounting-Request instead of ours when present (RAD-21) |
  | Reply-Message (18) | none | logged (RAD-4) |
  | Vendor-Specific of other vendors, Tunnel-* (64 to 69, 81 to 83, 90, 91), the IPv6 set | none | counted at debug and skipped at step 4 (RAD-66 to RAD-74 deferred); a tunnel set in an Accept for a PPPoE session is an unsupported service until the LAC decision (RAD-67 says reject once we are a tunnel initiator; until then we are not one and the attributes are unknown to us) |

  An Access-Accept with no attributes at all is a plain accept: the
  profile's choices apply (the ACCEPT_ALL shape). The AuthResult
  stays a struct of named outcomes, not a map (journal.proto:111-113:
  "RADIUS attributes beyond the named outcomes arrive ... as fields
  here, never as a second record"), so the step 6 IPv6 fields are
  rows in this table and fields on the struct, nothing more.
- **Session-Timeout and Idle-Timeout enforcement (RAD-33).** The
  session timeout is the pipeline's timer already (pipeline.go:
  744-759). The idle timeout is captured and unenforced
  (handoff.md, "Deferred on purpose") because it needs traffic
  knowledge, which is the UP's SessionStatsReport. Ours: the
  pipeline keeps, per session, the last report's packet counters
  and the instant they last changed (derived, RS-7); every report
  compares, and a session whose counters have not moved for
  `idle_timeout_seconds` ends through the one routine with cause
  Idle Timeout. For this the entity's `stats_interval_seconds`
  (session.proto:44-47) is the smaller of the interim interval and
  the idle timeout when either is set (so an idle session is seen
  within one interval), and the CP's interim timer runs on the
  interim interval from the latest counters it holds (TR-459 R-99's
  MAY: the report as trigger is not taken literally, the CP's timer
  is the trigger and the report is the data, which keeps the
  accounting cadence the server was told). Neither set: no push,
  the CP may still StatsQuery (reports.proto:46-50).
- **Acct-Session-Id (RAD-48, RAD-77).** The session id of the
  pipeline is derived from the subscriber key (pipeline.go:924-926)
  and is the same for every session that subscriber ever has, so it
  cannot be the accounting id: rfc2866 5.5 wants Start and Stop of
  one session matched and distinct sessions told apart. v0 took the
  first eight hex digits of a random UUID (pkg/session/id.go:13-19),
  32 bits of randomness that collide with better than even odds
  around 77 thousand sessions. Ours: the session id, a hyphen and 16
  lowercase hex digits from crypto/rand, allocated at the Identify
  stage and written on the admission record (a field to add,
  journal.proto:174-177), so the Access-Request carries it (the
  MAY of 5.5 and the SHOULD of rfc5176 3 so a CoA can target the
  session later) and the Accounting-Requests MUST then carry the
  same one, which the session context's `accounting_session_id`
  (journal.proto:125) holds from Commit. Not node-local (it names
  nothing on a UP), unique across restarts and switchovers (it is
  journaled), UTF-8 text under 253 octets (the session id is the
  circuit id and the client identity, bounded by their leaves).
  Acct-Multi-Session-Id: not sent, n/a (RAD-51).
- **Two recorded gaps of the Tunnel-Link records (vbng #562; ADR 0074
  point 10, choice 6 of design/l2tp.md).** rfc2867 3.4 and 3.5 list
  NAS-Port, and 3.5 Acct-Multi-Session-Id, among the attributes a
  Tunnel-Link-Start or Tunnel-Link-Stop SHOULD carry. Neither is
  sent: NAS-Port is a number with no meaning that survives a
  switchover (rule 5, RAD-24; NAS-Port-Id stands in, as in every
  record), and there is no multilink and no related session to link
  (RAD-51). Both are reopened by an operator whose billing reads
  them.
- **The Accounting-Request (RAD-41 to RAD-49, RAD-52, RAD-54,
  RAD-58, RAD-59, RAD-64).** Start carries Acct-Status-Type,
  Acct-Session-Id, User-Name (the Accept's or ours), NAS-Identifier
  (and NAS-IP-Address under the same rule as the Access-Request),
  NAS-Port-Type, NAS-Port-Id, Service-Type Framed, Framed-Protocol
  for PPPoE, Framed-IP-Address with the address actually bound
  (RAD-43), Framed-IP-Netmask, Calling-Station-Id, every Class
  received, Acct-Authentic (RADIUS 1 when the policy's
  authentication group answered, Local 2 when LOCAL did and the
  policy names only an accounting group), Acct-Delay-Time,
  Event-Timestamp (the instant of the event, not of the send,
  RAD-59), and the rfc4679 VSAs. Interim-Update adds, cumulative
  since the session's start, Acct-Input-Octets and Acct-Output-
  Octets as the low 32 bits with Acct-Input-Gigawords and
  Acct-Output-Gigawords as the high 32 bits always present (v0 sent
  the gigawords only when nonzero, accounting.go:389-394, which is
  allowed; always present is one branch fewer), Acct-Input-Packets
  and Acct-Output-Packets as the low 32 bits (no gigawords exist for
  packets), Acct-Session-Time as seconds since `established_at`.
  Stop adds Acct-Terminate-Cause. Input is what the UP received
  from the subscriber (SessionCounters ipv4_rx plus ipv6_rx,
  reports.proto:19-32), output what it sent toward the subscriber;
  both families summed (R-37's per-family modes are not a wire
  option, reports.proto:21-22, and one accounting record per session
  is what a billing system expects; per-family records are a later
  option on the policy if a customer asks). No Message-
  Authenticator. No Event-Timestamp or Acct-Delay-Time games: the
  delay is now minus the event instant, recomputed on each
  retransmission (RAD-46).
- **Acct-Terminate-Cause from the one routine (RAD-50).** The
  terminate routine gains a cause parameter, one per trigger it
  already has (pipeline.go:625-635, 676-760; ADR 0026 point 4):

  | Trigger | Cause |
  | --- | --- |
  | DHCP RELEASE, LCP Terminate-Request, PADT from the client | User Request (1) |
  | DHCP lease expiry plus grace (the client stopped renewing) | Lost Carrier (2) |
  | The UP's KEEPALIVE_TIMEOUT report (offloaded LCP echo missed) | Lost Carrier (2) |
  | Session timeout | Session Timeout (5) |
  | Idle timeout | Idle Timeout (4) |
  | Admin clear (gNMI action, step 7) | Admin Reset (6) |
  | CoA Disconnect-Request (CoA issue) | Admin Reset (6), the value rfc5176 2.1 names for the Disconnect-ACK |
  | The server's drop on UP state loss or fault window (ADR 0026 point 4, SessionsDropped) | Lost Service (3) |
  | An upstream DHCP server's NAK to a bound relayed or proxied session (ADR 0039, DH4-60: the server took the address back) | Lost Service (3) |
  | A pool or profile removed under the session (entity-disruptive change, step 7's reconciler) | Admin Reset (6) |
  | DHCP DECLINE | User Error (17) |
  | Quota exhausted (UsageQuota, later) | NAS Request (10) |

  accel-ppp's map (acct.c:483-511) covers the first seven the same
  way. A CP restart or stop sends no Stop at all: the sessions
  survive the CP (ADR 0026), so Admin Reboot (7) and NAS Reboot (11)
  never apply.
- **Accounting-On and Accounting-Off (RAD-45).** Accounting-On tells
  the server every session of this NAS is gone; a CP restart keeps
  every session (ADR 0026 point 1, the journal keeps the epoch), so
  sending it at every start would make the server close live
  sessions. Ours: Accounting-On once per new CP state epoch (a new
  journal, ADR 0026 point 1: there are no sessions then), to each
  server group's accounting servers, with NAS-Identifier and
  NAS-IP-Address under the usual rule, retried like any accounting
  record; Accounting-Off never (a CP stop is not the end of
  service). accel-ppp sends On when a server is added and Off when
  it is removed (serv.c:460-553), which keys on the server list and
  not on session state; not followed.
- **Accounting durability, the queue and the stop as a step of the
  routine (RAD-38, RAD-39, RAD-55; ADR 0031).** v0's Start and Stop
  were fire-and-forget goroutines whose errors were logged at debug
  and dropped (component.go:623, 778; sendAccountingUpdate 355-358),
  the checkpoint was deleted before the Stop was sent
  (component.go:720), and a Stop that failed its one pass through
  the server list, or a CP that restarted with one pending, lost the
  record for good. rfc2866 2 asks the client to keep trying with
  backoff; the design doc already places the stop after the
  deletions (subscriber-management.md, "The session records, the
  lock and the one routine") and ADR 0031 point 2 says "the deletion
  before the accounting stop". Ours: the accounting state is fields
  of the session context record, never a second record (ADR 0031
  point 1; journal.proto:105-113): `accounting_session_id` (exists),
  `accounting_state` (NONE, START_PENDING, STARTED, STOP_PENDING),
  `accounting_baseline` (exists: the counters at the last
  acknowledged interim, RS-11, so totals stay monotonic across a
  restart), `terminate_cause` and `terminated_at`, plus the Class
  bytes, the accounting username and the interim interval the
  Accept gave. The routine's steps become: withdraw the admission,
  release the lease, rewrite the context as STOP_PENDING with the
  cause and instant (instead of deleting it), delete the entity
  through the journal, consume the UP's final report (reports.proto:
  34-37: final=true arrives before the deletion's EntityStatus),
  send the Stop with those counters (R-101), and on the
  Accounting-Response delete the context record. Each step is
  idempotent and the record says which step comes next, so a
  restart finishes it (RS-12): a context found STOP_PENDING is
  resent with Acct-Delay-Time from `terminated_at` and the baseline
  counters when the final report was lost with the process, and the
  log says so. The in-memory queue is derived from the records: one
  entry per session in START_PENDING or STOP_PENDING, each walking
  its group's schedule, then backing off doubling from the group's
  `timeout` to a cap of 60 s between passes, forever, until
  acknowledged or the operator clears the session's accounting
  (a gNMI action at step 7; until then a log line every pass at the
  cap). A session whose Start is unacknowledged keeps forwarding:
  accounting never tears down a session (accel-ppp terminates one
  when no server answers an interim under `acct-timeout`,
  acct.c:163-166; not followed, the subscriber is not the one at
  fault). Interim: one generation per session (RAD-55), the pending
  one replaced by the next interval's with the newer counters,
  never queued behind it; an interim is not journaled until
  acknowledged, when the baseline moves. The write cost is one
  context rewrite per acknowledged interim per session (at 50
  thousand sessions and 600 s that is 83 records per second,
  compaction's business, ADR 0031 point 8), which buys a restart
  that never reports less than the server already holds.
- **Interim jitter (RAD-56).** Each session's first interim fires at
  interval plus a uniform random offset of up to 10 percent of the
  interval, then every interval; a restart recomputes the offsets.
  accel-ppp jitters every period within interval plus or minus
  `acct-interim-jitter` (acct.c:167-176); v0 hashed sessions into
  twelve 5 s buckets of a one-minute wheel (component.go:20-22,
  193-236, 461-465), which is why every session reported every 60 s
  whatever the server said (parity plan, "Interim every 60 s
  regardless of Acct-Interim-Interval").
- **Accounting without RADIUS authentication.** The policy's radius
  container names `authentication-group` and `accounting-group`
  separately, both optional leafrefs: a policy with LOCAL as its
  provider and an accounting group gets Start, Interim and Stop with
  Acct-Authentic Local (2); a policy with an authentication group
  and no accounting group authenticates only (RAD-49's SHOULD NOT is
  about unauthenticated users; ACCEPT_ALL with an accounting group
  is refused at commit for that reason). One leaf buys the
  deployment v0 could not express (accounting only when RADIUS
  authenticated, auth-radius.md "Accounting is automatic when the
  RADIUS provider is the active auth_provider").
- **CoA and Disconnect (RAD-75 to RAD-77).** Read for the seam: a
  Disconnect-Request names the session by Acct-Session-Id (which the
  Access-Request now carries) or User-Name plus Framed-IP-Address,
  and ends it through the one routine with cause Admin Reset; a
  CoA-Request re-runs the Services stage (cp-admission-pipeline.md
  stage 7) and must be atomic. The listener, the client allowlist,
  the replay window and the Error-Cause table are the CoA issue's;
  v0's coa.go (the codes at 33-37, the handlers at 300-410, the
  Message-Authenticator check at 588) and suite 23 (CoA-ACK on a
  Session-Timeout change by Acct-Session-Id, CoA-NAK for an unknown
  session, Disconnect-ACK and nine sessions left) are its
  yardstick. Nothing in this note's shape blocks it: the session
  context holds every identification attribute rfc5176 3 lists that
  we have.
- **The IPv6 attributes (RAD-71 to RAD-74).** The step 6 note reads
  them for the dhcpv6 frontend; the point here is that the AuthResult
  grows IPv6Address, IPv6Prefixes, DelegatedPrefixes, IPv6Pool,
  DelegatedPrefixPool, StatefulAddressPool and DNSv6 as fields and
  the reader table grows a row each (the decoders are layeh's
  rfc3162, rfc4818 and rfc6911 packages), with no change to the
  provider's transport, the records or the precedence rule. The
  accounting Framed-IPv6-Prefix and Delegated-IPv6-Prefix (v0 sent
  both, accounting.go:404-413) come with the same step.
- **The tunnel attributes (RAD-66 to RAD-70).** Decided by ADR 0074
  (vbng #539, 2026-12-01): one set per Tag, untagged attributes a set
  of their own, an unusable set dropped, no usable set a Reject, the
  rfc2867 attributes on the session's records. They were deferred to
  the LAC decision, with two facts recorded for it: the codec must read the
  Tag octet and the string-tag ambiguity (RAD-66), and
  Tunnel-Password's salted hiding (RAD-69) is the one attribute whose
  decoding needs the request's RA and the secret, so the provider,
  not the frontend, decodes a tunnel set and hands it to the LAC
  frontend as a list of alternatives ordered by Tunnel-Preference.
  v0 never decoded them (pkg/aaa/attributes.go:55-67 names them,
  defaults.go has no row), so every v0 LAC suite ran local
  authentication (v0-parity-plan.md L2TP).
- **Counters and state (RAD-2).** Per server, as openconfig-aaa-
  radius's state counters (144-170) extended: access-requests,
  retried-access-requests, access-accepts, access-rejects,
  access-challenges (treated as rejects), timeout-access-requests,
  accounting-requests, retried-accounting-requests,
  accounting-responses, timeout-accounting-requests,
  invalid-authenticator (Response or Message-Authenticator failed),
  malformed, unknown-attributes, dead-since; per group: refused
  (every server dead), queue-overflow; per policy: refused (no
  password for IPoE, unsupported service, unknown pool or service
  profile). Every discard carries a counter and a debug log with the
  packet (RAD-2).
- **The osvbng-radius module.** In the ADR 0030 shape, after
  openconfig-aaa (subscriber-management.md, "AAA at step 3";
  osvbng-aaa.yang's description names the plan): identity RADIUS under
  AUTHENTICATION_PROVIDER; an augment of `/subscriber-management/
  aaa` adding `radius/server-groups/server-group[name]` with config
  `name`, `nas-identifier` (mandatory), `dead-time` (default 30),
  `require-message-authenticator` (default true), and
  `servers/server[address]` with config `address` (ipv4 at step 4),
  `auth-port` (1812), `acct-port` (1813), `secret-key`
  (vt:secret or the existing password type, never shown in state),
  `source-address`, `timeout` (3), `retransmit-attempts` (3),
  `status-server` (false), and state with the counters above and
  `dead-since`; an augment of `aaa/policies/policy/config` adding a
  `radius` container with `authentication-group` and
  `accounting-group` (leafrefs), `password` (the IPoE template),
  `nas-port-type` (15), `nas-port-id-format`
  (`$circuit$:$svlan$.$cvlan$`); the service profile gains
  `acct-interim-interval` (the rfc2869 2.1 local override, 60 or
  more, unset means the Accept decides). Verifiers: the policy's
  provider RADIUS requires `authentication-group`; a `password`
  template uses known variables; a group has at least one server;
  a secret is non-empty; ACCEPT_ALL with an accounting group is
  refused. Impact classes: a secret, address or port change is
  hitless for sessions (the next request uses it; in-flight
  requests finish on the old socket); nothing here touches an
  entity. The openconfig server-group `type` leaf (106-124) is not
  mirrored: the container is RADIUS by construction. As built (osvbng
  #148, design/pppoe-and-radius.md): the policy's `radius` container
  augments the policy entry with its own config and state, since a
  config container holds leaves only (YM-11); `secret-key` is a
  mandatory string of length 1..max marked `osvbng:sensitive` (there
  is no secret type; the redaction lands with the provider issue);
  the server list has `min-elements 1`, so the schema says "at least
  one server" and "a secret is non-empty" and no verifier does; the
  one verifier also refuses an `authentication-group` under a
  provider other than RADIUS and checks `nas-port-id-format`.

## v0 behavior and audited defects

v0 is osvbng at bbcf9e00 (2026-09-12, "fix(cgnat): serialize
activate and release per subscriber key"). Provenance of every file
read, from `git log --follow`:

| File | Authors | Note |
| --- | --- | --- |
| plugins/auth/radius/provider.go, transport.go, accounting.go, config.go, defaults.go, dictionary.go, paths.go, coa.go, coa_stats.go, aaa_fallback_gate_test.go | Brandon only (BSpendlove and Brandon are the same author) | the transport and the accounting are rewritten from the ledger, not ported; the attribute table and the VSA walker are the shape kept |
| plugins/auth/all/radius.go | Brandon only | - |
| pkg/aaa/attributes.go, telemetry.go | Brandon only | - |
| internal/aaa/component.go, accounting.go, stats.go | Brandon only | the baseline and prior-delta arithmetic (accounting.go:243-271) is the idea the session context's baseline keeps |
| plugins/auth/local/oper/attribute/user.go, service.go | Brandon only | - |
| pkg/session/id.go, pkg/config/aaa/policy.go, pkg/config/default.go, internal/ipoe/dhcpv4.go, internal/pppoe/session.go, internal/subscriber/mutation.go | Brandon only for the lines read (dhcpv4.go and session.go provenance as recorded in research/dhcpv4-ipoe.md and research/pppoe.md) | - |
| docs/configuration/aaa.md, docs/configuration/plugins/auth-radius.md, tests/05, 06, 16, 23, 29 | Brandon only | - |

None of the four external contributions (Adigun, Saphal, kbu9999,
nicko170) touches any file above; no author other than Brandon
appears in any of them.

What v0 did, at bbcf9e00:

- Provider and transport (plugins/auth/radius): one UDP socket per
  server for auth and one for accounting, dialed on first use
  (transport.go:56-105); an ordered server list, each server tried
  `retries` times at `timeout` then marked failed, dead after
  `dead_threshold` failures for `dead_time`, then reset
  (provider.go:281-353; transport.go:289-312; config.go:20-31:
  1812, 1813, 3 s, 3 retries, 30 s, 3 failures, Virtual,
  `{interface}:{svlan}.{cvlan}`); the Identifier a per-socket
  counter advanced per attempt (transport.go:178-189); responses
  parsed and matched by Identifier only (transport.go:247-266);
  Message-Authenticator HMAC placed in every Access-Request
  (provider.go:247; transport.go:197-201); User-Password hidden per
  server with the same RA (provider.go:289-291, 433-458).
- Access-Request attributes (provider.go:355-409): User-Name,
  NAS-Identifier and NAS-IP-Address when configured (never checked
  that one is present, config.go:135-183; the global default
  "osvbng" made one always present in practice, default.go:127),
  Service-Type Framed for pppoe, ipoe, l2tp, lac and lns else
  Outbound (534-541), NAS-Port-Type from one global leaf (370,
  543-594), Calling-Station-Id as the MAC, NAS-Port as the access
  sub-interface sw_if_index, NAS-Port-Id from the template with the
  VPP interface name, Acct-Session-Id, Called-Station-Id as the
  option 82 circuit id, custom request mappings, Event-Timestamp. No
  Framed-Protocol. CHAP as CHAP-Password and CHAP-Challenge from hex
  strings (411-431). The IPoE placeholder from the policy's
  `password` template, absent when unset (dhcpv4.go:352-354;
  aaa.md:18).
- Access-Accept reading (defaults.go:327-345, provider.go:460-517):
  Framed-IP-Address, Framed-IP-Netmask, Framed-Route, Session-
  Timeout, Idle-Timeout, Acct-Interim-Interval, Framed-Pool, the
  IPv6 set, the Microsoft DNS VSAs, the osvbng L2GW VSAs under the
  documentation PEN 32473 (dictionary.go:441-475), plus operator
  tier 3 regex mappings. Class not kept, Reply-Message not logged,
  Service-Type not checked. The local provider layered response
  attributes per user and per service (user.go:158, service.go:251;
  the merge order lives in plugins/auth/local, not read here).
- Accounting (internal/aaa/component.go, accounting.go; plugins/
  auth/radius/accounting.go): Start on the lifecycle event, Stop on
  release, interim from a one-minute wheel of twelve buckets reading
  VPP interface counters by sw_if_index and folding counter
  regressions into a prior delta (accounting.go:243-271); the
  checkpoint in opdb advanced on acknowledged interims (73-119);
  restored sessions re-seeded without a new Start (component.go:
  636-709). Attributes per auth-radius.md "Accounting": status,
  Acct-Authentic 1, Acct-Delay-Time 0, session id, User-Name, MAC,
  NAS identity, Called-Station-Id, Service-Type, NAS-Port,
  NAS-Port-Type, NAS-Port-Id, Acct-Session-Time, octets with
  gigawords when nonzero, packets, Framed-IP-Address, the IPv6
  prefixes, the L2GW VSAs, Event-Timestamp. No Acct-Terminate-Cause,
  no Class, no Accounting-On or Off.
- The suites: 05 (IPoE, `$remote-id$` username, password "secret",
  `DEFAULT Cleartext-Password := "secret"` with Framed-Pool and
  Session-Timeout 86400, assertions on auth accepts and zero
  rejects, nonzero octets and packets in an interim after 90 s,
  and a Stop carrying at least the last cumulative, read from the
  FreeRADIUS detail file at /var/log/freeradius/radacct/<client
  ip>/detail-*); 06 (PPPoE PAP, bngblaster `user{session-global}`
  with password "test", three users with `Cleartext-Password :=
  "test"`, auth accepts asserted); 16 (two BNGs, `DEFAULT Auth-Type
  := Accept` with Framed-Pool "radius-pool", the RADIUS pool's
  addresses must survive a hard failover); 23 (ten IPoE sessions,
  CoA by Acct-Session-Id, NAK for an unknown id, Disconnect, nine
  left, the FIB entry gone, the CoA counters); 29 (the socket bound
  to a Linux VRF in the dataplane netns, the server reachable only
  there, FreeRADIUS logs showing the source address). The lab image
  is freeradius/freeradius-server:3.2.7 (05 clab.yml:52) with
  `client osvbng { ipaddr = <subnet>; secret = testing123 }`.

Audited defects, with evidence; the rewrite reproduces none:

1. The Response Authenticator is never verified: readLoop parses
   and matches by Identifier (transport.go:247-266) and never calls
   IsAuthenticResponse (packet.go:147-159), so any 20-byte datagram
   with the right Identifier from anywhere is an Access-Accept
   (RAD-13, RAD-39). The Message-Authenticator of a response is
   never verified either (RAD-60). Ours: both verified, the second
   required by default.
2. The Identifier changes on every retransmission (transport.go:
   188-189 allocates per exchange call, provider.go:293-304 calls it
   per attempt) and the User-Password is re-hidden under the next
   server's secret with the same Request Authenticator
   (provider.go:289-291), both against rfc2865 2.5 and 4.1 (RAD-8,
   RAD-16); a server's duplicate detection (process.c:1850-1893,
   same vector and length) then sees a storm of new requests.
3. NAS-Port carries the access sub-interface's sw_if_index
   (provider.go:380-382; accounting.go:378-380) and NAS-Port-Id the
   VPP interface name (config.go:30): node-local identity on the
   wire, different on the other member of a group (rule 5, RAD-24).
4. Interim updates every 60 s from a hashed bucket wheel
   (component.go:193-265, 461-465) whatever Acct-Interim-Interval
   the Accept carried (parsed into an attribute nobody read,
   defaults.go:333); the rfc2869 2.1 override direction and the
   5.16 floor never applied (RAD-53, RAD-57).
5. Accounting-Stop and Start are fire-and-forget: a goroutine whose
   error is logged at debug (component.go:623, 778; 355-358), the
   checkpoint deleted before the Stop is sent (component.go:720); a
   Stop that fails its one pass, or a CP restart with one pending,
   loses the record (RAD-38). Ours: a journaled step of the routine.
6. No Acct-Terminate-Cause (accounting.go:348-430 adds none; parity
   plan), no Class echo (RAD-31), no Accounting-On or Off (RAD-45),
   Acct-Delay-Time always 0 even on a retransmission (accounting.go:
   353; RAD-44, RAD-46), and Event-Timestamp set at send time, not
   event time (accounting.go:428-429).
7. An Access-Request may leave with neither User-Password nor
   CHAP-Password: the IPoE placeholder is sent only when the policy
   sets one (dhcpv4.go:352-354; aaa.md:18 "Unset = no User-Password
   attribute on the wire"), against rfc2865 4.1 (RAD-15).
8. Event-Timestamp in the Access-Request (provider.go:407-408), an
   attribute the rfc2869 5.19 table admits in Accounting-Requests
   only (RAD-59); and Called-Station-Id carrying the circuit id
   (provider.go:391-393) where rfc4679 3.3.1 defines the VSA.
9. Framed-IP-Address special values not handled: 255.255.255.254 and
   255.255.255.255 decode as addresses (defaults.go:280-285, 328)
   and reach the allocator as static assignments (RAD-27).
10. Service-Type in the Accept not checked (provider.go:460-476):
    an Accept for a Login or Administrative service admits a framed
    subscriber (RAD-1, RAD-25).
11. Acct-Session-Id is eight hex digits of a random UUID
    (pkg/session/id.go:13-19), 32 bits: collisions near 77 thousand
    sessions, and the Access-Request carried it (provider.go:
    387-389) so a collision taints accounting and CoA targeting
    (RAD-48).
12. Session-Timeout, Idle-Timeout and Framed-Route parsed and never
    enforced or installed (parity plan AAA; mutation.go:58-70 lists
    them as CoA-mutable attributes that changed a stored map and
    nothing else).
13. Dead detection counted whole failed schedules to a threshold
    (transport.go:302-307) and had no probe; with the defaults a
    server failed nine seconds per request three times (27 s of
    blocked admissions) before being skipped (RAD-9, RAD-63).
14. Outstanding requests beyond 256 per socket silently overwrote
    the pending slot (transport.go:178-180, 206-208): the earlier
    request's response was dropped on the floor (RAD-8).
15. The tunnel attributes were named (pkg/aaa/attributes.go:55-67)
    and never decoded (no defaults.go row), so every LAC suite used
    local authentication (RAD-66 to RAD-70; parity plan L2TP).
16. The accounting counters were not synced to the standby and a
    failover restarted them (parity plan HA; the checkpoint lived in
    the local opdb, accounting.go:17-38), so a Stop after failover
    under-reported (RAD-47, RAD-54).

## Oracles and real equipment

- FreeRADIUS 3.2.7 (release_3_2_7 at 694a97dd; the lab image). Ports
  1812, 1813, 3799 (src/include/radius.h:68-74). Every request's
  Authenticator and, when present, Message-Authenticator are
  verified in rad_verify (src/lib/radius.c:2995-3093): the
  attribute's 16 octets are zeroed, for a response the request's
  vector is copied into the packet before the HMAC (3082-3086), a
  mismatch is silently dropped "according to RFC 3579" (3087-3096).
  rad_packet_ok refuses an Access-Request without Message-
  Authenticator when the client's `require_message_authenticator`
  resolves to yes (2600, 2851-2866) and refuses Proxy-State without
  it under `limit_proxy_state` (2871-2876); the global default is
  `auto` (raddb/radiusd.conf.in:723), which switches to yes for a
  client on its first Message-Authenticator-bearing packet without
  EAP and does not survive a restart (688-722); the per-client
  override and the "number one way" advice are in
  raddb/clients.conf:138-160. Every reply to an Access-Request
  carries Message-Authenticator as its first attribute
  (radius.c:1928-1946). Duplicate detection: a request with the
  same source, Identifier, length and authentication vector as a
  live one is a duplicate (src/main/process.c:1850-1893; the
  comparison key is socket, id, source address and port,
  src/lib/packet.c:40-70); during processing it is ignored
  (1215-1219), after a reply the cached reply is resent for
  `cleanup_delay` (radiusd.conf.in:222, 5 s; the state diagram at
  process.c:188-240). A different vector with the same Identifier
  is a new request that cancels the old one (1894-1906), which is
  what defect 2's storm produced. Acct-Delay-Time is what the
  server's own detail reader bumps when it replays a record
  (src/main/detail.c:904-922) and what the default site's commented
  start-time formula subtracts (sites-available/default:654-670).
  The DSL Forum dictionary is share/dictionary.rfc4679 (vendor 3561,
  ADSL-Agent-Circuit-Id 1, ADSL-Agent-Remote-Id 2, the line
  attributes 129 to 144 and 254). The files module (sites-
  available/default:453, raddb/mods-config/files/authorize) matches
  the first entry by User-Name, DEFAULT matching all; PAP needs
  `Cleartext-Password` as a check item (the pap module sets
  Auth-Type PAP when a User-Password is present and NOOPs otherwise,
  rlm_pap.c:543-554; default:503, 565-567) and CHAP needs the same
  cleartext (rlm_chap.c:86-96, "Cleartext-Password is required for
  authentication") with the challenge taken from CHAP-Challenge
  when present, else from the Request Authenticator (110-118), and
  the response compared in constant time (135-137); `Auth-Type :=
  Accept` (the 16, 23 and 29 fixtures) bypasses both. An
  Access-Request without NAS-IP-Address and NAS-Identifier is not
  refused: no check exists in rad_packet_ok, src/main/auth.c or
  process.c (the only NAS-Identifier the server writes is its own
  status check, process.c:4133); the rule is the client's to keep.
  Accounting records land in the detail file per client address
  (raddb/mods-available/detail:43, `${radacctdir}/<client ip>/
  detail-%Y%m%d`), the file v0 suite 05 reads; the server MUST NOT
  answer what it did not store (RAD-39) is the detail module's
  write failing the request. The server answers Status-Server when
  `status_server = yes` is set in the site (sites-available/
  default:506).
- bngblaster 0.9.30 (f6831b0c): the PPP authentication defaults are
  username `user{session-global}@rtbrick.com` and password `test`
  (bbl_config.c:15-16, 4660-4661), overridable globally under
  `ppp.authentication` (3471-3500) or per access interface
  (1276-1299); `protocol` pins PAP or CHAP and the default allows
  both (docs/_sources/configuration/ppp_authentication). PAP sends
  one Authenticate-Request with identifier 1 and the username and
  password as bytes (bbl_tx.c:274-306); CHAP computes MD5 over the
  identifier, the password and the challenge (bbl_access.c:905-911)
  and answers with the identifier copied, the 16-octet response and
  the username as Name (bbl_tx.c:326-359). Suite 06's config sets
  `user{session-global}` and `test` with `agent-remote-id`
  `user{session-global}`, so the policy's `$agent-remote-id$`
  username and the PAP Peer-ID coincide there; ours takes the PAP
  Peer-ID for User-Name in the PAP arm regardless (the credential
  names the user, RAD-6), which the fixture's three users satisfy.
  For IPoE the client sends no credential, so the policy's
  `password` template is what reaches `Cleartext-Password`.
- accel-ppp (b8a3c54a), the second implementation compared with:
  `max-try` 3, `timeout` 3 s, `acct-timeout` 3 s (radius.c:28-30,
  1247-1258); a retransmission re-sends the same packet (auth.c:
  214-224 into req.c:464-502), the accounting RA recomputed per send
  after Acct-Delay-Time is updated (req.c:23-45, 415-445;
  acct.c:186-194) and the Identifier advanced then (acct.c:382-399);
  the Response Authenticator verified and an Identifier mismatch
  dropped (req.c:47-63, 518-521); after `max-try` the request moves
  to another server (req.c:470-484), chosen by skipping servers
  inside `fail-timeout` (default 0: never marked, serv.c:36-50,
  1095-1101), preferring lower `backup` and weighted least-loaded
  (serv.c:69-72); a server is failed after `max-fail` timeouts,
  default `req-limit` plus `max-try` (serv.c:386-393, 1109-1113);
  Message-Authenticator on Access-Requests only under
  `blast-protection` (req.c:129-136) and absent on CoA (dm_coa.c:
  109); interim on a per-session timer with jitter in [interval
  minus jitter, interval plus jitter] (acct.c:129-176); a Stop that
  finds no server is deferred and retried, freed after `max-try`
  (acct.c:329-366, 439-453, 382-424), so a stop is dropped after the
  retries rather than kept; terminate causes mapped as our table
  (acct.c:483-511); Accounting-On when a server is added, Off when
  removed (serv.c:460-553). Where ours differs it is said above:
  always Message-Authenticator, verify it in replies, dead time by
  default, no give-up on a Stop, no session teardown on accounting
  failure.
- Real RADIUS servers and billing systems are not in the lab. Noted
  for the implementation: servers that key accounting on
  NAS-IP-Address exist (FreeRADIUS's own `acct_unique` policy hashes
  NAS-IP-Address, NAS-Identifier, NAS-Port-Id and NAS-Port with the
  session id, raddb/policy.d/accounting:54), which is why
  NAS-IP-Address follows the source address when one is configured
  and NAS-Port-Id is captured once per session.

## No-lock-in and resilience answers

- A second access protocol (rule 9, question 1): the provider
  reads the credentials arm and the protocol identity from the
  AuthRequest and nothing else that is protocol-shaped; L2TP LNS
  arrives as a third frontend with the same PAP and CHAP arms and
  Framed-Protocol PPP, and the LAC decision adds the tunnel set as
  a result field. The attribute reader and the accounting encoder
  are tables; a new protocol adds rows, not branches.
- A second transport (question 2): NAS-Port-Id is rendered from the
  circuit id and the arrival tags; nothing names a port, a VNI or a
  pseudowire. Calling-Station-Id is the client MAC, which every
  transport the contract composes delivers (ADR 0028).
- A non-VPP UP (question 3): the provider consumes
  SessionStatsReport and nothing else of the UP; a UP that cannot
  push on an interval is polled with StatsQuery at the interval (the
  pull method of 4.5.46, R-95) and the accounting is the same.
- Hardcoded policy (question 4): the server group (servers, secrets,
  ports, source address, timeout, attempts, dead time, status
  probe, NAS-Identifier, the Message-Authenticator requirement) and
  the policy's radius container (groups, password template,
  NAS-Port-Type, NAS-Port-Id format) are leaves; the service
  profile's interim interval is the rfc2869 local override. The
  constants that are not leaves are the ones the spec fixes
  (Message-Authenticator always, the 60 s floor, the terminate
  cause map) or that have one sensible value (the backoff cap,
  the Calling-Station-Id form), each named above.
- Resilience (rule 10, question 5). What the RADIUS provider
  projects to backup members: nothing of its own. The session
  entity carries `stats_interval_seconds` to every member of the
  group (ADR 0021; TR-459 4.4.1: a backup UP allocates accounting
  resources exactly as the active), so both members report, and
  the CP attributes each report to the member whose SCi stream it
  arrived on (server.go handles UpMessage per association). What
  changes on SGRP state change: the active member's reports are the
  accounting source; the backup's are kept as "last seen" and not
  summed. A member's counters are cumulative since the session was
  installed on that member (reports.proto:19-20), so the new
  active's counters start where that member's forwarding started,
  not where the old active's ended; the CP keeps a per-session
  accounting base (the session context's `accounting_baseline`,
  journal.proto:126-128, extended with the member that last
  contributed) and on a switchover folds the old active's last
  counters into the base, so Acct-Input-Octets stays cumulative
  across the switchover (RAD-54) and a Stop after it is the sum of
  both members' forwarding. The old active's counters are the last
  report the CP held from it before the switchover, which can be up
  to one push interval stale; the switchover handler sends a
  StatsQuery to the old active before it folds, and takes the last
  push when the query fails, with a counter. Which member's final
  report drives the Stop: the member that is active at the deletion
  (placement names it, ADR 0029); the other member's final report
  is consumed and ignored. A switchover sends no RADIUS packet: no
  Start, no Interim, no Stop, nothing changes in the server's view
  of the session (the yardstick suite 16 asserts the RADIUS pool's
  addresses survive; ours asserts the Stop after the switchover
  reports more octets than the last interim before it). What
  survives CP failover: everything the journal holds, which is the
  accounting session id, the accounting state (Start sent or
  pending, Stop pending with its cause and instant), the baseline
  at the last acknowledged interim with the member it came from,
  the Class bytes, the accounting username and the interim interval
  (ADR 0031 point 1, RS-11); the in-memory queue, the idle-timeout
  watermarks and the last unacknowledged counters are derived and
  rebuilt from the records and the next report (RS-7). A CP that
  failed with a Stop pending resends it (RS-12); one that failed
  between an interim's send and its ack resends the next interim
  from the baseline, which the server sees as a repeat of what it
  holds, never less. The UP holds no accounting state (ADR 0031
  point 10). A Stop whose final report never arrives (the UP lost
  state, ADR 0026 point 4) carries the baseline counters and cause
  Lost Service, the honest minimum.

## Appendix: the dead member

Written 2026-11-15 for vbng #402 (v0 suite 16 ported as
tests/30-radius-failover). The question, one sentence: when a
session's active user plane dies and no final report ever arrives,
which RADIUS record follows, with what counters, within what time,
and does the promotion mark the session with an Interim-Update or
does accounting only continue on the interval? Ledger rows RAD-81 to
RAD-87 are appended to the Requirement ledger above (the ledger
check reads that table alone), every one `open` until the suite
lands; this appendix is their reasoning.

Two corrections to the issue's premise, from the sources:

- "The Stop and the interims are built on the dead member's final
  report (ADR 0033 point 7), which never comes." Point 7 builds the
  fold on a StatsQuery to the old active "with the last push as the
  fallback and a counter", not on a final report; the final report
  is the Stop's source alone (point 5), and the Stop's source is the
  member active at the ending, which after a promotion is the live
  one. A resilient session whose member died gets no Stop at all
  (R-174, ADR 0046 point 1): nothing was deleted. The "Stop whose
  final report never arrives ... Lost Service" sentence above this
  appendix is the non-resilient path (`dropUpSessions`,
  internal/cp/server.go:359, through `OnSessionsDropped`,
  internal/cp/pipeline/pipeline.go:1945), never the dead member of a
  group.
- "Nothing proves today what accounting does when the active member
  dies." tests/20-restart-survival does, for a session whose address
  came from the subscriber profile's pool: "The Active Member Stopped
  Dead Promotes up1 And Returns Backup" (20-restart-survival.robot:
  297-331) stops up2 where it stands and asserts the settled interim
  after it and the one Stop at the end (the oracles section below).
  What no suite proves is the genuine gap of #402: an IPoE session
  with its address from the Accept's Framed-Pool through a
  failure-driven promotion, the RADIUS pool's prefix following it on
  the core, the IPoE flavour of the CP-managed move, and a Stop for a
  session that ends while its active member is dead.

### Sources read

- rfc2866: 2 (the Start at the start of service delivery and the
  Stop at its end, retry with backoff), 5.1 (Acct-Status-Type:
  Start 1, Stop 2, Interim-Update 3), 5.2 (Acct-Delay-Time, the
  Identifier changes with it), 5.3 and 5.4 (the octets "over the
  course of this service being provided", Stop only), 5.5 (one
  Acct-Session-Id for the Start and Stop of a session), 5.7
  (Acct-Session-Time, the seconds of service), 5.8 and 5.9 (the
  packets), 5.10 (Acct-Terminate-Cause: Lost Carrier "DCD was
  dropped on the port", Lost Service "service can no longer be
  provided; for example, user's connection to a host was
  interrupted", Admin Reset, Port Error "NAS detected an error on the
  port which required ending the session", NAS Error, NAS Reboot "the
  NAS ended the session in order to reboot non-administratively").
- rfc2869: 2.1 (interim accounting: the local value MUST override the
  Accept's, "all information in an interim message is cumulative",
  one generation in the retransmission queue, the MAY of a random
  delay between sessions), 5.16 (Acct-Interim-Interval "the number of
  seconds between each interim update", MUST NOT be smaller than 60,
  SHOULD NOT be smaller than 600).
- TR-459 (context/research/specs/tr-459.md): 4.4.5 (the switchover
  triggers: 2 "failure of an entire DBNG-UP", 9 "long connectivity
  fault detected by the DBNG-CP"), 4.4.7 (the UP's independent
  actions on its own logical port, nothing about a dead peer), 4.5.47.2
  (the CP-managed switchover, "it is left to implementation when
  reversion occurs"), 4.5.47.4 (the independent switchover: "if the
  cause of the switchover is a crash of the active DBNG-UP, step 5
  may not occur. The DBNG-CP may detect the fault via the heartbeat
  mechanism"), R-95 to R-101 (statistics queries and reports for
  accounting; R-99's MAY of the report as the trigger of a periodic
  accounting report; R-100 the Stop upon completion of the session
  deletion procedure; R-101 its counters aligned with the latest
  statistics available), R-129 to R-135 (Active/Backup across UPs,
  the forwarding state on every UP, R-135 prefixes that attract
  traffic to the active UP). Not in TR-459: any word on accounting
  across a switchover beyond R-99 to R-101.
- ADRs: 0021 (every feature carries its resilience behaviour; the
  fifth question), 0026 point 4 (the CP on UP state loss or long
  fault: the session deletion procedure "once AAA exists", resilient
  sessions retained and switched), 0029 (placement names the active),
  0031 points 1 and 10 (the baseline on the session context; the UP
  holds no accounting state), 0033 points 5 to 7 and 10 (the Stop
  after the active member's final report with the 10 s bound, "which
  is also what a Lost Service ending does at once"; the interim on
  the core's timer; the baseline as folded, member and floor, "a
  switchover sends no RADIUS packet"; Admin Reboot and NAS Reboot
  never apply), 0046 points 1, 2 and 4 with its amendments (R-174 by
  group membership, promotion on member loss at three missed
  heartbeats of 1 s, counter resets by dataplane epoch, "a member's
  forwarding since its last report is lost").
- Design: design/pppoe-and-radius.md "Accounting on the session
  context" points 5 to 7 (a contributor with no association is not
  waited for; what remains uncounted) and its resilience contract;
  design/access-handover-and-srg.md "Member loss and R-174"
  (declaring an association down, UpLost, the promotion);
  research/restart-survival.md RSV-3, RSV-6, RSV-16, RSV-23, the case
  matrix row "Active member dead (association lost)" and v0 defects
  D1 to D4.
- Code at osvbng f3ce622: internal/cp/server.go (the heartbeat
  defaults, `declareAfter`, `noteAssociationEnd`, `upLost`,
  `Associated`, `QueryStats`), internal/cp/access/promote.go
  (`OnUpLost`, `promote`), internal/cp/pipeline/accounting.go
  (`beginStop`, `completeStop`, `OnSessionStats`, `foldInto`,
  `tickAccounting`, `idle`), internal/cp/pipeline/pipeline.go
  (`OnSessionsDropped`, the placement view), cmd/osvbng-cp/main.go
  (the heartbeat flags).
- v0 (osvbng, provenance below): tests/16-ha-failover-radius-ipoe
  (the robot file, the topology, config/bng1/osvbng.yaml,
  config/freeradius/authorize and clients.conf,
  config/subscribers/subscribers.json), plugins/auth/radius/
  accounting.go, internal/aaa/accounting.go.
- Oracles: tests/13-radius-switchover (robot, topology, the
  FreeRADIUS authorize fixture, config/cp/active-up1.json and
  active-up2.json), tests/20-restart-survival (robot, topology,
  config/cp/config.json, config/freeradius/authorize),
  tests/osvbng.robot (`Accounting Should Hold`, `Radius Records`,
  `Radius Event Count`, `Radius Detail Last For`, `Stop Member`),
  tests/lib/radius-detail.sh.
- Vendors: context/research/specs/other_vendors lists RADIUS
  accounting as a feature line for 5x9 and RtBrick and nothing on
  interims or failover; the Nokia YANG is configuration. No vendor
  document in the corpus says what a BNG sends when a user plane
  dies: none.

### What the code does today on a member loss

The chain, with the instants that bound it:

1. The CP sends a heartbeat every `-sci-heartbeat-interval` (1 s)
   and declares the association down after `-sci-heartbeat-misses`
   (3) intervals with nothing from the UP (cmd/osvbng-cp/main.go:69-70,
   internal/cp/server.go:98-106, 149-150, `declareAfter` 527-529).
   An association ended by missed heartbeats is a lost member at once
   (`noteAssociationEnd` 540-544); `upLost` publishes TopicUpLost
   with reason ASSOCIATION (342-348). A new state epoch or the fault
   window publish STATE and FAULT the same way (333, 520, 843).
2. The Promoter (internal/cp/access/promote.go:160-199) acts on
   ASSOCIATION only with `promote-on-member-loss` set and on STATE
   and FAULT regardless, for every group whose `active-member` is the
   lost UP and whose `track-logical-port` is clear; `promote`
   (201-243) commits `active-member` to the first other member that
   is associated with its ports reported up, as a configuration
   generation (principal `cp:access`) the sci-render reconciler runs
   as the 4.5.47.2 switchover, logged "promoted on member loss",
   never reverted. With no such member it warns and does nothing
   (218-222): the dead member stays the placement's active.
3. Accounting learns of the move from the placement view alone
   (internal/cp/pipeline/pipeline.go:1091-1128); nothing in the
   pipeline listens to TopicUpLost. The new active's next report
   takes the switchover branch of `OnSessionStats`
   (internal/cp/pipeline/accounting.go:577-593): `foldFrom` is the
   dead member, `foldBy` is now plus `foldBound` (5 s, line 153), and
   the StatsQuery to the dead member fails at once with "not
   associated" (server.go:1197-1203), counted `stats-query-failures`
   (accounting.go:589-591). The fold completes on the timer at
   `foldBy` (689-695, counted `baseline-folds-without-answer`):
   `foldInto` (625-656) adds the dead member's last push less its
   base to the folded sum and makes the new member the contributor
   from its own last report as a backup. Nothing is sent and nothing
   is scheduled: the fold rewrites the record (693) and no interim
   follows it. The push period bounds what is lost: `pushInterval`
   (222-235) is the smallest of the profile's stats-interval (60 by
   default, line 215), the interim interval and the idle timeout.
4. The interim clock is `nextInterimAt` and nothing else (696,
   735-737); an interim that falls due while the fold is in flight
   waits for it and keeps its cadence (718-727). So no record marks
   the promotion today; the first record after it is the next
   interim on the interval, which counts both members.
5. A Stop for a live session never fires: `beginStop` (242-268) runs
   from the routine alone. A session ending after the promotion
   awaits the new active's final report (254-257) and not the dead
   member, since `p.store.Associated(old)` is false (258-260);
   `completeStop` (275-293) runs the fold first when it has not run
   (283-285), from the dead member's last push. A session ending
   while the dead member is still the placement's active (the window
   before the commit renders, or no eligible member) sends the Stop
   at once from what the core holds, counted
   `stops-from-baseline-no-report` (264-267), with the ending's own
   cause; one ending inside the 3 s before the declaration, while the
   dead member is still associated, waits `finalReportBound` (10 s,
   line 150) and goes on the timer (669-674, 753-757), counted
   `stops-from-baseline-bound-passed`.
6. Lost Service is the cause of the non-resilient drop
   (pipeline.go:1945, via server.go `dropUpSessions`) and of a
   context without an entity at Restore (pipeline.go:2091, 2109); no
   path gives it to a resilient session's member loss.
7. The idle verdict (769-790) reads the contributor's `movedAt`
   whatever its association: a group with a dead active and nobody to
   promote to (step 2's warn) idles its sessions out after the idle
   timeout with cause Idle Timeout, Stops from what the core holds.

### Options the sources leave open, and the recommendation

1. **A record marking the promotion, or the interval only.** The
   open decision for Brandon's grill. rfc2869 2.1 gives the interim
   an interval and makes every one cumulative; 5.16 names the
   interval the seconds between updates and floors it at 60; TR-459
   R-99 lets the CP use a statistics report as a trigger (a MAY, not
   a duty) and says nothing about a switchover; ADR 0033 point 7
   already decides "a switchover sends no RADIUS packet" and tests/13
   asserts it for the CP-managed move. An interim at the promotion
   would carry no attribute that names the move: NAS-Identifier is
   the CP's, one per server group (Decisions 2), every other
   attribute is the session's, and RAD-54 makes it a Stop less the
   cause, so the server could tell it from an interval record by
   timing alone; its counters would be the fold's, which is the dead
   member's last push and known to be short by up to a push period,
   so the marker would state a number the CP knows is stale; it is a
   second generation if an interim is in flight (RAD-55), and it
   would need a leaf or an ADR amendment (rule 8a) and a protocol-
   free rule across every frontend (rule 10). Recommendation: no
   record at the promotion, accounting continues on the interval;
   the move is visible where it belongs, the configuration
   generation with its message, the "promoted on member loss" log
   line and the group's state.changed, and the server sees it as the
   fold itself, the next interim counting both members. Decided
   (Brandon, 2026-11-15, through the question tool): the interval
   only; ADR 0033 amendment of 2026-11-15 point 3, RAD-83.
2. **The fold without an answer.** Point 7 falls back to the last
   push after `foldBound`; the code does so (step 3). The option is
   to fold at once when the query cannot be sent (QueryStats returned
   "not associated"), saving the 5 s hold and the interim it may
   delay. Recommendation: fold at once on that error, the wait buys
   nothing from a member with no stream; counted apart
   (`baseline-folds-no-association`) so the lab can tell it from a
   member that was asked and did not answer. Decided (Brandon,
   2026-11-15): fold at once; ADR 0033 amendment point 4, RAD-82. The
   association is read before the query is sent, not from the query's
   error, and outside the core's locks as `beginStop` reads it.
3. **The cause when nobody is promoted.** Step 7: a dead active with
   no eligible member idles its sessions out with Idle Timeout from
   a watermark no report has moved, where rfc2866 5.10's Lost
   Service, "service can no longer be provided", describes the
   subscriber's situation. Options: keep the verdict (the simplest,
   and wrong in name); withhold the idle verdict while the
   contributor is not associated, as ADR 0036 point 7 withholds it
   for a member that never reported (the counter
   `idle-verdicts-withheld` exists), and leave the session to its
   Session-Timeout, the operator, or the member's return; end the
   sessions of a group with no member to promote to with Lost
   Service at the declaration. Recommendation: withhold the verdict;
   the group's sessions are retained by R-174 and ADR 0046 point 1,
   so ending them on a guess contradicts both, and the idle rule
   says the subscriber was silent, which the CP cannot know with no
   one reporting. Decided (Brandon, 2026-11-15): withhold the
   verdict; ADR 0033 amendment point 5, RAD-85. The lab added one
   rule: the member's return alone does not resume the verdict, its
   first report after the gap restarts the clock, since the watermark
   is frozen for the whole outage and a return after an outage longer
   than the timeout would otherwise end every session at once.
4. **Acct-Delay-Time on the Stop of a session that ended with its
   member dead.** The ending's instant is `terminated_at` and the
   provider computes the delay from it (RAD-46); the 10 s hold of
   step 5 shows as Acct-Delay-Time 10 and an Event-Timestamp 10 s
   before the server's Timestamp. Nothing to decide; the suite reads
   both (exit assertion 10).

### v0's 16-ha-failover-radius-ipoe, audited

The suite (osvbng tests/16-ha-failover-radius-ipoe at bbcf9e00,
authors Brandon and BSpendlove on the robot and topology files, every
config file Brandon alone, by `git log --follow`; plugins/auth/radius/
accounting.go and internal/aaa/accounting.go Brandon alone; none of
the four external contributors touched any of them). Five IPoE
sessions from bngblaster (subscribers.json `"count": 5`, one stream
group at 1 pps) over FreeRADIUS 3.2.7 whose authorize returns
`DEFAULT Auth-Type := Accept`, `Framed-Pool := "radius-pool"` and
`Session-Timeout := 86400`; bng1 and bng2 in v0's HA pair with a 1 s
heartbeat (config/bng1/osvbng.yaml:145-151), the radius-pool
100.64.0.0/16 against the subscriber group's default-pool
10.255.0.0/16.

What it asserted: both nodes healthy and VPP answering; bng1 ACTIVE
and bng2 STANDBY; OSPF and BGP adjacencies to corerouter1 from both;
FreeRADIUS "Ready to process requests"; five sessions established;
`auth_accepts >= 5` on the RADIUS server stats; the session table
containing "100.64." and not "10.255."; stream traffic flowing; sync
updates on the active and a nonzero sync sequence on the standby;
`docker kill bng1`; bng2 at STANDBY_ALONE; a forced switchover over
the API (`{"force":true}`); bng2 ACTIVE; five sessions on bng2 still
with "100.64." addresses; traffic recovering after a stream
verification reset.

What it never asserted: any RADIUS accounting record (the detail
file is never read: no Start count, no interim after the failover,
no Stop and no cause); a flap count (bngblaster's report is not
read); the time the detection took beyond `20 x 5s` polls; a
promotion without the operator (the standby never promotes itself,
the test forces it); bng1's return (it is never started again, so
nothing about reversion or a second active); the address on the
standby before the failover (only the active's table is read, so
hot standby of the address is inferred from the restore, not
observed); the core's path to the RADIUS pool after the failover.

Defects the rewrite must not reproduce, from v0's code and the
notes above: the accounting counters were not synced to the standby
and a failover restarted them, so a Stop after it under-reported
(v0 defect 16 above; restart-survival D2, D3: the new active sent no
accounting and a Stop of zeros, the demoted node kept sending
interims and a second Stop); the regress check was dead code (D1);
sessions dropped during restore got no Stop (D4); every
Accounting-Request carried Acct-Delay-Time 0 (plugins/auth/radius/
accounting.go:41, `packet.Add(41, encodeUint32(0))`), NAS-Port as
the node-local `AccessIfIndex` (line 67, rule 5) and no
Acct-Terminate-Cause at all (no attribute 49 in `sendAccounting`);
interims every 60 s whatever the Accept said (v0 defect 4). Ours
hold one record with one contributor and the fold (ADR 0033 point
7), proven by tests/13 and tests/20, and the suite below adds the
Framed-Pool case v0 named and never accounted for.

### Oracles

**tests/20-restart-survival is the dead-member oracle with RADIUS
accounting.** `Stop Member` (tests/osvbng.robot:1193-1200) SIGSTOPs
every process of the container from the host: VPP, the agent and FRR
stop where they stand, the heartbeats with them, the disk keeps the
mirror. "The Active Member Stopped Dead Promotes up1 And Returns
Backup" (20-restart-survival.robot:297-331) waits up to 30 s for
"promoted on member loss" with `"active_member":"up-lab-1","was":
"up-lab-2"`, the group ACTIVE on up1, the core's best path from
up1's loopback, every flow moving and no flap; boots the member and
asserts the new dataplane epoch, `active-member` still up-lab-1 (no
reversion) and no deletion at its boot; then `A Member's Forwarding
Since Its Last Report Is Lost 10` (519-526: the loss allowance grows
by 10 s of the session's 30 upstream packets a second, the
stats-interval of config.json:57-58) and `The Group Held 1 2`
(417-442), which ends in `The Next Interims Count The Forwarding`
(444-463): a settled interim of each grouped session after the
case, its counters taken at its Event-Timestamp less `REPORT_AGE`
(7 s), within the allowance of what bngblaster sent, never more
than 2 percent plus 50 above it, and `Accounting Should Hold`
(tests/osvbng.robot:1174-1191): one Accounting-On in the file, exactly
one Start per Acct-Session-Id, no counter of any session lower than
its previous record. "Each Stop Counts What The Subscriber Sent
Through Every Member" (371-394) asserts exactly 3 Stop events (the
two grouped sessions and the ungrouped one), each grouped Stop
within the allowance of sent less lost, and the CoA's Class on the
Stop. So suite 20 already proves RAD-81's "no Stop for a live
session" and RAD-82's fold without an answer for IPoE and PPPoE,
with the address from the profile's pool (config.json:60-62, 93-95;
the authorize fixture returns Class and Session-Timeout, no
Framed-Pool), the CP-managed direction never exercised, and the
interim-marker question unasked: `Settled Interim` takes the first
interim after the case whatever its instant, so an interim at the
promotion would pass it unnoticed.

**tests/13-radius-switchover is the Framed-Pool oracle without a
failure.** One PPPoE user1 with `Framed-Pool := "radius-pool"`
(config/freeradius/authorize), the RADIUS pool as a second
SrgPrefix the core routes to the active member (RT-3), both moves
by configuration (config/cp/active-up2.json, active-up1.json).
"Switchover To up2 Sends No RADIUS Packet And Keeps The Address"
counts Access-Requests in the server's -X log and Start and Stop
events in the detail before and 5 s after the move and asserts
equal; "The Baseline Folds up1's Forwarding When up2 Reports" waits
for an interim above the last; "The Stop After A Switchover Reports
Both Members' Forwarding" compares the Stop's Acct-Input-Packets
with up1's final report (from the CP's "session stats" log line,
server.go:1066) plus up2's plugin counter, within -100 and +20
packets. Nothing dies in it.

**FreeRADIUS's detail file as the suites read it.** The detail
module writes one Accounting-Request per blank-line separated
record under `/var/log/freeradius/radacct/<client ip>/detail-*`
(13-radius-switchover.robot `${RADIUS_DETAIL}` for 172.31.100.10),
one `Attribute = value` per line; tests/lib/radius-detail.sh reads
it out of the container with `count`, `max`, `last`, `last-for` and
`records`, the last one emitting a JSON object per record with
Acct-Status-Type, Acct-Session-Id, User-Name, Class,
Acct-Terminate-Cause, the server's own `Timestamp`, Acct-Session-
Time, the four packet and octet counters with the Gigawords folded
in, and Event-Timestamp parsed from the server's rendering
("Nov  1 2026 08:29:41 UTC") to epoch seconds. `Radius Event Count`
(tests/osvbng.robot:1155-1167) counts (Acct-Session-Id,
Event-Timestamp) pairs, so a retransmission with a new
Acct-Delay-Time is one event. A Stop with Lost Service reads, in
that file, `Acct-Status-Type = Stop`, `Acct-Terminate-Cause =
Lost-Service` (the server's name for value 3; 20-restart-survival.
robot:545-546 asserts exactly that string for the ungrouped drop),
the session's `Acct-Session-Id`, `Acct-Session-Time` since
`established_at`, the counters from what the core held with
`Acct-Input-Gigawords` and `Acct-Output-Gigawords` always present
(RAD-58), `Event-Timestamp` at the ending's instant and
`Acct-Delay-Time` the seconds since it (RAD-46, RAD-59), then the
server's `Timestamp`; `Framed-IP-Address` the address bound at
Commit (RAD-43). For the dead-member case the file is the proof of
absence as much as of presence: no Stop event for the session's
Acct-Session-Id between the kill and the client's release, no
second Start, no Accounting-On, no record whose counters are below
the one before, and, under the recommendation, no Interim-Update
whose Event-Timestamp falls between the kill and the next interval.

### Rule 9 and rule 10 answers for the case

1. A second access protocol: the member-loss path has no protocol
   branch anywhere (UpLost, the Promoter, the configuration
   generation, the placement view, the fold on the next report, the
   Stop's source as the placement's active, accounting.go:297-307);
   tests/20 runs IPoE and PPPoE through it today. An L2TP session has
   no circuit placement yet and is deleted on its UP's loss
   (design/access-handover-and-srg.md "Member loss and R-174"), the
   gap already recorded there, not here.
2. A second transport: nothing in the chain names one; the RADIUS
   pool rides the group as a SrgPrefix like the profile's pool.
3. A non-VPP UP: the fold consumes SessionStatsReport and the push
   period; a UP that cannot push is polled (ADR 0033 point 6) and a
   dead one cannot be, so the loss bound is its push period for any
   UP; `dataplane_epoch` is optional (ADR 0046 point 4's fallback).
4. Hardcoded policy: `promote-on-member-loss` is a leaf (default
   true) and the heartbeat is two flags; `finalReportBound` and
   `foldBound` are constants ADR 0033 point 5 chose not to make
   leaves; a record marking the move would be new policy (option 1),
   the cause and the idle verdict with a dead active are a gap
   (option 3): both go to Brandon, neither is written into code
   first.
5. Backup here, Active elsewhere, both directions: the fold is
   symmetric and tests/20 runs it to up2 (the wiped mirror) and back
   to up1 (stopped dead), tests/13 both CP-managed directions; the
   returned member comes back backup and is never reverted (ADR 0046
   point 2, 20-restart-survival.robot:323-325), its reports as a
   backup are kept as last seen (accounting.go:569-570), and a later
   switch back takes the mark left at its fold-out (foldInto 630-634)
   so its forwarding counts once. What suite 30 adds is the IPoE
   session with the Accept's address through up1 dead, up2 active,
   up1 back backup, then the CP-managed move back to up1: the switch-
   back fold of a member that died and returned, with the Framed-Pool
   address on every member throughout. The partition cost of ADR 0046
   (two actives while a cut-off member lives) is out of scope, as
   there.

### The exit: tests/30-radius-failover

On the 13-radius-switchover topology (cp, up1, up2, the FRR core,
FreeRADIUS 3.2.7, bngblaster), IPoE: five bngblaster DHCPv4 clients
on one single-tagged N:1 circuit, every Accept carrying `Framed-Pool
:= "radius-pool"` (the RADIUS pool a SrgPrefix of the group beside
the profile's), `stats-interval` 10 on the service profile to bound
the loss as suite 20 does, `acct-interim-interval` 60, the fault
window 10 m so the outage is a restart and never a fault (ADR 0026),
DEV-1 alone with `Idle-Timeout := 30` for the last case. The
accounting username is the remote-id DEV-n, which is bngblaster's
session n: the pairing every counter check uses. Robot cases, each
named for what it proves:

1. "Five RADIUS Subscribers Come Online Through up1 With The Accept's
   Pool On Both Members" (RAD-86, RAD-87): five bng_ipoe sessions on
   up1 and on up2 with the same radius-pool addresses under the
   group's virtual MAC, five Starts, one Accounting-On, the core's
   best path for the RADIUS pool from up1's loopback (the case before
   it).
2. "The First Interims Count The Active Member's Forwarding" (RAD-47
   as tests/13): a settled interim per session, suite 20's sampling.
3. "The Active Member Stopped Dead Promotes up2 On Its Missed
   Heartbeats" (RAD-87; RSV-6): `Stop Member up1`; "promoted on
   member loss" with `"was":"up-lab-1"` within 30 s; the group ACTIVE
   on up2 in the tree and in bng_srg; the core's best path for the
   RADIUS pool from up2's loopback; every flow moving through up2;
   `Verify No Session Flaps` 0; the same five addresses on up2 under
   the virtual MAC; the loss allowance grows by 10 s.
4. "No Start Stop Or Access-Request Leaves For A Live Session Across
   The Death" (RAD-81, RAD-83): the Access-Request log count, the
   Start event count and the Stop event count unchanged from before
   the kill to 5 s after the promotion, `Accounting Should Hold`.
5. "The Interims Continue From up2 With up1's Last Report Folded"
   (RAD-82, RAD-83): `baseline-folds-no-association` moved by five
   and `stats-query-failures` and `baseline-folds-without-answer` not
   at all over gNMI; no Interim-Update event with an Event-Timestamp
   between the kill and the promotion plus the fold; the settled
   interim of each session after the case counts the forwarding
   within the allowance, never below the one before.
6. "up1 Boots With Its Disk And Returns Backup With Every Session"
   (ADR 0046 point 2): `Boot Stopped Member up1`; a new dataplane
   epoch; `active-member` up-lab-2 in the state tree; up1 BACKUP
   holding the five sessions with their radius-pool addresses,
   deleting nothing; both audits clean since; no flap.
7. "Switchover Back To up1 Over gNMI Sends No RADIUS Packet And Keeps
   The Addresses" (RAD-54, RAD-86; the IPoE flavour of tests/13):
   active-up1.json committed; the core's path follows; every flow
   moves; no Access-Request, Start or Stop during the move; flaps 0;
   the same addresses on up1.
8. "The Interims Continue From up1 With up2's Forwarding Folded"
   (RAD-54): up2 alive answers the StatsQuery, nothing is lost at this
   move, the next interims count both members.
9. "Each Stop Counts What The Subscriber Sent Through Every Member"
   (RAD-54, RAD-79, RAD-81): the clients' releases end the five
   sessions; flapped 0; exactly five Stop events; each `Stop Should
   Count` against bngblaster's sent less lost less the allowance,
   never above sent plus 2 percent; `Accounting Should Hold`; the
   sessions gone from both members.
10. "A Session Ending While Its Member Is Dead With Nobody To Promote
    To Stops At Once And Is Never Idled Out" (RAD-84, RAD-85):
    `promote-on-member-loss` cleared by a commit; the five clients
    online again through up1 (five new Starts); `Stop Member up1`;
    the association declared down and no promotion; after 40 s, no
    Stop for DEV-1 whose Idle-Timeout is 30 and
    `idle-verdicts-withheld` moved; a Disconnect-Request by DEV-2's
    Acct-Session-Id (tests/18's radclient, ADR 0045 point 7) answered
    Disconnect-ACK, its Stop in the detail within 15 s with
    `Acct-Terminate-Cause = Admin-Reset` and counters not below its
    last record, `stops-from-baseline-no-report` moved by one; the
    leaf restored, up1 booted back active, the clients stopped and
    the remaining four Stops with User-Request, ten Stops in all.
11. `make ci` clean; suites 03-srg-switchover, 13-radius-switchover,
    20-restart-survival and 25-l3vpn green beside the new one.

## Exit

- The ADR on the codec and the accounting record's lifecycle
  accepted; the osvbng-radius module in the ADR 0030 shape with its
  verifiers before the implementation; the eight decisions below
  are answered.
- Go, a test per ledger row where a unit test can prove it: the
  codec round trips against the three worked packets of rfc2865 7.1
  to 7.3 with the secret "xyzzy5461" (the hex dumps are the fixture:
  the User-Password hiding, the CHAP-Password, the Response
  Authenticator), the Length and padding rules (RAD-11, RAD-19,
  RAD-20), the Message-Authenticator in a request and verified in a
  reply, a stripped one refused under the default (RAD-60), the
  accounting RA (RAD-40); the transport against a fake server on
  localhost: the same bytes on retransmit and a new request toward
  the next server (RAD-8, RAD-16), the 256 identifier window and
  the queue (RAD-8), the schedule timing and the dead time with and
  without Status-Server (RAD-9, RAD-63), every server dead refusing
  with the counter, a Response Authenticator mismatch and an
  Identifier mismatch dropped and counted (RAD-13, RAD-39); the
  request builder per arm (RAD-6, RAD-7, RAD-15, RAD-21, RAD-61,
  RAD-64: IPoE with and without the password template, PAP, CHAP
  with the explicit challenge, the VSA with one and both evidence
  fields, no NAS-Port, no Event-Timestamp); the Accept reader
  (RAD-1, RAD-25 to RAD-29, RAD-31, RAD-33, RAD-53, RAD-57, RAD-62:
  the special Framed-IP-Address values, an unsupported Service-Type,
  an unknown pool or service profile refused, the interim interval
  precedence and floor, Framed-Route parsing, Class echoed, the
  Accept's User-Name in accounting); the accounting encoder (RAD-41
  to RAD-49, RAD-52, RAD-54, RAD-58, RAD-59: the gigawords split at
  2^32, Acct-Delay-Time advancing with a new Identifier on
  retransmit, the terminate cause per routine trigger, Accounting-On
  once per epoch); the pipeline tests for the accounting state
  machine on the session context (RAD-38, RAD-55, RAD-79: the Stop
  after the final report, a restart finishing a STOP_PENDING with
  the baseline, one interim generation in flight, the idle timeout
  ending a session through the routine, the switchover fold keeping
  totals monotonic); the module's verifiers.
- Lab, Robot (tests/<nn>-<name>, a FreeRADIUS 3.2.7 container with
  the v0 fixtures' shape in the topology, the detail file read
  through a `Radius Detail Max` keyword in tests/osvbng.robot): v0
  suite 05 ported as the IPoE RADIUS suite (the `$remote-id$`
  username against `DEFAULT Cleartext-Password`, Framed-Pool
  selecting the pool, Session-Timeout on the session, auth accepts
  and zero rejects on the state counters, an Interim-Update with
  nonzero octets and packets within one interval of 60 s set by the
  fixture's Acct-Interim-Interval, a Stop with Acct-Terminate-Cause
  User-Request on the client's RELEASE carrying at least the last
  interim's cumulative, Message-Authenticator present in every
  Access-Request as FreeRADIUS logs it; new cases: a server that
  drops every packet failing over to the second within one
  schedule, every server dead refusing the subscriber with the
  counter and the subscriber admitted once a server answers,
  Accounting-On once at a fresh journal and not on a CP restart);
  suite 06 after the pppoe frontend (PAP and CHAP each by the
  `protocol` pin, CHAP-Password and CHAP-Challenge in the request,
  the User-Name from the credential); suite 16's RADIUS half as a
  two-UP switchover on the srg-switchover lab with RADIUS
  authentication and accounting (the Framed-Pool address kept
  across the switchover in both directions, no RADIUS packet during
  it, the Stop after it reporting more than the last interim before
  it, sessions-flapped 0); suite 29's source-address half (the
  Access-Request seen by FreeRADIUS from the configured
  `source-address`, NAS-IP-Address equal to it), the VRF binding
  waiting on the bare-metal CP decision; suite 36 (the empty
  username refused) already covered by tests/04-ipoe-local; suite
  23 waits for the CoA issue. The idle timeout: a case in the IPoE
  RADIUS suite where bngblaster's session traffic stops and the
  session ends with cause Idle-Timeout within the idle timeout plus
  one interval.

## Decisions (Brandon, 2026-10-18)

Put to Brandon with a recommendation and answered in the session
that wrote this note; each is recorded where the option is chosen.

1. The codec: layeh.com/radius (MPL-2.0, an unmodified dependency
   under its section 3.3) for packets, attributes, dictionaries and
   the authenticators, with our own transport (identifier space,
   retransmit, failover, dead time, Message-Authenticator). An ADR
   records it with the accounting record's lifecycle.
2. NAS-Identifier: a mandatory `nas-identifier` leaf on the server
   group, one NAS identity per CP whatever the pppoe profiles say;
   the PPPoE AC-Name stays a pppoe profile leaf and is not reused.
3. The service profile selection attribute: Veesix-Service-Profile,
   vendor type 1 under the veesix ::networks enterprise number
   66471 (the IANA registry, Sources read), first row of the reader;
   Filter-Id read when the VSA is absent, so a standard-only fixture
   keeps working. v0's 32473 was the documentation number of
   rfc5612 and is not shipped.
4. `require-message-authenticator` default true: an Access-Accept,
   Access-Reject or Access-Challenge without Message-Authenticator
   is discarded; a server older than FreeRADIUS 3.2.5 needs the leaf
   set false by the operator.
5. Accounting-On once per new CP state epoch, Accounting-Off never:
   sessions survive a CP restart and stop.
6. The CP's RADIUS socket binds to `source-address` only at step 4;
   a kernel VRF binding (v0 suite 29's SO_BINDTODEVICE half) is a
   `bind-interface` leaf when a bare-metal CP needs it. The suite's
   source-address assertions port now. (2026-11-11: the leaf landed
   under research/radius-vrf.md, on the server and on the dynamic
   authorization listener, v0 29 ported as tests/24-radius-vrf.)
7. Accounting independent of the authentication provider: the
   policy's `authentication-group` and `accounting-group` as two
   leaves, so LOCAL authentication with RADIUS accounting is
   expressible (Acct-Authentic Local).
8. Acct-Session-Id allocated at the Identify stage and written on
   the admission record, so the Access-Request carries it (the
   rfc5176 3 SHOULD for CoA targeting).
9. Template separators (Brandon, 2026-11-01, #295, through the
   question tool, the recommendation taken): the separator rule in
   aaa.Expand for every template, the default nas-port-id-format
   unchanged; option-82's renderer moves onto it as its own issue.
   Options weighed: the rule for NAS-Port-Id only (two template
   rules in one tree), and v0's 0 for an absent tag.
