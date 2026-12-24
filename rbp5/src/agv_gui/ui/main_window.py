"""메인 화면. 배치는 main_window.ui(Qt Creator)에서 하고 여기서는 동작만 붙인다."""
import html
from importlib import resources

from PySide6.QtCore import QEvent, Qt, Signal, Slot
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QMainWindow, QTableView

from agv_gui.domain.agv_status import AgvStatus
from agv_gui.domain.commands import STOP_ID, CommandRegistry, go_id
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.ui.camera_view import CameraView
from agv_gui.ui.color_picker import ColorPicker
from agv_gui.ui.command_panel import CommandPanel
from agv_gui.ui.prompt_panel import PromptPanel
from agv_gui.ui.ui_main_window import Ui_MainWindow
from agv_gui.ui.workflow_panel import WorkflowPanel

ROW_HEIGHT = 26
_LINK_TEXT = {
    LinkState.DISCONNECTED: "연결 안 됨",
    LinkState.CONNECTING: "연결 중",
    LinkState.CONNECTED: "연결됨",
    LinkState.ERROR: "오류",
}
_MODE_TEXT = {"remote": "원격", "auto": "자동 작업 중", "idle": "원격 꺼짐"}
_CARRYING_TEXT = {True: "실음", False: "비어 있음"}
UNKNOWN = "-"
LOCKED_NOTICE = "AGV가 작업 중입니다. 정지와 영상만 누를 수 있습니다."
IDLE_NOTICE = "AGV 화면에서 원격 켜기 필요"


