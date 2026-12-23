"""paho-mqtt로 만든 AGV 링크 (명세서 6.1).

스레드: 이 객체의 상태는 링크 스레드에서만 바뀐다. paho 네트워크 스레드에서 불리는 콜백은
아래 비공개 Signal을 방출하기만 하고, 큐 연결된 이 객체의 Slot이 링크 스레드에서 처리한다.

안전: 주행 명령은 늦게 전달되거나 다시 전달되면 안 된다. 그래서
1. 접속할 때마다 새 paho 클라이언트를 만들고 paho의 자동 재접속을 끈다. 응답을 못 받은 QoS 1 메시지는
   paho 안에 남아 재접속 때 다시 나가는데, 클라이언트를 버리면 함께 사라진다.
2. 비정상으로 닫는 소켓은 RST로 끊는다. 그냥 닫으면 OS가 TCP 버퍼에 남은 명령을 네트워크가 돌아온 뒤에
   계속 전달하려 한다. 정상 종료 때만 버퍼를 끝까지 보낸다.
3. PUBACK이 제때 오지 않으면 실패로 알리는 데 그치지 않고 2번 방식으로 연결을 버린다.
4. 재송신은 지금 연결에서 발행한 명령만 받는다.
"""
import logging
import math
import socket
import struct
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime

import paho.mqtt.client as mqtt
from PySide6.QtCore import Qt, QTimer, Signal, Slot

from agv_gui.config import MqttSettings
from agv_gui.domain.states import LinkState
from agv_gui.services.agv_link import AgvLink
from agv_gui.services.mqtt_codec import decode_sensing, encode_command, topic_for

log = logging.getLogger(__name__)

RETRY_FIRST_MS = 1000   # 재접속 간격. 실패할 때마다 2배씩, 최대 RETRY_MAX_MS
RETRY_MAX_MS = 5000
ACK_TIMEOUT_MS = 2000   # 이 안에 PUBACK이 없으면 실패
CLOSE_GRACE_MS = 500    # close()가 남은 응답을 기다리는 최대 시간
LOOP_STOP_MS = 1000     # close()가 paho 스레드의 끝을 기다리는 최대 시간

STOP = {"cmd": "stop"}
OWN_SEQ = 0             # 링크가 스스로 내는 stop의 번호. Command Table에 행이 없다.
LOST = "연결 끊김"
NO_ANSWER = "응답 없음"


@dataclass(frozen=True)
class _Pending:
    """발행했지만 아직 응답을 받지 못한 명령."""

    seq: int
    info: mqtt.MQTTMessageInfo
    deadline: float  # time.monotonic() 기준


