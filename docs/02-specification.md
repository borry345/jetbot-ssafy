# AGV 원격 관제 GUI — 기능·설계 명세서

| 항목 | 내용 |
|---|---|
| 문서 버전 | v1.4 |
| 작성일 | 2026-12-23 |
| 상태 | 확정 |
| 관련 문서 | [01-project-plan.md](01-project-plan.md) (기획서) |

> 표기 규칙: **[요구]** 는 요청자가 명시한 내용, **[제안]** 은 위임에 따라 작성자가 정한 내용 (둘 다 확정). `O-n`, `A-n` 은 기획서 5장의 항목 번호.

---

## 1. 실행 환경과 기술 스택

| 구분 | 선택 | 비고 |
|---|---|---|
| 실행 장치 | Raspberry Pi 5, Raspberry Pi OS (64-bit) | [요구] |
| 개발 장치 | Windows PC (Mock 모드로 동일 코드 실행) | [제안] |
| 언어 | Python 3.11 이상 | [요구: Python] |
| GUI | Qt 6 / PySide6, 화면은 Qt Creator에서 `.ui`로 작성 | [요구: Qt Creator] / 바인딩은 O-5 |
| 비동기 | `QThread` + `Signal`/`Slot` | [요구(권장)] |
| MQTT | `paho-mqtt` 2.x | [제안] |
| Firebase | `firebase-admin` (Cloud Firestore) | [제안] O-4 |
| 설정 | TOML 파일 (`tomllib`, 표준 라이브러리) | [제안] |
| 테스트 | `pytest`, `pytest-qt` | [제안] |

---

## 2. 기능 요구사항

### 2.1 세션 (시작/정지)
| ID | 요구사항 | 출처 |
|---|---|---|
| FR-01 | 프로그램 실행 직후는 **대기** 상태다. 통신은 연결되지 않으며 조종 버튼은 비활성이다. | 제안 |
| FR-02 | **시작** 버튼을 누르면 AGV 통신 연결, 센싱 수신(모니터링), 원격 제어가 함께 동작을 시작한다. | 요구 |
| FR-03 | 시작 과정과 이후 모든 통신은 GUI와 병렬로 동작하며, 그동안 화면 조작이 가능하다. | 요구 |
| FR-04 | 동작 중에는 시작 버튼이 **정지** 버튼으로 바뀌고, 누르면 통신을 끊고 대기 상태로 돌아간다. 테이블 내용은 유지한다. | 제안 O-6 |
| FR-05 | AGV 연결 상태와 클라우드 연결 상태를 화면에 표시한다 (연결 안 됨 / 연결 중 / 연결됨 / 오류). | 제안 |

### 2.2 원격 제어
| ID | 요구사항 | 출처 |
|---|---|---|
| FR-10 | 전진, 후진, 좌회전, 우회전 버튼을 제공한다. | 요구 |
| FR-11 | 조종 버튼은 **동작 중** 상태에서만 활성화된다. | 제안 |
| FR-12 | 주행 버튼은 **누르는 순간** 해당 주행 명령을 송신하고, **떼는 순간** 정지 명령을 송신한다. | 요구 |
| FR-13 | 송신은 비동기이며, 버튼 조작이 통신 완료를 기다리지 않는다. | 요구 |
| FR-14 | 새 조종 명령은 **명령 정의 1건 추가**만으로 버튼이 생기고 동작해야 한다. 화면·제어·통신 코드 수정이 필요 없어야 한다. | 요구 |
| FR-15 | 4방향 키는 키보드 방향키로도 같은 방식(누름=이동, 뗌=정지)으로 입력할 수 있다. 키 자동 반복 입력은 무시한다. | 제안 |
| FR-16 | 주행 중 다음 상황에서는 버튼을 떼지 않았어도 정지 명령을 자동 송신한다: 창이 포커스를 잃음, 세션 정지, 창 닫기. | 제안 (안전) |
| FR-17 | 주행 명령은 한 번에 하나만 유효하다. 누른 채 다른 주행 버튼을 누르면 새 명령으로 바뀌고, 정지는 **현재 유효한 명령의 버튼을 뗄 때만** 송신한다. 단, 새 명령의 `release_id`가 앞 명령과 다르면(예: 주행 중 리프트 상승) 앞 명령의 뗌 명령을 먼저 송신한 뒤 새 명령으로 바꾼다. | 제안 |
| FR-18 | 누르고 있는 동안 주행 명령을 일정 주기(기본 200 ms)로 재송신한다. 재송신은 Command Table에 기록하지 않는다. | 제안 (안전, A-4) |
| FR-19 | 명령에는 두 가지 동작 방식이 있다: **누름 유지형**(주행 버튼)과 **1회 실행형**(클릭 1회 = 명령 1회, 확장 버튼의 기본값). | 제안 |

### 2.2.1 작업 명령과 AGV 상태
| ID | 요구사항 | 출처 |
|---|---|---|
| FR-40 | 정지 버튼을 위쪽 줄에 둔다. 세션이 동작 중이면 언제나 누를 수 있고, 누르고 있던 주행도 함께 끝낸다. | AGV 규약 |
| FR-41 | 작업 버튼(색상 이동, 짐, 정렬, 기준, 팔)은 누를 때 명령을 한 번만 송신한다. | AGV 규약 |
| FR-42 | 자율주행 탭에서 단계 목록(최대 50단계)을 편집하고 `순서대로 실행`으로 전체를 한 번에 송신한다. | AGV 규약 |
| FR-43 | 센싱의 `mode`가 `auto`면 주행·작업·자율주행 버튼을 잠근다. 정지와 영상 버튼은 잠그지 않는다. 누르고 있던 주행은 정지를 보내지 않고 끝낸다. 작업 중 연결이 끊기면 다음 센싱이 올 때까지 잠금을 유지한다. | AGV 규약 |
| FR-44 | 센싱의 `mode`, `task`, `carrying`, `result`를 상태 줄에 항상 표시한다. `mode`가 `idle`이면 "AGV 화면에서 원격 켜기 필요"를 안내한다. | AGV 규약 |
| FR-45 | 센싱의 `prompt_id`가 0이 아니면 확인창을 띄우고 `prompt_choices`의 버튼만 보여 준다. 응답에는 같은 `prompt_id`를 넣어 한 번만 송신한다. 남은 시간(60초)을 표시한다. 확인창은 정지 버튼을 가리지 않는다. | AGV 규약 |
| FR-46 | 조종 탭에 AGV 영상을 표시한다. `영상 켜기`·`영상 끄기` 버튼으로 송출을 켜고 끈다. 2초 동안 새 장이 없으면 "영상 없음"으로 표시한다. 영상은 Firestore에 올리지 않는다. | 요구 |

