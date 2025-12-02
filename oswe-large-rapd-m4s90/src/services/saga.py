from __future__ import annotations

from typing import Callable


class SagaOrchestrator:
    def __init__(self, reserve: Callable, confirm: Callable, compensate: Callable):
        self.reserve = reserve
        self.confirm = confirm
        self.compensate = compensate

    def run(self):
        try:
            self.reserve()
            self.confirm()
        except Exception:
            try:
                self.compensate()
            finally:
                raise
