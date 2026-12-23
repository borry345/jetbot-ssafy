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
    link.resend(FORWARD)
    assert link.resent == [FORWARD]
    assert results == []


def test_resend_when_closed_is_dropped(link):
    link.resend(FORWARD)
    assert link.resent == []


def test_sensing_ticks_are_deterministic(link, capture, qtbot):
    got = capture(link.sensing_received)
    link.open()
    qtbot.waitUntil(lambda: len(got) >= 2, timeout=2000)
    assert got[0] == ("agv01", {"battery": 100, "speed": 0.1}, None)
    assert got[1] == ("agv01", {"battery": 99, "speed": 0.2}, None)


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
