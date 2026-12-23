from datetime import datetime

import pytest

from agv_gui.app.session_controller import SessionController
from agv_gui.domain.commands import CommandSpec, default_registry
from agv_gui.domain.records import SensingRecord
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.ui.record_table_model import command_table_model, sensing_table_model

NOW = datetime(2026, 12, 23, 10, 15, 30)
FORWARD, LEFT, STOP = {"cmd": "forward"}, {"cmd": "left"}, {"cmd": "stop"}


class Rig:
    """컨트롤러와 그 주변(모델, 방출 기록)을 묶은 테스트 도구."""

    def __init__(self, capture, hold_repeat_ms=0, registry=None, **options):
        self.commands = command_table_model()
        self.sensing = sensing_table_model()
        self.ctl = SessionController(
            registry or default_registry(), self.commands, self.sensing,
            hold_repeat_ms=hold_repeat_ms, clock=lambda: NOW, **options,
        )
        self.events = []  # 방출 순서 확인용: (이름, 인자...)
        for name in (
            "link_open_requested", "link_close_requested", "uploader_open_requested",
            "uploader_close_requested", "send_requested", "resend_requested", "upload_requested",
        ):
            getattr(self.ctl, name).connect(lambda *args, n=name: self.events.append((n, *args)))
        self.states = capture(self.ctl.session_state_changed)

    def named(self, name):
        return [event[1:] for event in self.events if event[0] == name]

    @property
    def sends(self):
        return self.named("send_requested")

    @property
    def resends(self):
        return self.named("resend_requested")  # (seq, payload)

    def run(self):
        self.ctl.start()
        self.ctl.on_link_state(LinkState.CONNECTED)
        self.ctl.on_cloud_state(LinkState.CONNECTED)

    def closed(self):
        self.ctl.on_link_state(LinkState.DISCONNECTED)
        self.ctl.on_cloud_state(LinkState.DISCONNECTED)

    def command_labels(self):
        return [self.commands.index(r, 2).data() for r in range(self.commands.rowCount())]


@pytest.fixture
def rig(qtbot, capture):
    return Rig(capture)


def test_initial_state_is_idle(rig):
    assert rig.ctl.state is SessionState.IDLE


def test_start_requests_opens_and_goes_starting_then_running(rig):
    rig.ctl.start()
    assert rig.ctl.state is SessionState.STARTING
    assert rig.events == [("link_open_requested",), ("uploader_open_requested",)]
    rig.ctl.on_link_state(LinkState.CONNECTED)
    assert rig.ctl.state is SessionState.RUNNING
    assert rig.states == [(SessionState.STARTING,), (SessionState.RUNNING,)]


def test_start_twice_requests_open_once(rig):
    rig.ctl.start()
    rig.ctl.start()
    assert rig.named("link_open_requested") == [()]


def test_commands_ignored_unless_running(rig):
    rig.ctl.on_command_pressed("forward")
    rig.ctl.start()
    rig.ctl.on_command_pressed("forward")
    assert rig.sends == [] and rig.commands.rowCount() == 0


def test_press_sends_drive_and_release_sends_stop(rig):  # T-04
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_released("forward")
    assert rig.sends == [(1, FORWARD), (2, STOP)]
    assert rig.command_labels() == ["정지", "전진"]
    assert [rig.commands.index(r, c).data() for r in (0, 1) for c in (0, 1, 3)] == [
        "2", "2026-12-23 10:15:30", "대기",
        "1", "2026-12-23 10:15:30", "대기",
    ]


def test_overlapping_holds_stop_only_on_active_release(rig):  # T-15
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("left")
    rig.ctl.on_command_released("forward")
    assert rig.sends == [(1, FORWARD), (2, LEFT)]
    rig.ctl.on_command_released("left")
    assert rig.sends == [(1, FORWARD), (2, LEFT), (3, STOP)]


def test_release_without_press_does_nothing(rig):
    rig.run()
    rig.ctl.on_command_released("forward")
    assert rig.sends == [] and rig.commands.rowCount() == 0


def test_input_interrupted_sends_stop_once(rig):  # T-16
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_input_interrupted()
    rig.ctl.on_input_interrupted()
    assert rig.sends == [(1, FORWARD), (2, STOP)]
    assert rig.command_labels() == ["정지", "전진"]


