"""Descriptive run-level summaries for the frozen EE-353 design."""
import argparse
from collections import defaultdict
from itertools import combinations
from math import sqrt
from pathlib import Path
from statistics import mean, median, stdev

from research_data import campaign, number, read_json, records, require, save_json, sha, table

CONDITION = "family scale noise topology topology_seed surge setting".split()
SWEEP = {"E04": "alpha", "E05": "h", "E06": "update_interval"}
TIMES = ["reaction_steps", "target_steps", "recovery_steps"]
METRICS = """mean_delay_ms congested_link_time_pct overloaded_link_time_pct mean_max_util
peak_util mean_excess_load_mbps total_route_changes changes_per_step changes_per_flow_step
total_route_reversals total_distinct_route_reversals initial_routing_ms decision_time_ms
mean_decision_ms total_routing_ms simulation_elapsed_ms""".split()
CONTEXT = """routers links flows mean_total_offered_mbps decision_rounds defined_delay_steps
mean_unreachable_flows mean_unreachable_demand_mbps""".split()
HOT = """pre_delay_ms delay_during_hotspot_ms post_delay_ms absolute_peak_ms
during_congested_link_time_pct during_overloaded_link_time_pct during_mean_excess_mbps
surge_peak_congestion_pct surge_peak_util surge_peak_ms""".split()
MAIN = ["A","B","C1","C2"]
MATCHES = [("B","E"),("H","C1"),("B","H"),("E","C1"),("C1","S"),
           ("C1","P"),("S","C2"),("P","C2"),("W","C2")]


def describe(seq):
    values = list(seq)
    xs = [x for x in values if x is not None]
    return dict(total=len(values), n=len(xs), mean=mean(xs) if xs else None,
                sd=stdev(xs) if len(xs)>1 else None, median=median(xs) if xs else None,
                minimum=min(xs, default=None), maximum=max(xs, default=None))


def paired(left, right):
    """Inputs keyed by realized workload (or graph seed for size summaries)."""
    require(left.keys() == right.keys() and left, "Unmatched workloads")
    pairs = [(x,right[k]) for k,x in left.items() if x is not None and right[k] is not None]
    stats = describe(None if x is None or right[k] is None else x-right[k] for k,x in left.items())
    base = mean(x for x,_ in pairs) if pairs else None
    other = mean(y for _,y in pairs) if pairs else None
    n, delta = stats["n"], stats["mean"]
    t = {10: 2.262157, 3: 4.302653}.get(n)
    half = t*stats["sd"]/sqrt(n) if t and n == len(left) else None
    return dict(**stats, baseline_mean=base, comparison_mean=other,
                relative_pct=100*delta/base if base else None,
                lower95=delta-half if half is not None else None,
                upper95=delta+half if half is not None else None)


def hotspots(folder, runs, cfg):
    lookup = {r["run_id"]: r for r in runs}
    curves, peaks = defaultdict(list), defaultdict(list)
    for s in records(folder/"steps.csv"):
        r = lookup[s["run_id"]]
        t = int(s["step"])
        curves[r["surge"],r["method"],t].append(s)
        if cfg["start"] <= t < cfg["end"]:
            peaks[s["run_id"]].append(s)
    for rid,r in lookup.items():
        for metric,key in zip(HOT[-3:], ("congested_links_pct","max_util","avg_delay_ms")):
            r[metric] = max(number(s[key]) for s in peaks[rid])
    timeline = []
    for (surge,method,t),rows in sorted(curves.items()):
        require(len(rows)==10, "Incomplete step across seeds")
        entry = dict(surge=surge,method=method,step=t)
        for k in ("avg_delay_ms","congested_links_pct","overloaded_links_pct","total_offered_mbps"):
            entry[k] = mean(number(s[k]) for s in rows)
        timeline.append(entry)
    return timeline


