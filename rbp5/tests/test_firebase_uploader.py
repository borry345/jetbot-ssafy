"""FirebaseUploader: 대기열, 재시도, 상태, 종료 (명세서 6.2, FR-30 ~ FR-33 / F-3 ~ F-10). 네트워크를 쓰지 않는다."""
import gc
import json
import logging
import re
import socket
import subprocess
import sys
import textwrap
import threading
import time
import weakref
from dataclasses import replace
from datetime import datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal

from agv_gui import bootstrap
from agv_gui.config import FirebaseSettings, Settings
from agv_gui.domain.records import SensingRecord
from agv_gui.domain.states import LinkState, SessionState
from agv_gui.services import firebase_uploader
from agv_gui.services.firebase_uploader import DataRejected, FirebaseUploader, FirestoreWriter

WAIT = 10000
CONNECTING, CONNECTED = LinkState.CONNECTING, LinkState.CONNECTED
DISCONNECTED, ERROR = LinkState.DISCONNECTED, LinkState.ERROR


def record(seq):
    return SensingRecord(seq, datetime(2026, 12, 23, 10, 15, 31), "agv01", {"n": seq})


class FakeCloud:
    """기록기 흉내. 문서는 cloud에 쌓이고, 실패와 멈춤을 주입할 수 있다."""

    def __init__(self):
        self.calls = []       # 시도마다 (경로, [(ID, seq)], 제한 시간)
        self.stored = {}      # 문서 ID → seq (저장된 순서)
        self.error = None     # 예외를 넣으면 모든 쓰기가 실패한다
        self.bad = set()      # 이 seq가 들어 있는 묶음은 통째로 거부된다
        self.gate = threading.Event()  # 지우면 쓰기가 멈춘다
        self.gate.set()
        self.opened = []
        self.closed = 0

    def factory(self, path):
        self.opened.append(path)
        return _FakeWriter(self)

    @property
    def seqs(self):
        return list(self.stored.values())


class _FakeWriter:
    def __init__(self, cloud):
        self._cloud = cloud

    def write(self, collection_path, docs, timeout_s):
        cloud = self._cloud
        cloud.calls.append((collection_path, [(doc_id, doc["seq"]) for doc_id, doc in docs], timeout_s))
        error = cloud.error
        assert cloud.gate.wait(30)
        if error is not None:
            raise error
        if any(doc["seq"] in cloud.bad for _, doc in docs):
            raise DataRejected from ValueError("cannot store")
        for doc_id, doc in docs:
            cloud.stored[doc_id] = doc["seq"]

    def close(self):
        self._cloud.closed += 1


class Rig:
    def __init__(self, qtbot, cloud, **settings):
        self._qtbot = qtbot
        self.cloud = cloud
        self.uploader = FirebaseUploader("agv01", FirebaseSettings(**settings), cloud.factory)
        self.states, self.failures = [], []
        self.uploader.state_changed.connect(self.states.append)
        self.uploader.upload_failed.connect(self.failures.append)

    def until(self, condition):
        self._qtbot.waitUntil(lambda: bool(condition()), timeout=WAIT)

    def open(self):
        self.uploader.open()
        self.until(lambda: self.states and self.states[-1] is CONNECTED)
        return self

    def upload(self, *seqs):
        for seq in seqs:
            self.uploader.upload(record(seq))

    def retry_now(self):
        """예약된 재시도를 바로 실행하고, 예약돼 있던 간격(ms)을 돌려준다."""
        timer = self.uploader._retry_timer
        self.until(timer.isActive)
        interval = timer.interval()
        timer.start(0)
        return interval


@pytest.fixture
def cloud():
    cloud = FakeCloud()
    yield cloud
    cloud.gate.set()


@pytest.fixture
def rig(qtbot, cloud):
    rig = Rig(qtbot, cloud)
    yield rig
    cloud.gate.set()
    rig.uploader.close()


# --- 열기와 저장 ---
def test_constants_match_the_specification():
    module = firebase_uploader
    assert (module.BATCH_LIMIT, module.WRITE_TIMEOUT_S) == (100, 5.0)
    assert (module.RETRY_FIRST_MS, module.RETRY_MAX_MS, module.DROP_NOTICE_MS) == (1000, 30000, 5000)
    assert module.CLOSE_WAIT_MS < 1000


