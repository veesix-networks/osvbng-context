# Research note: a second dataplane (the driver boundary beyond VPP)

Written before implementation, per ADR 0024.

- Issue: osvbng #943
- Phase 1 step or work package: none; a candidate, not scheduled
- Feeds ADRs: none yet; four proposed under "ADRs this would need"

## Question

osvbng says a UP is a thin agent colocated with a dataplane, VPP
first, eventually hardware, and ADR 0014 gave every southbound one
entity-shaped interface so that a second dataplane would be a package
and a case in `dataplane.Open`. A spike on 2026-12-25 put a second
real dataplane behind that interface for the first time: a Broadcom
Tomahawk switch under NOSaic, IPoE over IPv4 on an any-inner circuit,
forwarded in hardware. Two directions are in view: native Linux with
eBPF, and a switch chip under a network operating system.

The question is what in osvbng is tied to VPP today, in fact and not
in intent, and what has to change so that each further driver costs a
driver and nothing else. Without the answer, whoever writes the second
driver learns the contract's rules by reading the first one, and the
decision whether to build one at all is made on a guess.

This note is the audit and the order of work. The native Linux driver
has its own note, research/linux-dataplane.md.

## Sources read

Code, osvbng at 0ea3914d:

- `internal/agent/dataplane.go`: the `Dataplane` interface and `Mock`.
- `internal/dataplane/dataplane.go`: `Driver`, `Open`.
- `internal/dataplane/vpp/`: the file list and sizes, the outlines of
  `entities.go` and `circuits.go`, the head of `driver.go`.
- `internal/routing/routing.go`, `internal/routing/frr/render.go`
  (interface naming), `internal/kernelnet/kernelnet.go` (`DeviceName`
  and the function list).
- `internal/arch/boundaries_test.go`.
- `api/proto/osvbng/up/v1/capability.proto` (every field),
  `sci.proto` (the entity list), `interfaces.proto`
  (`DataplaneLaunch`, `DataplanePort`), `reports.proto`
  (`DataplaneLoad`).
- `internal/cp`: every read of a capability outside tests.
- Every non-test Go file outside the VPP driver that names vpp,
  sw_if_index, binapi, linux-cp, dpdk, memif or vfio, each hit read.
- The spike: branch `spike/nosaic-dataplane` at 342d06fb,
  `internal/dataplane/nosaic`, whole.

Design memory: ADR 0014 whole; design/up-contract.md, "Driver punt
boundary" and "Dataplane epochs and resync".

Answers taken from the maintainers' work on the VPP driver and not yet
verified here by reading the files they name: the agent's apply order
(`applyRank` in `agent.go`), the call sites of the optional methods,
where gateway ARP and ND live in osvbng-vpp (`bng_srg_arp.c`,
`bng_srg_nd.c`, `bng_srg_announce.c`), and the rules of ADR 0037, 0038,
0041, 0083 and 0101 as stated below. Each is marked "reported".

Not read, and so not relied on: the VPP driver's files in full;
ADR 0022, 0028, 0033, 0036, 0097, 0099, 0117, 0120, 0127;
research/agent-core.md, dataplane-port.md, any-inner-vlan.md; the
routing design. The exit names them.

## What the audit found

### What holds

1. **No VPP in the code above the driver.** Outside
   `internal/dataplane/vpp` the words appear in comments and in the
   host install, update and preparation packages. In the agent, the
   CP, the CPRi and the routing driver there is no VPP type, call or
   flag, and `internal/arch` fails the build on an import that would
   change that.
2. **The contract speaks entities and capabilities.** 35 capability
   fields, 22 of them read by the CP at admission or placement. A UP
   that lacks a thing is refused the thing by name.
3. **Identity is portable.** The spike driver mapped `access0` to the
   switch's `swp1` in its own settings and nothing above it knew.
4. **The cost of the spike confirms it.** Four lines changed in
   existing code (the case in `dataplane.Open`), about 830 lines of
   driver, and an unchanged `osvbng-cp` brought a subscriber up on a
   switch chip.

### What is tied to VPP in fact

