# VPP: how the dpdk plugin asks a port for scattered receive, and what no-multi-seg changes (source excerpts at v26.06)

- Source: https://github.com/FDio/vpp/blob/v26.06/src/plugins/dpdk/device/common.c (dpdk_device_setup, lines 120 to 250) and device/init.c (the dpdk section's `no-multi-seg`, lines 1205 to 1216; dpdk_set_max_frame_size, lines 64 to 101)
- Fetched: 2026-12-16
- Describes: VPP v26.06, the pin osvbng-vpp builds

## device/common.c, dpdk_device_setup

```c
void
dpdk_device_setup (dpdk_device_t *xd)
{
  vlib_main_t *vm = vlib_get_main ();
  vnet_main_t *vnm = vnet_get_main ();
  vnet_sw_interface_t *sw = vnet_get_sw_interface (vnm, xd->sw_if_index);
  vnet_hw_interface_t *hi = vnet_get_hw_interface (vnm, xd->hw_if_index);
  u16 buf_sz = vlib_buffer_get_default_data_size (vm);
  vnet_hw_if_caps_change_t caps = {};
  struct rte_eth_dev_info dev_info;
  struct rte_eth_conf conf = {};
  u64 rxo, txo;
  u32 max_frame_size;
  int rv;
  int j;

  ASSERT (vlib_get_thread_index () == 0);

  clib_error_free (xd->errors);
  sw->flags &= ~VNET_SW_INTERFACE_FLAG_ERROR;

  if (xd->flags & DPDK_DEVICE_FLAG_ADMIN_UP)
    {
      vnet_hw_interface_set_flags (vnm, xd->hw_if_index, 0);
      dpdk_device_stop (xd);
    }

  rv = rte_eth_dev_info_get (xd->port_id, &dev_info);
  if (rv)
    dpdk_device_error (xd, "rte_eth_dev_info_get", rv);

  dpdk_log_debug ("[%u] configuring device %U", xd->port_id,
		  format_dpdk_rte_device, dev_info.device);

  /* create rx and tx offload wishlist */
  rxo = RTE_ETH_RX_OFFLOAD_IPV4_CKSUM;
  txo = 0;

  if (xd->conf.enable_tcp_udp_checksum)
    rxo |= RTE_ETH_RX_OFFLOAD_UDP_CKSUM | RTE_ETH_RX_OFFLOAD_TCP_CKSUM;

  if (xd->conf.disable_tx_checksum_offload == 0 &&
      xd->conf.enable_outer_checksum_offload)
    txo |=
      RTE_ETH_TX_OFFLOAD_OUTER_IPV4_CKSUM | RTE_ETH_TX_OFFLOAD_OUTER_UDP_CKSUM;

  if (xd->conf.disable_tx_checksum_offload == 0)
    txo |= RTE_ETH_TX_OFFLOAD_OUTER_IPV4_CKSUM |
	   RTE_ETH_TX_OFFLOAD_OUTER_UDP_CKSUM | RTE_ETH_TX_OFFLOAD_IPV4_CKSUM |
	   RTE_ETH_TX_OFFLOAD_TCP_CKSUM | RTE_ETH_TX_OFFLOAD_UDP_CKSUM;

  if (xd->conf.disable_multi_seg == 0)
    {
      txo |= RTE_ETH_TX_OFFLOAD_MULTI_SEGS;
      rxo |= RTE_ETH_RX_OFFLOAD_SCATTER;
    }

  if (xd->conf.enable_lro)
    rxo |= RTE_ETH_RX_OFFLOAD_TCP_LRO;

  /* per-device offload config */
  if (xd->conf.enable_tso)
    txo |= RTE_ETH_TX_OFFLOAD_TCP_CKSUM | RTE_ETH_TX_OFFLOAD_TCP_TSO |
	   RTE_ETH_TX_OFFLOAD_VXLAN_TNL_TSO | RTE_ETH_TX_OFFLOAD_IPIP_TNL_TSO;

  if (xd->conf.disable_rx_scatter)
    rxo &= ~RTE_ETH_RX_OFFLOAD_SCATTER;

  if (xd->conf.disable_multi_seg && xd->conf.enable_mbuf_fast_free)
    txo |= RTE_ETH_TX_OFFLOAD_MBUF_FAST_FREE;

  /* mask unsupported offloads */
  rxo &= dev_info.rx_offload_capa;
  txo &= dev_info.tx_offload_capa;

  dpdk_log_debug ("[%u] Supported RX offloads: %U", xd->port_id,
		  format_dpdk_rx_offload_caps, dev_info.rx_offload_capa);
  dpdk_log_debug ("[%u] Configured RX offloads: %U", xd->port_id,
		  format_dpdk_rx_offload_caps, rxo);
  dpdk_log_debug ("[%u] Supported TX offloads: %U", xd->port_id,
		  format_dpdk_tx_offload_caps, dev_info.tx_offload_capa);
  dpdk_log_debug ("[%u] Configured TX offloads: %U", xd->port_id,
		  format_dpdk_tx_offload_caps, txo);

  /* finalize configuration */
  conf.rxmode.offloads = rxo;
  conf.txmode.offloads = txo;
  if (rxo & RTE_ETH_RX_OFFLOAD_TCP_LRO)
    conf.rxmode.max_lro_pkt_size = xd->conf.max_lro_pkt_size;

  if (xd->conf.enable_lsc_int)
    conf.intr_conf.lsc = 1;
  if (xd->conf.enable_rxq_int)
    conf.intr_conf.rxq = 1;

  conf.rxmode.mq_mode = RTE_ETH_MQ_RX_NONE;
  if (xd->conf.n_rx_queues > 1)
    {
      if (xd->conf.disable_rss == 0)
	{
	  conf.rxmode.mq_mode = RTE_ETH_MQ_RX_RSS;
	  conf.rx_adv_conf.rss_conf.rss_hf = xd->conf.rss_hf;
	}
    }

  if (xd->conf.disable_multi_seg)
    xd->max_supported_frame_size = clib_min (dev_info.max_rx_pktlen, buf_sz);
  else
    xd->max_supported_frame_size = dev_info.max_rx_pktlen;

  max_frame_size = clib_min (xd->max_supported_frame_size,
			     ethernet_main.default_mtu + hi->frame_overhead);

  conf.rxmode.mtu = max_frame_size - xd->driver_frame_overhead;

retry:
  rv = rte_eth_dev_configure (xd->port_id, xd->conf.n_rx_queues,
			      xd->conf.n_tx_queues, &conf);
  if (rv < 0 && conf.intr_conf.rxq)
    {
      conf.intr_conf.rxq = 0;
      goto retry;
    }

  hi->max_frame_size = 0;
  vnet_hw_interface_set_max_frame_size (vnm, xd->hw_if_index, max_frame_size);
  dpdk_log_debug ("[%u] max_frame_size %u max max_frame_size %u "
		  "driver_frame_overhead %u",
		  xd->port_id, hi->max_frame_size,
		  xd->max_supported_frame_size, xd->driver_frame_overhead);

```

