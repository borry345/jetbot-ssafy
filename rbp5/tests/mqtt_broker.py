"""MQTT 통합 테스트 도구: 테스트 전용 Mosquitto, 구독자, 끊거나 멈출 수 있는 TCP 중계기.

모두 127.0.0.1의 빈 포트만 쓴다. 이미 돌고 있는 Mosquitto 서비스와 1883 포트는 건드리지 않는다.
"""
import json
import os
import random
import select
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import paho.mqtt.client as mqtt

HOST = "127.0.0.1"
READY_TIMEOUT_S = 10


def find_mosquitto() -> str | None:
    """MOSQUITTO_EXE → PATH → Windows 기본 설치 위치 순으로 찾는다."""
    for candidate in (
        os.environ.get("MOSQUITTO_EXE"),
        shutil.which("mosquitto"),
        r"C:\Program Files\mosquitto\mosquitto.exe",
        "/usr/sbin/mosquitto",  # Debian/Raspberry Pi OS: 일반 사용자 PATH에 없다
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def free_port() -> int:
    """같은 포트로 다시 띄워야 하므로, OS가 다른 연결에 임의로 내주는 번호(32768~)를 피해 고른다."""
    for port in random.sample(range(20000, 32000), 100):
        with socket.socket() as probe:
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
            return port
    raise RuntimeError("빈 포트를 찾지 못했습니다")


class Broker:
    """테스트가 띄우고 테스트가 끄는 mosquitto 프로세스 하나."""

    def __init__(self, exe: str, folder: Path) -> None:
        self.port = free_port()
        self._exe = exe
        self._config = folder / "mosquitto.conf"
        self._config.write_text(f"listener {self.port} {HOST}\nallow_anonymous true\n", encoding="utf-8")
        self._log = folder / "mosquitto.log"
        self._process: subprocess.Popen | None = None

    def start(self) -> None:
        with self._log.open("ab") as log:
            self._process = subprocess.Popen(
                [self._exe, "-c", str(self._config), "-v"], stdout=log, stderr=log, stdin=subprocess.DEVNULL
            )
        deadline = time.monotonic() + READY_TIMEOUT_S
        while True:
            if self._process.poll() is not None:
                raise RuntimeError(f"mosquitto가 바로 끝났습니다: {self._log.read_text(errors='replace')}")
            try:
                socket.create_connection((HOST, self.port), timeout=1).close()
                return
            except OSError:
                if time.monotonic() > deadline:
                    self.stop()
                    raise RuntimeError("mosquitto에 접속할 수 없습니다") from None
                time.sleep(0.05)

    def stop(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process.wait(10)
            self._process = None

    def restart(self) -> None:
        self.stop()
        self.start()


@dataclass(frozen=True)
class Received:
    topic: str
    body: dict
    qos: int
    retain: bool

    @property
    def command(self) -> tuple[int, str]:
        return self.body["seq"], self.body["cmd"]


class Observer:
    """브로커에 직접 붙는 구독자 겸 발행자 (AGV 역할). 만들어지면 이미 구독이 끝나 있다."""

    def __init__(self, port: int, topic: str) -> None:
        self.received: list[Received] = []
        subscribed = threading.Event()
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, reconnect_on_failure=False)
        self._client.on_subscribe = lambda *_: subscribed.set()
        self._client.on_message = lambda _client, _data, m: self.received.append(
            Received(m.topic, json.loads(m.payload), m.qos, m.retain)
        )
        self._client.connect(HOST, port)
        self._client.subscribe(topic, qos=2)
        self._client.loop_start()
        assert subscribed.wait(READY_TIMEOUT_S), "구독 응답이 없습니다"

    @property
    def commands(self) -> list[tuple[int, str]]:
        return [message.command for message in list(self.received)]

    def publish(self, topic: str, payload: bytes) -> None:
        self._client.publish(topic, payload, qos=1)

    def close(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()


class Proxy:
    """링크와 브로커 사이의 중계기. 브로커와 구독자는 그대로 둔 채 링크의 네트워크만 망가뜨린다.

    - pass_through(): 정상 중계
    - stall(): 연결은 살아 있지만 아무것도 전달되지 않는다 (Wi-Fi가 잠시 멈춘 상황).
      읽지도 않으므로 보낸 데이터는 OS의 TCP 버퍼에 남고, 풀리면 뒤늦게 전달될 수 있다.
    - cut(): 지금 연결을 모두 끊고 새 접속도 받자마자 끊는다
    """

    def __init__(self, target_port: int) -> None:
        self._target_port = target_port
        self._mode = "pass"
        self._closing = False
        self._server = socket.create_server((HOST, 0))
        self.port = self._server.getsockname()[1]
        self._threads = [threading.Thread(target=self._accept, daemon=True)]
        self._threads[0].start()

    def pass_through(self) -> None:
        self._mode = "pass"

    def stall(self) -> None:
        self._mode = "stall"

    def cut(self) -> None:
        self._mode = "cut"

    def close(self) -> None:
        self._closing = True
        for thread in list(self._threads):
            thread.join(5)
        self._server.close()

    def _accept(self) -> None:
        while not self._closing:
            if not select.select([self._server], [], [], 0.02)[0]:
                continue
            near, _ = self._server.accept()
            if self._mode == "cut":
                near.close()
                continue
            thread = threading.Thread(target=self._pump, args=(near,), daemon=True)
            self._threads.append(thread)
            thread.start()

    def _pump(self, near: socket.socket) -> None:
        far = None
        try:
            while not self._closing and self._mode != "cut":
                if self._mode == "stall":
                    time.sleep(0.01)
                    continue
                if far is None:
                    far = socket.create_connection((HOST, self._target_port), timeout=5)
                for source in select.select([near, far], [], [], 0.02)[0]:
                    if self._mode != "pass":
                        break
                    chunk = source.recv(65536)
                    if not chunk:
                        return
                    if source is near and near.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
                        # 링크가 RST로 끊었다. 실제 네트워크라면 이 데이터는 링크의 송신 버퍼에서
                        # 버려졌을 것이다. Windows는 recv가 오류를 내지만 Linux는 이미 받아 둔
                        # 데이터를 먼저 내주므로, 여기서 버려 같은 상황을 만든다.
                        # 링크가 정상 종료(FIN)로 닫았다면 오류가 없으므로 그대로 전달된다.
                        return
                    (far if source is near else near).sendall(chunk)
        except OSError:
            pass  # 어느 한쪽이 끊겼다. 양쪽을 모두 닫는다.
        finally:
            near.close()
            if far is not None:
                far.close()
