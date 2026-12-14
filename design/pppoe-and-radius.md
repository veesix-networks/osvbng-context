# PPPoE and RADIUS (phase 1 step 4)

Living design for the second access protocol and the first RADIUS
client under ADR 0030 (module shape), ADR 0032 (the frontend's entity
and ending, the cause, the LCP echo offload contract), ADR 0033 (the
codec boundary, accounting as a lifecycle on the session context) and
ADR 0021 (resilience on every feature). Research: research/pppoe.md
(PP-1 to PP-88) and research/radius.md (RAD-1 to RAD-80); the options
each note records are the leaves and the branches below, and this
document does not repeat their reasoning. The modules landed before the
implementation (vbng #148, issue #147); the implementation issues (the
pppoe frontend on the ADR 0032 seam, the RADIUS provider and
accounting on ADR 0033, the bng_pppoe plugin with the agent's
capability bit and event, the suites) extend this document and close
the ledger rows the mapping below names. A row closes in its research
note with the test the mapping promises, never with this document.

The step 3 record is design/subscriber-management.md: the root, the
subscriber profile as the protocol-neutral hub, the pools, the local
AAA, the ipoe module, the records, the DHCPv4 engine, the providers,
the one routine. Everything here augments that tree and reuses those
pieces; a PPPoE subscriber takes its policy, service profile and pool
from the same subscriber profile a DHCPv4 client does, which is the
rule 9 question 1 answer in one sentence.

