# Design: the layer 2 wholesale gateway (L2GW)

Living document for vbng #634 (work package 11, 3 of 3). Governing:
ADR 0091 point 5 (a pipeline frontend and a fresh osvbng-vpp plugin),
ADR 0028 point 1 (the composed handover), ADR 0033 (accounting on the
session context), ADR 0065 point 4 (a session tagged with its group);
research/wp11-vxlan-evpn-l2gw.md for L2GW-1 to L2GW-20.

## The problem

A wholesale aggregator on osvbng v0 cross-connects access operators'
lines to retail ISPs' handoffs: whole S-VLANs by static map, or one
line at a time on its first frame after AAA, with the line's egress
VLANs from AAA or an allocator, accounted, idled out and ended by
Disconnect. Nothing here does any of it, so that operator cannot move
to v1.0.0 (ADR 0088 point 1).

## The shape in one paragraph

An **L2GW circuit** is an ordinary osvbng-access circuit (a port or a
VXLAN terminator as its parent, its S-VLAN, and C any) with an `l2gw`
container that says how its lines are made: `static` (every C-VLAN of
the S-VLAN crosses to one handoff, no AAA), `dhcp` or `packet` (a line
per S and C pair, made on its first DHCP message or its first frame of
any ethertype). A **handoff group** names where lines leave: a port or
a terminator, the outer TPID and the egress VLAN ranges. A dynamic
line is a **session of the pipeline** whose access protocol is `l2gw`
and whose entity is the contract's `L2gwCircuit`: identity, AAA,
placement, accounting, the idle timeout, Disconnect, the journal and
the group's projection are the core's, as they are for IPoE (ADR 0091
point 5; v0's defect 7). A static map is configuration rendered as
the same entity. On the UP a fresh plugin, **bng_l2gw**, sits on the
device-input arc of every L2GW parent: it switches a line's frames
from one side to the other with the VLAN rewrite, counts per line,
punts an armed tuple's first frame (dampened), and drops on a member
where the line's group is backup.

## The tree

osvbng-l2gw augments osvbng-subscriber-management and osvbng-access:

```
subscriber-management
  +--rw l2gw
     +--rw handoff-groups
        +--rw handoff-group* [name]
           +--rw config
           |  +--rw name                vt:name
           |  +--rw parent-type         identityref (osvbng-access PORT or VXLAN_TERMINATOR)
           |  +--rw port?               vt:name
           |  +--rw vxlan-terminator?   -> terminator
           |  +--rw outer-tpid?         enumeration {dot1ad, dot1q}, default dot1ad
           |  +--rw svlan-first?        vt:vlan-id
           |  +--rw svlan-last?         vt:vlan-id
           |  +--rw cvlan-first?        vt:vlan-id
           |  +--rw cvlan-last?         vt:vlan-id
           +--ro state
              +--ro (config)
              +--ro lines?              uint32
              +--ro free-pairs?         uint64
access/circuits/circuit
  +--rw l2gw
     +--rw config
        +--rw mode?            enumeration {static, dhcp, packet}
        +--rw handoff-group?   -> handoff-group (the target of a static map,
        |                         the default of a dynamic circuit)
        +--rw handoff-svlan?   vt:vlan-id (static only: translate the outer)
```

- A circuit with an `l2gw` mode is an L2GW circuit: its stack is one
  tag (the S-VLAN, each S one line, TR-101 R-52's unique S-VID) or two
  with the inner `any` (a line per S and C pair, TR-101 R-193). It sets
  no ipoe-profile, pppoe-profile, l2tp, punt-protocol or
  unnumbered-interface; a dynamic one names a subscriber-profile (the
  aaa policy and the service profile, whose idle-timeout and
  accounting apply as to any session). Its outer tag may be a range
  (decision 1).
- The egress pair of a dynamic line: S and C from AAA (Veesix-L2GW-
  SVLAN, -CVLAN), else from the group's ranges; `svlan-first` equal to
  `svlan-last` pins every line to one S (v0's `svlan`, the VLAN per ISP
  model); no C range is a one-tag egress, one line per S. A static
  map's egress is its own S (transparent, L2GW-13) or `handoff-svlan`,
  the inner passing through either way.
- The username: the aaa policy's username-format as for every session.
  The aaa module gains `$circuit$` (the access circuit's id, for every
  protocol), so v0's `$subscriber-group$.$svlan$.$cvlan$` ports as
  `$circuit$.$svlan$.$cvlan$`. A policy with no format on an L2GW
  circuit is refused at commit: a gateway line is never named by its
  MAC (L2GW-3).

## The verifier (each refused by name)

- L1 an `l2gw` circuit that sets an ipoe, pppoe or l2tp profile, a
  punt-protocol or an unnumbered-interface;
- L2 a stack that is not one tag, or two with the inner `any`;
- L3 a dynamic circuit with no subscriber-profile, or whose aaa policy
  has no username-format;
- L4 `handoff-svlan` on a dynamic circuit;
- L5 a static circuit with no handoff-group;
- L6 a handoff group whose terminator's resilience group is not the
  group of every circuit that names it (the VTEP draws the handoff's
  traffic to its own group's active member, and a line of another
  group is backup there);
- L7 a port handoff whose port is not a port of every member of the
  circuits' groups;
- L8 a range whose first is above its last, a C range with no S range;
- L9 two static maps whose egress is the same handoff, S and C (a
  frame from the handoff would name two lines, L2GW-15);
- L10 the circuit's member whose UP does not advertise `l2gw`: placed
  nothing, read not ready (as VXLAN, ADR 0091 amendment point 2).

## The contract (v0.18)

- `AttachmentCircuit.l2gw` (field 13), `L2gwArming {mode}`: the
  circuit is armed in the plugin, not made a sub-interface; DHCP or
  any-frame triggers punt as `PROTOCOL_TRIGGER` naming the circuit
  (L2GW-16, L2GW-17); a static circuit punts nothing.
- `L2gwCircuit` (Entity 9) is the line, its draft fields kept where
  they still mean the same and 3 (`handoff_ac_id`) reserved: a handoff
  is a parent, not a circuit.

  ```
  message L2gwCircuit {
    string id = 1;              // the session id, or "static/<circuit>"
    string access_ac_id = 2;
    reserved 3;
    bool transparent = 4;       // the inner tag passes through (static)
    bool enabled = 5;
    uint32 access_outer_vlan = 6;
    uint32 access_inner_vlan = 7;   // 0 on a one-tag circuit and a static map
    Handover handoff = 8;       // the parent and the egress stack
    string srg_id = 9;          // the group whose state gates the line
    string client_mac = 10;     // the trigger frame's source (decision 2)
  }
  ```
- `TriggerRange` (Entity 8) is deleted and 8 reserved: arming is the
  circuit's, and the draft named a port, which a terminator is not.
- `Capabilities.l2gw`: bng_l2gw is loaded (its capability message
  answers). The CP places an L2GW circuit and its lines only there.
- Per-line counters ride the existing `SessionStatsReport` under the
  line's session id, so accounting and the idle timeout need nothing
  new (L2GW-7, L2GW-8).

## The CP (internal/cp/l2gw, the frontend and the module)

- **The module** owns osvbng-l2gw: the verifier above, the handoff
  groups, and the static maps' reconciler, which renders one
  `L2gwCircuit` per static circuit to the circuit's placement (the
  members its groups hold it on).
- **The frontend** registers `PROTOCOL_TRIGGER` and access protocol
  `l2gw`. A frame: parse the Ethernet header and tags (the payload is
  the frame as received); on a `dhcp` circuit only a DHCPv4 DISCOVER
  or REQUEST (rfc2131 4.4.1, 4.3.2) or a DHCPv6 SOLICIT or REQUEST
  (rfc8415 18.2.1, 18.2.2) goes on, and their option 82 and relay
  options become evidence (v0); on `packet` any frame goes on and the
  evidence is the arrival alone (L2GW-20). Identify on the circuit and
  `S.C` (never the MAC, L2GW-3), Serialize, then:
  - a key already a session: the punt raced the install, nothing;
  - a key refused within the backoff (30 s, v0): nothing (L2GW-5);
  - Admit, then resolve: Veesix-L2GW-Handoff-Group else the circuit's
    `handoff-group` else refuse (L2GW-4); the egress pair from AAA,
    refused if a live line holds it (L2GW-15), else allocated;
  - Commit with `fill` writing the `l2gw` arm of the record: the
    handoff group, its parent kind and name as resolved, the egress
    tags and TPID. The entity is built from the record alone, so a
    commit that re-points a group leaves a live line where it was
    admitted (v0: a line is session state, ended by Disconnect or
    idle, never by a commit).
- `Ending`: the egress pair is free. `LinkHeld` true (a line holds no
  address), `LinkMTU` 0, `Narrowed` false.
- **The allocator** is derived (RS-7): the set of pairs in use per
  handoff group, rebuilt from the frontend's live records on first use
  after a start and kept by Commit and Ending under the frontend's
  lock. The lowest free S, then the lowest free C (v0). The core's
  `Sessions` gains the record so the rebuild reads it.
- **AAA.** `AuthResult.L2gw {HandoffGroup, SVLAN, CVLAN}`, from
  Veesix 5, 6 and 7 (ADR 0091 point 5) and from a local user's leaves;
  the RADIUS provider writes the resolved three into Start, Interim
  and Stop from the record's arm (L2GW-7). CoA on a line is answered
  with a NAK, Error-Cause 405 Unsupported Service (rfc5176 3.5): the
  line's policy is the retail BNG's (v0, L2GW-8).
- Nothing else of the core changes: the Place stage puts the line in
  the circuit's group, the journal restores it with no Access-Request
  and no second Start (L2GW-9), the projection gives the entity to
  every member.

## The UP (driver, agent, mock)

- An L2GW circuit is armed in bng_l2gw on its parent (a port's or a
  terminator's sw_if_index, the S-VLAN, the mode), never a
  sub-interface. The driver keeps (parent, S) to circuit id to name a
  punt's circuit (rule 5: the descriptor's sw_if_index and tags
  resolved at its edge, a miss dropped and counted).
- A line is one `bng_l2gw_line_add`: the access parent, S and C (C
  any for a static map), the handoff parent and its stack, the TPID,
  the group by name. An add on an existing access tuple is its new
  shape in place (rule 12). The handle it returns is the driver's
  alone.
- Counters: the plugin's per-line combined counters, read with the
  sessions' and reported under the line's id.
- The agent: on a group's activation, one `bng_l2gw_announce` for the
  group when it holds lines (decision 2).

## The osvbng-vpp plugin (bng_l2gw) and the patch

- **bng-l2gw-input**, a device-input feature (before ethernet-input)
  enabled on each L2GW parent. Per frame: the outer and inner tag
  (TPID 0x88a8 or 0x8100), one bihash lookup on (sw_if_index, S, C),
  then (sw_if_index, S, any). A line: the group's state (bng_srg's,
  below), the rewrite in place when both sides carry as many tags,
  else one tag pushed or popped, the per-line counter, then the other
  side's interface output. An arming with no line: the trigger path.
  Neither: the frame goes on to ethernet-input untouched, so a parent
  carries IPoE and PPPoE circuits beside L2GW ones.
