# Experiment design and interpretation

Mudassir Azam · BESE-16B · CMS 542023 · EE-353

The [protocol](../results/corrected/phase5_20261221_225353_457/protocol.md) was frozen before tuning. The primary values are α = 0.3, h = 0.10, interval K = 1, 100 steps. The primary method group is A, B, C1 and C2. Each comparison uses identical realized traffic and graph structure. The order seed is held fixed across matched methods, with shuffling only where enabled.

| Family | Question and conditions | Runs |
|---|---|---:|
| T01 | Which of 25 α/h settings per C1 or C2 minimizes the tuning objective on 30 workloads? | 1,500 |
| E01 | Primary group at steady 0.5×, 1×, 1.5×, 2×, 2.5× and 3× load | 240 |
| E02 | Primary group on the same scales with ±10% and ±30% noise | 480 |
| E03 | All nine at 1.5×, 2× and 3×, steady or ±30% | 540 |
| E04 | C1 and C2 at five α values, 2× and ±30% | 100 |
| E05 | C1 and C2 at five margins under E04 traffic | 100 |
| E06 | B, C1 and C2 at K = 1, 2, 5 and 10 under E04 traffic | 120 |
| E07 | Primary group with random and localized surges, 1.5× and ±30% | 80 |
| E08 | Primary group on the fixed graph and nine generated graphs, 1× and ±30% | 400 |
| E09 | Primary group on a single 100 Mbps link with two 60–90 Mbps demands | 40 |
| E02 secondary | Two tuning winners on all 120 held-out E02 traces | 240 |

Primary runs total 2,100. All 3,840 runs together contain 384,000 repeated measurements. The 114-run smoke configuration uses 12 steps per run and separate seeds. Use smoke for plumbing checks only.

## Selection boundary

Pair base, noise and order seeds by position. Tuning uses 1–5, 1001–1005 and 2001–2005. Evaluation uses 101–110, 1101–1110 and 2101–2110. E08 uses 3101–3103 per generated size. A single case can appear in several families. Do not concatenate those families to increase sample size.

Cross scales 1.5, 2 and 3 with noise 0 and 0.30 and five seeds. On each workload compare all 50 candidates jointly. The two axes are α in {0.1, 0.3, 0.5, 0.7, 1.0} and h in {0, 0.05, 0.10, 0.20, 0.30}. Lower measurements rank first and ties share their average rank. Normalize by (rank − 1)/49. Weight congested link-time 30%, overload 20%, estimated delay 30% and changes per flow-step 20%. Average over workloads and select the minimum for each method. Break a tie by lower mean overload, delay, normalized changes, h and α in that order.

The original [selection evidence](../results/corrected/phase5_20261221_225353_457/selection/freeze.json) predates both evaluation runs. E04–E06 supply no further tuning. E03 comparisons B→E and H→C1 isolate smoothing for those variants. C1→P and S→C2 add projection. C1→S and P→C2 add sequential processing. Hysteresis comparisons include tie retention. W→C2 changes smoothing, margin and tie policy together.

## Stress conditions

E07 triples the first three flows for steps 30–59. The localized case fixes sources 0, 1 and 2 and destination 9. They share initial edge 6–9. They may no longer share it when demand rises. The first reaction is an applied change at steps 31–60, measured from step 30. The target requires at most 10% congested links for two consecutive surge steps. Recovery requires two post-surge steps with estimated delay at or below 110% of that run's pre-surge mean. Take the start offset from 30 or 60 as applicable. Missing events stay NA.

E08 averages ten seeds per graph before combining the three means per generated size. More routers also mean more edges, flows and offered load. E09 has no alternative path. Any applied move, zero excess or lack of overload signals a failed control.