class MqttAgvLink(AgvLink):
    # paho 스레드 → 링크 스레드. 첫 인자는 접속 시도 번호로, 버린 클라이언트가 늦게 보낸 것을 걸러 낸다.
    _connect_answered = Signal(int, str)      # 거부 사유 ("" 이면 접속 성공)
    _connection_ended = Signal(int, str)      # 사유
    _publish_answered = Signal(int, int)      # mid
    _subscribe_refused = Signal(int, int, str)  # mid, 사유
    _message_arrived = Signal(int, object)    # 센싱 페이로드 bytes
    _frame_arrived = Signal(int, object)      # 영상 페이로드 bytes

    def __init__(self, agv_id: str, settings: MqttSettings) -> None:
        super().__init__()
        self._agv_id = agv_id
        self._settings = settings
        self._command_topic = topic_for(settings.command_topic, agv_id)
        self._sensing_topic = topic_for(settings.sensing_topic, agv_id)
        self._camera_topic = topic_for(settings.camera_topic, agv_id)
        self._camera_mid: int | None = None      # 영상 구독 요청의 번호
        self._client_id = ""
        self._client: mqtt.Client | None = None
        self._attempt = 0
        self._opened = False
        self._connected = False
        self._pending: dict[int, _Pending] = {}  # mid → 명령 (발행 순서)
        self._sent_seqs: set[int] = set()        # 지금 연결에서 발행한 명령의 번호
        # AGV가 정지를 받지 못했을 수 있다. 다음에 접속하면 다른 것보다 먼저 stop을 보낸다.
        self._stop_owed = False
        self._retry_ms = RETRY_FIRST_MS
        # 타이머는 링크 스레드에서 만들어야 하므로 open()에서 만든다.
        self._retry_timer: QTimer | None = None
        self._ack_timer: QTimer | None = None
        self._connect_answered.connect(self._on_connect_answered, Qt.QueuedConnection)
        self._connection_ended.connect(self._on_connection_ended, Qt.QueuedConnection)
        self._publish_answered.connect(self._on_publish_answered, Qt.QueuedConnection)
        self._subscribe_refused.connect(self._on_subscribe_refused, Qt.QueuedConnection)
        self._message_arrived.connect(self._on_message_arrived, Qt.QueuedConnection)
        self._frame_arrived.connect(self._on_frame_arrived, Qt.QueuedConnection)

    # --- AgvLink ---
    @Slot()
    def open(self) -> None:
        if self._opened:
            return
        self._opened = True
        if self._retry_timer is None:
            self._retry_timer = QTimer(self)
            self._retry_timer.setSingleShot(True)
            self._retry_timer.timeout.connect(self._connect)
            self._ack_timer = QTimer(self)
            self._ack_timer.setSingleShot(True)
            self._ack_timer.timeout.connect(self._on_ack_timeout)
        # 한 세션 안의 재접속은 같은 ID를 쓴다. 브로커에 옛 연결이 아직 남아 있으면 새 접속이 그것을 밀어낸다.
        self._client_id = f"agv-gui-{self._agv_id}-{uuid.uuid4().hex[:8]}"
        self._retry_ms = RETRY_FIRST_MS
        self.state_changed.emit(LinkState.CONNECTING)
        self._connect()

    @Slot()
    def close(self) -> None:
        if self._opened:
            self._opened = False
            self._retry_timer.stop()
            self._ack_timer.stop()
            client, self._client = self._client, None
            was_connected, self._connected = self._connected, False
            if client is not None and was_connected:
                self._close_connection(client)
            elif client is not None:
                # 접속 중이던 시도를 버린다. 뒤늦게 접속되더라도 유언을 남기지 않게 한다.
                client.will_clear()
                client.disconnect()
                _stop_loop(client, 0)
            self._sent_seqs.clear()
        self.state_changed.emit(LinkState.DISCONNECTED)

    @Slot(int, dict)
    def send(self, seq: int, payload: dict) -> None:
        if not self._connected or not self._publish(seq, payload):
            self.command_result.emit(seq, False, LOST)

    @Slot(int, dict)
    def resend(self, seq: int, payload: dict) -> None:
        if self._connected and seq in self._sent_seqs:
            self._client.publish(self._command_topic, encode_command(payload, seq, datetime.now()), qos=0)

    # --- 접속 ---
    @Slot()
    def _connect(self) -> None:
        self._attempt += 1
        attempt = self._attempt
        settings = self._settings
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=self._client_id,
            clean_session=True,
            reconnect_on_failure=False,
        )
        client.reconnect_delay_set(0, 0)        # 첫 접속에 실패한 paho 스레드가 쉬지 않고 바로 끝나게 한다
        client.max_inflight_messages_set(0)     # 명령을 paho 안에 줄 세워 두지 않는다
        client.will_set(
            self._command_topic, encode_command(STOP, OWN_SEQ, datetime.now()), qos=settings.command_qos, retain=False
        )
        # 콜백은 Signal 방출만 한다 (명세서 5.2).
        client.on_connect = lambda _c, _u, _flags, reason, _p: self._connect_answered.emit(
            attempt, str(reason) if reason.is_failure else ""
        )
        client.on_connect_fail = lambda _c, _u: self._connection_ended.emit(attempt, "브로커에 접속할 수 없음")
        client.on_disconnect = lambda _c, _u, _flags, reason, _p: self._connection_ended.emit(attempt, str(reason))
        client.on_publish = lambda _c, _u, mid, _reason, _p: self._publish_answered.emit(attempt, mid)
        client.on_subscribe = lambda _c, _u, mid, reasons, _p: [
            self._subscribe_refused.emit(attempt, mid, str(reason)) for reason in reasons if reason.is_failure
        ]
        client.on_message = lambda _c, _u, message: (
            self._frame_arrived if message.topic == self._camera_topic else self._message_arrived
        ).emit(attempt, message.payload)
        self._client = client
        client.connect_async(settings.host, settings.port, settings.keepalive_s)
        client.loop_start()

    @Slot(int, str)
    def _on_connect_answered(self, attempt: int, refused: str) -> None:
        if not self._is_current(attempt):
            return
        if refused:
            self._drop(f"브로커가 접속을 거부함: {refused}")
            return
        self._connected = True
        self._retry_ms = RETRY_FIRST_MS
        _prepare_socket(self._client)
        if self._stop_owed:
            log.info("재접속: stop(seq=%d)을 보냅니다", OWN_SEQ)
            self._publish(OWN_SEQ, STOP)
        self._client.subscribe(self._sensing_topic, qos=self._settings.sensing_qos)
        _, self._camera_mid = self._client.subscribe(self._camera_topic, qos=0)
        self.state_changed.emit(LinkState.CONNECTED)

    @Slot(int, str)
    def _on_connection_ended(self, attempt: int, reason: str) -> None:
        if self._is_current(attempt):
            self._drop(reason)

    def _drop(self, reason: str) -> None:
        """지금 연결(또는 접속 시도)을 클라이언트째 버리고 재접속을 예약한다."""
        log.warning("MQTT 연결 실패 또는 끊김 (%s:%d): %s", self._settings.host, self._settings.port, reason)
        client, self._client = self._client, None
        was_connected, self._connected = self._connected, False
        pending, self._pending = self._pending, {}
        self._ack_timer.stop()
        self._sent_seqs.clear()
        if client is not None:
            _abort(client)
        if was_connected:
            self._stop_owed = True
            self.state_changed.emit(LinkState.DISCONNECTED)
        for item in pending.values():
            self._report(item, LOST)
        self._retry_timer.start(self._retry_ms)
        self._retry_ms = min(self._retry_ms * 2, RETRY_MAX_MS)

    def _close_connection(self, client: mqtt.Client) -> None:
        """남은 응답을 잠시 기다린 뒤 정상 DISCONNECT 한다. 정상 종료이므로 유언은 발행되지 않는다."""
        pending, self._pending = self._pending, {}
        deadline = time.monotonic() + CLOSE_GRACE_MS / 1000
        for item in pending.values():
            item.info.wait_for_publish(max(0.0, deadline - time.monotonic()))
            answered = item.info.is_published()
            self._stop_owed = self._stop_owed or not answered
            self._report(item, "" if answered else NO_ANSWER)
        _set_abort_on_close(client, False)
        if client.disconnect() != mqtt.MQTT_ERR_SUCCESS:
            self._stop_owed = True  # 이미 끊겨 있었다
        if not _stop_loop(client, LOOP_STOP_MS):
            log.warning("MQTT 연결이 제때 닫히지 않아 강제로 끊습니다")
            self._stop_owed = True
            _abort(client)

    def _is_current(self, attempt: int) -> bool:
        return self._client is not None and attempt == self._attempt

    # --- 발행 ---
    def _publish(self, seq: int, payload: dict) -> bool:
        """명령을 발행하고 응답을 기다리는 목록에 넣는다. 연결이 이미 끊겼으면 False."""
        info = self._client.publish(
            self._command_topic,
            encode_command(payload, seq, datetime.now()),
            qos=self._settings.command_qos,
            retain=False,
        )
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            return False  # 곧 _connection_ended가 온다. 이 메시지는 클라이언트와 함께 버려진다.
        self._sent_seqs.add(seq)
        self._pending[info.mid] = _Pending(seq, info, time.monotonic() + ACK_TIMEOUT_MS / 1000)
        self._arm_ack_timer()
        return True

    @Slot(int, int)
    def _on_publish_answered(self, attempt: int, mid: int) -> None:
        # 재송신(QoS 0)의 완료 알림도 여기로 오지만 목록에 없으므로 지나간다.
        if self._is_current(attempt) and mid in self._pending:
            self._report(self._pending.pop(mid), "")
            self._arm_ack_timer()

    @Slot()
    def _on_ack_timeout(self) -> None:
        now = time.monotonic()
        expired = False
        for mid, item in list(self._pending.items()):
            if item.info.is_published():  # 응답은 왔고 알림이 대기열에 있다
                self._report(self._pending.pop(mid), "")
            elif item.deadline <= now:
                expired = True
                self._report(self._pending.pop(mid), NO_ANSWER)
        if expired:
            self._drop(NO_ANSWER)
        else:
            self._arm_ack_timer()

    def _arm_ack_timer(self) -> None:
        oldest = next(iter(self._pending.values()), None)
        if oldest is None:
            self._ack_timer.stop()
        else:
            self._ack_timer.start(max(0, math.ceil((oldest.deadline - time.monotonic()) * 1000)))

    def _report(self, item: _Pending, error: str) -> None:
        if item.seq != OWN_SEQ:
            self.command_result.emit(item.seq, not error, error)
        elif not error:
            self._stop_owed = False

    # --- 수신 ---
    @Slot(int, object)
    def _on_message_arrived(self, attempt: int, raw: bytes) -> None:
        if not self._is_current(attempt):
            return
        try:
            data, device_ts = decode_sensing(raw)
        except ValueError as error:
            log.warning("센싱 메시지를 버립니다: %s", error)
            return
        self.sensing_received.emit(self._agv_id, data, device_ts)

    @Slot(int, object)
    def _on_frame_arrived(self, attempt: int, jpeg: bytes) -> None:
        if self._is_current(attempt):
            self.frame_received.emit(jpeg)

    @Slot(int, int, str)
    def _on_subscribe_refused(self, attempt: int, mid: int, reason: str) -> None:
        if not self._is_current(attempt):
            return
        name, topic = ("영상", self._camera_topic) if mid == self._camera_mid else ("센싱", self._sensing_topic)
        log.error("%s 구독을 브로커가 거부했습니다 (%s): %s", name, topic, reason)


