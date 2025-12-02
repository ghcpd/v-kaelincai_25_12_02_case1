from __future__ import annotations

import json
from pathlib import Path
from typing import List, Dict, Any, Optional


class MockCalendarClient:
    def __init__(self, script: Optional[List[Dict[str, Any]]] = None, scenario: Optional[str] = None, base_path: Optional[str] = None):
        if script is None and scenario:
            base = Path(base_path) if base_path else Path(__file__).resolve().parents[2] / "mocks" / "api" / "v2"
            with (base / f"{scenario}.json").open("r", encoding="utf-8") as f:
                script = json.load(f)
        self.script = script or []
        self.attempt = 0

    def create(self, req: Dict[str, Any]) -> Dict[str, Any]:
        self.attempt += 1
        if self.script:
            response = self.script.pop(0)
        else:
            response = {"status": "confirmed", "external_id": f"ext-{req['appointment_id']}"}
        response = dict(response)  # copy
        response.setdefault("attempt", self.attempt)
        return response
