# ADR 0113 - One host preparation for every way of deploying, and a user plane that reports its host

- Status: Accepted
- Date: 2026-12-16
- Deciders: Brandon

## Context

A user plane's workers poll and never sleep, and a worker held off
its CPU for a few milliseconds loses frames. A kernel told only to
keep programs off those CPUs still runs its own periodic work there
(design/load.md: 4 ms every 61 seconds on Debian 13). Until osvbng
#694 nothing osvbng shipped prevented it, and after it only the
Debian package installer does: a box under compose is prepared by
hand from a line of the docs, a Kubernetes node's guide does not
mention the kernel command line, the hypervisor under the VM image
is not covered, and a user plane on an unprepared host starts
without saying so. Brandon, 2026-12-15, after reading another
dataplane's host installer: the host is part of the product's setup
and of its documentation, for every way of deploying.
research/host-preparation.md (osvbng #695) read the kernel's, DPDK's,
Kubernetes' and libvirt's documentation and put the choices to him.

## Decision

1. **One list of conditions, two readers.** A package holds what a
   user plane needs of its kernel. One function turns a plan (the
   CPUs, the hugepages) into the kernel command line; another reads
   the running kernel and returns what it does not meet. Nothing
   else in the tree writes or looks for a host setting, so the two
   cannot drift.
2. **`osvbng host prepare` and `osvbng host check`**, in the `osvbng`
   command a release publishes by itself. `osvbng install` prepares
   the host through the same function. `prepare` writes GRUB's
   drop-in and says when a reboot is needed; it never reboots, and
   on a host without GRUB it prints the parameters and writes
   nothing. Run again it changes nothing.
3. **It serves a hypervisor by printing, not by defining.** With
   `--guest` it prints the libvirt elements that pin one virtual CPU
   to each CPU prepared, keep the emulator on the host's CPUs and
   back the memory with locked hugepages. Defining guests is the
   hypervisor operator's tooling.
4. **The isolated list is the CPUs named and their hyperthread
   siblings, never CPU 0.** A sibling left to the host shares a
   worker's core. CPU 0 keeps the kernel's time; a plan may name it
   for VPP's main thread, and it is left out of the list.
5. **The user plane checks its polling CPUs at each dataplane start
   and reports.** One warning a finding in its log, and the findings'
   codes in its StatusReport, which the control plane shows as state
   of that user plane. It runs all the same: a lab, a laptop and a
   guest on kernel interfaces are unprepared on purpose.
6. **A setting is taken when it is measured.** The three parameters
   of osvbng #694 are in. Interrupt affinity, transparent hugepages,
   NUMA balancing, the watchdog and the unbound work queues are each
   measured under the load suite first (research/host-preparation.md,
   "Measured") and written, and checked, only where they change loss,
   latency or throughput.
7. **The docs have one page, "Prepare the host"**, and every deploy
   guide starts from it.

## Consequences

- A compose box, a Kubernetes node and a hypervisor get the same
  preparation as a packaged host, from one command.
- An operator sees an unprepared host in `show user-planes` before
  load finds it.
- The contract gains a field (StatusReport.host_findings).
- The codes of the findings are an interface: a code is never
  renamed, and a new condition is a new code.
- osvbng does not tune what it has not measured, so the list is
  shorter than other installers' until the measurements say
  otherwise.

## Alternatives considered

- **A shell script beside the charts and the compose file.** A second
  implementation of the list, which point 1 forbids, and nothing for
  the user plane to check itself against.
- **The user plane refuses to start on an unprepared host.** Every
  lab and every first try would need the refusal turned off; a
  finding in the status is seen by the same operator without that.
- **Apply everything other installers apply.** Changes on hosts we
  cannot justify with a figure, and some of them (frequency caps,
  real-time throttling off) are not harmless.
- **Define the guest ourselves, as the other installer does.** One
  hypervisor's tooling out of several, to maintain for a line of XML.