### 2.3 모니터링
| ID | 요구사항 | 출처 |
|---|---|---|
| FR-20 | **Command Table**: 사용자가 누른 제어 명령을 시간 정보와 함께 표시한다. | 요구 |
| FR-21 | **Sensing Table**: Edge Device에서 넘어온 데이터를 시간 정보와 함께 표시한다. | 요구 |
| FR-22 | 각 테이블은 **가장 최신 15건**만 표시한다. 16번째가 들어오면 가장 오래된 1건이 사라진다. | 요구 |
| FR-23 | 최신 데이터가 맨 위 행에 표시된다. | 제안 |
| FR-24 | Command Table에는 송신 결과(대기 / 전송됨 / 실패)를 함께 표시한다. | 제안 |
| FR-25 | 시간 형식은 `YYYY-MM-DD HH:MM:SS` (RBP5 로컬 시각). | 제안 |
| FR-26 | 두 테이블의 첫 열에 **항목 번호**를 표시한다. 번호는 테이블별로 1부터 시작해 기록 1건마다 1씩 증가한다. | 요구 |
| FR-27 | 항목 번호는 프로그램이 실행되는 동안 계속 증가한다. 15건이 넘어 행이 사라지거나 세션을 정지·재시작해도 초기화하지 않는다 (예: 23번째 기록 이후 화면에는 23~9번이 보인다). | 제안 |
| FR-28 | Command Table에는 누름(주행 명령)과 뗌(정지 명령)을 각각 1행으로 기록한다. 자동 송신된 정지(FR-16)도 기록한다. | 제안 |

### 2.4 클라우드 전송
| ID | 요구사항 | 출처 |
|---|---|---|
| FR-30 | AGV에서 수신한 센싱 데이터를 Firebase로 전송한다. | 요구 |
| FR-31 | 전송은 GUI·MQTT와 독립된 스레드에서 수행한다. Firebase 지연이 화면 표시나 명령 송신을 늦추지 않는다. | 요구에서 도출 |
| FR-32 | 전송 실패 시 대기열에 보관하고 재시도한다. 대기열 상한(기본 1,000건)을 넘으면 오래된 것부터 버린다. | 제안 |
| FR-33 | Sensing Table 표시는 Firebase 전송 성공 여부와 무관하게 수신 즉시 이루어진다. | 제안 |

### 2.5 비기능 요구사항
| ID | 요구사항 |
|---|---|
| NFR-01 | GUI 스레드에서 네트워크 호출·대기(`sleep`, 블로킹 I/O)를 하지 않는다. |
| NFR-02 | 버튼을 누르거나 뗀 뒤 Command Table 반영까지 100 ms 이내. |
| NFR-03 | 통신이 끊기거나 실패해도 프로그램이 종료되지 않는다. 자동 재접속한다. |
| NFR-04 | 접속 정보·토픽·인증 키 경로는 설정 파일에서 읽는다. 코드에 하드코딩하지 않는다. |
| NFR-05 | 인증 키 파일은 저장소에 포함하지 않는다. |
| NFR-06 | 통신 구현(Mock / 실제)은 설정 값 하나로 교체된다. |
| NFR-07 | 프로그램 종료 시 스레드를 정상 종료한다 (강제 종료 금지). |
| NFR-08 | 주요 이벤트(연결, 끊김, 송신 실패, 업로드 실패)를 로그 파일에 남긴다. |

---

## 3. 구조 설계 — 역할 분리

### 3.1 계층도

```
┌──────────────────────── GUI 스레드 ────────────────────────┐
│                                                            │
│  UI 계층            MainWindow ─ CommandPanel ─ 테이블 2개  │
│                        │  ▲                                │
│              사용자 입력 │  │ 표시 갱신                       │
│                        ▼  │                                │
│  App 계층           SessionController  (상태·배선·기록 생성) │
│                        │  ▲                                │
└────────────── Signal ──┼──┼── Signal ──────────────────────┘
                         ▼  │
        ┌────────────────────────────┐   ┌────────────────────────────┐
        │ AGV Link 스레드             │   │ Cloud Uploader 스레드       │
        │  AgvLink (인터페이스)        │   │  CloudUploader (인터페이스)  │
        │   ├ MockAgvLink            │   │   ├ MockUploader           │
        │   └ MqttAgvLink            │   │   └ FirebaseUploader       │
        └────────────────────────────┘   └────────────────────────────┘

  Domain 계층 (모든 계층이 참조, 스스로는 아무것도 참조하지 않음)
   CommandSpec / CommandRegistry / CommandRecord / SensingRecord / RecentBuffer
```

### 3.2 계층별 책임과 금지 사항

| 계층 | 구성 요소 | 책임 | 금지 |
|---|---|---|---|
| **Domain** | `CommandSpec`, `CommandRegistry`, `CommandRecord`, `SensingRecord`, `RecentBuffer` | 데이터 형식, 명령 목록, "최신 15건" 규칙 | Qt·네트워크 라이브러리 import |
| **UI** | `MainWindow`, `CommandPanel`, `RecordTableModel` | 위젯 배치, 입력을 Signal로 방출, 받은 기록을 표시 | 통신 라이브러리 import, 서비스 객체 직접 호출 |
| **App** | `SessionController`, `bootstrap` | 세션 상태 기계, 기록 생성, 계층 간 Signal 배선, 스레드 생성·종료 | 위젯 직접 조작, 토픽·페이로드 조립 |
| **Service** | `AgvLink` 계열, `CloudUploader` 계열 | 외부 시스템과의 송수신, 재접속·재시도, 메시지 ↔ 기록 변환 | UI import, 서로를 참조 (AgvLink ↔ CloudUploader) |
| **Config** | `Settings` | 설정 파일 로딩·검증 | 그 외 모든 것 |

**의존 방향**: UI → App → Service → Domain. 역방향 호출은 없고, 역방향 전달은 Signal로만 한다.

### 3.3 구성 요소 명세

#### Domain
- **`CommandSpec`** — 명령 1종의 정의 (불변).
  | 필드 | 설명 | 예 |
  |---|---|---|
  | `id` | 고유 식별자 | `"forward"` |
  | `label` | 버튼·테이블 표시명 | `"전진"` |
  | `group` | 버튼 배치 그룹 | `"drive"` (방향 패드), `"extra"` (확장 영역) |
  | `payload` | AGV로 보낼 명령 값 | `{"cmd": "forward"}` |
  | `shortcut` | 키보드 단축키 (선택) | `"Up"` |
  | `slot` | 방향 패드 내 위치 (`drive` 그룹만) | `"up"` |
  | `mode` | 동작 방식: `"hold"`(누름 유지형) / `"click"`(1회 실행형, 기본값) | `"hold"` |
  | `release_id` | `hold` 명령을 뗄 때 보낼 명령의 `id` | `"stop"` |
  | `visible` | 버튼으로 표시할지 여부 (기본 `True`) | 정지는 `False` |
