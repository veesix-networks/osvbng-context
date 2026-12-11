# Research note: RADIUS accounting at scale (a release of 50,000 accounted subscribers)

Written with the measurements, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08); found while measuring the NAT counter read
  with accounting on
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: none; the one decision (M6) refines research/radius.md's dead time and is recorded here

## Question

Does a wave of tests/55-scale-mlx5 hold when every subscriber is
authenticated and accounted through RADIUS: one Start and one Stop a
subscriber, and nothing left after the release. The suite has had
`-v aaa:radius` since vbng's last days and no run of it at 5,000 a
second was on record.

## Sources read

- osvbng at b35bf377: `internal/cp/pipeline/accounting.go`
  (`OnSessionStats`, `beginStop`, `completeStop`, the `stopping` map),
  `punts.go` (the class shares), `pipeline.go` (`SessionID`,
  `narrow`, `terminate`).
- ADR 0033 points 3 to 5 (the Stop waits for the final report, the
  bound), ADR 0099 (what ends a session is shed last).
- rfc2866 5.1 (one Start, one Stop), rfc2131 4.4.6 (a DHCPRELEASE is
  sent once).
- FreeRADIUS 3.2.7 as the server, its detail file as the oracle.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124), the NAT wave of 50,000
with `-v aaa:radius -v rate:5000 -v outstanding:10000`.

M1. **On main the release loses 15,000 subscribers.** 50,000 Starts
and 35,064 Stops at the server; 14,969 sessions still held by the
control plane and the dataplane when the release window closed, and
left to their leases. The control plane counted 540,995 `punt queue
full: ending`: the releases themselves, shed. The same on the branch
that changed the NAT counter read (35,835 and 14,217), and nothing
like it without RADIUS, where the same wave releases in 19 to 27 s.

M2. **The punt workers waited for the pipeline's lock.** The control
plane's block profile over ten seconds of that release: 307 s of
waiting under `HandlePunt`, 170 s of it in `Pipeline.narrow` and 100 s
in `Pipeline.terminate`.

M3. **The stats handler held it, walking every pending stop.** The
mutex profile of the same ten seconds: 175 s of 282 s of contention
released by `Pipeline.OnSessionStats`. A final report names its
session's entity, and the handler found the stop that waits for it by
walking every pending stop under the lock, building each one's session
id as it went (a `strings.Replacer` a comparison). A release of 50,000
keeps tens of thousands of stops pending, each drawing one final
report: a square. Without accounting no stop is pending and the walk
is over nothing, which is why no local wave met it.

M4. **Indexed by session, the wave holds.** With the pending stops
indexed by session id: 50,000 Starts and 50,000 Stops, nothing left,
released in 32 and 24 s, no ending frame shed, two waves.

M5. **The relay wave was not accounted at all.** The suite's RADIUS
overlay gave three subscriber profiles the RADIUS policy and the relay
wave's fourth, added the same day, kept the local one: no Start, no
Stop, the wave refused. A suite file, fixed with it.

M6. **One unanswered request marked the only server dead.** Eight
waves of 100,000 under RADIUS on a standing lab: five did not
establish everyone, 161 short in the one read closely. The control
plane had logged `radius server dead` once: one Accounting-Request of
3.6 million ran out its schedule (2 s, three attempts) while the
server answered thousands a second, and any request that timed out
marked its server dead. For the 30 s dead time every authentication
was refused, and a PPPoE client that fails CHAP does not try again.
Brandon chose (2026-12-10, the question tool): a server is dead when
it answers nothing, not when it loses a request. The judgement is the
server's: a request that runs out its schedule marks the server dead
only if the server gave no valid reply to anything from that
request's first send to its last timeout; retransmission stays per
request.

M7. **Frames missed at the port, about two waves in thirty.** One
wave of 100,000 left 135 IPoE sessions whose DHCPRELEASE never
reached the control plane (249,865 of 250,000 counted) and another
took 113 s to release; the port counted 704 frames missed at receive.
Not found. Ruled out by measurement: steal (nil), the scheduler (a
worker waits 61 µs a switch, the longest preemption of any VPP thread
in a traced wave 9 ms), the lab's other containers (confined off the
user plane's CPUs, the same closures), a resync, an audit. What is
measured: the barrier is closed 15 to 105 ms three to six times a
wave, behind ordinary calls (`bng_ipoe_session_add` averages 43 µs and
took 58 and 68 ms; a `control_ping` took 15 and 22 ms), and queue 0 of
the port takes ten times queue 1's frames because PPPoE does not
spread by RSS. The candidate is a vector or a counter growing under
the barrier at this session count. Not specific to RADIUS: it is the
100,000 wave at 5,000 a second, which RADIUS made run thirty times.

