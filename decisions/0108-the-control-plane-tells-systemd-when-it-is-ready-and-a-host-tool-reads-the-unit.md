# ADR 0108 - The control plane tells systemd when it is ready, and a host tool reads the unit

- Status: Accepted
- Date: 2026-12-13
- Deciders: Brandon

## Context

ADR 0098 point 6 has `osvbng update` judge the control plane from
outside: the unit active and the datastore answering converged over
gNMI on loopback, sixty seconds, then a rollback. That holds on one
box as the installer leaves it, which is all tests/56 runs.

It cannot hold on the compact pair (ADR 0090), found while building
ACC-13 of design/m2-acceptance.md (osvbng #644):

- A control plane that follows serves nothing but its vote and its
  metrics (ADR 0055 point 2). It has no gNMI to ask. An update
  restarts the box's control plane, and on a pair the restarted one
  follows, whichever led before.
- A box a management station reaches has its one gNMI listener on TLS
  with a credentials file (docs/manage/gnmi.md, ACC-10). A bare
  `osvbng show` from a host tool is refused there, and the tool has no
  credential and should not be given one.

So on a pair every apply waited its sixty seconds and rolled back,
and the rollback's own check failed the same way. ADR 0098 point 6
already said neither daemon gives a host tool a readiness answer of
its own yet.

## Decision

Brandon decided on 2026-12-13 (the question tool).

**The control plane tells the service manager when it is ready, by
sd_notify, and `osvbng update` and `osvbng install` judge the control
plane by its unit's state alone.** This amends ADR 0098 point 6 for
the control plane; the user plane's check is unchanged.

1. `osvbng-cp` sends `READY=1` with a status line to the socket in
   `NOTIFY_SOCKET` (internal/sdnotify, a datagram, no library):
   - a follower once it knows another replica holds the lease, its
     vote served and its shipping client running, status `following`.
     A candidate that has just started knows no holder and says
     nothing yet: it may be about to lead;
   - a leader once every component has applied the running
     configuration, the same `converged` the old check asked for,
     status `leading`;
   - a witness (`-lease-witness`) once its vote is served.
   Without `NOTIFY_SOCKET`, in a container or under Kubernetes, it
   sends nothing: readiness there stays the probes'.
2. `osvbng-cp.service` is `Type=notify` with `TimeoutStartSec=infinity`.
   The unit is activating until the control plane said it is ready and
   active from then. No start timeout: a leader replaying a large
   journal is not ready yet, and systemd must never kill a control
   plane for that.
3. The update stops the unit, starts it without waiting (`systemctl
   start --no-block`) and polls `systemctl is-active` for its sixty
   seconds. A release whose control plane exits at once, or leads and
   does not converge, leaves the unit activating and is rolled back as
   before. The installer's last step waits on the same state.
4. A control plane that follows is healthy for an update once it
   follows. Whether it would converge if it led is not asked: it does
   not reconcile until it leads.

## Consequences

- An update, a rollback and an install work the same on a box whose
  control plane follows and on one whose gNMI asks for a credential.
  The tool talks to dpkg and systemd only.
- `systemctl start osvbng-cp` by hand waits until the control plane is
  ready, and `systemctl status` says activating until then, with
  `following` or `leading` as its status line afterwards. A leader
  whose configuration never converges stays activating, and a start
  typed by hand waits until interrupted. The user plane's unit is not
  ordered after the control plane's, so its start is not held.
- On a pair an update of the box that leads gives the lead up at its
  graceful stop (ADR 0090 point 3) and, on the acceptance rig, had it
  back 6 ms after its start, before the other control plane's next
  attempt. So the box that led is judged as a leader, converged, and
  that is why a candidate with no holder known is not yet following:
  the first build said `following` at once and the update kept a
  release whose leader it had not waited for.
- A control plane that can neither find a leader nor become one, its
  peer and the witness both away, is never ready, and an update there
  rolls back.
- The check for a follower is weaker than a leader's: a release whose
  reconcilers fail on the running configuration is found only when
  that box leads. Updating a pair one box at a time, the second box's
  update makes the first lead and shows it.
- `osvbng update` has shipped in no release, so no installed tool
  holds the old check.

## Alternatives considered

- **A root-only unix socket the control plane always serves, with a
  readiness answer:** a listener and a protocol for one question
  systemd already carries. It is where the box's own CLI could go
  without a CA and a token (m2-acceptance.md, Found on the way), which
  no row asks for.
- **The tool reads the flags in `/etc/osvbng/cp.env`, scrapes the
  metrics listener for the role and asks gNMI of a leader only:** it
  parses another program's settings, depends on a listener an operator
  may turn off, and still cannot pass a TLS listener's credential.
- **A finite start timeout:** systemd would kill and restart a leader
  that was slow to converge, which ends its lease.
