import cv2
import numpy as np
from time import monotonic, sleep
from vision.eraser_detect import detect, eraser_outline
from vision.calibration import undistort_frame
def measure(box):
    a,b,c,d = box
    return np.array([(a+c)/2.0,d,c-a,d-b],dtype=float)

def classify(point, goal, xy=4, size=.20):
    dx,dy = point[:2]-goal[:2]
    if abs(dx)>xy:
        return "right" if dx>0 else "left"
    if abs(dy)>xy:
        return "back" if dy>0 else "forward"
    ratio = point[2:]/goal[2:]
    error = np.abs(ratio-1)
    # A tilted eraser can change one box dimension while the contact point stays put.
    if np.any(error>size):
        if (min(error)>size or max(error)>min(.45,size+.20)
                or not .60<=float(np.prod(ratio))<=1.50):
            return "size"
    return "inside"



MAX_ERASER_SIDE = 110  # pixels in the corrected 300 x 300 image

class Alignment:
    def position_state(self,point):
        return classify(point,self.target,self.xy_tol.value,self.size_tol.value/100.)


    def draw_target(self, frame, boxes, point, outline=None):
        corrected = undistort_frame(frame)
        for idx,box in reversed(list(enumerate(boxes))):
            a,b,c,d = map(int,box[:4])
            color = (255,180,40) if idx==0 else (170,170,170)
            cv2.rectangle(corrected,(a,b),(c,d),color,2 if idx==0 else 1)
            if len(box)>4:
                cv2.putText(corrected,"Y "+"{:.0%}".format(box[4]),
                            (max(0,a),max(12,b-4)),cv2.FONT_HERSHEY_SIMPLEX,.4,color,1)
        if outline is not None:
            poly,angle,_ = outline
            cv2.polylines(corrected,[poly],True,(0,255,0),2)
            cv2.putText(corrected,"Tilt {:+.1f} deg".format(angle),(5,292),0,.45,(255,255,0),1)
        if self.target is not None:
            x,y,w,h = self.target
            good = self.grip_fits(point,outline[1] if outline is not None else None)
            color = (0,235,0) if good else (0,210,255)
            cv2.rectangle(corrected,(int(x-w/2),int(y-h)),(int(x+w/2),int(y)),color,1)
            cv2.rectangle(corrected,(int(x-self.xy_tol.value),int(y-self.xy_tol.value)),(int(x+self.xy_tol.value),int(y+self.xy_tol.value)),color,1)
        if point is not None:
            cv2.circle(corrected,(int(point[0]),int(point[1])),2,(255,60,255),-1)
        self.render(corrected, self.infer_stamp)

    def observe(self,after,active=True):
        while True:
            value = self._observe_once(after,active)
            if not active or not isinstance(value,str):
                if active:
                    self.recovery_counts.pop("detection_retry",None)
                return value
            self.recover("detection_retry",value,2)
            after = monotonic()

    def _observe_once(self, after, active=True):
        end = monotonic()+2
        while True:
            if active:
                self.guard()
            with self.lock:
                item = self.latest
            if item is not None and item[0]>after:
                break
            if monotonic()>end:
                raise RuntimeError("카메라 갱신 중단")
            sleep(0.02)
        stamp,frame = item
        self.infer_stamp = stamp
        def infer():
            boxes = sorted(detect(frame),key=lambda x:x[4] if len(x)>4 else 0,reverse=True)
            return [b for b in boxes if max(b[2]-b[0],b[3]-b[1])<=MAX_ERASER_SIDE]
        if not active and self.mode.value!="eraser":
            return None
        boxes = infer()
        confidence = float(boxes[0][4]) if boxes and len(boxes[0])>4 else None
        outline = None
        if boxes and self.angle_enabled.value:
            outline = eraser_outline(undistort_frame(frame),boxes[0])
        point = measure(boxes[0][:4]) if boxes else None
        if outline is not None:
            point = outline[2]
        source = "outline" if outline is not None else "box" if boxes else "missing"
        tilt = None if outline is None else outline[1]
        if active:
            self.active_tilt = tilt
        self.draw_target(frame,boxes,point,outline)
        self.info.value = "지우개 {}개 · {} · {:.2f}초".format(len(boxes),
            {"outline":"YOLO + 윤곽","box":"YOLO 박스","missing":"미검출"}[source],monotonic()-stamp)
        if tilt is not None:
            self.info.value += " · 기울기 {:+.1f}°".format(tilt)
        if confidence is not None:
            self.info.value += " · 선택 {:.1%}".format(confidence)
        if point is not None and self.target is not None:
            self.info.value += " · 가로 {:+.1f} / 세로 {:+.1f} px".format(*(point-self.target)[:2])
        if active:
            delta = point-self.target if point is not None and self.target is not None else None
            self.trace("detection",measurement=source,tilt_deg=tilt,confidence=confidence,boxes=boxes,point=point,target=self.target,delta=delta,
                       state=self.position_state(point) if delta is not None else None,
                       inference_ms=round((monotonic()-stamp)*1000))
            self.guard()
            if monotonic()-stamp>1.5 or monotonic()-(self.latest or (0,))[0]>0.6:
                return "지우개 추론 지연 · {:.2f}초 전 결과 폐기".format(monotonic()-stamp)

        return point

    def sample(self,n):
        while True:
            points = self.collect(n)
            if len(points)==n:
                self.recovery_counts.pop("sample",None)
                return points
            self.recover("sample","지우개 검출 부족 · {}/{}회, 위치와 조명 확인".format(len(points),n))

    def collect(self, n):
        points = []
        self.sample_angles = []
        for _ in range(n+2):
            value = self.observe(monotonic())
            if value is None:
                continue
            self.sample_angles.append(getattr(self,"active_tilt",None))
            points.append(value)
            if len(points)==n:
                break
        return np.asarray(points)

    def search_pose(self,p):
        # Retain the calibrated pan, camera pitch and opening.
        return dict(p,up=200,up3=900)

    def prepare_search(self,p):
        self.brake()
        self.guard()
        if self.carrying:
            raise RuntimeError("적재 중에는 정렬 준비 불가")
        pose = self.search_pose(p)
        self.prepare(pose,False)
        self.verify(pose)
        self.trace("search_pose",goals=pose,actual=self.snapshot())

    def grip_fits(self,point,angle):
        if point is None or self.position_state(point)!="inside":
            return False
        if not self.angle_enabled.value:
            return True
        if angle is None:
            # The measured axis-aligned YOLO width already includes any tilt.
            gap = self.jaw_px.value
            return not gap or point[2]+2*abs(point[0]-self.target[0])+2<=gap
        if not np.isfinite(angle):
            return False
        tilt = abs(angle)
        gap = self.jaw_px.value
        dx = abs(point[0]-self.target[0])
        rad = np.deg2rad(tilt)
        span = point[2]*np.cos(rad)+point[3]*np.sin(rad)+2*dx
        # Clearance is estimated in corrected image pixels, not servo ticks.
        if gap and span+2>gap:
            return False
        if tilt<=self.angle_tol.value:
            return True
        tried = getattr(self,"angle_attempts",0)
        if tilt<=12 and tried>=1:
            return gap>0 or span<=self.target[2]*1.15
        return gap>0 and tilt<=20 and tried>=3

    def side_step(self,point,direction):
        opposite = "left" if direction=="right" else "right"
        turn = max(45,min(80,self.fine_ms.value))*.001
        # Back away first to leave room for the diagonal approach.
        sequence = (("back",.055),(direction,turn),("forward",.060),(opposite,turn))
        start = point.copy()
        for action,duration in sequence:
            self.guard()
            self.status.value = "평행 이동 보정 · "+action
            self.pulse(action,duration)
            self.guard()
            check = self.observe(monotonic())
            self.trace("side_step",action=action,duration_ms=round(duration*1000),
                       before=point,after=check,direction=direction)
            if (check is None or
                    np.linalg.norm(check[:2]-point[:2])>42 or
                    abs(check[0]-self.target[0])>48 or abs(check[1]-self.target[1])>36 or
                    (self.active_tilt is not None and abs(self.active_tilt)>32)):
                self.brake()
                return False
            point = check
        return abs(point[0]-self.target[0])+1<abs(start[0]-self.target[0])

    def align(self, p):
        self.prepare_search(p)
        end = monotonic()+90
        previous = last_action = None
        seen = False
        size_misses = 0
        stalls = searches = hits = misses = wrong = reversals = 0
        recent = []
        window = []
        last_seen = -1.
        step = 0
        damping = 1.
        skew_reads = []
        turns = self.angle_attempts = 0
        side_count = 0
        last_error = None
        pending = False
        while True:
            if step>=220 or monotonic()>end:
                self.recover("align_budget","정렬 한도 도달 · 목표 박스와 방향 확인",0,True)
                step,hits,misses,searches = 0,0,0,0
                stalls,wrong,reversals = 0,0,0
                previous = last_action = None
                recent.clear()
                window.clear()
                end = monotonic()+90
            step += 1
            point = self.observe(monotonic())
            if monotonic()>end:
                continue
            now = monotonic()
            if now-last_seen>2.0:
                recent.clear()
                window.clear()
            state = self.position_state(point) if point is not None else None
            angle = getattr(self,"active_tilt",None)
            fits = self.grip_fits(point,angle)
            near = point is not None and abs(point[0]-self.target[0])<=18 and abs(point[1]-self.target[1])<=18
            if not near or now-last_seen>2.0:
                skew_reads.clear()
            if angle is None or (near and abs(angle)<=self.angle_tol.value):
                pending = False
                skew_reads.clear()
            if fits:
                pending = False
                skew_reads.clear()
            side_first = (near and self.side_enabled.value and side_count<2
                          and state in ("left","right") and abs(point[1]-self.target[1])<=14
                          and angle is not None and abs(angle)<=12 and turns>=1)
            if near and not fits and not side_first and (pending or (angle is not None and abs(angle)>self.angle_tol.value)):
                self.brake()
                window.clear()
                recent.clear()
                seen = True
                last_seen = now
                misses = 0
                skew_reads.append(angle)
                self.status.value = "윤곽 각도 재확인"
                if len(skew_reads)>=5:
                    self.recover("angle","윤곽 불안정 · 위치와 그림자 확인",0,True)
                    skew_reads.clear()
                    pending = False
                    continue
                if len(skew_reads)<2 or angle is None or skew_reads[-2] is None:
                    continue
                if angle*skew_reads[-2]<=0 or abs(angle-skew_reads[-2])>5:
                    continue
                pending = True
                skew_reads.clear()
                if turns>=3 or abs(angle)>40 or (last_error is not None and abs(angle)>last_error+5):
                    self.recover("angle","기울기 {:+.1f}° · 접근 방향 확인".format(angle),0,True)
                    turns,last_error = 0,None
                    self.angle_attempts = 0
                    continue
                turns += 1
                self.angle_attempts = turns
                last_error = abs(angle)
                direction = "right" if angle>0 else "left"
                ms = max(45,min(65,self.fine_ms.value))
                self.trace("angle_adjust",tilt_deg=angle,attempt=turns,direction=direction,ms=ms)
                self.pulse(direction,ms/1000.)
                self.guard()
                recent.clear()
                previous = last_action = None
                stalls = wrong = reversals = 0
                continue
            window = (window+[fits])[-5:]
            if point is None:
                hits = 0
                self.brake()
                recent.clear()
                window.clear()
                misses += 1
                self.status.value = "정지 상태로 재검출 중 · {}회".format(misses)
                if misses < (6 if seen else 3):
                    continue
                recent.clear()
                window.clear()
                if seen or searches>=8:
                    self.recover("lost_object","지우개 미검출 · 정지 상태에서 재확인",1,True)
                    misses = 0
                    previous = last_action = None
                    continue
                searches += 1
                misses = 0
                self.status.value = "오른쪽 탐색 {}/8".format(searches)
                self.pulse("right",self.fine_ms.value/1000.0)
                continue
            self.recovery_counts.pop("lost_object",None)
            seen = True
            last_seen = now
            misses = 0
            if state!="size":
                size_misses = 0
            if state=="inside" and not fits:
                recent.clear()
                window.clear()
                self.brake()
                self.recover("jaw_clearance","집게 폭 또는 윤곽 확인 · 현재 위치에서 파지 여유 부족",1,True)
                continue
            if fits:
                recent.clear()
                hits = sum(window)
                self.status.value = "팔 접힘 · 정렬 확인 {}/4".format(hits)
                if hits>=4 and all(window[-2:]):
                    self.brake()
                    self.verify(self.search_pose(p))
                    self.guard()
                    return
                continue
            hits = 0
            if recent and state!=self.position_state(recent[-1]):
                recent.clear()
            recent.append(point)
            if len(recent)<2:
                continue
            current = np.median(recent,axis=0)
            recent.clear()
            action = self.position_state(current)
            if action=="size":
                size_misses += 1
                self.trace("size_retry",count=size_misses,point=current,target=self.target)
                if size_misses<3:
                    continue
                window.clear()
                self.recover("size","크기 재확인 · 검출 {:.0f}×{:.0f} / 기준 {:.0f}×{:.0f}px".format(
                    current[2],current[3],self.target[2],self.target[3]),1,True)
                previous = last_action = None
                size_misses = 0
                continue
            if action=="inside":
                continue
            if (self.angle_enabled.value and self.side_enabled.value and side_count<2
                    and action in ("left","right")
                    and (angle is None or abs(angle)<=max(12,self.angle_tol.value))
                    and abs(current[0]-self.target[0])<=18 and abs(current[1]-self.target[1])<=14):
                window.clear()
                skew_reads.clear()
                side_count += 1
                if not self.side_step(current,action):
                    side_count = 2
                previous = last_action = None
                stalls = wrong = reversals = 0
                continue
            axis = 0 if action in ("left","right") else 1
            error = abs(current[axis]-self.target[axis])
            if previous is not None:
                old_axis = 0 if last_action in ("left","right") else 1
                shift = abs(current[old_axis]-previous[old_axis])
                stalls = stalls+1 if shift<1.5 and last_action==action else 0
                old_error = abs(previous[old_axis]-self.target[old_axis])
                wrong = wrong+1 if last_action==action and error>old_error+3 else 0
                if wrong>=2 or stalls>=5:
                    reason = "direction" if wrong>=2 else "stall"
                    msg = "오차 증가 · 좌우 반전과 방향 확인" if wrong>=2 else "이동량 부족 · 바퀴 걸림과 출력 확인"
                    self.trace("motion_anomaly",reason=reason,shift=shift,error_px=error,action=action)
                    self.brake()
                    self.cancel.wait(.25)
                    probe = np.median(self.sample(3),axis=0)
                    self.trace("motion_probe",reason=reason,probe=probe,target=self.target)
                    if self.position_state(probe)!="inside":
                        self.recover(reason,msg+" · {:.1f}px 남음".format(abs(probe[axis]-self.target[axis])),0,True)
                    previous = last_action = None
                    stalls = wrong = reversals = 0
                    damping = .75 if reason=="direction" else 1.
                    continue
                if axis==old_axis and action!=last_action:
                    reversals += 1
                    if reversals>=4:
                        damping = .65
                        self.recover("overshoot","목표 반복 통과 · 이동 시간을 줄여 재측정",1,True)
                        previous = last_action = None
                        reversals = wrong = stalls = 0
                        continue
                elif axis!=old_axis:
                    reversals = 0
            previous,last_action = current,action
            small = self.fine_ms.value
            large = max(small,self.far_ms.value)
            factor = min(1.0,max(0.0,(error-6)/28.0))
            ms = small+(large-small)*factor
            if action=="back":
                ms = small
            if error<=10:
                ms *= .7
            if reversals:
                ms = max(45,ms*0.75)
            ms = max(45,min(280,ms*damping+stalls*12))
            if self.angle_enabled.value:
                ms = min(ms,65 if action=="back" else 90)
            self.status.value = "오차 {:.1f}px · 이동량 부족 {}/5".format(error,stalls)
            self.trace("alignment",step=step,point=current,target=self.target,action=action,
                       error_px=error,stalls=stalls,wrong=wrong,reversals=reversals,duration_ms=ms)
            window.clear()
            self.pulse(action,ms/1000.0,stalls)