**T1. The interface grew from 4 methods to 21.** ADR 0014 decided an
interface that "never grows per feature": `ApplyEntity`,
`DeleteEntity`, `Punts`, `Inject`, and `Run`. `agent.Dataplane` has 21.
Eight of the additions are the shape of a launched software dataplane
with a kernel mirror: `ResyncKernelRoutes`, `SweepMirrorDevices`,
`RestartPending`, `RestartDataplane`, `HoldPorts`, `HostDevices`,
`HostFindings`, `Load`. Two are one feature each: `SetVxlanRemote`,
`AnnounceSrg`. Reported: each is called from few places and each has a
harmless answer (false, nil, nothing done), so this is untidy and not
a blocker. What a driver must respect is their order: `HoldPorts`
before a life starts, `SweepMirrorDevices` only after a restore that
left nothing pending and before `ResyncKernelRoutes`, and a driver
with no `RestartDataplane` advertises `dataplane_restart` false or the
CP sends it.

**T2. A new driver has no honest base.** `Mock` accepts every entity
and records it. The spike driver embeds it and overrides four entity
types, so it accepts a `pppoe_session`, a `nat_pool` or a
`vxlan_terminator` and programs nothing, which ADR 0014 forbids
("accepting state it did not program is forbidden"). Nothing exists
that a real driver can embed and be honest by default.

**T3. The contract's rules are stated per driver.** What an entity may
name and what is refused, with which words, lives in the VPP driver
(`entities.go` 1,502 lines, `circuits.go` 1,043) and again in
`Mock.refusedLocked`, whose comment calls itself "the mock's share of
the VPP driver's refusals". Reported: the agent does order applies
(VRFs, terminators and interfaces, then what a session names, then
sessions, deletes reversed) and does not validate references; the
refusals stay in the driver because they test what is programmed in
this dataplane life, which differs from the agent's mirror after a
failed apply, and some depend on capabilities. So the rules cannot all
move up. What is missing is a statement of them that is independent of
any driver, and a test of a driver against it.

**T4. `dataplane.HealthyLife = vpp.HealthyLife`.** The generic package
takes a constant from the VPP driver, and the agent's retry loop is
set from it.

**T5. Routing meets the dataplane in the kernel, and only the VPP
driver makes the meeting place.** The FRR driver names each
`CoreInterface` in `frr.conf` by `kernelnet.DeviceName(id)`, the
entity's id. The device exists because the VPP driver creates it with
its addresses, VRF and carrier. That is a contract between the two
drivers, written as a comment on `DeviceName`. The spike ran
`-routing mock` and never met it. Reported: ADR 0038 has the UP own
FRR, the rendered `frr.conf` as the only source of truth, and
frr-reload removing what it did not render, so a switch operating
system's own FRR and osvbng's cannot share a configuration. There is
no design for that case.

**T6. The UP's own slow path exists only as VPP plugins.** The
capabilities are worded as what the UP does: `nd_offload` is "the UP
sends the Router Advertisement", `lcp_echo_offload` the PPP keepalive,
and the CP refuses DHCPv6 or PPPoE on a member without them. No path
exists in which the CP answers instead. IPv4 has less: answering ARP
for a group's gateways is required of every UP and has no capability
at all. Reported: these live in osvbng-vpp's `bng_srg` plugin under
ADR 0037, 0041 and 0083. The spike wrote an RFC 826 responder inside
its driver, which answers from the port's MAC and knows no group
state; against the rules under "Options" below it is wrong on every
count but one.

**T7. Some entities and reports describe VPP.** `DataplaneLaunch`
(workers, packet buffers, heap size, a profile),
`DataplanePort.devices`, `HostDevice`, `DataplaneLoad` (worker,
receive queue, buffer pool). They are gated, so a driver refuses them
honestly, but a switch has nothing equivalent to report: its limits
are table occupancy.

**T8. `max_sessions` is one number.** A chip's limits are per table
and depend on the mix. One figure cannot say that.

**T9. Packaging and proof assume VPP.** The UP image, the host
packages, the VM image, host preparation and every lab suite assume
VPP and FRR on Debian. The spike ran the agent as a static binary in a
container on another operating system.

### What the spike could not show

It carried IPoE over IPv4 for one subscriber with no routing stack, no
group with a second member, no counters, no IPv6 and no QoS. Rule 10
was not exercised. A driver that goes further will find more, most
likely in group state (`srg.go`, 780 lines), accounting (`stats.go`)
and adoption (`adopt.go`).

## Requirement ledger

