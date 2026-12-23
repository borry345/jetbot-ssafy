"""AGV와의 통신 인터페이스.

구현체는 전용 QThread에서 동작한다. 다른 스레드에서는 Signal/Slot으로만 다룬다.

구현 규칙: 아래 네 메서드는 여기서는 @Slot을 붙이지 않고, **구현체에서 @Slot을 붙여** 재정의한다.
PySide6에서는 @Slot이 붙은 부모 메서드를 자식이 다시 @Slot으로 재정의하면 큐 연결이 무시되어
호출한 쪽(GUI) 스레드에서 실행된다. tests/test_mock_services.py가 이를 검사한다.
"""
from PySide6.QtCore import QObject, Signal


class AgvLink(QObject):
    state_changed = Signal(object)                # LinkState
    sensing_received = Signal(str, dict, object)  # device_id, data, device_ts(str | None)
    frame_received = Signal(bytes)                # 카메라 영상 한 장 (JPEG)
    command_result = Signal(int, bool, str)       # seq, ok, error ("" 이면 없음)

    def open(self) -> None:
        """[Slot()] 연결을 시작한다."""
        raise NotImplementedError

    def close(self) -> None:
        """[Slot()] 연결을 끝낸다. 끝나면 DISCONNECTED를 방출한다."""
        raise NotImplementedError

    def send(self, seq: int, payload: dict) -> None:
        """[Slot(int, dict)] 명령을 보내고 결과를 command_result로 알린다."""
        raise NotImplementedError

    def resend(self, seq: int, payload: dict) -> None:
        """[Slot(int, dict)] 누름 유지 중 재송신. seq는 원래 명령의 번호다. 결과를 알리지 않으며 실패하면 버린다."""
        raise NotImplementedError
