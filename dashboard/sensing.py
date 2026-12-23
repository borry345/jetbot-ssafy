"""Firestore 센싱 문서를 화면용 기록으로 바꾼다. 없거나 형식이 다른 값은 None."""
import math
from datetime import datetime

_TEXT = ("state", "mode", "task", "last_stop", "result", "prompt", "prompt_choices")
_NUMBER = ("left_power", "right_power", "camera_fps", "prompt_id")
_FLAG = ("carrying", "stream")


def _text(value):
    return value if isinstance(value, str) else None


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def _flag(value):
    return value if isinstance(value, bool) else None


def normalize(doc_id: str, doc: dict | None) -> dict | None:
    """received_at이 없으면 순서를 정할 수 없으므로 None."""
    received_at = (doc or {}).get("received_at")
    if not isinstance(received_at, datetime):
        return None
    data = doc.get("data")
    if not isinstance(data, dict):
        data = {}
    fields = {key: _text(data.get(key)) for key in _TEXT}
    fields.update({key: _number(data.get(key)) for key in _NUMBER})
    fields.update({key: _flag(data.get(key)) for key in _FLAG})
    return {
        "id": doc_id,
        "t": int(received_at.timestamp() * 1000),
        "seq": _number(doc.get("seq")),
        "device_ts": _text(doc.get("device_ts")),
        "data": fields,
    }
