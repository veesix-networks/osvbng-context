# keepalived VRRP and RFC 9568 Active Router election

Source: https://keepalived.readthedocs.io/en/latest/software_design.html
Source: https://github.com/acassen/keepalived/blob/master/doc/man/man5/keepalived.conf.5.in
Source: https://github.com/acassen/keepalived/blob/master/keepalived/vrrp/vrrp.c
Source: https://www.rfc-editor.org/rfc/rfc9568 (local copy: ../rfc/rfc9568.txt)
Fetched: 2026-12-06

Note: the keepalived user documentation (keepalived.readthedocs.io, including
"Software Design", "Terminology" and "Case Study: Failover using VRRP") has no
passage on split brain or on both nodes becoming MASTER when the link between
them fails. The only upstream text that names the condition is in
keepalived.conf(5) (vrrp_higher_prio_send_advert, "two simultaneous masters")
and a source comment in vrrp.c ("split brain situation"), both quoted below.
The mechanism itself is the RFC 9568 Backup state rule: a Backup that hears no
advertisement for Active_Down_Interval becomes Active, with no other check.
RFC 9568 obsoletes RFC 5798 and renames Master to Active; the election rules
are unchanged in substance.

## keepalived documentation, "Software Design", VRRP Stack

"VRRP specifies an election protocol that dynamically assigns responsibility
for a virtual router to one of the VRRP routers on a LAN. The VRRP router
controlling the IP address(es) associated with a virtual router is called the
Master, and forwards packets sent to these IP addresses. The election process
provides dynamic fail over in the forwarding responsibility should the Master
become unavailable. This allows any of the virtual router IP addresses on the
LAN to be used as the default first hop router by end-hosts. The advantage
gained from using VRRP is a higher availability default path without requiring
configuration of dynamic routing or router discovery protocols on every
end-host." [rfc2338]

## keepalived.conf(5)

### global_defs, vrrp_higher_prio_send_advert

```
# If we are master and receive a higher priority advert, send an advert
# (which will be lower priority than the other master), before we
# transition to backup. This means that if the other master has
# garp_lower_priority_repeat set, it will resend garp messages.
# This is to get around the problem of there having been two simultaneous
# masters, and the last GARP messages seen were from us.
vrrp_higher_prio_send_advert [<BOOL>]
```

### global_defs, vrrp_startup_delay

```
# On some systems when bond interfaces are created, they can start passing traffic
# and then have a several second gap when they stop passing traffic inbound. This
# can mean that if keepalived is started at boot time, i.e. at the same time as
# bond interfaces are being created, keepalived doesn't receive adverts and hence
# can become master despite an instance with higher priority sending adverts.
# This option specifies a delay in seconds before vrrp instances start up after
# keepalived starts. See also vrrp_delay_after_boot below.
vrrp_startup_delay 5.5
```

### VRRP synchronization group(s)

Important: for a SYNC group to run reliably, it is vital that all instances in
the group are MASTER or that they are all either BACKUP or FAULT. A situation
where some instances have higher priority on machine A and others have higher
priority on machine B will lead to constant re-elections. For this reason, when
instances are grouped, any track scripts/files configured against member VRRP
instances must have their tracking weights unset (i.e. equal to zero). Any
trackers with a non-zero priority will be ignored.

### VRRP instance(s), state

```
# Initial state, MASTER|BACKUP
# If the priority is 255, then the instance will transition immediately
# to MASTER if state MASTER is specified; otherwise the instance will
# wait between 3 and 4 advert intervals before it can transition,
# depending on the priority.
state MASTER
```

## keepalived source, keepalived/vrrp/vrrp.c (comment in the higher priority advert path)

```
/* If we are a member of a sync group, send GARP messages for any other member
 * of the group that has garp_lower_prio_rep set.
 * The reason for this is we must have been in some sort of split brain situation,
 * or this keepalived process was not scheduled to run for a while, and a lower
 * priority instance has become master, causing it to send adverts and GARP
 * messages. When we send this advert, all the sync group members on the lower
 * priority instance will transition to backup state, and we will not see
 * adverts from those members of the sync group. However, the other VRRP
 * instances need to refresh ARP caches. */
```

## RFC 9568, Virtual Router Redundancy Protocol (VRRP) Version 3

### 3. VRRP Overview

To minimize network traffic, only the Active Router for each Virtual Router
sends periodic VRRP Advertisement messages. A Backup Router will not attempt to
preempt the Active Router unless the Backup Router has a higher priority. This
eliminates service disruption unless a more preferred path becomes available.
It's also possible to administratively prohibit Active Router preemption
attempts. The only exception is that a VRRP Router will always become the
Active Router for any Virtual Router associated with address(es) it owns. If
the Active Router becomes unavailable, then the highest-priority Backup Router
will transition to the Active Router after a short delay, providing a
controlled transition of Virtual Router responsibility with minimal service
interruption.

