"""Remote control test. Fake robot, fake MQTT client, temporary folder: no motor, broker or network."""
from mock_run import Camera, Servo, Path, tempfile, time, wait, json, threading
import ast
import cv2
import numpy as np
import control.remote as control_remote
import sys
from types import SimpleNamespace as NS
from ui.dashboard import Dashboard
import hardware.mqtt_link as mqtt_link

ROOT = Path(__file__).resolve().parents[1]
COMMAND,SENSING,CAMERA = "agv/agv01/command","agv/agv01/sensing","agv/agv01/camera"
# Windows time.monotonic steps by about 15 ms, so event order needs a finer clock.
clock = time.perf_counter
PATH = [(150,y) for y in range(264,100,-8)]


class Robot:
    """Like jetbot.Robot: each motor keeps its value."""
    def __init__(self):
        self.left_motor,self.right_motor = NS(value=0.),NS(value=0.)
        self.calls = []     # (time, left, right)
        self.fail = 0

    def write(self,l,r):
        self.calls.append((clock(),l,r))
        self.left_motor.value,self.right_motor.value = l,r

    def set_motors(self,l,r):
        self.write(l,r)

    def stop(self):
        if self.fail:
            self.fail -= 1
            raise OSError("simulated I2C error")
        self.write(0.,0.)

    @property
    def running(self):
        return self.power!=(0.,0.)

    @property
    def power(self):
        return self.left_motor.value,self.right_motor.value


class Client:
    """Broker and client in one: only a connected, subscribed client receives."""
    made = []

    def __init__(self,client_id):
        self.client_id = client_id
        self.up = self.looping = False
        self.written = True     # False: published data stays unsent
        self.subs,self.sent = [],[]
        Client.made.append(self)

    def reconnect_delay_set(self,low,high):
        self.delays = low,high

    def connect_async(self,host,port,keepalive):
        self.address = host,port,keepalive

    def loop_start(self):
        self.looping = True

    def loop_stop(self):
        self.looping = False

    def disconnect(self):
        self.drop(0)

    def subscribe(self,topic,qos):
        self.subs.append((topic,qos))

    def publish(self,topic,text,qos,retain):
        assert self.up
        self.sent.append((time.monotonic(),topic,text,qos,retain))
        written = self.written
        return NS(rc=0,is_published=lambda:written or self.written)

    def join(self,rc=0):
        self.up = rc==0
        self.on_connect(self,None,{},rc)

    def drop(self,rc=1):
        if self.up:
            self.up = False
            self.subs = []
            self.on_disconnect(self,None,rc)

    def send(self,cmd,seq=1,raw=None,retain=False):
        if self.up and self.subs:
            payload = raw if raw is not None else json.dumps({"cmd":cmd,"seq":seq,"ts":"2026-12-23T10:15:30+09:00","new":1}).encode()
            self.on_message(self,None,NS(topic=COMMAND,payload=payload,retain=retain))


def build(folder,config={"host":"broker.test","port":1883,"agv_id":"agv01"},factory=Client):
    (folder/"config").mkdir(parents=True)
    if config is not None:
        (folder/"config"/"mqtt.json").write_text(json.dumps(config),encoding="utf8")
    (folder/"jetank_pose_manual.json").write_text(json.dumps({
        "poses":{"down":{"1":514,"2":910,"3":480,"5":694},"up":{"1":515,"2":530,"3":620,"5":690}},
        "grip":{"open":{"4":475},"close":{"4":398}}}),encoding="utf8")
    Dashboard.mqtt_factory = staticmethod(factory) if factory else None
    return Dashboard(folder,Camera,Robot(),Servo())


def hold(net,cmd,seconds,seq=1):
    """Press and hold: first message, then one every 200 ms. Returns the last send time."""
    end = clock()+seconds
    while True:
        last = clock()
        net.send(cmd,seq)
        if last+.2>=end:
            return last
        time.sleep(.2)


def stopped_after(robot,last):
    wait(lambda:not robot.running,2)
    # First drive write for this message, then the first stop after that write.
    after = [c for c in robot.calls if c[0]>=last]
    first = next(i for i,(t,l,r) in enumerate(after) if l or r)
    delay = next(t for t,l,r in after[first:] if l==r==0)-last
    assert .45<=delay<=.65,delay
    return delay


