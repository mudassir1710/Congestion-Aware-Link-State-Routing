import unittest
from unittest.mock import patch

import simulate as sim
from metrics import evaluate
from routing import compute_loads, static_routes, utilization
from topology import build_topology
from traffic import generate_demands


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.g = build_topology()
        self.base = generate_demands(self.g)

    def test_one_step_has_no_decision(self):
        for method in ("static", "naive", "smooth", "whatif"):
            with patch.object(sim, "naive_update") as b, \
                    patch.object(sim, "smooth_update") as c1, \
                    patch.object(sim, "whatif_update") as c2:
                row, = sim.simulate(self.g, self.base, 2, 1, method)
                self.assertEqual(row["route_changes"], 0)
                for update in (b, c1, c2):
                    update.assert_not_called()

    def test_measured_routes_changes_and_performance(self):
        for method in ("static", "naive", "smooth", "whatif"):
            actual = []

            def capture(g, demands, routes, util, loads):
                actual.append((demands, {i: p[:] for i, p in routes.items()}))
                return evaluate(g, demands, routes, util, loads)

            with patch.object(sim, "evaluate", capture):
                rows = sim.simulate(self.g, self.base, 2, 15, method, noise=.3, seed=2)
            previous = static_routes(self.g, self.base)
            self.assertEqual(len(actual), 15)
            self.assertEqual(len(rows), 15)
            self.assertEqual(actual[0][1], previous)
            distinct = {i: [] for i in previous}
            for t, (row, (demands, routes)) in enumerate(zip(rows, actual)):
                util = utilization(self.g, compute_loads(self.g, demands, routes))
                expected = evaluate(self.g, demands, routes, util)
                expected["route_changes"] = sum(routes[i] != previous[i] for i in routes)
                expected["route_reversals"] = (0 if t < 2 else sum(
                    actual[t-2][1][i] == routes[i] != previous[i] for i in routes))
                expected["distinct_route_reversals"] = 0
                for i, path in routes.items():
                    sequence = distinct[i]
                    if not sequence or sequence[-1] != path:
                        sequence.append(path)
                        if len(sequence) >= 3 and sequence[-3] == path:
                            expected["distinct_route_reversals"] += 1
                self.assertEqual(row, expected)
                previous = routes
            if method != "static":
                self.assertGreater(sum(r["route_changes"] for r in rows), 0)

    def test_only_steps_with_a_successor_trigger_updates(self):
        for method, name in (("naive", "naive_update"), ("smooth", "smooth_update"),
                             ("whatif", "whatif_update")):
            with patch.object(sim, name, wraps=getattr(sim, name)) as update:
                sim.simulate(self.g, self.base, 2, 7, method)
                self.assertEqual(update.call_count, 6)

    def test_c2_receives_only_previous_observed_ema(self):
        alpha = .25
        with patch.object(sim, "evaluate", wraps=evaluate) as measured, \
                patch.object(sim, "whatif_update", wraps=sim.whatif_update) as update:
            rows = sim.simulate(self.g, self.base, 2, 8, "whatif", alpha, noise=.25)
        self.assertGreater(sum(r["route_changes"] for r in rows), 0)
        prior = None
        for t, call in enumerate(update.call_args_list):
            self.assertEqual(call.args[4], prior)
            util = measured.call_args_list[t].args[3]
            prior = util.copy() if prior is None else {
                k: .75 * prior[k] + .25 * util[k] for k in util}
