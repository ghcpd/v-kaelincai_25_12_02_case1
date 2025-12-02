@echo off
REM Setup python venv and install requirements (Windows PowerShell friendly)
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
echo Setup complete
