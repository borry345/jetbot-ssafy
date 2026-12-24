import cv2
import numpy as np
from time import monotonic, sleep
from vision.track_detect import track_detect, MARKER_CONF
TURN = "straight"
DETECT_EVERY = 1
STEERING_GAIN, HEADING_GAIN, MIN_INNER_SPEED = 0.72, 0.45, 0.06
DARK_MAX, MIN_CONTRAST = 135, 12
FALLBACK_DARK_MAX, FALLBACK_MIN_CONTRAST = 145, 9

def line_rows(mask):
    rows = []
    for y in range(264,57,-8):
        edges = np.diff(np.pad(mask[y].astype(np.int16),(1,1)))
        rows.append([(int((a+b-1)//2),y) for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)) if 2<=b-a<=120])
    return rows


def tape_rows(frame):
    height, width = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    # 행 방향으로 주변보다 어두운 얇은 구간을 강조한다.
    kernel_width = max(9, (int(width * 0.22) | 1))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_width, 1))
    contrast = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
    dark = (gray <= DARK_MAX) & (contrast >= MIN_CONTRAST)

    rows = []
    step = max(3, round(height * 0.025))
    for y in range(int(height * 0.88), int(height * 0.19), -step):
        line = np.pad(dark[y].astype(np.int16), (1, 1))
        edges = np.diff(line)
        starts = np.flatnonzero(edges == 1)
        ends = np.flatnonzero(edges == -1)
        points = [
            ((int(a) + int(b) - 1) // 2, y)
            for a, b in zip(starts, ends)
            if max(2, int(width * 0.005)) <= b - a <= max(4, int(width * 0.17))
            and a >= width * 0.025 and b <= width * 0.975
        ]
        rows.append(points)
    return rows

def trace_tape(rows, width, previous_x):
    reference = width / 2 if previous_x is None else previous_x
    beam = {}
    finished = []
    for index, points in enumerate(rows):
        if not beam:
            if index > 4:
                break
            beam = {
                point: (abs(point[0] - reference) / width, [point], 0)
                for point in points if abs(point[0] - reference) < width * 0.27
            }
            continue

        next_beam = {}
        for cost, path, gaps in beam.values():
            x, y = path[-1]
            linked = False
            for point in points:
                dx = abs(point[0] - x)
                dy = y - point[1]
                if dx > max(width * 0.045, dy * 1.35):
                    continue
                linked = True
                new_cost = cost + dx / width + gaps * 0.035
                if point not in next_beam or new_cost < next_beam[point][0]:
                    next_beam[point] = (new_cost, path + [point], 0)
            if not linked:
                if gaps < 2:
                    next_beam[path[-1]] = (cost, path, gaps + 1)
                else:
                    finished.append((cost, path))

        beam = next_beam
        if not beam:
            break

    finished.extend((cost, path) for cost, path, _ in beam.values())
    viable = [(cost, path) for cost, path in finished if len(path) >= 6]
    if not viable:
        return None, []

    minimum_y = min(path[-1][1] for _, path in viable)
    common_y = minimum_y + int(width * 0.16)
    comparable = [(cost, path) for cost, path in viable if path[-1][1] <= common_y]

    def x_at(path, y):
        return min(path, key=lambda point: abs(point[1] - y))[0]

    distinct = []
    for _, path in sorted(comparable, key=lambda item: item[0]):
        if all(abs(x_at(path, common_y) - x_at(other, common_y)) > width * 0.07
               for other in distinct):
            distinct.append(path)

    if TURN == "left":
        selected = min(distinct, key=lambda path: x_at(path, common_y))
    elif TURN == "right":
        selected = max(distinct, key=lambda path: x_at(path, common_y))
    else:
        selected = distinct[0]
    return selected, distinct

def tape_rows_wide(frame):
    height, width = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    # 행 방향으로 주변보다 어두운 얇은 구간을 강조한다.
    kernel_width = max(9, (int(width * 0.30) | 1))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_width, 1))
    contrast = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
    saturation = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)[:, :, 1]
    strong_tape = (gray <= 104) & (saturation <= 105)
    dark = (gray <= FALLBACK_DARK_MAX) & ((contrast >= FALLBACK_MIN_CONTRAST) | strong_tape)

    rows = []
    step = max(3, round(height * 0.025))
    for y in range(int(height * 0.88), int(height * 0.19), -step):
        line = np.pad(dark[y].astype(np.int16), (1, 1))
        edges = np.diff(line)
        starts = np.flatnonzero(edges == 1)
        ends = np.flatnonzero(edges == -1)
        points = [
            ((int(a) + int(b) - 1) // 2, y)
            for a, b in zip(starts, ends)
            if max(2, int(width * 0.005)) <= b - a <= max(4, int(width * (0.26 if y >= height * .65 else .18)))
            and a >= width * 0.025 and b <= width * 0.975
        ]
        rows.append(points)
    return rows

def tape_rows_joined(frame):
    height, width = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    road = gray[int(height*.30):int(height*.92), int(width*.12):int(width*.88)]
    cutoff, _ = cv2.threshold(road, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    cutoff = int(np.clip(cutoff, 55, 135))
    dark = (gray <= cutoff).astype(np.uint8)
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    distance = cv2.distanceTransform(dark, cv2.DIST_L2, 5)

    rows = []
    step = max(3, round(height * .025))
    for y in range(int(height*.88), int(height*.19), -step):
        edges = np.diff(np.pad(dark[y].astype(np.int16), (1, 1)))
        starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
        row = []
        for a, b in zip(starts, ends):
            if b-a < max(2, width*.008) or b-a > width*.48:
                continue
            if a < width*.02 or b > width*.98:
                continue
            section = distance[y, a:b]
            peak = float(section.max())
            if peak < 1.5:
                continue
            # Use the center of the thickest region, including where paths merge.
            core = np.flatnonzero(section >= peak*.90)
            groups = np.split(core, np.flatnonzero(np.diff(core) > 1) + 1)
            for group in groups:
                x = int(a + (group[0]+group[-1]) // 2)
                row.append((x,y))
        rows.append(row)
    return rows

class RouteState:
    def __init__(self):
        self.active = None
        self.last_seen = -999
        self.last_label = None
        self.hit_count = 0
        self.yellow_near = False
        self.yellow_seen = -999
        self.yellow_split = False
        self.clear_frames = 0
        self.exit_until = -1
        self.yellow_exit = False
        self.exit_committed = False
        self.red_locked = False
        self.red_committed = -999

    def update(self, detections, index, width, height, split):
        markers = {}
        for name, score, (x1, y1, x2, y2) in detections:
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            if score < MARKER_CONF or (x2-x1)*(y2-y1) < width*height*.012:
                continue
            if cy < height * .31 or not width * .12 <= cx <= width * .88:
                continue
            if name not in {"red", "yellow", "green", "orange", "purple", "blue"}:
                continue
            if name not in markers or cy > markers[name][0]:
                markers[name] = (cy, cx)

        if index % DETECT_EVERY == 0:
            relevant = [name for name in ("red", "yellow", "green") if name in markers]
            label = max(relevant, key=lambda key: markers[key][0], default=None)
            if "red" in markers and markers["red"][0] >= height * .43 and not self.red_locked:
                label = "red"
            self.hit_count = self.hit_count + 1 if label == self.last_label else 1
            self.last_label = label
            if label and self.hit_count >= 2:
                self.active = label
                self.last_seen = index
            elif index - self.last_seen > 20:
                self.active = None

        if self.active == "red" and not self.red_locked:
            if split and index - self.red_committed > 45:
                self.red_committed = index
            if self.red_committed > -999 and index - self.red_committed >= 16 and not split:
                self.red_locked = True
            return "left", "RED: LEFT"

        if self.red_locked and "red" not in markers and index - self.red_committed > 50:
            self.red_locked = False
            self.red_committed = -999

        if index > self.exit_until:
            self.yellow_exit = False
            self.exit_committed = False

        if "yellow" in markers and self.active == "yellow" and not self.yellow_exit:
            self.yellow_seen = index
            self.yellow_near |= markers["yellow"][0] > height * .66
            self.yellow_split |= split
            self.clear_frames = self.clear_frames + 1 if not split else 0
        elif self.yellow_near:
            self.clear_frames = self.clear_frames + 1 if not split else 0

        yellow_passed = self.yellow_near and (
            (self.yellow_split and self.clear_frames >= 5 and index - self.yellow_seen >= 4)
            or index - self.yellow_seen > 17
        )
        if yellow_passed:
            self.yellow_near = False
            self.yellow_split = False
            self.yellow_exit = True
            self.exit_until = index + 150

        if self.yellow_exit:
            if split:
                self.exit_committed = True
                self.exit_until = min(self.exit_until, index + 20)
            if self.exit_committed and not split and "orange" in markers:
                self.yellow_exit = False
                self.exit_committed = False
            else:
                return "left", "AFTER YELLOW: LEFT TO ORANGE"

        if self.active == "yellow" or self.yellow_near:
            return "straight", "YELLOW: THROUGH CENTER"
        if self.active == "green":
            return "straight", "GREEN: STRAIGHT"
        for name in ("orange", "purple", "blue"):
            if name in markers:
                return "straight", f"{name.upper()}: FOLLOW"
        return "straight", "FOLLOW TAPE"

def choose_route(paths, direction, width, markers):
    if not paths:
        return None
    common_y = max(path[-1][1] for path in paths)
    if direction == "left":
        return min(paths, key=lambda path: min(path, key=lambda p: abs(p[1]-common_y))[0])
    if any(marker[0]=="yellow" for marker in markers):
        _, _, box = max(
            (marker for marker in markers if marker[0] == "yellow"),
            key=lambda marker: marker[2][3],
        )
        x1, y1, x2, y2 = box
        mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
        return min(paths, key=lambda path: (
            abs(min(path, key=lambda p: abs(p[1]-mid_y))[0] - mid_x)
            + abs(min(path, key=lambda p: abs(p[1]-mid_y))[1] - mid_y)
        ))
    def deviation(path):
        end = min(path, key=lambda point: abs(point[1]-common_y))
        return abs(end[0] - path[0][0])
    return min(paths, key=deviation)

def steering_values(path, width, height, speed):
    near_x = min(path, key=lambda p: abs(p[1] - height * .80))[0]
    target_x = min(path, key=lambda p: abs(p[1] - height * .64))[0]
    ahead_x = min(path, key=lambda p: abs(p[1] - height * .46))[0]
    half_width = width / 2
    offset = (target_x - half_width) / half_width
    heading = (ahead_x - near_x) / half_width
    correction = STEERING_GAIN * offset + HEADING_GAIN * heading
    inner = max(MIN_INNER_SPEED, speed - abs(correction))
    if correction < 0:
        return inner, speed
    return speed, inner

class JunctionIntent:
    RULES = {
        "GREEN: STRAIGHT": (1, "straight"),
        "RED: LEFT": (2, "left"),
        "YELLOW: THROUGH CENTER": (3, "straight"),
        "AFTER YELLOW: LEFT TO ORANGE": (4, "left"),
    }

    def __init__(self):
        self.rule = None
        self.committed = False
        self.clear_frames = 0

    def update(self, direction, reason, count):
        current = self.RULES.get(reason)
        pending = self.RULES.get(self.rule)
        if current and (pending is None or current[0] > pending[0]):
            self.rule = reason
            self.committed = False
            self.clear_frames = 0
        if self.rule is None:
            return direction, reason, False
        active = self.rule
        if count >= 2:
            self.committed = True
            self.clear_frames = 0
        elif self.committed:
            self.clear_frames = self.clear_frames + 1 if count == 1 else 0
            if self.clear_frames >= 5 and reason != active:
                self.rule = None
                self.committed = False
                self.clear_frames = 0
                return direction, reason, False
        return self.RULES[active][1], active, count == 1 and not self.committed


def floor_fraction(frame, box, name, roi, line=None):
    # YOLO supplies identity. Check the physical colour inside its clipped box.
    a,b,c,d = box
    x,y,r,t = roi
    region = np.s_[max(y,b):min(t,d),max(x,a):min(r,c)]
    patch = frame[region]
    if not patch.size:
        return 0.
    # Normalize dim colours while retaining original hue, saturation and noise floor.
    gain = np.clip(155./np.maximum(patch.max(axis=2).astype(np.float32),1.),1.,2.4)
    blue,green,red = cv2.split(patch.astype(np.float32)*gain[:,:,None])
    hue,sat,val = cv2.split(cv2.cvtColor(patch,cv2.COLOR_BGR2HSV))
    # Include the cool white balance of the training camera.
    accept = {"red": (red>green+12)&((hue>=135)|(hue<=10)),
              "orange": (red>blue+8)&(red>green+8)&((hue<25)|(hue>169)),
              "yellow": (green>blue+5)&(red>blue+3)&(hue>=16)&(hue<=53),
              "green": (green>red+12)&(hue>=37)&(hue<=105),
              "blue": (blue>red+20)&(blue>green+12)&(hue>=99)&(hue<=123),
              "purple": (blue>green+12)&(red>=green-9)&(hue>=114)&(hue<=162)}
    valid = accept[name] & (sat>=22) & (val>=38)
    total = (r-x)*(t-y)
    if line is not None:
        valid &= line[region]==0
        total -= min(.35*total,np.count_nonzero(line[y:t,x:r]))
    return float(np.count_nonzero(valid))/total


def sharp_curve(path):
    if not path:
        return True
    near,mid,far = [min(path,key=lambda p:abs(p[1]-y))[0] for y in (240,192,138)]
    return abs(far-near)>60 or abs(mid-150)>53 or abs(far-2*mid+near)>46


CV_LIMIT = .24


def independent_path(frame, previous):
    """Use only the current frame, never steer from an old path."""
    from vision.fast_line import stripe_rows
    ref = 150 if previous is None else previous
    for shadow in (False,True):
        rows = stripe_rows(frame,shadow)
        _,paths = trace_tape(rows,300,ref)
        candidates = [p for p in paths if len(p)>=7 and p[0][1]>=232
                      and p[0][1]-p[-1][1]>=48 and abs(p[0][0]-ref)<=(75 if previous is None else 52)]
        if len(candidates)>1:
            return None,"fork"
        if candidates:
            path = candidates[0]
            # Inspect the near section separately for two branches.
            _,nearby = trace_tape(rows[:16],300,ref)
            if len(nearby)>1:
                return None,"fork"
            return path,"shadow" if shadow else "stripe"
    return None,"missing"


class LineFollow:
    def track_scene(self, frame,route,junction,index,previous):
        mask,marks = track_detect(frame)
        _,paths = trace_tape(line_rows(mask),300,previous)
        self.cv_only = not paths
        source = "YOLO"
        if len(paths)<2:
            for extract in (tape_rows,tape_rows_wide,tape_rows_joined):
                _,candidates = trace_tape(extract(frame),300,previous)
                if len(candidates)>len(paths):
                    paths,source = candidates,"CV"
                if len(paths)>=2:
                    break
        direction,reason = route.update(marks,index,300,300,len(paths)>=2)
        direction,reason,_ = junction.update(direction,reason,len(paths))
        yellow = [m for m in marks if m[0]=="yellow" and reason.startswith("YELLOW")]
        path = choose_route(paths,direction,300,yellow)
        if self.cv_only:
            path,cv_reason = independent_path(frame,previous)
            source = "OpenCV "+cv_reason
        color = self.station.value
        threshold = self.stop_y.value
        display_frame = frame.copy()
        display_frame[mask>0] = (60,180,80)
        cv2.line(display_frame,(0,threshold),(299,threshold),(0,220,255),1)
        if path:
            cv2.polylines(display_frame,[np.array(path,np.int32)],False,(255,255,0),2)
        else:
            source = "LOST"
        roi = (90,195,210,285)
        turning = sharp_curve(path)
        candidates = []
        passing = []
        for name,score,(a,b,c,d) in marks:
            cy = (b+d)//2
            area = (c-a)*(d-b)/90000.0
            if cy>=threshold and area*100>=self.min_size.value and .15*300<=(a+c)/2<=.85*300:
                passing.append((area,name))
            ink = (0,230,255) if name==color else (255,200,180)
            cv2.rectangle(display_frame,(a,b),(c,d),ink,2)
            cv2.putText(display_frame,"{} {:.0f}%".format(name,score*100),(a,max(14,b-3)),
                        cv2.FONT_HERSHEY_SIMPLEX,0.42,ink,1)
            if name==color:
                cv2.circle(display_frame,((a+c)//2,cy),3,ink,-1)
                if 90 <= (a+c)/2 <= 210 and d>195 and b<285:
                    fraction = floor_fraction(frame,(a,b,c,d),name,roi,mask)
                    if fraction>=.08:
                        valid = fraction>=.50 and cy>=threshold and area*100>=self.min_size.value
                        candidates.append((valid,fraction,area,cy))
        valid,fraction,area,cy = max(candidates,default=(False,0.,0.,0))
        stamp = getattr(self,"infer_stamp",monotonic())
        memory = getattr(self,"_plate_memory",None)
        if turning or marks or index==0:
            self._plate_memory = None
            if not turning and valid and not any(m[0]!=color for m in marks):
                self._plate_memory = (route,color,stamp,area,cy)
        elif memory and memory[0] is route and memory[1]==color and 0<stamp-memory[2]<=1.35:
            fraction = floor_fraction(frame,roi,color,roi,mask)
            if fraction>=.60:
                valid,area,cy = True,memory[3],memory[4]
                source += "+HSV"
            else:
                self._plate_memory = None
        self.visible_stations = (max(passing)[1],) if passing else ()
        self.marker_area = float(area*100)
        close = bool(valid and not turning)
        ink = (0,255,0) if close else (0,200,255)
        cv2.rectangle(display_frame,roi[:2],roi[2:],ink,2)
        cv2.putText(display_frame,"ROI {:.0%} {}".format(fraction,"TURN" if turning else "OK" if close else ""),
                    (90,187),0,.43,ink,1)
        if turning:
            cy = 0
        if self.command in ("go","patrol","workflow") and self.uses_model:
            self.trace("track",source=source,reason=reason,color=color,cy=cy,area_pct=area*100,
                       close=close,roi_pct=round(fraction*100,2),turning=bool(turning),marks=marks,path_points=len(path or []),inference_ms=round((monotonic()-self.infer_stamp)*1000))
        if self.mode.value!="track":
            return path,close,cy
        self.render(display_frame, self.infer_stamp)
        self.info.value = "{} · {} · 목표 {} y={} 면적 {:.1f}%".format(source,reason,color,cy,area*100)
        return path,close,cy

    def track_frame(self):
        start = monotonic()
        while monotonic()-start<2:
            self.guard()
            with self.lock:
                packet = self.latest
            if packet is not None and packet[0]>start:
                return packet
            self.cancel.wait(.02)
        raise RuntimeError("카메라 갱신 중단")

    def arrive(self):
        self.guard()
        self.trace("arrival",target=self.station.value,entry_ms=self.entry_ms.value if self.continuous.value else 0)
        if self.arrival_turn.value!="none":
            self.pulse(self.arrival_turn.value,self.turn_ms.value/1000.0)
        if self.carrying:
            self.status.value = "도착 · 하차 위치 확인 후 내려놓기"
            return
        self.track_mode = False
        self.status.value = "목표 구역 정지 · 실제 위치 확인 후 지우개 집기"

    def follow_track(self, p):
        self.track_mode = True
        if self.carrying:
            self.set_pose(p,"up")
        else:
            self.prepare(p,False)
            self.verify(p)
        self.robot.stop()
        if self.continuous.value or self.command=="patrol":
            from control.continuous import follow
            follow(self)
            self.guard()
            if self.command!="patrol":
                self.arrive()
            return
        route,junction = RouteState(),JunctionIntent()
        previous = None
        hits = missed = 0
        deadline = monotonic()+120
        index = 0
        while True:
            if index>=400 or monotonic()>deadline:
                self.recover("track_budget","주행 한도 도달 · 목표 색과 정지 기준을 확인하세요",0,True)
                index,hits,missed,previous = 0,0,0,None
                route,junction = RouteState(),JunctionIntent()
                deadline = monotonic()+120
            stamp,frame = self.track_frame()
            self.infer_stamp = stamp
            self.cv_only = False
            path,close,cy = self.track_scene(frame,route,junction,index,previous)
            self.guard()
            index += 1
            if monotonic()>deadline:
                continue
            fallback = self.cv_only or not path
            if monotonic()-stamp>1.5:
                fallback = True
                close,cy = False,0
                if monotonic()-stamp>3.:
                    self.recover("track_lag","트랙 추론 3초 초과 · 다시 확인",2)
                    hits,missed,previous = 0,0,None
                    route,junction = RouteState(),JunctionIntent()
                    continue
            if fallback:
                current = self.latest
                if not current or monotonic()-current[0]>.15:
                    self.robot.stop()
                    self.guard()
                    continue
                path,cv_reason = independent_path(current[1],previous)
                if not path:
                    close = False
            self.recovery_counts.pop("track_lag",None)
            self.trace("route",step=index,line=bool(path),hits=hits+1 if close else 0,missed=0 if path else missed+1)
            if close:
                self.robot.stop()
                hits += 1
                self.status.value = "도착 확인 {}/3".format(hits)
                if hits<3:
                    continue
                self.arrive()
                return
            hits = 0
            if not path:
                self.robot.stop()
                missed += 1
                if missed>=3:
                    self.recover("line_lost","라인 연속 미검출 · 이전 경로를 지우고 재탐색",1,True)
                    previous,missed = None,0
                    route,junction = RouteState(),JunctionIntent()
                continue
            missed = 0
            self.recovery_counts.pop("line_lost",None)
            previous = path[0][0]
            speed = self.drive_power.value
            left,right = steering_values(path,300,300,speed)
            near = cy>self.stop_y.value-45
            straight = abs(left-right)<.09
            if fallback:
                left,right = steering_values(path,300,300,min(speed,CV_LIMIT))
                left,right = min(left,CV_LIMIT),min(right,CV_LIMIT)
            if straight and not near and not fallback:
                cruise = min(.55,speed*self.cruise.value/100.)
                left,right = steering_values(path,300,300,cruise)
            if self.reverse_turn.value:
                left,right = right,left
            duration = self.track_ms.value/1000.0
            if cy>self.stop_y.value-45:
                duration *= .6
            self.status.value = ("OpenCV 감속 · 목표 " if fallback else "트랙 주행 · 목표 ")+self.station.label
            self.motion.value = "L {:.2f} / R {:.2f} · {:.0f}ms".format(left,right,1000*duration)
            self.wheel_pulse(left,right,duration,"track")
            self.cancel.wait(.08 if straight and not near else .13)

