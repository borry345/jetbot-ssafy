"""업로드 대기열과 문서 변환 (명세서 6.2, F-1 ~ F-3)."""
from datetime import datetime, timedelta, timezone

from agv_gui.domain.records import SensingRecord
from agv_gui.services.upload_queue import UploadQueue, to_document

KST = timezone(timedelta(hours=9))


def record(seq, **changes):
    values = {"received_at": datetime(2026, 12, 23, 10, 15, 31, tzinfo=KST), "device_id": "agv01", "data": {"n": seq}}
    return SensingRecord(seq, **{**values, **changes})


def filled(limit, count):
    queue = UploadQueue(limit)
    for seq in range(1, count + 1):
        queue.put(record(seq))
    return queue


def seqs(batch):
    return [document["seq"] for _, document in batch]


def test_document_has_the_specified_fields():
    at = datetime(2026, 12, 23, 10, 15, 31, tzinfo=KST)
    assert to_document(record(57, data={"battery": 87}, device_ts="2026-12-23T10:15:30+09:00")) == {
        "seq": 57,
        "received_at": at,
        "device_ts": "2026-12-23T10:15:30+09:00",
        "data": {"battery": 87},
    }


def test_missing_device_time_is_stored_as_null():
    assert to_document(record(1))["device_ts"] is None


def test_naive_time_is_taken_as_local_time():
    naive = datetime(2026, 12, 23, 10, 15, 31)
    stored = to_document(record(1, received_at=naive))["received_at"]
    assert stored.tzinfo is not None
    assert stored == naive.astimezone()
    assert stored.replace(tzinfo=None) == naive


def test_ids_are_random_and_firestore_shaped():
    ids = [doc_id for doc_id, _ in filled(1000, 1000).peek_batch(1000)]
    assert len(set(ids)) == 1000
    assert all(len(doc_id) == 20 and doc_id.isascii() and doc_id.isalnum() for doc_id in ids)


def test_uncommitted_batch_comes_back_with_the_same_ids_and_order():
    queue = filled(10, 5)
    first = queue.peek_batch(3)
    assert seqs(first) == [1, 2, 3] and len(queue) == 5
    assert queue.peek_batch(3) == first


def test_commit_removes_only_the_front():
    queue = filled(10, 5)
    queue.peek_batch(3)
    queue.commit(3)
    assert len(queue) == 2 and seqs(queue.peek_batch(100)) == [4, 5]


def test_put_over_the_limit_drops_the_oldest():
    queue = UploadQueue(3)
    assert [queue.put(record(seq)) for seq in range(1, 6)] == [0, 0, 0, 1, 1]
    assert len(queue) == 3 and seqs(queue.peek_batch(10)) == [3, 4, 5]


def test_commit_after_part_of_the_batch_was_dropped():
    queue = filled(3, 3)
    queue.peek_batch(2)        # 1, 2를 보내는 동안
    queue.put(record(4))       # 1이 밀려난다
    queue.commit(2)
    assert seqs(queue.peek_batch(10)) == [3, 4]


def test_commit_after_the_whole_batch_was_dropped():
    queue = filled(3, 3)
    queue.peek_batch(2)
    for seq in (4, 5, 6):
        queue.put(record(seq))
    queue.commit(2)
    assert seqs(queue.peek_batch(10)) == [4, 5, 6]


def test_drops_before_the_peek_do_not_count():
    queue = filled(3, 5)
    queue.peek_batch(2)
    queue.commit(2)
    assert seqs(queue.peek_batch(10)) == [5]