def still(robot,seconds=.35):
    n = sum(1 for _,l,r in robot.calls if l or r)
    time.sleep(seconds)
    assert not robot.running and n==sum(1 for _,l,r in robot.calls if l or r)


def remote(a,on=True):
    assert not a.remote_btn.disabled,a.remote_btn.tooltip
    a.remote_btn.value = on
    assert a.remote_on==on


def protocol(a,net):
    r = a.robot
    p,t = a.drive_power.value,a.turn_power.value
    assert net.client_id=="agv-agv01" and net.address==("broker.test",1883,5) and net.delays==(1,5) and net.looping
    assert not a.remote_on and not r.running and "연결 중" in a.remote_info.value
    net.join()
    assert net.subs==[(COMMAND,1)]
    wait(lambda:"MQTT 연결됨" in a.remote_info.value)
    # Remote off: a drive command never moves the wheels.
    hold(net,"forward",.5)
    still(r)
    wait(lambda:"원격 꺼짐" in a.remote_info.value)
    # The camera is off for the whole protocol part.
    assert not a.online
    remote(a)
    still(r)
    print("start stopped, remote off ignored PASS",flush=True)

    last = clock()
    net.send("forward")                                              # 8.3-1
    wait(lambda:r.running,.2)
    print("1  single command, stop after %.0f ms"%(1000*stopped_after(r,last)),flush=True)
    assert "500 ms" in a.last_stop[0]

    mark = len(r.calls)                                              # 8.3-2
    worker = threading.Thread(target=hold,args=(net,"forward",2.2))
    worker.start()
    time.sleep(1.9)
    calls = r.calls[mark:]
    assert len(calls)>=9 and all(c[1:]==(p,p) for c in calls),calls
    net.send("stop",13)                                              # 8.3-3
    wait(lambda:not r.running,.2)
    worker.join()
    wait(lambda:not r.running,2)
    last = hold(net,"forward",1.)                                    # 8.3-4
    print("4  retransmission ends, stop after %.0f ms"%(1000*stopped_after(r,last)),flush=True)

    hold(net,"forward",.4)                                           # 8.3-5, link reported lost
    net.drop()
    wait(lambda:not r.running,.2)
    assert "연결 끊김" in a.last_stop[0] and a.remote_on
    net.send("forward")
    still(r)
    net.join()                                                       # 8.3-6
    still(r,.7)
    assert net.subs==[(COMMAND,1)]
    # A message taken before the disconnect must not drive after it.
    a.remote_message(a.link.epoch-1,time.monotonic(),b'{"cmd":"forward"}')
    a.remote_message(a.link.epoch,time.monotonic()-.6,b'{"cmd":"forward"}')
    net.send("forward",retain=True)
    still(r)
    hold(net,"forward",.4)
    wait(lambda:r.running,.2)
    net.send("left")                                                 # 8.3-8
    wait(lambda:r.power==(-t,t),.2)
    net.send("right")
    wait(lambda:r.power==(t,-t),.2)
    net.send("backward")
    wait(lambda:r.power==(-p,-p),.2)
    a.drive_power.value = .5
    net.send("backward")
    wait(lambda:r.power==(-.36,-.36),.2)
    a.drive_power.value = p
    a.reverse_turn.value = True
    net.send("left")
    wait(lambda:r.power==(t,-t),.2)
    assert a.sensing()["data"]["state"]=="left"
    a.reverse_turn.value = False
    net.send("stop",0)                                               # 8.3-10
    wait(lambda:not r.running,.2)
    print("2 3 5 6 8 10 PASS",flush=True)

    worker = threading.Thread(target=hold,args=(net,"forward",1.2))  # 8.3-9
    worker.start()
    wait(lambda:r.running,.2)
    mark = len(r.calls)
    bad = [b'{"cmd":"fly"}',b"hello",b"[1,2]",b"",b"\xff\xfe\x00",b'{"seq":1}',b'{"cmd":null}',
           b'{"cmd":["forward"]}',b'{"cmd":{}}',b"null",b"3",b"["*20000]
    for raw in bad:
        net.send(None,raw=raw)
    worker.join()
    assert all(c[1:]==(p,p) for c in r.calls[mark:])
    wait(lambda:not r.running,2)
    assert a.bad_count==len(bad)+1
    wait(lambda:"잘못된 원격 메시지" in a.history.value)
    # Repeated and decreasing seq, seq of any type: never filtered.
    for seq in (9,9,3,-1,None,"x"):
        n = len(r.calls)
        net.send("forward",seq)
        wait(lambda:any(c[1:]==(p,p) for c in r.calls[n:]),.2)
    net.send("stop",-5)
    wait(lambda:not r.running,.2)
    # An internal brake does not switch remote off; the next message drives again.
    net.send("forward")
    wait(lambda:r.running,.2)
    a.brake()
    assert not r.running and a.remote_on
    net.send("forward")
    wait(lambda:r.running,.2)
    wait(lambda:not r.running,1)
    print("9  invalid messages, seq, internal brake PASS",flush=True)


