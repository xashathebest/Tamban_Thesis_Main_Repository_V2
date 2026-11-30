[CmdletBinding()]
param([int]$Port = 8001)

$ErrorActionPreference = 'Stop'
$candidates = @(
    (Join-Path $PSScriptRoot '.venv\Scripts\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Python\bin\python.exe')
)
$annotationPython = $candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $annotationPython) { throw 'Install project requirements in .venv before starting annotations.' }
$env:FISH_ANNOTATION_PORT = "$Port"
Push-Location $PSScriptRoot
try {
    Write-Host "Annotation review: http://127.0.0.1:$Port/annotations"
    & $annotationPython -m src.annotation
    if ($LASTEXITCODE -ne 0) { throw 'The annotation server stopped with an error.' }
} finally { Pop-Location }
