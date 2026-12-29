# A dataplane restart that is not an interface event

Living design for ADR 0120, built from
research/dataplane-restart-without-interface-loss.md (ledger DRI-1 to
DRI-11). It lands in the order of the last section; each step extends
this document with what it closes.

## The pieces

| Piece | Where | Ledger | State |
| --- | --- | --- | --- |
| The relaunch started by the exit: a pidfd on the attached VPP, the launch's end from the API socket appearing and then accepting, no wait before a first retry | osvbng `internal/dataplane/vpp/exitwatch.go`, `driver.go` Run, `launch.go` launchVPP; `internal/agent/retry.go` | DRI-3, DRI-11 | done |
| The kernel read once the restore has ended, starting at once | osvbng-vpp patches 0011, 0012, 0015; osvbng `internal/agent/agent.go` resyncKernelRoutes | DRI-6, DRI-11 | done |
| One LDP capability from the first hello to the last | osvbng `internal/routing/frr/render.go` renderLdp | DRI-9 | done |
| A BGP neighbour counts toward readiness once heard from in this dataplane life | osvbng `internal/routing/frr/converge.go` DataplaneBack, bgpConverged; `internal/agent/agent.go` OnDataplaneEpoch | ADR 0120 point 12 | done |
| Whether a session that outlived a long outage still reads as connected once the interfaces are kept: measured then, and answered with one rule for every protocol if it does | - | ADR 0120 amendment, point 3 | open |
| Persistent mirror taps (linux-cp `persistent-taps`); an interface up before its pair, so no down is copied onto a device that is there; a loopback made with its device's address | osvbng-vpp patch 0016; osvbng `launch.go` renderStartupConf, `entities.go` applyCoreInterface and reconcileCoreIf, `mirror.go` deviceMAC | DRI-1, ADR 0120 points 1, 9, 10 | done |
| The carrier holder: one detached queue of each mirror tap, for the agent's life | osvbng `internal/kernelnet/taps.go` HoldTap, `mirror.go` holdTap | DRI-2 | done |
| A failed relaunch: a launch that fails, or a VPP that dies before it has run `HealthyLife` (two minutes), lets every held carrier go, and the routing stack sees its links down | osvbng `driver.go` Run, `mirror.go` carrierLost | DRI-7, DRI-8, ADR 0120 point 7 and amendment point 1 | done |
| A device follows its mirror entity: removed with its pair, and swept after a restore that left nothing pending | osvbng `mirror.go` dropDevice, SweepMirrorDevices; `internal/agent/agent.go` OnDataplaneEpoch | ADR 0120 point 11 and amendment point 2 | done |
| A user plane stopped for good removes its devices: on a packaged host the package's removal deletes the namespace; in a container the namespace is the container's and goes with it | osvbng `deploy/deb/dataplane.prerm`; tests/56-host-packages | ADR 0120 point 11, ADR 0098's amendment | done |
| The lab case | osvbng tests/25-l3vpn `A VPP Restart On The Active Member Is No Event To The Routing Stack` | DRI-10 | done |

## What a restart costs today, after the first two pieces

tests/25-l3vpn, VPP killed on a member, the member's own logs:

| Step | Started by | After the kill |
| --- | --- | --- |
| The exit is known | the pidfd | 0.26 to 0.28 s, nearly all of it the `docker exec` that delivers the kill |
| `vpp launched` | the exit | 0.4 ms after it |
| The API socket accepts, the punt attached, adoption done | the socket appearing, then its first accepted connect | about 0.2 s after the launch |
| The mirror restored (22 entities) | adoption ending | 0.70 to 0.75 s |
| The kernel's routes read | the restore ending | 7 ms after the request |

Before: 3.73 s to `vpp launched`, 4.16 s to the restore, 2.0 s more to
the first dump. What remains after the restore is the routing stack
recovering its interfaces, which is the rest of this design.

