"""AGV 작업 명령: 순서 편집, 페이로드, 작업 중 잠금, 확인창."""
import json
from dataclasses import replace
from datetime import datetime

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QPushButton

from agv_gui.app.session_controller import SessionController
from agv_gui.bootstrap import build
from agv_gui.config import Settings
from agv_gui.domain.agv_status import AgvStatus
from agv_gui.domain.commands import default_registry
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.domain.workflow_plan import EXAMPLE, WorkflowPlan
from agv_gui.services.mqtt_codec import encode_command
from agv_gui.ui.record_table_model import command_table_model, sensing_table_model

AUTO, REMOTE = {"mode": "auto"}, {"mode": "remote"}


def prompt(prompt_id, choices="retry,cancel", text="다시 보정할까요?"):
    return {"mode": "auto", "prompt": text, "prompt_id": prompt_id, "prompt_choices": choices}


# --- 순서 편집 ---
def test_plan_adds_below_the_selected_step_and_moves_it():
    plan = WorkflowPlan([["align"], ["release"]])
    plan.select(0)
    assert plan.add("go", "blue")
    assert (plan.steps, plan.selected) == ([["align"], ["go", "blue"], ["release"]], 1)
    plan.move(1)
    plan.move(1)  # 이미 맨 아래
    assert (plan.steps, plan.selected) == ([["align"], ["release"], ["go", "blue"]], 2)


def test_plan_recolors_only_go_and_removes():
    plan = WorkflowPlan([["go", "green"], ["align"]])
    plan.recolor("red")
    assert plan.steps[0] == ["go", "red"]
    plan.select(1)
    plan.recolor("blue")
    assert plan.steps[1] == ["align"]
    plan.remove()
    plan.remove()
    plan.remove()  # 비어 있어도 괜찮다
    assert plan.steps == []
    plan.add("pickup")
    assert (plan.steps, plan.selected) == ([["pickup"]], 0)


def test_plan_stops_at_50_steps_and_restores_the_example():
    plan = WorkflowPlan([])
    assert [plan.add("align") for _ in range(51)] == [True] * 50 + [False]
    assert len(plan.steps) == 50
    plan.restore_example()
    assert plan.steps == [list(step) for step in EXAMPLE] and len(plan.steps) == 10


# --- 컨트롤러 ---
class Rig:
    def __init__(self, capture):
        self.commands = command_table_model()
        self.ctl = SessionController(default_registry(), self.commands, sensing_table_model(), hold_repeat_ms=10)
        self._sends = capture(self.ctl.send_requested)
        self.resends = capture(self.ctl.resend_requested)
        self.locks = capture(self.ctl.lock_changed)
        self.ctl.start()
        self.ctl.on_link_state(LinkState.CONNECTED)

    @property
    def payloads(self):
        return [payload for _seq, payload in self._sends]

    def sense(self, data):
        self.ctl.on_sensing("agv01", data, None)

    def label(self):
        return self.commands.index(0, 2).data()


@pytest.fixture
def rig(qtbot, capture):
    return Rig(capture)


def test_payloads_and_labels(rig):
    cases = [
        (lambda: rig.ctl.on_command_pressed("go_green"), {"cmd": "go", "color": "green"}, "초록으로 이동"),
        (lambda: rig.ctl.on_command_pressed("arm_servo_home"), {"cmd": "arm", "action": "servo_home"}, "서보 초기화"),
        (lambda: rig.ctl.on_command_pressed("place_hold"), {"cmd": "place_hold"}, "짐 내리기"),
        (lambda: rig.ctl.on_workflow_requested([["go", "green"], ["align"]]),
         {"cmd": "workflow", "steps": [["go", "green"], ["align"]]}, "순서대로 실행 (2단계)"),
        (lambda: rig.ctl.on_answer_requested(3, "back"),
         {"cmd": "answer", "prompt_id": 3, "choice": "back"}, "확인 응답: 뒤로 한 번"),
        (lambda: rig.ctl.on_command_pressed("stop"), {"cmd": "stop"}, "정지"),
    ]
    for press, payload, label in cases:
        press()
        assert (rig.payloads[-1], rig.label()) == (payload, label)
    assert [seq for seq, _ in rig._sends] == [1, 2, 3, 4, 5, 6]
    assert rig.resends == []


def test_auto_blocks_everything_but_stop_and_answer(rig):
    rig.sense(AUTO)
    for command_id in ("forward", "pickup", "go_red"):
        rig.ctl.on_command_pressed(command_id)
    rig.ctl.on_workflow_requested([["align"]])
    assert rig.payloads == []
    rig.ctl.on_answer_requested(1, "cancel")
    rig.ctl.on_command_pressed("stop")
    assert [p["cmd"] for p in rig.payloads] == ["answer", "stop"]
    rig.sense(REMOTE)
    rig.ctl.on_command_pressed("pickup")
    assert rig.payloads[-1] == {"cmd": "pickup"}
    assert rig.locks == [(True,), (False,)]


def test_lock_ends_a_held_drive_without_stop(rig, qtbot):
    rig.ctl.on_command_pressed("forward")
    rig.sense(AUTO)
    count = len(rig.resends)
    rig.ctl.on_command_released("forward")
    rig.ctl.on_input_interrupted()
    qtbot.wait(40)
    assert rig.payloads == [{"cmd": "forward"}] and len(rig.resends) == count


def test_stop_button_ends_a_held_drive_with_one_stop(rig, qtbot):
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("stop")
    count = len(rig.resends)
    rig.ctl.on_command_released("forward")
    qtbot.wait(40)
    assert rig.payloads == [{"cmd": "forward"}, {"cmd": "stop"}] and len(rig.resends) == count


