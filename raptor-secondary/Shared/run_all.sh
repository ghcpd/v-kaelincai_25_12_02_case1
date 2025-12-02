#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd "$ROOT/.." && pwd)
LEGACY_DIR=$(cd "$PROJECT_ROOT/../issue_project" && pwd)
POST_DIR="$PROJECT_ROOT"
RESULTS_DIR="$ROOT/results"
mkdir -p "$RESULTS_DIR"

run_legacy() {
  echo "Running legacy tests..."
  pushd "$LEGACY_DIR" >/dev/null
  python -m venv .venv 2>/dev/null || true
  source .venv/bin/activate 2>/dev/null || source .venv/Scripts/activate
  pip install -r requirements.txt >/dev/null
  set +e
  start=$(python - <<'PY'
import time; print(time.time())
PY
)
  python -m pytest -q
  code=$?
  end=$(python - <<'PY'
import time; print(time.time())
PY
)
  set -e
  python - <<PY
import json
from pathlib import Path
code = {code}
start={start}; end={end}
res = {"passed": code==0, "exit_code": code, "duration_sec": end-start}
out = Path(r"$RESULTS_DIR/results_pre.json")
out.write_text(json.dumps(res, indent=2))
print(json.dumps(res, indent=2))
PY
  deactivate 2>/dev/null || true
  popd >/dev/null
}

run_post() {
  echo "Running post-change tests..."
  pushd "$POST_DIR" >/dev/null
  bash run_tests.sh
  cp "$POST_DIR/results/results_post.json" "$RESULTS_DIR/results_post.json"
  cp "$POST_DIR/logs/log_post.txt" "$RESULTS_DIR/log_post.txt" || true
  popd >/dev/null
}

aggregate() {
  python - <<'PY'
import json
from pathlib import Path
root = Path(r"$RESULTS_DIR")
pre = json.loads((root / 'results_pre.json').read_text()) if (root/'results_pre.json').exists() else {}
post = json.loads((root / 'results_post.json').read_text()) if (root/'results_post.json').exists() else {}
agg = {
  "legacy_passed": pre.get('passed'),
  "post_passed": post.get('passed'),
  "legacy_duration_sec": pre.get('duration_sec'),
  "post_duration_sec": post.get('duration_sec'),
}
(root / 'aggregated_metrics.json').write_text(json.dumps(agg, indent=2))
print(json.dumps(agg, indent=2))
PY
}

run_legacy || true
run_post
aggregate
