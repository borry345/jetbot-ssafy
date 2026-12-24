"""RBP5 one-shot commands (rbp5-gui-handoff.md). Fake robot and MQTT client, temporary folder."""
from mock_run import Path, tempfile, time, wait, json, threading
from remote_run import Client, build, hold, still, remote, syntax
import random
import control.alignment as alignment
import control.feedback as feedback

PATH = [(150,y) for y in range(264,100,-8)]
BOX = (90,140,130,180)
count = [100]


def tell(net,cmd,**fields):
    """Send one command like a button press and return its label number."""
    count[0] += 1
    obj = dict({"cmd":cmd,"seq":count[0],"ts":"2026-12-23T11:00:00+09:00"},**fields)
    net.send(None,raw=json.dumps(obj).encode())
    return "#{} ".format(obj["seq"])


def data(a):
    return a.sensing()["data"]


def refused(a,net,reason,cmd,**fields):
    moves = len(a.robot.calls)
    busy = a.busy
    label = tell(net,cmd,**fields)
    wait(lambda:a.result.startswith(label),2)
    assert "거절" in a.result and reason in a.result,a.result
    if not busy:
        assert not a.busy and len(a.robot.calls)==moves


def done(a,net,cmd,**fields):
    label = tell(net,cmd,**fields)
    wait(lambda:a.result.startswith(label) and "실행 중" not in a.result,15)
    wait(lambda:not a.busy)
    assert " 완료" in a.result,a.result
    print("  ",a.result,flush=True)


def begin(a,net,cmd,**fields):
    label = tell(net,cmd,**fields)
    wait(lambda:a.busy or a.result.startswith(label),2)
    assert a.busy,a.result
    return label


def cancelled(a,label,reason):
    wait(lambda:not a.robot.running,.3)
    wait(lambda:not a.busy)
    assert a.result.startswith(label) and " 중단: " in a.result and reason in a.result,a.result
    still(a.robot)


def basics(a,net):
    servo = a.TTLServo
    refused(a,net,"원격 꺼짐","go",color="green")
    refused(a,net,"원격 꺼짐","arm",action="up")
    remote(a)
    refused(a,net,"카메라","go",color="green")
    refused(a,net,"카메라","pickup")
    refused(a,net,"action","arm",action="fly")
    refused(a,net,"action","arm")
    refused(a,net,"확인창","answer",prompt_id=1,choice="retry")
    refused(a,net,"seq 또는 ts","arm",action="up",ts=None)
    bad = a.bad_count
    net.send(None,raw=b'{"cmd":"arm","action":"up","seq":5,"ts":"x"}',retain=True)
    wait(lambda:a.bad_count==bad+1)
    done(a,net,"arm",action="read")
    assert "ID 1 510" in a.result and "ID 5 690" in a.result
    done(a,net,"arm",action="up")
    assert servo.pos[2]==200 and servo.pos[3]==900
    done(a,net,"arm",action="down")
    done(a,net,"arm",action="open")
    # The same message delivered twice runs once, also after the first run ended.
    raw = json.dumps({"cmd":"arm","action":"up","seq":9001,"ts":"t1"}).encode()
    for _ in range(2):
        net.send(None,raw=raw)
    wait(lambda:a.result.startswith("#9001 arm up 완료"))
    servo.pos[2] = 700
    net.send(None,raw=raw)
    time.sleep(.3)
    assert not a.busy and servo.pos[2]==700 and "중복" in a.history.value
    net.send(None,raw=raw.replace(b"t1",b"t2"))    # RBP5 restarted: same seq, new time
    wait(lambda:servo.pos[2]==200)
    wait(lambda:not a.busy)
    # Not while a direction button is held.
    net.send("forward")
    wait(lambda:a.robot.running,.2)
    label = tell(net,"arm",action="up")
    wait(lambda:a.result.startswith(label))
    assert "방향 이동 중" in a.result and not a.busy
    wait(lambda:not a.robot.running,1)
    # A command left over from an earlier connection, or delayed, is not started.
    for epoch,stamp in ((a.link.epoch-1,time.monotonic()),(a.link.epoch,time.monotonic()-3)):
        count[0] += 1
        a.remote_message(epoch,stamp,json.dumps({"cmd":"arm","action":"up","seq":count[0],"ts":"x"}).encode())
        assert "지난 명령" in a.result and not a.busy
    print("refusals, arm, duplicates PASS",flush=True)


