"""Flow-level measurements. Utilizations are ratios, percentages use 0 to 100."""
from routing import compute_loads, link_key

SERVICE_MS = 2.0      # queueing scale: how fast delay grows on a busy link
CONGESTED = 0.80      # a link above 80% utilization counts as congested

def link_delay(G, link, util):
    """Delay (ms) to cross one link = fixed delay + queueing delay.
    Queueing term u/(1-u) grows sharply as the link fills up."""
    u = min(util, 0.99)               # cap so the value stays finite
    return G.edges[link]["delay"] + SERVICE_MS * u / (1 - u)

def evaluate(G, demands, routes, util, loads=None):
    """Measure reachable offered demand. No positive reachable rate means no delay.

    Excess Mbps sums link overloads, potentially counting a flow on multiple
    links. It estimates neither packet loss nor delivered throughput.
    """
    if loads is None:
        loads = compute_loads(G, demands, routes)
    total_rate = 0.0
    weighted_delay = 0.0
    unreachable = 0
    unreachable_rate = 0.0
    for i, (src, dst, rate) in enumerate(demands):
        path = routes[i]
        if path is None:
            unreachable += 1
            unreachable_rate += rate
            continue
        d = sum(link_delay(G, link_key(u, v), util[link_key(u, v)])
                for u, v in zip(path[:-1], path[1:]))
        weighted_delay += d * rate
        total_rate += rate
    links = len(util)
    congested = sum(u > CONGESTED for u in util.values())
    overloaded = sum(u > 1 for u in util.values())
    return {
        "avg_delay_ms": weighted_delay / total_rate if total_rate else None,
        "reachable_demand_mbps": total_rate,
        "unreachable_flows": unreachable,
        "unreachable_demand_mbps": unreachable_rate,
        "max_util": max(util.values(), default=None),
        "congested_links": congested,
        "congested_links_pct": 100 * congested / links if links else None,
        "overloaded_links": overloaded,
        "overloaded_links_pct": 100 * overloaded / links if links else None,
        "excess_load_mbps": sum(max(0, load - G.edges[k]["capacity"])
                                for k, load in loads.items()),
    }


def mean_defined(values):
    """Ignore unavailable observations, preserving a genuine measured zero."""
    defined = [x for x in values if x is not None]
    return sum(defined) / len(defined) if defined else None


def route_events(older, previous, current):
    """Count changed measured assignments and immediate, reachable A-B-A returns."""
    if previous is None:
        return 0, 0
    changes = reversals = 0
    for i, path in current.items():
        if path != previous[i]:
            changes += 1
            if (older is not None and path is not None and previous[i] is not None
                    and path == older[i]):
                reversals += 1
    return changes, reversals


def distinct_reversals(memory, current):
    """Count returns over distinct paths, skipping repeats and resetting on gaps.

    Each flow remembers only its two most recent distinct valid paths.
    """
    count = 0
    for i, path in current.items():
        if path is None:
            memory.pop(i, None)
            continue
        older, latest = memory.get(i, (None, None))
        if path != latest:
            count += path == older
            memory[i] = latest, path
    return count


class SimulationHistory(list):
    """Step dictionaries plus separate hardware-dependent timing observations.

    Clock readings depend on Python, hardware and system load. Keeping them
    outside the rows preserves deterministic replay of the network metrics.
    """
    def __init__(self, flow_count, initial_routing_ns):
        super().__init__()
        self.flow_count = flow_count
        self.initial_routing_ns = initial_routing_ns
        self.decision_times_ns = {}  # measured step -> time for the next routes


def summarize(history):
    """Summarize a fixed-topology simulation. Rates average over measured steps.

    The mean of link percentages equals the fraction of all link-step pairs.
    Delay averages only over steps with positive reachable offered traffic.
    """
    steps = len(history)
    changes = sum(row["route_changes"] for row in history)
    peaks = [row["max_util"] for row in history if row["max_util"] is not None]
    rounds = len(history.decision_times_ns)
    decisions_ms = sum(history.decision_times_ns.values()) / 1e6
    initial_ms = history.initial_routing_ns / 1e6

    def average(key):
        return mean_defined(row[key] for row in history)

    return {
        "mean_delay_ms": average("avg_delay_ms"),
        "defined_delay_steps": sum(r["avg_delay_ms"] is not None for r in history),
        "mean_unreachable_flows": average("unreachable_flows"),
        "mean_unreachable_demand_mbps": average("unreachable_demand_mbps"),
        "mean_max_util": mean_defined(peaks),
        "peak_util": max(peaks, default=None),
        "congested_link_time_pct": average("congested_links_pct"),
        "overloaded_link_time_pct": average("overloaded_links_pct"),
        "mean_excess_load_mbps": average("excess_load_mbps"),
        "total_route_changes": changes,
        "changes_per_step": changes / steps,
        "changes_per_flow_step": (changes / (history.flow_count * steps)
                                  if history.flow_count else None),
        "total_route_reversals": sum(r["route_reversals"] for r in history),
        "total_distinct_route_reversals": sum(r["distinct_route_reversals"] for r in history),
        "initial_routing_ms": initial_ms,
        "decision_rounds": rounds,
        "decision_time_ms": decisions_ms,
        "mean_decision_ms": decisions_ms / rounds if rounds else None,
        "total_routing_ms": initial_ms + decisions_ms,
    }
