import random
import unittest

import networkx as nx

import simulate as sim
from routing import compute_loads, static_routes
from topology import build_topology
from traffic import generate_demands


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.g = build_topology()
        self.d = generate_demands(self.g)

    def test_known_shortest_path(self):
        path = static_routes(self.g, [(0, 9, 5)])[0]
        self.assertEqual(path, [0, 1, 3, 6, 9])
        self.assertEqual(nx.path_weight(self.g, path, "delay"), 9)

    def test_static_never_changes(self):
        rows = sim.simulate(self.g, self.d, 3, 20, "static", noise=.4)
        self.assertEqual([row["route_changes"] for row in rows], [0] * 20)

    def test_naive_cost_and_snapshot(self):
        self.assertAlmostEqual(sim.link_cost(self.g, (0, 1), .75), 8)
        self.assertAlmostEqual(sim.link_cost(self.g, (0, 1), 1.4), 40)
        g = nx.Graph()
        g.add_edges_from([(0, 1), (0, 2), (1, 2)], delay=2, capacity=100)
        d = [(0, 1, 40)] * 2
        r = static_routes(g, d)
        new, changes = sim.naive_update(g, d, r, {(0, 1): .8, (0, 2): 0, (1, 2): 0})
        self.assertEqual(new, {0: [0, 2, 1], 1: [0, 2, 1]})
        self.assertEqual(changes, 2)

    def test_ema_initialization_and_update(self):
        self.assertEqual(sim.ema_value(None, .8, .25), .8)
        self.assertAlmostEqual(sim.ema_value(.8, .4, .25), .7)

    def test_strict_hysteresis_and_equal_cost(self):
        g = nx.Graph()
        g.add_edges_from([(0, 1), (1, 3), (0, 2), (2, 3)], delay=2, capacity=100)
        d = [(0, 3, 20)]
        for old_delay, h, expected in [(2, 0, 0), (2.5, .2, 0), (2.5, .19, 1)]:
            g[0][2]["delay"] = g[2][3]["delay"] = old_delay
            for method in ("smooth", "whatif"):
                r = {0: [0, 2, 3]}
                loads = compute_loads(g, d, r)
                if method == "smooth":
                    _, changes = sim.smooth_update(g, d, r, dict.fromkeys(loads, 0), h)
                else:
                    _, changes = sim.whatif_update(g, d, r, loads, None, .3, h, random.Random(1))
                self.assertEqual(changes, expected)
                self.assertEqual(r[0], [0, 1, 3] if expected else [0, 2, 3])

    def test_invalid_settings(self):
        for key, invalid in {
            "method": ["typo", None], "alpha": [0, -1, 1.1, float("nan")],
            "h": [-.1, 1, float("inf")], "noise": [-.1, 1.01, float("nan")],
            "steps": [0, -1, 2.5, True], "scale": [-1, float("inf")],
            "hotspot": [(2, 1, 2, 1), (0, 2, -2, 1), (1, 2, 3, 90), (1, 2)]
        }.items():
            for value in invalid:
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    sim.simulate(self.g, self.d, **{"scale": 1, key: value})

    def test_invalid_rates_and_capacities(self):
        for rate in (-1, float("inf"), float("nan")):
            with self.assertRaisesRegex(ValueError, "rate"):
                sim.simulate(self.g, [(0, 1, rate)], 1)
        for capacity in (0, -5, None, float("nan")):
            self.g[0][1]["capacity"] = capacity
            with self.assertRaisesRegex(ValueError, "capacity"):
                sim.simulate(self.g, self.d, 1)

    def test_malformed_or_incompatible_replay(self):
        d = [(0, 1, 5), (1, 2, 10)]
        for bad in ([], [d], [d, None], [d, d[::-1]], [d, d[:1]],
                    [d, [(0, 1), d[1]]], [d, [(0, 1, -1), d[1]]],
                    [d, [(0, 1, float("nan")), d[1]]]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "traffic_history"):
                sim.simulate(self.g, d, 1, 2, traffic_history=bad)
