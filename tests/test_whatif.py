import random
import unittest
from types import MappingProxyType
from unittest.mock import patch

import networkx as nx

import simulate as sim
from routing import compute_loads, static_routes
from topology import build_topology
from traffic import generate_demands


class WhatIfTests(unittest.TestCase):
    def setUp(self):
        # Both flows share 0-1. From 1 to 2, the detour is 1-3-2.
        self.g = nx.Graph()
        self.g.add_edges_from([(0, 1), (1, 2), (1, 3), (2, 3)], delay=2, capacity=100)
        self.d = [(0, 2, 40), (0, 2, 40)]
        self.r = static_routes(self.g, self.d)
        self.load = compute_loads(self.g, self.d, self.r)
        self.current = {(0, 1), (1, 2)}
        self.prior = {(0, 1): .2, (1, 2): .95, (1, 3): 0, (2, 3): 0}

    def update(self, prior=None, alpha=.3, h=0):
        return sim.whatif_update(self.g, self.d, self.r, self.load, prior,
                                 alpha, h, random.Random(0))

    def test_projected_ema_and_costs(self):
        self.g[1][3]["capacity"] = 50
        w = sim.projected_costs(self.g, self.load, self.current, 40, self.prior, .25)
        # Current edge still has 80 Mbps, detour edges receive 40 Mbps once.
        self.assertAlmostEqual(w[0, 1], 2 / (1 - .35))
        self.assertAlmostEqual(w[1, 2], 2 / (1 - .9125))
        self.assertAlmostEqual(w[1, 3], 2 / (1 - .20))
        self.assertAlmostEqual(w[2, 3], 2 / (1 - .10))

    def test_first_projection_and_alpha_one(self):
        first = sim.projected_costs(self.g, self.load, self.current, 40, None, .2)
        instant = sim.projected_costs(self.g, self.load, self.current, 40, self.prior, 1)
        self.assertEqual(first, instant)
        self.assertAlmostEqual(first[1, 2], 10)
        self.assertAlmostEqual(first[1, 3], 2 / .6)

    def test_path_scores_against_full_hypothetical_rerouting(self):
        # A third flow already uses the detour. Evaluate every simple path for flow 0.
        self.d.append((3, 2, 15))
        self.r[2] = [3, 2]
        working = compute_loads(self.g, self.d, self.r)
        weights = sim.projected_costs(self.g, working, self.current, 40, self.prior, .4)
        for path in nx.all_simple_paths(self.g, 0, 2):
            projected = compute_loads(self.g, self.d, {**self.r, 0: path})
            self.assertGreaterEqual(min(projected.values()), 0)
            expected = 0
            for edge in sim.path_links(path):
                u = projected[edge] / self.g.edges[edge]["capacity"]
                ema = .6 * self.prior[edge] + .4 * u
                expected += 2 / (1 - min(ema, .95))
            self.assertAlmostEqual(sum(weights[e] for e in sim.path_links(path)), expected)
        self.assertEqual(working, compute_loads(self.g, self.d, self.r))

    def test_acceptance_preserves_shared_load_and_frozen_ema(self):
        # High historical utilization on the old branch makes the first move attractive.
        prior = MappingProxyType(self.prior)
        before = dict(prior)
        routes, changes = self.update(prior, alpha=.75)
        self.assertEqual(changes, 1)
        self.assertIn([0, 1, 3, 2], routes.values())
        self.assertEqual(self.load, {(0, 1): 80, (1, 2): 40, (1, 3): 40, (2, 3): 40})
        self.assertEqual(self.load, compute_loads(self.g, self.d, routes))
        self.assertEqual(prior, before)

    def test_rejection_preserves_all_state(self):
        original = (self.load.copy(), self.prior.copy(), {i: p[:] for i, p in self.r.items()})
        _, changes = self.update(self.prior, h=.99)
        self.assertEqual(changes, 0)
        self.assertEqual((self.load, self.prior, self.r), original)

    def test_second_flow_observes_first_move(self):
        seen = []
        original = sim.projected_costs

        def inspect(g, working, *args):
            seen.append(working.copy())
            return original(g, working, *args)

        with patch.object(sim, "projected_costs", inspect):
            _, changes = self.update()
        self.assertEqual(changes, 1)
        self.assertEqual([loads[1, 2] for loads in seen], [80, 40])
        self.assertEqual([loads[1, 3] for loads in seen], [0, 40])

    def test_incremental_loads_after_every_move(self):
        g = build_topology()
        original = sim.projected_costs
        moves = 0

        for seed in (1, 3, 6):
            d = [(s, t, 2.5 * r) for s, t, r in generate_demands(g, seed=seed)]
            routes = static_routes(g, d)
            working = compute_loads(g, d, routes)

            def check_loads(loads):
                for e, load in compute_loads(g, d, routes).items():
                    self.assertGreaterEqual(loads[e], 0)
                    self.assertAlmostEqual(loads[e], load, places=10)

            def before_flow(graph, loads, *args):
                check_loads(loads)
                return original(graph, loads, *args)

            with patch.object(sim, "projected_costs", before_flow):
                _, changes = sim.whatif_update(g, d, routes, working, None,
                                               .3, 0, random.Random(seed))
            check_loads(working)  # Includes the last flow in this round.
            moves += changes
        self.assertGreater(moves, 1)

    def test_negative_residual_is_not_hidden(self):
        self.assertEqual(sim.remove_flow(.3, .1 + .2), 0)
        with self.assertRaisesRegex(ValueError, "negative"):
            sim.remove_flow(10, 11)

    def test_only_one_route(self):
        g = nx.Graph()
        g.add_edge(0, 1, capacity=50, delay=2)
        rows = sim.simulate(g, [(0, 1, 70)], 1, 5, "whatif")
        for row in rows:
            self.assertEqual(row["route_changes"], 0)
            self.assertEqual(row["max_util"], 1.4)
