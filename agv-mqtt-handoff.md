# AGV 쪽 MQTT 구현 요청서

이 문서는 AGV에서 MQTT 통신을 구현할 사람(또는 에이전트)에게 전달하는 문서다. 상대편인 RBP5 관제 프로그램은 이미 완성되어 있으므로, **여기 적힌 규약에 AGV를 맞추는 것**이 일의 전부다.

- 작성일: 2026-12-23
- **이 문서가 규약의 전부다.** RBP5 저장소를 볼 수 없어도 구현할 수 있게 필요한 내용을 모두 옮겨 적었다. 아래에 나오는 RBP5 쪽 파일 이름(`docs/02-specification.md`, `tools/fake_agv.py`)은 출처 표시일 뿐이고, 읽지 않아도 된다.
- 이 문서에 없는 내용은 추측하지 말고 사용자에게 묻는다.

## 0. 배경과 시작 순서

### 0.1 무슨 프로젝트인가

- 사용자 한 명이 AGV(무인 운반차)와 그것을 원격 조종하는 관제 프로그램을 둘 다 만들고 있다.
- 관제 프로그램은 Raspberry Pi 5(이하 RBP5)에서 도는 GUI다. 방향 버튼 네 개로 AGV를 움직이고, AGV가 보낸 센싱 데이터를 표로 보여 주고 Firebase(Firestore)에 올린다.
- 관제 프로그램은 구현과 검증이 끝났다. 지금까지는 실제 AGV 대신 PC에서 도는 가짜 AGV(7절의 코드)로 시험했다.
- **AGV 쪽은 MQTT 부분이 아직 없다.** 그것을 만드는 것이 이 문서의 요청이다. AGV의 하드웨어와 기존 코드가 어떤 상태인지는 이 문서를 쓴 쪽이 모른다.

### 0.2 시작 순서

1. 이 문서를 끝까지 읽는다.
2. AGV 쪽 코드와 환경을 살펴본다 (보드, OS, 언어, 이미 있는 주행 코드).
3. 9절의 항목 중 살펴봐도 알 수 없는 것을 사용자에게 묻는다. 답을 받기 전에 모터를 움직이는 코드를 돌리지 않는다.
4. 구현한다. 모터 없이(상태만 출력) 먼저 8.1절로 확인하고, 그다음 모터를 붙인다.
5. 8.3절의 완료 기준을 직접 해 보고 결과를 보고한다.

### 0.3 일하는 규칙

- 실제로 돌려 보지 않은 것을 "된다"고 보고하지 않는다. 해 보지 않은 항목은 해 보지 않았다고 쓴다.
- RBP5의 프로그램, 설정, Mosquitto는 건드리지 않는다. 바꿔야 하면 사용자에게 요청한다.
- 안전이 먼저다. 모터를 처음 돌릴 때는 바퀴를 띄우거나 모터 전원을 뺀다.

## 1. 전체 그림

```
[RBP5 관제 GUI] --명령--> [Mosquitto 브로커 (RBP5 안)] --명령--> [AGV]
[RBP5 관제 GUI] <--센싱-- [Mosquitto 브로커 (RBP5 안)] <--센싱-- [AGV]
```

- 사람이 RBP5 화면의 방향 버튼을 **누르는 동안** AGV가 움직이고, **떼면** 멈춘다.
- AGV는 주기적으로 센싱 데이터를 보낸다. RBP5가 화면에 표시하고 Firebase에 올린다.
- AGV는 브로커에 **클라이언트로 접속**한다. AGV에 브로커를 띄우지 않는다.

## 2. 만들 것

AGV에서 도는 MQTT 클라이언트 하나. 하는 일은 네 가지다.

1. 브로커에 접속하고, 끊기면 다시 접속한다.
2. 명령 토픽을 구독해 받은 명령대로 모터를 제어한다.
3. 주행 명령이 500 ms 동안 다시 오지 않으면 **스스로 정지**한다. (4.3절, 필수)
4. 센싱 데이터를 주기적으로 발행한다.

