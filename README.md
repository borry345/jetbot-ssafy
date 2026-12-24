# 🚚 SSAFY AGV

**JetBot(Jetson Nano) + JETANK 팔로 트랙을 달리고 물건을 옮기는 AGV.**
Jupyter 화면에서 직접 조작하거나, Raspberry Pi 5 관제 GUI에서 MQTT로 원격 조종합니다.

| 🛣️ 주행 | 🦾 운반 | 📡 원격 |
|---|---|---|
| 라인 추적, 분기 선택, 색상 발판 정지, 자율주행 | 지우개 검출, 정렬, 집기, 내려놓기 | 방향 조종, 작업 실행, 상태 전송, 영상 송출 |

---

## 🏗️ 아키텍처

### 시스템 구성

```mermaid
flowchart LR
    subgraph AGV["🤖 AGV (Jetson Nano)"]
        UI["Jupyter 화면"] --> M["Mission<br/>주행·작업 중재"]
        R["원격 (MQTT)"] --> M
        CAM["카메라"] --> M
        M --> HW["바퀴 · 팔 · 집게"]
    end
    subgraph RBP5["🖥️ Raspberry Pi 5"]
        BR["Mosquitto 브로커"]
        GUI["관제 GUI"]
    end
    FS[("Cloud Firestore")]

    GUI -- "command" --> BR -- "command" --> R
    R -- "sensing · camera" --> BR --> GUI
    GUI -- "센싱 기록" --> FS
```

### 코드 계층

```mermaid
flowchart TD
    N["main.ipynb (시작 전용)"] --> UI["ui/ 화면과 설정"]
    UI --> C["control/ 주행·정렬·집기·명령 중재"]
    C --> H["hardware/ 바퀴·팔·카메라·MQTT"]
    C --> V["vision/ 보정과 검출"]
    V --> MD["models/ YOLO 추론과 가중치"]
```

| 폴더 | 주요 파일 | 역할 |
|---|---|---|
| `control/` | `mission.py` | 모든 기능을 묶는 중심. 작업은 한 번에 하나 |
| | `line_follow.py`, `continuous.py`, `patrol.py` | 라인 추적, 연속 주행, 자율주행 |
| | `alignment.py`, `pick_place.py` | 지우개 정렬, 집기·내려놓기 |
| | `remote.py`, `feedback.py` | 원격 명령, 500 ms 감시, 확인창 |
| `hardware/` | `motor.py`, `arm.py`, `camera.py`, `mqtt_link.py` | 장치와 통신 접근 |
| `vision/` | `track_detect.py`, `eraser_detect.py`, `fast_line.py` | 트랙·지우개·라인 검출 |
| `ui/` | `dashboard.py` 외 | ipywidgets 화면 |
| `config/` | JSON | 팔 자세, 집기 기준, MQTT 접속 |

---

## 🚀 시작하기

**필요 환경:** JetBot 이미지(Python 3.6+), `jetbot`, `SCSCtrl`, `ipywidgets`, NumPy, OpenCV, PyTorch
원격 기능에는 `pip install paho-mqtt==1.6.1`이 더 필요합니다.

1. 카메라를 쓰는 다른 커널을 종료합니다.
2. `main.ipynb`를 열고 셀을 실행합니다. 카메라는 자동으로 켜지고, 바퀴와 팔은 버튼을 누르기 전에는 움직이지 않습니다.
3. **파일·기록**에서 JSON 경로와 자세를 확인하고 **팔·집게 → 위치 읽기**를 누릅니다.
4. 첫 시험은 **바퀴를 띄우고** 전후좌우를 짧게 눌러 봅니다.
5. 끝낼 때는 **패널 종료**를 누릅니다. Python 파일을 고쳤다면 커널을 재시작합니다.

### 운반 순서

```mermaid
flowchart LR
    A["출발 색 선택<br/>이동"] --> B["지우개 집기<br/>(정렬→내림→닫기→올림)"]
    B --> C["목적지 색 선택<br/>이동"] --> D["내려놓기"]
```

---

## 📡 원격 조종 (MQTT)

1. `config/mqtt.json`의 `host`에 브로커(RBP5) 주소를 넣고 셀을 실행합니다.
2. **MQTT 연결됨**을 확인하고 **원격 켜기**를 누릅니다. 시작할 때는 항상 꺼져 있습니다.

```json
{"host": "<브로커 주소>", "port": 1883, "agv_id": "agv01"}
```