def test_input_interrupted_without_hold_does_nothing(rig):
    rig.run()
    rig.ctl.on_input_interrupted()
    assert rig.sends == []


def test_stop_while_holding_sends_stop_before_close(rig):  # T-16
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.events.clear()
    rig.ctl.stop()
    assert rig.events == [
        ("send_requested", 2, STOP),
        ("link_close_requested",),
        ("uploader_close_requested",),
    ]
    assert rig.ctl.state is SessionState.STOPPING


def test_late_release_after_stop_does_nothing(rig):  # Review Focus 1
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.stop()
    rig.closed()
    rig.ctl.on_command_released("forward")
    assert rig.sends == [(1, FORWARD), (2, STOP)]
    assert rig.ctl.state is SessionState.IDLE


def test_resend_repeats_without_adding_rows(qtbot, capture):  # T-17
    rig = Rig(capture, hold_repeat_ms=10)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    qtbot.waitUntil(lambda: len(rig.resends) >= 3, timeout=2000)
    assert rig.resends == [(1, FORWARD)] * len(rig.resends)  # 원래 명령의 번호 (6.1.1)
    assert rig.commands.rowCount() == 1
    rig.ctl.on_command_released("forward")
    count = len(rig.resends)
    qtbot.wait(50)
    assert len(rig.resends) == count


def test_resend_follows_active_command(qtbot, capture):
    rig = Rig(capture, hold_repeat_ms=10)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("left")
    before = len(rig.resends)
    qtbot.waitUntil(lambda: len(rig.resends) >= before + 2, timeout=2000)
    assert rig.resends[before:] == [(2, LEFT)] * (len(rig.resends) - before)


def test_resend_stops_when_session_stops(qtbot, capture):
    rig = Rig(capture, hold_repeat_ms=10)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.stop()
    count = len(rig.resends)
    qtbot.wait(50)
    assert len(rig.resends) == count


def test_zero_repeat_never_resends(rig, qtbot):
    rig.run()
    rig.ctl.on_command_pressed("forward")
    qtbot.wait(50)
    assert rig.resends == []


def test_click_command_sends_once_no_stop(qtbot, capture):
    registry = default_registry()
    registry.add(CommandSpec("horn", "경적", {"cmd": "horn"}))
    rig = Rig(capture, registry=registry)
    rig.run()
    rig.ctl.on_command_pressed("horn")
    rig.ctl.on_command_released("horn")
    assert rig.sends == [(1, {"cmd": "horn"})]
    assert rig.command_labels() == ["경적"]


def test_click_command_does_not_cancel_active_hold(qtbot, capture):
    registry = default_registry()
    registry.add(CommandSpec("horn", "경적", {"cmd": "horn"}))
    rig = Rig(capture, registry=registry)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("horn")
    rig.ctl.on_command_released("forward")
    assert [payload["cmd"] for _, payload in rig.sends] == ["forward", "horn", "stop"]


def test_unknown_command_id_is_ignored(rig):
    rig.run()
    rig.ctl.on_command_pressed("warp")
    assert rig.sends == [] and rig.commands.rowCount() == 0


def test_command_result_updates_row(rig):
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_released("forward")
    rig.ctl.on_command_result(1, True, "")
    rig.ctl.on_command_result(2, False, "연결 끊김")
    assert [rig.commands.index(r, 3).data() for r in (0, 1)] == ["실패(연결 끊김)", "전송됨"]


def test_result_for_evicted_row_is_ignored(rig):  # Review Focus 3
    rig.run()
    for _ in range(8):
        rig.ctl.on_command_pressed("forward")
        rig.ctl.on_command_released("forward")
    rig.ctl.on_command_result(1, True, "")
    assert rig.commands.rowCount() == 15


def test_sensing_gets_seq_time_and_upload(rig):
    rig.run()
    rig.ctl.on_sensing("agv01", {"battery": 87}, None)
    rig.ctl.on_sensing("agv01", {"battery": 86}, "2026-12-23T10:15:31+09:00")
    assert [rig.sensing.index(0, c).data() for c in range(4)] == ["2", "2026-12-23 10:15:30", "agv01", "battery=86"]
    uploads = [args[0] for args in rig.named("upload_requested")]
    assert uploads == [
        SensingRecord(1, NOW, "agv01", {"battery": 87}, None),
        SensingRecord(2, NOW, "agv01", {"battery": 86}, "2026-12-23T10:15:31+09:00"),
    ]