def test_open_then_upload_stores_the_record(rig):
    rig.open()
    assert rig.states == [CONNECTING, CONNECTED]
    assert rig.cloud.opened == ["secrets/service-account.json"]
    assert rig.cloud.calls == []  # 열 때 네트워크를 확인하지 않는다
    rig.upload(1)
    rig.until(lambda: rig.cloud.seqs == [1])
    path, [(doc_id, _)], timeout_s = rig.cloud.calls[0]
    assert path == "agvs/agv01/sensing" and len(doc_id) == 20 and timeout_s == 5.0
    assert rig.failures == []


def test_open_twice_is_one_session(rig):
    rig.open()
    rig.uploader.open()
    rig.upload(1)
    rig.until(lambda: rig.cloud.seqs == [1])
    assert rig.states == [CONNECTING, CONNECTED] and len(rig.cloud.opened) == 1


def test_records_uploaded_while_connecting_are_sent_in_order(rig):
    rig.uploader.open()
    rig.upload(1, 2, 3)
    assert rig.cloud.calls == []
    rig.until(lambda: rig.cloud.seqs == [1, 2, 3])


def test_backlog_is_split_into_batches_of_100(rig):
    rig.uploader.open()
    rig.upload(*range(1, 251))
    rig.until(lambda: len(rig.cloud.stored) == 250)
    assert [len(docs) for _, docs, _ in rig.cloud.calls] == [100, 100, 50]
    assert rig.cloud.seqs == list(range(1, 251))


# --- 검토 초점 1: 멈춘 쓰기 ---
def test_upload_returns_at_once_while_a_write_is_stalled(rig, qtbot):
    rig.open()
    rig.cloud.gate.clear()
    rig.upload(1)
    rig.until(lambda: rig.cloud.calls)
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(1)
    began = time.monotonic()
    rig.upload(*range(2, 102))
    assert time.monotonic() - began < 0.5
    rig.until(lambda: len(ticks) >= 20)  # 업로더가 사는 스레드의 이벤트 루프도 계속 돈다
    assert len(rig.cloud.calls) == 1 and rig.cloud.stored == {}
    rig.cloud.gate.set()
    rig.until(lambda: rig.cloud.seqs == list(range(1, 102)))


# --- 검토 초점 2: 실패와 복구 ---
def test_failed_batch_is_retried_with_the_same_ids_and_nothing_is_lost(rig):
    rig.open()
    rig.cloud.error = RuntimeError("boom")
    rig.upload(1)
    rig.until(lambda: rig.failures)
    rig.upload(2, 3)
    rig.cloud.error = None
    rig.retry_now()
    rig.until(lambda: len(rig.cloud.stored) == 3)
    first, second = rig.cloud.calls
    assert second[1][0] == first[1][0]  # 같은 문서 ID
    assert rig.cloud.seqs == [1, 2, 3]
    assert rig.states == [CONNECTING, CONNECTED, DISCONNECTED, CONNECTED]
    assert len(rig.failures) == 1


def test_new_records_do_not_cut_the_retry_wait_short(rig, qtbot):
    rig.open()
    rig.cloud.error = RuntimeError("boom")
    rig.upload(1)
    rig.until(rig_waiting(rig))
    rig.upload(2, 3)
    qtbot.wait(50)
    assert len(rig.cloud.calls) == 1


def rig_waiting(rig):
    return lambda: rig.failures and rig.uploader._retry_timer.isActive()


def test_retry_interval_doubles_to_30_seconds_and_resets(rig):
    rig.open()
    rig.cloud.error = RuntimeError("boom")
    rig.upload(1)
    intervals = []
    for attempt in range(1, 8):
        rig.until(lambda: len(rig.failures) == attempt)
        if attempt == 7:
            rig.cloud.error = None
        intervals.append(rig.retry_now())
    assert intervals == [1000, 2000, 4000, 8000, 16000, 30000, 30000]
    rig.until(lambda: rig.cloud.seqs == [1])
    assert rig.states == [CONNECTING, CONNECTED, DISCONNECTED, CONNECTED]  # 같은 상태를 연달아 내지 않는다

    rig.cloud.error = RuntimeError("boom")
    rig.upload(2)
    rig.until(lambda: len(rig.failures) == 8)
    assert rig.uploader._retry_timer.interval() == 1000


