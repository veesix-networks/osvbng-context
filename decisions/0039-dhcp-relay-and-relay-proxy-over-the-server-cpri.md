# ADR 0039 - DHCPv4 relay and relay-proxy run in the CP over a server CPRi through the UP: giaddr is the group gateway, the external server is reached via the UP's A10 side, both are modes of the one ipoe frontend

- Status: Accepted (Brandon, 2026-10-23, grilled in fifteen
  questions on research/dhcpv4-ipoe.md's step 5 extension, every
  recommendation taken once Q5 was re-framed)
- Date: 2026-10-23
- Deciders: Brandon
- Issue: vbng #194 (research); the step 5 feature issue it opens

## Context

Phase 1 step 5 (design/phase1-ipoe-plan.md) brings DHCPv4 relay and
proxy: an operator whose addresses are handed out by an external DHCP
server (Kea, ISC, a vendor's) cannot run osvbng today, because the ipoe
frontend only serves from the CP's own pools (research/dhcpv4-ipoe.md
DH4-1 to DH4-30; DH4-22 deferred the modes). v0 had both modes as
providers of one DHCP component selected per IPv4 profile
(plugins/dhcp4/relay, plugins/dhcp4/proxy, pkg/dhcp/relay,
docs/architecture/DHCP_RELAY_PROXY.md): a configured giaddr, the
highest-priority non-dead server, option 82 inserted with format
strings and a replace policy, bindings keyed by MAC in process memory,
client-facing renewals until the upstream lease's T1. v0 was one
process on one box; the relay socket, the subscriber and the server
were all local to it.

