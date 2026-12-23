"""MqttAgvLink (명세서 6.1, T-08 / T-09 / T-10 / T-18).

안전상 가장 중요한 성질: 주행 명령은 늦게 전달되거나 다시 전달되지 않는다.
"""
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Qt, QThread, Signal

from agv_gui.bootstrap import build
from agv_gui.config import MqttSettings, Settings
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.services import mqtt_agv_link
from agv_gui.services.mqtt_agv_link import MqttAgvLink
from mqtt_broker import Observer, Proxy, free_port

WAIT = 15000
COMMAND, SENSING = "agv/agv01/command", "agv/agv01/sensing"
FORWARD, LEFT, STOP = {"cmd": "forward"}, {"cmd": "left"}, {"cmd": "stop"}
STOP_0 = (0, "stop")
CONNECTED, DISCONNECTED = (LinkState.CONNECTED,), (LinkState.DISCONNECTED,)


def needs_broker(test):
    return pytest.mark.integration(pytest.mark.mqtt(test))


# --- 도구 ---
class Rig:
    """링크 하나와 그 방출 기록. 이 스레드(테스트의 이벤트 루프)에서 돈다."""

    def __init__(self, qtbot, port, **mqtt):
        self._qtbot = qtbot
        self.link = MqttAgvLink("agv01", MqttSettings(port=port, **mqtt))
        self.states, self.results, self.sensing = [], [], []
        self.link.state_changed.connect(lambda *args: self.states.append(args))
        self.link.command_result.connect(lambda *args: self.results.append(args))
        self.link.sensing_received.connect(lambda *args: self.sensing.append(args))

    def until(self, condition):
        self._qtbot.waitUntil(lambda: bool(condition()), timeout=WAIT)

    def open(self):
        self.link.open()
        self.until(lambda: CONNECTED in self.states)
        return self

    def until_state(self, state):
        """앞으로 state가 새로 방출될 때까지 기다린다. 부르기 직전의 기록은 지운다."""
        self.until(lambda: state in self.states)
        self.states.clear()

    def send_ok(self, seq, payload):
        self.link.send(seq, payload)
        self.until(lambda: (seq, True, "") in self.results)


@pytest.fixture
def fast_retry(monkeypatch):
    monkeypatch.setattr(mqtt_agv_link, "RETRY_FIRST_MS", 50)


@pytest.fixture
def make_rig(qtbot):
    rigs = []

    def _make(port, **mqtt):
        rigs.append(Rig(qtbot, port, **mqtt))
        return rigs[-1]

    yield _make
    for rig in rigs:
        rig.link.close()


@pytest.fixture
def observe(broker):
    observers = []

    def _observe(topic=COMMAND):
        observers.append(Observer(broker.port, topic))
        return observers[-1]

    yield _observe
    for observer in observers:
        observer.close()


@pytest.fixture
def proxy(broker):
    proxy = Proxy(broker.port)
    yield proxy
    proxy.close()


# --- 브로커 없이 확인할 수 있는 것 ---
def test_retry_delay_doubles_up_to_five_seconds(qtbot, make_rig, monkeypatch):  # D-6
    link = make_rig(free_port()).link
    attempts = []
    monkeypatch.setattr(link, "_connect", lambda: attempts.append(1))
    link.open()
    delays = []
    for _ in range(5):
        link._drop("시험")
        delays.append(link._retry_timer.interval())
    assert delays == [1000, 2000, 4000, 5000, 5000]
    assert link._retry_timer.isSingleShot() and attempts == [1]


def test_send_before_open_fails_at_once(make_rig):  # D-6
    rig = make_rig(free_port())
    rig.link.send(1, FORWARD)
    rig.link.resend(1, FORWARD)
    assert rig.results == [(1, False, "연결 끊김")]


def test_open_and_close_without_a_broker_is_quick(make_rig):  # 검토 초점 3, D-9
    rig = make_rig(free_port())
    began = time.monotonic()
    rig.link.open()
    rig.link.close()
    assert time.monotonic() - began < 1
    assert rig.states == [(LinkState.CONNECTING,), DISCONNECTED]