- **`CommandRegistry`** — `CommandSpec` 목록을 보관. `get(id)`, `by_group(group)` 제공. `validate()`는 모든 `release_id`가 등록된 명령인지 확인하며, `SessionController`가 생성될 때 호출한다 (잘못 등록하면 프로그램이 시작되지 않는다). 초기 등록: 전진·후진·좌회전·우회전(`hold`, `release_id="stop"`)과 정지(`stop`, 버튼 없음).
- **`CommandRecord`** — 명령 1회 실행 기록: `seq`(항목 번호), `timestamp`, `command_id`, `label`, `status`(`PENDING` / `SENT` / `FAILED`), `error`(선택).
- **`SensingRecord`** — 수신 데이터 1건: `seq`(항목 번호, RBP5 수신 순서), `received_at`(RBP5 수신 시각), `device_id`, `data`(dict), `device_ts`(장치가 보낸 시각, 있으면).
- **`SessionState` / `LinkState`** — 세션 상태(4장)와 연결 상태(FR-05)의 열거형.
- **`SequenceCounter`** — 1부터 증가하는 번호 발급기. 명령용·센싱용 각 1개. 번호는 기록을 만드는 쪽(GUI 스레드의 `SessionController`)에서만 발급한다.
- **`RecentBuffer(maxlen=15)`** — 추가 시 상한을 넘으면 가장 오래된 것을 제거. 최신순 조회 제공.

#### UI
- **`MainWindow`** — `.ui`에서 만든 화면을 로드. 방출 Signal: `start_requested()`, `stop_requested()`, `command_pressed(command_id: str)`, `command_released(command_id: str)`, `input_interrupted()`(포커스 상실). 수신 Slot: `set_session_state(state)`, `set_link_state(state)`, `set_cloud_state(state)`.
- **`CommandPanel`** — `CommandRegistry`를 받아 버튼을 구성. `drive` 그룹은 `.ui`에 배치된 방향 패드 4칸에 연결, `extra` 그룹은 확장 영역(격자 레이아웃)에 자동 생성. 모든 버튼과 단축키는 `command_pressed(id)` / `command_released(id)` 두 Signal로 수렴한다. UI는 누름·뗌 사실만 전달하고, 그것이 무슨 명령이 되는지는 판단하지 않는다.
- **`RecordTableModel`** — `QAbstractTableModel`. 내부에 `RecentBuffer`를 가지며 `append(record)`, `update(seq, status)` 제공. Command용·Sensing용은 열 정의만 다르다.

#### App
- **`SessionController`** — GUI 스레드에 거주. 4장의 상태 기계를 소유. 누름·뗌을 명령으로 해석한다: `command_pressed`를 받으면 `CommandRecord`를 만들어 테이블에 추가하고 AgvLink로 송신 요청하며, `hold` 명령이면 "현재 유효한 주행 명령"으로 기억하고 재송신 타이머를 켠다. `command_released`가 현재 유효한 명령의 것이면 타이머를 끄고 `release_id` 명령(정지)을 같은 경로로 기록·송신한다. `input_interrupted`나 세션 정지 시에도 유효한 주행 명령이 있으면 정지를 송신한다. `sensing_received`를 받으면 항목 번호를 붙여 테이블에 추가하고 CloudUploader로 업로드 요청.
  `SessionController`는 서비스 객체를 직접 참조하지 않는다. 요청 Signal(`link_open_requested`, `link_close_requested`, `send_requested(seq, payload)`, `resend_requested(seq, payload)`, `uploader_open_requested`, `uploader_close_requested`, `upload_requested(record)`)을 방출하고, `bootstrap`이 이를 서비스의 Slot에 연결한다.
- **`bootstrap`** — 설정 로딩 → 구현체 선택(Mock/실제) → 객체 생성 → 스레드 배치 → Signal 연결 → 창 표시. 종료 시 역순 정리.

#### Service
- **`AgvLink` (인터페이스)**
  | 구분 | 이름 | 설명 |
  |---|---|---|
  | Slot | `open()` | 연결 시작 |
  | Slot | `close()` | 연결 종료 |
  | Slot | `send(seq: int, payload: dict)` | 명령 송신 (결과를 `command_result`로 회신) |
  | Slot | `resend(seq: int, payload: dict)` | 누름 유지 중 재송신. `seq`는 원래 명령의 번호 (결과 회신 없음, 실패 시 버림) |
  | Signal | `state_changed(state)` | `DISCONNECTED` / `CONNECTING` / `CONNECTED` / `ERROR` |
  | Signal | `sensing_received(device_id: str, data: dict, device_ts)` | 센싱 수신 (번호와 수신 시각은 `SessionController`가 붙인다) |
  | Signal | `frame_received(jpeg: bytes)` | 카메라 영상 한 장. 기록·업로드하지 않고 화면으로 바로 간다 |
  | Signal | `command_result(seq: int, ok: bool, error: str)` | 송신 결과 |
  - **구현 규칙**: 인터페이스(부모 클래스)의 메서드에는 `@Slot`을 붙이지 않고 **구현체에서만** `@Slot`을 붙인다. PySide6에서는 `@Slot`이 붙은 부모 메서드를 자식이 `@Slot`으로 재정의하면 큐 연결이 무시되어 호출한 쪽(GUI) 스레드에서 실행된다. `CloudUploader`도 같다. `tests/test_mock_services.py`가 검사한다.
  - `MockAgvLink`: 타이머로 가짜 센싱 데이터를 생성, 송신은 항상 성공 처리 (옵션으로 실패·지연 주입).
  - `MqttAgvLink`: paho-mqtt 사용. 토픽·페이로드 변환은 `mqtt_codec.py`(Qt·paho 무관)에 격리. 동작 규칙은 6.1.5.
- **`CloudUploader` (인터페이스)**
  | 구분 | 이름 | 설명 |
  |---|---|---|
  | Slot | `open()` / `close()` | 초기화 / 종료 |
  | Slot | `upload(record: SensingRecord)` | 업로드 요청 |
  | Signal | `state_changed(state)` | 연결 상태 |
  | Signal | `upload_failed(reason: str)` | 실패 알림 (로그·상태 표시용) |
  - `MockUploader`: 로그만 남김.
  - `FirebaseUploader`: `firebase-admin` 사용, 실패 시 내부 대기열 + 재시도. 문서 변환과 대기열은 `upload_queue.py`(Qt·firebase 무관)에 둔다. 동작 규칙은 6.2.1.

