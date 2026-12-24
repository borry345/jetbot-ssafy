"""종료 정리: 서비스가 멈춰 있어도 정해진 시간 안에 끝난다 (NFR-07, D-2)."""
import subprocess
import sys
import textwrap
import threading
import time

import pytest
from PySide6.QtCore import QThread, Slot

from agv_gui import bootstrap
from agv_gui.config import Settings
from agv_gui.domain.states import LinkState
from agv_gui.services.agv_link import AgvLink


class FakeLink(AgvLink):
    """close()가 release될 때까지 멈춰 있는 링크. 처음부터 풀어 두면 정상 서비스다."""

    def __init__(self):
        super().__init__()
        self.release = threading.Event()
        self.closed_in = []

    @Slot()
    def open(self):
        self.state_changed.emit(LinkState.CONNECTED)

    @Slot()
    def close(self):
        self.release.wait(30)
        self.closed_in.append(QThread.currentThread())
        self.state_changed.emit(LinkState.DISCONNECTED)


@pytest.fixture
def ctx(qtbot, monkeypatch):
    monkeypatch.setattr(bootstrap, "_make_link", lambda settings: FakeLink())
    ctx = bootstrap.build(Settings())
    qtbot.addWidget(ctx.window)
    yield ctx
    ctx.link.release.set()
    ctx.shutdown()
    assert ctx.link_thread.wait(5000)


def test_limit_is_two_seconds():
    assert bootstrap.SERVICE_CLOSE_TIMEOUT_MS == 2000


def test_close_runs_in_the_service_thread_before_it_ends(ctx):
    ctx.link.release.set()
    assert ctx.shutdown() is True
    assert ctx.link.closed_in == [ctx.link_thread]
    assert ctx.link_thread.isFinished() and ctx.uploader_thread.isFinished()


def test_stuck_service_does_not_block_shutdown(ctx, monkeypatch, caplog):
    monkeypatch.setattr(bootstrap, "SERVICE_CLOSE_TIMEOUT_MS", 200)
    began = time.monotonic()
    assert ctx.shutdown() is False
    assert time.monotonic() - began < 2
    assert ctx.link_thread.isRunning()  # terminate()로 죽이지 않는다
    assert ctx.uploader_thread.isFinished()  # 다음 서비스는 정상으로 정리된다
    assert [r.levelname for r in caplog.records] == ["ERROR"] and "agv-link" in caplog.text


def test_stuck_service_still_closes_if_it_recovers(ctx, monkeypatch):
    monkeypatch.setattr(bootstrap, "SERVICE_CLOSE_TIMEOUT_MS", 50)
    ctx.shutdown()
    ctx.link.release.set()
    assert ctx.link_thread.wait(5000)
    assert ctx.link.closed_in == [ctx.link_thread]


def test_program_exits_cleanly_with_a_stuck_service(tmp_path):
    """멈춘 스레드가 남아도 프로세스는 비정상 종료(QThread 파괴 오류)하지 않고 끝나야 한다."""
    script = tmp_path / "stuck.py"
    script.write_text(textwrap.dedent('''
        import sys
        import time
        from PySide6.QtCore import QTimer, Slot
        from PySide6.QtWidgets import QApplication
        from agv_gui import bootstrap, main
        from agv_gui.services.agv_link import AgvLink

        class Stuck(AgvLink):
            @Slot()
            def open(self): pass
            @Slot()
            def close(self): time.sleep(60)

        bootstrap._make_link = lambda settings: Stuck()
        bootstrap.SERVICE_CLOSE_TIMEOUT_MS = 200
        app = QApplication([])
        QTimer.singleShot(100, app.quit)
        sys.exit(main.main(["--config", "none.toml"]))
    '''), encoding="utf-8")
    done = subprocess.run([sys.executable, str(script)], cwd=tmp_path, capture_output=True, timeout=30)
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    assert b"Destroyed while thread" not in done.stderr


def test_running_thread_survives_when_the_context_is_dropped(tmp_path):
    """제한 시간을 넘긴 서비스의 QThread가 실행 중에 가비지 수집되면 Qt가 프로세스를 abort한다."""
    script = tmp_path / "dropped.py"
    script.write_text(textwrap.dedent('''
        import gc
        import threading
        from PySide6.QtCore import Slot
        from PySide6.QtWidgets import QApplication
        from agv_gui import bootstrap
        from agv_gui.config import Settings
        from agv_gui.services.agv_link import AgvLink

        release, closed = threading.Event(), threading.Event()

        class Slow(AgvLink):
            @Slot()
            def close(self):
                release.wait(20)
                closed.set()

        bootstrap._make_link = lambda settings: Slow()
        bootstrap.SERVICE_CLOSE_TIMEOUT_MS = 100
        app = QApplication([])
        ctx = bootstrap.build(Settings())
        assert ctx.shutdown() is False
        del ctx
        gc.collect()
        release.set()
        assert closed.wait(10)
        [stuck] = bootstrap._unfinished
        assert stuck.link_thread.wait(5000)
        print("alive")
    '''), encoding="utf-8")
    done = subprocess.run([sys.executable, str(script)], cwd=tmp_path, capture_output=True, timeout=30)
    assert (done.returncode, done.stdout.strip()) == (0, b"alive"), done.stderr.decode(errors="replace")