def test_sensing_ignored_when_not_running(rig):
    rig.ctl.on_sensing("agv01", {"battery": 87}, None)
    assert rig.sensing.rowCount() == 0 and rig.named("upload_requested") == []


def test_link_drop_keeps_running(rig):
    rig.run()
    rig.ctl.on_link_state(LinkState.DISCONNECTED)
    assert rig.ctl.state is SessionState.RUNNING


def test_stop_goes_idle_when_both_closed(rig):
    rig.run()
    rig.ctl.stop()
    rig.ctl.on_link_state(LinkState.DISCONNECTED)
    assert rig.ctl.state is SessionState.STOPPING
    rig.ctl.on_cloud_state(LinkState.DISCONNECTED)
    assert rig.ctl.state is SessionState.IDLE
    assert rig.states[-2:] == [(SessionState.STOPPING,), (SessionState.IDLE,)]


def test_stop_when_idle_does_nothing(rig):
    rig.ctl.stop()
    assert rig.events == [] and rig.states == []


def test_stop_during_starting_returns_to_idle(rig):  # Review Focus 2
    rig.ctl.start()
    rig.ctl.stop()
    assert rig.ctl.state is SessionState.STOPPING
    rig.closed()
    assert rig.ctl.state is SessionState.IDLE


def test_late_connected_during_stopping_does_not_resume(rig):  # Review Focus 2
    rig.ctl.start()
    rig.ctl.stop()
    rig.ctl.on_link_state(LinkState.CONNECTED)
    assert rig.ctl.state is SessionState.STOPPING
    rig.closed()
    assert rig.ctl.state is SessionState.IDLE


def test_start_during_stopping_is_ignored(rig):  # Review Focus 2
    rig.run()
    rig.ctl.stop()
    rig.events.clear()
    rig.ctl.start()
    assert rig.events == [] and rig.ctl.state is SessionState.STOPPING


def test_cloud_error_does_not_block_idle(rig):
    rig.ctl.start()
    rig.ctl.on_link_state(LinkState.CONNECTED)
    rig.ctl.on_cloud_state(LinkState.ERROR)
    assert rig.ctl.state is SessionState.RUNNING
    rig.ctl.stop()
    rig.ctl.on_link_state(LinkState.DISCONNECTED)
    assert rig.ctl.state is SessionState.IDLE


def test_numbers_continue_after_restart(rig):  # T-14
    rig.run()
    for _ in range(10):
        rig.ctl.on_command_pressed("forward")
        rig.ctl.on_command_released("forward")
    rig.ctl.on_sensing("agv01", {}, None)
    rig.ctl.stop()
    rig.closed()
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_sensing("agv01", {}, None)
    assert rig.sends[-1] == (21, FORWARD)
    assert [rig.commands.index(r, 0).data() for r in range(15)] == [str(n) for n in range(21, 6, -1)]
    assert rig.sensing.index(0, 0).data() == "2"


# --- 리뷰 지적: 서로 다른 release 명령을 가진 hold 명령이 겹칠 때 ---
def lift_registry():
    registry = default_registry()
    registry.add(CommandSpec("lift_stop", "리프트 정지", {"cmd": "lift_stop"}, visible=False))
    registry.add(CommandSpec("lift_up", "리프트 상승", {"cmd": "lift_up"}, mode="hold", release_id="lift_stop"))
    return registry


def test_hold_with_other_release_stops_the_previous_hold_first(qtbot, capture):
    rig = Rig(capture, registry=lift_registry())
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("lift_up")
    rig.ctl.on_command_released("forward")
    rig.ctl.on_command_released("lift_up")
    assert [payload["cmd"] for _, payload in rig.sends] == ["forward", "stop", "lift_up", "lift_stop"]


def test_hold_with_same_release_still_switches_without_stop(qtbot, capture):  # FR-17 유지
    rig = Rig(capture, registry=lift_registry())
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("left")
    assert [payload["cmd"] for _, payload in rig.sends] == ["forward", "left"]


def test_controller_rejects_registry_with_unknown_release_id(qtbot):
    registry = default_registry()
    registry.add(CommandSpec("lift_up", "리프트 상승", {"cmd": "lift_up"}, mode="hold", release_id="nope"))
    with pytest.raises(ValueError, match="nope"):
        SessionController(registry, command_table_model(), sensing_table_model())


