# L2TP Network Server (LNS)

> Source: https://documentation.nokia.com/acg/23-7-2/books/classic-cli-part-iii/c076-l2tp-lns.html
> Vendor: Nokia (ACG / classic CLI part III) — note: WebFetch returned a heavily summarized rendering of this page; treat sections marked SUMMARY as paraphrased rather than verbatim.

## Overview

This document provides comprehensive configuration guidance for Layer 2 Tunneling Protocol (L2TP) Network Server (LNS) functionality on Nokia SR OS routers. The content covers fundamental concepts, practical configurations, and advanced deployment scenarios.

## Key Concepts

**L2TP Purpose**: L2TP transports PPP sessions from an L2TP Access Concentrator (LAC) to an LNS, commonly used for wholesale residential broadband services.

**Message Types**: L2TP uses two categories:
- Control messages (with sequence numbers for reliable delivery)
- Data messages (encapsulating PPP frames, not retransmitted on loss)

**Hardware Requirements**: At least one MS-ISA card configured as `isa-bb` MDA type is required, housed in the carrier IOM.

## Configuration Architecture

### Core Components

1. **LNS Group Configuration**: Associates MS-ISAs for load balancing PPP sessions per-session or per-tunnel basis

2. **VPRN Service Setup**: Requires:
   - System loopback interface (for L2TP signaling endpoint)
   - Subscriber interface with group interface (creation-time attribute `lns`)
   - L2TP group and tunnel definitions

3. **PPP Authentication**: Typically via RADIUS with ESM parameters returned:
   - Subscriber-ID (Alc-Subsc-ID-Str)
   - SLA-Profile (Alc-SLA-Prof-Str)
   - Sub-Profile (Alc-Subsc-Prof-Str)

## Tunnel Establishment (Three-Way Exchange)

1. **SCCRQ** (Start Control Connection Request): LAC initiates with mandatory AVPs (Message Type, Protocol Version, Host Name, Framing Capabilities, Assigned Tunnel ID)
2. **SCCRP** (Start Control Connection Reply): LNS responds, optionally including Challenge AVP if configured with `challenge always`
3. **SCCN** (Start Control Connection Connected): LAC completes exchange with Challenge Response if required

## Session Setup (Three-Way Exchange)

1. **ICRQ** (Incoming Call Request): LAC indicates incoming PPP session with Assigned Session ID and Call Serial Number
2. **ICRP** (Incoming Call Reply): LNS accepts with its own Assigned Session ID
3. **ICCN** (Incoming Call Connected): LAC confirms, providing Framing Type, TX/RX Connect Speed, and optional LCP/authentication parameters

## Advanced Features

### Wholesale/Retail Model
Enables subscriber termination in different service context from L2TP tunnel termination. RADIUS returns `Alc-Serv-Id` and `Alc-Interface` VSAs directing subscriber to appropriate retail VRF.

### QoS Implementation
Two approaches for egress aggregate rate limiting:

**Conventional H-QoS Scheduler**:
- Applied universally on ingress/egress
- Static configuration (not RADIUS-overridable)
- References scheduler-policy in sub-profile egress context

**Port-Scheduler Approach**:
- Port-policy attached to lns-group
- Supports dynamic RADIUS override via Alc-Subscriber-QoS-Override VSA
- Uses `agg-rate-limit` parameter in sub-profile

### L2TP Tunnel Switching (LTS)
Aggregates multiple LAC tunnels into single tunnel toward target LNS. RADIUS attributes control tunnel instantiation:
- `Alc-Tunnel-Serv-Id`: Service for tunnel initiation
- `Tunnel-Assignment-Id:0`: Group name
- `Tunnel-Assignment-Id:1`: Tunnel name
- `Tunnel-Server-Endpoint:1`: Target LNS address

### Framed-Route Support
RADIUS Framed-Route attribute enables customer subnets with next-hop routing. Learned as "Managed Routes" in routing table with configurable metric and tags.

### IPv6 Deployment
Supports dual-stack via:
- DHCPv6 Prefix Delegation
- Delegated-IPv6-Prefix RADIUS attribute
- IPv6CP negotiation alongside IPCP
- Stateless Router Advertisements with managed-configuration flag

## Operational Monitoring

**Tunnel Display**: `show router <id> l2tp tunnel [detail]` shows state, tunnel IDs, connection IDs, and closure reasons

**Session Display**: `show router <id> l2tp session` displays active sessions with tunnel/session IDs and state

**Subscriber Validation**: `show service id <num> subscriber-hosts` confirms subscriber instantiation with IP address and forwarding state

**QoS Hierarchy**: `show qos scheduler-hierarchy subscriber <name> egress [detail]` validates queue mappings and bandwidth allocation

## Keepalive and Tunnel Maintenance

Hello messages maintain tunnel health (configurable 60-3600 second intervals, default 60). Failed acknowledgment triggers retransmission with exponential backoff (1, 2, 4, 8, 8, 8 seconds using default 5 max retries). StopCCN messages terminate tunnels with result code and error code indication.

## Key Implementation Differences from Conventional BNG

- Traffic transits MS-ISA "mid-chassis" for encapsulation/decapsulation
- Dummy MAC addresses generated for PPP-over-L2TP conversion to PPPoE
- Automatic SAP generation (lns-esm and lns-net internal objects)
- QoS marking propagation requires dot1p mapping through MS-ISA fabric
