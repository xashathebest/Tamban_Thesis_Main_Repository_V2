[CmdletBinding()]
param(
    [switch]$IsolatedDevice,
    [string]$PythonPath,
    [ValidateRange(1, 65535)][int]$Port
)

if (-not $PSBoundParameters.ContainsKey('Port') -and -not $env:FISH_CAPTURE_PORT) {
    $PSBoundParameters['Port'] = 8001
}
& (Join-Path $PSScriptRoot '..\run_capture.ps1') @PSBoundParameters
