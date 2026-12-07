# Cisco ASR 9000 — BNG Geo Redundancy (IOS XR 7.9.x)

> Source: https://www.cisco.com/c/en/us/td/docs/routers/asr9000/software/asr9k-r7-9/bng/configuration/guide/b-bng-cg-asr9000-79x/bng-geo-redundancy.html
> Vendor: Cisco ASR 9000 (BNG Configuration Guide, IOS XR Release 7.9.x)
> Fetched: 2026-05-15

This page is the canonical Cisco reference for **geographic** BNG redundancy
(multi-site, L3-only connectivity between active and standby). The on-page
treatment of L2TP-LAC redundancy is the section that matters for the osvbng
L2TPv2 failover spec.

## Architecture summary (Veesix gloss)

- **Active/standby** between two geographically separate BNG routers, with
  **no L1 or L2 connectivity** between the chassis — only an IP/MPLS core in
  between. This is fundamentally different from Nokia 7750 SR MC redundancy
  (which assumes a redundant interface between the two chassis).
- **Subscriber Redundancy Group (SRG)** is the unit of failover. An SRG is a
  set of access-interfaces (or one access-interface). All subscribers in an
  SRG fail over as a group. SRG IDs are shared between the BNG pair.
- **Hot-standby only.** 1:1 mirroring of subscriber state from the primary to
  the subordinate BNG. The subordinate's dataplane is provisioned in hardware
  before the failover, so the switchover is sub-second.
