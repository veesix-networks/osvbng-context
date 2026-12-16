# Research note: an LDP show, and Subscribe on the osvbng-show origin (gNMI)

Written for osvbng #579, per ADR 0024. The code is lchabert's (osvbng
#583 and #584), whose pull requests state the choices; this note puts
them beside the spec text they rest on, read again in review.

- Issue: osvbng #579
- Phase 1 step or work package: none; an operator's request
- Feeds ADRs: none. It extends ADR 0038 point 8 (the shows of a user
  plane on their own origin) with one more show and a second way to
  read them; nothing of that decision changes.

## Question

An LNS that is also an MPLS PE cannot be watched whole over gNMI. The
`osvbng-show` origin answers `bgp-summary`, `bgp-neighbors`,
`ospf-neighbors` and `ospfv3-neighbors` on Get. Two things are
missing. No show carries LDP, and when the LDP session to the P or
the PE drops, every L3VPN on the user plane stops forwarding with
nothing in gNMI saying so. And a Subscribe on a show path is resolved
against the YANG schema and refused, so a collector (gnmic, Telegraf)
polls shows with Get while it streams everything else. Who is
blocked: an operator who monitors by subscription.

## Sources read

- `research/specs/gnmi/gnmi-specification.md`: 3.5.1.1 (the
  SubscribeRequest), 3.5.1.2 (the SubscriptionList, `updates_only`),
  3.5.1.3 (the Subscription, a path that does not exist), 3.5.1.4
  (`sync_response`), 3.5.1.5.1 (ONCE), 3.5.1.5.2 (STREAM: ON_CHANGE,
  SAMPLE with `sample_interval`, `suppress_redundant`,
  `heartbeat_interval`, TARGET_DEFINED).
- `research/specs/rfc/rfc5036.txt` 2.5.4: the session's five states,
  NON EXISTENT, INITIALIZED, OPENREC, OPENSENT and OPERATIONAL.
- ADR 0038 point 8 and osvbng `internal/cp/gnmi/show.go`: a show is
  the routing stack's or the dataplane's own JSON, passed through as
  one value, read from one user plane across the SCi.
- FRR's `show mpls ldp neighbor json`, as tests/frr.robot already
  reads it on the lab's core routers: a `neighbors` list with each
  session's `state`.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| GSH-1 | A show names each LDP neighbor of a user plane with its session's state as the stack reports it, OPERATIONAL among the five | rfc5036 2.5.4; osvbng #579 | done | `TestShow`; tests/25-l3vpn "The Operator Reads A Member's LDP Session Over gNMI" |
| GSH-2 | LDP runs in the default network instance alone, so the show in any other is refused and never answered from the default one | ADR 0038 point 8; rule 8a | done | `TestShow` |
| GSH-3 | A ONCE subscription sends each path's update, then `sync_response`, and the RPC is closed | gnmi 3.5.1.1, 3.5.1.5.1 | done | `TestSubscribeShowOnce` |
| GSH-4 | A SAMPLE subscription sends the value once per `sample_interval` | gnmi 3.5.1.5.2 | done | `TestSubscribeShowSample`; tests/12-routing "A Sample Subscription On A Member's Peers Sees The Session Drop" |
| GSH-5 | A `sample_interval` the target cannot support closes the RPC with InvalidArgument; 0 is the lowest the target supports | gnmi 3.5.1.5.2 | done | `TestSubscribeShowRefusals`, `TestSubscribeShowSample` |
| GSH-6 | With `suppress_redundant` an unchanged value is not sent, and with a `heartbeat_interval` one update goes per interval regardless | gnmi 3.5.1.5.2 | done | `TestSubscribeShowSample` |
| GSH-7 | With `updates_only` the current state is not sent: a ONCE sends `sync_response` alone, a STREAM's first update is the next sample | gnmi 3.5.1.2 | done | `TestSubscribeShowOnce`, `TestSubscribeShowSample` |
| GSH-8 | A path that does not exist yet does not close a STREAM's RPC; the target goes on and sends when it does | gnmi 3.5.1.3 | done | `TestSubscribeShowSample` |
| GSH-9 | A second SubscriptionList on the RPC is answered with an error of InvalidArgument and the RPC stays; TARGET_DEFINED with a `sample_interval` is refused InvalidArgument | gnmi 3.5.1.1, 3.5.1.5.2 | done | `TestSubscribeShowRefusals`, `TestSubscribeShowSample` |

## Options the spec leaves open, and the choice

1. **ON_CHANGE.** A show has no change event: its value exists only
   when the stack is asked. Emulating one by polling and comparing
   would be a sample the collector cannot see the interval of.
   Refused Unimplemented, with the message naming SAMPLE.
   TARGET_DEFINED is the target's choice by the spec, and the choice
   is a sample at the floor.
2. **The lowest interval.** A sample of the schema is a read of the
   control plane's memory and its floor is a second. A sample of a
   show is a vtysh run or a dataplane dump on the user plane, asked
   across the SCi. Its floor is its own, 10 seconds; below it is
   refused as GSH-5 says and 0 means the floor.
3. **A slow stack.** Each subscription samples on its own ticker,
   which drops the ticks that arrive while a sample still runs, so
   one subscription never holds more than one run at a time. How many
   subscriptions a collector may open is not bounded here; only an
   authenticated client can open one.
4. **A sample that fails** (the user plane away, the stack not
   answering). In a STREAM it sends nothing and the RPC stays, which
   is GSH-8 read for a show: the path does not exist at that moment.
   In a ONCE it fails the RPC with Unavailable, as the same show's
   Get does, since there is no later to wait for.
5. **`suppress_redundant`.** The spec has it leaf by leaf. A show is
   one opaque value, so the comparison is of the whole document. A
   stack that puts a counter or an uptime in its answer therefore
   never repeats itself, and the flag suppresses nothing for that
   show; the docs say so.
6. **An unknown show name, and show paths mixed with schema paths.**
   Both are refused before anything is sent: the first is a path
   outside every module the target supports (as a schema path is,
   CFG-27), the second is two kinds of subscription in one list.
7. **The LDP show's shape.** The stack's JSON passed through, as
   every routing show is (ADR 0038 point 8); no model of ours for
   it.

## v0 behavior and audited defects

v0 had neither: no gNMI Subscribe on operational shows and no LDP
show.

## Oracles and real equipment

gnmic is the collector of the lab (tests/lib/gnmi-watch.sh), run in
`sample` mode for these cases. FRR 10's ldpd answers `show mpls ldp
neighbor json` in the default VRF only. The author read both changes
on a v1.0.0 LNS lab: `ldp-neighbors` returning the PE's session
OPERATIONAL, and a 10 second sample of `bgp-summary` 10.0 seconds
apart showing a neighbor Active after its shutdown and Established
after it was undone.

## No-lock-in and resilience answers

- A second access protocol, a second transport: untouched.
- A non-VPP user plane: a show is asked of the user plane by kind
  across the SCi, and a user plane that has no LDP refuses the kind.
- Policy: the floor is a constant of the server, not an operator's
  setting; it protects the user plane, and nobody has asked for
  another value.
- Resilience: a show is read from the user plane named, whatever its
  groups' states. A subscription is the collector's RPC with one
  control plane instance and ends with it, as every Subscribe does.

## Exit

- `TestShow` (the LDP command, the refusal in an instance),
  `TestSubscribeShowRefusals`, `TestSubscribeShowOnce`,
  `TestSubscribeShowSample`.
- tests/25-l3vpn "The Operator Reads A Member's LDP Session Over
  gNMI"; tests/12-routing "A Sample Subscription On A Member's Peers
  Sees The Session Drop".
