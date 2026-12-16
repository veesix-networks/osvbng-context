# Research note: host preparation (the kernel under a user plane, for every way of deploying)

Written before implementation, per ADR 0024.

- Issue: osvbng #695
- Phase 1 step or work package: none; opened by Brandon on 2026-12-15
  from the load work (osvbng #689, #694)
- Feeds ADRs: 0113

## Question

A user plane's workers poll their NIC queues and never sleep. A
worker held off its CPU for a few milliseconds is away for longer
than a receive queue lasts (an mlx5 queue is 1,024 packets, MLX-15:
0.6 ms at 1.6 million packets a second), and the NIC drops what
arrives meanwhile. On an unprepared host the kernel does exactly
that to them, on a timetable (design/load.md, "What the host does to
a worker"). Who is blocked: every operator whose host was not
prepared, which today is everyone who did not use the Debian package
installer, and before osvbng #694 them too.

What exists, by way of deploying:

| Way | What prepares the host today |
| --- | --- |
| Debian packages | `osvbng install`, step 4: a GRUB drop-in with `isolcpus`, `nohz_full`, `rcu_nocbs` and hugepages, the kernel modules (ADR 0098 and its amendment) |
| One box under compose | one bullet of deploy/box's README, by hand |
| Kubernetes node | the guide's kubelet settings and hugepages; nothing of the kernel command line |
| The VM image | the guest runs `osvbng install`; nothing prepares the hypervisor under it |

And in every one of them a user plane on an unprepared host starts
without a word. Three things are asked for (Brandon, 2026-12-15):

1. One host preparation command that serves all four.
2. A check the user plane runs at start, loud on a host that is not
   prepared.
3. A "Prepare the host" page every deploy guide starts from.

With one constraint on what the command sets: each setting another
dataplane's installer applies is measured here under the load suite
first, and taken only where it changes loss, latency or throughput.

## Sources read

- `research/specs/linux/kernel-cpu-isolation.md` (Linux v6.12):
  kernel-parameters `isolcpus=`, `nohz_full=`, `rcu_nocbs=`,
  `rcu_nocb_poll`, `irqaffinity=`, `skew_tick=`,
  `workqueue.unbound_cpus=`, `numa_balancing=`,
  `transparent_hugepage=`, `intel_idle.max_cstate=`,
  `processor.max_cstate=`, `idle=`, `nosoftlockup`, `nmi_watchdog=`,
  the hugepage parameters; timers/no_hz.rst whole;
  kernel-per-CPU-kthreads.rst whole; irq-affinity.rst; sysctl
  `numa_balancing`, `nmi_watchdog`, `watchdog_cpumask`.
- `research/specs/linux/kernel-transparent-hugepage.md`: to the end
  of "Global THP controls".
- `research/specs/dpdk/enable-func.md`, "High Precision Event Timer"
  onward to "Using Linux Core Isolation to Reduce Context Switches":
  `isolcpus`, `nohz_full`, `irqaffinity` together, and not core 0.
- `research/specs/kubernetes/cpu-management-policies.md`: the static
  policy, exclusive CPUs, `reservedSystemCPUs`.
- `research/specs/kubernetes/hugepages.md`.
- `research/specs/linux/libvirt-cpu-tuning.md` (libvirt 10.0.0): CPU
  Allocation, CPU Tuning (`vcpupin`, `emulatorpin`), Memory Backing
  (`hugepages`, `locked`, `nosharepages`), NUMA Node Tuning.
- Another dataplane's host installer, read as an example of the
  practice and not as a source: a shell script that asks for the
  host's own cores, isolates every other one with `isolcpus`,
  `nohz_full` and `rcu_nocbs`, bans them in irqbalance, sets
  `kernel.numa_balancing=0` and `kernel.sched_rt_runtime_us=-1`,
  turns transparent hugepages and KSM off, reserves 1G pages per NUMA
  node, caps core frequencies and defines the guest with one vCPU
  pinned to each isolated thread, hugepage backed.
- Our own measurements: design/load.md and the section "Measured"
  below.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| HOST-1 | The user plane's CPUs are isolated from the scheduler's balancing (`isolcpus=`, domain) | kernel-parameters isolcpus; dpdk enable-func | open | - |
| HOST-2 | The same CPUs are adaptive-tick (`nohz_full=`); one CPU at least stays outside the list and the boot CPU is never in it: CPU 0 is left out of the isolated list whoever names it, and a plan of CPU 0 alone is refused | no_hz.rst "Omit Scheduling-Clock Ticks For CPUs With Only One Runnable Task"; kernel-parameters nohz_full; dpdk enable-func note on core 0 | open | - |
| HOST-3 | The same CPUs have their RCU callbacks offloaded (`rcu_nocbs=`), written beside `nohz_full=` although that implies it, for a kernel built without CONFIG_NO_HZ_FULL | no_hz.rst "RCU Implications"; kernel-parameters rcu_nocbs | open | - |
| HOST-4 | Device interrupts are kept off those CPUs: the default affinity is the host's CPUs (`irqaffinity=`), managed interrupts by `isolcpus=managed_irq`, and irqbalance where it runs is told the same | kernel-parameters irqaffinity, isolcpus managed_irq; irq-affinity.rst; dpdk enable-func | open | - |
| HOST-5 | Unbound kernel work is kept to the host's CPUs (`workqueue.unbound_cpus=`) | kernel-parameters workqueue.unbound_cpus, isolcpus nohz note | open | - |
| HOST-6 | The hyperthread sibling of an isolated CPU is isolated with it, whether or not a worker runs there | measured (design/load.md); the example installer | open | - |
| HOST-7 | Hugepages for the dataplane are reserved at boot, of the size and count asked for | kernel-parameters hugepagesz, hugepages; dpdk sys-reqs | open | - |
| HOST-8 | Transparent hugepages, NUMA balancing and the watchdogs are set only as "Measured" below says | Brandon, 2026-12-15 | open | - |
| HOST-9 | A hypervisor host isolates the guest's CPUs as HOST-1 to HOST-6, and the guest is defined with one vCPU pinned to each, the emulator's threads on the host's CPUs, its memory from hugepages of the NIC's NUMA node, locked | libvirt CPU Tuning, Memory Backing, NUMA Node Tuning | open | - |
| HOST-10 | A Kubernetes node is prepared as HOST-1 to HOST-7 with the kubelet's reserved CPUs the host's own, so the exclusive CPUs it grants are the isolated ones | kubernetes cpu-management-policies, static policy and reservedSystemCPUs | open | - |
| HOST-11 | Preparing is idempotent: run again it changes nothing and says so; it never reboots the host, it says a reboot is needed while the booted command line is not the one written | ADR 0098 point 9 (INS-4) | open | - |
| HOST-12 | On a host whose boot loader it does not know, the command prints the parameters and writes nothing | rule 8a | open | - |
| HOST-13 | The user plane checks its own CPUs at start against the running kernel (isolated, adaptive-tick, RCU offloaded, no interrupt aimed at them, siblings idle) and reports each finding in its log and its status | Brandon, 2026-12-15 | open | - |
| HOST-14 | The check and the command are one list of conditions: what the command sets is what the check reads | rule 1 | open | - |
| HOST-15 | The docs have one page on preparing the host and every deploy guide starts from it | Brandon, 2026-12-15 | open | - |

## Options the spec leaves open, and the choice

**Where the command lives.** `osvbng host prepare` and `osvbng host
check`, in the `osvbng` command a release already publishes by
itself, so a compose box, a Kubernetes node and a hypervisor get it
without the packages. `osvbng install` step 4 becomes a call of the
same code with the answers it already has. Not a shell script beside
the charts: two implementations of one list is what HOST-14 forbids.

**What it is told.** The user plane's CPUs, the hugepage size and
count, and what the CPUs are for: a user plane on this kernel (the
default), or a guest's vCPUs (`--for guest`), which changes only
what is printed afterwards (the libvirt elements of HOST-9 and the
QEMU arguments, ready to paste). It defines no guest: whoever runs
the hypervisor has their own tooling, and a wrong guess at it is
worse than a printed stanza.

**CPU 0.** A plan may name it, as a host of two CPUs must: the first
CPU of the list is VPP's main thread's, which forwards nothing. It is
left out of the isolated list (HOST-2), and a worker that lands on it
or beside it on its core is a finding of the check, not a refusal.

**Siblings.** The isolated list is the CPUs named and their
hyperthread siblings (HOST-6). The user plane's own CPU set stays
what was named. A sibling running the host's work shares the core's
execution with a worker; one that is idle costs nothing measurable
(design/load.md: 2 to 6 percent, inside the spread between runs,
against taking it offline).

**The boot loader.** GRUB by a drop-in, as today. Anything else gets
the parameters printed (HOST-12). Debian 13 with GRUB is what ADR
0098 supports; k3s and RKE2 nodes on other distributions are the
case for the printed line.

**Whether to reboot.** Never (HOST-11). The example installer
reboots the host itself; a host running other people's workloads is
not ours to restart.

**What the check does when the host is not prepared.** It reports
and the user plane runs. A lab, a laptop and a guest under af_packet
are all unprepared on purpose, and a user plane that refused to
start there would be the wrong default. The findings are in the log
at start, one line each, and in the user plane's status so the
control plane's state shows them (the design says where).

**What the check reads.** The CPUs that poll: the workers', or the
main thread's when there are none. The main thread beside workers and
the agent are not checked; nothing is lost when they wait.

**The settings measured before they are taken**: see "Measured".

## Measured

On a lab node (2x Xeon Gold 5120, Debian 13, kernel 6.12.117,
ConnectX-5 Ex at 100G), tests/66-load-mlx5's box with eight workers
and a thousand IPoE subscribers.

The three boot parameters (design/load.md, 2026-12-15): `isolcpus`
alone leaves a spinning CPU held off for 4.0 ms every 61 seconds;
with `nohz_full` and `rcu_nocbs` no gap over 0.36 ms, and five
minutes of the mix at 10 Gb/s each way lost nothing twice.

The rest, each against that boot as the baseline:

| Setting | As the node boots | Changed to | Zero-loss throughput | Latency, average and maximum | Taken |
| --- | --- | --- | --- | --- | --- |
| interrupts aimed at the CPUs (`irqaffinity=`, `isolcpus=managed_irq`, irqbalance) | every CPU | the host's CPUs | to measure | to measure | open |
| transparent hugepages | always | never | to measure | to measure | open |
| `kernel.numa_balancing` | 1 | 0 | to measure | to measure | open |
| the NMI watchdog | on | off | to measure | to measure | open |
| unbound work queues (`workqueue.unbound_cpus=`) | every CPU | the host's CPUs | to measure | to measure | open |

Until a row is measured its setting is not written and not checked
(HOST-4, HOST-5 and HOST-8 stay open). CPU frequency is not in the
table: the lab node's firmware keeps it and the kernel offers no
governor there.

Found while measuring, and not a kernel setting: Ethernet flow
control. mlx5 ports come up sending and obeying pause frames, so a
box past its limit slowed the generator and lost nothing, and the
runs read as the generator's ceiling (design/load.md). The rig turns
it off at both ends and fails a run in which a pause frame was sent.
Whether a user plane's ports should send pause frames at all is the
operator's policy and is not decided here.

## v0 behavior and audited defects

v0 prepared nothing and checked nothing; its documentation named
hugepages and left CPUs to the operator.

## Oracles and real equipment

The generator is TRex on the peer node, and a figure counts only
where the generator, the box's ports and the box's graph agree
(design/load.md). The stall detector beside it is a program that
spins on one CPU reading the clock and records every gap over a
tenth of a millisecond, with the kernel's own trace of that CPU
(`sched_switch`, `workqueue_execute_start`) naming what ran.

## No-lock-in and resilience answers

- A second access protocol, a second transport: untouched, this is
  below both.
- A non-VPP user plane: the conditions are about CPUs that poll, not
  about VPP. A hardware user plane with no polling CPU names none and
  the check has nothing to find.
- Policy hardcoded: the CPU list, the hugepages and the role are the
  operator's. The settings are a list in one package; none is chosen
  inline.
- Resilience: no session state. Each member of a group checks its own
  host, and a group with one unprepared member shows it on that
  member's status, not the group's.

## Exit

- Go tests of the preparation by role and of the check against a
  fake `/proc` and `/sys`.
- tests/56-host-packages: the reboot case asserts the whole command
  line, and a new case that the user plane's status has no finding
  on the installed guest.
- A lab case on a compose box started on an unprepared node: the
  findings are in the log and the status.
- tests/66-load-mlx5 on a node prepared by the command, with no
  runtime preparation by the suite.
