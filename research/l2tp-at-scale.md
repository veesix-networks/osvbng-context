# Research note: L2TP at scale (the box as a LAC with 50,000 tunnelled PPPoE subscribers)

Written before implementation, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08), its sixth item
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: 0103; it supersedes part of ADR 0070 point 1

## Question

What does a box do as an L2TP LAC when 50,000 PPPoE subscribers are
tunnelled to an LNS: how fast do they come up, how fast are they
released, and what is left behind. tests/55-scale-mlx5 had never
carried a tunnelled subscriber, and no L2TP suite places more than a
handful of calls.

## Sources read

- osvbng at 92a140d6: `internal/cp/l2tp/channel.go` (`send`,
  `persist`, the window and Appendix A's slow start), `record.go`
  (`write`, `record`, `restoreTunnel`), `component.go` (`Restore`,
  `resume`), `call.go`; `internal/journal/journal.go` (`Append`, the
  writer's group commit, the syncer).
- osvbng-vpp at 64bab76: `plugins/bng_punt/bng_punt.c` (the default
  rates and bursts, the class floors of ADR 0099).
- rfc2661 5.8 (the reliable delivery of control messages, the receive
  window), 4.4.3 (Receive Window Size, 4 when absent), Appendix A
  (slow start and congestion avoidance); ADR 0070, ADR 0081, ADR 0087
  point 13, ADR 0099, ADR 0101 point 7; design/l2tp.md "The journal"
  and "The control channel".
- bngblaster 0.9.30 as the oracle: one instance is the PPPoE clients
  and the LNSs (`l2tp-server`), its only L2TP role.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124) with a new wave: the
PPPoE ramp on a circuit `ac-pppoe-lac` whose `lac` container names a
tunnel set of four LNSs, bngblaster's `l2tp-server` at 10.100.9.10 to
13 behind the core, receive window 64 each. The dataplane's count is
the sessions its tunnels carry (`show bng_l2tp tunnels`), never the
session listing. osvbng 92a140d6 (ADR 0102 in, the agent on a CPU of
its own).

M1. **At the defaults the wave holds at 1,000 and not at 10,000.**
`-v rate:5000 -v outstanding:10000`: 1,000 full in 16 s; 10,000 had
1,505 established when its window closed at 134 s, with 6,323 calls
cleared as "the peer's answer never came", three tunnels ended by
retransmission exhaustion and four peers marked dead.

M2. **Offered gently, 10,000 hold at 43 a second, and the policer is
why.** `-v rate:500 -v outstanding:800`: 10,000 full and installed in
230 s. A capture of the core link (a wave of 3,000): bngblaster sends
ICRPs four at a time a tunnel, our advertised window, every 12 ms,
and we answer each with its ICCN within 2 ms. Then a tunnel goes
silent for a second: four ICRPs arrived, none was answered, our
retransmission timer fired a second later and the peer's sent them
again. The dataplane counted them: `bng-punt-shm-tx policed
(continuing): frames`, 168 in one wave of 3,000. The L2TP punt
default is 500 packets a second with a burst of 50.

M3. **With the policer open a burst establishes nothing.** `bng_punt
policer protocol l2tp rate 20000 burst 2000`, 10,000 at 5,000 a
second: nothing policed, none established in one run and 1,603 in
the next, four tunnels ended by retransmission exhaustion. The
capture of the second: 826 ICRQs and 122 ICRPs in
the first second, then nineteen seconds in which we sent nothing and
the peer's retransmitted ICRPs arrived one to seven a second.

M4. **The control plane was idle and waiting for its journal.** Its
threads at 0 percent CPU, one in uninterruptible disk wait. Ten
seconds of its block profile: 104 s of waiting for a mutex, 73 s of
it in `journal.(*Journal).Append`, called from
`pipeline.(*Pipeline).admission` (62 percent) and from
`l2tp.(*tunnel).write` (19 percent), with twelve punt workers and the
tunnels' goroutines behind it. Append holds its lock while it queues
to the writer, and the writer was behind.

M5. **The tunnel's record is the volume.** `tunnel.record` put the
whole unacknowledged queue and every call in its exchange into the
record, and `channel.persist` wrote it at every message sent and
every Nr moved. A burst of 10,000 puts 2,500 ICRQs on each tunnel's
queue, since the peer takes 64 at a time: each of about 40,000
messages wrote a record of 2,500 messages and 2,500 calls.

M6. **On memory-backed storage 10,000 hold in 23 s, and 50,000 fill
it.** The control plane's `/data` on a tmpfs of 4 GB, the policer
open: 10,000 full in 23 s, installed in 24 s, released in 13 s. The
wave of 50,000 that followed filled the 4 GB in about a minute
(`write /data/001941.sst: no space left on device`). The protocol
code keeps up; the journal volume does not, on any disk.

M7. **As built, on disk.** With ADR 0103 (the policer opened by hand,
its default not yet built), two runs: 10,000 full and installed in 21
and 19 s, released in 9 and 12 s; 50,000 in 68 and 73 s, released in
21 s both times; 32 and 35 retransmissions a run; the journal 216 MB
after 120,000 calls.

M8. **What bounds it now is the window we advertise.** In M2's
capture a tunnel carries four ICRPs every 12 ms, about 330 calls a
second a tunnel at best; 50,000 over four tunnels in 68 s is 735 a
second. Our Receive Window Size is 4, rfc2661's default (4.4.3). It
is a setting of the tunnel profile and is the next thing to measure.

M9. **At 16 the window stops bounding it** (2026-12-10, osvbng
5cc1a230). The same wave of 50,000 with the tunnel profile's
`receive-window` committed between waves, two waves each: 4 full and
installed in 69 and 68 s; 16 in 52 and 53 s; 64 in 51 and 55 s; 256 in
53 and 54 s. Released in 16 to 22 s whatever the window, 93
retransmissions over the eight waves. Past 16 the wave is the plain
PPPoE wave's (46 to 50 s for 50,000 terminated here), which is the
control plane's own setup rate.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| LSC-1 | A control message costs a constant amount of journal whatever its tunnel holds: each queued message is written once, each call in its exchange once per change, and the tunnel's record holds neither | M5 | done | TestAMessageAndACallAreWrittenOnceWhateverTheTunnelHolds |
| LSC-2 | What ADR 0070 point 2 orders still holds: a message, its call and the tunnel's record are appended before the message leaves, the tunnel's record last | ADR 0070 point 2 | done | TestAMessageAndACallAreWrittenOnceWhateverTheTunnelHolds; TestAFailedWriteClosesTheTunnelAndTellsEveryOwner |
| LSC-3 | A restore makes each tunnel record whole from its message and call records, oldest message first across the wrap, Ns read forward from a message a lost tunnel record counted, and removes what no tunnel record names | ADR 0070 points 5 and 6 | done | TestARestoreMakesEachTunnelRecordWholeFromItsMessagesAndCalls; the restore cases of record_test.go and restore_test.go; tests/48-l2tp-switchover |
| LSC-4 | A record of before, with its queue and calls inside it, is restored and written again in the new shape | M5 | done | TestARestoreMakesEachTunnelRecordWholeFromItsMessagesAndCalls |
| LSC-5 | A tunnel that ends leaves no message and no call record behind | M5 | done | TestAMessageAndACallAreWrittenOnceWhateverTheTunnelHolds |
| LSC-6 | The data format is 2; format 1 is read and stamped forward; the way back folds every tunnel's messages and calls into its record, and a rollback of the packages runs it on the stopped control plane before the older packages go in | ADR 0098 point 7 | done | TestTheWayBackToFormat1FoldsMessagesAndCallsIntoTheirTunnelRecords; TestATakeoverResumesATunnelFromARecordOfBefore; TestBackConvertsOneFormatAtATimeAndStampsBehindEachStep; TestAnEarlierFormatIsReadAndStampedForward; TestConvertDataToTakesTheDataBackAndExits; TestRollbackConvertsNewerDataBackOrIsRefused |
| LSC-7 | One wave of 50,000 tunnelled PPPoE subscribers holds at the defaults: the dataplane's tunnels carry every session, and none after the release | M1, M3, M7 | done | tests/55-scale-mlx5 "PPPoE Subscribers Tunnelled To An LNS Ramp Until A Wave Does Not Hold", three consecutive runs (Exit) |
| LSC-8 | The receive window a tunnel profile advertises defaults to 16 | M9; ADR 0075 amendment of 2026-12-10 | done | TestTunnelProfileDefaultsAreTheSpecs; tests/55-scale-mlx5's L2TP wave at the defaults (Exit) |

## Options the spec leaves open, and the choice

rfc2661 says nothing of what an implementation keeps across a
restart. ADR 0070 chose to keep the control channel; this note keeps
that and changes its shape.

(a) **A record a message and a record a call** (chosen, Brandon,
2026-12-10). ADR 0103.

(b) **A window of calls in their exchange a tunnel, the rest waiting
in memory.** Less code. A call that waits is lost at a restart, and a
mass release needs the same for its CDNs.

(c) **Write the record less often.** It breaks ADR 0070 point 2.

The punt default is an operator's policy and was put to Brandon:
20,000 packets a second with a burst of 2,000, as ADR 0101 point 7
has DHCP and PPPoE discovery. 5,000 and leaving 500 with a line in
the docs were the alternatives.

## v0 behavior and audited defects

v0 had no L2TP.

## Oracles and real equipment

bngblaster's LNS advertises the receive window its `l2tp-server`
entry names (64 here, 16 in tests/45) and sends on a tick of about
12 ms, a window's worth a tick. It retransmits an unacknowledged ICRP
at intervals that grew from 2 to 8 s in the capture. It cannot place a call or be a LAC, so the LNS
side at scale has no oracle here; xl2tpd places one call a tunnel.

## No-lock-in and resilience answers

The change is inside the l2tp component's journal use: no access
protocol, transport or dataplane sees it. A backup member's control
plane receives the two new kinds with the journal like any other; a
takeover reads them through the same restore. ADR 0070's switchover
bound is unchanged, and tests/48-l2tp-switchover is the lab's proof.

## Exit

tests/55-scale-mlx5 whole at `-v waves:50000 -v rate:5000 -v
outstanding:10000` on VM 124, the L2TP wave among its cases, three
consecutive runs at the defaults with every case passing; tests/45,
46, 47 and 48 green.

As built (osvbng with ADR 0103, osvbng-vpp #49's default), three
consecutive runs at the defaults, 10 of 10 each. The L2TP wave of
50,000 full and installed in 68, 66 and 67 s, released in 16, 16 and
21 s. The others beside it, installed: IPoE 30, 24, 28 s; PPPoE 46,
42, 51 s; IPoE with NAT 30, 32, 24 s; 100,000 mixed 74, 75, 79 s.
tests/45-l2tp-lac 16 of 16, tests/46-l2tp-lns 28 of 28,
tests/47-l2tp-radius 15 of 15, tests/48-l2tp-switchover 20 of 20.

The way back on the lab's own journal, after a wave of 50,000 (71 s):
the control plane stopped, `osvbng-cp -convert-data-to 1` stamped 1,
the control plane started again on it, stamped 2 and converged, and a
wave of 10,000 held in 21 s.

With `receive-window` 16 by default (ADR 0075's amendment of
2026-12-10), three consecutive runs of tests/55 whole at the
defaults, 12 of 12 each: the L2TP wave of 50,000 full and installed
in 53, 48 and 51 s, released in 22, 17 and 16 s. tests/45-l2tp-lac 16
of 16, tests/46-l2tp-lns 28 of 28, tests/47-l2tp-radius 15 of 15,
tests/48-l2tp-switchover 20 of 20 on the same images.
