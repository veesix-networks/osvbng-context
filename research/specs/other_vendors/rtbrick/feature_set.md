# RtBrick Feature Set

Some listed features may be roadmap items; verify current availability with the vendor.

## Platform

- RBFS LXC container based on Ubuntu 22.04 LTS with Open Network Linux (ONL) host OS

### Supported Hardware

- Edgecore CSR320: L2 wholesale leaf
- Edgecore CSR440: multiservice edge router
- Edgecore AGR400: spine
- Edgecore AGR420: multiservice edge router or leaf
- UfiSpace S9500-22XST: L2 wholesale leaf
- UfiSpace S9510-28DC: multiservice edge router
- UfiSpace S9600-32X: spine
- UfiSpace S9600-72XC: multiservice edge router or leaf
- UfiSpace S9600-102XC: multiservice edge router or leaf

## Access Protocols

- General: PPPoE, IPoE, L2BSA, L3BSA, coexistence of different subscriber types, multiple subscriber profiles, RADIUS AAA, dual-stack IPv4/IPv6, double-tagged, single-tagged, and untagged interfaces, local or remote authentication, local or remote address allocation, chained address pools, Ascend data filters, multiple RADIUS servers, Change of Authorization (CoA), volume-based and time-based accounting, and access line attributes
- PPPoE: LCP, IPCP, IP6CP, DHCPv6 for IPv6 support, multiple address support with Framed-Address, framed-IPv6-prefix/IA-NA, delegated-IPv6-Prefix/IA-PD, N:1 and 1:1 VLAN support, and PADO delay-based redundancy
  - RFCs: RFC 1332, RFC 1334, RFC 1516, RFC 1661, RFC 5072, RFC 4679, RFC 6320
- IPoE: DHCP server, DHCPv6 server, DHCPv4/v6 relay, 1:1 hot-standby redundancy, multiple address support with Framed-Address, framed-IPv6-prefix/IA-NA, Framed-Route, Framed-v6-Route, delegated-IPv6-Prefix/IA-PD, N:1 and 1:1 VLAN support
  - RFCs: RFC 951, RFC 1542, RFC 2131, RFC 2132, RFC 3046, RFC 8415
- RADIUS: rich set of VSAs in addition to standard attributes, session counters, traffic class counters, and redundant servers
  - RFCs and drafts: RFC 2865, RFC 2869, RFC 3162, RFC 2866, RFC 4372, RFC 4679, RFC 6320, draft-lihawi-ancp-protocol-access-extension-04
- Lawful intercept: support for PPPoE, IPoE, RBAC security, and direction selection
- HQoS: multi-level policing, classification with behavioral aggregate, multifield, IPv4/IPv6, Ethernet, and MPLS matching, remarking, queuing, shaping, multi-level hierarchical scheduling, header compensation, priority propagation, and a programming model that supports full underlying chipset capability
- L3BSA (L2TPv2): LAC only with multiple LNS server support
  - RFCs: RFC 2661, RFC 5515, RFC 2868, RFC 3145
- L2BSA: A10-NSP interface for subscriber wholesale

## Routing and MPLS

- BGP: MP-BGP with IPv4, IPv6, VPNv4, VPNv6, IPv4-LU, IPv6-LU, 6PE, MVPN, EVPN-VPWS, L2VPN, and FlowSpec address families; L3VPN; segment routing; Enhanced Route Refresh; authentication with TCP MD5 and TCP AO; route reflection; multipath; AddPath; 4-byte ASNs; BGP Capability Advertisement; normal, extended, and large communities; revised error handling; route policy; RIB-in visibility; hostname capability; and segment routing underlay
  - RFCs and drafts: RFC 1997, RFC 2385, RFC 2545, RFC 2918, RFC 3107, RFC 4271, RFC 4360, RFC 4364, RFC 4456, RFC 4486, RFC 4659, RFC 4760, RFC 4798, RFC 4893, RFC 5492, RFC 5549, RFC 6513, RFC 6608, RFC 6793, RFC 7313, RFC 7606, RFC 7911, RFC 8092, RFC 8669, draft-walton-bgp-hostname-capability-02, draft-kumar-idr-link-local-nexthop-02
- L3VPN: IPv4 and IPv6 overlay, IPv4 and IPv6 underlay, route policy, multicast, BGP, OSPFv2, static, and PIM as PE-CE protocols
  - RFCs: RFC 4364, RFC 6513
- OSPFv2 and OSPFv3: refresh and flooding reduction, route policy, segment routing, loop prevention in L3VPN, multi-area adjacency, and Opaque LSA
  - RFCs and drafts: RFC 2328, RFC 3137, RFC 3509, RFC 4136, RFC 4576, RFC 4577, RFC 5185, RFC 5250, draft-ietf-ospf-segment-routing-extensions-24
- IS-IS: IPv4 and IPv6, transient blackhole avoidance, route policy, segment routing, hostname exchange support, cryptographic authentication, restart signaling, extended IPv4 and IPv6 reachability, PoI TLV support, flood filtering, and segment routing underlay
  - RFCs and drafts: RFC 1195, RFC 3277, RFC 5301, RFC 5302, RFC 5303, RFC 5304, RFC 5306, RFC 5308, RFC 6232, RFC 7775, RFC 7794, ietf-isis-segment-routing-09
- MPLS: LDP and segment routing using IS-IS, OSPFv2/v3, or BGP
- LDP: authentication with TCP MD5 and TCP AO, IPv4/IPv6 support, Targeted LDP, and route policy
  - RFCs: RFC 5036
- Control plane security and telemetry: control plane policing, BGP FlowSpec, sFlow, BGP RPKI router, TCP MD5/AO support for BGP and LDP, BGP security, and GTSM
  - RFCs and references: RFC 5036, RFC 8955, RFC 8210, RFC 5925, RFC 5082, sflow.org/sflow_version_5.txt

## Multicast

- PIM
- MVPN
- IGMP v2 and v3
- RFCs: RFC 2236, RFC 3376, RFC 4609, RFC 3569, RFC 6513

## Layer 2 Protocols

- L2VPN: EVPN-VPWS, BGP-signaled L2VPN, static Ethernet pseudowire (L2X) local and remote, ingress VLAN operations, unidirectional and bidirectional services, QoS support, and incoming traffic matching
- RFCs and drafts: RFC 8214, RFC 6624, draft-ietf-l2vpn-vpls-bgp-02

## CGNAT

- NAT444

## Management and User Interface

- CLI
- RBFS REST API with authenticated access and fine-grained control
- RESTCONF with abstracted model-based configuration
- OpsD with abstracted model-based operational commands
- SNMPv2c and SNMPv3
- RBMS (RtBrick Management System) GUI-based access and control
- Device inventory management
- Image lifecycle management
- Metric sampling and monitoring
- Configuration store and template engine
- Zero-touch provisioning
- Log and event management
- Auto DNS provisioning

## Licensing and Support

- RtBrick BNG software is offered as a routing instance required per physical switch plus a network-wide BNG license based on total subscribers.
- The per-switch license varies by switch type and hardware, including switches that use Broadcom Q2A or Q2C chips.
- The network-wide BNG license varies by required feature set.
- Instance-based licenses are perpetual and linked to the purchased hardware.
- Network-wide licenses are perpetual and migratable as the network grows.
- Service and upgradability licenses are purchased separately for annual, 3-year, or 5-year terms.
- Service licenses include maintenance support for existing deployments and release updates within the same functional release.
- Subscription pricing is available with support and upgrades included.
