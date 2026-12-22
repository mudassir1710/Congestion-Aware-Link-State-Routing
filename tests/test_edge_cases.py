import unittest

import networkx as nx

from metrics import summarize
from routing import static_routes
from simulate import simulate
from traffic import generate_demands

METHODS = ("static", "naive", "smooth", "whatif")


class EdgeTests(unittest.TestCase):
    def setUp(self):
        self.g = nx.Graph()
        self.g.add_edge(0, 1, capacity=100, delay=2)
        self.g.add_node(2)

    def test_no_traffic(self):
        for method in METHODS:
            for demands, scale in (([], 1), ([(0, 1, 0)], 1), ([(0, 1, 50)], 0)):
                run = simulate(self.g, demands, scale, 3, method)
                for row in run:
                    self.assertIsNone(row["avg_delay_ms"])
                    for key in ("max_util", "congested_links", "overloaded_links",
                                "excess_load_mbps", "reachable_demand_mbps"):
                        self.assertEqual(row[key], 0)
                self.assertIsNone(summarize(run)["mean_delay_ms"])
                if not demands:
                    self.assertIsNone(summarize(run)["changes_per_flow_step"])

    def test_zero_step_in_replay_and_individual_zero_flow(self):
        d = [(0, 1, 50), (1, 0, 0)]
        run = simulate(self.g, d, 1, 2, traffic_history=[d, [(0, 1, 0), (1, 0, 0)]])
        self.assertEqual(run[0]["avg_delay_ms"], 4)
        self.assertIsNone(run[1]["avg_delay_ms"])
        self.assertEqual(summarize(run)["mean_delay_ms"], 4)
        self.assertEqual(summarize(run)["defined_delay_steps"], 1)

    def test_disconnected_and_unknown_routers(self):
        d = [(0, 1, 50), (0, 2, 140), (2, 1, 30)]
        self.assertEqual(static_routes(self.g, d), {0: [0, 1], 1: None, 2: None})
        for method in METHODS:
            for r in simulate(self.g, d, 1, 3, method):
                self.assertEqual(r["unreachable_flows"], 2)
                self.assertEqual(r["unreachable_demand_mbps"], 170)
                self.assertEqual(r["reachable_demand_mbps"], 50)
                self.assertEqual(r["avg_delay_ms"], 4)
                self.assertEqual(r["max_util"], .5)
                self.assertEqual(r["excess_load_mbps"], 0)
                self.assertEqual(r["route_changes"], 0)
            unreachable = simulate(self.g, d[1:], 1, 3, method)
            self.assertIsNone(summarize(unreachable)["mean_delay_ms"])
            self.assertEqual(summarize(unreachable)["mean_unreachable_demand_mbps"], 170)
            self.assertEqual(summarize(unreachable)["peak_util"], 0)
        with self.assertRaisesRegex(ValueError, "endpoint"):
            simulate(self.g, [(0, 9, 5)], 1)

    def test_empty_links_and_local_route(self):
        g = nx.empty_graph(1)
        run = simulate(g, [(0, 0, 2)], 1, 2, "whatif")
        self.assertEqual(run[0]["avg_delay_ms"], 0)  # valid zero-hop path
        self.assertIsNone(summarize(run)["peak_util"])
        self.assertIsNone(summarize(run)["congested_link_time_pct"])
        self.assertIsNone(summarize(run)["overloaded_link_time_pct"])
        self.assertEqual(run[0]["excess_load_mbps"], 0)
        g.add_node(1)
        for method in METHODS:
            run = simulate(g, [(0, 1, 5)], 1, 2, method)
            self.assertEqual(run[0]["unreachable_flows"], 1)
            self.assertIsNone(run[0]["avg_delay_ms"])

    def test_shared_bottleneck(self):
        for method in METHODS:
            run = simulate(self.g, [(0, 1, 80), (1, 0, 70)], 1, 5, method)
            self.assertEqual(summarize(run)["overloaded_link_time_pct"], 100)
            self.assertEqual(summarize(run)["mean_excess_load_mbps"], 50)
            self.assertEqual(summarize(run)["total_route_changes"], 0)

    def test_graph_and_demand_validation(self):
        for graph in (nx.MultiGraph(), nx.DiGraph(), nx.MultiDiGraph(), nx.Graph([(0, 0)]),
                      nx.Graph([(0, "x")])):
            with self.assertRaises(ValueError):
                simulate(graph, [], 1)
        for delay in (-1, None, float("inf"), float("nan")):
            self.g[0][1]["delay"] = delay
            with self.assertRaisesRegex(ValueError, "delay"):
                simulate(self.g, [(0, 1, 2)], 1)
        for count in (-1, 1.2, True):
            with self.assertRaises(ValueError):
                generate_demands(self.g, count)
        with self.assertRaises(ValueError):
            generate_demands(nx.empty_graph(1), 1)
