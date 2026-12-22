import csv
from contextlib import chdir, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from campaign_plan import counts, digest, plan
from run_campaign import HERE, execute, make_workload


def config(mode="smoke"):
    return json.loads((HERE / f"configs/{mode}_config.json").read_text(encoding="utf-8"))


class CampaignTests(unittest.TestCase):
    def test_planned_workloads_are_disjoint(self):
        # This is metadata validation only. Never generate held-out traffic in tests.
        tuning = plan(config("tuning"))
        evaluation = plan(config("evaluation"))
        for field in ("workload_key", "base_seed", "noise_seed", "order_seed"):
            self.assertTrue({c[field] for c in tuning}.isdisjoint(c[field] for c in evaluation))
        self.assertEqual(sum(counts(tuning).values()), 1500)
        self.assertEqual(sum(counts(evaluation).values()), 2100)
        for c in tuning:
            choices = c["settings"]
            pairs = [{(p["alpha"], p["h"]) for p in choices if p["method"] == m}
                     for m in ("C1", "C2")]
            self.assertEqual(pairs[0], pairs[1])
            self.assertEqual(len(pairs[0]), 25)
        for mode in ("tuning", "evaluation"):
            with self.assertRaisesRegex(ValueError, "execute"):
                execute(config(mode))

    def test_secondary_is_paired_and_separate(self):
        choices = {k: {"alpha": .3, "h": .1} for k in ("C1", "C2")}
        primary = plan(config(), "E02")
        secondary = plan(config(), secondary=choices)
        self.assertEqual([c["workload_key"] for c in primary],
                         [c["workload_key"] for c in secondary])
        self.assertTrue(all([p["method"] for p in c["settings"]] == ["C1", "C2"]
                            for c in secondary))
        choices["C2"]["alpha"] = .42
        with self.assertRaises(ValueError):
            plan(config(), secondary=choices)

    def test_invalid_plans_fail_before_workload_generation(self):
        for path, bad in [(("mode",), "invalid"), (("output",), "results"),
                          (("steps",), 0), (("streams", 0, "base_seed"), 101),
                          (("hotspot", "end"), 50), (("methods", "W", "features"), []),
                          (("experiments", "E04", "alpha"), [0]),
                          (("experiments", "E05", "h"), [1]),
                          (("experiments", "E06", "update_interval"), [True]),
                          (("experiments", "E03", "methods"), ["bad"]),
                          (("experiments", "E03", "methods"), ["A", "B"]),
                          (("experiments", "E01", "noise"), [.3]),
                          (("experiments", "E09", "topology"), ["fixed10"]),
                          (("topologies", "ws20", "topology_seeds"), [3501])]:
            c = config()
            item = c
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = bad
            with self.subTest(path=path), self.assertRaises(ValueError):
                plan(c)

    def test_hotspot_and_topology_controls(self):
        c = config()
        random_case, localized = plan(c, "E07")
        self.assertEqual(random_case["surge"], "random")
        graph, base, traffic, wid, data = make_workload(c, localized)
        self.assertEqual([base[i][:2] for i in data["affected_indices"]],
                         [(0, 9), (1, 9), (2, 9)])
        for path in data["initial_routes"][:3]:
            self.assertEqual(path[-2:], [6, 9])
        changed = deepcopy(localized)
        changed["order_seed"] += 1
        self.assertEqual(make_workload(c, changed)[3], wid)
        self.assertNotEqual(make_workload(c, random_case)[3], wid)
        sizes = plan(c, "E08")
        self.assertEqual(len(sizes), 10)
        for n in (10, 20, 30):
            generated = [s for s in sizes if s["topology"] == f"ws{n}"]
            graphs = [make_workload(c, s)[4]["edges"] for s in generated]
            self.assertEqual(len({digest(edges) for edges in graphs}), 3)
            self.assertTrue(all(len(edges) == 2*n for edges in graphs))

    def test_exports_replay_and_collisions(self):
        c = config()
        temp = Path(tempfile.gettempdir()) / f"campaign-test-{uuid4().hex}"
        temp.mkdir()
        self.addCleanup(self.remove_test_files, temp)
        with chdir(temp), redirect_stdout(io.StringIO()):
            with patch("run_campaign.make_workload", wraps=make_workload) as built:
                first = execute(c, family="E03")
            self.assertEqual(built.call_count, 2)
            manifest = json.loads((first / "manifest.json").read_text())
            second = execute(c, family="E03")
            self.assertNotEqual(first, second)
            replay = json.loads((second / "manifest.json").read_text())
            self.assertEqual(manifest["completed"], replay["completed"])
            # Force an identical name and check exclusive campaign creation.
            with patch("run_campaign.uuid4") as uid, patch("run_campaign.datetime") as clock:
                uid.return_value.hex = first.name.split("_")[-1]
                clock.now.return_value.strftime.return_value = first.name.split("_")[-2]
                with self.assertRaises(FileExistsError):
                    execute(c, family="E03")
            self.assertEqual(json.loads((first / "manifest.json").read_text()), manifest)

        with (first / "E03/runs.csv").open() as f:
            runs = list(csv.DictReader(f))
        with (first / "E03/steps.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(runs), 18)
        self.assertEqual(len(rows), 216)
        self.assertEqual(len({r["workload_id"] for r in runs}), 2)
        required = set("""mean_delay_ms defined_delay_steps mean_max_util peak_util
            congested_link_time_pct overloaded_link_time_pct mean_excess_load_mbps
            total_route_changes changes_per_flow_step total_route_reversals
            total_distinct_route_reversals initial_routing_ms decision_rounds
            total_routing_ms mean_decision_ms mean_unreachable_demand_mbps
            topology_seed base_seed noise_seed order_seed links routers flows
            mean_total_offered_mbps workload_id method experiment""".split())
        self.assertTrue(required <= runs[0].keys())
        for r in runs:
            steps = [s for s in rows if s["run_id"] == r["run_id"]]
            self.assertEqual(len(steps), 12)
            self.assertTrue(all(s["workload_id"] == r["workload_id"] for s in steps))
            self.assertAlmostEqual(float(r["mean_delay_ms"]),
                                   sum(float(s["avg_delay_ms"]) for s in steps)/12)
            self.assertEqual(float(r["peak_util"]), max(float(s["max_util"]) for s in steps))
            self.assertEqual(int(r["total_route_changes"]), sum(int(s["route_changes"]) for s in steps))
            self.assertEqual(int(r["decision_rounds"]), sum(int(s["decision_round"]) for s in steps))

    @staticmethod
    def remove_test_files(temp):
        # Only the files created under this test's unique scratch directory.
        for path in sorted(temp.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if path.is_file():
                path.unlink()
            else:
                path.rmdir()
        temp.rmdir()
