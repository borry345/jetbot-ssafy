"""진입점: python -m agv_gui.main [--config 경로]"""
import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtWidgets import QApplication

from agv_gui.bootstrap import build
from agv_gui.config import ConfigError, load_settings

DEFAULT_CONFIG = Path("config/config.toml")
LOG_FILE = Path("logs/agv_gui.log")


def _setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AGV 원격 관제 GUI")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="설정 파일 경로 (없으면 기본값 사용)")
    args = parser.parse_args(argv)

    _setup_logging()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    try:
        ctx = build(load_settings(args.config))
    except ConfigError as error:
        print(f"설정 오류: {error}", file=sys.stderr)
        return 2

    app.aboutToQuit.connect(ctx.shutdown)
    ctx.window.show()
    code = app.exec()
    if not ctx.shutdown():
        # 멈춘 서비스 스레드가 남아 있다. 이대로 인터프리터를 정리하면 실행 중인 QThread가 파괴되면서
        # 프로세스가 비정상 종료(abort)하므로, 로그를 마저 쓰고 바로 끝낸다.
        logging.shutdown()
        os._exit(code)
    return code


if __name__ == "__main__":
    sys.exit(main())
