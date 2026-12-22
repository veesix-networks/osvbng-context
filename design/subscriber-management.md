# Subscriber management modules (phase 1 step 3)

Living design for the `subscriber-management` root under ADR 0030
(module shape, profiles, extension points), ADR 0031 (what the
subscribers tree reflects), ADR 0021 (resilience on every feature)
and ADR 0019 (YANG and reconcilers). Research:
research/yang-modeling.md (YM-18 to YM-23 map here),
research/dhcpv4-ipoe.md (the profile leaves), research/runtime-state.md
(the records the state tree shows). The modules landed before the
implementation (vbng #113); the step 3 implementation issues add the
reconcilers, the providers and the state fill and extend this document
with their ledger rows (DH4, RS).

## The pieces

| Piece | Module, package | Ledger |
| --- | --- | --- |
| The root, the ACCESS_PROTOCOL identity base, subscriber profiles (the protocol-neutral hub) and their binding on the circuit, service profiles, the `subscribers` state tree | `osvbng-subscriber-management`, `internal/cp/pipeline` | YM-18, YM-20, YM-22 |
| IPv4 pools per network instance with their DNS servers, the pool on the subscriber profile, the lease on a session | `osvbng-ipam`, `internal/cp/ipam` | YM-19, YM-21 |
| AAA policies (provider identity, username format), the policy on the subscriber profile, local users | `osvbng-aaa`, `internal/cp/aaa` | YM-18, YM-19 |
| The IPOE protocol: DHCPv4 delivery profiles, the circuit binding, the session's DHCPv4 evidence | `osvbng-ipoe`, `internal/cp/ipoe` | YM-18 to YM-20 |
| The state-only list pattern and leaves under state, in the loader's conventions | `internal/cp/config/conventions.go` | YM-11 |
| The `timestamp` typedef (absolute instants, ADR 0031) | `osvbng-types` 0.3.0 | - |

## The tree

```
subscriber-management
  subscriber-profiles/subscriber-profile[name]  core (pipeline): the hub
    config: service-profile
            + aaa-policy                      aaa, by augment
            + ipv4-pool                       ipam, by augment
  service-profiles/service-profile[name]      core (pipeline)
    config: session-timeout, idle-timeout, install-timing
  ipv4-pools/ipv4-pool[name]                  ipam, by augment
    config: network-instance, prefix, range-start, range-end, dns-server
    state: + allocated, free
  aaa                                         aaa, by augment
    policies/policy[name]
      config: authentication-provider, username-format
    users/user[username]
      config: enabled, service-profile, ipv4-address, ipv4-pool
  ipoe                                        ipoe, by augment
    profiles/profile[name]                  DHCPv4 delivery only
      config: address-model, lease-time, renewal-time, rebinding-time,
              lease-grace, offer-timeout, decline-hold, domain-name
  subscribers/subscriber[id]                  config false, the journal's view
    state: access-protocol, status, circuit, resilience-group,
           forwarding-member, mac-address, username, subscriber-profile,
           aaa-policy, service-profile, ipv4-address, established-at,
           counters
      ipv4-lease: address, pool, status, expires-at, renewal-at,
                  rebinding-at                 ipam, by augment
      dhcpv4: profile, client-identifier, hostname, vendor-class,
              agent-circuit-id, agent-remote-id ipoe, by augment
      pppoe, accounting                       step 4, design/pppoe-and-radius.md
  pppoe/profiles/profile[name]                pppoe, by augment (step 4)
  aaa/radius/server-groups/server-group[name] radius, by augment (step 4)

access/circuits/circuit[id]/config
    + subscriber-profile                      core, by augment
    + ipoe-profile                            ipoe, by augment
    + pppoe-profile                           pppoe, by augment (step 4)
```

Two bindings on the circuit, with a hard line between them. The
subscriber profile is everything that applies to a subscriber
whatever protocol it arrives by: who authenticates it, what service it
gets, where its address comes from. The protocol profile is delivery
only: how DHCPv4 (or, at step 4, PPP) hands those things to the
client. The first cut of these modules put the AAA policy, the service
profile, the pool and the DNS servers inside the DHCPv4 profile; a
PPPoE subscriber would have had to repeat all four in its own profile
and a mixed circuit could have named two AAA policies (Brandon,
2026-10-17: the rule 9 question 1 failure by duplication). v0 had the
split right (ipv4-profile protocol-agnostic with `dhcp` nested,
aaa-policy and the service group on the group) and the modules now
follow it. The test of the line, for every leaf added to a protocol
profile from now on: would an IPCP client need the same value? If
yes, it goes on the subscriber profile or the pool.

One root module and three augmenting ones. The core owns the root
because service profiles and the session are subscriber-generic
(cp-admission-pipeline.md); the allocator, the authenticator and the
protocol each own what only they know. The ipam and aaa containers are
augments rather than part of the root so that a standalone deployment
without BNG subscriber state (CGNAT alone, the unbundling CLAUDE.md
opens with) loads the root without them, and so the carve-out of ADR
0030 section 8 cuts along module lines.

## Profiles, references and precedence (YM-18, YM-19)

Every reference is a leafref the datastore validates at commit (RFC
7950 9.9.3, `validateLeafrefs`): a circuit bound to a profile nothing
defines, a profile naming an unknown policy, a user naming an unknown
pool, are configuration errors naming the value, never defaults. The
existing modules kept named verifiers for references the schema cannot
express (a port of any UP, a LOOPBACK of any instance); a profile name
has no such qualifier, so the leafref is the whole rule.

The lookup is one step: the circuit names its subscriber profile and
its protocol profile, and nothing else is consulted. BBF's interface-stack walk and v0's VLAN
range plus group inheritance both existed to share one profile across
many sub-interfaces; here a circuit with `any` on its innermost tag is
that sharing (ADR 0028), so a parent walk would add a second mechanism
for the same need. A circuit that punts DHCPV4 with no `subscriber-profile`
or no `ipoe-profile` is accepted at commit (the lab's suites run that
way until the implementation lands) and refuses every admission at
runtime, counted; a default profile does not exist (rule 8a).

Precedence per profile kind, the one documented rule each:

| Kind | Order |
| --- | --- |
| AAA policy | The subscriber profile's `aaa-policy`. Nothing overrides it: the policy is what decides, so it cannot be its own output. |
| Service profile | The user's (or at step 4 the AAA reply's) `service-profile`, else the subscriber profile's. |
| Address | The user's `ipv4-address` (step 4: Framed-IP-Address), else allocated from the user's `ipv4-pool` (Framed-Pool), else from the subscriber profile's `ipv4-pool`, else refused. v0's allocation order, kept. A static address is the user's or RADIUS's whatever any pool holds (Brandon, 2026-10-18): it is never refused for lying outside a pool's prefix; one held by another client is. |
| Mask, DNS, instance | The pool that applies (the user's, else the profile's) carries the defaults: its prefix mask, its `dns-server` list and its network instance, for DHCPv4 option 1 and 6 and IPCP alike. The user's `ipv4-netmask` and `dns-server` (step 4: Framed-IP-Netmask and the DNS attributes) override them. A static address with no pool and no netmask is refused: nothing says its subnet. |

