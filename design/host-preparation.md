# Host preparation

Design for osvbng #695, satisfying ADR 0113, from
research/host-preparation.md (ledger HOST). What a user plane needs
of the kernel under it, how a host is given it in every way of
deploying, and how a user plane says its host lacks it.

## The package

`internal/hostprep` is the one list (ADR 0113 point 1). It reads a
kernel through a root directory, `""` on a host and a tree of files
in a test.

- `Plan`: the user plane's CPUs as the operator names them, the
  hugepage size and count, and whether a port is on vfio-pci.
- `Host.Isolated(plan)`: the CPUs kept from the kernel, which are the
  plan's and the hyperthreads sharing their cores
  (`topology/thread_siblings_list`), less CPU 0.
- `Host.Params(plan)`: the kernel command line, in the order written:
  `isolcpus=managed_irq,domain,`, `nohz_full=` and `rcu_nocbs=` on
  the isolated list, `irqaffinity=` on every other CPU the kernel
  says is present (HOST-4), the hugepage parameters, `intel_iommu=on
  iommu=pt` for vfio-pci.
- `Host.Booted(params)`: which of them the running kernel was not
  started with (`/proc/cmdline`), which is when a reboot is needed.
- `Host.Check(cpus)`: the findings for the CPUs that poll.

| Code | Read from | Means |
| --- | --- | --- |
| `cpus-not-isolated` | `/sys/devices/system/cpu/isolated` | the host's programs run beside the dataplane |
| `cpus-not-adaptive-tick` | `/sys/devices/system/cpu/nohz_full` | the kernel's periodic work runs on them: the 4 ms stalls of design/load.md |
| `rcu-callbacks-on-cpus` | `nohz_full`, and `rcu_nocbs=` on `/proc/cmdline` | the CPUs run their own RCU callbacks |
| `siblings-not-isolated` | `thread_siblings_list` against `isolated` | a hyperthread on a worker's core is the host's to use |
| `interrupts-on-cpus` | `/proc/irq/default_smp_affinity` | device interrupts are placed on the CPUs by default |

The interrupts' finding reads the kernel's default and not each
interrupt: some are bound to a CPU by what they are (an IOMMU's fault
interrupt a unit) and never fire, and the rest move as devices come
and go.

A code is never renamed; a new condition is a new code (ADR 0113,
consequences). A setting of research/host-preparation.md's
"Measured" table joins `Params` and `Check` together, in one change,
when its row is measured.

## The command

`osvbng host prepare --cpus <list> [--hugepages <n> --hugepage-size
2M|1G] [--iommu] [--guest] [--print]` and `osvbng host check --cpus
<list>` (`hostprep.Main`, wired in cmd/osvbng beside `install` and
`update`).

`prepare` writes `/etc/default/grub.d/osvbng.cfg`, the file `osvbng
install` already wrote, and runs `update-grub`. A drop-in that says
the same is left alone and `update-grub` is not run (HOST-11). It
then says whether the running kernel lacks any parameter. Without
`/etc/default/grub` it writes nothing and prints the line to add
(HOST-12); `--print` does that on any host. `--guest` adds the
libvirt elements for a guest of one virtual CPU a CPU named
(HOST-9): `vcpupin` each, `emulatorpin` on what the host keeps, and
with hugepages `memoryBacking` with `hugepages`, `locked` and
`nosharepages`.

`check` prints each finding as `code: detail` and the `prepare`
command for the list; it exits 0 with none and 1 with any.

`osvbng install` step 4 calls `Params`, `Env.Write` and `Booted`
(ADR 0098 point 9 as amended); its modules are still its own.

By way of deploying:

| Way | Who runs it |
| --- | --- |
| Debian packages | `osvbng install`, step 4 |
| One box under compose | the operator, `osvbng host prepare` before `docker compose up` |
| Kubernetes node | the operator on each node that carries a user plane, with the kubelet's `reservedSystemCPUs` the host's own CPUs so the exclusive CPUs it grants are the isolated ones (HOST-10) |
| The hypervisor under a guest | the operator, `--guest`; the guest then prepares its own kernel, by `osvbng install` when it is the VM image |

## The user plane's check

The VPP driver checks the CPUs that poll once a dataplane life
(HOST-13): of the CPU set VPP is launched over, the workers' (the
first `workers` CPUs that are neither the main thread's nor CPU 0,
as `cpu { relative }` places them), or the main thread's when there
are no workers. Each finding is one warning in the log, `host not
prepared` with the code and the detail. The codes are the driver's
`HostFindings()`, which the agent sends in every StatusReport as
`host_findings` (contract v0.25). A driver that did not launch its
VPP knows no CPUs and reports none; so does the mock.

The control plane shows them as the user plane's state leaf-list
`host-findings` (`osvbng-user-planes`), a column of `show
user-planes`. Nothing in the control plane acts on them.

Resilience: each member of a group reports its own host; the
group's state is not touched.

## The docs

`docs/deploy/host.md`, "Prepare the host": why, the command, what
each way of deploying does with it, the check and its codes, and
what is not set and why. one-box.md, kubernetes.md, packages.md,
the VM image page and deploy/box's README start from it;
docs/hardware/index.md and throughput.md point to it.

## Ledger mapping

| Id | Where | Proof |
| --- | --- | --- |
| HOST-1, HOST-2, HOST-3, HOST-4, HOST-6, HOST-7 | hostprep `Isolated`, `Params`, `interruptible` | `TestParamsIsolateThePlansCPUsWithTheirSiblings`, `TestCPUZeroIsNeverIsolated`, `TestTheDefaultInterruptAffinityIsReadAcrossItsWords`; tests/56 "After The Reboot The Installer Asked For The Box Is Up By Itself" |
| HOST-9 | hostprep `guestStanza` | `TestPrepareForAGuestPrintsItsPinning` |
| HOST-11 | hostprep `Env.Write`, `Booted` | `TestPrepareWritesOnceAndSaysWhenToReboot` |
| HOST-12 | hostprep `prepare` | `TestPrepareWritesNothingWithoutGRUB` |
| HOST-13 | hostprep `Check`; the VPP driver's `HostFindings`; the agent's StatusReport; `osvbng-user-planes` | `TestCheckFindsEachConditionTheKernelDoesNotMeet`, `TestCheckReportsAndExits`; the driver's and the provider's tests; a lab case |
| HOST-14 | one package | internal/arch: no other package names a kernel parameter |
| HOST-15 | docs/deploy/host.md | the docs build |

## Not built yet

- HOST-10's proof: a k3s node prepared by the command with a user
  plane pinned to the isolated CPUs.
