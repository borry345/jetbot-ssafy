"""테이블에 표시되고 Signal로 전달되는 기록. 만든 뒤에는 바꾸지 않는다."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Mapping


class CommandStatus(Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


@dataclass(frozen=True)
class CommandRecord:
    seq: int
    timestamp: datetime
    command_id: str
    label: str
    status: CommandStatus = CommandStatus.PENDING
    error: str | None = None


@dataclass(frozen=True)
class SensingRecord:
    seq: int
    received_at: datetime
    device_id: str
    data: Mapping[str, Any]
    device_ts: str | None = None