# --- paho 클라이언트 정리 ---
def _prepare_socket(client: mqtt.Client) -> None:
    sock = client.socket()
    if sock is not None:
        try:
            # 작은 패킷(특히 정지)을 앞 패킷의 ACK를 기다리며 묶어 두지 않는다.
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass  # 그사이 끊겼다. _connection_ended가 처리한다.
    _set_abort_on_close(client, True)


def _set_abort_on_close(client: mqtt.Client, abort: bool) -> None:
    """소켓을 닫을 때 보내지 못한 데이터를 버릴지(RST), 끝까지 보낼지(기본 동작) 정한다."""
    sock = client.socket()
    if sock is None:
        return
    linger = struct.pack("hh" if sys.platform == "win32" else "ii", int(abort), 0)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
    except OSError:
        pass  # 이미 닫힌 소켓


def _abort(client: mqtt.Client) -> None:
    """보내지 못한 데이터를 버리며 즉시 끊는다. DISCONNECT를 보내지 않으므로 브로커가 유언을 발행한다."""
    _set_abort_on_close(client, True)
    sock = client.socket()
    if sock is not None:
        sock.close()
    # 소켓은 이미 닫혔으므로 아무것도 보내지 못한다. select에서 기다리는 paho 스레드를 깨워 끝낼 뿐이다.
    client.disconnect()


def _stop_loop(client: mqtt.Client, wait_ms: int) -> bool:
    """paho 스레드를 끝낸다. loop_stop()은 시간 제한이 없어(접속 중이면 몇 초) 별도 스레드에서 부른다."""

    def stop() -> None:
        try:
            client.loop_stop()
        except AttributeError:
            pass  # paho 스레드가 마침 스스로 끝나면 loop_stop 안에서 난다 (_thread가 None이 됨)

    stopper = threading.Thread(target=stop, name="mqtt-loop-stop", daemon=True)
    stopper.start()
    stopper.join(wait_ms / 1000)
    return not stopper.is_alive()
