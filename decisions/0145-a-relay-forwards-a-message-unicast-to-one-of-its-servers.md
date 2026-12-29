# ADR 0145 - A relay forwards a client message unicast to one of its servers

- Status: Accepted (Brandon, 2026-12-29, osvbng #1039)
- Date: 2026-12-29
- Deciders: Brandon

## Context

A DHCPv6 server may still send the Server Unicast option. rfc9915
makes it obsolete (21.12), rfc8415 21.12 already said to enable it
only where no relay's options are needed, and a relay passes the
server's message to the client whole (19.2), the option with it. A
client that honours it sends its Request, Renew, Release and Decline
to the server's own address (rfc8415 18.2).

Behind osvbng that address is not on the client's link. The user
plane hands every DHCPv6 datagram of a subscriber to the control
plane whatever its destination (DH6-473, ADR 0042's amendment of
2026-12-14), because a Renew routed past the relay was answered by
the server and the session ended at the expiry of a lease its client
had renewed. The relay then discarded the message: rfc9915 16 says
"Relay agents SHOULD NOT accept unicast messages from clients"
(DH6-223), and argues that this does no harm since the client "will
eventually switch back to sending multicast messages (such as after
the lease's rebinding time is reached or the client is rebooted)".

That holds for a Renew, at the cost of the time from T1 to T2. It
does not hold for a Release: the client has left and sends nothing
more. Measured on tests/14 on 2026-12-29 (osvbng #806): four unicast
Releases of four discarded, on IPoE as `unicast client message` and
inside a PPPoE session as `source is not the peer's link-local`; the
server logged no RELEASE, and the session, its address and its
accounting stayed for the 180 s the lease had left.

## Decision

**Under RELAY, a Request, Renew, Release or Decline whose destination
is one of the circuit's own DHCPv6 servers is forwarded as a multicast
one is**: to every server of the circuit, in our Relay-forward with
its options. Its Reply is delivered as any other. This departs from
rfc9915 16's SHOULD NOT for those four messages and that destination,
and nothing else:

1. A unicast Solicit, Confirm, Rebind or Information-request is
   discarded, as rfc8415 16 had a server discard them and rfc9915 16
   has every unicast message.
2. A unicast message to any other address is discarded. The relay
   speaks for the servers it was given and no others.
3. Under PROXY and SERVER nothing changes. A proxied client is never
   sent the option (ADR 0040 point 10 removes it), and a client that
   unicasts to us all the same is not accepted (DH6-222).
4. On IPoE the peer-address is the datagram's source, the leased
   address, as 19.1.1 has it, and the Reply returns there. The
   session's IPv6 next hop stays the link-local it was bound with: a
   source that is not link-local does not replace it.
5. Inside a PPPoE or an L2TP session the source need not be the
   peer's link-local for this message. The session it arrived in
   names the peer, a PPP link having one, and the relay speaks of
   that peer by its link-local in the peer-address and for the Reply,
   as it does for every other message of the link.

The user plane's rule is unchanged: a subscriber's DHCPv6 is the
control plane's whatever its destination.

## Consequences

- A Release sent by unicast ends the session when it is sent and the
  server frees the lease. A Renew sent by unicast is answered at T1.
- The server receives through the relay what its client meant to send
  past it, with the Interface-Id and the other relay options it would
  otherwise have missed, which is what rfc8415 21.12 warned a server
  using the option gives up.
- A client behind a PPP link receives the Reply at its link-local
  though it spoke from its leased address.
- An operator whose server sends the option needs to change nothing.

## Alternatives considered

- **Keep discarding, and document it:** conforms to the letter of
  rfc9915 16, and leaves a released subscriber's session, address and
  accounting standing for up to a lease's valid lifetime. The RFC's
  reason for the rule does not cover a Release.
- **Remove the Server Unicast option from what a relayed client is
  sent:** the client would never unicast, but a relay "MUST NOT modify"
  the message it relays (19.2); PROXY, which is a server to its
  client, does remove it.
- **Route the message to the server past the relay:** the server
  would act and the control plane would not know. That is the defect
  DH6-473 closed.
- **Forward to the addressed server alone:** a multicast message goes
  to every server and each ignores what names another (16); one path
  for both keeps the relay's per-server accounting and its records
  the same.
