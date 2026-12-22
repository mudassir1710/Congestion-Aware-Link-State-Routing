import random
from time import perf_counter_ns
import networkx as nx
from routing import link_key, static_routes, compute_loads, utilization, validate_topology
from metrics import evaluate, route_events, distinct_reversals, SimulationHistory
from traffic import finite_number, generate_traffic_history

UTIL_CAP = 0.95     # utilization used inside link costs is capped here

# Public identifiers and enabled mechanisms. Static has no dynamic decision round.
METHODS = {
    "static": [],
    "naive": [],
    "ema_only": ["ema"],
    "hysteresis_only": ["hysteresis"],
    "smooth": ["ema", "hysteresis"],
    "sequential_smooth": ["ema", "hysteresis", "sequential"],
    "parallel_projection": ["ema", "hysteresis", "projection"],
    "sequential_projection": ["sequential", "projection"],
    "whatif": ["ema", "hysteresis", "sequential", "projection"],
}


def link_cost(G, link, u):
    """Cost of a link at utilization u: delay / (1 - u). Grows as the link fills."""
    return G.edges[link]["delay"] / (1 - min(u, UTIL_CAP))


def path_links(path):
    return [link_key(a, b) for a, b in zip(path[:-1], path[1:])]


def naive_update(G, demands, routes, util):
    """Method B: every flow re-picks its cheapest path from the same snapshot."""
    cost = {k: link_cost(G, k, util[k]) for k in util}
    new_routes, changes = {}, 0
    for i, (src, dst, rate) in enumerate(demands):
        if routes[i] is None:
            new_routes[i] = None
            continue
        new_routes[i] = nx.dijkstra_path(
            G, src, dst, weight=lambda a, b, d: cost[link_key(a, b)])
        changes += new_routes[i] != routes[i]
    return new_routes, changes


def smooth_update(G, demands, routes, smooth, h):
    """Method C1: smoothed utilization + hysteresis (switch only if h cheaper)."""
    cost = {k: link_cost(G, k, smooth[k]) for k in smooth}
    changes = 0
    for i, (src, dst, rate) in enumerate(demands):
        if routes[i] is None:
            continue
        best = nx.dijkstra_path(
            G, src, dst, weight=lambda a, b, d: cost[link_key(a, b)])
        new_cost = sum(cost[k] for k in path_links(best))
        old_cost = sum(cost[k] for k in path_links(routes[i]))
        if best != routes[i] and new_cost < (1 - h) * old_cost:
            routes[i] = best
            changes += 1
    return routes, changes


def ema_value(previous, measured, alpha):
    """For the first observation or projection there is no historical sample."""
    if previous is None:
        return measured
    return (1 - alpha) * previous + alpha * measured


def remove_flow(load, rate):
    """Subtract Mbps. Allow at most 1e-10 Mbps of negative round-off."""
    remaining = load - rate
    if remaining < -1e-10:
        raise ValueError("Flow removal would produce a negative working load")
    return 0.0 if remaining < 0 else remaining


def projected_costs(G, working, current_links, rate, previous_ema, alpha):
    """Cost of each edge if the selected flow uses it, including the flow once.

    On current edges, removing and replacing the same Mbps cancels exactly.
    Other edges need an additional rate. Dijkstra sums only the edges it uses.
    """
    costs = {}
    for edge, load in working.items():
        projected = load if edge in current_links else load + rate
        utilization_if_used = projected / G.edges[edge]["capacity"]
        prior = None if previous_ema is None else previous_ema[edge]
        smoothed = ema_value(prior, utilization_if_used, alpha)
        costs[edge] = link_cost(G, edge, smoothed)
    return costs


def apply_move(working, current_links, new_links, rate):
    """Commit only the changed edges in Mbps. Shared loads stay bit-for-bit intact."""
    for edge in current_links - new_links:
        working[edge] = remove_flow(working[edge], rate)
    for edge in new_links - current_links:
        working[edge] += rate


