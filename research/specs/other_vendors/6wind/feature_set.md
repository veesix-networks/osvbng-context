# 6WIND Feature Set

Source: 6WIND vBNG datasheet.

## IP Networking

- Dual-stack IPv4/IPv6
- IPv6 auto-configuration
- Multitenancy with VRF/L3VRF
- IPv4 and IPv6 tunneling
- IPv4 and IPv6 filtering
- Network address translation
- Multicast with PIM-SM, PIM-SSM, and IGMP

## Routing

- BGP4, BGP4+, and BGP RPKI
- IS-IS, OSPFv2, and OSPFv3
- RIPv1, RIPv2, and RIPng
- Static routes and path monitoring
- BGP multipath with ECMP
- Policy-based routing (PBR)
- MPLS
- Segment Routing (SR)

## Quality of Service

- Rate limiting per interface
- Rate limiting per VRF
- Hierarchical QoS (H-QoS)
- Class-based QoS
- Classification using ToS, IP, DSCP, and CoS
- Shaping and policing
- Scheduling with PQ and PB-DWRR

## IP Services

- DHCP server, client, and relay
- DNS client and proxy
- NTP
- TWAMP

## Layer 2 and Encapsulations

- GRE and mGRE
- VLAN with IEEE 802.1Q and QinQ
- VXLAN
- LAG with IEEE 802.3ad and LACP
- Ethernet bridge

## Security

- Stateless and stateful ACLs
- uRPF
- Control plane protection
- BGP FlowSpec for IPv4 and IPv6

## Management and Monitoring

- SSHv2
- CLI
- NETCONF/YANG
- SNMP
- YANG-based KPIs and telemetry
- RBAC with AAA
- Syslog
- LLDP (IEEE 802.1AB)
- sFlow
- IPFIX and NetFlow v9

## Subscriber Management

- PPPoE and IPoE support
- L2TP LNS support
- VLAN auto-discovery
- Compliance with Broadband Forum technical reports TR-101, TR-146, TR-177, TR-178, TR-203, TR-300, TR-345, TR-459.2, and TR-459.3
- RADIUS authentication
- Subscriber identification
- Dynamic policy management
- DHCP and DHCPv6 support
- Per-subscriber policing, classification, and queuing
- Lawful intercept

## System Requirements

- Single-socket or multi-socket Intel Xeon and Atom processors
- Arm-based processors, including Ampere Altra and Graviton2
- Minimum 2 CPU/vCPU cores: one for control plane and one for data plane
