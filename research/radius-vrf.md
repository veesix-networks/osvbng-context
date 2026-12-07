# Research note: RADIUS sockets bound to a network instance (the CP's management VRF, v0 suite 29)

Written before implementation, per ADR 0024.

- Issue: vbng #374
- Phase 1 step or work package: work package 3 (AAA) of
  design/v0-parity-plan.md, the VRF binding of v0 suite 29, the last
  open M1 item of the package beside the HTTP provider; research/
  radius.md Decisions 6 deferred the leaf "when a bare-metal CP needs
  it" and this note examines the need against the deployment model
  (ADR 0003) instead of assuming it
- Feeds ADRs: none new. The decisions below are recorded in this
  note's Decisions section and in design/pppoe-and-radius.md; ADR
  0033 (the transport is ours) and ADR 0045 (the dynamic
  authorization server) are unchanged. A RADIUS path through a UP's
  network instance, if it is ever wanted, is its own ADR (Options,
  6)

## Question

A RADIUS server reachable only through a management VRF cannot be
reached by the osvbng CP. The provider opens one UDP socket per server
bound to the server's `source-address` alone (`internal/cp/aaa/
radius/transport.go` open) and reachability is the platform's: the
kernel routes the request by the default table, which in v0 suite 29's
shape holds no route to the server (FreeRADIUS on a dedicated link
enslaved to the VRF, its connected route in the VRF's table only). v0
bound the socket to the VRF device with SO_BINDTODEVICE inside its
dataplane namespace (pkg/netbind) and pinned the source address to the
VRF's; osvbng has no such path and no leaf to ask for one. The operator
who keeps AAA on a management VRF, which is every operator with a
hardened BNG, is blocked. This note settles what "bound to a network
instance" means for a CP that is a pod and for a CP on bare metal, the
leaf that expresses it, what the CP refuses by name, whether a UP ever
relays RADIUS, and the suite that proves it.

## Sources read

- Linux Documentation/networking/vrf.rst (specs/linux/vrf.md, at
  b1165777): The VRF Device (a VRF device with an associated route
  table, enslaved interfaces, L3 and above only, VRFs nest inside
  network namespaces), Setup 1 to 5 (the device with its table, the
  single l3mdev FIB rule at preference 1000 since v4.8, enslavement
  moves local and connected routes to the VRF's table and drops the
  other routes that depended on the device), Applications (a process
  works within a VRF by binding its socket to the VRF device with
  SO_BINDTODEVICE, or by IP_PKTINFO per send; the port bindings of
  unbound sockets are scoped to the default VRF; tcp_l3mdev_accept
  and udp_l3mdev_accept are off by default so a socket in a VRF is
  selected only for packets in that VRF), Using iproute2 (ip link add
  NAME type vrf table ID, ip link set DEV master NAME, ip -d link
  show type vrf printing the table, ip route show vrf NAME, ip route
  get vrf NAME ADDRESS printing the source the table picks).
- socket(7) (specs/linux/socket.7.md, at fb31ef16): SO_BINDTODEVICE
  (bind the socket to a device by interface name; a bound socket
  processes only packets received from that device; a variable-size
  null-terminated name of at most IFNAMSIZ; readable with getsockopt
  since Linux 3.8; AF_INET sockets, not packet sockets).
- Linux commit c427bfec18f2, "net: core: enable SO_BINDTODEVICE for
  non-root users", Linux 5.7 (specs/linux/so-bindtodevice-
  unprivileged.md): an unprivileged process may bind a socket to a
  device when the socket is not already bound; CAP_NET_RAW is needed
  only to change an existing binding; the stated use is an
  application binding itself to a VRF.
- The vrf CNI meta plugin (specs/kubernetes/cni-vrf-plugin.md): chained
  after an interface plugin it creates the named VRF device in the
  pod's namespace, or reuses it, and enslaves the previous plugin's
  interface; the table id is generated per VRF when not given.
- Pod Security Standards (specs/kubernetes/pod-security-standards.md,
  Restricted): adding capabilities beyond NET_BIND_SERVICE must be
  disallowed, `capabilities.add` restricted on every container kind;
  ADR 0050 point 10 puts the CP under Restricted and
  deploy/helm/osvbng-cp/templates/_helpers.tpl drops ALL.
- Multus (specs/kubernetes/multus-cni.md): a NetworkAttachmentDefinition
  carries a CNI configuration, a chained list included, and a pod
  annotation attaches it as a further interface at pod creation.
- openconfig-aaa-radius.yang (specs/openconfig): the server's
  `source-address` (126) is the only placement leaf; no network
  instance. openconfig-system.yang: the NTP server's `network-instance`
  of type oc-ni:network-instance-ref (859) is the corpus's one
  precedent of a management client placed by instance reference, on a
  model of an integrated router whose instances are its own.
- rfc2865 sec 2 and 3 (research/radius.md RAD-3): the server selects
  the secret by the request's source address; the source inside the
  VRF is therefore the client identity. TR-459 4.5.46 and R-95 to
  R-101 (research/radius.md): AAA and accounting are the CP's; no
  section gives the UP a RADIUS role.
- ADR 0003 (the CP in Kubernetes, separate from the UP, a WAN
  eventually between them), ADR 0031 point 10 (a UP has one store,
  UPs share nothing, Redis is CP-side), ADR 0045 point 2 (the DAS
  binds a listen-address the operator names, no wildcard; optional
  since ADR 0056, the unspecified address when unset), ADR 0050
  points 10 and 12 (Restricted profile; gNMI on loopback), osvbng-
  network-instances.yang (an instance name is "the VRF id the UPs
  number their own tables under"), internal/dataplane/vpp/circuits.go
  (the UP's VRF tables and their kernel mirror devices live in the
  UP's dataplane namespace, ADR 0038's kernel mirror).
- v0: pkg/netbind (netbind.go, control.go, netns.go, config.go at
  osvbng main), plugins/auth/radius/transport.go (newRadiusConn,
  ensureConn, resolveServerAddr), tests/29-radius-vrf (the robot
  suite, the topology, config/bng1/osvbng.yaml, the FreeRADIUS
  entrypoint and clients.conf). Provenance checked: every commit on
  those paths is Brandon's (`git log --format=%an`), with no external
  contribution; nothing is copied, the shape is rewritten.

## Requirement ledger

| Id | Requirement | Source | Status | Evidence |
| --- | --- | --- | --- | --- |
| RVRF-1 | An application that is to work within a VRF binds its socket to the VRF device with SO_BINDTODEVICE; packets through the socket then use the VRF's route table | vrf.rst, The VRF Device and Applications | done | `bind_linux.go` `bindToDevice` set before bind(2) in `transport.go` `open`; `TestSocketBindsToTheInterface`; tests/24-radius-vrf "DEV-1 Is Admitted Through The VRF", "The Server's Socket Is Bound To The VRF" |
| RVRF-2 | A socket bound to a device processes only packets received from that device: the reply must arrive through the VRF for the bound socket to see it | socket(7) SO_BINDTODEVICE | done | the bound socket's reads; tests/24-radius-vrf "DEV-1 Is Admitted Through The VRF" (the server reachable through the VRF alone, the Accept delivered to the bound socket) |
| RVRF-3 | The option is a null-terminated interface name of at most IFNAMSIZ octets (16), so the name is 1 to 15 characters | socket(7) SO_BINDTODEVICE | done | `device-name` typedef in osvbng-radius (length 1..15, no slash or whitespace); `TestBindInterfaceShapeIsVerified` |
| RVRF-4 | The port bindings of an unbound socket are scoped to the default VRF and udp_l3mdev_accept is off by default: a listener not bound to the VRF never receives a datagram that arrived in it | vrf.rst, Applications | done | `bind-interface` on `dynamic-authorization/config`, `das.go` `sync`; `TestDasBindsToTheInterface`; tests/24-radius-vrf "The Dynamic Authorization Listener Is Bound To The VRF", "A Disconnect Through The VRF Ends The Session" |
| RVRF-5 | Enslaving an interface moves its local and connected routes to the VRF's table; the default table then holds no route to a server reached only through the enslaved link | vrf.rst, Setup 4, iproute2 3 | done | the lab's setup enslaves the link; tests/24-radius-vrf "The Default Table Has No Route To The Server" |
| RVRF-6 | SO_BINDTODEVICE on a socket not already bound needs no capability from Linux 5.7; the CP binds under the Restricted profile with every capability dropped | commit c427bfec18f2; PSS Restricted; ADR 0050 point 10 | done | `bindToDevice` runs under the chart's Restricted securityContext, unchanged; `TestSocketBindsToTheInterface` binds to lo unprivileged |
| RVRF-7 | A Restricted pod may add no capability, so the CP never creates a VRF device: the device the CP binds is made by the platform before the CP binds (the vrf CNI plugin chained in a Multus attachment, or the host's iproute2 or FRR on bare metal) | PSS Restricted capabilities; cni vrf plugin; vrf.rst iproute2 1 and 3 | done | the CP makes no device (no netlink in the CP); the chart unchanged; tests/24-radius-vrf "The Management VRF Holds The Server's Link" (the setup as the platform) |
| RVRF-8 | The server selects the secret by the request's source address, so a request through the VRF carries the VRF's address as its source and as NAS-IP-Address when `source-address` names it; a `source-address` the VRF does not hold cannot bind | rfc2865 3 (RAD-3); vrf.rst Setup 4 (addresses move with the enslavement) | done | the control before bind(2); `TestSocketBindsToTheInterface` (the source bound inside the device); tests/24-radius-vrf "FreeRADIUS Saw The Request From The VRF's Address" (from 10.99.0.2, NAS-IP-Address 10.99.0.2) |
| RVRF-9 | A binding the CP cannot make (the device absent from its namespace) is refused by name per send, counted, the next server tried, never fatal and never silently unbound | rule 8a; research/radius.md "Server order, dead time, recovery" (a socket error is not a dead marking) | done | `transport.go` `open` and `exchange`; `TestBindInterfaceAbsentIsRefusedByName`; tests/24-radius-vrf "Without The Binding The Server Is Unreachable And The Admission Refused" |
| RVRF-10 | A change of the binding is hitless for sessions: the next send opens the new socket, in-flight requests finish on the old | ADR 0019 impact classes; research/radius.md (`classify` Hitless) | done | `provider.go` `current` resets the socket on a changed device, `das.go` `sync` rebinds; `TestBindInterfaceChangeIsANewSocket`; tests/24-radius-vrf "Without The Binding The Server Is Unreachable And The Admission Refused", "The Binding Restored Admits The Subscriber Again" |
| RVRF-11 | The CP reaches a server through its own host's network only; a UP never relays RADIUS and no leaf names a UP's network instance for a server (refused by the schema, recorded in the module) | TR-459 4.5.46, R-95 to R-101 (AAA is the CP's); ADR 0003; ADR 0031 point 10 | done | no network-instance leaf on a server or the listener; the module and leaf descriptions say why; `TestBindInterfaceShapeIsVerified` |

## Options the spec leaves open, and the choice

- **What "bound to a network instance" means for the osvbng CP.** v0 was
  one process beside its VPP with linux-cp mirroring every VPP table
  into a kernel VRF device in the dataplane namespace, so v0's `vrf:`
  named one thing that was both the forwarding VRF and the kernel
  device a socket could bind (netns.go: the socket opened inside the
  LCP namespace, bound to the VRF master, then the thread returned).
  osvbng splits that in two. The CP's network instances
  (osvbng-network-instances) are the UPs': each UP numbers its own VPP
  tables under the instance name and mirrors them into its own
  dataplane namespace (ADR 0038's kernel mirror, circuits.go); the CP
  process holds none of those devices, runs in another namespace, on
  another host once the CP is central, with a WAN between (ADR 0003).
  The only kernel the CP's socket can bind in is the CP's own: a
  pod's network namespace (eth0 from the primary CNI plus whatever
  Multus attached) or the bare-metal host's. So a server "bound to a
  network instance" means, for the CP, a socket bound to a VRF device
  in the CP's own namespace, which the platform made and named, and
  nothing of the UPs' instances. **Chosen:** the leaf names a device
  of the CP's host, not a network instance of the tree.
- **The leaf shape (Decisions, 1).** Three shapes were weighed. (a)
  `bind-interface`, a string naming a device in the CP's namespace, a
  VRF device being the documented use; the CP sets SO_BINDTODEVICE
  with it before bind (RVRF-1, RVRF-3). (b) A `network-instance`
  leafref into osvbng-network-instances, openconfig-system's NTP shape:
  rejected, because the referenced instance exists on the UPs and not
  where the socket is opened; the CP would have to invent a mapping
  from an instance name to a device of its own namespace, which is
  rule 8a's invented policy, and the one honest implementation of the
  leaf would be the relay of Options 6, which is not wanted. (c) Both
  leaves, mutually exclusive: rejected under rule 1 until a second
  mechanism exists. v0's EndpointBinding carried `source_interface`
  too, "not yet implemented"; ours does not (the source address is
  the identity the server keys on, RAD-3, and a name would make it
  implicit). The value is CP-host-local by nature, like
  `source-address` and the DAS `listen-address` already are: a second
  CP replica on another host must hold the same device name, a
  platform convention the leaf description states (rule 5 is about
  subscriber, circuit, port and session identity crossing the SCi or
  CPRi; nothing here crosses either). openconfig-aaa-radius has no
  such leaf (it models an integrated router), so the leaf is ours,
  named after the bind it performs.
- **Which devices (Decisions, 2).** SO_BINDTODEVICE accepts any
  device. The CP does not check the device's kind (it holds no
  netlink and should not: rule 1), so `bind-interface` may name a
  plain interface as well as a VRF device; the description names the
  VRF as the use and says what a plain device does (the socket's
  packets leave and arrive on that device, the route lookup is still
  the default table's unless the device is an l3mdev). Chosen: any
  device, no kind check.
- **Where the CP refuses, and by what name (Decisions, 3).** The
  verifier checks the shape at commit (RVRF-3: 1 to 15 characters,
  no slash, no whitespace; a YANG pattern on the leaf type, mirrored
  by the verifier's message for the gNMI error). It does not look the
  device up: a verifier reads the tree, never the host, and the tree
  is committed before the platform may have made the device (an init
  order), persisted and restored on a host whose devices differ (a
  replica), so a commit-time lookup would make the configuration
  depend on host state. The honest point is the open: setsockopt
  returns ENODEV for a device the namespace lacks, which is the
  existing socket-error path (RVRF-9): counted `socket-errors`,
  logged "radius socket for the server could not be opened" with the
  device named, the next server of the group tried, the group refused
  when every server fails (rule 8a). A binding is never dropped to
  reach the server unbound. Chosen: shape at commit, existence at
  open.
- **The source address inside the VRF (Decisions, 4).** Go's
  ListenConfig.Control runs between socket(2) and bind(2), so
  SO_BINDTODEVICE is set before the address bind; the kernel then
  checks the `source-address` against the VRF's table and refuses an
  address the VRF does not hold (RVRF-8), the same socket-error path.
  With `bind-interface` alone the kernel picks the source from the
  VRF table's route to the server (vrf.rst "ip route get vrf" shows
  the src it picks) and no NAS-IP-Address is sent, as today without a
  source address; with both, the request leaves from the named
  address and NAS-IP-Address carries it. v0 pinned both in suite 29
  (vrf plus source_ip); the port asserts the same pair.
- **The dynamic authorization listener (Decisions, 5).** RVRF-4 is the
  trap: the DAS listener binds `listen-address:port` unbound to any
  device, and a Disconnect-Request or CoA-Request from a server that
  reaches the CP only through the management VRF arrives in the VRF
  and is never delivered to the unbound socket (udp_l3mdev_accept
  defaults off). The server that authenticates through the VRF is the
  server that sends CoA, so the gap is opened by this feature's own
  deployment shape. Two options: the same `bind-interface` leaf on
  `dynamic-authorization/config`, the listener's ListenConfig setting
  the option before its bind, proven by a Disconnect through the VRF
  in the suite (radclient on the FreeRADIUS node); or its own issue.
  Recommended: in this PR, one leaf and one control function shared
  with the transport, a few lines and one lab case. v0's netbind had
  the ListenerBinding for this. Decided: in this PR (Decisions, 5).
- **Whether a UP ever relays RADIUS (Decisions, 6).** The question the
  issue asks. A server reachable only inside a UP's network instance
  (a wholesale customer's VRF holding its own RADIUS) would need the
  CP to source the request from a UP's VRF, which is a CPRi
  punt-and-inject path like the DHCP relay's (ADR 0039, the server
  CPRi with a network_instance CpFrame target) and a UP role TR-459
  does not give it (4.5.46 and R-95 to R-101 are the CP's; the UP
  reports counters). Nothing in v0 or the parity plan asks for it;
  the v0 case (suite 29) is a management VRF of the box itself,
  which in osvbng is the CP host's. Chosen: no relay, no
  `network-instance` leaf; the schema's absence is the refusal and
  the module description says why (RVRF-11). If a customer ever
  needs it, it is an ADR and a `network-instance` leaf mutually
  exclusive with `bind-interface`, not an extension of this one.
- **Where the decision is recorded (Decisions, 7).** The previous
  RADIUS decisions live in research/radius.md's Decisions section and
  ADR 0033; this feature changes no architecture (one leaf, one
  socket option, the UP untouched) and the statement "the CP's
  sockets bind in the CP's own namespace, never a UP's instance" is a
  consequence of ADR 0003 already written. Decided: this note's
  Decisions section and a design doc section, no new ADR.
- **IPv6 servers.** The bind is family-agnostic (SO_BINDTODEVICE is
  SOL_SOCKET); an IPv6 server address stays refused by RAD-71 until
  NAS-IPv6-Address lands, unchanged here.
- **Linux only.** SO_BINDTODEVICE is a Linux option. The CP ships as
  a Linux image; a build on another OS compiles the control function
  to a refusal by name ("bind-interface needs Linux") behind a build
  tag so `go test` keeps building on a laptop. Nothing else is
  conditional.

## v0 behavior and audited defects

v0 at osvbng main (Brandon's commits throughout):

- pkg/netbind: `Binding{VRF, SourceIP}`; `ListenUDP` and `DialUDP`
  open the socket with a ListenConfig or Dialer whose Control sets
  SO_BINDTODEVICE to the VRF name (control.go) and whose LocalAddr is
  the source IP, inside the LCP namespace when one is configured
  (netns.go withNetNS: LockOSThread, netns.Set, open, restore,
  unlock; a failed restore leaks the thread on purpose). `Validate`
  checked the VRF existed through a VRFLookup (validate.go) at config
  load. `EndpointBinding` merged field by field from a parent binding
  and carried a `source_interface` field that returned "not yet
  implemented".
- plugins/auth/radius/transport.go: one connected socket per server
  (DialUDP), opened at the first exchange so an unreachable server
  never blocked startup, re-dialed after any I/O error; hostnames
  resolved through a resolver bound the same way so DNS did not leak
  to the default table.
- tests/29-radius-vrf: FreeRADIUS on bng1:eth3 at 10.99.0.10/24, eth3
  declared with `vrf: MGMT-VRF` so vrfmgr made the VRF master in the
  dataplane namespace and enslaved the eth3 LCP shadow; the plugin
  configured with `vrf: MGMT-VRF`, `source_ip: 10.99.0.2`, `nas_ip:
  10.99.0.2`; the suite asserted the VRF master with its table, eth3
  enslaved, the 10.99.0.0/24 route in table 100 and absent from main,
  `ss -anup` printing `10.99.0.2%MGMT-VRF:` for the auth and acct
  sockets with the server's 1812 and 1813 as peers, one IPoE session
  dual stack, the API's server stats, FreeRADIUS's log showing the
  Access-Request from 10.99.0.2. The FreeRADIUS image has no iproute2,
  so the suite set its eth1 address from the host with nsenter.

Audited defects, with evidence; the port reproduces none:

1. The VRF existence check at config load (validate.go) made the
   configuration depend on the host's device order: a VRF declared in
   the same file was created by vrfmgr after the plugin validated, so
   the lookup had to be deferred and special-cased (config.go
   MergeWith, the plugin's late validation). Ours checks the name's
   shape at commit and the device at open (Options 3).
2. The connected socket (DialUDP) performed the route lookup at dial,
   so a server with no route at that instant failed the dial and
   every exchange until the next re-dial; the comment on
   newRadiusConn records the startup hang it caused before the dial
   was deferred. Ours stays unconnected (ListenUDP plus WriteToUDP,
   transport.go), a route failure is per send.
3. `source_interface` accepted and refused at runtime with "not yet
   implemented" (config.go Resolve): a leaf that existed to fail.
   Ours has no such leaf.
4. The netns dance (netns.go) existed because v0's VRF devices lived
   in the dataplane namespace of the same process; a thread left in
   the wrong namespace was leaked rather than unlocked. Ours opens in
   the CP's own namespace and switches none.
5. The suite tested the auth and acct sockets as two connected
   sockets with peers; osvbng has one socket per server for both ports
   (research/radius.md, the Identifier space per server), so the port
   asserts the local binding and the request's source at the server,
   not two peers.

## Oracles and real equipment

- FreeRADIUS 3.2.7 (the lab image): `client` keyed by the source
  address (rfc2865 3), `-X` printing every request with its source
  ("Received Access-Request ... from 10.99.0.2"); the image carries no
  iproute2, so the suite addresses its VRF-side interface from the
  host with nsenter, as v0 29 did; radclient is in the image
  (tests/18-radius-coa uses it as the DAC).
- iproute2 `ss -anup` prints the local address of a device-bound
  socket as `addr%device:port`; v0 29 asserted exactly that string
  for the VRF master, and the suite keeps the assertion as the
  user-space proof the option was set (the lab runs ss from the host
  inside the CP's namespace, the CP image being distroless).
- containerlab runs every linux node privileged (handoff gotchas), so
  the suite can make the VRF device inside the CP container's
  namespace from the host with nsenter and iproute2, the lab's
  stand-in for the vrf CNI plugin; the Helm chart changes nothing and
  stays Restricted (RVRF-6, RVRF-7).
- The kernel on the dev box and the hosted runners is 6.x, past 5.7
  (RVRF-6); the unit test binds to `lo` without a capability.
- bngblaster 0.9.30 as in tests/11: one IPoE subscriber, dual stack.

## No-lock-in and resilience answers

- A second access protocol (rule 9, question 1): the binding is a
  property of the server's socket, below every protocol arm; PPPoE
  and IPoE requests share the socket today and L2TP's will.
- A second transport (question 2): nothing of the access side is
  touched.
- A non-VPP UP (question 3): the UP is not involved; the CP's socket
  is the CP's.
- Hardcoded policy (question 4): whether to bind and to what are
  leaves (`bind-interface` per server, and on the DAS if Decisions 5
  says so); the CP invents no device name, no table and no mapping
  from an instance to a device (Options 2); the only constant is the
  socket option the kernel defines.
- Resilience (rule 10, question 5): nothing is projected to a UP; a
  switchover sends no RADIUS packet (research/radius.md); a CP
  failover to a replica on another host needs the device name present
  there, a platform convention stated on the leaf, the same as
  `source-address` already needs its address present. What survives
  CP failover: the leaf in the config tree, as every leaf does.

## Exit

Landed 2026-11-11 (vbng #376; design/pppoe-and-radius.md "Sockets
bound to a device" maps every row):

- Unit tests in internal/cp/aaa/radius: the socket bound to the named
  device and the request answered through it (`lo`), the device read
  back with getsockopt; an absent device refused by name with the
  counter and the next server tried; the binding change hitless (the
  next send on a new socket); the schema refusing a malformed name;
  the DAS listener bound the same way.
- tests/24-radius-vrf (v0 29 ported): the CP with a second link to
  FreeRADIUS, the VRF device `mgmt` (table 100) in the CP's namespace
  with the link enslaved and addressed 10.99.0.2/24, FreeRADIUS at
  10.99.0.10 accepting the 10.99.0.0/24 client only; the cases: the
  VRF exists with the link enslaved; the default table has no route
  to 10.99.0.0/24 and the VRF's table has it; the server's socket is
  bound (`10.99.0.2%mgmt` in ss); the IPoE subscriber is admitted
  dual stack and FreeRADIUS saw the Access-Request from 10.99.0.2
  with NAS-IP-Address 10.99.0.2; the server's counters and no
  dead-since; with the binding removed by a commit the server is dead
  and the admission refused by the group, with it restored the
  subscriber is admitted again (RVRF-10 and the negative control of
  RVRF-1); a Disconnect through the VRF ends the session (RVRF-4, if
  decided).
- Every suite green on the rebuilt images; design/pppoe-and-radius.md
  gains the section and the ledger mapping; v0-parity-plan.md's AAA
  rows move 29 to ported.

## Decisions (Brandon, 2026-11-11)

Put to Brandon with a recommendation through the question tool in
seven questions, every recommendation taken, and answered before the
implementation; each is recorded where the option is chosen.

1. The leaf: `bind-interface` per server, a device of the CP's own
   namespace; no `network-instance` reference.
2. Any device, no kind check; the VRF device is the documented use.
3. The shape verified at commit, the existence at open; ENODEV is the
   socket-error path, by name, never an unbound fallback.
4. `source-address` with `bind-interface` binds inside the VRF
   (SO_BINDTODEVICE before bind); alone, the VRF's route picks the
   source.
5. The dynamic authorization listener takes the same leaf in this PR,
   proven by a Disconnect through the VRF.
6. No RADIUS relay through a UP; a UP's network instance is never a
   server's placement; a future need is its own ADR.
7. No new ADR; this note's Decisions and the design doc record it.
8. The suite is tests/24-radius-vrf with the negative control (the
   binding removed, the server dead).