def whatif_update(G, demands, routes, working, previous_ema, alpha, h, rng,
                  *, method="whatif"):
    """Shared per-flow scoring for S, P, W and C2. Historical EMA is read-only.

    Without hysteresis (B, E, W), adopt Dijkstra's path even on ties.
    Hysteresis, including h=0, keeps the incumbent on equal cost.
    """
    features = METHODS[method]
    sequential = "sequential" in features
    if "ema" not in features:
        previous_ema = None  # projected_costs then uses instantaneous utilization
    changes = 0
    order = list(range(len(demands)))
    if sequential:
        rng.shuffle(order)
    selected = routes if sequential else routes.copy()
    for i in order:
        src, dst, rate = demands[i]
        cur = routes[i]
        if cur is None:
            continue
        current_links = set(path_links(cur))
        if "projection" in features:
            w = projected_costs(G, working, current_links, rate, previous_ema, alpha)
        else:
            # S uses the current working load as-is, without projecting this flow.
            w = {}
            for edge, u in utilization(G, working).items():
                prior = None if previous_ema is None else previous_ema[edge]
                w[edge] = link_cost(G, edge, ema_value(prior, u, alpha))
        best = nx.dijkstra_path(G, src, dst, weight=lambda a, b, d: w[link_key(a, b)])
        new_cost = sum(w[k] for k in path_links(best))
        old_cost = sum(w[k] for k in path_links(cur))
        if best != cur and ("hysteresis" not in features or new_cost < (1 - h) * old_cost):
            if sequential:
                apply_move(working, current_links, set(path_links(best)), rate)
            selected[i] = best
            changes += 1
    return selected, changes


def simulate(G, base_demands, scale, steps=50, method="static",
             alpha=0.3, h=0.10, seed=0, noise=0.0, hotspot=None, *,
             traffic_history=None, order_seed=None, update_interval=1):
    """Measure any routing policy in METHODS, including the five ablations.

    Supply final Mbps vectors via traffic_history to replay a workload. Otherwise
    seed controls traffic noise, and hotspot is (start, end, factor, flow_count).
    order_seed controls only C2 shuffling. Decide after 0, K, 2K, ... for
    K=update_interval, only if t+1 exists. Each decision takes effect at t+1.
    Traffic and EMA are measured every step. Use metrics.summarize on the result.
    """
    if not isinstance(method, str) or method not in METHODS:
        raise ValueError("Unknown method. Choose " + ", ".join(METHODS))
    features = METHODS[method]
    if not finite_number(alpha) or not 0 < alpha <= 1:
        raise ValueError("alpha must satisfy 0 < alpha <= 1")
    if not finite_number(h) or not 0 <= h < 1:
        raise ValueError("h must satisfy 0 <= h < 1")
    if type(update_interval) is not int or update_interval < 1:
        raise ValueError("update_interval must be a positive integer")
    validate_topology(G)

    traffic = generate_traffic_history(base_demands, scale, steps, seed, noise,
                                       hotspot, traffic_history=traffic_history)
    # Use a distinct stream even when the caller supplies only the legacy seed.
    order_rng = random.Random(f"order:{seed}" if order_seed is None else order_seed)
    start = perf_counter_ns()
    routes = static_routes(G, traffic[0])
    history = SimulationHistory(len(routes), perf_counter_ns() - start)
    older_routes = previous_routes = None
    distinct = {}
    previous_ema = None
    for t, demands in enumerate(traffic):
        loads = compute_loads(G, demands, routes)
        util = utilization(G, loads)
        m = evaluate(G, demands, routes, util, loads)
        m["route_changes"], m["route_reversals"] = route_events(
            older_routes, previous_routes, routes)
        m["distinct_route_reversals"] = distinct_reversals(distinct, routes)
        history.append(m)
        # Updates replace paths on a new mapping, leaving measured states intact.
        older_routes, previous_routes = previous_routes, routes

        observed = {k: ema_value(None if previous_ema is None else previous_ema[k],
                                 util[k], alpha) for k in util}
        if method != "static" and t + 1 < steps and t % update_interval == 0:
            # Include decision weights, copies and path selection, exclude measurements.
            start = perf_counter_ns()
            if "sequential" in features or "projection" in features:
                routes, _ = whatif_update(G, demands, routes.copy(), loads.copy(),
                                          previous_ema, alpha, h, order_rng, method=method)
            else:
                snapshot = observed if "ema" in features else util
                if "hysteresis" in features:
                    routes, _ = smooth_update(G, demands, routes.copy(), snapshot, h)
                else:
                    routes, _ = naive_update(G, demands, routes, snapshot)
            history.decision_times_ns[t] = perf_counter_ns() - start
        previous_ema = observed
    return history
