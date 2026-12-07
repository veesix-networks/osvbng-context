# ADR 0028 - Composed circuit handover and the Srg wire shape at contract v0.2

- Status: Accepted (2026-10-16, Brandon: "go" on the step 2 research note).
  Decision 5's announce amended by ADR 0037: an rfc5227 ARP
  Announcement of each gateway per encapsulation, paced in bng_srg at
  one vlib frame per tick per group, not a gratuitous ARP per
  subscriber address in one burst.
  Decision 3 amended by ADR 0069: the Srg gains `local_addresses`,
  addresses every member owns and the active member advertises.
- Date: 2026-10-16
- Deciders: Brandon

## Context

The attachment circuit's transport is a oneof with one message per
kind (VLAN on a port, VXLAN, pseudowire, SR-MPLS placeholder). Each
kind repeats its own tag fields, and a shape such as a double-tagged
circuit inside a VXLAN or a pseudowire handover cannot be stated
without a new message. v0 could not express it at all: its circuit
was the VPP name `parent.svlan`, an exact C-VLAN was only a
classification key, untagged access was rejected and one access
parent was the limit (research/transport-composition-and-srg.md,
v0 defects 1 and 2). Rule 9 asks of every change whether a second
transport can be added without touching the code; the oneof answers
no.

The Srg entity carries a state, a virtual MAC, circuit ids, gateway
addresses and bare prefixes. TR-459 4.4.10 lists what a subscriber
group must carry over the SCi for resilience: a requested state
(Active, Backup, Track Logical Port), the associated logical port(s),
a backup strategy (full or partial), and per prefix whether to
advertise when backup plus the routing policy for active and for
backup. 6.7.6.1 limits modification to the state and the flags;
6.7.6.2 says a UP that still holds sessions for a deleted group
deletes them locally; R-33 and R-119 require the UP to signal the
group's operational condition; R-35 and R-117 require logical port
status. ADR 0021 committed to landing all of this at contract v0.2
before the first DHCP session. v0's group was elected between peers
by priority with none of these fields (v0 defect 3).

## Decision

**A circuit's handover is a parent plus an encapsulation stack, and
the Srg carries TR-459 4.4.10's resilience information with a
requested state the CP sets and an operational state the UP reports.**

1. **Composed handover.** `AttachmentCircuit` gains a `Handover`
   member in its transport oneof: `parent` (a oneof of `port`, a
   DataplanePort name; `pseudowire_headend` and `vxlan_terminator`,
   entity ids whose entities arrive with their own steps) and
   `repeated Tag stack`, outermost first, at most two. A `Tag` is
   `vid` 1 to 4094 or `any` (innermost only), with `tpid` DOT1Q or
   DOT1AD; unset means 802.1ad for the outer tag of a two-tag stack
   and 802.1Q otherwise (TR-459 R-139). An empty stack is an untagged
   circuit on its parent. `CircuitRef` gains the mirroring
   `HandoverArrival`. The three existing members stay accepted until
   the v1.0 freeze and are converted to the composed form at the
   driver's edge; new YANG and new fixtures use only the composed
   form. Minor revision under modeling rule 7.
2. **Logical port is the parent.** TR-459's logical port (2.3, 6.9.2:
   an opaque name that never carries tags) is the parent reference.
   Logical port resilience groups (4.4.9) are configuration in the
   access YANG as sets of (UP, parent) pairs.
3. **Srg at v0.2.** `requested_state` (ACTIVE, BACKUP,
   TRACK_LOGICAL_PORT) replaces `state`; `logical_ports` (parent
   references, exactly one under TRACK_LOGICAL_PORT); `backup_
   strategy` (FULL, PARTIAL; the CP refuses PARTIAL for a UP that did
   not advertise it); `prefixes` becomes `SrgPrefix` entries with
   `vrf_id`, `advertise_when_backup`, `active_policy` and
   `backup_policy`; `virtual_mac` and the gateway address lists stay;
   `ac_ids` is removed, since a circuit is in a group through its
   parent and a session through its own `srg_id`. The datastore's
   impact classifier makes a change of virtual MAC, id or logical
   port entity-disruptive, realized as delete then create on every
   member (6.7.6.1); state and prefix flag changes are hitless.
4. **Operational state is reported, not assumed.** StatusReport gains
   `SrgStatus{srg_id, operational_state, condition, detail}` sent on
   every change (R-33, R-119) beside `PortStatus` (R-35). Under ACTIVE
   and BACKUP the operational state follows the request once applied;
   under TRACK_LOGICAL_PORT it is the UP's own decision (behavior at
   step 8 with routing).
5. **Switchover procedure.** The CP sets the backup member ACTIVE,
   waits for its SrgStatus, then sets the former active BACKUP
   (4.5.47.2), with a per-group option to overlap both for speed. A
   UP becoming active installs any state it had not, adds the virtual
   MAC on the group's parents and sends the GARP and NA burst itself;
   becoming backup it removes the virtual MAC and stops answering.
   `SrgAnnounce` remains an operator-requested re-announce.
6. **Gateway replies are the UP's and gated.** ARP and NA for the
   group's gateway addresses on its circuits are answered with the
   virtual MAC when active and dropped when backup (6.2.2), in the
   dataplane: `bng_srg` in osvbng-vpp grows a responder for this,
   because VPP sources ARP replies from the receiving interface's
   hardware address and v0 answered from the control plane, which
   the contract forbids (ARP and ND never punt).
7. **Step 2 scope.** FULL backup strategy only; TRACK_LOGICAL_PORT
   and prefix assignment carried in the shape, behavior at step 8;
   downstream switchover in the lab through a static-route stand-in
   on a Linux core router until routing lands.

## Consequences

- Every later transport is one new parent entity plus one oneof
  member; the tag stack, the arrival, the Srg's logical port and the
  resilience group configuration never change. This is the yes to
  rule 9's second question that step 2 exists to prove.
- The driver stops keying circuits by VLAN shape and keys them by the
  contract id it already tags interfaces with (step 1b); the fake
  and the lab prove untagged, dot1q, exact qinq and inner-any qinq
  from the composed form.
- `make proto-breaking` is advisory on the v0 draft; the removal of
  `ac_ids` and the rename of `state` are the two breaking edits of
  this revision and are recorded here.
- A new dataplane node enters osvbng-vpp through the plugin review bar.
- The lab topology gains a second UP behind a containerlab bridge and
  a core router container; the step 2 exit asserts a hitless CP-
  managed switchover in both directions as sessions-flapped 0 with
  bounded violated flows.
- The research note's ledger (TRS-1 to 5, SRG-1 to 21) closes
  against the step 2 tests; SRG-19 and SRG-20 stay deferred to step 8.

## Alternatives considered

- **Keep one message per transport kind and add fields:** rejected;
  every combination is a new message and the YANG mirrors the
  explosion, which is the lock-in rule 9 forbids.
- **Peer election between UPs (v0):** rejected by ADR 0021 and the
  component design; the CP is the arbiter and the spec's model is
  CP-managed with bounded independent action.
- **Answer gateway ARP from the CP as v0 did:** rejected; it puts a
  per-subscriber control packet on the CPRi for every ARP and
  contradicts the contract's never-punt rule and 6.2.2.
- **Keep `ac_ids` on the Srg:** rejected; it duplicates membership
  derivable from the parent and would have to be maintained by hand
  as circuits come and go.
