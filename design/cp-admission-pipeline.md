# CP session admission pipeline

Living doc. The protocol-generic pipeline that turns CPRi frames into
installed sessions and back. Fixed direction from the establishment
-timing section of up-contract.md: one pipeline, protocol frontends at
the edges, immediate-vs-delayed as an install-timing knob, never
per-protocol shapes in the core. Consumes ADRs 0006/0007/0010/0011.

## Position in the CP

Per shard, exactly one pipeline instance runs inside the shard-leader CP
process (ADR 0011). Inputs: CPRi frames, timers (leases, lifetimes),
SessionEvents from the UP (keepalive timeout, quota), CoA/Disconnect
from AAA, admin actions from Mi. Outputs: desired-state entities written
to the shard journal (which the SCi applies to the UP), CPRi reply
frames, RADIUS accounting. The pipeline never touches the UP directly;
the journal is the only way state moves.

## Stages

1. **Trigger.** A frame or event nominates a circuit for work: DHCPv4
   Discover, DHCPv6 Solicit, PADI, L2TP SCCRQ toward the LNS, a
   TriggerRange first-frame, a data-trigger. Carries CircuitRef (raw
   port/VLAN arrival context, TR-459 packet-trigger flows). Dampening
   and per-AC storm controls live here, in front of everything.
2. **Identify.** Derive line identity: the S/C VLAN tuple is canonical
   (v0 convention: NAS-Port-Id from svlan.cvlan), MAC and protocol tags
   (option 82, PPPoE tags, DHCPv6 interface-id) are auxiliary evidence.
   Output: subscriber key. Per-key serialization begins here: one
   in-flight admission per subscriber key, later frames for the same
   key join the existing attempt.