def failures(a,net):
    r = a.robot
    # The receiver is blocked: the watchdog still stops the wheels.
    last = clock()
    net.send("forward")
    wait(lambda:r.running,.2)
    original,gate = a.remote_message,threading.Event()
    a.remote_message = lambda *args:gate.wait(3)
    net.send("forward")
    print("watchdog with blocked receiver %.0f ms"%(1000*stopped_after(r,last)),flush=True)
    for _ in range(250):
        net.send("forward")     # full inbox: stop and discard
    wait(lambda:"처리 지연" in a.last_stop[0])
    a.remote_message = original
    a.link.clear()
    gate.set()
    still(r)
    # A stop that fails on the motor driver is retried until it works.
    net.send("forward")
    wait(lambda:r.running,.2)
    r.fail = 4
    wait(lambda:not r.running and not a.stop_failed,2)
    wait(lambda:"바퀴 정지 실패" in a.history.value)
    net.send("forward")
    wait(lambda:r.running,.2)
    net.send("stop")
    wait(lambda:not r.running,.2)
    print("blocked receiver, full inbox, failed stop PASS",flush=True)


def block(a,net):
    """Hold the receiver thread. Returns the function that releases it."""
    original,gate,entered = a.remote_message,threading.Event(),threading.Event()
    def held(*args):
        entered.set()
        gate.wait(5)
    a.remote_message = held
    net.send("forward")
    wait(entered.is_set,1)
    def release():
        a.remote_message = original
        gate.set()
    return release


def overflow(a,net):
    epoch = a.link.epoch
    for _ in range(201):
        net.send("forward")
    assert a.link.epoch==epoch+1


def keeps_driving(a,net):
    """The running task drives on through disconnect, reconnect, seq 0 stop and a full inbox."""
    r = a.robot
    n,reason,aligned = len(r.calls),a.last_stop,a.aligned
    def driven():
        k = len(r.calls)
        time.sleep(.25)
        assert a.busy and not a.cancel.is_set() and not a.link.lost.is_set()
        assert len(r.calls)-k>=3 and all(x or y for _,x,y in r.calls[n:]),r.calls[n:]
        assert a.last_stop is reason and a.aligned==aligned
    for _ in range(2):
        net.drop()
        driven()
        net.join()
        driven()
        a.last_command = ""
        net.send("stop",0)
        wait(lambda:"작업 계속" in a.last_command)
        driven()
    release = block(a,net)
    overflow(a,net)
    driven()
    release()
    driven()
    wait(lambda:"연결 끊김 · 작업 계속" in a.history.value and "처리 지연 · 작업 계속" in a.history.value
         and "seq 0" in a.history.value,2)


