"""세션 상태 기계와 누름·뗌 해석 (명세서 3.3 App, 4장, 7.2).

GUI 스레드에 산다. 서비스 객체를 직접 참조하지 않고 요청 Signal만 방출하며,
bootstrap이 그 Signal을 서비스의 Slot에 연결한다.
"""
import logging
from datetime import datetime
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from agv_gui.domain.agv_status import AgvStatus
from agv_gui.domain.commands import (
    STOP_ID,
    CommandRegistry,
    CommandSpec,
    answer_command,
    stream_command,
    workflow_command,
)
from agv_gui.domain.records import CommandRecord, CommandStatus, SensingRecord
from agv_gui.domain.sequence import SequenceCounter
from agv_gui.domain.states import LinkState, SessionState

log = logging.getLogger(__name__)


class SessionController(QObject):
    session_state_changed = Signal(object)  # SessionState
    agv_status_changed = Signal(object)     # AgvStatus. 알 수 없으면 None
    lock_changed = Signal(bool)             # AGV가 작업 중이라 조종을 잠그는가
    stream_changed = Signal(bool)           # 영상 송출이 켜져 있는가
    link_open_requested = Signal()
    link_close_requested = Signal()
    uploader_open_requested = Signal()
    uploader_close_requested = Signal()
    send_requested = Signal(int, dict)      # seq, payload
    resend_requested = Signal(int, dict)    # 원래 명령의 seq, payload
    upload_requested = Signal(object)       # SensingRecord

    def __init__(
        self,
        registry: CommandRegistry,
        command_model,
        sensing_model,
        hold_repeat_ms: int = 200,
        clock: Callable[[], datetime] = datetime.now,
        stopping_timeout_ms: int = 3000,
        parent=None,
    ) -> None:
        super().__init__(parent)
        # 뗄 때 보낼 명령이 없는 hold 명령은 정지를 보낼 수 없으므로 시작 전에 걸러 낸다.
        registry.validate()
        self._registry = registry
        self._command_model = command_model
        self._sensing_model = sensing_model
        self._clock = clock
        self._state = SessionState.IDLE
        # 번호는 프로그램이 실행되는 동안 계속 증가한다 (FR-27).
        self._command_seq = SequenceCounter()
        self._sensing_seq = SequenceCounter()
        # 지금 유효한 주행(hold) 명령. 한 번에 하나만 유효하다 (FR-17).
        self._active: CommandSpec | None = None
        self._active_seq = 0
        self._locked = False
        self._stream_on = False
        self._link_connected = False
        self._cloud_state = LinkState.DISCONNECTED
        self._link_closed = True
        self._cloud_closed = True
        self._resend_timer = QTimer(self)
        self._resend_timer.setInterval(hold_repeat_ms)
        self._resend_timer.timeout.connect(self._resend_active)
        self._hold_repeat_ms = hold_repeat_ms
        self._stopping_timer = QTimer(self)
        self._stopping_timer.setSingleShot(True)
        self._stopping_timer.setInterval(stopping_timeout_ms)
        self._stopping_timer.timeout.connect(self._give_up_stopping)

    @property
    def state(self) -> SessionState:
        return self._state

    # --- 세션 ---
    @Slot()
    def start(self) -> None:
        if self._state is not SessionState.IDLE:
            return
        self._set_state(SessionState.STARTING)
        self.link_open_requested.emit()
        self.uploader_open_requested.emit()

    @Slot()
    def stop(self) -> None:
        if self._state not in (SessionState.STARTING, SessionState.RUNNING):
            return
        # 주행 중이면 연결을 닫기 전에 정지를 먼저 보낸다 (FR-16).
        self._release_active()
        if self._stream_on and self._link_connected:
            self._execute(stream_command(False))
        self._set_stream(False)
        self._link_closed = False
        self._cloud_closed = self._cloud_state is LinkState.ERROR
        self._set_state(SessionState.STOPPING)
        self.agv_status_changed.emit(None)
        self._set_locked(False)
        self._stopping_timer.start()
        self.link_close_requested.emit()
        self.uploader_close_requested.emit()

    @Slot(object)
    def on_link_state(self, state) -> None:
        self._link_connected = state is LinkState.CONNECTED
        if not self._link_connected:
            self._set_stream(False)
        if state is LinkState.CONNECTED and self._state is SessionState.STARTING:
            self._set_state(SessionState.RUNNING)
        elif state is not LinkState.CONNECTED and self._state is SessionState.RUNNING:
            self._abandon_active()
            # 잠금은 풀지 않는다. 끊긴 동안에도 AGV의 작업은 계속되므로, 재접속 직후의 주행 버튼이
            # 작업을 취소하지 않게 다음 센싱이 올 때까지 마지막 판단을 유지한다.
            self.agv_status_changed.emit(None)
        elif state is LinkState.DISCONNECTED and self._state is SessionState.STOPPING:
            self._link_closed = True
            self._finish_stopping()

    @Slot(object)
    def on_cloud_state(self, state) -> None:
        self._cloud_state = state
        if self._state is SessionState.STOPPING and state in (LinkState.DISCONNECTED, LinkState.ERROR):
            self._cloud_closed = True
            self._finish_stopping()

    # --- 조종 ---
    @Slot(str)
    def on_command_pressed(self, command_id: str) -> None:
        if self._state is not SessionState.RUNNING:
            return
        try:
            spec = self._registry.get(command_id)
        except KeyError:
            log.warning("등록되지 않은 명령: %s", command_id)
            return
        if spec.id == STOP_ID:
            self._stop_now(spec)
            return
        if self._locked:
            return
        if spec.mode == "hold" and self._active is not None and self._active.release_id != spec.release_id:
            # 뗄 때 보낼 명령이 다른 hold 명령(예: 주행 중 리프트)으로 바뀌면,
            # 앞의 명령을 먼저 끝내야 그 동작이 멈추지 않은 채 남지 않는다.
            self._release_active()
        seq = self._execute(spec)
        if spec.mode == "hold":
            self._active, self._active_seq = spec, seq
            if self._hold_repeat_ms > 0:
                self._resend_timer.start()

    @Slot(str)
    def on_command_released(self, command_id: str) -> None:
        if self._active is not None and self._active.id == command_id:
            self._release_active()

    @Slot()
    def on_input_interrupted(self) -> None:
        self._release_active()

    @Slot(object)
    def on_workflow_requested(self, steps) -> None:
        if self._state is SessionState.RUNNING and not self._locked and steps:
            self._execute(workflow_command(steps))

    @Slot(int, str)
    def on_answer_requested(self, prompt_id: int, choice: str) -> None:
        # 확인창은 작업 중에 뜨므로 잠금과 상관없이 보낸다.
        if self._state is SessionState.RUNNING:
            self._execute(answer_command(prompt_id, choice))

    @Slot(bool)
    def on_stream_requested(self, on: bool) -> None:
        # 바퀴나 팔과 상관없으므로 잠금을 보지 않고, 누르고 있던 주행도 그대로 둔다.
        if self._state is SessionState.RUNNING and self._link_connected:
            self._execute(stream_command(on))
            self._set_stream(on)

    @Slot(int, bool, str)
    def on_command_result(self, seq: int, ok: bool, error: str) -> None:
        status = CommandStatus.SENT if ok else CommandStatus.FAILED
        # 그 행이 이미 15행 밖으로 밀려났으면 갱신할 것이 없다.
        self._command_model.update(seq, status, error or None)
        if not ok and self._active is not None and seq == self._active_seq:
            self._abandon_active()

    # --- 모니터링 ---
    @Slot(str, dict, object)
    def on_sensing(self, device_id: str, data: dict, device_ts) -> None:
        if self._state is not SessionState.RUNNING:
            return
        record = SensingRecord(self._sensing_seq.next(), self._clock(), device_id, data, device_ts)
        self._sensing_model.append(record)
        self.upload_requested.emit(record)
        status = AgvStatus.from_data(data)
        self._set_locked(status.locked)
        if status.stream is not None:  # 알려 주지 않는 AGV라면 마지막으로 보낸 값을 유지한다
            self._set_stream(status.stream)
        self.agv_status_changed.emit(status)

    # --- 내부 ---
    def _set_state(self, state: SessionState) -> None:
        self._state = state
        self.session_state_changed.emit(state)

    def _set_locked(self, locked: bool) -> None:
        if locked == self._locked:
            return
        self._locked = locked
        if locked:
            # 정지를 보내면 AGV가 방금 시작한 작업이 취소되므로 누름만 버린다.
            self._abandon_active()
        self.lock_changed.emit(locked)

    def _set_stream(self, on: bool) -> None:
        if on != self._stream_on:
            self._stream_on = on
            self.stream_changed.emit(on)

    def _finish_stopping(self) -> None:
        if self._link_closed and self._cloud_closed:
            self._stopping_timer.stop()
            self._set_state(SessionState.IDLE)

    @Slot()
    def _give_up_stopping(self) -> None:
        """서비스가 닫힘을 알려 주지 않아도 사용자가 다시 시작할 수 있게 한다."""
        log.warning("%d ms 안에 연결 정리가 끝나지 않아 대기 상태로 돌아갑니다", self._stopping_timer.interval())
        self._set_state(SessionState.IDLE)

    def _execute(self, spec: CommandSpec) -> int:
        """명령 1건을 기록하고 송신을 요청한다. 붙인 번호를 돌려준다."""
        seq = self._command_seq.next()
        self._command_model.append(CommandRecord(seq, self._clock(), spec.id, spec.label))
        self.send_requested.emit(seq, dict(spec.payload))
        return seq

    def _release_active(self) -> None:
        """유효한 주행 명령이 있으면 끝내고 그 명령의 release 명령(정지)을 보낸다."""
        if self._active is None:
            return
        spec, self._active = self._active, None
        self._resend_timer.stop()
        self._execute(self._registry.get(spec.release_id))

    def _stop_now(self, spec: CommandSpec) -> None:
        """정지 버튼. 누르고 있던 명령이 있으면 함께 끝내 재송신이 AGV를 다시 움직이지 않게 한다."""
        active = self._active
        self._release_active()
        if active is None or active.release_id != spec.id:
            self._execute(spec)

    def _abandon_active(self) -> None:
        """정지를 보내지 않고 누름을 버린다. 버튼을 계속 누르고 있어도 다시 움직이지 않는다.

        연결이 끊겼을 때는 보낼 곳이 없고 재접속한 링크가 스스로 정지를 보낸다 (명세서 4장).
        AGV가 작업을 시작했을 때는 정지가 그 작업을 취소하므로 보내면 안 된다.
        """
        self._active = None
        self._resend_timer.stop()

    def _resend_active(self) -> None:
        if self._active is not None:
            self.resend_requested.emit(self._active_seq, dict(self._active.payload))
