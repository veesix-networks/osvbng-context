# ADR 0106 - DHCPv6 inside a PPP session is relayed or proxied as an IPoE circuit's is

- Status: Accepted
- Date: 2026-12-11
- Deciders: Brandon

## Context

An IPoE circuit's DHCPv6 can be served from the control plane's own
pools, relayed to external servers, or proxied (ADR 0040 points 8 to
10). A PPP link's could only be served: the pppoe profile and the l2tp
profile had no mode, and the in-band server of rfc5072 Appendix A
answered every message from the control plane's records. An operator
whose addresses live in an external DHCPv6 server could use it for
IPoE subscribers and not for PPPoE or LNS ones.

Brandon asked (2026-12-11) for every standard IPv6 method on PPPoE,
IPoE and L2TP, local server and relay or proxy alike, and said yes to
this as its own issue. research/ppp-dhcpv6-relay.md holds the reading:
rfc9915 section 19 says what a relay does and nothing about PPP, TR-187
names the BNG as a relay for a PPP subscriber (5.3) and asks for the
delegated prefix's route (R-41 to R-43), and neither says what the
Relay-forward of a PPP session holds.

## Decision

**The ipv6 container of a profile whose sessions are PPP links gains
the mode of an IPoE profile. Under RELAY and PROXY a client's in-band
message is forwarded upstream from the circuit's IPv6 gateway and the
answer is delivered into the session. The link, its authentication and
its SLAAC prefix are untouched.**

1. **The leaves.** `osvbng-ppp`'s ipv6 grouping, which the pppoe and
   l2tp profiles share, gains `mode` (SERVER, the default, RELAY,
   PROXY), `dhcpv6-server` (the upstream addresses, every message to
   every one), `transaction-timeout`, `remote-id`, `subscriber-id`,
   `client-link-layer-address` and `client-lease`, each with the
   meaning and the rules of the IPoE leaf of the same name: a server
   is required under RELAY and PROXY and refused under SERVER,
   `client-lease` is required under PROXY and refused elsewhere. The
   gateway is the first IPv6 address of the circuit's unnumbered
   interface and the servers are reached in that interface's network
   instance, as for IPoE. A circuit whose interface has none forwards
   nothing and counts it.

2. **The Relay-forward.** Hop-count 0, the link-address and the IP
   source the gateway, the peer-address the peer's link-local from
   IPv6CP, which stays the only source a link accepts. Interface-Id is
   always there with the circuit id. The Client Link-Layer Address is
   the PPPoE client's MAC under its leaf; an LNS session has no
   link-layer address and sends none. Remote-ID and Subscriber-ID are
   added when their formats are set, with the variables of the IPoE
   leaves; one that a session has no value for renders empty. A
   Relay-forward from the peer is dropped: nothing between a PPP peer
   and us can be an LDRA.

3. **The way back.** The uplinks of an instance punt DHCPV6 when a
   circuit with a relaying PPP profile lives in it, by the rule of ADR
   0040 point 11. The pipeline hands a protocol to one frontend, which
   for DHCPv6 is the IPoE one. When a Relay-reply is no transaction of
   its own it offers the frame to the other frontends
   (`FrameContext.OfferReply`, `pipeline.ReplyTaker`), and the one
   whose record it is takes it. The core names no protocol in this and
   the IPoE frontend names no other frontend.

4. **The record.** Written to Redis before the forward, keyed by the
   gateway, the peer-address and the inner transaction-id, the three
   fields a Relay-reply brings back; it names the session's key and
   its frontend, and the client's DUID, which the reply's Client
   Identifier must equal. Two links may share a link-local, since an
   IPv6CP identifier is unique on its link only; they are then told
   apart by the transaction-id and the DUID, and a collision costs one
   retransmission. A reply is taken within `transaction-timeout` of
   its forward. The record of a Renew or Rebind stays three timeouts:
   the proxy learns that the upstream is silent from the unanswered
   record the client's retransmission finds, and a record that ended
   with its timeout was never found. The message leaves inside the
   session from our link-local to the peer's, UDP 547 to 546, as the
   server's does.