A session captures its profiles at admission (the `session-context`
record, ADR 0031) and is never re-read against them, v0's service
group rule kept: a changed profile reaches new admissions, and a
renewal reads the lease record plus the profile's current
`lease-time` (rfc2131 4.3.2 extends "per policy"). An operator who
wants a changed profile on a live session clears the session. This is
why every change under `subscriber-profiles`, `ipoe`, `aaa` and
`service-profiles` is hitless, and why a disabled or deleted user does not drop a session.

## Pools (YM-19, YM-21)

A pool is one prefix in one network instance (unset, the
DEFAULT_INSTANCE), with an optional range inside it; the verifier
`ipv4-pool-range` keeps the range inside the prefix and in order and
refuses two pools of one instance that overlap, since an address names
one session in one instance; pools of two instances may overlap, which
is what per-VRF addressing means. A session's instance is its
address's, so the service profile carries no VRF and two sources
cannot disagree. The pool has no gateway and no server identifier: the
circuit's unnumbered interface is both (rfc2131 4.1, DH4-12). The
pool carries the DNS servers, because a subscriber is told them with
its address whether by DHCPv4 option 6 or by IPCP (rfc1877). Changing
a pool's prefix, range or instance, or deleting it, is entity
disruptive for that pool's sessions; a new pool and a description are
hitless. Nothing here names a UP: the pool route a member advertises
is step 8's and follows the group's active member (R-135).

## AAA at step 3

Two providers as identities, LOCAL and ACCEPT_ALL, under the
AUTHENTICATION_PROVIDER base; RADIUS is a step 4 module deriving a
third and adding its server groups (shaped after openconfig-aaa's
`aaa-server-top`) by augment of the `aaa` container. The username
format keeps v0's variables so a v0 policy ports as written; the
verifier `username-format` refuses an unknown or unterminated
variable at commit. Accepting every subscriber is the ACCEPT_ALL
policy an operator names; the pipeline refuses a circuit whose
profile names no policy. The local user carries no password at step
3: DHCP has no credential, and PPPoE's PAP and CHAP add the leaf by
augment with the protocol.

## The DHCPv4 profile

Every leaf is a choice research/dhcpv4-ipoe.md records: `lease-time`
(default 3600, the operational default v0 shipped; rfc2131 gives
none), `renewal-time` and `rebinding-time` (rfc2132 9.11, 9.12; unset,
the rfc2131 4.4.5 fractions), `offer-timeout` (DH4-3, 10 s),
`decline-hold` (DH4-13, 600 s), `lease-grace` (DH4-17, unset means
termination at expiry), `address-model` (CONNECTED_SUBNET or
UNNUMBERED_PTP, mandatory because the two tell the client different
things and neither is the obvious one), `domain-name` (rfc2132 3.17,
DHCP only). There is no session limit per client: the subscriber key
is the circuit plus the client identity, so one client identity on
one circuit is one session by construction and a second DHCP exchange
from it is a retry (Brandon, 2026-10-18, the leaf removed).
Nothing subscriber-generic: the policy, the service profile, the pool
and the DNS servers are reached through the circuit's subscriber
profile. The verifier `dhcpv4-timers` enforces
rfc2131 4.4.5's order, T1 before T2 before the lease's end. The
subscriber key is the circuit plus the client identity (DH4-1), which
is why the binding sits on the circuit and the limit is per client.