class MainWindow(QMainWindow):
    start_requested = Signal()
    stop_requested = Signal()
    command_pressed = Signal(str)
    command_released = Signal(str)
    input_interrupted = Signal()
    workflow_requested = Signal(object)    # 단계 목록
    answer_requested = Signal(int, str)    # prompt_id, choice
    stream_requested = Signal(bool)        # 켜기 / 끄기

    def __init__(self, registry: CommandRegistry, command_model, sensing_model, parent=None) -> None:
        super().__init__(parent)
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.setStyleSheet(resources.files("agv_gui.ui").joinpath("style.qss").read_text(encoding="utf-8"))
        self.setFocusPolicy(Qt.StrongFocus)

        self._panel = CommandPanel(
            registry,
            {"up": self.ui.btnUp, "down": self.ui.btnDown, "left": self.ui.btnLeft, "right": self.ui.btnRight},
            {
                "load": self.ui.loadCommandLayout,
                "align": self.ui.alignCommandLayout,
                "arm": self.ui.armCommandLayout,
                "reference": self.ui.referenceCommandLayout,
                "extra": self.ui.extraCommandLayout,
            },
            self,
        )
        self._panel.command_pressed.connect(self.command_pressed)
        self._panel.command_released.connect(self.command_released)

        self.ui.grpExtra.setVisible(any(spec.visible for spec in registry.by_group("extra")))

        self._camera = CameraView(parent=self)
        self.ui.cameraLayout.insertWidget(0, self._camera, 1)
        self.ui.btnStream.clicked.connect(lambda: self.stream_requested.emit(not self._stream_on))

        self._registry = registry
        self._go_colors = ColorPicker(self.ui.goColorLayout, 6, self)
        self._go_colors.changed.connect(self._show_go_label)
        self._show_go_label()
        self.ui.btnGo.clicked.connect(lambda: self.command_pressed.emit(go_id(self._go_colors.color)))
        self.ui.btnStop.pressed.connect(self._on_stop_pressed)

        self._workflow = WorkflowPanel(self.ui, self)
        self._workflow.run_requested.connect(self.workflow_requested)
        self._prompt = PromptPanel(self.ui, self)
        self._prompt.answered.connect(self.answer_requested)

        for page, tab in enumerate((self.ui.btnTabControl, self.ui.btnTabFlow, self.ui.btnTabRecords)):
            tab.clicked.connect(lambda _checked=False, index=page: self._show_page(index))

        self._setup_table(self.ui.tblCommand, command_model)
        self._setup_table(self.ui.tblSensing, sensing_model)
        self.ui.btnStart.clicked.connect(self._on_start_clicked)

        self._session_state = SessionState.IDLE
        self._locked = False
        self._link_connected = False
        self._mode: str | None = None
        self.set_agv_status(None)
        self.set_stream(False)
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
        if idle:
            self._prompt.forget()
        self._refresh_controls()

    @Slot(bool)
    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self._refresh_controls()

    @Slot(object)
    def set_agv_status(self, status) -> None:
        """AGV가 알려 준 상태를 보여 준다. None이면 아직 모르거나 연결이 끊긴 것이다."""
        shown = status or AgvStatus()
        self._mode = shown.mode
        self.ui.lblMode.setText(_MODE_TEXT.get(shown.mode, shown.mode) or UNKNOWN)
        self.ui.lblTask.setText(UNKNOWN if shown.task is None else shown.task or "없음")
        self.ui.lblCarrying.setText(_CARRYING_TEXT.get(shown.carrying, UNKNOWN))
        self.ui.lblResult.setText(shown.result or UNKNOWN)
        self.ui.lblResult.setToolTip(html.escape(shown.result or ""))  # 길어서 잘리면 여기서 본다
        self._restyle(self.ui.lblMode, "mode", shown.mode or "")
        self._prompt.show_status(status)
        self._refresh_notice()

    def _refresh_controls(self) -> None:
        running = self._session_state is SessionState.RUNNING
        free = running and not self._locked
        self.ui.btnStop.setEnabled(running)
        self._panel.set_enabled(free)
        self._go_colors.set_enabled(free)
        self.ui.btnGo.setEnabled(free)
        self._workflow.set_enabled(free)
        self.ui.btnStream.setEnabled(running and self._link_connected)  # 작업 중에도 잠그지 않는다
        self._refresh_notice()

    def _refresh_notice(self) -> None:
        self.ui.lblNotice.setText(LOCKED_NOTICE if self._locked else IDLE_NOTICE if self._mode == "idle" else "")

    def _show_go_label(self) -> None:
        self.ui.btnGo.setText(self._registry.get(go_id(self._go_colors.color)).label)

    @Slot(object)
    def set_link_state(self, state) -> None:
        self._show_link_state(self.ui.lblLinkState, state)
        self._link_connected = state is LinkState.CONNECTED
        self._refresh_controls()

    @Slot(bool)
    def set_stream(self, on: bool) -> None:
        self._stream_on = on
        self.ui.btnStream.setText("영상 끄기" if on else "영상 켜기")
        self._camera.set_on(on)

    @Slot(bytes)
    def show_frame(self, jpeg: bytes) -> None:
        self._camera.show_frame(jpeg)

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

    def _on_stop_pressed(self) -> None:
        self._panel.release_all()
        self.command_pressed.emit(STOP_ID)

    def _show_page(self, index: int) -> None:
        if index == self.ui.pages.currentIndex():
            return
        self._interrupt_input()  # 누른 채 탭을 바꾸면 뗀 사실을 받지 못하므로 주행을 멈춘다
        self.ui.pages.setCurrentIndex(index)
        self._panel.set_shortcuts_active(self.ui.pages.currentWidget() is self.ui.pageControl)

    def _interrupt_input(self) -> None:
        self._panel.release_all()
        self.input_interrupted.emit()

    def keyPressEvent(self, event) -> None:
        if not self._panel.handle_key_press(event):
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if not self._panel.handle_key_release(event):
            super().keyReleaseEvent(event)

    def event(self, event) -> bool:
        # 창이 포커스를 잃으면 키를 뗀 사실을 받지 못할 수 있으므로 주행을 멈추게 한다 (FR-16).
        if event.type() == QEvent.WindowDeactivate:
            self._interrupt_input()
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
