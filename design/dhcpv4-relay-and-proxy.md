# DHCPv4 relay and relay-proxy: the ipoe frontend's upstream half over a server CPRi through the UP

Phase 1 step 5 (design/phase1-ipoe-plan.md) as ADR 0039 decided it
and research/dhcpv4-ipoe.md ledgered it (DH4-31 to DH4-64, DH4-22
re-pointed). This document maps every row to code and a test before
the code is written, and evolves with the implementation. Where it
and the ADR differ, the ADR governs.

The problem: an operator whose addresses come from an external DHCP
server (Kea, ISC, a vendor's) cannot run osvbng, because the ipoe
frontend serves from the CP's own pools only. The decision: relay
and relay-proxy are modes of the one ipoe frontend selected per ipoe
profile; the CP relays through the UP over a server CPRi, giaddr is
the group's gateway, the UP routes the CP's unicast to the server in
the subscriber's network instance and redirects the server's replies
to the CP, the access node's option 82 is forwarded untouched, the
upstream allocates, fan-out to every server, admission at the
DISCOVER and the forward after the accept (ADR 0039 points 1 to 10).

## The pieces

| Piece | Where | What it adds |
| --- | --- | --- |
| Contract v0.4 | `api/proto/osvbng/cpri/v1/cpri.proto`, `api/proto/osvbng/up/v1/interfaces.proto`, `capability.proto` | `CircuitRef.arrival.core_interface`, the `CpFrame` target oneof with `network_instance`, `CoreInterface.punt_protocols`, `Capabilities.server_cpri` |
| The plugin | osvbng-vpp `plugins/bng_punt` (egress) | an egress descriptor flag: route the payload in an IPv4 table instead of transmitting a frame on an interface |
| The driver | `internal/dataplane/vpp` (`entities.go`, `frame.go`, `driver.go`, `region.go`) | punt registration on an uplink from `punt_protocols`; the core-interface arrival resolved at the edge; the table-routed inject |
| The configuration | `internal/cp/ipoe/yang/osvbng-ipoe.yang`, `module.go` | the profile's `mode`, `server`, `max-hops`, `transaction-timeout`, `option-82`, `client-lease`; the circuit's `untrusted`; the verifier |
| The reconciler | `internal/cp/netinst/netinst.go` | DHCPV4 on every uplink of an instance a RELAY or PROXY profile's circuit lives in |
| The frontend | `internal/cp/ipoe` (`relay.go`, `transactions.go`, `delivery.go`, `ipoe.go`), `internal/cp/dhcpv4` | the client-to-server rules, the server-to-client rules, the proxy's rewrites and local renewals, the transaction record |
| The Address stage | `internal/cp/pipeline` (`Allocator.Grant`, `Binding`), `internal/cp/ipam` | the upstream's grant recorded as the lease, with its upstream arm |
| The journal | `api/proto/osvbng/journal/v1/journal.proto` | the lease record's upstream server, expiry, T1 and network instance |
| The lab | `tests/14-dhcp-relay-proxy`, `tests/kea`, `tests/build-images.sh` | two Kea servers behind the FRR core on the two-UP group, FreeRADIUS, bngblaster and the scripted client |

## Contract v0.4 (ADR 0039 points 2 and 3)

Minor and additive; `make proto-breaking` stays advisory on the v0
draft.

- `CircuitRef.arrival` gains `string core_interface = 6`: the
  `CoreInterface` id the frame arrived on, for a server-originated
  control packet redirected from the core side. `ac_id` is empty; the
  network instance is the interface's. A UP emits it only for a
  frame that `CoreInterface.punt_protocols` asked for. The id is the
  CP's own entity id, never a dataplane handle (rule 5): the driver
  resolves the uplink's `sw_if_index` to the id at its edge and drops
  what it cannot resolve, counted.
- `CpFrame` gains `oneof target { CircuitRef circuit = 1; string
  network_instance = 5; }`. The circuit is today's inject toward a
  subscriber. `network_instance` is the Vrf entity id the UP routes
  the payload in, empty for the default instance (the convention
  `SubscriberAddressing.vrf_id` and `CoreInterface.vrf_id` already
  use); the payload starts at the IPv4 header, its source is an
  address the UP holds in that instance (the group gateway as giaddr)
  and the UP's FIB picks the uplink and the next hop. `client_mac` is
  ignored. The CP stays L2-ignorant.
- `CoreInterface` gains `repeated PuntProtocol punt_protocols = 12`:
  server-originated control packets arriving on that uplink to
  redirect to the CP (TR-459 R-55, R-56, per network instance; the
  wire is per interface as the circuit's is). On a loopback the
  field is refused by the driver: nothing arrives on a loopback.
- `Capabilities` gains `bool server_cpri = 18`: the UP redirects
  server-originated control packets from its core interfaces and
  routes CP frames in a network instance. The frontend gates a RELAY
  or PROXY admission on every member of the circuit's group having
  advertised it, as the IPoE gate does (ADR 0036 point 6, rule 10).

## The UP

### The punt (R-55)

bng_punt registers the DHCPv4 node on UDP ports 67 and 68 globally and
enables it per `sw_if_index`. A server's reply is addressed to giaddr,
the group gateway on a loopback in the subscriber's instance; VPP
delivers it locally with the uplink as its receive interface, so
enabling DHCPV4 on the uplink's `sw_if_index` is the whole redirect
rule. The driver reconciles `CoreInterface.punt_protocols` on an
uplink exactly as `reconcileCircuit` does on a circuit (`coreIf.Punts`
in the registry, cleared before the interface is deleted, as the
circuit's are, because the plugin keys its bitmap by index).

The client's side is every DHCPv4 frame of the circuit, not only what
is addressed to this node (ADR 0039's amendment of 2026-12-10, point
11; research/dhcp-relay-at-scale.md RLS-2 to RLS-5). A RENEWING
DHCPREQUEST and a DHCPRELEASE are unicast to the server that leased
the address (rfc2131 4.3.2, 4.4.6), which under RELAY is the upstream:
local delivery never sees them and the FIB would carry them there
past the relay. bng-ipoe-input therefore hands every DHCPv4 client
message (UDP 68 to 67), from a session's address with the session's
MAC or from an address without a session, to bng_punt's DHCPv4 node
itself, after the UDP checksum and length checks ip4-local would have
made; DH4-46's "the UP punts every DHCPv4 frame on the circuit" holds
from there.

`toUpFrame` resolves the descriptor's `sw_if_index` against the
registry's core interfaces first: a match is a
`CircuitRef{arrival: core_interface}` with no `ac_id`; otherwise the
port and circuit lookup of today. The backup gate (DH4-30) reads the
vlan arrival's port and leaves a core arrival alone: the route to the
gateway is the active member's, so a backup receives no reply
(ADR 0038), and one that does during the 4.5.47.2 overlap is matched
by transaction at the CP.

### The inject (R-56)

The egress descriptor's reserved half-word becomes `flags`;
`BNG_PUNT_EGRESS_F_ROUTE` says the data starts at the IPv4 header and
`sw_if_index` carries the IPv4 table id. The egress node resolves the
table to its FIB index (`fib_table_find`), sets the buffer's receive
interface to local0 and its transmit index to the FIB, and hands the
buffer to `ip4-lookup` instead of the interface output node; the
pending-frame grouping keys on the node either way. An unknown table
is dropped and counted (`egress_bad_table`), a routed frame counted
(`egress_routed`). The shm protocol version moves to 2 in the plugin
and in `region.go`, so an agent and a plugin built apart refuse each
other rather than transmitting an IP header as a frame.

`Driver.Inject` on a `network_instance` target resolves the Vrf id to
the table through the registry (`tableOf`; the default instance is
table 0; an unknown id is dropped and counted), checks the payload is
IPv4 and at least a header, and writes the routed descriptor. The mock
dataplane records the frame as it records every inject and advertises
`server_cpri`; the VPP driver advertises it whenever bng_punt is
attached.

## The configuration

### The ipoe profile (osvbng-ipoe 0.4.0)

| Leaf | Type | Rule |
| --- | --- | --- |
| `mode` | identityref `DHCPV4_MODE`: `SERVER`, `RELAY`, `PROXY` | mandatory, no default (research note (b), decided); the existing profiles of every suite state `SERVER` |
| `server` | leaf-list `vt:ipv4-address`, ordered-by user | the upstream servers, reached through the UP in the circuit's network instance; every forwarded request goes to every one (ADR 0039 point 5); the server's pool must be the prefix the group advertises or one the operator routes to the group, which this description states and nothing verifies (ADR 0039 consequences) |
| `max-hops` | uint8 1..16, default 4 | rfc1542 4.1.1: the SHOULD's own default, the one default rule 8a allows |
| `transaction-timeout` | uint32 seconds, 1..max, default 10 | how long a forwarded request's transaction record waits for a reply (research note (e): the offer timeout's reasoning) |
| `option-82-circuit-id`, `option-82-remote-id` | string formats (flat leaves: a config container holds leaves only, YM-11) | each sub-option is added only when its format is set (rfc3046 2.1, DH4-41); variables `$circuit$`, `$port$`, `$svlan$`, `$cvlan$`, `$mac-address$` only (portable names, rule 5, DH4-48); the verifier refuses any other variable; rendered by the shared template rule (internal/cp/template, #316), so text between two variables is written only between two values that rendered and `$port$:$svlan$.$cvlan$` is `access0`, `access0:300` or `access0:100.7` by circuit shape |
| `client-lease` | uint32 seconds, 60..max, no default | PROXY only: the lease the client is given, capped at the upstream's remaining lease (ADR 0039 point 7, DH4-57); the verifier requires it under PROXY and refuses it elsewhere |

The verifier `dhcpv4-mode`: a RELAY or PROXY profile names at least
one server, a SERVER profile names none; `client-lease` is present
under PROXY and absent otherwise; the option 82 formats expand to
known variables only. `dhcpv4-timers` is unchanged and applies to the
proxy's client lease the same way (`renewal-time` and
`rebinding-time` against `client-lease` under PROXY).

### The circuit

The ipoe augment of the circuit gains `untrusted` (boolean, default
false): rfc3046 2.1's trust. Access circuits are trusted by default,
the BNG case where the access node inserts option 82 and the BNG
consumes it (DH4-21); on an untrusted circuit a request with giaddr
zero that already carries option 82 is discarded and counted
(DH4-42).

### Impact classes

Every new leaf is hitless (the existing classifier): a session
captures its mode with its profile at admission; a changed mode
reaches new admissions, and a session admitted under one mode is
served under it until it ends, from the records (ADR 0031: the lease
record's upstream arm says which mode bound it, by the presence of
the upstream server).

### The reconciler (ADR 0039 point 3)

The netinst reconciler, which renders `CoreInterface`, reads the ipoe
profiles' modes and the circuits' profile and unnumbered interface by
path (the precedent is `access.go` reading the pools by path for the
SrgPrefix): the set of instances in which some circuit is bound to a
RELAY or PROXY profile is the set whose uplinks get
`punt_protocols: [DHCPV4]`. The default instance needs no entity of
its own; its uplinks get the field like any other. A change of mode
is a `CoreInterface` upsert, which the driver reconciles in place.

## The frontend's relay half

`internal/cp/ipoe/relay.go` and `transactions.go`. `HandleFrame`
branches once: a core arrival (`Trigger.Circuit.core_interface` set)
is a server's reply and runs `upstream`; a circuit arrival parses the
client message, renders the circuit's `Delivery` (which now carries
the mode, the servers, the limits, the formats, the client lease, the
circuit's trust, its port and its network instance) and runs the
server engine under `SERVER` as today, `relay` otherwise. The engine,
the pipeline stages and the core are unchanged for every mode
(DH4-61); the core gains two protocol-neutral primitives, a routed
inject (`FrameContext.Route`) and a grant recorded through the
Allocator (`Allocator.Grant`), which DHCPv6 relay at step 6 uses
unchanged.

`dhcpv4.Message` gains `Raw`, the DHCP payload as received (op
through the end of the UDP payload), because a relay forwards the
client's bytes modifying only giaddr, hops and option 82 (DH4-34);
and `dhcpv4.ParseReply` reads a BOOTREPLY (op 2) to the server port
the same way, keeping its options whole for the forward. The
IP-and-UDP wrapping of `Build` becomes `dhcpv4.Datagram(src, dst,
sport, dport, payload)` and `Build` uses it.

### Client to server (`relay`)

In this order, each step counted when it drops:

1. **Consistency (DH4-36).** `Parse` already refuses a datagram that
   is not to port 67 and one whose op is not BOOTREQUEST (rfc1542
   4.1, 2.1), with a complete fixed header and cookie. The other 2.1
   check, the 300-octet BOOTP minimum, is a SHOULD this relay does
   not apply: rfc2131 clients send shorter messages (bngblaster's
   DISCOVER is 274 octets, found on tests/14's first run, 2026-10-23)
   and discarding them would refuse real subscribers for a BOOTP-era
   padding rule. The IP source is never checked (4.1: 0.0.0.0 MUST be
   accepted).
2. **Hops (DH4-32).** `hops > max-hops` is dropped; else the copy's
   hops is incremented.
3. **giaddr (DH4-33, DH4-43).** Nonzero and one of our own gateway
   addresses (any unnumbered interface's address in the running
   tree): dropped (rfc3046 2.1.1, a spoof). Nonzero and foreign:
   forwarded with giaddr untouched and no option 82 added. Zero:
   filled with the circuit's gateway, the first address of its
   unnumbered interface (rfc1542 4.1.1: one address used
   consistently), which is the group's gateway on every member
   (DH4-29).
4. **Option 82 (DH4-41, DH4-42, DH4-45, DH4-47, DH4-48).** With giaddr
   zero: the option present on an untrusted circuit drops the
   request; present on a trusted circuit it is forwarded as is and
   nothing is added; absent, each configured sub-option is rendered
   from the formats and the option appended as the last option
   before End, unless the message would then exceed the client's
   maximum message size (option 57, else 576 less the IP and UDP
   headers), when it is forwarded without and counted. It is also
   forwarded without, counted as `relay agent information omitted:
   length`, when a rendered sub-option is over 255 octets or the
   field is (rfc3046 2.0, one length octet each; #319): the YANG
   bounds a format, not what it renders, and port and circuit names
   vary in length, so the commit cannot refuse it, and a truncated
   id could match another circuit's at an exact-match server (3.1,
   3.2). No flags
   sub-option is ever added (rfc5010 not claimed).
5. **Admission (DH4-53, DH4-61, DH4-63).** A DISCOVER and a REQUEST
   that would bind (the same rule as server mode) run Identify and
   Admit; a refusal never reaches a server. Every member of the
   circuit's group must advertise `server_cpri` and IPoE. An
   `IPv4Address` or `IPv4Pool` on the AuthResult is logged and counted
   as `framed address ignored under relay` and not applied (ADR 0039
   point 9); the request carries no requested-address hint of ours.
6. **The proxy's identifier (DH4-56).** Under PROXY a SELECTING
   REQUEST names our gateway as the server; option 54 is rewritten to
   the upstream that offered the requested address (option 50), from
   the transaction's offers (ADR 0039 point 10). A RELEASE or DECLINE
   carries the upstream server from the lease record. RENEWING,
   REBINDING and INIT-REBOOT REQUESTs carry no identifier and are
   forwarded as they are.
7. **The proxy's local answers (DH4-58, DH4-60).** Under PROXY a
   RENEWING or REBINDING REQUEST for a bound lease before the
   upstream's T1 is answered by the server engine from the lease
   record with the client lease capped at the upstream's remaining
   lease (DH4-57, DH4-9); at or after T1 it is forwarded and the ACK
   refreshes the binding. An INFORM is answered locally (DH4-15).
   Under RELAY both go upstream.
8. **The transaction (DH4-35, DH4-59).** Before the forward, the
   record is written to Redis, keyed by giaddr, chaddr and xid, with
   a TTL of `transaction-timeout`: the subscriber key, the circuit,
   the arrival (port and tags, for the reply's inject), the mode,
   whether we inserted option 82 (to strip the echo, DH4-44), the
   servers forwarded to, the Admission the Commit needs (the
   AuthResult, the Acct-Session-Id, the tags, the evidence), and the
   proxy's offers (address to server). A key index names the key's
   current transaction, so a retransmission finds it and a new
   DISCOVER replaces it. The record is live state (ADR 0031 point 3):
   its loss costs one client retransmission.
9. **The forward (DH4-35, DH4-37, DH4-51, DH4-52).** One datagram per
   configured server, every time: IP source giaddr, destination the
   server, UDP 67 to 67, the modified payload, routed by the UP in
   the circuit's network instance through `FrameContext.Route`. A
   request received as a broadcast is never sent back on the circuit
   because nothing here injects toward a circuit. Per server a
   forward counter.
10. **Endings on the way up (DH4-54, DH4-60).** A RELEASE is forwarded
    then the session terminated with User Request; a DECLINE
    forwarded then terminated with User Error (the upstream withholds
    the address; the pool allocator holds nothing). Both under either
    mode.

### Server to client (`upstream`)

1. **Addressing (DH4-38).** The reply's giaddr must be one of our own
   gateway addresses, else dropped and counted; then the transaction
   by giaddr, chaddr and xid, else dropped and counted as a reply for
   an unknown transaction (late, or the record lost at a failover).
   Everything after runs under the key's serialization, the second
   frame under the key joining as DH4-24 joins.
2. **Counters (DH4-64).** Per server a reply counter and the instant
   of the last reply; a server that answered nothing within the
   timeout is counted a timeout when the key's next transaction
   replaces the record.
3. **OFFER.** Under RELAY: `Allocator.Grant` records the offered
   address as the key's offered lease until the transaction's
   timeout (so an attempt the client abandons is abandoned by the
   offer timer as a served one is), then the reply is relayed. Under
   PROXY: the offer is recorded in the transaction (address to
   server), the reply rewritten (option 54 the gateway, option 51 the
   client lease capped at the offered lease, options 58 and 59 the
   engine's timers over it) and relayed (ADR 0039 point 10: every
   OFFER passed through).
4. **ACK with an address.** `Allocator.Grant` records what the
   upstream granted: the address, the mask from option 1 (else the
   local subnet holding it, else a /32), the DNS servers from option
   6, the circuit's network instance, the upstream server from option
   54, the upstream expiry from option 51 and its T1 from option 58
   (else half of 51); `Allocator.Bind` then binds it with the client's
   instants: under RELAY the upstream's expiry and timers, under
   PROXY the capped client lease and the engine's timers; the release
   instant is the expiry plus `lease-grace` as in server mode
   (DH4-17). `FrameContext.Commit` installs the session with the
   Admission the transaction carried, then the reply is relayed:
   under RELAY unchanged (DH4-39: no field modified) except our own
   echoed option 82 removed (DH4-44); under PROXY with the identifier
   and lease rewritten (DH4-56, DH4-57). A renewal's ACK repeats the
   Grant and Bind and the Commit is the idempotent re-assert.
5. **ACK without an address (an INFORM's).** Relayed to ciaddr. The
   proxy never forwards an INFORM, so this is RELAY only.
6. **NAK (DH4-40, DH4-60).** Relayed as a broadcast (the server set
   the flag, rfc2131 4.3.2; the relay honours whatever the flag
   says); under PROXY with option 54 rewritten. A bound session ends
   through the one routine with Lost Service (the server took the
   address back; research/radius.md's cause map gains the row); an
   attempt without a session is abandoned.
7. **Delivery (DH4-39).** The reply's IP source is giaddr (the
   gateway the client already talks to), the destination the limited
   broadcast when the BROADCAST flag is set, else yiaddr (ciaddr for
   an INFORM's ACK), UDP 67 to 68, through the circuit's active
   member by `FrameContext.Send` with chaddr as the client MAC; the
   UP maps the IP broadcast to the link broadcast.

### Restore and failover (DH4-59, DH4-62)

The lease record carries the upstream arm (server identifier, expiry,
T1, instance), so `ipam.Allocator.Restore` rebuilds a proxied binding
and a relayed lease with their instants and a renewal after a CP
restart is answered locally (before T1) or forwarded (after it) from
the same record, with the right identifier restored on a RELEASE or
DECLINE (v0's D4 cannot recur). A transaction in flight is Redis
state: after a failover the reply finds no record, is dropped and
counted, and the client retransmits (rfc2131 4.1). A UP switchover
changes nothing: giaddr and the proxy's identifier are the group's
gateway, the lease is the CP's, the transaction record names no
member, and the reply follows the gateway's advertisement to the new
active member (ADR 0038) after the announce (ADR 0037).

### Counters

Per server, under the profile's `ipv4/servers/server[address]/state`
(the list that replaced the `server` leaf-list at step 7, vbng #229;
design/operational-state.md "The ipoe profile's servers"):
`counters/forwarded`, `counters/replies`, `counters/timeouts` and
`last-reply-at`. The frontend's own: `dhcpv4-option-82-inserted`,
`dhcpv4-relayed-offers`, `-acks`, `-naks` and `dhcpv4-forward-failures`
under `ipoe/statistics/state/counters`; `relay dropped: <reason>` per
rule, `relay agent information omitted: size`, `relay agent
information omitted: length`, `framed address ignored
under relay` and `reply for an unknown transaction` as
`ipoe/drops/drop[reason]`. The `Counters()` map is gone.

## The state records

### The lease record (journal)

`Lease` gains `upstream_server` (13), `upstream_expires_at` (14),
`upstream_renewal_at` (15) and `network_instance` (16). `Binding`
carries them as `UpstreamServer`, `UpstreamExpiresAt`,
`UpstreamRenewalAt` and `NetworkInstance` (the last already exists,
until now the pool's; a grant's instance is the circuit's). The
`Allocator` interface gains:

```go
// Grant records an address an external authority allocated for the
// key (ADR 0039 point 4: under RELAY and PROXY the Address stage
// records rather than chooses): the key's lease becomes the grant,
// offered until the instant given unless it was already bound to the
// same address, in which case it stays bound and only the upstream
// arm moves. Durable before it returns (RS-2).
Grant(req AddressRequest, g Grant, until time.Time) (Binding, error)
```

with `Grant{Address, Netmask, DNS, NetworkInstance, Server,
ExpiresAt, RenewalAt}`. The ipam allocator indexes a granted address
under no pool; `Bind`, `Release`, `Decline` and `Expire` act on it as
on any lease.

### The transaction record (Redis)

`osvbng:<shard>:dhcp4tx:<giaddr>:<chaddr>:<xid>` and the index
`osvbng:<shard>:dhcp4tx:key:<subscriber key>`, JSON, TTL
`transaction-timeout`:

| Field | Use |
| --- | --- |
| `key`, `ac`, `port`, `outer`, `inner` | the subscriber key and the circuit the reply is injected on, with the arrival's tags |
| `mode` | RELAY or PROXY, captured with the forward |
| `inserted82` | we appended option 82, so the echo is ours to strip |
| `servers` | the servers forwarded to, for the timeout counters |
| `replied` | the servers that answered |
| `started` | the instant of the forward |
| `admission` | the pipeline Admission of the frame that was admitted, for the Commit at the ACK; absent on a forward that admitted nothing (a renewal) |
| `offers` | PROXY: offered address to upstream server |
| `gateway` | giaddr as filled, the proxy's identifier and the reply's source |

The frontend's constructor takes the Redis address and the shard,
the lock's own parameters; the unit tests drive the same client
against miniredis.

## The lab

### The Kea image

`tests/kea/Dockerfile`: Kea 3 from ISC's kea-3-0 repository on
debian 12 (v0's recipe, Brandon's own, rewritten under our header),
kea-dhcp4 only, the configuration bind-mounted. `tests/build-images.sh`
builds it as `osvbng-kea:local`.

### tests/14-dhcp-relay-proxy

The two-UP group of tests/03 with its FRR core, plus two Kea servers
on the core's network (`kea1`, `kea2`, each with its own pool inside
the group's advertised prefix and `authoritative: false` so a server
answers only for leases it holds, `store-extended-info: true` and a
persistent memfile so the lease carries the relay-agent-info it
received), FreeRADIUS as in tests/11 with a policy over
`$circuit-id$`, bngblaster inserting the access node's option 82
through `access-line`, and the scripted client. Two circuits: one
bound to a RELAY profile and one to a PROXY profile, plus an
untrusted circuit and a circuit whose profile inserts option 82.

| Case | Proves |
| --- | --- |
| Relayed Sessions Come Online With Kea's Address Through up1 | DH4-51, DH4-52, DH4-53, DH4-54, DH4-35 (fan-out), DH4-22 |
| The Upstream Sees giaddr As The Group Gateway And The Access Node's Option 82 | DH4-33, DH4-42 (trusted), DH4-21 at Kea's lease, DH4-48 |
| Proxied Sessions Hold The Gateway As Their Server And The Capped Client Lease | DH4-56, DH4-57 |
| A Proxied Renewal Before The Upstream's T1 Is Answered Locally | DH4-58, DH4-46 |
| A Proxied Renewal After The Upstream's T1 Reaches Kea | DH4-58 |
| A Request From The Untrusted Circuit With Option 82 Is Discarded | DH4-42 |
| Our Option 82 Is Inserted From Portable Variables And Stripped From The Reply | DH4-41, DH4-44, DH4-45, DH4-47, DH4-48 |
| A Pre-Relayed Request Is Forwarded Without Insertion And One Over Max-Hops Is Dropped | DH4-32, DH4-43, DH4-34 |
| A Relayed Reply Is Delivered Per The Broadcast Flag | DH4-39, DH4-40 |
| A Framed-IP-Address From RADIUS Is Counted And Kea's Address Kept | DH4-63 |
| Switchover To up2 Keeps Every Relayed And Proxied Session And Renewals Follow | DH4-62, DH4-29 |
| Switchover Back To up1 | DH4-62 |
| The CP Restarted Mid-Lease Serves The Next Proxied Renewal From The Record | DH4-59 |
| With kea1 Stopped A New Session Comes Up Through kea2 | DH4-35, DH4-64 |
| A Release Reaches Kea And The Session Ends | DH4-54, DH4-60 |
| An Upstream NAK Ends The Session | DH4-60 |
| INFORM And DECLINE Under Each Mode | DH4-60, DH4-36 |

The suite reads Kea's lease file and log, the CP's log, bngblaster's
report and `show bng_ipoe sessions`, as the other suites do. Kea's
lease file is the oracle for giaddr and option 82 (its
`user-context` with `relay-agent-info`) and for what the upstream
saw of a renewal.

## Resilience contract (rule 10)

- What is projected: the same `IpoeSession` entity as server mode,
  to every member, with the address from the upstream's ACK.
- What changes on a group state change: nothing. giaddr and the
  proxy's server identifier are the group's gateway; the upstream's
  replies follow the gateway's advertisement (ADR 0038) and the
  subscriber's renewals the announce (ADR 0037); a backup punts
  nothing from the access side and receives nothing from the core.
- What survives CP failover: the lease with its upstream arm (the
  journal); a transaction in flight does not (Redis) and costs one
  retransmission.
- The two-UP exit: a switchover mid-lease in both directions with
  relayed and proxied sessions, renewals arriving through the new
  active member answered or forwarded from the same record,
  sessions-flapped 0.

## No-lock-in answers (rule 9)

- A second access protocol: PPPoE never sees the mode (IPCP is its
  addressing); DHCPv6 relay at step 6 is the same shape under its own
  frontend and profile, over the same `core_interface` arrival, the
  same `network_instance` target and the same `Grant` (R-55 and R-56
  name DHCP and DHCPv6 together).
- A second transport: the relay reads the circuit id and the
  arrival's port and tags for the formats and nothing else of the
  transport; giaddr belongs to the network instance.
- A non-VPP UP: implements the punt from its uplinks and a routed
  inject, both capability-advertised; a UP without `server_cpri`
  refuses a RELAY or PROXY admission by name.
- Hardcoded policy: mode, servers, timeout, max-hops, the formats,
  the client lease and the circuit's trust are leaves; the only
  defaults are max-hops 4 (rfc1542's own) and the transaction
  timeout the research note chose; a Framed-IP-Address under RELAY
  or PROXY is counted, never silently applied.

## Ledger mapping

| Id | Where | Evidence |
| --- | --- | --- |
| DH4-22 | `Frontend.HandleFrame` branching on the profile's mode; the server mode's giaddr answer unchanged | `TestRelayedMessagesAreAnsweredThroughGiaddr`; tests/14 "Relayed Sessions Come Online With Kea's Address Through up1" |
| DH4-31 | the profile's `mode`, mandatory; the netinst reconciler's punt only for relaying instances | `TestModeIsMandatoryAndSelectsTheEngine`, `TestRelayPuntsOnlyTheUplinksOfRelayingInstances` |
| DH4-32 | `relay`, step 2; `max-hops` | `TestHopsOverTheThresholdAreDroppedAndIncrementedOtherwise`; tests/14 "A Pre-Relayed Request Is Forwarded Without Insertion And One Over Max-Hops Is Dropped" |
| DH4-33 | `relay`, step 3; `Delivery.Local[0]` | `TestGiaddrIsFilledWithTheGatewayAndNeverModified`; tests/14 "The Upstream Sees giaddr As The Group Gateway And The Access Node's Option 82" |
| DH4-34 | `Message.Raw`, the forward modifying giaddr, hops and option 82 only | `TestForwardPreservesEveryOtherField` |
| DH4-35 | `relay`, step 9: every configured server every time | `TestEveryRequestGoesToEveryServer`; tests/14 "With kea1 Stopped A New Session Comes Up Through kea2" |
| DH4-36 | `Parse` (port 67, op 1, the fixed header); the 300-octet SHOULD not applied, step 1 | `TestRelayConsistencyChecks` |
| DH4-37 | `relay`, step 9: `FrameContext.Route`, never the circuit | `TestEveryRequestGoesToEveryServer` (no inject toward the circuit) |
| DH4-38 | `upstream`, step 1 | `TestReplyForAForeignGiaddrOrUnknownTransactionIsDropped` |
| DH4-39 | `upstream`, step 7; `dhcpv4.Datagram` | `TestRelayedReplyFollowsTheBroadcastFlag`; tests/14 "A Relayed Reply Is Delivered Per The Broadcast Flag" |
| DH4-40 | `upstream`, step 6 | `TestUpstreamNakIsBroadcastAndEndsTheSession` |
| DH4-41 | `relay`, step 4; `option-82` formats | `TestOption82IsAddedPerSubOptionOnlyWhenConfigured`; tests/14 "Our Option 82 Is Inserted From Portable Variables And Stripped From The Reply" |
| DH4-42 | `relay`, step 4; the circuit's `untrusted` | `TestOption82OnAnUntrustedCircuitIsDiscardedAndKeptOnATrustedOne`; tests/14 "A Request From The Untrusted Circuit With Option 82 Is Discarded" |
| DH4-43 | `relay`, step 3 | `TestNonzeroGiaddrIsForwardedWithoutInsertionAndOurOwnIsDropped` |
| DH4-44 | `upstream`, step 4: `inserted82` | `TestOurEchoedOption82IsStrippedAndTheAccessNodesKept` |
| DH4-45 | `relay`, step 4: the size budget; `agentInformation`: the length octets (#319) | `TestOption82IsOmittedWhenTheMessageWouldExceedTheMaximum`, `TestOption82IsOmittedWhenARenderedValueOverflowsItsLength` |
| DH4-46 | `relay` on a unicast RENEWING REQUEST, the same steps | `TestUnicastRenewalIsRelayedUnderTheSameRules`; tests/14 "A Proxied Renewal After The Upstream's T1 Reaches Kea" |
| DH4-47 | nothing adds sub-option 10 | `TestOption82IsAddedPerSubOptionOnlyWhenConfigured` (no flags sub-option) |
| DH4-48 | the format variables; the verifier; the shared separator rule | `TestFormatVariablesArePortableOnly`, `TestOption82FormatsAreVerified`, `TestOption82FormatsCarryNoDanglingSeparatorPerCircuitShape`; tests/14 "Our Option 82 Is Inserted From Portable Variables And Stripped From The Reply" (the exact sub-option at Kea) |
| DH4-51 | `relay` and `upstream` as a whole | `TestRelayedExchangeInstallsTheSessionFromTheAck`; tests/14 "Relayed Sessions Come Online With Kea's Address Through up1" |
| DH4-52 | contract v0.4; the driver's punt registration and routed inject | `TestCoreInterfacePuntsRegisterAndResolveToTheId`, `TestRoutedInjectWritesTheTableDescriptor`, `TestRouteAndSendUseTheContractTargets` |
| DH4-53 | `relay`, step 5 before step 9 | `TestARefusedSubscriberNeverReachesTheServer` |
| DH4-54 | `upstream`, step 4; `relay`, step 10 | `TestRelayedExchangeInstallsTheSessionFromTheAck`, `TestReleaseAndDeclineAreForwardedThenEnded`; tests/14 "A Release Reaches Kea And The Session Ends" |
| DH4-55 | no per-session downstream rule: giaddr on every forward | `TestEveryRequestGoesToEveryServer` (giaddr set on each) |
| DH4-56 | `relay`, step 6; `upstream`, steps 3, 4, 6 | `TestProxyPresentsTheGatewayAndRestoresTheUpstreamIdentifier`; tests/14 "Proxied Sessions Hold The Gateway As Their Server And The Capped Client Lease" |
| DH4-57 | `upstream`, steps 3 and 4 under PROXY | `TestProxyClientLeaseIsCappedAtTheUpstreamsRemainingLease` |
| DH4-58 | `relay`, step 7 | `TestProxyAnswersRenewalsLocallyUntilTheUpstreamsT1`; tests/14 "A Proxied Renewal Before The Upstream's T1 Is Answered Locally", "A Proxied Renewal After The Upstream's T1 Reaches Kea" |
| DH4-59 | the lease record's upstream arm, `ipam.Allocator.Grant` and `Restore`; the transaction record | `TestGrantIsALeaseRecordWithTheUpstreamArm`, `TestRestoreReplaysProxyBindingsAndDropsInFlightReplies`; tests/14 "The CP Restarted Mid-Lease Serves The Next Proxied Renewal From The Record" |
| DH4-60 | `relay`, steps 7 and 10; `upstream`, step 6 | `TestReleaseAndDeclineAreForwardedThenEnded`, `TestInformIsAnsweredLocallyUnderProxyAndForwardedUnderRelay`, `TestUpstreamNakIsBroadcastAndEndsTheSession`; tests/14 "INFORM And DECLINE Under Each Mode", "An Upstream NAK Ends The Session" |
| DH4-61 | the mode branch in the frontend; `Route`, `Send` and `Grant` as the core's only additions | `TestPipelineCoreNamesNoProtocol` (internal/arch) |
| DH4-62 | the gateway as giaddr and identifier; the record set | tests/14 "Switchover To up2 Keeps Every Relayed And Proxied Session And Renewals Follow", "Switchover Back To up1" |
| DH4-63 | `relay`, step 5 | `TestFramedAddressIsCountedAndTheUpstreamsKept`; tests/14 "A Framed-IP-Address From RADIUS Is Counted And Kea's Address Kept" |
| DH4-64 | the per-server counters | `TestPerServerCountersAndTimeouts`; tests/14 "With kea1 Stopped A New Session Comes Up Through kea2" |

DH4-49 stays deferred and DH4-50 n/a, as the note records.

## Open until the implementation

- The show of the transaction records (the relay's in-flight
  transactions in Redis) has no reader yet; the per-server leaves
  landed with vbng #229.
- The cp-d path with rfc3527 link selection (ADR 0039 point 1) is
  its own issue when a deployment needs it; a `network-instance` leaf
  on the profile would select it.
- DHCPv6 relay (step 6) reuses the arrival, the target and the
  grant; the punt protocol on the uplink is DHCPV6 beside DHCPV4.
