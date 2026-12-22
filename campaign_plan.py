"""Validate experiment declarations and expand them without drawing any workloads."""
from collections import Counter
from itertools import product
import hashlib
import json
from pathlib import Path

from simulate import METHODS
from traffic import finite_number

IDS = {"A": "static", "B": "naive", "E": "ema_only", "H": "hysteresis_only",
       "C1": "smooth", "S": "sequential_smooth", "P": "parallel_projection",
       "W": "sequential_projection", "C2": "whatif"}
PRIMARY = {"topology": "fixed10", "scale": 2, "noise": .30, "alpha": .3,
           "h": .10, "update_interval": 1}
BASES = {"tuning": range(1, 6), "evaluation": range(101, 111), "smoke": range(501, 600)}
GRID = {"alpha": [.1, .3, .5, .7, 1.0], "h": [0, .05, .10, .20, .30]}
MAIN = {"A", "B", "C1", "C2"}
PAIRED = {"C1", "C2"}
FAMILIES = {
    "E01": (MAIN, {"scale", "noise"}),
    "E02": (MAIN, {"scale", "noise"}),
    "E03": (set(IDS), {"scale", "noise"}),
    "E04": (PAIRED, {"alpha"}),
    "E05": (PAIRED, {"h"}),
    "E06": ({"B", "C1", "C2"}, {"update_interval"}),
    "E07": (MAIN, {"scale", "surge"}),
    "E08": (MAIN, {"scale", "topology"}),
    "E09": (MAIN, {"topology", "scale", "noise"}),
    "T01": (PAIRED, {"scale", "noise", "alpha", "h"}),
}


def digest(data):
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def positive_int(value):
    return type(value) is int and value > 0


def check_axis(name, values, topologies):
    require(isinstance(values, list) and values, f"{name} must be a nonempty list")
    for i, x in enumerate(values):
        require(x not in values[:i], f"Duplicate {name} value")
        if name == "topology":
            valid = isinstance(x, str) and x in topologies
        elif name == "surge":
            valid = x in ("random", "localized")
        elif name == "update_interval":
            valid = positive_int(x)
        else:
            valid = finite_number(x) and {
                "alpha": 0 < x <= 1, "h": 0 <= x < 1,
                "noise": 0 <= x <= 1, "scale": x > 0,
            }[name]
        require(valid, f"Invalid {name}: {x}")


