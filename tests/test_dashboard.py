import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from dashboard.hub import Hub
from dashboard.sensing import normalize
from dashboard.server import make_server
from dashboard.sources import FirestoreSource

T = datetime(2026, 12, 23, 9, 30, 0, tzinfo=timezone.utc)


def record(i):
    return {"id": f"d{i}", "t": i * 1000, "seq": i}


def test_normalize_keeps_fields():
    out = normalize("a", {"seq": 57, "received_at": T, "data": {"state": "forward", "left_power": -0.3}})
    assert out["id"] == "a"
    assert out["seq"] == 57
    assert out["t"] == int(T.timestamp() * 1000)
    assert out["data"]["state"] == "forward"
    assert out["data"]["left_power"] == -0.3


def test_normalize_fills_missing_and_wrong_types_with_none():
    out = normalize("a", {"received_at": T, "data": {"camera_fps": "fast", "carrying": 1}})
    assert out["seq"] is None
    assert out["device_ts"] is None
    assert out["data"]["camera_fps"] is None
    assert out["data"]["carrying"] is None
    assert out["data"]["prompt"] is None


@pytest.mark.parametrize("doc", [{}, {"received_at": "2026-12-23"}, None])
def test_normalize_skips_documents_without_timestamp(doc):
    assert normalize("a", doc) is None


def test_normalize_tolerates_non_map_data_and_nan():
    assert normalize("a", {"received_at": T, "data": "x"})["data"]["state"] is None
    out = normalize("a", {"received_at": T, "data": {"left_power": float("nan")}})
    assert out["data"]["left_power"] is None


def test_hub_orders_dedupes_and_trims():
    hub = Hub(limit=3)
    hub.publish([record(3), record(1)])
    hub.publish([record(2), record(3), record(4)])
    assert [r["id"] for r in hub.records()] == ["d2", "d3", "d4"]


def test_hub_sends_only_new_records_to_subscribers():
    hub = Hub(limit=10)
    hub.publish([record(1)])
    queue, first = hub.subscribe()
    assert [r["id"] for r in first["records"]] == ["d1"]
    hub.publish([record(1), record(2)])
    event, payload = queue.get(timeout=1)
    assert event == "records"
    assert [r["id"] for r in payload["records"]] == ["d2"]


def test_hub_reports_error_to_current_and_later_subscribers():
    hub = Hub(limit=10)
    queue, _ = hub.subscribe()
    hub.set_error("끊김")
    assert queue.get(timeout=1) == ("fault", {"message": "끊김"})
    assert hub.subscribe()[1]["error"] == "끊김"


@pytest.fixture
def base_url():
    hub = Hub(limit=10)
    hub.publish([record(1)])
    server = make_server(("127.0.0.1", 0), hub, {"agv": "agv01", "demo": True})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_server_serves_page(base_url):
    with urllib.request.urlopen(base_url + "/", timeout=3) as response:
        assert "text/html" in response.headers["Content-Type"]


@pytest.mark.parametrize("path", ["/../dashboard/server.py", "/secrets/service-account.json", "/nope"])
def test_server_serves_only_known_files(base_url, path):
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(base_url + path, timeout=3)
    assert error.value.code == 404


def test_server_streams_snapshot(base_url):
    with urllib.request.urlopen(base_url + "/events", timeout=3) as response:
        assert response.readline().strip() == b"event: snapshot"
        payload = json.loads(response.readline().decode().removeprefix("data: "))
    assert payload["agv"] == "agv01"
    assert payload["records"][0]["id"] == "d1"
    assert isinstance(payload["now"], int)


def test_firestore_changes_reach_subscribers_except_removed():
    def change(kind, doc_id):
        document = SimpleNamespace(id=doc_id, to_dict=lambda: {"received_at": T, "data": {}})
        return SimpleNamespace(type=SimpleNamespace(name=kind), document=document)

    hub = Hub(limit=10)
    source = object.__new__(FirestoreSource)  # 네트워크 없이 콜백만 시험
    source._hub = hub
    queue, _ = hub.subscribe()
    source._on_snapshot([], [change("ADDED", "new"), change("REMOVED", "old")], None)
    assert [r["id"] for r in queue.get(timeout=1)[1]["records"]] == ["new"]
