"""Continuous steering. The model worker publishes only the latest route hint."""
from threading import Event,Thread
from time import monotonic
from hardware.continuous import DriveLease
from vision.fast_line import fast_path
from vision.flow import ImageSpeed
from control.steering import Steering
from control.station import Station
from control.patrol import Patrol


class Stream:
    def __init__(self,app):
        self.app = app
        self.end = Event()
        self.result = self.error = self.previous = None
        self.thread = Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        from control.line_follow import RouteState,JunctionIntent
        a = self.app
        route,junction = RouteState(),JunctionIntent()
        count = 0
        last = -1
        try:
            while not self.end.is_set() and not a.cancel.is_set():
                item = a.latest
                if not item or item[0]<=last:
                    self.end.wait(.008)
                    continue
                last,frame = item
                a.infer_stamp = last
                a.marker_area = 0.
                a.visible_stations = ()
                path,close,cy = a.track_scene(frame,route,junction,count,self.previous)
                self.result = (last,path,close,cy,monotonic()-last,a.marker_area,a.visible_stations)
                count += 1
        except Exception as exc:
            self.error = exc

    def close(self):
        self.end.set()
        self.thread.join(4)
        if self.thread.is_alive():
            self.app.cancel.set()
            raise RuntimeError("추론 응답 없음 · 커널 재시작 필요")


def follow(a):
    patrol = Patrol(a)
    deadline = float("inf") if patrol.enabled else monotonic()+120
    while True:
        a.guard()
        result = segment(a,deadline,patrol)
        if result is None:
            return
        code,message,tries,manual = result
        if code=="line_lost":
            if patrol.search():
                continue
            if patrol.enabled:
                raise RuntimeError("탐색 한도 도달 · 라인 위에 놓고 자율주행을 다시 누르세요")
            tries = 0
        if patrol.enabled and a.recovery_counts.get(code,0)>=tries:
            raise RuntimeError(message+" · 복구 한도 도달")
        a.recover(code,message,tries,manual)
        if code=="track_budget":
            patrol = Patrol(a)
            deadline = float("inf") if patrol.enabled else monotonic()+120


