from __future__ import annotations

from typing import List, Dict, Any
import threading


class Outbox:
    """In-memory transactional outbox stub."""

    def __init__(self):
        self._events: List[Dict[str, Any]] = []
        self._lock = threading.Lock()

    def enqueue(self, event: Dict[str, Any]) -> None:
        with self._lock:
            self._events.append(event)

    def drain(self) -> List[Dict[str, Any]]:
        with self._lock:
            events = list(self._events)
            self._events.clear()
            return events

    def peek_all(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._events)