**The socket's file is not the launch's end** (osvbng #824,
2026-12-19). The file appears at VPP's `bind`, and VPP listens in the
next call it makes on the socket (vppinfra/socket.c,
`clib_socket_init`). A connect between the two is refused. The launch
returned at the file, and on a packaged host's first boot
(tests/56-host-packages) the attachment's connect landed in that gap:
refused, and the stream's first retry, which has no backoff since the
relaunch was made to start at the exit, found the socket still
refusing and launched a second VPP beside the first, 160 ms after it.
Both ran until the unit stopped. The kernel has no event for another
process's `listen`, so `launchVPP` repeats the connect with no wait
between attempts until it is accepted, the VPP exits or `launchTimeout`
ends it; the gap is one `umask` call wide. The launch is over when the
socket accepts, and every other way out of `launchVPP` leaves no VPP
running.

## The audit of indexes (DRI-4, DRI-5)

The question (Brandon, 2026-12-18): with the kernel side kept, can a
subscriber or a route be programmed against an index of the life
before. Read on osvbng main at the commit of this document:

**The driver keeps nothing of a life.** `Driver.Run` empties the
circuit registry on every new attachment before anything resolves
against it (`circuits.reset`: ports by name and by index, circuits,
tables, core interfaces, sessions of every protocol, NAT, the
observed interfaces), then the groups, the three group gates and
bng_l2tp's handles, and rebuilds from what the dataplane itself
reports (adoption, ADR 0022). A new VPP reports nothing, so every
handle used afterwards was returned by this VPP. What is not reset is
keyed by name and holds no index: the launch settings, the desired
aggregation, the frames held for an L2TP entity (by entity id), each
port's link (by role, rewritten at adoption). `aggs` holds member
indexes and is rebuilt when the aggregated ports are made.

**The restore never guesses.** The agent applies its mirror in passes
and repeats over what was refused until a pass makes no progress
(`Agent.restore`). A session whose circuit is not there, a circuit
whose lender is not, is refused by the driver, which resolves the
name at its own edge (rule 5) and has no entry to resolve; the entity
waits in `pending`. Nothing is applied against a remembered value
because none is remembered.

**The Go side keeps no kernel ifindex.** Every use in
`internal/kernelnet` is a lookup by name at the moment of use
(`LinkByName`, then the route or address written with the index just
read). The sessions' kernel routes (ADR 0118) are withdrawn on a new
epoch and written again as the sessions are restored, by device name.

**linux-cp's maps are the new process's.** The pair database (host
ifindex to interface) starts empty in a new VPP and is filled as the
pairs are made. With persistent taps the kernel's ifindex for a name
is the same as before and the pair's indexes are new, which is the
ordinary case for linux-cp: it never held the old ones.

**What the kept kernel changes, and the answer:**

- A route notification that arrives after a pair exists and before
  the restore has ended is handled against the tables of that
  instant. The synchronization after the restore sweeps what it added
  wrongly and adds what it could not (DRI-6); patch 0012 keeps a pair
  made meanwhile from opening a second socket.
- The kernel's neighbours survive. linux-cp mirrors them at the
  synchronization against the new pair; a neighbour that changed
  while VPP was away is the kernel's to have learned, since the tap's
  queue was held and frames for it were dropped, not answered.
- The sessions' kernel routes: today they die with the tap and are
  written again. Kept, the withdrawal on a new epoch is what removes
  them, so a session that is not restored leaves no route behind. The
  case for it: a session deleted at the CP while VPP was away has no
  kernel route after the restore.

## Readiness after a restart (ADR 0120 point 12)