- **The trigger path**: on a `dhcp` arming only UDP 67 or 547 inside
  IPv4 or IPv6; on `packet` any frame. A per-tuple hold (5 s, v0;
  L2GW-5, L2GW-18) in a per-worker table of the last punt's time,
  then the frame to bng-punt-shm-tx as `L2GW_TRIGGER`, rewound to its
  Ethernet header; the node-wide policer of bng_punt applies after
  (L2GW-18).
- **The group's state** is bng_srg's: bng_srg exports its main the way
  bng_qos does (`bng_srg_get_main_fn`), bng_l2gw resolves it once at
  init and reads the group's `is_active` per frame; a line on a
  backup member drops both ways, counted. With bng_srg absent every
  line forwards and the capability says so.
- **The announce** (decision 2): on `bng_l2gw_announce`, one RARP
  request per triggered line of the group out its handoff, from its
  client MAC with its egress tags, at most one vlib frame per tick.
- **Patch 0009 widened**: the vxlan decap into ethernet-input starts
  the device-input arc on the tunnel's sw_if_index
  (`vnet_feature_start_device_input`), so a feature sees a
  terminator's frames as it sees a port's. One check of the arc's
  bitmap per frame, the same dpdk-input makes.

## Resilience (rule 10)

Every member of a circuit's groups holds its arming and every line on
it; the backup drops both ways; a switchover is the group's state in
bng_srg and nothing per line. Over VXLAN the VTEP's route moves the
access and the handoff together (VXL-10). On ports the access and
handoff networks have learnt the subscriber's and the retail BNG's
MACs on the old active member's ports, which decision 2 answers. A CP
failover changes nothing on the UPs; the journal holds every line.

