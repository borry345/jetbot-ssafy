"""Run with python tests/mock_run.py. Uses a temporary directory, no robot drivers."""
from pathlib import Path
import sys, json, tempfile, threading, time
import numpy as np
import torch
import cv2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
torch.set_num_threads(2)
from ui.dashboard import Dashboard
import control.alignment as align
from vision.track_detect import track_detect


class Camera:
    @classmethod
    def instance(cls, **kw):
        return cls()

    def observe(self, callback, **kw):
        self.end = threading.Event()
        self.freeze = False
        def loop():
            n = 0
            while not self.end.wait(.034):
                if not self.freeze:
                    image = np.full((300,300,3),225,np.uint8)
                    cv2.line(image,(150,299),(150,70),(15,15,15),12)
                    cv2.rectangle(image,(190,160),(255,220),(0,215,245),-1)
                    cv2.putText(image,"TEST %d"%n,(12,25),0,.55,(40,40,40),1)
                    callback({"new":image})
                    n += 1
        self.thread = threading.Thread(target=loop,daemon=True)
        self.thread.start()

    def unobserve(self,*args,**kwargs):
        self.end.set()

    def stop(self):
        self.end.set()
        self.thread.join()


class Wheels:
    def __init__(self):
        self.moves = []
        self.stop()

    def set_motors(self,l,r):
        self.running = True
        self.moves.append((l,r))

    def stop(self):
        self.running = False


class Servo:
    COMM_SUCCESS = ADDR_SCS_PRESENT_POSITION = portHandler = 0

    def __init__(self):
        self.packetHandler = self
        self.pos = {1:510,2:530,3:460,4:475,5:690}

    def SCS_LOWORD(self,v):
        return v

    def read4ByteTxRx(self,port,i,addr):
        return self.pos[i],0,0

    def syncCtrl(self,ids,speeds,values):
        self.pos.update(zip(ids,values))


def wait(fn, seconds=8):
    end = time.monotonic()+seconds
    while not fn():
        assert time.monotonic()<end, "timeout"
        time.sleep(.015)


def fixture(root):
    (root/"config").mkdir()
    (root/"jetank_pose_manual.json").write_text(json.dumps({
        "poses":{"down":{"1":514,"2":910,"3":480,"5":694},"up":{"1":515,"2":530,"3":620,"5":690}},
        "grip":{"open":{"4":475},"close":{"4":398}}}),encoding="utf8")
    return Dashboard(root,Camera,Wheels(),Servo())


def run(app):
    a = app
    a.continuous.value = False  # regression for the pulse controller
    def click(key,ok=True):
        button = a.buttons[key]
        assert not button.disabled,(key,button.tooltip)
        button.click()
        wait(lambda:not a.busy)
        print(key,a.status.value,flush=True)
        assert a.status.value.startswith("중단")== (not ok),key
    assert len(a.tabs.children)==7
    a.on.click()
    wait(lambda:a.fresh() and not a.changing and a.rendered>0,20)
    assert a.live.value and a.view.value
    a.mode.value="eraser"
    wait(lambda:"지우개" in a.info.value)
    a.pause.value=True
    time.sleep(.2)
    before = a.display_count
    time.sleep(.25)
    assert a.display_count==before
    a.pause.value=False
    wait(lambda:a.display_count>before)
    a.mode.value="off"
    click("read")
    for i in range(1,6):
        click("jog+"+str(i))
        click("jog-"+str(i))
        a.goals[i].value = "500"
        click("goal"+str(i))
    a.limits[1].value = (490,502)
    click("jog+1",False)
    a.limits[1].value = (0,1023)
    for k in ("open","down","close","up","open"):
        click(k)
        if k!="open" or a.current[2].value=="530":
            a.confirm.value=True
            click("save"+k)
    click("reload")
    a.arrival_turn.value = "left"
    a.turn_ms.value = 1550
    a.buttons["turntest"].click()
    wait(lambda:a.robot.running)
    before = a.display_count
    time.sleep(.41)
    assert a.robot.running and a.display_count-before>=2
    assert a.buttons["down"].disabled
    a.halt.click()
    assert not a.robot.running
    wait(lambda:not a.busy)
    a.buttons["turntest"].click()
    wait(lambda:a.robot.running)
    a.camera.freeze = True
    wait(lambda:not a.busy and not a.robot.running and a.frozen)
    n = len(a.robot.moves)
    a.restart.click()
    wait(lambda:not a.changing and a.fresh())
    assert len(a.robot.moves)==n
    a.off.click()
    wait(lambda:not a.changing)
    assert not a.online and a.buttons["go"].disabled
    click("read")
    a.on.click()
    wait(lambda:not a.changing and a.fresh())
    a.photo()
    assert list((a.root/"logs").glob("*.jpg"))
    for k in ("forward","back","left","right"):
        click(k)
    align.detect = lambda frame:[(90,140,130,180)]
    click("reset")
    for _ in range(5):
        click("place")
        click("ready")
    assert list(a.target)==[110,180,40,40]
    click("reload")
    assert not a.pending and not a.recording and list(a.target)==[110,180,40,40]
    click("prepare")
    click("align")
    click("lift")
    assert a.TTLServo.pos[2]==200 and a.TTLServo.pos[4]==398
    a.arrival_turn.value = "none"
    a.track_scene = lambda *args: ([(150,240),(150,192),(150,138)], args[3]>=1,180)
    click("go")
    assert a.TTLServo.pos[4]==398
    click("release")
    assert a.TTLServo.pos[4]==512 and a.TTLServo.pos[2]==200    # back in standby after releasing
    placed = [json.loads(x) for x in a.trace_file.read_text(encoding="utf8").splitlines()]
    placed = [x["actual"] for x in placed if x["event"]=="place_complete"][-1]
    assert placed["4"]==475 and placed["2"]==903
    click("go")
    click("pickup")
    click("release")
    a.track_scene = lambda *args:(None,False,0)
    a.buttons["go"].click()
    wait(lambda:a.recovering)
    assert not a.robot.running
    a.cancel_btn.click()
    wait(lambda:not a.busy)
    assert not a.robot.running
    records = [json.loads(x) for x in a.trace_file.read_text(encoding="utf8").splitlines()]
    assert {"initial_positions","servo_result","failure","pre_grasp","wheel_request","wheel_end","route","grip","detection","positions"} <= {r["event"] for r in records}
    print("PASS",a.count,a.display_count,len(a.buttons),"buttons",len(records),"events")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        app = fixture(Path(folder))
        try:
            run(app)
        finally:
            app.shutdown()