def arbitration(a,net):
    r = a.robot
    a.mode.value = "off"
    a.on.click()
    wait(lambda:a.fresh() and not a.changing)
    assert a.remote_on
    for key,button in a.buttons.items():
        assert button.disabled and "원격" in button.tooltip,key
    moves = len(r.calls)
    a.start("forward")
    assert not a.busy
    a.buttons["forward"].disabled = False
    a.buttons["forward"].click()
    assert not a.busy and len(r.calls)==moves
    halts = [x for x in walk(a.panel) if getattr(x,"description","")=="■ 전체 정지"]
    assert len(halts)==3
    for halt in halts:
        if not a.remote_on:
            remote(a)
        worker = threading.Thread(target=hold,args=(net,"forward",.9))
        worker.start()
        wait(lambda:r.running,.3)
        halt.click()
        assert not r.running and not a.remote_on and not a.remote_btn.value
        still(r,.6)
        worker.join()
    assert not a.buttons["forward"].disabled
    # Camera stall: remote stays on and keeps driving.
    remote(a)
    a.camera.freeze = True
    worker = threading.Thread(target=hold,args=(net,"forward",2.))
    worker.start()
    wait(lambda:"영상 중단" in a.last_stop[0])
    n = len(r.calls)
    wait(lambda:any(x or y for _,x,y in r.calls[n:]),.4)
    assert a.remote_on
    worker.join()
    wait(lambda:not r.running,2)
    wait(lambda:a.fresh() and not a.changing)
    remote(a,False)
    print("button lock, three stop buttons, camera stall PASS",flush=True)

    # Remote off and a local task running.
    a.arrival_turn.value = "left"
    a.turn_ms.value = 1800
    def turn():
        a.buttons["turntest"].click()
        wait(lambda:r.running)
    turn()
    assert a.remote_btn.disabled and "작업" in a.remote_btn.tooltip
    a.remote_btn.value = True
    assert not a.remote_on and not a.remote_btn.value and a.busy
    power = r.power
    net.send("forward")
    time.sleep(.1)
    assert r.power==power and a.busy
    data = a.sensing()["data"]
    assert data["mode"]=="auto" and data["task"]=="회전 시험" and data["state"]=="left",data
    n = len(r.calls)
    net.drop()
    time.sleep(.1)
    net.join()
    net.send("stop",0)
    wait(lambda:"작업 계속" in a.last_command)
    assert a.busy and r.power==power and len(r.calls)==n
    net.send("stop",7)
    wait(lambda:not r.running,.2)
    wait(lambda:not a.busy)
    assert a.last_stop[0]=="원격 정지"
    # The task is over: seq 0 stops as usual.
    a.last_command = ""
    a.mark_stop("test")
    net.send("stop",0)
    wait(lambda:a.last_stop[0]=="원격 정지",.5)
    assert "무시" not in a.last_command
    # Autonomous line following through the real controller.
    a.track_scene = lambda *args:(PATH,False,0)
    a.plan = [("go","green")]
    a.draw_plan(0)
    for key in ("go","workflow"):
        wait(lambda:a.fresh())
        a.controls()
        assert not a.buttons[key].disabled,a.buttons[key].tooltip
        a.buttons[key].click()
        wait(lambda:r.running)
        assert key!="workflow" or "1/1" in a.sensing()["data"]["task"]
        keeps_driving(a,net)
        net.send("stop")
        wait(lambda:not r.running,.3)
        wait(lambda:not a.busy)
        still(r)
    # A button stop received just before the connection drops still counts.
    for full in (False,True):
        wait(lambda:a.fresh())
        a.buttons["go"].click()
        wait(lambda:r.running)
        gate = block(a,net)
        net.send("stop",8)
        if full:
            overflow(a,net)
        else:
            net.drop()
        time.sleep(.1)
        assert a.busy and r.running
        gate()
        wait(lambda:not r.running,.3)
        wait(lambda:not a.busy)
        assert a.last_stop[0]=="원격 정지"
        if not full:
            net.join()
        still(r)
    print("tasks survive disconnect, reconnect, seq 0; button stop cancels PASS",flush=True)


