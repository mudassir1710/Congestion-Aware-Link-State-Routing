# How the simulator makes a routing decision

Mudassir Azam · BESE-16B · CMS 542023 · EE-353

Start with one offered flow. Its identity is its position in a list. It can change rate and path while keeping the same source and destination. A path is a list of routers. The simulator has no packets, ACKs, queues or physical clock for traffic. One step is one observation of all flows.

## Follow a step through the code

1. [topology.py](../topology.py) builds an undirected NetworkX graph. `build_topology` gives the ten-router reference network below. `build_large_topology` generates a connected Watts–Strogatz graph (initial neighborhood 4, rewiring probability 0.3). Each generated edge has 50 or 100 Mbps capacity and 2, 3 or 4 ms propagation delay.
2. [traffic.py](../traffic.py) uses `generate_demands` to sample two distinct nodes per flow. Ordinary workloads draw uniform rates of 5–20 Mbps, rounded to a tenth. The E09 bridge control uses two 60–90 Mbps flows. Endpoint pairs may recur. The localized E07 case fixes three endpoint pairs after sampling. `generate_traffic_history` scales demand, applies any surge and multiplies by an independent uniform factor in [1−noise, 1+noise]. A supplied history already contains final rates and takes precedence.
3. [routing.py](../routing.py) validates edge properties and uses `static_routes` to obtain minimum propagation paths. `link_key` gives the same key for either direction. `compute_loads` adds each reachable flow's full rate on every traversed edge. `utilization` divides by capacity without clipping. Unreachable paths remain absent and contribute to separate unreachable counters.
4. [simulate.py](../simulate.py) starts every method from the same static routes. `simulate` measures the current assignment before asking for the next assignment. It advances the observed EMA every step. On eligible steps only, it calls the update rule with copies where needed. At step 99 there is no successor, so no decision is made. Distinct random generators control demand fluctuations and sequential order.
5. [metrics.py](../metrics.py) computes `evaluate` and `link_delay` from current loads, calls `route_events` and `distinct_reversals` on measured paths, and reduces the history with `summarize`. `SimulationHistory` stores initialization and round timers outside the measurement dictionaries. [hotspot_metrics.py](../hotspot_metrics.py) uses `summarize_hotspot` to compute phase means, peaks, reactions and persistent recovery windows.
6. Repeat with the next offered rates. A route selected at step t can first contribute a change at t+1. Changing the path during a decision never revises the recorded observation at t.

![Reference network with delay labels and capacity legend](../results/corrected/phase5_20261221_225353_457/figures/essential/01_reference.png)

The direct outer link connects 7 and 8. Both directions share its 50 Mbps capacity.

## How the update functions differ

| Method | Registry key | What a decision sees | Acceptance |
|---|---|---|---|
| A | static | Initial propagation only | Hold |
| B | naive | Single instantaneous snapshot | Dijkstra choice |
| E | ema_only | Single observed EMA | Dijkstra choice |
| H | hysteresis_only | Single instantaneous snapshot | Strict margin |
| C1 | smooth | Single observed EMA | Strict margin |
| S | sequential_smooth | Revised loads with historical EMA, no projection | Strict margin |
| P | parallel_projection | Project own rate against unchanged loads with historical EMA | Strict margin |
| W | sequential_projection | Project own rate against revised loads, no EMA | Dijkstra choice |
| C2 | whatif | Project own rate against revised loads with historical EMA | Strict margin |

`naive_update` handles B and E. `smooth_update` handles H and C1. The feature registry controls the shared `whatif_update` for S, P, W and C2. Sequential rules shuffle the indices every decision round. P leaves the snapshot fixed. NetworkX may choose another path on an equal score. Methods with a margin require a strictly cheaper candidate even when h is zero.

The measured EMA starts at utilization. Thereafter `ema_value` computes (1−α) × prior + α × new sample. For C1 the new sample is measured utilization. For C2 the sample is an edge's utilization if the selected flow used that edge. Both computations use the prior step's observed EMA. Only the observed EMA survives to the next step.

