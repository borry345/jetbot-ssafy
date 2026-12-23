"""실제 Firestore에 저장되는지 확인한다 (T-11). 서비스 계정 키가 없으면 건너뛴다.

운영 데이터를 건드리지 않는다: agvs/test-<무작위>/sensing 에만 쓰고, 여기서 만든 문서만 ID로 지운다.
실패해도 키의 정보(프로젝트 ID 등)가 출력되지 않도록 Firestore 예외는 종류만 보여 준다.
"""
import os
import re
import secrets
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from agv_gui.bootstrap import build
from agv_gui.config import FirebaseSettings, Settings
from agv_gui.domain.records import SensingRecord
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.services import firebase_uploader
from agv_gui.services.firebase_uploader import FirebaseUploader, FirestoreWriter

pytestmark = [pytest.mark.integration, pytest.mark.firebase]

WAIT = 30000
CALL = {"retry": None, "timeout": 10.0}
MAX_DOCUMENTS = 50  # 한 번 실행할 때 쓰는 문서의 총 상한
KEY = Path(os.environ.get("AGV_GUI_FIREBASE_KEY") or Path(__file__).resolve().parents[1] / "secrets/service-account.json")
KST = timezone(timedelta(hours=9))


def ask(call, *args, **kwargs):
    """Firestore를 부른다. 예외 원문에는 프로젝트 ID가 들어 있으므로 종류만 알린다."""
    try:
        return call(*args, **kwargs)
    except Exception as error:
        kind = type(error).__name__
    pytest.fail(f"Firestore 호출 실패: {kind}", pytrace=False)


class Sandbox:
    """테스트 하나의 저장 위치. 쓰기를 시도한 문서 ID를 모두 기억한다."""

    total = 0  # 이번 실행에서 쓴 문서 수 (모든 테스트 합계)

    def __init__(self):
        self.agv_id = f"test-{secrets.token_hex(4)}"
        self.path = f"agvs/{self.agv_id}/sensing"
        self.ids = []
        self.stored_ids = []  # 그중 저장됐다는 응답까지 받은 것
        self.lose_answers = 0  # 앞으로 이 횟수만큼, 저장은 하고 응답을 잃어버린 척한다
        self._writer = ask(FirestoreWriter, str(KEY))  # 읽기와 지우기용
        self.client = self._writer.client

    def factory(self, credential_path):
        return _RecordingWriter(self, credential_path)

    def before_write(self, path, docs):
        assert path == self.path and re.fullmatch(r"agvs/test-[0-9a-f]{8}/sensing", path)
        new = [doc_id for doc_id, _ in docs if doc_id not in self.ids]
        assert Sandbox.total + len(new) <= MAX_DOCUMENTS, "문서 상한을 넘었습니다"
        Sandbox.total += len(new)
        self.ids += new

    def read(self, doc_id):
        return ask(self.client.collection(self.path).document(doc_id).get, **CALL)

    def listed_ids(self):
        return ask(lambda: [document.id for document in self.client.collection(self.path).stream(**CALL)])

    def clean_up(self):
        for thread in threading.enumerate():
            if thread.name.startswith("firestore-"):
                thread.join(10)  # 늦은 쓰기가 지운 문서를 되살리지 않게 한다
        for doc_id in self.ids:
            ask(self.client.collection(self.path).document(doc_id).delete, **CALL)
        left = [doc_id for doc_id in self.ids if self.read(doc_id).exists]
        self._writer.close()
        assert left == [], f"지우지 못한 문서: {self.path} {left}"
        print(f"\n{self.path}: {len(self.ids)}건 시도하고 모두 지움 (이번 실행 합계 {Sandbox.total}건)")


class _RecordingWriter:
    """진짜 기록기를 감싸 쓰기 전에 위치·건수를 검사하고 문서 ID를 남긴다."""

    def __init__(self, sandbox, credential_path):
        self._sandbox = sandbox
        self._writer = FirestoreWriter(credential_path)
        self.identities = self._writer.identities

    def write(self, collection_path, docs, timeout_s):
        self._sandbox.before_write(collection_path, docs)
        self._writer.write(collection_path, docs, timeout_s)
        self._sandbox.stored_ids += [doc_id for doc_id, _ in docs]
        if self._sandbox.lose_answers:
            self._sandbox.lose_answers -= 1
            raise TimeoutError("응답을 받지 못함")

    def close(self):
        self._writer.close()


@pytest.fixture
def sandbox():
    if not KEY.is_file():
        pytest.skip("서비스 계정 키가 없습니다 (AGV_GUI_FIREBASE_KEY 또는 secrets/service-account.json)")
    sandbox = Sandbox()
    yield sandbox
    sandbox.clean_up()


@pytest.fixture
def uploader(qtbot, sandbox):
    uploader = FirebaseUploader(sandbox.agv_id, FirebaseSettings(credential_path=str(KEY)), sandbox.factory)
    uploader.failures = []
    uploader.upload_failed.connect(uploader.failures.append)
    yield uploader
    uploader.close()


def wait_until_sent(qtbot, uploader):
    qtbot.waitUntil(lambda: len(uploader._queue) == 0 or bool(uploader.failures), timeout=WAIT)