## device/init.c, the dpdk section's options

```c
	dm->default_port_conf.disable_tx_checksum_offload = 1;

      else if (unformat (input, "decimal-interface-names"))
	conf->interface_name_format_decimal = 1;

      else if (unformat (input, "no-multi-seg"))
	dm->default_port_conf.disable_multi_seg = 1;
      else if (unformat (input, "enable-mbuf-fast-free"))
	dm->default_port_conf.enable_mbuf_fast_free = 1;
      else if (unformat (input, "enable-lro"))
	dm->default_port_conf.enable_lro = 1;
      else if (unformat (input, "max-simd-bitwidth %U",
```

## device/init.c, dpdk_set_max_frame_size

```c
static clib_error_t *
dpdk_set_max_frame_size (vnet_main_t *vnm, vnet_hw_interface_t *hi,
			 u32 frame_size)
{
  dpdk_main_t *dm = &dpdk_main;
  dpdk_device_t *xd = vec_elt_at_index (dm->devices, hi->dev_instance);
  int rv;
  u32 mtu;

  mtu = frame_size - xd->driver_frame_overhead;

  rv = rte_eth_dev_set_mtu (xd->port_id, mtu);

  if (rv < 0)
    {
      dpdk_log_err ("[%u] rte_eth_dev_set_mtu failed (mtu %u, %U)", xd->port_id, mtu,
		    format_dpdk_rte_err, rv);
      switch (rv)
	{
	case -ENOTSUP:
	  return vnet_error (VNET_ERR_UNSUPPORTED,
			     "dpdk driver doesn't support MTU change");
	case -EBUSY:
	  return vnet_error (VNET_ERR_BUSY, "port is running");
	case -EINVAL:
	  return vnet_error (VNET_ERR_INVALID_VALUE, "invalid MTU");
	default:
	  return vnet_error (VNET_ERR_BUG,
			     "unexpected return value %d returned from "
			     "rte_eth_dev_set_mtu(...)",
			     rv);
	}
    }
  else
    dpdk_log_debug ("[%u] max_frame_size set to %u by setting MTU to %u",
		    xd->port_id, frame_size, mtu);

  return 0;
```
