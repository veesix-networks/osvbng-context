# libvirt: pinning a guest's CPUs and backing its memory (domain XML format, v10.0.0)

- Source: https://github.com/libvirt/libvirt/blob/v10.0.0/docs/formatdomain.rst, the sections "CPU Allocation", "CPU Tuning", "Memory Backing" and "NUMA Node Tuning"
- Fetched: 2026-12-15
- Describes: libvirt 10.0.0, the version of Debian 13

```

        <sysinfo type='fwcfg'>
          <entry name='opt/com.example/name'>example value</entry>
          <entry name='opt/com.example/config' file='/tmp/provision.ign'/>
        </sysinfo>

   The ``sysinfo`` element can have multiple ``entry`` child elements. Each
   element then has mandatory ``name`` attribute, which defines the name of the
   blob and must begin with ``opt/`` and to avoid clashing with other names is
   advised to be in form ``opt/$RFQDN/$name`` where ``$RFQDN`` is a reverse
   fully qualified domain name you control. Then, the element can either contain
   the value (to set the blob value directly), or ``file`` attribute (to set the
   blob value from the file).


CPU Allocation
--------------

::

   <domain>
     ...
     <vcpu placement='static' cpuset="1-4,^3,6" current="1">2</vcpu>
     <vcpus>
       <vcpu id='0' enabled='yes' hotpluggable='no' order='1'/>
       <vcpu id='1' enabled='no' hotpluggable='yes'/>
     </vcpus>
     ...
   </domain>

``vcpu``
   The content of this element defines the maximum number of virtual CPUs
   allocated for the guest OS, which must be between 1 and the maximum supported
   by the hypervisor.

   ``cpuset``
      The optional attribute ``cpuset`` is a comma-separated list of physical
      CPU numbers that domain process and virtual CPUs can be pinned to by
      default. (NB: The pinning policy of domain process and virtual CPUs can be
      specified separately by ``cputune``. If the attribute ``emulatorpin`` of
      ``cputune`` is specified, the ``cpuset`` specified by ``vcpu`` here will
      be ignored. Similarly, for virtual CPUs which have the ``vcpupin``
      specified, the ``cpuset`` specified by ``cpuset`` here will be ignored.
      For virtual CPUs which don't have ``vcpupin`` specified, each will be
      pinned to the physical CPUs specified by ``cpuset`` here). Each element in
      that list is either a single CPU number, a range of CPU numbers, or a
      caret followed by a CPU number to be excluded from a previous range.
      :since:`Since 0.4.4`
   ``current``
      The optional attribute ``current`` can be used to specify whether fewer
      than the maximum number of virtual CPUs should be enabled. :since:`Since
      0.8.5`
   ``placement``
      The optional attribute ``placement`` can be used to indicate the CPU
      placement mode for domain process. The value can be either "static" or
      "auto", but defaults to ``placement`` of ``numatune`` or "static" if
      ``cpuset`` is specified. Using "auto" indicates the domain process will be
      pinned to the advisory nodeset from querying numad and the value of
      attribute ``cpuset`` will be ignored if it's specified. If both ``cpuset``
      and ``placement`` are not specified or if ``placement`` is "static", but
      no ``cpuset`` is specified, the domain process will be pinned to all the
      available physical CPUs. :since:`Since 0.9.11 (QEMU and KVM only)`

``vcpus``
   The vcpus element allows to control state of individual vCPUs. The ``id``
   attribute specifies the vCPU id as used by libvirt in other places such as
   vCPU pinning, scheduler information and NUMA assignment. Note that the vCPU
   ID as seen in the guest may differ from libvirt ID in certain cases. Valid
   IDs are from 0 to the maximum vCPU count as set by the ``vcpu`` element minus
   1. The ``enabled`` attribute allows to control the state of the vCPU. Valid
   values are ``yes`` and ``no``. ``hotpluggable`` controls whether given vCPU
   can be hotplugged and hotunplugged in cases when the CPU is enabled at boot.
   Note that all disabled vCPUs must be hotpluggable. Valid values are ``yes``
   and ``no``. ``order`` allows to specify the order to add the online vCPUs.
   For hypervisors/platforms that require to insert multiple vCPUs at once the
   order may be duplicated across all vCPUs that need to be enabled at once.
   Specifying order is not necessary, vCPUs are then added in an arbitrary
   order. If order info is used, it must be used for all online vCPUs.
   Hypervisors may clear or update ordering information during certain
   operations to assure valid configuration. Note that hypervisors may create
   hotpluggable vCPUs differently from boot vCPUs thus special initialization
   may be necessary. Hypervisors may require that vCPUs enabled on boot which
   are not hotpluggable are clustered at the beginning starting with ID 0. It
   may be also required that vCPU 0 is always present and non-hotpluggable. Note
   that providing state for individual CPUs may be necessary to enable support
   of addressable vCPU hotplug and this feature may not be supported by all
   hypervisors. For QEMU the following conditions are required. vCPU 0 needs to
   be enabled and non-hotpluggable. On PPC64 along with it vCPUs that are in the
   same core need to be enabled as well. All non-hotpluggable CPUs present at
   boot need to be grouped after vCPU 0. :since:`Since 2.2.0 (QEMU only)`


IOThreads Allocation
--------------------

IOThreads are dedicated event loop threads for supported disk devices to perform
block I/O requests in order to improve scalability especially on an SMP
host/guest with many LUNs. :since:`Since 1.2.8 (QEMU only)`

::

   <domain>
     ...
     <iothreads>4</iothreads>
     ...
   </domain>

::

   <domain>
     ...
     <iothreadids>
       <iothread id="2"/>
       <iothread id="4"/>
       <iothread id="6"/>
       <iothread id="8" thread_pool_min="2" thread_pool_max="32">
         <poll max='123' grow='456' shrink='789'/>
       </iothread>
     </iothreadids>
     <defaultiothread thread_pool_min="8" thread_pool_max="16"/>
     ...
   </domain>

``iothreads``
   The content of this optional element defines the number of IOThreads to be
   assigned to the domain for use by supported target storage devices. There
   should be only 1 or 2 IOThreads per host CPU. There may be more than one
   supported device assigned to each IOThread. :since:`Since 1.2.8`
``iothreadids``
   The optional ``iothreadids`` element provides the capability to specifically
   define the IOThread ID's for the domain. By default, IOThread ID's are
   sequentially numbered starting from 1 through the number of ``iothreads``
   defined for the domain. The ``id`` attribute is used to define the IOThread
   ID. The ``id`` attribute must be a positive integer greater than 0. If there
   are less ``iothreadids`` defined than ``iothreads`` defined for the domain,
   then libvirt will sequentially fill ``iothreadids`` starting at 1 avoiding
   any predefined ``id``. If there are more ``iothreadids`` defined than
   ``iothreads`` defined for the domain, then the ``iothreads`` value will be
   adjusted accordingly. :since:`Since 1.2.15`
   The element has two optional attributes ``thread_pool_min`` and
   ``thread_pool_max`` which allow setting lower and upper boundary for number
   of worker threads for given IOThread. While the former can be value of zero,
   the latter can't. :since:`Since 8.5.0`
   :since:`Since 9.4.0` an optional sub-element ``poll`` with can be used to
   override the hypervisor-default interval of polling for the iothread before
   it switches back to events. The optional attribute ``max`` sets the maximum
   time polling should be used in nanoseconds. Setting ``max`` to ``0`` disables
   polling. Attributes ``grow`` and ``shrink`` override (or disable when set to
   ``0`` the default steps for increasing/decreasing the polling interval if
   the set interval is deemed insufficient or extensive.
``defaultiothread``
   This element represents the default event loop within hypervisor, where I/O
   requests from devices not assigned to a specific IOThread are processed.
   The element then can have ``thread_pool_min`` and/or ``thread_pool_max``
   attributes, which control the lower and upper boundary for number of worker
   threads of the default event loop. Emulator might be multithreaded and spawn
   so called worker threads on demand. In general neither of these attributes
   should be set (leaving the emulator use its own default values), unless the
   emulator runs in a real time workload and thus can't afford unpredictability
   of time it takes to spawn new worker threads. :since:`Since 8.5.0`


CPU Tuning
----------

::

   <domain>
     ...
     <cputune>
       <vcpupin vcpu="0" cpuset="1-4,^2"/>
       <vcpupin vcpu="1" cpuset="0,1"/>
       <vcpupin vcpu="2" cpuset="2,3"/>
       <vcpupin vcpu="3" cpuset="0,4"/>
       <emulatorpin cpuset="1-3"/>
       <iothreadpin iothread="1" cpuset="5,6"/>
       <iothreadpin iothread="2" cpuset="7,8"/>
       <shares>2048</shares>
       <period>1000000</period>
       <quota>-1</quota>
       <global_period>1000000</global_period>
       <global_quota>-1</global_quota>
       <emulator_period>1000000</emulator_period>
       <emulator_quota>-1</emulator_quota>
       <iothread_period>1000000</iothread_period>
       <iothread_quota>-1</iothread_quota>
       <vcpusched vcpus='0-4,^3' scheduler='fifo' priority='1'/>
       <iothreadsched iothreads='2' scheduler='batch'/>
       <cachetune vcpus='0-3'>
         <cache id='0' level='3' type='both' size='3' unit='MiB'/>
         <cache id='1' level='3' type='both' size='3' unit='MiB'/>
         <monitor level='3' vcpus='1'/>
         <monitor level='3' vcpus='0-3'/>
       </cachetune>
       <cachetune vcpus='4-5'>
         <monitor level='3' vcpus='4'/>
         <monitor level='3' vcpus='5'/>
       </cachetune>
       <memorytune vcpus='0-3'>
         <node id='0' bandwidth='60'/>
       </memorytune>

     </cputune>
     ...
   </domain>

``cputune``
   The optional ``cputune`` element provides details regarding the CPU tunable
   parameters for the domain. Note: for the qemu driver, the optional
   ``vcpupin`` and ``emulatorpin`` pinning settings are honored after the
   emulator is launched and NUMA constraints considered. This means that it is
   expected that other physical CPUs of the host will be used during this time
   by the domain, which will be reflected by the output of ``virsh cpu-stats``.
   :since:`Since 0.9.0`
``vcpupin``
   The optional ``vcpupin`` element specifies which of host's physical CPUs the
   domain vCPU will be pinned to. If this is omitted, and attribute ``cpuset``
   of element ``vcpu`` is not specified, the vCPU is pinned to all the physical
   CPUs by default. It contains two required attributes, the attribute ``vcpu``
   specifies vCPU id, and the attribute ``cpuset`` is same as attribute
   ``cpuset`` of element ``vcpu``.
   :since:`QEMU driver support since 0.9.0, Xen driver support since 0.9.1`
``emulatorpin``
   The optional ``emulatorpin`` element specifies which of host physical CPUs
   the "emulator", a subset of a domain not including vCPU or iothreads will be
   pinned to. If this is omitted, and attribute ``cpuset`` of element ``vcpu``
   is not specified, "emulator" is pinned to all the physical CPUs by default.
   It contains one required attribute ``cpuset`` specifying which physical CPUs
   to pin to.
``iothreadpin``
   The optional ``iothreadpin`` element specifies which of host physical CPUs
   the IOThreads will be pinned to. If this is omitted and attribute ``cpuset``
   of element ``vcpu`` is not specified, the IOThreads are pinned to all the
   physical CPUs by default. There are two required attributes, the attribute
   ``iothread`` specifies the IOThread ID and the attribute ``cpuset``
   specifying which physical CPUs to pin to. See the `IOThreads Allocation`_
   section documenting valid values of ``iothread``. :since:`Since 1.2.9`
``shares``
   The optional ``shares`` element specifies the proportional weighted share for
   the domain. If this is omitted, it defaults to the OS provided defaults. NB,
   There is no unit for the value, it's a relative measure based on the setting
   of other VM, e.g. A VM configured with value 2048 will get twice as much CPU
   time as a VM configured with value 1024. The value should be in range
   [2, 262144] using cgroups v1, [1, 10000] using cgroups v2. :since:`Since 0.9.0`
``period``
   The optional ``period`` element specifies the enforcement interval (unit:
   microseconds). Within ``period``, each vCPU of the domain will not be allowed
   to consume more than ``quota`` worth of runtime. The value should be in range
   [1000, 1000000]. A period with value 0 means no value. :since:`Only QEMU
   driver support since 0.9.4, LXC since 0.9.10`
``quota``
   The optional ``quota`` element specifies the maximum allowed bandwidth (unit:
   microseconds). A domain with ``quota`` as any negative value indicates that
   the domain has infinite bandwidth for vCPU threads, which means that it is
   not bandwidth controlled. The value should be in range [1000,
   17592186044415] or less than 0. A quota with value 0 means no value. You
   can use this feature to ensure that all vCPUs run at the same speed.
   :since:`Only QEMU driver support since 0.9.4, LXC since 0.9.10`
``global_period``
   The optional ``global_period`` element specifies the enforcement CFS

...

   element. The ``unit`` attribute behaves the same as for ``memory``.


Memory Backing
--------------

::

   <domain>
     ...
     <memoryBacking>
       <hugepages>
         <page size="1" unit="G" nodeset="0-3,5"/>
         <page size="2" unit="M" nodeset="4"/>
       </hugepages>
       <nosharepages/>
       <locked/>
       <source type="file|anonymous|memfd"/>
       <access mode="shared|private"/>
       <allocation mode="immediate|ondemand" threads='8'/>
       <discard/>
     </memoryBacking>
     ...
   </domain>

The optional ``memoryBacking`` element may contain several elements that
influence how virtual memory pages are backed by host pages.

``hugepages``
   This tells the hypervisor that the guest should have its memory allocated
   using hugepages instead of the normal native page size. :since:`Since 1.2.5`
   it's possible to set hugepages more specifically per numa node. The ``page``
   element is introduced. It has one compulsory attribute ``size`` which
   specifies which hugepages should be used (especially useful on systems
   supporting hugepages of different sizes). The default unit for the ``size``
   attribute is kilobytes (multiplier of 1024). If you want to use different
   unit, use optional ``unit`` attribute. For systems with NUMA, the optional
   ``nodeset`` attribute may come handy as it ties given guest's NUMA nodes to
   certain hugepage sizes. From the example snippet, one gigabyte hugepages are
   used for every NUMA node except node number four. For the correct syntax see
   `NUMA Node Tuning`_.
``nosharepages``
   Instructs hypervisor to disable shared pages (memory merge, KSM) for this
   domain. :since:`Since 1.0.6`
``locked``
   When set and supported by the hypervisor, memory pages belonging to the
   domain will be locked in host's memory and the host will not be allowed to
   swap them out, which might be required for some workloads such as real-time.
   For QEMU/KVM guests, the memory used by the QEMU process itself will be
   locked too: unlike guest memory, this is an amount libvirt has no way of
   figuring out in advance, so it has to remove the limit on locked memory
   altogether. Thus, enabling this option opens up to a potential security risk:
   the host will be unable to reclaim the locked memory back from the guest when
   it's running out of memory, which means a malicious guest allocating large
   amounts of locked memory could cause a denial-of-service attack on the host.
   Because of this, using this option is discouraged unless your workload
   demands it; even then, it's highly recommended to set a ``hard_limit`` (see
   `Memory Tuning`_) on memory allocation suitable for
   the specific environment at the same time to mitigate the risks described
   above. :since:`Since 1.0.6`
``source``
   Using the ``type`` attribute, it's possible to provide "file" to utilize file
   memorybacking or keep the default "anonymous". :since:`Since 4.10.0` , you
   may choose "memfd" backing. (QEMU/KVM only)
``access``
   Using the ``mode`` attribute, specify if the memory is to be "shared" or
   "private". This can be overridden per numa node by ``memAccess``.
``allocation``
   Using the optional ``mode`` attribute, specify when to allocate the memory by
   supplying either "immediate" or "ondemand". :since:`Since 8.2.0` it is
   possible to set the number of threads that hypervisor uses to allocate
   memory via ``threads`` attribute. To speed allocation process up, when
   pinning emulator thread it's recommended to include CPUs from desired NUMA
   nodes so that allocation threads can have their affinity set.
``discard``
   When set and supported by hypervisor the memory content is discarded just
   before guest shuts down (or when DIMM module is unplugged). Please note that
   this is just an optimization and is not guaranteed to work in all cases (e.g.
   when hypervisor crashes). :since:`Since 4.4.0` (QEMU/KVM only)


Memory Tuning
-------------

::

   <domain>
     ...
     <memtune>
       <hard_limit unit='G'>1</hard_limit>
       <soft_limit unit='M'>128</soft_limit>
       <swap_hard_limit unit='G'>2</swap_hard_limit>
       <min_guarantee unit='bytes'>67108864</min_guarantee>
     </memtune>
     ...
   </domain>

``memtune``
   The optional ``memtune`` element provides details regarding the memory
   tunable parameters for the domain. If this is omitted, it defaults to the OS
   provided defaults. For QEMU/KVM, the parameters are applied to the QEMU
   process as a whole. Thus, when counting them, one needs to add up guest RAM,
   guest video RAM, and some memory overhead of QEMU itself. The last piece is
   hard to determine so one needs guess and try. For each tunable, it is
   possible to designate which unit the number is in on input, using the same
   values as for ``<memory>``. For backwards compatibility, output is always in
   KiB. ``unit`` :since:`since 0.9.11` Possible values for all \*_limit
   parameters are in range from 0 to VIR_DOMAIN_MEMORY_PARAM_UNLIMITED.
``hard_limit``
   The optional ``hard_limit`` element is the maximum memory the guest can use.
   The units for this value are kibibytes (i.e. blocks of 1024 bytes). Users of
   QEMU and KVM are strongly advised not to set this limit as domain may get
   killed by the kernel if the guess is too low, and determining the memory
   needed for a process to run is an `undecidable
   problem <https://en.wikipedia.org/wiki/Undecidable_problem>`__; that said, if
   you already set ``locked`` in `Memory Backing`_
   because your workload demands it, you'll have to take into account the
   specifics of your deployment and figure out a value for ``hard_limit`` that
   is large enough to support the memory requirements of your guest, but small
   enough to protect your host against a malicious guest locking all memory.
