"""센싱 데이터를 클라우드로 보내는 인터페이스.

구현체는 전용 QThread에서 동작한다. 다른 스레드에서는 Signal/Slot으로만 다룬다.
"""
from PySide6.QtCore import QObject, Signal, Slot


class CloudUploader(QObject):
    state_changed = Signal(object)  # LinkState
    upload_failed = Signal(str)     # 실패 이유

    @Slot()
    def open(self) -> None:
        raise NotImplementedError

    @Slot()
    def close(self) -> None:
        """끝낸다. 끝나면 DISCONNECTED를 방출한다."""
        raise NotImplementedError

    @Slot(object)
    def upload(self, record) -> None:
        """SensingRecord 1건을 업로드한다."""
        raise NotImplementedError
