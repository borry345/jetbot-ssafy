from datetime import datetime

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QPushButton, QTableView

from agv_gui.domain.commands import CommandSpec, default_registry
from agv_gui.domain.records import CommandRecord, SensingRecord
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.ui.main_window import MainWindow
from agv_gui.ui.record_table_model import command_table_model, sensing_table_model

NOW = datetime(2026, 12, 23, 10, 15, 30)
DRIVE = ("btnUp", "btnDown", "btnLeft", "btnRight")


def make_window(qtbot, registry=None):
    window = MainWindow(registry or default_registry(), command_table_model(), sensing_table_model())
    qtbot.addWidget(window)
    window.show()
    return window


@pytest.fixture
def win(qtbot):
    return make_window(qtbot)


@pytest.fixture
def running(win):
    win.set_session_state(SessionState.RUNNING)
    return win


def key(window, event_type, qt_key, autorepeat=False):
    QApplication.sendEvent(window, QKeyEvent(event_type, qt_key, Qt.NoModifier, "", autorepeat))


def drive_buttons(window):
    return [getattr(window.ui, name) for name in DRIVE]


def test_fixed_object_names_exist(win):
    for name in (*DRIVE, "btnStart"):
        assert win.findChild(QPushButton, name) is not None, name
    for name in ("tblCommand", "tblSensing"):
        assert win.findChild(QTableView, name) is not None, name
    for name in ("lblLinkState", "lblCloudState"):
        assert win.findChild(QLabel, name) is not None, name
    assert win.findChild(QGridLayout, "extraCommandLayout") is not None


def test_idle_disables_drive_buttons_and_shows_start(win):  # T-03
    assert not any(b.isEnabled() for b in drive_buttons(win))
    assert win.ui.btnStart.isEnabled() and win.ui.btnStart.text() == "시작"


def test_starting_shows_stop_label_but_keeps_drive_disabled(win):
    win.set_session_state(SessionState.STARTING)
    assert win.ui.btnStart.isEnabled() and win.ui.btnStart.text() == "종료"
    assert not any(b.isEnabled() for b in drive_buttons(win))


def test_running_enables_buttons_and_shows_stop_label(running):  # T-03
    assert all(b.isEnabled() for b in drive_buttons(running))
    assert running.ui.btnStart.text() == "종료"


def test_stopping_disables_everything(win):
    win.set_session_state(SessionState.RUNNING)
    win.set_session_state(SessionState.STOPPING)
    assert not win.ui.btnStart.isEnabled()
    assert not any(b.isEnabled() for b in drive_buttons(win))


def test_back_to_idle_disables_drive_buttons(running):  # T-03
    running.set_session_state(SessionState.IDLE)
    assert not any(b.isEnabled() for b in drive_buttons(running))
    assert running.ui.btnStart.text() == "시작"


def test_start_button_emits_by_state(win, qtbot, capture):
    starts, stops = capture(win.start_requested), capture(win.stop_requested)
    qtbot.mouseClick(win.ui.btnStart, Qt.LeftButton)
    assert (starts, stops) == ([()], [])
    win.set_session_state(SessionState.RUNNING)
    qtbot.mouseClick(win.ui.btnStart, Qt.LeftButton)
    assert (starts, stops) == ([()], [()])


@pytest.mark.parametrize(
    "button, command_id",
    [("btnUp", "forward"), ("btnDown", "backward"), ("btnLeft", "left"), ("btnRight", "right")],
)
def test_drive_button_press_release_signals(running, qtbot, capture, button, command_id):
    pressed, released = capture(running.command_pressed), capture(running.command_released)
    qtbot.mousePress(getattr(running.ui, button), Qt.LeftButton)
    assert (pressed, released) == ([(command_id,)], [])
    qtbot.mouseRelease(getattr(running.ui, button), Qt.LeftButton)
    assert (pressed, released) == ([(command_id,)], [(command_id,)])


def test_arrow_keys_press_release_and_ignore_autorepeat(running, capture):  # T-17
    pressed, released = capture(running.command_pressed), capture(running.command_released)
    key(running, QEvent.KeyPress, Qt.Key_Up)
    assert pressed == [("forward",)] and running.ui.btnUp.isDown()
    for _ in range(5):
        key(running, QEvent.KeyRelease, Qt.Key_Up, autorepeat=True)
        key(running, QEvent.KeyPress, Qt.Key_Up, autorepeat=True)
    assert (pressed, released) == ([("forward",)], [])
    key(running, QEvent.KeyRelease, Qt.Key_Up)
    assert released == [("forward",)] and not running.ui.btnUp.isDown()


def test_each_arrow_key_maps_to_its_command(running, capture):
    pressed = capture(running.command_pressed)
    for qt_key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right):
        key(running, QEvent.KeyPress, qt_key)
        key(running, QEvent.KeyRelease, qt_key)
    assert pressed == [("forward",), ("backward",), ("left",), ("right",)]


