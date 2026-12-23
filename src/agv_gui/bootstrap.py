"""객체 생성, 스레드 배치, Signal 배선, 종료 정리 (명세서 3.3 bootstrap, 5장)."""
import logging
from dataclasses import dataclass

from PySide6.QtCore import QMetaObject, QObject, Qt, QThread, Slot

from agv_gui.app.session_controller import SessionController
from agv_gui.config import ConfigError, Settings
from agv_gui.domain.commands import CommandRegistry, default_registry
from agv_gui.services.agv_link import AgvLink
from agv_gui.services.cloud_uploader import CloudUploader
from agv_gui.services.mock_agv_link import MockAgvLink
from agv_gui.services.mock_uploader import MockUploader
from agv_gui.ui.main_window import MainWindow
from agv_gui.ui.record_table_model import command_table_model, sensing_table_model

log = logging.getLogger(__name__)
THREAD_WAIT_MS = 3000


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

    def shutdown(self) -> None:
        """세션을 멈추고 서비스 스레드를 정상 종료한다. 여러 번 불러도 된다."""
        if self._closed:
            return
        self._closed = True
        try:
            # 주행 중이었다면 여기서 정지 명령이 링크의 대기열에 먼저 들어간다.
            self.controller.stop()
        finally:
            # 위에서 오류가 나더라도 스레드는 반드시 끝낸다.
            for service, thread in ((self.link, self.link_thread), (self.uploader, self.uploader_thread)):
                # 앞서 요청한 일이 처리된 뒤에 close가 실행되고, 끝날 때까지 기다린다.
                QMetaObject.invokeMethod(service, "close", Qt.BlockingQueuedConnection)
                thread.quit()
                if not thread.wait(THREAD_WAIT_MS):
                    log.error("스레드가 %d ms 안에 끝나지 않았습니다: %s", THREAD_WAIT_MS, thread.objectName())


def _make_link(settings: Settings) -> AgvLink:
    if settings.app.link == "mock":
        mock = settings.mock
        return MockAgvLink(settings.app.agv_id, mock.sensing_interval_ms, mock.send_delay_ms, mock.fail_sends)
    raise ConfigError(f'[app] link: "{settings.app.link}"는 아직 구현되지 않았습니다 (P3 예정). "mock"을 쓰세요')


def _make_uploader(settings: Settings) -> CloudUploader:
    if settings.app.uploader == "mock":
        return MockUploader()
    raise ConfigError(f'[app] uploader: "{settings.app.uploader}"는 아직 구현되지 않았습니다 (P4 예정). "mock"을 쓰세요')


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
    # 컨트롤러 → 화면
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
