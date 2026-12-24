"""센싱 데이터를 Cloud Firestore에 저장하는 업로더 (명세서 6.2).

스레드: 이 객체의 상태는 업로더 스레드에서만 바뀐다. 막힐 수 있는 일(키 읽기, Firestore 호출)은 open()마다
새로 만드는 보조 스레드가 하고, 결과는 아래 비공개 Signal로만 돌아온다. 첫 인자는 세션 번호로, 버려둔
보조 스레드가 늦게 보낸 결과를 걸러 낸다. 그래서 쓰기가 멈춰 있어도 upload()와 close()는 바로 처리된다.
"""
import logging
import queue
import re
import threading
import uuid
from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal, Slot

from agv_gui.config import FirebaseSettings
from agv_gui.domain.states import LinkState
from agv_gui.services.cloud_uploader import CloudUploader
from agv_gui.services.upload_queue import UploadQueue

log = logging.getLogger(__name__)

BATCH_LIMIT = 100       # 한 번에 묶어 쓰는 최대 건수
WRITE_TIMEOUT_S = 5.0   # 쓰기 한 번의 제한 시간
RETRY_FIRST_MS = 1000   # 재시도 간격. 실패할 때마다 2배씩, 최대 RETRY_MAX_MS
RETRY_MAX_MS = 30000
DROP_NOTICE_MS = 5000   # 버린 기록을 알리는 최소 간격
CLOSE_WAIT_MS = 700     # close()가 진행 중인 쓰기를 기다리는 최대 시간


class DataRejected(Exception):
    """기록의 값 때문에 저장할 수 없다. 다시 보내도 소용없다. 원래 예외는 __cause__에 있다."""


