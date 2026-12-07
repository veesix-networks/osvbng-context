# ADR 0083 - A backup member sends nothing from the group's virtual MAC, and a switchover closes with the active member's announce

- Status: Accepted (2026-12-04, Brandon, through the question tool:
  "a backup sends nothing", the recommendation, over a repeated
  announce and over a backup that sources its port MAC)
- Date: 2026-12-04
- Deciders: Brandon
- Issue: vbng #578
- Amends: ADR 0028 decision 5 (the switchover procedure), ADR 0035
  point 3 (a re-announce for PPPoE exists now), ADR 0037 point 8 (the
  gate it withdrew is back, on another arc and for another frame)
- Ledger: SRG-24, SRG-25

## Context

The nightly of 2026-12-04 failed tests/37-cgnat-pppoe: after the
switchover to up2 an upstream flow stopped for longer than the case
waits. It reproduces on fresh sessions and was measured with a
capture on both ports of the lab's access bridge.

The access network learns the group's virtual MAC from frames. At a
CP managed switchover (TR-459 4.5.47.2, ADR 0028 decision 5) the new
member is set active first, announces (an Echo-Request per PPPoE
session, ADR 0035; an ARP Announcement per gateway, ADR 0037), and
the old member is stood down one CP round trip later. Two things then
move the MAC back to the old member's port:

1. Until it is stood down the old member is active and forwards.
   About 30 ms of downstream leaves it after the new member's
   announce.
2. Once it is backup it still holds every session (TR-459 4.4.1: a
   backup "fully implements all aspects of the subscriber state") and
   still receives the downstream the core has not moved yet, about
   125 ms and 100 frames in the lab, more wherever routing converges
   slower. A session's rewrite carries the virtual MAC whatever the
   group's state, so every one of those frames is the MAC seen on the
   backup's port.

Upstream then follows the MAC to a member that drops it, until the
active member next sends a frame from the MAC. When it has downstream
to forward that is the next packet. When it has none it is the next
Echo-Request: a CGNAT subscriber whose translation state the new
member does not hold cannot receive downstream until its upstream
arrives, and an idle subscriber has none. That is up to one echo
interval, 5 s in the suite and 30 s by default.

TR-459 4.4 has "the entire network only consider one DBNG-UP as
active for any one subscriber session at any one time", and 4.4.6
gives the group one MAC "irrespective of the DBNG-UP that is
currently active". 4.5.47.2 has each member "indicate to the Access
Network" the forwarding state of its link (steps 2 and 6) and leaves
"the exact mapping of the preferred forwarding state to the underling
resiliency mechanism" to the UP. It does not say what a backup does
with traffic it still receives.

The design already held to "a backup sources nothing from the
virtual MAC" for what a member originates: the ARP and NA responders,
the RAs, the echoes (R-108), the announce. ADR 0037 point 8 looked
for an ICMP twin of the ARP case, found the backup refuses the
request at ethernet-input, and withdrew a gate as unreachable.
Transit downstream was never looked at.

## Decision

**A member sends no frame from the virtual MAC of a group that is
backup on it, and a CP managed switchover ends with the active
member announcing again once every member it stood down reports the
group backup.**

1. **The gate.** bng_srg, which owns the group's state and its MAC,
   runs a node on the interface output arc of a group's circuits and
   of their port. It drops a frame whose source MAC is the virtual
   MAC of a group that is backup there, and counts it. The feature
   is enabled on an interface only while such a MAC exists for it,
   so a member on which every group is active runs nothing. A MAC an
   active group of the same port also uses is not gated (TR-459 4.4.6
   lets groups share one). The gate follows the group's state in the
   same call that flips it, before anything is announced.
2. **Why there.** Every plugin's finished frame leaves through that
   arc: bng_pppoe's and bng_ipoe's encapsulation, bng_qos's dequeue,
   the punt egress. One gate covers every access protocol and the
   ones to come (rule 9, rule 10: no protocol-specific path), and
   the session plugins' hot paths are untouched.
3. **What it costs.** The downstream the core still routes to a
   backup during convergence is dropped instead of delivered. It was
   delivered at the price of the upstream. The loss is the core's
   convergence time and is counted on the node.
4. **The closing announce.** The order of 4.5.47.2 stands: the new
   member first. The reconciler remembers a group in which it stood a
   member down, waits until no stood-down member reports the group
   ACTIVE, and then sends the active member the SrgAnnounce action
   the contract already has. The commit converges after it. A
   backup's indication of step 6 on a learning network is its
   silence; the announce after step 8 is what leaves the MAC on the
   active member's port for good.
5. **The announce covers PPPoE.** bng_pppoe gains
   `bng_pppoe_group_announce` (api 2.1): the activation's walk for a
   group that is active already, nothing for one marked backup. The
   driver's `AnnounceSrg` calls it before the gateways' ARP
   Announcements, so the operator's `announce` action covers PPPoE
   sessions as well, which ADR 0035 point 3 had left for later.
6. **Under track-logical-port** the members decide by their link and
   the CP stands nobody down: no closing announce. The gate holds for
   every group whatever decided its state.

### The five questions

- A second access protocol: nothing to add. Its frames leave through
  the same arc and its sessions are announced by its own plugin's
  call beside bng_pppoe's in `AnnounceSrg`.
- A second transport: the gate reads the Ethernet source of the frame
  on the port. A transport whose frames leave a port with the group's
  MAC is covered; one that has no MAC on a port has nothing to steal.
- A non-VPP UP: the contract is unchanged. The rule is stated here
  for any UP: no frame from the virtual MAC while backup, and an
  announce on the SrgAnnounce action.
- Hardcoded policy: none. No timer, no repeat count.
- Backup here, active elsewhere: this is the rule for exactly that,
  in both directions of a switchover.

## Consequences

- An access network holds the virtual MAC on one port after a
  switchover, whatever the load on the CP or the members.
- The window in which upstream can reach the old member is the CP's
  round trip between the new member's announce and the closing one.
  It was up to an echo interval.
- A CP that fails over between standing the old member down and the
  closing announce does not send it: the debt is the reconciler's
  memory. The MAC then moves at the active member's next frame, as it
  did before. Recorded, not built: a journaled debt for a window of
  one round trip.
- A re-announce restarts the PPPoE echo stint of the group: miss
  counts start from zero, as at an activation.
- bng_pppoe is at api 2.1. A member with an older plugin is announced
  for its gateways alone, as before.

## Alternatives considered

- **The new member repeats its announce for a few seconds:** the
  backup keeps forwarding and keeps stealing between repeats; the
  count and the interval are numbers nobody chose; it multiplies the
  paced announce at scale.
- **A backup sources its port MAC:** nothing is lost for IPoE, but a
  PPPoE client that checks the AC's MAC drops the frames, and 4.4.6
  says the MAC toward a subscriber does not change.
- **Stand the old member down first:** contradicts the order of
  4.5.47.2 and makes the outage the whole of the CP's round trip in
  both directions.
- **The gate in each session plugin's encapsulation:** bng_pppoe has
  a group on the session, bng_ipoe has none; two gates, a per-packet
  read of the group on the hot path, and a third for the next
  protocol.
