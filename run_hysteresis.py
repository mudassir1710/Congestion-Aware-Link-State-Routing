import csv
from experiment_output import configure_output

output, show = configure_output("hysteresis_sweep.csv", "hysteresis_sweep.png")
import matplotlib.pyplot as plt
from topology import build_topology
from traffic import generate_demands
from simulate import simulate

SEEDS = [1, 2, 3, 4, 5]
SCALE = 2          # load level used for this experiment
NOISE = 0.3        # every step, each demand varies by +-30%
STEPS = 50
ALPHA = 0.3
H_VALUES = [0, 0.05, 0.10, 0.20, 0.30]     # hysteresis margins to test

G = build_topology()

def mean(values):
    values = list(values)
    return sum(values) / len(values)

def run(method, h):
    delays, changes = [], []
    for seed in SEEDS:
        base = generate_demands(G, num_demands=8, seed=seed)
        hist = simulate(G, base, SCALE, STEPS, method, alpha=ALPHA, h=h,
                        seed=seed, noise=NOISE)
        delays.append(mean(x["avg_delay_ms"] for x in hist))
        changes.append(mean(x["route_changes"] for x in hist))
    return mean(delays), mean(changes)

static_delay, _ = run("static", 0)
rows = []
for method in ["smooth", "whatif"]:
    for h in H_VALUES:
        d, c = run(method, h)
        rows.append([method, int(h * 100), round(d, 1), round(c, 2)])

print(f"Static routing delay at this load: {static_delay:.1f} ms")
print("method | h (%) | delay (ms) | route changes/step")
for r in rows:
    print(f"{r[0]:6} | {r[1]:5} | {r[2]:10} | {r[3]}")

with (output / "hysteresis_sweep.csv").open("x", newline="") as f:
    w = csv.writer(f)
    w.writerow(["method", "h_percent", "avg_delay_ms", "route_changes_per_step"])
    w.writerows(rows)

fig, ax = plt.subplots(1, 2, figsize=(10, 4))
for method, label in [("smooth", "C1: smoothing + hysteresis"),
                      ("whatif", "C2: + what-if check")]:
    pts = [r for r in rows if r[0] == method]
    ax[0].plot([p[1] for p in pts], [p[2] for p in pts], marker="o", label=label)
    ax[1].plot([p[1] for p in pts], [p[3] for p in pts], marker="o", label=label)
ax[0].axhline(static_delay, linestyle="--", color="gray", label="Static (A)")
ax[0].set_xlabel("Hysteresis margin h (%)")
ax[0].set_ylabel("Average delay (ms)")
ax[0].set_title("Delay vs hysteresis (load 2x, 30% noise)")
ax[0].legend()
ax[0].grid(True)
ax[1].set_xlabel("Hysteresis margin h (%)")
ax[1].set_ylabel("Route changes per step")
ax[1].set_title("Route changes vs hysteresis")
ax[1].legend()
ax[1].grid(True)
plt.tight_layout()
with (output / "hysteresis_sweep.png").open("xb") as figure:
    plt.savefig(figure, format="png", dpi=150)
print(f"Saved hysteresis_sweep.csv and hysteresis_sweep.png in {output}")
if show:
    plt.show()
plt.close()
