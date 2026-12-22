from topology import build_topology
from traffic import generate_demands
from routing import static_routes, compute_loads, utilization
from metrics import evaluate

G = build_topology()
base = generate_demands(G, num_demands=8, seed=1)

print("scale | avg delay (ms) | max util | congested links")
for scale in [0.5, 1, 1.5, 2, 2.5, 3]:
    demands = [(s, d, r * scale) for s, d, r in base]   # scale up the traffic
    routes = static_routes(G, demands)
    util = utilization(G, compute_loads(G, demands, routes))
    m = evaluate(G, demands, routes, util)
    print(f"{scale:5} | {m['avg_delay_ms']:14.1f} | {m['max_util']*100:7.0f}% | {m['congested_links']}")