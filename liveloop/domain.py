from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum
from uuid import uuid4

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

class SessionState(str, Enum):
    DRAFT="DRAFT"; PREFLIGHT="PREFLIGHT"; READY="READY"; STARTING="STARTING"
    LIVE="LIVE"; DEGRADED="DEGRADED"; PAUSED="PAUSED"; STOPPING="STOPPING"
    COMPLETED="COMPLETED"; FAILED="FAILED"

class Priority(IntEnum):
    LOW=10; NORMAL=20; HIGH=30; CRITICAL=40

@dataclass(slots=True)
class GiftEvent:
    gift_name: str
    sender: str = "viewer"
    quantity: int = 1
    event_id: str = field(default_factory=lambda: str(uuid4()))
    received_at: str = field(default_factory=utc_now)

@dataclass(slots=True)
class GameCommand:
    action: str
    intensity: int = 1
    priority: Priority = Priority.NORMAL
    source_event_id: str = ""

@dataclass(slots=True)
class HealthStatus:
    component: str
    healthy: bool
    message: str
    checked_at: str = field(default_factory=utc_now)

