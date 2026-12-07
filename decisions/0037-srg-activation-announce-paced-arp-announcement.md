# ADR 0037 - The bng_srg activation announce is an rfc5227 ARP Announcement of each gateway per encapsulation, paced in the plugin at one vlib frame per tick per group, never a burst and never from a backup

- Status: Accepted (Brandon, 2026-10-19, grilled in six questions,
  every recommendation taken). Amends ADR 0028 decision 5 and closes
  ADR 0035 point 6.
- Date: 2026-10-19
- Deciders: Brandon
- Issue: vbng #164

## Context

A member becoming active sends its announcement for every IPoE
session in one `bng_srg_announce` call (ADR 0028 decision 5,
internal/dataplane/vpp/srg.go announceSrg): the driver walks its
registry, one entry per session with the session's address and its
circuit's tags, and bng_srg builds and transmits every entry in the
binapi handler, in batches of a vlib frame but all in the one call.
ADR 0035 banned that shape for PPPoE: tens of thousands of frames
built on the UP's main thread in one tick, a flood toward an OLT that
polices control traffic, and left bng_srg's announce to this issue
with the rule every activation announcement follows (point 6: paced,
one frame per tick as the floor, the steady rate of the thing
announced as the ceiling where one exists, never every entry in one
call).

Reading rfc5227 for the issue (it joins the corpus with rfc826 in
this change) found the frame itself wrong. The announcement bng_srg
sends is an ARP Reply, broadcast, whose sender IP address is the
SUBSCRIBER's address and whose sender hardware address is the group's
virtual MAC. rfc5227 2.4 defines exactly that frame, received by the
subscriber, as a conflicting ARP packet: "if a host receives an ARP
packet (Request or Reply) where the 'sender IP address' is (one of)
the host's own IP address(es) configured on that interface, but the
'sender hardware address' does not match any of the host's own
interface addresses, then this is a conflicting ARP packet", and the
host MUST respond by (a) ceasing to use the address, (b) defending it
once, or (c) ignoring it. Every switchover was telling every
conforming subscriber that someone else holds its address. The
subscriber's address has no business in the frame: what the announce
exists for is the access network's MAC learning (TR-459 4.5.47.2),
which a bridge or an OLT does from the source MAC of any frame on the
port and VLAN, and the address a BNG may announce is its own, the
gateway address the group answers for (TR-459 4.4.6, 6.2.2).

rfc5227 1.1 defines the ARP Announcement: an ARP Request, broadcast,
sender hardware address the sender's own, sender and target IP
address both the address being announced, target hardware address
all zeroes. Section 3 says why it is a Request and not a Reply: every
host accepts a broadcast Request, some ignore an unsolicited Reply.
rfc826's packet reception merges the sender pair into any cache that
already holds the sender's address, so a host that holds the gateway
keeps the virtual MAC, which never changed.

An IPoE session has no interval to pace against, so the rate is the
decision of this ADR. v0's switchover GARP flood was one burst per
switchover from the control plane for the gateway addresses
(research/transport-composition-and-srg.md, the v0 notes); nothing of
it is ported.

## Decision

**A member becoming active announces each gateway address of the
group once per encapsulation its sessions use, as an rfc5227 ARP
Announcement sourced from the virtual MAC. The driver builds the
list from its sessions, deduplicated, and sends it in its one call as
today; bng_srg queues it per group and sends it at one vlib frame
per one-second tick per group, the first frame the instant the call
arrives, never from a backup group.**

1. **The frame (rfc5227 1.1, section 3; rfc826).** An ARP Request,
   Ethernet destination broadcast, source the virtual MAC, with the
   entry's tags; sender hardware address the virtual MAC, sender and
   target protocol address the gateway address, target hardware
   address zero. One per entry; rfc5227 2.3's ANNOUNCE_NUM of two is
   the address acquisition procedure's, and this is not an
   acquisition: the address and the MAC are unchanged, only the port
   behind the MAC moved. The IPv6 half (an unsolicited NA, rfc4861
   7.2.6) follows the same rule at step 6: the target is the
   gateway's address, never the subscriber's.

