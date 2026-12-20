# ADR 0124 - RADIUS names a session's network instance and its QoS policy

- Status: Accepted
- Date: 2026-12-20
- Deciders: Brandon
- Amends: ADR 0123 (point 3: four more targets)

## Context

RADIUS could not say which network instance a session is routed in,
nor which policer or scheduler it gets: the instance follows the
address pool, and the policers and the scheduler come only from the
service profile (osvbng #834). A RADIUS server set up for a Cisco or
Juniper BNG sends both: Cisco's `vrf-id=` and `sub-qos-policy-in=` /
`-out=` AVPairs, Juniper's Virtual-Router (26-4874-1) and
Ingress-/Egress-Policy-Name (26-4874-10, -11)
(research/specs/vendors/radius-vendor-attributes.md). Through the
attribute maps of ADR 0123 these had nowhere to land, and an operator
whose policy relies on them had to rewrite it.

Two facts of the existing design bound the instance. A session's
instance is its address's: the pool decides (ADR 0038, the ipam
module's network-instance leaf). And a subscriber profile's pools
share one instance (the pool-instances verifier), so no instance can be
chosen among a profile's pools. Cisco's own guide uses `vrf-id` with
the VRF's pool beside it and says VRF transfer of a live session is
not supported; it also uses `vrf-id` with Framed-IP-Address as the
session key of a CoA or a Disconnect, since an address is unique
within its VRF only.

## Decision

**Four Veesix VSAs and four attribute-map targets: the network
instance is a check on the session's pool and an identification in a
dynamic authorization request; the QoS policy names a policer per
direction or a scheduler downstream over the service profile's, in an
Accept and a CoA.**

1. **The attributes.** Veesix-Network-Instance (9),
   Veesix-Upstream-Policer (10), Veesix-Downstream-Policer (11) and
   Veesix-Downstream-Scheduler (12), strings, and the targets
   NETWORK_INSTANCE, UPSTREAM_POLICER, DOWNSTREAM_POLICER and
   DOWNSTREAM_SCHEDULER translating to them (ADR 0123 point 3). A name
   the configuration lacks refuses the admission (rule 8a). With a
   usable tunnel set they are ignored and counted, as the NAT pool is
   (ADR 0079 point 14).
2. **The instance is a check, never a selection.** Every family the
   session has a pool for, the Accept's or the profile's for its group,
   must draw from one in the instance named, or the admission is
   refused naming the pool and its instance; a session with no pool at
   all is refused. Selecting a pool by instance would invent policy the
   configuration cannot express (a profile's pools are in one
   instance).
3. **The instance identifies a session in a CoA or a Disconnect.** The
   session context records the instance its addresses are routed in
   (`network_instance`, the entity's vrf_id convention), refreshed with
   the addresses; a request naming an instance matches only sessions
   in it, and a name no instance has matches nothing (503). There is
   no transfer: the instance never changes on a live session.
4. **The QoS policy is a layer over the profile's.** The session
   context carries it (`aaa_qos`); every reader of a session's QoS (the
   entity's services, the capability gate, the subscriber state, the
   unpoliced-rate counter) takes the profile with the layer over it.
   The upstream policer replaces the profile's; a downstream policer or
   scheduler replaces the profile's downstream treatment, whichever it
   was. Veesix-Upstream-Rate and -Downstream-Rate still apply over the
   result (ADR 0060 point 7). A downstream policer and scheduler
   together are refused, and a scheduler needs a rate, the profile's
   `downstream-rate` or the provider's, as the profile's own does (ADR
   0060 point 4). In a CoA the names are in the mutable set: a
   downstream policer clears a scheduler the layer held and the other
   way round; a name the configuration lacks, both at once, or a
   scheduler with no rate for a matched session is 407 and nothing
   changes.
5. **The shipped files.** cisco.json maps `vrf-id=`,
   `sub-qos-policy-in=` and `sub-qos-policy-out=`; juniper.json maps
   ERX-Virtual-Router-Name (with `default:` dropped from
   `logical-system:routing-instance`) and ERX-Ingress-/Egress-Policy-Name.
   Junos names an interface policy there, which may hold filters as
   well as policers; the docs say so, and an operator whose server
   names filters drops those two rules.

## Consequences

- An operator brings Cisco and Juniper VRF and QoS attributes as they
  are, for VRFs whose pools the configuration has and for policers and
  scheduler profiles it defines.
- A RADIUS VRF on an IPoE circuit still needs the circuit's unnumbered
  interface to hold an address in the VRF pool's subnet, the IPoE
  server's rule for any pool; a PPPoE session does not.
- The scheduler profiles reach every user plane already (the qos
  reconciler projects all of them), so one named only by RADIUS is
  there when the session arrives.
- The capability gate (ADR 0060 point 8) is asked of the session's
  QoS with the layer over it.
- A policer or scheduler removed from the configuration while a
  session names it leaves that session unpoliced or unshaped that way,
  as a removed profile's would.

## Alternatives considered

- **Select a pool by the instance:** a profile's pools are in one
  instance, so there is nothing to select among; selecting from every
  pool of the instance would be policy no operator configured.
- **Move a live session's instance on a CoA:** Cisco's BNG refuses it
  and Juniper's VSA is not CoA-mutable; renumbering a live session is
  a feature of its own.
- **One QoS target naming a policer or a scheduler:** the name spaces
  are separate lists, and a name in both would be ambiguous.
- **Juniper's CoS attributes (CoS-Parameter-Type, Cos-Shaping-Rate):**
  typed strings with units and parameter codes, not a name; no
  translation without a parser per vendor.