RBP5 쪽 코드는 고치지 않는다. 규약을 바꿔야 할 이유가 생기면 구현하지 말고 9절처럼 먼저 물어본다.

## 3. 접속 정보

| 항목 | 값 |
|---|---|
| 브로커 | Mosquitto 2.0.21, RBP5에서 실행 중 |
| 주소 | RBP5의 IP. 2026-12-23 기준 Wi-Fi `192.168.40.33` (DHCP라 바뀔 수 있음), 호스트 이름 `raspberrypi` |
| 포트 | 1883 |
| 인증 / TLS | 없음 (익명 접속 허용) |
| 프로토콜 | MQTT 3.1.1 |
| `agv_id` | `agv01` |

주소와 `agv_id`는 코드에 박지 말고 설정으로 뺀다.

접속 옵션은 다음을 지킨다.

- **clean session = true.** 지속 세션을 쓰면 AGV가 끊긴 동안 쌓인 주행 명령을 브로커가 재접속 때 한꺼번에 전달한다. 절대 쓰지 않는다.
- keepalive 5초. 끊김을 빨리 알아채기 위해서다.
- 클라이언트 ID는 `agv-{agv_id}`처럼 RBP5 쪽(`agv-gui-...`)과 겹치지 않게 한다.
- 재접속 간격은 1초에서 시작해 최대 5초.

## 4. 명령 받기 (RBP5 → AGV)

### 4.1 토픽과 형식

| 항목 | 값 |
|---|---|
| 토픽 | `agv/{agv_id}/command` → `agv/agv01/command` |
| 구독 QoS | 1 |
| retain | 쓰지 않음 |
| 형식 | UTF-8 JSON 객체 |

```json
{ "cmd": "forward", "seq": 12, "ts": "2026-12-23T10:15:30+09:00" }
```

| 필드 | 형 | 의미 |
|---|---|---|
| `cmd` | 문자열 | 아래 표의 값 |
| `seq` | 정수 | RBP5 화면 Command Table의 항목 번호. 로그용이다 |
| `ts` | 문자열 | RBP5가 보낸 시각 (ISO 8601, 시간대 포함). 로그용이다 |

| `cmd` | 동작 |
|---|---|
| `forward` | 전진. 정지할 때까지 계속 |
| `backward` | 후진. 정지할 때까지 계속 |
| `left` | 좌회전. 정지할 때까지 계속 |
| `right` | 우회전. 정지할 때까지 계속 |
| `stop` | 즉시 정지 |

속도 값은 오지 않는다. 속도는 AGV가 정한 고정값을 쓴다.

### 4.2 RBP5가 실제로 보내는 순서

버튼을 1초 눌렀다 떼면 대략 이렇게 온다.

```
t=0 ms     {"cmd":"forward","seq":12,...}   QoS 1   ← 누름
t=200 ms   {"cmd":"forward","seq":12,...}   QoS 0   ← 재송신 (같은 seq)
t=400 ms   {"cmd":"forward","seq":12,...}   QoS 0
t=600 ms   ...
t=1000 ms  {"cmd":"stop","seq":13,...}      QoS 1   ← 뗌
```

여기서 지켜야 할 것:

- **같은 `seq`가 여러 번 오는 것이 정상이다.** 누르는 동안 200 ms마다 같은 명령이 다시 온다. `seq`가 같다고 버리면 안 된다. 받을 때마다 "아직 누르고 있다"는 신호로 보고 4.3의 타이머를 다시 시작한다.
- 같은 명령을 다시 받았다고 모터를 멈췄다 다시 돌리지 않는다. 이미 그 동작 중이면 타이머만 갱신한다.
- `seq = 0`인 `stop`이 올 수 있다. RBP5가 스스로 내는 정지(재접속 직후, RBP5가 비정상 종료했을 때 브로커가 대신 내는 유언)다. 보통 `stop`과 똑같이 처리한다.
- `seq`가 늘 증가한다고 가정하지 않는다. `seq`나 `ts`로 명령을 걸러내지 않는다.
- 주행 중에 다른 주행 명령이 오면 그 동작으로 바꾼다 (예: `forward` 중 `left`).