def test_failed_attempts_keep_connecting_and_do_not_block_close(make_rig, fast_retry):  # 검토 초점 3
    rig = make_rig(free_port())
    rig.link.open()
    rig.until(lambda: rig.link._attempt >= 2)
    assert rig.states == [(LinkState.CONNECTING,)]
    rig.link.send(1, FORWARD)
    assert rig.results == [(1, False, "연결 끊김")]
    began = time.monotonic()
    rig.link.close()
    assert time.monotonic() - began < 1
    assert rig.states[-1:] == [DISCONNECTED]


def test_shutdown_without_a_broker_is_within_the_limit(qtbot):  # 검토 초점 3
    base = Settings()
    ctx = build(replace(base, app=replace(base.app, link="mqtt"), mqtt=replace(base.mqtt, port=free_port())))
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    qtbot.mouseClick(ctx.window.ui.btnStart, Qt.LeftButton)
    qtbot.waitUntil(lambda: ctx.window.ui.lblLinkState.text() == "● 연결 중", timeout=WAIT)
    began = time.monotonic()
    assert ctx.shutdown() is True
    assert time.monotonic() - began < 2
    assert ctx.link_thread.isFinished()


# --- T-08: 발행과 수신 ---
@needs_broker
def test_command_reaches_the_subscriber(broker, observe, make_rig):  # T-08, D-7
    observer, rig = observe(), make_rig(broker.port)
    rig.open().send_ok(12, FORWARD)
    rig.until(lambda: observer.received)
    [message] = observer.received
    assert (message.topic, message.qos, message.retain) == (COMMAND, 1, False)
    assert {k: message.body[k] for k in ("cmd", "seq")} == {"cmd": "forward", "seq": 12}
    assert datetime.fromisoformat(message.body["ts"]).tzinfo is not None
    assert rig.states == [(LinkState.CONNECTING,), CONNECTED]
    assert rig.results == [(12, True, "")]


@needs_broker
def test_resend_uses_qos_0_and_reports_nothing(broker, observe, make_rig):  # 6.1.3
    observer, rig = observe(), make_rig(broker.port)
    rig.open().send_ok(3, FORWARD)
    rig.link.resend(3, FORWARD)
    rig.send_ok(4, STOP)
    rig.until(lambda: len(observer.received) == 3)
    assert observer.commands == [(3, "forward"), (3, "forward"), (4, "stop")]
    assert [(m.qos, m.retain) for m in observer.received] == [(1, False), (0, False), (1, False)]
    assert rig.results == [(3, True, ""), (4, True, "")]


@needs_broker
@pytest.mark.parametrize("qos", [0, 2])
def test_other_command_qos_also_gets_a_result(broker, observe, make_rig, qos):  # D-10
    observer, rig = observe(), make_rig(broker.port, command_qos=qos)
    rig.open().send_ok(1, FORWARD)
    rig.until(lambda: observer.received)
    assert [(m.command, m.qos) for m in observer.received] == [((1, "forward"), qos)]


@needs_broker
def test_sensing_is_received_and_bad_messages_are_skipped(broker, observe, make_rig, caplog):  # T-08, 검토 초점 4
    agv, rig = observe(), make_rig(broker.port, sensing_qos=1)
    rig.open()
    good = b'{"ts": "2026-12-23T10:15:31+09:00", "data": {"battery": 87}}'

    def first_arrived():  # 구독이 브로커에 등록되는 순간을 알 수 없으므로 올 때까지 발행한다
        agv.publish(SENSING, good)
        return rig.sensing

    rig.until(first_arrived)
    assert rig.sensing[0] == ("agv01", {"battery": 87}, "2026-12-23T10:15:31+09:00")
    for bad in (b"{broken", b'{"ts": "x"}', b"", b"\xff\xfe", b"[]", b'{"data": 1}'):
        agv.publish(SENSING, bad)
    agv.publish(SENSING, b'{"data": {"last": 1}}')
    rig.until(lambda: rig.sensing[-1] == ("agv01", {"last": 1}, None))
    assert {str(data) for _, data, _ in rig.sensing} == {"{'battery': 87}", "{'last': 1}"}
    assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 6
    rig.send_ok(1, FORWARD)


