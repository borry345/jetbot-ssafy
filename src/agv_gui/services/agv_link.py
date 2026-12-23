"""AGV와의 통신 인터페이스.

구현체는 전용 QThread에서 동작한다. 다른 스레드에서는 Signal/Slot으로만 다룬다.
"""
from PySide6.QtCore import QObject, Signal, Slot


class AgvLink(QObject):
    state_changed = Signal(object)                # LinkState
    sensing_received = Signal(str, dict, object)  # device_id, data, device_ts(str | None)
    command_result = Signal(int, bool, str)       # seq, ok, error ("" 이면 없음)

    @Slot()
    def open(self) -> None:
        """연결을 시작한다."""
        raise NotImplementedError

    @Slot()
    def close(self) -> None:
        """연결을 끝낸다. 끝나면 DISCONNECTED를 방출한다."""
        raise NotImplementedError

    @Slot(int, dict)
    def send(self, seq: int, payload: dict) -> None:
        """명령을 보내고 결과를 command_result로 알린다."""
        raise NotImplementedError

    @Slot(dict)
    def resend(self, payload: dict) -> None:
        """누름 유지 중 재송신. 결과를 알리지 않으며 실패하면 버린다."""
        raise NotImplementedError
