# Research note: YANG modeling strategy for the subscriber management modules (configuration model)

Written before implementation, per ADR 0024.

- Issue: vbng #97
- Phase 1 step or work package: between step 2 and step 3 (phase1-ipoe-plan.md); every step 3 module and the migration of access and network-instances
- Feeds ADRs: 0030 (modeling strategy)

## Question

Every CP component owns YANG modules that are, at once, the datastore
schema, the gNMI surface, the reconciler contract and the operational
state tree (ADR 0019). Step 3 adds the first subscriber management
modules (ipoe, ipam, aaa, subscribers and sessions), step 4 adds
RADIUS, steps 5 and 6 add relay, proxy and IPv6, M3 adds CGNAT,
L2TP, VXLAN and EVPN transports. The shape chosen now is the shape
every one of those lands in, and a reshape later moves every path a
controller, a lab suite and a reconciler knows. Two things break
without this decision: step 3 would write its modules in the
IETF-ish ad hoc shape access and network-instances have today and
pay a migration later, and the public model Brandon wants to propose
to OpenConfig (an open BNG and subscriber management model, which
does not exist) would have to be a second model instead of a
carve-out of ours. This note reads what the standards and the field
do and answers: which structural conventions, which vocabulary, which
roots, what stays v6n-native, and how the public proposal is cut out
later.

## Sources read

- RFC 8407 (Guidelines for Authors and Reviewers of Documents
  Containing YANG Data Models): 4.1 module naming, 4.2 prefixes, 4.3
  identifiers, 4.4 defaults, 4.5 conditional statements, 4.8 header,
  meta and revision, 4.9 namespaces, 4.10 top-level data definitions,
  4.11 data types, 4.14 data definitions and 4.14.1 non-presence
  containers, 4.18 constraints, 4.19 augment, 4.21 extensions, 4.22
  data correlation, 4.23 operational state and the NMDA transition
  guidelines.
- RFC 8342 (NMDA): 5.1.4 intended, 5.3 operational, 5.3.1 remnant
  configuration, 5.3.2 missing resources, 5.3.3 system-controlled
  resources.
- RFC 7950 as the language reference for leafref, identity, choice
  and config statements (sections 7.6, 7.9, 7.18, 7.21.1).
- RFC 8343 ietf-interfaces (the interfaces list, system-controlled
  and user-controlled interfaces, pre-provisioning), RFC 8349
  ietf-routing, RFC 8529 ietf-network-instance (the network-instance
  list and schema mount), RFC 7317 ietf-system: read for the IETF
  vocabulary and the NMDA-combined shape.
- OpenConfig YANG authoring guidelines (doc/openconfig_style_guide.md,
  updated 2026-01-09): operational state convention, top-level
  groupings, naming, enumerations and identities, default, list,
  presence, feature, choice, XPath, regular expressions, schema
  usability rules. Models read: openconfig-interfaces (interface and
  subinterface lists, interface-ref), openconfig-vlan,
  openconfig-network-instance (network-instance list, interfaces
  association, protocols), openconfig-aaa (server groups, users,
  accounting and authorization events), openconfig-system,
  openconfig-relay-agent (DHCPv4 and DHCPv6 relay, option 82 and
  options 18, 37), openconfig-nat (instances, dynamic and static,
  translation table state), openconfig-qos, openconfig-routing-policy.
