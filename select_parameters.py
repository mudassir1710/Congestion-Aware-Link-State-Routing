"""Select on tuning observations only. Integer half-rank units avoid false score ties."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from statistics import mean

from campaign_plan import GRID, plan
from research_data import campaign, number, read_json, records, require, save_json, sha, table

WEIGHTS = {"congested_link_time_pct": 3, "overloaded_link_time_pct": 2,
           "mean_delay_ms": 3, "changes_per_flow_step": 2}
TIES = ["overloaded_link_time_pct", "mean_delay_ms", "changes_per_flow_step", "h", "alpha"]


def midranks(values):
    """Ascending 1-based average ranks, with exact equality for ties."""
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [None] * len(values)
    left = 0
    while left < len(values):
        right = left + 1
        while right < len(values) and values[order[right]] == values[order[left]]:
            right += 1
        for i in order[left:right]:
            ranks[i] = (left + 1 + right) / 2
        left = right
    return ranks


def rank_group(rows):
    candidates = set(product(("C1", "C2"), GRID["alpha"], GRID["h"]))
    keys = [(r["method"], float(r["alpha"]), float(r["h"])) for r in rows]
    require(len(rows) == 50 and set(keys) == candidates, "Missing or duplicate candidate")
    points = [0] * 50
    for metric, weight in WEIGHTS.items():
        values = [number(row.get(metric)) for row in rows]
        require(None not in values, f"Missing objective metric {metric}")
        for i, rank in enumerate(midranks(values)):
            rows[i]["rank_" + metric] = rank
            points[i] += int(2 * (rank - 1)) * weight
    for row, score in zip(rows, points):
        row["points"] = score
        row["J"] = score / 980  # 2 half-ranks x 10 weight units x 49
    require(sum(points) == 24500, "Midrank sum inconsistent")
    return keys


def select(folder, dest):
    manifest = campaign(folder, "tuning", "grid")
    scenarios = plan(read_json(folder / "config.json"))
    expected = {case["workload_key"]: case for case in scenarios}
    groups, pooled = defaultdict(list), defaultdict(list)
    for row in records(folder / "T01/runs.csv"):
        groups[row["workload_key"]].append(row)
    require(set(groups) == set(expected) and len(groups) == 30, "Incomplete tuning workloads")
    require(len({r["workload_id"] for rows in groups.values() for r in rows}) == 30,
            "Expected 30 distinct tuning traces")
    ranked = []
    for wk, rows in groups.items():
        require(len({r["workload_id"] for r in rows}) == 1, "Mismatched tuning traces")
        for r in rows:
            for k in ("base_seed", "noise_seed", "order_seed", "scale", "noise", "steps"):
                require(number(r[k]) == expected[wk][k], f"Incorrect {k}")
            require(r["defined_delay_steps"] == "100", "Incomplete delay observations")
        for key, row in zip(rank_group(rows), rows):
            pooled[key].append(row)
            ranked.append(row)
    scores = []
    for (method, a, h), rows in pooled.items():
        pts = sum(r["points"] for r in rows)
        scores.append(dict(method=method, alpha=a, h=h, workloads=len(rows), points=pts,
                           mean_J=pts/(980*len(rows)),
                           **{k: mean(number(r[k]) for r in rows) for k in WEIGHTS}))
    scores.sort(key=lambda r: (r["method"], r["points"], *(r[k] for k in TIES)))
    selected, detail = {}, {}
    for method in ("C1", "C2"):
        subset = [r for r in scores if r["method"] == method]
        for i, row in enumerate(subset, 1):
            row["position"] = i
        best = subset[0]
        selected[method] = {k: best[k] for k in ("alpha", "h")}
        tied = [r for r in subset if r["points"] == best["points"]]
        detail[method] = dict(tied_at_minimum=len(tied), candidates=tied)
    dest.mkdir(parents=True, exist_ok=False)
    table(dest / "workload_ranks.csv", ranked)
    table(dest / "candidate_scores.csv", scores)
    save_json(dest / "selected.json", selected)
    save_json(dest / "freeze.json", dict(utc=datetime.now(timezone.utc).isoformat(),
              tuning=manifest["campaign_id"], manifest_sha256=sha(folder/"manifest.json"),
              selected_sha256=sha(dest/"selected.json"), scores_sha256=sha(dest/"candidate_scores.csv"),
              ranks_sha256=sha(dest/"workload_ranks.csv"), selection_code_sha256=sha(__file__),
              formula="mean over 30 workloads of sum(weight * (joint midrank - 1) / 49)",
              weights={k: v/10 for k, v in WEIGHTS.items()}, tie_order=TIES, winners=detail))
    print(selected, sha(dest/"selected.json"))
    print(detail)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tuning", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    select(args.tuning, args.output)
