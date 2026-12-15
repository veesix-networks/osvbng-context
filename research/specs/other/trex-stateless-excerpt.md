# TRex stateless documentation, sections 2.1 and 2.8 and tutorial 2.11.5

Excerpt of https://trex-tgn.cisco.com/trex/doc/trex_stateless.html as fetched 2026-12-15.

2.1. High level functionality

Large scale - Supports about 10-22 million packets per second (mpps) per core, scalable with the number of cores

Support for 1, 10, 25, 40, and 100 Gb/sec interfaces

Support for multiple traffic profiles per interface

Profile can support multiple streams, scalable to 10K parallel streams

Supported for each stream:

Packet template - ability to build any packet (including malformed) using Scapy (example: MPLS/IPv4/Ipv6/GRE/VXLAN/NSH)

Field Engine program

Ability to change any field inside the packet (example: src_ip = 10.0.0.1-10.0.0.255)

Ability to change the packet size (example: random packet size 64-9K)

Mode - Continuous/Burst/Multi-burst support

Rate can be specified as:

Packets per second (example: 14MPPS)

L1 bandwidth (example: 500Mb/sec)

L2 bandwidth (example: 500Mb/sec)

Interface link percentage (example: 10%)

Support for HLTAPI-like profile definition

Action - stream can trigger a stream

Interactive support - Fast Console,  GUI

Statistics per interface

Statistics per stream done in hardware

Latency and jitter per stream

Blazingly fast automation support

Python 3 Client API

Python HLTAPI Client API

Multi-user support - multiple users can interact with the same TRex instance simultaneously

Routing protocols support?-?RIP/BGP/OSPF using BIRD

2.1.1. Traffic profile example

The following example shows three streams configured for Continuous, Burst, and Multi-burst traffic.

Figure 1. Example of multiple streams

2.2. IXIA IXExplorer vs TRex

TRex has limited functionality compared to IXIA, but has some advantages. The following table summarizes the differences:

Table 1. TRex vs IXExplorer

 Feature       
  IXExplorer  
TRex 
 Description

Line rate

Yes

10-24MPPS/core, depends on the use case

Multi stream

255

Software limited to ~20K

Packet build flexibility

Limited

Scapy - Unlimited

Example: GRE/VXLAN/NSH is supported. Can be extended to future protocols.

Packet Field Engine

Limited

Unlimited

Tx Mode

Continuous/Burst/Multi-burst

Continuous/Burst/Multi-burst

ARP/IPv6 ND Emulation

Yes

Yes

DHCP Client Emulation

Yes

Yes

Extendable Emulation framework

No

Yes

Automation

TCL/Python wrapper to TCL

Native Python/Scapy

Automation speed sec

30 sec

1 msec

Test of load/start/stop/get counters

HLTAPI

Full support. 2000 pages of documentation

Limited. 20 pages of documentation

Per Stream statistics

255  streams with 4 global masks

128 rules for XL710/X710 hardware and software impl for 82599/I350/X550

Some packet type restrictions apply to XL710/X710. Software mode can be extended to 32K rules.

Latency Jitter

Yes. Nanosecond resolution (hardware-based)

Yes. Microsecond resolution (software-based)

Multi-user support

Yes

Yes

GUI

Very good

WIP, packet builder, Field Engine, global port statistics, latency, per stream statistics. Differs from IXIA GUI - for details, see: trex-stateless-gui

Cisco pyATS support

Yes

Yes

Routing Emulation

Yes

Yes

2.3. RPC Architecture

A JSON-RPC2 thread in the TRex control plane core provides support for interactive mode.

Figure 2. RPC server components

Layers

Control transport protocol: ZMQ working in REQ/RES mode.

RPC protocol on top of the control transport protocol: JSON-RPC2.

Asynchronous transport: ZMQ working in SUB/PUB mode (used for asynchronous events such as interface change mode, counters, and so on).

Interfaces

Automation API: Python is the first client to implement the Python automation API.

User interface: The console uses the Python API to implement a user interface for TRex.

GUI : The GUI works on top of the JSON-RPC2 layer.

Control of TRex interfaces

Numerous users can control a single TRex server together, from different interfaces.

Users acquire individual TRex interfaces exclusively. Example: Two users control a 4-port TRex server. User A acquires interfaces 0 and 1; User B acquires interfaces 3 and 4.