# --- 저장할 수 없는 기록: 그것만 버리고 나머지는 순서대로 보낸다 ---
def discarded(rig):
    """upload_failed로 알린 버린 건수의 합."""
    counts = [re.fullmatch(r"저장할 수 없는 형식의 기록 (\d+)건을 버렸습니다", reason) for reason in rig.failures]
    return sum(int(match[1]) for match in counts)  # 다른 사유가 섞여 있으면 여기서 실패한다


@pytest.mark.parametrize(
    "bad",
    [{5}, {1}, {10}, {4, 7}, {4, 5}, {1, 10}, set(range(1, 11))],
    ids=["middle", "first", "last", "two", "two adjacent", "both ends", "all"],
)
def test_only_the_bad_records_are_discarded(rig, monkeypatch, caplog, bad):
    monkeypatch.setattr(firebase_uploader, "DROP_NOTICE_MS", 20)
    rig.cloud.bad = bad
    rig.uploader.open()
    with caplog.at_level(logging.WARNING):
        rig.upload(*range(1, 11))
        rig.until(lambda: len(rig.uploader._queue) == 0 and discarded(rig) == len(bad))
    assert rig.cloud.seqs == [seq for seq in range(1, 11) if seq not in bad]
    assert rig.states == [CONNECTING, CONNECTED]  # 연결 문제가 아니므로 표시를 바꾸지 않는다
    logged = [int(seq) for r in caplog.records for seq in re.search(r"seq ([\d, ]+)", r.getMessage())[1].split(",")]
    assert logged == sorted(bad)
    assert "ValueError: cannot store" in caplog.text
    ids = {}
    for _, docs, _ in rig.cloud.calls:
        for doc_id, seq in docs:
            assert ids.setdefault(seq, doc_id) == doc_id  # 나눠 보내도 문서 ID는 그대로다


def test_isolating_does_not_wait_and_batches_grow_back(rig):
    rig.cloud.bad = {150}
    rig.uploader.open()
    rig.upload(*range(1, 1001))
    rig.until(lambda: len(rig.uploader._queue) == 0)
    assert len(rig.cloud.stored) == 999 and not rig.uploader._retry_timer.isActive()
    assert len(rig.cloud.calls) < 40
    assert len(rig.cloud.calls[-2][1]) == 100


def test_discards_are_reported_in_groups(rig, monkeypatch):
    monkeypatch.setattr(firebase_uploader, "DROP_NOTICE_MS", 1000)
    rig.cloud.bad = {1, 2, 3, 4, 5}
    rig.uploader.open()
    rig.upload(1, 2, 3, 4, 5)
    rig.until(lambda: len(rig.uploader._queue) == 0)
    rig.until(lambda: discarded(rig) == 5)
    assert len(rig.failures) == 2  # 첫 건은 바로, 나머지는 묶어서


def test_network_failure_while_isolating_is_retried_not_discarded(rig):
    rig.open()
    rig.cloud.bad = {2}
    rig.cloud.error = RuntimeError("network")
    rig.upload(1, 2, 3)
    for attempt in range(1, 4):
        rig.until(lambda: len(rig.failures) == attempt)
        assert rig.retry_now() == 1000 * 2 ** (attempt - 1)
    rig.until(lambda: len(rig.failures) == 4)
    assert len(rig.uploader._queue) == 3 and rig.cloud.stored == {}
    rig.cloud.error = None
    rig.retry_now()
    rig.until(lambda: rig.cloud.seqs == [1, 3])
    assert rig.states == [CONNECTING, CONNECTED, DISCONNECTED, CONNECTED]
    assert rig.failures[4:] == ["저장할 수 없는 형식의 기록 1건을 버렸습니다"]


