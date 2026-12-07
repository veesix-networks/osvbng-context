# ADR 0056 - The dynamic authorization listener with no listen-address binds the unspecified address and replies from the address each request was sent to

- Status: Accepted (2026-11-13, Brandon: the recommendation of the
  2026-11-13 handover taken through the question tool over a
  per-replica address list and a CP flag)
- Date: 2026-11-13
- Deciders: Brandon
- Issue: vbng #396
- Amends: ADR 0045 point 2 (`listen-address` mandatory when the
  server is enabled, no wildcard default)

## Context

ADR 0045 point 2 made `listen-address` mandatory when the dynamic
authorization server is enabled, with no wildcard default (rule 8a),
with one CP process in view. ADR 0055 gave the shard two replicas
that share one configuration through the store of ADR 0050; each
replica has its own pod address, so one `listen-address` cannot be
right for both, and tests/29 could not enable the server at all. The
RADIUS client's `source-address` is optional (the platform picks the
source and NAS-Identifier names the NAS, rfc2865 4.1) and tests/29
leaves it unset; the listener had no such option.

What rfc5176 asks of the reply. 2.3: "For responses, the source and
destination ports are reversed", and the server "MUST use the source
IP address of the RADIUS UDP packet to decide which shared secret to
use"; 6.1: requests from untrusted sources are discarded. Nothing in
rfc5176 names the reply's source address, but every DAC matches the
reply to its request by the socket it sent from, so the reply must
come from the address and port the request was sent to (radclient
and FreeRADIUS's own, accel-ppp's, and any NAT on the path, which
maps the reply back by the same five-tuple). A socket bound to one
address does that by itself; an unbound socket's reply takes the
source the route chooses, which on a pod with one address is that
address and on a host with several may not be.

Linux hands an unbound UDP socket the destination address of each
datagram through IP_PKTINFO (`ipi_addr` on receive) and lets a reply
name its own source through the same ancillary data (`ipi_spec_dst`
on send): research/specs/linux/ip-pktinfo.2const.md.
golang.org/x/net/ipv4 carries both as `ControlMessage.Dst` and
`ControlMessage.Src` on a `PacketConn` over the same `net.UDPConn`.

Where the DAC's packets arrive in the chart: a Service DNATs to the
pod, so the pod sees its own address as the destination and replies
from it, and conntrack maps the reply back to the Service address
and port the DAC sent to (kube-proxy's NAT is stateful). The DAC's
source survives to the pod on a ClusterIP Service and on a NodePort
or LoadBalancer Service with `externalTrafficPolicy: Local`; with
Cluster it is SNATed to a node address, the client table does not
match it and the request is discarded as unknown-source, which ADR
0045's consequences already said.

## Decision

**`listen-address` is optional. Unset, the server binds the
unspecified address (0.0.0.0) on `port`, reads the destination
address of every request with IP_PKTINFO and replies from exactly
that address, so the reply's source address and port are the
request's destination reversed and rfc5176 2.3 holds unchanged. Set,
it binds that address as before. The `radius-das` verifier that
refused `enabled` without an address is gone. `bind-interface` is
unchanged and applies to either bind.**

1. **The socket.** `das.go` wraps the bound `net.UDPConn` in an
   `ipv4.PacketConn` with `FlagDst` on; every datagram is read with
   its control message and the request carries the destination
   address to the reply, which is written with `Src` set to it. The
   cached reply for a duplicate leaves from the address the
   duplicate was sent to. The bound string, in the log and in the
   state tree, reads `0.0.0.0:<port>` when no address is set.
2. **Rule 8a holds.** The rule bans a default invented where the
   operator should choose. An unset address no longer stands in for
   a choice: it means every address of this replica, the reply
   addressing is exact by construction, and the secret is the
   client's by its source as before, so no policy is invented. An
   operator who wants one address keeps naming it, and
   `bind-interface` keeps the listener inside a management VRF
   (research/radius-vrf.md Decisions 5).
3. **The chart.** `das.enabled` (default false) adds the UDP port
   `das` (`das.port`, 3799) to the container and to the SCi Service,
   which readiness narrows to the leader, and sets
   `externalTrafficPolicy: Local` on a Service that is not ClusterIP.
   This is the UDP port ADR 0045's consequences named and never built.
4. **Resilience (rule 10).** The server runs on the leader alone
   (ADR 0011, ADR 0055 point 2); a takeover binds it on the new
   leader at the same port and the DAC reaches it through the same
   Service; the duplicate cache is lost, as ADR 0045 point 4 says. A
   CoA's change is journaled and shipped (ADR 0055 point 3), so it
   holds on the new leader and on both members. tests/29 proves a
   CoA to whichever replica leads before the first takeover, the
   change held and a CoA to the new leader after it, and a
   Disconnect on the replica that leads at the end.

## Consequences

- A two-replica CP enables the dynamic authorization server from the
  shared configuration; tests/29 carries tests/18's CoA and
  Disconnect against both replicas.
- The listener reads with recvmsg and writes with sendmsg for the
  control message, on a path that sees a few requests a second at
  most.
- A reply from an address the DAC did not send to cannot happen: the
  source is the request's destination by construction, never by
  route.
- The state tree's `listen-address` stays empty when unset; an
  operator reads the bound endpoint from the log line.
- golang.org/x/net becomes a direct dependency (it was indirect).
- The research note's Decisions 8 and 12 and DA-1's evidence are
  amended in place with a pointer here; research/radius-vrf.md's
  reading of ADR 0045 point 2 likewise.

## Alternatives considered

- **A per-replica address list** (`replicas/replica[name]/listen-address`,
  each replica binding its own entry): keeps the rule as written but
  the shared configuration must carry every replica's pod address,
  which the platform assigns and changes on a reschedule, and a new
  replica waits on a configuration change before its listener comes
  up; rejected.
- **A CP flag** (`-das-listen` beside `-replica-name`, per pod from
  the chart): the listener's address leaves the YANG tree, so an
  operator can neither see nor change it over gNMI, and the chart
  has to learn each pod's address to pass it; rejected.
- **Keep the refusal:** the server stays unusable on every
  multi-replica CP, the shape the chart deploys; rejected.
- **One socket per host address, re-enumerated on change:** more
  sockets, an address added later missed until the next sweep, and
  the pod has one address anyway; rejected for IP_PKTINFO, which the
  kernel already does per datagram.
