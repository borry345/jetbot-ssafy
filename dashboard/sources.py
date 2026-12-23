"""기록 공급원: Firestore 실시간 리스너, 또는 장비 없이 화면을 확인하는 데모."""
import logging
import math
import threading
import time
from datetime import datetime, timedelta, timezone

from dashboard.hub import Hub
from dashboard.sensing import normalize

log = logging.getLogger(__name__)

CHECK_S = 5
RETRY_FIRST_S = 30   # 다시 구독하면 최근 기록을 다시 읽으므로(최대 limit건) 자주 하지 않는다
RETRY_MAX_S = 300


class FirestoreSource:
    def __init__(self, hub: Hub, key_path: str, agv_id: str) -> None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        app = firebase_admin.initialize_app(credentials.Certificate(key_path))
        collection = firestore.client(app).collection(f"agvs/{agv_id}/sensing")
        self._query = collection.order_by("received_at", direction=firestore.Query.DESCENDING).limit(hub.limit)
        self._hub = hub
        self._watch = None

    def start(self) -> None:
        # 키, 권한, 연결 문제를 시작할 때 바로 알린다(읽기 1건).
        self._query.limit(1).get(timeout=15)
        self._subscribe()
        threading.Thread(target=self._keep_alive, daemon=True).start()

    def _subscribe(self) -> None:
        self._watch = self._query.on_snapshot(self._on_snapshot)

    def _on_snapshot(self, docs, changes, read_time) -> None:
        records = [
            normalize(change.document.id, change.document.to_dict())
            for change in changes
            if change.type.name != "REMOVED"  # limit 밖으로 밀려난 문서
        ]
        self._hub.publish([r for r in records if r is not None])

    def _keep_alive(self) -> None:
        delay = RETRY_FIRST_S
        while True:
            time.sleep(CHECK_S)
            if self._watch.is_active:
                delay = RETRY_FIRST_S
                continue
            log.warning("Firestore 구독이 끊겼습니다. %d초 뒤 다시 시도합니다", delay)
            self._hub.set_error("Firestore 구독이 끊겼습니다. 다시 연결하는 중입니다")
            time.sleep(delay)
            delay = min(delay * 2, RETRY_MAX_S)
            try:
                self._watch.unsubscribe()
                self._subscribe()
                self._hub.set_error("")
            except Exception as error:
                log.warning("다시 구독하지 못했습니다: %s", type(error).__name__)


def demo_record(step: int, at: datetime) -> dict:
    """60초를 한 바퀴로 대기 → 전진 → 회전 → 집기 → 후진을 흉내 낸다."""
    phase = step % 60
    wobble = 0.02 * math.sin(step / 3)
    state, mode, task, left, right = "stop", "idle", "대기", 0.0, 0.0
    if 8 <= phase < 24:
        state, mode, task, left, right = "forward", "auto", "빨간 지점으로 이동", 0.3 + wobble, 0.3 - wobble
    elif 24 <= phase < 32:
        state, mode, task, left, right = "left", "auto", "정렬", -0.22, 0.22
    elif 32 <= phase < 44:
        mode, task = "auto", "지우개 집기"
    elif 44 <= phase < 54:
        state, mode, task, left, right = "backward", "remote", "대기", -0.25 + wobble, -0.25
    asking = 38 <= phase < 43
    data = {
        "state": state, "mode": mode, "task": task, "carrying": 41 <= phase < 58,
        "left_power": round(left, 2), "right_power": round(right, 2),
        "camera_fps": round(21.5 + 1.2 * math.sin(step / 7), 1),
        "last_stop": "원격 정지", "stream": True,
        "result": "#20 pickup 실행 중" if 32 <= phase < 44 else "#20 pickup 완료",
        "prompt": "지우개를 찾지 못했습니다. 다시 시도할까요?" if asking else "",
        "prompt_id": 3 if asking else 0,
        "prompt_choices": "retry,cancel" if asking else "",
    }
    doc = {"seq": step + 1, "received_at": at, "device_ts": at.isoformat(timespec="seconds"), "data": data}
    return normalize(f"demo-{step}", doc)


class DemoSource:
    def __init__(self, hub: Hub) -> None:
        self._hub = hub

    def start(self) -> None:
        now = datetime.now(timezone.utc).astimezone()
        count = self._hub.limit
        self._hub.publish([demo_record(i, now - timedelta(seconds=count - 1 - i)) for i in range(count)])
        threading.Thread(target=self._run, args=(count,), daemon=True).start()

    def _run(self, step: int) -> None:
        while True:
            time.sleep(1)
            self._hub.publish([demo_record(step, datetime.now(timezone.utc).astimezone())])
            step += 1
