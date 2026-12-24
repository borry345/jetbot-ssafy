"""실행: python -m dashboard [--demo]"""
import argparse
import logging
import os
import sys
from pathlib import Path

from dashboard.hub import Hub
from dashboard.server import make_server
from dashboard.sources import DemoSource, FirestoreSource

ROOT = Path(__file__).resolve().parent.parent
KEY_PLACES = [ROOT / "secrets" / "service-account.json", ROOT.parent / "rbp5-mqtt" / "secrets" / "service-account.json"]


def find_key(given: str | None) -> str | None:
    if given:
        return given
    return next((str(p) for p in KEY_PLACES if p.is_file()), None)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m dashboard", description="AGV 관제 대시보드")
    parser.add_argument("--demo", action="store_true", help="Firestore 없이 가짜 데이터로 실행")
    parser.add_argument("--key", default=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"), help="서비스 계정 키 경로")
    parser.add_argument("--agv", default="agv01", help="AGV ID")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0이면 같은 망의 다른 기기도 접속 가능")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--limit", type=int, default=300, help="처음에 읽고 화면에 보관할 기록 수")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    hub = Hub(limit=max(1, args.limit))
    if args.demo:
        source = DemoSource(hub)
    else:
        key = find_key(args.key)
        if key is None:
            sys.exit("서비스 계정 키를 찾지 못했습니다. --key 경로를 주거나 --demo로 실행하세요")
        try:
            source = FirestoreSource(hub, key, args.agv)
        except (OSError, ValueError) as error:  # 원문에 키 내용이 섞일 수 있어 종류만 남긴다
            sys.exit(f"서비스 계정 키를 읽을 수 없습니다 ({type(error).__name__}): {key}")
    try:
        source.start()
    except Exception as error:
        sys.exit(f"Firestore에 연결하지 못했습니다: {type(error).__name__}")

    server = make_server((args.host, args.port), hub, {"agv": args.agv, "demo": args.demo})
    print(f"http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}  (Ctrl+C로 종료)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
