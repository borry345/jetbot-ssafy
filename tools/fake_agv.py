"""가짜 AGV: 실제 장비 없이 MQTT 연동을 확인하는 스크립트 (Qt 없이 paho만 쓴다).

    python tools/fake_agv.py --host 127.0.0.1 --port 1883 --agv-id agv01 --interval 1.0

받은 명령을 한 줄씩 출력하고, 주기마다 센싱을 발행한다. 주행 명령이 500 ms 안에 다시 오지 않으면
스스로 정지한다. AGV 쪽이 지켜야 하는 시간 초과 정지(명세서 6.1.3, A-4)의 참고 구현이다.
"""
import argparse
import json
import queue
import sys
import time
from datetime import datetime
from typing import Callable

import paho.mqtt.client as mqtt

DRIVES = ("forward", "backward", "left", "right")
DRIVE_TIMEOUT_MS = 500
POLL_S = 0.01


class DriveWatchdog:
    """지금의 주행 상태와 시간 초과 정지 판정. clock은 밀리초를 돌려주는 함수다."""

    def __init__(self, clock: Callable[[], float] = lambda: time.monotonic() * 1000) -> None:
        self._clock = clock
        self._last_drive = 0.0
        self.state = "stop"

    def command(self, cmd: str) -> None:
        if cmd in DRIVES:
            self.state = cmd
            self._last_drive = self._clock()
        elif cmd == "stop":
            self.state = "stop"

    def expire(self) -> bool:
        """제한 시간이 지났으면 정지하고 True를 돌려준다."""
        if self.state == "stop" or self._clock() - self._last_drive < DRIVE_TIMEOUT_MS:
            return False
        self.state = "stop"
        return True


def say(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S.%f} {text}", flush=True)


def handle(raw: bytes, watchdog: DriveWatchdog) -> None:
    try:
        body = json.loads(raw)
        cmd, seq = body["cmd"], body.get("seq")
    except (ValueError, KeyError, TypeError, AttributeError):
        say(f"알 수 없는 메시지: {raw!r}")
        return
    watchdog.command(cmd)
    say(f"명령 #{seq} {cmd} (상태: {watchdog.state})")


def main() -> None:
    parser = argparse.ArgumentParser(description="가짜 AGV")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--agv-id", default="agv01")
    parser.add_argument("--interval", type=float, default=1.0, help="센싱 발행 주기(초)")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")

    command_topic = f"agv/{args.agv_id}/command"
    sensing_topic = f"agv/{args.agv_id}/sensing"
    # paho 스레드는 받은 것을 넣기만 한다. 접속이 끊겨 paho가 막혀 있어도 시간 초과 판정은 계속 돈다.
    inbox: queue.SimpleQueue[bytes] = queue.SimpleQueue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(_client, _userdata, _flags, reason, _properties) -> None:
        say(f"브로커 접속: {reason}")
        client.subscribe(command_topic, qos=1)

    client.on_connect = on_connect
    client.on_disconnect = lambda _c, _u, _flags, reason, _p: say(f"브로커 연결 끊김: {reason}")
    client.on_message = lambda _c, _u, message: inbox.put(message.payload)
    client.reconnect_delay_set(1, 5)
    client.connect_async(args.host, args.port, keepalive=5)
    client.loop_start()

    watchdog = DriveWatchdog()
    battery, next_sensing = 100.0, time.monotonic()
    try:
        while True:
            try:
                handle(inbox.get(timeout=POLL_S), watchdog)
            except queue.Empty:
                pass
            if watchdog.expire():
                say(f"{DRIVE_TIMEOUT_MS} ms 동안 주행 명령이 없어 스스로 정지")
            if time.monotonic() >= next_sensing:
                next_sensing = time.monotonic() + args.interval
                battery = max(0.0, battery - 0.1)
                data = {
                    "battery": round(battery, 1),
                    "speed": 0.0 if watchdog.state == "stop" else 0.4,
                    "state": watchdog.state,
                }
                body = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "data": data}
                client.publish(sensing_topic, json.dumps(body), qos=0)
    except KeyboardInterrupt:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
