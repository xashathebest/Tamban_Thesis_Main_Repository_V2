[CmdletBinding()]
param(
    [string]$PythonPath,
    [ValidateRange(1, 65535)][int]$Port,
    [switch]$IsolatedDevice
)

$ErrorActionPreference = 'Stop'
$python = if ($PythonPath) { $PythonPath } else { Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python executable '$python' was not found. Create the project .venv or pass -PythonPath with an existing environment's python.exe."
}
$python = (Resolve-Path -LiteralPath $python).Path

$previousPort = $env:FISH_CAPTURE_PORT
$previousDevice = $env:FISH_CAPTURE_ISOLATED_DEVICE
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($PSBoundParameters.ContainsKey('Port')) {
        $env:FISH_CAPTURE_PORT = "$Port"
    }
    elseif (-not $previousPort) {
        $env:FISH_CAPTURE_PORT = '8002'
    }
    if ($IsolatedDevice) {
        # The device must be dedicated to capture rather than shared with inspection.
        $env:FISH_CAPTURE_ISOLATED_DEVICE = '1'
    }
    & $python -B -m src.api.capture_app
    if ($LASTEXITCODE -ne 0) {
        throw "Camera Capture exited with code $LASTEXITCODE."
    }
}
finally {
    $env:FISH_CAPTURE_ISOLATED_DEVICE = $previousDevice
    $env:FISH_CAPTURE_PORT = $previousPort
    Pop-Location
}