def validate(config):
    """Seed bands keep traffic replicates and generated topologies disjoint by mode."""
    mode = config["mode"]
    require(mode in BASES, "Unknown campaign mode")
    keys = {"mode", "output", "steps", "defaults", "methods", "streams",
            "topologies", "experiments", "hotspot"}
    if mode != "tuning":
        keys.add("secondary")
        require(config["secondary"] == dict(GRID, experiment="E02", methods=["C1", "C2"]),
                "Secondary comparison must use the common C1/C2 grid")
    require(set(config) == keys, "Missing or unknown campaign fields")
    require(config["methods"] == {k: dict(name=v, features=METHODS[v]) for k, v in IDS.items()},
            "Method identifiers or mechanisms differ from the simulator")
    root = Path("results/corrected").resolve()
    out = Path(config["output"]).resolve()
    require(root.parent == Path("results").resolve() and (out == root or root in out.parents),
            "Output must be under results/corrected")
    require(positive_int(config["steps"]), "Invalid steps")
    require(config["defaults"] == PRIMARY and positive_int(config["defaults"]["update_interval"]),
            "Preserve the primary comparison defaults")
    if mode != "smoke":
        require(config["steps"] == 100, "Formal runs require 100 measured steps")
    streams = config["streams"]
    require(isinstance(streams, list) and streams, "Missing seed streams")
    for role, offset in (("base_seed", 0), ("noise_seed", 1000), ("order_seed", 2000)):
        seeds = [s[role] for s in streams]
        require(all(positive_int(v) and v - offset in BASES[mode] for v in seeds)
                and len(set(seeds)) == len(seeds), f"Invalid or repeated {role}")
        if mode != "smoke":
            require(len(seeds) == len(BASES[mode]), "Incomplete seed range")
    for stream in streams:
        require(set(stream) == {"base_seed", "noise_seed", "order_seed"}, "Unknown seed role")

    for name, graph in config["topologies"].items():
        require(set(graph) == {"kind", "routers", "flows", "topology_seeds"}, "Invalid graph fields")
        kind, n, flows = graph["kind"], graph["routers"], graph["flows"]
        seeds = graph["topology_seeds"]
        require(positive_int(n) and positive_int(flows), "Invalid graph size or flow count")
        if kind == "generated":
            require(n in (10, 20, 30) and name == f"ws{n}" and flows == 4*n//5,
                    "Invalid scaled topology")
            require(isinstance(seeds, list) and len(set(seeds)) == len(seeds) >= 3
                    and all(positive_int(s) and s - 3000 in BASES[mode] for s in seeds),
                    "Need three or more unique topology seeds in the correct split")
        else:
            require(seeds == [None] and (name, kind, n, flows) in
                    (("fixed10", "fixed", 10, 8), ("bridge", "bridge", 2, 2)),
                    "Invalid fixed topology")

    hot = config["hotspot"]
    require(set(hot) == {"start", "end", "factor", "affected", "target_pct",
                         "target_window", "recovery_margin", "recovery_window"},
            "Invalid hotspot settings")
    require(all(positive_int(hot[k]) for k in ("start", "end", "affected",
                                              "target_window", "recovery_window"))
            and hot["start"] < hot["end"] < config["steps"] and hot["affected"] <= 4
            and finite_number(hot["factor"]) and hot["factor"] > 1
            and finite_number(hot["target_pct"]) and 0 <= hot["target_pct"] <= 100
            and finite_number(hot["recovery_margin"]) and hot["recovery_margin"] >= 0,
            "Invalid hotspot window, group or thresholds")

    experiments = config["experiments"]
    allowed = {"T01"} if mode == "tuning" else {f"E{i:02}" for i in range(1, 10)}
    require(experiments and set(experiments) <= allowed, "Invalid experiment identifiers")
    for family, spec in experiments.items():
        methods = spec["methods"]
        require(isinstance(methods, list) and methods and len(set(methods)) == len(methods)
                and all(m in IDS for m in methods), f"Invalid methods for {family}")
        expected, axes = FAMILIES[family]
        require(set(methods) == expected and set(spec) == axes | {"methods"},
                f"Incorrect method group or sweep axes for {family}")
        for key, values in spec.items():
            if key != "methods":
                check_axis(key, values, config["topologies"])
        names = spec.get("topology", ["fixed10"])
        require(all(n in config["topologies"] for n in names), "Missing topology")
        if family == "E01":
            require(spec["noise"] == [0], "E01 must use steady traffic")
        if family == "E02":
            require(all(v > 0 for v in spec["noise"]), "E02 must use noisy traffic")
        if family == "E07":
            require(set(spec["surge"]) == {"random", "localized"}, "Both surges required")
        if family == "E08":
            require(set(names) == {"fixed10", "ws10", "ws20", "ws30"}, "Missing size control")
        if family == "E09":
            require(names == ["bridge"] and spec.get("scale") == [1] and spec.get("noise") == [0],
                    "Negative control requires the steady overloaded bridge")
        elif family != "E08":
            require(names == ["fixed10"], "Use the reference network")
        if family == "T01":
            require(methods == ["C1", "C2"] and all(spec[k] == GRID[k] for k in GRID),
                    "C1 and C2 require the same tuning budget")


def plan(config, family=None, secondary=None):
    """One item per paired scenario. Only routing settings vary inside a pair/group."""
    try:
        validate(config)
        experiments = config["experiments"]
        if secondary is not None:
            require(config["mode"] != "tuning" and set(secondary) == {"C1", "C2"}
                    and family in (None, "E02"), "Secondary comparison requires both C1 and C2")
            family = "E02"
            for choice in secondary.values():
                require(set(choice) == set(GRID) and all(finite_number(choice[k])
                        and choice[k] in GRID[k] for k in GRID), "Selection outside tuning grid")
        require(family is None or family in experiments, "Unknown requested experiment")
        scenarios = []
        for key, spec in experiments.items():
            if family and family != key:
                continue
            axes = {name: spec.get(name, [val]) for name, val in PRIMARY.items()}
            settings = []
            for method, a, h, k in product(spec["methods"], axes["alpha"], axes["h"],
                                            axes["update_interval"]):
                if secondary is None or method in secondary:
                    choice = dict(method=method, alpha=a, h=h, update_interval=k)
                    if secondary is not None:
                        choice.update(secondary[method])
                    settings.append(choice)
            require(settings, "Empty comparison")
            for topology, scale, noise, surge, streams in product(
                    axes["topology"], axes["scale"], axes["noise"],
                    spec.get("surge", [None]), config["streams"]):
                graph = config["topologies"][topology]
                for seed in graph["topology_seeds"]:
                    scenario = dict(topology=topology, topology_seed=seed, scale=scale,
                                    noise=noise, surge=surge, steps=config["steps"], **streams)
                    identity = {k: v for k, v in scenario.items() if k != "order_seed"}
                    if surge:
                        identity["window"] = [config["hotspot"][k] for k in
                                              ("start", "end", "factor", "affected")]
                    scenarios.append(dict(scenario, experiment=key, settings=settings,
                                          workload_key=digest(identity)))
        return scenarios
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f"Invalid campaign structure: {exc}") from exc


def counts(scenarios):
    totals = Counter()
    for item in scenarios:
        totals[item["experiment"]] += len(item["settings"])
    return dict(totals)