def sensing(a,net):
    rows = [x for x in net.sent]
    assert rows and all(x[1]==SENSING and x[3]==0 and x[4] is False for x in rows)
    start,n = time.monotonic(),len(net.sent)
    time.sleep(5)
    rows = net.sent[n:]
    assert 4<=len(rows)<=6,len(rows)
    obj = json.loads(rows[-1][2])
    assert set(obj)=={"ts","data"} and obj["ts"][-6] in "+-" and "T" in obj["ts"]
    data = obj["data"]
    assert set(data)=={"state","mode","task","carrying","left_power","right_power","camera_fps","last_stop",
                         "result","stream","prompt","prompt_id","prompt_choices"}
    assert all(isinstance(v,(str,bool,int,float)) for v in data.values()),data
    assert data["state"]=="stop" and data["mode"]=="idle" and data["camera_fps"]>5,data
    remote(a)
    net.send("backward")
    wait(lambda:a.robot.running,.2)
    data = a.sensing()["data"]
    assert data["state"]=="backward" and data["mode"]=="remote" and data["left_power"]<0,data
    print("11 sensing",len(rows),"in 5 s",data,flush=True)


def streaming(a,net):
    r = a.robot
    number = [500]
    def switch(on,**fields):
        number[0] += 1
        net.send(None,raw=json.dumps(dict({"cmd":"stream","on":on,"seq":number[0],"ts":"t"},**fields)).encode())
        time.sleep(.1)
    def frames(seconds):
        n = len(net.sent)
        time.sleep(seconds)
        return [x for x in net.sent[n:] if x[1]==CAMERA]
    wait(lambda:not r.running,1)
    assert not any(x[1]==CAMERA for x in net.sent) and a.sensing()["data"]["stream"] is False
    # Remote off: accepted, and nothing but the picture changes.
    remote(a,False)
    a.result = "keep"
    a.mode.value = "off"
    calls,last = len(r.calls),a.last_stop
    switch(True)
    rows = frames(2.)
    assert 5<=len(rows)<=11,len(rows)
    for _,_,body,qos,retain in rows:
        image = cv2.imdecode(np.frombuffer(body,np.uint8),1)
        assert body[:2]==b"\xff\xd8" and image.shape==(300,300,3) and len(body)<=20*1024 and qos==0 and retain is False
    assert a.sensing()["data"]["stream"] is True and a.camera_view(None)[0][0]=="live"
    assert len(r.calls)==calls and a.last_stop is last and a.result=="keep"
    # The detection view is preferred while it is recent.
    del a.track_scene       # the real one, which draws the view
    a.mode.value = "track"
    wait(lambda:a.camera_view(None)[0][0]=="detection",15)
    assert frames(1.5)
    a.mode.value = "off"
    assert a.camera_view(None)[0][0]=="live"
    noise = np.random.RandomState(0).randint(0,255,(300,300,3),np.uint8)
    body = control_remote.small_jpeg(noise)
    assert len(body)<=20*1024 and cv2.imdecode(np.frombuffer(body,np.uint8),1).shape==(240,240,3)
    # Switched during a local task: the task goes on.
    a.turn_ms.value = 1800
    a.buttons["turntest"].click()
    wait(lambda:r.running)
    calls = len(r.calls)
    switch(False)
    assert not frames(.5) and a.sensing()["data"]["stream"] is False
    switch(True)
    assert frames(.6) and a.busy and r.running and len(r.calls)==calls and a.result=="keep"
    wait(lambda:not a.busy)
    # Ignored: wrong value, retained, repeated delivery, missing seq.
    switch(False)
    bad = a.bad_count
    switch("yes")
    switch(1)
    net.send(None,raw=b'{"cmd":"stream","on":true,"seq":1,"ts":"r"}',retain=True)
    switch(True,seq=number[0]-3)
    switch(True,seq=None)
    assert a.bad_count==bad+3 and not a.sensing()["data"]["stream"] and a.result=="keep"
    # The 500 ms stop and the stop button hold while streaming, also when sending is stuck or fails.
    remote(a)
    switch(True)
    def drives(name):
        last = clock()
        net.send("forward")
        wait(lambda:r.running,.2)
        delay = stopped_after(r,last)
        hold(net,"forward",.4)
        wait(lambda:r.running,.2)
        net.send("stop")
        wait(lambda:not r.running,.2)
        print("   stop while streaming (%s) %.0f ms"%(name,1000*delay),flush=True)
    drives("sending")
    net.written = False
    frames(.5)
    assert not frames(1.)       # one frame waits, the next ones are skipped
    n = sum(x[1]==SENSING for x in net.sent)
    drives("stuck")
    wait(lambda:sum(x[1]==SENSING for x in net.sent)>n,2)
    net.written = True
    assert frames(1.)
    original = control_remote.small_jpeg
    def broken(frame):
        raise RuntimeError("simulated")
    control_remote.small_jpeg = broken
    drives("failing")
    control_remote.small_jpeg = original
    assert frames(1.) and "영상 송출 오류" in a.history.value
    # A disconnect ends it, even with a frame stuck; it must be switched on again.
    net.written = False
    frames(.5)
    net.drop()
    assert not a.sensing()["data"]["stream"]
    net.join()
    assert not frames(.6) and not a.sensing()["data"]["stream"]
    net.written = True
    switch(True)
    assert frames(.6)
    # Camera off: nothing to send until it is on again.
    a.off.click()
    wait(lambda:not a.changing)
    time.sleep(.2)
    assert not frames(.6) and a.sensing()["data"]["stream"]
    a.on.click()
    wait(lambda:a.fresh() and not a.changing)
    assert frames(1.)
    print("camera streaming PASS",flush=True)


