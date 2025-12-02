from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict

LOG_PATH = Path(__file__).resolve().parents[1] / "logs" / "log_post.txt"


SENSITIVE_KEYS = {"customer_name", "customer_email", "phone"}


def mask_sensitive(data: Dict[str, Any]) -> Dict[str, Any]:
    masked = {}
    for k, v in data.items():
        if k in SENSITIVE_KEYS and isinstance(v, str):
            masked[k] = v[:1] + "***" if v else "***"
        else:
            masked[k] = v
    return masked


def get_logger() -> logging.Logger:
    logger = logging.getLogger("structured")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(LOG_PATH, mode="w", encoding="utf-8")
    formatter = logging.Formatter("%(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def reset_logger() -> None:
    logger = logging.getLogger("structured")
    for h in list(logger.handlers):
        try:
            h.close()
        except Exception:
            pass
        logger.removeHandler(h)
    logging.shutdown()


def log_event(event: Dict[str, Any]) -> None:
    """Log a JSON event with masking."""
    logger = get_logger()
    safe_event = mask_sensitive(event)
    logger.info(json.dumps(safe_event))
