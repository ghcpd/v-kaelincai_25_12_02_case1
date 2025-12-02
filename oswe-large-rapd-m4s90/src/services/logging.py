from __future__ import annotations

import json
from typing import Optional
from pathlib import Path
import threading

_lock = threading.Lock()


def get_logger(log_path: Optional[str] = None):
    path = Path(log_path) if log_path else None

    def log(event: str, **kwargs):
        record = {"event": event, **kwargs}
        line = json.dumps(record)
        if path:
            with _lock:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")
        return record

    return log