def ending(a,net):
    """Close while driving."""
    net.send("forward")
    wait(lambda:a.robot.running,.2)
    a.shutdown()
    a.shutdown()
    assert not a.robot.running and not net.up and not net.looping
    assert not any(t.is_alive() for t in a.workers)
    net.up,net.subs = True,[(COMMAND,1)]
    net.send("forward")
    still(a.robot)
    assert a.remote_btn.disabled
    print("shutdown while driving PASS",flush=True)


def disabled(folder):
    """Missing settings or paho: the panel works and shows the reason."""
    def no_paho(client_id):
        blocked = {"paho":None,"paho.mqtt":None,"paho.mqtt.client":None}
        saved = {k:sys.modules.get(k) for k in blocked}
        sys.modules.update(blocked)
        try:
            return mqtt_link.paho_client(client_id)
        finally:
            for k,v in saved.items():
                sys.modules.pop(k)
                if v is not None:
                    sys.modules[k] = v
    good = {"host":"broker.test","port":1883,"agv_id":"agv01"}
    cases = [(None,Client,"파일 없음"),(dict(good,host=""),Client,"브로커 주소"),
             (dict(good,port="1883"),Client,"port"),(dict(good,agv_id="a/b"),Client,"agv_id"),
             ([1],Client,"형식"),(good,no_paho,"paho-mqtt")]
    for i,(config,factory,reason) in enumerate(cases):
        a = build(folder/str(i),config,factory)
        try:
            assert reason in a.link.problem,a.link.problem
            assert a.remote_btn.disabled and reason in a.remote_btn.tooltip and reason in a.remote_info.value
            a.remote_btn.value = True
            assert not a.remote_on and not a.remote_btn.value
            a.buttons["read"].click()
            wait(lambda:not a.busy)
            assert a.current[1].value=="510"
        finally:
            a.shutdown()
    print("disabled reasons PASS",flush=True)


def walk(widget):
    yield widget
    for child in getattr(widget,"children",()):
        for x in walk(child):
            yield x


def syntax():
    """The robot runs Python 3.6."""
    if sys.version_info>=(3,8):
        for name in ("hardware/mqtt_link.py","control/remote.py","control/mission.py","ui/dashboard.py",
                     "hardware/camera.py","control/feedback.py","tests/remote_run.py","tests/remote_task_run.py"):
            ast.parse((ROOT/name).read_text(encoding="utf-8-sig"),feature_version=(3,6))


if __name__=="__main__":
    syntax()
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        disabled(folder/"off")
        app = build(folder/"on")
        net = Client.made[-1]
        try:
            protocol(app,net)
            failures(app,net)
            arbitration(app,net)
            sensing(app,net)
            streaming(app,net)
            ending(app,net)
        finally:
            app.shutdown()
        # 8.3-7: messages sent while the AGV was off are not kept for the next run.
        net.send("forward")
        again = build(folder/"again")
        try:
            Client.made[-1].join()
            still(again.robot,.6)
            assert not again.remote_on
        finally:
            again.shutdown()
        print("7  restart without motion PASS",flush=True)
    print("PASS")