- BBF TR-383 modules from BroadbandForum/yang master: bbf-sub-
  interfaces and bbf-sub-interface-tagging (VLAN sub-interface as an
  ietf-interfaces augment with ingress match criteria and rewrite),
  bbf-vlan-sub-interface-profiles and the dhcpv4, dhcpv6, icmpv6,
  pppoe and qos profile modules (named profiles referenced from
  interfaces), bbf-subscriber-profiles and bbf-subscriber-profile-
  common (subscriber identification strings, the interface-stack
  walk for a profile), bbf-subscriber-types, bbf-l2-forwarding,
  bbf-pppoe-intermediate-agent, bbf-l2-dhcpv4-relay, bbf-ldra,
  bbf-ip-interfaces, bbf-dot1q-types, bbf-olt-relay-agent-sci (the
  OLT side of TR-459's SCi relay).
- TR-459 4.2.3.1 and 5.3 (the Mi is YANG-based, data models for
  future study, R-57 to R-63) and the vocabulary of sections 2.3,
  4.4 and 6 (logical port, subscriber session, SGRP, DBNG-CP, DBNG-UP).
- Vendors: Nokia SR OS 26.7 nokia-conf-subscriber-mgmt.yang (11 410
  lines, from nokia/7x50_YangModels): one `subscriber-mgmt` container
  holding policy and profile lists (sub-profile, sla-profile,
  sub-ident-policy, ppp-policy, pppoe-client-policy, ipoe-session-
  policy, radius-authentication-policy, radius-accounting-policy,
  diameter policies, msap-policy, group-interface-template,
  sap-template, steering-profile, idle-timeout-policy, host-lockout-
  policy, http-redirect-policy, router-advertisement-policy, bgp-
  peering-policy, credit-control-policy, category-map) and statistics
  containers; subscribers are not configured, they are instantiated
  against the profiles the identification policy and RADIUS select.
  Cisco IOS XR Cisco-IOS-XR-subscriber-infra-tmplmgr-cfg (netconf-
  central, revision 2019-04-05): one `dynamic-template` container
  with `ppps/ppp`, `ip-subscribers/ip-subscriber` and `subscriber-
  services/subscriber-service` lists keyed by template-name, which
  the protocol modules (pppoe bba-group, ipsubscriber, igmp, pbr)
  augment with their leaves; the template is applied to the session
  by the access protocol's config or by RADIUS. Juniper Junos
  dynamic profiles (subscriber management getting started, "dynamic
  profiles introduction"): templates under `[edit dynamic-profiles]`,
  client profiles that create the subscriber's logical interface and
  service profiles that add class-of-service, firewall, protocols and
  services; predefined `$junos-` variables filled from the session
  and RADIUS, user variables for services, access profiles for AAA,
  RADIUS VSAs activating services and overriding the client profile.
- v0: osvbng pkg/config/types.go (top-level Config), subscriber/
  group.go (SubscriberGroup), interfaces/interfaces.go
  (InterfaceConfig and subinterfaces) at the current main, and
  design/v0-parity-plan.md "Config datastore, commit, history,
  rollback".
- Ours: ADR 0019, research/config-datastore.md (options), osvbng-types,
  osvbng-extensions, osvbng-system, osvbng-access, osvbng-network-instances.
- Not read: the OpenConfig opstate draft (draft-openconfig-netmod-
  opstate-01) beyond the style guide's summary of it; BBF TR-383's
  text (the modules were read, the TR was not); Juniper's YANG files
  (the GitHub API listing was rate limited; the documentation was
  read instead).

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| YM-1 | Every container, list, leaf, leaf-list, choice, grouping, typedef, identity, extension, augment, rpc and notification carries a description statement; a reference statement where the semantics come from an external document | RFC 8407 4.14 | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) |
| YM-2 | Top-level data nodes are never mandatory and are few; related data is retrievable as one subtree; names reflect persistent concepts, never a group or a vendor | RFC 8407 4.10, 4.14.2 | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) |
| YM-3 | Module names, prefixes and identifiers are lowercase with hyphens; prefixes are short and unique; namespace URIs are assigned under one authority | RFC 8407 4.1, 4.2, 4.3, 4.9 | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup), TestConventionsAcceptTheShape |
| YM-4 | A module header has organization, contact, description and a revision statement per published change, with revision descriptions | RFC 8407 4.8 | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) |
| YM-5 | Defaults are given only where the behavior is defined by a feature specification or an operational requirement; otherwise the client states the value | RFC 8407 4.4; OpenConfig style guide, default | done | review: the defaults in osvbng-access and osvbng-network-instances (enabled) state the operational need in their descriptions; no mechanical check |
| YM-6 | Operational state and configuration are modeled so that the operational datastore is a superset of configuration, in-use values are returned, missing resources leave configuration unapplied without invalidating it, and remnant state is possible | RFC 8342 5.3, 5.3.1, 5.3.2; RFC 8407 4.23 | open | - |
| YM-7 | A configured value and its operational value use the same type; a distinct config false node exists only where the value spaces differ (admin versus oper status) | RFC 8407 4.23.2 | open | - |
| YM-8 | Correlation between configuration and state entries uses leafref keys of the same type; require-instance false where state may outlive configuration | RFC 8407 4.22, 4.23.2 | open | - |
| YM-9 | must and when are not used; cross-node rules are Go verifiers named by osvbng:validate | research/config-datastore.md; ADR 0019 | done | TestLoadRefusals (must and when refused by the loader); verifiers in osvbng-access and osvbng-network-instances |
| YM-10 | Every list is enclosed in a container holding nothing else; the list identifier differs from every sibling of its parent; list keys are quoted | OpenConfig style guide, list and schema usability | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) |
| YM-11 | Every container with data carries a config container and a config false state container; the state container re-exports the config leaves and adds the operational ones; a list key is a leafref to the key leaf inside config | OpenConfig style guide, modeling operational state, list; appendix | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup), TestOpenConfigKeyPattern (the key leaf and config/key born and kept as one value) |
| YM-12 | A leaf inside config or state never shares its identifier with a child of its grandparent, except the list key pattern | OpenConfig style guide, schema usability | done | follows from YM-11 (leaves live in config or state only); TestConventionsRefuseEachBreach |
| YM-13 | enum values and identities are UPPER_CASE_WITH_UNDERSCORES; identities are used where a value set is open to extension by another module | OpenConfig style guide, capitalization | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) |
| YM-14 | choice, presence containers and if-feature are not used; an explicit enabled or type leaf plus containers takes their place, with semantic validation in a verifier | OpenConfig style guide, choice, presence, feature; YM-9 | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) |
| YM-15 | Data nodes are defined in groupings and instantiated once with uses, with one xxx-top grouping per module so another module can instantiate the subtree | OpenConfig style guide, top-level data nodes vs groupings | done | review: osvbng-system, osvbng-user-planes, osvbng-network-instances and osvbng-access each define one xxx-top grouping instantiated once; no mechanical check |
| YM-16 | Regular expressions are written in a dialect both the schema and the loader accept (RE2 here, POSIX ERE for OpenConfig); patterns are anchored by the loader | OpenConfig style guide, regular expressions; osvbng-types | done | osvbng-types patterns are RE2, compiled and anchored by the loader (research/config-datastore.md); TestLoadRefusals |
| YM-17 | Every module carries a semantic version that moves with its content, in an extension the tooling reads | OpenConfig style guide, module version; RFC 8407 4.7 | done | TestConventionsRefuseEachBreach (the loader refuses the breach at startup) (the osvbng:version extension required on every module) |
| YM-18 | A subscriber's configuration is reached through named profiles referenced from the access object (circuit, group, protocol) and selectable per session by AAA; subscribers themselves are never configuration | Nokia subscriber-mgmt, Cisco dynamic-template, Juniper dynamic profiles, BBF subscriber-profiles; rule 8a | done | TestCircuitProfileReferenceMustResolve, TestUserReferencesMustResolve (design/subscriber-management.md: profiles by leafref, the precedence per kind, no subscriber in configuration) |
| YM-19 | The access-side object references a profile by name, the profile is found by a documented lookup (object, then its parent), and a missing reference is a configuration error, not a default | BBF bbf-subscriber-profiles (interface-stack walk), bbf-vlan-sub-interface-profiles | done | TestCircuitProfileReferenceMustResolve, TestUserReferencesMustResolve (a dangling leafref is refused at commit; the lookup is one step, design/subscriber-management.md) |
| YM-20 | A new access protocol, transport or service adds a module that augments the fixed roots with its own identity, profile list and session state; it changes no existing module (rule 9 questions 1 and 2) | CLAUDE.md rule 9; ADR 0028 consequences | done | TestASecondProtocolIsOneAugmentingModule (a stand-in protocol module loads under the conventions beside the product's), TestSubscriberProfileIsTheProtocolNeutralHub (the DHCPv4 profile holds delivery only; policy, service and pool sit on the subscriber profile every protocol shares); osvbng-ipam, osvbng-aaa and osvbng-ipoe are themselves augments |
| YM-21 | Nothing in the operator model names a UP-local handle; placement and identity are role names (rule 5); a non-VPP UP implements the same model (rule 9 question 3) | CLAUDE.md rule 5; ADR 0029 | done | review: the four step 3 modules name circuits, instances, profiles and the session id only; no UP, port or handle appears under subscriber-management (design/subscriber-management.md, pools) |
| YM-22 | The model carries the resilience vocabulary of TR-459 4.4 (logical port, resilience group, requested state, backup strategy) at the places the behavior attaches, so every feature's HA shape is in its module from the first commit (rule 10) | TR-459 4.4; ADR 0021, 0028 | done | TestSubscriberStateCarriesTheResilienceGroup (resilience-group and forwarding-member on every session); osvbng-access carries the group, members, requested state and the binding rides the circuit |
| YM-23 | The northbound serves configuration and operational state over gNMI with the model as the only surface, with publishing on change and on cadence | TR-459 R-57, R-58, R-61 (read as the operator's requirements on the CP, the Mi's data models being for future study); ADR 0019 | done | TestSubscribeOnceAndOnChange, TestSubscribeSampleAndErrors (ON_CHANGE and SAMPLE over the model); the subscribers tree is the session surface, filled at step 7 |
| YM-24 | Schema conventions YM-1 to YM-17 are checked mechanically at module load or in CI, so a module that breaks them never starts | ADR 0019 (a module that fails to load fails startup); ADR 0024 lifecycle | done | TestConventionsAcceptTheShape, TestConventionsRefuseEachBreach; config.New loads with WithConventions so a breach fails startup |

## Options the spec leaves open, and the choice

- **Combined NMDA tree or OpenConfig's config and state split.** RFC
  8407 4.23.1 says operational state SHOULD be combined with its
  configuration (one tree, config true and config false nodes side
  by side, the operational datastore holding the in-use values), and
  4.23.3 says new modules SHOULD be structured that way. OpenConfig
  predates NMDA and keeps explicit `config` and `state` containers
  in every subtree, with the state container re-exporting the config
  leaves; the style guide requires it and OpenConfig's reviewers
  expect it. Our datastore already follows RFC 8342 (intended equals
  running; operational served from component state trees with
  remnant and missing-resource semantics, CFG-42). The two are not
  in conflict: OpenConfig's `state` container is the operational
  datastore's view of that subtree, projected into a sibling
  container, and gNMI's GetRequest type (CONFIG, STATE, OPERATIONAL)
  selects the same thing either way. The choice: **adopt the
  OpenConfig split natively.** It is the one convention that cannot
  be retrofitted (every path under every list changes), the state
  container is exactly where step 7's applied-generation reporting
  and per-entity operational values land, and the public proposal is
  then a carve-out and not a translation. The cost is one extra path
  element in every reconciler decode, lab fixture and gnmic command,
  paid once in the migration of access and network-instances.
- **The OpenConfig list key pattern.** The key leaf of a list is a
  leafref to the same-named leaf inside `config`. The datastore has
  to treat the pair as one: on Set, a list entry whose `config/<key>`
  is absent gets it from the key, and a mismatch is refused
  (schema-level, not a per-module verifier). This is the known
  OpenConfig friction and it is handled once in the config package.
- **Roots.** RFC 8407 4.10 wants few top-level nodes organized by
  persistent concept; the style guide wants each in its own module
  with an xxx-top grouping. The roots are chosen by what OpenConfig
  already models, by what TR-459 names, and by what is ours alone:
  `system` (OpenConfig-shaped, ours today), `network-instances`
  (OpenConfig-shaped: the network-instance list with its interfaces
  association; our core interfaces become members of a network
  instance with a v6n augment for the UP placement and the loopback
  and uplink kinds, which OpenConfig has no words for because its
  interfaces are one box's), `user-planes` (v6n only: the UP
  inventory, its logical ports and the placement vocabulary of ADR
  0029, with no OpenConfig equivalent because OpenConfig models one
  device), `access` (v6n: circuits with the composed handover of ADR
  0028, resilience groups), `subscriber-management` (the BNG core:
  access protocol profiles per protocol, address pools, subscriber
  AAA with server groups reusing openconfig-aaa's groupings, service
  profiles, session defaults, and the config false `subscribers`
  state tree of sessions) and, as they arrive, `qos`, `nat` and
  `relay-agent` shaped after the OpenConfig models of those names.
  No `interfaces` root: a BNG CP's ports are per UP and are logical
  ports (TR-459 2.3), modeled under user-planes, and `interfaces` is
  reserved for the day a UP's full interface inventory is managed
  from the CP.
- **Profiles, not inline policy.** Every vendor read and BBF reach
  subscriber configuration through named profiles: Nokia's
  sub-profile and sla-profile selected by identification policy and
  RADIUS, Cisco's dynamic-template applied by the access protocol or
  RADIUS, Juniper's client and service profiles with RADIUS-driven
  activation, BBF's vsi-profile and subscriber-profile referenced
  from the interface with an interface-stack lookup. v0 had both:
  subscriber groups with inline leaves and named ipv4-profile,
  aaa-policy and service-group references, so a RADIUS override had
  no single mechanism. The choice: profiles are named list entries
  under `subscriber-management`; a circuit or group references the
  default profile by leafref; AAA may select another by name
  (attribute mapping at step 4), and the precedence is one documented
  rule per profile kind. Juniper's variable templating is not
  adopted: it makes a profile a program, and rule 8a's answer to a
  gap is a refusal, not a substitution.
- **Protocol extension points.** A new access protocol adds one
  module that defines an identity (base `ACCESS_PROTOCOL`), its
  profile list and its session state leaves, and augments the fixed
  roots; the same holds for transports (identity base `HANDOVER_
  PARENT` beside the port, pseudowire headend and VXLAN terminator of
  ADR 0028) and services. Identities rather than enumerations
  wherever another module must be able to add a value (YM-13).
- **Naming and vocabulary.** TR-459's words where it has them
  (logical port, subscriber session, resilience group, requested
  state, backup strategy, user plane), OpenConfig's where it has
  them (network-instance, interface-ref, server-group, config,
  state, enabled, description, counters), ours only for what neither
  names (handover, placement, impact class). Enumerations and
  identities move to UPPER_CASE (our current `dot1q`, `dhcpv4`
  enums migrate). Module names `osvbng-<function>`, prefixes
  `osvbng-<function>`, namespace `urn:v6n:osvbng:<function>` (decided
  2026-10-16), one top grouping per module.
- **Language usage.** must and when stay refused (YM-9). choice is
  dropped (the network-instances `kind` choice becomes a `type`
  leaf with identities and containers validated by a verifier),
  presence containers are not used, if-feature is not used (a UP's
  capability gates are runtime, advertised over the SCi, never
  schema). Defaults remain where the product needs an operational
  value (enabled true on a circuit), which the style guide allows
  when a feature specification requires it; each default's
  description says why.
- **Versioning.** A `osvbng:version` extension carrying a semantic
  version per module, moved with the content, so the public
  carve-out can carry openconfig-version from the start and so a
  controller can pin what it was written against. The extensions
  module stays minimal (validate, help, sensitive, version).
- **Conventions enforced by the loader.** goyang gives us the
  parsed tree; the config package checks YM-1, YM-2, YM-10, YM-11,
  YM-12, YM-13, YM-14 and YM-17 at load and fails startup, the same
  gate that refuses must and when today. pyang --lint is not added
  to CI (a Python toolchain for one check, against the minutes
  policy); the Go check is the gate and is itself unit tested.
- **The public carve-out.** The generic BNG core is `subscriber-
  management`, `access` without placement, the resilience group,
  and the `subscribers` state tree; `user-planes`, placement and
  impact classes stay v6n. The carve-out is proposed after step 4
  has run two access protocols and RADIUS against the modules, as a
  set of `openconfig-bng-*` modules in OpenConfig's namespace and
  style, with a documented mapping from `osvbng-*`; TR-459 vocabulary
  is what makes it vendor-neutral. Nothing in the native modules is
  written to make that cut harder: no v6n leaf sits inside a generic
  grouping, extensions are ours only.

## v0 behavior and audited defects

- v0's configuration was Go structs loaded from YAML (pkg/config/
  types.go): fourteen top-level sections, maps keyed by name for
  profiles, VRFs, QoS policies, service groups and interfaces, and a
  subscriber-groups section whose SubscriberGroup mixed selection
  (access types, VLAN ranges, session mode), inline policy (TPID,
  VRF, MSS clamp, PPPoE settings) and profile references (ipv4 and
  ipv6 profiles, aaa-policy, default service group, CGNAT, L2TP and
  L2GW blocks). Interfaces (interfaces.go) carried type, parent,
  VLAN id, bond, vxlan and pseudowire inline on one struct with a
  subinterface map, which is the "one handover shape in the config
  tree" lock-in rule 9 names.