def transport(a,net):
    """Calibrate, pick up, carry and release using RBP5 commands only."""
    servo = a.TTLServo
    alignment.detect = lambda frame:[BOX]
    a.mode.value = "off"
    a.on.click()
    wait(lambda:a.fresh() and not a.changing)
    refused(a,net,"5회 등록","align")
    done(a,net,"reset")
    refused(a,net,"초기 배치","ready")
    for i in range(5):
        done(a,net,"place")
        done(a,net,"ready")
        assert "{}/5".format(i+1) in a.result
    assert list(a.target)==[110,180,40,40]
    done(a,net,"prepare")
    refused(a,net,"정렬","lift")
    done(a,net,"align")
    assert a.aligned
    net.send("forward")         # the robot moved: the alignment is no longer valid
    wait(lambda:a.robot.running,.2)
    net.send("stop")
    wait(lambda:not a.robot.running,.2)
    refused(a,net,"정렬","lift")
    done(a,net,"align")
    done(a,net,"lift")
    assert a.carrying and servo.pos[4]==398
    refused(a,net,"적재","pickup")
    a.track_scene = lambda *args:(PATH,args[3]>=3,215)
    a.entry_ms.value = 0
    refused(a,net,"color","go",color="black")
    refused(a,net,"color","go")
    done(a,net,"go",color="purple")
    assert a.station.value=="purple"
    done(a,net,"place_hold")
    done(a,net,"place_release")
    assert not a.carrying and servo.pos[4]==475
    done(a,net,"pickup")
    done(a,net,"release")
    # servo_home while loaded asks first.
    done(a,net,"arm",action="close")
    label = begin(a,net,"arm",action="servo_home")
    wait(lambda:data(a)["prompt_id"])
    assert data(a)["prompt_choices"]=="continue,cancel" and "떨어질" in data(a)["prompt"]
    number = data(a)["prompt_id"]
    tell(net,"answer",prompt_id=number,choice="continue")
    wait(lambda:a.result.startswith(label+"arm servo_home 완료"),15)
    wait(lambda:not a.busy)
    assert servo.pos[4]==512
    print("calibration, pickup, go, release, servo_home PASS",flush=True)


def survival(a,net):
    r = a.robot
    a.track_scene = lambda *args:(PATH,False,0)
    label = begin(a,net,"go",color="green")
    wait(lambda:r.running)
    assert a.remote_on and data(a)["mode"]=="auto" and data(a)["task"]=="이동" and "실행 중" in data(a)["result"]
    assert all(b.disabled for b in a.buttons.values())
    n = len(r.calls)
    def driven():
        k = len(r.calls)
        time.sleep(.25)
        assert a.busy and not a.cancel.is_set() and len(r.calls)-k>=3
        assert all(x>0 and y>0 for _,x,y in r.calls[n:]),r.calls[n:]
    for _ in range(2):
        net.drop()
        driven()
        net.join()
        net.send("stop",0)
        wait(lambda:"작업 계속" in a.last_command)
        driven()
        a.last_command = ""
    refused(a,net,"다른 작업","pickup")
    refused(a,net,"다른 작업","go",color="red")
    assert a.station.value=="green"
    net.send("left")            # a direction button does not steer a running task
    wait(lambda:"무시" in a.last_command)
    a.begin("forward")
    driven()
    net.send("stop",55)
    cancelled(a,label,"원격 정지")
    assert a.remote_on and data(a)["mode"]=="remote"
    for seq in (None,"0",0.0):
        label = begin(a,net,"go",color="green")
        wait(lambda:r.running)
        net.send("stop",seq)
        cancelled(a,label,"원격 정지")
    label = begin(a,net,"go",color="green")
    wait(lambda:r.running)
    a.halt.click()
    assert not a.remote_on
    cancelled(a,label,"정지 요청")
    remote(a)
    label = begin(a,net,"go",color="green")
    wait(lambda:r.running)
    a.remote_btn.value = False
    cancelled(a,label,"원격 조종 꺼짐")
    remote(a)
    # No task and nothing driving: seq 0 and a disconnect stop as before.
    a.mark_stop("test")
    net.send("stop",0)
    wait(lambda:a.last_stop[0]=="원격 정지",.5)
    hold(net,"forward",.4)
    net.drop()
    wait(lambda:not r.running,.2)
    net.join()
    still(r)
    print("remote task survives link loss, stops cancel PASS",flush=True)


def workflow(a,net):
    refused(a,net,"steps","workflow")
    refused(a,net,"steps","workflow",steps=[])
    for steps in ([["go"]],[["align","green"]],["go"],[[]],[["go","green","red"]]):
        refused(a,net,"1단계 형식","workflow",steps=steps)
    refused(a,net,"알 수 없는","workflow",steps=[["jump"]])
    refused(a,net,"목적지","workflow",steps=[["go","black"]])
    refused(a,net,"짐이 없습니다","workflow",steps=[["release"]])
    a.plan = [("go","red")]
    a.draw_plan(0)
    a.track_scene = lambda *args:(PATH,args[3]>=3,215)
    a.load_station()
    done(a,net,"workflow",steps=[["go","green"],["align"],["pickup"],["go","blue"],["release"]])
    assert a.flow_bar.value==5 and len(a.flow_list.options)==5 and a.plan[3]==("go","blue") and not a.carrying
    print("workflow PASS",flush=True)


