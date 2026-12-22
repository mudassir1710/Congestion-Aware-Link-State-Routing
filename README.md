# Congestion-Aware Link-State Routing
## Dijkstra with Smoothed Dynamic Link Weights and Hysteresis

Mudassir Azam · BESE-16B · CMS 542023 · EE-353 Computer Networks · NUST SEECS

When many flows leave a busy link at once, they can overload the same detour and then switch back. This project asks whether a routing decision improves when it accounts for the traffic a move would add and lets later flows see earlier moves.

The Python simulator compares nine routing rules on matched synthetic workloads. At twice the base demand with ±30% fluctuations, fixed C2 reduced mean **estimated delay** from 131.99 ms to 58.94 ms relative to static routing. A simpler variant performed better in the ablation study.

[RouteFlow web simulator](#routeflow-web-simulator) · [Quick demonstration](#live-demonstration) · [Results](#main-results) · [Experiment design](docs/EXPERIMENTS.md) · [Technical guide](docs/TECHNICAL_GUIDE.md) · [Reproduction guide](docs/REPRODUCIBILITY.md)

## Routing methods

Every flow starts on a minimum propagation-delay path. At each step the simulator measures the current assignment before choosing paths for the next step. Each undirected link shares capacity across both directions.

| Rule | How it selects a route |
|---|---|
| A · Static | Runs Dijkstra once with fixed propagation delays and keeps those routes. |
| B · Naive dynamic | Recalculates costs from instantaneous utilization. All flows choose from the same snapshot. |
| C1 · Smoothed | Applies an exponential moving average (EMA) to measured utilization. Hysteresis keeps the incumbent unless the candidate reduces cost by more than 10%. |
| C2 · Sequential projection | Evaluates the load if the selected flow used each candidate link, counting the flow once. After an accepted move it updates working loads for the next flow. Historical EMA stays fixed during the round. |

Dynamic routing uses link weight `delay / (1 - min(utilization, 0.95))`. The fixed settings use α = 0.3 for the newest observation, margin h = 0.10 and update interval K = 1. Sequential methods use a seeded shuffle independent of traffic noise.

The [ablation design](configs/README.md) includes **E** (EMA only), **H** (margin only), **S** (sequential C1 without projection), **P** (parallel C1 with projection) and **W** (sequential projection without EMA or margin). B, E and W adopt Dijkstra's tie choice. Methods with a margin retain equal-cost incumbents.

## RouteFlow web simulator

RouteFlow compares A, B, C1, C2 and W on the same seeded traffic. The [FastAPI backend](backend/) calls the original routing functions and returns per-step paths, link loads and metrics. The [Vite frontend](frontend/) displays one live workload. The **Research** tab shows archived ten-seed E02 results. Running the web simulator does not write to `results/`.

### Run locally

Use Python 3.12 or a compatible interpreter and Node.js 22.12 or newer. Open two PowerShell terminals in the repository root. Keep the web environment separate from the study environment.

**Terminal 1** runs the API. Create the environment and install dependencies on first use. The tests include a comparison against the original simulator.

```powershell
py -3.12 -m venv .venv-web
$webpy = '.\.venv-web\Scripts\python.exe'
& $webpy -m pip install -r backend/requirements.txt httpx
& $webpy -B -m unittest backend.test_trace -v
& $webpy -B -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2** runs the frontend. Leave `VITE_API_URL` unset locally so Vite proxies API requests to port 8000.

```powershell
cd frontend
npm ci
npm run dev
```

Open [RouteFlow](http://127.0.0.1:5173) and check [API health](http://127.0.0.1:8000/health). To check the production build, run `npm run build` in `frontend/`. Stop each server with Ctrl+C.

1. Start with **Reference network**, seed 101, 2× demand and ±30% noise. Compare A and C2, advance to step 2 and inspect F3 to see the paths diverge.
2. Hover over a link to check load, capacity and base delay. Use **Play**, the timeline and the method selectors to compare changes. After editing traffic or advanced settings, click **Run simulation**.
3. Choose **Unavoidable bottleneck** at 1× demand and zero noise. All five methods should show 100% overloaded link-time, 200 ms estimated delay and zero route changes.

### Deploy RouteFlow

1. On Railway, connect this repository's `main` branch at the repository root. The [Dockerfile](Dockerfile) starts Uvicorn on Railway's `PORT`. [railway.json](railway.json) sets the health check to `/health`. Generate a public HTTPS domain and check that `/health` returns `"status": "ok"`.
2. On Vercel, import the same branch with root directory `frontend` and framework Vite. [vercel.json](frontend/vercel.json) builds with `npm run build` and serves `dist`. Set production `VITE_API_URL` to the Railway HTTPS origin without `/api`. Deploy again after changing this build-time value. Values prefixed with `VITE_` are public.
3. Set Railway's `FRONTEND_ORIGIN` to the exact Vercel production origin, including `https://` and no path. Apply the changes and redeploy the API. Reopen the production frontend and repeat both checks above. If **API error** appears, verify the two origins and the health endpoint, then choose **Retry**.

The API accepts bounded requests and has no authentication or rate limiter. Review hosting limits before sharing the demo. No database is required.

## Quick start for the demo

In PowerShell, open the project folder and use Python 3.12 with the following commands. This setup covers the tests and live demos. The original study environment is documented below.

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install networkx==3.7 matplotlib==3.10.8 numpy==2.3.5 pillow==13.0.0
& $py -B -m unittest discover -s tests
& $py -B presentation/demo/live_demo.py
```

Look for MATCH and open the printed chart path. For the single-link control, add `--family E09` to the final command.

## Requirements and installation

The tested environment uses 64-bit Python 3.15.2 on Windows 11 and PowerShell. [requirements.txt](requirements.txt) pins 12 packages including NetworkX 3.7, Matplotlib 3.11.2, NumPy 2.5.5 and Pillow 13.0.0. Installation requires internet access or a compatible wheel cache. Simulations, verification and demonstrations run offline.

Open PowerShell in the project root containing `run_campaign.py`. Use a short writable path. Create the environment once in a clean copy. If a compatible environment already exists, skip creation and installation.

```powershell
$ErrorActionPreference = 'Stop'
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Environment creation failed' }
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
& $py -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed' }
```

Start each shell session with the following block. It prefers the local environment and otherwise uses Python on PATH. All commands below use the same interpreter.

```powershell
$py = if (Test-Path '.\.venv\Scripts\python.exe') { '.\.venv\Scripts\python.exe' } else { 'python' }
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MPLBACKEND = 'Agg'
& $py -B -c "import sys, networkx, matplotlib, numpy, PIL, simulate; print(sys.version.split()[0], networkx.__version__, matplotlib.__version__, numpy.__version__, PIL.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Check the interpreter and installed packages' }
```

Expected versions are `3.15.2 3.7 3.11.2 2.5.5 13.0.0`. Activation is optional. The Agg backend saves graphs without opening a window.

## Live demonstration

Run the matched E02 comparison and the single-link E09 control. Each command executes new simulations and checks non-timing run fields and all steps against the primary archive.

```powershell
& $py -B presentation/demo/live_demo.py
if ($LASTEXITCODE -ne 0) { throw 'E02 failed' }
& $py -B presentation/demo/live_demo.py --family E09
if ($LASTEXITCODE -ne 0) { throw 'E09 failed' }
```

Each command should print **MATCH** for 40 runs and 4,000 steps. Open the printed `comparison.png` and `summary.csv` paths in the new folder under `results/demo/`. The graph shows estimated delay on the left and overloaded link-time on the right. E02 also copies the saved topology diagram for reference. The comparison plot and table use the new measurements.

E09 offers an average of 151.85 Mbps to one 100 Mbps link. With no detour, every method shows 100% overloaded link-time, 51.85 Mbps mean excess, 200 ms capped estimated delay and zero route changes.

Previously generated examples are available for offline inspection. See [E02 chart](results/demo/E02_20261221T185143Z_0b792b0019/comparison.png), [E02 table](results/demo/E02_20261221T185143Z_0b792b0019/summary.csv) and [E09 chart](results/demo/E09_20261221T185145Z_0c323530ce/comparison.png). A saved example does not verify a new run.

## Tests and simulations

```powershell
& $py -B -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
& $py -B run_campaign.py --config configs/smoke_config.json --family E09
if ($LASTEXITCODE -ne 0) { throw 'Control failed' }
& $py -B run_campaign.py --config configs/smoke_config.json
if ($LASTEXITCODE -ne 0) { throw 'Smoke experiments failed' }
```

Expect 71 passing tests, four runs in the short control and 114 runs in the full smoke suite. Smoke runs use 12 steps. The runner creates a unique directory under `results/corrected/` with the configuration, plan and family outputs. Each family contains `workloads.jsonl`, `runs.csv` and `steps.csv`. Successful completion produces `manifest.json`.

Use `--plan` to inspect the formal designs without running them. Use `--family` to restrict a campaign. Formal execution requires `--execute`. The `--secondary` option applies previously selected parameters.

```powershell
& $py -B run_campaign.py --config configs/tuning_config.json --plan
& $py -B run_campaign.py --config configs/evaluation_config.json --plan
& $py -B run_campaign.py --config configs/evaluation_config.json --secondary results/corrected/phase5_20261221_225353_457/selection/selected.json --plan
```

The campaigns comprise 1,500 tuning runs, 2,100 primary runs and 240 secondary runs. The 3,840 simulations span 384,000 measured steps. Repeated workloads across methods and families do not count as independent networks.

## Main results

E02 uses a fixed graph of ten routers and 15 links. The headline comparison doubles the eight flows' base rates and applies uniform fluctuations of up to ±30%. Each rule receives the same ten traffic histories, with 100 measured steps per run. Values below are means across those ten runs.

| Method | Estimated delay (ms) | Congested link-time | Overloaded link-time | Excess (Mbps) | Changes per run |
|---|---:|---:|---:|---:|---:|
| A | 131.99 | 13.69% | 8.59% | 31.04 | 0 |
| B | 304.58 | 27.07% | 19.87% | 93.65 | 735.4 |
| C1 | 169.38 | 17.19% | 10.89% | 50.79 | 409.9 |
| C2 | 58.94 | 10.95% | 3.79% | 6.67 | 87.1 |

Congestion counts link observations strictly above 80% utilization and overload counts those above 100%. Excess adds the demand above capacity across links, then averages over time. Changes count applied path switches.

C2 reduced estimated delay by 55.34% against A, 80.65% against B and 65.20% against C1. The paired difference against A was 73.05 ms with a descriptive 95% interval of 36.58 to 109.51 ms. The congestion difference against A had an interval spanning zero.

### Ablation and tuning

Adding projection to S or sequential updates to P lowered mean delay in all six E03 conditions. W also beat fixed C2 on delay in all six, averaging 37.00 ms at the headline condition. It reversed immediately more often than C2 (20.5 versus 2.0 times per run). W also changes tie handling. The strongest evidence supports projected loads and sequential updates. Smoothing and hysteresis have conditional benefits.

The tuning grid compared 25 settings each for C1 and C2 across 30 workloads separate from evaluation. The selected C2 used α = 1 and h = 0.20, disabling temporal averaging. It reached 34.17 ms at the headline condition and improved delay in eight of twelve held-out comparisons.

[Study tables](results/corrected/phase5_20261221_225353_457/analysis.md) · [Figure index](results/corrected/phase5_20261221_225353_457/figures/index.json) · [Reading the results](docs/RESULTS_GUIDE.md)

## Reproducing the study

```powershell
& $py -B tools/study.py representative
if ($LASTEXITCODE -ne 0) { throw 'E09 digest mismatch or execution failure' }
& $py -B tools/study.py saved --replay
if ($LASTEXITCODE -ne 0) { throw 'Full reproduction failed' }
```

The first command checks a new formal E09 run. The second regenerates workloads from seeds, checks them against the saved evidence, replays all three campaigns and rebuilds statistics and figures. Inspect `run.json` and `byte_differences` in the printed output directory. Timings and graphics can vary by machine. For analysis alone use `tools/study.py saved` with the same Python interpreter. For a new independent study including tuning, follow the [full reproduction procedure](docs/REPRODUCIBILITY.md).

Keep the supplied data, campaign names and original line endings intact. For a hash failure, compare the affected file with a clean copy. Preserve the original manifests. If a run fails, use a fresh output directory for the retry.

## Project map

| Location | Responsibility |
|---|---|
| `topology.py`, `traffic.py`, `routing.py` | Graphs, demand histories, routes and link loads |
| `simulate.py`, `metrics.py`, `hotspot_metrics.py` | Route updates, measured outcomes and surge response |
| `campaign_plan.py`, `run_campaign.py`, [configs](configs/) | Scenario validation, seed pairing and campaign execution |
| `research_data.py`, `select_parameters.py` | Evidence integrity and parameter selection |
| `analyze_campaign.py`, `plot_campaign.py`, `summarize_study.py` | Tables, figures and study summary |
| `verify_campaign.py`, `check_statistics.py`, [study driver](tools/study.py) | Replay, numerical checks and reproduction |
| [Tests](tests/), [live demo](presentation/demo/live_demo.py) | Regression tests and verified demonstrations |
| `results/corrected/` | Raw campaigns, frozen selections, tables and figures |

The 12 CSV and PNG files directly under `results/` preserve milestone evidence used by the tests. The earlier scripts, including `test_graph.py`, remain at their original paths because the manifests verify their bytes. Use `run_campaign.py` for formal experiments.

## Limitations

This centralized model uses offered flow rates and a bounded delay estimate. It does not measure real packet latency, packet loss, delivered throughput or distributed OSPF convergence. At 3× demand and ±30% noise, fixed C2 overloaded 20.59% of link-time versus 19.22% for A. Static routing is competitive at low demand. Only three generated graphs per size were evaluated.

OpenAI Codex assisted with implementation, experiment execution, verification, analysis, figures, documentation and drafting.
