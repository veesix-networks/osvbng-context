# DPDK NIC feature matrix files (iavf, ice, i40e, mlx5, ixgbe, virtio, default)

- Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/
- Fetched: 2026-11-05
- Describes: doc/guides/nics/features/{iavf,ice,i40e,mlx5,ixgbe,virtio,default}.ini at DPDK v26.03 tag (commit 0e093f95276d0a152abcdd373dd580bd4e07e7f5); newer upstream releases exist (v26.07, v26.11-rc2)
- The upstream INI sources, one Source subheading per file; default.ini lists every feature name and features.rst (not fetched) defines them.

---


## default.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/default.ini

```ini
;
; Features of a default network driver.
;
; This file defines the features that are valid for inclusion in
; the other driver files and also the order that they appear in
; the features table in the documentation. The feature description
; string should not exceed feature_str_len defined in conf.py.
;
[Features]
Speed capabilities   =
Link speed configuration =
Link status          =
Link status event    =
Removal event        =
Queue status event   =
Rx interrupt         =
Lock-free Tx queue   =
Fast mbuf free       =
Free Tx mbuf on demand =
Queue start/stop     =
Runtime Rx queue setup =
Runtime Tx queue setup =
Shared Rx queue      =
Burst mode info      =
Power mgmt address monitor =
MTU update           =
Buffer split on Rx   =
Scattered Rx         =
LRO                  =
TSO                  =
Promiscuous mode     =
Allmulticast mode    =
Unicast MAC filter   =
Multicast MAC filter =
RSS hash             =
RSS key update       =
RSS reta update      =
Inner RSS            =
VMDq                 =
SR-IOV               =
DCB                  =
VLAN filter          =
Flow control         =
Rate limitation      =
Congestion management =
Traffic manager      =
Inline crypto        =
Inline protocol      =
CRC offload          =
VLAN offload         =
QinQ offload         =
FEC                  =
IP reassembly        =
L3 checksum offload  =
L4 checksum offload  =
Timestamp offload    =
MACsec offload       =
Inner L3 checksum    =
Inner L4 checksum    =
Packet type parsing  =
Timesync             =
Rx descriptor status =
Tx descriptor status =
Tx queue count       =
Basic stats          =
Extended stats       =
Stats per queue      =
FW version           =
EEPROM dump          =
Module EEPROM dump   =
Registers dump       =
LED                  =
Multiprocess aware   =
FreeBSD              =
Linux                =
Windows              =
ARMv7                =
ARMv8                =
LoongArch64          =
Power8               =
rv64                 =
x86-32               =
x86-64               =
Usage doc            =
Design doc           =
Perf doc             =

[rte_flow items]
aggr_affinity        =
ah                   =
any                  =
arp_eth_ipv4         =
compare              =
conntrack            =
ecpri                =
esp                  =
eth                  =
e_tag                =
flex                 =
fuzzy                =
geneve               =
geneve_opt           =
gre                  =
gre_key              =
gre_option           =
gtp                  =
gtpc                 =
gtpu                 =
gtp_psc              =
higig2               =
ib_bth               =
icmp                 =
icmp6                =
icmp6_echo_request   =
icmp6_echo_reply     =
icmp6_nd_na          =
icmp6_nd_ns          =
icmp6_nd_opt         =
icmp6_nd_opt_sla_eth =
icmp6_nd_opt_tla_eth =
igmp                 =
integrity            =
invert               =
ipv4                 =
ipv6                 =
ipv6_ext             =
ipv6_frag_ext        =
ipv6_routing_ext     =
l2tpv2               =
l2tpv3oip            =
mark                 =
meta                 =
meter_color          =
mpls                 =
nsh                  =
nvgre                =
pfcp                 =
port_id              =
port_representor     =
ppp                  =
pppoed               =
pppoes               =
pppoe_proto_id       =
ptype                =
quota                =
random               =
raw                  =
represented_port     =
sctp                 =
tag                  =
tcp                  =
tx_queue             =
udp                  =
vlan                 =
vxlan                =
vxlan_gpe            =

[rte_flow actions]
age                  =
conntrack            =
count                =
dec_tcp_ack          =
dec_tcp_seq          =
dec_ttl              =
drop                 =
flag                 =
inc_tcp_ack          =
inc_tcp_seq          =
indirect_list        =
ipv6_ext_push        =
ipv6_ext_remove      =
jump                 =
jump_to_table_index  =
mac_swap             =
mark                 =
meter                =
meter_mark           =
modify_field         =
nat64                =
nvgre_decap          =
nvgre_encap          =
of_copy_ttl_in       =
of_copy_ttl_out      =
of_dec_mpls_ttl      =
of_dec_nw_ttl        =
of_pop_mpls          =
of_pop_vlan          =
of_push_mpls         =
of_push_vlan         =
of_set_mpls_ttl      =
of_set_nw_ttl        =
of_set_vlan_pcp      =
of_set_vlan_vid      =
passthru             =
pf                   =
port_id              =
port_representor     =
prog                 =
queue                =
quota                =
raw_decap            =
raw_encap            =
represented_port     =
rss                  =
sample               =
security             =
send_to_kernel       =
set_ipv4_dscp        =
set_ipv4_dst         =
set_ipv4_src         =
set_ipv6_dscp        =
set_ipv6_dst         =
set_ipv6_src         =
set_mac_dst          =
set_mac_src          =
set_meta             =
set_tag              =
set_tp_dst           =
set_tp_src           =
set_ttl              =
skip_cman            =
vf                   =
vxlan_decap          =
vxlan_encap          =
```