def summarize_groups(groups, timeline):
    summaries, comparisons, wide = [], [], defaultdict(list)
    graphs = defaultdict(lambda: defaultdict(dict))
    for condition, methods in list(groups.items()):
        family, _, _, topology, seed, _, _ = condition
        if family == "E08" and seed != "NA":
            key = (*condition[:4], "across", *condition[5:])
            for m,rows in methods.items():
                graphs[key][m][seed] = {k: describe(r[k] for r in rows.values())["mean"]
                                         for k in METRICS+CONTEXT}
    groups.update(graphs)
    for condition, methods in groups.items():
        context = dict(zip(CONDITION,condition))
        family = context["family"]
        expected = 3 if context["topology_seed"] == "across" else 10
        is_hot = family == "E07"
        metrics = METRICS + (HOT if is_hot else [])
        for m,rows in methods.items():
            require(len(rows)==expected, "Incomplete replicate set")
            info = dict(**context, method=m)
            row = dict(**info, total=len(rows))
            for k in metrics + CONTEXT + (TIMES if is_hot else []):
                stats = describe(r[k] for r in rows.values())
                summaries.append(dict(**info,metric=k,**stats))
                row[k] = stats["mean"]
                if k in TIMES:
                    row[k+"_success"] = stats["n"]
            if is_hot:
                curve = [r for r in timeline if r["surge"]==context["surge"] and r["method"]==m]
                row["peak_mean_curve_ms"] = max(r["avg_delay_ms"] for r in curve)
                row["worst_run_peak_ms"] = max(r["absolute_peak_ms"] for r in rows.values())
            wide[family].append(row)
        pairs = list(combinations([m for m in MAIN if m in methods],2))
        if family == "E03":
            pairs.extend(MATCHES)
        if family == "E02T":
            pairs = [("C1","C1T"),("C2","C2T"),("C1T","C2T")]
        for a,b in pairs:
            for metric in metrics:
                left,right = [{wid:r[metric] for wid,r in methods[m].items()} for m in (a,b)]
                comparisons.append(dict(**context,baseline=a,comparison=b,metric=metric,
                                        **paired(left,right)))
    return summaries, comparisons, wide


def analyze(study,tuning,primary,secondary,output):
    frozen = read_json(study/"selection/freeze.json")
    require(sha(tuning/"manifest.json")==frozen["manifest_sha256"] and
            sha(study/"selection/selected.json")==frozen["selected_sha256"], "Selection mismatch")
    campaign(tuning,"tuning","grid")
    config = read_json(primary/"config.json")
    groups = defaultdict(lambda: defaultdict(dict))
    for root,label in [(primary,"primary"),(secondary,"secondary")]:
        manifest = campaign(root,"evaluation",label)
        tuned = label=="secondary"
        if tuned:
            require(manifest["secondary_parameters"]==read_json(study/"selection/selected.json"),
                    "Wrong tuned parameters")
        for exp,count in manifest["planned_runs"].items():
            rows = list(records(root/exp/"runs.csv"))
            require(len(rows)==count, "Wrong run count")
            if exp=="E07":
                timeline = hotspots(root/exp,rows,config["hotspot"])
            for r in rows:
                setting = number(r[SWEEP[exp]]) if exp in SWEEP else None
                key = (exp,number(r["scale"]),number(r["noise"]),r["topology"],
                       r["topology_seed"],r["surge"],setting)
                method = r["method"]
                values = {k:number(r[k]) for k in METRICS+CONTEXT+(HOT+TIMES if exp=="E07" else [])}
                if tuned:
                    key = ("E02T",*key[1:])
                    method += "T"
                bucket = groups[key][method]
                require(r["workload_id"] not in bucket, "Duplicate workload within method")
                bucket[r["workload_id"]] = values
                if not tuned and exp=="E02" and method in ("C1","C2"):
                    groups[("E02T",*key[1:])][method] = bucket
    summaries, comparisons, wide = summarize_groups(groups,timeline)
    require(set(wide)==set(config["experiments"])|{"E02T"}, "Missing family")
    output.mkdir(parents=True,exist_ok=False)
    for name, rows in dict(summary=summaries,paired=comparisons,timeline=timeline,**wide).items():
        table(output/(name+".csv"),rows)
    save_json(output/"index.json",dict(primary=primary.name,secondary=secondary.name,tuning=tuning.name,
              files={p.name:sha(p) for p in sorted(output.glob("*.csv"))}))
    print(len(summaries),"statistics,",len(comparisons),"paired comparisons,",len(timeline),"curve points")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("study","tuning","primary","secondary","output"):
        parser.add_argument(name,type=Path)
    analyze(**vars(parser.parse_args()))
