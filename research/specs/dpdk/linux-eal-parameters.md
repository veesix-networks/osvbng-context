# DPDK EAL parameters (Linux)

- Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/linux_gsg/linux_eal_parameters.rst
- Fetched: 2026-11-05
- Describes: doc/guides/linux_gsg/linux_eal_parameters.rst and the eal_args.include.rst it includes, at DPDK v26.03 tag (commit 0e093f95276d0a152abcdd373dd580bd4e07e7f5); newer upstream releases exist (v26.07, v26.11-rc2)
- Converted from the upstream reStructuredText source; include directives are left as in the source. The included eal_args.include.rst follows under its own Source subheading.

---


## Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/linux_gsg/linux_eal_parameters.rst

..  SPDX-License-Identifier: BSD-3-Clause
    Copyright(c) 2018 Intel Corporation.

EAL parameters
==============

This document contains a list of all EAL parameters. These parameters can be
used by any DPDK application running on Linux.

Common EAL parameters
---------------------

The following EAL parameters are common to all platforms supported by DPDK.

.. include:: eal_args.include.rst

Linux-specific EAL parameters
-----------------------------

In addition to common EAL parameters, there are also Linux-specific EAL
parameters.

Device-related options
~~~~~~~~~~~~~~~~~~~~~~

*   ``--create-uio-dev``

    Create ``/dev/uioX`` files for devices bound to igb_uio kernel driver
    (usually done by the igb_uio driver itself).

*   ``--vmware-tsc-map``

    Use VMware TSC map instead of native RDTSC.

*   ``--no-hpet``

    Do not use the HPET timer.

*   ``--vfio-intr <legacy|msi|msix>``

    Use specified interrupt mode for devices bound to VFIO kernel driver.

*   ``--vfio-vf-token <uuid>``

    Use specified VF token for devices bound to VFIO kernel driver.

Multiprocessing-related options
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

*   ``--file-prefix <prefix name>``

    Use a different shared data file prefix for a DPDK process. This option
    allows running multiple independent DPDK primary/secondary processes under
    different prefixes.

Memory-related options
~~~~~~~~~~~~~~~~~~~~~~

*   ``--legacy-mem``

    Use legacy DPDK memory allocation mode.

*   ``--numa-mem <amounts of memory per NUMA node>``

    Preallocate specified amounts of memory per NUMA node. The parameter is a
    comma-separated list of values. For example::

        --numa-mem 1024,2048

    This will allocate 1 gigabyte of memory on NUMA node 0, and 2048 megabytes of
    memory on NUMA node 1.

*   ``--numa-limit <amounts of memory per NUMA node>``

    Place a per-NUMA node upper limit on memory use (non-legacy memory mode only).
    0 will disable the limit for a particular NUMA node.

*   ``--single-file-segments``

    Create fewer files in hugetlbfs (non-legacy mode only).

*   ``--huge-dir <path to hugetlbfs directory>``

    Use specified hugetlbfs directory instead of autodetected ones. This can be
    a sub-directory within a hugetlbfs mountpoint.

*   ``--huge-unlink[=existing|always|never]``

    No ``--huge-unlink`` option or ``--huge-unlink=existing`` is the default:
    existing hugepage files are removed and re-created
    to ensure the kernel clears the memory and prevents any data leaks.

    With ``--huge-unlink`` (no value) or ``--huge-unlink=always``,
    hugepage files are also removed before mapping them,
    so that the application leaves no files in hugetlbfs.
    This mode implies no multi-process support.

    When ``--huge-unlink=never`` is specified, existing hugepage files
    are never removed, but are remapped instead, allowing hugepage reuse.
    This makes restart faster by saving time to clear memory at initialization,
    but it may slow down zeroed allocations later.
    Reused hugepages can contain data from previous processes that used them,
    which may be a security concern.
    Hugepage files created in this mode are also not removed
    when all the hugepages mapped from them are freed,
    which allows to reuse these files after a restart.

*   ``--match-allocations``

    Free hugepages back to system exactly as they were originally allocated.

Other options
~~~~~~~~~~~~~

*   ``--syslog <syslog facility>``

    Set syslog facility. Valid syslog facilities are::

        auth
        cron
        daemon
        ftp
        kern
        lpr
        mail
        news
        syslog
        user
        uucp
        local0
        local1
        local2
        local3
        local4
        local5
        local6
        local7


