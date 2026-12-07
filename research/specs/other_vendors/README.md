# Other Vendor Feature Summary

This summary compares the normalized vendor feature sets in this directory:

- [5x9 Networks](5x9_networks/feature_set.md)
- [6WIND](6wind/feature_set.md)
- [netElastic](netelastic/feature_set.md)
- [RtBrick](rtbrick/feature_set.md)

The comparison is based only on the feature claims captured in those files.
"Unique" means a feature is explicitly present in only one of these four
documents; it does not prove the other vendors cannot support it.

## Common Features

All four vendors present themselves as broad BNG or edge-router platforms rather
than single-purpose access servers. The strongest common feature groups are:

- Subscriber access with PPPoE, IPoE/DHCP, L2TP in at least one role, IPv4, IPv6, and dual-stack subscribers
- RADIUS-based subscriber authentication or AAA
- VLAN-aware access, including IEEE 802.1Q and QinQ-style subscriber handoff models
- QoS and policy enforcement with classification, policing, shaping, scheduling, or per-subscriber controls
- Core routing protocols, including BGP, OSPF, IS-IS, MPLS, IPv4, and IPv6
- VRF, L3VPN, or L3VRF-style routing separation
- NAT, CGNAT, or NAT444 capability
- ACL, filtering, uRPF, or control-plane security features
- Lawful intercept support
- SNMP management, plus some form of programmable or model-driven management interface

## Shared But Not Universal Claims

These appear across multiple vendors, but are not explicitly claimed by all
four source documents:

- Segment routing: 5x9 Networks, 6WIND, and RtBrick explicitly call out segment routing; netElastic does not in the captured feature list.
- EVPN and L2VPN: 5x9 Networks and RtBrick explicitly call out EVPN; netElastic lists VPWS and VXLAN; 6WIND lists VXLAN but not EVPN in this source.
- Multicast: 6WIND, netElastic, and RtBrick list IGMP/PIM/MVPN-style multicast features; 5x9 Networks does not explicitly list multicast.
- LDP: 5x9 Networks, netElastic, and RtBrick explicitly list LDP; 6WIND lists MPLS but does not explicitly list LDP.
- BGP RPKI or FlowSpec: 6WIND and RtBrick explicitly list these capabilities.
- IPFIX, NetFlow, or sFlow telemetry: 6WIND, netElastic, and RtBrick list at least one of these; 5x9 Networks does not in this source.
- GUI or lifecycle management: 5x9 Networks, netElastic, and RtBrick list productized GUI, dashboard, lifecycle, or provisioning workflows; 6WIND focuses on CLI, NETCONF/YANG, telemetry, and SNMP.
- High availability: netElastic and RtBrick describe hot standby or PADO-delay redundancy; 5x9 Networks lists vBF session placement and automated forwarding-plane elasticity; 6WIND does not explicitly list HA behavior in this source.
- Concrete scale or system sizing: netElastic provides performance and scale capacities; 6WIND provides minimum CPU/vCPU requirements and supported processor families.

## Unique Feature Claims

### 5x9 Networks

- vBF adaptive PADO delay and DHCP offer delay
- vBF open/stop controls for PPPoE and IPoE session acceptance
- Maximum subscribers per vBF
- PPPoE/IPoE session affinity to a vBF instance
- Automated forwarding-plane elasticity and forwarding-plane IP addressing
- 6VPE, explicitly listed in this source
- BFD, explicitly listed in this source
- DAD, explicitly called out as a security feature
- ISSU, listed directly in the captured management feature set

### 6WIND

- TWAMP
- mGRE, explicitly listed alongside GRE
- Ethernet bridge
- Stateful ACLs, explicitly listed alongside stateless ACLs
- YANG-based KPIs and telemetry
- NetFlow v9
- LLDP
- VLAN auto-discovery
- Broadband Forum technical report compliance list: TR-101, TR-146, TR-177, TR-178, TR-203, TR-300, TR-345, TR-459.2, and TR-459.3
- Processor requirements covering Intel Xeon, Intel Atom, Ampere Altra, and Graviton2, with a 2 CPU/vCPU core minimum

### netElastic

- Bare-metal, VM, OpenStack/RHOSP, DPDK, DDP NIC, PCI passthrough, SR-IOV, and VirtIO deployment options
- QinQinQ triple tagging
- VRRP and control-plane hot standby
- Packet capture
- Detailed CGNAT modes: dynamic, PBA, deterministic, full-cone, symmetric, EIM, EIF, session max/expiry control, and NAT fragmentation protection
- Web authentication, HTTP/HTTPS redirect, captive portal, and walled garden
- PWHT, explicitly listed with VPWS in the BNG subscriber feature set
- Explicit scale claims: 5M IPv4 RIB/FIB, 200K IPv6 routes, 12M NAT sessions, greater than 1000 subscriber connects per second, and approximately 10 Gbps per CPU core
- Cisco-style or Juniper-style CLI syntax

### RtBrick

- RBFS container model on Ubuntu 22.04 LTS with Open Network Linux host OS
- Specific validated white-box hardware and network roles for Edgecore and UfiSpace platforms
- L2BSA and L3BSA wholesale access models
- A10-NSP interface for subscriber wholesale
- L3BSA over L2TPv2 with LAC-only behavior and multiple LNS server support
- Rich MP-BGP family list, including VPNv4, VPNv6, IPv4-LU, IPv6-LU, MVPN, EVPN-VPWS, L2VPN, and FlowSpec
- TCP MD5/TCP AO support for BGP and LDP, plus GTSM
- OpsD model-based operational commands
- RBMS management system with inventory, image lifecycle, metrics, configuration store/templates, logs/events, and Auto DNS provisioning
- Detailed licensing model split between per-switch routing instances and a network-wide subscriber license

## Features That Seem Vendor Specific

These are not just generic networking capabilities; they look tied to a
specific vendor implementation, product name, operational model, compliance
positioning, or licensing structure.

| Vendor | Vendor-specific items |
|--------|-----------------------|
| 5x9 Networks | vBF, vDashboard/vDB, Smart vBF stop, vBF session affinity, automated forwarding-plane elasticity |
| 6WIND | 6WIND vBNG packaging, YANG-based KPI/telemetry positioning, Broadband Forum TR compliance list, Intel/Arm processor support statement |
| netElastic | netVision Manager, virtual-router packaging, Cisco-style or Juniper-style CLI positioning, explicit CGNAT and BNG feature-license gating |
| RtBrick | RBFS, RBMS, OpsD, A10-NSP wholesale interface, Edgecore/UfiSpace role mapping, per-switch plus network-wide BNG license model |

## Takeaways

- The baseline competitive feature set is broad: PPPoE/IPoE, RADIUS, dual-stack, VLAN/QinQ, QoS, BGP/OSPF/IS-IS/MPLS, NAT/CGNAT, lawful intercept, SNMP, and programmable management.
- Differentiation is mostly in packaging, automation, HA model, hardware model, wholesale access model, CGNAT depth, compliance claims, telemetry, and measurable scale claims.
- netElastic publishes the clearest performance, deployment-shape, and CGNAT-mode claims in this captured material.
- RtBrick publishes the deepest routing-control, white-box hardware, wholesale access, and lifecycle-management detail.
- 5x9 Networks publishes the most explicit forwarding-plane elasticity and vBF session-placement language.
- 6WIND publishes strong standards-oriented routing, telemetry, Broadband Forum compliance, and processor/platform requirement details.
