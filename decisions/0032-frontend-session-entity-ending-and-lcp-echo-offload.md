# ADR 0032 - The frontend supplies its session entity and its goodbye; the LCP echo is offloaded to the UP under one contract

- Status: Accepted (2026-10-18, Brandon: grilled in ten questions,
  every recommendation taken). Point 8 amended by ADR 0035: a port
  leaving backup sends each session's Echo-Request at once, paced,
  not one interval later.
  Amended by ADR 0043: the Frontend interface gains LinkMTU, the
  subscriber link MTU the core derives the MSS clamp from. Point 5
  amended 2026-11-10 (vbng #366): the gate asks the associated
  members; a member away does not refuse the PADI.
  Amended by ADR 0071: "the leakage test holds for L2TP after it"
  is true with three generic additions to the core (the tunnel set
  on AuthResult, the handoff interface, the entity-addressed
  inject), not with none.
- Date: 2026-10-18
- Deciders: Brandon
- Issue: vbng #144

## Context

Step 4 brings the second access protocol onto the pipeline (research/
pppoe.md). The core names the first one in three places: the install
stage builds an IpoeSession, the terminate routine deletes
`ipoe_session`, and Restore checks `HasEntity("ipoe_session")`
(internal/cp/pipeline/pipeline.go at osvbng 0b1bbc7). A PPPoE ending
that a timer, the operator or the UP starts has no frame to reply to
and needs a wire-level goodbye the core cannot write (Terminate-
Request, then PADT, injected by circuit and client MAC). The pppoe
frontend written against today's core would touch core files (rule 6:
a new access protocol touches no core file) or keep the goodbye and
the echo in the CP, which is v0's shape.

TR-459 requires the LCP echo offloaded to the UP (R-27 to R-29,
R-75, R-106 to R-108, 6.8.5, 6.9.8; ledger PP-80 to PP-88). The
contract has the shape: PppoeSession.lcp_echo_offload with
LcpEchoOffload {enabled, interval_seconds, max_missed}, the
`lcp_echo_offload` capability bit, and SessionEvent
TYPE_KEEPALIVE_TIMEOUT on the SCi (UpMessage arm 7). Nothing behind
it exists: the offload carries no magic numbers, so a UP could not
answer or verify an echo; the agent advertises no capability bits;
the CP keeps no association's Capabilities and its UpMessage switch
consumes no SessionEvent; osvbng-vpp holds bng_punt and bng_srg only.
The note decided (2026-10-18) that a UP without the capability has
its PPPoE sessions refused with a counter and that no CP-side echo
generator exists (v0's defect 3: Go timers per session). What was
left open is the contract between the CP, the agent and the
dataplane that the pppoe frontend, the agent and the bng_pppoe
plugin will all be written to, and the two seams on the core.

v0 kept the automaton, the echo and the goodbye in the CP, deleted
the session entity when the echo generator noticed, and left a
client's Terminate-Request with its dataplane state in place
(pppoe.md, v0 defects 3 and 9). That does not carry over.

## Decision

**The Frontend interface gains two methods, Entity and Ending, so
the core builds and deletes a session without naming its protocol
and every ending, whatever started it, lets the owning frontend say
goodbye. One TerminateCause enum rides every ending. The LCP echo
runs on the UP under the contract below, gated by the capability on
every member of the group; the CP answers echoes only where the UP
cannot and generates none, ever.**

1. **Frontend.Entity** (`Entity(sc *SessionContext, common
   EntityCommon) *upv1.Entity`). The core builds `common` (the
   session id, the circuit, the client MAC, SubscriberAddressing from
   the binding, ServiceBundle from the service profile) and the
   frontend wraps it in its entity kind and adds its own fields from
   the context's protocol arm (for PPPoE: the session id on the wire,
   `ppp_mtu`, the offload with both magics). Commit calls it right
   after the context record is journaled (RS-2). The consequence is
   the point: everything the entity needs is on the session-context
   record (RS-3), so the frontend's memory holds nothing a restore
   cannot rebuild. Terminate and Restore find the entity type through
   the frontend registered for the record's `access_protocol`, so no
   journal field is added. Restore keeps withdrawing a context whose
   entity the store lacks (design/subscriber-management.md); Entity
   makes a re-assert from the record possible later and it is not
   taken now.
