"""클라우드로 보낼 기록의 대기열과 문서 변환 (명세서 6.2). Qt와 firebase를 모른다."""
import secrets
import string
from collections import deque

from agv_gui.domain.records import SensingRecord

_ID_CHARS = string.ascii_letters + string.digits
_ID_LENGTH = 20  # Firestore의 자동 ID와 같은 모양


def to_document(record: SensingRecord) -> dict:
    """기록 1건을 저장할 문서로 바꾼다. received_at에 시간대가 없으면 로컬 시간대로 본다."""
    received_at = record.received_at
    if received_at.tzinfo is None:
        received_at = received_at.astimezone()
    return {
        "seq": record.seq,
        "received_at": received_at,
        "device_ts": record.device_ts,
        "data": dict(record.data),
    }


class UploadQueue:
    """상한이 있는 대기열. 문서 ID는 넣을 때 한 번 정해지므로 다시 보내도 같은 문서를 덮어쓴다."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._items: deque[tuple[str, dict]] = deque()
        self._front = 0      # 맨 앞 항목이 지금까지 넣은 것 중 몇 번째인지
        self._peeked_at = 0  # 마지막 peek_batch 때의 _front

    def __len__(self) -> int:
        return len(self._items)

    def put(self, record: SensingRecord) -> int:
        """맨 뒤에 넣는다. 상한을 넘으면 가장 오래된 것부터 버리고 그 건수를 돌려준다."""
        doc_id = "".join(secrets.choice(_ID_CHARS) for _ in range(_ID_LENGTH))
        self._items.append((doc_id, to_document(record)))
        dropped = max(0, len(self._items) - self._limit)
        self._remove(dropped)
        return dropped

    def peek_batch(self, n: int) -> list[tuple[str, dict]]:
        """앞에서 최대 n건을 (문서 ID, 문서)로 본다. 꺼내지는 않는다."""
        self._peeked_at = self._front
        return [self._items[i] for i in range(min(n, len(self._items)))]

    def commit(self, n: int) -> None:
        """마지막 peek_batch의 앞 n건을 제거한다. 그사이 상한 때문에 버려진 것은 빼고 센다."""
        self._remove(max(0, self._peeked_at + n - self._front))

    def _remove(self, n: int) -> None:
        for _ in range(n):
            self._items.popleft()
        self._front += n
