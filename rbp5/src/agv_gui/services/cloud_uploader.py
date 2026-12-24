"""센싱 데이터를 클라우드로 보내는 인터페이스.

구현체는 전용 QThread에서 동작한다. 다른 스레드에서는 Signal/Slot으로만 다룬다.

구현 규칙: 아래 세 메서드는 여기서는 @Slot을 붙이지 않고, **구현체에서 @Slot을 붙여** 재정의한다.
이유는 agv_link.py의 설명과 같다.
"""
from PySide6.QtCore import QObject, Signal


class CloudUploader(QObject):
    state_changed = Signal(object)  # LinkState
    upload_failed = Signal(str)     # 실패 이유

    def open(self) -> None:
        """[Slot()] 초기화한다."""
        raise NotImplementedError

    def close(self) -> None:
        """[Slot()] 끝낸다. 끝나면 DISCONNECTED를 방출한다."""
        raise NotImplementedError

    def upload(self, record) -> None:
        """[Slot(object)] SensingRecord 1건을 업로드한다."""
        raise NotImplementedError
