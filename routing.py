import networkx as nx

def link_key(u, v):
    """Same name for a link in both directions: (3, 1) and (1, 3) -> (1, 3)."""
    return (u, v) if u < v else (v, u)

def static_routes(G, demands):
    """Method A: shortest path by fixed delay, never changes."""
    routes = {}
    for i, (src, dst, rate) in enumerate(demands):
        routes[i] = nx.dijkstra_path(G, src, dst, weight="delay")
    return routes

def compute_loads(G, demands, routes):
    """Add up how many Mbps each link carries."""
    load = {link_key(u, v): 0.0 for u, v in G.edges()}
    for i, (src, dst, rate) in enumerate(demands):
        path = routes[i]
        for u, v in zip(path[:-1], path[1:]):
            load[link_key(u, v)] += rate
    return load

def utilization(G, load):
    """Utilization = load / capacity (1.0 means 100% full)."""
    return {k: load[k] / G.edges[k]["capacity"] for k in load}