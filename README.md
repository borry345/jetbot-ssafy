# AGV 관제 웹 대시보드

RBP5가 Firestore에 올리는 AGV 센싱([agv-sensing-data.md](agv-sensing-data.md))을 브라우저에서 실시간으로 봅니다. 보기 전용입니다.

## 실행

Python 3.11 이상이 필요합니다.

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Linux: .venv/bin/pip
.venv/Scripts/python -m dashboard                 # Linux: .venv/bin/python
```

브라우저에서 <http://127.0.0.1:8000> 을 엽니다. AGV나 키 없이 화면만 보려면 `--demo`를 붙입니다.

## 서비스 계정 키

아래 순서로 찾습니다.

1. `--key 경로` 또는 환경 변수 `GOOGLE_APPLICATION_CREDENTIALS`
2. `secrets/service-account.json`
3. `../rbp5-mqtt/secrets/service-account.json`

키는 서버에서만 쓰고 브라우저로 보내지 않습니다. **키 파일은 커밋하지 마세요.**

## 옵션

| 옵션 | 기본값 | 내용 |
|---|---|---|
| `--agv` | `agv01` | AGV ID |
| `--port` | `8000` | 포트 |
| `--host` | `127.0.0.1` | `0.0.0.0`이면 같은 망의 다른 기기도 접속 (로그인이 없으니 믿을 수 있는 망에서만) |
| `--limit` | `300` | 시작할 때 읽고 화면에 보관하는 기록 수 |

## 읽기 한도

서버를 켤 때 최대 `limit`건을 읽고, 이후에는 새 문서 1건당 1번 읽습니다. 브라우저를 여러 개 열어도 늘지 않습니다.

## 시험

```bash
.venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest
```