---

## 4. 세션 상태

```
          start_requested             AgvLink CONNECTED
  ┌──────┐ ─────────────▶ ┌──────────┐ ───────────────▶ ┌─────────┐
  │ IDLE │                │ STARTING │                  │ RUNNING │
  └──────┘ ◀───────────── └──────────┘                  └─────────┘
      ▲     stop_requested                                   │
      │                                                      │ stop_requested
      │      모두 닫힘      ┌──────────┐                      │
      └─────────────────── │ STOPPING │ ◀────────────────────┘
                           └──────────┘
```

| 상태 | 시작/정지 버튼 | 조종 버튼 | 설명 |
|---|---|---|---|
| `IDLE` | "시작" (활성) | 비활성 | 통신 없음 |
| `STARTING` | "종료" (활성) | 비활성 | 연결 시도 중. 화면은 정상 조작 가능 |
| `RUNNING` | "종료" (활성) | 활성 | 모니터링 + 제어 동작 |
| `STOPPING` | 비활성 | 비활성 | 연결 정리 중 |

- `RUNNING` 중 AGV 연결이 끊기면 상태는 `RUNNING`을 유지하고 연결 표시만 바뀐다. AgvLink가 자동 재접속한다. 그동안 누른 명령은 7.2에 따라 처리한다.
- 연결이 끊기거나 유효한 주행 명령의 송신이 실패하면 **진행 중이던 누름을 버린다**. 재송신을 멈추고, 정지 행은 만들지 않는다. 버튼을 계속 누르고 있어도 재접속 뒤 AGV가 다시 움직이지 않으며, 다시 움직이려면 버튼을 새로 눌러야 한다.
- `RUNNING`을 벗어날 때(정지 요청, 창 닫기) 유효한 주행 명령이 있으면 정지 명령을 먼저 송신한 뒤 연결을 닫는다.
- 재접속에 성공하면 AgvLink는 정지 명령을 1회 송신한다 (끊긴 동안 정지가 전달되지 않았을 가능성 대비).
- `STOPPING`이 3000 ms 넘게 이어지면(서비스가 닫힘을 알리지 않음) 경고 로그를 남기고 `IDLE`로 돌아간다.
- Cloud 연결 실패는 세션 상태에 영향을 주지 않는다 (표시와 로그만).

---

## 5. 스레드와 Signal 흐름

### 5.1 스레드 배치
| 스레드 | 거주 객체 | 블로킹 허용 |
|---|---|---|
| GUI (메인) | `MainWindow`, `CommandPanel`, `RecordTableModel`, `SessionController` | 금지 |
| AGV Link (`QThread`) | `AgvLink` 구현체 | 네트워크 I/O 허용 |
| Cloud Uploader (`QThread`) | `CloudUploader` 구현체 | 네트워크 I/O 허용 |

서비스 객체는 `moveToThread()`로 배치하고, 각 `QThread`는 자체 이벤트 루프를 돌린다.

### 5.2 스레드 규칙
1. 스레드 경계를 넘는 전달은 **Signal/Slot(큐 연결)만** 사용한다. 다른 스레드 객체의 메서드를 직접 호출하지 않는다.
2. Signal로 넘기는 기록 객체는 **불변**으로 취급한다 (넘긴 뒤 수정 금지).
3. 위젯과 테이블 모델은 GUI 스레드에서만 건드린다.
4. 서비스 내부에서 라이브러리가 만드는 별도 스레드(paho 네트워크 스레드 등)의 콜백은 **Signal 방출만** 한다.
5. 공유 변수와 락은 사용하지 않는다.

### 5.3 주요 흐름

**주행 명령 (누름 → 유지 → 뗌)**
```
[GUI] 버튼 누름 → MainWindow.command_pressed("forward")
[GUI] SessionController: 번호 발급 → CommandRecord(#12, 전진, PENDING) → Command Table에 추가
[GUI→Link] AgvLink.send(12, payload)                           ← 큐 연결
[Link] MQTT publish
[Link→GUI] command_result(12, ok, error)                       ← 큐 연결
[GUI] SessionController: #12 행 상태 갱신 (SENT / FAILED)

[GUI] (누르는 동안 200 ms마다) AgvLink.resend(12, payload)      ← 테이블 기록 없음

[GUI] 버튼 뗌 → MainWindow.command_released("forward")
[GUI] SessionController: 재송신 타이머 정지 → CommandRecord(#13, 정지, PENDING) → 테이블 추가
[GUI→Link] AgvLink.send(13, stop payload) → 이후 위와 동일
```

**센싱 수신**
```
[Link] MQTT 메시지 수신 → 디코딩
[Link→GUI] sensing_received(device_id, data, device_ts)        ← 큐 연결
[GUI] SessionController: 번호 발급 → SensingRecord 생성 → Sensing Table에 추가
[GUI→Cloud] CloudUploader.upload(record)                       ← 큐 연결
[Cloud] Firebase 기록 (실패 시 대기열 보관 후 재시도)
```

**종료**
```
창 닫기 → SessionController 정지 → AgvLink.close(), CloudUploader.close()
→ 각 QThread.quit() → wait() → 프로그램 종료
```
- `close()`는 서비스 스레드에서, 앞서 요청한 일(정지 송신 등)이 처리된 뒤 실행된다. 스레드는 그 다음에 끝난다.
- 서비스 하나를 기다리는 시간은 최대 2000 ms다. 넘으면 오류 로그를 남기고 다음 서비스로 넘어간다. 스레드를 강제 종료(`terminate()`)하지 않으며, 남은 스레드는 프로세스가 끝날 때 함께 사라진다.

### 5.4 고속 수신 대비 [제안, P3 이후 필요 시]
센싱 유입이 초당 수십 건 이상이면 테이블 갱신을 일정 주기(예: 100 ms)로 묶어 반영한다. 15건 규칙과 Firebase 전송은 영향받지 않는다.

---

## 6. 외부 인터페이스

MQTT 규약은 RBP5 기준안이다. AGV 쪽과 다르면 설정 파일과 `MqttAgvLink` 내부 코덱만 고친다 (기획서 5.2).

### 6.1 MQTT
| 용도 | 방향 | 토픽 | QoS |
|---|---|---|---|
| 조종 명령 | RBP5 → AGV | `agv/{agv_id}/command` | 1 |
| 센싱 데이터 | AGV → RBP5 | `agv/{agv_id}/sensing` | 0 |
| 카메라 영상 (JPEG, `agv-camera-handoff.md`) | AGV → RBP5 | `agv/{agv_id}/camera` | 0 |