def test_unreported_discards_are_logged_at_close(rig, caplog):
    rig.cloud.bad = {1, 2}
    rig.open()
    with caplog.at_level(logging.WARNING):
        rig.upload(1, 2)
        rig.until(lambda: len(rig.uploader._queue) == 0)
        rig.uploader.close()
    assert "seq 1)" in caplog.text and "seq 2)" in caplog.text


# --- 검토 초점 3: 상한 ---
def test_overflow_keeps_the_newest_and_is_reported_in_groups(qtbot, cloud, monkeypatch, caplog):
    monkeypatch.setattr(firebase_uploader, "DROP_NOTICE_MS", 100)
    rig = Rig(qtbot, cloud, queue_limit=3)
    rig.uploader.open()
    with caplog.at_level(logging.WARNING):
        rig.upload(*range(1, 11))
    assert len(rig.failures) == 1 and "1건" in rig.failures[0]  # 첫 건은 바로, 나머지는 묶어서
    rig.until(lambda: len(rig.failures) == 2)
    assert "6건" in rig.failures[1]
    assert [r.levelname for r in caplog.records] == ["WARNING"] * 2
    rig.until(lambda: cloud.seqs == [8, 9, 10])
    qtbot.wait(150)
    assert len(rig.failures) == 2
    rig.uploader.close()


def test_overflow_during_a_write_does_not_remove_unsent_records(qtbot, cloud):
    rig = Rig(qtbot, cloud, queue_limit=3)
    rig.open()
    cloud.gate.clear()
    rig.upload(1)
    rig.until(lambda: cloud.calls)
    rig.upload(2, 3, 4)  # 쓰는 중인 1이 대기열에서 밀려난다
    cloud.gate.set()
    rig.until(lambda: cloud.seqs == [1, 2, 3, 4])
    rig.uploader.close()


# --- 검토 초점 4: 닫기 ---
def test_close_when_idle(rig):
    rig.open()
    rig.uploader.close()
    assert rig.states == [CONNECTING, CONNECTED, DISCONNECTED]
    assert rig.cloud.closed == 1


def test_close_waits_for_a_write_that_is_about_to_finish(rig):
    rig.open()
    rig.cloud.gate.clear()
    rig.upload(1)
    rig.until(lambda: rig.cloud.calls)
    threading.Timer(0.05, rig.cloud.gate.set).start()
    rig.uploader.close()
    assert rig.cloud.seqs == [1] and rig.cloud.closed == 1


def test_close_returns_within_a_second_while_a_write_is_stalled(rig):
    rig.open()
    rig.cloud.gate.clear()
    rig.upload(1)
    rig.until(lambda: rig.cloud.calls)
    began = time.monotonic()
    rig.uploader.close()
    assert time.monotonic() - began < 1
    assert rig.states[-1] is DISCONNECTED


def test_close_returns_within_a_second_while_the_key_is_being_read(qtbot, cloud):
    release = threading.Event()

    def slow_factory(path):
        release.wait(30)
        return cloud.factory(path)

    uploader = FirebaseUploader("agv01", FirebaseSettings(), slow_factory)
    states = []
    uploader.state_changed.connect(states.append)
    uploader.open()
    began = time.monotonic()
    uploader.close()
    assert time.monotonic() - began < 1
    release.set()
    qtbot.waitUntil(lambda: cloud.closed == 1, timeout=WAIT)  # 늦게 만들어진 기록기도 닫힌다
    qtbot.wait(50)
    assert states == [CONNECTING, DISCONNECTED]


