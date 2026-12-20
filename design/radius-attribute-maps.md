# RADIUS attribute maps

Design for osvbng #833 (ADR 0123, research/radius-attribute-maps.md).
osvbng #834 adds targets to the same list and rules to the shipped
files; nothing else here changes for it.

## The tree

Under `/subscriber-management/aaa/radius`, in osvbng-radius:

```
+--rw dictionary
|  +--rw attribute* [name]
|     +--rw name     -> ../config/name
|     +--rw config
|        +--rw name         string
|        +--rw vendor-id    uint32 (1..16777215)
|        +--rw vendor-type  uint8 (1..255)
|        +--rw format?      TEXT | INTEGER   (default TEXT)
+--rw attribute-maps
   +--rw attribute-map* [name]
      +--rw name     -> ../config/name
      +--rw config
      |  +--rw name          vt:name
      |  +--rw description?  string
      +--rw rules
         +--rw rule* [id]
            +--rw id     -> ../config/id
            +--rw config
            |  +--rw id          uint32
            |  +--rw direction   REPLY | REQUEST | ACCOUNTING
            |  +--rw attribute   -> dictionary attribute name
            |  +--rw prefix?     string     (REPLY)
            |  +--rw target?     enumeration (REPLY)
            |  +--rw unit?       KBPS | MBPS (rate targets)
            |  +--rw value?      string     (REQUEST, ACCOUNTING; a template)
            +--ro state
               +--ro (config leaves)
               +--ro counters
                  +--ro matched, shadowed, unusable, omitted   uint64
```

and `server-group/config/attribute-map`, a leafref to a map's name.
The vendor-id range is the 24-bit enterprise code of rfc2865 5.26 (the
high octet is 0). The vendor-type range follows the triple encoding's
one octet; 0 is never a type.

## Code

All in `internal/cp/aaa/radius`, the one package that holds the codec
(ADR 0033 point 1):

- `attrmap.go`: the compiled map (`attrMap`, its rules sorted by id,
  each with its dictionary entry), `compileMaps` from the view's
  decode, `translate` for a reply packet, `addRules` for a request or
  accounting packet, and the target table (target, native attribute,
  kind).
- `module.go`: the `radius-attribute-maps` verifier (RAM-11).
- `provider.go`: the view decodes the dictionary, the maps and the
  group's `attribute-map`; `group.attrMap` is the compiled map or nil.
  Authenticate translates the reply before `readAccept`.
- `das.go`: `readRequest` translates the request by the client's
  group's map before its table, and a value `translate` could not use
  is 407.
- `request.go`, `accounting.go`: `addRules` runs after the native
  attributes and before the packet is signed or encoded.
- `state.go`: each rule's counters under its state.

## Translation

`translate(p, m)` returns a copy of the packet and what it did:

1. Every Vendor-Specific of a vendor some REPLY rule of the map names
   is split into its triples (RAM-1). A triple is offered to the
   map's REPLY rules on that vendor and type, lowest id first; the
   first whose prefix the value starts with matches. An unmatched
   triple is kept; a Vendor-Specific with triples left is rebuilt
   from them, so an unmatched Cisco-AVPair is still in the packet for
   the reader to skip, or for the CoA table to refuse 401.
2. The matched value (after the prefix) is converted for the target's
   native kind (RAM-10): text copies non-empty valid UTF-8; integer
   reads four octets for INTEGER, a decimal uint32 for TEXT, and the
   rate unit multiplies MBPS by 1000 into kbit/s; address reads four
   octets for INTEGER, a dotted quad for TEXT. A failure is
   `unusable` on the rule and nothing is added (RAM-3).
3. The matches are decided in rule id order, whatever order the
   server put the attributes in. A target already present natively in
   the packet, or already produced by a lower rule, is `shadowed` on
   the rule (RAM-5); otherwise the native attribute is appended and
   the rule is `matched`.

The reader then reads the translated packet as it reads any Accept
(RAM-2, RAM-4). In a CoA or a Disconnect the request is translated the
same way (RAM-6); `unusable` makes the request 407, as a native value
that cannot be applied is.

## Request and accounting rules

`addRules(p, m, direction, lookup)` (RAM-7): for each rule of the
direction, lowest id first, the template is checked for a variable
with no value (`omitted`, RAM-8), expanded, converted for the
attribute's format (INTEGER: a decimal uint32 as four octets, else
`unusable`), refused if the Vendor-Specific would pass 253 octets
(`omitted`, RAM-9), and added as its own Vendor-Specific (`matched`).
REQUEST rules read the AuthRequest (`lookupRequest`), ACCOUNTING rules
the session context (`lookupContext`), the variables of the
NAS-Port-Id template. Every Accounting-Request carries them, the
Accounting-On excepted, which describes no session.

## Ledger mapping

| Id | Code | Tests |
| --- | --- | --- |
| RAM-1 | `attrmap.go` translate, split | TestReplyTranslationReadsEveryTripleOfAMappedVendor |
| RAM-2 | `provider.go` Authenticate, `attrmap.go` target table | TestMappedAttributesTakeTheNativePath; tests/79 "Two Cisco Subscribers Come Online With The Mapped Pool On Both Members", "The Mapped Service Profile Reaches Both Members", "The Mapped DNS Server Is Offered And The Native One Wins" |
| RAM-3 | `attrmap.go` convert | TestUnusableMappedValuesAreDroppedAndCounted |
| RAM-4 | the reader's refusals, unchanged | TestMappedAttributesTakeTheNativePath; tests/79 "A Mapped Pool The Configuration Lacks Refuses The Session By Name" |
| RAM-5 | `attrmap.go` translate, shadowed | TestNativeWinsAndTheLowerIdWins; tests/79 "The Mapped DNS Server Is Offered And The Native One Wins" |
| RAM-6 | `das.go` readRequest | TestCoAIsTranslatedByTheClientGroupsMap; tests/79 "A CoA Through The Map Changes The Profile On Both Members", "An AVPair No Rule Matches Is NAKed 401" |
| RAM-7 | `attrmap.go` addRules, `request.go`, `accounting.go` | TestRequestAndAccountingRulesAddTheirAttributes; tests/79 "The Access-Request Carries The Mapped AVPairs Beside The DSL Forum Pair", "The Accounting Records Carry The Mapped AVPairs" |
| RAM-8 | `attrmap.go` addRules | TestRequestAndAccountingRulesAddTheirAttributes |
| RAM-9 | `attrmap.go` addRules | TestRequestAndAccountingRulesAddTheirAttributes |
| RAM-10 | `attrmap.go` convert | TestUnusableMappedValuesAreDroppedAndCounted, TestReplyTranslationReadsEveryTripleOfAMappedVendor |
| RAM-11 | `module.go` verifyAttributeMaps | TestAttributeMapVerifierRefusals |
| RAM-12 | `state.go` | TestRuleCountersAreInTheStateTree; tests/79 "Each Rule Counts What It Matched" |
| RAM-13 | the session context, unchanged | tests/79 "The Mapped Values Hold Across A Switchover To up2", "The Mapped Values Hold Across A Switchover Back To up1" |
| RAM-14 | `docs/config/radius/*.json` | TestShippedAttributeMapFilesLoad; tests/79 "The Shipped Cisco And Juniper Files Import With The CLI" |

## Resilience

Nothing here is per UP. The map is configuration read on the CP at
admission and at a CoA; its result is the AuthResult the session
context captures and every member carries. A switchover reads no
RADIUS attribute again, and a CP failover reads the same
configuration (RAM-13).
