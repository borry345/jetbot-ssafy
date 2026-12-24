from time import monotonic
from threading import Thread,Event


class DriveLease:
    """An independent stop path when new control commands stop arriving."""
    def __init__(self,app):
        self.app = app
        self.deadline = None
        self.done = Event()
        self.tripped = False
        self.thread = Thread(target=self.watch,daemon=True)
        self.thread.start()

    def send(self,left,right,stamp,until=None):
        a = self.app
        with a.wheel_lock:
            a.guard()
            now = monotonic()
            if self.tripped or now-stamp>.15 or not (0<=left<=.55 and 0<=right<=.55):
                raise RuntimeError("주행 갱신 지연 또는 잘못된 출력")
            self.deadline = min(now+.22,stamp+.27)
            if until is not None:
                self.deadline = min(self.deadline,until)
                if now>=until:
                    self.deadline = None
                    a.robot.stop()
                    return
            a.robot.set_motors(left,right)

    def halt(self):
        with self.app.wheel_lock:
            self.deadline = None
            self.app.robot.stop()

    def watch(self):
        while not self.done.wait(.01):
            if self.deadline is None:
                continue
            with self.app.wheel_lock:
                if self.deadline is None or monotonic()<self.deadline:
                    continue
                self.deadline = None
                self.tripped = True
                self.app.cancel.set()
                try:
                    self.app.robot.stop()
                finally:
                    self.app.status.value = "제어 갱신 지연 · 정지"

    def close(self):
        try:
            self.halt()
        finally:
            self.done.set()
            self.thread.join(1)
