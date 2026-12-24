# SSAFY AGV 2.1 변경 파일 적용

기존 SSAFY_AGV_v2의 AGV_Project 폴더에 적용합니다. 실행 중인 작업을 정지하고 패널 종료 후 커널을 종료하세요. 별도 수정한 Python 파일이 있다면 먼저 백업합니다.

1. 기존 AGV_Project가 보이는 상위 폴더에 SSAFY_AGV_v2_1_patch.zip을 업로드합니다.
2. 그 위치에서 `unzip -o SSAFY_AGV_v2_1_patch.zip`을 실행합니다. 윈도우에서는 압축을 풀어 AGV_Project 폴더끼리 병합합니다. AGV_Project 안에 AGV_Project를 또 만들지 마세요.
3. 기존 main.ipynb를 새 커널에서 실행합니다. 파일·기록 탭에 서보 허용, 재시도, 위치 px, 크기 %, 오차 요약 보기가 표시되면 적용된 것입니다.

모델, JSON, main.ipynb, 기존 로그는 포함하지 않습니다. 교체·추가 목록은 아래와 같습니다.

- hardware/arm.py, hardware/motor.py
- control/feedback.py, control/diagnostics.py, control/mission.py, control/alignment.py, control/pick_place.py, control/line_follow.py
- ui/dashboard.py
- tests/mock_run.py, tests/feedback_run.py
- PATCH_2_1.md

## 동작 기준

기존 README의 시작 자세 및 등록 기준 비교 내용은 아래 규칙을 적용합니다. 숫자는 시험용 초기값입니다. 위치 단위는 서보에서 읽은 정수이며 각도가 아닙니다. 설정은 현재 세션에 적용됩니다.

| 상황 | 동작 |
|---|---|
| 시작 자세가 다름 | 현재 JSON을 읽고 준비 자세로 이동합니다. 임의의 초기 위치 차이는 중단 사유가 아닙니다. |
| 명령 후 위치가 안정되고 오차가 허용 범위 안 | 팔·카메라 ±12, 집게 최대 ±8까지 자동 진행합니다. |
| 안정된 잔여 오차가 자동 허용치를 초과 | 팔·카메라 최대 ±25, 집게 최대 ±15 안에서 같은 목표로 기본 2회 추가 보정합니다. 이후 다시 보정, 이번만 진행, 작업 취소를 선택합니다. |
| 오차가 상한 초과, 실측 불안정, 통신 이상 | 자동 진행을 막습니다. 목표 범위, 전원, 걸림과 통신을 확인합니다. |
| 기준 등록 당시와 현재 JSON이 다름 | 작은 차이는 통과하고 중간 차이는 현재 JSON 사용 여부를 확인합니다. 큰 차이는 영상 기준을 새로 등록합니다. 기존 파일은 자동 보정으로 수정하지 않습니다. |
| 영상 검출이 흔들림 | 기본 위치 ±4px, 크기 ±20%를 사용합니다. 집기 직전 3개 중 마지막을 포함해 최소 2개와 중앙값이 들어와야 합니다. 최대 3묶음을 확인합니다. |
| 사용자 확인 대기 | 바퀴를 정지합니다. 60초 동안 응답이 없으면 취소합니다. 정지나 카메라 중단 후에는 자동 재출발하지 않습니다. |

이번만 진행은 해당 작업 중 같은 목표와 비슷한 실측에 한해서만 유지됩니다. 새 동작에서 다시 판단합니다. 집게 접촉 추정은 별도 처리합니다. 실제 파지와 팔 간섭은 직접 확인하세요. 지나치게 큰 목표 위치 변화는 수동 조작으로 경로를 먼저 확인하세요.

## 문제 분석

파일·기록 → 오차 요약 보기에서 세션별 서보 오차와 재시도 횟수, 미검출, 최근 실패와 선택을 확인합니다. 원본은 logs/trace_날짜_시간_마이크로초.jsonl에 한 줄씩 기록합니다. 문제가 생기면 이 파일과 증상 발생 시각을 함께 보관하세요. 화면 사진이나 원본 영상은 로그에 포함하지 않습니다.

- task로 같은 명령을 묶고 elapsed_ms로 경과 시간을 봅니다. start는 설정, pose와 initial_positions는 목표와 시작 상태를 담습니다.
- servo_result의 error는 실측에서 목표를 뺀 값입니다. samples_ms_position은 명령 후 경과 ms와 실측의 쌍입니다. verify, question, decision, servo_override로 보정과 승인 경위를 봅니다.
- detection은 박스와 목표 대비 차이, alignment는 방향과 이동 시간, track과 route는 색상·면적과 경로 판단입니다. wheel_request와 wheel_end는 명령 출력과 소프트웨어상 지속 시간입니다. 바퀴 회전각이나 실제 이동 거리를 측정하지 않습니다.
- failure에는 예외와 호출 위치가 있습니다. 각 세션의 요약은 터미널에서 `python control/diagnostics.py`로도 확인합니다. 과거 파일은 명령 뒤에 해당 JSONL 경로를 붙입니다.

## 재시험

프로젝트 루트에서 `python tests/feedback_run.py`, `python tests/mock_run.py`, `python tests/soak.py`를 실행합니다. 모두 모의 장치로 작동합니다. 현장에서는 팔이 움직일 공간을 확보하고 서보 목표와 실측, 확인창, 이번만 진행 후 이어지는 동작, 전체 정지, 로그 요약을 확인합니다. 오차를 만들기 위해 서보를 손으로 막지 마세요.
