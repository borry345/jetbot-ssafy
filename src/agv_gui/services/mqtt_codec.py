"""MQTT 메시지와 프로그램 안 데이터 사이의 변환 (명세서 6.1).

Qt와 paho를 모른다. AGV 쪽 규약이 달라지면 이 파일과 설정만 고친다.
"""
import json
from datetime import datetime


def topic_for(template: str, agv_id: str) -> str:
    return template.replace("{agv_id}", agv_id)


def encode_command(payload: dict, seq: int, now: datetime) -> bytes:
    """명령 페이로드 (6.1.1). now에 시간대가 없으면 로컬 시간대로 본다."""
    if now.tzinfo is None:
        now = now.astimezone()
    body = {**payload, "seq": seq, "ts": now.isoformat(timespec="seconds")}
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def decode_sensing(raw: bytes) -> tuple[dict, str | None]:
    """센싱 페이로드 (6.1.2)를 (data, ts)로 바꾼다. 형식이 틀리면 ValueError(사유)."""
    try:
        body = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise ValueError(f"UTF-8이 아닙니다 ({error})") from error
    except (ValueError, RecursionError) as error:  # RecursionError: 지나치게 깊이 중첩된 JSON
        raise ValueError(f"JSON이 아닙니다 ({error})") from error
    if not isinstance(body, dict):
        raise ValueError("JSON 객체가 아닙니다")
    data = body.get("data")
    if not isinstance(data, dict):
        raise ValueError("data가 객체가 아니거나 없습니다")
    ts = body.get("ts")
    return data, ts if isinstance(ts, str) else None