### 4.3 시간 초과 정지 (필수, 안전)

> 주행 명령(`forward` / `backward` / `left` / `right`)을 받은 뒤 **500 ms 안에 주행 명령이 다시 오지 않으면 AGV가 스스로 정지한다.**

이게 없으면 네트워크가 끊기거나 `stop`이 유실됐을 때 AGV가 계속 달린다. RBP5 쪽 대책(재송신, 유언, 재접속 정지)은 모두 이 동작을 전제로 한다.

구현 조건:

- 타이머는 **MQTT 수신 처리와 독립적으로** 돌아야 한다. 네트워크가 멈추거나 MQTT 라이브러리가 재접속하느라 막혀 있어도 500 ms가 지나면 멈춰야 한다. 수신 콜백 안에서만 시간을 검사하면 안 된다.
- 시간은 벽시계가 아니라 단조 시계(monotonic)로 잰다.
- 판정 주기는 10~20 ms 정도면 된다.
- 500 ms와 200 ms의 관계: 재송신 하나가 유실돼도 다음 것(400 ms)이 오면 계속 달린다.

### 4.4 그 밖에 반드시 멈춰야 하는 경우

- 프로그램을 시작했을 때 (초기 상태는 정지)
- 브로커 연결이 끊겼을 때 (4.3이 500 ms 안에 처리하지만, 끊김을 알아챈 즉시 멈춰도 된다)
- 프로그램이 끝날 때

### 4.5 잘못된 메시지

- JSON이 아니거나, 객체가 아니거나, `cmd`가 없거나, 모르는 `cmd`면 **버리고 로그만 남긴다.** 현재 동작을 바꾸지 않고, 프로그램이 죽으면 안 된다.
- 모르는 필드는 무시한다. 나중에 명령 종류나 필드가 늘 수 있다.

## 5. 센싱 보내기 (AGV → RBP5)

| 항목 | 값 |
|---|---|
| 토픽 | `agv/{agv_id}/sensing` → `agv/agv01/sensing` |
| 발행 QoS | 0 |
| retain | 쓰지 않음 |
| 형식 | UTF-8 JSON 객체 |

```json
{ "ts": "2026-12-23T10:15:31+09:00", "data": { "battery": 87, "speed": 0.4, "state": "forward" } }
```

| 필드 | 필수 | 내용 |
|---|---|---|
| `data` | 필수 | **JSON 객체**여야 한다. 아니면 RBP5가 메시지를 버린다 |
| `ts` | 선택 | AGV가 측정한 시각. 문자열 (ISO 8601 권장). AGV 시계가 안 맞으면 빼도 된다 |

`data` 안의 항목은 AGV가 정한다. RBP5는 내용을 해석하지 않고 그대로 화면에 표시하고 Firestore에 저장한다. 다만 다음을 지킨다.

- 키는 빈 문자열이 아니어야 하고, `__이름__` 꼴(밑줄 두 개로 시작하고 끝남)이면 안 된다. Firestore가 거부한다.
- 값은 숫자, 문자열, 불리언 위주로 평평하게 둔다. 화면의 한 칸에 표시되므로 항목이 많거나 깊으면 읽기 어렵다.
- 주기는 기본 **1초에 1건**. 메시지마다 Firestore 문서 하나가 쓰이므로 (1초 주기면 하루 86,400건) 더 빠르게 보내려면 먼저 물어본다.

센싱은 RBP5가 접속해 있지 않아도 그냥 발행한다. 받는 쪽이 없으면 브로커가 버린다.

## 6. 하지 말 것

- 명령 토픽에 발행하지 않는다. AGV는 명령을 받기만 한다.
- retain 메시지를 쓰지 않는다.
- 지속 세션(clean session = false)을 쓰지 않는다.
- 이 문서에 없는 토픽을 새로 만들지 않는다 (상태 토픽, 응답 토픽 등). 필요하면 9절처럼 제안한다. 예외로 사용자가 승인한 영상 토픽 `agv/{agv_id}/camera`가 있다 (`rbp5-gui-handoff.md`의 `stream`, 규약은 RBP5 쪽 `docs/agv-camera-handoff.md`).
- RBP5의 Mosquitto 설정을 바꾸지 않는다.

