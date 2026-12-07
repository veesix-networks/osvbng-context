# pid_namespaces(7): the namespace init process

- Source: https://man7.org/linux/man-pages/man7/pid_namespaces.7.html
- Fetched: 2026-11-03
- [trimmed: everything but the section "The namespace init process", first two paragraphs]

The namespace init process
       The first process created in a new namespace (i.e., the process
       created using clone(2) with the CLONE_NEWPID flag, or the first
       child created by a process after a call to unshare(2) using the
       CLONE_NEWPID flag) has the PID 1, and is the "init" process for
       the namespace (see init(1)).  This process becomes the parent of
       any child processes that are orphaned because a process that
       resides in this PID namespace terminated (see below for further
       details).

       If the "init" process of a PID namespace terminates, the kernel
       terminates all of the processes in the namespace via a SIGKILL
       signal.  This behavior reflects the fact that the "init" process
       is essential for the correct operation of a PID namespace.  In
       this case, a subsequent fork(2) into this PID namespace fail with
       the error ENOMEM; it is not possible to create a new process in a
       PID namespace whose "init" process has terminated.  Such scenarios
       can occur when, for example, a process uses an open file
       descriptor for a /proc/pid/ns/pid file corresponding to a process
       that was in a namespace to setns(2) into that namespace after the
       "init" process has terminated.  Another possible scenario can
       occur after a call to unshare(2): if the first child subsequently
       created by a fork(2) terminates, then subsequent calls to fork(2)
