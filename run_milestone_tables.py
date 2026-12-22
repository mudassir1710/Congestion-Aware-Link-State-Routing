from experiment_output import configure_output
import csv
import statistics as st
from topology import build_topology
from traffic import generate_demands
from routing import static_routes, compute_loads, utilization
from metrics import evaluate
from simulate import simulate

SEEDS = [1, 2, 3, 4, 5]
SCALES = [0.5, 1, 1.5, 2, 2.5, 3]
G = build_topology()

def ms(values):
    """mean and sample standard deviation"""
    return st.mean(values), st.stdev(values)

output, _ = configure_output("milestone_table1.csv", "milestone_table2.csv")

# ---------- Table 1: static Dijkstra, one snapshot per seed ----------
print("TABLE 1: static Dijkstra (mean +- std over 5 seeds)")
print("scale | delay ms | max util % | mean util % | links <30% | congested links")
rows1 = []
for scale in SCALES:
    d, mx, mean_u, low, cong = [], [], [], [], []
    for seed in SEEDS:
        base = generate_demands(G, num_demands=8, seed=seed)
        demands = [(s, t, r * scale) for s, t, r in base]
        routes = static_routes(G, demands)
        util = utilization(G, compute_loads(G, demands, routes))
        m = evaluate(G, demands, routes, util)
        d.append(m["avg_delay_ms"])
        mx.append(m["max_util"] * 100)
        mean_u.append(100 * sum(util.values()) / len(util))
        low.append(sum(1 for u in util.values() if u < 0.30))
        cong.append(m["congested_links"])
    row = [scale, *ms(d), *ms(mx), *ms(mean_u), *ms(low), *ms(cong)]
    rows1.append(row)
    print(f"{scale:5} | {row[1]:5.1f}+-{row[2]:4.1f} | {row[3]:4.0f}+-{row[4]:3.0f} | "
          f"{row[5]:4.0f}+-{row[6]:3.0f} | {row[7]:4.1f}+-{row[8]:3.1f} | {row[9]:4.1f}+-{row[10]:3.1f}")

with (output / "milestone_table1.csv").open("x", newline="") as f:
    w = csv.writer(f)
    w.writerow(["scale", "delay_mean", "delay_std", "maxutil_mean", "maxutil_std",
                "meanutil_mean", "meanutil_std", "links_below_30_mean", "links_below_30_std",
                "congested_mean", "congested_std"])
    w.writerows([[r[0]] + [round(x, 2) for x in r[1:]] for r in rows1])

# ---------- Table 2: Methods A, B, C1, C2 at 2x load, steady traffic ----------
print("\nTABLE 2: 2x load, 50 steps, steady traffic, alpha=0.3, h=10%")
print("method | delay ms | max util % | congested links | route changes/step")
rows2 = []
for method in ["static", "naive", "smooth", "whatif"]:
    d, mx, cong, ch = [], [], [], []
    for seed in SEEDS:
        base = generate_demands(G, num_demands=8, seed=seed)
        hist = simulate(G, base, 2, 50, method, alpha=0.3, h=0.10, seed=seed)
        d.append(st.mean(x["avg_delay_ms"] for x in hist))
        mx.append(100 * st.mean(x["max_util"] for x in hist))
        cong.append(st.mean(x["congested_links"] for x in hist))
        ch.append(st.mean(x["route_changes"] for x in hist))
    row = [method, *ms(d), *ms(mx), *ms(cong), *ms(ch)]
    rows2.append(row)
    print(f"{method:6} | {row[1]:5.1f}+-{row[2]:5.1f} | {row[3]:4.0f}+-{row[4]:3.0f} | "
          f"{row[5]:4.2f}+-{row[6]:4.2f} | {row[7]:4.2f}+-{row[8]:4.2f}")

with (output / "milestone_table2.csv").open("x", newline="") as f:
    w = csv.writer(f)
    w.writerow(["method", "delay_mean", "delay_std", "maxutil_mean", "maxutil_std",
                "congested_mean", "congested_std", "changes_mean", "changes_std"])
    w.writerows([[r[0]] + [round(x, 2) for x in r[1:]] for r in rows2])
print(f"\nSaved milestone_table1.csv and milestone_table2.csv in {output}")