@pytest.mark.parametrize("late_error", [None, RuntimeError("late")])
def test_late_result_does_not_touch_the_next_session(rig, qtbot, late_error):
    rig.open()
    rig.cloud.gate.clear()
    rig.cloud.error = late_error
    rig.upload(1)
    rig.until(lambda: rig.cloud.calls)
    rig.uploader.close()
    rig.cloud.error = None
    rig.uploader.open()
    rig.until(lambda: len(rig.cloud.calls) == 2)  # 새 세션이 같은 기록을 다시 보내다가 멈춰 있다
    states, failures = list(rig.states), list(rig.failures)
    old, new = rig.cloud.calls
    assert old[1] == new[1]
    # 옛 세션의 결과를 새 세션보다 먼저 도착시킨다
    rig.uploader._write_answered.emit(rig.uploader._session - 2, "늦은 실패" if late_error else "", "")
    rig.uploader._write_rejected.emit(rig.uploader._session - 2, "늦은 거부")
    qtbot.wait(50)
    assert (rig.states, rig.failures) == (states, failures) and len(rig.uploader._queue) == 1
    rig.cloud.gate.set()
    rig.until(lambda: rig.cloud.closed == 1 and len(rig.uploader._queue) == 0)
    qtbot.wait(50)
    assert rig.states == states and rig.failures == failures
    assert rig.cloud.seqs == [1]


def test_close_always_reports_even_after_a_failed_write(rig):
    """쓰기 실패로 이미 DISCONNECTED여도, 세션 정지는 close()의 DISCONNECTED를 기다린다."""
    rig.open()
    rig.cloud.error = RuntimeError("boom")
    rig.upload(1)
    rig.until(lambda: rig.states[-1] is DISCONNECTED)
    rig.states.clear()
    rig.uploader.close()
    assert rig.states == [DISCONNECTED]


def test_close_cancels_the_retry(rig, qtbot):
    rig.open()
    rig.cloud.error = RuntimeError("boom")
    rig.upload(1)
    rig.until(rig_waiting(rig))
    rig.uploader.close()
    assert not rig.uploader._retry_timer.isActive()


def test_unsent_records_survive_close_and_are_sent_after_reopen(rig, caplog):  # F-8
    rig.open()
    rig.cloud.error = RuntimeError("boom")
    rig.upload(1, 2)
    rig.until(rig_waiting(rig))
    with caplog.at_level(logging.WARNING):
        rig.uploader.close()
    assert any(r.levelname == "WARNING" and "2건" in r.getMessage() for r in caplog.records)
    rig.cloud.error = None
    rig.states.clear()
    rig.open()
    rig.upload(3)
    rig.until(lambda: rig.cloud.seqs == [1, 2, 3])
    assert rig.states == [CONNECTING, CONNECTED]


def test_nothing_left_means_no_warning_at_close(rig, caplog):
    rig.open()
    rig.upload(1)
    rig.until(lambda: rig.cloud.stored and len(rig.uploader._queue) == 0)
    with caplog.at_level(logging.WARNING):
        rig.uploader.close()
    assert caplog.records == []


# --- 검토 초점 5: 키를 쓸 수 없음 ---
def test_unusable_key_is_an_error_and_records_wait(rig, qtbot):
    def broken(path):
        raise FileNotFoundError(path)

    rig.uploader._writer_factory = broken
    rig.uploader.open()
    rig.until(lambda: rig.states == [CONNECTING, ERROR])
    assert rig.failures == ["서비스 계정 키 파일이 없습니다: secrets/service-account.json"]
    rig.upload(1, 2)
    qtbot.wait(50)
    assert rig.cloud.calls == [] and rig.states == [CONNECTING, ERROR]
    rig.uploader.close()
    assert rig.states[-1] is DISCONNECTED

    rig.uploader._writer_factory = rig.cloud.factory  # 키를 놓고 다시 시작
    rig.open()
    rig.until(lambda: rig.cloud.seqs == [1, 2])


def test_queue_limit_applies_without_a_key(qtbot, cloud):
    def broken(path):
        raise ValueError("bad")

    uploader = FirebaseUploader("agv01", FirebaseSettings(queue_limit=2), broken)
    uploader.open()
    for seq in range(1, 6):
        uploader.upload(record(seq))
    assert len(uploader._queue) == 2
    uploader.close()


