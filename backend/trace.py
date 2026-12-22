"""Trace adapter. Keep the published simulator unchanged and reuse its decisions."""
import random
from metrics import evaluate, route_events, distinct_reversals, mean_defined
from routing import static_routes, compute_loads, utilization, link_key
from simulate import METHODS, ema_value, whatif_update, smooth_update, naive_update
from run_campaign import make_workload
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'configs/evaluation_config.json').read_text(encoding='utf-8'))
CODES = {'A':'static', 'B':'naive', 'C1':'smooth', 'C2':'whatif', 'W':'sequential_projection'}


def workload(scenario, seed, scale, noise, steps):
    case = dict(topology='bridge' if scenario == 'bottleneck' else 'fixed10',
                topology_seed=None, base_seed=seed, noise_seed=seed+1000,
                order_seed=seed+2000, surge=None, scale=scale, noise=noise, steps=steps)
    graph, base, traffic, wid, _ = make_workload(CONFIG, case)
    return graph, base, traffic, wid, case


def trace(graph, traffic, method, alpha=.3, h=.1, order_seed=2101, interval=1):
    """Replay the same scheduling as simulate(), adding measured route/link snapshots.

    No algorithm is replaced: all routing decisions and metrics come from the
    verified functions. Tests compare every measured metric against simulate().
    """
    features = METHODS[method]
    rng = random.Random(order_seed)
    routes = static_routes(graph, traffic[0])
    older = previous = previous_ema = None
    memory = {}
    frames = []
    for t, demands in enumerate(traffic):
        loads = compute_loads(graph, demands, routes)
        util = utilization(graph, loads)
        measured = evaluate(graph, demands, routes, util, loads)
        measured['route_changes'], measured['route_reversals'] = route_events(older, previous, routes)
        measured['distinct_route_reversals'] = distinct_reversals(memory, routes)
        frames.append(dict(step=t, metrics=measured,
            links=[dict(id=f'{k[0]}-{k[1]}', load=loads[k], utilization=util[k]) for k in loads],
            flows=[dict(id=i, source=s, target=d, rate=r, path=routes[i],
                        changed=previous is not None and routes[i]!=previous[i]) for i,(s,d,r) in enumerate(demands)]))
        older, previous = previous, routes
        observed = {k:ema_value(None if previous_ema is None else previous_ema[k], u, alpha) for k,u in util.items()}
        if method!='static' and t+1<len(traffic) and t%interval==0:
            if 'sequential' in features or 'projection' in features:
                routes,_=whatif_update(graph, demands, routes.copy(), loads.copy(), previous_ema, alpha,h,rng,method=method)
            else:
                snapshot=observed if 'ema' in features else util
                if 'hysteresis' in features:
                    routes,_=smooth_update(graph, demands, routes.copy(), snapshot,h)
                else:
                    routes,_=naive_update(graph, demands, routes,snapshot)
        previous_ema=observed
    return frames


def aggregate(frames):
    m=[f['metrics'] for f in frames]
    return dict(delay=mean_defined([r['avg_delay_ms'] for r in m]),
                congested=mean_defined([r['congested_links_pct'] for r in m]),
                overloaded=mean_defined([r['overloaded_links_pct'] for r in m]),
                excess=mean_defined([r['excess_load_mbps'] for r in m]),
                changes=sum(r['route_changes'] for r in m))


def run(scenario, seed, scale, noise, steps, methods, alpha=.3, h=.1, interval=1):
    graph, base, traffic, wid, case=workload(scenario,seed,scale,noise,steps)
    network=dict(nodes=list(graph), edges=[dict(id=f'{link_key(a,b)[0]}-{link_key(a,b)[1]}',source=a,target=b,**data) for a,b,data in graph.edges(data=True)])
    results={}
    for code in methods:
        frames=trace(graph, traffic, CODES[code], alpha,h,case['order_seed'],interval)
        results[code]=dict(frames=frames,summary=aggregate(frames))
    return dict(scenario=scenario, seed=seed, scale=scale, noise=noise, steps=steps, alpha=alpha,h=h,interval=interval,
                workload_id=wid, network=network, methods=results)
