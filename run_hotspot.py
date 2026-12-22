import csv
from experiment_output import configure_output

output, show = configure_output("hotspot.csv", "hotspot.png")
import matplotlib.pyplot as plt
from topology import build_topology
from traffic import generate_demands
from simulate import simulate
from hotspot_metrics import summarize_hotspot

SEEDS = [1, 2, 3, 4, 5]
SCALE = 1.5                    # steady load before and after the hotspot
STEPS = 60
HOTSPOT = (20, 40, 3, 3)       # steps 20-39: the first 3 flows send 3x more
NOISE = 0.3
H = 0.20                       # best hysteresis margin from the sweep
METHODS = ["static", "naive", "smooth", "whatif"]
LABELS = {"static": "A: static", "naive": "B: naive dynamic",
          "smooth": "C1: smoothing + hysteresis", "whatif": "C2: + what-if check"}

G = build_topology()

series = {}      # method -> average delay at each time step (over seeds)
summary = []
for method in METHODS:
    runs = []
    for seed in SEEDS:
        base = generate_demands(G, num_demands=8, seed=seed)
        runs.append(simulate(G, base, SCALE, STEPS, method, h=H, seed=seed,
                             noise=NOISE, hotspot=HOTSPOT))
    stats, series[method], responses = summarize_hotspot(runs, *HOTSPOT[:2])
    summary.append({"method": method, **stats})

print("method | delay during hotspot (ms) | peak of mean curve (ms) | route changes/step")
for r in summary:
    print(r["method"], r["delay_during_hotspot_ms"], r["peak_mean_curve_ms"],
          r["route_changes_per_step"], sep=" | ")

with (output / "hotspot.csv").open("x", newline="") as f:
    w = csv.DictWriter(f, fieldnames=summary[0].keys())
    w.writeheader()
    for row in summary:
        w.writerow({k: "NA" if v is None else v for k, v in row.items()})

plt.figure(figsize=(9, 4.5))
for method in METHODS:
    plt.plot(series[method], label=LABELS[method])
plt.axvspan(HOTSPOT[0], HOTSPOT[1], color="orange", alpha=0.15, label="Hotspot")
plt.xlabel("Time step")
plt.ylabel("Mean estimated delay of reachable demand (ms)")
plt.title("Reaction to a sudden traffic hotspot (mean of 5 seeds)")
plt.yscale("log")
plt.legend()
plt.grid(True)
plt.tight_layout()
with (output / "hotspot.png").open("xb") as figure:
    plt.savefig(figure, format="png", dpi=150)
print(f"Saved hotspot.csv and hotspot.png in {output}")
if show:
    plt.show()
plt.close()
