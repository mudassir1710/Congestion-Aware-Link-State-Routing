from topology import build_topology
from traffic import generate_demands
from simulate import simulate

SEEDS = [1, 2, 3, 4, 5]
SCALES = [1, 1.5, 2, 2.5, 3]
STEPS = 50
ALPHA = 0.3     # smoothing weight (small = smoother)
H = 0.10        # hysteresis margin (10%)
METHODS = ["static", "naive", "smooth", "whatif"]

G = build_topology()

def mean(values):
    values = list(values)
    return sum(values) / len(values)

print("scale | method |  delay(ms) | max util % | congested | route changes/step")
for scale in SCALES:
    for method in METHODS:
        delay, mu, cong, ch = [], [], [], []
        for seed in SEEDS:
            base = generate_demands(G, num_demands=8, seed=seed)
            h = simulate(G, base, scale, STEPS, method, alpha=ALPHA, h=H, seed=seed)
            delay.append(mean(x["avg_delay_ms"] for x in h))
            mu.append(mean(x["max_util"] for x in h) * 100)
            cong.append(mean(x["congested_links"] for x in h))
            ch.append(mean(x["route_changes"] for x in h))
        print(f"{scale:5} | {method:6} | {mean(delay):10.1f} | {mean(mu):10.0f} | {mean(cong):9.2f} | {mean(ch):.2f}")