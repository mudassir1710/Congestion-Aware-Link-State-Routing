"""Cross-check the exported evidence without using the selector, analysis or plotting code."""
from argparse import ArgumentParser
from collections import defaultdict
from math import isclose, fsum, sqrt
from pathlib import Path

from PIL import Image
from research_data import records, require, read_json, sha, save_json


def equal(a,b):
    require(isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-10), f"{a} vs {b}")


def avg(values):
    xs = list(values)
    return fsum(xs)/len(xs)


def check_selection(root,selection):
    grouped = defaultdict(list)
    for r in records(root/"T01/runs.csv"):
        grouped[r["workload_id"]].append(r)
    ranked = {r["run_id"]:r for r in records(selection/"workload_ranks.csv")}
    scores = defaultdict(list)
    for rows in grouped.values():
        for row in rows:
            actual = ranked[row["run_id"]]
            objective = 0
            for k,w in zip(("congested_link_time_pct","overloaded_link_time_pct","mean_delay_ms",
                            "changes_per_flow_step"),(.30,.20,.30,.20)):
                other = [float(r[k]) for r in rows if r is not row]
                x = float(row[k])
                offset = sum(v<x for v in other)+.5*other.count(x)
                equal(offset+1,actual["rank_"+k])
                objective += w*offset/49
            equal(objective,actual["J"])
            scores[row["method"],float(row["alpha"]),float(row["h"])].append(objective)
    require(len(scores)==50 and all(len(x)==30 for x in scores.values()),"Grid size")
    aggregate = {k:avg(x) for k,x in scores.items()}
    for row in records(selection/"candidate_scores.csv"):
        equal(aggregate[row["method"],float(row["alpha"]),float(row["h"])],row["mean_J"])
    for method,chosen in read_json(selection/"selected.json").items():
        ranked = sorted((v,k) for k,v in aggregate.items() if k[0]==method)
        require(ranked[0][0]<ranked[1][0] and ranked[0][1][1:]==(chosen["alpha"],chosen["h"]),
                "Expected unique minimum in this formal dataset")
    return len(aggregate)


def check_charts(study):
    folder = study/"figures"
    index = read_json(folder/"index.json")
    require(sha(folder/"artists.csv")==index["artists_sha256"],"Artist file")
    sources = {}
    charts = set()
    for i,r in enumerate(records(folder/"artists.csv"),1):
        charts.add(r["figure"])
        name = r["source"]
        if name not in sources:
            base = study if name.startswith("selection/") else study/"statistics"
            sources[name] = list(records(base/name))
        equal(r["artist"],sources[name][int(r["line"])-2][r["field"]])
    require(i==index["points"] and len(charts)==15,"Chart count")
    names = charts|{"01_reference"}
    for ext in (".png",".pdf"):
        require({Path(f).stem for f in index["files"] if f.endswith(ext)}==names,"Formats")
    for file,h in index["files"].items():
        path = folder/file
        require(sha(path)==h,"Broken plot")
        if file.endswith(".png"):
            with Image.open(path) as img:
                require(min(img.info["dpi"])>299 and img.width>2400,"Publication resolution")
                img.verify()
        else:
            data = path.read_bytes()
            require(data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF"),"PDF incomplete")
    return i


def check_headline(root,stats,tuned):
    runs = {r["run_id"]:r for r in records(root/"E02/runs.csv")
            if float(r["scale"])==2 and float(r["noise"])==.30}
    samples = defaultdict(list)
    for row in records(root/"E02/steps.csv"):
        if row["run_id"] in runs:
            samples[row["run_id"]].append(row)
    observations = defaultdict(dict)
    attr = "mean_delay_ms congested_link_time_pct overloaded_link_time_pct mean_excess_load_mbps total_route_changes".split()
    for rid,r in runs.items():
        rows = samples[rid]
        require(len(rows)==100,"Step count")
        values = [avg(float(s["avg_delay_ms"]) for s in rows),
                  sum(int(s["congested_links"]) for s in rows)/int(r["links"]),
                  sum(int(s["overloaded_links"]) for s in rows)/int(r["links"]),
                  avg(float(s["excess_load_mbps"]) for s in rows),
                  sum(int(s["route_changes"]) for s in rows)]
        for k,v in zip(attr,values):
            equal(v,r[k])
        observations[r["method"]+("T" if tuned else "")][r["base_seed"]] = dict(zip(attr,values))
    for m,group in observations.items():
        require(len(group)==10,"Seed count")
        file = "E02T.csv" if tuned else "E02.csv"
        row, = [r for r in records(stats/file) if r["method"]==m and
                float(r["scale"])==2 and float(r["noise"])==.30]
        for k in attr:
            equal(row[k],avg(r[k] for r in group.values()))
    return observations


def check_intervals(stats,groups):
    count = 0
    for r in records(stats/"paired.csv"):
        k = r["metric"]
        if r["family"] not in ("E02","E02T") or k not in groups["A"]["101"]:
            continue
        if float(r["scale"])!=2 or float(r["noise"])!=.30:
            continue
        a,b = groups[r["baseline"]],groups[r["comparison"]]
        diffs = [a[i][k]-b[i][k] for i in a]
        mu = avg(diffs)
        margin = 2.262157*sqrt(fsum((x-mu)**2 for x in diffs)/90)
        equal(mu,r["mean"])
        equal(mu-margin,r["lower95"])
        equal(mu+margin,r["upper95"])
        base = avg(x[k] for x in a.values())
        if base:
            equal(100*mu/base,r["relative_pct"])
        else:
            require(r["relative_pct"]=="NA","Zero base")
        count += 1
    require(count==45,"Missing comparison")
    return count


def main():
    parser = ArgumentParser(description=__doc__)
    for arg in ("study","tuning","primary","secondary","output"):
        parser.add_argument(arg,type=Path)
    a = parser.parse_args()
    stats = a.study/"statistics"
    for file,digest in read_json(stats/"index.json")["files"].items():
        require(sha(stats/file)==digest,"Table checksum")
    groups = check_headline(a.primary,stats,False) | check_headline(a.secondary,stats,True)
    checks = dict(scores=check_selection(a.tuning,a.study/"selection"),
                  coordinates=check_charts(a.study),intervals=check_intervals(stats,groups),
                  headline_delay={m:avg(r["mean_delay_ms"] for r in rows.values())
                                  for m,rows in groups.items()})
    save_json(a.output,checks)
    print(checks)


if __name__=="__main__":
    main()
