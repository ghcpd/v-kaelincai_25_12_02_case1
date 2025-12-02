import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
report_path = ROOT / "results" / "results_post.json"
output_path = ROOT / "Shared" / "results" / "aggregated_metrics.json"

if not report_path.exists():
    raise SystemExit(f"Report not found: {report_path}")

with report_path.open("r", encoding="utf-8") as f:
    report = json.load(f)

summary = report.get("summary", {})

metrics = {
    "tests": summary.get("total", report.get("tests", 0)),
    "passed": summary.get("passed", 0),
    "failed": summary.get("failed", 0),
    "duration": report.get("duration", 0),
    "success_rate": (summary.get("passed", 0) / summary.get("total", 1)) if summary.get("total") else 0,
}

output_path.parent.mkdir(parents=True, exist_ok=True)
with output_path.open("w", encoding="utf-8") as f:
    json.dump(metrics, f, indent=2)

print(json.dumps(metrics, indent=2))