## iavf.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/iavf.ini

```ini
;
; Supported features of the 'iavf' network poll mode driver.
;
; Refer to default.ini for the full list of available PMD features.
;
; A feature with "P" indicates only be supported when non-vector path
; is selected.
;
[Features]
Link status          = Y
Rx interrupt         = Y
Free Tx mbuf on demand = Y
Queue start/stop     = Y
Runtime Rx queue setup = Y
Runtime Tx queue setup = Y
Burst mode info      = Y
Power mgmt address monitor = Y
MTU update           = Y
Scattered Rx         = Y
TSO                  = P
Promiscuous mode     = Y
Allmulticast mode    = Y
Unicast MAC filter   = Y
Multicast MAC filter = Y
RSS hash             = Y
RSS key update       = Y
RSS reta update      = Y
VLAN filter          = Y
Traffic manager      = Y
Inline crypto        = P
CRC offload          = Y
VLAN offload         = P
QinQ offload         = P
L3 checksum offload  = Y
L4 checksum offload  = Y
Timestamp offload    = Y
Inner L3 checksum    = Y
Inner L4 checksum    = P
Packet type parsing  = Y
Rx descriptor status = Y
Tx descriptor status = Y
Basic stats          = Y
Extended stats       = Y
Multiprocess aware   = Y
FreeBSD              = Y
Linux                = Y
x86-32               = Y
x86-64               = Y

[rte_flow items]
ah                   = Y
arp_eth_ipv4         = Y
ecpri                = Y
esp                  = Y
eth                  = P
gre                  = Y
gtpc                 = Y
gtpu                 = Y
gtp_psc              = Y
icmp                 = Y
icmp6                = Y
ipv4                 = Y
ipv6                 = Y
ipv6_frag_ext        = Y
l2tpv2               = Y
l2tpv3oip            = Y
pfcp                 = Y
ppp                  = Y
raw                  = Y
sctp                 = Y
tcp                  = Y
udp                  = Y
vlan                 = P

[rte_flow actions]
count                = Y
drop                 = Y
mark                 = Y
passthru             = Y
port_representor     = Y
queue                = Y
rss                  = Y
security             = Y
```

## ice.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/ice.ini

```ini
;
; Supported features of the 'ice' network poll mode driver.
;
; Refer to default.ini for the full list of available PMD features.
;
; A feature with "P" indicates only be supported when non-vector path
; is selected.
;
[Features]
Speed capabilities   = Y
Link speed configuration = Y
Link status          = Y
Link status event    = Y
FEC                  = Y
Rx interrupt         = Y
Fast mbuf free       = P
Free Tx mbuf on demand = Y
Queue start/stop     = Y
Burst mode info      = Y
Power mgmt address monitor = Y
MTU update           = Y
Buffer split on Rx   = P
Scattered Rx         = Y
TSO                  = P
Promiscuous mode     = Y
Allmulticast mode    = Y
DCB                  = Y
Unicast MAC filter   = Y
RSS hash             = Y
RSS key update       = Y
RSS reta update      = Y
VLAN filter          = Y
Traffic manager      = Y
CRC offload          = Y
VLAN offload         = Y
QinQ offload         = P
L3 checksum offload  = Y
L4 checksum offload  = Y
Timestamp offload    = P
Inner L3 checksum    = P
Inner L4 checksum    = P
Packet type parsing  = Y
Timesync             = Y
Rx descriptor status = Y
Tx descriptor status = Y
Basic stats          = Y
Extended stats       = Y
FW version           = Y
Module EEPROM dump   = Y
LED                  = Y
Multiprocess aware   = Y
FreeBSD              = Y
Linux                = Y
Windows              = Y
x86-32               = Y
x86-64               = Y

[rte_flow items]
ah                   = Y
any                  = Y
arp_eth_ipv4         = Y
esp                  = Y
eth                  = P
gtpu                 = Y
gtp_psc              = Y
icmp                 = Y
icmp6                = Y
ipv4                 = Y
ipv6                 = Y
ipv6_frag_ext        = Y
l2tpv3oip            = Y
nvgre                = Y
pfcp                 = Y
pppoed               = Y
pppoes               = Y
pppoe_proto_id       = Y
raw                  = Y
sctp                 = Y
tcp                  = Y
udp                  = Y
vlan                 = P
vxlan                = Y

[rte_flow actions]
count                = Y
drop                 = Y
mark                 = Y
passthru             = Y
port_representor     = Y
queue                = Y
represented_port     = Y
rss                  = Y
```

