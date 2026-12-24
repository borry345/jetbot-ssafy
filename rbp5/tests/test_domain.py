from dataclasses import FrozenInstanceError
from datetime import datetime

import pytest

from agv_gui.domain.commands import CommandRegistry, CommandSpec, default_registry
from agv_gui.domain.recent_buffer import RecentBuffer
from agv_gui.domain.records import CommandRecord, CommandStatus, SensingRecord
from agv_gui.domain.sequence import SequenceCounter
from agv_gui.domain.states import LinkState, SessionState


def filled(count, maxlen=15):
    buffer = RecentBuffer(maxlen)
    for i in range(1, count + 1):
        buffer.append(i)
    return buffer


def test_buffer_keeps_latest_15_newest_first():  # T-01
    b = filled(16)
    assert len(b) == 15
    assert b.newest_first() == list(range(16, 1, -1))


def test_buffer_20_items_shows_20_down_to_6():  # T-14
    assert filled(20).newest_first() == list(range(20, 5, -1))


def test_buffer_append_reports_eviction():
    b = RecentBuffer(15)
    assert [b.append(i) for i in range(1, 17)] == [False] * 15 + [True]


def test_buffer_replace_keeps_position():
    b = filled(3)
    assert b.replace(2, "two") is True
    assert b.newest_first() == [3, "two", 1]


def test_buffer_replace_missing_item_returns_false():
    b = filled(3)
    assert b.replace(99, "x") is False
    assert b.newest_first() == [3, 2, 1]


def test_buffer_rejects_maxlen_below_1():
    with pytest.raises(ValueError):
        RecentBuffer(0)


def test_sequence_starts_at_1_and_increments():
    counter = SequenceCounter()
    assert [counter.next(), counter.next(), counter.next()] == [1, 2, 3]


def test_command_record_defaults_and_frozen():
    record = CommandRecord(1, datetime(2026, 12, 23), "forward", "전진")
    assert record.status is CommandStatus.PENDING and record.error is None
    with pytest.raises(FrozenInstanceError):
        record.status = CommandStatus.SENT


def test_sensing_record_is_frozen():
    record = SensingRecord(1, datetime(2026, 12, 23), "agv01", {"battery": 87})
    assert record.device_ts is None
    with pytest.raises(FrozenInstanceError):
        record.seq = 2


def test_states_have_spec_members():
    assert [s.name for s in SessionState] == ["IDLE", "STARTING", "RUNNING", "STOPPING"]
    assert [s.name for s in LinkState] == ["DISCONNECTED", "CONNECTING", "CONNECTED", "ERROR"]


def test_default_registry_drive_commands():
    r = default_registry()
    visible = [s for s in r.by_group("drive") if s.visible]
    assert [s.id for s in visible] == ["forward", "backward", "left", "right"]
    assert [s.label for s in visible] == ["전진", "후진", "좌회전", "우회전"]
    assert [s.slot for s in visible] == ["up", "down", "left", "right"]
    assert [s.shortcut for s in visible] == ["Up", "Down", "Left", "Right"]
    forward = r.get("forward")
    assert forward.mode == "hold" and forward.release_id == "stop"
    assert forward.payload == {"cmd": "forward"}


def test_default_registry_stop_is_hidden():
    stop = default_registry().get("stop")
    assert stop.visible is False
    assert stop.label == "정지" and stop.payload == {"cmd": "stop"}


def test_registry_rejects_duplicate_id():
    r = default_registry()
    with pytest.raises(ValueError):
        r.add(CommandSpec("forward", "또 전진", {"cmd": "forward"}))


def test_registry_get_unknown_raises_keyerror():
    with pytest.raises(KeyError):
        CommandRegistry().get("nope")


def test_registry_by_group_keeps_registration_order():
    r = CommandRegistry([CommandSpec("b", "B", {}), CommandSpec("a", "A", {})])
    assert [s.id for s in r.by_group("extra")] == ["b", "a"]
    assert r.by_group("drive") == []


def test_hold_spec_requires_release_id():
    with pytest.raises(ValueError):
        CommandSpec("lift", "리프트", {"cmd": "lift"}, mode="hold")


def test_spec_rejects_unknown_mode():
    with pytest.raises(ValueError):
        CommandSpec("x", "X", {}, mode="toggle")


def test_spec_defaults_to_click_extra():
    spec = CommandSpec("horn", "경적", {"cmd": "horn"})
    assert (spec.mode, spec.group, spec.visible) == ("click", "extra", True)


def test_registry_validate_accepts_defaults():
    default_registry().validate()


def test_registry_validate_names_unknown_release_id():
    r = default_registry()
    r.add(CommandSpec("lift_up", "리프트 상승", {"cmd": "lift_up"}, mode="hold", release_id="nope"))
    with pytest.raises(ValueError, match="lift_up.*nope"):
        r.validate()
