"""조종 명령 정의와 목록.

새 조종 버튼은 CommandRegistry에 CommandSpec 1건을 추가하면 생긴다 (FR-14).
"""
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

MODES = ("hold", "click")
STOP_ID = "stop"
# 목적지 색상 → 화면 이름
COLORS = {"yellow": "노랑", "red": "빨강", "green": "초록", "orange": "주황", "purple": "보라", "blue": "파랑"}
# 확인창 응답 값 → 화면 이름
CHOICES = {
    "retry": "다시 보정", "continue": "이번만 진행", "cancel": "작업 취소",
    "left": "왼쪽으로 한 번", "forward": "앞으로 한 번", "back": "뒤로 한 번", "right": "오른쪽으로 한 번",
}


@dataclass(frozen=True)
class CommandSpec:
    id: str
    label: str
    payload: Mapping[str, Any]
    group: str = "extra"           # "drive": 방향 패드, "extra": 확장 영역, 그 밖: 조종 탭의 묶음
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


def _task(command_id: str, label: str, group: str) -> CommandSpec:
    return CommandSpec(command_id, label, {"cmd": command_id}, group=group)


def _arm(action: str, label: str) -> CommandSpec:
    return CommandSpec(f"arm_{action}", label, {"cmd": "arm", "action": action}, group="arm")


def go_id(color: str) -> str:
    return f"go_{color}"


def _go(color: str, name: str) -> CommandSpec:
    particle = "로" if color == "purple" else "으로"  # 받침이 없는 이름은 '보라'뿐이다
    return CommandSpec(go_id(color), f"{name}{particle} 이동", {"cmd": "go", "color": color}, group="go", visible=False)


def workflow_command(steps: Sequence[Sequence[str]]) -> CommandSpec:
    """순서대로 실행. 내용이 그때그때 달라 목록에 등록하지 않는다."""
    payload = {"cmd": "workflow", "steps": [list(step) for step in steps]}
    return CommandSpec("workflow", f"순서대로 실행 ({len(steps)}단계)", payload)


def answer_command(prompt_id: int, choice: str) -> CommandSpec:
    """확인창 응답."""
    payload = {"cmd": "answer", "prompt_id": prompt_id, "choice": choice}
    return CommandSpec("answer", f"확인 응답: {CHOICES.get(choice, choice)}", payload)


def stream_command(on: bool) -> CommandSpec:
    """영상 송출 켜기·끄기. 작업이 아니므로 AGV가 작업 중이어도 보낼 수 있다."""
    return CommandSpec("stream", "영상 켜기" if on else "영상 끄기", {"cmd": "stream", "on": on})


def default_registry() -> CommandRegistry:
    return CommandRegistry(
        [
            _drive("forward", "전진", "Up", "up"),
            _drive("backward", "후진", "Down", "down"),
            _drive("left", "좌회전", "Left", "left"),
            _drive("right", "우회전", "Right", "right"),
            CommandSpec(STOP_ID, "정지", {"cmd": "stop"}, group="drive", visible=False),
            *(_go(color, name) for color, name in COLORS.items()),
            _task("pickup", "지우개 집기", "load"),
            _task("release", "내려놓기", "load"),
            _task("place_hold", "짐 내리기", "load"),
            _task("place_release", "제자리 열기", "load"),
            _task("prepare", "정렬 준비", "align"),
            _task("align", "정렬 시작", "align"),
            _task("lift", "지우개 들기", "align"),
            _task("place", "초기 배치", "align"),
            _task("ready", "기준 1회 등록", "reference"),
            _task("reset", "다시 등록", "reference"),
            _arm("up", "팔 올리기"),
            _arm("down", "팔 내리기"),
            _arm("open", "집게 열기"),
            _arm("close", "집게 닫기"),
            _arm("read", "위치 읽기"),
            _arm("servo_home", "서보 초기화"),
        ]
    )
