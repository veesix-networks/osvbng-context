# Research note: RADIUS attribute maps (RADIUS provider)

Written before implementation, per ADR 0024.

- Issue: osvbng #833 (the maps), osvbng #834 (the network instance
  and QoS policy targets, which extend the same mechanism)
- Phase 1 step or work package: none, a 1.1.0 feature
- Feeds ADRs: 0123, 0124

## Question

An operator moving to osvbng from another BNG has a RADIUS server
that already speaks that vendor's attributes: Cisco-AVPair strings
such as `addr-pool=POOL`, or Juniper's subscriber VSAs under vendor
4874. osvbng reads the standard attributes and its own Veesix VSAs
(vendor 66471) and skips every other vendor's in an Access-Accept,
counted as `unknown-attributes`, and refuses them with 401 in a
CoA-Request. So the operator has to rewrite their RADIUS policy
before osvbng acts on any of it, and nothing lets an Access-Request
or an Accounting-Request carry a value in the shape their RADIUS and
OSS expect. research/radius.md decided at step 4 that no custom
mapping machinery was needed, because the code names every
attribute it reads; that holds for the attributes osvbng defines and
not for the ones another vendor's RADIUS already sends.

## Sources read

- rfc2865 (research/specs/rfc/rfc2865.txt): 5 (the data types: text
  and string are 1 to 253 octets and a zero-length one MUST NOT be
  sent, the attribute is omitted; integer and address are 32 bits,
  most significant octet first), 5.26 (Vendor-Specific: Vendor-Id's
  high octet 0, the String SHOULD be vendor type, vendor length,
  value; the attribute MUST NOT affect the operation of the RADIUS
  protocol; a client that does not receive desired vendor-specific
  information SHOULD attempt to operate without it), 5.44 (zero or
  more Vendor-Specific in an Access-Request and an Access-Accept).
- rfc2866 5.13 (zero or more Vendor-Specific in an
  Accounting-Request).
- rfc2869 5.14 (Message-Authenticator over the whole packet), 5.18
  (Framed-Pool).
- rfc5176 3.5, 3.6 (a CoA-Request with an unsupported attribute or
  value is NAKed, 401 or 407; state changes are atomic).
- rfc2548 2.7.6, 2.7.7 (MS-Primary-DNS-Server, MS-Secondary-DNS-Server
  under vendor 311), rfc6911 3.5, 3.6 (Delegated-IPv6-Prefix-Pool,
  Stateful-IPv6-Address-Pool).
- research/specs/vendors/radius-vendor-attributes.md: FreeRADIUS's
  `dictionary.cisco` and `dictionary.erx`, Juniper's subscriber
  management VSA table (vendor 4874), and Cisco's ASR9K BNG RADIUS and
  CoA deployment guide (the AVPair encoding and the keys).
- The code: internal/cp/aaa/radius/accept.go (readAccept, the table
  from attribute to AuthResult field), das.go (readRequest, the CoA
  and Disconnect attribute table), request.go (accessRequest, the
  template variables), accounting.go (accountingRequest),
  internal/cp/template (Check, Expand).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RAM-1 | A Vendor-Specific is read as Vendor-Id (high octet 0) then vendor type, vendor length, value triples, several MAY share one attribute; every triple of a mapped vendor is offered to the map, not the first only | rfc2865 5.26 | done | `attrmap.go` translate, splitTriples: an unmatched triple is kept in a rebuilt Vendor-Specific; `TestReplyTranslationReadsEveryTripleOfAMappedVendor` |
