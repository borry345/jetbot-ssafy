"""Simulated recoveries without JetBot hardware."""
from mock_run import fixture, wait, Path, tempfile, time, json, np
import control.alignment as align
from control.line_follow import RouteState, JunctionIntent

PATH = [(150,240),(150,192),(150,138)]


def test(a):
    a.continuous.value = False  # v2.2 regression
    a.mode.value = "off"
    a.on.click()
    wait(lambda:a.fresh() and not a.changing)
    a.camera.freeze = True
    original = a.camera
    wait(lambda:a.fresh() and a.camera is not original and not a.changing)
    assert not a.robot.moves
    print("camera recovered without starting motion",flush=True)
    read = a.TTLServo.read4ByteTxRx
    failures = [1,1]
    def flaky(*args):
        if failures:
            return 0,failures.pop(),0
        return read(*args)
    a.TTLServo.read4ByteTxRx = flaky
    a.buttons["read"].click()
    wait(lambda:not a.busy)
    assert a.current[1].value=="510" and not failures
    print("servo read retry passed",flush=True)
    def go():
        a.buttons["go"].click()
        wait(lambda:a.busy)
    def done():
        wait(lambda:not a.busy)
        assert not a.robot.running
    def prompt():
        wait(lambda:a.recovering and a.dialog.layout.display=="flex")
        assert not a.robot.running and a.proceed_btn.disabled and not a.drive_power.disabled
    moves = a.robot.moves
    track_frame = a.track_frame
    stale = [1,1]
    def frame():
        stamp,img = track_frame()
        return (stamp-2 if stale and stale.pop() else stamp),img
    a.track_frame = frame
    def scene(img,route,junction,index,prev):
        return (None,False,0) if index<5 else (PATH,index>5,220 if index>5 else 0)
    a.track_scene = scene
    go()
    done()
    assert len(moves)==1 and abs(moves[0][0]-.36)<.001,(moves,a.status.value)
    print("discard stale frames, recover lost line and cruise",flush=True)
    a.track_scene = lambda *args:(None,False,0)
    go()
    prompt()
    n = len(moves)
    a.jog_recovery["left"].click()
    wait(lambda:len(moves)>n and not a.robot.running and a.recovering)
    assert len(moves)==n+1
    a.track_ms.value = 90
    a.track_scene = lambda *args:(PATH,True,220)
    a.retry_btn.click()
    done()
    assert len(moves)==n+1 and "목표 구역" in a.status.value
    print("manual single pulse and resume",flush=True)
    a.track_scene = lambda *args:(None,False,0)
    go()
    prompt()
    a.halt.click()
    done()
    assert len(moves)==n+1 and a.question is None
    # Simulate the time budget without waiting two minutes.
    import control.line_follow as line
    clock = line.monotonic
    shift = [0]
    line.monotonic = lambda:clock()+shift[0]
    def late_scene(*args):
        shift[0] = 121
        return PATH,False,0
    try:
        a.track_scene = late_scene
        go()
        prompt()
        assert "주행 한도" in a.prompt.value
        a.cancel_btn.click()
        done()
    finally:
        line.monotonic = clock
    a.target = np.array([110.,180.,40.,40.])
    a.saved_pose = a.load_pose()
    a.recording = False
    a.controls()
    a.fine_ms.value = 45
    a.far_ms.value = 120
    a.mode.value = "off"
    box = (90,140,130,180)
    failure_count = [0]
    def growing(frame):
        failure_count[0] += 1
        dx = min(26,10+((failure_count[0]-1)//3)*6)
        return [(90+dx,140,130+dx,180)]
    align.detect = growing
    a.buttons["align"].click()
    prompt()
    assert "오차 증가" in a.prompt.value
    a.cancel_btn.click()
    done()
    failure_count[0] = 0
    def swinging(frame):
        failure_count[0] += 1
        dx = 13 if ((failure_count[0]-1)//3)%2 else -13
        return [(90+dx,140,130+dx,180)]
    align.detect = swinging
    a.buttons["align"].click()
    prompt()
    assert "반복 통과" in a.prompt.value
    a.cancel_btn.click()
    done()
    align.detect = lambda frame:[(105,140,145,180)]
    a.buttons["align"].click()
    prompt()
    assert "이동량 부족" in a.prompt.value,a.prompt.value
    align.detect = lambda frame:[box]
    a.retry_btn.click()
    done()
    assert a.aligned
    print("stalled alignment, manual decision and fresh verification",flush=True)
    align.detect = lambda frame:[(10,10,50,50,.52),box+(.94,)]
    a.buttons["lift"].click()
    done()
    assert a.carrying and a.TTLServo.pos[2]==530
    events=[json.loads(x) for x in a.trace_file.read_text(encoding="utf8").splitlines()]
    reasons={x["reason"] for x in events if x["event"]=="recovery"}
    assert {"line_lost","track_lag","stall","track_budget","direction","overshoot"}<=reasons
    print("PASS",reasons,flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        a = fixture(Path(folder))
        try:
            test(a)
        finally:
            a.shutdown()
