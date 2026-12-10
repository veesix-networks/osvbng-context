# Research note: the agent's core (the UP agent on the CPU of VPP's main thread against a CPU of its own)

Written before implementation, per ADR 0024.

- Issue: the throughput track (production readiness before packages,
  Brandon, 2026-12-08), its fifth item
- Phase 1 step or work package: none, a defect track after v1.0.0
- Feeds ADRs: 0102; it amends ADR 0050 point 8 and narrows ADR 0101
  point 6

## Question

The dataplane holds a wave of subscribers seconds after the control
plane answered it: 6 to 10 s at 50,000 and about 20 s at 100,000 mixed
(research/cgnat-at-scale.md, M7). A subscriber whose DHCP or PPP is
answered and whose session VPP does not yet hold has an address and no
forwarding. The agent is pinned to the CPU of VPP's main thread (ADR
0050 point 8) and runs there at nice 19 (ADR 0101 point 6). Is the
shared CPU the lag, what does a CPU of its own cost and buy, and what
should a box do by default.

## Sources read

- osvbng at 2c5d1487: `docker/up-entrypoint.sh` (the cpuset read, the
  agent and FRR started under `taskset` on the main core),
  `internal/dataplane/vpp/launch.go` (`startOver`, `workerCPUs`, the
  `cpu { relative main-core N workers W }` stanza), `yield.go`,
  `deploy/box/docker-compose.yml` (`cpuset`), the chart's `cpus` and
  `mainCore`.
- VPP at the pin, `src/vlib/threads.c` `vlib_thread_init`: the main
  thread takes `main_lcore`, each worker `clib_bitmap_first_set` of
  the CPUs still available with CPU 0 held out, so the workers are the
  lowest CPUs of the set after the main thread's and whatever is above
  them is never used.
- ADR 0050 point 8, ADR 0048 points 1 and 6, ADR 0101 point 6 and
  research/up-apply-rate.md M10.
- No standard speaks of where a process runs.

## Measurements

tests/55-scale-mlx5 on the mlx5 host (VM 124, two sockets of eight
CPUs, the ConnectX-5 on node 0), main as merged (osvbng 2c5d1487), a
standing lab, each of the four waves run by itself at `-v waves:50000
-v rate:5000 -v outstanding:10000`, three passes an arm. Beside each
wave: bpftrace on `vlib_worker_thread_barrier_sync_int` and
`_release` (every closure over 2 ms printed), `rx_missed_errors` of
access0 before and after, the CPU time of the agent and of VPP's main
thread, and that thread's context switches.

The arms: **shared**, the box as shipped, `OSVBNG_CPUS=4-6`, the main
thread and the agent on 4, the workers on 5 and 6; **own**,
`OSVBNG_CPUS=4-7`, the same VPP and every thread of the agent moved to
7 with `taskset -a -cp` after it attached. Each arm twice: with the
CP, Redis and bngblaster wherever the kernel put them (nothing on VM
124 keeps them off 4 to 7), and with those three held to CPUs 0 to 3
and 8 to 15 (`docker update --cpuset-cpus`).

M1. **On a CPU of its own the dataplane holds a wave when the control
plane has answered it.** Seconds from the start of the wave until the
dataplane held every session (`seconds_to_installed`), three passes,
the CP and bngblaster held off the user plane's CPUs:

| Wave | Shared | Own |
| --- | --- | --- |
| IPoE 50,000 | 32, 29, 29 | 29, 23, 21 |
| PPPoE 50,000 | 50, 48, 46 | 42, 39, 42 |
| IPoE with NAT 50,000 | 39, 39, 37 | 22, 24, 31 |
| Mixed 100,000 | 87, 85, 88 | 67, 71, 70 |

The same less `seconds_to_full`, which is how long an answered
subscriber waits for forwarding: shared 8 to 11 s for IPoE, 9 to 12 s
for PPPoE, 7 to 15 s with NAT and 19 to 22 s mixed; own 0 to 2 s in
every wave of every pass.

M2. **The control plane's answer is no later for it.**
`seconds_to_full`, the same passes: IPoE 22, 18, 21 shared and 27, 23,
21 own; PPPoE 38, 39, 37 and 42, 39, 42; NAT 32, 26, 22 and 22, 24,
31; mixed 65, 66, 66 and 66, 71, 69. The answer and the install now
end together, at the control plane's rate.

M3. **A release is faster where it was the agent's.** Seconds from
the stop to the last session gone: mixed 35, 30, 32 shared and 22, 24,
22 own; PPPoE 14, 16, 13 and 11, 11, 10; IPoE 19, 18, 17 and 13, 15,
16; NAT 29, 25, 26 and 25, 23, 22.

M4. **Nothing was missed at the access port in any arm, and the long
barrier closures are not the shared CPU's.** `rx_missed_errors` did
not move in 48 waves. Closures over 20 ms: 3 to 6 a wave in both arms
(45 shared and 43 own over the twelve waves of the first run), the
longest 25 to 49 ms in the single waves and 55 to 90 ms in the mixed
one, shared and own alike. Closures over 2 ms were fewer on a CPU of
its own (mixed 119 to 205 a wave shared, 33 to 54 own). The 20 ms and
longer ones are a handler's own length, not a descheduled main thread,
and are not this note's: they have cost no frame since ADR 0101.

M5. **The main thread does a third less work and is switched out a
fifth as often.** Its CPU time across the mixed wave: 51 to 54 s
shared, 34 to 36 s own; involuntary context switches 44,000 to 53,000
shared, 7,500 to 14,000 own; voluntary 1,020,000 to 1,090,000 shared, 155,000
to 220,000 own. The agent's own CPU time is the same in both arms (49 to
56 s of the mixed wave, 0.7 of a CPU), so it is not short of CPU on
the shared one: it is short of the moments the main thread has it.