# --- F-10: 사유와 로그 ---
def test_reason_is_one_korean_line_and_the_log_hides_identities(rig, caplog):
    rig.open()
    rig.cloud.error = RuntimeError(
        "denied for project demo-1234 (projects/demo-1234/databases/x)\n"
        "see https://console.example/?project=demo-1234 or bot@demo-1234.iam.gserviceaccount.com"
    )
    with caplog.at_level(logging.DEBUG):
        rig.upload(1)
        rig.until(lambda: rig.failures)
    assert "\n" not in rig.failures[0] and "denied" not in rig.failures[0]
    assert "RuntimeError" in caplog.text and "denied" in caplog.text
    assert "demo-1234" not in caplog.text + rig.failures[0]


def test_key_errors_never_reach_the_log_text(rig, caplog):
    def broken(path):
        raise ValueError("private stuff from the key file")

    rig.uploader._writer_factory = broken
    with caplog.at_level(logging.DEBUG):
        rig.uploader.open()
        rig.until(lambda: rig.states == [CONNECTING, ERROR])
    assert "ValueError" in caplog.text
    assert "private stuff" not in caplog.text + rig.failures[0]


# --- 스레드 배치 ---
class _Requester(QObject):
    open_requested = Signal()
    close_requested = Signal()
    upload_requested = Signal(object)


def test_slots_run_in_the_uploader_thread(qtbot, cloud):
    thread = QThread()
    uploader, requester = FirebaseUploader("agv01", FirebaseSettings(queue_limit=1), cloud.factory), _Requester()
    requester.open_requested.connect(uploader.open)
    requester.upload_requested.connect(uploader.upload)
    requester.close_requested.connect(uploader.close)
    seen = []
    uploader.state_changed.connect(lambda state: seen.append((state, QThread.currentThread())), Qt.DirectConnection)
    uploader.upload_failed.connect(lambda _: seen.append(("dropped", QThread.currentThread())), Qt.DirectConnection)
    cloud.gate.clear()
    uploader.moveToThread(thread)
    thread.start()
    try:
        requester.open_requested.emit()
        requester.upload_requested.emit(record(1))
        requester.upload_requested.emit(record(2))  # 상한 1을 넘겨 upload() 안에서 알림이 나온다
        qtbot.waitUntil(lambda: {"dropped", CONNECTED} <= {what for what, _ in seen}, timeout=WAIT)
        cloud.gate.set()
        requester.close_requested.emit()
        qtbot.waitUntil(lambda: seen[-1][0] is DISCONNECTED, timeout=WAIT)
    finally:
        cloud.gate.set()
        thread.quit()
        assert thread.wait(WAIT)
    assert {where for _, where in seen} == {thread}


# --- 버려둔 보조 스레드 ---
def test_abandoned_worker_does_not_destroy_the_uploader_in_its_own_thread(qtbot, cloud, monkeypatch):
    """버려둔 보조 스레드가 업로더의 마지막 참조를 놓으면 QObject가 엉뚱한 스레드에서 파괴되어 프로세스가 죽는다."""
    monkeypatch.setattr(firebase_uploader, "CLOSE_WAIT_MS", 1)
    destroyed_in = []

    class Tracked(FirebaseUploader):
        def __del__(self):
            destroyed_in.append(threading.current_thread())

    cloud.gate.clear()
    uploader = Tracked("agv01", FirebaseSettings(), cloud.factory)
    uploader.open()
    uploader.upload(record(1))
    qtbot.waitUntil(lambda: bool(cloud.calls), timeout=WAIT)
    worker = weakref.ref(uploader._worker)
    uploader.close()
    del uploader
    gc.collect()
    cloud.gate.set()
    qtbot.waitUntil(lambda: worker() is None or not worker().is_alive(), timeout=WAIT)
    assert all(thread is threading.main_thread() for thread in destroyed_in)


