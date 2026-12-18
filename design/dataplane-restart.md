# A dataplane restart that is not an interface event

Living design for ADR 0120, built from
research/dataplane-restart-without-interface-loss.md (ledger DRI-1 to
DRI-11). It lands in the order of the last section; each step extends
this document with what it closes.

## The pieces

| Piece | Where | Ledger | State |
| --- | --- | --- | --- |
| The relaunch started by the exit: a pidfd on the attached VPP, the launch's end from the API socket appearing, no wait before a first retry | osvbng `internal/dataplane/vpp/exitwatch.go`, `driver.go` Run, `launch.go` launchVPP; `internal/agent/retry.go` | DRI-3, DRI-11 | done |
| The kernel read once the restore has ended, starting at once | osvbng-vpp patches 0011, 0012, 0015; osvbng `internal/agent/agent.go` resyncKernelRoutes | DRI-6, DRI-11 | done |
| One LDP capability from the first hello to the last | osvbng `internal/routing/frr/render.go` renderLdp | DRI-9 | done |
| A BGP neighbour counts toward readiness once heard from in this dataplane life | osvbng `internal/routing/frr/converge.go` DataplaneBack, bgpConverged; `internal/agent/agent.go` OnDataplaneEpoch | ADR 0120 point 12 | done |
| Whether a session that outlived a long outage still reads as connected once the interfaces are kept: measured then, and answered with one rule for every protocol if it does | - | ADR 0120 amendment, point 3 | open |
| Persistent mirror taps, a pair that attaches to an existing device, no state written to it until the interface is as the mirror asks | osvbng-vpp, two patches to linux-cp | DRI-1, ADR 0120 points 1, 9, 10 | open |
| The carrier holder | osvbng `internal/dataplane/vpp` beside mirror.go | DRI-2 | open |
| A failed relaunch said by the member, and its groups free to leave: a launch that fails, a VPP that dies in its restore, a second death inside the healthy window | osvbng agent and driver; the CP's existing promotion | DRI-7, DRI-8, ADR 0120 amendment point 1 | open |
| A device follows its mirror entity: removed with it, and by the restore when the entity went while the dataplane was away | osvbng `internal/dataplane/vpp` mirror reconcile, the UP's stop | ADR 0120 point 11 and amendment point 2 | open |
| The lab case that measures the seconds | osvbng tests/25-l3vpn and tests/12-routing | DRI-10 | open |

## What a restart costs today, after the first two pieces

tests/25-l3vpn, VPP killed on a member, the member's own logs:

| Step | Started by | After the kill |
| --- | --- | --- |
| The exit is known | the pidfd | 0.26 to 0.28 s, nearly all of it the `docker exec` that delivers the kill |
| `vpp launched` | the exit | 0.4 ms after it |
| The API socket is bound, the punt attached, adoption done | the socket appearing | about 0.2 s after the launch |
| The mirror restored (22 entities) | adoption ending | 0.70 to 0.75 s |
| The kernel's routes read | the restore ending | 7 ms after the request |

Before: 3.73 s to `vpp launched`, 4.16 s to the restore, 2.0 s more to
the first dump. What remains after the restore is the routing stack
recovering its interfaces, which is the rest of this design.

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
| `waitExit`, 50 ms poll | the operator's restart waiting for the pid to be reaped | the operator's own action; a pidfd does not say reaped |
| `Agent.RetryInterval`, 2 s | entities the restore's passes left pending | **to fix**: a pending entity is retried when what it waits for exists, an event the driver has |
| `frr` `daemonsEvery`, 5 s, and `readGap` | reading the protocols' neighbours, which ends a member's NOT_READY | **to fix**: FRR pushes nothing (ADR 0038 point 8), so the read that finds a neighbour heard from comes on a kernel route event or on this period; a session that survived moves no route, so a member's return to READY can wait up to 5 s past the neighbour's message. It needs an event from the daemons, which is a decision of its own (BMP, a log, a hook) |
| `frr` `grRestartTime` | how long a local bgpd restart is held as connected | the restart time FRR advertises to its peers, a protocol timer |
| linux-cp `sync_attempt_delay_ms`, `sync_batch_delay_ms` | a synchronization after a socket error | the error's storm; not on a requested one (patch 0015) |
| `lacpTickInterval`, 1 s | a partner that stops answering on a link that stays up | LACP's own state, read; the link's event is acted on at once |
| `kernelnet` `WatchRetry` | subscribing to netlink again after it failed | a backoff on a failing loop |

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

The experiment's ordering is not the fix: a device that does not
exist yet would be left down, which is why the mirror comes first.
The fix is in linux-cp, where a pair that attaches to an existing
device takes its state as it is.