The VRRP protocol design provides rapid transition from the Backup Router to
the Active Router to minimize service interruption and incorporates
optimizations that reduce protocol complexity while guaranteeing controlled
Active Router transition for typical operational scenarios. These
optimizations result in an election protocol with minimal runtime state
requirements, minimal active protocol states, and a single message type and
sender. The typical operational scenarios are defined to be two redundant
routers and/or distinct path preferences for each router. A side effect when
these assumptions are violated, i.e., more than two redundant paths with equal
preference, is that duplicate packets may be forwarded for a brief period
during Active Router election. However, the typical scenario assumptions are
likely to cover the vast majority of deployments, loss of the Active Router is
infrequent, and the expected duration for Active Router election convergence
is quite small (< 4 seconds when using the default Advertisement_Interval and
configurable to < 1/25 second). Thus, the VRRP optimizations represent
significant simplifications in the protocol design while incurring an
insignificant probability of brief network disruption.

### 6.1. Parameters per Virtual Router

```
Priority                    Priority value to be used by this VRRP
                            Router in Active Router election for this
                            Virtual Router.  The value of 255
                            (decimal) is reserved for the router that
                            owns the IPvX address associated with the
                            Virtual Router.  The value of 0 (zero) is
                            reserved for the Active Router to
                            indicate it is relinquishing
                            responsibility for the Virtual Router.
                            The range 1-254 (decimal) is available
                            for VRRP Routers backing up the Virtual
                            Router.  Higher values indicate higher
                            priorities.  The default value is 100
                            (decimal).

Advertisement_Interval      Time interval between VRRP Advertisements
                            (centiseconds) sent by this Virtual
                            Router.  Default is 100 centiseconds (1
                            second).

Skew_Time                   Time to skew Active_Down_Interval in
                            centiseconds.  Calculated as:

                                (((256 - Priority) *
                                Active_Adver_Interval) / 256)

Active_Down_Interval        Time interval for the Backup Router to
                            declare the Active Router down
                            (centiseconds).  Calculated as:

                                (3 * Active_Adver_Interval) +
                                Skew_Time

Preempt_Mode                Controls whether a (starting or
                            restarting) higher-priority Backup Router
                            preempts a lower-priority Active Router.
                            Values are True to allow preemption and
                            False to prohibit preemption.  Default is
                            True.
```

### 6.2. Timers

```
Active_Down_Timer        Timer that fires when a VRRP Advertisement
                         has not been received for
                         Active_Down_Interval (Backup Routers only).
```

### 6.4.2. Backup

The purpose of the {Backup} state is to monitor the availability and state of
the Active Router.

```
*  If the Active_Down_Timer fires, then:

   -  Send an ADVERTISEMENT

   -  If the protected IPvX address is an IPv4 address, then:

      o  For each IPv4 address associated with the Virtual Router,
         broadcast a gratuitous ARP message containing the Virtual
         Router MAC address and with the target link-layer address
         set to the Virtual Router MAC address.

   [IPv6 branch omitted]

   -  Set the Adver_Timer to Advertisement_Interval

   -  Transition to the {Active} state

*  endif // Active_Down_Timer fired

*  If an ADVERTISEMENT is received, then:

   -  If the Priority in the ADVERTISEMENT is 0, then:

      o  Set the Active_Down_Timer to Skew_Time

   -  else // priority non-zero

      o  If Preempt_Mode is False, or if the Priority in the
         ADVERTISEMENT is greater than or equal to the local
         Priority, then:

         +  Set the Active_Adver_Interval to the Max Advertise
            Interval contained in the ADVERTISEMENT

         +  Recompute the Skew_Time

         +  Recompute the Active_Down_Interval

         +  Set the Active_Down_Timer to Active_Down_Interval

      o  else // preempt was true and priority was less than the
         local priority

         +  Discard the ADVERTISEMENT

      o  endif // preempt test

   -  endif // was priority 0?

*  endif // was advertisement received?
```

### 6.4.3. Active

```
*  If an ADVERTISEMENT is received, then:

   -  If the Priority in the ADVERTISEMENT is 0, then:

      o  Send an ADVERTISEMENT

      o  Reset the Adver_Timer to Advertisement_Interval

   -  else // priority was non-zero

      o  If the Priority in the ADVERTISEMENT is greater than the
         local Priority or the Priority in the ADVERTISEMENT is equal
         to the local Priority and the primary IPvX address of the
         sender is greater than the local primary IPvX address (based
         on an unsigned integer comparison of the IPvX addresses in
         network byte order), then:

         +  Cancel Adver_Timer

         +  Set the Active_Adver_Interval to the Max Advertise
            Interval contained in the ADVERTISEMENT

         +  Recompute the Skew_Time

         +  Recompute the Active_Down_Interval

         +  Set the Active_Down_Timer to Active_Down_Interval

         +  Transition to the {Backup} state

      o  else // new Active Router logic

         +  Discard the ADVERTISEMENT

         +  Send an ADVERTISEMENT immediately to assert the {Active}
            state to the sending VRRP Router and to update any
            learning bridges with the correct Active VRRP Router
            path.

      o  endif // new Active Router detected

   -  endif // was priority zero?

*  endif // advert received
```
