"""메인 화면. 배치는 main_window.ui(Qt Creator)에서 하고 여기서는 동작만 붙인다."""
from importlib import resources

from PySide6.QtCore import QEvent, Qt, Signal, Slot
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QMainWindow, QTableView

from agv_gui.domain.commands import CommandRegistry
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.ui.command_panel import CommandPanel
from agv_gui.ui.ui_main_window import Ui_MainWindow

ROW_HEIGHT = 28
_LINK_TEXT = {
    LinkState.DISCONNECTED: "연결 안 됨",
    LinkState.CONNECTING: "연결 중",
    LinkState.CONNECTED: "연결됨",
    LinkState.ERROR: "오류",
}


class MainWindow(QMainWindow):
    start_requested = Signal()
    stop_requested = Signal()
    command_pressed = Signal(str)
    command_released = Signal(str)
    input_interrupted = Signal()

    def __init__(self, registry: CommandRegistry, command_model, sensing_model, parent=None) -> None:
        super().__init__(parent)
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.setStyleSheet(resources.files("agv_gui.ui").joinpath("style.qss").read_text(encoding="utf-8"))
        self.setFocusPolicy(Qt.StrongFocus)

        self._panel = CommandPanel(
            registry,
            {"up": self.ui.btnUp, "down": self.ui.btnDown, "left": self.ui.btnLeft, "right": self.ui.btnRight},
            self.ui.extraCommandLayout,
            self,
        )
        self._panel.command_pressed.connect(self.command_pressed)
        self._panel.command_released.connect(self.command_released)

        self._setup_table(self.ui.tblCommand, command_model)
        self._setup_table(self.ui.tblSensing, sensing_model)
        self.ui.btnStart.clicked.connect(self._on_start_clicked)

        self._session_state = SessionState.IDLE
        self.set_session_state(SessionState.IDLE)
        self.set_link_state(LinkState.DISCONNECTED)
        self.set_cloud_state(LinkState.DISCONNECTED)

    # --- 표시 갱신 ---
    @Slot(object)
    def set_session_state(self, state) -> None:
        self._session_state = state
        idle = state is SessionState.IDLE
        self.ui.btnStart.setText("시작" if idle else "종료")
        self.ui.btnStart.setEnabled(state is not SessionState.STOPPING)
        self._restyle(self.ui.btnStart, "session", "idle" if idle else "active")
        self._panel.set_enabled(state is SessionState.RUNNING)

    @Slot(object)
    def set_link_state(self, state) -> None:
        self._show_link_state(self.ui.lblLinkState, state)

    @Slot(object)
    def set_cloud_state(self, state) -> None:
        self._show_link_state(self.ui.lblCloudState, state)

    def _show_link_state(self, label: QLabel, state: LinkState) -> None:
        label.setText(f"● {_LINK_TEXT[state]}")
        self._restyle(label, "state", state.value)

    @staticmethod
    def _restyle(widget, name: str, value: str) -> None:
        """동적 속성을 바꾸고 스타일시트를 다시 적용한다."""
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # --- 입력 ---
    def _on_start_clicked(self) -> None:
        if self._session_state is SessionState.IDLE:
            self.start_requested.emit()
        else:
            self.stop_requested.emit()

    def keyPressEvent(self, event) -> None:
        if not self._panel.handle_key_press(event):
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if not self._panel.handle_key_release(event):
            super().keyReleaseEvent(event)

    def event(self, event) -> bool:
        # 창이 포커스를 잃으면 키를 뗀 사실을 받지 못할 수 있으므로 주행을 멈추게 한다 (FR-16).
        if event.type() == QEvent.WindowDeactivate:
            self._panel.release_all()
            self.input_interrupted.emit()
        return super().event(event)

    # --- 테이블 ---
    @staticmethod
    def _setup_table(table: QTableView, model) -> None:
        table.setModel(model)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setTextElideMode(Qt.ElideNone)
        table.setWordWrap(False)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        table.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
        header = table.horizontalHeader()
        header.setFixedHeight(ROW_HEIGHT)
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        last = model.columnCount() - 1
        for column in range(last):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(last, QHeaderView.Stretch)