| 토픽 | 방향 | 내용 |
|---|---|---|
| `agv/agv01/command` | RBP5 → AGV | 방향, 정지, 작업, 확인창 응답, 영상 켜기·끄기 |
| `agv/agv01/sensing` | AGV → RBP5 | 상태 JSON, 1초마다 |
| `agv/agv01/camera` | AGV → RBP5 | JPEG, 초당 최대 5장 (켰을 때만) |

```bash
# 상태 보기
mosquitto_sub -h <브로커> -t 'agv/agv01/sensing' -v
# 0.5초 전진
mosquitto_pub -h <브로커> -t agv/agv01/command -m '{"cmd":"forward","seq":1,"ts":"t"}'
```

자세한 규약: [`agv-mqtt-handoff.md`](agv-mqtt-handoff.md) (방향·센싱), [`rbp5-gui-handoff.md`](rbp5-gui-handoff.md) (작업 명령)

### 정지 규칙

| 상황 | 방향 버튼 이동 | 진행 중인 작업 (자율주행 등) |
|---|---|---|
| 500 ms 동안 명령 없음 | 정지 | 영향 없음 |
| MQTT 끊김·재접속 | 정지 | **계속 진행** |
| 관제 자동 정지 (`seq` 0) | 정지 | 무시하고 계속 |
| 관제 정지 버튼 | 정지 | 취소 |
| 화면 **전체 정지** | 정지, 원격 꺼짐 | 취소 |

---

## ⚠️ 안전

- **연결이 끊긴 동안에는 관제에서 작업을 멈출 수 없습니다.** AGV 화면의 `전체 정지`를 쓰세요.
- `전체 정지`는 하드웨어 비상 정지가 아닙니다. 물리 전원 스위치에 손이 닿게 하세요.
- 장애물·낭떠러지 감지 기능이 없습니다. 감독하며 사용하세요.
- 적재 여부는 센서가 아니라 명령 이력으로 판단합니다.
- 브로커 인증과 암호화가 없습니다. 같은 네트워크에서 조종하거나 영상을 볼 수 있습니다.

---

## 🔧 문제 해결

| 증상 | 확인 |
|---|---|
| `paho-mqtt 미설치` | `pip install paho-mqtt==1.6.1` |
| `연결 중`에서 멈춤 | 같은 네트워크인지, `host` 주소, 브로커의 외부 접속 설정 |
| 영상이 멈춤 | **전체 정지 → 재시작**. 안 되면 카메라 점유 커널 종료 후 재시작 |
| 버튼이 잠김 | 원격이 켜져 있거나 작업 중인지 |

## 🧪 시험

PC에서 가짜 장치로 실행합니다. 실제 장치 시험을 대신하지 않습니다.

```bash
python tests/remote_run.py    # 원격 조종과 500 ms 정지
python tests/stream_run.py    # 연속 주행
```

> `mock_run.py`, `remote_task_run.py`, `feedback_run.py`는 현재 주행·팔 자세 변경을 반영하지 못해 끝까지 통과하지 않습니다.

## 📚 문서

[`VERIFICATION.md`](VERIFICATION.md) 실기 확인 절차 · `PATCH_*.md` 변경 이력 · [`handoff/`](handoff/README.md) 기록 내보내기

---

## 📑 발표 자료

![AGV 발표 1 페이지](slides/slide-01.png)

![AGV 발표 2 페이지](slides/slide-02.png)

![AGV 발표 3 페이지](slides/slide-03.png)

![AGV 발표 4 페이지](slides/slide-04.png)

![AGV 발표 5 페이지](slides/slide-05.png)

![AGV 발표 6 페이지](slides/slide-06.png)

![AGV 발표 7 페이지](slides/slide-07.png)

![AGV 발표 8 페이지](slides/slide-08.png)

![AGV 발표 9 페이지](slides/slide-09.png)

![AGV 발표 10 페이지](slides/slide-10.png)

![AGV 발표 11 페이지](slides/slide-11.png)

![AGV 발표 12 페이지](slides/slide-12.png)

![AGV 발표 13 페이지](slides/slide-13.png)

![AGV 발표 14 페이지](slides/slide-14.png)

![AGV 발표 15 페이지](slides/slide-15.png)

![AGV 발표 16 페이지](slides/slide-16.png)

![AGV 발표 17 페이지](slides/slide-17.png)

![AGV 발표 18 페이지](slides/slide-18.png)

---

## 📂 폴더 안내

| 위치 | 내용 |
|---|---|
| 최상위 | AGV (JetBot) 코드 |
| [`rbp5/`](rbp5/README.md) | Raspberry Pi 5 관제 GUI |
| [`web-firebase/`](web-firebase/README.md) | 실시간 관제 웹 대시보드 |
| [`slides/`](slides) | 발표 자료 이미지 |
