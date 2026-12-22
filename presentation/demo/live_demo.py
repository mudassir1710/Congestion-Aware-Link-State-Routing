"""Run a matched, held-out comparison. Keep all demonstration data outside the study."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from shutil import copyfile
from statistics import mean
import sys
from uuid import uuid4

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from campaign_plan import plan
from run_campaign import CLOCK_FIELDS, run_family

STUDY = ROOT / "results/corrected/phase5_20261221_225353_457"
METHODS = {"A": "Static", "B": "Naive", "C1": "Smoothed", "C2": "What-if"}
FIELDS = ["mean_delay_ms", "congested_link_time_pct", "overloaded_link_time_pct",
          "mean_excess_load_mbps", "total_route_changes"]


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def verify(folder, family):
    """Match all runs and steps to the original cell despite local run numbering."""
    index = json.loads((STUDY / "statistics/index.json").read_text())
    archive = STUDY.parent / index["primary"] / family
    saved = [r for r in rows(archive / "runs.csv") if family == "E09" or
             (float(r["scale"]) == 2 and float(r["noise"]) == .3)]
    actual = list(rows(folder / "runs.csv"))
    if len(actual) != 40 or len({r["workload_id"] for r in actual}) != 10:
        raise ValueError("Expected ten different paired workloads")
    key = {}
    for fresh, old in zip(actual, saved, strict=True):
        if {k: v for k, v in fresh.items() if k not in CLOCK_FIELDS | {"run_id"}} != {
                k: v for k, v in old.items() if k not in CLOCK_FIELDS | {"run_id"}}:
            raise ValueError(f"Run mismatch at {fresh['run_id']}")
        key[old["run_id"]] = fresh["run_id"]
    selected = (r for r in rows(archive / "steps.csv") if r["run_id"] in key)
    for live, old in zip(rows(folder / "steps.csv"), selected, strict=True):
        if live != dict(old, run_id=key[old["run_id"]]):
            raise ValueError(f"Step mismatch at {live['run_id']} / {live['step']}")
    return actual


def comparison(folder, runs, scenario):
    print("Method          Est.ms   Cong.%   Over.%   Excess Mbps   Changes")
    values = []
    with (folder / "summary.csv").open("x", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["method", "name", "seeds", *FIELDS])
        for code, label in METHODS.items():
            group = [r for r in runs if r["method"] == code]
            if {int(r["base_seed"]) for r in group} != set(range(101, 111)):
                raise ValueError("Incomplete seed group")
            vals = [mean(float(r[f]) for r in group) for f in FIELDS]
            writer.writerow([code, label, len(group), *vals])
            d, c, o, x, m = vals
            print(f"{code:3}{label:10}{d:9.2f}{c:9.2f}{o:9.2f}{x:14.2f}{m:10.1f}")
            values.append(vals)

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.7))
    fig.subplots_adjust(left=.15, right=.96, top=.72, bottom=.17, wspace=.2)
    fig.text(.04, .9, scenario, fontsize=20, weight="bold", color="#172f49")
    fig.text(.04, .82, "10 matched traffic seeds, 100 steps per run. Lower values are better.", fontsize=14)
    for i, ax in enumerate(axes):
        v = [r[2 if i else 0] for r in values]
        bars = ax.barh(range(4), v, height=.55,
                        color=["#485268", "#ce5419", "#275eb5", "#008473"])
        ax.set_yticks(range(4), [] if i else [f"{k}  {s}" for k, s in METHODS.items()])
        ax.tick_params(length=0, labelsize=13)
        ax.invert_yaxis()
        ax.set_xlim(0, max(v)*1.38)
        ax.set_xticks([])
        ax.spines[:].set_visible(False)
        ax.set_title("Overloaded link-time (%)" if i else "Estimated delay (ms)",
                     fontsize=15, loc="left", weight="bold")
        ax.bar_label(bars, fmt="%.2f", padding=6, fontsize=14)
    fig.text(.04, .055, "Simulation estimates. Overload counts link observations above 100% of capacity.", fontsize=13)
    fig.savefig(folder / "comparison.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=("E02", "E09"), default="E02")
    family = parser.parse_args().family
    cfg = json.loads((ROOT / "configs/evaluation_config.json").read_text())
    cases = plan(cfg, family)
    if family == "E02":
        cases = [c for c in cases if c["scale"] == 2 and c["noise"] == .3]
        scenario = "E02   10 routers, 15 links, 8 flows at 2x demand, +/-30% noise"
    else:
        scenario = "E09   2 routers, one 100 Mbps link, 2 flows at 1x, no noise"
    print(scenario)
    print("Base 101-110, noise 1101-1110, order 2101-2110. 100 steps each.", flush=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    parent = ROOT / "results/demo"
    parent.mkdir(parents=True, exist_ok=True)
    folder = parent / f"{family}_{stamp}_{uuid4().hex[:10]}"
    result = run_family(cfg, cases, folder)
    if (result["runs"], result["steps"]) != (40, 4000):
        raise ValueError("Incomplete run")
    runs = verify(folder, family)
    comparison(folder, runs, scenario)
    if family == "E02":
        copyfile(STUDY / "figures/essential/01_reference.png", folder / "topology.png")
        print("topology.png is the saved reference diagram.")
    else:
        print("No alternative path. Mean total offered: "
              f"{mean(float(r['mean_total_offered_mbps']) for r in runs):.2f} Mbps.")
    (folder / "verified.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("MATCH: 40 runs, 4000 steps vs saved study (local IDs remapped, timers excluded).")
    print("Fresh table and figure:")
    for name in ("summary.csv", "comparison.png"):
        print((folder / name).relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
