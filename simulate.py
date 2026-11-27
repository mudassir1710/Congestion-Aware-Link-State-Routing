import random
import networkx as nx
from routing import link_key, static_routes, compute_loads, utilization
from metrics import evaluate

UTIL_CAP = 0.95     # utilization used inside link costs is capped here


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
        new_routes[i] = nx.dijkstra_path(
            G, src, dst, weight=lambda a, b, d: cost[link_key(a, b)])
        changes += new_routes[i] != routes[i]
    return new_routes, changes


def smooth_update(G, demands, routes, smooth, h):
    """Method C1: smoothed utilization + hysteresis (switch only if h cheaper)."""
    cost = {k: link_cost(G, k, smooth[k]) for k in smooth}
    changes = 0
    for i, (src, dst, rate) in enumerate(demands):
        best = nx.dijkstra_path(
            G, src, dst, weight=lambda a, b, d: cost[link_key(a, b)])
        new_cost = sum(cost[k] for k in path_links(best))
        old_cost = sum(cost[k] for k in path_links(routes[i]))
        if best != routes[i] and new_cost < (1 - h) * old_cost:
            routes[i] = best
            changes += 1
    return routes, changes


def whatif_update(G, demands, routes, smooth, h, rng):
    """Method C2: C1 plus a 'what-if' check. Flows move one at a time, and each
    flow adds its OWN traffic to a link before judging how costly that link is."""
    changes = 0
    order = list(range(len(demands)))
    rng.shuffle(order)                       # random order, so no flow is favoured
    for i in order:
        src, dst, rate = demands[i]
        cur = routes[i]
        # utilization without this flow's own traffic
        base = dict(smooth)
        for k in path_links(cur):
            base[k] = max(0.0, base[k] - rate / G.edges[k]["capacity"])
        # cost of each link IF this flow were placed on it
        w = {k: link_cost(G, k, base[k] + rate / G.edges[k]["capacity"]) for k in base}
        best = nx.dijkstra_path(G, src, dst, weight=lambda a, b, d: w[link_key(a, b)])
        new_cost = sum(w[k] for k in path_links(best))
        old_cost = sum(w[k] for k in path_links(cur))
        if best != cur and new_cost < (1 - h) * old_cost:
            for k in path_links(cur):        # update our view so the next flow sees it
                smooth[k] = max(0.0, smooth[k] - rate / G.edges[k]["capacity"])
            for k in path_links(best):
                smooth[k] += rate / G.edges[k]["capacity"]
            routes[i] = best
            changes += 1
    return routes, changes


def simulate(G, base_demands, scale, steps=50, method="static",
             alpha=0.3, h=0.10, seed=0, noise=0.0):
    """Run the network for `steps` time steps. Returns one result dict per step.
    method: 'static' (A), 'naive' (B), 'smooth' (C1), 'whatif' (C2)."""
    rng = random.Random(seed)
    base = [(s, d, r * scale) for s, d, r in base_demands]
    demands = base
    routes = static_routes(G, demands)       # everyone starts on the static routes
    smooth = None
    history = []
    for t in range(steps):
        if noise > 0:                        # traffic fluctuates a little every step
            demands = [(s, d, r * rng.uniform(1 - noise, 1 + noise)) for s, d, r in base]
        util = utilization(G, compute_loads(G, demands, routes))
        m = evaluate(G, demands, routes, util)       # measure this step
        # smoothed utilization: new = alpha * now + (1 - alpha) * old
        if smooth is None:
            smooth = dict(util)
        else:
            smooth = {k: alpha * util[k] + (1 - alpha) * smooth[k] for k in util}
        changes = 0
        if method == "naive":
            routes, changes = naive_update(G, demands, routes, util)
        elif method == "smooth":
            routes, changes = smooth_update(G, demands, routes, smooth, h)
        elif method == "whatif":
            routes, changes = whatif_update(G, demands, routes, smooth, h, rng)
        m["route_changes"] = changes
        history.append(m)
    return history