def test_program_exits_cleanly_while_a_write_is_stalled(tmp_path):
    """검토 초점 4: 쓰기가 멈춘 채 창을 닫아도 프로그램이 제때, 정상 종료 코드로 끝난다."""
    script = tmp_path / "stalled.py"
    script.write_text(textwrap.dedent('''
        import sys
        import time
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from agv_gui import bootstrap, main
        from agv_gui.config import FirebaseSettings
        from agv_gui.services.firebase_uploader import FirebaseUploader

        class Stalled:
            def write(self, *args):
                print("writing", flush=True)
                time.sleep(60)
            def close(self): pass

        real_build = bootstrap.build
        def build(settings):
            ctx = real_build(settings)
            QTimer.singleShot(0, ctx.controller.start)
            return ctx
        main.build = build
        bootstrap._make_uploader = lambda settings: FirebaseUploader("agv01", FirebaseSettings(), lambda path: Stalled())
        app = QApplication([])
        def leave():
            global began
            began = time.monotonic()
            app.quit()
        QTimer.singleShot(2000, leave)
        code = main.main(["--config", "none.toml"])
        print("took", time.monotonic() - began < 2, flush=True)
        sys.exit(code)
    '''), encoding="utf-8")
    done = subprocess.run([sys.executable, str(script)], cwd=tmp_path, capture_output=True, timeout=30)
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    assert done.stdout.split() == [b"writing", b"took", b"True"]
    assert b"Destroyed while thread" not in done.stderr


