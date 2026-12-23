"""객체 생성, 스레드 배치, Signal 배선, 종료 정리 (명세서 3.3 bootstrap, 5장)."""
import logging
from dataclasses import dataclass, field

from PySide6.QtCore import QMetaObject, QObject, Qt, QThread, Slot

from agv_gui.app.session_controller import SessionController
from agv_gui.config import Settings
from agv_gui.domain.commands import CommandRegistry, default_registry
from agv_gui.services.agv_link import AgvLink
from agv_gui.services.cloud_uploader import CloudUploader
from agv_gui.services.mock_agv_link import MockAgvLink
from agv_gui.services.mock_uploader import MockUploader
from agv_gui.services.mqtt_agv_link import MqttAgvLink
from agv_gui.ui.main_window import MainWindow
from agv_gui.ui.record_table_model import command_table_model, sensing_table_model

log = logging.getLogger(__name__)
SERVICE_CLOSE_TIMEOUT_MS = 2000  # 종료할 때 서비스 하나를 기다리는 최대 시간


class _EventLog(QObject):
    """주요 이벤트를 로그에 남긴다 (NFR-08). GUI 스레드에서 동작한다."""

    @Slot(object)
    def link_state(self, state) -> None:
        log.info("AGV 연결 상태: %s", state.name)

    @Slot(object)
    def cloud_state(self, state) -> None:
        log.info("클라우드 연결 상태: %s", state.name)

    @Slot(int, bool, str)
    def command_result(self, seq: int, ok: bool, error: str) -> None:
        if not ok:
            log.warning("명령 #%d 송신 실패: %s", seq, error)

    @Slot(str)
    def upload_failed(self, reason: str) -> None:
        log.warning("업로드 실패: %s", reason)


class _ThreadQuitter(QObject):
    """자기가 사는 스레드의 이벤트 루프를 끝낸다.

    QThread.quit()을 밖에서 바로 부르면 대기열에 있던 close()가 실행되지 않은 채 끝날 수 있다.
    close() 다음 순서로 같은 대기열에 넣어 반드시 close()가 먼저 실행되게 한다.
    """

    @Slot()
    def quit(self) -> None:
        QThread.currentThread().quit()


@dataclass
class AppContext:
    window: MainWindow
    controller: SessionController
    link: AgvLink
    uploader: CloudUploader
    link_thread: QThread
    uploader_thread: QThread
    event_log: QObject
    _closed: bool = False
    _all_finished: bool = True
    _quitters: list[QObject] = field(default_factory=list)  # 처리될 때까지 살아 있어야 한다

    def shutdown(self) -> bool:
        """세션을 멈추고 서비스 스레드를 정상 종료한다. 여러 번 불러도 된다.

        제한 시간 안에 끝나지 않은 스레드가 있으면 False를 돌려준다.
        """
        if self._closed:
            return self._all_finished
        self._closed = True
        try:
            # 주행 중이었다면 여기서 정지 명령이 링크의 대기열에 먼저 들어간다.
            self.controller.stop()
        finally:
            # 위에서 오류가 나더라도 스레드는 반드시 끝낸다.
            for service, thread in ((self.link, self.link_thread), (self.uploader, self.uploader_thread)):
                # 앞서 요청한 일 → close → 스레드 종료 순서로 처리된다.
                QMetaObject.invokeMethod(service, "close", Qt.QueuedConnection)
                quitter = _ThreadQuitter()
                quitter.moveToThread(thread)
                self._quitters.append(quitter)
                QMetaObject.invokeMethod(quitter, "quit", Qt.QueuedConnection)
                if not thread.wait(SERVICE_CLOSE_TIMEOUT_MS):
                    self._all_finished = False
                    log.error(
                        "서비스가 %d ms 안에 정리되지 않았습니다: %s", SERVICE_CLOSE_TIMEOUT_MS, thread.objectName()
                    )
            if not self._all_finished:
                _unfinished.append(self)
        return self._all_finished


