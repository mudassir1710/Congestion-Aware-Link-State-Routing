SERVICE_MS = 2.0      # queueing scale: how fast delay grows on a busy link
CONGESTED = 0.80      # a link above 80% utilization counts as congested

def link_delay(G, link, util):
    """Delay (ms) to cross one link = fixed delay + queueing delay.
    Queueing term u/(1-u) grows sharply as the link fills up."""
    u = min(util, 0.99)               # cap so the value stays finite
    return G.edges[link]["delay"] + SERVICE_MS * u / (1 - u)

def evaluate(G, demands, routes, util):
    """Return the main results for one routing choice."""
    from routing import link_key
    total_rate = 0.0
    weighted_delay = 0.0
    for i, (src, dst, rate) in enumerate(demands):
        path = routes[i]
        d = sum(link_delay(G, link_key(u, v), util[link_key(u, v)])
                for u, v in zip(path[:-1], path[1:]))
        weighted_delay += d * rate
        total_rate += rate
    return {
        "avg_delay_ms": weighted_delay / total_rate,
        "max_util": max(util.values()),
        "congested_links": sum(1 for u in util.values() if u > CONGESTED),
    }