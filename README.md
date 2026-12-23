# AGV 원격 관제 GUI

Raspberry Pi 5에서 실행하는 AGV 조종·모니터링 프로그램입니다. MQTT로 AGV에 명령을 보내고, AGV가 보낸 상태와 카메라 사진을 화면에 보여 주며, 받은 센싱 데이터를 Firebase(Cloud Firestore)에 올립니다.

![조종 탭](docs/images/control.png)

## 할 수 있는 일

| 기능 | 설명 |
|---|---|
| 방향 조종 | 버튼이나 키보드 방향키를 누르는 동안 움직이고, 떼면 멈춥니다 |
| 정지 | 위쪽 줄의 정지 버튼은 언제나 누를 수 있고, AGV가 하던 작업도 취소합니다 |
| 작업 명령 | 색상 지점으로 이동, 짐 집기·내려놓기, 정렬, 기준 등록, 팔·집게 조작 |
| 자율주행 | 단계 목록을 화면에서 편집한 뒤 한 번에 보내 순서대로 실행시킵니다 |
| 상태 표시 | AGV의 모드, 진행 중인 작업, 적재 여부, 마지막 명령 결과를 항상 보여 줍니다 |
| 확인창 | AGV가 물어보면 창을 띄우고, AGV가 허용한 선택지만 보여 줍니다 |
| 카메라 | AGV가 보내는 사진을 조종 탭에 표시하고, 버튼으로 켜고 끕니다 |
| 기록 | 보낸 명령과 받은 센싱을 최신 15건씩 표로 보여 줍니다 |
| 클라우드 전송 | 받은 센싱을 Firestore에 올립니다. 연결이 끊기면 모아 두었다가 다시 보냅니다 |

AGV가 작업 중이면 정지와 영상 버튼을 뺀 나머지가 잠깁니다.

| 자율주행 탭 | 기록 탭 |
|---|---|
| ![자율주행 탭](docs/images/flow.png) | ![기록 탭](docs/images/records.png) |

## 전체 구성

```mermaid
flowchart LR
    subgraph RBP5["Raspberry Pi 5"]
        GUI["관제 GUI<br/>(이 저장소)"]
        Broker["Mosquitto<br/>MQTT 브로커"]
    end
    AGV["AGV"]
    Cloud[("Cloud Firestore")]

    GUI -- "명령<br/>agv/{id}/command" --> Broker
    Broker -- "센싱 · 사진<br/>agv/{id}/sensing, camera" --> GUI
    Broker <--> AGV
    GUI -- "센싱 기록" --> Cloud
```

GUI와 브로커는 같은 Raspberry Pi에서 돌고, AGV가 Wi-Fi로 그 브로커에 접속합니다.

## 빠른 시작

