# ADR 0045 - Dynamic authorization: the DAS beside the RADIUS provider over protocol-generic core calls, scoped clients, the reply at commit, and the CoA-mutable set

- Status: Accepted (2026-10-27, Brandon: grilled in twelve questions
  over three rounds, every recommendation taken)
- Date: 2026-10-27
- Deciders: Brandon
- Issue: vbng #259
- Amended by: ADR 0060 point 7 (the CoA-mutable set gains
  Veesix-Upstream-Rate and Veesix-Downstream-Rate)
- Amended by: ADR 0062 point 10 (the CoA-mutable set gains
  Veesix-Nat-Pool; a CoA naming a new pool re-runs the services stage
  and the session gets a new block)
- Amended by: ADR 0056 (point 2: `listen-address` optional; unset,
  the server binds the unspecified address and replies from the
  address each request was sent to)

## Context

A RADIUS server cannot change or end a live session: nothing on the
CP listens on UDP 3799, and research/radius.md deferred RAD-75 to
RAD-77 to step 9. An ISP's policy server needs Change-of-Authorization
and Disconnect-Message (rfc5176) to apply a policy change without
waiting for the subscriber to reconnect, which is TR-459 4.5.33's
subscriber session modification and 4.5.45's CP-initiated
termination. research/coa-disconnect.md read rfc5176 in full,
rfc5080 2.2, TR-459 4.1, 4.4.10.1, 4.5.33, 4.5.45 and 4.5.46, v0's
listener and suite 23, radclient and accel-ppp, and ledgered DA-1 to
DA-38.

