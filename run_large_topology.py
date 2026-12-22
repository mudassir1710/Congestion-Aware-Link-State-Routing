import csv
from experiment_output import configure_output

output, show = configure_output("large_topology.csv", "large_topology.png")
import matplotlib.pyplot as plt
from topology import build_large_topology
from traffic import generate_demands
from simulate import simulate

SEEDS = list(range(1, 11))
SCALES = [0.25, 0.5, 0.75, 1, 1.5]     # lower scales: this network has 16 flows
NUM_DEMANDS = 16
STEPS = 50
NOISE = 0.3
H = 0.20
METHODS = ["static", "naive", "smooth", "whatif"]
LABELS = {"static": "A: static", "naive": "B: naive dynamic",
          "smooth": "C1: smoothing + hysteresis", "whatif": "C2: + what-if check"}

G = build_large_topology()
print(f"Network: {G.number_of_nodes()} routers, {G.number_of_edges()} links")

def mean(values):
    values = list(values)
    return sum(values) / len(values)

rows = []
for scale in SCALES:
    for method in METHODS:
        delay, mu, cong, ch = [], [], [], []
        for seed in SEEDS:
            base = generate_demands(G, num_demands=NUM_DEMANDS, seed=seed)
            h = simulate(G, base, scale, STEPS, method, h=H, seed=seed, noise=NOISE)
            delay.append(mean(x["avg_delay_ms"] for x in h))
            mu.append(mean(x["max_util"] for x in h) * 100)
            cong.append(mean(x["congested_links"] for x in h))
            ch.append(mean(x["route_changes"] for x in h))
        rows.append([scale, method, round(mean(delay), 1), round(mean(mu)),
                     round(mean(cong), 2), round(mean(ch), 2)])

print("scale | method |  delay(ms) | max util % | congested | route changes/step")
for r in rows:
    print(f"{r[0]:5} | {r[1]:6} | {r[2]:10} | {r[3]:10} | {r[4]:9} | {r[5]}")

with (output / "large_topology.csv").open("x", newline="") as f:
    w = csv.writer(f)
    w.writerow(["scale", "method", "avg_delay_ms", "max_util_percent",
                "congested_links", "route_changes_per_step"])
    w.writerows(rows)

fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
titles = ["Average delay (ms)", "Maximum link utilization (%)", "Route changes per step"]
cols = [2, 3, 5]
for a, title, col in zip(ax, titles, cols):
    for method in METHODS:
        pts = [r for r in rows if r[1] == method]
        a.plot([p[0] for p in pts], [p[col] for p in pts], marker="o", label=LABELS[method])
    a.set_xlabel("Traffic scale (load multiplier)")
    a.set_ylabel(title)
    a.set_title(title + " (20 routers)")
    a.grid(True)
ax[0].legend()
ax[1].axhline(100, linestyle="--", color="gray")
plt.tight_layout()
with (output / "large_topology.png").open("xb") as figure:
    plt.savefig(figure, format="png", dpi=150)
print(f"Saved large_topology.csv and large_topology.png in {output}")
if show:
    plt.show()
plt.close()