M6. **A CPU the agent shares with the control plane is still better
than the main thread's.** With the CP, Redis and bngblaster free to
run on CPU 7 beside the agent: installed IPoE 25, 26, 28; PPPoE 45,
49, 50; NAT 27, 30, 33; mixed 70, 79, 69, the dataplane 0 to 2 s
behind the answer, the answer itself up to 10 s later than in M2 in
the mixed wave. A
box should keep its other work off the user plane's CPUs, as the docs
already say of VPP's.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| ACR-1 | The agent runs on the CPUs of the user plane's set that VPP's main thread and its workers do not take, at the default priority | M1, M3, M5 | done | TestAgentTakesTheCPUsItsDataplaneLeavesSpare; tests/55-scale-mlx5 "The Agent Runs On The CPU The Dataplane Leaves Spare" |
| ACR-2 | With no CPU spare the agent shares the main thread's and yields it to a dataplane with workers, as before | ADR 0101 point 6 | done | TestAgentTakesTheCPUsItsDataplaneLeavesSpare; TestAgentYieldsTheMainCoreToADataplaneWithWorkers; tests/49-box-compose "The Agent Shares The Main Thread's CPU When The Workers Leave None" |
| ACR-3 | A dataplane relaunched with other workers moves the agent to what that one leaves, and back to the main thread's CPU when it leaves none | ADR 0048 point 5 | done | TestAgentTakesTheCPUsItsDataplaneLeavesSpare |
| ACR-4 | A VPP the agent launches takes the whole set whatever CPUs the agent is on | ADR 0050 point 8 | done | TestStartOverWidensTheChildAndRestores; tests/55-scale-mlx5 "The Agent Runs On The CPU The Dataplane Leaves Spare" (the main thread on 4 with the agent on 7) |
| ACR-5 | The dataplane holds each wave of tests/55 within seconds of the control plane's answer | M1 | done | tests/55-scale-mlx5, three consecutive runs (Exit) |

## Options the spec leaves open, and the choice

(a) **The CPUs VPP leaves spare, with no setting** (chosen, Brandon,
2026-12-10). The operator already names the user plane's CPUs
(`OSVBNG_CPUS`, the pod's `cpus`, the unit's `CPUAffinity`) and the
configuration its workers. VPP takes the main thread's CPU and the
lowest CPUs after it for the workers; the agent takes what is above
them. A set sized as before leaves none and behaves as before.

(b) **A setting for the agent's CPU, shared by default.** One more
thing to set on every box, and every box that does not set it keeps
the lag.

(c) **Always a CPU of the set for the agent.** A two CPU box and the
chart's default of two CPUs would lose their one worker or be refused.

(d) **Leave it shared.** The lag stays.

FRR stays on the main thread's CPU: it was not measured, it has no
part in a session's install, and its work beside 100,000 subscribers
is a route a pool.

More than one spare CPU is all given to the agent. One was measured.
The agent's Go runtime follows its affinity (go 1.25), so its appliers
may then run on more than one CPU at once; ADR 0101 point 5 already
makes the driver safe for that and the race detector ran a wave of
100,000 over it.

## v0 behavior and audited defects

v0 ran one process in which VPP's API client shared whatever CPUs the
operator gave the container; nothing was pinned and no worker CPU was
protected from it. Nothing carries over.

## Oracles and real equipment

bngblaster's "established" is the control plane's answer; the
dataplane's own count is read from `show bng_ipoe sessions summary`
and `show bng_pppoe sessions summary` by tests/55 (research/cgnat-at-scale.md, M7).

## No-lock-in and resilience answers

Nothing is protocol or transport specific. The placement is the VPP
driver's: another dataplane's driver decides its own, and the agent
core is untouched. No policy is hardcoded: the operator sizes the set
and the workers, and the agent follows. A backup member's agent is
placed the same way; a switchover moves no process.

## Exit

tests/55-scale-mlx5 whole at `-v waves:50000 -v rate:5000 -v
outstanding:10000` on VM 124 with `OSVBNG_CPUS=4-7`, three consecutive
runs, every case passing, the dataplane holding each wave within
seconds of the control plane's answer; tests/49-box-compose (three
CPUs, the agent on the shared one) and tests/20-restart-survival (an
agent respawned under a VPP that keeps forwarding) green.

As built (osvbng, the branch of ADR 0102), three consecutive runs, 9
of 9 each. Seconds to full and to installed: IPoE 23 and 23, 22 and
24, 22 and 22; PPPoE 41 and 41, 42 and 42, 56 and 56; IPoE with NAT 27
and 29, 30 and 31, 25 and 26; mixed 68 and 68, 68 and 68, 73 and 73.
Released in 12, 13, 12; 10, 11, 11; 24, 23, 24; 21, 22, 21. Main as
merged the night before, on three CPUs: installed in 31, 31, 29; 50,
48, 48; 34, 33, 32; 83, 83, 81, released in 16, 15, 15; 11, 12, 13;
24, 27, 27; 27, 27, 28. tests/49-box-compose 12 of 12 and
tests/20-restart-survival 19 of 19.

Found on the way: a volume named `osvbng_cp-data` made by hand on the
mlx5 host, which `docker compose down -v` skips, had carried the
control plane's journal from run to run of tests/55 and failed
tests/49 on tests/55's configuration. Both suites now remove it by
name before they deploy.
