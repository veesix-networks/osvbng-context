# ADR 0123 - RADIUS attribute maps translate vendor attributes to and from osvbng's own

- Status: Accepted
- Date: 2026-12-20
- Deciders: Brandon
- Amends: research/radius.md's step 4 decision "No custom mapping
  machinery" (the CircuitID and RemoteID paragraph)

## Context

An operator replacing a Cisco or Juniper BNG has a RADIUS server that
answers in that vendor's attributes: Cisco-AVPair strings
(`addr-pool=POOL`, `primary-dns=192.0.2.53`) or Juniper's subscriber
VSAs under vendor 4874. osvbng reads the standard attributes and its
own Veesix VSAs, skips every other vendor's in an Access-Accept and
refuses them in a CoA-Request, so the operator has to rewrite their
RADIUS policy before osvbng acts on any of it (osvbng #833). Their
OSS may also expect the BNG's own request attributes, such as Cisco's
`circuit-id-tag`, which osvbng never sends.

research/radius.md decided at step 4 that no mapping machinery was
needed, because the code names every attribute it reads. v0 had one:
three tiers of mappings into a free-string attribute map, every rule
repeating its vendor id and type, a regex extract, no precedence and
no counter, and a mapped value that bypassed the checks a native one
had (research/radius-attribute-maps.md, v0 behavior). Brandon's
decisions on #833 (2026-12-20) bound the shape: native attributes win,
all three directions, the map selected per server group, vendor
definitions defined once and named, and the vendor files importable,
never loaded by default.

## Decision

**A RADIUS server group may select an attribute map. A map's reply
rules translate a matched vendor attribute into the attribute osvbng
already reads for a fixed target before the reader runs; its request
and accounting rules add a vendor attribute rendered from a template
to every Access-Request or Accounting-Request.**

1. **A dictionary of vendor attributes.** `aaa/radius/dictionary/
   attribute`: a name, a vendor id, a vendor type and a format (TEXT
   or INTEGER). Rules name an attribute by a leafref to it, so a rule
   naming an undefined attribute fails at commit. Only vendor
   attributes are named: a standard attribute is already read in a
   reply, and a request rule writing one could break the
   multiplicity tables.
2. **Maps and rules.** `aaa/radius/attribute-maps/attribute-map`, a
   named list of rules keyed by id, applied in id order. A rule has a
   direction: REPLY (the Access-Accept and the CoA-Request) with an
   optional literal `prefix` and a `target`, or REQUEST and
   ACCOUNTING with a `value` template. A server group's
   `attribute-map` leaf selects one map; a group without one behaves
   as before.
3. **Translation, never a second reader.** A REPLY rule's match is
   rewritten into its target's native attribute: SERVICE_PROFILE into
   Veesix-Service-Profile, IPV4_POOL into Framed-Pool, IPV6_POOL into
   Stateful-IPv6-Address-Pool, PD_POOL into Delegated-IPv6-Prefix-Pool,
   NAT_POOL into Veesix-Nat-Pool, UPSTREAM_RATE and DOWNSTREAM_RATE
   into the Veesix rate VSAs (a `unit` of KBPS or MBPS converted to
   kbit/s), BFD into Veesix-BFD, SESSION_TIMEOUT and IDLE_TIMEOUT into
   their attributes, DNS_PRIMARY and DNS_SECONDARY into the Microsoft
   DNS pair. The reader then runs unchanged, so a mapped pool the
   configuration lacks refuses the admission by name like a native
   one, and the tunnel rule and Service-Type checks apply. A value that
   cannot be read for its target is dropped and counted.
4. **Native wins.** A target the packet already carries natively is
   not overwritten; the mapped attribute is dropped and counted as
   shadowed. Between rules, the lower id wins.
5. **CoA through the client's group.** A dynamic authorization
   request is translated by the map of the server group its client is
   scoped to, so a mapped attribute is applied, or refused 401 or 407,
   as its native attribute would be; a vendor attribute no rule
   matches is still 401.
6. **Refused at commit.** A dictionary entry under the Veesix vendor
   or on a vendor type osvbng reads or sends natively (the DSL Forum
   pair, the Microsoft DNS pair), two entries on one vendor and type,
   a rule with the wrong fields for its direction, a unit on a target
   that is not a rate, a prefix on an INTEGER attribute, a format that
   cannot feed its target, a template naming an unknown variable.
7. **Counters per rule.** matched, shadowed, unusable and omitted on
   each rule's state, so a definition with the wrong number shows as a
   rule that never matches.
8. **Vendor files are imported, not built in.** The repository ships
   `docs/config/radius/cisco.json` and `juniper.json`, each holding only
   that vendor's definitions and a map named for it, every number and
   key sourced in research/specs/vendors/radius-vendor-attributes.md
   and loaded through the verifier by a unit test. An operator merges
   one with `osvbng set` and commits it; nothing is loaded by default.

## Consequences

- An operator can bring their existing RADIUS policy as it is for the
  targets osvbng has: pools, DNS, service profile, NAT pool, rates,
  BFD and timeouts. The VRF and QoS policy attributes both vendors
  send need targets the core lacks (osvbng #834).
- Request and accounting records can carry the vendor's own
  attributes beside the native ones.
- A wrong dictionary number fails silently on the wire; the per-rule
  counters are the only signal, and the docs say so.
- The translation runs on every Accept and CoA of a group with a map:
  a walk of the packet's Vendor-Specific attributes, off the packet
  path.
- research/radius.md's step 4 sentence on mapping machinery no longer
  holds; it points here.

## Alternatives considered

- **v0's free-string map:** a mapped value skipped every check the
  native attribute had, and a typo did nothing without a word.
- **A second reader writing AuthResult fields:** its own refusals,
  tunnel rule and CoA path, two copies of one table to keep in step.
- **Regex extraction:** every key in the vendor references is a
  literal prefix; a regex is machinery no case needs (rule 1).
- **Standard attributes in rules:** nothing to map in a reply, and a
  request rule writing one could duplicate an attribute the tables
  allow once.
- **Built-in vendor dictionaries:** loaded into every configuration
  whether used or not, and vendor facts in the code; the importable
  files keep them the operator's.
- **A map per policy:** a group fronts one RADIUS deployment, and a
  CoA client is scoped to a group, not a policy.
