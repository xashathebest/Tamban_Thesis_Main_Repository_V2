[CmdletBinding()]
param([string]$PythonPath)

$ErrorActionPreference = 'Stop'
$python = if ($PythonPath) { $PythonPath } else { Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python executable '$python' was not found. Create the project .venv or pass -PythonPath with an existing environment's python.exe."
}
$python = (Resolve-Path -LiteralPath $python).Path

Push-Location $PSScriptRoot
try {
    if (-not $env:FISH_STRICT_MODEL_INTEGRITY) {
        $env:FISH_STRICT_MODEL_INTEGRITY = '1'
    }
    & $python -m src.api
    if ($LASTEXITCODE -ne 0) {
        throw "The dashboard exited with code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
