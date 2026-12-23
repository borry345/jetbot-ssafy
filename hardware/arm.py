from time import monotonic, sleep
import json
IDS = (1,2,3,4,5)


class Arm:
    def read_position(self, servo_id):
        for attempt in range(1,4):
            try:
                value = self._read_once(servo_id)
                if attempt>1:
                    self.trace("servo_read_recovered",id=servo_id,attempt=attempt,actual=value)
                return value
            except Exception as exc:
                self.trace("servo_read_error",id=servo_id,attempt=attempt,error=str(exc))
                if attempt==3 or self.cancel.is_set() or self.done.is_set():
                    raise RuntimeError("ID {} 위치 통신 실패 · 연결 확인 후 다시 실행 · {}".format(servo_id,exc))
                self.cancel.wait(.04*attempt)

    def _read_once(self, servo_id):
        raw, comm, error = self.TTLServo.packetHandler.read4ByteTxRx(
            self.TTLServo.portHandler, servo_id, self.TTLServo.ADDR_SCS_PRESENT_POSITION
        )
        if comm != self.TTLServo.COMM_SUCCESS or error != 0:
            raise RuntimeError("ID {} communication error: {}, {}".format(servo_id, comm, error))
        position = int(self.TTLServo.SCS_LOWORD(raw))
        if not 0 <= position <= 1023:
            raise RuntimeError("ID {} invalid position: {}".format(servo_id, position))
        return position

    def snapshot(self):
        return {str(i): self.read_position(i) for i in IDS}

    def load_pose(self):
        if not self.POSE_FILE.is_file():
            raise FileNotFoundError(str(self.POSE_FILE.resolve()))
        data = json.loads(self.POSE_FILE.read_text(encoding="utf-8-sig"))
        def get(section,name,i):
            value = data[section][name][str(i)]
            if type(value) is not int or not 0 <= value <= 1023:
                raise ValueError("JSON 값 확인: {} {} ID {}".format(section,name,i))
            return value
        pose = {name + str(i):get("poses",name,i) for name in ("up","down") for i in (1,3,5)}
        pose.update(down=get("poses","down",2), up=get("poses","up",2),
                    opened=get("grip","open",4), closed=get("grip","close",4))
        if abs(pose["down"]-pose["up"])<=8 or abs(pose["opened"]-pose["closed"])<=8:
            raise ValueError("JSON의 올림/내림 또는 열림/닫힘 간격 확인")
        for key,v in pose.items():
            self.check_goal(int(key[-1]) if key[-1].isdigit() else (4 if key in ("opened","closed") else 2),v)
        return pose

    def hold(self,i):
        try:
            value = self.read_position(i)
            self.TTLServo.syncCtrl([i],[self.SPEED],[value])
            self.trace("hold",id=i,actual=value)
        except Exception as exc:
            self.trace("hold_failed",id=i,error=str(exc))
            raise RuntimeError("ID {} 위치 유지 실패 · 통신과 전원 확인 · {}".format(i,exc))

    def move(self,i,goal):
        self.guard()
        self.check_goal(i,goal)
        self.approved.pop(i,None)
        tol = self.tolerance(i)
        cap = self.limit(i)
        speed = min(150,self.SPEED) if i==4 else self.SPEED
        first = self.read_position(i)
        if first==goal:
            self.trace("servo_ok",id=i,goal=goal,actual=first,error=0,attempt=0)
            return
        attempt = 0
        while True:
            self.guard()
            attempt += 1
            start = self.read_position(i)
            self.status.value = "ID {} · {} → {} · 시도 {}".format(i,start,goal,attempt)
            self.trace("servo_command",id=i,goal=goal,start=start,speed=speed,attempt=attempt,tolerance=tol)
            begin = monotonic()
            history = []
            try:
                self.guard()
                self.TTLServo.syncCtrl([i],[speed],[goal])
                while True:
                    self.guard()
                    actual = self.read_position(i)
                    dt = monotonic()-begin
                    history.append([round(1000*dt),actual])
                    tail = [v for _,v in history[-4:]]
                    stable = len(tail)==4 and max(tail)-min(tail)<=3
                    if stable and (abs(actual-goal)<=tol or dt>.55):
                        break
                    if dt>3+abs(goal-start)/float(speed):
                        break
                    self.cancel.wait(.04 if i!=4 else .05)
                error = actual-goal
                self.current[i].value = str(actual)
                self.trace("servo_result",id=i,goal=goal,actual=actual,error=error,
                           attempt=attempt,stable=stable,samples_ms_position=history)
                msg = "ID {} · 목표 {} / 실제 {} / 오차 {:+d} · {}회".format(i,goal,actual,error,attempt)
                self.note(msg)
                if stable and abs(error)<=tol:
                    self.trace("servo_ok",id=i,goal=goal,actual=actual,error=error,attempt=attempt)
                    return
                if not stable or abs(error)>cap:
                    raise RuntimeError(msg+" · 움직임 불안정 또는 큰 오차, 걸림 확인")
            except Exception:
                self.trace("servo_interrupted",id=i,goal=goal,samples_ms_position=history)
                self.hold(i)
                raise
            self.hold(i)
            if attempt<=self.retries.value:
                self.cancel.wait(.22)
                continue
            if self.ask(msg+" · 허용 ±{} 초과".format(tol))=="retry":
                continue
            current = self.read_position(i)
            if abs(current-goal)>cap or abs(current-actual)>3:
                raise RuntimeError("ID {} 확인 중 위치 변동 · {} → {}".format(i,actual,current))
            self.approved[i] = (goal,current)
            self.trace("servo_override",id=i,goal=goal,actual=current,error=current-goal)
            return

    def move_arm(self, goals):
        """Start axes 1/2/3 together. Check each axis before the next operation."""
        ids = [1,2,3]
        self.guard()
        for i in ids:
            self.check_goal(i,goals[i])
            self.approved.pop(i,None)
        starts = {i:self.read_position(i) for i in ids}
        targets = [goals[i] for i in ids]
        if all(starts[i]==goals[i] for i in ids):
            return
        speeds = [self.SPEED]*3
        begin = monotonic()
        deadline = 3+max(abs(starts[i]-goals[i]) for i in ids)/float(self.SPEED)
        samples = {i:[] for i in ids}
        self.status.value = "팔 동시 이동 · ID 1/2/3 → {}".format(targets)
        self.trace("arm_sync",ids=ids,goals=targets,start=starts,speeds=speeds)
        self.guard()
        try:
            self.TTLServo.syncCtrl(ids,speeds,targets)
            while True:
                self.guard()
                actual = {i:self.read_position(i) for i in ids}
                dt = monotonic()-begin
                settled = {}
                for i in ids:
                    samples[i].append([round(dt*1000),actual[i]])
                    tail = [v for _,v in samples[i][-4:]]
                    settled[i] = len(tail)==4 and max(tail)-min(tail)<=3
                if all(settled.values()) and (dt>.55 or all(
                        abs(actual[i]-goals[i])<=self.tolerance(i) for i in ids)):
                    break
                if dt>deadline:
                    break
                self.cancel.wait(.04)
            self.guard()
            for i in ids:
                self.current[i].value = str(actual[i])
                self.trace("servo_result",id=i,goal=goals[i],actual=actual[i],
                           error=actual[i]-goals[i],stable=settled[i],attempt=1,
                           samples_ms_position=samples[i])
            for i in ids:
                if not settled[i] or abs(actual[i]-goals[i])>self.limit(i):
                    raise RuntimeError("팔 동시 이동 ID {} · 목표 {} / 실제 {} · 걸림 확인".format(
                        i,goals[i],actual[i]))
        except Exception:
            for i in ids:
                try:
                    self.hold(i)
                except Exception as exc:
                    self.note(str(exc))
            raise
        for i in ids:
            if abs(actual[i]-goals[i])>self.tolerance(i):
                self.move(i,goals[i])
        self.guard()
        self.note("팔 동시 이동 · 목표 {} / 실측 {}".format(targets,[self.read_position(i) for i in ids]))

    def standby_pose(self,p):
        # Copy only. Calibration and the manual JSON keep their original poses.
        return dict(p,up1=512,up=200,up3=900,up5=700,opened=512)

    def standby(self,p):
        pose = self.standby_pose(p)
        if not self.carrying:
            self.check_goal(4,pose["opened"])
        self.set_pose(pose,"up")
        if not self.carrying:
            self.move(4,pose["opened"])

    def set_pose(self,p,name):
        self.check_goal(5,p[name+"5"])
        self.move_arm({1:p[name+"1"],2:p[name],3:p[name+"3"]})
        self.move(5,p[name+"5"])

    def prepare(self, p, lower):
        self.set_pose(p,"up")
        self.move(4,p["opened"])
        if lower:
            self.set_pose(p,"down")
        self.cancel.wait(0.25)
        self.guard()

    def verify(self,p):
        goals = [(2,p["up"]),(3,p["up3"]),(1,p["up1"]),(5,p["up5"]),(4,p["opened"])]
        for i,goal in goals:
            self.guard()
            actual = self.read_position(i)
            previous = self.approved.get(i)
            accepted = (previous and previous[0]==goal and abs(previous[1]-actual)<=3
                        and abs(actual-goal)<=self.limit(i))
            correct = abs(actual-goal)>self.tolerance(i) and not accepted
            self.trace("verify",id=i,actual=actual,goal=goal,error=actual-goal,correct=bool(correct))
            if correct:
                self.note("ID {} 보정 · 현재 {} → 목표 {}".format(i,actual,goal))
                self.move(i,goal)

    def grasp_close(self, p):
        goal = p["closed"]
        self.check_goal(4, goal)
        start = self.read_position(4)
        span = goal-start
        if abs(span)<9:
            raise RuntimeError("집게 열림 상태 확인")
        self.guard()
        end = monotonic()+2+abs(span)/float(min(150,self.SPEED))
        history = []
        try:
            self.trace("grip_command",start=start,goal=goal)
            self.TTLServo.syncCtrl([4],[min(150,self.SPEED)],[goal])
            while monotonic()<end:
                self.guard()
                actual = self.read_position(4)
                history = (history+[actual])[-6:]
                progress = (actual-start)/float(span)
                self.motion.value = "집게 ID 4 · 현재 {} / 목표 {}".format(actual,goal)
                self.trace("grip",actual=actual,goal=goal,error=actual-goal,progress=progress)
                if abs(actual-goal)<=min(6,self.tolerance(4)):
                    return
                if len(history)==6 and max(history)-min(history)<=2 and progress>=0.60 and progress<1:
                    # Limit the remaining squeeze when travel stops early.
                    hold = actual+(2 if span>0 else -2)
                    self.check_goal(4, hold)
                    self.guard()
                    self.TTLServo.syncCtrl([4],[min(150,self.SPEED)],[hold])
                    self.trace("contact",hold=hold,actual=actual,progress=progress)
                    self.motion.value += " · 접촉 추정"
                    return
                self.cancel.wait(0.06)
            raise RuntimeError("집게 이동 부족 · ID 4 현재 {} / 목표 {}".format(actual,goal))
        except Exception:
            self.hold(4)
            raise

    def raise_arm(self,p):
        self.set_pose(self.standby_pose(p),"up")
        actual = self.snapshot()
        self.trace("raised",actual=actual["2"],goal=200,error=actual["2"]-200,positions=actual)