def test_lock_survives_a_link_drop_until_the_next_sensing(rig):
    rig.sense(AUTO)
    rig.ctl.on_link_state(LinkState.DISCONNECTED)
    rig.ctl.on_link_state(LinkState.CONNECTED)
    rig.ctl.on_command_pressed("forward")
    assert rig.payloads == []


def test_status_tolerates_bad_values():
    status = AgvStatus.from_data({"prompt_id": "x", "prompt_choices": None, "mode": 3})
    assert (status.prompt_id, status.prompt_choices, status.locked) == (0, (), False)


# --- 화면 (창 + 컨트롤러 + Mock 링크) ---
@pytest.fixture
def ctx(qtbot):
    base = Settings()
    ctx = build(replace(base, mock=replace(base.mock, sensing_interval_ms=60_000)))
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=3000)
    yield ctx
    ctx.shutdown()


def sense(ctx, data):
    ctx.controller.on_sensing("agv01", data, None)


def sent(ctx, qtbot, count):
    qtbot.waitUntil(lambda: len(ctx.link.sent) >= count, timeout=3000)
    return [payload for _seq, payload in ctx.link.sent]


def test_auto_locks_the_screen_but_not_stop(ctx, qtbot):
    ui, window = ctx.window.ui, ctx.window
    pickup = window.findChild(QPushButton, "btnCmd_pickup")
    qtbot.mousePress(ui.btnUp, Qt.LeftButton)
    sense(ctx, {**AUTO, "task": "정렬", "carrying": True, "result": "#20 align 실행 중"})
    locked = (ui.btnUp, pickup, ui.btnGo, ui.btnAddGo, ui.btnStepRemove, ui.lstSteps, ui.btnRunFlow)
    assert not any(widget.isEnabled() for widget in locked)
    assert [w.text() for w in (ui.lblMode, ui.lblTask, ui.lblCarrying, ui.lblResult)] == [
        "자동 작업 중", "정렬", "실음", "#20 align 실행 중"]
    assert ui.lblNotice.text() == "AGV가 작업 중입니다. 정지와 영상만 누를 수 있습니다."
    qtbot.mouseRelease(ui.btnUp, Qt.LeftButton)
    assert ui.btnStop.isEnabled()
    qtbot.mouseClick(ui.btnStop, Qt.LeftButton)
    assert sent(ctx, qtbot, 2) == [{"cmd": "forward"}, {"cmd": "stop"}]
    sense(ctx, {"mode": "idle"})
    assert all(widget.isEnabled() for widget in locked)
    assert "원격 켜기 필요" in ui.lblNotice.text()


def test_tab_change_releases_a_held_drive_and_run_sends_the_list(ctx, qtbot):
    ui = ctx.window.ui
    assert ui.pages.currentWidget() is ui.pageControl
    QApplication.sendEvent(ctx.window, QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier))
    qtbot.mouseClick(ui.btnTabFlow, Qt.LeftButton)
    QApplication.sendEvent(ctx.window, QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier))  # 다른 탭에서는 무시
    qtbot.mouseClick(ui.btnRunFlow, Qt.LeftButton)
    payloads = sent(ctx, qtbot, 3)
    assert payloads == [{"cmd": "forward"}, {"cmd": "stop"},
                        {"cmd": "workflow", "steps": [list(step) for step in EXAMPLE]}]
    body = json.loads(encode_command(payloads[2], 3, datetime.now()))  # 스레드를 건너도 형식이 그대로다
    assert body["steps"][:2] == [["go", "green"], ["align"]]
    qtbot.mouseClick(ui.btnStepClear, Qt.LeftButton)
    assert ui.lstSteps.count() == 0 and not ui.btnRunFlow.isEnabled()


def choice_buttons(ctx):
    layout = ctx.window.ui.promptChoiceLayout
    return [layout.itemAt(i).widget() for i in range(layout.count())]


def test_prompt_shows_answers_once_and_hides(ctx, qtbot):
    ui = ctx.window.ui
    assert not ui.promptOverlay.isVisible()
    sense(ctx, prompt(3, "retry, cancel,warp"))
    for tab in (ui.btnTabFlow, ui.btnTabRecords, ui.btnTabControl):
        qtbot.mouseClick(tab, Qt.LeftButton)
        assert ui.promptOverlay.isVisible() and ui.btnStop.isEnabled()
    assert ui.lblPromptText.text() == "다시 보정할까요?" and ui.lblPromptLeft.text() == "남은 60초"
    assert [b.text() for b in choice_buttons(ctx)] == ["다시 보정", "작업 취소", "warp"]
    qtbot.mouseClick(choice_buttons(ctx)[0], Qt.LeftButton)
    assert sent(ctx, qtbot, 1) == [{"cmd": "answer", "prompt_id": 3, "choice": "retry"}]
    sense(ctx, prompt(3))
    assert choice_buttons(ctx) == []
    sense(ctx, prompt(4))
    assert len(choice_buttons(ctx)) == 2
    sense(ctx, REMOTE)
    assert not ui.promptOverlay.isVisible()


def test_link_drop_hides_the_prompt_and_clears_the_status(ctx):
    ui = ctx.window.ui
    sense(ctx, prompt(3))
    ctx.controller.on_link_state(LinkState.DISCONNECTED)
    assert not ui.promptOverlay.isVisible()
    assert [w.text() for w in (ui.lblMode, ui.lblTask, ui.lblCarrying, ui.lblResult)] == ["-"] * 4
    assert ui.btnStop.isEnabled()
