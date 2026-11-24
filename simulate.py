import networkx as nx
from routing import link_key, static_routes, compute_loads, utilization
from metrics import evaluate

UTIL_CAP = 0.95     # utilization used in the cost is capped here

def dynamic_cost(G, util):
    """Cost of each link from its measured utilization: delay / (1 - u)."""
    return {k: G.edges[k]["delay"] / (1 - min(util[k], UTIL_CAP)) for k in util}

def recompute_routes(G, demands, cost):
    """Every demand picks its cheapest path using the SAME cost table."""
    routes = {}
    for i, (src, dst, rate) in enumerate(demands):
        routes[i] = nx.dijkstra_path(
            G, src, dst, weight=lambda u, v, d: cost[link_key(u, v)])
    return routes

def simulate(G, base_demands, scale, steps=50, method="static"):
    """Run the network for `steps` time steps. Returns a list of per-step results."""
    demands = [(s, d, r * scale) for s, d, r in base_demands]
    routes = static_routes(G, demands)          # everyone starts on the static routes
    history = []
    for t in range(steps):
        util = utilization(G, compute_loads(G, demands, routes))
        m = evaluate(G, demands, routes, util)  # measure the network this step
        if method == "naive":
            new_routes = recompute_routes(G, demands, dynamic_cost(G, util))
            m["route_changes"] = sum(1 for i in routes if new_routes[i] != routes[i])
            routes = new_routes                 # new routes are used in the next step
        else:
            m["route_changes"] = 0
        history.append(m)
    return history