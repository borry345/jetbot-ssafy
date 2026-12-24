"""AGV 영상: 수신 토픽 구분, 화면 표시, 켜고 끄기 (docs/agv-camera-handoff.md)."""
from dataclasses import replace
import pytest
from PySide6.QtCore import QBuffer, QIODevice, QMetaObject, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QPushButton

from agv_gui.bootstrap import build
from agv_gui.config import MqttSettings, Settings
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.services.mqtt_agv_link import MqttAgvLink
from agv_gui.ui.camera_view import NO_IMAGE, STREAM_OFF, CameraView
from mqtt_broker import Observer

WAIT = 15000
ON, OFF = {"cmd": "stream", "on": True}, {"cmd": "stream", "on": False}


def jpeg(color="red") -> bytes:
    image = QImage(320, 240, QImage.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    assert image.save(buffer, "JPEG", 60)
    return bytes(buffer.data())


@pytest.mark.integration
@pytest.mark.mqtt
def test_camera_topic_becomes_a_frame_not_sensing(broker, qtbot, capture, caplog):
    link = MqttAgvLink("agv01", MqttSettings(port=broker.port))
    states, frames, sensing = (capture(s) for s in (link.state_changed, link.frame_received, link.sensing_received))
    agv = Observer(broker.port, "agv/agv01/command")
    sent = jpeg()
    try:
        link.open()
        qtbot.waitUntil(lambda: (LinkState.CONNECTED,) in states, timeout=WAIT)

        def both_arrived():  # 구독이 브로커에 등록되는 순간을 알 수 없으므로 올 때까지 발행한다
            agv.publish("agv/agv01/camera", sent)
            agv.publish("agv/agv01/sensing", b'{"data": {"battery": 87}}')
            return bool(frames and sensing)

        qtbot.waitUntil(both_arrived, timeout=WAIT)
    finally:
        link.close()
        agv.close()
    assert all(type(frame) is bytes and frame == sent for (frame,) in frames)
    assert all(data == {"battery": 87} for _, data, _ in sensing)
    assert "센싱 메시지를 버립니다" not in caplog.text


@pytest.fixture
def view(qtbot):
    view = CameraView(stale_ms=300)
    view.set_on(True)
    qtbot.addWidget(view)
    view.resize(200, 200)
    view.show()
    return view


def test_view_shows_the_latest_jpeg_ignores_broken_data_and_goes_stale(view, qtbot):
    assert view.text() == NO_IMAGE
    view.show_frame(jpeg("red"))
    view.show_frame(jpeg("blue"))  # 풀기 전에 새 장이 오면 앞의 장은 버린다
    qtbot.waitUntil(lambda: view.image is not None, timeout=WAIT)
    shown = view.grab().toImage()
    assert shown.pixelColor(shown.rect().center()).blue() > 200
    assert shown.pixelColor(shown.width() // 2, 5).red() > 200  # 4:3을 지키므로 위아래에 배경이 남는다

    image = view.image
    view.show_frame(b"not a jpeg")
    view.show_frame(b"")
    qtbot.wait(20)
    assert view.image is image
    qtbot.waitUntil(lambda: view.image is None and view.text() == NO_IMAGE, timeout=WAIT)


@pytest.fixture
def ctx(qtbot):
    base = Settings()
    ctx = build(replace(base, mock=replace(base.mock, sensing_interval_ms=60_000)))
    qtbot.addWidget(ctx.window)
    ctx.window.resize(1024, 600)
    ctx.window.show()
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.window.ui.btnStream.isEnabled(), timeout=WAIT)
    yield ctx
    ctx.shutdown()


def turn_on_and_show(ctx, qtbot):
    qtbot.mouseClick(ctx.window.ui.btnStream, Qt.LeftButton)
    ctx.link.frame_received.emit(jpeg())
    qtbot.waitUntil(lambda: ctx.window._camera.image is not None, timeout=WAIT)


def sent(ctx, qtbot, count):
    qtbot.waitUntil(lambda: len(ctx.link.sent) >= count, timeout=WAIT)
    return [payload for _seq, payload in ctx.link.sent]


def test_stream_button_sends_on_and_off_and_follows_sensing(ctx, qtbot):
    ui, camera = ctx.window.ui, ctx.window._camera
    assert (ui.btnStream.text(), camera.text()) == ("영상 켜기", STREAM_OFF)
    qtbot.mouseClick(ui.btnStream, Qt.LeftButton)
    assert (ui.btnStream.text(), camera.text()) == ("영상 끄기", NO_IMAGE)
    qtbot.mouseClick(ui.btnStream, Qt.LeftButton)
    assert (ui.btnStream.text(), camera.text()) == ("영상 켜기", STREAM_OFF)
    assert sent(ctx, qtbot, 2) == [ON, OFF]
    assert [ui.tblCommand.model().index(row, 2).data() for row in (0, 1)] == ["영상 끄기", "영상 켜기"]
    for data, text in (({"stream": True}, "영상 끄기"), ({}, "영상 끄기"), ({"stream": False}, "영상 켜기")):
        ctx.controller.on_sensing("agv01", data, None)
        assert ui.btnStream.text() == text


def test_stream_button_works_while_locked_and_keeps_a_held_drive(ctx, qtbot):
    ui = ctx.window.ui
    qtbot.mousePress(ui.btnUp, Qt.LeftButton)
    ctx.window.stream_requested.emit(True)
    qtbot.mouseRelease(ui.btnUp, Qt.LeftButton)
    assert sent(ctx, qtbot, 3) == [{"cmd": "forward"}, ON, {"cmd": "stop"}]
    ctx.controller.on_sensing("agv01", {"mode": "auto"}, None)
    assert ui.btnStream.isEnabled() and not ui.btnUp.isEnabled()
    qtbot.mouseClick(ui.btnStream, Qt.LeftButton)
    assert sent(ctx, qtbot, 4)[-1] == OFF


def test_session_end_sends_off_once_and_clears_the_image(ctx, qtbot):
    turn_on_and_show(ctx, qtbot)
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=WAIT)
    assert sent(ctx, qtbot, 2) == [ON, OFF]
    assert ctx.window._camera.image is None and ctx.window._camera.text() == STREAM_OFF
    assert not ctx.window.ui.btnStream.isEnabled()


def test_link_drop_turns_the_stream_off_without_sending(ctx, qtbot):
    turn_on_and_show(ctx, qtbot)
    QMetaObject.invokeMethod(ctx.link, "simulate_drop", Qt.QueuedConnection)
    qtbot.waitUntil(lambda: not ctx.window.ui.btnStream.isEnabled(), timeout=WAIT)
    assert ctx.window._camera.image is None and ctx.window._camera.text() == STREAM_OFF
    assert ctx.window.ui.btnStream.text() == "영상 켜기"
    ctx.controller.stop()
    assert ctx.window.ui.tblCommand.model().rowCount() == 1


def test_image_does_not_squeeze_buttons_at_minimum_size(ctx, qtbot):
    window = ctx.window
    turn_on_and_show(ctx, qtbot)
    assert (window.width(), window.height()) == (1024, 600)
    page = window.ui.pageControl
    for button in page.findChildren(QPushButton):
        if button.isVisible():
            assert button.height() >= button.minimumSizeHint().height(), button.text()
            assert button.width() >= button.minimumSizeHint().width(), button.text()
            assert page.rect().contains(button.rect().translated(button.mapTo(page, button.rect().topLeft())))
    assert window._camera.height() >= 60
