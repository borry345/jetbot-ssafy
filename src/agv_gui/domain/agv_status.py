"""센싱 data에서 화면과 잠금 판단에 쓰는 값만 꺼낸 AGV의 상태."""
from dataclasses import dataclass
from typing import Any, Mapping

MODE_AUTO = "auto"


@dataclass(frozen=True)
class AgvStatus:
    """AGV가 보내지 않은 값은 None이다."""

    mode: str | None = None
    task: str | None = None
    carrying: bool | None = None
    result: str | None = None
    stream: bool | None = None  # 영상을 보내는 중인가
    prompt: str = ""
    prompt_id: int = 0  # 0이면 확인창 없음
    prompt_choices: tuple[str, ...] = ()

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> "AgvStatus":
        """형식이 다른 값은 없는 것으로 본다. 센싱 하나가 이상해도 화면이 멈추면 안 된다."""

        def typed(name: str, kind: type):
            value = data.get(name)
            return value if isinstance(value, kind) else None

        prompt_id = data.get("prompt_id")
        choices = (typed("prompt_choices", str) or "").split(",")
        return cls(
            mode=typed("mode", str),
            task=typed("task", str),
            carrying=typed("carrying", bool),
            result=typed("result", str),
            stream=typed("stream", bool),
            prompt=typed("prompt", str) or "",
            prompt_id=prompt_id if type(prompt_id) is int else 0,
            prompt_choices=tuple(choice.strip() for choice in choices if choice.strip()),
        )

    @property
    def locked(self) -> bool:
        """AGV가 작업 중이라 정지와 확인창 응답 말고는 보내면 안 되는가."""
        return self.mode == MODE_AUTO