#### 6.1.1 명령 페이로드 (JSON)
```json
{ "cmd": "forward", "seq": 12, "ts": "2026-12-23T10:15:30+09:00" }
```
| `cmd` 값 | 의미 |
|---|---|
| `forward` / `backward` / `left` / `right` | 정지 명령이 올 때까지 해당 동작 지속 |
| `stop` | 정지 |
| `go` (`color`) | 목표 색상으로 이동 |
| `pickup` / `release` / `place_hold` / `place_release` | 짐 |
| `prepare` / `align` / `lift` / `place` | 정렬 |
| `ready` / `reset` | 기준 등록 |
| `arm` (`action`: `up`, `down`, `open`, `close`, `read`, `servo_home`) | 팔과 집게 |
| `workflow` (`steps`) | 단계 목록을 순서대로 실행 |
| `answer` (`prompt_id`, `choice`) | 확인창 응답 |
| `stream` (`on`) | 영상 송출 켜기·끄기 |

`stop` 아래의 명령은 누를 때 QoS 1로 한 번만 보내고 재송신하지 않는다. 값의 범위와 AGV의 처리 규칙은 `rbp5-gui-handoff.md`(작업 명령)와 `agv-camera-handoff.md`(영상)를 따른다.

`seq`는 Command Table의 항목 번호와 같다. 재송신(6.1.3) 메시지는 원래 명령의 `seq`를 그대로 쓴다. RBP5가 스스로 내는 `stop`(유언, 재접속 정지)은 `seq = 0`이며 Command Table에 행이 없다 (재접속 정지는 로그에 남긴다). 유언의 `ts`는 발행 시각이 아니라 접속을 시도한 시각이다.

#### 6.1.2 센싱 페이로드

센싱 페이로드 (JSON) — 항목은 AGV 쪽 정의에 따름:
```json
{ "ts": "2026-12-23T10:15:31+09:00", "data": { "battery": 87, "speed": 0.4 } }
```

화면이 뜻을 알고 쓰는 항목은 `mode`, `task`, `carrying`, `result`, `prompt`, `prompt_id`, `prompt_choices`, `stream`이다 (`rbp5-gui-handoff.md` 6절). 이 항목이 없어도 프로그램은 동작하며 상태 줄에 `-`를 표시한다. 나머지 항목은 Sensing Table에 그대로 나열한다.

#### 6.1.3 안전 정지 규약
| 대책 | 내용 | 구현 위치 |
|---|---|---|
| 재송신 | 누르는 동안 같은 주행 명령을 `hold_repeat_ms`(기본 200) 주기로 재발행. QoS 0 | RBP5 |
| 시간 초과 정지 | 주행 명령 수신 후 500 ms 안에 같은 명령이 다시 오지 않으면 스스로 정지 | **AGV (A-4, 합의 필요)** |
| 유언 메시지 | RBP5가 브로커 접속 시 Last Will로 명령 토픽에 `stop`을 등록. RBP5가 비정상 이탈하면 브로커가 발행 | RBP5 |
| 재접속 정지 | 재접속 직후 다른 명령보다 먼저 `stop` 1회 발행. 끊긴 채 세션을 끝냈다가 다시 시작한 경우도 포함 | RBP5 |

AGV 쪽 시간 초과 정지가 없으면 재송신은 무해한 중복일 뿐이며, `hold_repeat_ms = 0`으로 끌 수 있다.

#### 6.1.4 공통 규칙
- 명령 메시지는 retain하지 않는다 (재접속 시 과거 명령이 재실행되는 것을 방지).
- JSON이 아닌 메시지나 형식 오류는 버리고 로그에 남긴다. 프로그램은 계속 동작한다.
- 토픽 이름, `agv_id`, QoS는 모두 설정 파일 값이다.
- 센싱 메시지는 JSON 객체이고 `data`가 객체여야 한다. `ts`는 문자열이면 쓰고 아니면 없는 것으로 본다.

#### 6.1.5 연결과 송신 결과 (`MqttAgvLink`)
주행 명령이 **늦게 전달되거나 다시 전달되지 않게** 하는 것이 목적이다.

| 상황 | 동작 |
|---|---|
| `open()` | `CONNECTING` → 접속되면 `CONNECTED`. 첫 접속에 실패하는 동안에는 `CONNECTING`을 유지하며 재시도 |
| 예기치 않은 끊김 | `DISCONNECTED`. 재시도 중에도 유지하고 다시 붙으면 `CONNECTED` |
| 재접속 간격 | 1초부터 2배씩, 최대 5초. 시도마다 새 paho 클라이언트를 만들어 옛 메시지가 다시 나가지 않게 한다 |
| 끊긴 동안의 `send` | 발행하지 않고 즉시 `실패(연결 끊김)`. 응답을 기다리던 명령도 끊기면 같은 사유로 실패 |
| PUBACK이 2000 ms 안에 없음 | `실패(응답 없음)`. 이어서 연결을 버리고 재접속한다 (전송 버퍼에 남은 명령이 뒤늦게 전달되는 것을 막고, 유언과 재접속 정지로 AGV를 세운다) |
| 비정상 종료 | 소켓을 RST로 닫아 보내지 못한 데이터를 버린다 |
| 다른 연결에서 보낸 명령의 `resend` | 버린다 |
| `close()` | 남은 응답을 최대 500 ms 기다린 뒤 정상 DISCONNECT (유언 발행 안 됨) → `DISCONNECTED` |

클라이언트 ID는 `agv-gui-{agv_id}-{무작위 8자}`이고 `open()`마다 새로 만든다. clean session을 쓴다.

### 6.2 Firebase (Cloud Firestore)
- 인증: 서비스 계정 키 파일 (경로는 설정 파일, 파일은 `secrets/`에 두고 저장소 제외).
- 저장 위치: `agvs/{agv_id}/sensing/{문서 ID}`. 문서 ID는 기록을 대기열에 넣을 때 한 번 만드는 무작위 20자다. 재시도는 같은 ID로 덮어쓰므로, 저장은 됐는데 응답을 받지 못한 경우에도 중복 문서가 생기지 않는다.
- 문서 형식:
  ```json
  { "seq": 57, "received_at": "<RBP5 수신 시각>", "device_ts": "<장치 시각 또는 null>", "data": { ... } }
  ```
- `seq`는 프로그램을 다시 실행하면 1부터 다시 시작하므로 고유 키로 쓰지 않는다. 정렬 기준은 `received_at`이다.
- `received_at`은 Firestore 타임스탬프다 (시간대가 없는 시각은 RBP5의 로컬 시간대로 본다). `device_ts`는 장치가 보낸 문자열 그대로다.

