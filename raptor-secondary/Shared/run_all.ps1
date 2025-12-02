param(
    [string]$RootDir = (Split-Path -Parent $MyInvocation.MyCommand.Path)
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $RootDir
$legacyDir = Resolve-Path (Join-Path $projectRoot '..\issue_project')
$postDir = $projectRoot
$resultsDir = Join-Path $RootDir 'results'; New-Item -ItemType Directory -Force -Path $resultsDir | Out-Null

function Run-Legacy {
    Write-Host "Running legacy tests..."
    Push-Location $legacyDir
    if (-not (Test-Path '.venv')) { python -m venv .venv }
    & .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt | Out-Null
    $start = Get-Date
    $code = 0
    try {
        python -m pytest -q
        $code = $LASTEXITCODE
    } catch { $code = $LASTEXITCODE }
    $end = Get-Date
    $res = @{ passed = ($code -eq 0); exit_code = $code; duration_sec = ($end - $start).TotalSeconds }
    $res | ConvertTo-Json | Set-Content (Join-Path $resultsDir 'results_pre.json')
    Pop-Location
}

function Run-Post {
    Write-Host "Running post-change tests..."
    Push-Location $postDir
    ./run_tests.ps1
    Copy-Item (Join-Path $postDir 'results/results_post.json') -Destination (Join-Path $resultsDir 'results_post.json') -Force
    if (Test-Path (Join-Path $postDir 'logs/log_post.txt')) {
        Copy-Item (Join-Path $postDir 'logs/log_post.txt') -Destination (Join-Path $resultsDir 'log_post.txt') -Force
    }
    Pop-Location
}

function Aggregate {
    $agg = @{}
    $prePath = Join-Path $resultsDir 'results_pre.json'
    $postPath = Join-Path $resultsDir 'results_post.json'
    if (Test-Path $prePath) { $agg.legacy = Get-Content $prePath | ConvertFrom-Json }
    if (Test-Path $postPath) { $agg.post = Get-Content $postPath | ConvertFrom-Json }
    $agg | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $resultsDir 'aggregated_metrics.json')
    $agg | ConvertTo-Json -Depth 4
}

Run-Legacy
Run-Post
Aggregate
