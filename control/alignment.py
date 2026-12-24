import cv2
import numpy as np
from time import monotonic, sleep
from vision.eraser_detect import detect, eraser_faces, face_preview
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


    def draw_target(self, frame, boxes, point, outline=None, side=None):
        corrected = undistort_frame(frame)
        flat = face_preview(corrected,outline,side) if outline is not None else None
        for idx,box in reversed(list(enumerate(boxes))):
            a,b,c,d = map(int,box[:4])
            color = (255,180,40) if idx==0 else (170,170,170)
            cv2.rectangle(corrected,(a,b),(c,d),color,2 if idx==0 else 1)
            if len(box)>4:
                cv2.putText(corrected,"Y "+"{:.0%}".format(box[4]),
                            (max(0,a),max(12,b-4)),cv2.FONT_HERSHEY_SIMPLEX,.4,color,1)
        if outline is not None:
            if side is not None:
                cv2.polylines(corrected,[side],True,(255,255,0),1)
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
        if flat is not None:
            hh,ww = flat.shape[:2]
            scale = min(78./ww,56./hh)
            tile = cv2.resize(flat,(max(1,int(ww*scale)),max(1,int(hh*scale))))
            ht,wt = tile.shape[:2]
            xx = 4 if point[0]>150 else 296-wt
            corrected[4:4+ht,xx:xx+wt] = tile
            cv2.rectangle(corrected,(xx-1,3),(xx+wt,ht+4),(255,255,255),1)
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
        outline = side = None
        if boxes and self.angle_enabled.value:
            outline,side = eraser_faces(undistort_frame(frame),boxes[0])
        point = measure(boxes[0][:4]) if boxes else None
        if outline is not None:
            point = outline[2]
        source = "outline" if outline is not None else "box" if boxes else "missing"
        tilt = None if outline is None else outline[1]
        if active:
            self.active_tilt = tilt
            self._box_count = len(boxes)
            self._box_measure = measure(boxes[0][:4]) if boxes else None
        self.draw_target(frame,boxes,point,outline,side)
        self.info.value = "지우개 {}개 · {} · {:.2f}초".format(len(boxes),
            {"outline":"YOLO + 윤곽","box":"YOLO 박스","missing":"미검출"}[source],monotonic()-stamp)
        if side is not None:
            self.info.value += " · 옆면 확인"
        if tilt is not None:
            self.info.value += " · 기울기 {:+.1f}°".format(tilt)
        if confidence is not None:
            self.info.value += " · 선택 {:.1%}".format(confidence)
        if point is not None and self.target is not None:
            self.info.value += " · 가로 {:+.1f} / 세로 {:+.1f} px".format(*(point-self.target)[:2])
        if active:
            delta = point-self.target if point is not None and self.target is not None else None
            self.trace("detection",measurement=source,side_visible=side is not None,tilt_deg=tilt,confidence=confidence,boxes=boxes,point=point,target=self.target,delta=delta,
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

    def grip_pose(self,p):
        offset = getattr(self,"_pan_offset",0)
        return dict(p,up1=p["up1"]+offset,down1=p["down1"]+offset)

    def trim_pan(self,p,point,angle):
        # Work only while the arm is folded and the base is stopped.
        if self._pan_trials>=5:
            return False
        dx = float(point[0]-self.target[0])
        if abs(dx)<=self.xy_tol.value:
            return False
        start_box = getattr(self,"_box_measure",None)
        if start_box is None:
            start_box = point
        start_dx = float(start_box[0]-self.target[0])
        self.brake()
        self.guard()
        base = p["up1"]
        old = self._pan_offset
        lo,hi = self.limits[1].value
        step = int(np.clip(round(abs(dx)*.9),8,16))
        delta = (1 if dx>0 else -1)*self._pan_sign*step
        offset = int(np.clip(old+delta,-32,32))
        offset = max(offset,lo-min(p["up1"],p["down1"]))
        offset = min(offset,hi-max(p["up1"],p["down1"]))
        if offset==old or not all(lo<=p[k]+offset<=hi for k in ("up1","down1")):
            return False
        self._pan_trials += 1
        self.status.value = "바퀴 정지 · ID 1 팔과 카메라 미세 회전"
        self.move(1,base+offset)
        self.cancel.wait(.15)
        self.guard()
        actual = self.read_position(1)-base
        accepted = False
        reverse = False
        reads = []
        if (abs(actual)<=32 and lo<=p["down1"]+actual<=hi and
                (actual-old)*(offset-old)>0):
            for _ in range(2):
                check = self.observe(monotonic())
                if check is None:
                    break
                box = getattr(self,"_box_measure",None)
                if box is None:
                    box = check
                if (abs(box[1]-start_box[1])>16 or np.linalg.norm(box[:2]-start_box[:2])>38 or
                        np.any(np.abs(box[2:]/np.maximum(start_box[2:],1.)-1)>.45)):
                    break
                reads.append((float(box[0]-self.target[0]),self.active_tilt))
        if len(reads)==2:
            err = float(np.mean([r[0] for r in reads]))
            tilts = [abs(r[1]) for r in reads if r[1] is not None]
            reverse = bool((err-start_dx)*start_dx>abs(start_dx)*1.5)
            tilt_ok = angle is None or not tilts or max(tilts)<=abs(angle)+2
            accepted = bool(abs(reads[0][0]-reads[1][0])<=5 and
                            abs(err)+1<abs(start_dx) and tilt_ok)
        self.trace("pan_trim",requested=offset,actual=actual,old=old,before_dx=start_dx,
                   before_deg=angle,measurements=reads,accepted=accepted)
        self.guard()
        if accepted:
            self._pan_offset = actual
        else:
            if reverse:
                self._pan_sign *= -1
            self.move(1,base+old)
            self.cancel.wait(.15)
            self.guard()
        return True

    def search_pose(self,p):
        # Retain the calibrated pan, camera pitch and opening.
        return dict(self.grip_pose(p),up=200,up3=900)

    def prepare_search(self,p):
        self.brake()
        self.guard()
        if self.carrying:
            raise RuntimeError("적재 중에는 정렬 준비 불가")
        self._pan_offset = self._pan_trials = 0
        self._pan_sign = 1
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
            if getattr(self,"_need_angle",False):
                return False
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

    def confirm_jump(self,action,first,origin,origin_count):
        self.brake()
        self._short_steps = 3
        self._reset_motion = True
        last = first
        count = self._box_count
        for retry in range(1,6):
            self.guard()
            self.status.value = "바퀴 정지 · 위치 자동 재확인 {}/5".format(retry)
            self.observe(monotonic())
            box = self._box_measure
            stable = False
            if box is not None and last is not None:
                ratio = box[2:]/np.maximum(last[2:],1.)
                similar = np.linalg.norm(box[:2]-last[:2])<=9 and min(ratio)>=.75 and max(ratio)<=1.35
                single = origin_count==1 and self._box_count==count==1
                returned = np.linalg.norm(box[:2]-origin[:2])<=15
                stable = bool(similar and (single or returned))
            self.trace("jump_retry",action=action,attempt=retry,before=origin,box=box,
                       count=self._box_count,stable=stable)
            if stable:
                self.status.value = "위치 재확인 완료 · 이동량을 줄여 재정렬"
                return
            last,count = box,self._box_count
        self.recover("target_jump","5회 자동 재검출 후에도 위치 불안정 · 지우개 위치 확인",0,True)

    def view_step(self,point,action,duration,boost=0):
        """One bounded pulse. Never continue a sequence from an old measurement."""
        self.guard()
        origin = getattr(self,"_box_measure",None)
        origin_count = getattr(self,"_box_count",1)
        if origin is None:
            origin = point
        if getattr(self,"_short_steps",0)>0:
            self._short_steps -= 1
            duration = min(duration,.045)
            boost = 0
        if boost:
            self.pulse(action,duration,boost)
        else:
            self.pulse(action,duration)
        self.brake()
        for n in range(4):
            self.guard()
            check = self.observe(monotonic())
            if check is not None:
                # Compare YOLO boxes on both frames. A top outline excludes the side.
                box = getattr(self,"_box_measure",None)
                if box is None:
                    box = check
                shift = float(np.linalg.norm(box[:2]-origin[:2]))
                scale = box[2:]/np.maximum(origin[2:],1.)
                self.trace("view_step",action=action,before=point,after=check,
                           tilt=self.active_tilt,shift=shift,scale=scale,read=n+1,
                           before_box=origin,after_box=box,actual_ms=round(duration*1000))
                if shift>55 or min(scale)<.5 or max(scale)>2:
                    self.confirm_jump(action,box,origin,origin_count)
                    return None
                return check
            self.status.value = "정지 · YOLO 재검출 {}/4".format(n+1)
            if n==1 and action in ("left","right"):
                undo = "left" if action=="right" else "right"
                self.guard()
                self.trace("view_undo",action=undo,ms=round(min(.045,duration)*1000))
                self.pulse(undo,min(.045,duration))
                self.brake()
                # The original turn was cancelled. Discard the remaining sequence.
                self.observe(monotonic())
                return None
        return None

    def reapproach(self,point,angle,attempt,sign,p):
        """Back off, change approach direction, then re-centre by observation."""
        self.status.value = "접근 방향 자동 보정 {}/5".format(attempt)
        start = point.copy()
        if abs(angle)>12 and point[1]>=self.target[1]-5:
            point = self.view_step(point,"back",.045)
            if point is None or self.active_tilt is None:
                return sign
            if (abs(point[0]-self.target[0])>18 or point[1]<self.target[1]-20 or
                    self.active_tilt*angle<=0 or abs(self.active_tilt)<=self.angle_tol.value):
                return sign
            angle = self.active_tilt
        direction = "right" if angle*sign>0 else "left"
        # Leave a margin on the side toward which the object will move.
        x,y,w,h = point
        room = x-w/2 if direction=="right" else 300-x-w/2
        if room<45:
            self.recover("view_margin","회전할 화면 여유 부족 · 카메라와 기준 위치 확인",0,True)
            return sign
        ms = min(60,max(40,self.fine_ms.value),45 if attempt>2 or room<70 else 60)
        self.trace("angle_adjust",tilt_deg=angle,attempt=attempt,direction=direction,ms=ms)
        check = self.view_step(point,direction,ms*.001)
        if check is None or self.active_tilt is None:
            return sign
        new_angle = self.active_tilt
        self.trace("approach_result",start=start,after=check,before_deg=angle,after_deg=new_angle)
        if abs(new_angle)>abs(angle)+3 and angle*new_angle>0:
            # Verify the change before switching polarity.
            confirm = self.observe(monotonic())
            if (confirm is not None and self.active_tilt is not None and
                    abs(self.active_tilt-new_angle)<3 and abs(self.active_tilt)>abs(angle)+3):
                self.trace("angle_reverse",previous=angle,current=self.active_tilt)
                return -sign
            return sign
        if self.trim_pan(p,check,new_angle):
            return sign
        if abs(new_angle)<=self.angle_tol.value or new_angle*angle<=0:
            return sign
        # Move the chassis sideways along the new heading before centring.
        if (self.side_enabled.value and abs(new_angle)>12 and
                abs(check[0]-self.target[0])<32 and check[1]>self.target[1]-12 and
                50<check[0]<250 and check[1]-check[3]>45):
            check = self.view_step(check,"back",.045)
            if check is None:
                return sign
        dx = check[0]-self.target[0]
        if abs(dx)>18:
            self.view_step(check,"right" if dx>0 else "left",.040)
        return sign

    def side_step(self,point,direction):
        opposite = "left" if direction=="right" else "right"
        turn = max(45,min(80,self.fine_ms.value))*.001
        # Back away first to leave room for the diagonal approach.
        sequence = (("back",.055),(direction,turn),("forward",.060),(opposite,turn))
        start = point.copy()
        for action,duration in sequence:
            self.guard()
            self.status.value = "평행 이동 보정 · "+action
            check = self.view_step(point,action,duration)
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
        self._short_steps = 0
        self._reset_motion = False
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
        last_trial = None
        turn_sign = 1
        self._need_angle = False
        pending = False
        while True:
            if self._reset_motion:
                self._reset_motion = False
                recent.clear()
                window.clear()
                skew_reads.clear()
                pending = False
                previous = last_action = None
                last_trial = None
                hits = misses = stalls = wrong = reversals = 0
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
            if (last_trial is not None and angle is not None and point is not None
                    and abs(point[0]-self.target[0])<=10 and abs(point[1]-self.target[1])<=10):
                start_angle,used_sign = last_trial
                gain = abs(start_angle)-abs(angle)
                self.trace("angle_progress",attempt=turns,before=start_angle,after=angle,
                           improvement_deg=gain)
                if gain < -2 and turn_sign==used_sign and angle*start_angle>0:
                    turn_sign = -turn_sign
                last_trial = None
            if angle is not None:
                self._need_angle = abs(angle)>20
            if point is not None and angle is None and self._need_angle:
                self.brake()
                recent.clear()
                window.clear()
                skew_reads.clear()
                misses += 1
                self.status.value = "큰 기울기 보정 후 윤곽 재확인"
                if misses>=5:
                    self.recover("angle_missing","YOLO 검출 · 보정 후 윤곽 재확인 필요",1,True)
                    misses = 0
                continue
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
            # Re-centre after each offset instead of accumulating turns at the image edge.
            reposition = turns>0 and (state in ("forward","back") or
                           (state in ("left","right") and abs(point[0]-self.target[0])>10))
            if near and not reposition and not fits and not side_first and (pending or (angle is not None and abs(angle)>self.angle_tol.value)):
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
                if turns>=5:
                    self.recover("angle","자동 재접근 5회 후 기울기 {:+.1f}° · 방향 확인".format(angle),0,True)
                    turns = self.angle_attempts = 0
                    turn_sign = 1
                    last_trial = None
                    continue
                turns += 1
                last_trial = (angle,turn_sign)
                turn_sign = self.reapproach(point,angle,turns,turn_sign,p)
                self.angle_attempts = turns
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
            if (action in ("left","right")
                    and self.trim_pan(p,current,angle)):
                window.clear()
                skew_reads.clear()
                previous = last_action = None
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
            if self.angle_enabled.value:
                self.view_step(current,action,ms/1000.0,stalls)
            else:
                self.pulse(action,ms/1000.0,stalls)