| RAM-2 | A mapped vendor attribute MUST NOT affect the operation of the protocol: it is translated into the attribute osvbng already reads for its target before the reader runs, so Service-Type, the tunnel rules, the multiplicity checks and every refusal by name apply to it exactly as to the native attribute | rfc2865 5.26; ADR 0123 point 3 | done | `provider.go` Authenticate translates before readAccept, `attrmap.go` targets; `TestMappedAttributesTakeTheNativePath`, `TestReplyTranslationReadsEveryTripleOfAMappedVendor`; tests/79-radius-attribute-maps "Two Cisco Subscribers Come Online With The Mapped Pool On Both Members", "The Mapped Service Profile Reaches Both Members", "The Mapped DNS Server Is Offered And The Native One Wins" |
| RAM-3 | A client that does not receive desired vendor-specific information SHOULD operate without it: an attribute no rule matches is skipped and counted as before; a matched value that cannot be read for its target (an integer that is not four octets or not a number, an address that does not parse, an empty value) is dropped and counted on its rule, and the session proceeds on the profile's choice | rfc2865 5.26, 5 | done | `attrmap.go` convert, the `unusable` counter; `TestUnusableMappedValuesAreDroppedAndCounted` |
| RAM-4 | A name a mapped value carries that the configuration lacks (a pool, a service profile) refuses the admission by name, as the native attribute does | rfc2869 5.18; rule 8a; ADR 0123 point 3 | done | the reader's refusals, unchanged, over the translated packet; `TestMappedAttributesTakeTheNativePath`; tests/79-radius-attribute-maps "A Mapped Pool The Configuration Lacks Refuses The Session By Name" |
| RAM-5 | A native attribute wins over a mapped one for the same target, and the matching rule with the lowest id wins over the others whatever order the attributes arrived in; the loser is dropped and counted as shadowed on its rule | ADR 0123 point 4 | done | `attrmap.go` translate decides the matches in id order; `TestNativeWinsAndTheLowerIdWins`; tests/79-radius-attribute-maps "The Mapped DNS Server Is Offered And The Native One Wins" |
| RAM-6 | A CoA-Request is translated by the map of the server group its client is scoped to before its table is read, so a mapped attribute is applied, refused 401 or 407 exactly as its native attribute would be, atomically with the rest; a vendor attribute no rule matches is still 401 | rfc5176 3.5, 3.6; ADR 0123 point 5 | done | `das.go` readRequest translates by the client's group's map, an unusable value is 407; `TestCoAIsTranslatedByTheClientGroupsMap`; tests/79-radius-attribute-maps "A CoA Through The Map Changes The Profile On Both Members", "An AVPair No Rule Matches Is NAKed 401" |
| RAM-7 | A request rule adds its attribute to every Access-Request of the group, and an accounting rule to every Accounting-Request (Start, Interim-Update, Stop and the tunnel link records), as zero or more Vendor-Specific, before the Message-Authenticator is computed over the packet | rfc2865 5.44; rfc2866 5.13; rfc2869 5.14 | done | `attrmap.go` addRules from `request.go` accessRequest before sign and `accounting.go` accountingRequest, which builds every record; `TestRequestAndAccountingRulesAddTheirAttributes`; tests/79-radius-attribute-maps "The Access-Request Carries The Mapped AVPairs Beside The DSL Forum Pair", "The Accounting Records Carry The Mapped AVPairs" |
| RAM-8 | A text or string of length zero MUST NOT be sent: a request or accounting rule whose template names a variable with no value for the session is omitted, counted on its rule, never sent with the variable blank | rfc2865 5 | done | `attrmap.go` addRules, allValued; `TestRequestAndAccountingRulesAddTheirAttributes` |
| RAM-9 | An attribute's value is at most 253 octets: a rule's value that would make the Vendor-Specific longer is omitted and counted, never truncated | rfc2865 5, 5.26 | done | `attrmap.go` addRules; `TestRequestAndAccountingRulesAddTheirAttributes` |
| RAM-10 | An INTEGER value is 32 bits, most significant octet first, read and written as four octets; a TEXT value read for an integer target is a decimal number, for an address target a dotted quad | rfc2865 5 | done | `attrmap.go` convert and addRules; `TestUnusableMappedValuesAreDroppedAndCounted`, `TestReplyTranslationReadsEveryTripleOfAMappedVendor`, `TestRequestAndAccountingRulesAddTheirAttributes` |
| RAM-11 | The configuration refuses a dictionary entry under the Veesix vendor or on a vendor type osvbng reads or sends natively (the DSL Forum pair, vendor 3561 types 1 and 2; the Microsoft DNS pair, vendor 311 types 28 and 29), two entries on one vendor and type, a reply rule without a target or with a request template, a request or accounting rule without a template or with a target, a unit on a target that is not a rate, an INTEGER attribute with a prefix, a target a format cannot feed, and a template naming a variable it does not know | ADR 0123 point 6 | done | `module.go` verifyAttributeMaps, the leafrefs; `TestAttributeMapVerifierRefusals` |
| RAM-12 | Each rule's state shows how often it matched, was shadowed, was unusable and was omitted, so a rule that never matches is visible | ADR 0123 point 7 | done | `state.go` the rule counters; `TestRuleCountersAreInTheStateTree`; tests/79-radius-attribute-maps "Each Rule Counts What It Matched" |
| RAM-13 | The mapped values are AuthResult fields like the native ones, captured at admission and projected to every member: a session admitted through a map keeps its mapped pool, profile and DNS across a switchover in both directions, and a CoA through the map lands on both members with the group Active on either | TR-459 4.4; rule 10 | done | the session context, unchanged; tests/79-radius-attribute-maps "The Mapped Values Hold Across A Switchover To up2", "The Mapped Values Hold Across A Switchover Back To up1" |
| RAM-14 | The shipped attribute map files load through the schema and the verifier over a minimal configuration, and every number and key in them is one the vendor reference names | ADR 0123 point 8 | done | `docs/config/radius/cisco.json`, `juniper.json` against research/specs/vendors/radius-vendor-attributes.md (the table above); `TestShippedAttributeMapFilesLoad`; tests/79-radius-attribute-maps "The Shipped Cisco And Juniper Files Import With The CLI" |
| RAM-15 | A provider's network instance is a check on the pools the session draws from, never a selection: every family with a pool (the Accept's or the profile's for the session's group) draws from one in it, or the admission is refused by name with the pool and its instance; an instance the configuration lacks, or a session with no pool, is refused | rule 8a; ADR 0124 point 2 | done | `pipeline/framed.go` refuseInstance at the Authenticate stage, counted `network-instance-refused`; `TestNetworkInstanceIsACheckOnThePool`; tests/79-radius-attribute-maps "The Mapped VRF And Policers Reach Both Members", "A VRF The Session's Pool Is Not In Refuses The Session By Name" |
| RAM-16 | The instance a Disconnect-Request or CoA-Request names identifies the session beside its address: only sessions routed in it match, a name no instance has matches nothing (503), and the instance of a live session never changes | rfc5176 3; ADR 0124 point 3 | done | `pipeline/dynauth.go` Match.withInstance over the context's `network_instance`; `TestARequestNamingAnInstanceMatchesByIt`, `TestTheRequestTablesTakeTheInstanceAndTheQosPolicy`; tests/79-radius-attribute-maps "A CoA Matched By vrf-id And The Address Changes The Policer On Both Members" |
| RAM-17 | A provider's QoS policy is a layer over the service profile's that every reader of the session's QoS sees: the upstream policer replaces the profile's, a downstream policer or scheduler replaces its downstream treatment, the rate layer applies over the result; a name the configuration lacks, a downstream policer and scheduler together, or a scheduler with no rate is refused at admission and 407 in a CoA, which otherwise replaces the layer's names, one downstream treatment clearing the other | ADR 0124 point 4; ADR 0060 points 4, 7 | done | `pipeline/qos.go` sessionQos, refuseAaaQos, `dynauth.go` Change; `TestAaaQosPolicyReplacesTheProfiles`, `TestAaaQosPolicyIsRefusedByName`; tests/79-radius-attribute-maps "The Mapped VRF And Policers Reach Both Members", "A CoA Matched By vrf-id And The Address Changes The Policer On Both Members" |
| RAM-18 | An Accept's Veesix-Network-Instance and QoS policy names are read onto the AuthResult, a name the configuration lacks refusing it, and ignored and counted with a usable tunnel set | rule 8a; ADR 0124 point 1; ADR 0079 point 14 | done | `aaa/radius/accept.go`; `TestAcceptReadsTheInstanceAndTheQosPolicy` |
| RAM-19 | In a CoA-Request the QoS policy names are in the mutable set and the instance identifies; in a Disconnect-Request the instance identifies and the policy names are 401; an empty name is 407 as a change and 404 as an identification | rfc5176 3.5, 3.6 | done | `aaa/radius/das.go` readRequest; `TestTheRequestTablesTakeTheInstanceAndTheQosPolicy` |
| RAM-20 | The attribute maps translate into the four new attributes, and the shipped files map Cisco's vrf-id and sub-qos-policy-in and -out and Juniper's Virtual-Router and Ingress- and Egress-Policy-Name to them; the instance and the policy are on the session context and every member across a switchover in both directions | ADR 0124 points 1, 5; rule 10 | done | `aaa/radius/attrmap.go` targets; `TestTheInstanceAndQosTargetsTranslate`, `TestShippedAttributeMapFilesLoad`; tests/79-radius-attribute-maps "The Mapped Values Hold Across A Switchover To up2", "The Mapped Values Hold Across A Switchover Back To up1" |