- Audited defects (v0-parity-plan.md, config section): 141 dotted
  paths with handlers run as deltas in dependency order, a global
  lock, versions as change lists so rollback never worked, no
  confirmed commit, no node deletion, a startup file nothing read,
  twelve boot-time-only sections. The datastore (ADR 0019) already
  replaces the mechanism; this note replaces the shape: no inline
  policy on the selection object, no transport-specific struct, no
  map-of-structs vocabulary leaking into paths.
- v0 had no YANG and no operational state model; show commands were
  API handlers. Its session view (/api/show/subscriber/sessions) is
  the seed of the `subscribers` state tree.

## Oracles and real equipment

- gnmic 0.49.0 (the lab's operator): sends JSON_IETF updates on any
  path; the OpenConfig shape is what it was built against, so
  `--update-path /access/circuits/circuit[id=ac-1]/config` with a
  JSON body is its native form. The key pattern (key leaf plus
  config/<key>) is populated by gnmic from the path when the body
  omits it, which the datastore must accept.
- OpenConfig reviewers compile with `pyang --strict --lint` and the
  OpenConfig linter (oc-pyang); the style guide's schema usability
  rules are hard errors there. Our Go loader check mirrors them so a
  carve-out compiles first time.
- BBF TR-383 modules augment ietf-interfaces and ietf-system and use
  must and when freely (bbf-sub-interface-tagging, bbf-subscriber-
  profiles); their vocabulary is reused (profile, sub-interface,
  tag match, subscriber identification), their statements are not.
- Nokia, Cisco and Juniper all keep subscribers out of configuration
  and reach everything through profiles or templates selected at
  session time; none of them exposes a placement notion, because
  each models one box. That absence is why `user-planes` is ours.

## No-lock-in and resilience answers

- A second access protocol (PPPoE, L2TP): a new module with an
  identity, a profile list and session state leaves, augmenting
  `subscriber-management` and `subscribers`; no existing module
  changes (YM-20).
- A second transport: a new handover parent identity and its entity
  module augmenting `access`; the circuit, the tag stack and the
  resilience group do not change (ADR 0028, YM-20).
- A non-VPP UP: the model names logical ports, network instances and
  profiles; nothing in it is a VPP object or a sw_if_index (YM-21).
- Hardcoded policy: profiles are operator configuration selected by
  AAA; the model has no default profile content and the pipeline
  refuses a session with no applicable profile (YM-18, rule 8a).
- Resilience (rule 10): the resilience group lives under `access`
  with its members, requested state per member and backup strategy;
  a profile applies on every member identically; session state in
  `subscribers` carries the group and the member the session is
  forwarded on; nothing in the configuration model changes on a
  switchover, and the whole tree survives CP failover through the
  persistence of ADR 0019 (YM-22).

## Exit

- ADR 0030 accepted.
- The config package: OpenConfig list key handling, the convention
  check at load with unit tests for every rule it enforces, the
  `osvbng:version` extension.
- Migration PR: osvbng-system, osvbng-access and osvbng-network-instances
  rewritten to the decided shape with their verifiers, reconcilers,
  the compose rig document and the lab configurations; tests/01, 02
  and 03 green unchanged in what they prove; `make rig-check` green.
- Step 3's modules are written against ADR 0030 before their
  implementation; ledger rows YM-1 to YM-17 and YM-24 close on the
  loader check's tests, YM-18 to YM-23 on the step 3 modules and
  the lab suites that exercise them.