## i40e.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/i40e.ini

```ini
;
; Supported features of the 'i40e' network poll mode driver.
;
; Refer to default.ini for the full list of available PMD features.
;
[Features]
Speed capabilities   = Y
Link speed configuration = Y
Link status          = Y
Link status event    = Y
Rx interrupt         = Y
Fast mbuf free       = P
Queue start/stop     = Y
Runtime Rx queue setup = Y
Runtime Tx queue setup = Y
Burst mode info      = Y
Power mgmt address monitor = Y
Scattered Rx         = Y
TSO                  = P
Promiscuous mode     = Y
Allmulticast mode    = Y
Unicast MAC filter   = Y
RSS hash             = Y
RSS key update       = Y
RSS reta update      = Y
VMDq                 = Y
SR-IOV               = Y
DCB                  = Y
VLAN filter          = Y
Flow control         = Y
Traffic manager      = Y
CRC offload          = Y
VLAN offload         = Y
QinQ offload         = P
FEC                  = Y
L3 checksum offload  = P
L4 checksum offload  = P
Inner L3 checksum    = P
Inner L4 checksum    = P
Packet type parsing  = Y
Timesync             = Y
Rx descriptor status = Y
Tx descriptor status = Y
Basic stats          = Y
Extended stats       = Y
FW version           = Y
Module EEPROM dump   = Y
Multiprocess aware   = Y
FreeBSD              = Y
Linux                = Y
Windows              = Y
x86-32               = Y
x86-64               = Y
ARMv8                = Y
Power8               = Y

[rte_flow items]
ah                   = Y
esp                  = Y
eth                  = P
gre                  = Y
gtpc                 = Y
gtpu                 = Y
ipv4                 = Y
ipv6                 = Y
ipv6_frag_ext        = P
l2tpv3oip            = Y
mpls                 = Y
nvgre                = Y
raw                  = Y
sctp                 = Y
tcp                  = Y
udp                  = Y
vlan                 = P
vxlan                = Y

[rte_flow actions]
drop                 = Y
flag                 = Y
mark                 = Y
passthru             = Y
pf                   = Y
queue                = Y
rss                  = Y
vf                   = Y
```

## mlx5.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/mlx5.ini

```ini
;
; Supported features of the 'mlx5' network poll mode driver.
;
; Refer to default.ini for the full list of available PMD features.
;
[Features]
Speed capabilities   = Y
Link status          = Y
Link status event    = Y
Removal event        = Y
Rx interrupt         = Y
Fast mbuf free       = Y
Queue start/stop     = Y
Shared Rx queue      = Y
Burst mode info      = Y
Power mgmt address monitor = Y
MTU update           = Y
Buffer split on Rx   = Y
Scattered Rx         = Y
LRO                  = Y
TSO                  = Y
Promiscuous mode     = Y
Allmulticast mode    = Y
Unicast MAC filter   = Y
Multicast MAC filter = Y
RSS hash             = Y
RSS key update       = Y
RSS reta update      = Y
Inner RSS            = Y
SR-IOV               = Y
VLAN filter          = Y
Flow control         = Y
CRC offload          = Y
VLAN offload         = Y
L3 checksum offload  = Y
L4 checksum offload  = Y
Timestamp offload    = Y
Inner L3 checksum    = Y
Inner L4 checksum    = Y
Packet type parsing  = Y
Rx descriptor status = Y
Tx descriptor status = Y
Basic stats          = Y
Extended stats       = Y
Stats per queue      = Y
FW version           = Y
Module EEPROM dump   = Y
Multiprocess aware   = Y
Linux                = Y
Windows              = P
ARMv8                = Y
Power8               = Y
x86-32               = Y
x86-64               = Y
Usage doc            = Y
Design doc           = Y

[rte_flow items]
aggr_affinity        = Y
compare              = Y
conntrack            = Y
ecpri                = Y
esp                  = Y
eth                  = Y
flex                 = Y
geneve               = Y
geneve_opt           = Y
gre                  = Y
gre_key              = Y
gre_option           = Y
gtp                  = Y
gtp_psc              = Y
ib_bth               = Y
icmp                 = Y
icmp6                = Y
icmp6_echo_request   = Y
icmp6_echo_reply     = Y
integrity            = Y
ipv4                 = Y
ipv6                 = Y
ipv6_frag_ext        = Y
ipv6_routing_ext     = Y
mark                 = Y
meta                 = Y
meter_color          = Y
mpls                 = Y
nsh                  = Y
nvgre                = Y
port_id              = Y
port_representor     = Y
ptype                = Y
quota                = Y
random               = Y
tag                  = Y
tcp                  = Y
tx_queue             = Y
udp                  = Y
vlan                 = Y
vxlan                = Y
vxlan_gpe            = Y
represented_port     = Y

[rte_flow actions]
age                  = I
conntrack            = I
count                = I
dec_tcp_ack          = Y
dec_tcp_seq          = Y
dec_ttl              = Y
drop                 = Y
flag                 = Y
inc_tcp_ack          = Y
inc_tcp_seq          = Y
indirect_list        = Y
ipv6_ext_push        = Y
ipv6_ext_remove      = Y
jump                 = Y
jump_to_table_index  = Y
mark                 = Y
meter                = Y
meter_mark           = Y
modify_field         = Y
nat64                = Y
nvgre_decap          = Y
nvgre_encap          = Y
of_pop_vlan          = Y
of_push_vlan         = Y
of_set_vlan_pcp      = Y
of_set_vlan_vid      = Y
port_id              = Y
port_representor     = Y
quota                = I
queue                = Y
raw_decap            = Y
raw_encap            = Y
represented_port     = Y
rss                  = I
sample               = Y
send_to_kernel       = Y
set_ipv4_dscp        = Y
set_ipv4_dst         = Y
set_ipv4_src         = Y
set_ipv6_dscp        = Y
set_ipv6_dst         = Y
set_ipv6_src         = Y
set_mac_dst          = Y
set_mac_src          = Y
set_meta             = Y
set_tag              = Y
set_tp_dst           = Y
set_tp_src           = Y
set_ttl              = Y
vxlan_decap          = Y
vxlan_encap          = Y
```