Found on tests/03 while proving the relaunch: a member stopped for 7 s
and booted read its BGP session as Established with both End-of-RIB
markers 1.2 s after its restore, was given the group, and lost the
session a second later. Both bgpd logs say why: `Hold Timer Expired`
on the core and on the member within 4 ms of each other, 9 s (the
core's `timers 3 9`) after the last message either had read, which
fell 1.4 s after the member was back. Until that instant both ends
show Established. The read was always possible in that window; the
faster relaunch made it likely.

`DataplaneBack` forgets what was read and records when the life
began; `bgpConverged` then counts a neighbour only when
`bgpTimerLastRead` puts its last message after that moment. bgpd
keeps a read's time to the second, so the age is taken a second
older than printed: a read is never counted that could be from
before. An agent life that finds its dataplane running asks for
nothing, since nothing was interrupted.

What it costs: after every dataplane restart a member is not ready
until its neighbour's next message, a keepalive interval at most. An
active group does not move for it (`connected` is emptied on a new
epoch, so the reason is "not connected", never "lost"); a move onto
the member waits that long. `withdrawSessionRoutes` still says BGP
went down with the old VPP's taps: true today for what rides the
taps, not for a session between loopbacks, and not at all once the
interfaces are kept, when its comment and its timing are read again.

**Not yet read**, and read before the tap patch merges: bng_ipoe,
bng_pppoe and bng_l2tp for anything they take from linux-cp's pair of
an interface (a host ifindex, a tap's index) and keep; the VXLAN and
EVPN paths in `internal/kernelnet/evpn.go`, which hold a bridge and a
VXLAN device of their own that already outlive VPP.

## The product's timers left on a recovery path (DRI-11)

Found by reading every ticker, sleep and timer in the user plane's
agent, routing driver and VPP driver. Each is either an event that is
missing or a backoff that has to say what it protects (rule 15):

| Where | What it times | Verdict |
| --- | --- | --- |
| `agent.Retry` backoff | the second and later relaunch in a row | a backoff on a failing loop; never before a first attempt |
| `launchTimeout` | giving up on a VPP that never binds its socket | a give-up bound, not on the path of a restart that works |
| `livenessInterval`, 3 s | a VPP whose pid is unknown, a region replaced | no event exists; not how a death is found any more |
| `waitExit` | the operator's restart waiting for the stopped VPP to end | the process's own event since osvbng #1012, a pidfd as a death's is: ended is enough, reaped is not needed, and a 50 ms poll of the pid was here before, which also took a zombie for a VPP still running |
| `Agent.RetryInterval`, 2 s | entities the restore's passes left pending | **to fix**: a pending entity is retried when what it waits for exists, an event the driver has |
| `frr` `daemonsEvery`, 5 s (`readGap` is gone, ADR 0142) | reading the protocols' neighbours, which ends a member's NOT_READY | **to fix**: FRR pushes nothing (ADR 0038 point 8), so the read that finds a neighbour heard from comes on a kernel route event or on this period; a session that survived moves no route, so a member's return to READY can wait up to 5 s past the neighbour's message. It needs an event from the daemons, which is a decision of its own (BMP, a log, a hook) |
| `frr` `grRestartTime` | how long a local bgpd restart is held as connected | the restart time FRR advertises to its peers, a protocol timer |
| linux-cp `sync_attempt_delay_ms`, `sync_batch_delay_ms` | a synchronization after a socket error | the error's storm; not on a requested one (patch 0015) |
| `lacpTickInterval`, 1 s | a partner that stops answering on a link that stays up | LACP's own state, read; the link's event is acted on at once |
| `kernelnet` `WatchRetry` | subscribing to netlink again after a subscription could not be taken | a backoff on a failing loop. A subscription that was up and that the kernel dropped is taken again at once (osvbng #1012); every drop waited this pause first before |

## The lab case (DRI-10)

One case in tests/25-l3vpn and one in tests/12-routing, the suites'
ordinary protocol timers: VPP is killed on the active member under a
flow from the PE to a subscriber, and the case reads the member's
logs, the P's and the PE's for the time of every step above and of
every routing event. It fails when a neighbour, an LDP session or a
BGP session of the member changes state, when a route of the member
leaves the PE, and when the flow's loss is longer than the time from
the kill to the restore plus the synchronization. The bound is read
from the run's own timestamps, not written as a number of seconds.

## Order

1. The proof by hand, before any patch (ADR 0120's amendment): taps
   held from outside on tests/25, an LDP and a BGP session across a
   VPP kill, a sub-interface in a VRF peering with a CE on a pair;
   vpp-dev and gerrit searched for an earlier attempt. A result
   against the design goes back to Brandon.
2. The rest of the audit above, and how a routed access sub-interface
   and control traffic to a subscriber's address are carried today.
3. The linux-cp patches: persistent taps and attach; no state written
   to an attached device before the interface is as the mirror asks;
   the MAC kept (points 1, 9, 10). With them, the holder in the agent
   (point 2) and a device following its mirror entity (point 11,
   amendment point 2), and the lab case of DRI-10 with the suite's
   check that no device is left without an entity.
4. A failed relaunch said by the member (point 7, amendment point 1):
   a launch that fails, a VPP that dies in its restore, a second
   death inside the healthy window, on one box and on a pair.

The two polls of the timers table are their own changes and wait on
none of this.

## The proof by hand (2026-12-18, before any patch)

Asked of the design: do the sessions go on working, or only look up
until a hold timer ends them. Taps made persistent and one detached
queue held on each from outside the product (the research note's two
tools), VPP killed on a member, main at osvbng #746.

**First run, as the product is: no.** On tests/52-evpn-access (the
uplink a tagged sub-interface, BGP `timers 3 9`) the session read
Established for 9 s and then reset, `Hold Timer Expired`: neither end
had read a KEEPALIVE since the kill. The kernel's events say why. The
driver makes an interface's pair before it brings the interface up
(entities.go: the mirror first, since lcp-sync copies only what
changes after the pair), so linux-cp copies a down onto the device
that outlived the last VPP: both loopbacks and the sub-interface went
administratively down, the kernel removed their IPv6 addresses and
the routes through them, ospfd lost its neighbour (back 4 s after the
kill) and nothing reached the core's loopback until it was. On
tests/25-l3vpn the port's tap is the port's own interface, already
up, and only the loopbacks went down. ADR 0120 point 9 is therefore
not a detail of the patch: without it the change does nothing.

**Second run, with no down written: yes.** An experiment in the
driver, not merged: an interface whose device already exists is
brought up before its pair. The kernel saw no down, no carrier loss
and nothing deleted.

| Lab | Session | After the kill |
| --- | --- | --- |
| tests/52, sub-interface | BGP to the core, hold 9 s | a KEEPALIVE read on both ends within 2 s, counted every 3 s after, no reset at 16 s; the OSPF neighbour's age unbroken |
| tests/25 | LDP, member and P | OPERATIONAL with unbroken uptime on both at 5 s, 75 s and 200 s, past the 180 s hold |
| tests/25 | BGP to the PE, hold 9 s | KEEPALIVEs counted on both ends throughout (12 before, 79 at 200 s), no reset |
| tests/25 | the VRF's labels | all four demux entries back in VPP |

Not run: a routed sub-interface in a VRF peering with a CE on a pair,
and a session's kernel route across the restart. Neither has a lab
today.

Written here first: "the experiment's ordering is not the fix, a
device that does not exist yet would be left down". That was wrong,
and the source says so: `lcp_itf_pair_create` copies the interface's
admin state to the host device as it makes the pair, for a new device
as for one that is there. So the ordering is the fix and it is the
driver's: an interface is brought up before its pair (As built).

## As built (2026-12-19)

osvbng-vpp #70 and the osvbng change that pins it.

**How little linux-cp needed.** One option. The tap driver already
has `TAP_FLAG_PERSIST`, a pair that opens the name of a persistent
tap is given the device, and a sub-interface's pair already takes a
VLAN device that exists. The rest is the driver's and the agent's.

**The driver's four parts** (`internal/dataplane/vpp/mirror.go`):

- *Up before the pair.* `reconcileCoreIf` took the admin state last;
  it is now taken before `reconcileMirror`, for an interface the
  driver made (a loopback, a vlan uplink). The port's own interface
  was up already, which is why the first proof saw only loopbacks and
  the sub-interface go down.
- *The carrier.* `holdTap` on every reconcile of a mirrored interface
  with a tap of its own, and of the port's tap under a vlan uplink,
  so a pair adopted from a running VPP by a new agent is held too.
  The queues are the agent life's and are not emptied with the
  registry.
- *Removal.* `dropDevice` with the pair's delete, since linux-cp's
  leaves a persistent device; `SweepMirrorDevices` after a restore,
  asked by the agent only when nothing is pending, keeping every
  device a core interface or a port of this life could own.
- *A failed relaunch.* `carrierLost` closes every held queue when the
  launch fails or the VPP that died had run less than `HealthyLife`.
  It is ADR 0120's point 7 done at the layer the whole ADR works at:
  the member does not tell each protocol to withdraw, it lets its
  links go down and each protocol does what it does for a dead link.
  The operator's own `restart-dataplane` never lets go.

**Measured, by the product alone** (tests/25, VPP killed on the active
member under traffic, the attachment older than two minutes): no link
down, no carrier loss and nothing deleted in the kernel; LDP with the
P and BGP with the PE unbroken on both ends; each end reads the
other's KEEPALIVEs again, four of them, more than the 9 s hold spans;
the group stays, the labels are back, no session flapped. A VPP
killed 90 s into its life: `mirror taps' carrier released`, three
taps NO-CARRIER, relaunched after the 1 s backoff, LDP back 15 s
later, as before this ADR.

**Found, not fixed** (the amendment's point 3: measured first):

- Fixed (osvbng #775, ADR 0120's second amendment): a VRF with no BGP
  neighbour of its own was connected on the evidence of a dynamic
  route in its table (ADR 0066). Those routes now stay in the kernel,
  so after the young VPP's death above the member reported its group
  UP 3 ms after the restore, while OSPF and LDP in the default
  instance were still coming back; a move onto the member in that
  window would not have been held. Such a VRF now waits for the
  default instance, by the default instance's own rules and with its
  reason (`internal/routing/frr/converge.go`, `waits.fed`). Measured
  on tests/25 through two kills of a young VPP: the group read
  NOT_READY, "network instance customer-a is not connected: fed by
  the default instance, where ospf has no neighbor in Full; ...",
  from the restore until the default instance's BGP was heard from
  again, 11 s after the second kill, and UP from then.
- Fixed (osvbng #780): a user plane stopped for good left its
  devices. Where they are left depends on whose the namespace is. The
  box's compose file and the chart run the supervisor in a container,
  and the `dataplane` namespace is a mount of that container: a
  persistent tap and a VRF device made there were gone from the host
  when the container exited (tried with the user plane's image on the
  host's network). A packaged host makes the namespace on the host,
  and it outlived the unit and the package. Removing
  `osvbng-dataplane` now stops the unit and deletes the namespace
  (ADR 0098's amendment); a killed VPP and a restart of the unit
  still keep every device with its index (tests/56).
- Not searched far: two web searches found no earlier attempt at
  persistent linux-cp taps on vpp-dev or in VyOS's queue.

**The sessions' kernel routes stay too** (ADR 0120 point 6, which
replaces ADR 0118 point 8). A new dataplane life used to withdraw
every session's route from the kernel and write it back after the
restore, which cost nothing while FRR lost its interfaces anyway. With
the interfaces kept it would have been a BGP withdrawal and a new
advertisement a route on every restart. The agent no longer withdraws:
the restore hands each session's routes over unchanged, the routing
driver's sync finds nothing to write, and only a session the new life
could not take loses its own (`Agent.dropUnrestoredSessionRoutes`).
tests/13 "A VPP Restart On The Active Member Keeps The Group And Its
Routes" samples the core through the kill: the path from the member
at every half second for 12 s, no kernel write, the group in place.
That case used to assert the opposite, the group promoted to the
other member, which was the behaviour before this ADR.
