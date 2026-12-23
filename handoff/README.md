# 전송 담당자용 규약 v1

먼저 JetBot에서 JSONL을 내보내 로컬 파일로 수신 테스트를 시작하세요. 라이브 통신은 아직 연결되지 않았습니다. SQLite는 JetBot의 전송 대기용입니다. 팀의 최종 저장소는 Firebase이며 Firestore와 Realtime Database 중 어떤 제품을 쓸지는 수신 담당자가 결정합니다.

권장 첫 구성은 JetBot의 별도 전송 프로세스 → Raspberry Pi 5 수신 프로그램 → Firebase입니다. ESP32를 중계기로 쓰면 JetBot이 ESP32에 데이터를 넘길 유선 또는 무선 연결부터 정해야 합니다. ESP32에서 JetBot의 DB를 직접 열지 않습니다. 두 경로 모두 동일한 event_id를 유지하세요.

## 파일 및 전송 계약

- UTF-8 JSONL 한 줄에 한 이벤트입니다. schema_version은 1, event_id는 세션별 UUID와 증가 번호를 합친 키입니다. mission_id는 UI 명령 한 번의 ID이며 전체 운반 주문 ID와 구분합니다.
- timestamp_ms는 장치 시계 기반 Unix 밀리초, elapsed_ms는 해당 작업 시작부터 단조 시계로 측정한 경과 시간입니다. 시간 정렬은 세션 내 sequence도 사용하세요.
- kind가 motion일 때 state는 cruise, approach, entry, stop 중 하나입니다. left_power, right_power는 무차원 명령값입니다. image_dy_px_s는 영상 아래쪽이 양수인 수직 이동량입니다. 정지 명령은 실제 정지 센서값을 뜻하지 않습니다.
- line_error_px는 중심에서 오른쪽이 양수입니다. heading_deg는 영상상 각도, curvature는 픽셀 좌표 기반 굽힘 지표입니다. frame_age_ms, inference_ms, route_age_ms, camera_fps, control_hz, target_color, marker_y, marker_area_pct, stop_reason 등을 기록합니다. 일부 상태에서 없는 필드나 null은 결측으로 처리하세요.
- start, finish, arrival, recovery, resume, stop, failure, wheel_request, wheel_end 등은 별도 이벤트입니다. 사용자 계정, 사진, 비밀번호나 Firebase 비밀키는 보내지 마세요.

## 송신 프로세스에서 사용할 함수

프로젝트 루트에서 `python handoff/outbox.py --limit 10`으로 오래된 미전송 이벤트를 확인할 수 있습니다. 읽기만 하며 상태를 변경하지 않습니다.

`transfer_once(db_path, send_and_wait_for_commit, limit=100)`은 별도 프로세스에서 호출합니다. 콜백은 이벤트 리스트를 받아 수신 측이 Firebase에 저장한 event_id 목록을 반환해야 합니다. 실패 시 예외를 내거나 빈 목록을 반환합니다. 다음 호출에서 미승인 건을 다시 읽습니다. 네트워크 타임아웃과 재접속 간격은 송신 프로그램이 담당합니다. MQTT 발행 확인으로 DB 저장을 대신하지 마세요.

수신 측은 event_id를 문서 또는 레코드 키로 사용하고 이미 저장한 ID를 다시 받더라도 한 번만 반영하세요. CSV나 JSONL을 수동으로 업로드한 뒤에도 같은 규칙이 필요합니다. Firebase 인증 정보는 수신 측에서만 관리하세요. 장치가 승인한 기록에도 로컬 원본은 남습니다.

기능 검증은 `python tests/outbox_run.py`를 실행하세요. 실제 네트워크를 사용하지 않습니다.
