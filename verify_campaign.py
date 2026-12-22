"""Audit formal outputs by replaying measured paths and independently counting events."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from itertools import islice
from math import isclose
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import simulate as sim
from campaign_plan import IDS, counts, digest, plan
from metrics import evaluate, summarize
from research_data import campaign, number, read_json, records, require, save_json, sha
from run_campaign import make_workload, CLOCK_FIELDS
import json


def same(value, expected, key):
    if expected is None:
        require(value == "NA", key)
    else:
        require(value != "NA" and isclose(number(value), expected, abs_tol=1e-10, rel_tol=1e-11),
                f"{key}: {value} != {expected}")


def window(values, limit, n):
    return next((i for i in range(len(values)-n+1)
                 if all(x <= limit for x in values[i:i+n])), None)


def check_surge(rows, record, hot):
    start, end = hot["start"], hot["end"]
    delay = [r["avg_delay_ms"] for r in rows]
    before = mean(delay[:start])
    during = rows[start:end]
    expected = dict(pre_delay_ms=before, delay_during_hotspot_ms=mean(delay[start:end]),
                    post_delay_ms=mean(delay[end:]), absolute_peak_ms=max(delay),
                    during_congested_link_time_pct=mean(r["congested_links_pct"] for r in during),
                    during_overloaded_link_time_pct=mean(r["overloaded_links_pct"] for r in during),
                    during_mean_excess_mbps=mean(r["excess_load_mbps"] for r in during),
                    reaction_steps=next((i-start for i in range(start+1, end+1)
                                         if rows[i]["route_changes"]), None),
                    target_steps=window([r["congested_links_pct"] for r in during],
                                        hot["target_pct"], hot["target_window"]),
                    recovery_steps=window(delay[end:], before*(1+hot["recovery_margin"]),
                                          hot["recovery_window"]))
    for key, value in expected.items():
        same(record[key], value, key)


def replay(graph, base, traffic, case, choice, record, samples, initial):
    paths = []
    def observe(g, d, routes, u, loads):
        require(d == traffic[len(paths)], "Actual demand mismatch")
        paths.append(list(routes.values()))
        return evaluate(g, d, routes, u, loads)

    with patch.object(sim, "evaluate", observe):
        hist = sim.simulate(graph, base, case["scale"], 100, IDS[choice["method"]],
                            choice["alpha"], choice["h"], seed=case["noise_seed"],
                            traffic_history=traffic, order_seed=case["order_seed"],
                            update_interval=choice["update_interval"])
    require(len(samples) == len(hist) == len(paths) == 100 and paths[0] == initial, "Bad initial state")
    distinct = [[] for _ in base]
    for t, (sample, step) in enumerate(zip(samples, hist)):
        require(sample["run_id"] == record["run_id"] and sample["workload_id"] == record["workload_id"]
                and int(sample["step"]) == t, "Broken step key")
        scheduled = choice["method"] != "A" and t < 99 and t % choice["update_interval"] == 0
        require(int(sample["decision_round"]) == scheduled == (t in hist.decision_times_ns),
                "Decision schedule")
        for key, value in step.items():
            same(sample[key], value, key)
        same(sample["total_offered_mbps"], sum(d[2] for d in traffic[t]), "Offered Mbps")
        changes = immediate = returns = missing = 0
        loads = defaultdict(float)
        for i, path in enumerate(paths[t]):
            if t and paths[t-1][i] != path:
                changes += 1
            if path is None:
                distinct[i].clear()
                missing += 1
                continue
            if t >= 2 and paths[t-1][i] is not None and paths[t-2][i] == path != paths[t-1][i]:
                immediate += 1
            seq = distinct[i]
            if not seq or seq[-1] != path:
                seq.append(path)
                returns += len(seq) >= 3 and seq[-3] == path
            for a, b in zip(path, path[1:]):
                loads[min(a,b), max(a,b)] += traffic[t][i][2]
        require((changes, immediate, returns, missing) ==
                (step["route_changes"], step["route_reversals"],
                 step["distinct_route_reversals"], step["unreachable_flows"]), "Path event mismatch")
        util = [loads[min(a,b),max(a,b)] / data["capacity"] for a,b,data in graph.edges(data=True)]
        for threshold, field in ((.8, "congested"), (1, "overloaded")):
            n = sum(u > threshold for u in util)
            require(n == step[field+"_links"], "Bad count")
            same(sample[field+"_links_pct"], 100*n/len(util), "Percentage")
        require(missing == 0 and step["avg_delay_ms"] is not None, "Unexpected disconnected workload")
        if case["experiment"] == "E09":
            require(min(util) > 1 and step["excess_load_mbps"] > 0 and changes == 0, "Bridge control")
    for key, value in summarize(hist).items():
        if key not in CLOCK_FIELDS:
            same(record[key], value, key)
    same(record["mean_total_offered_mbps"], mean(float(s["total_offered_mbps"]) for s in samples),
         "mean offered")
    for key in CLOCK_FIELDS - {"mean_decision_ms"}:
        require(number(record[key]) >= 0, "Negative clock")
    rounds = int(record["decision_rounds"])
    same(record["mean_decision_ms"], float(record["decision_time_ms"])/rounds if rounds else None,
         "mean decision time")
    same(record["total_routing_ms"], float(record["initial_routing_ms"])+float(record["decision_time_ms"]),
         "total clock")
    return hist


def verify(root, mode, label, selection=None):
    manifest = campaign(root, mode, label)
    require(manifest["secondary_parameters"] == selection, "Unexpected secondary choices")
    for name, value in manifest["source_sha256"].items():
        require(sha(name) == value, f"Changed source {name}")
    config = read_json(root / "config.json")
    scenarios = plan(config, secondary=selection)
    require(counts(scenarios) == manifest["planned_runs"], "Plan mismatch")
    workloads = defaultdict(set)
    report = {}
    for family, count in counts(scenarios).items():
        folder = root / family
        runs = records(folder / "runs.csv")
        steps = records(folder / "steps.csv")
        index = 0
        with (folder / "workloads.jsonl").open() as f:
            for case in (s for s in scenarios if s["experiment"] == family):
                saved = json.loads(next(f))
                g, base, traffic, wid, evidence = make_workload(config, case)
                require(wid == saved["workload_id"] and saved["workload_key"] == case["workload_key"]
                        and digest(evidence) == digest({k:saved[k] for k in evidence}), "Graph/traffic mismatch")
                workloads[family].add(wid)
                for choice in case["settings"]:
                    index += 1
                    record = next(runs)
                    require(record["run_id"] == f"{family}-{index:06d}", "Run order/identity")
                    expected = dict(case, **choice, mode=mode, workload_id=wid,
                                    method_name=IDS[choice["method"]], links=g.number_of_edges(),
                                    routers=len(g), flows=len(base))
                    del expected["settings"]
                    for k,v in expected.items():
                        require(record[k] == ("NA" if v is None else str(v)), "Metadata mismatch " + k)
                    require(record["mechanisms"] == ("|".join(sim.METHODS[record["method_name"]]) or "none"),
                            "Variant mismatch")
                    hist = replay(g, base, traffic, case, choice, record, list(islice(steps, 100)),
                                  saved["initial_routes"])
                    if family == "E07":
                        check_surge(hist, record, config["hotspot"])
            require(next(f, None) is None, "Extra workloads")
        require(index == count and next(runs,None) is None and next(steps,None) is None,
                "Extra/missing rows")
        require(manifest["completed"][family]["runs"] == count and
                manifest["completed"][family]["steps"] == 100*count, "Manifest count")
        report[family] = dict(runs=index, steps=index*100, workloads=len(workloads[family]))
        print(label, family, report[family], flush=True)
    return report, workloads


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("study", "tuning", "primary", "secondary", "output"):
        parser.add_argument(arg, type=Path)
    a = parser.parse_args()
    frozen = read_json(a.study/"selection/freeze.json")
    for k, v in read_json(a.study/"environment.json")["sha256"].items():
        require(sha(k) == v, f"Protocol input changed {k}")
    for name, key in [("selected.json","selected"),("workload_ranks.csv","ranks"),
                      ("candidate_scores.csv","scores")]:
        require(sha(a.study/"selection"/name) == frozen[key+"_sha256"], name)
    require(sha(a.tuning/"manifest.json") == frozen["manifest_sha256"], "Tuning manifest changed")
    require(sha("select_parameters.py") == frozen["selection_code_sha256"], "Selector changed")
    for root in (a.primary, a.secondary):
        started = datetime.strptime(root.name.split("_")[-2], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        require(started > datetime.fromisoformat(frozen["utc"]), "Missing prior freeze")
    choices = read_json(a.study/"selection/selected.json")
    t,tw = verify(a.tuning,"tuning","grid")
    p,pw = verify(a.primary,"evaluation","primary")
    s,sw = verify(a.secondary,"evaluation","secondary",choices)
    require(pw["E02"] == sw["E02"] and len(sw["E02"]) == 120, "Unpaired secondary")
    require(not tw["T01"].intersection(set.union(*pw.values())), "Tuning overlap")
    save_json(a.output, dict(tuning=t, primary=p, secondary=s, overlap=0, paired_secondary=120,
                             verified_utc=datetime.now(timezone.utc).isoformat()))
    print("All 3840 deterministic runs and 384000 measured steps verified; overlap 0.")


if __name__ == "__main__":
    main()
