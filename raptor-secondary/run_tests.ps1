param(
    [string]$RootDir = (Split-Path -Parent $MyInvocation.MyCommand.Path)
)
$ErrorActionPreference = 'Stop'
$venv = Join-Path $RootDir '.venv'
if (-not (Test-Path $venv)) {
    python -m venv $venv
}
$activate = Join-Path (Join-Path $venv 'Scripts') 'Activate.ps1'
& $activate
python -m pip install -r (Join-Path $RootDir 'requirements.txt') | Out-Null
$start = Get-Date
$code = 0
try {
    python -m pytest -q
    $code = $LASTEXITCODE
} catch {
    $code = $LASTEXITCODE
}
$end = Get-Date
$result = @{ 
    passed = ($code -eq 0); 
    exit_code = $code; 
    duration_sec = ($end - $start).TotalSeconds 
}
$resultPath = Join-Path (Join-Path $RootDir 'results') 'results_post.json'
$result | ConvertTo-Json | Set-Content -Path $resultPath
$result | ConvertTo-Json
if ($code -ne 0) { exit $code }
