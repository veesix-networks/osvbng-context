# netElastic Feature Set

## Virtual Router

### Layer 3 and Layer 3 Tunnel Protocols

- BGP v4, BGP4+, and MP-BGP
- 5M route RIB/FIB
- OSPF v2 and v3
- IS-IS and IS-ISv6
- 6PE
- IPv4 and IPv6
- Policy-based routing
- GRE
- VRF

### Layer 2 and Layer 2 Tunnel Protocols

- VLAN (IEEE 802.1Q)
- QinQ (IEEE 802.1ad)
- QinQinQ triple tag
- L2TP LAC/LNS
- VPWS
- LAG and LACP
- VXLAN
- Jumbo frames

### MPLS

- MPLS (RFC 3031)
- Label Edge Router (LER)
- Label Switch Router (LSR)
- Label Distribution Protocol (LDP)
- Static and dynamic Label Switched Path (LSP)

### IP Multicast

- IGMP v1, v2, and v3
- PIM-SM
- PIM-SSM
- Multicast VLAN

### High Availability

- VRRP
- N+1 redundancy with PADO and DHCP delay for BNG
- Control plane hot standby

### Deployment Options

- Bare metal or VM
- DPDK and DDP NICs
- PCI passthrough, SR-IOV, and VirtIO
- OpenStack/RHOSP

### QoS and Policy

- Traffic classification and remarking based on TOS, IP precedence, DSCP, VLAN, and L3/L4 ACL
- IPv4 and IPv6 ACLs
- Class-map and policy-map
- Committed Access Rate (CAR)
- Priority queuing with Class-Based Weighted Fair Queuing (CBWFQ)
- Express forwarding, best effort, plus 4 additional priority levels

### Management

- CLI with Cisco-style or Juniper-style syntax
- NETCONF and REST APIs
- netVision Manager GUI
- IPFIX
- SNMPv1, v2c, and v3
- TACACS+ and RADIUS for management access
- SSHv2
- Syslog
- NTPv4
- Packet capture

## CGNAT

Requires the CGNAT feature license.

- Dynamic, PBA, and deterministic CGNAT
- Full-cone or symmetric NAT
- ALGs for SIP, FTP, TFTP, and PPTP
- EIM and EIF support
- Session logging for compliance
- Session maximum and expiry control
- Dynamic session allocation
- NAT fragmentation protection

## BNG Subscriber Management

Requires BNG and subscriber licenses.

- IPoE/DHCP, PPPoE, and L2TP LAC/LNS
- L3, IP host, and lease-line subscribers
- IPv4, IPv6, and dual-stack subscribers
- VRF assignment
- VPWS/PWHT
- Web authentication
- Circuit authentication
- DHCPv4, DHCPv6, and DHCPv6 LDRA
- DHCPv6 Prefix Delegation
- DHCP options 60 and 82
- Local or proxy DHCP
- IPv6 NDP plus stateful and stateless auto configuration
- IP address pool management
- Separate pools for address, prefix, and delegation requests
- Dynamic or static IP assignment with Framed-IP and Framed-Route
- Lawful intercept

## AAA

- RADIUS and local AAA
- Multi-RADIUS failover or load balancing
- HTTP/HTTPS redirect
- Captive portal and walled garden
- RADIUS-specified access
- Public and vendor RADIUS attributes
- RADIUS-controlled QoS profiles and service attributes for IP, MTU, and bandwidth
- RADIUS CoA and DM/CoA

## Subscriber QoS and Policy

- Subscriber QoS profile and ACL, local or via RADIUS
- Committed Access Rate (CAR)
- Interface, subscriber, and time-based QoS/ACL policies

## Performance and Capacities

- 1/10/25/40/100 GbE interfaces
- Scaling at approximately 10 Gbps per CPU core
- 12M NAT sessions at 100K sessions per second
- Subscriber connect rate greater than 1000 per second
- RIB/FIB capacity: 5M IPv4 routes and 200K IPv6 routes
- Route convergence: 10K routes in less than 1 second
- L3 forwarding: 10 Gbps per core with 256-byte packets