# --- 진짜 기록기: 가짜 키와, 접속은 받지만 대답하지 않는 로컬 서버 (외부 접속 없음) ---
@pytest.fixture
def fake_key(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    path = tmp_path / "fake-key.json"
    path.write_text(json.dumps({
        "type": "service_account", "project_id": "fake-project", "private_key": pem, "private_key_id": "0",
        "client_email": "bot@fake-project.iam.gserviceaccount.com", "token_uri": "http://127.0.0.1:9/token",
    }), encoding="utf-8")
    return str(path)


@pytest.fixture
def silent_server(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as server:
        monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", f"127.0.0.1:{server.getsockname()[1]}")
        yield server


def test_real_writer_gives_up_at_the_time_limit(fake_key, silent_server):
    writer = FirestoreWriter(fake_key)
    began = time.monotonic()
    with pytest.raises(Exception) as error:
        writer.write("agvs/test/sensing", [("a" * 20, {"seq": 1})], 0.5)
    assert time.monotonic() - began < 3
    assert type(error.value).__name__ in ("DeadlineExceeded", "ServiceUnavailable")
    writer.close()


@pytest.mark.parametrize("value", [2**70, "\ud800", eval("[" * 90 + "]" * 90)], ids=["big int", "surrogate", "deep"])
def test_real_writer_rejects_values_it_cannot_encode(fake_key, silent_server, value):
    writer = FirestoreWriter(fake_key)
    began = time.monotonic()
    with pytest.raises(DataRejected):
        writer.write("agvs/test/sensing", [("a" * 20, {"seq": 1, "data": {"v": value}})], 5.0)
    assert time.monotonic() - began < 3  # 서버에 보내기 전에 안다
    writer.close()


def test_real_writer_blames_the_data_only_when_the_server_does(fake_key, silent_server, monkeypatch):
    from google.api_core import exceptions
    from google.auth.exceptions import InvalidValue, RefreshError
    from google.cloud.firestore_v1.batch import WriteBatch

    def outcome(error):
        def commit(self, retry, timeout):
            raise error

        monkeypatch.setattr(WriteBatch, "commit", commit)
        with pytest.raises(Exception) as caught:
            writer.write("agvs/test/sensing", [("a" * 20, {"seq": 1})], 5.0)
        return type(caught.value)

    writer = FirestoreWriter(fake_key)
    assert outcome(exceptions.InvalidArgument("x")) is DataRejected
    # 보내는 단계의 ValueError 계열은 인증·채널 문제일 수 있으므로 데이터 탓으로 보지 않는다
    for error in (
        ValueError("closed channel"), InvalidValue("x"), RefreshError("x"), exceptions.PermissionDenied("x"),
        exceptions.NotFound("x"), exceptions.FailedPrecondition("x"), exceptions.ResourceExhausted("x"),
        exceptions.ServiceUnavailable("x"), exceptions.DeadlineExceeded("x"), exceptions.InternalServerError("x"),
    ):
        assert outcome(error) is type(error)
    writer.close()


def test_real_writers_use_their_own_app_and_remove_it(fake_key, silent_server):  # F-9
    import firebase_admin

    before = set(firebase_admin._apps)
    writers = [FirestoreWriter(fake_key), FirestoreWriter(fake_key)]
    assert len(set(firebase_admin._apps) - before) == 2
    for writer in writers:
        writer.close()
    assert set(firebase_admin._apps) == before


def test_real_writer_names_the_identities_to_hide(fake_key, silent_server):
    writer = FirestoreWriter(fake_key)
    assert set(writer.identities) == {"bot@fake-project.iam.gserviceaccount.com", "fake-project"}
    writer.close()


# --- 프로그램 전체: 클라우드가 어떤 상태든 세션과 화면은 정상이다 (FR-31, FR-33) ---
def build_app(qtbot, key_path, monkeypatch=None, factory=None):
    if factory is not None:
        monkeypatch.setattr(firebase_uploader, "FirestoreWriter", factory)
    base = Settings()
    ctx = bootstrap.build(replace(
        base,
        app=replace(base.app, uploader="firebase"),
        firebase=replace(base.firebase, credential_path=str(key_path)),
        mock=replace(base.mock, sensing_interval_ms=10),
    ))
    qtbot.addWidget(ctx.window)
    return ctx


def run_session(qtbot, ctx):
    """시작해서 센싱이 5건 이상 표시될 때까지 돌린다."""
    ctx.controller.start()
    qtbot.waitUntil(lambda: ctx.window.ui.tblSensing.model().rowCount() >= 5, timeout=WAIT)
    assert ctx.controller.state is SessionState.RUNNING


@pytest.mark.parametrize("content", [None, "not json", "[]", "{}", '{"type": "service_account"}'])
def test_app_works_without_a_usable_key(qtbot, tmp_path, content):
    path = tmp_path / "key.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    ctx = build_app(qtbot, path)
    failures = []
    ctx.uploader.upload_failed.connect(failures.append)
    run_session(qtbot, ctx)
    qtbot.waitUntil(lambda: ctx.window.ui.lblCloudState.text().endswith("오류"), timeout=WAIT)
    assert len(failures) == 1 and str(path) in failures[0]
    ctx.controller.stop()
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=WAIT)
    assert ctx.shutdown() is True


def test_gui_keeps_running_while_writes_are_stalled(qtbot, monkeypatch, cloud):
    cloud.gate.clear()
    ctx = build_app(qtbot, "unused", monkeypatch, cloud.factory)
    run_session(qtbot, ctx)
    qtbot.waitUntil(lambda: bool(cloud.calls), timeout=WAIT)
    began = time.monotonic()
    for seq in range(1000, 1100):
        ctx.controller.upload_requested.emit(record(seq))
    assert time.monotonic() - began < 0.5
    shown = ctx.window.ui.tblSensing.model().index(0, 0).data()
    qtbot.waitUntil(lambda: ctx.window.ui.tblSensing.model().index(0, 0).data() != shown, timeout=WAIT)
    ctx.controller.on_command_pressed("forward")
    ctx.controller.on_command_released("forward")
    qtbot.waitUntil(lambda: len(ctx.link.sent) == 2, timeout=WAIT)
    assert len(cloud.calls) == 1  # 여전히 멈춰 있다
    began = time.monotonic()
    assert ctx.shutdown() is True
    assert time.monotonic() - began < bootstrap.SERVICE_CLOSE_TIMEOUT_MS / 1000


def test_session_stops_promptly_after_failed_writes(qtbot, monkeypatch, cloud):
    """쓰기 실패로 이미 DISCONNECTED여도 STOPPING 제한 시간(3초)까지 가지 않고 IDLE이 된다."""
    cloud.error = RuntimeError("boom")
    ctx = build_app(qtbot, "unused", monkeypatch, cloud.factory)
    states = []
    ctx.uploader.state_changed.connect(states.append)
    run_session(qtbot, ctx)
    qtbot.waitUntil(lambda: DISCONNECTED in states, timeout=WAIT)
    began = time.monotonic()
    ctx.controller.stop()
    qtbot.waitUntil(lambda: ctx.controller.state is SessionState.IDLE, timeout=WAIT)
    assert time.monotonic() - began < 2
    assert ctx.shutdown() is True