# --- T-09: 끊김과 복구 ---
@needs_broker
def test_broker_restart_is_noticed_and_recovered(broker, make_rig, fast_retry):  # T-09, D-9
    rig = make_rig(broker.port).open()
    rig.states.clear()
    broker.stop()
    rig.until(lambda: rig.states)
    attempt = rig.link._attempt
    rig.until(lambda: rig.link._attempt > attempt + 1)  # 재시도가 실패하는 동안에도 상태는 그대로다
    assert rig.states == [DISCONNECTED]
    broker.start()
    rig.until(lambda: len(rig.states) > 1)
    assert rig.states == [DISCONNECTED, CONNECTED]
    rig.send_ok(1, FORWARD)


# --- T-10 / 검토 초점 1, 2: 옛 명령은 재접속 뒤에 나가지 않는다 ---
def kill_broker_then_recover(broker, proxy, rig, observe, while_down=lambda: None):
    """브로커를 죽였다 살린다. 링크가 재접속하기 전에 새 구독자가 먼저 붙는 것을 보장한다."""
    rig.states.clear()
    broker.stop()
    rig.until_state(DISCONNECTED)
    proxy.cut()
    broker.start()
    observer = observe()
    while_down()
    proxy.pass_through()
    rig.until_state(CONNECTED)
    return observer


@needs_broker
def test_only_stop_is_sent_after_reconnect(broker, proxy, observe, make_rig, fast_retry):  # T-10, T-18
    rig = make_rig(proxy.port).open()
    rig.send_ok(1, FORWARD)

    def press_while_down():
        rig.link.send(2, FORWARD)
        rig.link.resend(2, FORWARD)
        rig.link.resend(1, FORWARD)
        assert rig.results[1:] == [(2, False, "연결 끊김")]

    observer = kill_broker_then_recover(broker, proxy, rig, observe, press_while_down)
    rig.send_ok(3, LEFT)  # 이 뒤로는 옛 명령이 올 수 없다는 표지
    rig.until(lambda: (3, "left") in observer.commands)
    assert observer.commands == [STOP_0, (3, "left")]
    assert (observer.received[0].qos, observer.received[0].retain) == (1, False)
    assert 0 not in [seq for seq, *_ in rig.results]  # D-4: 링크가 스스로 낸 stop은 알리지 않는다


@needs_broker
def test_resend_of_a_command_from_before_the_drop_is_refused(broker, proxy, observe, make_rig, fast_retry):
    """GUI가 바빠 끊김을 늦게 알아채고 옛 명령을 재송신해도 링크가 막는다 (D-5의 뒷받침)."""
    rig = make_rig(proxy.port).open()
    rig.send_ok(1, FORWARD)
    observer = kill_broker_then_recover(broker, proxy, rig, observe)
    rig.link.resend(1, FORWARD)
    rig.send_ok(2, LEFT)
    rig.link.resend(2, LEFT)
    rig.until(lambda: len(observer.commands) >= 3)
    assert observer.commands == [STOP_0, (2, "left"), (2, "left")]


@needs_broker
def test_unacknowledged_command_is_not_replayed(broker, proxy, observe, make_rig, fast_retry):  # D-6
    observer, rig = observe(), make_rig(proxy.port).open()
    rig.states.clear()
    proxy.stall()
    rig.link.send(1, FORWARD)
    rig._qtbot.wait(100)  # paho가 소켓에 쓰도록 둔다. PUBACK은 올 수 없다.
    proxy.cut()
    rig.until(lambda: rig.results)
    assert rig.results == [(1, False, "연결 끊김")]
    proxy.pass_through()
    rig.until(lambda: CONNECTED in rig.states)
    rig.send_ok(2, LEFT)
    rig.until(lambda: (2, "left") in observer.commands)
    # 유언 stop과 재접속 stop만 앞에 올 수 있다.
    assert set(observer.commands[:-1]) == {STOP_0} and observer.commands[-1] == (2, "left")


