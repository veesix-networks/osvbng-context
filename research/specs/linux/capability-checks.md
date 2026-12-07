# Linux: who may write a network namespace's sysctl, and who bypasses the memlock limit (source excerpts at v6.8)

- Source: https://github.com/torvalds/linux/blob/v6.8/net/sysctl_net.c, mm/mlock.c, drivers/vfio/vfio_iommu_type1.c, net/mpls/af_mpls.c
- Fetched: 2026-11-15
- Describes: Linux v6.8, the kernel the lab host and the hardware test hosts run
- Excerpts, each with its file and line. Read for vbng #404: a /proc/sys/net write is granted by CAP_NET_ADMIN over the user namespace that owns the network namespace (so the runtime's read-only /proc/sys is the only thing between the UP's NET_ADMIN and platform_labels), while mlock and vfio's pinning honour CAP_IPC_LOCK in the initial user namespace alone (so a user-namespaced pod loses it).

---

## net/sysctl_net.c lines 42-54

```c
static int net_ctl_permissions(struct ctl_table_header *head,
			       struct ctl_table *table)
{
	struct net *net = container_of(head->set, struct net, sysctls);

	/* Allow network administrator to have same access as root. */
	if (ns_capable_noaudit(net->user_ns, CAP_NET_ADMIN)) {
		int mode = (table->mode >> 6) & 7;
		return (mode << 6) | (mode << 3) | mode;
	}

	return table->mode;
}
```

## net/mpls/af_mpls.c lines 2644-2651 (the platform_labels entry, mode 0644, a per-namespace table)

```c
static const struct ctl_table mpls_table[] = {
	{
		.procname	= "platform_labels",
		.data		= NULL,
		.maxlen		= sizeof(int),
		.mode		= 0644,
		.proc_handler	= mpls_platform_labels,
	},
```

## mm/mlock.c lines 40-47 (can_do_mlock), 646 and 658 (do_mlock), 773-775 (mlockall)

```c
bool can_do_mlock(void)
{
	if (rlimit(RLIMIT_MEMLOCK) != 0)
		return true;
	if (capable(CAP_IPC_LOCK))
		return true;
	return false;
}
...
	locked += current->mm->locked_vm;
	if ((locked > lock_limit) && (!capable(CAP_IPC_LOCK))) {
...
	/* check against resource limits */
	if ((locked <= lock_limit) || capable(CAP_IPC_LOCK))
		error = apply_vma_lock_flags(start, len, flags);
...
	ret = -ENOMEM;
	if (!(flags & MCL_CURRENT) || (current->mm->total_vm <= lock_limit) ||
	    capable(CAP_IPC_LOCK))
		ret = apply_mlockall_flags(flags);
```

## drivers/vfio/vfio_iommu_type1.c lines 95, 1536, 1651

```c
	bool			lock_cap;	/* capable(CAP_IPC_LOCK) */
	lock_cap = capable(CAP_IPC_LOCK);
	dma->lock_cap = capable(CAP_IPC_LOCK);
```
