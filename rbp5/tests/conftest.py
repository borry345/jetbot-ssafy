import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest


@pytest.fixture
def capture():
    """capture(signal) -> list: Signal이 방출될 때마다 인자 튜플을 리스트에 넣는다."""

    def _capture(signal):
        got = []
        signal.connect(lambda *args: got.append(args))
        return got

    return _capture


@pytest.fixture
def broker(tmp_path):
    """테스트 전용 Mosquitto. 설치되어 있지 않으면 건너뛴다."""
    from mqtt_broker import Broker, find_mosquitto

    exe = find_mosquitto()
    if exe is None:
        pytest.skip("mosquitto를 찾지 못했습니다 (MOSQUITTO_EXE로 지정할 수 있습니다)")
    broker = Broker(exe, tmp_path)
    broker.start()
    yield broker
    broker.stop()