# 제한 시간 안에 끝나지 않은 스레드의 주인. 실행 중인 QThread 객체가 가비지 수집으로 파괴되면
# Qt가 프로세스를 abort하므로 놓지 않고 붙들어 둔다.
_unfinished: list[AppContext] = []


def _make_link(settings: Settings) -> AgvLink:
    if settings.app.link == "mock":
        mock = settings.mock
        return MockAgvLink(settings.app.agv_id, mock.sensing_interval_ms, mock.send_delay_ms, mock.fail_sends)
    return MqttAgvLink(settings.app.agv_id, settings.mqtt)


def _make_uploader(settings: Settings) -> CloudUploader:
    if settings.app.uploader == "mock":
        return MockUploader()
    # firebase를 쓸 때만 불러온다. Mock 실행에는 firebase-admin이 필요 없다.
    from agv_gui.services.firebase_uploader import FirebaseUploader

    return FirebaseUploader(settings.app.agv_id, settings.firebase)


def _start_in_thread(service: QObject, name: str) -> QThread:
    thread = QThread()
    thread.setObjectName(name)
    service.moveToThread(thread)
    thread.start()
    return thread


def build(settings: Settings, registry: CommandRegistry | None = None) -> AppContext:
    """프로그램을 조립한다. 창은 만들기만 하고 띄우지 않는다."""
    link = _make_link(settings)
    uploader = _make_uploader(settings)
    registry = registry or default_registry()

    command_model = command_table_model(settings.app.table_rows)
    sensing_model = sensing_table_model(settings.app.table_rows)
    window = MainWindow(registry, command_model, sensing_model)
    controller = SessionController(registry, command_model, sensing_model, settings.mqtt.hold_repeat_ms)
    event_log = _EventLog()

    # 화면 → 컨트롤러
    window.start_requested.connect(controller.start)
    window.stop_requested.connect(controller.stop)
    window.command_pressed.connect(controller.on_command_pressed)
    window.command_released.connect(controller.on_command_released)
    window.input_interrupted.connect(controller.on_input_interrupted)
    window.workflow_requested.connect(controller.on_workflow_requested)
    window.answer_requested.connect(controller.on_answer_requested)
    window.stream_requested.connect(controller.on_stream_requested)
    # 컨트롤러 → 화면
    controller.agv_status_changed.connect(window.set_agv_status)
    controller.lock_changed.connect(window.set_locked)
    controller.stream_changed.connect(window.set_stream)
    controller.session_state_changed.connect(window.set_session_state)

    # 컨트롤러 ↔ AGV 링크 (스레드가 달라 큐 연결이 된다)
    controller.link_open_requested.connect(link.open)
    controller.link_close_requested.connect(link.close)
    controller.send_requested.connect(link.send)
    controller.resend_requested.connect(link.resend)
    link.state_changed.connect(controller.on_link_state)
    link.sensing_received.connect(controller.on_sensing)
    link.command_result.connect(controller.on_command_result)
    link.state_changed.connect(window.set_link_state)
    link.frame_received.connect(window.show_frame)  # 영상은 기록하지 않으므로 화면으로 바로 간다

    # 컨트롤러 ↔ 클라우드 업로더
    controller.uploader_open_requested.connect(uploader.open)
    controller.uploader_close_requested.connect(uploader.close)
    controller.upload_requested.connect(uploader.upload)
    uploader.state_changed.connect(controller.on_cloud_state)
    uploader.state_changed.connect(window.set_cloud_state)

    # 로그
    link.state_changed.connect(event_log.link_state)
    link.command_result.connect(event_log.command_result)
    uploader.state_changed.connect(event_log.cloud_state)
    uploader.upload_failed.connect(event_log.upload_failed)

    # 연결을 모두 만든 뒤 서비스를 각자의 스레드로 옮긴다.
    link_thread = _start_in_thread(link, "agv-link")
    uploader_thread = _start_in_thread(uploader, "cloud-uploader")
    return AppContext(window, controller, link, uploader, link_thread, uploader_thread, event_log)
