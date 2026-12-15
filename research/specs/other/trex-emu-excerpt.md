# TRex EMU documentation, sections 1 and 2 and FAQ 6.5

Excerpt of https://trex-tgn.cisco.com/trex/doc/trex_emu.html as fetched 2026-12-15.

1. Audience

This document assumes basic knowledge of TRex, and assumes that TRex is installed and configured.
For information, see the manual, especially the material up to the Basic Usage section.

2. Emulation support

2.1. High level functionality

The objective is to implement client side L3 protocols i.e ARP, IPv6, ND, MLD, IGMP in order to simulate a scale of clients and servers.
This project is not limited to client protocols, but it is a good start. The project provides a framework to implement and use client protocols.

The framework is fast enough for control plane protocols and will work with TRex server. Very fast L7 applications (on top of TCP/UDP) will run on TRex server.  One single thread of TRex-EMU can achieve a high rate of client creation/teardown.
Each of the aforementioned protocol is implemented as a plugin. These plugins are self contained and can signal events one to the other, or to the framework, using an event-bus. (e.g. DHCP signals that it has a new IPv6 address).
The framework has an event driven architecture, this way it can scale. The framework also provides to a protocol plugin infrastructure, for example RPC, timers, packet parsers, simulation and more.

The main properties

Fast client creation/teardown. ~3K/sec for one thread.

Number of active client/namespace is limited only by the memory on the server.

Packet per second (PPS) in the range of 3-5 MPPS.

Python 2.7/3.0 Client API exposed through JSON-RPC.

Interactive support - Integrated with the TRex console.

Modular design. Each plugin is self contained and can be tested on its own.

TRex-EMU supports the following protocols:

 Plug-in 
 Description

ARP

RFC 826

CDP

Cisco Delivery Protocol

DHCPv4

RFC 2131 Client & Server

DHCPv6

RFC 8415 client side

DNS

Domain Name System, RFC 1034/1035

DOT1X

EAP-MD5/EAP-MSCHAPv2  RFC 3748/2759, IEEE 802.1X-2001

ICMP

RFC 777

IGMP

IGMP v3/v2/v1 RFC3376

IPv6

IPv6 ND, RFC 4443, RFC 4861, RFC 4862 and MLD and MLDv2 RFC 3810

LLDP

IEEE 802.1AB

mDNS

Multicast DNS, RFC 6762

Netflow

Netflow v9, RFC 3954 and Netflow v10 (IPFix), RFC 7011

Transport

User space TCP (based on BSD, converted to native golang) and UDP

Cisco telemetry TDL

Under tests simulate network device

2.2. TRex Architecture with TRex-EMU

Figure 1. TRex Architecture

TRex-EMU can receive commands (RPC via JSON-RPC) from a Python client and send/receive packets via a ZMQ channel that connects it to the TRex server (RX core). Packets from the network (from a TRex server physical port) that match a filter (dynamic) are forwarded to the TRex-EMU process. Packets from the EMU process are packed into the ZMQ channel and sent directly to the TRex physical port.

2.3. Internal Emulation Server Architecture

Figure 2. Emulation Server Architecture

Each TRex emulation process called thread can have a few Namespaces.

Each Namespace must have a unique tuple key, that is composed from {physical-port, dot1q, QinQ}. The namespace key could be extended to tunnels in the future.

Each Client can be associated with one Namespace.

Each Protocol Plugin can attach an opaque object at each level (thread, namespace, client) and run the protocol logic at that level. For example, DHCPv6 will be run mainly at the client level, while MLDv2 will run on a namespace context.

Different plugins and frameworks can communicate through an event bus. A plugin can register on a topic (Subscriber) and can send an event on a specific topic (Publisher) (e.g. DHCPv6 can send an event upon a change of a source IPv6).

Something to note in this model is that Clients can share information on the same Namespace, reducing multicast, broadcast and generally packet duplication.

Figure 3. ARP Plugin

The previous figure shows a shared IPv4 default gateway for many clients, which is resolved once and shared with all the respective clients. So ARP broadcast packets do not need to be duplicated for each client.
In this example, if all the clients had the same default gateway 16.0.0.1, we will have only one entry in the ARP cache table and each client will have a pointer to it. This is an example on how scaling in the number of clients can be achieved.

2.4. EMU main objects

Thread: Includes a few namespaces on different physical ports.

Namespace: A separate network entity that can include a number of clients. Each namespace has a unique physical port, dot1q and QinQ tuple key.

Namespace key tuple: A tuple that serves as the key of the namespace, hence must be unique per namespace.

Client: Represents a separate network node in the namespace. For example a different laptop or server. Each node can have only one IPv4 source address, and a few IPv6 global and local IPv6 addresses.

Plugin: Implements a protocol logic or a tunnel logic. Could attach an opaque object to a thread, namespace and client object and use the framework API.

2.5. EMU Thread

This object handles the following entities:

RPC over JSON-RPC/ZMQ

Timer wheel

Event bus

ZMQ veth for TX/RX packets

Parser to dispatch packets to plugins

Manages a set of namespaces

Manages fast zero copy packet allocation (mbuf) - inspired by BSD

Counters engine

2.6. EMU Namespace

Go

type CNSCtx struct {
    ThreadCtx      *CThreadCtx
    PluginCtx      *PluginCtx
    DefClientPlugs *MapJsonPlugs
}

type CNsInfo struct {
    Port          uint16    `json:"vport" validate:"required"`
    Tci           [2]uint16 `json:"tci"`
    Tpid          [2]uint16 `json:"tpid"`
    ActiveClients uint64    `json:"active_clients"`
    PlugNames     []string  `json:"plug_names"`
}

type CTunnelDataJson struct {
    Vport  uint16         `json:"vport"`
    Tpid   [2]uint16      `json:"tpid"`
    Tci    [2]uint16      `json:"tci"`
    Plugins *MapJsonPlugs `json:"plugs"`
}

Properties:

Associated only with one thread

Manages a set of clients

Each namespace should have a tuple key, represented by CTunnelDataJson, and a vector of containing the names of the plugins that can transmit in 

[...]

6.5. I need to write a tunnel plugin like PPPoE/GRE, can I do it?

You can, but we should support it in the framework first.

7. For Developers

As you already know the Emulation Server was written in Go. The reasons and the penalties of this choice are mentioned in the FAQ, but one of the most important reasons in which we want
to focus here is the modularity.

One of the basic laws of software d
