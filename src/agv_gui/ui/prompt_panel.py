"""AGV 확인창. 탭 영역만 덮으므로 위의 정지 버튼은 언제나 누를 수 있다."""
import math
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QPushButton

from agv_gui.domain.agv_status import AgvStatus
from agv_gui.domain.commands import CHOICES

ANSWER_LIMIT_S = 60  # AGV가 답을 기다리는 시간. 화면 표시에만 쓴다.
COLUMNS = 3
WAIT_HINT = "시간 안에 답하지 않으면 AGV가 작업을 취소합니다."
SENT_HINT = "응답을 보냈습니다. AGV를 기다리는 중입니다."


class PromptPanel(QObject):
    answered = Signal(int, str)  # prompt_id, choice

    def __init__(self, ui, parent=None) -> None:
        super().__init__(parent)
        self._ui = ui
        self._prompt_id = 0
        self._first_seen = 0.0
        self._answered = False
        self._choices: tuple[str, ...] = ()
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._show_left)
        ui.promptOverlay.raise_()
        ui.promptOverlay.hide()

    def show_status(self, status: AgvStatus | None) -> None:
        if status is None or status.prompt_id == 0:
            # 끊겼다가 같은 확인창이 다시 와도 남은 시간과 응답 여부를 잊지 않게, 번호는 센싱이 올 때만 지운다.
            if status is not None:
                self._prompt_id = 0
            self._timer.stop()
            self._ui.promptOverlay.hide()
            return
        if status.prompt_id != self._prompt_id:
            self._prompt_id = status.prompt_id
            self._first_seen = time.monotonic()
            self._answered = False
            self._set_choices(())
        self._ui.lblPromptText.setText(status.prompt)
        self._ui.lblPromptHint.setText(SENT_HINT if self._answered else WAIT_HINT)
        self._set_choices(() if self._answered else status.prompt_choices)
        self._show_left()
        self._timer.start()
        self._ui.promptOverlay.show()

    def forget(self) -> None:
        """세션이 끝났다. 다음 세션에서는 같은 번호도 새 확인창으로 본다."""
        self._prompt_id = 0
        self.show_status(None)

    def _set_choices(self, choices: tuple[str, ...]) -> None:
        if choices == self._choices:
            return  # 누르는 중인 버튼을 1초마다 갈아 치우지 않는다
        self._choices = choices
        layout = self._ui.promptChoiceLayout
        while layout.count():
            button = layout.takeAt(0).widget()
            button.hide()
            button.deleteLater()
        for index, choice in enumerate(choices):
            button = QPushButton(CHOICES.get(choice, choice).replace("&", "&&"))
            button.setObjectName(f"btnChoice_{choice}")
            button.setFocusPolicy(Qt.NoFocus)
            button.setMinimumHeight(48)
            button.clicked.connect(lambda _checked=False, value=choice: self._answer(value))
            layout.addWidget(button, index // COLUMNS, index % COLUMNS)

    def _answer(self, choice: str) -> None:
        if self._answered:
            return
        self._answered = True
        self._ui.lblPromptHint.setText(SENT_HINT)
        self._set_choices(())
        self.answered.emit(self._prompt_id, choice)

    def _show_left(self) -> None:
        left = ANSWER_LIMIT_S - (time.monotonic() - self._first_seen)
        self._ui.lblPromptLeft.setText(f"남은 {max(0, math.ceil(left))}초")