2. **The entries.** The driver derives them from the sessions it
   holds on the group's ports: the distinct (circuit, outer tag,
   inner tag, outer TPID) encapsulations of those sessions, each
   paired with every gateway address of the group, sorted so an
   entry's slot is reproducible. A circuit with no session announces
   nothing: nobody behind it has learned the MAC, and a new
   subscriber's DHCP is broadcast and the gateway's ARP reply from
   the active member teaches the bridge by itself. An inner-any
   circuit never appears, its IPoE sessions are refused at the
   install (ADR 0036 point 4). A 10k-subscriber N:1 VLAN therefore
   announces once per gateway; a 1:1 port announces once per circuit.
   The `srg announced` log line counts entries, not sessions.

3. **The rate.** One vlib frame (VLIB_FRAME_SIZE, 256 entries) per
   one-second tick per group, the floor of ADR 0035 point 2 and the
   only rate: an IPoE session recurs nothing, so there is no steady
   state to take as a ceiling, and ARP is control traffic an OLT
   snoops and polices where a PPPoE echo is forwarded in hardware, so
   the gentler rate is the right one toward real access gear. Entry k
   goes on tick k / 256, tick 0 at once. A thousand entries take 4 s,
   ten thousand 40 s. It is a mechanism constant, not a knob (rule 1);
   an operator whose access network wants another rate is the day it
   becomes a startup.conf parameter, as ADR 0035 said of its floor.

4. **Where it runs.** bng_srg holds no session list (the driver
   supplies the entries), so the pacing is a pending vector per group
   in the plugin. The binapi handler copies the entries onto the
   group's vector, replacing whatever was pending, and signals the
   announce process, which wakes on the signal and sends the first
   frame at once, then one frame per tick while anything is pending
   and sleeps on the event alone when nothing is (no idle tick,
   plugin guide context A). The handler is not under the barrier and
   builds nothing; the process builds at most one frame per wake. An
   entry whose interface cannot transmit is skipped and counted as
   today.

5. **Backup cancels, backup refuses.** A member that is set backup
   drops the group's pending vector (ADR 0035 point 3's mid-walk rule:
   nothing is ever sourced from the virtual MAC by a backup, TR-459
   6.2.2, R-108), as does a delete, and the handler refuses an
   announce for a backup group with an error; today it would have
   sent and moved the MAC to the wrong port. The driver only announces
   on an activation, so the refusal guards the operator's SrgAnnounce
   (ADR 0028 decision 5), which stays and, on an active member,
   restarts the group's pacing with the new list.

6. **What does not change.** The driver's one call per activation,
   the `bng_srg_announce` message and its entry type (the entry's
   `ip_address` now carries the gateway, a documentation change), the
   API version and the capability reply: nothing a control plane
   programs changed, as ADR 0035 found for bng_pppoe. The gate the
   driver applies to bng_pppoe's ports is untouched; PPPoE sessions
   announce themselves under ADR 0035 and are never in this list. The
   CLI gains the pending and dropped counts per group.

7. **The responder ignores the group's own announcement** (added in
   the session, found by tests/03 on the first run). A gateway ARP
   request whose sender hardware address is the group's virtual MAC
   is another member's announcement, flooded to this member by the
   access network, never a subscriber's query. In the 4.5.47.2
   overlap, in which the new member is active before the old one is
   told BACKUP, the old active answered it, and its reply, sourced
   from the virtual MAC on the old port, moved the bridge's entry
   straight back; the lab saw no upstream reach the new member until
   the stand-in route moved. bng_srg's responder drops that request
   and counts it (`own announcement` in show errors). rfc826 asks
   nothing of a request from one's own hardware address, and rfc5227
   2.4 is not engaged: the sender hardware address is the receiver's
   own.

8. **A backup answers no gateway ICMP echo, and needs no gate for it**
   (added 2026-10-23, issue #182; the ping plugin stays loaded and the
   active answers subscriber gateway pings at line rate, TR-459
   R-109). The issue supposed point 7's failure had an ICMP twin: a
   frame for the virtual MAC flooded to a backup member before the
   access network learns the port, or after it forgets it, would
   reach VPP's echo responder and the reply, sourced from the virtual
   MAC, would move the bridge's entry to the backup's port. The lab
   disproved it: when a group goes backup its virtual MAC leaves the
   member's port (decision 2 of ADR 0028, this plugin's refcount), and
   VPP's ethernet-input refuses a unicast frame to a MAC the L3
   interface does not own ("l3 mac mismatch") before any IPv4 node
   runs, so neither VPP's echo responder nor any gate ever sees the
   request; only a broadcast query reaches a backup, which is why the
   ARP responder gates and ICMP needs nothing. A gate on the ip4-local
   arc was written, measured and withdrawn (vbng-vpp #14): in osvbng's
   model a group is its logical ports and every circuit on them
   belongs to it, so no port carries a virtual MAC for a group that is
   backup there and the gate's drop branch is unreachable (ADR 0027,
   dead code never merges). Should a port ever carry two groups, that
   PR is the shape to revive. The lab proves the behavior instead:
   tests/03 and tests/10 flood gateway pings to both members by
   deleting the bridge's entry for the virtual MAC under the pings,
   and assert one reply per request at the subscriber and the
   backup's refusal count moving, in every group state.