@needs_broker
def test_command_stuck_in_a_stalled_network_is_never_delivered_late(
    broker, proxy, observe, make_rig, fast_retry
):  # D-7
    """PUBACK이 없으면 실패로 알리고, TCP 버퍼에 남은 명령이 나중에 전달되지 않게 연결째 버린다."""
    observer, rig = observe(), make_rig(proxy.port).open()
    rig.states.clear()
    proxy.stall()
    began = time.monotonic()
    rig.link.send(1, FORWARD)
    rig.until(lambda: rig.results)
    assert rig.results == [(1, False, "응답 없음")]
    assert 1.9 < time.monotonic() - began < 4
    assert rig.states == [DISCONNECTED]
    proxy.pass_through()
    rig.until(lambda: CONNECTED in rig.states)
    rig.send_ok(2, LEFT)
    rig.until(lambda: (2, "left") in observer.commands)
    assert set(observer.commands[:-1]) == {STOP_0} and observer.commands[-1] == (2, "left")


@needs_broker
def test_resends_stuck_until_keepalive_are_never_delivered_late(broker, proxy, observe, make_rig, fast_retry):
    """재송신은 PUBACK이 없어 keepalive로만 끊김을 안다. 그동안 쌓인 재송신도 나중에 전달되면 안 된다."""
    observer, rig = observe(), make_rig(proxy.port, keepalive_s=1).open()
    rig.send_ok(1, FORWARD)
    rig.states.clear()
    proxy.stall()
    for _ in range(5):
        rig.link.resend(1, FORWARD)
    rig.until(lambda: DISCONNECTED in rig.states)
    proxy.pass_through()
    rig.until(lambda: CONNECTED in rig.states)
    rig.send_ok(2, LEFT)
    rig.until(lambda: (2, "left") in observer.commands)
    assert observer.commands.count((1, "forward")) == 1  # 멈추기 전에 보낸 것 하나뿐
    assert set(observer.commands[1:-1]) == {STOP_0}


@needs_broker
def test_held_button_does_not_move_the_vehicle_again(qtbot, broker, proxy, observe, fast_retry):
    """검토 초점 2: 화면에서 전진을 누른 채 브로커가 죽었다 살아나도 전진이 다시 나가지 않는다 (D-5)."""
    first = observe()
    base = Settings()
    ctx = build(replace(
        base, app=replace(base.app, link="mqtt"), mqtt=replace(base.mqtt, port=proxy.port, hold_repeat_ms=10)
    ))
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    ui = ctx.window.ui
    try:
        qtbot.mouseClick(ui.btnStart, Qt.LeftButton)
        qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=WAIT)
        qtbot.mousePress(ui.btnUp, Qt.LeftButton)
        qtbot.waitUntil(lambda: first.commands.count((1, "forward")) >= 5, timeout=WAIT)

        broker.stop()
        qtbot.waitUntil(lambda: ui.lblLinkState.text() == "● 연결 안 됨", timeout=WAIT)
        proxy.cut()
        broker.start()
        second = observe()
        proxy.pass_through()
        qtbot.waitUntil(lambda: ui.lblLinkState.text() == "● 연결됨", timeout=WAIT)

        assert ui.btnUp.isDown()
        qtbot.wait(300)  # 재송신이 살아 있었다면 30번쯤 나갔을 시간
        qtbot.mouseRelease(ui.btnUp, Qt.LeftButton)
        qtbot.mousePress(ui.btnLeft, Qt.LeftButton)  # 새로 누르면 정상 동작한다
        qtbot.mouseRelease(ui.btnLeft, Qt.LeftButton)
        qtbot.waitUntil(lambda: (3, "stop") in second.commands, timeout=WAIT)
        assert [c for c in second.commands if c != (2, "left")] == [STOP_0, (3, "stop")]
        assert (2, "left") in second.commands
    finally:
        assert ctx.shutdown() is True


# --- T-18: 유언과 종료 ---
@needs_broker
def test_killed_process_leaves_a_stop(broker, observe, make_rig):  # T-18
    observer = observe()
    child = subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("mqtt_link_child.py")), str(broker.port)],
        stdout=subprocess.PIPE,
    )
    try:
        assert child.stdout.readline().strip() == b"SENT"
    finally:
        child.kill()
        child.wait(10)
        child.stdout.close()
    make_rig(broker.port).until(lambda: len(observer.received) >= 2)
    assert observer.commands == [(1, "forward"), STOP_0]
    assert (observer.received[1].topic, observer.received[1].qos, observer.received[1].retain) == (COMMAND, 1, False)


