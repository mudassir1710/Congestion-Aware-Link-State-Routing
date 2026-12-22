# Paired experiment runner

From the project root, use these commands for development and inspection.

```powershell
python run_campaign.py --config configs/smoke_config.json
python run_ablation.py --smoke
python run_campaign.py --config configs/evaluation_config.json --plan
python run_campaign.py --config configs/tuning_config.json --plan
```

The first command runs all nine smoke families. The shortcut runs E03 only.
The two plans check declarations and count runs without generating traffic.
Use `--family E07`, for example, to restrict a plan to one family. Formal
execution requires the separate `--execute` option and belongs to Phase 5.
The optional secondary E02 comparison accepts `--secondary PATH`, a JSON
object mapping both C1 and C2 to their frozen numeric alpha and h values
from the common grid. The primary settings stay unchanged.

## Decision rules

| ID | Method | Input to Dijkstra | Acceptance |
|---|---|---|---|
| A | static | Propagation delay once | Keep initial route |
| B | naive | Measured utilization | Adopt Dijkstra path |
| E | ema_only | Observed EMA | Adopt Dijkstra path |
| H | hysteresis_only | Measured utilization | Strict margin |
| C1 | smooth | Observed EMA | Strict margin |
| S | sequential_smooth | Working utilization with previous EMA | Strict margin |
| P | parallel_projection | Projected utilization from frozen loads with previous EMA | Strict margin |
| W | sequential_projection | Instantaneous projected working utilization | Adopt Dijkstra path |
| C2 | whatif | Projected working utilization with previous EMA | Strict margin |

B, E and W accept the path returned by NetworkX, including a different
equal-cost path. Ties can depend on adjacency order. H, C1, S, P and C2
require new cost < (1 - h) times incumbent cost, including at h = 0.
S, W and C2 process a common seeded shuffle, committing only old-only and
new-only edge contributions after accepted moves. P applies choices together.
Only measured utilization enters the historical EMA. Previous EMA remains
frozen during a decision round. The first round uses the applicable
utilization directly. All dynamic weights cap their cost input at 0.95.

Applied changes compare adjacent measured routes and exclude initial assignment.
Normalized changes divide total changes by configured flows times measured steps.
Immediate reversals require A-B-A in adjacent measurements. Distinct reversals
collapse successive identical paths first, so A-A-B-B-A also counts once.
A missing path interrupts both reversal sequences.

## Configuration and pairing

Defaults apply unless a family explicitly sweeps a parameter. Each stream row
pairs a base seed with its own noise and shuffle seeds. Topology seeds are
independent. The smoke replicate is 501. Tuning uses 1–5 and evaluation 101–110.
The checked-in streams use offsets of 1000 for noise, 2000 for routing and
3000 for the first three topology realizations. Fixed graphs need no seed.
Main settings are 100 measured steps, alpha 0.3, h 0.10 and interval 1.
The smoke profile uses 12 steps and a shorter surge.

E01 is steady and E02 noisy. E03 compares all nine methods. E04–E06 vary
one routing parameter at a time. T01 crosses the common alpha and margin
grids for both C1 and C2. Changing routing parameters never resamples the
workload within a group.

E07 triples the first three rates before noise. Random mode uses the seeded
flows. Localized mode retains their rates and sets sources 0, 1, 2 and
destination 9, verifying shared initial link 6–9. These are different
endpoint distributions. Reaction counts steps from onset to the first
applied change from a decision during the surge. The target requires at most
10% congested links for two consecutive surge measurements. Recovery requires
delay at most 110% of the run's pre-surge mean for two consecutive post-surge
measurements. Offsets use the first qualifying step. Missing outcomes are NA.

E08 includes the original 10-router graph and three connected Watts–Strogatz
realizations per size (10, 20, 30). Generated graphs have mean degree 4,
rewiring probability 0.3 and the existing capacity/delay distributions.
The original graph has mean degree 3. Flows scale as 8, 16 and 24.
This measures a scaled workload, so size and aggregate demand change together.
E09 offers two seeded 60–90 Mbps demands on a single 100 Mbps shared link.

## Evidence

Each campaign has a new directory below results/corrected. Keep config.json,
plan.json and manifest.json with the experiment folders. An absent final
manifest indicates an incomplete campaign. Smoke data is development evidence.

* workloads.jsonl contains graph edges, neighbor order, initial paths, base
  demands, affected indices and complete offered traffic vectors in Mbps.
* runs.csv has one unrounded summary per run, including all routing parameters,
  identifiers, seeds, topology dimensions and timing in milliseconds.
* steps.csv joins to runs.csv by run_id within the campaign. Step indices
  start at zero. decision_round marks the decision after this measurement.
* workload_key identifies a planned traffic scenario. workload_id hashes the
  actual graph, neighbor order and traffic, independent of the routing method.
  A workload can recur across families. Do not treat repetitions as new seeds.
* NA marks unavailable values, including an unreached hotspot target. JSON
  uses null. Utilization fields are ratios. Link-time fields are percentages.
  Delay estimates cover reachable offered demand. Excess Mbps sums overload
  across links and can count the same flow on multiple links.
* Artifact hashes cover the original output bytes. The separate algorithm
  digest excludes all listed clock fields because elapsed times vary.
