"""Remote drive commands, the 500 ms watchdog, arbitration with local tasks and sensing."""
import json
from collections import deque
from datetime import datetime
from html import escape
from queue import Empty
from time import monotonic
from threading import Thread
import cv2
import numpy as np
from hardware.mqtt_link import MqttLink
from vision.calibration import undistort_frame

DRIVES = {"forward":"forward","backward":"back","left":"left","right":"right"}
LABELS = {"forward":"전진","backward":"후진","left":"좌회전","right":"우회전"}
TASKS = ("go","pickup","release","place_hold","place_release","workflow",
         "prepare","align","lift","place","ready","reset")
ARM = ("up","down","open","close","read","servo_home")
TIMEOUT = .5
FRESH = 2.      # a one-shot command that waited longer than this is not started
SENSING = 1.
FRAME_GAP = .2          # at most 5 camera frames per second
FRAME_BYTES = 20*1024
DETECTION_AGE = 2.      # an older detection view is replaced by the live view


def small_jpeg(frame):
    """300x300 as it is; 240x240 and then lower quality only when over 20 KB."""
    for scale,quality in ((1,60),(.8,60),(.8,40),(.8,20)):
        image = frame if scale==1 else cv2.resize(frame,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
        ok,data = cv2.imencode(".jpg",image,[cv2.IMWRITE_JPEG_QUALITY,quality])
        if ok and len(data)<=FRAME_BYTES:
            return data.tobytes()
    raise RuntimeError("영상 크기 초과")


def parse(payload):
    """Return the message. seq never filters a command, except in task_keeps()."""
    obj = json.loads(payload.decode("utf-8"))
    if not isinstance(obj,dict):
        raise ValueError("JSON 객체가 아님")
    cmd = obj.get("cmd")
    if not isinstance(cmd,str) or (cmd not in DRIVES and cmd not in TASKS and cmd not in ("stop","arm","answer","stream")):
        raise ValueError("알 수 없는 cmd")
    if cmd=="stream" and type(obj.get("on")) is not bool:
        raise ValueError("stream on 값")
    return obj


class Remote:
    """remote_motion, remote_deadline and stop_failed change only under wheel_lock."""
    mqtt_factory = None

    def init_remote(self):
        self.remote_on = False
        self.remote_motion = self.remote_deadline = None
        self.stop_failed = False
        self.last_stop = ("시작 · 정지 상태",monotonic())
        self.last_command = ""
        self.result = ""            # last one-shot command, sent with sensing
        self.remote_task = None     # its label while that task runs
        self.seen = deque(maxlen=100)
        self.stream_session = None  # connection for which RBP5 switched streaming on
        self.remote_log = deque(maxlen=100)
        self.bad_count = 0
        self.bad_at = None
        self.link = MqttLink(self.root/"config"/"mqtt.json",self.mqtt_factory)

    def start_remote(self):
        self.link.start()
        if self.link.problem:
            self.note("원격 사용 불가 · "+self.link.problem)
        for fn in (self.remote_watch,self.remote_receive,self.remote_report,self.remote_camera):
            t = Thread(target=fn,daemon=True)
            self.workers.append(t)
            t.start()

    def close_remote(self):
        self.remote_on = False
        for _ in range(5):
            if not self.stop_failed:
                break
            self.brake()
        if not self.link.close():
            self.note("MQTT 종료 지연 · 새 명령은 받지 않음")

    def mark_stop(self,reason):
        self.last_stop = (reason,monotonic())

    def wheels_off(self):
        """Call with wheel_lock held. A failed stop is retried by remote_watch."""
        if self.stop_failed:
            # JetBot writes to the driver only when a motor value changes, so a
            # repeated stop() alone could be skipped. This rounds to zero output.
            self.robot.set_motors(.001,.001)
        self.stop_failed = True
        self.robot.stop()
        self.stop_failed = False
        self.remote_motion = self.remote_deadline = None

    # --- arbitration -----------------------------------------------------
    def remote_block(self):
        if self.done.is_set():
            return "패널 종료됨"
        if self.link.problem:
            return self.link.problem
        if self.busy:
            return "작업이 끝난 뒤 원격을 켜세요"
        return ""

    def set_remote(self,on):
        if on:
            with self.wheel_lock:
                why = self.remote_block()
                if not why:
                    self.remote_on = True
                    self.aligned = False
            self.status.value = "원격 켜기 불가 · "+why if why else "원격 조종 켜짐 · 화면의 이동과 작업 버튼 잠김"
            if why:
                self.remote_btn.value = False
            else:
                self.note(self.status.value)
        elif self.remote_on:
            # Flag first: begin() must refuse, or stop() must cancel what it started.
            self.remote_on = False
            self.stop("원격 조종 꺼짐 · 정지")
            self.note(self.status.value)
        self.controls()

    def full_stop(self):
        """On-screen stop. Remote goes off first so a retransmission cannot restart motion."""
        was = self.remote_on
        self.remote_on = False
        self.stop("정지 요청 · 원격 꺼짐" if was else "정지 요청")
        self.remote_btn.value = False

    # --- receiving -------------------------------------------------------
    def remote_receive(self):
        while not self.done.is_set():
            try:
                item = self.link.inbox.get(timeout=.05)
            except Empty:
                continue
            try:
                self.remote_message(*item)
            except Exception as exc:
                self.remote_log.append(("원격 처리 오류 · "+str(exc),None,{}))

    def remote_message(self,epoch,stamp,payload,retained=False):
        try:
            obj = parse(payload)
            cmd,seq = obj["cmd"],obj.get("seq")
            if retained and cmd!="stop":
                raise ValueError("retain 명령")
        except Exception as exc:
            self.bad_count += 1
            if self.bad_at is None or monotonic()-self.bad_at>=1:
                self.bad_at = monotonic()
                self.remote_log.append(("잘못된 원격 메시지 버림 · {} · {!r} · 누적 {}건".format(
                    str(exc)[:60],payload[:60],self.bad_count),None,{}))
            return
        if cmd=="stream":
            self.remote_stream(seq,obj,epoch,stamp)
            return
        if cmd not in DRIVES and cmd!="stop":
            self.remote_once(cmd,seq,obj,epoch,stamp)
            return
        label = "{} #{}".format(cmd,str(seq)[:12])
        if cmd=="stop":
            if self.task_keeps(seq):
                self.last_command = label+" · 무시: 작업 계속"
                self.remote_log.append(("관제 자동 정지(seq 0) 무시 · 작업 계속",None,{}))
                return
            self.last_command = label
            self.stop("원격 정지")
            return
        with self.wheel_lock:
            why = self.remote_refusal(epoch,stamp)
            if not why:
                changed = self.remote_motion!=cmd
                left,right = self.drive_command(DRIVES[cmd])
                self.aligned = False
                self.remote_motion = cmd
                self.remote_deadline = stamp+TIMEOUT
                try:
                    # Written every time: an internal brake() may have stopped the wheels.
                    self.robot.set_motors(left,right)
                except Exception:
                    self.remote_deadline = monotonic()
                    raise
        self.last_command = label+(" · 무시: "+why if why else "")
        if not why and changed:
            self.remote_log.append((None,"remote_drive",dict(cmd=cmd,seq=str(seq)[:12],left=left,right=right)))

    def task_keeps(self,seq):
        """seq 0 is sent by RBP5 itself (reconnect, last will), not by a button. By user
        decision it must not interrupt a task, wherever it was started; other stops do."""
        with self.wheel_lock:
            return type(seq) is int and seq==0 and self.busy

    # --- camera streaming: never touches the task, result or wheels -------
    def streaming(self):
        return self.link.connected and self.stream_session==self.link.session

    def remote_stream(self,seq,obj,epoch,stamp):
        ts = obj.get("ts")
        label = "#{} stream {}".format(str(seq)[:12],"on" if obj["on"] else "off")
        session = self.link.session     # read before the check: a disconnect then ends it
        why = ""
        if type(seq) is not int or not isinstance(ts,str) or not ts:
            why = "seq 또는 ts 없음"
        elif ("stream",seq,ts) in self.seen:
            why = "중복 수신"
        else:
            self.seen.append(("stream",seq,ts))
            if not obj["on"]:
                self.stream_session = None
            elif self.stale(epoch,stamp):
                why = "지난 명령"
            else:
                self.stream_session = session
        self.last_command = label+(" · 무시: "+why if why else "")
        self.remote_log.append(("원격 영상 "+self.last_command,None,{}))

    def remote_camera(self):
        sent = None
        failing = False
        while not self.done.wait(FRAME_GAP):
            try:
                if not self.streaming() or not self.fresh() or not self.link.frame_ready():
                    continue
                source,frame = self.camera_view(sent)
                if frame is None:
                    continue
                data = small_jpeg(frame)
                if self.streaming():
                    self.link.publish_frame(data)
                    sent = source
                failing = False
            except Exception as exc:
                if not failing:
                    failing = True
                    self.remote_log.append(("영상 송출 오류 · "+str(exc),None,{}))

    def camera_view(self,sent):
        """The detection view while it is recent, otherwise live. (source, None) if already sent."""
        stamp,view,item = self.rendered,self.view.value,self.latest
        if stamp and view and monotonic()-stamp<=DETECTION_AGE:
            source = "detection",stamp
            if source==sent:
                return source,None
            return source,cv2.imdecode(np.frombuffer(view,np.uint8),cv2.IMREAD_COLOR)
        if item is None or ("live",item[0])==sent:
            return sent,None
        return ("live",item[0]),undistort_frame(item[1]) if self.correct.value else item[1]

    # --- one-shot commands (rbp5-gui-handoff.md) -------------------------
    def remote_once(self,cmd,seq,obj,epoch,stamp):
        ts = obj.get("ts")
        label = "#{} {}".format(str(seq)[:12],cmd)
        if type(seq) is not int or not isinstance(ts,str) or not ts:
            why = "seq 또는 ts 없음"    # a repeated delivery could not be recognised
        else:
            if (cmd,seq,ts) in self.seen:
                self.remote_log.append((label+" 중복 수신 · 무시",None,{}))
                return
            self.seen.append((cmd,seq,ts))
            if cmd=="answer":
                label += " "+str(obj.get("choice"))[:12]
                why = self.remote_answer(obj,epoch,stamp)
                if not why:
                    self.result = label+" 완료"
            else:
                if cmd=="arm":
                    label += " "+str(obj.get("action"))[:12]
                why = self.remote_begin(cmd,label,obj,epoch,stamp)
        if why:
            self.result = label+" 거절: "+why
        self.last_command = label+(" · 거절: "+why if why else "")
        self.remote_log.append(("원격 명령 "+self.last_command,None,{}))

    def remote_begin(self,cmd,label,obj,epoch,stamp):
        key = cmd
        plan = prepare = None
        if cmd=="arm":
            key = obj.get("action")
            if key not in ARM:
                return "action 확인"
        elif cmd=="go":
            color = obj.get("color")
            if color not in [c for _,c in self.station.options]:
                return "color 확인"
            def prepare():
                self.station.value = color
                if "오류" in self.station_message.value:
                    raise ValueError(self.station_message.value)
        elif cmd=="workflow":
            steps = obj.get("steps")
            if not isinstance(steps,list) or not 0<len(steps)<=50:
                return "steps 확인"
            plan = []
            for step in steps:
                if not isinstance(step,list) or not step or len(step)!=(2 if step[0]=="go" else 1):
                    return "{}단계 형식 확인".format(len(plan)+1)
                plan.append((step[0],step[1] if step[0]=="go" else None))
            def prepare():
                self.plan = plan
                self.draw_plan(0)
        def check():
            if self.stop_failed:
                return "바퀴 정지 실패"
            if self.remote_motion:
                return "방향 이동 중"
            if self.stale(epoch,stamp):
                return "지난 명령"
            return self.task_block(key,plan)
        return self.begin(key,label,check,prepare)

    def stale(self,epoch,stamp):
        return epoch!=self.link.epoch or monotonic()-stamp>=FRESH

    def remote_answer(self,obj,epoch,stamp):
        choice,number = obj.get("choice"),obj.get("prompt_id")
        if type(number) is not int:
            return "prompt_id 확인"
        # Every other answer may move the robot, so it needs the same permission as a task.
        if choice!="cancel":
            if not self.remote_on:
                return "원격 꺼짐 · 취소만 가능"
            if self.stale(epoch,stamp):
                return "지난 명령"
        return self.decide(choice,number)

    def task_result(self,key,outcome):
        status = self.status.value
        if self.cancel.is_set():
            return " 중단: "+self.last_stop[0]
        if outcome!="ok":
            return " 중단: "+status.replace("중단 · ","",1)
        if key=="read":
            return " 완료 · "+", ".join("ID {} {}".format(i,x.value) for i,x in sorted(self.current.items()))
        return " 완료"+("" if status.startswith("완료") else " · "+status)

    def prompt_fields(self):
        q = self.question
        if q is None or q["event"].is_set():
            return {"prompt":"","prompt_id":0,"prompt_choices":""}
        return {"prompt":q["message"],"prompt_id":q["id"],
                "prompt_choices":",".join(c for c in q["choices"] if self.remote_on or c=="cancel")}

    def remote_refusal(self,epoch,stamp):
        if not self.remote_on:
            return "원격 꺼짐"
        if self.busy or self.done.is_set():
            return "작업 중 또는 종료됨"
        if self.stop_failed:
            return "바퀴 정지 실패"
        if epoch!=self.link.epoch or monotonic()-stamp>=TIMEOUT:
            return "지난 명령"
        return ""

    # --- watchdog: no files, widgets or network here ---------------------
    def remote_watch(self):
        failing = False
        while not self.done.wait(.01):
            lost = self.link.lost.is_set()
            deadline = self.remote_deadline
            if not lost and not self.stop_failed and (deadline is None or monotonic()<deadline):
                continue
            reason = None
            if lost:
                self.link.lost.clear()
            try:
                with self.wheel_lock:
                    if lost and self.busy:
                        # Tasks do not depend on the connection, wherever they were started.
                        self.remote_log.append((self.link.lost_reason+" · 작업 계속",None,{}))
                    elif lost:
                        self.cancel.set()
                        self.aligned = False
                        reason = self.link.lost_reason
                    if self.remote_deadline is not None and monotonic()>=self.remote_deadline:
                        reason = reason or "원격 명령 {:.0f} ms 없음".format(TIMEOUT*1000)
                    if reason or self.stop_failed:
                        self.wheels_off()
                failing = False
                if reason:
                    self.mark_stop(reason)
                    self.remote_log.append((reason+" · 정지","remote_stop",dict(reason=reason)))
            except Exception as exc:
                self.cancel.set()
                if not failing:
                    failing = True
                    self.mark_stop("바퀴 정지 실패")
                    self.remote_log.append(("바퀴 정지 실패 · 전원 확인 "+str(exc),"remote_stop",dict(reason=str(exc))))

    # --- screen, log and sensing -----------------------------------------
    def remote_report(self):
        following = monotonic()
        shown = None
        while not self.done.wait(.1):
            try:
                while self.remote_log:
                    message,event,fields = self.remote_log.popleft()
                    if event:
                        self.trace(event,**fields)
                    if message:
                        self.note(message)
                        if event:
                            self.status.value = message
                            self.controls()
                moving = self.remote_motion
                if moving!=shown:
                    shown = moving
                    if moving:
                        self.status.value = "원격 조종 · "+LABELS[moving]
                    self.motion.value = ("원격 {} · L {:+.2f} / R {:+.2f}".format(LABELS[moving],*self.drive_command(DRIVES[moving]))
                                         if moving else "원격 이동 정지")
                self.draw_remote()
                now = monotonic()
                if now>=following:
                    following = max(following+SENSING,now+SENSING*.5)
                    self.link.publish("sensing",self.sensing())
            except Exception as exc:
                self.remote_info.value = "원격 상태 오류 · "+escape(str(exc))

    def draw_remote(self):
        link = self.link
        if link.problem:
            text = "<b style='color:#b3261e'>원격 사용 불가</b>　"+escape(link.problem)
        else:
            color = "#18794e" if link.connected else "#b3261e"
            text = "<b style='color:{}'>MQTT {}</b>　{}:{} · {}".format(
                color,escape(link.state),escape(link.host),link.port,escape(link.agv_id))
            if self.streaming():
                text += " · 영상 송출 켜짐"
            if self.last_command:
                text += "　|　최근 "+escape(self.last_command)
        if self.remote_info.value!=text:
            self.remote_info.value = text

    def wheel_power(self):
        try:
            return tuple(round(float(m.value),3) for m in (self.robot.left_motor,self.robot.right_motor))
        except (AttributeError,TypeError):
            return None,None

    def task_text(self):
        key = self.command
        if not self.busy or key is None:
            return "원격 조종" if self.remote_on else "대기"
        if key=="workflow":
            return self.flow_status.value
        if key.startswith(("jog","goal")):
            return "ID {} 이동".format(key[-1])
        return self.buttons[key].description

    def sensing(self):
        left,right = self.wheel_power()
        if left is None:
            state = self.remote_motion or ("unknown" if self.busy else "stop")
        elif max(abs(left),abs(right))<.01:
            state = "stop"
        elif self.remote_motion:
            state = self.remote_motion
        elif left*right<0:
            state = "left" if left<right else "right"
        else:
            state = "forward" if left+right>0 else "backward"
        data = {"state":state,"mode":"auto" if self.busy else "remote" if self.remote_on else "idle",
                "task":self.task_text(),"carrying":bool(self.carrying),
                "left_power":left,"right_power":right,
                "camera_fps":round(self.receive_fps,1),"last_stop":self.last_stop[0],"result":self.result,
                "stream":self.streaming()}
        data.update(self.prompt_fields())
        return {"ts":datetime.now().astimezone().isoformat(timespec="seconds"),"data":data}
