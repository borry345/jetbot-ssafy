from pathlib import Path

import pytest

from agv_gui.config import ConfigError, Settings, load_settings

EXAMPLE = Path(__file__).resolve().parents[1] / "config" / "config.example.toml"


def write(tmp_path, body):
    path = tmp_path / "config.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_missing_file_gives_defaults(tmp_path):
    s = load_settings(tmp_path / "none.toml")
    assert (s.app.agv_id, s.app.link, s.app.uploader, s.app.table_rows) == ("agv01", "mock", "mock", 15)
    assert s.mqtt.hold_repeat_ms == 200
    assert (s.mqtt.command_qos, s.mqtt.sensing_qos, s.mqtt.keepalive_s) == (1, 0, 5)
    assert (s.mock.sensing_interval_ms, s.mock.send_delay_ms, s.mock.fail_sends) == (1000, 0, False)


def test_none_path_gives_defaults(tmp_path):
    assert load_settings(None) == load_settings(tmp_path / "none.toml")


def test_example_file_matches_defaults():
    assert load_settings(EXAMPLE) == load_settings(None)


def test_partial_file_overrides_only_given(tmp_path):
    s = load_settings(write(tmp_path, '[app]\ntable_rows = 5\n[mock]\nsend_delay_ms = 3000\n'))
    assert s.app.table_rows == 5 and s.mock.send_delay_ms == 3000
    assert s.app.agv_id == "agv01" and s.mqtt.port == 1883 and s.firebase.queue_limit == 1000


def test_settings_is_frozen():
    s = load_settings(None)
    assert isinstance(s, Settings)
    with pytest.raises(Exception):
        s.app.link = "mqtt"


@pytest.mark.parametrize(
    "body, needle",
    [
        ('[app]\nlink = "serial"', "link"),
        ('[app]\nuploader = "s3"', "uploader"),
        ("[app]\ntable_rows = 0", "table_rows"),
        ('[app]\ntable_rows = "many"', "table_rows"),
        ("[mqtt]\nhold_repeat_ms = -1", "hold_repeat_ms"),
        ("[mqtt]\ncommand_qos = 3", "command_qos"),
        ("[mqtt]\ncommand_qos = -1", "command_qos"),
        ("[mqtt]\nsensing_qos = 3", "sensing_qos"),
        ("[mqtt]\nsensing_qos = -1", "sensing_qos"),
        ("[mqtt]\nkeepalive_s = 0", "keepalive_s"),
        ("[mock]\nsensing_interval_ms = 0", "sensing_interval_ms"),
        ("[mock]\nsend_delay_ms = -5", "send_delay_ms"),
        ('[mock]\nfail_sends = "yes"', "fail_sends"),
        ("[app]\ncolour = 1", "colour"),
        ("[oops]\nx = 1", "oops"),
        ("[app\n", "TOML"),
    ],
)
def test_invalid_config_names_the_item(tmp_path, body, needle):
    with pytest.raises(ConfigError) as error:
        load_settings(write(tmp_path, body))
    assert needle in str(error.value)


def test_qos_and_keepalive_are_read_and_range_is_explained(tmp_path):
    s = load_settings(write(tmp_path, "[mqtt]\ncommand_qos = 2\nsensing_qos = 1\nkeepalive_s = 1"))
    assert (s.mqtt.command_qos, s.mqtt.sensing_qos, s.mqtt.keepalive_s) == (2, 1, 1)
    with pytest.raises(ConfigError, match=r"\[mqtt\] command_qos: 2 이하"):
        load_settings(write(tmp_path, "[mqtt]\ncommand_qos = 3"))


@pytest.mark.parametrize(
    "body, message",
    [
        ("[mqtt]\nport = 0", "[mqtt] port: 1 이상이어야 합니다"),
        ("[mqtt]\nport = 65536", "[mqtt] port: 65535 이하여야 합니다"),
        ('[app]\nagv_id = ""', "[app] agv_id: "),
        ('[app]\nagv_id = "a/b"', "[app] agv_id: "),
        ('[app]\nagv_id = "a b"', "[app] agv_id: "),
        ('[app]\nagv_id = "a\\tb"', "[app] agv_id: "),
        ('[app]\nagv_id = "agv+"', "[app] agv_id: "),  # MQTT 와일드카드는 발행 토픽에 쓸 수 없다
        ('[app]\nagv_id = "#"', "[app] agv_id: "),
    ],
)
def test_port_range_and_agv_id_are_checked(tmp_path, body, message):  # F-11: 토픽과 문서 경로에 들어간다
    with pytest.raises(ConfigError) as error:
        load_settings(write(tmp_path, body))
    assert str(error.value).startswith(message)


@pytest.mark.parametrize("port", [1, 65535])
def test_port_limits_are_allowed(tmp_path, port):
    assert load_settings(write(tmp_path, f"[mqtt]\nport = {port}")).mqtt.port == port
