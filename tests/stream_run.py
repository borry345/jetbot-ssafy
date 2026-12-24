"""Exercise continuous driving through the same widgets a user presses."""
from mock_run import fixture, Path, tempfile, time, wait, json
import sqlite3
from contextlib import closing
from control.station import Station

PATH = [(150,y) for y in range(264,100,-8)]


def run(a):
    a.entry_ms.value = 320
    a.entry_power.value = .27
    a.mode.value = "off"
    a.on.click()
    wait(lambda:a.fresh() and not a.changing)
    stops = []
    stop = a.robot.stop
    def record():
        if a.robot.running:
            stops.append((time.monotonic(),len(a.robot.moves)))
        stop()
    a.robot.stop = record
    def scene(img,route,junction,index,previous):
        time.sleep(.14)
        # Three fresh detections confirm the station.
        cy = 0 if index<8 else (155 if index<10 else 215)
        return PATH,cy>=190,cy
    a.track_scene = scene
    a.buttons["go"].click()
    wait(lambda:not a.busy,15)
    print(a.status.value,stops,flush=True)
    assert "목표 구역" in a.status.value
    # The station is confirmed while slowing down, so the only stop is the final one.
    assert len(stops)==1 and stops[0][1]>=15,stops
    assert not a.robot.running and not a.telemetry.error
    a.export_btn.click()
    wait(lambda:not a.exporting)
    data = next((a.root/"logs"/"exports").glob("*.jsonl"))
    assert data.with_suffix(".csv").exists()
    rows = [json.loads(x) for x in data.read_text(encoding="utf8").splitlines()]
    assert len(rows)==len(set(x["event_id"] for x in rows))
    assert any(x["kind"]=="finish" for x in rows)
    samples = [x for x in rows if x["kind"]=="motion"]
    states = {x["state"] for x in samples}
    assert states>={"stop","entry","approach","cruise"},states
    assert all(x["measured_speed_mps"] is None and x["estimated_speed_mps"] is None for x in samples)
    entry = [x for x in samples if x["state"]=="entry"]
    confirm = [x for x in samples if x["state"]=="confirm"]
    assert confirm and all(0<x[k]<=.18 for x in confirm for k in ("left_power","right_power")),confirm
    # Three detections, 140 ms apart: entry cannot begin before the third.
    assert 200<=entry[0]["elapsed_ms"]-confirm[0]["elapsed_ms"]<=600
    assert confirm[-1]["elapsed_ms"]<entry[0]["elapsed_ms"]
    assert samples[-1]["state"]=="stop" and samples[-1]["stop_reason"]=="arrived",samples[-1]
    span = samples[-1]["elapsed_ms"]-entry[0]["elapsed_ms"]
    assert 300<=span<=380,span
    assert max(x["left_power"] for x in entry)<=a.entry_power.value
    print("motion samples",len(samples),"entry ms",span,flush=True)
    a.track_scene = lambda *args:(PATH,False,0)
    a.buttons["go"].click()
    wait(lambda:a.robot.running)
    a.halt.click()
    wait(lambda:not a.busy)
    assert not a.robot.running
    # Blank live frames must stop a still-positive route hint.
    a.buttons["go"].click()
    wait(lambda:a.robot.running)
    old = a.callback
    a.camera.freeze = True
    import numpy as np
    for _ in range(12):
        old({"new":np.full((300,300,3),200,np.uint8)})
        time.sleep(.04)
    assert not a.robot.running
    a.halt.click()
    a.camera.freeze = False
    wait(lambda:not a.busy)
    print("stop, blank frames PASS",flush=True)
    a.track_scene = lambda *args:(PATH,True,215)
    a.entry_ms.value = 0
    moves = len(a.robot.moves)
    a.buttons["go"].click()
    wait(lambda:not a.busy)
    assert len(a.robot.moves)==moves
    assert "목표 구역" in a.status.value
    time.sleep(.4)
    with closing(sqlite3.connect(str(a.telemetry.path))) as db:
        assert db.execute("SELECT count(*) FROM outbox WHERE ack_ms IS NULL").fetchone()[0]>=len(rows)
    print("PASS")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        a = fixture(Path(folder))
        try:
            run(a)
        finally:
            a.shutdown()
