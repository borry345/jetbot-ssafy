"""설정 파일(config/config.toml) 로딩과 검증 (NFR-04, NFR-06)."""
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path


class ConfigError(Exception):
    """설정 파일이 잘못되었을 때. 메시지에 절과 항목 이름이 들어간다."""


@dataclass(frozen=True)
class AppSettings:
    agv_id: str = "agv01"
    table_rows: int = 15
    link: str = "mock"
    uploader: str = "mock"


@dataclass(frozen=True)
class MqttSettings:
    host: str = "127.0.0.1"
    port: int = 1883
    command_topic: str = "agv/{agv_id}/command"
    sensing_topic: str = "agv/{agv_id}/sensing"
    camera_topic: str = "agv/{agv_id}/camera"
    hold_repeat_ms: int = 200
    command_qos: int = 1
    sensing_qos: int = 0
    keepalive_s: int = 5


@dataclass(frozen=True)
class FirebaseSettings:
    credential_path: str = "secrets/service-account.json"
    queue_limit: int = 1000


@dataclass(frozen=True)
class MockSettings:
    sensing_interval_ms: int = 1000
    send_delay_ms: int = 0
    fail_sends: bool = False


@dataclass(frozen=True)
class Settings:
    app: AppSettings = AppSettings()
    mqtt: MqttSettings = MqttSettings()
    firebase: FirebaseSettings = FirebaseSettings()
    mock: MockSettings = MockSettings()


_SECTIONS = {"app": AppSettings, "mqtt": MqttSettings, "firebase": FirebaseSettings, "mock": MockSettings}
_CHOICES = {("app", "link"): ("mock", "mqtt"), ("app", "uploader"): ("mock", "firebase")}
_MINIMUMS = {
    ("app", "table_rows"): 1,
    ("mqtt", "port"): 1,
    ("mqtt", "hold_repeat_ms"): 0,
    ("mqtt", "command_qos"): 0,
    ("mqtt", "sensing_qos"): 0,
    ("mqtt", "keepalive_s"): 1,
    ("firebase", "queue_limit"): 1,
    ("mock", "sensing_interval_ms"): 1,
    ("mock", "send_delay_ms"): 0,
}
_MAXIMUMS = {("mqtt", "port"): 65535, ("mqtt", "command_qos"): 2, ("mqtt", "sensing_qos"): 2}
_PATH_PARTS = {("app", "agv_id")}  # 토픽과 문서 경로의 한 마디로 쓰이는 값


def _build_section(name: str, cls, values: dict):
    if not isinstance(values, dict):
        raise ConfigError(f"[{name}]: 절이어야 합니다")
    types = {f.name: f.type for f in fields(cls)}
    for key, value in values.items():
        where = f"[{name}] {key}"
        if key not in types:
            raise ConfigError(f"{where}: 알 수 없는 항목입니다")
        expected = types[key]
        # bool은 int의 하위 타입이라 따로 걸러야 한다.
        if type(value) is not expected:
            raise ConfigError(f"{where}: {expected.__name__} 값이어야 합니다 ({value!r})")
        choices = _CHOICES.get((name, key))
        if choices and value not in choices:
            raise ConfigError(f"{where}: {choices} 중 하나여야 합니다 ({value!r})")
        minimum = _MINIMUMS.get((name, key))
        if minimum is not None and value < minimum:
            raise ConfigError(f"{where}: {minimum} 이상이어야 합니다 ({value!r})")
        maximum = _MAXIMUMS.get((name, key))
        if maximum is not None and value > maximum:
            raise ConfigError(f"{where}: {maximum} 이하여야 합니다 ({value!r})")
        if (name, key) in _PATH_PARTS and (not value or any(char in "/+#" or char.isspace() for char in value)):
            raise ConfigError(f"{where}: 비어 있거나 '/', '+', '#', 공백이 들어갈 수 없습니다 ({value!r})")
    return cls(**values)


def load_settings(path: Path | None) -> Settings:
    """설정을 읽는다. path가 None이거나 파일이 없으면 기본값을 쓴다."""
    if path is None or not Path(path).is_file():
        return Settings()
    try:
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: TOML 문법 오류 ({error})") from error
    for name in raw:
        if name not in _SECTIONS:
            raise ConfigError(f"[{name}]: 알 수 없는 절입니다")
    return Settings(**{name: _build_section(name, cls, raw.get(name, {})) for name, cls in _SECTIONS.items()})
