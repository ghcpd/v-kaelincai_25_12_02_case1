#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR=$(cd "$(dirname "$0")/.." && pwd)

# Run legacy project tests (pre)
if [ -d "$ROOT_DIR/../issue_project" ]; then
  pushd "$ROOT_DIR/../issue_project" >/dev/null
  python -m pytest --maxfail=1 || true
  # Placeholder pre results
  echo '{"note": "See pytest output; json report not generated"}' > "$ROOT_DIR/Shared/results/results_pre.json"
  popd >/dev/null
fi

# Run greenfield tests (post)
pushd "$ROOT_DIR" >/dev/null
./run_tests.sh
popd >/dev/null

# Copy post results to Shared/results
cp "$ROOT_DIR/results/results_post.json" "$ROOT_DIR/Shared/results/results_post.json"