@needs_broker
def test_normal_close_sends_no_will(broker, observe, make_rig):  # T-18, D-8
    observer, rig = observe(), make_rig(broker.port).open()
    rig.send_ok(1, FORWARD)
    rig.link.send(2, STOP)
    rig.link.close()  # 응답을 기다리는 명령이 있어도 끝까지 보내고 결과를 알린 뒤 닫는다
    assert rig.results == [(1, True, ""), (2, True, "")]
    assert rig.states[-1:] == [DISCONNECTED]
    other = make_rig(broker.port).open()  # 유언이 있었다면 이 명령보다 먼저 왔을 것이다
    other.send_ok(9, LEFT)
    rig.until(lambda: (9, "left") in observer.commands)
    assert observer.commands == [(1, "forward"), (2, "stop"), (9, "left")]


@needs_broker
def test_close_and_open_again_does_not_send_an_extra_stop(broker, observe, make_rig):  # D-4: 재접속일 때만
    observer, rig = observe(), make_rig(broker.port).open()
    rig.link.close()
    rig.link.close()
    rig.states.clear()
    rig.open().send_ok(1, FORWARD)
    rig.until(lambda: observer.received)
    assert observer.commands == [(1, "forward")]


@needs_broker
def test_stop_is_still_owed_when_the_session_restarts_after_a_drop(broker, proxy, observe, make_rig, fast_retry):
    """끊긴 채로 세션을 끝냈다 다시 시작해도, AGV가 정지를 못 받았을 수 있으므로 접속 직후 stop을 보낸다."""
    rig = make_rig(proxy.port).open()
    rig.send_ok(1, FORWARD)
    rig.states.clear()
    broker.stop()
    rig.until_state(DISCONNECTED)
    rig.link.close()
    broker.start()
    observer = observe()
    rig.states.clear()
    rig.open()
    rig.until(lambda: observer.received)
    assert observer.commands == [STOP_0]


@needs_broker
def test_close_in_a_stalled_network_is_bounded(proxy, make_rig):  # D-2, D-8
    rig = make_rig(proxy.port).open()
    proxy.stall()
    rig.link.send(1, STOP)
    began = time.monotonic()
    rig.link.close()
    assert 0.4 < time.monotonic() - began < 2
    assert rig.results == [(1, False, "응답 없음")] and rig.states[-1:] == [DISCONNECTED]


@needs_broker
def test_close_while_waiting_for_the_broker_answer_is_quick(proxy, make_rig):  # 검토 초점 3
    proxy.stall()  # TCP 접속은 되지만 CONNACK이 오지 않는다
    rig = make_rig(proxy.port)
    rig.link.open()
    rig._qtbot.wait(200)
    began = time.monotonic()
    rig.link.close()
    assert time.monotonic() - began < 1
    assert rig.states == [(LinkState.CONNECTING,), DISCONNECTED]


# --- 스레드 규칙 ---
class _Requester(QObject):
    open_requested = Signal()
    close_requested = Signal()
    send_requested = Signal(int, dict)
    resend_requested = Signal(int, dict)


