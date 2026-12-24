"""MQTT 페이로드 변환 (명세서 6.1.1, 6.1.2, 6.1.4)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from agv_gui.services.mqtt_codec import decode_sensing, encode_command, topic_for

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 23, 10, 15, 30, 987654, tzinfo=KST)


def test_command_matches_the_spec_example():  # 6.1.1
    raw = encode_command({"cmd": "forward"}, 12, NOW)
    assert isinstance(raw, bytes)
    assert json.loads(raw) == {"cmd": "forward", "seq": 12, "ts": "2026-12-23T10:15:30+09:00"}


def test_command_with_naive_time_gets_the_local_timezone():
    naive = datetime(2026, 12, 23, 10, 15, 30)
    ts = datetime.fromisoformat(json.loads(encode_command({"cmd": "stop"}, 1, naive))["ts"])
    assert ts.tzinfo is not None
    assert ts == naive.astimezone()


def test_command_carries_extra_keys_and_keeps_non_ascii():
    payload = {"cmd": "say", "text": "안녕", "level": 3}
    raw = encode_command(payload, 5, NOW)
    assert "안녕".encode("utf-8") in raw
    body = json.loads(raw)
    assert (body["text"], body["level"], body["seq"]) == ("안녕", 3, 5)
    assert payload == {"cmd": "say", "text": "안녕", "level": 3}  # 넘겨받은 payload는 바꾸지 않는다


def test_sensing_matches_the_spec_example():  # 6.1.2
    raw = b'{ "ts": "2026-12-23T10:15:31+09:00", "data": { "battery": 87, "speed": 0.4 } }'
    assert decode_sensing(raw) == ({"battery": 87, "speed": 0.4}, "2026-12-23T10:15:31+09:00")


def test_sensing_keeps_non_ascii():
    assert decode_sensing('{"data": {"상태": "정지"}}'.encode("utf-8")) == ({"상태": "정지"}, None)


@pytest.mark.parametrize("ts", ["", ', "ts": null', ', "ts": 1766452531', ', "ts": {}'])
def test_sensing_without_a_text_ts_gives_none(ts):  # D-11
    assert decode_sensing(b'{"data": {}' + ts.encode() + b"}") == ({}, None)


@pytest.mark.parametrize(
    "raw, reason",
    [
        (b"", "JSON"),
        (b"not json", "JSON"),
        (b'{"data": {', "JSON"),
        (b"\xff\xfe\x00", "UTF-8"),
        pytest.param(b"[" * 200_000, "JSON", id="too-deep"),
        (b"[1, 2]", "객체"),
        (b"3", "객체"),
        (b"null", "객체"),
        (b"{}", "data"),
        (b'{"ts": "2026-12-23T10:15:31+09:00"}', "data"),
        (b'{"data": null}', "data"),
        (b'{"data": [1]}', "data"),
        (b'{"data": "battery"}', "data"),
    ],
)
def test_malformed_sensing_is_rejected_with_a_reason(raw, reason):  # 6.1.4, D-11
    with pytest.raises(ValueError, match=reason):
        decode_sensing(raw)


def test_topic_for_fills_in_the_agv_id():
    assert topic_for("agv/{agv_id}/command", "agv01") == "agv/agv01/command"
    assert topic_for("fixed/topic", "agv01") == "fixed/topic"