What any southbound must do, drawn from the contract and the audit. No
standard governs the driver boundary; the sources are ADRs and code,
and the TR-459 references are the contract's own.

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| SB-1 | A driver refuses, by name, every entity type it does not program; it never accepts and ignores | ADR 0014 "Honesty is required" | open | - |
| SB-2 | A driver advertises a capability only where it has the mechanism behind it | ADR 0032 point 5 | open | - |
| SB-3 | A punted frame carries its arrival as port role, outer tag and inner tag; a frame whose arrival cannot be resolved is dropped and counted | rule 5, up-contract.md "Driver punt boundary" | open | - |
| SB-4 | The punt queue never blocks the dataplane; the oldest frame is shed when it is full | ADR 0010 amendment of 2026-10-30 | open | - |
| SB-5 | One Run lifetime is one epoch; nothing keyed by a local handle survives it | up-contract.md "Dataplane epochs and resync" | open | - |
| SB-6 | An add of what is there succeeds and changes nothing; a change is one call | rule 12 | open | - |
| SB-7 | The active member answers ARP for a group's gateway addresses from the group's virtual MAC; a backup is silent | ADR 0037, RFC 826 | open | - |
| SB-8 | A backup member sends nothing from the virtual MAC, forwarded traffic included | ADR 0083 | open | - |
| SB-9 | The UP sends RAs and answers RS and NS for the gateways where it advertises nd_offload | capability.proto, ADR 0041 | open | - |
| SB-10 | The UP answers LCP echo where it advertises lcp_echo_offload | capability.proto, TR-459 R-29 | open | - |
| SB-11 | A CoreInterface is a kernel device named by its entity id, with its addresses, VRF and carrier, where a routing stack runs | kernelnet.DeviceName, ADR 0120 | open | - |
| SB-12 | Session counters are cumulative since install, reported only where the dataplane counts, never zeros standing in | ADR 0033 point 5, ADR 0097 | open | - |
| SB-13 | A session is applied on every member of its group and forwards only on the active one | rule 10, ADR 0021 | open | - |
| SB-14 | ApplyEntity is safe for different sessions applied at once | ADR 0101 point 5 | open | - |
| SB-15 | An agent restart does not disturb forwarding: the driver adopts what the dataplane holds | ADR 0022 | open | - |
| SB-16 | No read stops forwarding: counters, shows and adoption are read beside the packet path, never by holding it | osvbng CLAUDE.md rule 16 | open | - |

## Options the design leaves open, and the choice proposed

**O1. Where the contract's rules are stated (T3).** Proposed: a
conformance suite in Go that takes a `Driver` and a way to stand a
fake of its backend, and proves SB-1 to SB-6 and SB-14 the same way
for every driver, the mock included. The refusals that depend on the
entity set alone may move to the agent; "not programmed yet" stays in
the driver.

**O2. What a driver starts from (T2).** Proposed: a base type that
refuses every entity type and every action by name and reports
nothing. A driver embeds it in place of the mock and is honest about
everything it does not override.

**O3. The UP's slow path (T6).** Where a dataplane offloads a
responder it stays in the dataplane; where it does not, the agent runs
it locally; the CP never does (Brandon, 2026-12-25). Proposed: one
package of responders in the agent, fed from a driver's trapped frames
and writing through its inject, each written from its RFC with its own
ledger (RFC 826, 4861, 5227 and 1661 are in research/specs/rfc/). A
driver that uses one advertises the capability, which means the UP
does it. What a responder on a CPU must get right, reported from the
plugin's rules:

- The active member answers from the virtual MAC. A backup drops the
  request and passes it to nothing else. The host's own kernel must
  not answer from the port's MAC.
- On activation the announce is an ARP request for the gateway's
  address (RFC 5227), never a subscriber's, once per encapsulation in
  use, paced; for IPv6 an unsolicited NA of the gateway.
- An RA's source address and MAC are the same on every member.
- A state change reaches the responder in the step that changes
  forwarding, by the event and with no timer (rule 15).
- A storm of requests does not starve DHCP and PPPoE punts.

SB-8 is not a responder's matter: on a switch chip it is a forwarding
rule, and it is the first thing to design for one.

**O4. Gateway ARP in the contract (T6).** Proposed: state it as
required of any UP that advertises IPoE. No capability bit, since no
UP could usefully lack it.

