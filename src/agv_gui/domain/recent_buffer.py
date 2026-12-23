"""최신 N건만 보관하는 버퍼 (FR-22, FR-23)."""
from collections import deque
from typing import Generic, TypeVar

T = TypeVar("T")


class RecentBuffer(Generic[T]):
    def __init__(self, maxlen: int = 15) -> None:
        if maxlen < 1:
            raise ValueError("maxlen은 1 이상이어야 합니다")
        self._items: deque[T] = deque(maxlen=maxlen)

    def append(self, item: T) -> bool:
        """추가한다. 가장 오래된 항목이 밀려났으면 True."""
        evicted = len(self._items) == self._items.maxlen
        self._items.append(item)
        return evicted

    def newest_first(self) -> list[T]:
        return list(reversed(self._items))

    def replace(self, old: T, new: T) -> bool:
        """old를 같은 자리에서 new로 바꾼다. old가 없으면 False."""
        for index, item in enumerate(self._items):
            if item == old:
                self._items[index] = new
                return True
        return False

    def __len__(self) -> int:
        return len(self._items)
