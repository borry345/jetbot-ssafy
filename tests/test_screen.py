"""화면 통합 테스트: 실제 창 + SessionController + 스레드에 올린 Mock 서비스."""
from dataclasses import replace

import pytest
from PySide6.QtCore import QEvent, QMetaObject, Qt
from PySide6.QtWidgets import QApplication

from agv_gui.bootstrap import build
from agv_gui.config import Settings
from agv_gui.domain.states import SessionState

WAIT = 3000


def make_ctx(qtbot, **mock):
    base = Settings()
    settings = replace(
        base,
        mqtt=replace(base.mqtt, hold_repeat_ms=10),
        mock=replace(base.mock, **{"sensing_interval_ms": 10, **mock}),
    )
    ctx = build(settings)
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    return ctx


@pytest.fixture
def ctx(qtbot):
    ctx = make_ctx(qtbot)
    yield ctx
    ctx.shutdown()


def start(ctx, qtbot):
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=WAIT)


def stop(ctx, qtbot):
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=WAIT)


def cell(table, row, column):
    return table.model().index(row, column).data()


def command_rows(ctx):
    model = ctx.window.ui.tblCommand.model()
    return [[model.index(r, c).data() for c in (0, 2, 3)] for r in range(model.rowCount())]


def test_press_and_release_make_two_rows(ctx, qtbot):  # T-04
    table = ctx.window.ui.tblCommand
    start(ctx, qtbot)
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    assert [cell(table, 0, c) for c in (0, 2)] == ["1", "전진"]
    assert len(cell(table, 0, 1)) == 19
    qtbot.waitUntil(lambda: cell(table, 0, 3) == "전송됨", timeout=WAIT)
    qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)
    assert [cell(table, 0, c) for c in (0, 2)] == ["2", "정지"]
    qtbot.waitUntil(lambda: command_rows(ctx) == [["2", "정지", "전송됨"], ["1", "전진", "전송됨"]], timeout=WAIT)
    assert [payload for _, payload in ctx.link.sent] == [{"cmd": "forward"}, {"cmd": "stop"}]


def test_sensing_table_fills_and_stays_at_15(ctx, qtbot):  # T-05
    table = ctx.window.ui.tblSensing
    start(ctx, qtbot)
    qtbot.waitUntil(lambda: table.model().rowCount() == 15 and int(cell(table, 0, 0)) >= 20, timeout=WAIT)
    numbers = [int(cell(table, r, 0)) for r in range(15)]
    assert table.model().rowCount() == 15
    assert numbers == list(range(numbers[0], numbers[0] - 15, -1))
    assert cell(table, 0, 2) == "agv01"
    assert cell(table, 0, 3).startswith("battery=")
    assert len(cell(table, 0, 1)) == 19


def test_uploader_receives_each_sensing(ctx, qtbot):
    start(ctx, qtbot)
    qtbot.waitUntil(lambda: len(ctx.uploader.uploaded) >= 3, timeout=WAIT)
    assert [record.seq for record in ctx.uploader.uploaded[:3]] == [1, 2, 3]


def test_hold_resends_without_new_rows(ctx, qtbot):  # T-17
    start(ctx, qtbot)
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    qtbot.waitUntil(lambda: len(ctx.link.resent) >= 3, timeout=WAIT)
    assert ctx.link.resent[0] == (1, {"cmd": "forward"})
    assert ctx.window.ui.tblCommand.model().rowCount() == 1
    qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)


def test_focus_loss_while_holding_adds_stop_row(ctx, qtbot):  # T-16
    start(ctx, qtbot)
    qtbot.mousePress(ctx.window.ui.btnLeft, Qt.LeftButton)
    QApplication.sendEvent(ctx.window, QEvent(QEvent.WindowDeactivate))
    qtbot.waitUntil(lambda: command_rows(ctx) == [["2", "정지", "전송됨"], ["1", "좌회전", "전송됨"]], timeout=WAIT)
    qtbot.mouseRelease(ctx.window.ui.btnLeft, Qt.LeftButton)
    assert ctx.window.ui.tblCommand.model().rowCount() == 2


