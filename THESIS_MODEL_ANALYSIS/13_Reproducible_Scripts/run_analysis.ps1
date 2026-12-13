param([switch]$RunInference, [string]$PythonPath = 'C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe')
$ErrorActionPreference = 'Stop'
$analysisScripts = $PSScriptRoot
function Invoke-AnalysisStep([string]$Name) {
    & $PythonPath -B -u (Join-Path $analysisScripts $Name)
    if ($LASTEXITCODE -ne 0) { throw "Analysis step failed: $Name" }
}
Invoke-AnalysisStep 'audit_repository.py'
Invoke-AnalysisStep 'audit_datasets.py'
if ($RunInference) {
    Invoke-AnalysisStep 'evaluate_common_models.py'
    Invoke-AnalysisStep 'evaluate_model1.py'
}
Invoke-AnalysisStep 'supplemental_audit.py'
Invoke-AnalysisStep 'generate_analysis.py'
Invoke-AnalysisStep 'write_reports.py'
Invoke-AnalysisStep 'verify_deliverables.py'