@needs_broker
def test_link_slots_run_in_the_link_thread(qtbot, broker, observe, monkeypatch):  # 명세서 3.3 구현 규칙, 5.2
    agv, requester, link = observe(), _Requester(), MqttAgvLink("agv01", MqttSettings(port=broker.port))
    where = []  # (무엇, 실행된 스레드)
    link.state_changed.connect(lambda s: where.append((s.name, QThread.currentThread())), Qt.DirectConnection)
    link.command_result.connect(lambda *_: where.append(("result", QThread.currentThread())), Qt.DirectConnection)
    link.sensing_received.connect(lambda *_: where.append(("sensing", QThread.currentThread())), Qt.DirectConnection)
    encode = mqtt_agv_link.encode_command

    def recording_encode(payload, seq, now):  # send와 resend가 실행되는 스레드
        where.append((f"encode{seq}", QThread.currentThread()))
        return encode(payload, seq, now)

    monkeypatch.setattr(mqtt_agv_link, "encode_command", recording_encode)
    requester.open_requested.connect(link.open)
    requester.close_requested.connect(link.close)
    requester.send_requested.connect(link.send)
    requester.resend_requested.connect(link.resend)
    thread = QThread()
    link.moveToThread(thread)
    thread.start()

    def seen(name):
        return name in [what for what, _ in list(where)]

    try:
        requester.open_requested.emit()
        qtbot.waitUntil(lambda: seen("CONNECTED"), timeout=WAIT)
        requester.send_requested.emit(1, FORWARD)
        requester.resend_requested.emit(1, FORWARD)
        qtbot.waitUntil(lambda: len(agv.commands) == 2 and seen("result"), timeout=WAIT)

        def sensing_arrived():
            agv.publish(SENSING, b'{"data": {}}')
            return seen("sensing")

        qtbot.waitUntil(sensing_arrived, timeout=WAIT)
        requester.close_requested.emit()
        qtbot.waitUntil(lambda: seen("DISCONNECTED"), timeout=WAIT)
    finally:
        thread.quit()
        assert thread.wait(5000)
    assert {what for what, _ in where} == {
        "CONNECTING", "CONNECTED", "DISCONNECTED", "result", "sensing", "encode0", "encode1"
    }
    assert {t for _, t in where} == {thread}


@needs_broker
def test_paho_callbacks_only_emit_signals(broker, make_rig):  # 검토 초점 5, 5.2 규칙 4
    """paho 스레드에서 콜백이 불려도, 링크의 이벤트 루프가 돌기 전에는 아무것도 바뀌지 않는다."""
    rig = make_rig(broker.port).open()
    link, client = rig.link, rig.link._client
    message = type("Message", (), {"topic": SENSING, "payload": b'{"data": {}}'})()
    before = dict(vars(link))

    def call_from_another_thread():
        client.on_message(client, None, message)
        client.on_publish(client, None, 999, None, None)
        client.on_disconnect(client, None, None, "시험", None)

    worker = threading.Thread(target=call_from_another_thread)
    worker.start()
    worker.join()
    assert dict(vars(link)) == before and link._connected
    assert rig.sensing == [] and DISCONNECTED not in rig.states
    rig.until(lambda: rig.sensing and DISCONNECTED in rig.states)


# --- 전체 조립 ---
@needs_broker
def test_whole_program_over_mqtt(qtbot, broker, observe):  # T-04, T-08, FR-16
    agv = observe()
    base = Settings()
    ctx = build(replace(base, app=replace(base.app, link="mqtt"), mqtt=replace(base.mqtt, port=broker.port)))
    qtbot.addWidget(ctx.window)
    ctx.window.show()
    ui = ctx.window.ui

    def results():
        model = ui.tblCommand.model()
        return [(model.index(r, 2).data(), model.index(r, 3).data()) for r in range(model.rowCount())]

    try:
        assert isinstance(ctx.link, MqttAgvLink) and ctx.link.thread() is ctx.link_thread
        qtbot.mouseClick(ui.btnStart, Qt.LeftButton)
        qtbot.waitUntil(lambda: ctx.controller.state is SessionState.RUNNING, timeout=WAIT)
        qtbot.mousePress(ui.btnUp, Qt.LeftButton)
        qtbot.mouseRelease(ui.btnUp, Qt.LeftButton)
        qtbot.waitUntil(lambda: results() == [("정지", "전송됨"), ("전진", "전송됨")], timeout=WAIT)

        def sensing_shown():
            agv.publish(SENSING, b'{"data": {"battery": 87}}')
            return ui.tblSensing.model().rowCount() > 0

        qtbot.waitUntil(sensing_shown, timeout=WAIT)
        assert ui.tblSensing.model().index(0, 3).data() == "battery=87"
        qtbot.mousePress(ui.btnDown, Qt.LeftButton)  # 누른 채 창을 닫는다
    finally:
        assert ctx.shutdown() is True
    qtbot.waitUntil(lambda: (4, "stop") in agv.commands, timeout=WAIT)
    # 후진을 누르고 있는 동안의 재송신은 몇 번이든 나갈 수 있다.
    assert list(dict.fromkeys(agv.commands)) == [(1, "forward"), (2, "stop"), (3, "backward"), (4, "stop")]
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()
