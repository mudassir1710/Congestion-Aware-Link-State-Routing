# Reproducing the evidence

Mudassir Azam · BESE-16B · CMS 542023 · EE-353

Run from the project root. Complete [README setup](../README.md) first. Check the exit code of every native command in PowerShell. These procedures work offline once the dependencies are available.

## Choose a verification level

```powershell
$ErrorActionPreference='Stop'
$py=if (Test-Path '.\.venv\Scripts\python.exe') { '.\.venv\Scripts\python.exe' } else { 'python' }
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
& $py tools/study.py representative
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
& $py tools/study.py saved
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
& $py tools/study.py saved --replay
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
```

Each line starting with & is an independent alternative. Representative generates 40 fresh E09 runs and compares their deterministic digest with the original. Saved reads the reference records and creates new statistics, figures and checks. Adding --replay also simulates every saved case and checks identities, schedules and algorithmic measurements. The replay implementation reuses the original simulator and separately counts events on the observed routes. It does not offer an independent implementation of Dijkstra.

The wrapper emits a new folder under results/corrected with environment.json, start.json, commands.txt and a completion record run.json. For a saved replay the original pre-execution hashes remain the source of historical chronology. A new environment records the current machine. Check byte_differences in run.json. Font or graphics version differences can change images. CSV disagreement fails the rebuild.

## Regenerate tables and figures explicitly

These commands create a unique output directory. They use the original frozen choices without giving a recalculation the date of the historical freeze.

```powershell
$study='results/corrected/phase5_20261221_225353_457'
$tuning='results/corrected/tuning_grid_20261221T175505Z_707b3bdcea0f4b2796ddabdb2beff329'
$primary='results/corrected/evaluation_primary_20261221T175619Z_20967c2ad0a8453383fc42a6eaff5ead'
$secondary='results/corrected/evaluation_secondary_20261221T175902Z_a084ec630a1742f4929c7c497c5f2e1e'
$out="results/corrected/tables_$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out | Out-Null
Copy-Item -LiteralPath "$study/selection" -Destination "$out/selection" -Recurse
& $py analyze_campaign.py $study $tuning $primary $secondary "$out/statistics"
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
& $py plot_campaign.py "$out/statistics" $primary "$out/figures"
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
& $py check_statistics.py $out $tuning $primary $secondary "$out/checks.json"
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
& $py summarize_study.py $out "$out/analysis.md"
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
```

The low-level summary template links to a Phase5_completion.md interpretation. For a standalone tables folder use the [results guide](RESULTS_GUIDE.md). The wrapper creates a local pointer for this link. The original study's reproduce.ps1 is retained for provenance. Where scripts are restricted, use the Python wrapper.

## New formal execution

The supported one-command recipe is

```powershell
& $py tools/study.py fresh
if ($LASTEXITCODE -ne 0) {throw 'Python command failed'}
```

This creates a separate study. It records fresh package versions, processor, platform, Python and source/configuration hashes, copies the approved protocol, calls the existing campaign executor for T01, locks the selection and checks its hash before secondary evaluation. It runs the unchanged primary plan, tuned E02, full verification, analysis, plotting and independent checks. Its final run.json binds the three original-format campaign manifests to the new study. A failed process leaves evidence in place. Without run.json the wrapper run is incomplete. Never interpret a new timing as a replacement for the original timing.

### Equivalent lower-level campaign commands

For inspecting the three underlying commands separately, the following is the manual equivalent of the execution stages. Use one approach only. These commands run all campaigns, including the same approved tuning grid. Use the wrapper above for the complete automated workflow. The manual steps below create a new environment and run manifest and stop before generating the plots. Do not substitute a saved environment.json.

```powershell
$ErrorActionPreference='Stop'
$new="results/corrected/manual_$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $new | Out-Null
Copy-Item -LiteralPath 'results/corrected/phase5_20261221_225353_457/protocol.md' -Destination $new
& $py -c "import sys, pathlib; from tools.study import environment; environment(pathlib.Path(sys.argv[1]))" $new
if ($LASTEXITCODE -ne 0) {throw 'Environment failed'}
function Invoke-StudyCampaign {
    param([string[]]$Options)
    $lines = & $py -u run_campaign.py @Options
    if ($LASTEXITCODE -ne 0) {throw 'Campaign failed'}
    $lines | ForEach-Object {Write-Host $_}
    if ($lines[-1] -notmatch '^Saved (.+)$') {throw 'No saved campaign'}
    return (Resolve-Path -Relative -LiteralPath $Matches[1])
}
$tuning=Invoke-StudyCampaign -Options @('--config','configs/tuning_config.json','--execute')
& $py select_parameters.py $tuning "$new/selection"
if ($LASTEXITCODE -ne 0) {throw 'Selection failed'}
$lock=(Get-FileHash "$new/selection/selected.json").Hash
Start-Sleep -Seconds 2
$primary=Invoke-StudyCampaign -Options @('--config','configs/evaluation_config.json','--execute')
if ((Get-FileHash "$new/selection/selected.json").Hash -ne $lock) {throw 'Changed selection'}
$secondary=Invoke-StudyCampaign -Options @('--config','configs/evaluation_config.json','--execute','--secondary',"$new/selection/selected.json")
& $py verify_campaign.py $new $tuning $primary $secondary "$new/verification.json"
if ($LASTEXITCODE -ne 0) {throw 'Verification failed'}
$manifests=foreach ($dir in $tuning,$primary,$secondary) {
    [PSCustomObject]@{folder=$dir;sha256=(Get-FileHash "$dir/manifest.json").Hash}
}
[PSCustomObject]@{campaigns=$manifests;selection=$lock;environment=(Get-FileHash "$new/environment.json").Hash} |
    ConvertTo-Json -Depth 5 | Out-File "$new/run.json" -NoClobber -Encoding utf8
```

For a manual run use $new as both $study and $out in just the last four Python calls of the table recipe. Keep the fresh campaign paths. Selection uses full precision, and the independent evidence checker expects the unique minima observed with the verified setup. Investigate differences instead of forcing a match.

## Integrity and portability

The three raw campaigns retain their original manifests. The verifier regenerates each workload, checks the graph and traffic against the saved evidence, then replays the regenerated rates. It checks the recorded source files, frozen selection, applied path changes and link measurements. Execution times vary and are excluded from deterministic comparisons.

Some source files use LF and others use CRLF. The repository's [Git attributes](../.gitattributes) preserve the original bytes for Python files, configuration JSON and research results. Keep the original filenames, including historical scripts referenced by the manifests. A source or artifact hash failure warrants comparison with an untouched checkout. Do not edit the saved hashes to force a match.

The completed saved rebuild lists file differences in `run.json`. Check this list even after a successful command. A CSV difference fails the rebuild. Font and graphics versions can affect the bytes of images or PDFs.