**O5. Routing under another dataplane (T5).** Proposed: keep the rule
that a `CoreInterface` is a kernel device under its entity id
(SB-11); on a platform with its own port devices the driver makes that
device. Open, and Brandon's to decide: on a switch that ships FRR,
whether osvbng's FRR runs in its own namespace with the port devices
given to it, or the switch's FRR is driven some other way.

**O6. The interface's shape (T1).** The optional methods could become
optional interfaces the agent asks for by type. It changes no
behaviour and every method already has a harmless answer, so rule 1
says not yet. Last in the order, if at all.

**O7. Limits (T8).** Nothing until a driver needs it.

**O8. The order of drivers.** Native Linux first, then a switch.

- It needs no hardware, so its suites run on any lab host.
- O1 to O4 get built against something testable, and every later
  driver reuses them.
- It can hold the subscriber as an object in the forwarding path,
  which the Tomahawk cannot.
- Parity has a definition already: the lab suites that pass with it
  in place of VPP.

The NOSaic driver stays a spike. Its results are evidence for this
note.

## v0 behaviour and audited defects

ADR 0014 records it: v0's southbound was one method per feature with
sw_if_index in its signatures, and no second implementation was ever
plausible. Not audited again here. The defect not to repeat is the one
T1 drifts toward.

## Oracles and real equipment

Measured on an Edgecore AS7712-32X (BCM56960, Tomahawk) under NOSaic
on 2026-12-25. The code and the output are in
github.com/veesix-networks/nosaic-switch, branch
`board/edgecore-as7712-32x`,
`platform/edgecore-as7712-32x/docs/hosted-bng.md`.

- The agent ran as a container on the switch, in the management VRF,
  associated with a control plane elsewhere.
- An any-inner circuit on one port and outer tag is one chip entry.
  The inner tag was learned from the subscriber's DHCP.
- A subscriber is a host entry plus, for each distinct port, outer and
  inner tag, an egress interface: on this chip family a next hop holds
  a MAC and the tags are the egress interface's. 8,158 egress
  interfaces and 40,956 host entries were free on the idle chip, the
  chip's own counts, not filled.
- ARP and DHCP are trapped by class with a packet rate. A trap with no
  meter stalled the switch daemon's receive path under a loop.
- 20 of 20 pings were forwarded with the access port's CPU counters
  unchanged.
- This chip family has no per-subscriber queue, no PPPoE or L2TP
  termination and no NAT.

Not measured: the subscriber setup rate, behaviour at the table
limits, anything against a subscriber oracle (the far side was a
namespace on a looped port).

Not verified, and not to be relied on: whether a virtual port on this
family can carry the tag rewrite in place of an egress interface;
what the Broadcom DNX family offers per subscriber; what SAI can
express of an any-inner circuit. OpenBCM's source is the place to read
the first two.

## No-lock-in and resilience answers

1. A second access protocol: O3 decides it. LCP echo in the agent is
   what lets PPPoE run on a dataplane with no PPP offload; without it
   PPPoE is refused at admission, honestly.
2. A second transport: untouched; a driver advertises what it has.
3. A non-VPP UP: the subject. Today yes for IPoE over IPv4 with no
   routing, at the cost of T2, T3 and T6.
4. Hardcoded policy: the spike driver's trap rates are its own
   settings. A real driver takes them from `PuntPolicer`.
5. Resilience: not exercised. SB-7, SB-8 and SB-13 are the
   requirements. A second driver's exit test includes a switchover
   between a VPP member and a member on the other dataplane in one
   group, both ways, since that case proves the contract and not the
   driver.

## ADRs this would need

- An amendment to ADR 0014: the refusing base (O2) and the
  conformance suite as the statement of the contract's rules (O1).
- The UP's slow path: in the agent where the dataplane does not
  offload it, never in the CP (O3, O4).
- The licence of what a driver loads or links: eBPF programs
  (research/linux-dataplane.md), a vendor's SDK behind a socket.
- FRR on a platform that ships its own (O5).

## Exit

For this note: the unread sources above read, the reported statements
verified against the files they name, the unverified chip questions
answered from OpenBCM or removed. For the work it proposes, in order:
`internal/dataplane/conformance` passing for the mock and for the VPP
driver's fake; the refusing base; the slow-path package with its
ledgers; then the native Linux driver by its own note.
