# Research note: PPPoE subscribers in the load suite

Written before implementation, per ADR 0024. It builds on
research/load-imix.md, which chose the generator (ADR 0112: TRex
alone, its PPPoE bring-up written for it) and named what had to be
settled on the rig first.

- Issue: osvbng #710
- Phase 1 step or work package: none; todo item 30, in Brandon's order
- Feeds ADRs: none. ADR 0112 point 1 already decides it.

## Question

tests/66-load-mlx5 brings IPoE subscribers up and nothing else, so
no figure says what a box forwards for PPPoE subscribers. They differ
where it matters: a PPPoE session frame is not parsed by a NIC's
hash, so every upstream frame arrives on one queue and one worker
(nic-qualification-matrix.md), and each packet is decapsulated and
encapsulated by the PPPoE plugin. Who is blocked: an operator sizing
a PPPoE box, who has IPoE's figures and no others.

## Sources read

- `research/specs/rfc/rfc2516.txt` 5.1 to 5.5, 6, 7: the four
  discovery packets and PADT, the session stage's framing, the MRU of
  1492 and the options never to ask for.
- `rfc1661.txt` 5.1 to 5.5 and 5.8: Configure-Request, Ack, Nak and
  Reject, Terminate, Echo.
- `rfc1334.txt` 2.2.1 and `rfc1994.txt` 4.1: the PAP request and
  the CHAP response.
- `rfc1332.txt` 3.3: the IP-Address option, asked for with zero and
  given in a Nak.
- osvbng `internal/cp/ppp/yang/osvbng-ppp.yang` (`echo-interval`: 0
  means the box generates no Echo-Request) and
  `internal/cp/pppoe/yang/osvbng-pppoe.yang`
  (`authentication-protocol`).
- research/load-imix.md option 5, "three things to settle on the
  rig", and design/load.md as built.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LPP-1 | The subscriber sends a PADI to the broadcast address with session id 0 and exactly one Service-Name tag, and a PADR to the concentrator that answered, likewise | rfc2516 5.1, 5.3 | open | - |
| LPP-2 | It takes the session id of the PADS and uses it unchanged on every session frame, ethertype 0x8864, code 0 | rfc2516 5.4, 6 | open | - |
| LPP-3 | It asks for no FCS alternatives, ACFC or ACCM, rejects a request for one, and never asks for an MRU over 1492 | rfc2516 7 | open | - |
| LPP-4 | It answers every Configure-Request: an Ack with the options unchanged when all are acceptable, a Reject of the ones it does not know | rfc1661 5.1, 5.2, 5.4 | open | - |
| LPP-5 | It takes an Ack only with the identifier and options of its last request, and after a Nak or a Reject asks again as told | rfc1661 5.2, 5.3, 5.4 | open | - |
| LPP-6 | It answers an Echo-Request with an Echo-Reply of the same identifier, carrying its own magic number | rfc1661 5.8 | open | - |
| LPP-7 | It answers a Terminate-Request with a Terminate-Ack, and ends its own session with a Terminate-Request and then a PADT | rfc1661 5.5; rfc2516 5.5 | open | - |
| LPP-8 | It authenticates with what the box's LCP asked for: a PAP Authenticate-Request repeated until answered, or a CHAP Response to each Challenge | rfc1334 2.2.1; rfc1994 4.1 | open | - |
| LPP-9 | It asks IPCP for its address with 0.0.0.0 and takes the one the Nak gives | rfc1332 3.3 | open | - |
| LPP-10 | Every forwarded packet of a PPPoE trial belongs to a session the box holds, with that session's id, MAC and address in the frame | research/load-imix.md LOAD-11 | open | - |
| LPP-11 | The figures are stated with what the NIC does to PPPoE upstream: one worker's, whatever the worker count | research/load-imix.md LOAD-8, LOAD-12 | open | - |

## Options the spec leaves open, and the choice

1. **The box's LCP echo during a trial.** A PPPoE subscriber must
   answer the box's Echo-Requests for as long as it is up, and TRex
   answers from a Python service, which runs beside traffic only in
   its software mode, at a fraction of the rate (design/load.md, the
   churn profile). The load profile's PPP leaves therefore set
   `echo-interval` 0: the box sends no Echo-Request and the sessions
   stand through a trial with the generator in its hardware mode.
   What that leaves out, the echo answered while traffic runs, is one
   short case in the software mode.
2. **IPv4 only, first.** IPv6CP and the address by SLAAC or DHCPv6
   inside PPP are the IPv6 lab's.
3. **Authentication.** Whichever the box asks for, with the suite's
   local user. Both are written: they are a dozen lines each.
4. **Streams.** A session's frame carries three things that are its
   own: the MAC, the session id and the address. One stream stands
   for a run of subscribers in which all three rise together, as an
   IPoE run is one in which two do; how long such runs are is the
   box's allocation order and is measured.
5. **Downstream probes.** The latency probe coming back to the access
   port is inside PPPoE, which TRex's flow statistics do not parse:
   it is not counted there, as the tagged probe is not in the
   software mode, and the box's ports are the count.

## v0 behavior and audited defects

v0 had no load suite.

## Oracles and real equipment

BNG Blaster's PPPoE subscriber is the oracle of every other suite;
the box holding the same session for TRex's as for its (LOAD-16) is
checked by reading the session on the box, not by a capture.

## No-lock-in and resilience answers

A test's generator: none of the product's seams is touched. One box,
one user plane; no group.

## Exit

tests/66-load-mlx5 with `-v access:pppoe`: the steady, ramp and
search cases, and the search by worker count, each with its report;
docs/hardware/throughput.md with the figures.