Ledger: SRG-22 in research/transport-composition-and-srg.md (the
announcement frame and its pacing), closed by the driver's test of
the deduplicated list, bng_srg's build and tests/03-srg-switchover's
sub-second upstream cases in both directions; SRG-23 (a backup
answers no gateway echo), closed by tests/03 and tests/10's gateway
ping cases.

## Consequences

- A conforming subscriber no longer sees an address conflict at every
  switchover. That one was free with the issue and would have been a
  field defect on any CPE that implements rfc5227 2.4 (a).
- An IPoE subscriber's upstream after a switchover is forwarded by
  the new active within the entry's slot: for the lab's three
  sessions, and for any group under 256 entries, within the process's
  wake latency of the call, before the old active is even told BACKUP
  (4.5.47.2 activates the new member first). tests/03-srg-switchover
  "Switchover To up2 Announces The Sessions At Once" and "Switchover
  Back To up1 Announces The Sessions At Once" measure it: the new
  active's bng_ipoe session RX counter moves within one second of its
  group reading active, and bngblaster's upstream loss across each
  move is within one second's worth of the 10 pps flow.
- The last entry of a large 1:1 group waits ceil(N / 256) seconds,
  the price of never a burst at the one rate stated here; a
  subscriber with downstream traffic in flight is taught sooner by
  that traffic's source MAC once the route has moved (step 8).
- Two groups activating in the same tick each get a frame: the
  budget is per group, as ADR 0035's is per port. A whole UP of
  groups activating at once is bounded by its group count per tick.
- bng_srg gains a process node, a pending vector per group and two
  counters; the driver's announce walk shrinks to a deduplicated map.
  No API shape change, so the committed bindings do not move.
- rfc5227 and rfc826 are in the corpus; the IPv6 NA at step 6 reads
  rfc4861 7.2.6 against the same rule before it is written.
- The lab's static-route stand-in for step 8's advertisement
  (tests/03, tests/10) keeps the old member forwarding the downstream
  from the virtual MAC until the suite moves the route, which
  re-teaches the bridge the old port at the flows' rate and no
  announce holds against it; tests/03 therefore moves the route at
  the activation, as the advertisement will, and proves the announce
  by the frames on the bridge (count and timing) beside the
  sub-second upstream. tests/10's sub-second case measures before its
  route move and passed on phase alone; it takes the same shape.

## Alternatives considered

- **Keep the per-subscriber Reply and only pace it**: the rfc5227 2.4
  conflict stays as a recorded consequence. Rejected: a MUST on the
  receiving host that our frame triggers is our defect, and the
  subscriber's address buys nothing the gateway's does not.
- **A 30 s horizon**, budget max(256, ceil(N / 30)), so the last entry
  waits at most what PPPoE's default interval costs. Rejected for the
  floor alone: it is a second stated constant with no steady state
  behind it, and ARP toward an OLT is the traffic the rule exists to
  be gentle with.
- **bng_ipoe announces its own sessions** on a per-port gate as
  bng_pppoe does, bng_srg's call becoming the operator re-announce
  only. Rejected: a second GARP builder, a second gate for the driver
  to keep in step, and the dedup of point 2 would be lost (the plugin
  sees sessions, not encapsulations). The issue's shape, bng_srg
  pacing the driver's one call, has none of that.
- **Entries from every member circuit** whether or not a session is
  on it. Rejected: a circuit with no session has nobody to teach.
- **Dedup in the plugin**: the driver keeps sending per session.
  Rejected: the registry walk is where the sessions and their tags
  are; the plugin takes what it is given.
- **A version bump and a capability bit for the pacing**: rejected,
  nothing a control plane programs changed.
- **A UP-wide budget across groups** drained round-robin: one more
  structure for a case (hundreds of groups activating in one tick)
  nobody has; rejected, recorded as a consequence.
