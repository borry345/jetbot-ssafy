# AGV 센싱 데이터 (Firestore)

## 1. 흐름

AGV → (MQTT, 1초마다) → RBP5 → Firestore

- AGV는 보내기만 하고 저장하지 않는다. Firestore에는 RBP5 GUI의 세션이 켜져 있는 동안 받은 것만 저장된다.
- RBP5는 `data`를 해석하지 않고 그대로 저장한다.
- 카메라 영상은 저장하지 않는다.

## 2. 저장 위치

```
agvs/{agv_id}/sensing/{문서 ID}      예: agvs/agv01/sensing/Ab3...
```

문서 ID는 무작위 20자다. 1초에 문서 1개가 생긴다.

## 3. 문서 형식

```json
{
  "seq": 57,
  "received_at": "<Firestore Timestamp>",
  "device_ts": "2026-12-23T18:30:15+09:00",
  "data": {
    "state": "forward",
    "mode": "auto",
    "task": "지우개 집기",
    "carrying": false,
    "left_power": 0.3,
    "right_power": 0.3,
    "camera_fps": 21.7,
    "last_stop": "원격 정지",
    "result": "#20 pickup 실행 중",
    "stream": false,
    "prompt": "",
    "prompt_id": 0,
    "prompt_choices": ""
  }
}
```
(값은 형식을 보여 주는 예시다.)

| 필드 | 타입 | 내용 |
|---|---|---|
| `seq` | number | RBP5가 받은 순번. 프로그램을 다시 켜면 1부터라 **고유 키가 아니다** |
| `received_at` | timestamp | RBP5가 받은 시각. **정렬과 기간 조회는 이 값으로** 한다 |
| `device_ts` | string \| null | AGV가 보낸 시각 (ISO 8601) |
| `data` | map | AGV 상태 (4절) |

## 4. `data` 항목

| 키 | 타입 | 내용 |
|---|---|---|
| `state` | string | 바퀴 상태: `stop`, `forward`, `backward`, `left`, `right`, `unknown` |
| `mode` | string | `idle`(대기), `remote`(원격 조종), `auto`(작업 중) |
| `task` | string | 작업 이름(한글). 없으면 `대기` |
| `carrying` | boolean | 짐 적재 여부. 센서가 아니라 명령 이력으로 판단한다 |
| `left_power`, `right_power` | number \| null | 바퀴 명령값(실측 속도 아님). 음수는 후진 |
| `camera_fps` | number | 카메라 수신 속도 |
| `last_stop` | string | 마지막 정지 사유(한글) |
| `result` | string | 마지막 원격 작업 명령의 결과. `#번호 명령` + `실행 중` / `완료` / `거절: 사유` / `중단: 사유`. 없으면 빈 문자열 |
| `stream` | boolean | 영상 송출이 켜져 있는지 |
| `prompt` | string | AGV가 띄운 확인창 문구. 없으면 빈 문자열 |
| `prompt_id` | number | 확인창 번호. 없으면 0 |
| `prompt_choices` | string | 선택지(쉼표 구분, 예: `retry,cancel`). 없으면 빈 문자열 |

## 5. 웹에서 읽을 때

- 최신 상태: `received_at` 내림차순으로 1건.
- 키가 없는 문서도 처리한다. AGV 기능이 늘기 전에 저장된 문서에는 일부 키가 없을 수 있다.
- 문서는 자동으로 지워지지 않는다. 하루 종일 켜 두면 86,400건이므로, 조회할 때 `limit`을 걸고 읽기·쓰기 한도를 확인한다.
- AGV가 꺼지면 새 문서가 생기지 않는다. `received_at`이 몇 초 이상 지났으면 "연결 없음"으로 표시한다.
