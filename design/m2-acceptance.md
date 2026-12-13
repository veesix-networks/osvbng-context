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

### The ports

ADR 0107's cabling, with its amendment of 2026-12-12 for management.
Node A is osvbng-dut-2, node B osvbng-dut-1. Like cards sit in like
slots, so one PCI address names a port on both nodes; "VF n" is the
port's `virtfn<n>`, one of the 8 osvbng-dut makes at boot. A box's
functions are taken from the node's kernel and put on vfio-pci there,
and QEMU gives them whole to the guest behind a virtual IOMMU
(tests/lib/host-vm.sh), where the user plane's unit binds what needs
binding (deploy/deb/bind-dpdk-ports.sh).

| Link | Port (both nodes) | Node A | Node B |
| --- | --- | --- | --- |
| L1 access | ConnectX-5 port 0, 0000:12:00.0 | VF 0 bngblaster's access side (mlx5 netdev in its namespace); VF 1 box A's access0 | VF 0 box B's access0 |
| L3 core | 10G port 0, 0000:37:00.0 | VF 0 the core router's (ixgbevf netdev in its namespace); VF 1 box A's core0 | VF 0 box B's core0 (X710, iavf) |
| L4 management | 10G port 1, 0000:37:00.1 | the PF in bridge `osvbng-acc-mgmt`, with box A's management NIC, the witness and RADIUS | the PF in bridge `osvbng-acc-mgmt`, with box B's management NIC |
| L2 | ConnectX-5 port 1 | spare | spare |

- The access functions and bngblaster's are trusted with spoof
  checking off: bngblaster sends from every subscriber's MAC, and a
  box answers from its group's virtual MAC. L1's wire takes node A's
  access segment to node B, so one subscriber line reaches both boxes,
  the OLT dual-homed to two BNGs.
- In the guest, box A's access0 is 0000:00:03.0 and its core0
  0000:00:04.0, as box B's; the management NIC is virtio, and the
  first NIC is QEMU's user network, which carries nothing of the rig
  but the suite's SSH from the node's loopback.
- L4 is the boxes' management network (ADR 0107's amendment): the
  CPs' votes and journal shipping, each UP's SCi and CPRi to the other
  box's CP, the witness, RADIUS and the CGNAT log, on 172.30.60.0/24
  (node A itself .1, the management station of ACC-10, witness .2,
  RADIUS .3, the collector .4, box A .11, box B .12), a
  network only the pair and its
  servers are on, as deploy/box asks. Docker's FORWARD policy drops
  what is bridged unless allowed, so the rig accepts the bridge's own
  traffic in DOCKER-USER on both nodes while it stands.
- The core segment is one subnet on L3, 10.100.0.0/24 and
  2001:db8:ffff::/64: the core .1 and ::1, box A .11, box B .12. The
  core router's other side is bngblaster's network interface, a veth
  on node A.

### The two nodes held

The suite runs on node A, which `tests/rf-run.sh` claims as for any
suite (standing under `make lab-up`). Node B is held by a claim of
kind `peer` naming node A (tests/lib/peer.sh `take`), so a lab or a
hardware leg there is refused while box B runs; the suite's teardown,
or `make lab-down` for a standing rig, gives it back after box B's
guest, its bridge and its functions are returned. Box B is driven
over osvbng-dut's `ssh peer`: QEMU, the guest's SSH and its files.

### The release's leg

