import sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from control.telemetry import Recorder
from handoff.outbox import pending,transfer_once,confirm

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root/"logs").mkdir()
    log = Recorder(root)
    for i in range(100):
        log.put("A","motion",elapsed_ms=i*50,left_power=.30,right_power=.35)
    log.close()
    p = log.path
    before = pending(p)
    assert len(before)==100
    def offline(events):
        raise OSError("offline")
    try:
        transfer_once(p,offline)
    except OSError:
        pass
    assert pending(p)==before
    assert transfer_once(p,lambda rows:[])==0
    try:
        confirm(p,before,["unknown"])
        raise AssertionError("invalid acknowledgement")
    except ValueError:
        pass
    store = {}
    def receive(rows):
        for e in rows:
            store[e["event_id"]] = e
        return [e["event_id"] for e in rows[:20]]
    assert transfer_once(p,receive)==20
    assert confirm(p,before,receive(before))==0
    assert len(pending(p))==80
    other = Recorder(root)
    other.put("B","start")
    other.close()
    assert len(pending(p))==81
    while transfer_once(p,receive):
        pass
    assert len(store)==101 and not pending(p)
    print("PASS 101 unique IDs, disconnect, partial ACK, duplicate ACK, restart")