## Worked example of one C2 decision

This is an illustration with a synthetic four-router graph. It is separate from the recorded experiment. Source 0 can reach 3 through 1 or 2. Each branch has two edges with capacity 100 Mbps each. The upper edges each have 2 ms propagation and the lower edges 3 ms. The selected 20 Mbps flow currently follows 0 → 1 → 3. Other traffic contributes 60 Mbps on each upper edge and 20 Mbps on each lower edge. Use α = 0.3, h = 0.10 and prior EMA values 0.80 and 0.20.

| Computation per edge | Upper branch | Lower branch |
|---|---:|---:|
| Measured working load W | 80 | 20 |
| Remove flow where present | 80 − 20 = 60 | 20 − 0 = 20 |
| Project flow onto this edge | 60 + 20 = 80 | 20 + 20 = 40 |
| Divide by capacity | 0.80 | 0.40 |
| Mix with prior EMA | 0.7 × 0.80 + 0.3 × 0.80 = 0.80 | 0.7 × 0.20 + 0.3 × 0.40 = 0.26 |
| Routing cost per edge | 2 / (1 − 0.80) = 10 | 3 / (1 − 0.26) = 4.054054 |
| Path score | 20 | 8.108108 |

1. `projected_costs` gives each edge the cost it would have if used. Old edges already include the flow. Subtracting and adding it back cancels, so the code retains W there. Elsewhere it uses W + rate. Only edges on a path enter its sum.
2. Dijkstra finds 0 → 2 → 3. Its score 8.108108 is strictly below (1 − 0.10) × 20 = 18. Accept. A score of exactly 18 would be rejected.
3. `apply_move` subtracts 20 on old-only edges and adds 20 on new-only edges. The result is 60 Mbps upper and 40 lower. Shared edges would be unchanged. `remove_flow` tolerates only tiny floating-point residue.
4. The next sequential flow sees 60 and 40. A parallel rule still sees 80 and 20. Neither revises the historical EMA. The moved path becomes observable at the next step, when demand may also have changed.

For comparison, the measured upper-edge delay at utilization 0.8 is 2 + 2 × 0.8 / (1 − 0.8) = 10 ms. The routing score and delay estimate happen to match on this edge. At utilization 0.4 on a 3 ms edge the instantaneous routing score is 5 and the estimated delay is 4.333 ms. They have different formulas and different caps (0.95 versus 0.99).

## From configuration to figures

- [campaign_plan.py](../campaign_plan.py) validates the method registry and the allowed design. `plan` enumerates cases with a list of settings per workload. `counts` totals the runs. [run_campaign.py](../run_campaign.py) builds a workload before any routing method, simulates each setting with the same realized history, writes a family at a time and seals the manifest at completion.
- [research_data.py](../research_data.py) checks digests, rejects nonfinite numeric input, maps NA to missing and creates exclusive outputs. [select_parameters.py](../select_parameters.py) checks grid completeness, computes tied ranks and writes the original selection records. [analyze_campaign.py](../analyze_campaign.py) groups by experiment and condition, pairs by workload and treats three graph means as three observations.
- [plot_campaign.py](../plot_campaign.py) verifies source tables, draws Matplotlib figures and records numeric artist coordinates. [summarize_study.py](../summarize_study.py) produces rounded reading tables. [verify_campaign.py](../verify_campaign.py) replays via the implementation and reconstructs measured path events. [check_statistics.py](../check_statistics.py) independently checks ranks, selected headline statistics and plotted values.
- [tools/study.py](../tools/study.py) allocates a new folder, records the environment and invokes the existing modules. [experiment_output.py](../experiment_output.py) protects the legacy scripts' historical output paths. The exploratory root scripts and test_graph.py are separate from the formal experiment driver and tests/ suite.
