import unittest
from unittest.mock import patch

import networkx as nx

from metrics import route_events, summarize
from simulate import simulate


class PerformanceTests(unittest.TestCase):
    def test_thresholds_and_network_excess(self):
        g = nx.Graph()
        g.add_edges_from([(0, 1), (1, 2), (2, 3), (3, 4)], capacity=100, delay=2)
        d = [(0, 1, 80), (1, 2, 100), (2, 4, 125)]
        run = simulate(g, d, 1, 2, traffic_history=[d, [(a, b, r/2) for a, b, r in d]])
        self.assertEqual(run[0]["congested_links"], 3)
        self.assertEqual(run[0]["overloaded_links"], 2)
        self.assertEqual(run[0]["congested_links_pct"], 75)
        self.assertEqual(run[0]["overloaded_links_pct"], 50)
        self.assertEqual(run[0]["excess_load_mbps"], 50)
        stats = summarize(run)
        self.assertEqual(stats["congested_link_time_pct"], 37.5)
        self.assertEqual(stats["overloaded_link_time_pct"], 25)
        self.assertEqual(stats["mean_excess_load_mbps"], 25)
        self.assertEqual(stats["mean_max_util"], .9375)
        self.assertEqual(stats["peak_util"], 1.25)

    def test_change_denominator_and_reversals(self):
        g = nx.Graph()
        g.add_edges_from([(0, 1), (0, 2), (2, 1)], capacity=100, delay=2)
        run = simulate(g, [(0, 1, 40)] * 2, 1, 3, "naive")
        self.assertEqual([r["route_changes"] for r in run], [0, 2, 2])
        self.assertEqual([r["route_reversals"] for r in run], [0, 0, 2])
        stats = summarize(run)
        self.assertEqual(stats["total_route_changes"], 4)
        self.assertEqual(stats["changes_per_step"], 4/3)
        self.assertEqual(stats["changes_per_flow_step"], 4/6)
        self.assertEqual(stats["total_route_reversals"], 2)

    def test_valid_and_invalid_reversals(self):
        a, b, absent = {0: [0, 1]}, {0: [0, 2, 1]}, {0: None}
        self.assertEqual(route_events(a, b, a), (1, 1))
        self.assertEqual(route_events(a, a, a), (0, 0))
        self.assertEqual(route_events(a, absent, a)[1], 0)
        self.assertEqual(route_events(absent, a, absent)[1], 0)

    def test_timing_accounting(self):
        g = nx.Graph()
        g.add_edge(0, 1, capacity=10, delay=1)
        with patch("simulate.perf_counter_ns", side_effect=[0, 1000000, 3, 2000003, 5, 4000005]):
            stats = summarize(simulate(g, [(0, 1, 2)], 1, 3, "whatif"))
        self.assertEqual(stats["initial_routing_ms"], 1)
        self.assertEqual(stats["decision_rounds"], 2)
        self.assertEqual(stats["mean_decision_ms"], 3)
        self.assertEqual(stats["decision_time_ms"], 6)
        self.assertEqual(stats["total_routing_ms"], 7)
        for method in ("static", "naive", "smooth", "whatif"):
            run = simulate(g, [(0, 1, 2)], 1, 4, method)
            stats = summarize(run)
            self.assertGreaterEqual(stats["initial_routing_ms"], 0)
            self.assertTrue(all(t >= 0 for t in run.decision_times_ns.values()))
            if method == "static":
                self.assertIsNone(stats["mean_decision_ms"])
                self.assertEqual(stats["initial_routing_ms"], stats["total_routing_ms"])
