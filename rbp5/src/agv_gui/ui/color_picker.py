"""목적지 색상 고르기. 여섯 색 중 하나가 항상 선택되어 있다."""
from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QSizePolicy, QToolButton

from agv_gui.domain.commands import COLORS

DEFAULT_COLOR = "green"
SWATCH_SIZE = QSize(22, 14)
_SWATCHES = {
    "yellow": "#F2C200", "red": "#C8322B", "green": "#2E9E5B",
    "orange": "#F08A1C", "purple": "#7E57C2", "blue": "#2F7FD1",
}


def swatch_icon(color: str | None) -> QIcon:
    """색상 견본. None이면 자리만 차지하는 투명 그림."""
    pixmap = QPixmap(SWATCH_SIZE)
    pixmap.fill(Qt.transparent)
    if color in _SWATCHES:
        painter = QPainter(pixmap)
        painter.setPen(QColor("#16242F"))
        painter.setBrush(QColor(_SWATCHES[color]))
        painter.drawRoundedRect(0, 0, SWATCH_SIZE.width() - 1, SWATCH_SIZE.height() - 1, 3, 3)
        painter.end()
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Selected)  # 목록에서 선택해도 색이 물들지 않게 한다
    return icon


class ColorPicker(QObject):
    changed = Signal()

    def __init__(self, layout: QGridLayout, columns: int, parent=None) -> None:
        super().__init__(parent)
        self._color = DEFAULT_COLOR
        self._group = QButtonGroup(self)  # 하나만 선택되게 한다
        for index, (color, name) in enumerate(COLORS.items()):
            button = QToolButton()
            button.setObjectName(f"{layout.objectName()}_{color}")
            button.setText(name)
            button.setIcon(swatch_icon(color))
            button.setIconSize(SWATCH_SIZE)
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setCheckable(True)
            button.setChecked(color == DEFAULT_COLOR)
            button.setFocusPolicy(Qt.NoFocus)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setMinimumHeight(48)
            button.clicked.connect(lambda _checked=False, value=color: self._pick(value))
            self._group.addButton(button)
            layout.addWidget(button, index // columns, index % columns)

    @property
    def color(self) -> str:
        return self._color

    def set_enabled(self, enabled: bool) -> None:
        for button in self._group.buttons():
            button.setEnabled(enabled)

    def _pick(self, color: str) -> None:
        self._color = color
        self.changed.emit()
