from topology import build_topology
from traffic import generate_demands
from routing import static_routes, compute_loads, utilization

G = build_topology()
demands = generate_demands(G, num_demands=8, seed=1)

print("Demands (source, destination, Mbps):")
for d in demands:
    print("  ", d)

routes = static_routes(G, demands)
util = utilization(G, compute_loads(G, demands, routes))

print("\nMost loaded links:")
for link, u in sorted(util.items(), key=lambda x: x[1], reverse=True)[:5]:
    print(f"   {link}: {u*100:.0f}%")