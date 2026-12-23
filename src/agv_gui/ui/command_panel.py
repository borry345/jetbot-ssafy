"""조종 버튼과 단축키를 command_pressed / command_released 두 Signal로 모은다.

누름·뗌 사실만 전달한다. 그것이 어떤 명령이 되는지는 SessionController가 정한다.
"""
from typing import Mapping

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QPushButton

from agv_gui.domain.commands import CommandRegistry, CommandSpec

EXTRA_COLUMNS = 2


class CommandPanel(QObject):
    command_pressed = Signal(str)
    command_released = Signal(str)

    def __init__(
        self,
        registry: CommandRegistry,
        drive_buttons: Mapping[str, QAbstractButton],
        extra_layout: QGridLayout,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._enabled = False
        self._buttons: dict[str, QAbstractButton] = {}  # 명령 id → 버튼
        self._shortcuts: dict[Qt.Key, CommandSpec] = {}
        self._keys_down: set[Qt.Key] = set()

        for spec in registry.by_group("drive"):
            if spec.visible and spec.slot in drive_buttons:
                self._bind(spec, drive_buttons[spec.slot])
        for index, spec in enumerate(s for s in registry.by_group("extra") if s.visible):
            button = QPushButton(spec.label)
            button.setObjectName(f"btnCmd_{spec.id}")
            button.setFocusPolicy(Qt.NoFocus)
            button.setMinimumHeight(44)
            extra_layout.addWidget(button, index // EXTRA_COLUMNS, index % EXTRA_COLUMNS)
            self._bind(spec, button)
        self.set_enabled(False)

    def _bind(self, spec: CommandSpec, button: QAbstractButton) -> None:
        self._buttons[spec.id] = button
        if spec.mode == "hold":
            button.pressed.connect(lambda command_id=spec.id: self.command_pressed.emit(command_id))
            button.released.connect(lambda command_id=spec.id: self.command_released.emit(command_id))
        else:
            button.clicked.connect(lambda _checked=False, command_id=spec.id: self.command_pressed.emit(command_id))
        if spec.shortcut:
            self._shortcuts[QKeySequence(spec.shortcut)[0].key()] = spec

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled:
            self.release_all()
        for button in self._buttons.values():
            button.setEnabled(enabled)

    def release_all(self) -> None:
        """눌린 모양만 해제한다. Signal은 방출하지 않는다."""
        self._keys_down.clear()
        for button in self._buttons.values():
            button.setDown(False)

    def handle_key_press(self, event: QKeyEvent) -> bool:
        spec = self._spec_for(event)
        if spec is None:
            return False
        key = Qt.Key(event.key())
        # 키를 누르고 있으면 OS가 누름을 반복해서 보낸다. 첫 누름만 쓴다 (FR-15).
        if event.isAutoRepeat() or key in self._keys_down:
            return True
        if spec.mode == "hold":
            self._keys_down.add(key)
            self._buttons[spec.id].setDown(True)
        self.command_pressed.emit(spec.id)
        return True

    def handle_key_release(self, event: QKeyEvent) -> bool:
        spec = self._spec_for(event)
        if spec is None:
            return False
        key = Qt.Key(event.key())
        if event.isAutoRepeat() or key not in self._keys_down:
            return True
        self._keys_down.discard(key)
        self._buttons[spec.id].setDown(False)
        self.command_released.emit(spec.id)
        return True

    def _spec_for(self, event: QKeyEvent) -> CommandSpec | None:
        if not self._enabled:
            return None
        try:
            return self._shortcuts.get(Qt.Key(event.key()))
        except ValueError:  # Qt.Key에 없는 키 코드
            return None
