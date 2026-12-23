from datetime import datetime

import pytest

from agv_gui.domain.records import SensingRecord
from agv_gui.domain.states import LinkState
from agv_gui.services.agv_link import AgvLink
from agv_gui.services.cloud_uploader import CloudUploader
from agv_gui.services.mock_agv_link import MockAgvLink
from agv_gui.services.mock_uploader import MockUploader

FORWARD = {"cmd": "forward"}


@pytest.fixture
def link(qtbot):
    link = MockAgvLink(sensing_interval_ms=5)
    yield link
    link.close()


def test_open_emits_connecting_then_connected(link, capture):
    states = capture(link.state_changed)
    link.open()
    assert states == [(LinkState.CONNECTING,), (LinkState.CONNECTED,)]


def test_close_emits_disconnected_and_is_idempotent(link, capture):
    link.open()
    states = capture(link.state_changed)
    link.close()
    link.close()
    assert states == [(LinkState.DISCONNECTED,), (LinkState.DISCONNECTED,)]


def test_open_twice_does_not_double_the_sensing(link, capture, qtbot):
    link.open()
    link.open()
    got = capture(link.sensing_received)
    qtbot.waitUntil(lambda: len(got) >= 2, timeout=2000)
    assert [args[1]["battery"] for args in got[:2]] == [100, 99]


def test_send_when_open_succeeds(link, capture):
    results = capture(link.command_result)
    link.open()
    link.send(1, FORWARD)
    assert results == [(1, True, "")]
    assert link.sent == [(1, FORWARD)]


def test_send_when_closed_fails(link, capture):
    results = capture(link.command_result)
    link.send(1, FORWARD)
    assert results == [(1, False, "연결 끊김")]
    assert link.sent == []


def test_send_with_fail_sends(qtbot, capture):
    link = MockAgvLink(fail_sends=True)
    results = capture(link.command_result)
    link.open()
    link.send(1, FORWARD)
    link.close()
    assert results == [(1, False, "송신 실패")]
    assert link.sent == []


def test_resend_records_without_result(link, capture):
    results = capture(link.command_result)
    link.open()
    link.resend(3, FORWARD)
    assert link.resent == [(3, FORWARD)]
    assert results == []


def test_resend_when_closed_is_dropped(link):
    link.resend(3, FORWARD)
    assert link.resent == []


def test_sensing_ticks_are_deterministic(link, capture, qtbot):
    REST = {"mode": "remote", "task": "", "carrying": False, "result": ""}
    got = capture(link.sensing_received)
    link.open()
    qtbot.waitUntil(lambda: len(got) >= 2, timeout=2000)
    assert got[0] == ("agv01", {"battery": 100, "speed": 0.1, **REST}, None)
    assert got[1] == ("agv01", {"battery": 99, "speed": 0.2, **REST}, None)


def test_no_sensing_before_open(link, capture, qtbot):
    got = capture(link.sensing_received)
    qtbot.wait(30)
    assert got == []


def test_simulate_drop_stops_sensing_and_fails_sends(link, capture, qtbot):
    link.open()
    states = capture(link.state_changed)
    results = capture(link.command_result)
    link.simulate_drop()
    got = capture(link.sensing_received)
    link.send(7, FORWARD)
    qtbot.wait(30)
    assert states == [(LinkState.DISCONNECTED,)]
    assert results == [(7, False, "연결 끊김")]
    assert got == []


def test_base_classes_raise_not_implemented(qtbot):
    with pytest.raises(NotImplementedError):
        AgvLink().open()
    with pytest.raises(NotImplementedError):
        AgvLink().send(1, FORWARD)
    with pytest.raises(NotImplementedError):
        CloudUploader().upload(None)


def test_mock_uploader_states_and_upload(qtbot, capture):
    uploader = MockUploader()
    states = capture(uploader.state_changed)
    record = SensingRecord(1, datetime(2026, 12, 23), "agv01", {"battery": 87})
    uploader.open()
    uploader.upload(record)
    uploader.close()
    assert states == [(LinkState.CONNECTED,), (LinkState.DISCONNECTED,)]
    assert uploader.uploaded == [record]


# --- 스레드 배치: 구현체의 Slot은 구현체가 사는 스레드에서 실행되어야 한다 (FR-03, NFR-01) ---
from PySide6.QtCore import QObject, QThread, Signal, Slot


class _Requester(QObject):
    open_requested = Signal()
    send_requested = Signal(int, dict)
    upload_requested = Signal(object)


class _RecordingLink(AgvLink):
    """새 구현체(P3의 MqttAgvLink 등)가 쓰게 될 방식 그대로 만든 최소 구현."""

    def __init__(self):
        super().__init__()
        self.threads = []

    @Slot()
    def open(self):
        self.threads.append(QThread.currentThread())

    @Slot(int, dict)
    def send(self, seq, payload):
        self.threads.append(QThread.currentThread())


class _RecordingUploader(CloudUploader):
    def __init__(self):
        super().__init__()
        self.threads = []

    @Slot(object)
    def upload(self, record):
        self.threads.append(QThread.currentThread())


@pytest.fixture
def worker(qtbot):
    thread = QThread()
    thread.start()
    yield thread
    thread.quit()
    assert thread.wait(3000)


def test_link_slots_run_in_the_link_thread(qtbot, worker):
    link, requester = _RecordingLink(), _Requester()
    requester.open_requested.connect(link.open)
    requester.send_requested.connect(link.send)
    link.moveToThread(worker)
    requester.open_requested.emit()
    requester.send_requested.emit(1, FORWARD)
    qtbot.waitUntil(lambda: len(link.threads) == 2, timeout=2000)
    assert link.threads == [worker, worker]


def test_uploader_slots_run_in_the_uploader_thread(qtbot, worker):
    uploader, requester = _RecordingUploader(), _Requester()
    requester.upload_requested.connect(uploader.upload)
    uploader.moveToThread(worker)
    requester.upload_requested.emit(None)
    qtbot.waitUntil(lambda: len(uploader.threads) == 1, timeout=2000)
    assert uploader.threads == [worker]


# --- 리뷰 지적: 며칠씩 켜 두어도 Mock의 기록이 끝없이 늘지 않아야 한다 ---
def test_mock_link_history_is_bounded(link):
    link.open()
    for seq in range(1, 1501):
        link.send(seq, {"cmd": "forward", "n": seq})
        link.resend(seq, {"n": seq})
    assert len(link.sent) == 1000 and link.sent[-1] == (1500, {"cmd": "forward", "n": 1500})
    assert len(link.resent) == 1000 and link.resent[-1] == (1500, {"n": 1500})


def test_mock_uploader_history_is_bounded(qtbot):
    uploader = MockUploader()
    for seq in range(1, 1501):
        uploader.upload(seq)
    assert len(uploader.uploaded) == 1000 and uploader.uploaded[-1] == 1500