The suite is part of the cycle a release must pass (osvbng #653):
the job `acceptance` of hw.yml runs it whole, in order and with its
slow cases, on a rig built from the commit, and puts the result on
that commit as the status `release-cycle/acceptance`, the fourth
that `scripts/release-gate.sh` and release.yml's gate read. `make
release-cycle` starts it with the NIC legs; alone it is a dispatch
of hw.yml with `acceptance` set and `suites` none. It is a job of
hw.yml so that the workflow orders it after the NIC legs, which need
the ports the rig takes on both nodes; it runs on the runner of the
node with the X520, which is node A and also the lab runner, so
nightly.yml's suites queue for the same runner and never run beside
it. Its teardown gives both nodes back whatever the outcome. The
leg is about 25 minutes with VPP already built on the node.

### The boxes

The release's qcow2 built from this checkout as release.yml builds it
(tests/lib/host-bundles.sh, deploy/image/build.sh), copied to node B,
each guest then given its node settings by `osvbng install --answers`
and the reboot it asks for. The pair is the packages' own settings
files, as an operator edits them: each box's `/etc/osvbng/cp.env` with
ADR 0090's flags (`-lease pair`, the other CP and the witness as
voters, `-config-store journal`, the listeners on the management
address) and `up.env` naming both CPs, its own first. The witness is
`osvbng-cp -lease-witness` in a container on node A, so it fails with
node A and survives node B.

Kea is a container on node A on the core router's far side, beside
bngblaster's network interface, and joins the topology with the first
row that reads it. The CGNAT log collector, which joined with ACC-8,
is a container on node A on L4 beside RADIUS (Brandon, 2026-12-13):
the CP exports the log from the box's own network, as it reaches a
RADIUS server, and the core's far side is not on that network.

One configuration, committed once, carries every case: subscribers
on QinQ, IPoE and PPPoE dual stack, RADIUS for both, QoS and CGNAT
from RADIUS, routes to the core over BGP. A case adds nothing to the
configuration that a later case relies on, so the suite reads as one
ISP's day.

The dynamic authorization server (ACC-9) is enabled with no
listen-address, which is how one configuration serves both CPs (ADR
0056): the CP that leads binds every address of its own and replies
from the one a request was sent to. The RADIUS server is its one
client and sends to the leading box's management address, the source
of the session's accounting.

The northbound (ACC-10) is what a management station needs, set in
each box's `cp.env` as docs/manage/gnmi.md and netconf.md tell an
operator (Brandon, 2026-12-13): gNMI on every address with TLS and a
credentials file in place of the packages' plaintext loopback
listener, NETCONF on the management address with a host key made on
the box once and the EMS's authorized key, the metrics on the
management address. Node A is the station, with an address on L4:
gnmic with a password user, ncclient as the EMS, and the scrape. The
CP has one gNMI listener, so the box's own CLI goes through TLS too,
with the CA and a token; every case runs it that way. A station finds
the CP that leads from the scrape and commits there.

A box loses power (ACC-11) by its QEMU being killed on its node, no
shutdown and no flush, with the guest's disk, its taps and its
functions left as they are (tests/lib/host-vm.sh `power-off`), and is
started again on that disk (`power-on`). "The box that leads" is the
box holding both the CP that leads and the group's active member, the
worst single loss (Brandon, 2026-12-13): the case finds the active
member's box and, where the other box's CP leads, has that CP stopped
gracefully first so the lead moves. Either box can be the one, so a
rerun loses whichever holds the group. The case leaves the box off;
the suite's setup keeps a rig whose box is off, and ACC-12 starts it.

The box comes back (ACC-12) by `power-on`, on the disk it lost power
with. The case takes a box that is off as it finds it; run alone with
both boxes on, it loses the box that leads itself first, ACC-11's loss
without its readings, since each case runs alone under `make
lab-case`. The promotion is never reverted (ADR 0046 point 2), so the
switchover back is the operator's commit of the group's
`active-member` on the CP that leads. The case leaves the group on
up-a, where ACC-3 to ACC-10 read it, and the lead on whichever box has
it: every reader finds the leader from the scrape.

A box is updated (ACC-13) by the documented procedure
(docs/deploy/packages.md): the group moved to the other box's member
first, then `osvbng update plan` and `apply` of the bundle on the box.
The rig builds 0.0.2 beside the 0.0.1 the image holds
(tests/lib/host-bundles.sh, the same dataplane packages) and the case
puts it on the box. The box is the one that leads, so the apply
restarts a CP that leads; the rollback is made on a CP that follows,
the lead handed to the other box first where the update left it on
this one, so the box is updated in both roles. The case leaves both
boxes on 0.0.1 and the group on up-a.

The whole site goes dark (ACC-14) with everyone online: both boxes
lose power in the same moment and the access network with them, so
bngblaster is killed with no release sent, and when the power returns
every subscriber dials at once, bngblaster started as the boxes are
powered on (Brandon, 2026-12-13). The storm is 120 subscribers of the
case's own bngblaster configuration, 60 IPoE and 60 PPPoE, dual stack,
all started in the same second; the two subscribers of the other rows
are left as they are. The count is the rig's: bngblaster's function
holds 128 unicast MACs in its filter and the pool homes 241
addresses. The wave at scale is tests/19's. The case ends its
subscribers and leaves both boxes on and the group on up-a.

Both boxes' BGP sessions to the core run BFD, set by the neighbor's
`bfd` leaf in the one configuration and on the core's peer group (ADR
0038 point 11): a box that loses power says nothing, and without it
the core kept the dead box's path, the best of the two, for FRR's
180 s hold time.

## The acceptance list

"Alone" names the suites that prove the item in isolation today.
"Together" is red until the case of tests/60 named in the row passes
on the rig above; a red row is open work, the top red row is the next
session's issue.

| Id | The ISP can | Alone | Together |
| --- | --- | --- | --- |
| ACC-1 | install both boxes from the release's packages and see both healthy | 56, 57, 58 | green (osvbng #624) |
| ACC-2 | run them as a pair: one CP leads, both UPs in one group, the witness voting | 50, 03 | green (osvbng #624) |
| ACC-3 | peer with the core over BGP and see there the pools that carry every subscriber's address and prefix, from the box that leads the group only (a subscriber's own routes reach the core under its pool, research/framed-route.md) | 12, 13-routing-policy | green (osvbng #624) |
| ACC-4 | bring an IPoE subscriber online on QinQ, dual stack (DHCPv4, DHCPv6 IA_NA and IA_PD), authorised by RADIUS | 04, 11, 15, 17 | green (osvbng #627) |
| ACC-5 | bring a PPPoE subscriber online on QinQ, dual stack (IPCP, IPv6CP, DHCPv6 IA_PD), CHAP against RADIUS | 06-pppoe-radius, 07 | green (osvbng #627) |
| ACC-6 | see accounting Start, Interim and Stop for both at RADIUS | 06-pppoe-radius, 11 | green (osvbng #629) |
| ACC-7 | shape both subscribers from RADIUS and see the rate enforced | 32, 33 | green (osvbng #631) |
| ACC-8 | NAT both subscribers' IPv4 and receive the CGNAT log | 36, 37, 41 | green (osvbng #633) |
| ACC-9 | change a live subscriber's rate by CoA and end one by Disconnect | 18 | green (osvbng #635) |
| ACC-10 | operate it: show the subscribers, read the metrics, commit configuration by gNMI, NETCONF and the CLI | 26, 27, 28, 34 | green (osvbng #637) |
| ACC-11 | lose the box that leads, by power off: every subscriber stays online and forwarding, the other CP leads, accounting continues | 50, 03, 10, 13-radius-switchover | green (osvbng #641) |
| ACC-12 | bring the lost box back: it rejoins as backup, and a switchover back keeps every subscriber | 03, 10, 20, 50 | green (osvbng #643) |
| ACC-13 | update one box with `osvbng update` while subscribers are online, and roll it back | 56 | green (osvbng #646) |
| ACC-14 | take the reconnect storm after a whole-site outage: every subscriber back online | 19 | green (osvbng #648) |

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

- The first run of the whole suite in order, slow cases included,
  was the leg's first dispatch and passed 14 of 14 (osvbng #654, run
  49174878769): ACC-12 from the box ACC-11 had powered off, ACC-13
  and ACC-14 from the state each case before left. Nothing in the
  product or the suite needed changing.
- GitHub's read of a commit's statuses straight after a write missed
  the write once; a leg now tells `release-gate.sh` the status it
  has just set, so the leg that ends last cannot leave the gate
  pending on a cycle that passed.
- The release's qcow2 booted Debian's cloud kernel, which has no i40e,
  iavf or ice, so an X710 VF had no driver and the installer refused
  it: fixed by osvbng #622 (the generic kernel).
- An Intel VF passed to a guest needs its PF at its largest MTU on the
  host, or the 82599 turns the VF's receive off ("VF max_frame 1522
  out of range"); the rig sets it, and docs/deploy/packages.md says
  so for an operator's hypervisor.
- FRR applies rfc8212 to eBGP: a session without an import and an
  export policy exchanges nothing. The configuration carries both.
- At VPP's start the X520's PF logs "VF attempted to set invalid mac"
  a few times for box A's uplink: VPP asks the VF to hold multicast
  MACs (01:00:5e and 33:33 groups) as unicast filter entries and
  ixgbevf refuses each with -34, which box A's UP log repeats as
  `dpdk_add_del_mac_address ... -34`. Nothing is lost: the rig puts
  the PF in all-multicast and the multicast arrives that way (ACC-3's
  IPv6 BGP over link-local depends on it).
- Box A's access function and bngblaster's are functions of one
  ConnectX-5 port, and its e-switch delivers a unicast frame between
  two functions only to a MAC in the receiver's filter; any other
  destination leaves by the wire, promiscuous or not. Box A's OFFER,
  DHCPv6 Reply and PADO to the subscribers' MACs never reached
  bngblaster until the rig put each subscriber's MAC in its function's
  filter (osvbng #627), as a box holds its group's virtual MAC in its
  own. A row that raises bngblaster's session count gets the MACs from
  the same setting.
- The CP serves gNMI on one listener. A box whose gNMI a station
  reaches over TLS has no plaintext loopback listener left, so its
  own CLI needs the CA and a credential on every command (ACC-10 runs
  it with `-ca`, `-server-name` and `-token-file`). `osvbng install`
  writes the loopback listener and knows nothing of the other; an
  operator edits `cp.env` by hand.
- A user plane never left a control plane whose host lost power: its
  connections carried no transport keepalive, so nothing closed them
  and the surviving box's user plane did not associate with the CP
  that took over on its own box. Fixed by osvbng #639 (ADR 0010).
- A CP that took over never declared lost the member that died with
  the CP it took over from, since an association it never held never
  ends, and the group stayed on the dead member for the fault window,
  fifteen minutes by default. Fixed by osvbng #640 (ADR 0046 point
  11).
- With both fixed, the pair's own times on ACC-11, twice, one box
  each: the other CP led 15.3 s after the power was lost, which is the
  lease's duration (ADR 0090), and the group was active on the other
  member at 23.1 and 24.2 s, the hold of ADR 0046 point 11 after the
  CP served. bngblaster's PPPoE session, with LCP echoes every 10 s
  and three misses, stayed up across it. A shorter outage is a
  shorter lease, which no row asks for.
- ACC-11 is the first lab run of the neighbor's `bfd` leaf: no suite
  proves BFD alone.
- ACC-12 found no defect. The returned box's user plane dials its own
  box's CP first, which follows and serves nothing, then the CP that
  leads on the other box; it boots from a mirror that last held the
  group active and still came up BACKUP with nothing announced and
  the core's paths unmoved (ADR 0046 point 10, with a CP up). The
  same return with no CP up anywhere is that point's open edge and no
  row asks for it.
- ACC-12's rig was the first built from main with osvbng #639 and
  #640 in the release's image: the case's own loss passed inside
  ACC-11's bounds, the lease for the lead and thirty seconds more for
  the group.
- `osvbng update` could not finish on a pair. It judged the control
  plane by a bare `osvbng show` on loopback, which a CP that follows
  does not serve and a TLS listener with a credentials file refuses:
  on the rig the leading box answered `error reading server preface`
  and the following box `connection refused`, so an apply would wait
  its sixty seconds and roll back, and the rollback's check fail the
  same way. Fixed by osvbng #645 (ADR 0108): the CP tells systemd
  when it is ready and the tool reads the unit.
- A CP restarted where it led has the lead back before the other box
  asks: it released at its stop and acquired 6 ms after its start,
  inside the other candidate's retry period. So an update of the box
  that leads does not move the lead, as a rule, and the CP is ready
  as a follower only once it knows another holds the lease; ACC-13's
  first run found the first build of #645 saying so too early.
- `osvbng update` installs with dpkg's `--force-confold`: the pair's
  and the northbound's flags in `cp.env` and `up.env` are kept across
  an update and a rollback, which ACC-13 asserts by their hashes.
- ACC-13 updates one box and rolls it back. The second box's update,
  which finishes a pair, an update with the member active, and one
  that changes the dataplane packages have not run on the rig.
- A ConnectX-5 VF's filter holds 128 unicast addresses. The kernel
  takes any number of them (`bridge fdb add` succeeds) and drops what
  does not fit, saying so only in its log: "mdev UC list size (N) >
  (128) max vport list size, some addresses will be dropped". So
  bngblaster behind one function of the port is at most 127
  subscribers, which set ACC-14's 120, and the rig refuses more. A
  storm of thousands on real ports needs bngblaster off a VF's filter:
  the PF, more functions, or the e-switch in switchdev mode.
- ACC-14 found no defect. It is the first cold start of a pair: no CP
  leading anywhere, both journals holding all 120 sessions, both user
  planes booting from their mirrors with no CP to ask. Both re-applied
  their mirrors and the group came back active on up-a alone, the
  mirrors agreeing (ADR 0046 point 10's edge, with the group where the
  CP last put it; a start whose mirrors disagree has not run). Box A's
  CP held the lease 29.6 s after the power returned, the boot and then
  a voter's silence of one lease (ADR 0090), and restored 120
  sessions, leases and NAT mappings from its journal a second later.
  All 120 subscribers were online 33.0 s after the power returned.
- What the pair did with the sessions of before the outage: an IPoE
  subscriber that dialled again kept its session, its address and its
  accounting session, with no Stop and no second Start; a PPPoE
  subscriber's old session was closed with a Stop of Lost-Carrier as
  its new one started.
- Not run on the rig: an outage the subscribers outlive (the boxes
  dark, the CPEs up), one box returning long before the other, and a
  return with RADIUS unreachable.