5. **The session.** PPP admitted it and nothing here admits or ends
   it. A Reply that grants an IA binds it with the upstream's
   lifetimes and re-asserts the session with the address and the
   delegated prefix, routed by the peer's link-local (TR-187 R-41). A
   Release on the way up, a Decline, and an arm the upstream answers
   with lifetimes 0 free the arm and narrow the session (R-42); the
   link stays with nothing bound (ADR 0040's amendment of 2026-12-06).
   IPv6CP going down frees every arm as before. A lease that runs out
   unrenewed is released by the allocator's sweep (R-43).

6. **RADIUS under a relay.** An address, a delegated prefix or a pool
   the provider named for IA_NA or IA_PD is not applied and not sent
   upstream as a hint, and is counted (ADR 0040 point 7). The link's
   SLAAC prefix keeps its sources, the provider's included: it is the
   Router Advertisement's, not DHCPv6's. The link's RA sets M under
   RELAY and PROXY, since the upstream is an address source the
   subscriber profile does not show.

7. **The proxy.** ADR 0040 point 10 as written: our DUID toward the
   client, the upstream's on the forward, lifetimes capped at the
   upstream's remainder, a Renew before the upstream's T1 and an
   Information-request answered from the record, silence while the
   upstream is silent on a Solicit, shrinking lifetimes and then
   lifetimes 0 when it stops answering renewals. Two things beyond
   it: a Request sent again after its Reply was lost is forwarded to
   the upstream the bound arms name, and a local answer never draws
   on the subscriber profile's own pools.

8. **Where the code is.** The rules that are not one access type's
   (the reading of a grant, the proxy's lifetimes and rewrites, the
   retired arms) move from the IPoE frontend to `internal/cp/dhcpv6`.
   The PPP relay is one implementation there for both frontends, as
   the in-band server is. The contract is unchanged.

## Consequences

- A PPPoE or LNS subscriber can be addressed by Kea or any DHCPv6
  server that selects by link-address, with the same server
  configuration an IPoE circuit on that gateway needs.
- A relayed PPP reply costs up to three reads of Redis before its
  session is found: the IPoE record that is not there, then each PPP
  frontend's. Not measured at scale.
- A server that keys reservations on the Client Link-Layer Address
  finds a PPPoE subscriber by its MAC and an LNS subscriber only by
  its DUID or Remote-ID.
- The server's Reply to a Release is delivered when it arrives; the
  arm is already free.
- Nothing tells the upstream when a link goes down: the relay is not
  the client, and the lease runs out at the server. An IPoE session
  that ends behaves the same.

## Alternatives considered

- **A record store and a dispatcher shared by the three frontends:**
  one read for every reply, and the IPoE record type, which is
  DHCPv4's too, taken apart to get it. Worth doing if the three reads
  show at scale.
- **The session's key in the Interface-Id as the return path:** the
  server echoes it, so no record would be needed for routing, but the
  value changes with every reconnect (21.18 asks for a stable one)
  and the reply would be trusted for where it goes.
- **A link-local link-address:** rfc9915 19.1.1 allows it and says it
  "is not recommended"; a server could select nothing by it.
- **Releasing upstream on the client's behalf when the link ends:**
  makes the relay a client. The proxy could do it; ADR 0040 point 10
  does not for IPoE, and the two stay the same.

## Amendment (2026-12-12): the reads measured at scale, the record store stays

Consequences left the reads of Redis before a relayed PPP reply finds
its session unmeasured. tests/55 has a wave of 50,000 PPPoE
subscribers under RELAY and one under PROXY against Kea now (osvbng
#609), and on the mlx5 host, offered 5,000 setups a second:

- Held by the dataplane after 57 to 61 s relayed and 50 to 60 s
  proxied, where plain PPPoE took 44 and 52 s in the same labs. Gone
  11 s after the stop in all three.
- A CPU profile of the control plane over 20 s of the relayed setup:
  the IPoE frontend's miss is 1.0 percent of the samples and the LNS
  frontend's 1.5 percent. The block profile is the pipeline lock, as
  for plain PPPoE.
- Redis served 3.31 million commands in the relayed wave against 2.63
  million in the plain one, 7.4 s of its CPU against 6.4 s.
- Each wave held 50,000 for four minutes. Under PROXY (client lease
  300 s) every subscriber renewed at 150 s and was answered from the
  record; no drop reason moved.

The reads do not show, so the shared record store of the alternatives
is not built. What the waves did show is the last consequence at
scale: bngblaster's PPPoE client sends no Release when its link goes
down, so 50,000 prefixes stayed leased at Kea and the next wave found
a pool of 65,536 short. The suite's Kea delegates from a million
prefixes; an operator's server needs pools sized for subscribers that
reconnect before their old lease has run out, unless it gives a
returning DUID its lease back.
