"""AGV 영상 표시. 받은 JPEG 한 장을 비율을 지켜 줄이거나 늘려 그린다."""
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QLabel, QSizePolicy

STALE_MS = 2000  # 이 동안 새 장이 없으면 영상이 끊긴 것으로 본다
NO_IMAGE = "영상 없음"
STREAM_OFF = "영상 꺼짐"


class CameraView(QLabel):
    def __init__(self, stale_ms: int = STALE_MS, parent=None) -> None:
        super().__init__(STREAM_OFF, parent)
        self.setObjectName("cameraView")
        self.setAlignment(Qt.AlignCenter)
        # 자리가 모자라면 버튼 대신 영상이 줄어든다.
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(1, 1)
        self._on = False
        self.image: QImage | None = None
        self._latest: bytes | None = None
        # 밀린 장이 한꺼번에 도착해도 이벤트 루프를 한 바퀴 돈 뒤 마지막 장만 푼다.
        self._decode_timer = QTimer(self)
        self._decode_timer.setSingleShot(True)
        self._decode_timer.setInterval(0)
        self._decode_timer.timeout.connect(self._decode_latest)
        self._stale_timer = QTimer(self)
        self._stale_timer.setSingleShot(True)
        self._stale_timer.setInterval(stale_ms)
        self._stale_timer.timeout.connect(self.clear_image)

    def set_on(self, on: bool) -> None:
        if on != self._on:
            self._on = on
            self.clear_image()

    def show_frame(self, jpeg: bytes) -> None:
        if not self._on:
            return  # 끄기 직전에 보낸 장이 늦게 온 것이다
        self._latest = jpeg
        if not self._decode_timer.isActive():
            self._decode_timer.start()

    def clear_image(self) -> None:
        self._latest = None
        self._decode_timer.stop()
        self._stale_timer.stop()
        self.image = None
        self.setText(NO_IMAGE if self._on else STREAM_OFF)

    def _decode_latest(self) -> None:
        jpeg, self._latest = self._latest, None
        image = QImage.fromData(jpeg, "JPEG")
        if image.isNull():
            return  # 깨진 장은 새 장으로 치지 않는다
        self.image = image
        self.setText("")
        self.update()
        self._stale_timer.start()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)  # 배경과 안내 문구
        if self.image is None:
            return
        area = self.contentsRect()
        target = QRect(area.topLeft(), self.image.size().scaled(area.size(), Qt.KeepAspectRatio))
        target.moveCenter(area.center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(target, self.image)
        painter.end()
