[CmdletBinding()]
param()

& (Join-Path $PSScriptRoot '..\run_dashboard.ps1')
