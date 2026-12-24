# Research note: an outer VLAN tag of another type than 0x8100 and 0x88a8 (access circuits)

- Issue: osvbng #911
- Phase 1 step or work package: none, release 1.2.0
- Feeds ADRs: 0133 (proposed)

## Question

An access node or a switch before osvbng may send QinQ with an outer tag of
0x9100 or 0x9200, the types in use before 802.1ad gave 0x88a8. A circuit can
be configured with 0x8100 or 0x88a8 alone, so such an operator cannot use
osvbng without changing every access node. What has to be received, sent and
configured, and what can each card do with it?

## Sources read

- TR-101 definitions (S-Tag "having an Ethertype of 0x88a8") and R-13;
  research/specs/tr-101.md.
- TR-178 [R-37]; research/specs/tr-178.md.
- TR-459 R-138 and R-139, by way of the access model and driver, which cite
  them; ADR 0028.
- Juniper, "Configuring Tag Protocol IDs (TPIDs) on QFX Series Switches":
  0x8100, 0x88a8, 0x9100 and 0x9200 on receive. Junos also has a subscriber
  VLAN example with 0x9100.
- Cisco IOS, "PPPoE QinQ Support": an outer ethertype of 0x8100, 0x9100 or
  0x9200. Read as search extracts and not in full.
- Of access nodes: H3C S3600 EPON OLT and Huawei switch manuals set the type
  and use 0x9100 in their examples, by search extract. Nothing was found that
  says what a named Huawei, ZTE, Nokia, Calix or Adtran OLT sends as it
  leaves the factory. That is not known.
- VPP 26.06 `vnet/ethernet/ethernet.h` and `node.c`, `interface.c`.
- osvbng `internal/dataplane/vpp/handover.go`, `internal/cp/access`,
  `internal/cp/l2gw`; osvbng-vpp's plugins.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| STAG-1 | A frame whose outer tag has the type its circuit is configured with is that circuit's | TR-178 [R-37], the access node's end of it | done | tests/84-outer-tag-types "Every Home Behind 0x9100 Comes Online" |
| STAG-2 | What is sent to a subscriber has that type on its outer tag, whichever component wrote the frame | STAG-1, the other direction | done | tests/84-outer-tag-types "Every Home Behind 0x9100 Comes Online"; internal/dataplane/vpp TestInjectIsBehindTheCircuitsOuterTagType |
| STAG-3 | A frame with an outer tag of a type no circuit of its port has is not taken for another type's circuit, and is counted | osvbng #911 | done | tests/84-outer-tag-types "A Frame With Another Outer Type Is Not A Home's" |
| STAG-4 | Two circuits that a port cannot tell apart, or a type a port cannot read beside another, are refused at the commit | ADR 0019, no silent partial configuration | done | tests/84-outer-tag-types "A Commit With Two Types On One Port Is Refused"; internal/cp/access TestVerifiersRefuse |
| STAG-5 | On each card, what is spread by the card and what by software is measured with the new types as with the two | osvbng docs/hardware/spreading.md | open | a ConnectX-5 on 2026-12-24: 48,000 frames in order behind each type; the Intel cards are not measured |

## What is there

- **Sending.** bng_ipoe, bng_pppoe and bng_srg build a session's and an
  announcement's header with whatever outer type they are given. bng_l2gw
  refuses all but the two (`bng_l2gw_api.c`). VPP's own rewrite for a
  sub-interface has the two, by its dot1ad flag (`interface.c`).
- **Receiving.** VPP has two VLAN tables a port, one for 0x88a8 and one for
  the rest, and a sub-interface is in one by its dot1ad flag. Its parser
  steps over 0x9100 and 0x9200 as tags, and its fast path knows 0x8100 and
  0x88a8. By the source a frame of 0x9100 may then be looked up in the 0x8100
  table, which would be STAG-3 broken today: to be tried first.
- **Reading back.** The two plugins' dumps, bng_l2gw's and bng_srg's nodes
  and the control plane's frame readers each list the types they know. The
  readers know 0x9100 already and not 0x9200.
- **The cards.** An 82599 reads one outer type a port and can be told any. An
  X710's is one for the card. A ConnectX is not known to read past 0x9100.
  Where the card does not, osvbng #909's software spread steps over 0x9100
  and can over 0x9200.

## Options, and the choice

- **A type a port, which stands where 0x88a8 stands.** An access node sends
  one outer type, so a port's circuits have 0x8100 or one other. VPP's dot1ad
  flag then means "the port's S-tag type": 0x88a8 unless its circuits say
  another. One value a port in VPP, no new table, no cost a frame but one
  comparison with a value where there was one with a constant. **Proposed.**
- A table a type in VPP: any mix on a port, for a change to every lookup and
  to the sub-interface API. Nobody has asked for a mix.
- A rewrite of the type at receive and at send: nothing else would change,
  and every frame would be written to twice. Refused by rule 4.

Configured as two more values of the `tpid` a circuit has already, and of an
L2 gateway handoff's `outer-tpid`, not a free number: these are the values
real equipment has, and a mistyped number is a silent port.

## v0 behavior and audited defects

v0 had no outer type but the two.

## Oracles and real equipment

BNG Blaster takes an outer type for its access interfaces only as 0x8100 or
0x88a8, by its configuration reference as remembered: to be checked, and a
rewrite in the test bridge used if so.

## No-lock-in and resilience answers

Every access protocol has its circuits by the same handover, and a transport
other than a port is not changed by it. The contract says the type, and a
user plane that cannot read one refuses the circuit by name. Members of a
resilience group are given the same circuit, so the type is on each before a
switchover, and what the active member announces has it (STAG-2).

## Exit

A suite with IPoE, PPPoE, an L2TP access concentrator's PPPoE and an L2
gateway line behind each type, both directions and across a switchover; the
types as kinds of tests/82-card-spread on each card.
