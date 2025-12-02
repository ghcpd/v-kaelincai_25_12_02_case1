$ErrorActionPreference = "Stop"
Set-Location (Split-Path $MyInvocation.MyCommand.Path -Parent)
python -m pytest --json-report --json-report-file=results/results_post.json
python tests/generate_report.py
Copy-Item results\results_post.json Shared\results\results_post.json -Force
