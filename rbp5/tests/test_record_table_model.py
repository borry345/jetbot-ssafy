from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from agv_gui.domain.records import CommandRecord, CommandStatus, SensingRecord
from agv_gui.ui.record_table_model import (
    command_table_model,
    format_data,
    format_status,
    format_time,
    sensing_table_model,
)

T0 = datetime(2026, 12, 23, 10, 15, 30)


def command(seq, label="전진"):
    return CommandRecord(seq, T0 + timedelta(seconds=seq), "forward", label)


def row_text(model, row):
    return [model.index(row, column).data() for column in range(model.columnCount())]


def headers(model):
    return [model.headerData(c, Qt.Horizontal) for c in range(model.columnCount())]


def test_headers(qtbot):
    assert headers(command_table_model()) == ["번호", "시간", "명령", "결과"]
    assert headers(sensing_table_model()) == ["번호", "시간", "장치", "데이터"]


def test_command_row_text(qtbot):
    m = command_table_model()
    m.append(CommandRecord(12, T0, "forward", "전진"))
    assert row_text(m, 0) == ["12", "2026-12-23 10:15:30", "전진", "대기"]


def test_newest_record_is_top_row(qtbot):
    m = command_table_model()
    m.append(command(1))
    m.append(command(2, "정지"))
    assert [m.index(r, 0).data() for r in (0, 1)] == ["2", "1"]
    assert m.record_at(0).label == "정지"


def test_update_changes_status_text(qtbot):
    m = command_table_model()
    m.append(command(12))
    assert m.update(12, CommandStatus.SENT) is True
    assert m.index(0, 3).data() == "전송됨"
    assert m.update(12, CommandStatus.FAILED, "연결 끊김") is True
    assert m.index(0, 3).data() == "실패(연결 끊김)"


def test_update_emits_data_changed_for_that_row(qtbot):
    m = command_table_model()
    m.append(command(1))
    m.append(command(2))
    with qtbot.waitSignal(m.dataChanged) as blocker:
        m.update(1, CommandStatus.SENT)
    assert blocker.args[0].row() == 1 and blocker.args[1].row() == 1


def test_failed_row_has_foreground_color(qtbot):
    m = command_table_model()
    m.append(command(1))
    assert m.index(0, 3).data(Qt.ForegroundRole) is None
    m.update(1, CommandStatus.FAILED, "송신 실패")
    assert m.index(0, 3).data(Qt.ForegroundRole) == QColor("#B3261E")


def test_number_column_is_centered(qtbot):
    m = command_table_model()
    m.append(command(1))
    assert m.index(0, 0).data(Qt.TextAlignmentRole) == int(Qt.AlignCenter)


def test_update_unknown_or_evicted_seq_returns_false(qtbot):
    m = command_table_model()
    for seq in range(1, 17):
        m.append(command(seq))
    assert m.update(1, CommandStatus.SENT) is False
    assert m.update(999, CommandStatus.SENT) is False
    assert m.rowCount() == 15


def test_20_records_show_20_to_6_newest_first(qtbot):  # T-14
    m = command_table_model()
    for seq in range(1, 21):
        m.append(command(seq))
    assert m.rowCount() == 15
    assert [m.index(r, 0).data() for r in range(15)] == [str(n) for n in range(20, 5, -1)]


def test_maxlen_is_configurable(qtbot):
    m = sensing_table_model(maxlen=3)
    for seq in range(1, 6):
        m.append(SensingRecord(seq, T0, "agv01", {}))
    assert [m.index(r, 0).data() for r in range(m.rowCount())] == ["5", "4", "3"]


def test_sensing_row_text(qtbot):
    m = sensing_table_model()
    m.append(SensingRecord(57, datetime(2026, 12, 23, 10, 15, 31), "agv01", {"battery": 87, "speed": 0.4}))
    assert row_text(m, 0) == ["57", "2026-12-23 10:15:31", "agv01", "battery=87, speed=0.4"]


@pytest.mark.parametrize(
    "data, text",
    [
        ({}, ""),
        ({"pos": {"x": 1}}, "pos={'x': 1}"),
        ({"상태": "정상", "v": [1, 2]}, "상태=정상, v=[1, 2]"),
        ({"none": None}, "none=None"),
    ],
)
def test_format_data_never_fails(data, text):
    assert format_data(data) == text


def test_format_helpers():
    assert format_time(T0) == "2026-12-23 10:15:30"
    assert format_status(CommandStatus.PENDING, None) == "대기"
    assert format_status(CommandStatus.SENT, None) == "전송됨"
    assert format_status(CommandStatus.FAILED, None) == "실패"
    assert format_status(CommandStatus.FAILED, "연결 끊김") == "실패(연결 끊김)"


def test_model_signals_are_consistent(qtbot, qtmodeltester):
    m = command_table_model()
    for seq in range(1, 21):
        m.append(command(seq))
    qtmodeltester.check(m)
