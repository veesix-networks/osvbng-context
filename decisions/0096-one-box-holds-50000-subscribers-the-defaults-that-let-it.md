# ADR 0096 - One box holds 50,000 subscribers: the defaults that let it, and the knobs beside them

- Status: Accepted
- Date: 2026-12-08
- Deciders: Brandon

## Context

v0 was advertised at 20,000 subscribers a box and was fixed on the rig
for DHCP and PPPoE storms. Before v1.0.0 the new code had been measured
only to 4,000 IPoE sessions (tests/19) and never for PPPoE, so
tests/55-scale-mlx5 was written: deploy/box's compose file on the mlx5
host (a ConnectX-5 port through DPDK, the UP on three CPUs: VPP's main
thread and two workers), bngblaster ramping 5,000, 10,000, 20,000 and
50,000 dual-stack IPoE and PPPoE subscribers at 1,000 setups a second,
with each program's memory sampled before, at full and after the
release.

The first runs found three defects:

- **VPP's statistics memory.** osvbng never sized it, so VPP's own
  32 MB applied. Every subscriber adds per-thread counters (its
  adjacency, its FIB entries, its session); at about 46,600 IPoE
  subscribers an adjacency's counters could not grow and VPP aborted.
- **The dataplane's crash loop.** The agent relaunched VPP and
  reprogrammed 46,600 sessions from its mirror, which aborted it again:
  eight lives in a minute. Its retry counted any life over ten seconds
  as healthy, so the backoff never grew, and nothing told the CP why.
- **PPPoE punt rates.** bng_punt's PPPoE discovery, PPPoE session and
  PPP policers defaulted to 1,000 packets a second. A dual-stack PPPoE
  setup is about 10 session frames and 3 discovery frames, so PPPoE was
  capped near 100 setups a second; a 400-a-second storm was policed
  55,509 times and collapsed into retries and flaps. The control plane
  was idle meanwhile: with the policers out of the way it set up 20,000
  PPPoE sessions at 1,000 a second with none flapped, at 25 percent of a
  core. Nothing let an operator change the rates: the contract had a
  PuntPolicer entity, but no YANG produced it and no driver applied it.

## Decision

**Size the defaults for one box of 50,000 subscribers, and let the
operator change each of them.** Brandon, 2026-12-08, through the
question tool:

1. **stats-size.** A dataplane launch setting beside heap-size and
   packet-buffers (osvbng-user-planes, contract v0.19
   DataplaneLaunch.stats_size_mb), rendered as statseg's size. Unset is
   256 MB, room for about 300,000 subscribers by the measurement.
2. **The dataplane's backoff and its reason.** A dataplane life under
   two minutes is a failure: the agent waits longer before each
   relaunch, up to 30 s. How the last life ended ("vpp died (signal:
   aborted)", from VPP's exit status, which the driver used to discard)
   reaches the CP in StatusReport.dataplane_last_exit (contract v0.19)
   and shows as user-plane state last-dataplane-exit beside
   dataplane-epoch.
3. **PPPoE and PPP punt defaults.** pppoe-sess and ppp 20,000 packets a
   second (burst 2,000), pppoe-disc 5,000 (burst 1,000): about 2,000
   PPPoE setups a second, twice what was measured, the margin DHCP's
   5,000 was given (osvbng-vpp #41). A negative rate to
   bng_punt_policer_configure restores a protocol's default.
4. **punt-policers.** A list per user plane (protocol, rate-pps, burst),
   rendered as PuntPolicer entities (id the protocol's name; contract
   v0.19 adds PUNT_PROTOCOL_PPP for the LNS) and applied by the VPP
   driver as one configure call; a removed protocol gets its default
   back.

## Consequences

Measured with these defaults on the box above (tests/55-scale-mlx5,
2026-12-08), every wave held and released:

| Wave | Time to full | Average setups a second |
| --- | --- | --- |
| IPoE 5,000 / 10,000 / 20,000 / 50,000 | 10 / 15 / 28 / 168 s | 803 / 844 / 785 / 551 |
| PPPoE 5,000 / 10,000 / 20,000 / 50,000 | 13 / 24 / 40 / 258 s | 470 / 465 / 519 / 363 |

At 50,000 the CP held 632 MB (IPoE) and 1,072 MB (PPPoE, after the
IPoE ramp), the agent 342 and 361 MB, VPP 659 and 719 MB, Redis 9 MB;
idle they are 65, 30, 370 and 9 MB, and FRR 81 MB. The journal grew to
about 45 MB. Memory a wave frees is reused by the next.

- The setup rate falls as sessions accumulate beyond 20,000 (to an
  average of 551 a second for IPoE and 363 for PPPoE at 50,000). Every
  session still comes up; where the time goes at that size is the next
  piece of performance work, measured by the same suite.
- tests/55-scale-mlx5 runs by hand on the mlx5 host, not on a
  schedule: it is the yardstick for any change on the setup path.

## Alternatives considered

- **stats-size derived from heap-size:** one knob fewer, but two
  memories tied together that an operator cannot size apart.
- **Punt defaults at exactly the measured 1,000 setups a second:** no
  margin for a reconnect wave above the measured rate.
- **Defaults only, the rates not configurable:** an operator with a
  bigger or smaller box would need a rebuild to change them.
- **Fixing the relaunch loop alone, without the reason:** the next
  unknown cause would again be visible only in the UP's container log.