- **State synced over the BNG sync infrastructure** (Cisco's term):
  - subscriber session state (PPPoE, IPoE, IPv4/IPv6/dual-stack)
  - L2TP tunnel attributes and negotiated parameters
  - L2TP session state
  - CoA / service-logon updates dynamically as they happen
- **PPPoE LAC geo redundancy is supported only with MC-LAG-based access
  networks (active-standby) and an RFC 4951 compliant LNS.** This is stated
  in two separate places in the doc.
- **Per-SRG L2TP source IP** (`l2tp-source-ip <ipv4-address>`) so each SRG
  gets its own tunnel even when terminating on the same LNS. Without this,
  multiple SRGs would collide on tunnel selection.
- **Switchover behavior (LAC role):**
  1. Routing converges; the subordinate (BNG2) advertises its loopback to the
     LNS.
  2. Sessions/tunnels already provisioned in the subordinate's data plane
     seamlessly take over.
  3. The L2TP control plane on the subordinate places the tunnel in
     **re-sync state to recover the tunnel sequence number (Ns and Nr)**.
     Only control messages are queued during the re-sync.
  4. After tunnel recovery, the LAC gets the sequence numbers from the LNS.
  5. Existing tunnels and sessions are NOT lost.
  6. Signalling for new sessions resumes; the queued requests get processed.
  7. Unestablished sessions are cleared.
  8. **From the LNS's perspective, the switchover looks like a convergence
     event where the tunnel has flapped.**

This is the canonical example of the Cisco model: stateful primary→standby
sync **plus** RFC 4951 tunnel-recovery handshake on the wire.

---

## Geo Redundancy Overview

To provide redundancy for subscriber sessions, BNG supports Geographical
Redundancy across multiple BNGs, without having any L1 or L2 connectivity
between them. The BNG routers may be located in multiple geographical
locations, and they have L3 connectivity over a shared core network through
IP or MPLS routing.

Geo redundancy is supported for IPoE DHCP-triggered (IPv4, IPv6 and dual-stack)
sessions and PPPoE (PTA and LAC) sessions.

**Note:** PPPoE LAC geo redundancy is supported only with Multi-chassis Link
Aggregation (MC-LAG) based access networks (active-standby mode) and **RFC4951
compliant L2TP Network Server (LNS)**.

The redundancy pairing between BNG routers works by synchronizing the state
from the primary (active) to the subordinate (backup).

Geo redundancy works in conjunction with any of the access technologies. The
CPEs are agnostic to redundancy; they see only one BNG or gateway. The access
nodes are dual or multi-homed for redundancy using a variety of technologies:
MC-LAG, dual-homed (MST-AG), Ring (MST-AG or G.8032), xSTP, seamless MPLS
pseudowires.

### Subscriber Redundancy Group (SRG)

Geo redundancy for subscribers is delivered by transferring the relevant
session state from primary BNG to subordinate BNG which can then help in
failover (FO) or planned switchover (SO) of sessions from one BNG to another.
Subscriber Redundancy Group (SRG) — a set of access-interfaces (or a single
access-interface) — is introduced in BNG, and all subscribers in an SRG would
FO or SO as a group.

SRG has two modes of operation:

- Hot-standby
- Warm-standby

**Currently BNG geo redundancy supports only the hot-standby subordinate
mode.** This is achieved by a 1:1 mirroring of subscriber session state from
the primary to the subordinate where the entire provisioning is done before
the FO or SO. The sessions provisioned on the subordinate are in sync with
the set up on the primary. Because the data plane is already set up for
sub-second traffic impact, there is minimal action on switchover, suitable
for subscribers requiring high SLA. With appropriate capacity planning,
sessions can be distributed across multiple BNGs to achieve an M:N model.
The primary-subordinate terminology is always in the context of a specific
SRG; not for the BNG device as a whole.

#### SRG Virtual MAC (vMAC)

For seamless switchover between two BNGs, the L2-connected CPE devices must
not detect change in gateway MAC and IPv4/IPv6 addresses. The access
technology like MC-LAG uses the same MAC on both BNGs with active-standby
roles, providing seamless switchover. Where MAC sharing is not provided by
the access technology (MST-AG, G.8032), the BNG SRG virtual MAC (vMAC) is
used. vMAC is configured as global MAC prefix or per SRG. This integrates
with BNG's dynamic primary/subordinate role negotiation; additional protocols
like VRRP or HSRP are not needed. vMAC (and its derived IPv6 link-local
address) is used for control protocol exchanges (ARP, ND, DHCP, PPPoE, etc.)
and data traffic for subscriber sessions only. The real port MAC remains
available for Ethernet protocols (E-OAM, xSTP, G.8032, etc.) used by the SRG
for failure detection, recovery and MAC Flush.

---

## Supported Features in BNG Geo Redundancy

**Access topologies supported:**

- SRG active-active mode without any access protocol.
- MC-LAG topology (recommended only for IPv4 BNG sessions).
- Dual-home bundle interfaces with SRG vMAC using CFM or EFD fault detection
  and MST-AG for blocking.
- Ring bundle interfaces with SRG vMAC using CFM or EFD fault detection and
  MST-AG for blocking.
- Other access topologies and design variations may also be used.

**Base geo redundancy features supported:**

- RP subscribers
- LC subscribers (only for dual-stack IPoE sessions with BNG as DHCPv4/v6
  proxy). **No PPPoE supported on LC.**
- Multiple SRG groups to different peer routers.
- Setting up peering statically through IPv4 or IPv6 TCP sessions.
- Hot-standby mode for subordinate (subscribers provisioned in hardware on
  the subordinate as they are synchronized).
- Dynamic role negotiation between peers.
- Manual SRG switchover through CLI.
- Dynamic failure detection using object tracking (link up/down, route, IPSLA).
- Hold timer for dynamic switchover or switchback.
- Protocol bindings synchronized to subordinate; AAA authorization for
  subscriber profile download performed by subordinate.
- Full BNG scale support (half the scale number with redundancy).
- G.8032 (dual-home and ring) access technologies.
- **PPPoE LAC geo redundancy only with MC-LAG-based access (active-standby)
  and RFC 4951 compliant LNS.**

---

## Session Sync

Once the session is up on the primary node, the entire session information
gets synced to the subordinate node. This includes dynamic synchronization of
updates such as CoA or service logon. Applicable from Cisco IOS XR Software
Release R5.3.1 and later.

---

## RADIUS-PCRF Integration

The backend PCRF system must send CoA messages to both primary and
subordinate nodes. The message can be sent to the subordinate at the same
time as it is sent to the primary, or after the subordinate takes over and
sends the Accounting START message.

From IOS XR Release R5.3.1 and later, the backend PCRF needs to send CoA
only to the primary node.

---

## Geo Redundancy for PPPoE Sessions

BNG supports geo redundancy for PPPoE-PPP Termination and Aggregation
(PPPoE-PTA) and PPPoE-L2TP Access Concentrator (PPPoE-LAC) sessions.

### PPPoE-PTA Geo Redundancy

Geo redundancy behavior for PPPoE-PTA sessions remains the same as for basic
geo redundancy, except that the keepalives are disabled on the subordinate
BNG node. The keepalives are sent only after the subordinate switches its
role to primary.

### PPPoE-LAC Geo Redundancy

For a PPPoE-LAC geo redundancy setup, the SRG is formed by grouping together
the access-links on which LAC sessions are to arrive (co-exists with PTA).
To enable SRG-level redundancy switchover, **tunnels for each SRG for each
LNS must be set up**. L2TP ensures that sessions belonging to different SRGs
do not share the same tunnel even if they are going to the same LNS. **The
tunnel is set up on both primary and subordinate nodes. By default, the
tunnel is down on the subordinate and gets activated upon switchover.** The
BNG sync handles both tunnel and session-state sync from the primary to the
subordinate. **The L2TP tunnel attributes and negotiated parameters are also
synchronized through the BNG sync.**

Configure the source IP used for the L2TP tunnel for subscribers in an SRG
group:

```
l2tp-source-ip ipv4-address
```

This ensures there is a separate tunnel from each SRG group, even when
terminating on the same LNS.

### PPPoE-LAC Session Switchover

During switchover, the tunnel endpoint switches from the primary (BNG1) to
the subordinate (BNG2) node as soon as the routing converges, and advertises
the loopback address of the subordinate (BNG2) to the LNS. The sessions and
tunnels that are already provisioned on the data path on the subordinate
(BNG2) then seamlessly take over.

**The L2TP control plane on the subordinate (BNG2) places the tunnel in
re-sync state to recover the tunnel sequence number (Ns and Nr) during which
only control messages are queued up for further processing. After the tunnel
recovery, the LAC gets the sequence number from the LNS.**

The existing tunnels or sessions are not lost as the subordinate (BNG2) takes
over. The signaling for the new session resumes and the queued requests also
get processed. The unestablished sessions are then cleared off. **For LNS,
this switchover appears to be a convergence event where the tunnel has
flapped.**

(This is the RFC 4951 tunnel-recovery handshake in action: SCCRQ with the
Tunnel Recovery AVP, followed by FSQ/FSR session-state resync. The Cisco doc
doesn't name the AVPs but the requirement that the LNS be "RFC 4951
compliant" makes this explicit.)