Python 3.11 이상이 필요합니다.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python -m agv_gui.main               # Windows: .venv\Scripts\python
```

설정 파일이 없으면 **모의 연결**로 뜹니다. AGV, 브로커, Firebase 없이 화면과 버튼을 눌러 볼 수 있고, 실제로는 아무것도 보내지 않습니다.

## 실제 장비에 연결하기

1. Raspberry Pi에 Mosquitto를 설치하고 실행합니다.
2. `config/config.example.toml`을 `config/config.toml`로 복사해 고칩니다.

   ```toml
   [app]
   agv_id = "agv01"
   link = "mqtt"            # "mock"이면 모의 연결
   uploader = "firebase"    # "mock"이면 Firestore에 올리지 않음

   [mqtt]
   host = "127.0.0.1"       # GUI와 브로커가 같은 기기일 때
   port = 1883
   ```

3. Firestore에 올리려면 Firebase 서비스 계정 키를 `secrets/service-account.json`에 둡니다.
4. 프로그램을 띄우고 `시작`을 누릅니다. AGV 쪽에서 원격 조종을 켜야 명령이 실행됩니다.

`config/config.toml`과 `secrets/`는 저장소에 올라가지 않습니다. 키 파일은 절대 커밋하지 마세요.

> Firestore에는 센싱 1건이 문서 1건으로 올라갑니다. 1초에 1건이면 하루 86,400건이므로 무료 한도(하루 쓰기 2만 건)를 넘습니다.

## MQTT 규약 요약

| 용도 | 방향 | 토픽 | QoS |
|---|---|---|---|
| 명령 | GUI → AGV | `agv/{agv_id}/command` | 1 |
| 센싱 | AGV → GUI | `agv/{agv_id}/sensing` | 0 |
| 카메라 사진 (JPEG) | AGV → GUI | `agv/{agv_id}/camera` | 0 |

```json
{ "cmd": "forward", "seq": 12, "ts": "2026-12-23T10:15:30+09:00" }
```

- 방향 명령은 누르는 동안 200 ms마다 다시 보냅니다. **AGV는 500 ms 동안 명령이 없으면 스스로 멈춰야 합니다.**
- GUI가 비정상 종료하면 브로커가 대신 `stop`을 보냅니다 (Last Will). 다시 접속한 직후에도 `stop`을 먼저 보냅니다.
- 작업 명령은 누를 때 한 번만 보냅니다.

AGV 쪽 구현자를 위한 문서는 [방향 조종과 접속](docs/agv-mqtt-handoff.md), [작업 명령과 상태 값](docs/rbp5-gui-handoff.md), [카메라 사진](docs/agv-camera-handoff.md)입니다.

## 구조

역할별로 계층을 나누고, 통신은 화면과 다른 스레드에서 돕니다. 계층 사이는 Qt Signal로만 주고받습니다.

```mermaid
flowchart TB
    UI["UI<br/>MainWindow · 패널 · 표 모델"]
    App["App<br/>SessionController"]
    Domain["Domain<br/>명령 정의 · 기록 · 상태 · 단계 목록"]
    subgraph Service["Service (각자 QThread)"]
        Link["AgvLink<br/>Mqtt / Mock"]
        Up["CloudUploader<br/>Firebase / Mock"]
    end

    UI -- "버튼 입력" --> App
    App -- "화면 갱신" --> UI
    App --> Domain
    App -- "송신 요청" --> Link
    Link -- "센싱 · 사진 · 송신 결과" --> App
    App -- "업로드 요청" --> Up
```

```
src/agv_gui/
├── domain/      Qt 없이 동작하는 규칙: 명령 목록, 기록, 번호, 단계 목록, AGV 상태 해석
├── ui/          화면: main_window.ui (Qt Designer), 패널, 스타일
├── app/         SessionController: 입력을 명령으로, 수신을 화면과 업로드로 연결
├── services/    MQTT 연결, Firestore 업로드, 모의 구현
├── bootstrap.py 객체를 만들고 Signal을 잇는 곳
└── config.py    설정 파일 읽기와 검사
tools/fake_agv.py   AGV 없이 MQTT 연동을 확인하는 가짜 AGV
tests/              자동 시험
```

새 조종 버튼은 `domain/commands.py`에 명령 정의 한 건을 추가하면 생깁니다.

## 시험

```bash
python -m pytest -m "not integration"   # 외부 시스템 없이 도는 시험
python -m pytest -m mqtt                # Mosquitto 실행 파일이 필요 (전용 포트로 따로 띄움)
python -m pytest -m firebase            # 시험용 Firebase 프로젝트와 키가 필요
```

AGV 없이 MQTT 연결을 눈으로 확인하려면 가짜 AGV를 띄웁니다.

```bash
python tools/fake_agv.py --host 127.0.0.1 --port 1883 --agv-id agv01
```

## 문서

| 문서 | 내용 |
|---|---|
| [기획서](docs/01-project-plan.md) | 목표, 범위, 단계 |
| [명세서](docs/02-specification.md) | 요구사항, 구조, 인터페이스, 화면 |
| [검증 정책](docs/03-verification-policy.md) | 확인과 시험 규칙 |
| [검증 기록](docs/verification-log.md) | 실제로 확인한 내용 |

## 알려진 한계

- MQTT에 인증과 암호화가 없습니다. 믿을 수 있는 내부망에서만 쓰세요.
- 업로드 대기열은 메모리에만 있어, 프로그램을 끄면 아직 못 올린 기록은 사라집니다.
- AGV 상태는 1초마다 오므로, 작업 시작 직후 최대 1초 동안은 버튼이 잠기지 않습니다.
- 카메라 사진은 대략 확인용입니다 (초당 5장 이하).
