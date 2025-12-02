#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python -m pytest --json-report --json-report-file=results/results_post.json
python tests/generate_report.py
cp results/results_post.json Shared/results/results_post.json
