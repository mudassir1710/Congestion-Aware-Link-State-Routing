import csv
from experiment_output import configure_output

output, show = configure_output("static_baseline.csv", "static_baseline.png")
import matplotlib.pyplot as plt
from topology import build_topology
from traffic import generate_demands
from routing import static_routes, compute_loads, utilization
from metrics import evaluate

SEEDS = [1, 2, 3, 4, 5]                    # 5 different random traffic patterns
SCALES = [0.5, 1, 1.5, 2, 2.5, 3]          # traffic multiplier (load level)

G = build_topology()

# Run Method A (static Dijkstra) for every scale and every seed
results = {}
for scale in SCALES:
    results[scale] = []
    for seed in SEEDS:
        base = generate_demands(G, num_demands=8, seed=seed)
        demands = [(s, d, r * scale) for s, d, r in base]
        routes = static_routes(G, demands)
        util = utilization(G, compute_loads(G, demands, routes))
        results[scale].append(evaluate(G, demands, routes, util))

def average(scale, key):
    values = [m[key] for m in results[scale]]
    return sum(values) / len(values)

# Save the numbers to a CSV file
with (output / "static_baseline.csv").open("x", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["scale", "avg_delay_ms", "max_util_percent", "congested_links"])
    for s in SCALES:
        writer.writerow([s,
                         round(average(s, "avg_delay_ms"), 1),
                         round(average(s, "max_util") * 100),
                         round(average(s, "congested_links"), 1)])

# Draw two graphs
delay = [average(s, "avg_delay_ms") for s in SCALES]
maxu = [average(s, "max_util") * 100 for s in SCALES]

fig, ax = plt.subplots(1, 2, figsize=(10, 4))
ax[0].plot(SCALES, delay, marker="o")
ax[0].set_xlabel("Traffic scale (load multiplier)")
ax[0].set_ylabel("Average end-to-end delay (ms)")
ax[0].set_title("Delay vs load (static Dijkstra)")
ax[0].grid(True)

ax[1].plot(SCALES, maxu, marker="o", color="red")
ax[1].axhline(100, linestyle="--", color="gray")
ax[1].set_xlabel("Traffic scale (load multiplier)")
ax[1].set_ylabel("Maximum link utilization (%)")
ax[1].set_title("Max utilization vs load (static Dijkstra)")
ax[1].grid(True)

plt.tight_layout()
with (output / "static_baseline.png").open("xb") as figure:
    plt.savefig(figure, format="png", dpi=150)
print(f"Saved static_baseline.csv and static_baseline.png in {output}")
if show:
    plt.show()
plt.close()
