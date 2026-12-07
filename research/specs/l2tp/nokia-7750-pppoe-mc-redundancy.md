# Nokia 7750 SR — PPPoE MC Redundancy

> Source: https://infocenter.nokia.com/public/7750SR225R1A/index.jsp?topic=%2Fcom.nokia.Triple_Play_Service_Delivery_Architecture_Guide%2Fpppoe_mc_redund-d1060e15371.html
> Vendor: Nokia 7750 SR (Triple Play Service Delivery Architecture Guide, Release 22.5.R1)
> Fetched: 2026-05-15

This document collects the PPPoE MC Redundancy parent page and the nine sibling
pages it links to. The L2TP-specific failover behavior in this redundancy model
is also covered in `nokia-sr-l2tp.md` ("Non-hitless multichassis LAC resiliency")
— this file focuses on the PPPoE+SRRP+MCS substrate that the L2TP LAC redundancy
rides on.

## Architecture summary (Veesix gloss)

- **Active/standby** between two BNG nodes (SRRP is two-node-only — that is
  Nokia's hard limit for this feature).
- **Failure trigger** detected via SRRP (the access-side gateway redundancy
  protocol, VRRP-derived but subscriber-aware) and/or MC-LAG (link bundle
  active/standby).
- **State sync** via **Multi-Chassis Synchronization (MCS)** protocol —
  separate protocol from SRRP. PPPoE and IPoE can be sync'd independently
  (`sub-mgmt [ipoe | pppoe]` knob).
- **Downstream traffic on the standby node** is shunted to the active over a
  **redundant interface** (one Layer-3 link between the chassis) to keep both
  directions on the active for QoS and accounting purposes. SRRP-aware routing
  (advertising /32 subscribers or per-SRRP subnet announcements) is the
  alternative to avoid the shunt.
- **L2TP tunnel state is NOT preserved** across the chassis pair for the
  LAC role. See `nokia-sr-l2tp.md` "Non-hitless multichassis LAC resiliency":
  - **Access failure:** old node sends CDN to LNS (terminates session); new
    node sends PADT to clients; sessions restart on the new node + a new or
    existing tunnel.
  - **Node failure:** no CDN goes to the LNS (no state preserved); LNS holds
    stale sessions until Hello timeout; "the LNS must maintain double the
    amount of failed sessions (stale ones plus the new ones)"; IP addresses
    may be temporarily unavailable until the stale sessions age out.
- **No RFC 4951 dependency** stated. The recovery is application-layer:
  clients (PPPoE) restart, LAC restarts the L2TP tunnel.

---

## Parent page: PPPoE MC redundancy

This feature minimizes the downtime for PPPoE clients in an ESM environment
when a single node fails.

It is not necessary that an entire BNG fails before it triggers the corrective
action. The solution described in this section includes protection against
interfaces and line card failures within the BNG. The redundant (protective)
entity, however, does not reside within the same BNG on which the failure
occurs but instead it is on a separate BNG node.

The PPPoE MC Redundancy is based on SRRP and MC-LAG because SRRP is already
established in ESM providing IPoE MC Redundancy. With some modifications, SRRP
approach is adopted to PPPoE deployments.

Sub-topics on this page:

- SRRP considerations for PPPoE
- State synchronization
- Traffic control and redundant interface
- MSAP considerations
- Unnumbered interface support
- Compatibility with MC-LAG
- IPv6 support
- Considerations with local DHCP server
- Redundant interface considerations

---

## SRRP considerations for PPPoE

SRRP is based on VRRP whose purpose is to provide a default gateway redundancy
for clients sharing the transport medium such as Ethernet. IPoE would be a
typical example of this where IPoE clients use a virtual IP and MAC address
that is shared between two default gateway nodes in an active or standby
configuration. SRRP supports only two nodes in a cluster but VRRP allows
multiple nodes to be configured in a cluster with a priority that determines
which node assumes the master state. Although it is mandatory for the correct
operation of IPoE clients that the same SRRP IP address is shared between the
two BNG nodes providing redundancy, having the same SRRP IP address is not
necessary for the operation of SRRP itself. In other words, SRRP itself
(Master or Backup states) works with different SRRP IP addresses on each node.
Same is valid for MAC addressing. It is possible by configuration that the
redundant BNG nodes use different IP/MAC addresses on a pair of SRRP instances.

Upon a switchover, a gratuitous ARP is sent from a newly selected active node
so that each IPoE client can update the ARP table, if the MAC address has
indeed changed (it does not have to). More importantly, if a Layer 2
aggregation network is in place between the BNG and the IPoE client, all
intermediate Layer 2 devices must update their port-to-mac mappings (Layer 2
FDB). The above described process ensures correct packet addressing on the
IPoE client side as well as the correct forwarding path through Layer 2
aggregation network to the newly activated BNG.

When considering PPPoE in conjunction with SRRP, keep in mind that PPP
protocol is adopted for the Ethernet (shared medium) by enabling an extra
Ethernet related layer in PPP that allows sharing of point-to-point sessions
over Ethernet. The result is a PPPoE protocol designed to 'tunnel' each PPP
session over Ethernet.

PPPoE is not aware of ARP and it does not react to gratuitous ARP packets
sent by a newly active BNG. The destination MAC address that PPPoE clients
use when sending traffic is determined not by ARP but by the PPPoE Discovery
phase at the beginning of the session establishment. This originally
discovered destination MAC is used throughout the lifetime of the session.
This has a couple of consequences:

1. If SRRP is used for PPPoE then the 'SRRP' MAC address between the
   redundant BNG nodes **must** be shared. It is not allowed to use a unique
   SRRP MAC per BNG (as it can for IPoE). Every PADx conversation is based on
   the SRRP shared MAC address. The PADO reply must have the shared SRRP MAC
   address as the source MAC. This has a significant impact on the operation
   of MSAP in conjunction with this feature.

2. Because PPPoE sessions are not ARP aware, the only purpose of the
   gratuitous ARP would be to update the Layer 2 FDB in the aggregation
   network (not the PPPoE client destination MAC). For IPoE, the gARP is
   sent for all subnet gateway IP addresses found under the subscriber
   interface over either all SAPs (default) or top-tags only. For PPPoE, the
   gratuitous ARP is sent only for the system IP address. Configured via:

   ```
   group-interface <ip-int-name>
       srrp <id>
           one-garp-per-sap
   ```

---

## State synchronization

PPPoE sessions are synchronized between the redundant BNG nodes. The
subscriber synchronization is achieved through Multi-Chassis Synchronization
(MCS) protocol in a similar way it is performed for IPoE.

```
multi-chassis
    peer <IP@> create
        sync
            local-dhcp-server
            SRRP
            sub-mgmt [ipoe | pppoe]
            ...
            no shutdown
        exit
        no shutdown
    exit
```

Two keywords, `ipoe` and `pppoe`, enable more granular control over which type
of subscribers MCS should sync.

Subscriber synchronization is important for the following reasons:

- Forwarding of downstream traffic between the redundant BNG nodes through a
  redundant interface is an artifact of how natural routing steers traffic
  through the network.
- Subscriber instantiation on the node which did not originally create the
  subscriber session. This drastically reduces downtime during the SRRP
  switchover.
- Monitors operational aspects of the subscriber management through show
  commands.

Sub-topic: PPPoE multi-chassis synchronization model.

---

## Traffic control and redundant interface

To preserve QoS and Accounting, subscriber's traffic must flow in both
directions through the multi-chassis active BNG node.

In the upstream direction, this is always true as traffic is steered to the
active BNG (SRRP master state) by the virtue of SRRP operation.

In the downstream direction (the bulk of traffic), SRRP cannot be relied upon
to steer traffic through the active BNG. This poses a problem in the very
common environment where IP subnets are shared over multiple group interfaces
with SRRP enabled. A particular subnet is advertised to the network side from
both active and standby BNGs. Natural routing on the network side determines
which BNG receives subscriber traffic in the downstream direction. If the
standby BNG receives the traffic, it cannot simply send it to the access
network with the SRRP source MAC — that would break SRRP. Instead, the standby
BNG sends the traffic to the active BNG through a **redundant interface**.
The active BNG forwards it directly to the subscriber with the SRRP source
MAC.

This traffic shunting over the redundant interface can result in a substantial
load on the link between the two BNGs. The increase in shunted traffic can
quickly become an issue if the redundant BNG nodes are not colocated. To
minimize the shunt traffic, more granular routing information must be
presented to the network core — leading to more optimal routing where
downstream subscriber traffic is directed toward the active BNG without the
redundant interface. The disadvantage of this approach is that it fragments
the IP address space within the network core. In the extreme case where /32
(subscriber) IP addresses are advertised, the churn that /32s cause in the
core routing can be unsustainable. Routing updates in the core are then
triggered by subscribers coming on/off-line.

Optimal operation calls for the shunt traffic to be eliminated AND high IP
route aggregation on the network side. The shunt traffic stems from the fact
that routing protocols advertise subscriber subnets into the network with no
awareness of the SRRP master or backup state. To address this:

- SRRP fate-sharing
- SRRP aware routing

Traffic destined for or from the subscriber is forwarded under the condition
that the subscriber-interface is operationally UP. This applies also to
shunting of downstream subscriber traffic. It is always necessary to keep the
subscriber-interface operationally UP by configuring a dummy group interface
with `oper-up-while-empty`. This is especially true for MC-LAG which causes
the messaging SAP on the STANDBY node always to be in the INIT state.

Sub-topics: Subnet assignment and advertisement - option A / option B.

---

## MSAP considerations

Per RFC 2516 (PPPoE), the initial destination MAC address learned by the PPPoE
client does not change during the lifetime of the session. (In IPoE the MAC
can switch from physical-port MAC to SRRP MAC after DHCP, but PPPoE clients
pin the discovered MAC.)

This is ensured by indirectly referencing the grp-if under the capture SAP:

```
config>service>vpls
    sap 1/1/1:1.* capture-sap
        track-srrp 10
    sap 1/1/1:2.* capture-sap
        track-srrp 20

config>service>vprn>
    subscriber-interface <ip-int-name>
        group-interface <ip-int-name>
            sap 1/1/1:1.1
                srrp 10
                message-path 1/1/1:1.1

    group-interface <ip-int-name>
        sap 1/1/1:2.1
            srrp 20
                message-path 1/1/1:2.1
```

With this approach the grp-if is nailed during session initiation by
referencing the SRRP instance in `track-srrp` (SRRP is a group interface-wide
concept). RADIUS-returned grp-if name must match the one on which the
referenced SRRP instance runs.

A check ensures that the MAC addresses associated with the SRRP instance are
the same as the MAC address of the associated capture SAP. A log is raised if
there is a discrepancy while the grp-if is operationally UP. If there is a
MAC address change (user misconfiguration) then the existing PPPoE sessions
time out and the new sessions fail to establish until corrected.

---

## Unnumbered interface support

For unnumbered subscriber-interface support in PPPoE, the gateway IP address
that is used to send gratuitous ARP is not available. For this reason, the
system IP address is used to send gratuitous ARPs. Gratuitous ARP updates
the Layer 2 network forwarding path toward the BNG node in the upstream
direction. The system IP address is used automatically if the
subscriber-interface is unnumbered.

---

## Compatibility with MC-LAG

SRRP for PPPoE works in an environment where MC-LAG is enabled. The standby
MC-LAG link automatically puts the SRRP instance in a backup state and the
active MC-LAG link puts the SRRP instance in a master state. The SRRP
instance on the standby leg of the MC-LAG must be forced into SRRP backup
state, or any other state that forces the downstream traffic to use the
redundant interface.

(Same `oper-up-while-empty` requirement on a dummy group interface applies.)

---

## IPv6 support

Prerequisite for MC IPv6 Redundancy: synchronize PPPoEv6 and IPoEv6
subscribers between the nodes by MCS.

In PPPoE, SRRP refreshes the forwarding path (MAC addresses) in the access
aggregation network (by gratuitous ARP). SRRP ensures upstream traffic is
steered to the active BNG. Downstream, the standby BNG directs traffic to the
active BNG via a redundant-interface.

**IPv6 functionality currently relies on IPv4-based SRRP and IPv4-based
redundant-interface.** IPv4 must run on the access side and on the
redundant-interface.

All IPv6 subscriber traffic arriving on the standby in the downstream
direction is automatically shunted over the IPv4 redundant-interface to the
active node. When IPv6 traffic arrives over the redundant-interface on the
active node, it is either PPPoEv6 encapsulated or left as plain IPoEv6
before it is forwarded to the subscriber.

Upstream direction (AN → BNG):

- **PPPoEv6:** On switchover, gARPs are sent from the new active BNG on each
  VLAN. The IP address in gARP is the IPv4 gw-ip address or the system IP if
  there are unnumbered interfaces. This updates the Layer 2 network path with
  the correct SRRP MAC address.
- **IPoEv6:** IPv4-based SRRP updates the Layer 2 forwarding path on
  switchover. gARP is sent the same way as for IPoEv4. **Router Advertisements
  are not sent on switchover.** The two BNG nodes share the same virtual
  Link-Local IPv6 address. Only the active BNG advertises this LL address in
  RAs. RAs are suppressed on the standby. RAs are sent only:
  - When the client is first established
  - As a reply to Router Solicitations
  - Periodically to each client (unicast)
- **Neighbor Advertisements (NA)** for address resolution are sent only from
  the active BNG. NA carries the SRRP MAC address in the target link-layer
  option on SRRP-enabled group interfaces (on non-SRRP-enabled group
  interfaces, NAs contain the group interface MAC).
- The **LL IPv6 address and gw-mac must be the same on both nodes.** The
  IPv6 clients are unaware of the switchover and do not send NS to update
  their neighbor cache.

Syntax to configure the LL address on the subscriber interface:

```
config>service>ies | vprn>
    subscriber-interface <ip-int-name>
        ipv6
            [no] link-local-address <ipv6-address>
```

SRRP currently relies only on IPv4 routes. The connection between SRRP and
IPv4 routes is done with the subnets with gw IP addresses defined under the
subscriber-interfaces in the ESM context. This is needed so SRRP can send
gARP properly.

Supported cases for PPPoEv6 MC Redundancy:

- Unnumbered subscriber-interfaces (`config>service>subscriber-interface`)
- Numbered IPv4 subscriber-interfaces (`config>service>subscriber-interface`)
- Numbered IPv4 and IPv6 subscriber-interfaces
  (`config>service>subscriber-interface` and `config>service>sub-if>ipv6`)

**Not supported:** numbered IPv6-only subscriber-interfaces.

---

## Considerations with local DHCP server

When local DHCP server redundancy or synchronization is used (`address-range
failover local | remote`) in conjunction with PPPoE in a multi-chassis
environment, **both DHCP servers must be referenced under the corresponding
group interface on each node**. For `address-range failover access-driven`
configurations only one DHCP server must be referenced.

```
subscriber-interface <ip-int-name>
    group-interface <ip-int-name>
        dhcp
            server <local-dhcp-ip-address> <remote-dhcp-ip-address>
```

Otherwise, the PPPoE clients are not synchronized by MCS.

This is not the requirement in the IPoE environment. In IPoE it is enough that
the DHCP server points to the IP address of the local DHCP server. If the IP
lease was originally assigned by the peer DHCP server, the renewal is
automatically forwarded to the remote DHCP server. (Both DHCP servers must
have a return path back to the gi-address of the forwarder.)

---

## Redundant interface considerations

In a PPPoE dual-chassis environment **without** the redundant-interface in
place, SRRP aware routing should always be used. Otherwise, if the downstream
traffic arrives on the standby node, it is forwarded directly to the client
over the access network with the source MAC of the group interface (instead
of gw-mac). This grp-if MAC address is different from the gw-mac negotiated
during the initial PPPoE phase, and therefore this traffic is dropped by the
client. The downstream traffic must always be attracted to the active node
in the absence of redundancy.