M8. **Also seen at 100,000 under RADIUS and not fixed:** the session
statistics topic's bus subscriber sheds events ("bus subscriber queue
full"), final reports among them, and tens of thousands of Stops then
go from what the core holds after the 10 s bound (ADR 0033 point 5)
instead of from the final report: with no traffic the counters are
the same, with traffic a Stop would be an interval short. The send
queue toward the user plane shed 310 frames in one of eight waves.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RAS-1 | A final report finds the stop that waits for it by its session, at a cost that does not grow with the stops pending, and each Stop carries its own session's counters | M3; ADR 0033 point 5 | done | TestAFinalReportFindsItsStopAmongManyAndAmongItsSubscribersOwn |
| RAS-2 | With more than one stop pending for a subscriber, a final report goes to the oldest whose Stop has not gone and that waits for the member, else to the oldest that would send its Stop again, never to whichever a map walk met | M3 | done | TestAFinalReportFindsItsStopAmongManyAndAmongItsSubscribersOwn |
| RAS-3 | A wave of 50,000 subscribers authenticated and accounted through RADIUS holds: one Start and one Stop a subscriber at the server, and none left after the release | rfc2866 5.1; M1, M4 | done | tests/55-scale-mlx5 with `-v aaa:radius`, three consecutive runs (Exit) |
| RAS-4 | A RADIUS server is marked dead by a request that ran out its schedule only when the server gave no valid reply to anything from that request's first send to its last timeout; otherwise the request fails by itself, counted, and the next server is tried | M6; Brandon 2026-12-10 | done | TestAServerIsDeadOnlyWhenItAnswersNothing; TestEveryServerDeadRefusesWithTheCounter; TestDeadTimeWithAndWithoutStatusServer |

## Options the spec leaves open, and the choice

The stop index was not a choice: the walk was a cost, not a
behaviour. Which of two pending stops of one subscriber a report
belongs to was whatever the map gave; RAS-2 states it.

When a server is dead was put to Brandon (M6): (a) only when it
answers nothing (chosen); (b) as before, with dead servers tried last
when every one is dead; (c) both, which reverses research/radius.md's
"every server dead refuses"; (d) as designed, with a line in the
docs. The cost of (a): a server that answers now and then is never
marked dead, and its lost requests are counted one by one
(`timeouts-while-answering`).

## v0 behavior and audited defects

v0 sent its Stop from the counters it had polled last and waited for
no final report.

## Oracles and real equipment

bngblaster sends a DHCPRELEASE once and stops; a release shed at the
control plane is a session left to its lease. FreeRADIUS logged 46
Stops beyond the 50,000 in one wave: a Stop sent again with newer
counters when a final report arrives after the first went (ADR 0033
point 5), the same Acct-Session-Id.

## No-lock-in and resilience answers

The index is the pipeline core's and no frontend, transport or
dataplane sees it. It is rebuilt with the pending stops at a restore
and a takeover (`addStop` from the replayed records).

## Exit

tests/55-scale-mlx5 whole with `-v aaa:radius -v waves:50000 -v
rate:5000 -v outstanding:10000` on VM 124, three consecutive runs with
every case passing; tests/11, 06-pppoe-radius, 18 and 13-radius-
switchover green.

As built (the stop index and the dead marking together), three
consecutive runs of tests/55 whole with `-v aaa:radius` at 5,000 a
second, 12 of 12 each, one Start and one Stop a subscriber at the
server in every wave (a few hundred Stops more on the L2TP wave and
now and then on the mixed one: a Stop sent again with newer counters,
the same Acct-Session-Id). Installed, then released: IPoE 27 to 29 s,
15 to 16; PPPoE 44 to 51, 11 to 12; IPoE with NAT 27 to 35, 22 to 25;
L2TP 49 to 53, 16 to 22; VXLAN 33 to 34, 13 to 16; relay 45 to 48, 66
to 141 (its window is 140 s: the Reply to a relayed DHCPv6 Release is
shed behind the releases, research/dhcp-relay-at-scale.md M7); 100,000
mixed 74 to 81, 24 to 27. tests/11-ipoe-radius 16 of 16, tests/06-
pppoe-radius 20 of 20, tests/18-radius-coa 34 of 34, tests/13-radius-
switchover 21 of 21 on the same images.