def dialogs(a,net):
    r = a.robot
    def ask(start):
        a.track_scene = lambda *args:(None,False,0)
        label = start()
        wait(lambda:data(a)["prompt_id"],15)
        wait(lambda:a.dialog.layout.display=="flex")
        assert not r.running
        return label,data(a)["prompt_id"]
    go = lambda:begin(a,net,"go",color="green")
    a.search_enabled.value = False
    label,number = ask(go)
    assert data(a)["prompt_choices"]=="retry,cancel,left,forward,back,right",data(a)
    assert data(a)["prompt"] and data(a)["mode"]=="auto"
    refused(a,net,"확인창","answer",prompt_id=number-1,choice="retry")
    refused(a,net,"확인창","answer",prompt_id=number+1,choice="retry")
    refused(a,net,"prompt_id","answer",choice="retry")
    refused(a,net,"선택할 수 없는","answer",prompt_id=number,choice="continue")
    refused(a,net,"선택할 수 없는","answer",prompt_id=number,choice="backward")
    refused(a,net,"선택할 수 없는","answer",prompt_id=number,choice=["retry"])
    assert a.busy and data(a)["prompt_id"]==number
    # The dialog outlives a link loss.
    net.drop()
    time.sleep(.2)
    net.join()
    net.send("stop",0)
    time.sleep(.2)
    assert a.busy and data(a)["prompt_id"]==number
    n = len(r.calls)
    tell(net,"answer",prompt_id=number,choice="left")
    wait(lambda:data(a)["prompt_id"]>number)
    moves = [c[1:] for c in r.calls[n:] if c[1] or c[2]]
    assert len(moves)==1 and moves[0][0]<0<moves[0][1] and not r.running,moves
    refused(a,net,"확인창","answer",prompt_id=number,choice="left")
    # Screen first, RBP5 second.
    number = data(a)["prompt_id"]
    a.track_scene = lambda *args:(PATH,args[3]>=3,215)
    a.retry_btn.click()
    refused(a,net,"확인창","answer",prompt_id=number,choice="cancel")
    wait(lambda:not a.busy)
    assert a.result.startswith(label) and "완료" in a.result,a.result
    assert data(a)["prompt_id"]==0 and data(a)["prompt"]=="" and data(a)["prompt_choices"]==""
    # RBP5 first, screen second.
    label,number = ask(go)
    tell(net,"answer",prompt_id=number,choice="cancel")
    wait(lambda:not data(a)["prompt_id"])
    a.retry_btn.click()
    cancelled(a,label,"취소")
    # Unanswered: the normal 60 seconds, also without a connection.
    label,number = ask(go)
    net.drop()
    clock,shift = feedback.monotonic,[0]
    feedback.monotonic = lambda:clock()+shift[0]
    try:
        shift[0] = 50
        time.sleep(.3)
        assert a.busy
        shift[0] = 61
        cancelled(a,label,"시간 초과")
    finally:
        feedback.monotonic = clock
    net.join()
    # A task started on the screen, remote off: RBP5 may only cancel it.
    remote(a,False)
    a.station.value = "green"
    _,number = ask(lambda:a.buttons["go"].click())
    assert data(a)["prompt_choices"]=="cancel"
    refused(a,net,"원격 꺼짐","answer",prompt_id=number,choice="forward")
    assert a.busy and not r.running
    before = a.result
    tell(net,"answer",prompt_id=number,choice="cancel")
    wait(lambda:not a.busy)
    assert a.result!=before and "answer cancel 완료" in a.result
    print("dialogs from both sides PASS",flush=True)


def races(a,net):
    """전체 정지 pressed while a command is being accepted: the task never keeps running."""
    a.track_scene = lambda *args:(PATH,False,0)
    started = 0
    for i in range(40):
        remote(a)
        seen = a.started_task
        tell(net,"go",color="green")
        end = time.perf_counter()+random.random()*.03
        while time.perf_counter()<end:
            pass
        a.halt.click()
        time.sleep(.06)
        wait(lambda:not a.busy,3)
        assert not a.remote_on and not a.robot.running
        started += a.started_task!=seen
    still(a.robot)
    print("stop against start,",started,"of 40 had started PASS",flush=True)


def ending(a,net):
    remote(a)
    begin(a,net,"go",color="green")
    wait(lambda:a.robot.running)
    a.shutdown()
    assert not a.robot.running and not a.busy and not any(t.is_alive() for t in a.workers)
    print("shutdown during a remote task PASS",flush=True)


if __name__=="__main__":
    syntax()
    with tempfile.TemporaryDirectory() as folder:
        original = alignment.detect
        app = build(Path(folder)/"on")
        net = Client.made[-1]
        net.join()
        try:
            for part in (basics,transport,survival,workflow,dialogs,races,ending):
                part(app,net)
            for row in net.sent:
                values = json.loads(row[2])["data"].values()
                assert row[1]=="agv/agv01/sensing" and all(isinstance(v,(str,bool,int,float)) for v in values)
        finally:
            app.shutdown()
            alignment.detect = original
    print("PASS")
