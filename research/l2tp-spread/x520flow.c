// Copyright 2026 The osvbng Authors
// Licensed under the GNU Affero General Public License v3.0 or later.
// SPDX-License-Identifier: AGPL-3.0-or-later

/* x520flow <eal args> -- <offset> <n-extra-rules> <seconds> <sid:queue>...
 * Exact session id rules through the 82599's flow director, whose rte_flow
 * parser wants a raw mask testpmd does not build. Prints how each rule was
 * taken, how many extra rules fit, then a count a (kind, call, queue). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <rte_eal.h>
#include <rte_ethdev.h>
#include <rte_flow.h>
#include <rte_mbuf.h>
#include <rte_cycles.h>
#define NQ 8
static unsigned cnt[32][256][NQ], other[64][NQ];
static int rule (uint16_t port, int off, uint16_t sid, int q, struct rte_flow_error *e)
{
  uint8_t pat[2] = { sid >> 8, sid & 0xff }, ff[2] = { 0xff, 0xff };
  struct rte_flow_item_raw spec = { .offset = off, .length = 2, .pattern = pat };
  struct rte_flow_item_raw mask = { .relative = 1, .search = 1, .offset = -1, .limit = 0xffff, .length = 0xffff, .pattern = ff };
  struct rte_flow_item_udp us = { .hdr.dst_port = rte_cpu_to_be_16 (1701) }, um = { .hdr.dst_port = 0xffff };
  struct rte_flow_item_ipv4 is = { .hdr.dst_addr = rte_cpu_to_be_32 (0xc6336401) }, im = { .hdr.dst_addr = 0xffffffff };
  struct rte_flow_item items[] = { { .type = RTE_FLOW_ITEM_TYPE_ETH }, { .type = RTE_FLOW_ITEM_TYPE_IPV4, .spec = &is, .mask = &im },
    { .type = RTE_FLOW_ITEM_TYPE_UDP, .spec = &us, .mask = &um }, { .type = RTE_FLOW_ITEM_TYPE_RAW, .spec = &spec, .mask = &mask }, { .type = RTE_FLOW_ITEM_TYPE_END } };
  struct rte_flow_action_queue aq = { .index = q };
  struct rte_flow_action_mark am = { .id = 1 };
  struct rte_flow_action acts[] = { { .type = RTE_FLOW_ACTION_TYPE_QUEUE, .conf = &aq }, { .type = RTE_FLOW_ACTION_TYPE_MARK, .conf = &am }, { .type = RTE_FLOW_ACTION_TYPE_END } };
  struct rte_flow_attr attr = { .ingress = 1 };
  memset (e, 0, sizeof *e);
  return rte_flow_create (port, &attr, items, acts, e) ? 0 : -1;
}
int main (int argc, char **argv)
{
  int n = rte_eal_init (argc, argv);
  argc -= n; argv += n;
  int off = atoi (argv[1]), extra = atoi (argv[2]), secs = atoi (argv[3]);
  struct rte_mempool *mp = rte_pktmbuf_pool_create ("m", 65535, 256, 0, 2176, rte_socket_id ());
  struct rte_eth_conf c = { .rxmode.mq_mode = RTE_ETH_MQ_RX_RSS, .rx_adv_conf.rss_conf.rss_hf = RTE_ETH_RSS_IP | RTE_ETH_RSS_NONFRAG_IPV4_UDP | RTE_ETH_RSS_NONFRAG_IPV6_UDP };
  struct rte_eth_dev_info di; rte_eth_dev_info_get (0, &di); c.rx_adv_conf.rss_conf.rss_hf &= di.flow_type_rss_offloads;
  if (rte_eth_dev_configure (0, NQ, 1, &c)) return 1;
  for (int q = 0; q < NQ; q++) if (rte_eth_rx_queue_setup (0, q, 1024, 0, NULL, mp)) return 2;
  rte_eth_tx_queue_setup (0, 0, 512, 0, NULL);
  if (rte_eth_dev_start (0)) return 3;
  rte_eth_promiscuous_enable (0);
  struct rte_flow_error e;
  for (int i = 4; i < argc; i++)
    { unsigned sid, q; sscanf (argv[i], "%x:%u", &sid, &q);
      int rv = rule (0, off, sid, q, &e);
      printf ("rule offset %d sid %#x queue %u: %s %s\n", off, sid, q, rv ? "REFUSED" : "taken", rv && e.message ? e.message : ""); }
  uint64_t t0 = rte_rdtsc (); int took = 0;
  for (int i = 0; i < extra; i++, took++) if (rule (0, off, 0x9000 + i, i % NQ, &e)) { printf ("rule %d refused: %s\n", i, e.message ? e.message : ""); break; }
  if (extra) printf ("%d further rules taken, %.1f us each\n", took, (double) (rte_rdtsc () - t0) * 1e6 / rte_get_tsc_hz () / RTE_MAX (took, 1));
  printf ("READY\n"); fflush (stdout);
  uint64_t end = rte_rdtsc () + secs * rte_get_tsc_hz ();
  while (rte_rdtsc () < end)
    for (int q = 0; q < NQ; q++)
      { struct rte_mbuf *m[32]; int k = rte_eth_rx_burst (0, q, m, 32);
	for (int i = 0; i < k; i++)
	  { uint8_t *d = rte_pktmbuf_mtod (m[i], uint8_t *); int call = (int) m[i]->pkt_len - 200;
	    if (d[6] == 2 && d[7] == 0 && d[11] < 32 && call >= 0 && call < 256) cnt[d[11]][call][q]++;
	    else if (d[6] == 2 && d[7] == 0x5a && d[8] < 64) other[d[8]][q]++;
	    rte_pktmbuf_free (m[i]); } }
  for (int k = 0; k < 32; k++)
    { unsigned tot = 0, qs[NQ] = { 0 }; for (int i = 0; i < 256; i++) for (int q = 0; q < NQ; q++) tot += cnt[k][i][q], qs[q] += cnt[k][i][q];
      if (!tot) continue;
      printf ("kind %2d: %u frames, queues", k, tot); for (int q = 0; q < NQ; q++) printf (" %u", qs[q]);
      printf ("; calls 0-3 on"); for (int i = 0; i < 4; i++) for (int q = 0; q < NQ; q++) if (cnt[k][i][q]) printf (" %d", q); printf ("\n"); }
  for (int k = 0; k < 64; k++) { unsigned t = 0; for (int q = 0; q < NQ; q++) t += other[k][q]; if (!t) continue; printf ("other %02x:", k); for (int q = 0; q < NQ; q++) printf (" %u", other[k][q]); printf ("\n"); }
  rte_eth_dev_stop (0); rte_eth_dev_close (0); return 0;
}
