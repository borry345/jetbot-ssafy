"""B-3: Mock 모드로 창을 띄워 시작 → 종료 → 닫기까지 오류와 잔류 스레드 없이 끝나는지 확인한다."""
from dataclasses import replace

import pytest
from PySide6.QtCore import Qt, QThread

from agv_gui.bootstrap import build
from agv_gui.config import ConfigError, Settings
from agv_gui.domain.states import SessionState


def fast_settings():
    base = Settings()
    return replace(base, mock=replace(base.mock, sensing_interval_ms=10))


def test_start_stop_close_leaves_no_thread(qtbot):
    ctx = build(fast_settings())
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    assert ctx.link.thread() is ctx.link_thread and ctx.link_thread is not QThread.currentThread()
    assert ctx.uploader.thread() is ctx.uploader_thread and ctx.uploader_thread is not QThread.currentThread()

    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=3000)
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=3000)

    ctx.shutdown()
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()


def test_shutdown_while_running_is_clean_and_repeatable(qtbot):
    ctx = build(fast_settings())
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=3000)
    ctx.shutdown()
    ctx.shutdown()
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()


def test_shutdown_without_ever_starting(qtbot):
    ctx = build(Settings())
    qtbot.addWidget(ctx.window)
    ctx.shutdown()
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()


@pytest.mark.parametrize("field, value", [("uploader", "firebase")])  # link = "mqtt"는 test_mqtt_agv_link.py
def test_real_services_are_rejected_for_now(qtbot, field, value):
    base = Settings()
    with pytest.raises(ConfigError) as error:
        build(replace(base, app=replace(base.app, **{field: value})))
    assert field in str(error.value)


def test_shutdown_while_holding_sends_stop_and_finishes(qtbot):  # FR-16: 창 닫기
    ctx = build(fast_settings())
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=3000)
    qtbot.mousePress(ctx.window.ui.btnUp, Qt.LeftButton)
    ctx.shutdown()
    assert [payload["cmd"] for _, payload in ctx.link.sent] == ["forward", "stop"]
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()


def test_shutdown_finishes_threads_even_if_stop_fails(qtbot, monkeypatch):
    ctx = build(Settings())
    qtbot.addWidget(ctx.window)

    def broken_stop():
        raise RuntimeError("boom")

    monkeypatch.setattr(ctx.controller, "stop", broken_stop)
    with pytest.raises(RuntimeError):
        ctx.shutdown()
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()