## 7. 참고 구현 (Python, paho-mqtt 2.x)

RBP5 관제 프로그램을 시험할 때 쓴 가짜 AGV(`tools/fake_agv.py`)에서 핵심만 옮긴 것이다. 이 코드로 RBP5 쪽 시험을 통과했으므로 규약을 지키는 동작의 기준으로 삼아도 된다. 모터 대신 상태 문자열만 바꾼다. 다른 언어나 보드(ESP32 등)로 구현해도 구조는 같다: **수신은 넣기만 하고, 주 루프가 명령 처리·시간 초과 판정·센싱 발행을 한다.**

```python
import json, queue, time
from datetime import datetime
import paho.mqtt.client as mqtt

DRIVES = ("forward", "backward", "left", "right")
DRIVE_TIMEOUT_MS = 500

class DriveWatchdog:
    def __init__(self):
        self.state = "stop"
        self._last_drive = 0.0

    def command(self, cmd):
        if cmd in DRIVES:
            self.state = cmd                      # 여기서 모터를 해당 동작으로
            self._last_drive = time.monotonic() * 1000
        elif cmd == "stop":
            self.state = "stop"                   # 여기서 모터 정지
        # 모르는 cmd는 아무것도 바꾸지 않는다

    def expire(self):
        if self.state == "stop" or time.monotonic() * 1000 - self._last_drive < DRIVE_TIMEOUT_MS:
            return False
        self.state = "stop"                       # 여기서 모터 정지
        return True

inbox = queue.SimpleQueue()
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="agv-agv01", clean_session=True)
client.on_connect = lambda c, u, f, reason, p: c.subscribe("agv/agv01/command", qos=1)
client.on_message = lambda c, u, m: inbox.put(m.payload)   # 콜백은 넣기만 한다
client.reconnect_delay_set(1, 5)
client.connect_async("192.168.40.33", 1883, keepalive=5)
client.loop_start()

watchdog, next_sensing = DriveWatchdog(), time.monotonic()
while True:
    try:
        raw = inbox.get(timeout=0.01)
        try:
            watchdog.command(json.loads(raw)["cmd"])
        except (ValueError, KeyError, TypeError):
            pass                                  # 잘못된 메시지는 버린다 (로그)
    except queue.Empty:
        pass
    watchdog.expire()                             # 네트워크 상태와 무관하게 매번 판정
    if time.monotonic() >= next_sensing:
        next_sensing = time.monotonic() + 1.0
        body = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"),
                "data": {"battery": 87, "speed": 0.0, "state": watchdog.state}}
        client.publish("agv/agv01/sensing", json.dumps(body), qos=0)
```

## 8. 확인 방법

### 8.1 RBP5 프로그램 없이 (브로커만 있으면 됨)

`mosquitto-clients`가 있는 아무 기기에서 (`<브로커>`는 RBP5 주소):

```bash
# AGV가 보내는 센싱 보기
mosquitto_sub -h <브로커> -t 'agv/agv01/sensing' -v

# 명령 한 번 보내기
mosquitto_pub -h <브로커> -t 'agv/agv01/command' -q 1 -m '{"cmd":"forward","seq":1,"ts":"2026-12-23T10:00:00+09:00"}'
mosquitto_pub -h <브로커> -t 'agv/agv01/command' -q 1 -m '{"cmd":"stop","seq":2,"ts":"2026-12-23T10:00:01+09:00"}'
```

**처음 시험할 때는 바퀴를 띄우거나 모터 전원을 뺀 상태로 한다.**

### 8.2 RBP5 프로그램과 함께

RBP5의 `~/rbp5-mqtt/config/config.toml`에서 `link = "mqtt"`, `agv_id = "agv01"`로 바꾸고 바탕화면 아이콘으로 실행해 "시작"을 누른다. 이 설정 변경은 RBP5 담당(사용자)에게 요청한다.

