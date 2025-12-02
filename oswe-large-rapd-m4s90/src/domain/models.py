from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional
import time


class AppointmentStatus(str, Enum):
    INIT = "init"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELED = "canceled"


@dataclass
class Appointment:
    appointment_id: str
    request_id: str
    idempotency_key: str
    user_id: str
    resource_id: str
    start_time: str
    end_time: str
    status: AppointmentStatus = AppointmentStatus.INIT
    external_id: Optional[str] = None
    version: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def touch(self):
        self.updated_at = time.time()
        self.version += 1


@dataclass
class Event:
    name: str
    appointment_id: str
    request_id: str
    payload: Dict[str, Any]
    ts: float = field(default_factory=time.time)