# --- D-1: 재송신은 원래 명령의 번호를 쓴다 ---
def test_resend_keeps_the_hold_seq_when_a_click_command_comes_between(qtbot, capture):
    registry = default_registry()
    registry.add(CommandSpec("horn", "경적", {"cmd": "horn"}))
    rig = Rig(capture, hold_repeat_ms=10, registry=registry)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("horn")
    before = len(rig.resends)
    qtbot.waitUntil(lambda: len(rig.resends) >= before + 2, timeout=2000)
    assert set(seq for seq, _ in rig.resends) == {1}


# --- D-3: 서비스가 닫힘 응답을 주지 않아도 STOPPING에 갇히지 않는다 ---
def test_stopping_gives_up_after_the_timeout(qtbot, capture, caplog):
    rig = Rig(capture, stopping_timeout_ms=30)
    rig.run()
    rig.ctl.stop()
    assert rig.ctl.state is SessionState.STOPPING
    qtbot.waitUntil(lambda: rig.ctl.state is SessionState.IDLE, timeout=2000)
    assert [r.levelname for r in caplog.records] == ["WARNING"]
    rig.run()  # 다시 시작할 수 있다
    assert rig.ctl.state is SessionState.RUNNING


def test_stopping_timer_does_not_fire_after_a_normal_stop(qtbot, capture, caplog):
    rig = Rig(capture, stopping_timeout_ms=30)
    rig.run()
    rig.ctl.stop()
    rig.closed()
    rig.run()
    count = len(rig.states)
    qtbot.wait(80)
    assert rig.ctl.state is SessionState.RUNNING and len(rig.states) == count
    assert caplog.records == []


def test_default_stopping_timeout_is_three_seconds(rig):
    rig.run()
    rig.ctl.stop()
    timer = rig.ctl._stopping_timer
    assert timer.interval() == 3000 and timer.isSingleShot() and timer.isActive()
    rig.closed()
    assert not timer.isActive()


# --- D-5: 연결이 끊기면 진행 중이던 누름은 버린다 ---
@pytest.mark.parametrize("state", [LinkState.DISCONNECTED, LinkState.CONNECTING, LinkState.ERROR])
def test_link_drop_abandons_the_hold(qtbot, capture, state):
    rig = Rig(capture, hold_repeat_ms=10)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    qtbot.waitUntil(lambda: len(rig.resends) >= 1, timeout=2000)
    rig.ctl.on_link_state(state)
    rig.ctl.on_link_state(LinkState.CONNECTED)  # 버튼은 아직 누르고 있다
    count = len(rig.resends)
    qtbot.wait(50)
    rig.ctl.on_command_released("forward")
    rig.ctl.on_input_interrupted()
    assert len(rig.resends) == count
    assert rig.sends == [(1, FORWARD)] and rig.command_labels() == ["전진"]
    assert rig.ctl.state is SessionState.RUNNING


def test_failed_hold_command_is_abandoned(qtbot, capture):
    rig = Rig(capture, hold_repeat_ms=10)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_result(1, False, "연결 끊김")
    count = len(rig.resends)
    qtbot.wait(50)
    rig.ctl.on_command_released("forward")
    assert len(rig.resends) == count
    assert rig.sends == [(1, FORWARD)] and rig.command_labels() == ["전진"]


def test_failure_of_another_command_keeps_the_hold(rig):
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_command_pressed("left")
    rig.ctl.on_command_result(1, False, "응답 없음")  # 지금 유효한 것은 2번이다
    rig.ctl.on_command_result(2, True, "")
    rig.ctl.on_command_released("left")
    assert rig.sends == [(1, FORWARD), (2, LEFT), (3, STOP)]


def test_new_press_works_after_reconnect(qtbot, capture):
    rig = Rig(capture, hold_repeat_ms=10)
    rig.run()
    rig.ctl.on_command_pressed("forward")
    rig.ctl.on_link_state(LinkState.DISCONNECTED)
    rig.ctl.on_link_state(LinkState.CONNECTED)
    rig.ctl.on_command_released("forward")
    before = len(rig.resends)
    rig.ctl.on_command_pressed("left")
    qtbot.waitUntil(lambda: len(rig.resends) >= before + 1, timeout=2000)
    rig.ctl.on_command_released("left")
    assert rig.resends[before] == (2, LEFT)
    assert rig.sends == [(1, FORWARD), (2, LEFT), (3, STOP)]
