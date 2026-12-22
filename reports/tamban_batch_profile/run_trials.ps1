# Run with the same CUDA-enabled interpreter used by the application.
param(
    [Parameter(Mandatory)][string]$Python,
    [string]$Options = 'transects,sam_input,nvml,surface',
    [string]$Output = (Join-Path $env:TEMP ('tamban-profile-' + [guid]::NewGuid().ToString()))
)
$ErrorActionPreference = 'Stop'
$interpreter = (Get-Command $Python -CommandType Application -ErrorAction Stop).Source
$destination = (New-Item -ItemType Directory -Path $Output -ErrorAction Stop).FullName
Write-Output "Writing paired results to $destination"
Push-Location (Join-Path $PSScriptRoot '../../Thesis/sardinella-lemuru-ml')
try {
    & $interpreter "$PSScriptRoot/baseline_modules.py"
    if ($LASTEXITCODE) { throw 'Unable to reproduce the source baseline' }
    foreach ($run in 'a1','b1','b2','a2','a3','b3','b4','a4','trace_a','trace_b') {
        $params = @("$PSScriptRoot/benchmark.py", $run, '--output', $destination, '--options', $Options)
        if ($run.StartsWith('a') -or $run -eq 'trace_a') { $params += '--baseline' }
        if ($run.StartsWith('trace_')) {
            $params += @('--detail','--modes','sample14','sample16')
        } else {
            $params += @('--modes','fixed','paced','single','dense')
        }
        Write-Output "Starting $run"
        & $interpreter @params
        if ($LASTEXITCODE) { throw "Replay $run failed" }
    }
    foreach ($scriptName in 'summarize.py','tables.py') {
        & $interpreter (Join-Path $PSScriptRoot $scriptName) --input $destination
        if ($LASTEXITCODE) { throw "Could not produce $scriptName results" }
    }
    $summary = Get-Content -LiteralPath (Join-Path $destination 'summary.json') -Raw | ConvertFrom-Json
    if (-not $summary.equivalence_gate) { throw 'Replay equivalence held. Inspect pair_differences in summary.json.' }
} finally {
    Pop-Location
}