#### 6.2.1 전송 규칙 (`FirebaseUploader`)
키 읽기와 Firestore 호출은 `open()`마다 만드는 보조 스레드가 하고, 결과는 Signal로만 업로더 스레드에 돌아온다. 그래서 호출이 멈춰 있어도 업로더 스레드의 이벤트 루프는 막히지 않는다.

| 상황 | 동작 |
|---|---|
| `open()` | `CONNECTING` → 키를 읽어 클라이언트를 만들면 `CONNECTED`. 이때 네트워크는 확인하지 않는다 |
| 키 파일이 없거나 읽을 수 없음 | `ERROR` + `upload_failed`. 기록은 대기열에 쌓기만 한다 (상한 적용). 키를 놓고 세션을 다시 시작하면 보낸다 |
| `upload(record)` | 대기열에 넣고 바로 돌아온다 |
| 쓰기 | 대기열 앞에서 최대 100건을 묶어 한 번에 쓴다. 제한 시간 5초, 라이브러리의 자동 재시도는 끈다 |
| 쓰기 실패 (네트워크, 인증, 권한, 한도, 시간 초과, 그 밖에 원인이 분명하지 않은 것) | `DISCONNECTED` + `upload_failed`. 묶음을 대기열 앞에 그대로 두고 1초 뒤 재시도, 실패할 때마다 2배, 최대 30초. 수신 순서를 지킨다 |
| 다시 성공 | `CONNECTED`, 재시도 간격은 1초로 되돌린다 |
| 기록의 값 때문에 실패 (값을 Firestore 형식으로 바꾸다 난 오류, 서버의 `InvalidArgument`) | 그 기록만 버린다. 묶음을 절반씩 줄여 바로 다시 보내고, 한 건만 보내도 거부되면 버린다. 성공하면 묶음 크기를 2배씩 100건까지 되돌린다. 나머지 기록의 순서와 문서 ID는 그대로이고 연결 상태는 바꾸지 않는다. 버린 기록은 묶어서 5초에 한 번 이하로 `seq`와 함께 경고 로그에, 건수를 `upload_failed`로 알린다 |
| 대기열 상한(`queue_limit`) 초과 | 오래된 것부터 버린다. 버린 건수를 묶어서 5초에 한 번 이하로 경고 로그와 `upload_failed`로 알린다 |
| `close()` | 진행 중인 쓰기를 최대 700 ms 기다린 뒤 `DISCONNECTED`. 끝나지 않은 쓰기는 버려두고, 늦게 온 결과는 무시한다 |
| `close()` 때 저장을 확인하지 못한 기록 | 메모리에 두고 건수를 경고 로그에 남긴다. 같은 실행 안에서 다시 시작하면 이어서 보내고, 프로그램을 끝내면 사라진다 |

- 저장할 수 없는 값의 예 (실제 서버와 라이브러리로 확인): 64비트를 넘는 정수, 빈 항목 이름, `__이름__` 꼴의 항목 이름. 배열 안의 배열은 저장된다.
- 같은 상태를 연달아 방출하지 않는다. 단, `close()`는 이미 `DISCONNECTED`여도 방출한다 (세션 정지가 이 신호를 기다린다, 4장).
- `upload_failed`의 사유는 한국어 한 줄이다. 쓰기 예외의 원문은 프로젝트 ID·이메일·URL을 가려 로그에만 남기고, 키를 읽다 난 예외는 종류만 남긴다.

### 6.3 설정 파일 (`config/config.toml`)
```toml
[app]
agv_id = "agv01"
table_rows = 15            # 최신 표시 건수
link = "mock"              # "mock" | "mqtt"
uploader = "mock"          # "mock" | "firebase"

[mqtt]
host = "127.0.0.1"
port = 1883
command_topic = "agv/{agv_id}/command"
sensing_topic = "agv/{agv_id}/sensing"
camera_topic = "agv/{agv_id}/camera"
hold_repeat_ms = 200       # 누름 유지 중 재송신 주기, 0이면 끔
command_qos = 1            # 조종 명령 QoS (0~2)
sensing_qos = 0            # 센싱 수신 QoS (0~2)
keepalive_s = 5            # 연결 확인 주기(초), 1 이상

[firebase]
credential_path = "secrets/service-account.json"
queue_limit = 1000

[mock]
sensing_interval_ms = 1000   # 가짜 센싱 주기
send_delay_ms = 0            # 송신 지연 주입 (T-06은 3000)
fail_sends = false           # true면 모든 송신 실패
```

`config/config.toml`이 없으면 위 값이 기본값으로 쓰인다. 값이 틀리면 어느 절의 어느 항목이 틀렸는지 알리고 실행하지 않는다. `port`는 1~65535, `agv_id`는 빈 문자열이 아니고 `/`, `+`, `#`, 공백이 없어야 한다 (토픽과 문서 경로에 들어간다. `+`와 `#`은 MQTT 와일드카드라 발행 토픽에 쓸 수 없다). 키 파일이 없는 것은 설정 오류가 아니다 (6.2.1).

---

## 7. 화면 명세