def test_stop_session_while_holding_adds_stop_row(ctx, qtbot):  # T-16
    start(ctx, qtbot)
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    ctx.controller.stop()
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=WAIT)
    qtbot.waitUntil(lambda: command_rows(ctx) == [["2", "정지", "전송됨"], ["1", "전진", "전송됨"]], timeout=WAIT)
    assert ctx.link.sent[-1][1] == {"cmd": "stop"}
    assert not ctx.window.ui.btnUp.isDown() and not ctx.window.ui.btnUp.isEnabled()


def test_rows_and_numbers_survive_restart(ctx, qtbot):  # T-14, FR-04
    start(ctx, qtbot)
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)
    stop(ctx, qtbot)
    assert ctx.window.ui.tblCommand.model().rowCount() == 2
    sensing_rows = ctx.window.ui.tblSensing.model().rowCount()
    last_sensing = int(cell(ctx.window.ui.tblSensing, 0, 0)) if sensing_rows else 0
    start(ctx, qtbot)
    qtbot.mousePress(ctx.window.ui.btnDown, Qt.LeftButton)
    qtbot.mouseRelease(ctx.window.ui.btnDown, Qt.LeftButton)
    assert [row[:2] for row in command_rows(ctx)] == [["4", "정지"], ["3", "후진"], ["2", "정지"], ["1", "전진"]]
    qtbot.waitUntil(lambda: int(cell(ctx.window.ui.tblSensing, 0, 0) or 0) > last_sensing, timeout=WAIT)


def test_drive_buttons_do_nothing_before_start(ctx, qtbot):  # T-03
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)
    qtbot.wait(30)
    assert ctx.window.ui.tblCommand.model().rowCount() == 0 and ctx.link.sent == []


def test_gui_stays_responsive_with_slow_link(qtbot):  # T-06
    ctx = make_ctx(qtbot, send_delay_ms=1000)
    try:
        start(ctx, qtbot)
        table = ctx.window.ui.tblCommand
        with qtbot.waitSignal(ctx.window.command_released, timeout=500):
            qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
            qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)
        # 링크 스레드는 송신마다 1초씩 멈추지만 화면은 곧바로 두 행을 '대기'로 보여 준다.
        assert command_rows(ctx) == [["2", "정지", "대기"], ["1", "전진", "대기"]]
        assert table.model().rowCount() == 2
    finally:
        ctx.shutdown()


def test_failed_send_shows_failure(qtbot):
    ctx = make_ctx(qtbot, fail_sends=True)
    try:
        start(ctx, qtbot)
        qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
        qtbot.waitUntil(lambda: cell(ctx.window.ui.tblCommand, 0, 3) == "실패(송신 실패)", timeout=WAIT)
        qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)
    finally:
        ctx.shutdown()


def test_link_drop_marks_new_commands_failed(ctx, qtbot):
    start(ctx, qtbot)
    QMetaObject.invokeMethod(ctx.link, "simulate_drop", Qt.QueuedConnection)
    qtbot.waitUntil(lambda: ctx.window.ui.lblLinkState.text() == "● 연결 안 됨", timeout=WAIT)
    assert ctx.controller.state is SessionState.RUNNING
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    qtbot.waitUntil(lambda: cell(ctx.window.ui.tblCommand, 0, 3) == "실패(연결 끊김)", timeout=WAIT)
    qtbot.mouseRelease(ctx.window.ui.btnUp, Qt.LeftButton)
    assert ctx.link.sent == []


def test_state_labels_follow_services(ctx, qtbot):  # FR-05
    assert ctx.window.ui.lblLinkState.text() == "● 연결 안 됨"
    start(ctx, qtbot)
    qtbot.waitUntil(lambda: ctx.window.ui.lblCloudState.text() == "● 연결됨", timeout=WAIT)
    assert ctx.window.ui.lblLinkState.text() == "● 연결됨"
    stop(ctx, qtbot)
    qtbot.waitUntil(lambda: ctx.window.ui.lblCloudState.text() == "● 연결 안 됨", timeout=WAIT)
    assert ctx.window.ui.lblLinkState.text() == "● 연결 안 됨"