``soft_limit``
   The optional ``soft_limit`` element is the memory limit to enforce during
   memory contention. The units for this value are kibibytes (i.e. blocks of
   1024 bytes)
``swap_hard_limit``
   The optional ``swap_hard_limit`` element is the maximum memory plus swap the
   guest can use. The units for this value are kibibytes (i.e. blocks of 1024
   bytes). This has to be more than hard_limit value provided
``min_guarantee``
   The optional ``min_guarantee`` element is the guaranteed minimum memory
   allocation for the guest. The units for this value are kibibytes (i.e. blocks
   of 1024 bytes). This element is only supported by VMware ESX and OpenVZ
   drivers.


NUMA Node Tuning
----------------

::

   <domain>
     ...
     <numatune>
       <memory mode="strict" nodeset="1-4,^3"/>
       <memnode cellid="0" mode="strict" nodeset="1"/>
       <memnode cellid="2" mode="preferred" nodeset="2"/>
     </numatune>
     ...
   </domain>

``numatune``
   The optional ``numatune`` element provides details of how to tune the
   performance of a NUMA host via controlling NUMA policy for domain process.
   NB, only supported by QEMU driver. :since:`Since 0.9.3`
``memory``
   The optional ``memory`` element specifies how to allocate memory for the
   domain process on a NUMA host. It contains several optional attributes.
   Attribute ``mode`` is either 'interleave', 'strict', 'preferred', or
   'restrictive', defaults to 'strict'. The value 'restrictive' specifies
   using system default policy and only cgroups is used to restrict the
```
