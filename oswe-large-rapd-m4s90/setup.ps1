$ErrorActionPreference = "Stop"
Set-Location (Split-Path $MyInvocation.MyCommand.Path -Parent)
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