TR-459 places the relay in the control plane and offers two paths to
the server (4.5.6: "connected to the DBNG-UP or directly to the
DBNG-CP via the cp-d interface"; 4.5.3). On the UP path the CP builds
the unicast, the UP forwards it from its A10 interface and redirects
the server's replies back over a server CPRi, per network instance
(R-45, R-55, R-56); in both paths GIADDR is "the DBNG-UP IPv4 address
of the V (access) interface" (A.5.1), the subscriber-facing gateway,
and the CP converts the reply back to broadcast or unicast per the
DISCOVER's broadcast bit; the unicast RENEW exchange is snooped by the
CP (A.5.1). TR-459 calls the proxy "relay-proxy" (4.5.3, A.5) and
applies the relay call flows to both (4.5.6). The spec's giaddr rule is what
makes the CP-direct path awkward: a reply to the UP's address routes
to the UP, so a CP-direct relay needs its own address as giaddr and
rfc3527 link selection at the server, a dependency on every server
in the field.

rfc3046 2.1 governs option 82 at a relay: adding the option SHOULD be
configurable and disabled by default, per sub-option; a packet from a
trusted circuit that already carries the option is forwarded without
a second one; a packet from an untrusted circuit with giaddr zero and
the option present is discarded and counted. In a BNG the access node
(OLT, DSLAM) inserts the option and the BNG consumes it: our Identify
stage and the AAA username already read circuit-id and remote-id from
the punted DISCOVER (DH4-21) and the server mode echoes it (DH4-20).
v0's replace default contradicted 2.1 and its {interface} format
variable was a node-local handle (rule 5).

Allocation (Brandon, 2026-10-23, Q9): no UP allocates. In server mode
the CP's one allocator per shard hands addresses to subscribers on
every UP, so several UPs draw from one pool with no lock and no
duplicate by construction; under relay and proxy the external server
allocates, and every member of a group relays with the same giaddr,
so the server sees one subnet whichever UP the client is on. Per-UP
prefix slices with pull-back (TR-459 4.4.11, SRG-20) stay with the
load-balancing ADR.

## Decision

**Relay and relay-proxy are modes of the one ipoe frontend, selected
per ipoe profile; the CP relays through the UP over a server CPRi:
giaddr is the group's gateway address, the UP routes the CP's unicast
to the server in the subscriber's network instance and redirects the
server's replies to the CP, and the access node's option 82 is
forwarded untouched.**

1. **The path (Q1, Q7).** The external server is reached via the UP
   (TR-459 4.5.6.1, R-45, R-55, R-56). giaddr is the group gateway
   (A.5.1), the circuit's unnumbered loopback inside the prefix the
   group advertises, so the server's reply to giaddr routes to the
   active member and is redirected there; the UP sends the unicast
   from the A10 interface its FIB picks, the IP source being giaddr
   itself, a local address. A switchover changes nothing the server
   or the subscriber sees. The CP-direct path with rfc3527 is not
   built at step 5; a network-instance leaf selects it the day a
   deployment needs it.
2. **The server CPRi (Q10).** Additive on the CPRi, contract v0.4:
   `CircuitRef.arrival` gains `core_interface` (the CoreInterface id
   the frame arrived on; its network instance is the interface's),
   and `CpFrame` gains a target oneof, the circuit as today or a
   `network_instance` the UP routes the payload in (payload at the IP
   header, the CP L2-ignorant as ever). The driver resolves the
   uplink's handle to its id at its edge and drops what it cannot
   resolve, counted (rule 5). No second stream.
3. **The redirect rule (Q11).** `CoreInterface` gains
   `repeated PuntProtocol punt_protocols`: server-originated control
   packets arriving on that uplink to redirect to the CP. The CP's
   reconciler sets DHCPV4 on every uplink of a network instance that
   an ipoe profile relays or proxies in (R-55, R-56 are per network
   instance; the wire stays per interface as the circuit's is, and
   the default instance needs no entity of its own). The downstream
   direction needs no rule: the inject names the instance.
4. **The mode seam (Q2, Q8).** A `mode` leaf on the ipoe profile:
   SERVER, RELAY, PROXY. The pipeline stages are unchanged for every
   mode: Identify and admission at the DISCOVER (stages 2 and 3), the
   forward after the accept; under RELAY and PROXY the upstream server
   allocates and the lease record is its ACK, the Allocator stage
   records rather than chooses. A refused subscriber never reaches the
   server. The core is untouched (rule 6).
5. **Servers (Q3).** The profile names its upstream servers and the
   relay fans out: one unicast per configured server (A.5.1,
   rfc1542), the client selects among the OFFERs (rfc2131 SELECTING).
   Per-server request, reply and timeout counters; no priority, no
   quarantine for correctness.
6. **Option 82 (Q5).** The access node's option is forwarded as it
   arrived (rfc3046 2.1, a trusted circuit) and the server's echo is
   stripped before the reply reaches the subscriber as the server mode
   does. Our own insertion exists for a circuit where no access node
   inserted one, per profile, off by default, per sub-option
   (circuit-id, remote-id) with an operator format over portable
   variables only (circuit id, port role name, tags, client MAC).
   Access circuits are trusted by default; an `untrusted` circuit leaf
   makes a pre-inserted option a discard per 2.1.
7. **The proxy (Q4, Q12).** TR-459's relay-proxy, in the same step as
   the relay. The CP is the server the subscriber sees (server
   identifier the group gateway, DH4-12, DH4-29), hands out the
   profile's `client-lease`, shorter than the upstream lease, and
   answers the subscriber's renewals from the binding; once the
   upstream lease's T1 has passed, the next renewal is forwarded with
   the upstream's server identifier restored and the ACK refreshes
   the binding. The binding is the journal's lease record carrying
   the upstream's server identifier and expiry (ADR 0031); the CP
   runs no DHCP client clock of its own.
8. **The lab (Q6, Q13).** Kea, rebuilt as our own image recipe, is
   the upstream server and the oracle (its lease file and log for
   option 82, giaddr and the renewals); tests/14-dhcp-relay-proxy
   from v0 07: two UPs in a group, two Kea servers behind the FRR core
   (fan-out, one killed), FreeRADIUS with option 82 as the username
   evidence, bngblaster and the scripted client, a switchover
   mid-lease.
9. **RADIUS and the upstream's address (Q14).** Under RELAY and PROXY
   the upstream server allocates. A Framed-IP-Address or Framed-Pool
   on the Access-Accept is never applied in those modes: a value that
   disagrees with the ACK is logged and counted as a conflict and the
   session's address is the ACK's yiaddr (DH4-63). Refusing the
   session, or the proxy rewriting yiaddr to RADIUS's choice, were
   rejected: one allocator per mode.
10. **Several OFFERs (Q15).** With fan-out every OFFER is passed
    through in both modes; under PROXY each is rewritten with the
    proxy's identifier and the subscriber selects by the offered
    address, the binding recording which server offered what, so the
    REQUEST (option 50) is forwarded to that server with its
    identifier restored. First-OFFER-wins was rejected.

## Consequences

- Contract v0.4 (minor, additive): two frame fields and one entity
  field; `make proto-breaking` advisory on the v0 draft as before. The
  driver gains a core-interface punt registration (bng_punt's existing
  per-interface enable on the uplink; the DHCPv4 node already receives
  UDP 67 by demux) and an inject that routes in a table instead of
  building a frame on a circuit. No new plugin.
- The ipoe module gains the mode, the server list, the insertion and
  client-lease leaves; the circuit gains `untrusted`; the ipoe
  frontend gains the upstream half of the engine (transaction state
  by xid and subscriber key in Redis, ADR 0031, so a second CP
  replica can answer the server's reply).
- Under RELAY the UP's host route per session and the group's prefix
  advertisement are as in server mode: the server's pool must be the
  prefix the group advertises, or a prefix the operator routes to the
  group, which the verifier states rather than guesses.
- A deployment whose server can only be reached from the CP's own
  network waits for the cp-d path and rfc3527 (a later issue).
- v0's priority, dead-threshold and dead-time knobs are not carried;
  the counters say which server answers.

## Alternatives considered

- **Relay from the CP's own network with rfc3527 link selection:**
  no wire change, but giaddr becomes a CP address every server must
  honour link selection for; rejected for step 5, kept as the cp-d
  path.
- **Both paths from the start:** twice the surface; rejected.
- **Separate relay and proxy frontends:** three copies of the DHCP
  engine's dispatch; rejected.
- **AAA after the server's OFFER as 4.5.6's figure draws it:** a stage
  order for one mode and an upstream offer per refused attempt;
  rejected.
- **v0's priority with dead quarantine:** one server at a time against
  A.5.1's unicast per eligible server; rejected.
- **v0's keep, replace, drop option 82 policy:** replace strips the
  access node's option, which rfc3046 2.1 forbids on a trusted
  circuit; rejected.
- **Always inserting fixed option 82 values:** contradicts 2.1's
  configurable, disabled-by-default SHOULD; rejected.
- **A separate server stream on the CPRi, a Vrf leaf for the redirect
  rule, a RedirectRule entity:** each more surface than the field
  added to what exists; rejected.
- **The CP renewing upstream on its own timer:** a DHCP client in the
  CP for a silent subscriber; rejected for v0's shape.
- **dnsmasq as the lab server:** weaker option 82 reporting; rejected
  for Kea.
- **UP-local allocation from delegated ranges:** rejected; no UP
  allocates (Q9), the CP's allocator is per shard and the server
  allocates under relay.

## Amendment (2026-12-10): a client's DHCPv4 message is the control plane's whatever its destination

The relay was built on the UP punting every DHCPv4 frame of a circuit
(DH4-46: "where the UP punts every DHCPv4 frame on the circuit the
relay applies DH4-32 to DH4-45 to the unicast ones unchanged, as
TR-459 snoops the RENEW"). It did not. bng_punt's DHCPv4 node is
reached by local delivery, and a RENEWING DHCPREQUEST and a
DHCPRELEASE are unicast to the server that leased the address
(rfc2131 4.3.2, 4.4.5, 4.4.6), which under RELAY is not this node:
the FIB carried them to the server past the control plane. The relay
wave of tests/55 found it (research/dhcp-relay-at-scale.md M3 to M5):
no release ended a session, and on a 60 s lease a session lost its
IPv4 address at the first expiry although its client had renewed
three times. tests/14's scripted client broadcast its release, so the
suite never met the case. Decided (Brandon, 2026-12-10, through the
question tool, the recommendation taken):

11. The dataplane hands every DHCPv4 client message (UDP 68 to 67)
    arriving on a circuit to the control plane, whatever its
    destination: from a session's address with the session's MAC, and
    from an address without a session. It is not forwarded. In VPP
    this is a branch of bng-ipoe-input to bng_punt's DHCPv4 node, with
    the UDP checksum and length checked there as ip4-local checks
    them, the packet no longer passing it. The relay then treats a
    unicast as it treats a broadcast: giaddr filled, the server's
    answer back through giaddr (rfc2131 4.1), the binding refreshed at
    the ACK, the session ended at a RELEASE. Any other UP owes the
    same for a circuit that punts DHCPV4; it needs no contract field.
12. rfc5107's Server Identifier Override is not sent. It solves the
    same for a server that honours it and nothing for one that does
    not, and point 11 holds with any server. Reopened by a server that
    refuses a renewal carrying giaddr.