## ixgbe.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/ixgbe.ini

```ini
;
; Supported features of the 'ixgbe' network poll mode driver.
;
; Refer to default.ini for the full list of available PMD features.
;
[Features]
Speed capabilities   = Y
Link speed configuration = Y
Link status          = Y
Link status event    = Y
Rx interrupt         = Y
Queue start/stop     = Y
Power mgmt address monitor = Y
MTU update           = Y
Scattered Rx         = Y
LRO                  = Y
TSO                  = Y
Promiscuous mode     = Y
Allmulticast mode    = Y
Unicast MAC filter   = Y
Multicast MAC filter = Y
RSS hash             = Y
RSS key update       = Y
RSS reta update      = Y
VMDq                 = Y
SR-IOV               = Y
DCB                  = Y
VLAN filter          = Y
Flow control         = Y
Rate limitation      = Y
Traffic manager      = Y
Inline crypto        = Y
CRC offload          = P
VLAN offload         = P
QinQ offload         = P
L3 checksum offload  = P
L4 checksum offload  = P
MACsec offload       = P
Inner L3 checksum    = P
Inner L4 checksum    = P
Packet type parsing  = Y
Timesync             = Y
Rx descriptor status = Y
Tx descriptor status = Y
Basic stats          = Y
Extended stats       = Y
Stats per queue      = Y
FW version           = Y
EEPROM dump          = Y
Module EEPROM dump   = Y
Registers dump       = Y
Multiprocess aware   = Y
FreeBSD              = Y
Linux                = Y
Windows              = Y
ARMv8                = Y
LoongArch64          = Y
rv64                 = Y
x86-32               = Y
x86-64               = Y

[rte_flow items]
eth                  = P
e_tag                = Y
fuzzy                = Y
ipv4                 = Y
ipv6                 = Y
nvgre                = Y
raw                  = Y
sctp                 = Y
tcp                  = Y
udp                  = Y
vlan                 = P
vxlan                = Y

[rte_flow actions]
drop                 = Y
mark                 = Y
pf                   = Y
queue                = Y
rss                  = Y
security             = Y
vf                   = Y
```

## virtio.ini

Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/nics/features/virtio.ini

```ini
;
; Supported features of the 'virtio' network poll mode driver.
;
; Refer to default.ini for the full list of available PMD features.
;
[Features]
Speed capabilities   = P
Link status          = Y
Link status event    = Y
Rx interrupt         = Y
Scattered Rx         = P
Promiscuous mode     = Y
Allmulticast mode    = Y
Unicast MAC filter   = Y
Multicast MAC filter = Y
RSS hash             = P
RSS key update       = Y
RSS reta update      = Y
VLAN filter          = Y
Basic stats          = Y
Stats per queue      = Y
Extended stats       = P
Multiprocess aware   = Y
FreeBSD              = Y
Linux                = Y
ARMv7                = Y
ARMv8                = Y
x86-32               = Y
x86-64               = Y
Usage doc            = Y
MTU update           = Y
```