2b. **Place** (ADR 0065 point 3, TR-459 4.4.3, 4.4.8, R-71, R-74).
   Choose the session's resilience group among the circuit's
   candidate groups (its `resilience-groups`, or every group of its
   port) whose active member is associated with its ports up: a key
   with a lease or a session context on record goes to its record's
   group, otherwise to the candidate whose active member is active
   for the fewest sessions, weighted by `max-sessions` when every
   candidate's active advertises it, ties by group name; no candidate
   refuses the admission by name. A member's `max-sessions` is also
   a gate (osvbng #1002): a user plane holds that many sessions of one
   kind and refuses the next, so a subscriber admitted past it had its
   address and nothing forwarding for it. Place refuses a subscriber
   with no session when any member of its placement, a backup member
   included since it holds the entity too, already holds that many of
   the frontend's kind, counting the subscribers on their way (the
   pending placements, kept for every circuit for this) but not the
   key's own; the refusal is counted `place-refused` and names the
   member. The count is by member and entity kind, kept as the load
   is and made again for a new view. Runs before the first reply because
   the PADO carries the group's virtual MAC and the OFFER its gateway,
   so AAA has no say in it. Output: the group, written into the
   admission record and the session context. The reply leaves from the
   chosen group's active member only; the same frame punted by another
   member of the port lands on this attempt through the per-key
   serialization and is dropped with a counter. Every frontend calls
   it at its trigger as it calls Identify; the frontend learns
   nothing of the rule.
   As built (vbng #485, `FrameContext.Place(key, carried)`,
   internal/cp/pipeline/place.go; design/access-handover-and-srg.md
   "The CP side"): the record is the session context, else the
   attempt in flight, else the placement pending for the key, else a
   bound lease's pool's group; `carried` is the group the protocol
   itself brought back from an earlier step (a PPPoE AC-Cookie, the
   PADO holding no state). A subscriber placed and not yet installed
   is a pending placement in memory: it counts in the load, so a
   burst of first frames splits between the groups, and it holds the
   group from the first copy of a first frame to arrive, so the copy
   another member punted is dropped and the active member's is the
   one answered, in either order. A circuit with one candidate group,
   or none, takes no rule and drops nothing. Admit places a frame its frontend did not, so no attempt
   is a record without its group. The stage also binds the frame's
   Allocator, which stamps the group on every address request (stage
   4 allocates from the profile's pool bound to it).
3. **Authenticate.** AAA resolution: RADIUS (PAP/CHAP for PPPoE via the
   frontend's PPP FSM, MAC/line auth for IPoE) or local policy.
   ADR 0007 blocking hooks attach here (decision enrichment), with
   declared timeouts and fail stance. Output: accept/reject plus
   service attributes.
4. **Address.** IPAM: pool selection, DHCP lease allocation, IA_NA and
   IA_PD, IPCP addresses, framed routes. Lease state is CP-only context
   in the shard journal (ADR 0011). Output: SubscriberAddressing.
5. **Resolve services.** Map attributes and policy to the
   ServiceBundle: QoS/scheduler refs, ACL chains, NAT pool and block
   (CP-centric allocation), quotas, stats interval, SRG placement and
   local_mac (virtual MAC when the AC is grouped), SteeringPolicy when
   that lands. ADR 0007 pre-install hooks may mutate within policy.
6. **Install.** Emit the session entity (and any supporting entities)
   to the journal; the SCi applies them. THE TIMING KNOB LIVES HERE
   AND ONLY HERE:
   - **Delayed (default):** install runs once, after stage 5, with the
     fully formed entity. TR-459 delayed creation flows.
   - **Immediate:** install runs early (after stage 2 for IPoE, after
     PADS for PPPoE) with a skeleton entity: MACs, AC, session id, no
     addressing; stages 3 to 5 then update the same entity. TR-459
     immediate creation flows. The skeleton is recorded in the journal
     as pending, so a CP crash mid-admission either resumes or cleanly
     withdraws it on recovery.
   Per-service configuration chooses the mode; the stages themselves
   are identical in both.
   The protocol's reply (the DHCPv4 ACK, the DHCPv6 Reply) leaves at
   the install's journal commit, not at the UP's report that the
   entity is programmed, so a packet the client sends from its new
   address inside the apply latency (milliseconds, more under host
   load) is dropped by the UP's anti-spoof filter as having no
   session. Kept deliberately (Brandon, 2026-11-03, after tests/14's
   INFORM sent 20 ms after the ACK was dropped): the client's own
   check before use covers the window, rfc2131 3.1 step 5 (the ARP
   check of the address) for IPv4 and DAD (rfc9915 18.2.10.1, DH6-81)
   for IPv6; waiting for the UP would put a round trip of the SCi
   into every admission. A scripted lab client that skips the check
   waits for the session in VPP instead (tests/osvbng.robot "Wait For
   Address In VPP").
7. **Steady state.** Renewals and rebinds (frontend), interim
   accounting from SessionStatsReports to RADIUS, CoA re-runs stage 5
   and applies the delta, SessionEvents feed termination or policy.
8. **Terminate.** Triggers: protocol release/terminate, lease or
   lifetime expiry, KEEPALIVE_TIMEOUT, QUOTA_EXHAUSTED policy, CoA
   Disconnect, admin clear. Withdraw entities via the journal, await
   the final=true stats report (guaranteed before deletion status,
   contract v0.1), emit accounting stop. Every terminate path
   converges on one routine.

## Protocol frontends

In code these live at internal/cp/<protocol> (ipoe, pppoe, ...) with
pure wire-format libraries beside them (internal/cp/dhcpv4, following
v0's pkg/dhcp4-vs-internal/ipoe split); the doc keeps the TR-459 word
"frontend", the tree does not, because the word reads as UI (Brandon,
2026-08-09).

ipoe, pppoe, lac, lns are frontends implementing a narrow interface:
classify CPRi frames into pipeline events, run their protocol state
machines (DHCP option handling, PPPoE discovery, the PPP LCP/auth/NCP
FSM, L2TP control channel), and render reply frames. All subscriber
-generic logic (identity, AAA, IPAM, services, install timing,
termination) is pipeline core. The test for leakage: adding a new
access protocol must not touch the core; changing install timing must
not touch a frontend.

LAC and LNS note (ADR 0071, 2026-12-01; "lac, lns" above are one
l2tp component, not two frontends). A LAC admission runs stages 1 to
3 (auth returns a tunnel set), then the pppoe frontend calls the
pipeline's handoff instead of stages 4 to 5: the PppoeSession is
installed first with no addressing (TR-459 6.4), the provider
registered for the tunnel type opens the session on a tunnel, and the
entity is changed in place with its bridge member. An LNS tunnel
group is an attachment circuit with an L2TP transport, and its
sessions run the full pipeline with the l2tp component as their
frontend. Tunnel control messages never pass the pipeline.

The kept request (ADR 0128, osvbng #854). Each frontend copies the
request a session was admitted on into its evidence through
`pipeline.KeptRequest`, which caps the copy at `RequestCap` (1024
bytes) and says when it cut one, which the frontend counts as
`request-truncated`. Where each copy is taken:

- ipoe: the DHCPREQUEST's options at the server's ACK and at the
  relay's (`Dhcpv4Evidence.request`); the client's whole DHCPv6
  message at the server's Reply and at the relay's, for a Solicit,
  Request, Renew or Rebind (`Dhcpv6Evidence.request`).
- pppoe: the PADR's tags at the PADS (`discovery_tags`), restored
  with the session; DHCPv6 inside a PPP session as ipoe's.
- l2tp: the LNS appends the ICRQ's AVPs and then the ICCN's as each
  is accepted (`call_avps`), counted once per call however many
  messages were cut.

The core never reads the bytes. `pipeline.RequestProbes` is empty in
a release; a build with the `requestprobe` tag fills it with one
reader per frontend, each using its own parser, and the restore logs
what each read of every session. That build is the later release of
ADR 0128 point 5 in tests/20-restart-survival and tests/46-l2tp-lns
(tests/lib/request-probe.sh).

## Concurrency and failure

- Serialization is per subscriber key, parallelism across keys; the
  shard is the outer boundary (one leader, ADR 0011).
- Every stage transition that must survive a crash writes the journal;
  everything else is recomputable. Recovery replays pending
  admissions: resume if the protocol exchange is still live (frontend
  decides), withdraw otherwise.
- Backpressure: pipeline depth is bounded per AC and per shard;
  overflow drops new triggers (protocols retransmit; ADR 0010
  discipline), never in-flight admissions.
- Idempotence: replayed frames (DHCP retransmits, PADR duplicates)
  land on the per-key serialization and re-emit the previous reply
  rather than forking state.

## Hook points (ADR 0007)

- post-identify: enrich subscriber key context (blocking, short).
- auth-decision: augment/override AAA outcome (blocking).
- pre-install: mutate ServiceBundle within policy (blocking).
- session-established / session-terminated: streaming, fire-and-forget.
Each hook declares timeout and fail-open/fail-closed; a dead plugin
degrades per declaration, never wedges the pipeline.

## Open items

- Pending-session entity: does the immediate-mode skeleton reuse the
  session entity with a lifecycle field, or a distinct PendingSession
  record journal-side only? Leaning journal-side only (the UP never
  needs to know).
- Data-trigger for IPoE static/unauthenticated tiers: policy shape.
- Admission rate limiting interplay with UP-side punt policers: one
  budget or two.
- Where DHCP relay modes (via-CP vs via-UP, TR-459 4.5.6/4.5.9) sit in
  the frontend interface.
