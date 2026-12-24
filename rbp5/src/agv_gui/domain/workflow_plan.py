"""자율주행 순서 편집. 화면(Qt)을 모른다.

단계 하나는 AGV에 보내는 모양 그대로다: ["go", 색상], ["align"], ["pickup"], ["release"].
"""
from typing import Iterable, Sequence

MAX_STEPS = 50
EXAMPLE = (
    ("go", "green"), ("align",), ("pickup",), ("go", "orange"), ("release",),
    ("go", "yellow"), ("align",), ("pickup",), ("go", "blue"), ("release",),
)


class WorkflowPlan:
    def __init__(self, steps: Iterable[Sequence[str]] = EXAMPLE) -> None:
        self._steps = [list(step) for step in steps]
        self._selected = 0

    @property
    def steps(self) -> list[list[str]]:
        return [list(step) for step in self._steps]

    @property
    def selected(self) -> int:
        """선택한 줄. 비어 있으면 0."""
        return self._selected

    @property
    def is_full(self) -> bool:
        return len(self._steps) >= MAX_STEPS

    def select(self, index: int) -> None:
        if 0 <= index < len(self._steps):
            self._selected = index

    def add(self, kind: str, color: str | None = None) -> bool:
        """선택한 줄 바로 아래에 넣고 그 줄을 선택한다. 가득 찼으면 False."""
        if self.is_full:
            return False
        index = self._selected + 1 if self._steps else 0
        self._steps.insert(index, [kind, color] if kind == "go" else [kind])
        self._selected = index
        return True

    def move(self, offset: int) -> None:
        """선택한 줄을 위(-1)나 아래(+1)로 옮긴다."""
        target = self._selected + offset
        if self._steps and 0 <= target < len(self._steps):
            self._steps.insert(target, self._steps.pop(self._selected))
            self._selected = target

    def recolor(self, color: str) -> None:
        """선택한 줄이 이동이면 목적지를 바꾼다."""
        if self._steps and self._steps[self._selected][0] == "go":
            self._steps[self._selected] = ["go", color]

    def remove(self) -> None:
        if self._steps:
            del self._steps[self._selected]
            self._selected = max(0, min(self._selected, len(self._steps) - 1))

    def clear(self) -> None:
        self._steps, self._selected = [], 0

    def restore_example(self) -> None:
        self._steps, self._selected = [list(step) for step in EXAMPLE], 0
