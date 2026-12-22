[CmdletBinding()]
param([string]$PythonPath)

$ErrorActionPreference = 'Stop'
$python = if ($PythonPath) { $PythonPath } elseif ($env:FISH_PYTHON_PATH) { $env:FISH_PYTHON_PATH } else { Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python executable '$python' was not found. Create the project .venv or pass -PythonPath with an existing environment's python.exe."
}
$python = (Resolve-Path -LiteralPath $python).Path

Push-Location $PSScriptRoot
try {
    if (-not $env:FISH_STRICT_MODEL_INTEGRITY) {
        $env:FISH_STRICT_MODEL_INTEGRITY = '1'
    }
    Write-Host "Launching Tamban from $PSScriptRoot using $python"
    & $python -c "import torch, sys, importlib.util as u; print('CUDA available', torch.cuda.is_available(), 'LAP located', bool(u.find_spec('lap'))); print('CPU inference selected. Set -PythonPath to a CUDA-enabled environment for the conveyor.') if not torch.cuda.is_available() else None"
    if ($LASTEXITCODE -ne 0) { throw "Cannot import PyTorch in $python." }
    & $python -m src.api
    if ($LASTEXITCODE -ne 0) {
        throw "The dashboard exited with code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