class FirebaseUploader(CloudUploader):
    # 보조 스레드 → 업로더 스레드: 세션 번호, 사유("" 이면 성공), 로그에 남길 설명
    _open_answered = Signal(int, str, str)
    _write_answered = Signal(int, str, str)
    _write_rejected = Signal(int, str)  # 묶음 안에 저장할 수 없는 기록이 있음: 세션 번호, 설명

    def __init__(self, agv_id: str, settings: FirebaseSettings, writer_factory: Callable | None = None) -> None:
        """writer_factory(키 경로)는 write(경로, 문서들, 제한 시간)과 close()를 가진 기록기를 돌려준다.

        write()는 기록의 값이 원인이면 DataRejected를, 그 밖의 실패면 다른 예외를 던진다.
        """
        super().__init__()
        self._collection = f"agvs/{agv_id}/sensing"
        self._settings = settings
        self._writer_factory = writer_factory
        self._queue = UploadQueue(settings.queue_limit)
        self._state = LinkState.DISCONNECTED
        self._session = 0
        self._worker: _Worker | None = None  # 열려 있는 동안에만 있다
        self._ready = False                  # 기록기가 준비됨
        self._in_flight: list[tuple[str, dict]] = []  # 쓰는 중인 묶음
        self._batch_limit = BATCH_LIMIT      # 저장할 수 없는 기록을 찾는 동안 줄어든다
        self._dropped = 0                    # 상한 때문에 버렸지만 아직 알리지 않은 건수
        self._rejected: list[int] = []       # 저장할 수 없어 버렸지만 아직 알리지 않은 기록의 seq
        self._reject_detail = ""
        self._retry_ms = RETRY_FIRST_MS
        # 타이머는 업로더 스레드에서 만들어야 하므로 open()에서 만든다.
        self._retry_timer: QTimer | None = None
        self._notice_timer: QTimer | None = None
        self._open_answered.connect(self._on_open_answered, Qt.QueuedConnection)
        self._write_answered.connect(self._on_write_answered, Qt.QueuedConnection)
        self._write_rejected.connect(self._on_write_rejected, Qt.QueuedConnection)

    # --- CloudUploader ---
    @Slot()
    def open(self) -> None:
        if self._worker is not None:
            return
        if self._retry_timer is None:
            self._retry_timer = QTimer(self)
            self._retry_timer.setSingleShot(True)
            self._retry_timer.timeout.connect(self._send_next)
            self._notice_timer = QTimer(self)
            self._notice_timer.setSingleShot(True)
            self._notice_timer.timeout.connect(self._report_lost)
        self._session += 1
        self._retry_ms = RETRY_FIRST_MS
        self._batch_limit = BATCH_LIMIT
        self._set_state(LinkState.CONNECTING)
        self._worker = _Worker(self, self._session, self._writer_factory, self._settings.credential_path)
        self._worker.start()

    @Slot()
    def close(self) -> None:
        if self._worker is not None:
            worker, self._worker = self._worker, None
            self._session += 1  # 이제부터 오는 결과는 무시한다
            self._ready = False
            self._in_flight = []
            self._retry_timer.stop()
            worker.jobs.put(None)
            worker.join(CLOSE_WAIT_MS / 1000)
            if worker.is_alive():
                log.warning("진행 중인 Firestore 작업이 제때 끝나지 않아 버려둡니다")
                if self not in _abandoning:
                    _abandoning.append(self)
            self._log_lost()  # 아직 알리지 않은 것. 프로그램이 끝나는 중이면 타이머가 다시 오지 않는다
            if len(self._queue):
                log.warning("저장을 확인하지 못한 기록 %d건 (다시 시작하면 이어서 보냅니다)", len(self._queue))
        # 쓰기 실패로 이미 DISCONNECTED여도 방출한다. 세션 정지가 이 신호를 기다린다.
        self._state = LinkState.DISCONNECTED
        self.state_changed.emit(self._state)

    @Slot(object)
    def upload(self, record) -> None:
        self._dropped += self._queue.put(record)
        if self._dropped:
            self._report_lost_soon()
        if self._retry_timer is not None and not self._retry_timer.isActive():
            self._send_next()

    # --- 내부 ---
    @Slot()
    def _send_next(self) -> None:
        if not self._ready or self._in_flight or not len(self._queue):
            return
        self._in_flight = self._queue.peek_batch(self._batch_limit)
        self._worker.jobs.put((self._collection, self._in_flight, WRITE_TIMEOUT_S))

    @Slot(int, str, str)
    def _on_open_answered(self, session: int, reason: str, detail: str) -> None:
        if session != self._session:
            return
        if reason:
            log.error("Firebase를 준비하지 못했습니다: %s", detail)
            self._set_state(LinkState.ERROR)
            self.upload_failed.emit(reason)
            return
        self._ready = True
        self._set_state(LinkState.CONNECTED)
        self._send_next()

    @Slot(int, str, str)
    def _on_write_answered(self, session: int, reason: str, detail: str) -> None:
        if session != self._session:
            return
        count, self._in_flight = len(self._in_flight), []
        if reason:
            log.warning("Firestore 쓰기 실패 (%d건, %d ms 뒤 재시도): %s", count, self._retry_ms, detail)
            self._retry_timer.start(self._retry_ms)
            self._retry_ms = min(self._retry_ms * 2, RETRY_MAX_MS)
            self._set_state(LinkState.DISCONNECTED)
            self.upload_failed.emit(reason)
            return
        self._queue.commit(count)
        self._retry_ms = RETRY_FIRST_MS
        self._batch_limit = min(self._batch_limit * 2, BATCH_LIMIT)
        self._set_state(LinkState.CONNECTED)
        self._send_next()

    @Slot(int, str)
    def _on_write_rejected(self, session: int, detail: str) -> None:
        """묶음을 절반씩 줄여 가며 바로 다시 보낸다. 한 건만 남았는데도 거부되면 그 기록을 버린다.

        연결 문제가 아니므로 상태와 재시도 간격은 그대로 둔다.
        """
        if session != self._session:
            return
        batch, self._in_flight = self._in_flight, []
        self._batch_limit = max(1, len(batch) // 2)
        if len(batch) == 1:
            self._queue.commit(1)
            self._rejected.append(batch[0][1]["seq"])
            self._reject_detail = detail
            self._report_lost_soon()
        self._send_next()

    # --- 버린 기록 알림: 건마다가 아니라 묶어서, DROP_NOTICE_MS에 한 번 이하 ---
    def _report_lost_soon(self) -> None:
        if self._notice_timer is not None and not self._notice_timer.isActive():
            self._report_lost()

    @Slot()
    def _report_lost(self) -> None:
        reasons = self._log_lost()
        if reasons:
            self._notice_timer.start(DROP_NOTICE_MS)
        for reason in reasons:
            self.upload_failed.emit(reason)

    def _log_lost(self) -> list[str]:
        """아직 알리지 않은 버린 기록을 로그에 남기고 사유들을 돌려준다."""
        reasons = []
        if self._dropped:
            log.warning("대기열 상한(%d건)을 넘어 오래된 기록 %d건을 버렸습니다", self._settings.queue_limit, self._dropped)
            reasons.append(f"대기열이 가득 차 오래된 기록 {self._dropped}건을 버렸습니다")
            self._dropped = 0
        if self._rejected:
            count, seqs = len(self._rejected), ", ".join(map(str, self._rejected))
            log.warning("저장할 수 없는 기록 %d건을 버렸습니다 (seq %s): %s", count, seqs, self._reject_detail)
            reasons.append(f"저장할 수 없는 형식의 기록 {count}건을 버렸습니다")
            self._rejected = []
        return reasons

    def _set_state(self, state: LinkState) -> None:
        if state is not self._state:
            self._state = state
            self.state_changed.emit(state)


# 보조 스레드를 버려둔 적이 있는 업로더. 그 스레드가 마지막 참조를 놓으면 QObject가 엉뚱한 스레드에서 파괴되어
# 프로세스가 죽을 수 있으므로, 프로그램이 끝날 때까지 놓지 않는다 (업로더는 프로그램에 하나뿐이다).
_abandoning: list[FirebaseUploader] = []


class _Worker(threading.Thread):
    """막힐 수 있는 일을 하는 보조 스레드. 기록기는 이 스레드에서 만들고, 쓰고, 닫는다.

    daemon이므로 쓰기가 멈춘 채 프로그램이 끝나도 프로세스를 붙들지 않는다.
    """

    def __init__(self, uploader: FirebaseUploader, session: int, factory: Callable | None, path: str) -> None:
        super().__init__(name=f"firestore-{session}", daemon=True)
        self.jobs: queue.SimpleQueue = queue.SimpleQueue()  # write()의 인자. None이면 끝낸다
        self._uploader = uploader
        self._session = session
        self._factory = factory or FirestoreWriter
        self._path = path

    def run(self) -> None:
        try:
            writer = self._factory(self._path)
        except Exception as error:
            self._uploader._open_answered.emit(self._session, *_describe_key_error(error, self._path))
            return
        self._uploader._open_answered.emit(self._session, "", "")
        while (job := self.jobs.get()) is not None:
            try:
                writer.write(*job)
                answer = ("", "")
            except DataRejected as error:
                _, detail = _describe_write_error(error.__cause__, getattr(writer, "identities", ()))
                self._uploader._write_rejected.emit(self._session, detail)
                continue
            except Exception as error:
                answer = _describe_write_error(error, getattr(writer, "identities", ()))
            self._uploader._write_answered.emit(self._session, *answer)
        writer.close()


class FirestoreWriter:
    """firebase-admin으로 Firestore에 쓰는 기록기.

    firebase는 여기서 import한다. 불러오는 데 시간이 걸리므로 보조 스레드에서 하게 하려는 것이다.
    """

    def __init__(self, credential_path: str) -> None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        credential = credentials.Certificate(credential_path)
        self._app = firebase_admin.initialize_app(credential, name=f"agv-gui-{uuid.uuid4().hex}")
        try:
            self.client = firestore.client(self._app)
        except Exception:
            self.close()
            raise
        # 오류 메시지에 섞여 나올 수 있어 로그에서 가릴 값 (긴 것부터)
        self.identities = (credential.service_account_email, credential.project_id)

    def write(self, collection_path: str, docs: list[tuple[str, dict]], timeout_s: float) -> None:
        """docs를 한 번에 쓴다. 전부 저장되거나 전부 저장되지 않는다. 같은 ID는 덮어쓴다.

        기록의 값이 원인인 실패만 DataRejected로 알린다. 예외 종류만으로는 구분할 수 없다: 보내는 단계의
        ValueError는 인증이나 채널 문제일 수 있다. 그래서 단계로 나눈다.
        """
        from google.api_core.exceptions import InvalidArgument

        collection = self.client.collection(collection_path)
        batch = self.client.batch()
        for reference, document in [(collection.document(doc_id), document) for doc_id, document in docs]:
            try:
                batch.set(reference, document)  # 값을 변환할 뿐 네트워크를 쓰지 않는다
            except Exception as error:
                raise DataRejected from error
        try:
            # 라이브러리의 자동 재시도(최대 60초)는 끈다. 재시도는 FirebaseUploader가 한다.
            batch.commit(retry=None, timeout=timeout_s)
        except InvalidArgument as error:
            raise DataRejected from error

    def close(self) -> None:
        import firebase_admin

        self.client = None
        firebase_admin.delete_app(self._app)


# --- 오류 설명: (화면·로그용 한국어 한 줄, 로그용 상세) ---
_WRITE_REASONS = {  # google.api_core / google.auth 예외 이름
    "PermissionDenied": "Firestore 권한이 없거나 API가 꺼져 있습니다",
    "NotFound": "Firestore 데이터베이스가 없습니다",
    "Unauthenticated": "인증에 실패했습니다 (키와 시스템 시각을 확인하세요)",
    "RefreshError": "인증에 실패했습니다 (키와 시스템 시각을 확인하세요)",
    "ServiceUnavailable": "Firestore에 연결할 수 없습니다",
    "DeadlineExceeded": "Firestore가 제때 응답하지 않습니다",
    "ResourceExhausted": "Firestore 사용 한도를 넘었습니다",
}
_IDENTITY = re.compile(
    r"-----BEGIN.*|https?://\S+|[\w.+-]+@[\w.-]+|(?<=project)(?:s|_number|_id)?[\s/:='\"]+[\w.:-]+", re.I | re.S
)


def _describe_key_error(error: Exception, path: str) -> tuple[str, str]:
    # 예외 원문에 키 내용이 섞일 수 있으므로 종류만 남긴다.
    if isinstance(error, FileNotFoundError):
        reason = f"서비스 계정 키 파일이 없습니다: {path}"
    elif isinstance(error, ImportError):
        reason = "firebase-admin을 불러올 수 없습니다"
    else:
        reason = f"서비스 계정 키를 읽을 수 없습니다: {path}"
    return reason, type(error).__name__


def _describe_write_error(error: Exception, identities: tuple[str, ...]) -> tuple[str, str]:
    kind = type(error).__name__
    text = str(error)
    for identity in identities:
        text = text.replace(identity, "***")
    text = " ".join(_IDENTITY.sub("***", text).split())
    return _WRITE_REASONS.get(kind, "Firestore에 저장하지 못했습니다"), f"{kind}: {text[:300]}"