## The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The PPPOE protocol: pppoe profiles (discovery and PPP delivery only), the circuit binding beside `ipoe-profile`, the session's PPPoE evidence | `osvbng-pppoe`, `internal/cp/pppoe` | PP-7, PP-23, PP-44, PP-81, YM-18 to YM-20 |
| The RADIUS provider: server groups and servers under `aaa`, the policy's `radius` selections, the service profile's interim override, the session's accounting state | `osvbng-radius`, `internal/cp/aaa/radius` | RAD-3, RAD-14, RAD-23, RAD-53, RAD-57, RAD-60, RAD-63 |
| The template rule shared by `username-format`, `password` and `nas-port-id-format`, and the separator rule (#295, research/radius.md "Template separators") | `aaa.CheckFormat`, `aaa.Expand` | - |
| The frontend seam: `Entity`, `Ending`, `TerminateCause`, SessionEvent on the bus, the capability accessor, `tx_magic` and `rx_magic` | `internal/cp/pipeline`, `internal/cp`, `api/proto/osvbng/{up,journal}/v1` | PP-80 to PP-88, ADR 0032 points 1 to 6 |
| The accounting lifecycle: the context fields, the `Accounting` provider interface, the stop step of the one routine, the interim, the baseline, Accounting-On, the idle timeout | `internal/cp/pipeline`, `internal/cp/aaa/radius`, `internal/journal` | RAD-38, RAD-39, RAD-50, RAD-55, RAD-78 to RAD-87, ADR 0033 points 2 to 10 and its amendment of 2026-11-15 (the dead member) |
| The echo on the UP: the bng_pppoe plugin's rule, the driver's PppoeSession programming and backup gate, the agent's capability bit and SessionEvent | osvbng-vpp `bng_pppoe`, `internal/dataplane/vpp`, `internal/agent` | PP-82, PP-84 to PP-87, ADR 0032 points 7 and 8, ADR 0034 |

## The tree

```
subscriber-management
  service-profiles/service-profile[name]
    config: + acct-interim-interval              radius, by augment
  aaa
    policies/policy[name]
      config: authentication-provider (+ RADIUS)  radius adds the identity
      radius/config: authentication-group, accounting-group, password,
                     nas-port-type, nas-port-id-format
                                                 radius, by augment (own
                                                 config and state: a config
                                                 container holds leaves only)
      radius/state:  + counters/refused
    radius/server-groups/server-group[name]      radius, by augment
      config: nas-identifier, dead-time, require-message-authenticator
      state:  + counters/refused, queue-overflow
      servers/server[address]
        config: auth-port, acct-port, secret-key, source-address,
                timeout, retransmit-attempts, status-server
        state:  + dead-since, counters/... (+ socket-errors,
                unmatched-replies, status-server-probes, #229)
    radius/drops/drop[reason]/state: count    radius (#229: the Accept
                                                 anomalies)
  pppoe/profiles/profile[name]                   pppoe, by augment
    config: ac-name, service-name-policy, service-names, authentication,
            max-payload, echo-interval, echo-misses, restart-timer,
            max-configure, max-terminate, max-failure
  subscribers/subscriber[id]/state
      pppoe: profile, session-id, service-name, host-uniq,
             agent-circuit-id, agent-remote-id, local-mru, peer-mru,
             local-magic, peer-magic, authentication-protocol,
             authentication-outcome, ipcp-opened    pppoe, by augment
      accounting: session-id, state, username, interim-interval,
                  terminate-cause                   radius, by augment

access/circuits/circuit[id]/config
    + pppoe-profile                                pppoe, by augment
```

Two modules, both augments, nothing in the root changed: the extension
recipe of subscriber-management.md holds for the second protocol and
the third provider. The `radius` container under the policy entry has
its own `config` and `state` rather than leaves inside the policy's
`config`, because the conventions keep a `config` container to leaves
(YM-11) and the group references, the password and the NAS-Port-Id
template are one concern with one verifier; it is the shape the
circuit's `handover` already takes. The subscriber's `accounting`
block is the radius module's although the record fields are the
core's (ADR 0033 point 3): a session under a policy with no accounting
group shows it as NONE, and the block is filled by the radius
module's provider as the `dhcpv4` and `pppoe` blocks are by theirs,
each from the record's evidence arm (design/operational-state.md "The
subscribers tree").

## The pppoe profile

Every leaf is a choice research/pppoe.md records, delivery only; the
test of subscriber-management.md applies (would an IPCP client need
the same value: if yes it is the subscriber profile's or the pool's).

- `ac-name`, mandatory with no default (rfc2516 5.2, App A 0x0102;
  the CHAP Name of rfc1994 4.1). A profile without it is refused at
  commit; a circuit without a profile answers no PADI, counted. It is
  not the NAS identity RADIUS sees.
- `service-name-policy`, ACCEPT_ANY by default (rfc2516 sec 9
  RECOMMENDED) or ACCEPT_LISTED with `service-names`; an empty list
  under ACCEPT_LISTED is the section's second policy. The verifier
  `pppoe-service-names` refuses a list under ACCEPT_ANY: nothing reads
  it there, and a list silently ignored is the misconfiguration the
  username-format verifier already refuses to let through.
- `authentication`: CHAP_THEN_PAP (rfc1334 sec 2, the default),
  CHAP_ONLY, PAP_ONLY, NONE. NONE exists for the lab and for wholesale
  circuits an LNS authenticates and is never the default (rule 8a).
- `max-payload`, 1492 to 9000, default 1492 (rfc2516 sec 7, rfc4638
  4 and 5.1): the default never echoes PPP-Max-Payload. The frontend
  caps the MRU at the lesser of the tag and `max-payload`; rfc4638
  5.1's cap is the lesser of the tag and the interface MTU minus 8,
  so the verifier `pppoe-max-payload` (issue #357, vbng #359) refuses
  a commit in which `max-payload` plus 8 (the 6 octet PPPoE header and
  the 2 octet PPP Protocol field) exceeds the `mtu` of a port a circuit
  bound to the profile rides, on any user-plane holding that port. It
  fires whichever side moved: the profile raised, the port lowered, a
  circuit rebound or moved to another port. The refusal names the
  profile, the circuit, the port and the user-plane. An unset `mtu` is
  1500 (ADR 0052 point 4), which the default 1492 fills exactly. VLAN
  tags add nothing: the port's `mtu` is the Ethernet payload, VPP's
  frame allowance is the 14 octet header and two tags beyond it
  (vnet/ethernet/interface.c `frame_overhead`), a circuit carries at
  most two tags, and its sub-interface takes the port's L3 MTU
  unchanged. A circuit bound to no pppoe profile is not read. The
  first decision (Brandon, 2026-10-18) was the range alone until the
  port entity and its `mtu` leaf existed; they landed with vbng #346.
- `echo-interval` (default 30, 0 disables the offload: TR-459 R-28,
  ADR 0032 point 8) and `echo-misses` (default 3, at least 1): the
  LcpEchoOffload the entity carries (ADR 0032 point 7).
- `restart-timer` (3 s), `max-configure` (10), `max-terminate` (2),
  `max-failure` (5): rfc1661 4.6's MUST be configurable with its
  SHOULD defaults, shared by LCP, IPCP and the CHAP Challenge retry,
  all at least 1 by range. No backoff.

Nothing here names a UP, a port or a handle. A session captures its
profile at admission and is never re-read against it: a changed
profile reaches new admissions, so every change under `pppoe` is
hitless, as under `ipoe`. The session's `pppoe` state block is the
protocol arm of the session-context record (ADR 0032 point 1: both
MRUs and both magics live there so `Entity` rebuilds the offload from
the record alone).

The local user's credential (Brandon, 2026-10-18; built in vbng #152):
osvbng-aaa's user has an optional `password` leaf, sensitive, the local
provider's PAP comparison and CHAP secret (rfc1994 4.1).
It is optional because many deployments identify the line by the
Agent-Remote-Id in place of a password: a user matched by
`$remote-id$` in the username format with no password is admitted
under `authentication NONE` or `PAP_ONLY` whatever password the peer
sent, and a CHAP Response for a passwordless user is refused with
that reason, since nothing can verify it. The leaf is the aaa
module's, not an augment from osvbng-pppoe, because the provider that
reads it owns it. The local store exists to spare a small deployment
a database and stays that minimal: a plain optional password, no
hashing scheme, nothing the IPoE user does not already have.

## The osvbng-radius module

Shaped after openconfig-aaa's server-group and openconfig-aaa-radius,
with the differences the note records: no `type` leaf (the container
is RADIUS by construction), the NAS identity on the group, the secret
and the source address per server, our counters.

- The group: `nas-identifier`, mandatory with no default (rfc2865
  5.32; research/radius.md Decisions 2: one NAS identity per CP,
  never NAS-IP-Address, rule 5); `dead-time` (30 s); `require-message-
  authenticator` (true, Decisions 4; rfc2869 5.14, CVE-2024-3596).
  At least one server by `min-elements`.
- The server: `address` (IPv4; an IPv6 address is refused by the type
  until NAS-IPv6-Address lands at step 6, RAD-71), `auth-port` 1812
  and `acct-port` 1813 (rfc2865 sec 3, rfc2866 sec 3), `secret-key`
  (mandatory, at least one octet by length: rfc2865 sec 3's MUST NOT
  be empty; the SHOULD of sixteen is not refused because the lab's
  secret is nine and verifiers have no warning channel; `osvbng:
  sensitive`), `source-address` (the client identity the server keys
  the secret on, rfc2865 sec 2 and 3, and the NAS-IP-Address sent;
  unset, neither), `timeout` 3 and `retransmit-attempts` 3 (at least
  1 each), `status-server` false (rfc5997 4.1). The state carries the
  per-server counters of research/radius.md (Counters and state) and
  `dead-since`; the group's state `refused` and `queue-overflow`.
- The policy's `radius`: `authentication-group` and `accounting-group`
  as two leafrefs (Decisions 7: LOCAL authentication with RADIUS
  accounting is expressible), `password` (the IPoE User-Password
  template, rfc2865 4.1; `osvbng:sensitive`), `nas-port-type` 15
  (rfc2865 5.41), `nas-port-id-format` with `$circuit$` and the
  username-format variables, default `$circuit$:$svlan$.$cvlan$`
  (rfc2869 5.17, rule 5), rendered by aaa.Expand's separator rule
  (`ac-x`, `ac-x:300`, `ac-x:100.7`; #295). The verifier `radius-policy`: a RADIUS
  policy names an `authentication-group` and no other provider may
  name one; ACCEPT_ALL with an `accounting-group` is refused (rfc2866
  5.6); `password` and `nas-port-id-format` expand known variables
  only, through `aaa.CheckFormat`, which the username-format verifier
  now shares. The group leafrefs are the datastore's.
- The service profile's `acct-interim-interval`, 60 or more (rfc2869
  5.16 MUST NOT be below 60): set, it overrides the Accept's
  Acct-Interim-Interval (rfc2869 2.1 MUST, RAD-53); unset, the Accept
  decides; neither, no interims.
- The session's `accounting` block: Acct-Session-Id, the lifecycle
  state (NONE, START_PENDING, STARTED, STOP_PENDING), the accounting
  username, the interval in force, the terminate cause with rfc2866
  5.10's values (ADR 0032 point 3, ADR 0033 point 2).

Every change is hitless: a server's secret, address or schedule is
read by the next request and in-flight requests finish on the old
socket; a policy's selections and the interval are captured at
admission; nothing here touches an entity.

`osvbng:sensitive` had no consumer before `secret-key` and `password`.
Decided with Brandon (2026-10-18): both leaves carry it now, and the
redaction of sensitive leaves in gNMI Get and Subscribe and in the
state view (which re-exports every config leaf by convention) lands
with the RADIUS provider issue, the first consumer. Commit logs carry
counts, never values, so nothing leaks before then beyond what an
authenticated gNMI principal already configured. The redaction was
taken out again on 2026-12-02 (ADR 0061's amendment, vbng #541): the
commit logs' rule stays and is the half of `osvbng:sensitive` that
binds.

## The frontend seam (ADR 0032)

As built by the pppoe frontend issue (vbng #152, issue #151), each
point with its home:

1. `pipeline.Frontend` has `AccessProtocol()`, the identity its
   records name and the core routes by, `Entity(sc *SessionContext,
   common EntityCommon) *upv1.Entity` and `Ending(sc, cause)`.
   `Commit` journals the context, then asks the frontend the record
   names for the entity and applies it; a renewal re-asserts the same
   entity from the record the core holds in its index. `terminate`
   deletes the entity kind the frontend built; a key with no record
   withdraws every registered kind, since a deletion of an absent
   entity is a no-op. `Restore` asks the frontend for the kind it
   checks the store for, and refuses a record naming a protocol no
   frontend serves, as `Commit` does. The ipoe frontend's `Entity`
   is the IpoeSession the core built before; the pppoe frontend's
   wraps the common fields in a PppoeSession with the wire session
   id, `ppp_mtu` (the peer's MRU) and the LcpEchoOffload with both
   magics from the record's pppoe arm (`PppoeEvidence`, which also
   carries both MRUs, the echo interval and misses captured at
   admission, the authentication protocol and outcome). The pppoe
   frontend's memory is derived from that record: a session frame it
   does not know is rebuilt from `FrameContext.Context(key)` (LCP and
   IPCP Opened, both magics, the outcome) and never renegotiated.
2. `Frontend.Ending(sc, cause)` is called once by `terminate` after
   the journal holds the deletions, on every path (the frame, the
   timer, the server's drops, Restore's withdrawals with Lost
   Service), synchronous and non-blocking, and not when the store
   refused the deletion. The pppoe frontend's closing set reads the
   cause and how the link ended: nothing for a PADT received; the
   PADT one Restart time after the Terminate-Ack we sent; the PADT at
   once for Lost Carrier and Lost Service and when LCP already sent
   its Terminate-Requests to their end (a Terminate-Ack or
   Max-Terminate: rfc1661 3.7, the sender disconnects); else
   Terminate-Request at the Restart timer up to Max-Terminate, then
   the PADT, the peer's Terminate-Ack bringing the PADT at once. The
   goodbye is injected by circuit and client MAC through
   `Pipeline.Inject` toward the circuit's active member, which is the
   group's `active-member` or the holder of an ungrouped circuit's
   port, from the running tree. A session not yet installed sends its
   goodbye itself, since the core has no record to call Ending for.
   The ipoe frontend's `Ending` is a no-op.
3. `TerminateCause` in `api/proto/osvbng/journal/v1` with rfc2866 5.10's
   names and values; `Terminate(key, cause)` on the frame and timer
   paths; the trigger map is research/radius.md's table (RELEASE, a
   PADT and an LCP Terminate-Request User Request; lease expiry and
   KEEPALIVE_TIMEOUT Lost Carrier; the server's drop and a restart's
   withdrawal Lost Service; the session timeout Session Timeout;
   DECLINE, a refused credential and a peer that rejects what the
   link needs User Error).
4. The server publishes every SessionEvent on `TopicSessionEvents` as
   it arrived, keyed by the reporting UP; `Pipeline.OnSessionEvent`
   runs KEEPALIVE_TIMEOUT through the one routine with Lost Carrier
   under the key's lock, and counts and drops an event from a member
   placement does not name as the circuit's active, one for a session
   not on record (unknown, or a repeat for one already ended), any
   other type until it has a consumer, and an ending the lock
   refused (the UP repeats).
5. The server keeps each association's Hello Capabilities
   (`Capabilities(logicalUP)`, absent while not associated); the
   `FrameContext` exposes `Members()` (every UP placement names for
   the circuit) and `Capabilities(up)`; the pppoe frontend checks
   `lcp_echo_offload` on every member at the PADI and answers nothing
   without it, with a counter and a log line naming the UP.
6. `LcpEchoOffload.tx_magic` and `rx_magic` in `api/proto/osvbng/up/v1`,
   `make proto-breaking` the proof. Two more non-breaking additions
   the frontend needed: `CpFrame.protocol`, so the UP picks the
   ethertype of a PPPoE payload (the driver's framing by that field
   lands with the plugin issue; unset keeps the IP-up rule), set by
   `FrameContext.Reply` from the frame's protocol and by `ReplyAs` for
   a reply of another stage (the LCP Configure-Request that follows
   a PADS); and the `PppoeEvidence` arm of the session context.
7. and 8. As built by the plugin issue (vbng #155; vbng-vpp #4 and
   #5; ADR 0034 for the shape): `bng_pppoe` holds a session as one
   pool entry found by a bihash on (client MAC, session id) upstream
   and by a DPO on the client's host route downstream, no interface
   per session. `bng-pppoe-input` decapsulates IPv4 of a programmed
   session into its VRF after the source check, answers a received
   Echo-Request in place with tx_magic and the Identifier and Data
   kept, consumes an Echo-Reply, verifies both against rx_magic when
   set, punts every other control frame through `bng-punt-shm-tx`,
   and punts the echoes of a session it does not hold or whose offload
   is off. A main-thread timer wheel generates an Echo-Request per
   interval, counts a miss per interval with no valid echo since the
   last request, raises `bng_pppoe_keepalive_event` on the
   `max_missed`-th miss, stops generating, keeps forwarding and the
   session, repeats the event once per interval while silent and
   resumes on the peer's next valid echo. `bng_pppoe_group_set_backup`
   is the gate, per group since api 2.0 (ADR 0065 point 4; per port
   before): nothing generated or answered for a session of a marked
   group, the count held at zero. The driver (`internal/
   dataplane/vpp/pppoe.go`) turns the PppoeSession entity into the
   plugin's add with the circuit's tags, the port's MAC or its group's
   virtual MAC, the VRF's table and the offload with both magics,
   adopts the plugin's sessions from its dump, marks a group's logical
   ports backup or active on every group state change, maps the
   plugin's keepalive event to the contract's SessionEvent for the
   agent, and frames an injected payload by `CpFrame.protocol`. The
   agent's Hello carries the dataplane's `Capabilities()` with
   `lcp_echo_offload` true only when the driver reports bng_pppoe with
   echo support, and an attach whose capabilities differ from the
   last Hello re-associates. `echo-interval 0` installs the entity
   with `enabled=false`; the UP punts echoes and the CP's answer path
   (the one that serves the window between LCP Opened and the install)
   answers them. The lab proofs: tests/07-pppoe-local (one UP),
   tests/10-pppoe-switchover (the gate and the generation following
   the group's state in both directions, the keepalive timeout through
   the routine; closes PP-85), tests/08-pppoe-max-payload (the MRU on
   the plugin's session, the MRU enforced at the encap) and
   tests/09-pppoe-cp-restart (pppd across a CP restart with the UP
   answering throughout). The first run of suite 08 found the input
   node checking the echo length before the LCP code, so a bare
   Terminate-Request was dropped as a truncated echo (vbng-vpp #7).

The credentials arm, as built: `AuthRequest.Credentials` carries the
protocol ("", "PAP" or "CHAP"), the PAP password, or the CHAP
Identifier, Challenge Value and Response Value; `Evidence.PeerID`
carries the PAP Peer-ID or the CHAP Name, and `$peer-id$` is a
username-format variable (empty for a protocol without one), so the
policy's format builds the username for PPPoE as for IPoE: `$peer-id$`
for the classic PPPoE deployment, `$remote-id$` for a line identified
by the access node. The core carries the arm and reads none of it. The
local provider compares the user's `password` whole for PAP and
recomputes MD5 over the Identifier, the secret and the Challenge Value
for CHAP (rfc1994 4.1); a user without a password is admitted under
PAP whatever the peer sent and under NONE, and refused under CHAP with
that reason. A RADIUS provider sends the PAP password as User-Password
and the CHAP triple as CHAP-Password and CHAP-Challenge (research/
radius.md), with User-Name the policy's product.

Two choices the research note left to the implementation, made as the
specs require: a peer that Configure-Rejects the
Authentication-Protocol option closes the link at once with
Terminate-Request (rfc1661 5.4: the next request MUST NOT include a
rejected option, so repeating it until Max-Configure, the note's
wording, would contradict the section; an unauthenticated peer is
never admitted unless the profile says NONE), and the session is
installed before our IPCP Configure-Ack leaves in both orders of the
automaton (a Commit the journal refuses answers nothing and moves
nothing, so the peer's retransmit tries again), which is TR-459
4.5.2.2's programming before the IPCP ack.

## Accounting on the session context (ADR 0033)

As built (vbng #161, issue #160):

1. layeh.com/radius at the pinned pseudo-version, imported by
   `internal/cp/aaa/radius` only; `internal/arch` holds the rule. The
   package holds the transport (`transport.go`): one socket per
   server bound to `source-address` and opened at first use, the
   256-identifier window with the bounded wait, the same bytes on
   retransmit, a new request on failover in list order, dead time
   with the request or Status-Server as the probe, Message-
   Authenticator computed last (`packet.go`) and verified on every
   reply that carries one. A source address the host does not hold
   is a socket error that moves to the next server without a dead
   marking.
2. The session-context record carries `accounting_state`,
   `terminate_cause`, `terminated_at`, `class`, `accounting_username`,
   `acct_interim_interval_seconds`, `nas_port_id` (rendered once at
   Commit), `acct_authentic`, `ipv4_address` (the address bound, for
   the Stop after the lease is gone; with `ipv6_address`,
   `delegated_prefix` and `slaac_prefix` it follows the binding, so a
   family released before the ending is absent from the interims
   after it and from the Stop: rfc2866 4.1's address of the user, an
   address the user no longer holds may be another's by then;
   Brandon, 2026-11-08, #347, where tests/11's case had assumed the
   DHCPv6 RELEASE always ends a dual-stack session), `framed_routes`,
   the arrival's
   tags and the auth evidence (so a LOCAL session's NAS-Port-Id
   renders from the record), and the baseline as four things: field
   11 is `folded`, plus `accounting_member`, `accounting_member_base`,
   `accounting_floor` and the switch-back mark (point 7).
   `member_base` is the contributing member's
   counters at the instant it became the contributor, a refinement of
   ADR 0033 point 7 the switch back needs: a member's counters are
   cumulative since the session was installed on it, so a member
   folded once and active again contributes current minus base, never
   what was folded already. The admission record carries the
   Acct-Session-Id from Identify.
3. `pipeline.Accounting` is the provider interface: `Plan` at Commit
   (enabled, the interval after the profile's override, the
   NAS-Port-Id, Acct-Authentic), `Start`, `Interim`, `Stop`, `On` and
   `Groups`; the provider reports every acknowledgement to
   `Pipeline.AccountingAcked` (the `Acknowledger` it is built over)
   and the core alone rewrites the record. At restore the core hands
   the provider every START_PENDING session's Start and every
   STOP_PENDING context's Stop.
4. The Start leaves at Commit after the START_PENDING record and
   before the Apply; the acknowledgement rewrites STARTED; an
   unacknowledged Start retries on the provider's backoff forever
   (the group's first server's timeout doubling to 60 s) and never
   tears the session down.
5. `terminate` deletes the context under the session id and writes
   it STOP_PENDING under its Acct-Session-Id, with the cause and the
   instant, so a subscriber back under the same key within the
   Stop's window never collides with the pending record; the Stop
   follows the active member's `final=true` report (the server
   publishes every SessionStatsReport on `TopicSessionStats`), or the
   baseline after 10 s, or at once for Lost Service and for a member
   that has no association to report through; the acknowledgement
   deletes the record; a STOP_PENDING context at restore goes again
   with Acct-Delay-Time from `terminated_at`; a Stop whose Start was
   never acknowledged drops the pending Start and goes alone.
6. The core's timer drives the interim from the context's interval,
   the first at the interval plus a uniform offset of up to 10
   percent, then every interval, from the counters the core holds;
   one generation in the provider's queue, a newer one replacing a
   waiting one and an in-flight one acknowledging what it sent. The
   entity's `stats_interval_seconds` is the smaller of the interim
   interval and the idle timeout. A member whose push did not come
   within the interval is sent a StatsQuery at the interim, which is
   how a UP that cannot push is polled. An interim due unsettled
   waits (vbng #192: the interim timer and the members' push clocks
   ran a second apart and an interim carried the old active's last
   push, a minute stale): before the contributor's first report, or
   while the contributor is not the active member because the
   switchover's fold has not started (the active is queried at once,
   its report starts the fold) or is in flight (the fold's own bound
   ends the wait). The wait without a fold in flight ends with the 3 s
   query wait and the interim goes with what the core holds; the
   interim stays due meanwhile and keeps its cadence, so one
   generation is ever in the provider's queue (RAD-55). A
   contributor's report older than half the entity's push period is
   unsettled the same way (ADR 0033 amendment of 2026-11-01, #299):
   the push clock is armed at the apply and the interim's at Commit,
   and tests/06 found an interim that fell just before the first push
   carry the agent's report from the install, output zero. The cadence
   holds across a CP restart (ADR 0046 point 5, RSV-17, vbng #274):
   the rewrites after the acknowledged Start and each acknowledged
   interim record `last_interim_at`, restore schedules the next
   interim an interval after it, and one already overdue goes at the
   same uniform offset into the first 10 percent of the interval. A
   context without the instant takes a full interval plus the offset
   from the restore.
7. The baseline folds at a switchover when the new active's first
   report arrives: a StatsQuery goes to the old active and its answer
   folds, or the last push after 5 s with a counter. The new member's
   base is what it last reported as backup (every member pushes, the
   backup's reports are kept as last seen), never its first report as
   the active: suite 13 found the Stop short by everything the new
   active forwarded between the switchover and that first report. A
   switch back to the member folded out last takes the mark left at
   its fold-out (`accounting_previous_member`,
   `accounting_previous_mark` on the record) as its base, so what it
   forwarded after that snapshot (the announce gap of ADR 0034, closed
   by ADR 0035, kept the old active forwarding for up to an echo
   interval) counts once;
   suite 13 found 77 packets of that too. A Stop after a switchover
   whose fold has not run (the active member at the ending is not the
   contributor on the record) waits for the old contributor's final
   report as well as the active member's, every member reporting
   final at the deletion, and folds that final: the old active's
   last push can be an interval stale (vbng #192: suite 13's Stop
   short by 48 s of the new active's forwarding), and at the 10 s
   bound the fold takes what the core holds. A contributor with no
   association is not waited for. What remains uncounted is what a
   member folded out forwards after its snapshot when it never
   becomes active again, and what the backup forwards after the last
   fold, since its final report is not the Stop's source. A counter
   reset is decided by the dataplane epoch (ADR 0046 point 4, RSV-16,
   vbng #274): every SessionStatsReport carries the UP's
   `dataplane_epoch` (the agent reads it before the counters, so a
   new life's counters never go out under the old epoch), the record
   keeps the contributor's as `accounting_member_dataplane_epoch`,
   set at its first report and at each fold, and a report from the
   contributor under another epoch, its final report included, folds
   what the member forwarded before: its previous report, or with
   none in memory (the CP restarted too) the record's own account at
   the last acknowledged interim, floor less baseline plus base. A
   fold gives no base taken in an earlier life of its member (a
   backup that restarted after its last report, a switch back to a
   mark taken before the member restarted, the mark's epoch kept as
   `accounting_previous_mark_dataplane_epoch`); a report below the
   base within one epoch still folds for a mark journaled before its
   epoch was. A UP or a context without an epoch keeps ADR
   0033's rule, a report below the base or the previous report; a
   context learns the epoch from the next report and journals it
   with the next rewrite. Three rules from tests/20 (vbng #294, ADR
   0046 amendment of 2026-10-29): the contributor's reset is folded at
   its first report from the new life whatever its role, so a member
   that restarted as the group moved away (a wiped mirror, R-174's
   switchover) is folded from its old-life report before its new-life
   report or its answer to the fold's query replaces it; a report
   below the previous one is a reset under the same epoch too (a
   wiped mirror counts its lives from one again, and a dataplane that
   reinstalls a session restarts its counters inside one life), and
   with no previous report in memory the record's mark at the last
   acknowledged interim stands for it, so a reset across a CP restart
   is never taken as the session's whole count; and the agent sends a
   session's counters just before it applies a change to it (before
   bng_ipoe 1.3 and bng_pppoe 1.4 a change was a delete and an add
   that restarted them; the upsert keeps them running, ADR 0047), so
   the fold starts from the exact count either way. The total is never below the
   floor; a switchover sends no packet.
8. Accounting-On once per CP state epoch: the first timer tick of a
   configuration generation asks the provider for the On of every
   group a policy names as its accounting group whose
   `accounting_on_acked/<group>` journal metadata is absent, the
   acknowledgement writes it; never an Off.
9. The idle timeout is derived from the active member's reports (the
   packet counters and when they last moved), never journaled, ending
   the session through the routine with Idle Timeout.
10. The cause is ADR 0032's, sent as Acct-Terminate-Cause.

The UP side, which the lifecycle needed and the contract promised
(reports.proto): the agent keeps a push clock per session entity with
a stats interval, reads the dataplane's `SessionCounters` and sends
the report on the period, answers StatsQuery, and sends the
`final=true` report before a session deletion. The VPP driver reads
bng_pppoe's and bng_ipoe's per-session counters one session per call,
by the index the plugin gave the session at its add (ADR 0034, ADR
0036; ADR 0097 replaced the dump of every session kept for a second,
which cost the whole box for one session's report); until ADR 0036 an
IPoE session
was a host route and a neighbor with no counter, reported nothing, and
its Stop carried the baseline. A UP that advertises an access
technology counts its sessions (reports.proto); the core keeps its
no-report tolerance (the Stop from the baseline, the idle verdict
withheld, ADR 0036 point 7) for one that does not.

`osvbng:sensitive` was redacted in gNMI Get and Subscribe until osvbng
#541: every sensitive leaf rendered the text "redacted". ADR 0061's
amendment of 2026-12-02 took the redaction out: a principal that may
write the configuration reads the leaf as stored on gNMI and NETCONF
alike, and the value is written to no log line.

## The Access-Request and the Accept

research/radius.md holds the two tables (the request per arm, the
Accept onto the AuthResult) and they are not repeated here. What the
modules fix: User-Name is the policy's product for IPoE and the
frontend's Peer-ID or CHAP Name for PPPoE; User-Password is the
policy's `password` for IPoE (unset, the admission is refused) and the
PAP password otherwise; CHAP-Password and CHAP-Challenge are the
frontend's credentials arm; NAS-Identifier is the group's;
NAS-IP-Address is the server's `source-address` when set; NAS-Port-Type
and NAS-Port-Id are the policy's; Message-Authenticator always. The
AuthResult gains the Accept's named outcomes as fields (never a map);
the Veesix-Service-Profile VSA (26/66471/1) is read ahead of Filter-Id.

## Resilience contract (rule 10)

Nothing in either module is per UP. A pppoe profile and a server group
apply on every member of a group identically; both bindings ride the
circuit, which is placed on every member; the session id is the same on
every member because the circuit's local identity is the group's
virtual MAC; the offload runs on the active member and the backup
generates and answers nothing (ADR 0032 point 8); KEEPALIVE_TIMEOUT
from a non-active member is dropped. The accounting lifecycle is the
core's record: a switchover folds the old active's counters into the
baseline and sends no packet, a CP failover replays the records and
finishes every pending Start and Stop, and the Stop after either is
never below what the server holds. The exit suites include a two-UP
PPPoE switchover with echoes and a two-UP RADIUS switchover with
accounting, sessions-flapped 0 in both directions.

## Ledger mapping

Each row names where the requirement lives and the test that closes
it. A test in `internal/cp/pppoe`, `internal/cp/aaa/radius`,
`internal/cp/pipeline` or `internal/cp` that does not yet exist is the
implementation issue's; the row stays open in its note until it does.
Tests that exist today are the module tests of vbng #148.

| Id | Where | Evidence |
| --- | --- | --- |
| PP-1 | the frontend allocates nothing before the PADR; the entity at the IPCP Ack | `TestPadsAllocatesAPerPairRandomSessionId`, `TestInstallUsesTheFrontendsEntity` |
| PP-2 | `codec.go` Build: DESTINATION_ADDR the host, SOURCE_ADDR filled by the UP at inject | `TestPadoCarriesAcNameServiceNameCookieAndEchoesHostUniq`, `TestEndingSendsTheGoodbyePerCause` |
| PP-3, PP-4, PP-5, PP-24, PP-29 | `codec.go` Parse: ethertypes, VER and TYPE, SESSION_ID and LENGTH bounds, unknown tags ignored, End-Of-List, error tag text | `TestDiscoveryParseRejectsBadVersionTypeAndLength`, `TestUnknownTagsAreIgnoredAndEndOfListEndsTheParse`, `TestServiceNameErrorUnderAcceptListed` |
| PP-6, PP-9 | `discovery.go`: PADI and PADR client rules validated, drops counted | `TestPadiRulesAreValidated`, `TestPadrNeedsAValidCookie` |
| PP-7, PP-25, PP-28 | `discovery.go` PADO: AC-Name from `ac-name`, the PADI's Service-Name echoed, Host-Uniq and Relay-Session-Id unmodified | `TestPadoCarriesAcNameServiceNameCookieAndEchoesHostUniq`, `TestRelaySessionIdIsEchoedUnmodified`; `TestAcNameIsMandatory` |
| PP-8 | `discovery.go`: no PADO without a circuit, a profile, an active group, an accepted name or the capability | `TestNoPadoWhenTheAcCannotServe`, `TestPadiIsRefusedWithoutTheCapabilityOnEveryMember` |
| PP-10, PP-11, PP-23 | `discovery.go` PADS: the per-pair random id, Service-Name-Error under ACCEPT_LISTED, the policy from `service-name-policy` | `TestPadsAllocatesAPerPairRandomSessionId`, `TestServiceNameErrorUnderAcceptListed`; `TestServiceNamesAreReadUnderAcceptListedOnly` |
| PP-12, PP-13 | `discovery.go` PADT: validated against host MAC and id, terminate with no reply, no PPP after | `TestPadtEndsTheSessionWithNoReply` |
| PP-14, PP-20, PP-36, PP-51 | `frontend.go` closing set: Terminate-Request then PADT for a live peer, PADT alone for a dead one, the PADT one Restart time after a Terminate-Ack, the id quarantined | `TestEndingSendsTheGoodbyePerCause`, `TestTerminateSequenceAndPadtAfterOneRestartTime`, `TestSessionIdQuarantine`, `TestPadtForTheClosingSetEndsTheGoodbye`, `TestMaxConfigureAbandons` |
| PP-15, PP-31, PP-60, PP-61 | `codec.go` session frames: no HDLC fields, two-octet Protocol, validity of the field | `TestSessionFrameHasNoHdlcFields`, `TestProtocolFieldValidity`, `TestPfcAcfcAccmFcsAreRejected` |
| PP-16, PP-17 | `lcp.go` options: Magic requested, PFC and ACFC and ACCM and FCS Rejected | `TestPfcAcfcAccmFcsAreRejected`, `TestMagicNumberLoopDetection` |
| PP-18, PP-30, PP-57 | `lcp.go` MRU cap and `discovery.go` PPP-Max-Payload echo under `max-payload`; `module.go` `verifyMaxPayload` holds `max-payload` plus 8 within every port its circuits ride | `TestMruIsCappedAt1492UnlessMaxPayload`, `TestMaxPayloadIsEchoedWhenSupported`; `TestProfileDefaultsAndRangesAreTheSpecs`; `TestMaxPayloadFitsThePortMtuOfEveryCircuit`; tests/08-pppoe-max-payload "A Max-Payload Over The Port's MTU Is Refused From Either Side", "PPP-Max-Payload 1500 Negotiates An MRU Of 1500", "1500 Byte Packets Forward Both Ways", "Without The Tag Echoed The MRU Is Capped At 1492", "An Oversized Downstream Packet Draws ICMP Instead Of Forwarding" |
| PP-19 | the offload on the entity; the CP generates none | `TestEntityCarriesTheOffloadWithBothMagics` |
| PP-21, PP-22, PP-26 | `discovery.go`: a fresh PADO per PADI, the HMAC cookie, a PADR without it dropped | `TestPadrNeedsAValidCookie`, `TestDuplicatePadrReemitsOrReplaces` |
| PP-27 | `discovery.go`: vendor 3561 sub-options 1 and 2 into Evidence, other vendors ignored | `TestVendorTagFillsTheEvidence` |
| PP-32, PP-33, PP-35 | `frontend.go` sessionFrame and `lcp.go`: non-LCP discarded in Link Establishment, the Authentication-Protocol option, the Network-Layer gate, Protocol-Reject in Opened | `TestNonLcpPacketsAreDiscardedOutsidePhase`, `TestAuthenticationProtocolOptionOrder`, `TestCodeAndProtocolRejectHandling`, `TestSessionFrameHasNoHdlcFields`, `TestNoneProfileAdmissionRefusedClosesTheLink` |
| PP-34, PP-74 | `auth.go`: the Challenge retried on the Restart timer up to Max-Configure, never failed on silence alone | `TestChallengeRetryOnTheRestartTimer` |
| PP-37, PP-38, PP-39, PP-40, PP-41, PP-42, PP-43 | `automaton.go`: the rfc1661 4.1 table cell by cell, renegotiation in Opened, invalid replies discarded, Terminate-Request not overriding Open, RXJ, irc and zrc, Max-Configure as the bound | `TestAutomatonTransitionTable`, `TestConfigureRequestInOpenedRenegotiates`, `TestInvalidAcksAreDiscarded`, `TestTerminateRequestDoesNotOverrideOpen`, `TestCodeAndProtocolRejectHandling`, `TestRestartCountersAndZeroRestartCount`, `TestMaxConfigureAbandons` |
| PP-44 | the four profile leaves with rfc1661 4.6's defaults; `automaton.go` Max-Failure turning Naks into Rejects | `TestProfileDefaultsAndRangesAreTheSpecs`, `TestMaxFailureTurnsNaksIntoRejects` |
| PP-45, PP-46, PP-52, PP-53 | `lcp.go` packet rules: Code-Reject, invalid Identifier or Length discarded, codes 1 to 7 uncompressed, the MRU truncation, Protocol-Reject | `TestLcpPacketRules`, `TestCodeAndProtocolRejectHandling` |
| PP-47, PP-48, PP-49, PP-50, PP-56 | `lcp.go` Configure-Request, Ack, Nak and Reject rules and the option defaults | `TestConfigureAckNakRejectRules` |
| PP-54, PP-55, PP-59, PP-83 | `lcp.go`: Echo-Reply with our Magic in Opened only, Discard-Request discarded, the Magic loop sequence; the CP's answer path between Opened and the install and under `echo-interval 0` | `TestEchoRequestIsAnsweredInOpenedOnly`, `TestDiscardRequestIsSilentlyDiscarded`, `TestMagicNumberLoopDetection`, `TestCpAnswersEchoesBetweenOpenedAndInstall`, `TestEchoIntervalZeroDisablesTheOffloadAndTheCpAnswers` |
| PP-58, PP-68 | `lcp.go`: one Authentication-Protocol option, CHAP first, PAP on Nak when the profile allows | `TestAuthenticationProtocolOptionOrder` |
| PP-62, PP-63 | `ipcp.go`: codes 1 to 7, IPCP before the Network-Layer phase discarded, data only once Opened | `TestIpcpWaitsForAuthentication` |
| PP-64, PP-65, PP-67 | `ipcp.go`: IP-Addresses and IP-Compression-Protocol Rejected, DNS from the pool or Rejected, NBNS Rejected | `TestIpcpRejectsCompressionAndDeprecatedOptions`, `TestDnsOptionsFromThePoolOrRejected` |
| PP-66 | `ipcp.go`: 0.0.0.0 and a wrong address Nak'd with the bound address, the option appended when omitted | `TestIpcpAddressNegotiation` |
| PP-69, PP-70, PP-71, PP-75, PP-77 | `auth.go`: PAP and CHAP replies per code, the repeated request or Response answered with the same code, Failure or Nak followed by Terminate-Request | `TestPapRequestAckNak`, `TestChapChallengeResponseSuccessFailure`, `TestRepeatedResponseReturnsTheSameCode`, `TestAuthenticationFailureTerminatesTheLink`, `TestVendorTagFillsTheEvidence` |
| PP-72, PP-73, PP-76 | `auth.go`: a random 16-octet Challenge per send, algorithm 5, the MD5 over Identifier, secret and Challenge computed by the local provider (`internal/cp/aaa` checkCredentials), the AC-Name as Name | `TestChapChallengeResponseSuccessFailure`, `TestCredentialsReachTheProvider` (aaa) |
| PP-79 | `auth.go`: failure counters kept until success or termination | `TestAuthenticationFailureTerminatesTheLink` |
| PP-80 | the entity's LcpEchoOffload requests the offload, the Apply's EntityStatus confirms it | `TestEntityCarriesTheOffloadWithBothMagics` |
| PP-81 | `echo-interval 0` installs `enabled=false` | `TestEchoIntervalZeroDisablesTheOffloadAndTheCpAnswers`; `TestProfileDefaultsAndRangesAreTheSpecs` |
| PP-82 | the server keeps Capabilities per association; the frontend checks every associated member at the PADI, a member away is skipped (ADR 0032 amendment of 2026-11-10, SGA-1, SGA-5) | `TestCapabilitiesAreKeptPerAssociation`, `TestPadiIsRefusedWithoutTheCapabilityOnEveryMember`, `TestPadiAdmittedWithAMemberNotAssociated` |
| PP-84, PP-86 | `bng_pppoe_input.c` and `bng_pppoe_echo.c` in osvbng-vpp; `pppoe.go` programs the entity and forwards the event; the agent's bit from the driver; echoes never punted while enabled | `TestLcpEchoOffloadBitFollowsTheDriver`, `TestPppoeSessionProgramsThePlugin`, `TestKeepaliveTimeoutsBecomeSessionEvents`, `TestRunQueriesBngPppoeAndWatchesKeepalives`; osvbng-vpp perf/pppoe-baseline.sh; tests/07-pppoe-local "The UP Answers The Echoes And The CP Sees None"; tests/09-pppoe-cp-restart "The UP Answers pppd's Echoes And Generates Its Own", "A CP Restart Leaves The Session Established And The Pings Running"; tests/10-pppoe-switchover "Only The Active Member Generates And Answers Echoes" |
| PP-85 | the per-port gate the driver sets on every group state change; the plugin holds the count at zero on a marked port | `TestSrgStateMarksTheGroupsPortsBackupInThePppoePlugin`; the rig scenario's backup case; tests/10-pppoe-switchover "Only The Active Member Generates And Answers Echoes", "Echoes Stop On The Backup And Start On The New Active", "Switchover Back To up1 Moves The Echoes Back" |
| PP-87 | `tx_magic` and `rx_magic` on LcpEchoOffload, both on the context's pppoe arm | `TestEntityCarriesTheOffloadWithBothMagics`, `TestRestoredContextRebuildsTheEntityFromTheRecord`; `make proto-breaking`; tests/09-pppoe-cp-restart "A CP Restart Leaves The Session Established And The Pings Running" (the plugin's magics unchanged across the restart) |
| PP-88 | the entity at the IPCP Ack before our Configure-Ack leaves; every ending through the routine with the deletion and the Stop | `TestInstallUsesTheFrontendsEntity`, `TestIpcpAddressNegotiation`, `TestKeepaliveTimeoutEndsTheSessionThroughTheRoutine`, `TestEndingIsCalledOncePerEndingAfterTheDeletions`, `TestTimerDrivenEndingsRunTheRoutine`; tests/10-pppoe-switchover "Ignored Echoes End The Session With A PADT"; tests/09-pppoe-cp-restart "pppd's Close Ends The Session Through The Routine"; tests/08-pppoe-max-payload "The Client's Terminate-Request Reaches The CP Whole"; the Stop is RAD-79's `TestAccountingLifecycleOnTheSessionContext` |
| RAD-1, RAD-25, RAD-26 | `accept.go`: Service-Type other than Framed or Framed-Protocol other than PPP is a reject with a counter | `TestUnsupportedServiceIsARejectWithACounter` |
| RAD-2 | every discard a counter and a debug line; the state counters of the module | `TestMismatchedAuthenticatorOrIdentifierIsDropped`, `TestLengthAndPaddingRules` |
| RAD-3, RAD-14 | `source-address` and `secret-key` per server; the socket bound to the source | `TestSocketBindsToTheSourceAddress`; `TestAGroupNeedsAServerASecretAndAnIdentity` |
| RAD-4, RAD-18, RAD-35 | `accept.go`: Reply-Message logged, unknown attributes and Proxy-State never affect operation | `TestReplyMessageAndProxyStateDoNotAffectOperation` |
| RAD-5, RAD-30 | `provider.go`: an Access-Challenge is treated as a reject with its counter, State never sent or read | `TestAuthenticateReadsTheAcceptAndRefusesRejectAndChallenge` |
| RAD-6, RAD-7, RAD-15, RAD-21, RAD-61 | `request.go`: the request per arm, exactly one password attribute, NAS-Identifier always, Message-Authenticator always | `TestAccessRequestPerArm`, `TestIpoeWithoutAPasswordTemplateIsRefused` |
| RAD-8, RAD-16, RAD-44 | `transport.go`: the same bytes on retransmit, a new Identifier and RA on failover or a changed attribute, the 256 window | `TestRetransmitResendsTheSameBytes`, `TestFailoverIsANewRequestToTheNextServer`, `TestIdentifierWindowAndQueue`, `TestAccountingRetriesForeverWithAcctDelayTime` |
| RAD-9, RAD-63 | `transport.go`: the request as the probe after dead time, Status-Server only with `status-server` | `TestDeadTimeWithAndWithoutStatusServer`; `TestDefaultsRangesAndImpactAreTheSpecs` |
| RAD-10 | `auth-port` 1812, `acct-port` 1813 | `TestDefaultsRangesAndImpactAreTheSpecs` |
| RAD-11, RAD-19, RAD-20 | `packet.go`: Code, Length and padding, attribute length, text and string rules | `TestLengthAndPaddingRules`, `TestOversizedPacketIsRefused`, `TestCodecRoundTripsTheRfc2865WorkedPackets`, `TestDslForumVsaCarriesTheEvidence` |
| RAD-12, RAD-13, RAD-39, RAD-40 | `packet.go` and `transport.go`: the random RA, the Response Authenticator verified, the accounting RA | `TestRandomAuthenticatorAndIdentifierPerPacket`, `TestMismatchedAuthenticatorOrIdentifierIsDropped`, `TestAccountingRequestAuthenticator` |
| RAD-17 | `accept.go` reads attributes by type, order-free | `TestAcceptReaderTable` |
| RAD-22 | `packet.go`: User-Password hiding against rfc2865 7.1 | `TestCodecRoundTripsTheRfc2865WorkedPackets` |
| RAD-23 | `nas-identifier` mandatory on the group; NAS-IP-Address only from `source-address` | `TestNasIdentifierAlwaysAndNasIpAddressWithSource`; `TestAGroupNeedsAServerASecretAndAnIdentity` |
| RAD-24, RAD-34 | `nas-port-id-format`, `nas-port-type`, Calling-Station-Id as the MAC | `TestNasPortIdAndTypeFromThePolicy`, `TestDefaultNasPortIdPerCircuitShape`; `TestTemplatesExpandKnownVariablesOnly`; tests/20-restart-survival "The Single-Tagged Circuit's NAS-Port-Id Has No Trailing Separator" |
| RAD-27, RAD-28, RAD-29, RAD-62 | `accept.go`: the special Framed-IP-Address values, Framed-IP-Netmask, Framed-Route parsed (installed per "Framed routes" below), Filter-Id and Framed-Pool by name, an unknown name refused | `TestSpecialFramedIpAddressValues`, `TestFramedRouteParsing`, `TestFramedIPv6RouteParsing`, `TestUnknownPoolOrServiceProfileRefuses` |
| RAD-31 | `accept.go` and `accounting.go`: Class echoed in every Accounting-Request | `TestAcceptReaderTable`, `TestAccountingRequestAttributes`; tests/06-pppoe-radius "Accounting Start Reached The Server With The Session's Identity" |
| RAD-32, RAD-64 | `request.go`: the DSL Forum VSA with the Evidence; other vendors skipped | `TestDslForumVsaCarriesTheEvidence` |
| RAD-33 | Session-Timeout as the pipeline's timer, Idle-Timeout derived from the reports (ADR 0033 point 9) | `TestIdleTimeoutEndsTheSessionThroughTheRoutine`; tests/06-pppoe-radius "The Veesix VSA Selects The Service Profile And An Idle Session Ends With Idle-Timeout" |
| RAD-36, RAD-52 | `request.go` and `accounting.go` emit each attribute once where the tables say once | `TestAccessRequestPerArm`, `TestAccountingRequestAttributes` |
| RAD-38 | the queue retries forever with backoff between passes, servers in list order (ADR 0033 points 3 to 5) | `TestAccountingRetriesForeverWithAcctDelayTime`, `TestEveryServerDeadRefusesWithTheCounter` |
| RAD-41, RAD-42, RAD-43, RAD-47, RAD-48, RAD-49 | `accounting.go`: no password or State, NAS-Identifier, the actual address, the counters per type, the same Acct-Session-Id, Acct-Authentic per provider | `TestAccountingRequestAttributes`, `TestAccountingLifecycleOnTheSessionContext`, `TestAcctAuthenticLocalWithoutRadiusAuthentication`; tests/11-ipoe-radius "Accounting Start Carries The Session's Identity With Acct-Authentic RADIUS" |
| RAD-45 | Accounting-On once per epoch into journal metadata, never Off (ADR 0033 point 8) | `TestAccountingOnOncePerEpoch`, `TestAccountingOnReachesTheGroup`; tests/06-pppoe-radius "Accounting-On Went Once At The Fresh Journal And Not On A CP Restart" |
| RAD-46 | `accounting.go`: Acct-Delay-Time from the event's instant, recomputed per send | `TestAccountingRetriesForeverWithAcctDelayTime`, `TestAccountingRequestAttributes` |
| RAD-50 | `TerminateCause` on the context, sent as Acct-Terminate-Cause (ADR 0032 point 3, ADR 0033 point 10) | `TestTerminateCausePerTrigger`, `TestTerminateCauseRidesEveryEnding` |
| RAD-53, RAD-57 | `acct-interim-interval` (60 or more) over the Accept's; the Accept's value floored at 60 with a counter | `TestInterimIntervalPrecedenceAndFloor`; `TestDefaultsRangesAndImpactAreTheSpecs` |
| RAD-54, RAD-58, RAD-59 | `accounting.go`: cumulative interims with every Stop attribute but the cause, the gigawords split, Event-Timestamp once; an interim never carries the old active's stale push across a switchover and the Stop after a switch back folds the old contributor's final report | `TestAccountingRequestAttributes`, `TestGigawordsSplit`, `TestInterimDueDuringASwitchoverWaitsForTheFold`, `TestStopAfterASwitchBackTakesTheContributorsFinalReport`; tests/13-radius-switchover "The Baseline Folds up1's Forwarding When up2 Reports", "The Stop After A Switchover Reports Both Members' Forwarding" |
| RAD-55, RAD-56 | one interim generation in flight, the first at the interval plus up to 10 percent (ADR 0033 point 6); an interim due during a switchover's fold waits for it and keeps its cadence; one whose report is older than half the push period waits for the query's answer | `TestOneInterimGenerationInFlight`, `TestInterimFromTheCoresTimer`, `TestInterimDueDuringASwitchoverWaitsForTheFold`, `TestInterimWaitsForAReportFresherThanHalfThePushPeriod` |
| RAD-60 | `packet.go`: Message-Authenticator in every request, verified in every reply, a stripped one refused under `require-message-authenticator` | `TestMessageAuthenticatorComputedAndVerified`, `TestStrippedMessageAuthenticatorIsRefusedByDefault` |
| RAD-78, RAD-80 | the agent pushes and answers StatsQuery, the server publishes SessionStatsReport on the bus; the core sums both families; StatsQuery for a member whose push did not come | `TestStatsPushQueryAndFinalReport`, `TestSessionEventsAndStatsReportsArePublished`, `TestInterimFromTheCoresTimer`, `TestBaselineFoldsAcrossSwitchoverAndReset`, `TestSessionCountersComeFromThePluginsDumpOncePerSecond`, `TestIpoeSessionCountersComeFromBngIpoesDump`; tests/11-ipoe-radius "The Session Forwards And bng_ipoe Counts It Both Ways", "An Interim-Update Carries Nonzero Counters Within One Interval" (ADR 0036) |
| RAD-79 | the Stop as a step of the routine after the active member's final report with its counters (ADR 0033 point 5), and the old contributor's final after a switchover whose fold has not run | `TestAccountingLifecycleOnTheSessionContext`, `TestStopFromTheBaselineAfterTenSeconds`, `TestRestoreResumesStopPending`, `TestStopAloneWhenStartNeverAcknowledged`, `TestStopAfterASwitchBackTakesTheContributorsFinalReport`; tests/06-pppoe-radius "The Client's Terminate-Request Ends The Session With A Stop Carrying The Final Counters"; tests/11-ipoe-radius "The Client's Release Sends A Stop With Cause User-Request And The Final Counters" and "A Silent Session Ends With Idle-Timeout" (ADR 0036 point 7: `TestIdleTimeoutEndsTheSessionThroughTheRoutine` holds the withheld verdict) |
| RAD-81, RAD-83 | a member's death is not a session event (ADR 0033 point 7 and its amendment of 2026-11-15 point 3): the promotion on member loss sends no Start, Stop or Interim-Update, the Acct-Session-Id and Acct-Session-Time run on, the next interim on the cadence is the first to count both members | tests/30-radius-failover "No Start Stop Or Access-Request Leaves For A Live Session Across The Death", "The Interims Continue From up2 With up1's Last Report Folded At Once" (no interim between the kill and the promotion); tests/20-restart-survival "The Active Member Stopped Dead Promotes up1 And Returns Backup" with `Accounting Should Hold` |
| RAD-82 | `accounting.go` `foldWithoutAssociation`: the new active's first report folds the dead member's last push at once when it has no association to be queried through (amendment point 4), counted `baseline-folds-no-association`; the loss is bounded by the push period | `TestFoldAtOnceWhenTheOldActiveHasNoAssociation`, `TestBaselineFoldsAcrossSwitchoverAndReset` (the bound for a member asked and silent); tests/30-radius-failover "The Interims Continue From up2 With up1's Last Report Folded At Once", "Each Stop Counts What The Subscriber Sent Through Every Member" |
| RAD-84 | `beginStop`: the Stop at once from what the core holds when the active member has no association or the server dropped the entity (never on the terminate cause alone, ADR 0033's amendment of 2026-12-14), at the 10 s bound when it is associated but silent, after the new active's final report after a promotion | `TestStopFromTheBaselineAfterTenSeconds`, `TestAccountingLifecycleOnTheSessionContext`; tests/30-radius-failover "A Session Ending While Its Member Is Dead With Nobody To Promote To Stops At Once And Is Never Idled Out" (`stops-from-baseline-no-report`, Admin-Reset within 15 s) |
| RAD-85 | `idle`: the verdict withheld while the contributor has no association (amendment point 5), counted `idle-verdicts-withheld`; a session ended there by its own trigger carries that trigger's cause | `TestIdleVerdictWithheldWhileTheContributorHasNoAssociation`, `TestTerminateCausePerTrigger`; tests/30-radius-failover "A Session Ending While Its Member Is Dead With Nobody To Promote To Stops At Once And Is Never Idled Out" (DEV-1's Idle-Timeout passes with no Stop) |
| RAD-86 | the Accept's Framed-Pool address on every member and kept through a failure-driven promotion and a CP-managed move back; Framed-IP-Address the bound address in every record | tests/30-radius-failover "Five RADIUS Subscribers Come Online Through up1 With The Accept's Pool On Both Members", "The Active Member Stopped Dead Promotes up2 On Its Missed Heartbeats", "up1 Boots With Its Disk And Returns Backup With Every Session", "Switchover Back To up1 Over gNMI Sends No RADIUS Packet And Keeps The Addresses"; tests/13-radius-switchover "A RADIUS Subscriber Comes Online Through up1 With The Accept's Pool On Both Members" |
| RAD-87 | the RADIUS pool a SrgPrefix of the group (ADR 0038 point 5), the core's best path following the promotion on member loss as it follows a CP-managed move | tests/30-radius-failover "The Core Routes The RADIUS Pool To The Active Member", "The Active Member Stopped Dead Promotes up2 On Its Missed Heartbeats"; tests/13-radius-switchover "The Core Routes The RADIUS Pool To The Active Member" |

Rows the notes already hold as n/a or deferred (PP-78; RAD-37, RAD-51;
RAD-65 to RAD-77) are not mapped here: their evidence is the note's.

The ADR points, to code and test:

| Point | Where | Evidence |
| --- | --- | --- |
| ADR 0032 point 1 | `pipeline.Frontend.Entity`, `Commit`, `terminate`, `Restore`, the pppoe rebuild from the record | `TestInstallUsesTheFrontendsEntity`, `TestRestoredContextRebuildsTheEntityFromTheRecord` |
| ADR 0032 point 2 | `pipeline.Frontend.Ending`, the pppoe closing set, the ipoe no-op, `Pipeline.Inject` to the active member | `TestEndingIsCalledOncePerEndingAfterTheDeletions`, `TestEndingSendsTheGoodbyePerCause`, `TestSessionEventsFromNonActiveMembersAreDropped` |
| ADR 0032 point 3 | `TerminateCause` in the journal proto, `Terminate(key, cause)` | `TestTerminateCauseRidesEveryEnding` |
| ADR 0032 point 4 | `TopicSessionEvents`, the pipeline's consumer under the lock | `TestCapabilitiesAreKeptPerAssociation`, `TestKeepaliveTimeoutEndsTheSessionThroughTheRoutine`, `TestSessionEventsFromNonActiveMembersAreDropped` |
| ADR 0032 point 5 | Capabilities per association, `FrameContext.Members` and `Capabilities`, the PADI check | `TestCapabilitiesAreKeptPerAssociation`, `TestPadiIsRefusedWithoutTheCapabilityOnEveryMember`, `TestSessionEventsFromNonActiveMembersAreDropped` |
| ADR 0032 point 6 | `tx_magic`, `rx_magic`, `CpFrame.protocol`, `PppoeEvidence` | `TestEntityCarriesTheOffloadWithBothMagics`, `TestFullExchangeChapInstallsThePppoeSession`; `make proto-breaking` |
| ADR 0032 point 7 | bng_pppoe in osvbng-vpp, the agent's bit | the plugin's tests; `TestLcpEchoOffloadBitFollowsTheDriver`; tests/10-pppoe-switchover "Ignored Echoes End The Session With A PADT" |
| ADR 0032 point 8 | the backup rule in bng_pppoe; `echo-interval 0` | tests/10-pppoe-switchover "Echoes Stop On The Backup And Start On The New Active"; `TestEchoIntervalZeroDisablesTheOffloadAndTheCpAnswers`; `TestProfileDefaultsAndRangesAreTheSpecs` |
| ADR 0033 point 1 | `internal/cp/aaa/radius` over layeh.com/radius, the arch rule | `TestArchitecturalBoundaries`, `TestCodecRoundTripsTheRfc2865WorkedPackets` |
| ADR 0033 point 2 | the session-context fields, the admission's id | `TestAccountingLifecycleOnTheSessionContext` |
| ADR 0033 point 3 | `pipeline.Accounting`, the core as the one writer, restore hands over the pending contexts | `TestAccountingLifecycleOnTheSessionContext`, `TestRestoreResumesStopPending`, `TestAcctAuthenticLocalWithoutRadiusAuthentication` |
| ADR 0033 point 4 | the Start at Commit before the Apply | `TestAccountingLifecycleOnTheSessionContext` (the Start sees no entity applied) |
| ADR 0033 point 5 | STOP_PENDING in `terminate`, the final report, the 10 s bound, Lost Service at once | `TestAccountingLifecycleOnTheSessionContext`, `TestStopFromTheBaselineAfterTenSeconds`, `TestStopAloneWhenStartNeverAcknowledged`, `TestStopPendingRecordRefusalIsLogged` |
| ADR 0033 point 6 | the interim on the core's timer, `stats_interval_seconds`, StatsQuery | `TestInterimFromTheCoresTimer`, `TestStatsIntervalIsTheSmallerOfInterimAndIdle`, `TestStatsPushQueryAndFinalReport` |
| ADR 0033 point 7 | `folded`, `member`, `member_base`, `floor` on the record; the fold never crossed by an interim, the Stop's fold from the old contributor's final report | `TestBaselineFoldsAcrossSwitchoverAndReset`, `TestCounterArithmetic`, `TestInterimDueDuringASwitchoverWaitsForTheFold`, `TestStopAfterASwitchBackTakesTheContributorsFinalReport`; tests/13-radius-switchover "The Baseline Folds up1's Forwarding When up2 Reports", "The Stop After A Switchover Reports Both Members' Forwarding" |
| ADR 0033 point 8 | `accounting_on_acked/<group>` in journal metadata | `TestAccountingOnOncePerEpoch`; tests/06-pppoe-radius "Accounting-On Went Once At The Fresh Journal And Not On A CP Restart" |
| ADR 0033 point 9 | the idle watermark, never journaled | `TestIdleTimeoutEndsTheSessionThroughTheRoutine` |
| ADR 0033 point 10 | the cause from the trigger map | `TestTerminateCausePerTrigger` |

## IPv6 over PPP (issue #205; ADR 0041 and 0042 amendments)

Research: research/pppoe.md "IPv6 over PPP", PP-89 to PP-110, grilled
2026-10-25 (eight questions, every recommendation taken). The step 6
machinery is reused where it is frontend-neutral (the dhcpv6 engine,
the Address stage's IPv6 arms, the RADIUS reader, bng_srg's RA sender
and NA responder, the contract's `Ipv6Ra`) and extended where PPP
differs: the PPP session is an advertising interface of its own, a
SLAAC /64 is the session's address source and bng_pppoe forwards,
filters and counts IPv6 as bng_ipoe does.

### The pieces

| Piece | Where | Ledger |
| --- | --- | --- |
| IPv6CP: the Interface-Identifier negotiation, our identifier the group's EUI-64, the peer's link-local | `internal/cp/pppoe/ipv6cp.go` | PP-89 to PP-97 |
| The SLAAC arm: `slaac-pool`, `OfferSLAAC` and `BindSLAAC`, the journal's `slaac` lease, `SubscriberAddressing.slaac_prefix` | `osvbng-ipam`, `internal/cp/ipam`, `internal/cp/pipeline`, `api/proto/osvbng/{journal,up}/v1` | PP-97, PP-99, PP-108, PP-109 |
| The pppoe profile's `ipv6` container over the hub's two groupings | `osvbng-subscriber-management`, `osvbng-pppoe`, `osvbng-ipoe` (unchanged tree) | PP-102, PP-103 |
| The link's RA: `PppoeSession.ipv6_ra`, bng_srg's RA state per link, no link-layer options, the M rule | `api/proto/osvbng/up/v1/session.proto`, `internal/dataplane/vpp/pppoe.go`, osvbng-vpp `bng_srg_ra.c`, `bng_srg_nd.c` | PP-98, PP-100 to PP-104 |
| In-band DHCPv6: the punt rule in bng_pppoe, the frontend's IPv6 dispatch, the engine, the reply in the session | osvbng-vpp `bng_pppoe_input.c`, `internal/cp/pppoe/dhcpv6.go`, `internal/cp/dhcpv6` (`ParseDatagram`) | PP-105 |
| bng_pppoe's IPv6 node: the session's prefixes, encap6, the routes, the counters, the capability | osvbng-vpp `bng_pppoe` | PP-89, PP-90, PP-97 |
| The RADIUS reader: Framed-IPv6-Prefix, Framed-IPv6-Pool, Framed-Interface-Id; the local user's `slaac-prefix` and `slaac-pool` | `internal/cp/aaa/radius/accept.go`, `osvbng-aaa`, `internal/cp/aaa/service.go` | PP-107 to PP-109 |
| The install at the first NCP, the re-assert at the second and at the Reply | `internal/cp/pppoe/frontend.go`, `session.go`, `ipcp.go`, `ipv6cp.go` | PP-106 |

### The tree

```
subscriber-management
  subscriber-profiles/subscriber-profile[name]/config
    + slaac-pool                                   ipam, by augment: a pd-pool
                                                   of delegated-length 64
  aaa/users/user[username]/config
    + slaac-prefix, slaac-pool                     aaa: the local Framed-IPv6-
                                                   Prefix and Framed-IPv6-Pool
  pppoe/profiles/profile[name]
    ipv6/config: enabled, server-duid,
                 uses osvbng-sm:dhcpv6-server-config
                   (preferred-lifetime, valid-lifetime, renewal-time,
                    rebinding-time, rapid-commit, offer-timeout, decline-hold),
                 uses osvbng-sm:ipv6-ra-config
                   (ra-interval, router-lifetime, hop-limit, mtu,
                    dns-server, dns-search)
  subscribers/subscriber[id]/state/pppoe
    + ipv6cp-opened, local-interface-id, peer-interface-id
  ipoe/profiles/profile[name]/ipv6/config          unchanged to a reader: its
                                                   leaves now come from the
                                                   two groupings
```

The two groupings move from osvbng-ipoe to osvbng-subscriber-management
(the hub, design/subscriber-management.md) with their leaves, types,
defaults, `osvbng:validate` names and descriptions unchanged, so
osvbng-ipoe's rendered tree is byte-identical and every lab configuration
stands; the family enable (`enabled`) and `server-duid` stay each
module's own, since their verifiers are the module's (`ipoe-families`
holds server-duid under ipoe, `pppoe-ipv6` under pppoe). The rules the
groupings carry (rfc9915 21.4 and 21.6 for the timers, rfc4861 6.2.1
and rfc8106 5.2 for the RA) are exported by the pipeline package as
`pipeline.VerifyDhcpv6Timers` and `pipeline.VerifyRA` over the
groupings' JSON shapes (`pipeline.Dhcpv6ServerConfig`,
`pipeline.Ipv6RAConfig`) and called by both modules' verifiers; the
DNSSL encoder moves there with them. The relay leaves (`mode`,
`server`, `transaction-timeout`, `remote-id`, `subscriber-id`,
`client-link-layer-address`, `client-lease`) are the ipoe profile's
alone: PPPoE's DHCPv6 is served from the CP's records (SERVER) and a
relay over PPP is not built.

`slaac-pool` (osvbng-ipam 0.5.0) is a leafref to a pd-pool; the
`ipv6-pool-range` verifier refuses a slaac-pool whose pd-pool has a
`delegated-length` other than 64 (rfc4862 5.5.3 d: the prefix length
plus PPP's 64-bit identifier is 128, PP-99). The allocator's prefix
walk, the group binding and the SrgPrefix projection are the pd-pool's
as built; a pool may serve as both a pd-pool and a slaac-pool only on
paper (the verifier refuses one pool named by both leaves of one
profile, since one allocation index would serve two arms).

### The frontend

- **The phase.** After Authentication the frontend opens IPCP and
  IPv6CP side by side (rfc7084 WLL-3; TR-459 4.5.18 step 10 has the
  RG send its IPv6CP request after the PAP or CHAP outcome), each an
  `automaton` of its own over the profile's four counters (PP-91:
  IPv6CP is LCP's mechanism with codes 1 to 7, a packet before the
  Network-Layer phase discarded and counted, a Code-Reject for codes
  8 and up). IPv6CP is opened only when the delivery serves IPv6: the
  pppoe profile's `ipv6` enabled, the circuit's port in a resilience
  group (the group's link-local is ours, below), every member of the
  group advertising `ipv6` and `nd_offload` (the gate of ADR 0040 point
  11, checked at the first IPv6CP Configure-Request as the echo
  offload is checked at the PADI), and the peer's MRU at least 1280
  (PP-90). When any of these fails the peer's IPv6CP Configure-Request
  draws a Protocol-Reject (rfc1661 5.7: the protocol is not available
  on this link) with a counter naming the reason (`refused ipv6: port
  access0 is in no resilience group`, `refused ipv6: profile ppp-std
  serves no ipv6`, `refused ipv6: ipv6 or nd offload not advertised by
  up-lab-2`, `refused ipv6: peer mru 1200 below 1280`) and the session
  continues IPv4-only (bngblaster marks IPv6CP REJECTED and comes up,
  research/pppoe.md oracles); we send no IPv6CP Configure-Request of
  our own in that case. A peer that Protocol-Rejects our IPv6CP closes
  that automaton alone (RXJ-, PP-41) and the session is IPv4-only; a
  peer whose IPCP is refused or rejected comes up IPv6-only when
  IPv6CP opens; both NCPs finishing without opening closes the link
  (`ipcp.go`'s This-Layer-Finished rule, now "no NCP open or opening",
  Lost Carrier).
- **The Interface-Identifier (`ipv6cp.go`).** Our identifier is the
  modified EUI-64 of the group's virtual MAC (rfc5072 4.1 case 1: the
  OUI, ff:fe, the device part, the u bit inverted; `dhcpv6.LinkLocalOf`
  gives the same bits, PP-92), so our link-local on the PPP link is the
  group's link-local that bng_srg defends and sources from (ADR 0041
  point 4 and its amendment point 4). Our Configure-Request carries it
  (PP-92's exactly one option, PP-96's SHOULD); a Configure-Nak of it
  is answered by repeating it (rfc1661 5.3 lets the Nak be ignored and
  ours is the group's, v0 defect 18), a Configure-Reject of it drops
  the option (PP-94) and the IPv6 half with it (no identifier, no
  link-local to advertise from: IPv6CP is closed with Terminate-Request
  and the session stays IPv4-only, counted `refused ipv6: identifier
  rejected`). The peer's request (PP-93): a non-zero identifier
  different from ours is Acked and becomes the peer's link-local
  (fe80:: plus the identifier, PP-97), the entity's `ipv6_next_hop`;
  zero, or equal to ours, is Nak'd with the suggestion: the Accept's
  Framed-Interface-Id when present (PP-107), else the EUI-64 of the
  peer's MAC with the u bit zero (rfc5072 4.1's "u bit MUST be zero
  unless EUI-derived for the peer's exclusive use", reproducible across
  the peer's restarts, never ours since ours is the virtual MAC's;
  v0 defect 20); both zero draws the Configure-Reject with zero (never
  reached: ours is never zero). A request without the option is Nak'd
  once with the option appended (PP-95) and, when the next request
  still omits it, refused: a peer with no identifier has no link-local
  to route to, so IPv6CP is closed and the session stays IPv4-only,
  counted `refused ipv6: peer has no interface identifier`. Max-Failure
  turns the Naks into Rejects as the automaton does for every layer
  (PP-44).
- **The SLAAC arm.** At IPv6CP's open (the first Configure-Request we
  send) the Address stage offers the SLAAC prefix with zero instants
  (`Allocator.OfferSLAAC(req, until)`: the admission's static
  `SLAACPrefix`, its `SLAACPool`, else the subscriber profile's
  `slaac-pool`; held for `offer-timeout` until bound); the arm is bound
  at the IPv6CP Configure-Ack (`BindSLAAC`), the instant the peer can
  form an address from it. No source is not a refusal: a profile with
  IPv6 enabled and no SLAAC source advertises no prefix and the peer's
  WAN address is DHCPv6's or none (rfc7084 WAA-7 covers a CE router
  with a delegated prefix only), counted once per session `slaac: no
  source`. IPv6CP's This-Layer-Down on its own frees every IPv6 arm
  of the session, this one and the two the in-band DHCPv6 bound
  (`releaseIPv6`), and re-asserts the session in one Commit (v0
  defect 32; PP-118, vbng #601). The link stays whatever is left.
- **The install points (PP-106).** The entity is committed at the
  first NCP's Configure-Ack (IPCP's as today, or IPv6CP's) with the
  binding as the Address stage holds it, and the same `Commit` is run
  again on the installed session when the second NCP opens (the core
  rewrites the context and re-asserts the entity when the evidence or
  the addresses changed, the family-joining path of
  design/dhcpv6-ipoe.md "The pipeline") and at the DHCPv6 Reply that
  binds an IA_PD or IA_NA arm (`act6`'s `Commit` on the installed key,
  as the ipoe frontend does). TR-459 4.5.18 step 11's modification
  before the IPv6CP ack is this re-assert before our Configure-Ack
  leaves, the shape `ipcp.go` has. A session whose IPv6CP opened with
  no bound arm (SLAAC-less, waiting for DHCPv6) is still committed:
  the entity carries the link's RA, which is what starts the peer's
  DHCPv6 (M or O), and bng_pppoe accepts a session with no address
  (it forwards nothing for IPv4 and admits no global IPv6 source until
  one is bound; the echo offload runs). The context's pppoe arm gains
  `ipv6cp_opened`, `local_interface_id` and `peer_interface_id`, so a
  restored CP rebuilds IPv6CP Opened with both identifiers and the
  entity's next hop without renegotiating (`rebuild`), and the entity
  is built from the record alone (ADR 0032 point 1).
- **The entity (`Entity`).** `SubscriberAddressing` gains
  `slaac_prefix` (contract v0.6, additive) filled by the core from the
  binding's bound SLAAC arm beside `ipv4_address`, `ipv6_address` and
  `delegated_prefix`; `ipv6_next_hop` is the peer's link-local from the
  record. `PppoeSession.ipv6_ra` is the link's `Ipv6Ra`: the profile's
  RA leaves rendered as the access reconciler renders a circuit's
  (`max_interval_seconds`, `router_lifetime_seconds`, `hop_limit`,
  `mtu`, `dns_servers`, `dns_search`), `other` true, `managed` true
  exactly when the session has an IA_NA source (the admission's
  `IPv6Address`, `IPv6Pool` or the subscriber profile's `ipv6-pool`;
  ADR 0041 amendment point 2), and `prefixes` holding the bound SLAAC
  prefix with `autonomous` true, `on_link` false, the valid and
  preferred lifetimes the profile's `valid-lifetime` and
  `preferred-lifetime` (PP-98, PP-103). Absent when the session has no
  IPv6 half.
- **In-band DHCPv6 (PP-105, `dhcpv6.go` in the pppoe package).** A
  session frame of protocol 0x0057 reaches the frontend only when
  bng_pppoe punted it (a UDP 547 datagram; every other IPv6 datagram
  is the UP's). `sessionFrame` dispatches `protoIP6`: discarded and
  counted before IPv6CP is Opened (PP-89); else `dhcpv6.ParseDatagram`
  (the codec's `Parse` split at the IPv6 header: the Ethernet and VLAN
  walk stays in `Parse`, the IPv6, UDP and checksum rules in
  `ParseDatagram`, the arrival's MAC the session's) and `Validate`
  against the profile's DUID-EN, then the engine as the ipoe frontend
  drives it: `AddressRequest.Addressing6(adm.AuthResult)` from the
  session's admission (no second AAA exchange: the session is
  installed or admitted), `Server.Handle` with a `dhcpv6.Delivery`
  rendered from the pppoe profile's `ipv6` container (the DUID-EN, the
  lifetimes and timers, rapid-commit, offer-timeout, decline-hold, the
  DNS lists overridden by the Accept's or the local user's `DNS6`, the
  gateway our link-local), and `act6`'s outcomes: an Advertise or
  Reply sent as a session frame through `ReplyAs(PROTOCOL_PPPOE_
  SESSION)` carrying `BuildSession(id, 0x0057, Datagram(ourLinkLocal,
  m.SrcIP, 547, 546, reply))`, a Reply with a bound arm committing the
  entity with the arm (the PD route and the IA_NA /128 on the UP), a
  Release or Decline narrowing through `Reinstall`, an
  Information-request answered from the profile. The relay modes are
  not offered over PPP (the Delivery's relay fields stay empty; a
  message under a profile is always served). The DHCPv6 evidence
  rides the `Dhcpv6Evidence` arm of the context beside the pppoe arm,
  as the IPoE dual-stack session carries it beside DHCPv4's. A
  message whose source is not the peer's link-local is dropped and
  counted (v0 defect 19). The engine's T1, T2 and lifetimes drive the
  peer's Renew and Rebind in-band; the core's `Tick` expires an arm
  and narrows the session.
- **The lifecycle of the DHCPv6 arms (PP-117, PP-118; ADR 0040's
  amendment of 2026-12-06, vbng #601).** A PPP session is the
  authenticated link, not its leases: the frontend answers
  `LinkHeld` true, so the core's narrow re-asserts the entity with no
  address where an IPoE session would end, on a Release, a Decline
  or the expiry of the last bound arm, and the peer's next Solicit is
  served on the same session. What ends the link is LCP, the PADT,
  the timers or an operator, and the PPP engine's own rule that an
  NCP which finishes with no other NCP open or opening closes the
  link (`Link.ncpFinished`). IPv6CP down on its own releases all
  three IPv6 arms in one Commit (`releaseIPv6`), and a session
  rebuilt under a profile whose ipv6 was disabled does the same at
  the rebuild. The session keeps no copy of the evidence:
  `BindDhcpv6` writes it in the Reply's own Commit, the record keeps
  it, and the frontend's `Narrowed` drops it when the record holds
  neither an IA_NA address nor a delegated prefix
  (`dhcpv6.TrimEvidence`, called by the core wherever it refreshed
  the record's addresses), so it cannot outlive the binding or be
  written by a Commit other than the Reply's; a Commit the journal
  refuses leaves the core's record as it was. A good IPv6CP
  Configure-Request in Opened (rfc1661 4.3) takes the arms at its tld
  and programs the link again before the ack (`ipv6cp.receive`,
  `downTold`); an IPv6CP that finishes while IPCP carries the link
  takes what an LCP renegotiation left. Not covered: a link rebuilt
  after a CP restart serves only the NCPs its record held Opened
  (vbng #620); a layer event raised by the Restart timer cannot
  commit (vbng #621).
- **The delivery.** `delivery` gains `ipv6` (enabled, the server DUID,
  the `dhcpv6.Delivery`, the RA parameters, whether the subscriber
  profile names an `ipv6-pool`) and the group's link-local per port
  (the ipoe delivery's derivation, `linkLocalOfPort`), rendered per
  generation as today. A session captures its delivery at admission.
- **Accounting.** The context carries `slaac_prefix`; the
  Accounting-Request's Framed-IPv6-Prefix is the SLAAC prefix for a
  PPPoE session (rfc6911 2.1), Delegated-IPv6-Prefix the PD and
  Framed-IPv6-Address the IA_NA, from the context as today.

### The RADIUS reader and the local user

`readIPv6` (RAD-72 to RAD-74 as rfc6911 2.1 and 2.4 settle them, PP-108,
PP-109): Framed-IPv6-Address and a /128 Framed-IPv6-Prefix are the
static IA_NA address as built; a Framed-IPv6-Prefix shorter than /128
is the static SLAAC prefix (`AuthResult.SLAACPrefix`), no longer a
framed route (a frontend that advertises no prefix counts it
`not applied: slaac prefix` and routes nothing, the IPoE twin of
DH4-63); Framed-IPv6-Pool names the SLAAC pool (`SLAACPool`, a pd-pool
of length 64, refused by name when the configuration lacks it) and no
longer stands in for the IA_NA pool, which is Stateful-IPv6-Address-
Pool's alone (rfc6911 2.5; step 6's fallback removed, recorded in
research/dhcpv6-ipoe.md's RAD-73 evidence); Framed-Interface-Id
(`InterfaceID`, 8 octets) is the suggestion IPv6CP Naks a zero or
colliding peer identifier with (PP-107) and is never sent in the
Access-Request (the hint's precondition, a negotiated option, never
holds before Authentication). `AaaAddressing` in the journal carries
`slaac_prefix`, `slaac_pool` and `interface_id`. The local user gains
`slaac-prefix` (a /64) and `slaac-pool` (a pd-pool leafref) in osvbng-aaa,
read by the local provider as its IPv6 leaves are.

### The dataplane (osvbng-vpp)

bng_pppoe, API 1.1 additive (ADR 0042 amendment):

- `bng_pppoe_session_t` grows to two cache lines: the first as today
  with the IPv6 FIB index beside the IPv4 one; the second
  `slaac_prefix` (ip6 address, length 64 or 0 for none),
  `delegated_prefix` with `delegated_len`, `client_ip6` (the IA_NA
  /128, `::` for none), `client_ll`. `bng_pppoe_session_add` carries
  them (`client_ip4` may be 0.0.0.0: a session with no IPv4; a session
  with no address at all is accepted, see the install points) and
  `bng_pppoe_session_details` returns them with `rx6_packets`,
  `rx6_bytes`, `tx6_packets`, `tx6_bytes`. `bng_pppoe_capabilities_get`
  answers ipv6 true.
- The routes: the SLAAC /64, the delegated prefix at its length and
  the IA_NA /128, each present when the session has it, as FIB entries
  in the session's VRF's IPv6 table (`fib_table_find(FIB_PROTOCOL_IP6,
  vrf_id)`) with the plugin's DPO (`DPO_PROTO_IP6`) and the session
  index, added at the add and removed at the delete; the DPO type
  registers `bng-pppoe-encap6` as its IPv6 node; the uRPF interface
  stays the circuit.
- `bng-pppoe-encap6`: ip6-lookup resolves a route to the DPO and hands
  the packet here at the IPv6 header with the session index; hop
  limit at most 1 is `ip6-icmp-error` Time Exceeded (rfc4443 3.3), a
  packet longer than `ppp_mtu` is Packet Too Big with the MRU
  (rfc4443 3.2) and never fragmented (rfc8200 5), else the hop limit
  is decremented and the session's rewrite copied in with the PPP
  protocol patched to 0x0057 (the rewrite's last two bytes) and the
  PPPoE LENGTH written (payload plus 2); tx6 counters per thread.
- `bng-pppoe-input`'s 0x0057 branch, in order: the session is looked
  up as for IPv4; a frame whose IPv6 header is whole, next header UDP
  and destination port 547 is punted as PPPOE_SESSION whatever the
  session's state (the in-band DHCPv6 of ADR 0042 amendment point 4;
  without a session it is punted too, since the control plane owns
  the link's DHCPv6 and a session between the PADS and the install
  has no plugin entry yet, as every LCP frame is punted then); any
  other IPv6 of a session the plugin does not hold is dropped and
  counted `ip6 no session`; a link-local source (fe80::/10) passes to
  a link-local or multicast destination and is dropped otherwise
  (`ip6 off link`, rfc4291 2.5.6); an unspecified source passes to a
  multicast destination (a DAD probe, rfc4862 5.4.2) and is dropped
  otherwise; a multicast source is dropped; a global source is
  compared against the session's SLAAC /64, delegated prefix and IA_NA
  /128 (masked compares on the second line; a member absent compares
  false) and dropped and counted `ip6 spoofed` when none matches; the
  packet is then decapsulated into `ip6-input` on the circuit with
  `sw_if_index[VLIB_TX]` the session's IPv6 FIB index, counted rx6.
  An IPv4 datagram of a session with `client_ip4` zero is dropped and
  counted `ip4 no address`.
- The perf rig gains `pppoe6-baseline.sh` (input pass, spoofed, encap6;
  Clocks/Packet recorded in the osvbng-vpp PR as ADR 0036's and 0042's
  were).

bng_srg, API 1.2 additive (ADR 0041 amendment):

- `bng_srg_ra_config` gains the link's identity: `pppoe_session_id`
  (0 means the circuit itself, as today), `client_mac`, `outer_vlan`,
  `inner_vlan`, `outer_tpid`, and the prefix list (`n_prefixes` up to
  4, each `prefix`, `on_link`, `autonomous`, `valid_lifetime`,
  `preferred_lifetime`). A PPP link's RA state is a `bng_srg_ra_t` of
  its own found by (sw_if_index, session id, client MAC) through a
  main-thread hash beside `ra_by_sw_if_index`; it has no listener
  count: the add sends the first RA to the peer at once (the install's
  RA) and starts the initial burst when the group is active or absent,
  the delete frees it and sends nothing. The circuit's own RA state
  and listeners are unchanged for IPoE.
- The RA frame of a PPP link: Ethernet to the client MAC from the
  circuit's MAC (the virtual MAC on a grouped port) with the link's
  tags and ethertype 0x8864, the PPPoE header (0x11, code 0, the
  session id, LENGTH), protocol 0x0057, then the IPv6 RA from the
  circuit's link-local (the group's) to ff02::1, hop limit 255, with
  the M and O flags, Router Lifetime, Cur Hop Limit, the MTU, RDNSS
  and DNSSL options as a circuit's and one Prefix Information option
  per prefix in the list (type 3, length 4, L and A as given, the
  lifetimes, the prefix), and no Source Link-Layer Address option
  (PP-101). `bng_srg_build_ra` takes the prefix list and a flag for
  the option; `bng_srg_l2_header` gains the PPPoE encapsulation.
- The ND node (`bng-srg-nd`): a frame whose L2 ethertype (the two
  octets before `l3_hdr_offset`, which ethernet-input set at the PPPoE
  header) is 0x8864 is a PPP link's; its NS for the group's link-local
  or a global gateway is answered in place with the Ethernet addresses
  rewritten as today, the PPPoE header kept and its LENGTH set to the
  NA's size, no Target Link-Layer Address option (the NA is 24 octets
  of ICMPv6; PP-101), on the active member only; its RS is handed to
  the RS node with the PPPoE session id and client MAC, which finds
  the link's RA state and records the solicitation (the 6.2.6 delay
  and intake limit per circuit apply; the reply is the link's RA to
  its one peer). The hygiene rules (hop limit 255, the own-announcement
  drop, RA guard, NA dropped) are unchanged.
- `show bng srg ra` prints PPP links beside circuits.

### The driver (`internal/dataplane/vpp`)

- `applyPppoeSession`: the IPv4 address is optional; IPv6 members
  (`slaac_prefix`, `delegated_prefix`, `ipv6_address`, `ipv6_next_hop`)
  are refused by name when bng_pppoe answers ipv6 false; `pppoeDetail`
  carries them and the dump adopts them; a changed shape is a delete
  and an add as today. After the add, when the entity carries
  `ipv6_ra`, `SrgRaConfig` is called for the link (the circuit's
  sw_if_index, the session id, the client MAC, the tags, the rendered
  parameters with the prefix list through `renderRA`, which now accepts
  prefixes and checks each: a /64 for an autonomous one, preferred at
  or below valid); it is re-applied when the rendered parameters
  change and removed before the session's delete. `renderRA` for a
  circuit still refuses a non-empty prefix list by name (an IPoE
  circuit advertises none).
- `Capabilities()`: `Ipv6` is true when every loaded session plugin
  (bng_ipoe, bng_pppoe) answers ipv6 true.
- `SessionCounters` for `pppoe_session` fills the IPv6 fields from the
  dump's rx6 and tx6 counters.
- The mock dataplane records the PPPoE entity with its IPv6 members
  and RA.

### The lab

- tests/07-pppoe-local (v0 suite 04's IPv6 half): the port in a
  one-member resilience group (suite 04's shape) with a virtual MAC
  and a `gateway-ipv6-address`; the subscriber profile with a
  `slaac-pool` (a pd-pool `2001:db8:3::/48` of length 64) and a
  `pd-pool` (`2001:db8:300::/40` of length 56); the pppoe profile's
  `ipv6` with `server-duid`, `ra-interval 6`, `dns-server`,
  `dns-search`; bngblaster with `ip6cp` enabled and `dhcpv6` `ia-pd`,
  `ipv6-pps` and `ipv6pd-pps` streams. Cases: "A Dual-Stack Subscriber
  Comes Online With A SLAAC Prefix And A Delegated Prefix"
  (`session-info`'s `ipv6-prefix` inside the slaac-pool with /64,
  `ipv6-delegated-prefix` inside the pd-pool, `dhcpv6-state` Bound,
  `show bng_pppoe sessions` with the three members); "The Link's RA
  Carries The Prefix With A Set And No Link-Layer Option" (a capture
  on the access link: the RA framed in the session to the client MAC,
  M=0 O=1, the prefix option with A=1 L=0, RDNSS and DNSSL, no source
  link-layer option, the source the group's link-local); "IPv6 And
  Delegated-Prefix Traffic Forward Both Ways Through The Plugin" (the
  ipv6 and ipv6pd flows verified, rx6 and tx6 non-zero); "A Spoofed
  IPv6 Source Is Dropped And Counted" (a second bngblaster run with
  `access-ipv6-source-address` outside the prefixes: the `ip6 spoofed`
  counter rises and the flow never verifies); "An NS For The Gateway's
  Link-Local Over The Link Is Answered Without A Link-Layer Option"
  (the scripted ND client framing its NS in the PPPoE session, below);
  "An IPv4-Only Client Rejects
  IPv6CP And Comes Up IPv4-Only" (`ip6cp` disabled, the Protocol-Reject
  counted, one address); "The Client's Terminate-Request Removes Every
  Route" (the routes gone from `show ip6 fib`).
- tests/06-pppoe-radius (v0 suite 06's IPv6 attributes): user1 gains
  Framed-IPv6-Prefix `2001:db8:3:1::/64`, Delegated-IPv6-Prefix
  `2001:db8:300:100::/56` and DNS-Server-IPv6-Address; user2 gains
  Framed-IPv6-Pool and Delegated-IPv6-Prefix-Pool naming the pools; a
  one-member group as suite 07. Cases: the static prefixes on the
  session and in `ipv6-prefix` and `ipv6-delegated-prefix`, the pools
  selected by name, the Accounting Start carrying the family bound at
  the first NCP's install (Framed-IPv6-Prefix with bngblaster's NCP
  order), the other family's address on the first record after it
  binds, the Stop carrying the address and both prefixes.
- tests/10-pppoe-switchover: the one PPPoE session dual stack (the 07
  profile shape on the two-UP group): "The Dual-Stack Session Is On
  Both Members With Its Prefixes", "The Link's RA Comes From The Active
  Member Only", the switchover cases extended with the ipv6 and ipv6pd
  flows verified and `rx6` counted on the new member within the
  budget, both directions, sessions-flapped 0.
- The NS over PPP: bngblaster answers NS and sends none (research/
  pppoe.md oracles) and tests/lib/nd-client.py is Ethernet-only, so the
  NA responder over PPP is proven by a Robot case that sends an NS
  inside the live PPPoE session from the subscribers container through
  the scripted ND client's new `--pppoe <session-id>` encapsulation
  (the session id and the client MAC read from bngblaster's
  `session-info`), the NA's shape checked in the bridge capture (to
  the client MAC inside the session, no Target Link-Layer Address
  option, the PPPoE LENGTH the NA's size). Shell stays a keyword's
  implementation detail.

### Resilience contract (rule 10)

Projected to every member: the PppoeSession entity with its SLAAC,
delegated and IA_NA prefixes, the peer's link-local and the link's RA
parameters, so both members hold the routes, the filter and the RA
state. On a group state change: the backup's bng_srg sends no RA and
answers no NS for the link (ADR 0041), bng_pppoe's gate stops the
echoes (ADR 0034); the new active's RA burst per link starts at
activation and its first Echo-Request moves the MAC (ADR 0035); the
peer's default router, SLAAC address and delegated prefix are unchanged
across the move (rfc4861 6.2.8: the same source, the group's
link-local on every member). CP failover: the context's pppoe arm
carries `ipv6cp_opened` and both identifiers, the lease record the
SLAAC, IA_NA and IA_PD arms, the `Dhcpv6Evidence` arm the DUID and
IAIDs; a restored CP rebuilds the NCP states, re-asserts the entity
with every member and answers the next in-band Renew from the record
with the same DUID-EN.

### No-lock-in answers (rule 9)

L2TP LNS runs IPv6CP over its transport with the same package
(`internal/cp/ppp`, ADR 0072, extracted by vbng #554) and
forwards ND and DHCPv6 to the LNS (TR-459 A.4); the link's identity is
the circuit, the session id and the client MAC whatever the tags or
tunnel beneath; a non-VPP UP implements the per-link RA, the NA answer,
the three routes, the source check and the counters and advertises
`ipv6` and `nd_offload`; the SLAAC pool, the static prefix, the RA and
DHCPv6 leaves are the operator's or the Accept's, the identifier
derivation, the M rule, the omitted link-layer options and the punt
rule are mechanism recorded in the ADR amendments.

### Ledger mapping (PP-89 to PP-110)

| Id | Where | Evidence |
| --- | --- | --- |
| PP-89 | `frontend.go` sessionFrame: 0x0057 before IPv6CP Opened discarded and counted; bng_pppoe's `ip6 no session` | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply`; tests/07 "An IPv4-Only Client Rejects IPv6CP And Comes Up IPv4-Only" |
| PP-90 | `ipv6cp.go`: a peer MRU below 1280 refuses the IPv6 half | `TestPeerMruBelow1280RefusesTheIpv6Half` |
| PP-91 | `ipv6cp.go` receive: codes 1 to 7, Code-Reject beyond, discarded before the Network-Layer phase | `TestIpv6cpIsLcpWithCodesOneToSeven` |
| PP-92, PP-96, PP-97 | `ipv6cp.go` options: our identifier the group's EUI-64, the request carrying exactly one option, the peer's link-local as the next hop, the ungrouped refusal | `TestIpv6cpUsesTheGroupsEui64AndRefusesAnUngroupedPort`, `TestPppoeSessionProgramsTheIpv6MembersAndTheLinkRa` |
| PP-93, PP-94, PP-95 | `ipv6cp.go` answer: the four responses, the Nak repeated, the Reject dropping the option, the appended option once | `TestIpv6cpInterfaceIdentifierRules` |
| PP-98, PP-103 | `Entity`: the prefix with A=1 L=0 and the profile's lifetimes; bng_srg's Prefix Information option | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply`, `TestLinkRaPrefixesAreChecked`; tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option" |
| PP-99 | `slaac-pool` as a pd-pool of length 64, the verifier; the SLAAC arm | `TestSlaacPoolMustBeAPdPoolOfLength64`, `TestOfferAndBindSlaac`; tests/07 "The Dual-Stack Subscriber Holds A SLAAC Prefix And A Delegated Prefix" |
| PP-100, PP-101, PP-102, PP-104 | bng_srg's RA state per link, the frame in the session, no link-layer options, the NA in place over PPP; the driver's `SrgRaConfig` per session | `TestPppoeSessionProgramsTheIpv6MembersAndTheLinkRa`, `TestLinkRaFailureIsRetriedByTheReassert`, `TestPppoeAdoptionClaimsTheIpv6MembersAndAssertsTheRa`; tests/07 "The Link's RA Carries The Prefix With A Set And No Link-Layer Option", "An NS For The Gateway's Link-Local Over The Link Is Answered Without A Link-Layer Option"; tests/10 "The Link's RA Comes From The Active Member Only" |
| PP-105 | `dhcpv6.go` (pppoe): the in-band dispatch, `ParseDatagram`, the engine, the reply in the session; bng_pppoe's punt rule | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply`, `TestParseDatagramIsParseWithoutTheEthernetWalk`; tests/07 "The Dual-Stack Subscriber Holds A SLAAC Prefix And A Delegated Prefix" |
| PP-106 | the install at the first NCP, the re-assert at the second and at the Reply | `TestInstallAtTheFirstNcpAndReassertAtTheSecondAndTheReply`, `TestRestoredContextRebuildsIpv6cpFromTheRecord` |
| PP-107 | `accept.go` Framed-Interface-Id into `InterfaceID`; `ipv6cp.go` uses it as the suggestion; never in the Access-Request | `TestFramedInterfaceIdIsTheNakSuggestion`, `TestAccessRequestPerArm` |
| PP-108, PP-109 | `accept.go`: Framed-IPv6-Prefix below /128 as the SLAAC prefix, Framed-IPv6-Pool as the SLAAC pool, the IA_NA fallback gone; the local user's leaves | `TestAcceptReadsTheIPv6Attributes`, `TestLocalUserIPv6Leaves`; tests/06 "RADIUS Assigns The SLAAC And Delegated Prefixes By Attribute" and the pools by name in "The Veesix VSA Selects The Service Profile And An Idle Session Ends With Idle-Timeout" |
| PP-110 | n/a, binds the CPE | research/pppoe.md |

### DHCPv6 relay and proxy inside the session (ADR 0106)

The in-band server answers from the control plane's records. Under a
profile whose ipv6 `mode` is RELAY or PROXY the same entry point
(`dhcpv6.ServePPP`) forwards the message upstream, and the answer comes
back from the core side. This holds for a PPPoE session and for an
L2TP LNS session alike: the relay is one implementation in
`internal/cp/dhcpv6`, and each frontend gives it the session's facts
(`dhcpv6.PPPLink`) and its session (`dhcpv6.PPPSession`).

- **The leaves.** `osvbng-ppp`'s ipv6 grouping: `mode`,
  `dhcpv6-server`, `transaction-timeout`, `remote-id`,
  `subscriber-id`, `client-link-layer-address`, `client-lease`.
  `dhcpv6.RelayLeaves` decodes them, `VerifyRelay` holds the mode to
  its companions for both profiles, `Apply` puts them on the engine's
  `Delivery`.
- **The gateway.** Each frontend's view reads the first IPv6 address
  of the circuit's unnumbered interface and that interface's instance.
  None, and `relayPPP` drops and counts.
- **Client to server (`ppprelay.go`, `relayPPP`).** In order: a
  Relay-forward from the peer is dropped; the 16.x validation (any
  server under RELAY, ours under PROXY); the gateway; the proxy's
  local answers through the in-band server (`servePPP`) with the
  capped delivery; what the provider named, counted at the Solicit;
  the proxy's swap of the Server Identifier; the record; the forward
  to every server through `FrameContext.Route`; a Release or Decline
  freeing its arms and narrowing the session.
- **The record (`ppptx.go`).** `dhcp6ppptx` in the shard's Redis, by
  the gateway, the peer-address and the transaction-id, with an index
  by key. It names the frontend (`Access`) and the client's DUID.
- **Server to client.** The uplink's DHCPV6 punt reaches the ipoe
  frontend, whose `upstream6` offers a reply that is no transaction of
  its own (`FrameContext.OfferReply`). A frontend that implements
  `pipeline.ReplyTaker` calls `dhcpv6.UpstreamPPP`, which takes the
  frame only when the record names that frontend, and the frontend
  finds the session by the record's key, takes the key's
  serialization and the session's mutex and runs `upstreamPPP`: the
  record again, the DUID, the peer, then the Advertise's hold, the
  Reply's `Grant6` and `Bind6` and the session's `BindDhcpv6`, the
  delivery through the session's `Send`.
- **A reply for a session this replica does not hold** is dropped and
  counted: a session is rebuilt by a frame of its own, which carries
  its circuit, and the client's retransmission is one.
- **The redirect.** `netinst.relayingInstances` reads the pppoe and
  l2tp profiles' ipv6 mode beside the ipoe profiles' and puts DHCPV6
  on the uplinks of the circuit's instance.
- **What moved.** The reading of a grant, the proxy's lifetimes and
  rewrites and the retired arms are `internal/cp/dhcpv6/proxy.go`; the
  ipoe frontend's relay half calls them.

Resilience (rule 10): the record is in Redis and names a key, the
binding is journaled, the gateway is the group's, and the delivery
leaves through the session's group's active member. A switchover
between a forward and its reply costs a retransmission when the
session is not yet rebuilt on the new replica.

| Id | Where | Evidence |
| --- | --- | --- |
| PPR-1, PPR-2 | `relayPPP` step 8; `link6` in the pppoe frontend and the LNS | `TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession`, `TestDhcpv6InsideAnLnsSessionIsRelayedAndTheReplyBindsTheSession`; tests/14 "DHCPv6 Inside A PPPoE Session Is Relayed To Kea And Its Reply Binds The Session"; tests/46 "DHCPv6 Inside A Session Is Relayed To Kea And Its Reply Binds The Session" |
| PPR-3 | `relayPPP` steps 1 and 3; `ServePPP`'s source check | `TestAPppoeRelayWithoutAGatewayOrFromAChainForwardsNothing` |
| PPR-4 | `UpstreamPPP`, `upstreamPPP` steps 1 and 2; `TakeReply` in both frontends | the two relay tests; `TestARelayedReplyForASessionThatEndedIsDropped` |
| PPR-5 | `upstreamPPP` step 4 | the two relay tests; the two lab cases |
| PPR-6 | `relayPPP` step 9; `upstreamPPP`'s `retire` | the two relay tests |
| PPR-7 | `relayPPP` step 5 | `TestDhcpv6InsideAPppoeSessionIsRelayedAndTheReplyBindsTheSession` |
| PPR-8 | `relayPPP` steps 4 and 6; `proxy.go` | `TestDhcpv6InsideAPppoeSessionIsProxiedWithOurIdentifierAndACappedLease`; tests/14 "A Proxied PPPoE Session's Renewal Is Answered From The Record" |
| PPR-9 | `FrameContext.OfferReply`; `upstream6`'s lookup | the two relay tests (a reply that is nobody's is not taken) |
| PPR-10 | `netinst.relayingInstances` | `TestAPppProfileThatRelaysPuntsDhcpv6OnItsInstancesUplinks` |
| PPR-11 | `dhcpv6.VerifyRelay` | `TestAPppoeProfilesRelayLeavesAreHeldToItsMode`, `TestAnL2tpProfilesRelayLeavesAreHeldToItsMode` |

## TCP MSS clamp (issue #221; ADR 0043)

The one open row of work package 4, v0 suite 22's MSS half. The
research is research/pppoe.md "TCP MSS clamp" (PP-111 to PP-116); the
decisions are ADR 0043's six points. This section is the design at
the depth the implementation PRs are written to.

### The pieces

- The service profile's `tcp-mss-clamp` container (osvbng-sm): `enabled`
  (boolean, default true), `ipv4-mss` (uint16 536..8960), `ipv6-mss`
  (uint16 1220..8940). The verifier `sm-tcp-mss-clamp` refuses an
  explicit value under `enabled false`. The ranges are rfc9293 3.7.1's
  defaults at the low end (PP-115) and a 9000 octet link less the fixed
  headers at the high end.
- `Frontend.LinkMTU(sc) uint32` (ADR 0032 amended): the pppoe
  frontend returns the record's peer MRU (`sc.pppoe.peer_mru`), the
  ipoe frontend returns 1500 (rfc894). Both are facts of the record,
  so a restored CP derives the same values.
- The producer, in the pipeline core's `install`: `mssClamp(profile,
  linkMTU)` builds the entity's `ServiceBundle.MssClamp`: nil when the
  profile disables it; otherwise `enabled true` with each family's
  explicit value, else `linkMTU - 40` and `linkMTU - 60` (rfc6691 sec
  2, PP-111), else 0 for a family with neither (a LinkMTU of 0). The
  bundle is merged with the stats interval the services already
  carry; `statsServices` becomes `services(sc, linkMTU)`.
- The contract: `MssClamp` unchanged (`enabled`, `ipv4_mss`,
  `ipv6_mss`), resolved values, identical on every member (rule 10).
- bng_pppoe and bng_ipoe 1.2 (osvbng-vpp): `mss4` and `mss6` on
  `session_add` and `session_details`, `mss_clamp` on the capability
  reply, `mss <v4> <v6>` on the CLI's session command and the values
  on the show. The session structs take the two u16 in spare bytes
  (`_pad` on bng_pppoe's first line and `_pad1` on its second;
  `_pad` and `_pad1` on bng_ipoe's) so neither line grows. A shared
  inline `bng_tcp_mss_clamp (tcp, max, &checksum)` does the option
  walk and the incremental checksum (rfc9293 3.1, 3.2; PP-112 to
  PP-114); each node calls it under `PREDICT_FALSE (protocol == TCP
  && SYN)` with the family's value when it is not 0, on the encap
  nodes after the MTU check and before the rewrite is prepended, on
  the input nodes after the source check and before the
  decapsulation. Each node counts `TCP SYN MSS clamped`; the IPv6
  nodes count a SYN behind an extension header as `TCP SYN not
  clamped, extension header` (ADR 0043 point 1).
- The driver: `pppoeDetail` and `ipoeDetail` gain `MSS4`, `MSS6`;
  the apply fills them from the entity's `services.mss_clamp` when
  enabled, refuses an enabled clamp on a plugin whose capability
  lacks `mss_clamp` ("bng_pppoe does not clamp the MSS on this
  dataplane"), and the dump reads them back so an adopted session
  compares equal and a changed value is the one add (bng_pppoe 1.4,
  ADR 0047).
- The capability: `PuntCapabilities().Pppoe.MssClamp` and
  `.Ipoe.MssClamp` from the plugins' replies; nothing is advertised
  on the SCi Hello for it (ADR 0043 point 3: no admission gate).

### The lab

- tests/lib/tcp-syn.py: a raw-socket SYN with a chosen MSS (python3,
  no scapy, nd-client.py's shape), mounted into the subscribers
  container: `--access eth1 --core eth2 --direction up|down
  --client-mac --ac-mac --client-ip --core-ip --gateway [--pppoe <sid>]
  [--vlan 100.7] [--mss N] [--syn-ack]`. Upstream it frames the
  subscriber's SYN on the access edge (inside the session, tagged) and
  reads the forwarded copy's MSS on the core edge; downstream it
  resolves the gateway by ARP, sends the far end's SYN or SYN-ACK from
  the core edge and reads the copy inside the session on the access
  edge. tests/tcpsyn.robot holds the keywords (`SYN Should Arrive With
  MSS`, `PPPoE Session Wire Identity`, `IPoE Session Wire Identity`,
  `Session Clamp In VPP Should Be`).
- tests/08-pppoe-max-payload: "The Session's MSS Clamp Follows The
  Negotiated MRU" (mss 1460 1440 on the 1500 session, a SYN announcing
  65535 reaches the core with 1460, a SYN-ACK from the core announcing
  65535 reaches the session with 1460, a SYN at 1400 passes untouched,
  both nodes count the rewrite) and "At 1492 The Clamp Is 1452 And A
  Home LAN's SYN Is Rewritten" (mss 1452 1432, 1460 to 1452 both ways
  on the single-tagged circuit).
- tests/10-pppoe-switchover: "The Clamp Is On Both Members And The
  Active Rewrites The SYN" (1452 1432 on up1 and up2, the rewrite both
  ways through up1), "The Clamp Follows The Move To up2" (the rewrite
  through up2 with its counter moving) and "The Clamp Follows The Move
  Back To up1".
- tests/04-ipoe-local: "An IPoE Session Clamps To Ethernet" (1460 1440
  on the session, a SYN and a SYN-ACK announcing 65535 rewritten to
  1460 both ways, bng_ipoe's nodes counting).

### Ledger mapping (PP-111 to PP-116)

| Id | Where | Evidence |
| --- | --- | --- |
| PP-111, PP-116 | `pipeline/mss.go` mssClamp from `Frontend.LinkMTU`: minus 40 and 60, explicit beats auto, the pppoe MRU and the ipoe 1500 | `TestMssClampDerivesFromTheLinkMtu`, `TestServicesCarryTheClampBesideTheStatsInterval`, `TestMssConfigReadsAsThePolicy`, `TestLinkMtuIsThePeerMru`, `TestLinkMtuIsEthernet`; tests/08 "The Session's MSS Clamp Follows The Negotiated MRU", "At 1492 The Clamp Is 1452 And A Home LAN's SYN Is Rewritten"; tests/04 "An IPoE Session Clamps To Ethernet" |
| PP-112, PP-113, PP-114 | the plugins' `bng_tcp_mss_clamp` (bng_punt/bng_tcp_mss.h): SYN only, lower only, never add, the option walk, the checksum; the driver's `mssValues` | tests/08 "The Session's MSS Clamp Follows The Negotiated MRU" (both directions, a SYN at the clamp untouched); tests/10 "The Clamp Is On Both Members And The Active Rewrites The SYN", "The Clamp Follows The Move To up2", "The Clamp Follows The Move Back To up1"; tests/04 "An IPoE Session Clamps To Ethernet"; `TestMssClampIsProgrammedOnBothPluginsAndRefusedWithoutTheCapability`, `TestMssClampIsAdoptedFromTheDump` |
| PP-115 | the leaf ranges and the verifier; PP-90's refusal | `TestTcpMssClampLeavesAreVerified`, `TestPeerMruBelow1280RefusesTheIpv6Half` |

## Dynamic authorization and Disconnect (issue #261; ADR 0045)

Step 9, first of two issues: the dynamic authorization server (DAS)
of rfc5176 and the Disconnect-Request through the one routine. The
research is research/coa-disconnect.md (DA-1 to DA-38, the options,
the Error-Cause table, v0's fourteen defects); the decisions are ADR
0045 points 1 to 5 and 7. CoA (points 6, 8 and 9) is #262, "CoA"
below.

### The pieces

- **The module** (osvbng-radius 0.4.0): `aaa/radius/dynamic-authorization`
  with `config` (`enabled` default false, `listen-address` IPv4,
  `port` 3799, `replay-window` 1..3600 s default 300,
  `require-event-timestamp` default false) and `state` (the config
  re-exported and `counters`: `unknown-source`, `malformed`,
  `invalid-code`, the discards that have no client). ADR 0045 point
  2's "mandatory when the container exists" is an `enabled` leaf,
  because the conventions forbid presence containers (YM-14).
  `listen-address` is optional since ADR 0056 (vbng #396): unset,
  the server binds the unspecified address and replies from the
  address each request was sent to (IP_PKTINFO), which is how a
  two-replica CP enables it from the shared configuration; the
  `radius-das` verifier that refused enabled without an address is
  gone. Clients
  may be configured while it is disabled, so an operator can stage
  them first. `clients/client[address]` with `config` (`address` IPv4,
  `secret-key` mandatory, `osvbng:sensitive`, `server-group` a mandatory
  leafref to a server group, `require-message-authenticator` default
  false) and `state` (the config and `counters`: disconnect-requests,
  disconnect-acks, disconnect-naks, coa-requests, coa-acks, coa-naks,
  duplicates, invalid-authenticator, stale-timestamps; and
  `error-causes/error-cause[code]` with `count`, the NAKs by
  Error-Cause). The DAS counters are a closed set, so they are leaves,
  not a drops list (ADR 0044 point 7: the closed set by leaf name, the
  open-ended reasons as drops). Every change is hitless: a new
  address or port rebinds within a second, a client's secret or scope
  is read by the next request.
- **The server**, `internal/cp/aaa/radius/das.go`, built over the
  provider (its per-generation view gains the DAS and the clients)
  and the core's `Disconnect`. `Run(ctx)` binds, rebinds or closes on
  a one second tick against the running tree and sweeps the
  duplicate cache; one reader goroutine validates every datagram and
  answers from the cache, one worker runs the core calls in arrival
  order behind a bounded queue (256), and a full queue is a NAK 506
  sent by the reader, never a silent drop. Only the process that is
  the shard leader runs it (ADR 0011: the CP process is the leader
  today). The reader's order, each step a silent discard with its
  counter when it fails (DA-12; the packet logged at debug in hex):
  1. the client by the exact source address, else `unknown-source`
     (DA-6, DA-7);
  2. Length 20 to 4096 and no more than the datagram, octets beyond
     it ignored, else `malformed` (DA-3); one packet per datagram
     (DA-1);
  3. Code 40 or 43, else `invalid-code` (DA-2);
  4. the Request Authenticator over Length octets (rfc5176 2.3,
     rfc2866 3), else the client's `invalid-authenticator` (DA-4);
     then the attributes parse, else `malformed`;
  5. Message-Authenticator: verified when present with the Request
     Authenticator and the attribute zeroed (rfc5176 3.4), required
     when the client says so, else `invalid-authenticator`; two of
     them are `malformed` (DA-11);
  6. the duplicate cache, keyed by source address, source port and
     Identifier: the same Request Authenticator within the window is
     answered with the cached bytes when a reply exists, discarded
     while in progress, both counted `duplicates`; a different one
     replaces the entry (DA-8, rfc5080 2.2.2). Nothing that failed 1
     to 5 reaches the cache;
  7. Event-Timestamp (rfc2869 5.3, four octets) outside the window
     either way, or absent under `require-event-timestamp`, else
     `stale-timestamps` (DA-10). The window is the cache's lifetime
     (DA-9);
  8. the entry is written in progress and the request handed on.
- **The reply** (DA-5, DA-11, DA-13, DA-14): Message-Authenticator is
  the first attribute, then every Proxy-State in order, then State
  when the request had one (a CoA-Request only), then Error-Cause or,
  for a Disconnect-ACK, Acct-Terminate-Cause 6. Message-Authenticator
  is HMAC-MD5 over the reply with the request's authenticator in the
  header, then the Response Authenticator is MD5 over the finished
  reply (rfc5176 2.3), so radclient verifies both. The reply leaves
  from the listening socket to the request's source address and port
  and is stored on the cache entry.
- **The Disconnect attribute table** (DA-15, DA-20 to DA-22, DA-29;
  the note's identification set): accepted are the session
  identification attributes (Acct-Session-Id, User-Name,
  Framed-IP-Address, Framed-IPv6-Prefix, Framed-IPv6-Address,
  Calling-Station-Id, NAS-Port-Id, the DSL Forum VSA with
  Agent-Circuit-Id and Agent-Remote-Id), the NAS identification
  attributes (NAS-Identifier, NAS-IP-Address), Proxy-State,
  Message-Authenticator, Event-Timestamp and Class. Anything else is a
  Disconnect-NAK 401: State, Service-Type, NAS-Port-Type,
  Framed-Interface-Id, Error-Cause, Reply-Message, EAP-Message, the
  identification attributes we never send (NAS-Port,
  Called-Station-Id, Acct-Multi-Session-Id, Chargeable-User-Identity,
  NAS-IPv6-Address), any other vendor or DSL Forum sub-type, and
  Veesix-Service-Profile (an authorization VSA, DA-21). A session
  identification attribute twice, an empty text, a Framed-IP-Address
  that is not four octets, a prefix that does not parse or a
  Calling-Station-Id that is not a MAC (colon, hyphen, dot or twelve
  hex digit spelling) is 404. No session identification attribute is
  402. NAS-Identifier other than the client's group's, or
  NAS-IP-Address other than a `source-address` of that group's
  servers, is 403 (DA-17). Framed-IPv6-Prefix matches the delegated
  prefix, the SLAAC prefix, or the IA_NA address as the /128 our
  accounting also sends it as.
- **CoA**: an authenticated CoA-Request passes steps 1 to 8 like a
  Disconnect and takes the CoA path ("CoA" below, #262), which
  replaced the 406 Unsupported Extension #261 answered with.
- **The core** (`internal/cp/pipeline/dynauth.go`): `Match` holds the
  identification values, each empty when absent, and `Policies`, the
  AAA policies whose authentication or accounting group is the
  client's group (the scope, DA-31). `Disconnect(m Match, class
  [][]byte) (Disconnected, error)`: under the mutex it collects the
  live sessions whose context matches every value present (AND,
  DA-16; User-Name against the accounting username, else the
  username; the MAC compared as six octets) and whose policy is in
  scope, and counts the STOP_PENDING contexts that match the same
  way. Neither: `ErrNoSession`, NAK 503, which never tells an out of
  scope client a session exists. It then takes every matched key's
  lock in sorted key order; a lock refused releases the ones held and
  returns an error with nothing ended (DA-18, NAK 506). Under the
  locks each session is matched again (one that ended meanwhile is no
  longer connected and counts as done), a Class in the request
  replaces the context's (DA-24, rfc5176 3.6 Note 4), and the one
  routine runs with Admin Reset. A routine that fails stops the walk
  and returns the error, NAK 506, with the ones already ended staying
  ended (the note's "best a crash can give"). The ACK leaves once
  every deletion is journaled, before any EntityStatus (ADR 0045 point
  6's rule applied to the deletion); the Stop follows the active
  member's final report as for every ending (ADR 0033 point 5, DA-35).
  A matched STOP_PENDING context is ACKed untouched (ADR 0045 point
  7). `Disconnected{Ended, Ending}` is what the log line and the ACK
  report. No frontend is touched: the routine calls the owner's
  Ending as it does for the operator's clear (rule 9).
- **Wiring**: `cmd/osvbng-cp` builds the DAS over the provider and the
  pipeline, adds its state provider and starts its Run. The Helm
  chart's UDP port waits for the chart (step 7's custom resource
  work); the compose rig and the lab bind the CP's address directly.

### Resilience contract (rule 10)

The DAS holds no session state: a Disconnect is the routine, which
withdraws the entity from every member placement names and takes the
Stop from the active member's final report, the backup's withdrawal
alike; with the group active on the other member the request, the
match and the reply are identical. The duplicate cache is in memory
on the leader; a CP failover inside the window forgets it and a
retransmitted Disconnect is ACKed again (the session is already
gone, or STOP_PENDING and ACKed), ADR 0045 consequences.

### No-lock-in answers (rule 9)

The DAS names no access protocol and the core's Disconnect reads only
the session context every frontend fills; PPPoE and IPoE sessions take
the same path and L2TP adds nothing. No transport or dataplane
vocabulary appears. Which DAC may end which sessions is the
operator's client scope; nothing is hardcoded but rfc5176's codes.

### The lab

tests/18-radius-coa, v0 suite 23's Disconnect half on the 13
topology (two UPs in one group, FreeRADIUS on the management network,
the 03 core) with ten IPoE subscribers authenticated by RADIUS on one
N:1 circuit, radclient in the FreeRADIUS container as the DAC and a
second client address on the same container scoped to an unused
group:

- "Disconnect By Acct-Session-Id Ends The Session On Both Members"
- "Nine Sessions Remain On Both Members"
- "The Stop Carries Admin Reset And The Request's Class"
- "Disconnect By User-Name And Framed-IP-Address"
- "An Unknown Session Is NAKed 503"
- "A Wrong NAS-Identifier Is NAKed 403"
- "A Client Scoped To Another Group Sees 503"
- "An Unsupported Attribute Is NAKed 401"
- "A Retransmission Is Answered From The Cache"
- "Disconnect With The Group Active On up2"
- "The Counters Are In The Tree"

### Ledger mapping (DA-1 to DA-18, DA-20 to DA-24, DA-28, DA-29, DA-31, DA-35)

| Id | Where | Evidence |
| --- | --- | --- |
| DA-1 | das.go the socket on `listen-address`:`port`, or on 0.0.0.0:`port` with the reply from the address the request was sent to when no address is set (ADR 0056), the reply to the source address and port, one packet per datagram | `TestDasAnswersOnItsPortWithThePortsReversed`; `TestDasRepliesFromTheAddressTheRequestWasSentTo`; tests/18 "Disconnect By Acct-Session-Id Ends The Session On Both Members"; tests/29 "A CoA To The Leader Changes The IPoE Session On Both Members" |
| DA-2 | das.go step 3 | `TestDasDiscardsAnInvalidCode` |
| DA-3 | das.go step 2 | `TestDasLengthRules` |
| DA-4 | das.go step 4 | `TestDasVerifiesTheRequestAuthenticator`; tests/18 "A Retransmission Is Answered From The Cache" (the altered authenticator discarded) |
| DA-5 | das.go the reply | `TestDasReplyIsSignedFirstAndAuthentic`; every radclient case in tests/18 (radclient verifies the reply) |
| DA-6, DA-7 | das.go step 1, the client table by exact address | `TestDasChoosesTheSecretBySourceAndDiscardsUnknownSources` |
| DA-8, DA-9 | das.go step 6, the sweep | `TestDasDuplicateCache`; tests/18 "A Retransmission Is Answered From The Cache" |
| DA-10 | das.go step 7 | `TestDasEventTimestampWindow` |
| DA-11 | das.go step 5 and the reply | `TestDasVerifiesTheRequestMessageAuthenticator`, `TestDasReplyIsSignedFirstAndAuthentic` |
| DA-12 | das.go the counters and the debug line | `TestDasCountsEveryDiscard`; tests/18 "The Counters Are In The Tree" |
| DA-13, DA-14 | das.go the reply | `TestDasEchoesProxyStateAndState` |
| DA-15, DA-20, DA-21, DA-22, DA-29 | das.go the Disconnect attribute table | `TestDisconnectAttributeTable`; tests/18 "An Unsupported Attribute Is NAKed 401", "Disconnect By User-Name And Framed-IP-Address" |
| DA-16 | pipeline/dynauth.go the AND match over every session | `TestDisconnectEndsEveryMatchingSession`, `TestDisconnectMatchIsAndAcrossAttributes`; tests/18 "Disconnect By User-Name And Framed-IP-Address", "An Unknown Session Is NAKed 503" |
| DA-17 | das.go the NAS identification check | `TestDasNasIdentification`; tests/18 "A Wrong NAS-Identifier Is NAKed 403" |
| DA-18 | pipeline/dynauth.go the locks before any ending | `TestDisconnectIsAtomicOnALockFailure` |
| DA-23 | das.go the ACK with Acct-Terminate-Cause 6; the routine | `TestDisconnectEndsEveryMatchingSession`, `TestDisconnectOfAnEndingSessionIsAcked`; tests/18 "Disconnect By Acct-Session-Id Ends The Session On Both Members", "Nine Sessions Remain On Both Members" |
| DA-24 | pipeline/dynauth.go the Class before the routine | `TestDisconnectCarriesTheClassIntoTheStop`; tests/18 "The Stop Carries Admin Reset And The Request's Class" |
| DA-28 | das.go the Error-Cause mapping: 4xx and 5xx in NAKs only, never 201, 202, 405 on a Disconnect, 502 or 504 | `TestErrorCauseClasses` |
| DA-31 | das.go the scope from the client's group; pipeline/dynauth.go the policy filter | `TestDasScopesClientsByServerGroup`, `TestDisconnectScope`; tests/18 "A Client Scoped To Another Group Sees 503" |
| DA-35 | the routine (ADR 0033 point 5) from the Disconnect | `TestDisconnectDeletesThenStops`; tests/18 "The Stop Carries Admin Reset And The Request's Class", "Disconnect With The Group Active On up2" |

### CoA (issue #262; ADR 0045 points 6, 8 and 9)

Step 9, second of two issues. A CoA-Request changes the
authorization of every live session it matches, atomically, through
the services stage and install; the reply leaves at journal commit.

- **The AAA layer on the context.** `SessionContext.aaa_timers`
  (journal.proto, `AaaTimers`) keeps what the provider set apart from
  the resolved values, so a later change can tell which layer set a
  timer (ADR 0045 point 9): `session_timeout_at` (the Accept's
  Session-Timeout counted from establishment, a CoA's from its
  receipt) with `session_timeout_lifted` (a CoA's 0),
  `idle_timeout_seconds` with `idle_timeout_lifted` (a CoA's 0), and
  `interim_interval_seconds` (the Accept's or the CoA's
  Acct-Interim-Interval, floored at 60 by the provider). Written at
  Commit from the AuthResult, rewritten by a CoA, restored with the
  record. The resolved values stay where they are
  (`session_timeout_at`, `idle_timeout_seconds`,
  `acct_interim_interval_seconds`) and are what every reader uses. A
  record written before #262 has no layer: its timers read as the
  profile's, which only matters to a CoA that changes the profile.
- **The resolution** (`pipeline.go` `resolveTimers`, one function for
  Commit and Change; design/subscriber-management.md precedence, the
  AAA value over the service profile's): the deadline is none when
  lifted, else the AAA deadline, else established plus the profile's
  `session-timeout`, else none; the idle timeout is 0 when lifted,
  else the AAA value, else the profile's. The interim interval of an
  accounted session is the provider's Plan over the new context and
  the AAA interval (the profile's `acct-interim-interval` overrides,
  rfc2869 2.1 MUST, DA-37); an unaccounted session has none. A
  profile change therefore brings the new profile's timers only where
  the AAA layer set none.
- **The core's `Change(m Match, c Change) (Changed, error)`**
  (`pipeline/dynauth.go`). `Change` holds optional fields, absent
  meaning unchanged (rfc5176 3.6 Note 3): `ServiceProfile` (empty
  unchanged), `SessionTimeout`, `IdleTimeout` and
  `AcctInterimInterval` as pointers (0 lifts the first two), `Class`
  (nil unchanged, else every Class replaced, DA-38). In order:
  1. the checks before anything is written: a named service profile
     the running configuration lacks is `ErrUnknownProfile` (407);
     no live session in scope matches is `ErrNoSession` (503; a
     STOP_PENDING context never matches a CoA, the note's Decisions 8
     of round 2);
  2. every matched key's lock in sorted key order; a lock refused
     releases the ones held and returns an error with nothing
     changed (506, rfc5176 2.3 atomicity, the Disconnect's rule);
  3. under the locks each session is matched again (one that ended
     meanwhile is skipped), its next context computed (the change
     applied, the timers resolved) and compared with the current one:
     equal is unchanged; a session whose allocator holds no bound arm
     is skipped, the lease timer ends it;
  4. every changed context appended to the journal, the memory
     (context, deadline, interim clock) following each append; then
     the entities the services stage builds over the new contexts
     asserted in ONE `Apply` batch, one generation, to every member
     placement names (DA-36, ADR 0021). Nothing changed: no append
     and no Apply, and the CoA is ACKed (TR-459 4.5.33 step 2, DA-33);
  5. `state.changed` for each changed entry; the reply leaves.
  An append refused midway applies the entities of the contexts
  already written, so memory, journal and entities agree, and
  returns the error (506); the DAC's retransmission converges the
  rest, every change being a replace (ADR 0045 consequences).
  `Changed{Changed, Unchanged}` is what the log line reports.
- **The services re-run through install.** `install` is split into
  `entity` (the frontend's entity over the common fields, the
  ServiceBundle from the context's service profile, its push period
  from the resolved interim and idle values) and the Apply; Change
  builds with `entity` and applies the batch itself. A profile change
  therefore changes the MSS clamp and the push period today, and QoS,
  ACL and NAT when the services stage resolves them, with no CoA code
  per service. No ServiceBundle field the services stage resolves
  today depends on a capability (the stats push and the MSS clamp are
  baseline contract), so the capability check of ADR 0045 point 6 has
  nothing to refuse yet; it lands in the services stage with the
  first gated service (QoS on `qos_scheduler`), shared by admission
  and Change, and refuses as 506.
- **The clocks.** A new deadline replaces the session's `timeoutAt`,
  which the one-second Tick reads, so the session ends with Session
  Timeout at the new instant. A changed interim interval re-arms the
  next interim at the CoA's instant plus the interval (no jitter: a
  CoA is not a storm of Starts); 0 disarms it. The idle watermark
  carries on. The interim and the Stop read the context, so the next
  record carries the new Class.
- **Order** (DA-34, TR-459 4.5.33): the DAS has one worker taking
  requests in arrival order and the core holds each key's lock across
  the whole change, so two CoAs for a session apply in the order
  received; the second is computed over the first's context.
- **The CoA attribute table** (`das.go` `request`, one reader for both
  codes; the note's CoA-mutable set):
  - identification, NAS identification, Proxy-State,
    Message-Authenticator and Event-Timestamp exactly as for a
    Disconnect, the same 402, 403 and 404 rules;
  - Veesix-Service-Profile (26/66471/1), else Filter-Id: the service
    profile; Filter-Id shadowed by the VSA is ignored and counted as
    in the Accept; either one repeated is 407 (rfc5080 2.4, one value
    only); an empty or non UTF-8 value is 404;
  - Session-Timeout (rfc2865 5.27): N more seconds from receipt, 0
    lifts the limit (our documented meaning; rfc2865 defines it for
    the Accept only);
  - Idle-Timeout (5.28): replaces, 0 lifts;
  - Acct-Interim-Interval (rfc2869 5.16): below 60 is raised to 60
    and counted, as in the Accept;
  - Class (rfc2865 5.25): every instance, replacing every Class;
  - State (24): echoed in the reply, never interpreted (DA-14);
  - an integer attribute that is not four octets, or any mutable
    attribute but Class repeated, is 407 (a value we cannot apply);
  - any Service-Type is 405 (DA-26), checked ahead of 401, so
    Authorize Only is never ACKed (rfc5176 3.2);
  - everything else is 401: Framed-Route (ADR 0038 point 4), the
    pools, Framed-MTU, Termination-Action, NAS-Filter-Rule,
    Reply-Message, EAP-Message, Error-Cause, another vendor, another
    veesix ::networks or DSL Forum sub-type;
  - identification only, no mutable attribute (Class counts), is 402.
  The core's errors map: `ErrUnknownProfile` 407, `ErrNoSession`
  503, anything else 506. The ACK carries no Error-Cause.
- **The YANG.** osvbng-radius 0.4.1: the `dynamic-authorization`
  description states the CoA meaning of Session-Timeout (from receipt,
  0 lifts) and of Idle-Timeout 0. No new leaves: `coa-requests`,
  `coa-acks`, `coa-naks` and the error causes are #261's.

#### Resilience contract (rule 10)

The re-asserted entity reaches every member placement names, the
backup as well as the active (TR-459 4.4.10.1); it carries nothing
member-specific, so a switchover changes who forwards and never what
the CoA changed. The AAA layer and the resolved timers are on the
journaled context, so a CP restart or failover keeps the CoA's effect
and the deadline is absolute. A member that is away receives the
generation at resync. With the group active on the other member the
request, the match, the batch and the reply are identical; there is
no CoA-specific HA path.

#### No-lock-in answers (rule 9)

Change reads and writes only the subscriber-generic context and asks
the owning frontend for the entity as install does: PPPoE and IPoE
take one path, L2TP adds nothing. No transport or dataplane
vocabulary. What a CoA may change is the note's set; which profile a
session gets is RADIUS's choice among the operator's profiles.

#### The lab

tests/18-radius-coa gains the CoA half and loses "A CoA-Request Is
NAKed 406 Until CoA Lands". Three of the ten subscribers get
`User-Name := "household"` in the Accept (the accounting name, the
one a User-Name match reads), so a CoA by User-Name matches three
sessions. A second service profile `gold` carries a TCP MSS clamp of
1300 and 1280.

- "A CoA Session-Timeout Ends The Session At The New Deadline": 20
  seconds from the ACK, gone from both members within the tick, the
  Stop with Session-Timeout.
- "A Service Profile Change Reaches Both Members And The Tree": the
  session's clamp is 1300 1280 on up1 and up2, `service-profile` gold
  in the tree.
- "The Next Interim Carries The CoA's Class"
- "A CoA By User-Name Changes Every Household Session": the three on
  gold on both members in one ACK.
- "Framed-Route In A CoA Is NAKed 401", "A Service-Type In A CoA Is
  NAKed 405", "An Unknown Service Profile Is NAKed 407", "A CoA For
  An Unknown Session Is NAKed 503": each leaves the session as it was.
- "A CoA With The Group Active On up2": a profile change by
  Acct-Session-Id lands on both members, and the earlier change holds
  on the new active.
- "A CoA With The Group Back On up1": the same, the other way.

#### Ledger mapping (DA-25, DA-26, DA-33, DA-34, DA-36 to DA-38)

| Id | Where | Evidence |
| --- | --- | --- |
| DA-25 | pipeline/dynauth.go Change, absent unchanged and present replacing; das.go the CoA table | `TestChangeReplacesWhatIsPresent`, `TestCoAAttributeTable`; tests/18 "A Service Profile Change Reaches Both Members And The Tree", "Framed-Route In A CoA Is NAKed 401" |
| DA-26 | das.go any Service-Type in a CoA is 405 | `TestCoAAttributeTable`; tests/18 "A Service-Type In A CoA Is NAKed 405" |
| DA-33 | pipeline/dynauth.go the equal context with no append and no Apply, the reply after the batch | `TestChangeEqualIsAckedWithoutAnApply`, `TestChangeIsOneBatchAcrossSessions`; tests/18 "A CoA By User-Name Changes Every Household Session" |
| DA-34 | das.go the one worker; pipeline/dynauth.go the key lock across the change | `TestChangeSuccessiveAppliesInOrder` |
| DA-36 | pipeline/dynauth.go the batch through the store to every member | `TestChangeIsOneBatchAcrossSessions`; tests/18 "A Service Profile Change Reaches Both Members And The Tree", "A CoA With The Group Active On up2", "A CoA With The Group Back On up1" |
| DA-37 | das.go the floor; pipeline the Plan over the AAA interval | `TestCoAAttributeTable`, `TestChangeInterimUnderTheProfile` |
| DA-38 | pipeline/dynauth.go the Class replaced | `TestChangeClassReachesTheNextInterim`; tests/18 "The Next Interim Carries The CoA's Class" |

Beside the rows: `TestChangeIsAtomic` (an unknown profile or a lock
refused changes no session), `TestChangeSessionTimeoutFromReceipt`,
`TestCommitKeepsTheAaaLayer` and `TestRestoreKeepsTheAaaLayer`.

## Framed routes (issue #369; ADR 0038 point 4 and its amendment)

The problem: an Accept's Framed-Route was parsed (RAD-28), carried on
the context and the entity, and installed by nothing; a subscriber
with a block behind it got no forwarding for it, and v0 did the same
(research/framed-route.md, FR-1 to FR-12).

### The pieces

- `internal/cp/aaa/radius/accept.go`: `framedRoute` (rfc2865 5.22,
  as before) and `framedRoute6` (rfc3162 2.5: the same text shape,
  the unspecified gateway in any form or the user's address rendering
  the session as the next hop, a prefix without a length unparsable
  since the section names no default); both families on the one
  `FramedRoutes` list in the order received, an unparsable text
  counted and skipped.
- `internal/cp/pipeline/framed.go`: the cover rule at Admit (FR-8).
  The view decodes the pools of the three kinds (prefix, instance,
  resilience-group) and the profile's pool names beside the access
  tree; `coverFramedRoutes` requires every route inside an advertised
  prefix of the circuit's group in the session's instance, resolved as
  the Address stage resolves it (the Accept's pool for the family, else
  the profile's; none is the default instance), and refuses the
  admission by name otherwise (a circuit in no group too). The
  one-owner rule (FR-12): a route a live session of another key holds
  refuses the admission. Both count `framed-routes-refused` under
  subscriber-management/statistics and log "framed route refused" with
  the key, the circuit and the reason; the frontend's own refusal log
  and drop follow ("refused: authenticate"). An Accept without framed
  routes costs nothing here.
- The entity's `framed_routes` is unchanged (contract); the VPP driver
  (`internal/dataplane/vpp/framed.go`) renders the list canonical
  (masked, sorted, space-joined) on `ipoeSess` and `pppoeDetail`, so a
  re-assert programs nothing and a changed list is the one add in
  place; the binapi carries it as `framed_routes` on both session adds
  and reads it back from the dumps for adoption; a plugin whose
  capability lacks `framed_routes` refuses an entity carrying them by
  name (the MSS clamp pattern).
- The plugins (vbng-vpp #28; bng_ipoe api 1.4, bng_pppoe 1.5): each
  framed prefix is a FIB entry in the session's table of its family to
  the session's DPO, the delegated prefix's shape, so the subscriber is
  its next hop and `show ip fib` prints the session; upstream, bng_ipoe
  looks a source up in the circuit's IPv4 FIB on the bihash miss and
  admits it when it resolves to a session on the circuit with the
  frame's MAC (its IPv6 filter's shape), bng_pppoe looks a source up in
  the session's table when it is none of the session's own addresses,
  both families; the lookup runs on the miss alone, so a subscriber
  sourcing its assigned address pays nothing. The framed sources are
  counted apart (`framed`, `ip6 framed`). The list is the whole set and
  a re-add applies the delta; a prefix equal to one of the session's
  own routes changes nothing (rfc3162 2.3); a prefix another session of
  the table holds refuses the add with ENTRY_ALREADY_EXISTS (an owner
  hash by table and prefix on the main thread); at most 16 per session.
- The advertised aggregate is a pool bound to the group that nothing
  selects (`routed` in the lab configurations); no YANG change.

### The lab

tests/13-radius-switchover: user1's Accept carries
`Framed-Route := "10.1.3.0/26 0.0.0.0 1"` inside the routed pool's
/24; two session streams, one upstream sourced from 10.1.3.1
(`access-ipv4-source-address`), one downstream to it
(`destination-ipv4-address`). "The Accept's Framed-Route Is In The FIB
Of Both Members Next Hop The Session", "The Core Routes The Framed
Prefix Under The Advertised Aggregate" (the /24 from both members,
the /26 absent at the core), "Traffic Through The Framed Route Flows
Both Ways" (both stream flows verified, bng-pppoe-input's framed
counter), "The Framed Route Forwards On The New Active" and "... On
up1 Again" (the core's path moved with the aggregate, the route on
both members throughout, the framed counter moving on the new active,
every stream flow moving), "The Framed Route Leaves With The Session"
(absent from both FIBs after the Stop), and last "A Framed-Route No
Advertised Prefix Covers Is Refused By Name" (user2 with
192.0.2.0/24: the log line, the counter, no session on either member).
tests/18-radius-coa: DEV-1's Accept carries the same route;
"DEV-1's Framed-Route Is On bng_ipoe Of Both Members", "The Upstream
From The Framed Prefix Is Admitted For DEV-1 Alone" (ten sessions on
one circuit send the stream from 10.1.3.1; one flow verified, the nine
others dropped by the MAC check behind the lookup, `framed` and
`wrong_mac` both counted), "DEV-1's Framed Route Leaves With Its
Session" after its Disconnect.

### Resilience contract (rule 10)

The route rides the session entity to every member and each installs
it to its copy of the session; on a group state change nothing in the
session changes, the core's path to the covering SrgPrefix moves with
the tag and the new active's filter admits the block's sources as the
old one did; the context record carries `framed_routes` across a CP
failover.

### Ledger mapping (FR-1 to FR-12)

| Id | Where | Test |
| --- | --- | --- |
| FR-1, FR-2, FR-3, FR-4 | `accept.go` `framedRoute`, `classfulBits` (as before) | `TestFramedRouteParsing`, `TestAccessRequestPerArm`, `TestAccountingRequestAttributes` |
| FR-5 | `accept.go` `framedRoute6`, `rfc3162.FramedIPv6Route_Type` known | `TestFramedIPv6RouteParsing` |
| FR-6 | bng_ipoe.c and bng_pppoe.c `own_route`: a framed prefix equal to one of the session's own routes installs nothing | vbng-vpp #28 (the plugin's add); the driver passes the list whole, `TestIpoeSessionCarriesFramedRoutes` |
| FR-7 | `framed.go` (driver) `framedRoutesText`, `framedRoutesArg`, `framedRoutesOf`; the plugins' `framed_set`, `framed_store`, `framed_routes` | `TestIpoeSessionCarriesFramedRoutes`, `TestPppoeSessionCarriesFramedRoutes`, `TestFramedRoutesAreAdoptedFromTheDump`; tests/13 "The Accept's Framed-Route Is In The FIB Of Both Members Next Hop The Session", "The Framed Route Leaves With The Session"; tests/18 "DEV-1's Framed-Route Is On bng_ipoe Of Both Members", "DEV-1's Framed Route Leaves With Its Session" |
| FR-8 | `framed.go` (pipeline) `coverFramedRoutes`, `sessionInstance`, `refuseFramedRoutes` at `Admit`; the `framed-routes-refused` leaf | `TestFramedRouteCoveredByTheGroupsPrefix`, `TestFramedRouteUncoveredRefuses`; tests/13 "The Core Routes The Framed Prefix Under The Advertised Aggregate", "A Framed-Route No Advertised Prefix Covers Is Refused By Name" |
| FR-9 | bng_ipoe_input.c (the lookup on the bihash miss), bng_pppoe_input.c `framed_source4`, `framed_source6` | tests/13 "Traffic Through The Framed Route Flows Both Ways"; tests/18 "The Upstream From The Framed Prefix Is Admitted For DEV-1 Alone" |
| FR-10 | the entity on every member (unchanged); nothing re-programmed at a switchover | tests/13 "The Framed Route Forwards On The New Active", "The Framed Route Forwards On up1 Again" |
| FR-11 | `das.go` (unchanged) | tests/18 "Framed-Route In A CoA Is NAKed 401" |
| FR-12 | `framed.go` (pipeline) `framedRouteHeld`; the plugins' `framed_held_elsewhere` | `TestFramedRouteHeldByAnotherSessionRefuses`; vbng-vpp #28 |
| capability | `capabilities.go` `FramedRoutes` on both answers; `framedRoutesText` refuses without it | `TestFramedRoutesNeedTheCapability` |

## Sockets bound to a device (issue #374; research/radius-vrf.md)

The problem: a RADIUS server reachable only through a management VRF
(v0 suite 29) could not be reached, the socket binding to
`source-address` alone and the kernel routing by the default table,
which holds no path to a server behind an enslaved link. What "bound
to a network instance" means for the osvbng CP is settled in the note
(Decisions 1 to 7, grilled 2026-11-11): the CP's network instances are
the UPs' tables, which no CP socket can bind; the only kernel the CP
binds in is its own namespace, a pod's or the bare-metal host's, and
the device there is the platform's to make (the vrf CNI plugin chained
in a Multus attachment, iproute2 or FRR on bare metal), never the
CP's: it stays under the Restricted profile with every capability
dropped, which Linux 5.7 allows for SO_BINDTODEVICE on a socket not
yet bound. A UP never relays RADIUS and no leaf names a UP's instance
for a server; a future need is its own ADR.

### The pieces

- `osvbng-radius.yang` (revision 2026-11-11, 0.5.0): the `device-name`
  typedef (1 to 15 characters, no slash or whitespace: IFNAMSIZ with
  its terminator, RVRF-3); `bind-interface` on the server (any device,
  no kind check; the description states what a VRF device and a plain
  one do, the platform convention for a second replica, and that a
  UP's instance is not a placement) and on
  `dynamic-authorization/config` (RVRF-4: an unbound listener is deaf
  to a datagram that arrived in a VRF, udp_l3mdev_accept being off by
  default). The shape is the schema's at commit; existence is the
  open's (Decisions 3).
- `bind_linux.go` `bindToDevice`: the ListenConfig control setting
  SO_BINDTODEVICE between socket(2) and bind(2), so `source-address`
  is checked against the VRF's table (RVRF-8); ENODEV named in the
  error. `bind_other.go` refuses the leaf by name off Linux so a
  laptop still builds.
- `transport.go` `open`: ListenPacket with the control; the device
  on the server; a failure is the existing socket-error path (RVRF-9:
  counted `socket-errors`, logged "radius socket for the server could
  not be opened" with the device in the error, the next server tried,
  never retried unbound). `provider.go`: a changed or removed
  bind-interface is a new socket at the next send, the old finishing
  in flight (RVRF-10), the same rule as a changed source address.
- `das.go` `sync`: the listener's ListenConfig with the control; the
  device is part of the bound endpoint's key, so its change rebinds
  and its absence is the bind failure retried every second, logged
  by name once per endpoint.
- The chart is unchanged: Restricted, capabilities dropped (RVRF-6,
  RVRF-7). The pod gets its VRF device from a NetworkAttachmentDefinition
  chaining an interface plugin and `vrf` (`vrfname` is what
  `bind-interface` names); bare metal from `ip link add NAME type vrf
  table ID` and the link enslaved.

### The lab

tests/24-radius-vrf, v0 suite 29 on the 11 topology with FreeRADIUS
moved onto a dedicated link to the CP; the setup makes `mgmt` (table
100) in the CP container's namespace with nsenter and iproute2 (the
lab's stand-in for the vrf CNI plugin) and enslaves the link addressed
10.99.0.2/24, the server at 10.99.0.10 with the VRF's /24 as its only
client; `Netns Exec` in common.robot runs iproute2 and ss inside a
container's namespace from the host, the CP image being distroless:

- "The Management VRF Holds The Server's Link" (RVRF-7)
- "The Default Table Has No Route To The Server" (RVRF-5)
- "The Dynamic Authorization Listener Is Bound To The VRF" (RVRF-4:
  `10.99.0.2%mgmt:3799` in ss)
- "DEV-1 Is Admitted Through The VRF" (RVRF-1, RVRF-2)
- "The Server's Socket Is Bound To The VRF" (`10.99.0.2%mgmt:` in ss)
- "FreeRADIUS Saw The Request From The VRF's Address" (RVRF-8: from
  10.99.0.2, NAS-IP-Address 10.99.0.2)
- "The Server's Counters Count The Admission"
- "The Accounting Start Reaches The Server Through The VRF"
- "A Disconnect Through The VRF Ends The Session" (RVRF-4)
- "Without The Binding The Server Is Unreachable And The Admission
  Refused" (RVRF-9, RVRF-10: the leaf deleted by a gNMI Set, the new
  socket cannot bind the VRF's address outside the VRF, "cannot
  assign requested address" counted, the admission refused, no
  request at the server)
- "The Binding Restored Admits The Subscriber Again" (RVRF-10)

### Resilience contract (rule 10) and no-lock-in answers (rule 9)

Nothing is projected to a UP; a switchover sends no RADIUS packet; a
CP failover to a replica on another host needs the device name present
there, the convention the leaf states, as `source-address` needs its
address. The binding is below every protocol arm and touches no
transport, no UP and no policy: whether to bind and to what are leaves.

### Ledger mapping (RVRF-1 to RVRF-11)

| Id | Where | Test |
| --- | --- | --- |
| RVRF-1 | `bind_linux.go` `bindToDevice`; `transport.go` `open` | `TestSocketBindsToTheInterface`; tests/24 "DEV-1 Is Admitted Through The VRF", "The Server's Socket Is Bound To The VRF" |
| RVRF-2 | the bound socket's reads (unchanged) | tests/24 "DEV-1 Is Admitted Through The VRF" (the Accept arrives through the VRF alone) |
| RVRF-3 | `osvbng-radius.yang` `device-name` | `TestBindInterfaceShapeIsVerified` |
| RVRF-4 | `das.go` `sync`; `bind-interface` on `dynamic-authorization/config` | `TestDasBindsToTheInterface`; tests/24 "The Dynamic Authorization Listener Is Bound To The VRF", "A Disconnect Through The VRF Ends The Session" |
| RVRF-5 | the platform's enslavement (the lab's setup) | tests/24 "The Default Table Has No Route To The Server" |
| RVRF-6 | `bindToDevice` under the Restricted profile; the unit tests run unprivileged | `TestSocketBindsToTheInterface`; deploy/helm/osvbng-cp unchanged |
| RVRF-7 | the chart unchanged; the lab's setup as the platform | tests/24 "The Management VRF Holds The Server's Link" |
| RVRF-8 | the control before bind(2); `source-address` scoped to the device | `TestSocketBindsToTheInterface`; tests/24 "FreeRADIUS Saw The Request From The VRF's Address" |
| RVRF-9 | `transport.go` `open` and `exchange` (the socket-error path) | `TestBindInterfaceAbsentIsRefusedByName`; tests/24 "Without The Binding The Server Is Unreachable And The Admission Refused" |
| RVRF-10 | `provider.go` `current` (a changed device resets the socket); `das.go` `sync` | `TestBindInterfaceChangeIsANewSocket`; tests/24 "Without The Binding The Server Is Unreachable And The Admission Refused", "The Binding Restored Admits The Subscriber Again" |
| RVRF-11 | the schema (no network-instance leaf on a server); the module and leaf descriptions | `TestBindInterfaceShapeIsVerified` (the leaf is a device name, nothing else) |

## Open until the implementation issues

- The reconcilers: none at this step. The pppoe frontend reads its
  profile per generation as the ipoe frontend does; the RADIUS
  provider reads the groups and the policies' `radius` container.
- The accounting lifecycle is built (above); its lab evidence is
  tests/06-pppoe-radius, tests/11-ipoe-radius and
  tests/13-radius-switchover. Per-session IPoE counters on the VPP UP
  landed with ADR 0036 (vbng #168, issue #167): the bng_ipoe session
  entry with its counters, the driver reading them, suite 11's
  counters both ways, interim, Stop with the final counters and idle
  cases. The VPP UP advertises
  `lcp_echo_offload` from bng_pppoe's capability query; the mock
  advertises none, so the compose rig refuses PPPoE honestly. Every
  suite of research/pppoe.md's exit is on the box (07 to 10); v0 suite
  22's MSS half is the section above (ADR 0043), and
  `osvbng-vpp`'s perf rig is a Clocks/Packet measurement and nothing
  else: every functional proof of a plugin is a Robot case in these
  suites and osvbng-vpp gets no Robot harness of its own (Brandon,
  2026-10-18, after asking why checks kept landing in bash; the encap
  bytes check of vbng-vpp #6 leaves the rig by a follow-up PR, suite
  08's 1500 byte streams both ways being the proof on the box).
- The PPPoE switchover announce (ADR 0035, amending ADR 0032 point 8
  and ADR 0034 point 4; vbng #163): a port leaving backup sends each
  of its PPPoE sessions' Echo-Request at once as the session's
  announce, paced on the echo wheel under a per-tick budget of
  max(ceil(N / interval), one vlib frame) with tick 0 sent in the
  activation walk, sessions with `echo-interval 0` announced once with
  no timer after; the driver's gate is unchanged. Proven by
  tests/10-pppoe-switchover "Switchover To up2 Announces The Session
  At Once" and "Switchover Back To up1 Announces The Session At Once"
  (the new active decapsulates the upstream within a second of its
  gate opening, bngblaster's upstream loss across the move within a
  second's worth of its 10 pps). bng_srg's announce followed the same
  rule under ADR 0037 (vbng #164): an rfc5227 ARP Announcement of
  each gateway per encapsulation, paced in the plugin at one frame per
  second per group, proven by tests/03-srg-switchover's announce
  cases (design/access-handover-and-srg.md).
- The bng_pppoe plugin performs no downstream fragmentation (a counted
  drop without DF for IPv4, Packet Too Big for IPv6) and takes one
  session per (client MAC, session id) on the instance; a session
  programmed before its port joined a group keeps the port MAC until
  re-applied; a session on an inner-any circuit is refused until the
  arrival context rides the session (ADR 0034 consequences). IPv6 is
  "IPv6 over PPP" above.
- The `accounting` and `pppoe` state blocks fill at step 7 from the
  session-context record with the rest of the subscribers tree.
- The tunnel attributes (LAC decision). The `bind-interface` leaf
  landed as "Sockets bound to a device" above (#374). Disconnect and
  CoA are "Dynamic authorization and Disconnect" above. The IPv6
  attributes landed with "IPv6 over PPP" above.
- Framed-Route and Framed-IPv6-Route are installed ("Framed routes"
  below, #369); the lab proof of the IPv6 attribute waits for a
  dual-stack RADIUS suite with a group.
- A STOP_PENDING context and a session pending a Start are the
  provider's queue until the server answers; the operator's accounting
  clear gives either up (design/operational-state.md "The operator's
  actions (#230)").
