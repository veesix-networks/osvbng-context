# ADR 0069 - L2TP resilience: a tunnel belongs to one resilience group and its endpoint is a local address of the group

- Status: Accepted (2026-12-01, Brandon: D1 of research/l2tp.md and
  Q1, Q2, Q10 and Q14 of the grilling for vbng #533, through the
  question tool, every recommendation taken)
- Date: 2026-12-01
- Deciders: Brandon
- Amended by: ADR 0079 point 13 (point 5's "it forwards nothing for
  the tunnel": a backup member forwards the data that arrives, as
  TR-459 4.4.1 and bng_pppoe have it, and gates only the offloaded
  echo) and ADR 0080 point 7 (a backup's copy of a control message
  is dropped at the driver edge)
- Issue: vbng #533
- Research: research/l2tp.md, "Findings behind the rule 9 and rule 10
  answers" 5 and "No-lock-in and resilience answers"
- Amends: ADR 0021 (its sentence on L2TP), ADR 0028 point 3 (the Srg
  gains a resource)
- Ledger: L2TP-83, L2TP-107 to L2TP-114, L2TP-183 to L2TP-185,
  L2TP-TR-10, L2TP-TR-11, L2TP-TR-23

## Context

Without this decision an L2TP subscriber is the one subscriber a UP
failure ends. TR-459 4.4 leaves LAC, LTS and LNS resilience for
further study and says the same of SGRP for "PPP sessions over
L2TP". Rule 10 and ADR 0021 require a hitless switchover for every
feature with no protocol-specific HA path. Both cannot be read as
"follow the standard", so rule 3's extension clause applies: what
follows extends TR-459 4.4, is documented as an extension and is
capability-advertised.

What the peer knows of us is one address, one UDP port and one
tunnel id, and rfc2661 8.1 says they "MUST remain static for the
life of the tunnel" (L2TP-185). On the access side the group's
virtual MAC and gateway addresses make the members look the same.
On the core side the Srg carries only `SrgPrefix`: a prefix that is
advertised with a blackhole static (ADR 0038 point 5), never an
address a member owns, and `CoreInterface` addresses are per UP. The
contract's L2TP entities name no group, and `nonResilientLocked`
deletes them when a member is lost. ADR 0021 says tunnels are
"journaled and projected like sessions" as if that shape existed.

v0 pinned a tunnel to the node that opened it and synced nothing
(research/l2tp.md, v0 HA and restart). Nokia documents the same
model. Data channel sequence numbers are the one per-packet state
(rfc2661 5.4) and ADR 0031 point 10 bars UP-to-UP sync.

## Decision

**A tunnel belongs to exactly one resilience group. Its local
endpoint is a local address of that group, a new generic resource of
the Srg that every member holds and the active member advertises.
The tunnel and its sessions are projected to every member, the peer
never sees a switchover, and the one stated limit is data
sequencing.**

1. **One group per tunnel.** A LAC session's group is its PPPoE
   circuit's, chosen at the PADO before AAA names the LNS (ADR
   0065), so a LAC holds one tunnel per (LNS, group, and
   Tunnel-Assignment-ID when RADIUS names one): every session on a
   tunnel moves with it. An LNS tunnel group (ADR 0071) is bound to
   one group by configuration and the Place stage has nothing to
   choose for it.
2. **The Srg's local address.** The Srg gains `local_addresses`, a
   repeated `SrgLocalAddress`: the address, the network instance,
   `advertise_when_backup`, `active_policy` and `backup_policy`, as
   `SrgPrefix` has them. Every member of the group owns the address
   in that instance whatever its state (it accepts packets addressed
   to it and sources from it) and advertises it as a host route by
   the group's state, with the machinery that moves the group's
   prefixes and with no blackhole static. The resource is not named
   for L2TP: a later service that terminates on a group-owned
   address uses it unchanged.
3. **One address per group, instance and family.** The verifier
   refuses a second local address of one family in one network
   instance of a group, and an address held by two groups. The LAC's
   tunnel source is therefore found from the session's group alone:
   the group's address in the tunnel's instance, of the family of
   the LNS's address. A group with none there cannot open the
   tunnel, and the admission is refused as an Access-Reject would
   be (rule 8a: nothing guessed). A RADIUS Tunnel-Client-Endpoint
   that names another address is the same refusal. An operator who
   wants a second LNS address on the same members makes a second
   group. Reopened by an operator who needs two on one group.
