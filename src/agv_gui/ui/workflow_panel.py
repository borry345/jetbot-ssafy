"""자율주행 탭. 순서 편집은 WorkflowPlan이 하고 여기서는 버튼과 목록을 잇는다."""
from PySide6.QtCore import QObject, QSize, Signal
from PySide6.QtWidgets import QListWidgetItem

from agv_gui.domain.commands import COLORS
from agv_gui.domain.workflow_plan import MAX_STEPS, WorkflowPlan
from agv_gui.ui.color_picker import SWATCH_SIZE, ColorPicker, swatch_icon

STEP_HEIGHT = 38
_STEP_TEXT = {"align": "지우개 찾기", "pickup": "지우개 집기", "release": "지우개 놓기"}


def step_text(step: list[str]) -> str:
    return f"{COLORS[step[1]]} 이동" if step[0] == "go" else _STEP_TEXT[step[0]]


class WorkflowPanel(QObject):
    run_requested = Signal(object)  # 단계 목록

    def __init__(self, ui, parent=None) -> None:
        super().__init__(parent)
        self._ui = ui
        self._enabled = False
        self._plan = plan = WorkflowPlan()
        self._colors = ColorPicker(ui.flowColorLayout, 3, self)
        self._add_buttons = (ui.btnAddGo, ui.btnAddAlign, ui.btnAddPickup, ui.btnAddRelease)
        self._edit_buttons = (
            ui.btnStepUp, ui.btnStepDown, ui.btnStepRecolor, ui.btnStepRemove, ui.btnStepClear, ui.btnStepExample
        )
        for button, action in (
            (ui.btnAddGo, lambda: plan.add("go", self._colors.color)),
            (ui.btnAddAlign, lambda: plan.add("align")),
            (ui.btnAddPickup, lambda: plan.add("pickup")),
            (ui.btnAddRelease, lambda: plan.add("release")),
            (ui.btnStepUp, lambda: plan.move(-1)),
            (ui.btnStepDown, lambda: plan.move(1)),
            (ui.btnStepRecolor, lambda: plan.recolor(self._colors.color)),
            (ui.btnStepRemove, plan.remove),
            (ui.btnStepClear, plan.clear),
            (ui.btnStepExample, plan.restore_example),
        ):
            button.clicked.connect(lambda _checked=False, run=action: self._edit(run))
        ui.lstSteps.setIconSize(SWATCH_SIZE)
        ui.lstSteps.currentRowChanged.connect(plan.select)
        ui.btnRunFlow.clicked.connect(lambda: self.run_requested.emit(plan.steps))
        self._refresh()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self._refresh_buttons()

    def _edit(self, action) -> None:
        action()
        self._refresh()

    def _refresh(self) -> None:
        steps, selected, view = self._plan.steps, self._plan.selected, self._ui.lstSteps
        view.blockSignals(True)  # 목록을 다시 채우는 동안 선택이 바뀌지 않게 한다
        view.clear()
        for number, step in enumerate(steps, start=1):
            icon = swatch_icon(step[1] if step[0] == "go" else None)
            item = QListWidgetItem(icon, f"{number:02d}   {step_text(step)}", view)
            item.setSizeHint(QSize(0, STEP_HEIGHT))
        view.setCurrentRow(selected if steps else -1)
        view.blockSignals(False)
        if steps:
            view.scrollToItem(view.item(selected))
        self._ui.lblFlowCount.setText(f"{len(steps)} / {MAX_STEPS}단계")
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        self._colors.set_enabled(self._enabled)
        self._ui.lstSteps.setEnabled(self._enabled)
        for button in self._add_buttons:
            button.setEnabled(self._enabled and not self._plan.is_full)
        for button in self._edit_buttons:
            button.setEnabled(self._enabled)
        self._ui.btnRunFlow.setEnabled(self._enabled and bool(self._plan.steps))
