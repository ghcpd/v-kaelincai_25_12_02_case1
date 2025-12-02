#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export ROOT_DIR
VENV="$ROOT_DIR/.venv"
if [ ! -d "$VENV" ]; then
  python -m venv "$VENV"
fi
source "$VENV/bin/activate"
pip install -r "$ROOT_DIR/requirements.txt" >/dev/null
start=$(python - <<'PY'
import time; print(time.time())
PY
)
set +e
pytest -q
code=$?
set -e
end=$(python - <<'PY'
import time; print(time.time())
PY
)

export TEST_EXIT_CODE=$code
export TEST_START=$start
export TEST_END=$end
python - <<PY
import json, os
from pathlib import Path
code = int(os.environ.get('TEST_EXIT_CODE', '0'))
start = float(os.environ.get('TEST_START', '0'))
end = float(os.environ.get('TEST_END', '0'))
res = {"passed": code == 0, "exit_code": code, "duration_sec": end - start}
out = Path(os.environ['ROOT_DIR']) / 'results' / 'results_post.json'
out.write_text(json.dumps(res, indent=2))
print(json.dumps(res, indent=2))
PY
exit $code
