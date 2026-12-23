"""검증 정책 3.3의 스크린샷 묶음을 만든다.

    python tools/screenshots.py

창 크기·배율 6가지 × 상태 4가지 = 24장을
artifacts/screenshots/<커밋 해시>/<너비>x<높이>_<배율>_<상태>.png 로 저장한다.
배율(QT_SCALE_FACTOR)은 QApplication을 만들기 전에만 적용되므로 배율마다 하위 프로세스로 실행한다.
서비스 스레드는 쓰지 않고 창과 테이블 모델에 상태를 직접 넣어 매번 같은 그림이 나오게 한다.
"""
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# (배율, [(너비, 높이), ...]) — 크기는 배율 적용 전의 창 크기(논리 픽셀)
MATRIX = [
    ("1.0", [(1024, 600), (1280, 720), (1920, 1080)]),
    ("1.25", [(1280, 720), (1024, 600)]),
    ("1.5", [(1280, 720)]),
]
STATES = ("idle", "running", "holding", "disconnected")
T0 = datetime(2026, 12, 23, 10, 15, 30)


def commit_hash() -> str:
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

    if git("status", "--porcelain"):
        print("경고: 커밋되지 않은 변경이 있습니다. 이 스크린샷은 검증 증거로 쓸 수 없습니다.", file=sys.stderr)
    return git("rev-parse", "--short", "HEAD")


def render(scale: str, sizes: list[tuple[int, int]], out_dir: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from agv_gui.domain.commands import default_registry
    from agv_gui.domain.records import CommandRecord, CommandStatus, SensingRecord
    from agv_gui.domain.states import LinkState, SessionState
    from agv_gui.ui.main_window import MainWindow
    from agv_gui.ui.record_table_model import command_table_model, sensing_table_model

    app = QApplication(sys.argv[:1])
    labels = [("forward", "전진"), ("stop", "정지"), ("left", "좌회전"), ("stop", "정지"),
              ("backward", "후진"), ("stop", "정지"), ("right", "우회전"), ("stop", "정지")]

    def make(state: str) -> MainWindow:
        commands, sensing = command_table_model(), sensing_table_model()
        window = MainWindow(default_registry(), commands, sensing)
        if state == "idle":
            return window
        window.set_session_state(SessionState.RUNNING)
        window.set_link_state(LinkState.CONNECTED)
        window.set_cloud_state(LinkState.CONNECTED)
        for seq in range(1, 24):  # 23건 → 화면에는 23~9번
            command_id, label = labels[(seq - 1) % len(labels)]
            commands.append(CommandRecord(seq, T0 + timedelta(seconds=seq), command_id, label, CommandStatus.SENT))
            data = {"battery": 100 - seq % 100, "speed": round((seq % 5) * 0.1, 1)}
            sensing.append(SensingRecord(seq + 34, T0 + timedelta(seconds=seq), "agv01", data))
        if state == "holding":
            commands.append(CommandRecord(24, T0 + timedelta(seconds=24), "forward", "전진", CommandStatus.SENT))
            window.ui.btnUp.setDown(True)
        elif state == "disconnected":
            window.set_link_state(LinkState.DISCONNECTED)
            commands.append(CommandRecord(24, T0 + timedelta(seconds=24), "forward", "전진", CommandStatus.FAILED, "연결 끊김"))
            commands.append(CommandRecord(25, T0 + timedelta(seconds=25), "stop", "정지", CommandStatus.FAILED, "연결 끊김"))
        return window

    for width, height in sizes:
        for state in STATES:
            window = make(state)
            window.resize(width, height)
            window.show()
            app.processEvents()
            path = out_dir / f"{width}x{height}_{scale}_{state}.png"
            window.grab().save(str(path))
            window.close()
            print(path.relative_to(ROOT))


def main() -> int:
    if len(sys.argv) == 3:  # 하위 프로세스: <배율> <출력 폴더>
        scale = sys.argv[1]
        render(scale, dict(MATRIX)[scale], Path(sys.argv[2]))
        return 0
    out_dir = ROOT / "artifacts" / "screenshots" / commit_hash()
    out_dir.mkdir(parents=True, exist_ok=True)
    for scale, _sizes in MATRIX:
        env = {**os.environ, "QT_SCALE_FACTOR": scale}
        result = subprocess.run([sys.executable, __file__, scale, str(out_dir)], env=env)
        if result.returncode != 0:
            return result.returncode
    count = len(list(out_dir.glob("*.png")))
    print(f"{count}장 저장: {out_dir.relative_to(ROOT)}")
    return 0 if count == sum(len(sizes) for _, sizes in MATRIX) * len(STATES) else 1


if __name__ == "__main__":
    sys.exit(main())
