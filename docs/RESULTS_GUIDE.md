# Reading the results

Mudassir Azam · BESE-16B · CMS 542023 · EE-353

Open the [study tables](../results/corrected/phase5_20261221_225353_457/analysis.md). Every reported delay in this project is an estimate based on offered traffic. There is no packet delivery process. Numbers in the images identify the original figure files. The conference paper uses its own figure numbering.

## Trace one result to its source

1. Open [E02.csv](../results/corrected/phase5_20261221_225353_457/statistics/E02.csv). Filter scale = 2, noise = 0.3 and method = C2. The mean delay is 58.9430 ms. The comparison uses ten traffic seeds on the same fixed graph.
2. In [summary.csv](../results/corrected/phase5_20261221_225353_457/statistics/summary.csv) add family = E02 and metric = mean_delay_ms. The sample SD is 46.5835 ms. The ten seeds differ substantially.
3. In [paired.csv](../results/corrected/phase5_20261221_225353_457/statistics/paired.csv) set baseline = A and comparison = C2. The mean difference is 73.0457 ms, or 55.34% of the baseline mean. Its descriptive paired interval is 36.58 to 109.51 ms. For congestion the interval is −0.58 to 6.06 percentage points. That one spans zero.
4. In the [raw E02 runs](../results/corrected/evaluation_primary_20261221T175619Z_20967c2ad0a8453383fc42a6eaff5ead/E02/runs.csv) match methods by workload_id. For a single run, join to steps.csv by run_id and workload_id within that campaign. The same short run ID can appear in another campaign. Verify exactly 100 steps. A mean of the ten run means reproduces the headline.
5. Compare [E02T.csv](../results/corrected/phase5_20261221_225353_457/statistics/E02T.csv) separately. C1T and C2T are the frozen tuning winners. Paired results use E02T as a separate family. The unsuffixed rows there are fixed references repeated for convenience.

## Field guide

| Field | Meaning |
|---|---|
| mean_delay_ms | Within a step, average path delay weighted by reachable demand. Average defined steps within a run. Each link contributes d + 2v/(1−v) ms, v = min(u, 0.99). |
| congested_link_time_pct / overloaded_link_time_pct | 100 times the fraction of link-step pairs strictly above 0.80 or 1.00 utilization. Exactly at either boundary does not count for that threshold. |
| mean_max_util / peak_util | Average step maximum versus maximum over all link-steps. Ratios may exceed one. |
| mean_excess_load_mbps | Mean of the sum of positive load above capacity on each edge. The same flow may contribute on multiple links. |
| total_route_changes / changes_per_flow_step | Applied moves and their count divided by flows × measured steps, including the initial zero. |
| total_route_reversals / total_distinct_route_reversals | Immediate returns and returns after collapsing consecutive repeats. Unreachable states break the sequence. |
| initial_routing_ms / decision_time_ms | Initial paths versus cumulative dynamic decision cost. The latter covers the weighting, copies and route selection. It excludes common measurements, observed EMA updates, initialization and output. |
| mean_decision_ms | Decision time divided by rounds. Static has no dynamic rounds and therefore NA. |
| absolute_peak_ms in E07.csv | Mean of full-run individual maxima. worst_run_peak_ms is the single largest. peak_mean_curve_ms takes the maximum after averaging the time series. |
| reaction_steps, target_steps, recovery_steps | Means among successful runs. Always read the corresponding success count. Zero can be a real starting offset. NA is unobserved. |

The raw run column absolute_peak_ms is one run's maximum. The family table averages numeric fields. Use summary.csv for n, total, sample SD, median and range. A positive paired difference favors the comparison for lower-is-better metrics. Divide by the baseline group mean only if nonzero. The 95% paired t intervals use sample SD of differences and 2.262157 for ten pairs or 4.302653 for three graph means, divided by the square root of the pair count. They are descriptive and unadjusted.

## What can change the conclusion?

- E03 W averaged 37.00 ms versus 58.94 for C2 at the headline. W had more immediate reversals (20.5 versus 2.0), yet fewer distinct returns (41.4 versus 52.5). This challenges a universal claim for smoothing.
- In E02 at 3× and 30% noise, C2 showed more overloaded link-time than A (20.59% versus 19.22%) despite less excess. Count and severity differ.
- E07 C2 reached the strict congestion target only once in ten runs for each surge type. Static routing can recover when traffic falls without ever changing a path.
- Look at each E08 graph before the across rows. Each size summary averages three graphs. E09 is a negative control. No route adjustment can bypass its sole edge.
- Tuned C2 uses α = 1 and h = 0.20. There is no temporal averaging. It improved mean delay in eight of twelve conditions. At 2× with ±10% noise, delay rose from 46.18 to 48.28 ms.

## Archived milestone

The [historical comparison](../results/milestone_table2.csv) records 10.59 ms for C2 at steady 2× against 42.55 ms in E01. The original five seeds and 50 steps differ from ten held-out seeds and 100 steps. The final implementation also separates random streams, preserves historical EMA during moves and counts changes actually applied. Those changes cannot be disentangled by comparing the two tables. Historical CSV and PNG files stay in results/ for provenance and output-protection tests.