## Decided (Brandon, 2026-12-07; ADR 0091's amendment for #634)

1. **S-VLAN ranges on L2GW circuits.** The outer tag of an L2GW
   circuit may be a range (`vid-last` in the tree, contract
   `Tag.vid_last`); any other circuit that sets it is refused by name.
   A line is still one S and C pair inside the range, and a static map
   on a range keeps each S (`handoff-svlan` is refused on a range: one
   egress S for many access S-VLANs would collide on the handoff).
2. **A port switchover announces each triggered line by RARP.** The
   new active member sends, per triggered line, one RARP request
   (rfc903) out the handoff from the line's client MAC with its egress
   tags, paced as bng_srg's announce, so the handoff network moves the
   subscriber at once and the first downstream frame moves the retail
   BNG's MAC on the access side. A static map, whose MACs are not
   known, resumes when the networks re-learn: a stated limit. Over
   VXLAN nothing is sent; the VTEP's route moves both sides.
3. **No DHCP trigger replay.** A DHCP-triggered line drops its trigger
   as a packet-triggered one does; the client's retransmission
   (rfc2131 4.1, about 4 s; rfc8415 18.2.1, about 1 s) takes the
   installed line. L2GW-6 is amended to say so.
4. **keep-cvlan** (asked after the lab, 2026-12-07). A handoff group may
   keep each line's access C-VLAN and give it a new S-VLAN from its
   range (the L2BSA model the suites' retail BNG follows): the
   allocator takes the lowest S with that C free, AAA's C still wins,
   and the leaf is refused beside a C range. Without it a line's egress
   C is AAA's or the range's.

## Ledger mapping

| Rows | Code | Tests |
| --- | --- | --- |
| L2GW-1, L2GW-13 | the static map in `L2gwArming` (internal/cp/l2gw `Arming`), the driver's transparent line (internal/dataplane/vpp/l2gw.go), bng_l2gw's wildcard key | `TestAStaticCircuitIsItsTransparentLine`, `TestAnL2gwCircuitIsPlacedWithItsArming`; tests/53, tests/54 |
| L2GW-2, L2GW-16, L2GW-19 | bng_l2gw's arming and trigger path; the driver's arming; the frontend's `parse` | `TestATriggerIsReadFromItsFrame`, `TestAnL2gwCircuitIsArmedOnItsParent`; tests/53; perf "held" |
| L2GW-3, L2GW-20 | `Identify` on circuit and `S.C`; aaa's `$circuit$` | `TestCircuitVariableNamesTheAccessCircuit`; tests/53 "A Line Is Named By Its Circuit And Tags" |
| L2GW-4, L2GW-15 | the frontend's `admit`, `allocate`, the view's `Claimed` and `HeldFor`; the verifier's `verifyParents` | `TestTheAllocatorGivesEachLineItsOwnPair`, `TestTheL2gwViewHoldsAnAAAAnswer`, `TestTheL2gwVerifierRefusesByName`; tests/53 |
| L2GW-5, L2GW-18 | the frontend's `backingOff`; bng_l2gw's per-worker hold; bng_punt's policer | `TestARefusedLineBacksOff`; perf "held" |
| L2GW-6 | the trigger dropped (decision 3) | tests/53 |
| L2GW-7 | `SessionCounters` l2 fields; the RADIUS provider's `l2gwAccounting` | `TestAnL2gwLineIsOneAddKeyedByItsTuple`; tests/53 Start and interim cases |
| L2GW-8 | the core's idle timeout and Disconnect; `Changeable` and `ErrUnchangeable` | tests/53 idle, Disconnect and CoA cases |
| L2GW-9 | the core's journal and projection; the plugin's group gate and announce | tests/53 and tests/54 switchovers and CP restart |
| L2GW-10 | patch 0009's `vxlan-device-input` | tests/54 |
| L2GW-11, L2GW-12, L2GW-14, L2GW-17 | the verifier's L2; bng_l2gw's retag; the driver's TPIDs; `toUpFrame`'s trigger naming | `TestTheL2gwVerifierRefusesByName`, `TestAnL2gwLineIsOneAddKeyedByItsTuple`, `TestTheLineIsBuiltFromItsRecord`, `TestATriggerIsNamedByItsArmedCircuit` |

## As built (vbng #634)

Where the build departed from the text above, and why:

- **A static map is the circuit's configuration, not an entity.**
  `L2gwCircuit` is session class, so the UP deletes it when it loses the
  CP's state (R-173) and the CP deletes it for a UP that lost its own
  (R-174); a static map must survive both. Its handoff and group ride
  in `L2gwArming.handoff` and `srg_id`, and the driver programs the
  transparent line with the circuit. `L2gwCircuit.transparent` (4) is
  reserved.
- **The frontend is package `internal/cp/l2gw/line`.** The access
  render imports package `l2gw` for the arming, and the pipeline's own
  tests load the access module, so a frontend in `l2gw` (which imports
  the pipeline) made a cycle.
- **The plugin keeps its own group table**, set by the driver beside
  bng_srg (`bng_l2gw_group_set`, one call per state change), rather
  than reading bng_srg's pool across plugins: the plugin serves any
  control plane, and a group's state change is where the announce
  belongs.
- **The RARP announce goes only out a port handoff.** The driver gives
  the plugin a line's client MAC only when its handoff is a port; over
  a terminator the VTEP's route moves both sides.
- **No `lines` state leaf on a handoff group**: nothing would fill it.
- **An L2 counter family** (`SessionCounters.l2_*`): a line's frames
  are of every ethertype, which no IP family names; the core's
  arithmetic, the state block and both accounting providers sum it.
- **CoA**: the core asks the frontend (`Changeable`, optional) and
  refuses the request with `ErrUnchangeable`, the DAS's 405, without
  naming L2GW.
- **The reviewer** read the first diff and found seven defects; six
  were fixed with tests: an egress pair could collide with a static
  map's S on the handoff, and an L2GW range could swallow another
  circuit's S-VLAN (both now the verifier's `verifyParents`, the pair
  also the view's `Claimed`); a group AAA named skipped L6 and L7 (the
  view's `HeldFor`); the plugin took another line's handoff key as the
  line to reshape; a stale arming delete failed; the announce dropped
  queued lines when buffers ran out. The seventh, lines left in the
  plugin after an agent restart, does not occur: the agent re-applies
  its mirror before it serves the CP, so every line is registered
  again (a re-add keeps its index and counters) before a delete can
  arrive.
- **The suites' retail BNG is bngblaster's a10nsp**, which learns a
  line's outer tag and answers with the access C-VLAN (the L2BSA
  model); found on the rig, it led to decision 4, and both suites'
  isp-blue keeps the access C (keep-cvlan), the RADIUS pair 250.10.
- **Clocks/Packet** (release, one worker, saturated): a line 39.3 and
  40.8, a transparent map 44.2, a held trigger 43.1, the backup drop
  31.1, a frame no line claims 7.0 (osvbng-vpp
  plugins/bng_l2gw/docs/PERF.md).

## The suites

- **tests/53-l2gw** (v0's 38, 39, 40 and the switchover): two UPs in
  one group on ports; bngblaster's access interface and its a10nsp
  interface as the retail BNG; FreeRADIUS. A static map transparent
  and one translated; DHCP-triggered IPoE lines with the handoff group
  from RADIUS and from the circuit, the egress from RADIUS and from
  the allocator; packet-triggered PPPoE lines with `$circuit$`
  usernames; nothing terminated locally; Start and Interim with the
  three attributes and per-line counters; Disconnect; the idle
  timeout (slow); a CP restart with no Access-Request and no second
  Start; a switchover each way with every line kept.
- **tests/54-l2gw-vxlan** (v0's 40-l2gw-vxlan and 46): the access and
  the handoff each a VXLAN terminator, one static and one learnt by
  EVPN from an FRR leaf; DHCP-triggered lines across both; a
  switchover each way.
