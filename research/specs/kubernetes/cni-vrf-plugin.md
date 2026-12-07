# vrf plugin - the CNI meta plugin that creates a VRF in a pod's network namespace (cni.dev)

- Source: https://www.cni.dev/plugins/current/meta/vrf/ (the rendered plugins/meta/vrf/README.md of github.com/containernetworking/plugins)
- Fetched: 2026-11-11
- Describes: the current containernetworking plugins vrf meta plugin: chained after an interface plugin (macvlan, host-device, ...) it creates the named VRF device in the target namespace, or reuses it, and enslaves the interface the previous plugin made; the table id is optional and generated per VRF when absent. Read for vbng #374: how a CP pod under the Restricted profile gets a VRF device without CAP_NET_ADMIN (Multus attaches the chain at pod creation).
- Transcribed from the page's text; the navigation chrome is left out. The page is distributed under CC-BY-4.0 by The CNI Authors.

---

## Overview

This plugin creates a VRF in the network namespace and assigns it the
interface passed in the arguments. If the VRF is already present in
the namespace, it only adds the interface to it.

The table id is mandatory for VRF but optional in the CNI
configuration. If not specified, the plugin generates a new one for
each different VRF that is added to the namespace.

It does not create any network interfaces and therefore does not
bring connectivity by itself. It is only useful when used in addition
to other plugins.

## Operation

The following network configuration file

    {
        "cniVersion": "1.0.0",
        "name": "macvlan-vrf",
        "plugins": [
          {
            "type": "macvlan",
            "master": "eth0",
            "ipam": {
                "type": "dhcp"
            }
          },
          {
            "type": "vrf",
            "vrfname": "blue",
          }
        ]
    }

will create a VRF named blue inside the target namespace (if not
existing), and set it as master of the interface created by the
previous plugin.

## Configuration

The only configuration is the name of the VRF, as per the following
example:

    {
        "type": "vrf",
        "vrfname": "blue"
    }

## Supported arguments

The following args conventions are supported:

- vrfname (string): The name of the VRF to be created and to be set
  as master of the interface
- table (int, optional): The route table to be associated to the
  created VRF.
