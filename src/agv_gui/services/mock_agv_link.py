"""실제 통신 없이 동작하는 가짜 AGV 링크. 개발과 테스트에 쓴다."""
from PySide6.QtCore import QThread, QTimer, Slot

from agv_gui.domain.states import LinkState
from agv_gui.services.agv_link import AgvLink

HISTORY_LIMIT = 1000  # sent / resent에 남기는 최근 건수. 며칠씩 켜 두어도 메모리가 늘지 않게 한다.


def _keep_recent(history: list, item) -> None:
    history.append(item)
    del history[:-HISTORY_LIMIT]


class MockAgvLink(AgvLink):
    def __init__(
        self,
        device_id: str = "agv01",
        sensing_interval_ms: int = 1000,
        send_delay_ms: int = 0,
        fail_sends: bool = False,
    ) -> None:
        super().__init__()
        self._device_id = device_id
        self._sensing_interval_ms = sensing_interval_ms
        self._send_delay_ms = send_delay_ms
        self._fail_sends = fail_sends
        self._connected = False
        self._tick = 0
        self._timer: QTimer | None = None
        self.sent: list[tuple[int, dict]] = []
        self.resent: list[tuple[int, dict]] = []

    @Slot()
    def open(self) -> None:
        if self._connected:
            return
        self.state_changed.emit(LinkState.CONNECTING)
        if self._timer is None:
            # 타이머는 이 객체가 사는 스레드에서 만들어야 하므로 __init__이 아닌 여기서 만든다.
            self._timer = QTimer(self)
            self._timer.setInterval(self._sensing_interval_ms)
            self._timer.timeout.connect(self._emit_sensing)
        self._connected = True
        self._timer.start()
        self.state_changed.emit(LinkState.CONNECTED)

    @Slot()
    def close(self) -> None:
        self._disconnect()

    @Slot()
    def simulate_drop(self) -> None:
        """연결이 끊긴 상황을 흉내 낸다."""
        self._disconnect()

    @Slot(int, dict)
    def send(self, seq: int, payload: dict) -> None:
        if self._send_delay_ms > 0:
            # 느린 통신을 흉내 낸다. 링크 스레드만 멈추며 GUI에는 영향이 없어야 한다.
            QThread.msleep(self._send_delay_ms)
        if not self._connected:
            self.command_result.emit(seq, False, "연결 끊김")
        elif self._fail_sends:
            self.command_result.emit(seq, False, "송신 실패")
        else:
            _keep_recent(self.sent, (seq, payload))
            self.command_result.emit(seq, True, "")

    @Slot(int, dict)
    def resend(self, seq: int, payload: dict) -> None:
        if self._connected:
            _keep_recent(self.resent, (seq, payload))

    def _disconnect(self) -> None:
        self._connected = False
        if self._timer is not None:
            self._timer.stop()
        self.state_changed.emit(LinkState.DISCONNECTED)

    def _emit_sensing(self) -> None:
        self._tick += 1
        data = {
            "battery": 100 - (self._tick - 1) % 100,
            "speed": round((self._tick % 5) * 0.1, 1),
            "mode": "remote",
            "task": "",
            "carrying": False,
            "result": "",
        }
        self.sensing_received.emit(self._device_id, data, None)