## Options the spec leaves open, and the choice

1. **Where a map is selected.** Per server group (Brandon,
   2026-12-20): one group usually fronts one RADIUS deployment and
   its dictionary. A CoA client is scoped to a group already, so its
   requests are translated by that group's map.
2. **Translation or a second reader.** A matched attribute is
   rewritten into the native attribute of its target (Veesix VSA,
   Framed-Pool, a Microsoft DNS VSA, Session-Timeout) and the
   existing reader runs unchanged. A second reader that wrote
   AuthResult fields directly would need its own refusals, its own
   tunnel rule and its own CoA path; v0's free-string map is what
   that leads to.
3. **Which attributes a rule can name.** Vendor attributes from the
   configured dictionary only. A standard attribute needs no mapping
   in a reply, the reader reads it, and a request rule writing one
   could break the multiplicity tables (rfc2865 5.44, rfc2866 5.13).
   This narrows what was discussed on #833 ("rules can name standard
   attributes directly"): no case for it was found.
4. **Matching a value.** A literal `prefix`: the value is what follows
   it. Cisco's AVPair is `protocol:attribute=value` (the ASR9K guide,
   page 12), so `addr-pool=` and `ip:addr-pool=` are two rules. No
   regular expressions (v0's tier 3): the prefix covers every key
   the vendor references show.
5. **Precedence.** Native over mapped (Brandon, 2026-12-20): an
   operator migrating gradually sees the attribute they wrote for
   osvbng win. Between two rules for one target, the lower id.
6. **The value of a request rule.** The existing template rule
   (internal/cp/template): `circuit-id-tag=$circuit-id$`, with the
   variables the NAS-Port-Id and password templates already know
   (`circuit`, `mac-address`, `svlan`, `cvlan`, `circuit-id`,
   `remote-id`, `hostname`, `peer-id`). A rule is sent only when every
   variable it names has a value (RAM-8), which is how Cisco's own
   circuit-id-tag behaves: "if those information are not present
   [...] those information will not be included in the AVpair".
7. **Formats.** TEXT and INTEGER, the two the vendor references use
   for every shipped attribute (Juniper's DNS VSAs are "integer:
   4-byte"). Tagged attributes (Juniper's Activate-Service) are not
   read: a tag octet would be taken as text, so no shipped rule
   names one.
8. **Rate units.** KBPS (the Veesix rate VSAs' own unit) or MBPS,
   converted once to kbit/s; a value past 32 bits of kbit/s is
   unusable. No shipped rule uses a rate: neither vendor's reference
   sends a bare number for one (Cisco names a policy-map, Juniper's
   Cos-Shaping-Rate is a string with a suffix).
9. **What ships.** Importable files, never loaded by default
   (Brandon, 2026-12-20): `docs/config/radius/cisco.json` and
   `juniper.json`, each holding only that vendor's definitions and a
   map named for it. The names are FreeRADIUS's, the ones the
   operator's server already uses.

## The shipped rules and their sources

| File | Rule | Target | Source |
| --- | --- | --- | --- |
| cisco | reply Cisco-AVPair `addr-pool=` | IPV4_POOL | ASR9K guide No. 2, No. 8 |
| cisco | reply Cisco-AVPair `ip:addr-pool=` | IPV4_POOL | ASR9K guide page 12 |
| cisco | reply Cisco-AVPair `primary-dns=`, `secondary-dns=` | DNS_PRIMARY, DNS_SECONDARY | ASR9K guide No. 5 |
| cisco | reply Cisco-AVPair `stateful-ipv6-address-pool=` | IPV6_POOL | ASR9K guide page 142 |
| cisco | reply Cisco-AVPair `delegated-ipv6-pool=` | PD_POOL | ASR9K guide page 142 |
| cisco | request and accounting Cisco-AVPair `circuit-id-tag=$circuit-id$`, `remote-id-tag=$remote-id$` | - | ASR9K guide 4.4.7 |
| juniper | reply ERX-Primary-Dns, ERX-Secondary-Dns (INTEGER) | DNS_PRIMARY, DNS_SECONDARY | Juniper VSA table 26-4, 26-5 |
| juniper | reply ERX-IPv6-Delegated-Pool-Name | PD_POOL | Juniper VSA table 26-161 |
| cisco | reply Cisco-AVPair `vrf-id=` | NETWORK_INSTANCE | ASR9K guide No. 13 (osvbng #834) |
| cisco | reply Cisco-AVPair `sub-qos-policy-in=`, `sub-qos-policy-out=` | UPSTREAM_POLICER, DOWNSTREAM_POLICER | ASR9K guide No. 15 (osvbng #834) |
| juniper | reply ERX-Virtual-Router-Name, `default:` and bare | NETWORK_INSTANCE | Juniper VSA table 26-1, "logical system:routing instance" (osvbng #834) |
| juniper | reply ERX-Ingress-Policy-Name, ERX-Egress-Policy-Name | UPSTREAM_POLICER, DOWNSTREAM_POLICER | Juniper VSA table 26-10, 26-11, "input/output policy name to apply to client interface" (osvbng #834; a Junos policy may hold filters, the docs say so) |

## osvbng #834: the instance and the QoS policy (ADR 0124)

A session's instance is its pool's (the ipam module's network-instance
leaf), and a subscriber profile's pools share one instance (the
pool-instances verifier), so a RADIUS instance cannot choose a pool:
it is checked against the pools the session draws from (RAM-15).
Cisco's guide pairs `vrf-id` with the VRF's pool, refuses VRF
transfer of a live session, and uses `vrf-id` beside
Framed-IP-Address as the session key of a CoA (No. 13), so the
instance identifies in a dynamic authorization request and never
changes on a live session (RAM-16). The policers and the scheduler are
names of the qos module's lists, a layer over the service profile's
that every reader of a session's QoS sees (RAM-17); a scheduler needs
a rate, as the profile's own does (ADR 0060 point 4). In a CoA the
names are mutable (Juniper's 26-10 and 26-11 are CoA-capable in its
table, Cisco's QoS policy-map is applied by CoA in the guide).

## v0 behavior and audited defects

v0 (`plugins/auth/radius/` on the `v0` branch: defaults.go,
dictionary.go, provider.go:460-517, config.go:77-91) had three tiers:
built-in standard attributes, built-in VSAs, and operator
`response_mappings`, `request_mappings` and `accounting_mappings`,
each naming `vendor_id` and `vendor_type` and an internal attribute
name, with an optional regex capture. Defects not to repeat:

- A mapping wrote a free-form string into an untyped attribute map
  (`attrs[cm.internal]`), so a mapped value bypassed the checks a
  native one had, and a typo in `internal` did nothing without a word.
- Every rule repeated `vendor_id` and `vendor_type`; there was no
  dictionary and nothing to check a rule against.
- No precedence between a native and a mapped attribute for the same
  value, no counter for a mapped attribute.
- The DSL Forum circuit id and remote id reached RADIUS only through a
  request mapping (research/radius.md RAD-64); osvbng sends them
  natively, so the verifier refuses a dictionary entry on them.

## Oracles and real equipment

- FreeRADIUS 3.2.7 (the lab image) loads `dictionary.cisco` and
  `dictionary.erx` from its share directory by default, so
  `Cisco-AVPair` and `ERX-*` are available in `authorize` and in
  radclient without a local dictionary, and `-X` prints every
  request's attributes, a Cisco-AVPair as `Cisco-AVPair =
  "circuit-id-tag=..."`.
- No Cisco or Juniper BNG is in the lab; the files are checked against
  the vendor references above, and a key the references do not name
  is not shipped.

## No-lock-in and resilience answers

- A second access protocol: the translation is in the RADIUS provider
  and feeds the reader every protocol shares; no frontend changes.
- A second transport: nothing here sees the transport.
- A non-VPP UP: nothing reaches the UP but the AuthResult the session
  already carries.
- Policy hardcoded: none; every vendor fact is in an operator's
  configuration or a file they import.
- Resilience (rule 10): the map is configuration read on the CP at
  admission and CoA; what it yields is AuthResult fields, captured in
  the session context and projected to every member like the native
  values. A switchover re-reads nothing; a CP failover reads the same
  configuration. Proven by tests/79-radius-attribute-maps on a two-UP
  group (RAM-13).

## Exit

- `go test ./internal/cp/aaa/radius/...`: the translation per
  direction and format, precedence, the refusals, the counters, the
  shipped files through the verifier.
- tests/79-radius-attribute-maps: the shipped files imported with the
  CLI, FreeRADIUS answering with Cisco-AVPairs only, the sessions up
  with the mapped pool, profile and DNS on both members; the Access-Request
  and the accounting records carrying the mapped circuit-id-tag and
  remote-id-tag; a CoA through the map; a switchover in both
  directions keeping the mapped values.