Three things in it are architecture rather than protocol choice.
Where the server lives: ADR 0033 point 1 confines the codec to
internal/cp/aaa/radius, while matching a session, locking its key and
re-running the services stage are the pipeline core's (ADR 0031
points 1 and 5). Who may act on which sessions: rfc5176 6.1 warns of
one provider disconnecting another's users on a shared NAS, the
wholesale deployment of M3. When the reply leaves and what a CoA may
change: rfc5176 2.3 demands atomicity and treats every attribute as
mandatory, and Note 3 makes an included attribute replace the stored
value. v0 got all three wrong: one listener in the RADIUS plugin
publishing a mutation event that each access frontend answered by
merging attributes into a map nobody read, any client acting on any
session, a Disconnect ACKed before anything ended, unsupported
attributes stripped rather than refused, no Request Authenticator
check and no duplicate detection (the note's fourteen defects).

## Decision

**The dynamic authorization server is part of the aaa component's
RADIUS provider package and calls two protocol-generic functions of
the pipeline core, Disconnect(Match) and Change(Match, Change); the
core owns matching, scope, locks, the services re-run and the one
routine. Clients are exact addresses with their own secrets, each
scoped to one server group. Every matching session is changed or
ended atomically and the reply leaves at journal commit. A CoA may
change the service profile, the session and idle timers, the interim
interval and Class; anything else is refused.**

1. **Placement.** `internal/cp/aaa/radius/das.go`, started with the
   provider, owns the socket, the client table, both authenticators,
   the duplicate cache, the Event-Timestamp check, attribute
   classification and the Error-Cause mapping. It never reads a
   session: it decodes a request into a `pipeline.Match` (the
   identification values and the client's scope) and, for a CoA, a
   `pipeline.Change` (optional fields, absent meaning unchanged), and
   maps the core's typed outcome to the reply. No access frontend is
   involved: PPPoE and IPoE sessions take one path (rule 9), and a
   later policy source (a gNMI action, a plugin) calls the same two
   functions.
2. **The configuration.** osvbng-radius gains `dynamic-authorization`:
   `listen-address` (mandatory when the container exists, no
   wildcard default, rule 8a), `port` (3799), `replay-window` (300 s)
   and `require-event-timestamp` (false); and
   `clients/client[address]` with `secret-key`, a mandatory
   `server-group` leafref and `require-message-authenticator`
   (false). The secret is chosen by the exact source address (rfc5176
   2.3, 6.1). Only the shard leader binds the socket (ADR 0011).
3. **Scope.** A client's server group is what NAS-Identifier and
   NAS-IP-Address are checked against (403 on mismatch), and the
   client sees only sessions whose AAA policy names that group for
   authentication or accounting. A session out of scope does not
   match: a request naming only such sessions is 503, never a code
   that confirms the session exists (rfc5176 6.1's authorization of
   sources for classes of sessions; tenant isolation).
4. **Authentication and replay.** The Request Authenticator is
   always verified, the Message-Authenticator whenever present, each
   failure silently discarded and counted (rfc5176 2.3, 3.4). One
   `replay-window` is both the duplicate cache's lifetime and the
   Event-Timestamp tolerance (6.3 requires them equal); the cache is
   keyed by source address, source port and Identifier, resends the
   cached reply for an answered duplicate, discards one in progress,
   and is replaced by a new Request Authenticator on the same key
   (rfc5080 2.2.2). Every reply carries Message-Authenticator as its
   first attribute. The cache is in memory on the leader; a failover
   loses it, which a replace-semantics CoA and an idempotent
   Disconnect (point 7) tolerate.
5. **Matching.** The identification set is exactly what our requests
   carry: Acct-Session-Id, User-Name (the name our accounting records
   carry), Framed-IP-Address, Framed-IPv6-Prefix, Framed-IPv6-Address
   (a documented extension), Calling-Station-Id as a MAC, NAS-Port-Id
   and the rfc4679 Agent-Circuit-Id and Agent-Remote-Id VSAs. Every
   one present must match (AND); at least one is required (402); an
   identification attribute we never send is 401. Every matching
   session in scope is acted on (rfc5176 3).
6. **Atomicity and the reply at commit.** The core computes every
   matched session's new context and entity and runs every check
   (the profile exists, each member's capabilities hold the new
   services, ADR 0032 point 5) before writing anything; any refusal
   NAKs and changes nothing. It then takes the key locks in sorted
   key order, writes the contexts and asserts the entities in one
   Apply batch, one generation, and the CoA-ACK leaves. The ACK does
   not wait for a UP's EntityStatus: the admission's rule (ADR 0033
   point 4), far inside a DAC's timeout, and a member that is away
   receives the generation at resync. A change equal to the current
   state ACKs without an Apply (TR-459 4.5.33 step 2). The context
   records are separate journal appends; a crash between them
   converges on the DAC's retransmission because every change is a
   replace.
7. **Disconnect.** The one routine (ADR 0031 point 7) for each
   matched session under its key lock, cause Admin Reset; a Class in
   the request replaces the context's before the routine so the Stop
   carries it (rfc5176 3.6 Note 4); the Disconnect-ACK, with
   Acct-Terminate-Cause 6, leaves once every entity deletion is
   journaled (TR-459 4.5.45). A session already ending (its Stop
   pending) counts as disconnected and is ACKed with its Stop
   untouched. Only identification attributes, Proxy-State,
   Message-Authenticator, Event-Timestamp and Class are accepted;
   Framed-IP-Address identifies a Disconnect although the 3.6 table
   marks it 0, following section 3's list and section 7's trace.
8. **The CoA-mutable set.** Veesix-Service-Profile, or Filter-Id
   when the VSA is absent (the Accept's rule, one value only),
   Session-Timeout (N more seconds from the CoA's receipt, 0 lifts
   the limit), Idle-Timeout (0 lifts it), Acct-Interim-Interval
   (floored at 60 and under the profile's local value, rfc2869 2.1,
   5.16) and Class (replacing every Class for later accounting).
   State is echoed, never interpreted. Every other attribute is 401,
   including Framed-Route (no driver installs it yet, ADR 0038 point
   4) and the addressing attributes (identification only, Note 6); a
   value we cannot apply is 407; a CoA with no change is 402; any
   Service-Type is 405, so Authorize Only is unsupported and never
   ACKed.
9. **The services re-run.** The session context keeps the AAA layer
   (the provider's timers and interval) apart from the resolved
   values, so a CoA replaces the AAA layer or the service profile and
   the services stage re-runs over the layers with the existing
   precedence (the AAA value over the service profile's). The entity
   is re-asserted through install, the one place an entity is
   applied, so a CoA changes whatever the services stage resolves,
   the stats push and the MSS clamp today and QoS, ACL and NAT when
   they land, with no CoA code per service.
10. **Resilience** (rule 10). The re-asserted entity reaches every
    member placement names, the backup as well as the active (TR-459
    4.4.10.1, ADR 0021, ADR 0028); the timers live on the context or
    derive from it, so a CP restart or failover keeps the CoA's
    effect; a switchover changes who forwards, the CoA what both
    hold, and the entity carries nothing member-specific. There is no
    CoA-specific HA path.
11. **The implementation issues**, in order: vbng #261 (the DAS and
    Disconnect: points 1 to 5 and 7, the state tree's counters and
    drops) and vbng #262 (CoA: points 6, 8 and 9). The exit suite is
    tests/18-radius-coa, v0 suite 23 on a two-UP group with a
    switchover in both directions.

Ledger mapping: DA-1 to DA-18, DA-20 to DA-24, DA-28, DA-29, DA-31
and DA-35 close with #261; DA-25, DA-26, DA-33, DA-34 and DA-36 to
DA-38 with #262; DA-19 and DA-32 are n/a and DA-27 deferred with the
reasons in the note. Each row closes with the test the design doc
names, not with this ADR.

## Consequences

- The osvbng-radius module grows a container and a state subtree; the
  RADIUS provider gains a socket on the leader and the Helm chart a
  UDP port whose source address must survive to the pod
  (externalTrafficPolicy Local or host networking).
- The pipeline core gains Match, Change and the two calls; the
  session context gains the AAA layer's fields, written at Commit and
  restored; the routine is unchanged and gains a second Admin Reset
  caller beside the operator's clear.
- A DAC that sends a value we never expose, a Service-Type or an
  attribute outside the set is refused with a reason rather than
  half-applied; a deployment that wants renumbering or full
  re-authorization by CoA waits for an Authorize Only issue.
- A CP failover inside the replay window forgets the duplicate cache;
  the cost is a CoA re-applied (idempotent) or a Disconnect ACKed
  twice.
- The partial window of point 6 exists between context appends; a
  journal batch across record kinds would close it and is not built
  for this, since the DAC's retransmission already converges it.

## Alternatives considered

- **A dynamic authorization component of its own:** needs the codec
  outside its package (ADR 0033 point 1) and a second owner of
  session lookups; rejected.
- **CoA in each access frontend (v0):** every access protocol
  re-implements it and the core's services stage is bypassed; rejected
  by rule 9.
- **An unscoped client list with CIDR hosts (v0):** one secret for
  many sources and any client touching any session; rejected by
  rfc5176 6.1 and tenant isolation.
- **Reusing the RADIUS servers list as the clients:** couples
  authentication servers and DACs and cannot express a DAC that is
  not an authentication server; rejected.
- **NAK 508 for several matching sessions:** allowed by rfc5176 2.3,
  rejected because a DAC targeting by User-Name is the common case and
  the core can be atomic.
- **The reply after the active member's EntityStatus with a
  rollback:** a second write path, a timer racing the DAC's, and a
  rollback the backup must follow; rejected for the admission's rule.
- **Session-Timeout from establishment:** a value below the session's
  age would end it at once, which is Disconnect's job; rejected for
  accel-ppp's from-receipt meaning.
- **Authorize Only now:** a re-authorization path nobody has asked
  for at step 9; rejected for 405 until a customer needs it.
