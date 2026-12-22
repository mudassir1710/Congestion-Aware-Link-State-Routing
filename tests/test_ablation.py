import random
from types import MappingProxyType
import unittest
from unittest.mock import patch

import networkx as nx

from metrics import distinct_reversals, summarize
from routing import compute_loads, static_routes
import simulate as sim
from topology import build_topology
from traffic import generate_demands, generate_traffic_history


class VariantTests(unittest.TestCase):
    def setUp(self):
        self.g = nx.Graph()
        self.g.add_edges_from([(0, 1), (1, 2), (1, 3), (2, 3)], delay=2, capacity=100)
        self.d = [(0, 2, 40)] * 2
        self.base = static_routes(self.g, self.d)
        self.loads = compute_loads(self.g, self.d, self.base)

    def update(self, name, prior=None, alpha=.3, h=.1):
        routes = self.base.copy()
        loads = self.loads.copy()
        selected, changes = sim.whatif_update(
            self.g, self.d, routes, loads, prior, alpha, h, random.Random(42), method=name)
        if name == "parallel_projection":
            self.assertEqual(routes, self.base)
            self.assertEqual(loads, self.loads)
        else:
            self.assertEqual(loads, compute_loads(self.g, self.d, selected))
            self.assertEqual(loads[0, 1], 80)
        return selected, changes

    def test_ema_only_and_hysteresis_only_inputs(self):
        g = nx.Graph()
        g.add_edge(0, 1, delay=2, capacity=100)
        traffic = [[(0, 1, rate)] for rate in (20, 80, 30)]
        for name, fn, expected in (("ema_only", "naive_update", .35),
                                   ("hysteresis_only", "smooth_update", .8)):
            with patch.object(sim, fn, wraps=getattr(sim, fn)) as called:
                sim.simulate(g, traffic[0], 1, 3, name, .25, .7, traffic_history=traffic)
                args = called.call_args.args
                self.assertAlmostEqual(args[3][0, 1], expected)
                if name == "hysteresis_only":
                    self.assertEqual(args[4], .7)

    def test_sequential_smooth_uses_working_load_without_projection(self):
        prior = MappingProxyType(dict.fromkeys(self.loads, .4))
        with patch.object(sim, "projected_costs", side_effect=AssertionError), \
                patch.object(sim, "link_cost", wraps=sim.link_cost) as costs:
            self.update("sequential_smooth", prior, .75, 0)
        branch = [call.args[2] for call in costs.call_args_list if call.args[1] == (1, 3)]
        self.assertEqual(len(branch), 2)
        self.assertAlmostEqual(branch[0], .10)  # .25*.4 + .75*0
        self.assertAlmostEqual(branch[1], .40)  # .25*.4 + .75*.4

    def test_parallel_and_sequential_projection(self):
        original = sim.projected_costs
        for method, expected in (("parallel_projection", [0, 0]),
                                 ("sequential_projection", [0, 40]), ("whatif", [0, 40])):
            seen = []

            def capture(g, loads, *args):
                seen.append(loads[1, 3])
                return original(g, loads, *args)

            with patch.object(sim, "projected_costs", capture):
                routes, changes = self.update(method)
            self.assertEqual(seen, expected)
            self.assertEqual(changes, 2 if method == "parallel_projection" else 1)
            self.assertEqual(sum(3 in path for path in routes.values()), changes)

    def test_no_smoothing_or_margin_in_sequential_projection(self):
        prior = MappingProxyType({k: .99 if k == (1, 3) else 0 for k in self.loads})
        with patch.object(sim, "link_cost", wraps=sim.link_cost) as costs:
            routes, n = self.update("sequential_projection", prior, .01, .99)
        self.assertEqual(n, 1)
        self.assertEqual(costs.call_args_list[0].args[2], .8)
        self.assertEqual((routes, n), self.update("whatif", prior, 1, 0))

    def test_frozen_ema_and_rejection(self):
        prior = MappingProxyType({k: .5 for k in self.loads})
        for name in ("whatif", "parallel_projection", "sequential_smooth"):
            self.assertEqual(self.update(name, prior, .7, .99), (self.base, 0))
            self.assertGreater(self.update(name, prior, .9, 0)[1], 0)

    def test_equal_cost_policy(self):
        g = nx.Graph()
        g.add_edges_from([(0, 1), (1, 3), (0, 2), (2, 3)], delay=1, capacity=100)
        d = [(0, 3, 0)]
        first = static_routes(g, d)[0]
        incumbent = [0, 2 if first[1] == 1 else 1, 3]
        zeros = compute_loads(g, d, {0: incumbent})
        # E reuses B's selector. H and C1 use the same strict selector.
        self.assertEqual(sim.naive_update(g, d, {0: incumbent}, zeros)[0][0], first)
        self.assertEqual(sim.smooth_update(g, d, {0: incumbent}, zeros, 0)[0][0], incumbent)
        for name in ("sequential_smooth", "parallel_projection", "whatif", "sequential_projection"):
            routes, _ = sim.whatif_update(g, d, {0: incumbent}, zeros.copy(), None,
                                         .3, 0, random.Random(0), method=name)
            self.assertEqual(routes[0], first if name == "sequential_projection" else incumbent)

    def test_equivalent_settings(self):
        g = build_topology()
        d = generate_demands(g)
        def run(name, alpha, h):
            return sim.simulate(g, d, 2, 10, name, alpha, h, noise=.3)
        self.assertEqual(run("ema_only", 1, .8), run("naive", .3, .1))
        self.assertEqual(run("smooth", 1, .1), run("hysteresis_only", .2, .1))
        self.assertEqual(run("ema_only", .25, 0), run("ema_only", .25, .9))

    def test_all_methods_replay_identical_workloads_and_orders(self):
        traffic = generate_traffic_history(self.d, 1, 7, seed=12, noise=.3)
        original = random.Random.shuffle
        sequences = {}
        for method in sim.METHODS:
            for seed in (31, 37):
                orders = []

                def capture(rng, indices):
                    original(rng, indices)
                    orders.append(tuple(indices))

                with patch.object(sim, "evaluate", wraps=sim.evaluate) as observed, \
                        patch.object(random.Random, "shuffle", capture):
                    sim.simulate(self.g, self.d, 1, 7, method, order_seed=seed,
                                 traffic_history=traffic)
                self.assertEqual(tuple(c.args[1] for c in observed.call_args_list), traffic)
                self.assertEqual(observed.call_args_list[0].args[2], self.base)
                if "sequential" in sim.METHODS[method]:
                    self.assertEqual(len(orders), 6)
                    self.assertEqual(orders, sequences.setdefault(seed, orders))
                else:
                    self.assertFalse(orders)
        self.assertNotEqual(sequences[31], sequences[37])


class DistinctTests(unittest.TestCase):
    def test_repeats_and_gaps(self):
        a, b = [0, 1], [0, 2, 1]
        for paths, expected in (([a, a, b, b, a], 1), ([a, b, a, b], 2),
                                ([a, b, None, a], 0), ([a, None, a], 0), ([a]*5, 0)):
            memory = {}
            self.assertEqual(sum(distinct_reversals(memory, {0: p}) for p in paths), expected)

    def test_longer_update_interval(self):
        g = nx.Graph()
        g.add_edges_from([(0, 1), (0, 2), (2, 1)], delay=2, capacity=100)
        result = sim.simulate(g, [(0, 1, 80)], 1, 5, "naive", update_interval=2)
        self.assertEqual([x["distinct_route_reversals"] for x in result], [0, 0, 0, 1, 0])
        stats = summarize(result)
        self.assertEqual(stats["total_route_reversals"], 0)
        self.assertEqual(stats["total_distinct_route_reversals"], 1)
        self.assertEqual(stats["changes_per_flow_step"], .4)
