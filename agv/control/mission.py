import json
import shutil
import traceback
from control.feedback import Feedback
from control.telemetry import Recorder
from datetime import datetime
from threading import Thread, Event, Lock
from time import monotonic
from hardware.arm import Arm, IDS
from hardware.motor import Motor, DIRECTIONS
from hardware.camera import CameraService
from control.alignment import Alignment
from control.pick_place import PickPlace
from control.line_follow import LineFollow, RouteState, JunctionIntent
from control.remote import Remote


class Mission(Feedback, Arm, Motor, CameraService, Alignment, PickPlace, LineFollow, Remote):
    def setup(self, root, camera, robot, servo):
        self.root = root
        (root/"logs").mkdir(exist_ok=True)
        def locate(name):
            options = [root/name, root/"config"/name, root.parent/name, root.parent/"config"/name]
            bundled = root/"config"/"v4"/name
            if name=="jetank_pose_manual.json" and bundled.is_file():
                options.append(bundled)
            return next((x for x in options if x.is_file()), options[1])
        self.locate = locate
        self.POSE_FILE = locate("jetank_pose_manual.json")
        self.REF_PATH = locate("eraser_pick_reference.json")
        self.robot, self.TTLServo = robot, servo
        self.done, self.cancel = Event(), Event()
        self.wheel_lock, self.inference, self.manual = Lock(), Lock(), Lock()
        self.init_camera(camera)
        self.init_remote()
        self.recovering = False
        self.uses_model = False
        self.busy = self.aligned = self.placed = self.carrying = False
        self.target = self.saved_pose = self.pending_pose = None
        self.pending = []
        self.recording = True
        self.protected = False
        self.events = []
        self.track_mode = True
        self.telemetry = Recorder(root)
        self.init_feedback()
        self.reload_files()
        self.closing = Lock()
        self.workers = []
        for fn in (self.stream, self.monitor, self.preview):
            t = Thread(target=fn,daemon=True)
            self.workers.append(t)
            t.start()
        self.start_remote()
        self.controls()

    def note(self, msg):
        line = datetime.now().strftime("%H:%M:%S") + "  " + msg
        self.events = ([line]+self.events)[:60]
        self.history.value = "\n".join(self.events)
        try:
            with (self.root/"logs"/"events.log").open("a",encoding="utf8") as f:
                f.write(line+"\n")
        except OSError:
            self.status.value = "로그 파일 쓰기 실패"

    def reload_files(self):
        self.POSE_FILE = self.locate("jetank_pose_manual.json")
        self.REF_PATH = self.locate("eraser_pick_reference.json")
        self.aligned = self.placed = False
        try:
            self.target,self.saved_pose,self.pending,self.pending_pose = self.read_ref()
            self.recording = self.target is None or bool(self.pending)
            self.protected = False
        except Exception as exc:
            self.protected = True
            self.target = None
            self.note("기준 파일 오류 · "+str(exc))
        try:
            p = self.load_pose()
            self.note("팔 자세 읽음 · "+str(p))
            if self.target is not None and p != self.saved_pose:
                self.note("기준과 자세 차이 있음 · 실행 시 허용 범위 확인")
        except Exception as exc:
            self.note("팔 자세 확인 · "+str(exc))
        self.status.value = "파일·기록 탭에서 JSON 경로를 확인하세요" if "팔 자세 읽음" in self.events[0] else self.events[0]
        self.controls()

    def backup(self, path):
        if path.exists():
            shutil.copy2(str(path), str(self.root/"logs"/(datetime.now().strftime("%Y%m%d_%H%M%S_%f_")+path.name)))

    def save_arm(self, name):
        path = self.POSE_FILE
        obj = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        section = "grip" if name in ("open","close") else "poses"
        values = self.snapshot()
        obj.setdefault(section,{})[name] = values
        self.guard()
        self.backup(path)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
        tmp.replace(path)
        self.status.value = "저장 완료 · {} {}".format(name,values)
        self.confirm.value = False

    def check_goal(self,i,goal):
        lo, hi = self.limits[i].value
        if not lo <= goal <= hi:
            raise ValueError("ID {} 목표 {} · 허용 범위 {}~{}".format(i,goal,lo,hi))

    def guard(self):
        if self.cancel.is_set() or self.done.is_set():
            raise InterruptedError("작업 취소")
        if self.needs_video and not self.fresh():
            raise RuntimeError("카메라 갱신 중단 · 재시작 필요")

    def drive(self, left, right):
        with self.wheel_lock:
            self.guard()
            if not self.fresh() or max(abs(left),abs(right)) > .56:
                raise RuntimeError("영상 또는 출력 확인")
            self.robot.set_motors(left,right)

    def brake(self):
        try:
            with self.wheel_lock:
                self.wheels_off()
        except Exception as exc:
            self.cancel.set()
            self.mark_stop("바퀴 정지 실패")
            self.status.value = "바퀴 정지 실패 · 전원 확인 "+str(exc)
            self.note(self.status.value)

    def stop(self, reason="정지 요청"):
        self.cancel.set()
        self.aligned = False
        self.status.value = reason
        self.mark_stop(reason)
        self.brake()
        self.trace("stop",reason=reason)
        self.controls()

    def preview(self):
        while not self.done.wait(.06):
            mode = self.mode.value
            if self.uses_model or mode=="off" or not self.fresh() or self.pause.value:
                continue
            with self.inference:
                if self.uses_model or not self.fresh():
                    continue
                try:
                    if mode=="track":
                        self.infer_stamp, frame = self.latest
                        self.track_scene(frame,RouteState(),JunctionIntent(),0,None)
                    else:
                        self.observe(monotonic(),False)
                except Exception as exc:
                    self.info.value = "추론 오류 · "+str(exc)
                    self.done.wait(.3)

    def start(self,key):
        if not self.buttons[key].disabled:
            self.begin(key)

    def begin(self,key,remote=None,check=None,prepare=None):
        """Claim the single task slot and run key. Returns the refusal reason or ''.
        remote is the label of an RBP5 command; the screen passes nothing."""
        with self.wheel_lock:
            if self.busy:
                return "다른 작업 진행 중"
            # Clear before the checks: a stop, remote-off, camera change or shutdown
            # arriving during them then either fails a check or cancels this task.
            self.cancel.clear()
            if self.done.is_set():
                return "패널 종료됨"
            if self.changing:
                return "카메라 전환 중"
            if self.remote_on!=bool(remote):
                return "원격 조종 중" if self.remote_on else "원격 꺼짐"
            why = check() if check else ""
            if why:
                return why
            self.busy = True
        try:
            if prepare:
                prepare()
            if key=="workflow":
                self.active_plan = tuple(self.plan)
            self.needs_video = key in self.video_keys
            if self.needs_video:
                self.pause.value = False
            self.uses_model = key in ("go","workflow","ready","align","lift","pickup","reload","reset")
            self.SPEED = self.speed.value
            self.approved = {}
            self.recovery_counts = {}
            self.command = key
            self.task_id = datetime.now().strftime("%H%M%S_%f")
            self.started_task = monotonic()
            self.remote_task = remote
            if remote:
                self.result = remote+" 실행 중"
            self.controls()
            self.task = Thread(target=self.run,args=(key,),daemon=True)
            self.task.start()
        except Exception as exc:
            self.command = self.task_id = self.remote_task = None
            self.uses_model = self.busy = False
            self.controls()
            if remote:
                return str(exc)
            raise
        return ""

    def run(self,key):
        self.status.value = "실행 · "+self.buttons[key].description
        self.note(self.status.value+" ["+key+"]")
        self.trace("start",speed=self.SPEED,cruise_pct=self.cruise.value,tolerance=self.servo_tol.value,
                   retries=self.retries.value,xy_px=self.xy_tol.value,size_pct=self.size_tol.value,
                   station=self.station.value,stop_y=self.stop_y.value,min_area=self.min_size.value,
                   pose_path=str(self.POSE_FILE),reference_path=str(self.REF_PATH))
        outcome = "ok"
        try:
            with (self.inference if self.uses_model else self.manual):
                self.guard()
                self.perform(key)
                self.guard()
                if key.startswith(("jog","goal","save")) or key in ("up","down","open","close","read","lift","pickup","release","place_hold","place_release","place","prepare","ready"):
                    values = self.snapshot()
                    self.trace("positions",actual=values)
                    for i in IDS:
                        self.current[i].value = str(values[str(i)])
        except Exception as exc:
            self.aligned = False
            if key=="workflow":
                self.flow_status.value = "작업 중단 · "+str(exc)
            outcome = "cancelled" if isinstance(exc,InterruptedError) else "error"
            self.trace("failure",error=str(exc),stack=traceback.format_exc())
            self.status.value = "중단 · "+str(exc)
        finally:
            self.brake()
            if self.last_stop[1]<self.started_task:
                self.mark_stop(self.status.value)
            self.trace("finish",outcome=outcome if not self.cancel.is_set() else "stopped",status=self.status.value)
            if self.remote_task:
                self.result = self.remote_task+self.task_result(key,outcome)
            self.command = self.task_id = self.remote_task = None
            self.note(self.status.value)
            self.update_log_status()
            self.uses_model = False
            self.busy = False
            self.controls()

    def servo_home(self):
        targets = {1:512, 2:512, 3:512, 4:512, 5:700}
        self.guard()
        for i,goal in targets.items():
            self.check_goal(i,goal)
        before = self.snapshot()
        self.trace("servo_home_start",initial=before,targets=targets)
        if self.carrying:
            self.ask("집게가 512로 움직이면 짐이 떨어질 수 있습니다. 짐이 없는지 확인 후 초기화하세요.",False)
        self.guard()
        self.placed = False
        self.confirm.value = False
        self.move_arm(targets)
        for i in (5,4):
            self.move(i,targets[i])
        for i in targets:
            self.goals[i].value = str(targets[i])
        self.guard()
        actual = self.snapshot()
        for i in targets:
            self.current[i].value = str(actual[str(i)])
        self.trace("servo_home_positions",actual=actual,targets=targets)
        self.guard()
        self.carrying = False
        deviations = [str(i) for i in targets if abs(actual[str(i)]-targets[i])>self.tolerance(i)]
        self.status.value = ("초기화 후 오차 확인 · ID "+", ".join(deviations) if deviations
                             else "서보 초기화 완료 · 실측 "+", ".join(str(actual[str(i)]) for i in targets))

    def plan_problem(self,steps):
        if not steps:
            return "단계를 추가하세요."
        loaded = self.carrying
        for n,(action,color) in enumerate(steps,1):
            prefix = "{}단계 · ".format(n)
            if action=="go":
                if color not in dict(self.station.options).values():
                    return prefix+"목적지 색상을 확인하세요."
            elif action in ("align","pickup"):
                if loaded:
                    return prefix+"이미 짐이 있습니다. 놓기를 먼저 넣으세요."
                if self.target is None or self.recording or self.protected:
                    return prefix+"정렬·기준 탭에서 집기 기준을 등록하세요."
                loaded = action=="pickup"
            elif action=="release":
                if not loaded:
                    return prefix+"짐이 없습니다. 집기를 먼저 넣으세요."
                loaded = False
            else:
                return prefix+"알 수 없는 작업입니다."
        return ""

    def run_plan(self):
        steps = self.active_plan
        issue = self.plan_problem(steps)
        if issue:
            raise ValueError(issue)
        self.placed = self.aligned = False
        original = (self.station.value,self.entry_ms.value,self.entry_power.value,self.continuous.value)
        self.continuous.value = True
        try:
            for n,(action,color) in enumerate(steps,1):
                self.guard()
                self.flow_status.value = "{}/{} · {} 실행 중".format(n,len(steps),self.step_name((action,color)))
                self.flow_list.index = n-1
                self.flow_bar.value = n-1
                self.recovery_counts.clear()
                self.approved.clear()
                if action=="go":
                    self.station.value = color
                    self.load_station()
                    if "오류" in self.station_message.value:
                        raise RuntimeError(self.station_message.value)
                if action in ("align","pickup") and self.carrying:
                    raise RuntimeError("이미 적재 중입니다.")
                if action=="release" and not self.carrying:
                    raise RuntimeError("적재 상태를 확인하세요.")
                key = "lift" if action=="pickup" and self.aligned else action
                fields = dict(step=n,total=len(steps),action=action,color=color,operation=key)
                self.trace("workflow_step",**fields)
                self.telemetry.put(self.task_id,"workflow_step",**fields)
                self.note(self.flow_status.value)
                self.perform(key)
                self.brake()
                self.guard()
                if action=="align" and not self.aligned:
                    raise RuntimeError("지우개 정렬 미완료")
                if action=="pickup" and not self.carrying:
                    raise RuntimeError("집기 동작 미완료")
                if action=="release" and self.carrying:
                    raise RuntimeError("놓기 동작 미완료")
                self.flow_bar.value = n
                self.telemetry.put(self.task_id,"workflow_step_done",**fields)
                self.trace("workflow_step_done",**fields)
            self.flow_status.value = "전체 {}단계 완료 · 정지".format(len(steps))
            self.status.value = self.flow_status.value
        finally:
            self.brake()
            self.station.value,self.entry_ms.value,self.entry_power.value,self.continuous.value = original

    def perform(self,key):
        allowed = self.aligned
        if key not in ("read","lift"):
            self.aligned = False
        if key=="workflow":
            return self.run_plan()
        if key=="servo_home":
            return self.servo_home()
        if key in ("store_entry","entry_test","nudge_f","nudge_b"):
            return self.station_command(key)
        if key in DIRECTIONS:
            self.pulse(key,self.fine_ms.value/1000.)
        elif key=="turntest":
            if self.arrival_turn.value=="none":
                raise ValueError("도착 회전 방향을 선택하세요")
            self.pulse(self.arrival_turn.value,self.turn_ms.value/1000.)
        elif key.startswith(("jog","goal")):
            i = int(key[-1])
            goal = int(self.goals[i].value) if key.startswith("goal") else self.read_position(i)+self.step.value*(1 if "+" in key else -1)
            self.check_goal(i,goal)
            if i==4:
                self.carrying = True
            self.move(i,goal)
        elif key.startswith("save"):
            if not self.confirm.value:
                raise ValueError("저장 허용 체크 필요")
            return self.save_arm(key[4:])
        elif key=="read":
            self.status.value = "현재 위치 읽음"
            return
        elif key=="reload":
            return self.reload_files()
        elif key=="reset":
            self.write_ref(self.target,self.saved_pose,[],None)
            self.pending,self.pending_pose,self.recording,self.placed = [],None,True,False
            self.status.value = "초기 배치 후 기준을 5회 등록하세요"
            return
        else:
            p = self.load_pose()
            self.trace("pose",goals=p)
            if key in ("go","prepare","place","align","pickup","ready","lift"):
                while True:
                    try:
                        self.trace("initial_positions",actual=self.snapshot())
                        break
                    except RuntimeError as exc:
                        self.guard()
                        self.recover("initial_read",str(exc),0)
            if key=="up":
                self.standby(p)
            elif key=="down":
                self.set_pose(p,key)
            elif key=="open":
                self.move(4,p["opened"])
                self.carrying = False
            elif key=="close":
                self.carrying = True
                if abs(self.read_position(4)-p["closed"])>8:
                    self.grasp_close(p)
                else:
                    self.move(4,p["closed"])
            elif key=="go":
                self.mode.value = "track"
                self.follow_track(self.standby_pose(p))
                if not self.carrying:
                    self.mode.value = "eraser"
                return
            elif key in ("release","place_hold","place_release"):
                return self.release(p,key)
            else:
                self.mode.value = "eraser"
                if key in ("place","prepare"):
                    self.prepare(p,key=="place")
                    self.placed = key=="place"
                elif key=="ready":
                    self.placed = False
                    self.calibrate(p)
                    self.recording = bool(self.pending)
                    return
                elif self.target is None:
                    raise RuntimeError("집기 기준 등록 필요")
                elif key in ("align","pickup","lift"):
                    self.aligned = False
                    self.compare_reference(p,self.saved_pose)
                    if key!="lift":
                        self.align(p)
                    elif not allowed:
                        raise RuntimeError("정렬을 먼저 실행하세요")
                    self.guard()
                    if key=="align":
                        self.aligned = True
                        self.status.value = "정렬 완료 · 지우개 들기 가능"
                        return
                    return self.lift(p)
        self.status.value = "완료 · "+self.buttons[key].description

    def shutdown(self):
        with self.closing:
            try:
                self._shutdown()
            finally:
                self.telemetry.close()

    def _shutdown(self):
        self.done.set()
        self.stop("패널 종료")
        self.close_remote()
        if not self.lifecycle.acquire(timeout=3):
            raise RuntimeError("카메라 종료 대기 중")
        self.online = False
        self.epoch += 1
        self.switch("off")
        for t in self.workers+[getattr(self,"task",None)]:
            if t and t.is_alive():
                t.join(4)
                if t.is_alive():
                    raise RuntimeError("이전 작업 종료 대기 중")