## Source: https://github.com/DPDK/dpdk/blob/v26.03/doc/guides/linux_gsg/eal_args.include.rst

..  SPDX-License-Identifier: BSD-3-Clause
    Copyright(c) 2018 Intel Corporation.

Lcore-related options
~~~~~~~~~~~~~~~~~~~~~

*   ``-l, --lcores <core list>``

    List of cores to run on

    Simplest argument format is ``<c1>[-c2][,c3[-c4],...]``
    where ``c1``, ``c2``, etc are core indexes between 0 and ``RTE_MAX_LCORE`` (default 128).

    This argument can also be used to map lcore set to physical cpu set

    The argument format is::

       <lcores[@cpus]>[<,lcores[@cpus]>...]

    Lcore and CPU lists are grouped by ``(`` and ``)`` within the group.
    The ``-`` character is used as a range separator and ``,`` is used as a
    single number separator.
    The grouping ``()`` can be omitted for single element group.
    The ``@`` can be omitted if cpus and lcores have the same value.

    Examples:

    ``--lcores=1-3``
      Run threads on physical CPUs 1, 2 and 3,
      with each thread having the same lcore id as the physical CPU id.

    ``--lcores=1@(1,2)``
      Run a single thread with lcore id 1,
      but with that thread bound to both physical CPUs 1 and 2,
      so it can run on either, as determined by the operating system.

    ``--lcores=1@31,2@32,3@33``
      Run threads having internal lcore ids of 1, 2 and 3,
      but with the threads being bound to physical CPUs 31, 32 and 33 respectively.

    ``--lcores='(1-3)@(31-33)'``
      Run three threads with lcore ids 1, 2 and 3.
      Unlike the previous example above,
      each of these threads is not bound to one specific physical CPU,
      but rather, all three threads are instead bound to the three physical CPUs 31, 32 and 33.
      This means that each of the three threads can move between the physical CPUs 31-33,
      as decided by the OS as the application runs.

    ``--lcores='(1-3)@20'``
      Run three threads, with lcore ids 1, 2 and 3,
      where all three threads are bound to (can only run on) physical CPU 20.

.. note::

   Binding multiple DPDK lcores to a single physical CPU can cause problems with poor performance
   or deadlock when using DPDK rings or memory pools or spinlocks.
   Such a configuration should only be used with care.