Only one user interface (console or GUI) can have read/write control of a specific interface. This enables caching the TRex server interface information in the client core. Example: User A, with two acquired interfaces, can have only one read/write control session at a time.

A user can set up numerous read-only clients on a single interface - for example, for monitoring traffic statistics on the interface.

A client in read-write mode can acquire a statistic in real time (with ASYNC ZMQ). This enables viewing statistics through numerous user interfaces (console and GUI) simultaneously.

Synchronization

A client syncs with the TRex server to get the state in connection time, and caches the server information locally after the state has changed.

If a client crashes or exits, it syncs again after reconnecting.

Figure 3. Multiple users, per interface

For details about the TRex RPC server, see the RPC specification.

2.3.1. RPC architecture highlights

The RPC architecture provides the following advantages:

Fast interaction with TRex server. Loadin

[...]

[...]

2.8. Port service mode

In normal operation mode, to preserve high speed processing of packets, TRex ignores most of the rx traffic, with the exception of counting/statistic and handling latency flows.

The modes:

On : All the packets are forwarded to rx to be processed by Client or Capture.

Off - Only latency packets are forwarded. Before v2.66 non TCP UDP were forward to rx in software mode after v2.66 (including) only in filter mode those packets are forwarded for more flexibility.

Filter [bgp, no_tcp_udp, emu, transport, mdns, dhcp, all] - In this case specific packets are forwarded to rx. An example can be BGP packets for BIRD. It is relevant only for software mode, --software
Using filter mode you would be able to run TCP/UDP traffic in high rate while keeping the routing protocols function. The performance would be as good as "off", the only penalty comes from the software mode that requires all packets to be processed in the rx side.

Filter mode is new from version v2.66

The following illustrates how rx packets are handled. Only a portion are forwarded to the rx handling module and none are forwarded back to the Python client.

Figure 6. Port Under Normal Mode

In service mode, a port responds to ping and ARP requests, and also enables forwarding packets to the Python control plane for applying full duplex protocols (DHCP, IPv6 neighboring, and so on).

The following illustrates how packets can be forwarded back to the Python client.

Figure 7. Port Under Service Mode

Service mode can be useful when writing Python plugins for emulation (example: IPV6 ND/DHCP) to prepare the setup. Then you can move to normal mode for high speed testing.

Example of switching between Service and Normal modes

trex>service --help
usage: service [-h] [-p PORTS [PORTS ...] | -a] [--bgp] [--dhcp] [--mdns]
               [--emu] [--tran] [--no-tcp-udp] [--all] [--off]

Configures port for service mode. In service mode ports will reply to ARP,
PING and etc.

optional arguments:
  -h, --help            show this help message and exit
  -p PORTS [PORTS ...], --port PORTS [PORTS ...]
                        A list of ports on which to apply the command
  -a                    Set this flag to apply the command on all available
                        ports

  --bgp                 filter mode with bgp packets forward to rx
  --dhcp                filter mode with dhcpv4/dhcpv6 packets forward to rx
  --mdns                filter mode with mDNS packets forward to rx
  --emu                 filter mode for all emu services rx
  --tran                filter mode with tcp/udp packets forward to rx
                        (generated by emu)
  --no-tcp-udp          filter mode with no_tcp_udp packets forward to rx
  --all                 Allow every filter possible
  --off                 Deactivates services on port(s)

trex>service

Enabling service mode on port(s) [0, 1]:                     [SUCCESS]

trex(service)>service --off

Disabling service mode on port(s) [0, 1]:                    [SUCCESS]

Example Of switching between Service and Normal modes: API

  client.set_service_mode(ports = [0, 1], enabled = True)

  client.set_service_mode(ports = [0, 1], enabled = False)

2.8.1. ARP / ICMP response

Only when in service mode, ports will reply to ICMP echo requests and ARP requests.

2.9. Packet capturing

This section is relevant only for service mode.

In service mode, TRex provides a few ways to examine and manipulate both Rx and Tx packets.

Pa

The services its source carries, read 2026-12-15 from trex-core master,
scripts/automation/trex_control_plane/interactive/trex/common/services:
trex_service_arp.py, trex_service_dhcp.py, trex_service_icmp.py,
trex_service_IPv6ND.py, trex_service_ipv6.py, trex_service_ap.py,
trex_service_int.py. There is no PPPoE or L2TP service.
