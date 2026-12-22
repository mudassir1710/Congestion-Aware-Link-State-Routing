import unittest
from unittest.mock import patch

import networkx as nx

import simulate as sim
from topology import build_topology
from traffic import generate_demands


class IntervalTests(unittest.TestCase):
    def test_phase2_reference(self):
        # Four-step traces from the verified Phase 2 snapshot, rounded to 10 places.
        first = (23.3887984504, .938253422, 1, 0)
        switch = (289.2184687295, 1.5058405111, 4, 6)
        reference = {
            "static": [first, (64.6614001021, .9908252877, 2, 0),
                       (12.0669742858, .7922912648, 0, 0), (11.2949910402, .7626457609, 0, 0)],
            "naive": [first, switch, (109.4211408193, 1.548028759, 2, 7),
                      (179.0104188084, 1.5705041241, 2, 5)],
            "smooth": [first, switch, (13.9963106733, .7740143795, 0, 5),
                       (30.5758556135, .9730420391, 1, 3)],
            "whatif": [first, (62.3221809175, .9908252877, 1, 1),
                       (14.6035582876, .7618655916, 0, 3), (13.1529861276, .700411048, 0, 0)]
        }
        g = build_topology()
        for method, expected in reference.items():
            args = (g, generate_demands(g), 2, 4, method)
            run = sim.simulate(*args, noise=.3, seed=2, update_interval=1)
            self.assertEqual(run, sim.simulate(*args, noise=.3, seed=2))
            self.assertEqual([(round(r["avg_delay_ms"], 10), round(r["max_util"], 10),
                               r["congested_links"], r["route_changes"]) for r in run], expected)

    def test_schedule_and_causal_application(self):
        g = build_topology()
        for k in (1, 2, 5, 10):
            for method, name in (("naive", "naive_update"), ("smooth", "smooth_update"),
                                 ("whatif", "whatif_update")):
                with patch.object(sim, name, wraps=getattr(sim, name)) as decision:
                    run = sim.simulate(g, generate_demands(g), 2, 21, method, update_interval=k)
                expected = list(range(0, 20, k))
                self.assertEqual(list(run.decision_times_ns), expected)
                self.assertEqual(decision.call_count, len(expected))
                self.assertEqual(len(run), 21)
                self.assertGreater(run[1]["route_changes"], 0)
                for t, row in enumerate(run):
                    if t - 1 not in expected:
                        self.assertEqual(row["route_changes"], 0)
            static = sim.simulate(g, generate_demands(g), 2, 21, update_interval=k)
            self.assertEqual(static.decision_times_ns, {})

    def test_ema_between_rounds(self):
        g = nx.Graph()
        g.add_edge(0, 1, capacity=100, delay=1)
        # alpha=.5, observed EMA sequence .2, .4, .6, .5, .3
        traffic = [[(0, 1, r)] for r in (20, 60, 80, 40, 10)]
        for method, name, index, expected in (("smooth", "smooth_update", 3, .5),
                                              ("whatif", "whatif_update", 4, .6)):
            with patch.object(sim, name, wraps=getattr(sim, name)) as decision:
                run = sim.simulate(g, traffic[0], 1, 5, method, .5, update_interval=3,
                                   traffic_history=traffic)
            self.assertEqual([r["max_util"] for r in run], [.2, .6, .8, .4, .1])
            self.assertAlmostEqual(decision.call_args_list[1].args[index][0, 1], expected)

    def test_invalid_intervals(self):
        for k in (True, 0, -1, 1.5, "2", None):
            with self.assertRaisesRegex(ValueError, "update_interval"):
                sim.simulate(build_topology(), [], 1, update_interval=k)