.. note::

   As shown in the examples above, and depending on the shell in use,
   it is sometimes necessary to enclose the lcores parameter value in quotes,
   for example, when the parameter value starts with a ``(`` character.

.. note::

    At a given instance only one core option ``--lcores``, ``-l`` or ``-c`` can
    be used.

*  ``-R, --remap-lcore-ids [<start lcore id>]``

   Enable automatic remapping of lcore-ids to a contiguous set starting from 0,
   or from a user-provided value.

   When this flag is passed, the lcores specified by core mask or core list options
   are taken as the physical cores on which the application will run,
   and one thread will be started per core, with sequential lcore-ids.

   For example: ``dpdk-test -l 20-24 -R``
   will start 5 threads with lcore-ids 0 to 4 on physical cores 20 to 24.

   Another example: ``dpdk-test -l 140-144 -R=10``
   will start 5 threads with lcore-ids 10 to 14 on physical cores 140 to 144.

.. note::

    When using with the ``--lcores`` option, only simple core lists are allowed.
    The ``@`` symbol to bind lcores to physical cpus,
    and the use of ``()`` for core groupings,
    are not allowed when ``-R`` or ``--remap-lcore-ids`` is also used.

*   ``--main-lcore <core ID>``

    Core ID that is used as main.

*   ``-S, --service-corelist <service core list>``

    List of cores to be used as service cores.


Device-related options
~~~~~~~~~~~~~~~~~~~~~~

*   ``-b, --block <[domain:]bus:devid.func>``

    Skip probing a PCI device to prevent EAL from using it.
    Multiple -b options are allowed.

.. note::
    Block list cannot be used with the allow list ``-a`` option.

*   ``-a, --allow <[domain:]bus:devid.func>``

    Add a PCI device into the list of devices to probe.

.. note::
    Allow list cannot be used with the block list ``-b`` option.

*   ``--vdev <device arguments>``

    Add a virtual device using the format::

       <driver><id>[,key=val, ...]

    For example::

       --vdev 'net_pcap0,rx_pcap=input.pcap,tx_pcap=output.pcap'

*   ``-d, --driver-path <path to shared object or directory>``

    Load external drivers. An argument can be a single shared object file, or a
    directory containing multiple driver shared objects. Multiple -d options are
    allowed.

*   ``--no-pci``

    Disable PCI bus.

Multiprocessing-related options
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

*   ``--proc-type <primary|secondary|auto>``

    Set the type of the current process.

*   ``--base-virtaddr <address>``

    Attempt to use a different starting address for all memory maps of the
    primary DPDK process. This can be helpful if secondary processes cannot
    start due to conflicts in address map.

Memory-related options
~~~~~~~~~~~~~~~~~~~~~~

*   ``-n, --memory-channels <number of channels>``

    Set the number of memory channels to use.

*   ``-r, --memory-ranks <number of ranks>``

    Set the number of memory ranks (auto-detected by default).

*   ``-m, --memory-size <megabytes>``

    Amount of memory to preallocate at startup.

*   ``--in-memory``

    Do not create any shared data structures and run entirely in memory. Implies
    ``--no-shconf`` and (if applicable) ``--huge-unlink``.

*   ``--iova-mode <pa|va>``

    Force IOVA mode to a specific value.

*   ``--huge-worker-stack[=size]``

    Allocate worker stack memory from hugepage memory. Stack size defaults
    to system pthread stack size unless the optional size (in kbytes) is
    specified.

Debugging options
~~~~~~~~~~~~~~~~~

*   ``--no-shconf``

    No shared files created (implies no secondary process support).

*   ``--no-huge``

    Use anonymous memory instead of hugepages (implies no secondary process
    support).

*   ``--log-level <type:val>``

    Specify log level for a specific component. For example::

        --log-level lib.eal:debug

    Can be specified multiple times.

*   ``--trace=<regex-match>``

    Enable trace based on regular expression trace name. By default, the trace is
    disabled. User must specify this option to enable trace.
    For example:

    Global trace configuration for EAL only::

        --trace=eal

    Global trace configuration for ALL the components::

        --trace=.*

    Can be specified multiple times up to 32 times.

*   ``--trace-dir=<directory path>``

    Specify trace directory for trace output. For example:

    Configuring ``/tmp/`` as a trace output directory::

        --trace-dir=/tmp

    By default, trace output will be created at the ``home`` directory and parameter
    must be specified once only.

*   ``--trace-bufsz=<val>``

    Specify maximum size of allocated memory for trace output for each thread.
    Valid unit can be either ``B`` or ``K`` or ``M`` for ``Bytes``, ``KBytes``
    and ``MBytes`` respectively. For example:

    Configuring ``2MB`` as a maximum size for trace output file::

        --trace-bufsz=2M

    By default, size of trace output file is ``1MB`` and parameter
    must be specified once only.

*   ``--trace-mode=<o[verwrite] | d[iscard] >``

    Specify the mode of update of trace output file. Either update on a file
    can be wrapped or discarded when file size reaches its maximum limit.
    For example:

    To ``discard`` update on trace output file::

        --trace-mode=d or --trace-mode=discard

    Default mode is ``overwrite`` and parameter must be specified once only.

Other options
~~~~~~~~~~~~~

*   ``-h, --help``

    Display help message listing all EAL parameters.

*   ``-v, --version``

    Display the version information on startup.

*   ``--mbuf-pool-ops-name``:

    Pool ops name for mbuf to use.

*   ``--telemetry``:

    Enable telemetry (enabled by default).

*   ``--no-telemetry``:

    Disable telemetry.

*   ``--force-max-simd-bitwidth=<val>``:

    Specify the maximum SIMD bitwidth size to handle. This limits which vector paths,
    if any, are taken, as any paths taken must use a bitwidth below the max bitwidth limit.
    For example, to allow all SIMD bitwidths up to and including AVX-512::

        --force-max-simd-bitwidth=512

    The following example shows limiting the bitwidth to 64-bits to disable all vector code::

        --force-max-simd-bitwidth=64

    To disable use of max SIMD bitwidth limit::

        --force-max-simd-bitwidth=0

