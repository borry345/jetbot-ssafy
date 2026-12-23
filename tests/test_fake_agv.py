"""tools/fake_agv.py: AGV 쪽 시간 초과 정지(A-4)의 참고 구현."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mqtt_broker import Observer

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "fake_agv.py"
sys.path.insert(0, str(SCRIPT.parent))
from fake_agv import DriveWatchdog  # noqa: E402


class Clock:
    now = 10_000

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def dog(clock):
    return DriveWatchdog(clock)


def test_starts_stopped(dog):
    assert dog.state == "stop" and dog.expire() is False


@pytest.mark.parametrize("cmd", ["forward", "backward", "left", "right"])
def test_drive_lasts_499_ms_and_stops_at_500(dog, clock, cmd):
    dog.command(cmd)
    clock.now += 499
    assert dog.expire() is False and dog.state == cmd
    clock.now += 1
    assert dog.expire() is True and dog.state == "stop"
    assert dog.expire() is False  # 정지는 한 번만 알린다


def test_same_command_extends_the_drive(dog, clock):
    dog.command("forward")
    clock.now += 400
    dog.command("forward")
    clock.now += 499
    assert dog.expire() is False and dog.state == "forward"
    clock.now += 1
    assert dog.expire() is True


def test_stop_is_immediate(dog, clock):
    dog.command("forward")
    dog.command("stop")
    assert dog.state == "stop"
    clock.now += 1000
    assert dog.expire() is False


def test_other_commands_do_not_extend_the_drive(dog, clock):
    dog.command("forward")
    clock.now += 400
    dog.command("horn")
    assert dog.state == "forward"
    clock.now += 100
    assert dog.expire() is True


@pytest.mark.integration
@pytest.mark.mqtt
def test_script_stops_by_itself_after_one_forward(broker, qtbot):
    gui = Observer(broker.port, "agv/agv01/sensing")
    script = subprocess.Popen(
        [sys.executable, str(SCRIPT), "--port", str(broker.port), "--interval", "0.05"],
        stdout=subprocess.PIPE, env={**os.environ, "PYTHONUTF8": "1"},
    )

    def states():
        return [message.body["data"]["state"] for message in list(gui.received)]

    try:
        qtbot.waitUntil(lambda: "stop" in states(), timeout=15000)
        already = len(states())
        began = time.monotonic()
        gui.publish("agv/agv01/command", '{"cmd": "forward", "seq": 1}'.encode())
        qtbot.waitUntil(lambda: "forward" in states()[already:], timeout=15000)
        first = states().index("forward")
        qtbot.waitUntil(lambda: "stop" in states()[first:], timeout=15000)
        assert time.monotonic() - began >= 0.5
        assert set(gui.received[-1].body["data"]) == {"battery", "speed", "state"}
    finally:
        script.kill()
        output = script.communicate(timeout=10)[0].decode("utf-8")
        gui.close()
    assert "forward" in output and "스스로 정지" in output