## The subscribers tree (YM-22, YM-23)

`config false`, keyed by the session id, the identity of the session
entity on every member UP (rule 5). Its leaves are the journal's
records (ADR 0031): `status` is which records exist (admission only,
session context, teardown started), `ipv4-lease` is the lease record,
`dhcpv4` the evidence in the session context, `counters` the forwarding
member's last stats report. `resilience-group` and `forwarding-member`
are the TR-459 4.4 vocabulary at the place it attaches: the session is
projected to every member and the forwarding member is the one leaf
that changes on a switchover. A write to the tree is refused
(`state, not configuration`); step 7 fills it from the components'
memory at read time and serves it over gNMI Get and Subscribe,
ON_CHANGE and SAMPLE (design/operational-state.md "The subscribers
tree": the core's provider, the lease, dhcp, pppoe and accounting
block providers, the counters from the accounting fold with
`collected-at`, the `stats-interval` leaf on the service profile).

The loader's conventions grew two rules for it: a `config false` list
has a `state` container and no `config` one, with its key a leafref to
`../state/<key>` (OpenConfig's shape for operational lists); and a
container inside `state` holds operational leaves freely (`counters`,
a protocol's block). Both are refused in their breaching forms and
accepted in these.

## The extension recipe (YM-20)

A second access protocol is one module: an identity under
`ACCESS_PROTOCOL`, a profile list augmenting `subscriber-management`,
a binding leaf augmenting the circuit's `config` and `state`, and a
block augmenting the subscriber's `state`. `TestASecondProtocolIsOneAugmentingModule`
loads such a module beside the product's and proves nothing existing
needs to change, and `TestSubscriberProfileIsTheProtocolNeutralHub`
proves the DHCPv4 profile carries nothing the second protocol would
have to repeat. A second allocator or authenticator is an identity
under the respective base plus whatever configuration it needs, the
same way; a second transport is ADR 0028's recipe and touches nothing
here.

## The journal's records (RS-1, RS-8, RS-13)

The first step 3 implementation issue (vbng #118) gave the journal
the record set of ADR 0031: `api/proto/osvbng/journal/v1` defines the
envelope (`Record`: kind, generation, key, deleted, a body oneof) and
the three messages beside `Apply`: `Lease` (address, pool, client
identity, circuit, status offered or bound, absolute expiry, T1 and
T2, owning session), `SessionContext` (access protocol, circuit,
group, MAC, username, the subscriber, AAA and service profiles
captured at admission, established-at, accounting session id and
baseline counters, the timers, and a protocol evidence oneof whose
first arm is the ipoe module's `Dhcpv4Evidence`) and `Admission`
(stage reached, started at). The record set is the proto analogue of
the YANG tree above: the `subscribers` state entry is a session
context plus its lease, the `dhcpv4` block is the evidence arm, and a
second access protocol adds one arm the way it adds one augment.

How the journal holds them (`internal/journal`, package doc):

- One generation sequence across kinds, allocated by the journal on
  append, so the shard has one order; the CP server sets the Apply's
  wire generation from it. A record keeps that generation through
  compaction (RS-8).
- Keys are `r<kind><generation>` for the log and `s<kind><key>` for
  the snapshot. Replay is per kind, snapshot then log, each owner
  restoring itself: the server replays `apply`, the ipam component
  will replay `lease`, the pipeline core `session-context` and
  `admission`. A kind's records are independent of every other
  kind's, which is what makes the owner-side replay sufficient.
- A keyed kind replaces per key and a deletion is a record with
  `deleted` set; the apply kind is the SCi batch log, never keyed and
  never deleted.
- Compaction folds the log into the snapshot in one synchronous
  batch: keyed records set or remove their key, an apply record sets
  one entry per placed entity and removes one per deletion, the same
  rule `cp.Server.applyToState` applies in memory. It runs in the
  background at `CompactAfter` log records (10000) and on demand, so
  the store is bounded by the live records plus one threshold of
  log, not by history (RS-13). After a replay an owner's state is
  current at the larger of the floor and the last generation it saw,
  because a folded deletion leaves no entry.
- Generation resume for the SCi needs the log above the floor and is
  not built; the server full-syncs on every association as before.

The ipam component writes `lease` (the providers section below). The
writers for `session-context` and `admission` land with the pipeline
issue; until then those kinds exist, are validated on append, replay
and compact, and nothing writes them.

## The DHCPv4 engine (DH4-1 to DH4-21, DH4-23)

The engine issue (vbng #121) made the ipoe frontend the rfc2131
server it was written to be. Three pieces, each where its domain is:

- `internal/cp/dhcpv4` is the codec only: `Parse` reads every option
  the engine acts on (12, 50, 51, 52 with the overloaded `file` and
  `sname` fields, 53, 54, 55, 57, 60, 61, 82 with its sub-options)
  and `Build` renders a reply per 4.3.1 Table 3 and the destination
  rules of 4.1, giaddr included, with option 82 echoed last inside
  the client's maximum message size (rfc3046 2.2) and the relay
  agent's own MAC as the L2 destination of a relayed reply.
- `internal/cp/ipoe/engine.go` is the server's decision per message
  type and client state, a pure function of the message, the
  circuit's `Delivery`, the Address stage's bindings and the clock.
  `Delivery` is the circuit's half of the parameter policy of DH4-26:
  the ipoe profile and the unnumbered interface's addresses with
  their prefixes, rendered by the frontend from the running tree
  (`delivery.go`, once per configuration generation) and later from
  an AAA reply, never read by the engine itself. The lease's half
  (the address, its pool's prefix and DNS servers) is the binding the
  Address stage returns, so a user's pool reaches the client without
  the frontend knowing the precedence. The frontend acts on the
  outcome: an ACK installs the session, a release or a decline ends
  it, every drop and refusal is counted.
- `internal/cp/pipeline` owns the Authenticate and Address stage
  interfaces (`Authenticator`, `Allocator`) and the `Binding` model,
  which is the in-memory shape of the lease record; the providers
  section below is who implements them.

The choices the specs leave open, as built (the research note has
the reasoning):

- The binding key is the circuit id plus the client identity (option
  61, else chaddr), never the UP. On a circuit that matches any inner
  tag the C-VLAN is part of it, `<circuit>@<c-vlan>/<client>`, so two
  clients with one MAC on two C-VLANs are two bindings (ADR 0129;
  `internal/cp/pipeline/line.go`). The key is the lease record's
  key, so a restart rebuilds every binding, option 61 clients
  included, with its instants.
- The lease offered is the profile's `lease-time` whatever the client
  requested (4.3.1 "select another lease"); a bound client that
  discovers again is offered its remaining time. A renewal extends to
  a full lease. T1 and T2 are the profile's when set inside the
  lease, else 0.5 and 0.875 of it with two percent fuzz, and are sent
  on every OFFER and ACK with an address.
- Parameters: the subnet mask always with an address and ahead of the
  router (rfc2132 3.3); the router, DNS, domain name, broadcast
  address and classless routes in the client's option 55 order, each
  once, or all of them when the client sent no list. Under
  UNNUMBERED_PTP the mask is /32, the default route is option 121,
  and the router option is left out when the client asked for 121
  (rfc3442: "SHOULD NOT include the Router").
- The gateway, server identifier and reply source is the unnumbered
  interface's address inside the lease's pool prefix under
  CONNECTED_SUBNET, its first address under UNNUMBERED_PTP; a NAK to
  a client we hold no lease for names the interface address whose
  subnet holds the client's address, else the first. A REQUEST or
  RELEASE "names us" when its server identifier is any address of
  the interface. siaddr is zero (no next bootstrap server). The NAK
  carries the reason as option 56; OFFER and ACK carry no message
  option, reading Table 3's SHOULD with rfc2132 9.9, which defines it
  as an error message.
- The INIT-REBOOT "wrong network" test (4.3.2) applies the local
  subnet mask: under CONNECTED_SUBNET the requested address is tested
  against the unnumbered interface's prefixes; under UNNUMBERED_PTP
  there is no local subnet (the client's /32 is routed), so the test
  does not apply and an unknown client gets silence, a held one its
  binding's verdict.
- A RELEASE is honoured only from the binding's holder (ciaddr is
  the bound address) and only when it names us or no server; an
  INFORM is answered only for a bound client whose ciaddr is its
  address; a REQUEST with none of the state fields is dropped.
- A circuit with no ipoe profile, no unnumbered interface or an
  interface with no address is refused by the frontend; one with no
  subscriber profile by the core's Authenticate stage; a subscriber
  profile with no pool, and an interface with no address inside the
  lease's prefix, are the engine's drops after the Address stage
  answered. Each is counted with its reason (`Frontend.Counters`, the
  state tree's source at step 7).
- Admission runs at the DISCOVER and at the REQUEST that binds; a
  bound client's REQUEST (a renewal, an INIT-REBOOT after a restart)
  is not re-admitted, because a session is never re-read against its
  profiles (the precedence section): a user disabled after binding
  keeps its session until the operator clears it and is refused at
  its next DISCOVER.
- Expiry: the pipeline's lease timer (`Pipeline.Run`) frees bindings
  past their release instant, the lease expiry plus the profile's
  `lease-grace`, and ends the bound ones through the one terminate
  routine.

The lab's documents (suites 01 and 03) carry a pool with its range
and DNS server, an ACCEPT_ALL policy, a subscriber profile and a
CONNECTED_SUBNET profile with a 300 s lease; the CP has no
addressing flag, the pipeline is always wired and a punt on a
circuit the configuration does not describe is refused and counted.

## The providers (DH4-26, DH4-27; RS-2 and RS-3 for leases)

The ipam and AAA providers issue (vbng #124) made the two stage
providers real, each reading its own module and its own leaf of the
subscriber profile, so the core decodes no augmenting module's
leaves: the trigger carries the circuit's subscriber profile name
(the core's own binding) and each provider resolves what it owns.

- `internal/cp/aaa` (`Service`) is the `pipeline.Authenticator`: the
  subscriber profile's `aaa-policy` names the policy, the policy's
  `authentication-provider` identity selects the implementation from
  a registry keyed by the identity's bare name (`Register`), and the
  policy's `username-format` is expanded over the arrival's tags and
  the protocol's evidence (`pipeline.Evidence`: circuit id, remote
  id, hostname, which the ipoe frontend fills from option 82 and
  option 12). LOCAL answers from the users list: an enabled user's
  `service-profile`, `ipv4-address` and `ipv4-pool` ride the
  `AuthResult` ahead of the profile's choices; ACCEPT_ALL admits with
  the username alone. Refused, each with its reason: a profile with
  no policy, a policy whose identity has no registered
  implementation, a format that expands to nothing (v0 fell back to
  the MAC; v0 suite 36's drop is the rule here), an unknown or
  disabled user. RADIUS at step 4 is one `Register` under its own
  identity and the step 4 module's server groups.
- `internal/cp/ipam` (`Allocator`) is the `pipeline.Allocator` over
  the pools, rendered per configuration generation. `Offer` takes an
  `AddressRequest` (the key, the circuit and client identity for the
  record, the subscriber profile, and the user's static address with
  its own mask and DNS servers, and pool, from the admission) and
  applies the precedence table, then rfc2131 4.3.1's order inside the
  chosen pool's range; the binding it returns carries the address's
  subnet (the pool's mask or the user's), DNS servers and instance,
  which is the "pool half" the engine renders. A static address's own
  mask and servers ride the lease record so a restart keeps them. The
  gateway stays the circuit's: the interface address inside the
  binding's subnet.
- Every binding change is the `lease` record under the subscriber
  key before the allocator returns (RS-2): OFFERED with the offer's
  release instant, BOUND with the expiry, T1, T2, the release instant
  and the session id, a deletion on release, decline and expiry. The
  record gained `release_at` (expiry plus the protocol profile's
  grace) so the termination instant survives a restart without the
  allocator reading protocol profiles. A record the journal refuses
  is not applied in memory and nothing is announced: the client
  retries. `Restore` replays the kind on start (RS-3): offers time
  out, leases expire and sessions end on the clock the restart
  interrupted, a renewal is answered from the same record, and an
  address the journal holds is never reissued. The session entities
  are not read. Not restored, by design: a key's previous address
  (4.3.4 SHOULD) and the declined-address holds (time rebuilds them).
- A lease whose pool the operator removed or reshaped (an
  entity-disruptive change) resolves with no prefix: the engine
  drops its messages with the reason and the lease ends at its own
  instant. The reconciler that ends such sessions at the commit is
  step 7's.
- The range verifier also refuses a pool whose range holds an
  interface address of its instance, so a range left unset cannot
  hand the gateway to a subscriber (v0 excluded the gateway from
  every pool silently; here the operator is told at commit).

Resilience (rule 10): the record is keyed by circuit and client
identity, names no UP, and is read by whichever member a renewal
arrives through; CP failover replays it from the shipped journal
(RS-4); a switchover reads and rewrites nothing.

## The session records, the lock and the one routine (DH4-24, DH4-25; RS-2, RS-3, RS-5, RS-6, RS-12)

The ipoe frontend on the pipeline issue (vbng #131) gave the core its
two records, the shard's lock and the one ending:

- The `admission` record is the attempt: written under the subscriber
  key at the Identify stage (IDENTIFIED), rewritten when the provider
  accepted (AUTHENTICATED), withdrawn when the attempt ends either way
  (the install, a refusal, a timeout). A restart withdraws every
  admission it finds through the routine: the crash cut the attempt
  short and the client restarts the exchange (RS-12).
- The `session-context` record is written at the install, keyed by
  the session id, before the Apply reaches a UP (RS-2): the subscriber
  key (the session id is derived from it one way, so restore needs it
  stored), the circuit, the MAC, the username and the policy that
  built it, the subscriber and service profiles captured at admission
  (the user's service profile over the profile's), the established
  instant, the session timeout as an absolute instant from the service
  profile's `session-timeout`, the idle timeout, and the protocol's
  arm, which the frontend fills (`AccessProtocol` IPOE and the dhcpv4
  evidence block: profile, option 61, hostname, vendor class, the
  relay's circuit id and remote id). A renewal re-asserts the entity
  and leaves the context as admitted. The resilience group is not on
  the record yet: the Srg entity covers the circuit on every member
  and the session carries no group of its own until placement names
  one.
- The per-key lock is `internal/cp/lock` over the shard's Redis (ADR
  0031 points 3 and 5): SET NX with a random token and a 30 s TTL, a
  compare-and-delete release, five seconds to acquire, behind a process
  mutex so one goroutine per key polls. Every admission and every
  ending takes it; a restore takes nothing (no concurrency before the
  first punt). Redis away is ADR 0016's stance: the frame is refused
  and counted (`refused: lock`), no record is written, no reply goes
  out, the established session keeps forwarding, an ending waits for
  the next tick or retransmit. There is no in-process lock; the unit
  tests run the same client against miniredis, an in-process Redis
  server, which is a test fixture and not a second code path.
- A punt is gated on the UP's SCi association (`Store.Associated`,
  `Pipeline.HandlePunt`): the CPRi and the SCi reconnect on their own
  schedules (ADR 0010), so a UP can punt before it has re-associated
  or after an audit ended its association, and a session admitted
  then has no UP to be placed on until the next full sync while the
  client holds an ACK (tests/02-recovery "CP Fault Window" saw a 12 s
  dead window). Nothing is answered for a UP that is not associated,
  counted in the log; the client retransmits, the Redis-away stance.
- `terminate` is the one routine (DH4-25, RS-12), the same idempotent
  steps in every path: the admission withdrawn, the lease released
  (its deletion record), the session context withdrawn, the entity
  deleted through the journal, then the accounting-stop step, which
  step 4 fills after the UP's final stats report (rfc2866). RELEASE,
  DECLINE, the lease timer, the session timeout and the server's own
  drops all call it; the server announces a UP fault or state-loss
  drop on the bus (`SessionsDropped`) and the pipeline ends the rest
  of each session under the key's lock. Admin clear and CoA call it
  when they land.
- `Restore` replays the two kinds before the first punt (RS-3): the
  admissions found are withdrawn; the contexts are indexed with their
  timeouts rearmed; a context whose entity the store lacks (the crash
  fell between the record and the Apply, or the server dropped the
  entity under R-174 and the ending never converged, and the two are
  indistinguishable) is withdrawn: the client's next renewal is NAKed
  and it re-establishes cleanly (cp-admission-pipeline.md: resume if
  the exchange is still live, withdraw otherwise). Nothing is read
  from a UP or from Redis. A server drop the lock refused (Redis away)
  stays queued in the pipeline and the timer retries it until it
  converges; an attempt that ended with neither an offer nor a
  session (a NAK, a drop) and an offer that timed out are abandoned,
  their admission record withdrawn, so a scanning client leaves
  nothing behind.
- The session's network instance is its pool's: the binding carries
  it and the entity's `vrf_id` is set from it (empty in the default
  instance, the netinst convention). On the UP the session's host
  route (bng_ipoe's DPO, ADR 0036) lands in that VRF's table, and the
  circuit's upstream lookups happen
  there because the driver moves a borrowing circuit into its
  lender's tables before the unnumbered borrow (VPP refuses the
  borrow across tables; v0's finding), driver-local per rule 5.
  tests/05-vrf-isolation is the proof on the box.

Decided with Brandon (2026-10-18):

- There is no session limit per client: the subscriber key makes one
  client identity on one circuit one session, so `max-sessions-per-
  client` was removed from the DHCPv4 profile rather than kept as a
  leaf that could only ever read 1.
- ADR 0031 point 3 names the in-flight admission and the offer as
  Redis state. They are journal records here (the admission and the
  lease) and nothing reads a Redis mirror of them before a follower
  exists, so the mirror lands with journal shipping (RS-4). The lock
  is the one Redis structure with a reader today.
- The lease record keeps `release_at`: one absolute instant per lease,
  rearmed on replay, and the allocator reads no protocol profile.

## Resilience contract (rule 10)

Nothing in these modules is per UP. A record is per subscriber and
names no UP handle; an apply record's placement survives compaction,
so a group Backup on one member and Active on another replays to the
same two views. A profile, a pool and a policy
apply on every member of a group identically; the binding rides the
circuit, which is placed on every member. The lease and its timers
are the CP's (DH4-27 to DH4-29), so a switchover reads nothing and
rewrites nothing. The subscribers tree names the group and the
forwarding member; only the latter changes on a switchover. CP
failover replays the journal and refills the tree. There is no
protocol-specific HA path and no HA work left for a later step.

## Ledger mapping

| Id | Where | Evidence |
| --- | --- | --- |
| YM-18 | the four modules; profiles by leafref, no subscriber in configuration | `TestCircuitProfileReferenceMustResolve`, `TestUserReferencesMustResolve` |
| YM-19 | leafref validation at commit; the one-step lookup above | `TestCircuitProfileReferenceMustResolve`, `TestUserReferencesMustResolve` |
| YM-20 | the extension recipe; every ipam, aaa and ipoe node is an augment; the protocol profile holds delivery only | `TestASecondProtocolIsOneAugmentingModule`, `TestSubscriberProfileIsTheProtocolNeutralHub` |
| YM-21 | no leaf names a UP, a port or a handle; placement is absent from the root | review of the four modules; the pools section |
| YM-22 | `resilience-group`, `forwarding-member` on the session; the binding on the circuit | `TestSubscriberStateCarriesTheResilienceGroup` |
| YM-23 | the state tree is the gNMI surface for sessions; Subscribe ON_CHANGE and SAMPLE exist | `TestSubscribeOnceAndOnChange`, `TestSubscribeSampleAndErrors`; the fill is step 7 |
| RS-1 | the four record kinds in `api/proto/osvbng/journal/v1`, durable across reopen; the epochs stay journal metadata | `TestKindsShareOneSequenceAndReplayApart`, `TestDurabilityAcrossReopen` |
| RS-8 | kind and body tied on append, replay per kind to the owner, the generation kept through compaction | `TestAppendRefusesAMalformedRecord`, `TestKindsShareOneSequenceAndReplayApart`, `TestCompactionReplaysToTheSameState` |
| RS-13 | compaction in the journal, snapshot plus log, bounded by live records; the owner's state after a compacted replay equals the full log's | `TestCompactionReplaysToTheSameState`, `TestRecoverFromACompactedJournalMatchesTheFullLog`, `TestCompactionRunsAtTheThreshold`, `TestCompactionLeavesRecordsAppendedDuringIt` |
| DH4-1 | `Message.ClientIdentity`, the key in `FrameContext.Identify` | `TestClientIdentityPrefersOption61`, `TestClientMacKeysTheBinding` |
| DH4-2 | `Allocator.Offer` | `TestOfferFollowsTheSelectionOrder`, `TestFullExchangeSelecting`, `TestExhaustedPoolDropsTheDiscover` |
| DH4-3 | the offer's release instant, `offer-timeout` | `TestOfferHoldsTheAddressUntilTheTimeout`, `TestLeaseExpiryPlusGraceEndsTheSession` |
| DH4-4 | `Engine.discover` | `TestDiscoverFromABoundClientOffersTheRemainingLease` |
| DH4-5 | `parameters`, `Engine.nak`, `Engine.inform` | `TestFullExchangeSelecting`, `TestRenewAndRebind`, `TestInformAnswersHeldClientsWithoutALease` |
| DH4-6 | `parameters` | `TestRequestedParametersInTheClientsOrder` |
| DH4-7 | `Engine.request`, SELECTING | `TestSelectingAnotherServerReleasesTheOffer` |
| DH4-8 | `Engine.request`, INIT-REBOOT | `TestInitRebootPaths`; tests/06-dhcpv4-client "Init-Reboot With The Bound Address Is Acked", "Init-Reboot With Another Address On The Subnet Is Naked", "Init-Reboot Off The Subnet Is Naked", "Init-Reboot From A Client With No Record Is Silent" |
| DH4-9 | `Engine.request`, RENEWING and REBINDING | `TestRenewAndRebind` |
| DH4-10 | `dhcpv4.Build` | `TestBuildCopiesClientFieldsAndAddressesPerSection41`, `TestRelayedMessagesAreAnsweredThroughGiaddr` |
| DH4-11 | `dhcpv4.Build`, `Frontend.reply` | `TestBuildCopiesClientFieldsAndAddressesPerSection41`, `TestRelayedMessagesAreAnsweredThroughGiaddr` |
| DH4-12 | `renderCircuit`, `Delivery.gateway` | `TestFullExchangeSelecting`, `TestUnnumberedPtpDeliversSlash32AndClasslessRoute`, `TestCircuitsWithoutProfilePoolOrGatewayAreRefused` |
| DH4-13 | `Allocator.Decline`, the frontend's `EventDecline` | `TestDeclineWithholdsTheAddress`, `TestDeclineWithholdsTheAddressForTheHold`; tests/06-dhcpv4-client "Decline Withholds The Address And Ends The Session" |
| DH4-14 | `Engine.release`, `Allocator.Release` | `TestReleaseTerminatesSession`, `TestReleaseRetainsThePreviousAddress` |
| DH4-15 | `Engine.inform` | `TestInformAnswersHeldClientsWithoutALease`; tests/06-dhcpv4-client "Inform From The Bound Client Is Acked Without A Lease", "Inform From An Unknown Client Is Silent" |
| DH4-16 | `Engine.timers` | `TestTimersFollowTheProfileOrTheFractions`, `TestRenewAndRebind` |
| DH4-17 | `Pipeline.ExpireLeases`, `Allocator.Expire`, `lease-grace`, the record's `release_at` | `TestLeaseExpiryPlusGraceEndsTheSession`, `TestExpireFreesPastReleaseInstant`, `TestExpiredLeasesTerminateTheirSessions`, `TestRestoreReplaysLeasesWithTheirInstants` |
| DH4-18 | `dhcpv4.Build` | `TestBuildCopiesClientFieldsAndAddressesPerSection41` |
| DH4-19 | `dhcpv4.Parse` | `TestParseHonoursOptionOverload` |
| DH4-20 | `dhcpv4.Build`, the frontend's counter | `TestBuildEchoesRelayAgentLastWithinTheMaximum`, `TestRelayedMessagesAreAnsweredThroughGiaddr`; tests/06-dhcpv4-client "Option 82 Names The User And Is Echoed Last" |
| DH4-21 | `Message.Evidence`; the circuit is the trigger's | `TestOption82IsEvidenceAndNeverSelectsTheCircuit`, `TestEvidenceReadsRelayAgentSubOptions`; tests/04-ipoe-local "The Enabled User Comes Online By Its Remote Id", tests/06-dhcpv4-client "Option 82 Names The User And Is Echoed Last" |
| DH4-23 | `parameters` under `Unnumbered`, `dhcpv4.ClasslessRoute` | `TestUnnumberedPtpDeliversSlash32AndClasslessRoute`, `TestClasslessRouteEncoding` |
| DH4-26 | `aaa.Service`, `aaa.Register`, `pipeline.Authenticator`, `pipeline.Allocator`; the trigger's subscriber profile | `TestPolicySelectsTheProviderByIdentity`, `TestAThirdProviderIsOneRegistration`, `TestRefusalsAreNamed`, `TestUsernameFormatExpandsTheEvidence`, `TestStageErrorsAreNamed`, `TestLocalUserAddressAndNoReadmissionOnRenewal`, `TestEvidenceBuildsTheUsername`, `TestAddressPrecedence`; tests/04-ipoe-local "The Disabled User Is Refused With Its Reason", "A Client Without A Remote Id Is Refused" |
| DH4-27 | `ipam.Allocator.write`, `erase`, `Restore`; the `lease` record | `TestEveryBindingChangeIsALeaseRecord`, `TestRestoreReplaysLeasesWithTheirInstants`, `TestRenewalAfterRestartIsAnsweredFromTheLeaseRecord`, `TestARefusedLeaseRecordIsNotAcked`, `TestJournalRefusalsLeaveNothingAnnounced`, tests/02-recovery "CP Kill" |
| DH4-24 | `FrameContext.Serialize`, `Pipeline.lockKey`, `lock.Redis`; the `admission` record | `TestOneWriterPerKey`, `TestRedisAwayRefusesWorkUnderAKey`, `TestAdmissionAndSessionContextAreJournaledInOrder`, `TestOfferFollowsTheSelectionOrder` |
| DH4-25 | `Pipeline.terminate`, `Tick`, `OnSessionsDropped`; the frontend's release and decline events | `TestTerminateIsOneRoutine`, `TestTimersEndSessionsThroughTheRoutine`, `TestServerDropsConvergeOnTheRoutine`, `TestReleaseTerminatesSession`, `TestDeclineWithholdsTheAddress` |
| RS-2 | the lease before the allocator returns; `FrameContext.Admit` and `Commit` write the admission and the context before the provider and the Apply | `TestEveryBindingChangeIsALeaseRecord`, `TestARefusedLeaseRecordIsNotAcked`, `TestAdmissionAndSessionContextAreJournaledInOrder`, `TestJournalRefusalsStopTheStage` |
| RS-3 | `ipam.Allocator.Restore`, `Pipeline.Restore`; nothing read from a UP or Redis | `TestRestoreReplaysLeasesWithTheirInstants`, `TestRenewalAfterRestartIsAnsweredFromTheLeaseRecord`, `TestRestoreWithdrawsInFlightAndOrphanedSessions`, tests/02-recovery "CP Kill", "CP Restart Between OFFER And REQUEST" |
| RS-5 | `lock.Redis`, `Pipeline.lockKey` | `TestOneWriterPerKey`, `TestACrashedHolderExpiresAndCannotReleaseTheNext`, `TestRedisAwayRefuses`, `TestRedisAwayRefusesTheFrame`, tests/02-recovery "Redis Outage" |
| RS-6 | the lock's TTL; the records in the journal, not Redis | `TestACrashedHolderExpiresAndCannotReleaseTheNext`, `TestRedisAwayRefusesWorkUnderAKey`, tests/02-recovery "Redis Outage" |
| RS-12 | `Pipeline.terminate`, `Restore`, the server's `SessionsDropped` event | `TestTerminateIsOneRoutine`, `TestServerDropsConvergeOnTheRoutine`, `TestRestoreWithdrawsInFlightAndOrphanedSessions`, `TestUpStateLossDropsPlacedSessions`; tests/02-recovery "CP Restart Between OFFER And REQUEST" |
| DH4-29 | the lease record and the group's gateway as the server identifier (`Delivery.gateway`); nothing per member | tests/03-srg-switchover "Renewals Arrive Through up2 And Are Acked From The Same Lease" |
| DH4-30 | the backup member's punt gate (ADR 0028) | `TestBackupGroupPuntsAreDropped`; tests/03-srg-switchover "Backup Member Punts Nothing" (the CP's punt line names the member) |

## Open until the implementation issues

- The reconcilers: none at this step. The ipoe frontend reads the
  profile and the gateway per generation, the ipam component the
  pools and the profiles' pool, the aaa component the policies, the
  profiles' policy and the users.
- The lease and the session entries fill from the records of ADR
  0031 (vbng #245) and the pool's `allocated` and `free` from the
  allocator's in-use index and the declined addresses it withholds
  (vbng #229; design/operational-state.md "The pools"); the lease
  record's `pool` names the pool whose defaults a static address
  inherits, empty for one that stands on its own mask.
- The `idle-timeout` is captured on the session context and not
  enforced: it needs the UP's stats reports, which the CP consumes at
  step 4 with accounting.
- The accounting-stop step of the terminate routine, after the UP's
  final stats report, is step 4's (rfc2866).
