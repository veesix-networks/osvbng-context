# Vendor RADIUS attributes: Cisco and Juniper

Excerpts for research/radius-attribute-maps.md (osvbng #833, #834):
the vendor numbers, the value formats and the meanings that the
shipped attribute map files (`docs/config/radius/cisco.json`,
`juniper.json`) rely on. Quoted text is the vendor's own, retrieved
2026-12-20; only the rows a shipped rule or a decision needs are kept.

## FreeRADIUS dictionaries (CC-BY 4.0)

FreeRADIUS server at commit 822580ecfc (2026-07-08), `share/`. These
are the names and numbers an operator's FreeRADIUS server already
uses, and the names the shipped files reuse.

`share/dictionary.cisco`:

```
VENDOR		Cisco				9
BEGIN-VENDOR	Cisco
ATTRIBUTE	Cisco-AVPair				1	string
```

`share/dictionary.erx` ("Juniper's (was Unisphere's) broadband RAS"):

```
VENDOR		ERX				4874
BEGIN-VENDOR	ERX
ATTRIBUTE	ERX-Virtual-Router-Name			1	string
ATTRIBUTE	ERX-Primary-Dns				4	ipaddr
ATTRIBUTE	ERX-Secondary-Dns			5	ipaddr
ATTRIBUTE	ERX-Ingress-Policy-Name			10	string
ATTRIBUTE	ERX-Egress-Policy-Name			11	string
ATTRIBUTE	ERX-Qos-Profile-Name			26	string
ATTRIBUTE	ERX-IPv6-Delegated-Pool-Name		161	string
```

The dictionary and Juniper's own table disagree on 26-157:
`dictionary.erx` names it ERX-IPv6-NdRa-Pool-Name, the Junos table
below Cos-Rewrite-Rules. No shipped rule uses 157.

## Juniper: RADIUS attributes and VSAs for subscriber management

https://www.juniper.net/documentation/us/en/software/junos/subscriber-mgmt-sessions/topics/topic-map/radius-std-attributes-vsas-support.html

"The AAA Service Framework uses vendor ID 4874, which is assigned to
Juniper Networks by the Internet Assigned Numbers Authority (IANA)."
(Vendor 2636, `dictionary.juniper`, carries the router's own login
attributes, not subscriber ones.)

Table 2, Supported Juniper Networks VSAs (number, name, description,
value, dynamic CoA support):

| Number | Name | Description | Value | CoA |
| --- | --- | --- | --- | --- |
| 26-1 | Virtual-Router | Client logical system:routing instance name. Allowed only from AAA server for default logical system:routing instance. When this VSA is not included in the subscriber profile, the routing instance assigned to the subscriber, the one in which the subscriber session comes up, varies by subscriber type. For DHCP and PPPoE subscribers, it is the default routing instance. | string: logical system:routing instance | No |
| 26-4 | Primary-DNS | Client DNS address negotiated during IPCP. | integer: 4-byte primary-dns-address | No |
| 26-5 | Secondary-DNS | Client DNS address negotiated during IPCP | integer: 4-byte secondary-dns-address | No |
| 26-10 | Ingress-Policy-Name | Input policy name to apply to client interface. | string: input-policy-name | Yes |
| 26-11 | Egress-Policy-Name | Output policy name to apply to client interface. | string: output-policy-name | Yes |
| 26-65 | Activate-Service | Service to activate for the subscriber. Tagged VSA, which supports 8 tags (1-8). | | |
| 26-161 | IPv6-Delegated-Pool-Name | Address pool used to locally allocate a delegated prefix (IA_PD). | string | No |
| 26-174 | Client-Profile-Name | Enables RADIUS to override an assigned client dynamic profile with the included client-profile-name-string. Enables RADIUS to distinguish different dynamic profiles used on the router when the version-alias-string is included. | | |
| 26-177 | Cos-Shaping-Rate | Effective downstream shaping rate for subscriber. | string | No |

## Cisco: ASR9K BNG RADIUS and CoA deployment guide

https://community.cisco.com/legacyfs/online/asr9k_bng_radius_and_coa_deployment_guide_part_1_pubished_0.pdf
(Cisco ASR9000 Deployment Guide Series, 237 pages.)

The encoding, page 12: "Cisco AV-pair is the Cisco VSA with vendor
type 1, which is a cleartext AV-Pair. [...] Regarding Cisco-AVPair,
under the same format (type 26, vendor-Id 9, vendor type 1), there
could be different string in the attribute-specific part (string is
the only supported type). In this way we can use Cisco-AVpair to
present different "Attribute=Value" straight-forwardly. The
attribute-specific string could be divided to 3 parts.
Cisco-Avpair = "protocol:attribute=value"". Its examples:
`Cisco-avpair = "ip:ipv4-mtu=1480"`, `Cisco-avpair =
"ip:addr-pool=pppoe_pool2"` "to specify the name of the ip pool to
pppoe_pool2".

Attributes, by the guide's numbering:

- No. 2, V4 pool for PPP (page 69): "To specify the name of the IPv4
  pool for a PPPoE session." `Cisco-avpair = "addr-pool=S99_POOL_PPPV4"`
  or `Framed-pool = "S99_POOL_PPPV4"`.
- No. 5, V4 DNS server for PPP PTA (page 72): "To specify the ipv4
  address of the primary and secondary DNS server for PPPoE session."
  `Cisco-avpair = "primary-dns=8.8.8.8"`, `Cisco-avpair =
  "secondary-dns=9.9.9.9"`.
- No. 8, v4 pool for DHCP (page 82): the same `addr-pool=` for a
  DHCPv4 triggered IPoE session, or Framed-Pool.
- No. 13, vrf-id (page 98): "To specify the vrf for a PPPoE/IPoE
  session. It's session type independent." `Cisco-AVPair =
  "vrf-id=S99_VRF"`. Notes: "Never include this attribute in the
  access-accept for a LAC session. VRF transferring is not supported
  in IOS XR based BNG. [...] Don't include it explicitly if the
  session is in default VRF."
- No. 15, QoS policy-map (page 100): "To specify the name of in/out
  QoS policy-map applied to a session or multiple session for SPI.
  It's session type independent." `Cisco-AVPair =
  "sub-qos-policy-in=S99_IN_POLICING_256K"`, `Cisco-AVPair =
  "sub-qos-policy-out=S99_OUT_POLICING_512K"`; the policy-maps are
  configured on the BNG (`police rate 256 kbps`, `shape average 512
  kbps`).
- The DHCPv6 attributes (page 142), "IETF / cisco AVPair":
  Framed-ipv6-Address `"addrv6=<ipv6 address>"`,
  Stateful-IPv6-Address-Pool `"stateful-ipv6-address-pool=<name>"`,
  Delegated-IPv6-Prefix-Pool `"delegated-ipv6-pool=<name>"`,
  DNS-Server-IPv6-Address `"ipv6-dns-servers-addr=<ipv6 address>"`.

The request side, section 4.4.7 (page 65): "in the access-request
message, the same string reflecting the circuit id information will
be carried in both adsl-vsa "Agent-Circuit-Id" and Cisco-AVPair
"circuit-id-tag". Also, the same string reflecting the remote id
information will be carried in both adsl-vsa "Agent-Remote-Id" and
cisco-AVPair "remote-id-tag"." (The guide prints the first name as
"remote-id-tag" and its heading as "cuicuit-id-tag"; the heading,
"Cisco-AVPair remote-id-tag, cuicuit-id-tag and dhcpv6-interface-id",
and the DHCPv4 paragraph that follows, "Cisco-AVPair remote-id-tag
and cuicuit-id-tag", name the circuit one `circuit-id-tag`.) "For
PPPoE if those information are present in the PPPoE tag in PPPoE
PADI/PADR packet, those information will be used in the AVPair. For
PPPoE if those information are not present [...] those information
will not be included in the AVpair."