2. **Frontend.Ending** (`Ending(sc *SessionContext, cause
   TerminateCause)`), called exactly once per ending by the one
   routine after the journal holds the deletions: the entity is
   withdrawn first, because the goodbye is injected by circuit and
   client MAC toward the circuit's active member (ADR 0029) and
   needs no entity, which is the order TR-459 4.5.41's figure allows.
   The call is synchronous and never blocks: the frontend does its
   goodbye on its own closing set (PPPoE: Terminate-Request with
   Max-Terminate 2 at the Restart timer then PADT for a live peer,
   PADT alone for a dead one, nothing at all for a PADT received;
   pppoe.md, Termination) and the routine does not wait. It runs on
   every path, Restore's withdrawals and the server's drops included;
   the frontend reads the cause to choose the goodbye. The ipoe
   frontend's Ending is a no-op. A CP restart inside the closing
   set's 3 s loses nothing of value.
3. **TerminateCause** is one enum in the journal proto with the
   rfc2866 5.10 names and values (User Request 1, Lost Carrier 2,
   Lost Service 3, Idle Timeout 4, Session Timeout 5, Admin Reset 6,
   NAS Request 10, User Error 17), used by the core, the frontends
   and the aaa component alike; `Terminate(key, cause)` on the frame
   and the timer paths; the trigger map is radius.md's table (DHCP
   RELEASE, LCP Terminate-Request and PADT are User Request; lease
   expiry and KEEPALIVE_TIMEOUT are Lost Carrier; the server's drop
   under ADR 0026 point 4 is Lost Service; DECLINE is User Error).
   ADR 0033 journals it on the context for the accounting stop. A
   core-private trigger enum mapped to rfc2866 inside the aaa
   component was rejected: the mapping would mirror the enum one to
   one.
4. **The KEEPALIVE_TIMEOUT path.** The server publishes every
   SessionEvent on the bus (`TopicSessionEvents` beside
   `TopicSessionsDropped`, keyed by the logical UP); the pipeline
   maps the session id to its key and runs the one routine with
   Lost Carrier under the key's lock. An event from a member that
   placement does not name as the circuit's active at receipt is
   dropped and counted (R-108: a backup never generates, so such an
   event is stale or the member misbehaves); an event for an unknown
   session id is counted and dropped; a repeat for a session already
   ending is a duplicate, counted and dropped. There is no
   protocol-specific HA path; the same handler takes
   QUOTA_EXHAUSTED later.
5. **The capability gate** (PP-82). The server keeps each
   association's Hello Capabilities; the core exposes them to
   frontends through the FrameContext, answered over every member
   placement names for the circuit's group; the pppoe frontend checks
   `lcp_echo_offload` at the PADI, before any PADO, so no session id
   is consumed and the client sees silence, a counter and a log line
   naming the UP. Every member must advertise it: a backup without it
   could not take the session over (rule 10). The agent sets the bit
   only when its dataplane driver reports the pppoe plugin loaded
   with echo support, never unconditionally; until the plugin lands
   in osvbng-vpp, every PPPoE PADI is refused by this rule, which is
   the honest state.
6. **What the offload carries** (PP-87). LcpEchoOffload gains
   `tx_magic` (ours, placed in every Echo-Request and Echo-Reply the
   UP generates; zero when the peer Configure-Rejected our
   Magic-Number, PP-54) and `rx_magic` (the peer's; zero means absent
   and the UP verifies nothing). A non-breaking addition, shared by
   L2tpSession's LcpEchoOffload field. Both magics also live in the
   session context's pppoe arm, which is what Entity rebuilds from.
