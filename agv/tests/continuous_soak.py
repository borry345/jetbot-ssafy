"""Ten-minute mock actuator and asynchronous storage load test."""
import sys,time,math,tempfile,sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock,Event
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from control.telemetry import Recorder
from control.steering import Steering
from hardware.continuous import DriveLease


class Fake:
    def __init__(self):
        self.wheel_lock = Lock()
        self.cancel = Event()
        self.robot = self.status = self
        self.stops = 0

    def stop(self):
        self.stops += 1

    def set_motors(self,left,right):
        assert 0<left<=.55 and 0<right<=.55

    def guard(self):
        assert not self.cancel.is_set()


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root/"logs").mkdir()
    log = Recorder(root)
    app = Fake()
    ctrl = Steering()
    lease = DriveLease(app)
    t = time.monotonic()
    n = 0
    try:
        seconds = int(sys.argv[1]) if len(sys.argv)>1 else 600
        while time.monotonic()-t<seconds:
            now = time.monotonic()
            x = int(150+24*math.sin(now))
            left,right,metrics = ctrl.step([(x,240),(x,192),(x+5,138)],now,.45,.72,.035)
            lease.send(left,right,now)
            log.put("test","motion",left_power=left,right_power=right,**metrics)
            n += 1
            if n%1000==0:
                print(n,log.written,log.dropped,flush=True)
            time.sleep(.04)
        assert app.stops==0 and not lease.tripped
    finally:
        lease.close()
        log.close()
    assert log.written==n and not log.dropped
    with closing(sqlite3.connect(str(log.path))) as db:
        assert db.execute("SELECT count(*) FROM outbox").fetchone()[0]==n
    print("PASS",n,app.stops,log.dropped)
