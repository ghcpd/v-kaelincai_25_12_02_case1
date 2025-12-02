from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from datetime import datetime


class AppointmentStatus(str, Enum):
    INIT = "init"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Appointment:
    id: str
    user_id: str
    slot: str
    status: AppointmentStatus = AppointmentStatus.INIT
    created_at: datetime = field(default_factory=datetime.utcnow)
    attempts: int = 0
    request_id: Optional[str] = None

