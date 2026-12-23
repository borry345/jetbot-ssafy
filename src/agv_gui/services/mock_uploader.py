"""실제 전송 없이 받은 기록만 보관하는 가짜 업로더."""
import logging

from PySide6.QtCore import Slot

from agv_gui.domain.states import LinkState
from agv_gui.services.cloud_uploader import CloudUploader

log = logging.getLogger(__name__)
HISTORY_LIMIT = 1000  # uploaded에 남기는 최근 건수


class MockUploader(CloudUploader):
    def __init__(self) -> None:
        super().__init__()
        self.uploaded: list = []

    @Slot()
    def open(self) -> None:
        self.state_changed.emit(LinkState.CONNECTED)

    @Slot()
    def close(self) -> None:
        self.state_changed.emit(LinkState.DISCONNECTED)

    @Slot(object)
    def upload(self, record) -> None:
        self.uploaded.append(record)
        del self.uploaded[:-HISTORY_LIMIT]
        log.debug("mock upload: %s", record)
