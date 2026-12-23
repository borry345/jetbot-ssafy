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
