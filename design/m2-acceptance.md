# M2 acceptance: a working BNG, proven together

Living design (Brandon, 2026-12-12). M2's definition of done in
initial-plan-and-endgoal.md is "a small ISP could run production on
this and survive a node failure". Every feature it names has a suite
of its own, each in its own containerlab with its own configuration,
so no run has ever shown them working at once on the deployment an
ISP would install. This document turns that sentence into one list
of cases, run by one suite, tests/60-acceptance, and the red cases of
that list are the work queue until it is green.

## The rig

Two boxes, each running the control plane and the user plane, as the
compact HA pair of ADR 0086: installed from the release's packages
with `osvbng install` (tests/56's shape), the two CPs a pair with a
witness (ADR 0090, `deploy/box/pair.yml`), the two UPs one
resilience group. Beside them a core router running FRR, a RADIUS
server, Kea, a CGNAT log collector and bngblaster as the
subscribers. Each box's access and uplink ports are real NIC ports
under DPDK, as production runs them (Brandon, 2026-12-12): a box on
af_packet or virtio is not the production route and does not satisfy
any row. The nodes, their cabling and which port carries what are
ADR 0107's: each box is the release's qcow2 under KVM on its own
node, access on the ConnectX-5 link, uplink on the X520 to X710 link,
and the rig's machinery on node A so node B can be powered off whole.

One configuration, committed once, carries every case: subscribers
on QinQ, IPoE and PPPoE dual stack, RADIUS for both, QoS and CGNAT
from RADIUS, routes to the core over BGP. A case adds nothing to the
configuration that a later case relies on, so the suite reads as one
ISP's day.

## The acceptance list

"Alone" names the suites that prove the item in isolation today.
"Together" is red until the case of tests/60 named in the row passes
on the rig above; a red row is open work, the top red row is the next
session's issue.

| Id | The ISP can | Alone | Together |
| --- | --- | --- | --- |
| ACC-1 | install both boxes from the release's packages and see both healthy | 56, 57, 58 | red |
| ACC-2 | run them as a pair: one CP leads, both UPs in one group, the witness voting | 50, 03 | red |
| ACC-3 | peer with the core over BGP and see the pool and subscriber routes there | 12, 13-routing-policy | red |
| ACC-4 | bring an IPoE subscriber online on QinQ, dual stack (DHCPv4, DHCPv6 IA_NA and IA_PD), authorised by RADIUS | 04, 11, 15, 17 | red |
| ACC-5 | bring a PPPoE subscriber online on QinQ, dual stack (IPCP, IPv6CP, DHCPv6 IA_PD), CHAP against RADIUS | 06-pppoe-radius, 07 | red |
| ACC-6 | see accounting Start, Interim and Stop for both at RADIUS | 06-pppoe-radius, 11 | red |
| ACC-7 | shape both subscribers from RADIUS and see the rate enforced | 32, 33 | red |
| ACC-8 | NAT both subscribers' IPv4 and receive the CGNAT log | 36, 37, 41 | red |
| ACC-9 | change a live subscriber's rate by CoA and end one by Disconnect | 18 | red |
| ACC-10 | operate it: show the subscribers, read the metrics, commit configuration by gNMI, NETCONF and the CLI | 26, 27, 28, 34 | red |
| ACC-11 | lose the box that leads, by power off: every subscriber stays online and forwarding, the other CP leads, accounting continues | 50, 03, 10, 13-radius-switchover | red |
| ACC-12 | bring the lost box back: it rejoins as backup, and a switchover back keeps every subscriber | 03, 10, 50 | red |
| ACC-13 | update one box with `osvbng update` while subscribers are online, and roll it back | 56 | red |
| ACC-14 | take the reconnect storm after a whole-site outage: every subscriber back online | 19 | red |

## Rules for the queue

- One row at a time, in order. A row is done when its case passes on
  the rig once, by the development cycle: the rig standing, the case
  run by `make lab-case`. A defect the case finds is fixed in the same
  session, by its own PR when it is in product code.
- A case may not weaken the row to pass: if the product cannot do
  what the row says, the row stays red and the fix is the work.
- Work outside this list (more scale, more transports, more IPv6
  methods, packaging beyond ACC-1 and ACC-13) waits until Brandon
  opens it. A gap found while building a row that is not the row's is
  written below, not built.

## Found on the way

Nothing yet.
