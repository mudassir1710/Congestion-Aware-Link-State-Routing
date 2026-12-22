"""Paired flow-level experiments. Use --plan to count runs without drawing traffic."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
from time import perf_counter
from uuid import uuid4

import matplotlib
import networkx as nx

from campaign_plan import IDS, counts, digest, plan
from hotspot_metrics import summarize_hotspot
from metrics import summarize
from routing import static_routes
from simulate import path_links, simulate
from topology import build_large_topology, build_topology
from traffic import generate_demands, generate_traffic_history

HERE = Path(__file__).resolve().parent
CLOCK_FIELDS = {"initial_routing_ms", "decision_time_ms", "mean_decision_ms",
                "total_routing_ms", "simulation_elapsed_ms"}


def make_workload(config, case):
    """Build one graph and traffic realization, before considering any method."""
    spec = config["topologies"][case["topology"]]
    if spec["kind"] == "generated":
        graph = build_large_topology(spec["routers"], case["topology_seed"])
    elif spec["kind"] == "bridge":
        graph = nx.Graph()
        graph.add_edge(0, 1, capacity=100, delay=2)
    else:
        graph = build_topology()

    # Two 60-90 Mbps flows always overload the single shared 100 Mbps link.
    rates = (60, 90) if spec["kind"] == "bridge" else (5, 20)
    base = generate_demands(graph, spec["flows"], *rates, seed=case["base_seed"])
    hotspot = None
    if case["surge"]:
        hot = config["hotspot"]
        hotspot = (hot["start"], hot["end"], hot["factor"], hot["affected"])
        if case["surge"] == "localized":
            # Fix the first N endpoints to 0/1/2/3 -> 9, retaining their seeded rates.
            for i in range(hot["affected"]):
                base[i] = (i, 9, base[i][2])
    routes = static_routes(graph, base)
    if case["surge"] == "localized":
        if not all((6, 9) in path_links(routes[i]) for i in range(hotspot[3])):
            raise ValueError("Localized surge must share initial link 6-9")
    traffic = generate_traffic_history(base, case["scale"], case["steps"],
                                       case["noise_seed"], case["noise"], hotspot)
    evidence = {"edges": list(graph.edges(data=True)), "initial_routes": list(routes.values()),
                "neighbors": [[u, list(graph[u])] for u in graph],
                "base_demands": base, "traffic": traffic,
                "affected_indices": list(range(hotspot[3])) if hotspot else []}
    # Exclude routing parameters and order seed from the realized workload hash.
    workload_id = digest({k: evidence[k] for k in ("edges", "neighbors", "traffic")})
    return graph, base, traffic, workload_id, evidence


def write_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def csv_row(writer, row):
    writer.writerow({k: "NA" if v is None else v for k, v in row.items()})


def run_family(config, cases, folder):
    """Stream unrounded step data. Join steps to summaries by run_id within a campaign."""
    folder.mkdir()
    check = hashlib.sha256()
    run_count = step_count = 0
    with (folder / "runs.csv").open("x", newline="", encoding="utf-8") as runs, \
            (folder / "steps.csv").open("x", newline="", encoding="utf-8") as steps, \
            (folder / "workloads.jsonl").open("x", encoding="utf-8") as workloads:
        for case in cases:
            graph, base, traffic, wid, evidence = make_workload(config, case)
            metadata = {k: v for k, v in case.items() if k != "settings"}
            metadata.update(mode=config["mode"], workload_id=wid, routers=len(graph),
                            links=graph.number_of_edges(), flows=len(base))
            workloads.write(json.dumps({**metadata, **evidence}, allow_nan=False) + "\n")
            offered = [sum(rate for _, _, rate in row) for row in traffic]
            for choice in case["settings"]:
                method = IDS[choice["method"]]
                started = perf_counter()
                history = simulate(graph, base, case["scale"], case["steps"], method,
                                   choice["alpha"], choice["h"], seed=case["noise_seed"],
                                   traffic_history=traffic, order_seed=case["order_seed"],
                                   update_interval=choice["update_interval"])
                elapsed = (perf_counter() - started) * 1000
                run_count += 1
                run_id = f"{case['experiment']}-{run_count:06d}"
                info = dict(metadata, **choice, run_id=run_id, method_name=method,
                            mechanisms="|".join(config["methods"][choice["method"]]["features"]) or "none",
                            mean_total_offered_mbps=sum(offered)/len(offered))
                stats = summarize(history)
                if case["surge"]:
                    hot = config["hotspot"]
                    options = {k: hot[k] for k in ("target_pct", "recovery_margin",
                                                  "target_window", "recovery_window")}
                    phases, _, events = summarize_hotspot([history], hot["start"], hot["end"],
                                                          **options)
                    for key in ("pre_delay_ms", "delay_during_hotspot_ms", "post_delay_ms",
                                "absolute_peak_ms", "during_congested_link_time_pct",
                                "during_overloaded_link_time_pct", "during_mean_excess_mbps"):
                        stats[key] = phases[key]
                    stats.update(events[0])
                row = dict(info, **stats, simulation_elapsed_ms=elapsed)
                if run_count == 1:
                    run_writer = csv.DictWriter(runs, fieldnames=list(row))
                    run_writer.writeheader()
                csv_row(run_writer, row)
                check.update(digest({k: v for k, v in row.items() if k not in CLOCK_FIELDS}).encode())
                for t, measured in enumerate(history):
                    sample = dict(run_id=run_id, workload_id=wid, step=t,
                                  total_offered_mbps=offered[t],
                                  decision_round=int(t in history.decision_times_ns), **measured)
                    if step_count == 0:
                        step_writer = csv.DictWriter(steps, fieldnames=list(sample))
                        step_writer.writeheader()
                    csv_row(step_writer, sample)
                    check.update(digest(sample).encode())
                    step_count += 1
    return {"runs": run_count, "steps": step_count, "algorithm_sha256": check.hexdigest()}


def execute(config, *, family=None, secondary=None, execute_formal=False):
    scenarios = plan(config, family, secondary)
    mode = config["mode"]
    if mode != "smoke" and not execute_formal:
        raise ValueError("Non-smoke campaigns require explicit --execute")
    label = "secondary" if secondary else ("grid" if mode == "tuning" else "primary")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root = Path(config["output"]).resolve() / f"{mode}_{label}_{stamp}_{uuid4().hex}"
    root.mkdir(parents=True, exist_ok=False)
    write_json(root / "config.json", config)
    manifest = {"campaign_id": root.name, "mode": mode, "family_filter": family,
                "comparison": label, "secondary_parameters": secondary,
                "planned_runs": counts(scenarios), "python": platform.python_version(),
                "networkx": nx.__version__, "matplotlib": matplotlib.__version__,
                "undefined": "NA", "clock_fields": sorted(CLOCK_FIELDS),
                "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in sorted(HERE.glob("*.py"))}}
    write_json(root / "plan.json", manifest)
    results = {}
    start = perf_counter()
    for key, n in manifest["planned_runs"].items():
        group = [item for item in scenarios if item["experiment"] == key]
        results[key] = run_family(config, group, root / key)
        if results[key]["runs"] != n or results[key]["steps"] != n * config["steps"]:
            raise RuntimeError(f"Incomplete output for {key}")
        print(f"{key} completed {n} runs", flush=True)
    manifest["completed"] = results
    manifest["family_execution_seconds"] = perf_counter() - start
    manifest["artifacts_sha256"] = {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()}
    # A missing final manifest identifies an interrupted run. Never reuse its folder.
    write_json(root / "manifest.json", manifest)
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--family", help="Optional experiment ID")
    parser.add_argument("--secondary", type=Path, help="Frozen JSON choices for C1 and C2")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", action="store_true", help="Validate and count only")
    action.add_argument("--execute", action="store_true", help="Explicitly execute a formal plan")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        choices = json.loads(args.secondary.read_text(encoding="utf-8")) if args.secondary else None
        if args.secondary and choices is None:
            raise ValueError("Empty secondary parameter selection")
        totals = counts(plan(config, args.family, choices))
        print(config["mode"], "planned runs", totals, "total", sum(totals.values()), flush=True)
        if not args.plan:
            root = execute(config, family=args.family, secondary=choices, execute_formal=args.execute)
            print("Saved", root)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
