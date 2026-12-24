"""Command Table과 Sensing Table이 함께 쓰는 테이블 모델 (FR-20~28).

최신 기록이 0번 행이고, 상한을 넘으면 가장 오래된 행이 사라진다.
"""
from dataclasses import replace
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from agv_gui.domain.recent_buffer import RecentBuffer
from agv_gui.domain.records import CommandRecord, CommandStatus, SensingRecord

FAILED_COLOR = "#B3261E"
_STATUS_TEXT = {
    CommandStatus.PENDING: "대기",
    CommandStatus.SENT: "전송됨",
    CommandStatus.FAILED: "실패",
}


def format_time(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def format_status(status: CommandStatus, error: str | None) -> str:
    text = _STATUS_TEXT[status]
    return f"{text}({error})" if error else text


def format_data(data: Mapping[str, Any]) -> str:
    return ", ".join(f"{name}={value}" for name, value in data.items())


class RecordTableModel(QAbstractTableModel):
    def __init__(
        self,
        headers: Sequence[str],
        to_row: Callable[[Any], Sequence[str]],
        maxlen: int = 15,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._headers = list(headers)
        self._to_row = to_row
        self._buffer: RecentBuffer = RecentBuffer(maxlen)
        self._rows: list = []  # 최신순, 화면의 행 순서와 같다

    # --- 기록 추가·갱신 ---
    def append(self, record) -> None:
        self.beginInsertRows(QModelIndex(), 0, 0)
        evicted = self._buffer.append(record)
        self._rows.insert(0, record)
        self.endInsertRows()
        if evicted:
            last = len(self._rows) - 1
            self.beginRemoveRows(QModelIndex(), last, last)
            self._rows.pop()
            self.endRemoveRows()

    def update(self, seq: int, status: CommandStatus, error: str | None = None) -> bool:
        """번호가 seq인 행의 결과를 바꾼다. 그 행이 (더 이상) 없으면 False."""
        for row, old in enumerate(self._rows):
            if old.seq == seq:
                new = replace(old, status=status, error=error)
                self._buffer.replace(old, new)
                self._rows[row] = new
                self.dataChanged.emit(self.index(row, 0), self.index(row, len(self._headers) - 1))
                return True
        return False

    def record_at(self, row: int):
        return self._rows[row]

    # --- QAbstractTableModel ---
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._headers)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self._headers[section]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        record = self._rows[index.row()]
        if role == Qt.DisplayRole:
            return self._to_row(record)[index.column()]
        if role == Qt.TextAlignmentRole and index.column() == 0:
            return int(Qt.AlignCenter)
        if role == Qt.ForegroundRole and getattr(record, "status", None) is CommandStatus.FAILED:
            return QColor(FAILED_COLOR)
        return None


def _command_row(record: CommandRecord) -> list[str]:
    return [str(record.seq), format_time(record.timestamp), record.label, format_status(record.status, record.error)]


def _sensing_row(record: SensingRecord) -> list[str]:
    return [str(record.seq), format_time(record.received_at), record.device_id, format_data(record.data)]


def command_table_model(maxlen: int = 15) -> RecordTableModel:
    return RecordTableModel(["번호", "시간", "명령", "결과"], _command_row, maxlen)


def sensing_table_model(maxlen: int = 15) -> RecordTableModel:
    return RecordTableModel(["번호", "시간", "장치", "데이터"], _sensing_row, maxlen)
