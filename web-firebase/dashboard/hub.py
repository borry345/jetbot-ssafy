"""최근 기록을 보관하고 접속한 브라우저(구독자)에게 새 기록을 나눠 준다."""
import queue
import threading


class Hub:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._lock = threading.Lock()
        self._records: dict[str, dict] = {}
        self._subscribers: set[queue.Queue] = set()
        self._error = ""

    def records(self) -> list[dict]:
        with self._lock:
            return self._sorted()

    def _sorted(self) -> list[dict]:
        return sorted(self._records.values(), key=lambda r: r["t"])

    def publish(self, records: list[dict]) -> None:
        with self._lock:
            fresh = {r["id"]: r for r in records if self._records.get(r["id"]) != r}
            self._records.update(fresh)
            self._records = {r["id"]: r for r in self._sorted()[-self.limit:]}
            added = sorted((r for i, r in fresh.items() if i in self._records), key=lambda r: r["t"])
            if added:
                self._error = ""
                self._send("records", {"records": added})

    def set_error(self, message: str) -> None:
        with self._lock:
            self._error = message
            self._send("fault", {"message": message})

    def subscribe(self) -> tuple[queue.Queue, dict]:
        """이후 변경이 쌓이는 큐와, 지금까지의 상태를 함께 돌려준다."""
        with self._lock:
            subscriber: queue.Queue = queue.Queue(maxsize=600)
            self._subscribers.add(subscriber)
            return subscriber, {"records": self._sorted(), "error": self._error}

    def unsubscribe(self, subscriber: queue.Queue) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def is_subscribed(self, subscriber: queue.Queue) -> bool:
        with self._lock:
            return subscriber in self._subscribers

    def _send(self, event: str, payload: dict) -> None:
        for subscriber in list(self._subscribers):
            try:
                subscriber.put_nowait((event, payload))
            except queue.Full:  # 오래 읽지 않은 접속은 끊는다. 브라우저가 다시 접속한다.
                self._subscribers.discard(subscriber)