7. **The UP's rule, for a session whose SRG is active on this UP**
   (PP-84, PP-86), to which the bng_pppoe plugin and the agent are
   written: generate an Echo-Request every `interval_seconds`
   carrying tx_magic; answer every received Echo-Request with an
   Echo-Reply carrying tx_magic and the Data copied (rfc1661 5.8); a
   received Echo-Reply whose magic differs from a set rx_magic is
   dropped and counted; a miss is an interval that passed with no
   valid Echo-Reply since the last Echo-Request, and subscriber data
   traffic does not reset the count (rfc1661 5.8 is the only
   liveness signal the spec gives); on the `max_missed`-th miss the
   UP emits KEEPALIVE_TIMEOUT, stops generating, keeps forwarding and
   keeps the entity until the CP deletes it (the UP never ends a
   session on its own: ADR 0022, TR-459 4.5.40); while timed out and
   the entity exists it re-emits the event once per interval (a
   bounded repeat, no acknowledgement on the SCi), and a valid
   Echo-Request or Echo-Reply from the peer clears the state and
   resumes generation (the UP reports facts, the CP decides; an
   ending already running still deletes the entity). Echo frames are
   never punted while the offload is enabled; every other LCP code
   is punted to the CP as today.
8. **Backup and disabled** (PP-81, PP-85). On a member whose SRG is
   in backup state the UP generates nothing, answers nothing (an
   inbound Echo-Request is dropped like every gateway reply ADR 0028
   point 6 gates) and counts no misses; on becoming active the miss
   count starts at zero and the first Echo-Request leaves after one
   interval. Disabling per session (R-28) is `enabled=false` on the
   entity, which the pppoe profile expresses as `echo-interval 0`
   (rule 8a: the operator's choice, default 30): the UP then punts
   LCP echoes to the CP like any LCP frame, the CP answers
   Echo-Requests and generates none, and the session lives until the
   client ends it or a timeout does. The same CP answer path serves
   the window between LCP Opened and the install (PP-83), which is
   the Authentication and NCP window.

Ledger mapping: PP-80 the entity's LcpEchoOffload requests the
offload and the Apply's EntityStatus confirms it; PP-81 point 8;
PP-82 point 5; PP-83 point 8 for the answer half, and the generation
half of R-75 is read as satisfied by the offload being the only mode
(the note's decision of 2026-10-18); PP-84, PP-86 and PP-87 points 7
and 6; PP-85 point 8; PP-88 points 2 and 3, with the accounting stop
of ADR 0033. Each row closes with the test the design doc names, not
with this ADR.

## Consequences

- The pipeline core stops naming a protocol: `install` becomes a
  call to the frontend's Entity, `terminate` and `Restore` ask the
  frontend for the type. The ipoe frontend gains Entity (the
  IpoeSession it builds today) and a no-op Ending; the leakage test
  of rule 6 holds for PPPoE and for L2TP after it.
- The Frontend interface is three methods wider (Entity, Ending and
  the protocol identity the core routes by); the FrameContext gains
  the capability accessor; the server keeps Capabilities per
  association and publishes SessionEvents; TerminateCause enters the
  journal proto and Terminate's signature.
- The contract moves: two fields on LcpEchoOffload, non-breaking,
  with `make proto-breaking` as the proof.
- osvbng-vpp gains the bng_pppoe plugin written to point 7 and 8, and
  the agent the capability bit and the event; until then PPPoE is
  refused everywhere by point 5. That work is its own issues in
  osvbng-vpp and osvbng.
- A dead peer costs `interval_seconds` times `max_missed` (90 s by
  default) before the ending, plus one interval per lost event; a
  CP outage longer than that leaves the session until the CP is back
  and the next repeat lands.
- Subscriber traffic never keeps a session alive on its own: a
  client that drops its PPP stack but keeps sending frames is ended.
  That is the spec's reading and bngblaster's and pppd's.

## Alternatives considered

- **A constructor closure per Commit** (the note's wording): keeps
  the magics in the frontend's memory and gives Restore nothing to
  rebuild from; rejected for a method over the record.
- **The core builds every entity kind** by switching on the access
  protocol: rule 6's leakage, rejected.
- **The goodbye before the deletions**, as TR-459 4.5.41's figure
  orders it: the inject needs no entity and the figure's order is
  not a requirement; rejected so that the journal holds the ending
  before any wire activity.
- **No goodbye on Restore's withdrawals**: a live client would wait
  for Max-Configure instead of redialing on a PADT; rejected.
- **A core-private cause enum** mapped to rfc2866 in the aaa
  component: a second enum and a one-to-one table; rejected.
- **Trust KEEPALIVE_TIMEOUT from any member**: a stale backup could
  end a live session; rejected.
- **Check the capability at Commit**: the client would see a PADS
  then a PADT; rejected for the PADI.
- **Data traffic resets the miss count**: vendor-style tolerance not
  in rfc1661; rejected.
- **The UP black-holes on timeout**: the UP would end a session on
  its own, against ADR 0022; rejected.
- **The backup answers Echo-Requests**: two members answering one
  peer; rejected (R-108, ADR 0028 point 6).
- **No disable leaf**: R-28 is a MUST and disabling is operator
  policy (rule 8a); rejected.
- **Emit the event once only**, or **acknowledge it on the SCi**: a
  lost event would wait for the fault window, and an acknowledgement
  is a contract change for a case a per-interval repeat covers;
  rejected.
- **A CP-side echo generator as a fallback**: v0's machinery, Go
  timers per session; rejected in the note on 2026-10-18.

## Amendment (2026-11-10, vbng #366): the gate asks the associated members

Point 5 says "every member must advertise it", and the server answers
absent for a member that is not associated, so a group with its backup
down refused every PADI by the absent member's name (tests/23-hw-x520
found it with up2 stopped). TR-459 4.5.47.1 establishes a resilient
session on the active member after authentication and then on each
backup, with no step conditional on another member; R-174 retains and
switches over on a member's loss and never refuses new sessions
(research/srg-admission-with-a-member-absent.md, SGA-1 to SGA-3).
Brandon decided, grilled in six questions, every recommendation taken:

1. The PADI gate, and the IPv6CP gate of the session's IPv6 half (ADR
   0040 point 11 as it applies to PPPoE), ask the members of the
   circuit's group that are associated. A member that is not
   associated is skipped: it holds no session until it returns, and
   its return projects the group's sessions to it by its full sync
   (ADR 0046 point 1, SGA-4). A member that is associated and lacks
   the capability refuses by name as before: that is the persistent
   misconfiguration rule 10 meant the gate to find, a box in a PPPoE
   group with no echo offload. "Every member" in point 5 reads "every
   associated member" from here on.
2. A member associated with a Hello that advertises no capability yet
   (the SCi associates before VPP is attached; the agent re-associates
   once attached) is associated, and refuses for those seconds; a
   client resends its PADI (rfc2516 5.1, bngblaster every 5 s). The
   transient case is not hidden behind the persistent one.
3. An admission with a member away is logged by the frontend naming
   the circuit and the absent member, and counted ("admitted: member
   absent") beside the refusal counters.
4. A member that associates without PPPOE in its access technologies
   is not handed the group's PppoeSession entities to refuse one by
   one: the server keeps them out of that member's desired state
   (`reachesLocked`, the rule the full sync, the audit and the apply
   fan-out share), logs it once per association by member and
   technology, and its next Hello with the technology, which the
   agent sends on any capability change, carries them in its full
   sync (SGA-6). The finer bits (`lcp_echo_offload`, `ipv6`,
   `nd_offload`) stay with the driver's refusal at apply.
5. The Promoter (ADR 0046 point 2) stays unaware of capabilities: a
   member in a group without the plugin is refused by name from the
   group's first PADI, long before any promotion.
6. Point 4 applies to a Hello that names at least one access
   technology (Brandon, 2026-11-11, after tests/20): the agent's
   first Hello of a life goes out before its dataplane is attached
   and names none, and withholding against it had the agent's sweep
   delete the sessions its mirror had restored, re-added at the
   re-association seconds later. A Hello naming no technology says
   nothing yet and is handed everything; a box that truly runs no
   session technology keeps them pending as before, its admissions
   refused by name at the gate (point 2 stands for the gate).

tests/10-pppoe-switchover proves it: the backup stopped dead, a
subscriber admitted through the active, the backup booted and holding
the session from its full sync, a switchover to it with no flap.