### 7.1 배치

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ AGV 원격 관제  [시작]  [ 정지 ]              AGV ● 연결됨   Cloud ● 연결됨   │
│ 모드 원격 │ 작업 없음 │ 적재 - │ 결과 #22 arm up 완료                        │
├──────────────────────────────────────────────────────────────────────────────┤
│ [ 조종 ]  [ 자율주행 ]  [ 기록 ]                                             │
├───────────────────┬──────────────────────────┬───────────────────────────────┤
│ 주행              │ 이동                     │ 팔                            │
│        ▲          │ (노)(빨)(초)(주)(보)(파) │ [ 팔 올리기 ] [ 팔 내리기 ]   │
│    ◀       ▶      │ [    초록으로 이동     ] │ [ 집게 열기 ] [ 집게 닫기 ]   │
│        ▼          │ 짐                       │ [ 위치 읽기 ] [ 서보 초기화 ] │
│                   │ [지우개 집기] [내려놓기] │ 기준                          │
│                   │ [짐 내리기] [제자리 열기]│ [ 기준 1회 등록 ] [ 다시 등록 ]│
│                   │ 정렬                     │ 영상                          │
│                   │ [정렬 준비] [정렬 시작]  │ ┌────────────┐ [ 영상 켜기 ]  │
│                   │ [지우개 들기] [초기 배치]│ │            │                │
└───────────────────┴──────────────────────────┴───────────────────────────────┘
```

- 위쪽 줄(시작, 정지, 연결 상태)과 상태 줄은 탭과 상관없이 항상 보인다.
- **조종 탭**: 방향 패드, 작업 버튼, 영상. 프로그램을 켜면 이 탭이 열린다. 방향키는 이 탭에서만 동작한다.
- **자율주행 탭**: 이동 목적지 색 선택, 단계 추가(이동하기, 지우개 찾기, 지우개 집기, 지우개 놓기), 선택한 줄 편집(위로, 아래로, 목적지 변경, 삭제, 비우기, 예시 복원), 실행 순서 목록, `순서대로 실행`.
- **기록 탭**: Command Table과 Sensing Table을 좌우로 나란히 둔다. 위아래로 쌓으면 최소 높이 600에서 15행씩 들어가지 않기 때문이다.
- 확인창은 탭 내용 위에 뜨고 위쪽 줄과 상태 줄은 가리지 않는다.
- 등록된 추가 명령(FR-14)이 있으면 조종 탭에 확장 영역이 나타난다.
- 시작 버튼의 표시는 대기 중 **"시작"**, 그 외에는 **"종료"** 다. AGV의 "정지" 명령과 이름이 겹치지 않게 하기 위함이며, 기능은 FR-04와 같다.
- 시각 디자인(색·글꼴·버튼 모양)은 디자인 목업을 기준으로 한다: https://claude.ai/artifact/9iBSqkMpgoDMcXgW6nfTkC
- 테이블은 읽기 전용이며 15행이 스크롤 없이 보이도록 높이를 잡는다.
- 열 구성 — Command: `번호 / 시간 / 명령 / 결과`, Sensing: `번호 / 시간 / 장치 / 데이터`.
- Sensing Table은 메시지 1건을 1행으로 표시한다. `데이터` 칸에는 수신한 항목을 `이름=값, 이름=값` 형태로 나열한다. 어떤 항목이 오든 표시되므로 AGV 쪽 센서가 늘어나도 화면 수정이 필요 없다.
- 최소 창 크기는 1024×600이며 창 크기에 따라 테이블 영역이 늘어난다.
- 주행 버튼은 누르고 있는 동안 눌린 모양을 유지한다.

### 7.2 동작 규칙
| 상황 | 동작 |
|---|---|
| `IDLE`에서 조종 버튼 | 비활성이라 눌리지 않음 |
| `RUNNING`, 주행 버튼 누름 | Command Table에 주행 명령을 `대기`로 추가 → 결과에 따라 `전송됨` / `실패`. 누르는 동안 재송신 (기록 없음) |
| `RUNNING`, 주행 버튼 뗌 | Command Table에 `정지`를 추가하고 송신 |
| 전진을 누른 채 좌회전을 누름 | `좌회전` 기록·송신 (정지 없음). 이후 전진을 떼면 아무 일도 없고, 좌회전을 떼면 `정지` |
| 누른 채 창 포커스 상실 / 세션 정지 / 창 닫기 | `정지` 자동 기록·송신 |
| `RUNNING`, AGV 연결 끊김 | 누름 → `실패(연결 끊김)`로 기록. 누르고 있던 명령도 버린다 (4장). 주행 명령은 보관하지 않으며 재접속 후 재전송하지 않는다. 정지만 재접속 직후 1회 송신 |
| 확장 영역의 1회 실행형 버튼 클릭 | 명령 1건 기록·송신 (정지 없음) |
| 작업 버튼, `순서대로 실행`, 영상 버튼 클릭 | 명령 1건 기록·송신 (재송신 없음) |
| 정지 버튼 클릭 | `정지` 1건 기록·송신. 누르고 있던 주행도 끝냄 |
| 센싱 `mode = auto` | 주행·작업·자율주행 버튼 잠금. 누르고 있던 주행은 정지 없이 끝냄 |
| 주행 버튼을 누른 채 탭 전환 | `정지` 자동 기록·송신 |
| 센싱 `prompt_id`가 0이 아님 | 확인창 표시. 응답하면 같은 번호의 확인창에는 버튼을 다시 보이지 않음 |
| 16번째 기록 추가 | 가장 오래된 행 제거, 새 행이 맨 위. 번호는 계속 증가 |
| 정지 후 재시작 | 테이블 내용과 번호 유지 |

### 7.3 Qt Creator 작업 규칙
- 화면 배치는 `.ui` 파일에서만 한다. 코드로 위젯 위치를 잡지 않는다 (확장 영역의 자동 생성 버튼 제외).
- 코드가 참조하는 위젯은 `objectName`을 고정한다: `btnStart`, `btnUp`, `btnDown`, `btnLeft`, `btnRight`, `extraCommandLayout`, `tblCommand`, `tblSensing`, `lblLinkState`, `lblCloudState`.
- `.ui`는 `pyside6-uic`로 변환해 사용하며, 변환된 파일은 직접 수정하지 않는다.

---

## 8. 확장 방법

### 8.1 조종 버튼 추가 (FR-14)
1. `CommandRegistry`에 `CommandSpec` 1건 추가 (`group="extra"`).
2. 끝. 확장 영역에 버튼이 생기고, Command Table 기록과 MQTT 송신이 기존 경로로 동작한다.

`mode`로 동작 방식을 고른다: 한 번 실행하는 기능은 `click`(예: 경적, 비상 정지 버튼, 속도 단계), 누르는 동안만 동작하는 기능은 `hold` + `release_id`(예: 리프트 상승/하강).

### 8.2 그 외 확장 지점
| 하고 싶은 것 | 수정 범위 |
|---|---|
| 값이 있는 명령 (속도 슬라이더 등) | `CommandSpec`에 매개변수 정의 추가 + `CommandPanel`에 위젯 종류 1개 추가 |
| 통신 방식 교체 (예: 시리얼) | `AgvLink` 구현체 1개 추가 |
| 저장소 교체 (예: Realtime Database) | `CloudUploader` 구현체 1개 추가 |
| 명령 이력도 클라우드에 저장 | `CloudUploader`에 Slot 1개 추가 + `SessionController` 연결 1줄 |
| AGV 여러 대 | `agv_id`별 `AgvLink` 인스턴스 + 화면에 선택 UI |

---

## 9. 프로젝트 구조

```
rbp5-mqtt/
├─ docs/                       기획서, 명세서
├─ config/
│   └─ config.example.toml     설정 예시 (실제 config.toml은 저장소 제외)
├─ secrets/                    인증 키 (저장소 제외)
├─ src/agv_gui/
│   ├─ main.py                 진입점
│   ├─ bootstrap.py            객체 생성·스레드 배치·배선
│   ├─ config.py               Settings
│   ├─ domain/
│   │   ├─ commands.py         CommandSpec, CommandRegistry
│   │   ├─ records.py          CommandRecord, SensingRecord
│   │   ├─ sequence.py         SequenceCounter
│   │   ├─ states.py           SessionState, LinkState
│   │   └─ recent_buffer.py    RecentBuffer
│   ├─ app/
│   │   └─ session_controller.py
│   ├─ services/
│   │   ├─ agv_link.py         AgvLink 인터페이스
│   │   ├─ mock_agv_link.py
│   │   ├─ mqtt_agv_link.py    paho-mqtt 링크 (6.1.5)
│   │   ├─ mqtt_codec.py       MQTT 페이로드 변환
│   │   ├─ cloud_uploader.py   CloudUploader 인터페이스
│   │   ├─ mock_uploader.py
│   │   ├─ upload_queue.py     업로드 대기열, 문서 변환
│   │   └─ firebase_uploader.py  Firestore 업로더 (6.2.1)
│   └─ ui/
│       ├─ main_window.ui      Qt Creator 산출물
│       ├─ ui_main_window.py   pyside6-uic 변환 결과 (직접 수정 금지)
│       ├─ style.qss           색·글꼴·버튼 모양
│       ├─ main_window.py
│       ├─ command_panel.py
│       └─ record_table_model.py
├─ tests/
├─ tools/
│   ├─ screenshots.py          검증용 스크린샷 생성 (검증 정책 3.3)
│   └─ fake_agv.py             가짜 AGV: 명령 출력, 센싱 발행, 500 ms 시간 초과 정지 (A-4 참고 구현)
├─ pyproject.toml, pytest.ini
└─ requirements.txt
```

---

## 10. 검증 기준

판정 절차와 통과·반려 규칙은 [03-verification-policy.md](03-verification-policy.md)를 따른다.

| ID | 확인 항목 | 방법 | 단계 |
|---|---|---|---|
| T-01 | `RecentBuffer`에 16건 넣으면 최신 15건만 남고 최신순으로 조회된다 | 단위 테스트 | P1 |
| T-02 | `CommandRegistry`에 명령을 추가하면 다른 코드 수정 없이 버튼이 생기고 동작한다 | 단위 + 화면 테스트 | P2 |
| T-03 | 시작 전 조종 버튼 비활성, 시작 후 활성, 정지 후 비활성 | 화면 테스트 | P2 |
| T-04 | 주행 버튼을 누르면 주행 명령 1행, 떼면 정지 1행이 번호·시간·결과와 함께 표시된다 | 화면 테스트 | P2 |
| T-05 | Mock 센싱 데이터가 Sensing Table에 번호·시간과 함께 표시되고 15행을 넘지 않는다 | 화면 테스트 | P2 |
| T-14 | 20건을 기록하면 화면에 20~6번이 최신순으로 보이고, 세션 정지·재시작 후 다음 번호는 21이다 | 단위 + 화면 테스트 | P1~P2 |
| T-15 | 전진을 누른 채 좌회전을 누르고 전진을 떼면 정지가 나가지 않고, 좌회전을 떼면 정지가 나간다 | 단위 테스트 (`SessionController`) | P2 |
| T-16 | 누른 채 창 포커스를 잃거나 세션을 정지하면 정지 명령이 송신·기록된다 | 화면 테스트 | P2 |
| T-17 | 누르는 동안 재송신이 설정 주기로 나가고 Command Table 행은 늘지 않는다. 방향키 자동 반복으로 행이 늘지 않는다 | 화면 테스트 (Mock 송신 횟수 확인) | P2 |
| T-18 | RBP5 프로세스를 강제 종료하면 브로커가 유언 메시지로 `stop`을 발행한다. 재접속 직후 `stop`이 1회 발행된다 | 통합 테스트 (로컬 브로커) | P3 |
| T-06 | Mock에 3초 지연을 주입해도 창 이동·버튼 조작이 즉시 반응한다 | 수동 + 화면 테스트 | P2 |
| T-07 | 창을 닫으면 스레드가 정상 종료되고 프로세스가 남지 않는다 | 수동 | P2 |
| T-08 | 브로커 경유로 명령이 발행되고 센싱이 수신된다 | 통합 테스트 (로컬 브로커) | P3 |
| T-09 | 동작 중 브로커를 끄면 상태 표시가 바뀌고, 다시 켜면 자동 복구된다. GUI는 멈추지 않는다 | 수동 | P3 |
| T-10 | 연결이 끊긴 동안 누른 주행 명령은 `실패`로 기록되고 복구 후 전송되지 않는다 | 통합 테스트 | P3 |
| T-11 | 수신한 센싱 데이터가 Firebase에 저장된다 | 통합 테스트 | P4 |
| T-12 | 인터넷을 끊어도 Sensing Table은 계속 갱신되고, 복구 후 대기열이 전송된다 | 수동 | P4 |
| T-13 | UI 계층 파일에 통신 라이브러리 import가 없다 / Domain에 Qt import가 없다 | 정적 검사 | P1~ |

---

## 11. 변경 이력
| 버전 | 날짜 | 내용 |
|---|---|---|
| v0.1 | 2026-12-23 | 초안 작성 |
| v1.4 | 2026-12-23 | AGV 작업 명령과 영상 반영: 2.2.1 추가(FR-40~46), 6.1.1에 새 명령, 6.1.2에 화면이 쓰는 센싱 항목, 7.1을 조종·자율주행·기록 탭 배치로 교체, 7.2에 잠금·확인창·정지 버튼 규칙 추가 |
| v1.3 | 2026-12-23 | P4 Firebase 반영: 6.2.1 추가(대기열, 묶음 쓰기, 재시도, 저장할 수 없는 기록, 상태, 종료), 문서 ID를 대기열에 넣을 때 정함, 6.3에 `port`·`agv_id` 검사 추가, 구조 갱신 |
| v1.2 | 2026-12-23 | P3 MQTT 반영: 6.1.5 추가(재접속, 응답 제한 시간, 종료), 링크가 내는 `stop`은 `seq = 0`, `resend`에 `seq` 추가, 끊기면 누름 폐기, STOPPING·종료 제한 시간, `[mqtt]` QoS·keepalive 설정, 구조 갱신 |
| v1.1 | 2026-12-23 | 코드 리뷰 반영: FR-17에 `release_id`가 다른 hold 명령 겹침 규칙 추가, 명령 등록 검증 추가. P1~P2 구현 반영: 7.1 그림을 좌우 배치로 교체, `[mock]` 설정 추가, 서비스 인터페이스의 `@Slot` 구현 규칙 추가, 프로젝트 구조 갱신 |
| v1.0 | 2026-12-23 | 주행 버튼을 누름 유지형으로 변경 (FR-12, FR-15~19), 항목 번호 추가 (FR-26~28), 안전 정지 규약 추가 (6.1.3), 테이블 열 구성·기술 선택 확정 |