def test_uploaded_records_are_stored_as_specified(qtbot, sandbox, uploader):  # T-11
    at = datetime(2026, 12, 23, 10, 15, 31, 250000, tzinfo=KST)
    data = {"battery": 87, "speed": 0.4, "state": "주행", "pose": {"x": 1.5, "path": [1, 2]}, "error": None}
    records = [
        SensingRecord(1, at, sandbox.agv_id, data, "2026-12-23T10:15:30+09:00"),
        SensingRecord(2, at + timedelta(seconds=1), sandbox.agv_id, {}),
        SensingRecord(3, datetime(2026, 12, 23, 10, 15, 33), sandbox.agv_id, {"battery": 86}),  # 시간대 없음
    ]
    uploader.open()
    for record in records:
        uploader.upload(record)
    wait_until_sent(qtbot, uploader)
    assert uploader.failures == []

    assert len(sandbox.ids) == 3 and sorted(sandbox.listed_ids()) == sorted(sandbox.ids)
    stored = [sandbox.read(doc_id).to_dict() for doc_id in sandbox.ids]
    assert all(isinstance(document["received_at"], datetime) for document in stored)  # 문자열이 아닌 타임스탬프
    assert stored == [
        {"seq": 1, "received_at": at, "device_ts": "2026-12-23T10:15:30+09:00", "data": data},
        {"seq": 2, "received_at": at + timedelta(seconds=1), "device_ts": None, "data": {}},
        {"seq": 3, "received_at": records[2].received_at.astimezone(), "device_ts": None, "data": {"battery": 86}},
    ]


def test_record_written_twice_is_one_document(qtbot, sandbox, uploader):  # F-1
    sandbox.lose_answers = 1
    states = []
    uploader.state_changed.connect(states.append)
    uploader.open()
    uploader.upload(SensingRecord(1, datetime.now(), sandbox.agv_id, {"battery": 87}))
    qtbot.waitUntil(lambda: len(uploader._queue) == 0 or len(uploader.failures) > 1, timeout=WAIT)
    assert uploader.failures == ["Firestore에 저장하지 못했습니다"]  # 일부러 잃어버린 응답 하나뿐
    assert states == [LinkState.CONNECTING, LinkState.CONNECTED, LinkState.DISCONNECTED, LinkState.CONNECTED]
    assert len(sandbox.ids) == 1 and sandbox.listed_ids() == sandbox.ids


def test_nested_array_is_stored_and_only_the_refused_record_is_discarded(qtbot, sandbox, uploader):  # 6.2.1
    """배열 안의 배열은 그대로 저장된다. 서버가 거부하는 기록(예약된 항목 이름)은 그것만 버린다."""
    states = []
    uploader.state_changed.connect(states.append)
    good, nested, refused = {"battery": 87}, {"map": [[1, 2]]}, {"__x__": 1}
    uploader.open()
    for seq, data in enumerate((good, nested, refused, good), start=1):
        uploader.upload(SensingRecord(seq, datetime.now(), sandbox.agv_id, data))
    qtbot.waitUntil(lambda: len(uploader._queue) == 0 or len(uploader.failures) > 1, timeout=WAIT)
    assert uploader.failures == ["저장할 수 없는 형식의 기록 1건을 버렸습니다"]
    assert states == [LinkState.CONNECTING, LinkState.CONNECTED]
    stored = [sandbox.read(doc_id).to_dict() for doc_id in sandbox.stored_ids]
    assert [(document["seq"], document["data"]) for document in stored] == [(1, good), (2, nested), (4, good)]
    assert sorted(sandbox.listed_ids()) == sorted(sandbox.stored_ids)


def test_program_stores_what_it_receives(qtbot, sandbox, monkeypatch):  # T-11, FR-30
    monkeypatch.setattr(firebase_uploader, "FirestoreWriter", sandbox.factory)
    base = Settings()
    ctx = build(replace(
        base,
        app=replace(base.app, agv_id=sandbox.agv_id, uploader="firebase"),
        firebase=replace(base.firebase, credential_path=str(KEY)),
        mock=replace(base.mock, sensing_interval_ms=300),
    ))
    qtbot.addWidget(ctx.window)
    failures, sent = [], []
    ctx.uploader.upload_failed.connect(failures.append)
    ctx.controller.upload_requested.connect(sent.append)
    try:
        ctx.controller.start()
        qtbot.waitUntil(lambda: len(sandbox.stored_ids) >= 3 or bool(failures), timeout=WAIT)
        ctx.controller.stop()
        qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=WAIT)
    finally:
        assert ctx.shutdown() is True
    assert failures == []
    stored = [sandbox.read(doc_id).to_dict() for doc_id in list(sandbox.stored_ids)]
    assert len(stored) >= 3
    # 정지하는 순간의 마지막 기록은 메모리에 남을 수 있다 (F-8). 그 앞은 빠짐없이 순서대로 저장된다.
    assert [(document["seq"], document["data"]) for document in stored] == [
        (record.seq, dict(record.data)) for record in sent[: len(stored)]
    ]