4. **What is projected.** The L2tpTunnel carries its group and is
   placed on every member. So is every LNS session's L2tpSession,
   and every LAC session's PppoeSession with its bridge member (ADR
   0073). Tunnel ids and session ids are chosen by the CP, never by
   a UP; with the addresses and the peer's port they are protocol or
   operator data and mean the same on every member (rule 5). No pool
   index, interface index or table id leaves a driver.
5. **What changes on a group state change.** Nothing in a tunnel or
   a session. A backup member holds the same entities with its gate
   closed: it forwards nothing for the tunnel, generates no LCP echo
   for an LNS session (R-108, L2TP-TR-23) and redirects no control
   message. The control channel does not move, because the CP runs
   it (R-43, R-44): Ns, Nr and the retransmission queue are
   untouched. The CP sends through the group's serving member (ADR
   0067); a control message in flight through the old active is lost
   and retransmitted by its sender (ADR 0010).
6. **The sequencing limit.** We never ask for data sequencing. When
   a peer does (Sequencing Required, L2TP-83, L2TP-109; or an LNS
   that sends Ns, L2TP-112) we honour it. The transmit Ns is per
   session on the serving UP and restarts at a switchover, so a peer
   that reorders by Ns can discard until it resynchronises. With
   sequencing off, which is every oracle's and every documented
   vendor's default, the switchover is hitless. The limit is
   recorded here and in the operator documentation, and data
   sequencing is a capability a UP advertises. rfc4951 3.2.3 is the
   standard remedy and is deferred with ADR 0070.
7. **A member lost.** With the group on the tunnel and on the
   session, an L2TP entity follows the group rule of ADR 0046 like
   any other. The "no circuit, delete" arm of `nonResilientLocked`
   has no L2TP entity left to catch. ADR 0026's fault window applies
   to a UP's own entities unchanged.
8. **A group with no logical port.** A group that holds only LNS
   tunnel groups has no access port. It moves by the CP's request
   alone: the operator's commit, a member lost (ADR 0046), an
   isolated active member (ADR 0067). TRACK_LOGICAL_PORT needs
   exactly one logical port and is refused for it.
9. **The extension is advertised.** A UP advertises that it holds
   Srg local addresses. A group with a local address is refused by
   name on a member that does not, never worked around.
10. **The exit test.** A two-UP group with a LAC tunnel and an LNS
    tunnel group: a switchover in both directions with the peer's
    tunnel and sessions never leaving Established, sessions-flapped
    0 and flows verified, once per underlay family.

### The five questions

- A second access protocol: the local address and the group on the
  entity say nothing of L2TP's messages; a second tunnelled access
  uses both.
- A second transport: the tunnel is routed in a network instance and
  the underlay beneath is the instance's business.
- A non-VPP UP: it must own an address in an instance and advertise
  a host route by group state, which is what it does for a prefix.
- Hardcoded policy: none. The address, its instance and its policies
  are the operator's leaves.
- Backup here, active elsewhere, both directions: points 4 to 6, the
  same projection as every session, no L2TP-specific path.

## Consequences

- srg.proto gains one message and one field (ADR 0073). bng_srg and
  the routing driver gain the owned address and its host route.
- The access YANG's group gains the local address list, and the
  verifier its two refusals.
- L2TP is resilient from its first commit, at the price of a core
  address per group per instance that the operator must plan.
- A peer that requires data sequencing gets a switchover that is not
  hitless. Nothing on the rig can prove sequencing at all
  (research/l2tp.md, Exit), so the limit is stated, not measured.
- ADR 0021's "phase 2" for L2TP is WP10 (M3) in the plan being
  worked, and its "journaled and projected like sessions" is this
  ADR and ADR 0070.

## Alternatives considered

- **Tunnels pinned to one UP:** v0's and Nokia's model, the
  non-resilient default rule 10 bans.
- **One tunnel per member, sessions moved by re-signalling:** a
  protocol-specific HA path, banned by name.
- **A flag on SrgPrefix:** one message would then mean both a
  blackholed pool and an owned address.
- **A field named for L2TP:** a second tunnel protocol adds a second
  field, a no to rule 9.
- **Several named addresses per group:** more to configure and to
  verify for a need nobody has stated.
- **Refuse a peer that requires sequencing in a resilient group:**
  no silent loss, but such a peer could never use a resilient group.
