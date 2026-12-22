import random
import unittest
from unittest.mock import patch

import simulate as sim
from topology import build_topology
from traffic import generate_demands, generate_traffic_history


class FairnessTests(unittest.TestCase):
    def setUp(self):
        self.graph = build_topology()
        self.base = generate_demands(self.graph, seed=4)

    def trace(self, method, seed, **options):
        # Capture what was actually measured, independent of history generation.
        with patch.object(sim, "evaluate", wraps=sim.evaluate) as measured:
            results = sim.simulate(self.graph, self.base, 2, 12, method,
                                   seed=seed, noise=.3, **options)
        vectors = tuple(call.args[1] for call in measured.call_args_list)
        initial = measured.call_args_list[0].args[2]
        return vectors, initial, results

    def test_actual_vectors_and_initial_routes(self):
        for seed in (1, 4, 19):
            for hotspot in (None, (3, 8, 3, 3)):
                with self.subTest(seed=seed, hotspot=hotspot):
                    ref, initial, _ = self.trace("static", seed, hotspot=hotspot)
                    self.assertEqual(len(ref), 12)
                    self.assertEqual(initial, sim.static_routes(self.graph, self.base))
                    for method in ("naive", "smooth", "whatif"):
                        vectors, routes, _ = self.trace(method, seed, hotspot=hotspot)
                        self.assertEqual(vectors, ref)
                        self.assertEqual(routes, initial)

    def test_independent_shuffle_seed(self):
        orders = []
        original = random.Random.shuffle

        def record(rng, indices):
            original(rng, indices)
            orders.append(tuple(indices))

        with patch.object(random.Random, "shuffle", record):
            first = self.trace("whatif", 7, order_seed=8)
            second = self.trace("whatif", 7, order_seed=11)
        self.assertEqual(first[0], second[0])
        self.assertEqual(len(orders), 22)
        self.assertNotEqual(orders[:11], orders[11:])

    def test_repeatable_history_and_replay(self):
        traffic = generate_traffic_history(self.base, 2, 12, 8, .3)
        self.assertEqual(traffic, generate_traffic_history(self.base, 2, 12, 8, .3))
        self.assertNotEqual(traffic, generate_traffic_history(self.base, 2, 12, 9, .3))
        for method in ("static", "naive", "smooth", "whatif"):
            expected = self.trace(method, 8, order_seed=42)
            self.assertEqual(expected, self.trace(method, 8, order_seed=42))
            replay = self.trace(method, 22, order_seed=42, traffic_history=traffic)
            self.assertEqual(expected, replay)

    def test_hotspot_window_and_noise(self):
        vectors, _, _ = self.trace("static", 3, hotspot=(3, 8, 3, 2))
        rng = random.Random(3)
        for t, row in enumerate(vectors):
            for i, (s, d, rate) in enumerate(self.base):
                factor = 3 if 3 <= t < 8 and i < 2 else 1
                expected = rate * 2 * factor * rng.uniform(.7, 1.3)
                self.assertEqual(row[i], (s, d, expected))
