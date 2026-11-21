import random

def generate_demands(G, num_demands=8, min_rate=5, max_rate=20, seed=1):
    """Make random traffic demands: (source, destination, rate in Mbps)."""
    rng = random.Random(seed)          # same seed -> same demands every run
    nodes = list(G.nodes())
    demands = []
    for _ in range(num_demands):
        src, dst = rng.sample(nodes, 2)  # two different routers
        rate = round(rng.uniform(min_rate, max_rate), 1)
        demands.append((src, dst, rate))
    return demands