### 8.3 완료 기준

모두 직접 해 보고 결과를 보고한다. 해 보지 않은 항목은 해 보지 않았다고 쓴다.

| # | 해 볼 것 | 기대 결과 |
|---|---|---|
| 1 | `forward` 1회 발행 후 아무것도 보내지 않음 | 움직이기 시작하고 **약 500 ms 뒤 스스로 정지** |
| 2 | `forward`를 200 ms 간격으로 계속 발행 | 끊김 없이 계속 전진 (멈칫거리지 않음) |
| 3 | 2번 도중 `stop` 발행 | 즉시 정지 |
| 4 | 2번 도중 발행을 그냥 멈춤 | 약 500 ms 뒤 정지 |
| 5 | 2번 도중 AGV의 네트워크를 끊음 (Wi-Fi 끄기 등) | 약 500 ms 뒤 정지 |
| 6 | 5번 뒤 네트워크 복구 | 스스로 재접속. **복구 직후 움직이지 않음** |
| 7 | AGV를 끈 상태에서 `forward`를 여러 번 발행한 뒤 AGV를 켬 | 켜진 뒤 움직이지 않음 (쌓인 명령이 오지 않음) |
| 8 | `forward` 중 `left` 발행 | 좌회전으로 바뀜 |
| 9 | `{"cmd":"fly"}`, `hello`, `[1,2]`, 빈 메시지 발행 | 동작 변화 없음, 프로그램 계속 동작 |
| 10 | `seq`가 0인 `stop` 발행 | 정지 |
| 11 | `mosquitto_sub`로 센싱 토픽 구독 | 정한 주기로 5절 형식의 JSON이 옴 |
| 12 | 브로커(RBP5의 Mosquitto)를 재시작 | AGV가 스스로 재접속하고 명령·센싱이 다시 동작 |
| 13 | RBP5 프로그램으로 버튼을 눌렀다 뗌 | 누르는 동안 이동, 떼면 정지. Sensing Table에 데이터가 올라옴 |

## 9. 아직 정해지지 않은 것 (구현 전에 사용자에게 확인)

이 문서를 쓴 쪽은 AGV의 하드웨어와 소프트웨어를 모른다. 아래는 추측하지 말고 물어본다.

1. **AGV의 실행 환경**: 보드(Raspberry Pi, Jetson, ESP32 등), OS, 언어. 그에 따라 MQTT 라이브러리가 정해진다.
2. **모터 제어 방법**: 이미 있는 주행 함수나 드라이버가 있는지, 이 클라이언트가 그것을 어떻게 호출하는지.
3. **`left` / `right`의 뜻**: 제자리 회전인지, 전진하며 방향을 트는 것인지.
4. **주행 속도**: 고정값을 얼마로 할지.
5. **센싱 항목**: `data`에 무엇을 넣을지 (배터리, 속도, 거리 센서 등)와 주기.
6. **AGV가 브로커에 닿는 네트워크**: RBP5와 같은 Wi-Fi인지, RBP5의 IP가 고정인지.

규약 자체를 바꾸고 싶은 점(예: 속도 값을 명령에 넣기, AGV 상태 토픽 추가)이 있으면 구현하지 말고 제안으로 남긴다. RBP5 쪽도 함께 고쳐야 하기 때문이다.

## 10. 알려진 한계

- 인증과 암호화가 없다. 같은 네트워크의 누구나 명령 토픽에 발행할 수 있다.
- RBP5가 재접속한 직후 `stop`(`seq = 0`)이 한두 번 더 올 수 있다. 정상이다.
- 브로커와 AGV 사이 네트워크가 잠시 멈췄다 풀리면, 그동안 보낸 명령이 뒤늦게 몰려 올 수 있다. 이때도 4.3의 시간 초과 정지 덕분에 마지막 주행 명령 뒤 500 ms면 멈춘다. `ts`로 오래된 명령을 거르는 것은 AGV와 RBP5의 시계가 맞는다는 보장이 없어 규약에 넣지 않았다.
