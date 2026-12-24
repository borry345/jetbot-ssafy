"""Exercise position errors, retries and operator decisions without hardware."""
from mock_run import Path, tempfile, fixture, wait, json
from control.alignment import classify
import numpy as np


def test(a):
    servo = a.TTLServo
    original = servo.syncCtrl
    attempts = []
    offsets = []
    goal = 620

    def inject(ids,speeds,values):
        if ids==[3] and values==[goal]:
            attempts.append(goal)
            values = [goal+(offsets.pop(0) if offsets else 0)]
        original(ids,speeds,values)
    servo.syncCtrl = inject
    a.goals[3].value = str(goal)

    def begin(*errors):
        servo.pos[3] = 450
        attempts.clear()
        offsets[:] = errors
        a.buttons["goal3"].click()

    def finish(n,success=True):
        wait(lambda:not a.busy)
        assert len(attempts)==n,(attempts,a.status.value)
        assert a.status.value.startswith("중단")!=success,a.status.value
        assert a.dialog.layout.display=="none"
        print(n,a.status.value,flush=True)

    def prompt():
        wait(lambda:a.dialog.layout.display=="flex")
        assert not a.robot.running and a.buttons["down"].disabled
        assert "목표 620" in a.prompt.value and "실제 636" in a.prompt.value

    begin(10)
    finish(1)
    begin(17,0)
    finish(2)
    begin(16,16,16)
    prompt()
    a.proceed_btn.click()
    finish(3)
    assert servo.pos[3]==636
    begin(16,16,16)
    prompt()
    a.retry_btn.click()
    finish(4)
    begin(16,16,16)
    prompt()
    a.cancel_btn.click()
    finish(3,False)
    begin(16,16,16)
    prompt()
    a.halt.click()
    finish(3,False)
    begin(40)
    finish(1,False)
    a.cancel.clear()
    a.approved.clear()
    pose = a.load_pose()
    a.prepare(pose,False)
    servo.pos[3] = 410
    a.verify(pose)
    assert servo.pos[3]==goal
    a.compare_reference(pose,dict(pose,up3=610))
    try:
        a.compare_reference(pose,dict(pose,up3=500))
        raise AssertionError("large reference drift accepted")
    except ValueError:
        pass
    target = np.array([110,180,40,40])
    assert classify(target+[4,4,0,0],target)=="inside"
    assert classify(target+[5,0,0,0],target)=="right"
    events = [json.loads(line) for line in a.trace_file.read_text(encoding="utf8").splitlines()]
    assert any(e.get("error")==16 and e.get("samples_ms_position") for e in events)
    assert any(e.get("event")=="servo_override" for e in events)
    assert any(e.get("event")=="verify" and e.get("correct") for e in events)
    assert any(e.get("event")=="failure" and e.get("stack") for e in events)
    a.analyze.click()
    assert "ID 3" in a.summary.value and "최대 절대오차 40" in a.summary.value
    print(a.summary.value)
    a.hide_summary.click()
    assert a.summary.layout.display=="none"
    # Integration: continue the same automatic task, never restart the sequence.
    import control.alignment as alignment
    previous = alignment.detect
    alignment.detect = lambda frame:[(90,140,130,180)]
    try:
        a.target = target
        a.saved_pose = dict(pose,up3=610)
        a.recording = False
        a.on.click()
        wait(lambda:a.fresh() and not a.changing)
        a.mode.value = "off"
        servo.pos[3] = 450
        offsets[:] = [16,16,16]
        a.buttons["align"].click()
        prompt()
        a.proceed_btn.click()
        wait(lambda:not a.busy)
        assert a.aligned and not a.robot.running,a.status.value
        a.saved_pose = dict(pose,up3=605)
        a.buttons["lift"].click()
        wait(lambda:a.dialog.layout.display=="flex")
        assert a.retry_btn.disabled and "up3" in a.prompt.value
        a.proceed_btn.click()
        wait(lambda:not a.busy)
        assert a.carrying and servo.pos[2]==pose["up"] and servo.pos[4]==pose["closed"],a.status.value
        print("RESUME PASS",a.status.value)
    finally:
        alignment.detect = previous
    print("PASS",len(events),"initial records")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        a = fixture(Path(folder))
        try:
            test(a)
        finally:
            a.shutdown()
