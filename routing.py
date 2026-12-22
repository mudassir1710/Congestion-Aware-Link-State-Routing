import networkx as nx
from traffic import finite_number


def validate_topology(G):
    """Fixed, simple undirected graphs only. Link keys require orderable endpoints."""
    if not isinstance(G, nx.Graph) or G.is_directed() or G.is_multigraph():
        raise ValueError("Use a simple undirected NetworkX graph")
    for u, v, data in G.edges(data=True):
        if u == v:
            raise ValueError("Self-loop links are unsupported")
        try:
            link_key(u, v)
        except TypeError as exc:
            raise ValueError("Linked router identifiers must be comparable") from exc
        capacity, delay = data.get("capacity"), data.get("delay")
        if not finite_number(capacity) or capacity <= 0:
            raise ValueError(f"Link {(u, v)} capacity must be finite and positive")
        if not finite_number(delay) or delay < 0:
            raise ValueError(f"Link {(u, v)} delay must be finite and nonnegative")


def link_key(u, v):
    """Same name for a link in both directions: (3, 1) and (1, 3) -> (1, 3)."""
    return (u, v) if u < v else (v, u)

def static_routes(G, demands):
    """Method A. None means valid routers in different components."""
    routes = {}
    for i, (src, dst, rate) in enumerate(demands):
        if src not in G or dst not in G:
            raise ValueError(f"Flow {i} has an unknown router endpoint")
        try:
            routes[i] = nx.dijkstra_path(G, src, dst, weight="delay")
        except nx.NetworkXNoPath:
            routes[i] = None
    return routes

def compute_loads(G, demands, routes):
    """Add up how many Mbps each link carries."""
    load = {link_key(u, v): 0.0 for u, v in G.edges()}
    for i, (src, dst, rate) in enumerate(demands):
        path = routes[i]
        if path is None:
            continue
        for u, v in zip(path[:-1], path[1:]):
            load[link_key(u, v)] += rate
    return load

def utilization(G, load):
    """Utilization = load / capacity (1.0 means 100% full)."""
    return {k: load[k] / G.edges[k]["capacity"] for k in load}
