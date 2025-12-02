# Routing Service v2 - Test Runner
# Purpose: Run integration tests and generate reports

param(
    [switch]$Coverage = $false,
    [switch]$Verbose = $false
)

Write-Host "======================================" -ForegroundColor Cyan
Write-Host "Routing Service v2 - Test Suite" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

# Activate virtual environment if not already active
if (-not $env:VIRTUAL_ENV) {
    Write-Host "Activating virtual environment..." -ForegroundColor Yellow
    & ".\.venv\Scripts\Activate.ps1"
}

# Create logs and results directories
if (-not (Test-Path "logs")) {
    New-Item -ItemType Directory -Path "logs" | Out-Null
}
if (-not (Test-Path "results")) {
    New-Item -ItemType Directory -Path "results" | Out-Null
}

$timestamp = Get-Date -Format "yyyy-MM-ddTHH-mm-ss"
$logFile = "logs\test_run_$timestamp.log"
$resultFile = "results\results_post.json"

Write-Host "Starting tests..." -ForegroundColor Yellow
Write-Host "  Log file: $logFile" -ForegroundColor Gray
Write-Host "  Result file: $resultFile" -ForegroundColor Gray
Write-Host ""

# Run pytest
$pytestArgs = @(
    "tests\test_integration.py",
    "-v",
    "--tb=short"
)

if ($Coverage) {
    $pytestArgs += "--cov=src"
    $pytestArgs += "--cov-report=html"
}

if ($Verbose) {
    $pytestArgs += "-s"
}

$startTime = Get-Date

# Run tests and capture output
pytest @pytestArgs 2>&1 | Tee-Object -FilePath $logFile

$exitCode = $LASTEXITCODE
$endTime = Get-Date
$duration = ($endTime - $startTime).TotalSeconds

Write-Host ""
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "Test Run Complete" -ForegroundColor $(if ($exitCode -eq 0) { "Green" } else { "Red" })
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "  Duration: $([math]::Round($duration, 2))s" -ForegroundColor Gray
Write-Host "  Exit Code: $exitCode" -ForegroundColor $(if ($exitCode -eq 0) { "Green" } else { "Red" })
Write-Host "  Log: $logFile" -ForegroundColor Gray
Write-Host ""

# Generate summary JSON
$summary = @{
    timestamp = $timestamp
    duration_seconds = [math]::Round($duration, 2)
    exit_code = $exitCode
    status = if ($exitCode -eq 0) { "PASS" } else { "FAIL" }
    log_file = $logFile
}

$summary | ConvertTo-Json | Set-Content -Path $resultFile

if ($exitCode -eq 0) {
    Write-Host "✓ All tests passed!" -ForegroundColor Green
} else {
    Write-Host "✗ Some tests failed. Check log for details." -ForegroundColor Red
}

exit $exitCode
