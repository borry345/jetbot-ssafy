"""항목 번호 발급기 (FR-26, FR-27)."""


class SequenceCounter:
    """1부터 1씩 증가하는 번호를 발급한다. 프로그램이 실행되는 동안 초기화하지 않는다."""

    def __init__(self) -> None:
        self._last = 0

    def next(self) -> int:
        self._last += 1
        return self._last