def segment(a,deadline,patrol):
    from control.line_follow import trace_tape
    motor = DriveLease(a)
    stream = None
    ctrl = Steering()
    flow = ImageSpeed()
    turn_until = -1.
    station = Station(a.stop_y.value,a.entry_ms.value)
    started = rate_start = last_ui = monotonic()
    last_frame = last_control = -1
    count0 = a.count
    hz = fps = 0.
    misses = 0
    running = False
    speed = min(.55,a.drive_power.value*a.cruise.value/100.)
    target = a.station.value
    def record(state,left=0.,right=0.,reason=None,**metrics):
        avg = (left+right)*.5
        # A single straight-line calibration is a rough estimate only.
        ref = a.ref_speed.value
        est = round(ref/100.*avg/.36,4) if ref>0 and abs(left-right)<.08 and avg>0 else None
        a.telemetry.put(a.task_id,"motion",state=state,left_power=round(left,4),right_power=round(right,4),
                        elapsed_ms=round(1000*(monotonic()-a.started_task)),target_color=target,
                        measured_speed_mps=None,estimated_speed_mps=est,calibration_cm_s_at_036=ref,
                        stop_reason=reason,camera_fps=round(fps,2),control_hz=round(hz,2),
                        carrying=a.carrying,**dict(metrics,**patrol.fields()))
    def halt(reason):
        nonlocal running,ctrl,last_control,flow
        if running:
            motor.halt()
            running = False
            record("stop",reason=reason)
            ctrl = Steering()
            flow = ImageSpeed()
            last_control = -1

    reason = "cancel_or_error"
    try:
        stream = Stream(a)
        a.status.value = "연속 주행 · 경로 확인 중"
        while True:
            a.guard()
            now = monotonic()
            if stream.error is not None:
                raise stream.error
            if now>deadline:
                reason = "track_budget"
                return reason,"주행 120초 · 목표와 경로 확인",0,True
            if station.complete(now):
                if not running or not a.latest or now-a.latest[0]>.15:
                    raise RuntimeError("발판 진입 중 영상 중단 · 실제 위치 확인")
                reason = "arrived"
                halt(reason)
                return None
            item = a.latest
            if not item or now-item[0]>.15:
                halt("stale_frame")
                if station.end is not None:
                    raise RuntimeError("진입 중 영상 지연 · 정차 위치 확인")
                a.cancel.wait(.01)
                continue
            result = stream.result
            if not result:
                if now-started>3:
                    reason = "track_lag"
                    return reason,"첫 추론 대기 시간 초과",1,False
                a.cancel.wait(.01)
                continue
            stamp,hint,close,cy,latency,area,visible = result
            if now-stamp>1.35 or latency>1.2:
                halt("track_lag")
                if station.end is not None:
                    raise RuntimeError("발판 진입 중 인식 지연 · 실제 정차 위치 확인")
                if now-stamp>2. or latency>1.2:
                    reason = "track_lag"
                    return reason,"경로 추론 지연 · 다시 인식합니다",2,False
                a.cancel.wait(.01)
                continue
            patrol.markers(stamp,visible)
            if not patrol.enabled:
                if station.end is None and stamp>station.last:
                    if stamp<=turn_until or not cy:
                        station.near = False
                        close,cy = False,0
                    station.observe(stamp,close,cy,now)
            if station.state=="confirm":
                a.status.value = "감속 · 발판 확인 {}/3".format(station.hits)
                if not running:
                    a.cancel.wait(.01)
                    continue
            if station.state=="entry" and station.seconds==0:
                reason = "arrived"
                return None
            captured,frame = item
            if captured==last_frame or (last_control>=0 and now-last_control<.022):
                a.cancel.wait(.005)
                continue
            last_frame = captured
            path = fast_path(frame,hint,stream.previous,trace_tape)
            if not path:
                halt("line_lost")
                if station.state=="entry" and station.end is None:
                    reason = "entry_no_line"
                    raise RuntimeError("발판 확인 후 라인 미검출 · 진입 시험으로 실제 위치 확인")
                misses += 1
                if station.end is not None:
                    raise RuntimeError("발판 진입 중 라인 소실 · 남은 거리 확인 후 수동 조정")
                if misses>=6:
                    reason = "line_lost"
                    return reason,"최신 영상에서 라인 미검출 · 위치 확인",1,True
                stream.previous = None
                continue
            misses = 0
            stream.previous = path[0][0]
            a.recovery_counts.pop("line_lost",None)
            a.recovery_counts.pop("track_lag",None)
            now = monotonic()
            cap = None
            if station.state=="entry":
                station.start_entry(now)
                cap = a.entry_power.value
            elif station.state=="confirm":
                cap = min(speed,.18)
            elif station.near:
                cap = min(speed,.28)
            elif now-stamp>.65:
                cap = min(speed,.30)
            cautious = now<patrol.cautious_until
            if cautious:
                cap = min(cap or speed,.24)
            left,right,m = ctrl.step(path,now,speed,a.kp.value*(.8 if cautious else 1.),a.kd.value,cap,a.reverse_turn.value)
            if abs(m["steering"])>.33 and station.end is None:
                turn_until = now+.12
                station.hits = 0
            patrol.remember(now,m)
            if last_control>=0:
                instant = 1/max(.001,now-last_control)
                hz = instant if hz==0 else .8*hz+.2*instant
            last_control = now
            if now-rate_start>=.5:
                fps = (a.count-count0)/(now-rate_start)
                rate_start,count0 = now,a.count
            flow_y = flow.update(frame,captured)
            motor.send(left,right,captured)
            running = True
            record(station.state,left,right,image_dy_px_s=flow_y,frame_age_ms=round(1000*(now-captured)),
                   inference_ms=round(1000*latency),route_age_ms=round(1000*(now-stamp)),
                   marker_y=int(cy),marker_area_pct=round(float(area),3),**m)
            if now-last_ui>.2:
                last_ui = now
                a.status.value = {"cruise":"연속 주행","confirm":"발판 확인 {}/3".format(station.hits),"approach":"발판 접근","entry":"발판 진입"}[station.state]+" · "+a.station.label
                if patrol.enabled:
                    a.status.value = "자율주행 · {}바퀴 · 기준 {}".format(patrol.laps,a.station.label)
                a.motion.value = "L {:.2f}  R {:.2f} · {:.1f} Hz · 중심 오차 {:+.0f}px".format(left,right,hz,m["line_error_px"])
                a.update_log_status()
            if station.end is not None:
                a.cancel.wait(min(.005,max(0,station.end-monotonic())))
    finally:
        try:
            motor.close()
        finally:
            record("stop",reason="watchdog" if motor.tripped else reason)
            if station.end is not None:
                patrol.event("entry_end",entry_duration=round(monotonic()-station.end+station.seconds,3),
                             requested_ms=a.entry_ms.value,reason=reason)
            a.motion.value = "정지 · "+reason
            if stream:
                stream.close()