def test_keys_ignored_when_idle(win, capture):
    pressed, released = capture(win.command_pressed), capture(win.command_released)
    key(win, QEvent.KeyPress, Qt.Key_Up)
    key(win, QEvent.KeyRelease, Qt.Key_Up)
    assert (pressed, released) == ([], [])
    assert not win.ui.btnUp.isDown()


def test_unrelated_key_is_ignored(running, capture):
    pressed = capture(running.command_pressed)
    key(running, QEvent.KeyPress, Qt.Key_A)
    assert pressed == []


def test_window_deactivate_emits_input_interrupted(running, capture):  # T-16
    interrupted = capture(running.input_interrupted)
    key(running, QEvent.KeyPress, Qt.Key_Up)
    QApplication.sendEvent(running, QEvent(QEvent.WindowDeactivate))
    assert interrupted == [()]
    assert not running.ui.btnUp.isDown()


def test_key_release_after_deactivate_emits_nothing(running, capture):
    released = capture(running.command_released)
    key(running, QEvent.KeyPress, Qt.Key_Up)
    QApplication.sendEvent(running, QEvent(QEvent.WindowDeactivate))
    key(running, QEvent.KeyRelease, Qt.Key_Up)
    assert released == []


def test_leaving_running_releases_pressed_look(running):  # Review Focus 1
    key(running, QEvent.KeyPress, Qt.Key_Up)
    running.set_session_state(SessionState.IDLE)
    assert not running.ui.btnUp.isDown()


def test_extra_command_creates_button_without_code_change(qtbot, capture):  # T-02
    registry = default_registry()
    registry.add(CommandSpec("horn", "경적", {"cmd": "horn"}))
    window = make_window(qtbot, registry)
    button = window.findChild(QPushButton, "btnCmd_horn")
    assert button is not None and button.text() == "경적"
    assert not button.isEnabled()
    window.set_session_state(SessionState.RUNNING)
    pressed, released = capture(window.command_pressed), capture(window.command_released)
    qtbot.mouseClick(button, Qt.LeftButton)
    assert (pressed, released) == ([("horn",)], [])


def test_extra_hold_command_emits_press_and_release(qtbot, capture):
    registry = default_registry()
    registry.add(CommandSpec("lift_up", "리프트 상승", {"cmd": "lift_up"}, mode="hold", release_id="stop"))
    window = make_window(qtbot, registry)
    window.set_session_state(SessionState.RUNNING)
    pressed, released = capture(window.command_pressed), capture(window.command_released)
    button = window.findChild(QPushButton, "btnCmd_lift_up")
    qtbot.mousePress(button, Qt.LeftButton)
    qtbot.mouseRelease(button, Qt.LeftButton)
    assert (pressed, released) == ([("lift_up",)], [("lift_up",)])


def test_hidden_command_has_no_button(win):
    assert win.findChild(QPushButton, "btnCmd_stop") is None


@pytest.mark.parametrize(
    "state, text, prop",
    [
        (LinkState.DISCONNECTED, "● 연결 안 됨", "disconnected"),
        (LinkState.CONNECTING, "● 연결 중", "connecting"),
        (LinkState.CONNECTED, "● 연결됨", "connected"),
        (LinkState.ERROR, "● 오류", "error"),
    ],
)
def test_state_labels(win, state, text, prop):
    win.set_link_state(state)
    win.set_cloud_state(state)
    for label in (win.ui.lblLinkState, win.ui.lblCloudState):
        assert label.text() == text and label.property("state") == prop


def test_initial_state_labels_are_disconnected(win):
    assert win.ui.lblLinkState.text() == "● 연결 안 됨"
    assert win.ui.lblCloudState.property("state") == "disconnected"


def test_tables_show_15_rows_without_scrolling_at_min_size(qtbot):
    commands, sensing = command_table_model(), sensing_table_model()
    window = MainWindow(default_registry(), commands, sensing)
    qtbot.addWidget(window)
    window.resize(1024, 600)
    window.show()
    qtbot.mouseClick(window.ui.btnTabRecords, Qt.LeftButton)
    for seq in range(1, 16):
        commands.append(CommandRecord(seq, NOW, "forward", "전진"))
        sensing.append(SensingRecord(seq, NOW, "agv01", {"battery": 87, "speed": 0.4}))
    qtbot.waitExposed(window)
    assert (window.width(), window.height()) == (1024, 600)
    for table in (window.ui.tblCommand, window.ui.tblSensing):
        assert table.verticalScrollBar().maximum() == 0
        assert table.rowViewportPosition(14) + table.rowHeight(14) <= table.viewport().height()


def test_tables_are_read_only(win):
    for table in (win.ui.tblCommand, win.ui.tblSensing):
        assert table.editTriggers() == QTableView.NoEditTriggers


def test_drive_buttons_are_at_least_44px(win):
    for button in drive_buttons(win):
        assert button.width() >= 44 and button.height() >= 44


def test_minimum_window_size(win):
    assert (win.minimumWidth(), win.minimumHeight()) == (1024, 600)
