from __future__ import annotations

from typing import List

from domain.models import Event


class Outbox:
    def __init__(self):
        self.events: List[Event] = []

    def append(self, event: Event):
        self.events.append(event)

    def drain(self) -> List[Event]:
        events = list(self.events)
        self.events.clear()
        return events
