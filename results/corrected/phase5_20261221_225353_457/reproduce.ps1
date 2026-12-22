# Run in PowerShell from the project root. No writes to the original study.
param([string]$Destination = ("results/corrected/rebuild_" + [guid]::NewGuid().ToString('N')),
      [switch]$Replay)
$ErrorActionPreference='Stop'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:MPLBACKEND='Agg'
$study='results/corrected/phase5_20261221_225353_457'
$tuning='results/corrected/tuning_grid_20261221T175505Z_707b3bdcea0f4b2796ddabdb2beff329'
$primary='results/corrected/evaluation_primary_20261221T175619Z_20967c2ad0a8453383fc42a6eaff5ead'
$secondary='results/corrected/evaluation_secondary_20261221T175902Z_a084ec630a1742f4929c7c497c5f2e1e'
function Confirm-PythonSuccess { if ($LASTEXITCODE -ne 0) {throw "Python exit $LASTEXITCODE"} }
New-Item -ItemType Directory -Path $Destination | Out-Null
python select_parameters.py $tuning "$Destination/recalculated"
Confirm-PythonSuccess
foreach ($file in 'workload_ranks.csv','candidate_scores.csv','selected.json') {
    if ((Get-FileHash "$Destination/recalculated/$file").Hash -ne (Get-FileHash "$study/selection/$file").Hash) {
        throw "Selection mismatch $file"
    }
}
# Use the original, dated evidence of the freeze for chronology.
Copy-Item -LiteralPath "$study/selection" -Destination "$Destination/selection" -Recurse
foreach ($file in 'environment.json','protocol.md','Phase5_completion.md') {
    if (Test-Path "$study/$file") { Copy-Item -LiteralPath "$study/$file" -Destination $Destination }
}
if ($Replay) {
    python -u verify_campaign.py $study $tuning $primary $secondary "$Destination/verification.json"
    Confirm-PythonSuccess
}
python analyze_campaign.py $study $tuning $primary $secondary "$Destination/statistics"
Confirm-PythonSuccess
python plot_campaign.py "$Destination/statistics" $primary "$Destination/figures"
Confirm-PythonSuccess
python check_statistics.py $Destination $tuning $primary $secondary "$Destination/checks.json"
Confirm-PythonSuccess
python summarize_study.py $Destination "$Destination/analysis.md"
Confirm-PythonSuccess
$files = Get-ChildItem -File -Recurse -LiteralPath "$study/statistics","$study/figures"
foreach ($file in $files) {
    $rel = $file.FullName.Substring((Resolve-Path $study).Path.Length+1)
    if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath (Join-Path $Destination $rel)).Hash) {
        throw "Output differs $rel. Check versions, fonts and platform."
    }
}
if ((Get-FileHash "$study/analysis.md").Hash -ne (Get-FileHash "$Destination/analysis.md").Hash) {throw 'Study table mismatch'}
"Matched all $($files.Count) statistics and figure files, candidate data and analysis.md at $Destination"
