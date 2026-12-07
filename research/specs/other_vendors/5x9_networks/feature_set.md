# 5x9 Networks Feature Set

## Access and Layer 2 Protocols

- PPPoE (RFC 1332, RFC 1334, RFC 1661, RFC 2516, RFC 5072)
- Ethernet
- IEEE 802.1Q VLAN
- IEEE 802.1ad QinQ
- LACP (IEEE 802.3ad)
- MPLS (RFC 3031)
- EVPN (RFC 7209), MPLS-based EVPN (RFC 7432), and VXLAN-based EVPN (RFC 8365)
- L2TP LAC (RFC 2661)
- L2TP LNS (RFC 2661)

## Subscriber Management

- RADIUS authentication and accounting (RFC 2865, RFC 2866)
- PAP and CHAP (RFC 1334, RFC 1994)
- IPv4 and IPv6 PPPoE termination, single-stack and dual-stack
- IPv4 and IPv6 IPoE termination, single-stack and dual-stack
- IPv4 support (RFC 791, RFC 1812)
- IPv6 support (RFC 2460, RFC 8200)
- PPPoE Intermediate Agent string
- Session rate limiting
- MRU (maximum receive unit)
- Local and RADIUS IP address assignment
- Framed-IP and Framed-Route via RADIUS (RFC 2865)
- Session timeout
- CoA for ACL, QoS, and disconnect (RFC 3576)
- QoS: multi-level, 8 classes, policing and shaping, classification and marking, multiple scheduling algorithms (RFC 2697, RFC 2698, RFC 4115)
- L3VPN (RFC 4364)
- 6PE (RFC 4798)
- 6VPE (RFC 4659)
- Carrier-grade NAT (CGN) with ICMP, FTP, SIP, and PPTP ALGs

## IP Routing

- RIP v1 and v2 (RFC 1058, RFC 2080, RFC 2082, RFC 2453)
- OSPF v2 and v3 (RFC 2328, RFC 2370, RFC 5340)
- OSPF segment routing (RFC 8665)
- IS-IS (ISO 10589:2002, RFC 1195, RFC 5308)
- IS-IS segment routing (RFC 8667)
- BGP (including RFC 1771, RFC 4271, RFC 4760, and related RFCs)
- LDP (RFC 5036, RFC 5561, RFC 6720, RFC 7552)
- BFD (RFC 5880, RFC 5881, RFC 5883)
- ECMP
- Path MTU Discovery (RFC 1191)

## Security

- uRPF (Unicast Reverse Path Forwarding)
- DAD (Duplicate Address Detection)
- ACLs (access lists)

## Management

- Zero-touch provisioning via vDashboard (vDB)
- User statistics
- System element statistics
- System statistics
- NTP (RFC 5905)
- Lawful intercept
- SNMP v1, v2, and v3
- SNMP traps
- TACACS+ for vDB authentication and accounting
- ISSU (in-service software upgrade)
- REST API
- NETCONF/YANG

## System Features

- vBF adaptive PADO delay
- vBF adaptive DHCP offer delay
- vBF open for new PPPoE/IPoE sessions
- Maximum subscribers per vBF
- Multiple vBF L2 and L3 interfaces
- Smart vBF stop
- Automated forwarding plane elasticity
- Automated forwarding plane IP addressing
- PPPoE/IPoE session affinity to a vBF instance
