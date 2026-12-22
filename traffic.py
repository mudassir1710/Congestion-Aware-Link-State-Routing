import math
import random


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def generate_demands(G, num_demands=8, min_rate=5, max_rate=20, seed=1):
    """Make random traffic demands: (source, destination, rate in Mbps)."""
    if type(num_demands) is not int or num_demands < 0:
        raise ValueError("num_demands must be a nonnegative integer")
    if num_demands and len(G) < 2:
        raise ValueError("Random demands need at least two routers")
    if not (finite_number(min_rate) and finite_number(max_rate)
            and 0 <= min_rate <= max_rate):
        raise ValueError("Demand rate bounds must be finite and 0 <= min_rate <= max_rate")
    rng = random.Random(seed)          # same seed -> same demands every run
    nodes = list(G.nodes())
    demands = []
    for _ in range(num_demands):
        src, dst = rng.sample(nodes, 2)  # two different routers
        rate = round(rng.uniform(min_rate, max_rate), 1)
        demands.append((src, dst, rate))
    return demands


def _check_vector(vector, label, base=None):
    """Freeze a demand vector. Flow index identifies the same endpoints over time."""
    if not isinstance(vector, (list, tuple)):
        raise ValueError(f"{label} must contain a sequence of flows")
    if base is not None and len(vector) != len(base):
        raise ValueError(f"{label} has the wrong flow count")
    flows = []
    for i, flow in enumerate(vector):
        if not isinstance(flow, (list, tuple)) or len(flow) != 3:
            raise ValueError(f"{label} flow {i} must be (source, destination, rate)")
        src, dst, rate = flow
        if base is not None and (src, dst) != base[i][:2]:
            raise ValueError(f"{label} flow {i} endpoints differ from base_demands")
        if not finite_number(rate) or rate < 0:
            raise ValueError(f"{label} flow {i} rate must be finite and nonnegative")
        flows.append((src, dst, rate))
    return tuple(flows)


def generate_traffic_history(base_demands, scale, steps, seed=0, noise=0.0,
                             hotspot=None, *, traffic_history=None):
    """Build immutable step vectors or validate a replay of final, already scaled Mbps.

    A supplied history overrides generation. Never scale it or inject noise twice.
    The hotspot multiplies the first N rates on [start, end), before noise.
    """
    if type(steps) is not int or steps <= 0:
        raise ValueError("steps must be a positive integer")
    if not finite_number(scale) or scale < 0:
        raise ValueError("scale must be finite and nonnegative")
    if not finite_number(noise) or not 0 <= noise <= 1:
        raise ValueError("noise must be between 0 and 1")
    base = _check_vector(base_demands, "base_demands")
    if hotspot is not None:
        if not isinstance(hotspot, (tuple, list)) or len(hotspot) != 4:
            raise ValueError("hotspot must be (start, end, factor, count)")
        start, end, factor, count = hotspot
        if not (type(start) is int and type(end) is int and 0 <= start < end <= steps
                and type(count) is int and 0 <= count <= len(base)
                and finite_number(factor) and factor >= 0):
            raise ValueError("Invalid hotspot window, factor or flow count")

    if traffic_history is not None:
        if not isinstance(traffic_history, (tuple, list)) or len(traffic_history) != steps:
            raise ValueError("traffic_history must contain exactly steps demand vectors")
        return tuple(_check_vector(row, f"traffic_history step {t}", base)
                     for t, row in enumerate(traffic_history))

    rng = random.Random(seed)
    scaled = [(s, d, r * scale) for s, d, r in base]
    history = []
    for t in range(steps):
        current = scaled
        if hotspot is not None and start <= t < end:
            current = [(s, d, r * (factor if i < count else 1))
                       for i, (s, d, r) in enumerate(scaled)]
        if noise > 0:
            current = [(s, d, r * rng.uniform(1 - noise, 1 + noise))
                       for s, d, r in current]
        history.append(_check_vector(current, f"generated step {t}"))
    return tuple(history)
