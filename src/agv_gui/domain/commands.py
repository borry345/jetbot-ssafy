"""조종 명령 정의와 목록.

새 조종 버튼은 CommandRegistry에 CommandSpec 1건을 추가하면 생긴다 (FR-14).
"""
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

MODES = ("hold", "click")


@dataclass(frozen=True)
class CommandSpec:
    id: str
    label: str
    payload: Mapping[str, Any]
    group: str = "extra"           # "drive": 방향 패드, "extra": 확장 영역
    mode: str = "click"            # "hold": 누르는 동안 동작, "click": 1회 실행
    release_id: str | None = None  # hold 명령을 뗄 때 보낼 명령의 id
    shortcut: str | None = None    # 키보드 단축키 (예: "Up")
    slot: str | None = None        # 방향 패드 안의 위치 (drive 그룹만)
    visible: bool = True           # 버튼으로 표시할지

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"{self.id}: mode는 {MODES} 중 하나여야 합니다 ({self.mode!r})")
        if self.mode == "hold" and not self.release_id:
            raise ValueError(f"{self.id}: hold 명령에는 release_id가 필요합니다")


class CommandRegistry:
    def __init__(self, specs: Iterable[CommandSpec] = ()) -> None:
        self._specs: dict[str, CommandSpec] = {}
        for spec in specs:
            self.add(spec)

    def add(self, spec: CommandSpec) -> None:
        if spec.id in self._specs:
            raise ValueError(f"이미 등록된 명령입니다: {spec.id}")
        self._specs[spec.id] = spec

    def get(self, command_id: str) -> CommandSpec:
        return self._specs[command_id]

    def by_group(self, group: str) -> list[CommandSpec]:
        return [spec for spec in self._specs.values() if spec.group == group]

    def validate(self) -> None:
        """모든 hold 명령의 release_id가 등록된 명령인지 확인한다. 아니면 ValueError."""
        for spec in self._specs.values():
            if spec.release_id and spec.release_id not in self._specs:
                raise ValueError(f"{spec.id}: release_id {spec.release_id!r}가 등록되지 않은 명령입니다")


def _drive(command_id: str, label: str, shortcut: str, slot: str) -> CommandSpec:
    return CommandSpec(
        id=command_id,
        label=label,
        payload={"cmd": command_id},
        group="drive",
        mode="hold",
        release_id="stop",
        shortcut=shortcut,
        slot=slot,
    )


def default_registry() -> CommandRegistry:
    return CommandRegistry(
        [
            _drive("forward", "전진", "Up", "up"),
            _drive("backward", "후진", "Down", "down"),
            _drive("left", "좌회전", "Left", "left"),
            _drive("right", "우회전", "Right", "right"),
            CommandSpec("stop", "정지", {"cmd": "stop"}, group="drive", visible=False),
        ]
    )
