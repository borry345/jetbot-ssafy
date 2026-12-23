"""Bounded reacquisition and lap counting for continuous mode."""
from collections import deque
from time import monotonic
from vision.fast_line import stripe_rows


class Patrol:
    def __init__(self,a):
        self.a = a
        self.enabled = a.command=="patrol"
        self.mode = "patrol" if self.enabled else "destination"
        self.reference = a.station.value
        self.history = deque(maxlen=150)
        self.failures = deque()
        self.last_stamp = -1
        self.last_seen = {}
        self.streak = {}
        self.passes = self.laps = self.losses = self.attempts = 0
        self.since = None
        self.other = False
        self.last_lap = None
        self.cautious_until = 0.
        self.last_direction = 0
        self.crossings = deque()
        self.refresh()

    def refresh(self):
        text = "순환 {}회 · 발판 {}회 · 라인 소실 {}회".format(self.laps,self.passes,self.losses)
        if self.last_lap is not None:
            text += " · 직전 {:.1f}초".format(self.last_lap)
        self.a.pass_label.value = text

    def fields(self):
        return dict(drive_mode=self.mode,lap_count=self.laps,lap_time=self.last_lap,
                    station_pass_count=self.passes,line_lost_count=self.losses,recovery_count=self.attempts)

    def event(self,kind,**extra):
        self.a.trace(kind,**dict(self.fields(),**extra))

    def markers(self,stamp,visible):
        if stamp<=self.last_stamp:
            return
        self.last_stamp = stamp
        for color in list(self.streak):
            if color not in visible:
                self.streak[color] = 0
        for color in visible:
            count = self.streak.get(color,0)+1
            self.streak[color] = count
            if count<2:
                continue
            prev = self.last_seen.get(color,-100.)
            self.last_seen[color] = stamp
            if stamp-prev<1.5:
                continue
            self.passes += 1
            if color==self.reference:
                if self.since is None:
                    self.since = stamp
                elif self.other and stamp-self.since>=3:
                    self.laps += 1
                    self.last_lap = round(stamp-self.since,3)
                    self.since = stamp
                    self.other = False
            elif self.since is not None:
                self.other = True
            self.event("station_pass",color=color)
            self.refresh()

    def remember(self,now,metrics):
        error = metrics["line_error_px"]
        self.history.append((now,error,metrics["steering"]))
        direction = 1 if error>9 else -1 if error<-9 else 0
        if direction:
            if self.last_direction and direction!=self.last_direction:
                self.crossings.append(now)
            self.last_direction = direction
        while self.crossings and now-self.crossings[0]>1.4:
            self.crossings.popleft()
        if len(self.crossings)>=3:
            self.cautious_until = now+1.8
            self.crossings.clear()
            self.event("oscillation",speed_limit=.24)

    def plan(self,now):
        recent = [r for r in self.history if now-r[0]<=3][-8:]
        turn = sum(v[2] for v in recent)/max(1,len(recent))
        error = sum(v[1] for v in recent)/max(1,len(recent))
        first = "left" if turn<-.05 or (abs(turn)<=.05 and error<0) else "right"
        other = "left" if first=="right" else "right"
        unit = self.a.search_ms.value/1000.
        steps = []
        if len(recent)>=3 and abs(turn)<.09 and abs(error)<14:
            steps.append(("forward",.09))
        # Relative timed sweeps. The angle varies with traction.
        steps += [(first,unit),(other,unit*2),(first,unit),
                  (first,unit*2),(other,unit*2),(other,unit*2),(first,unit*2)]
        if recent and self.a.reverse_search.value:
            steps += [("back",.08),(first,unit),(other,unit*2),(first,unit)]
        return steps

    def check(self,deadline):
        from control.line_follow import trace_tape
        a = self.a
        last = monotonic()
        good = 0
        center = None
        end = min(last+.32,deadline)
        while monotonic()<end:
            a.guard()
            item = a.latest
            if item is None or item[0]<=last or monotonic()-item[0]>.15:
                a.cancel.wait(.01)
                continue
            last,frame = item
            for shadow in (False,True):
                _,paths = trace_tape(stripe_rows(frame,shadow),300,center)
                viable = [p for p in paths if len(p)>=8 and abs(p[0][0]-150)<70]
                if viable:
                    break
            if not viable:
                return False
            x = min(viable,key=lambda p:abs(p[0][0]-150))[0][0]
            good = good+1 if center is None or abs(x-center)<18 else 1
            center = x
            if good>=3:
                return True
        return False

    def search(self):
        a = self.a
        a.brake()
        a.guard()
        start = monotonic()
        self.losses += 1
        self.refresh()
        while self.failures and start-self.failures[0]>20:
            self.failures.popleft()
        if not a.search_enabled.value or len(self.failures)>=3:
            self.event("search_end",recovery_success=False,recovery_strategy="disabled_or_repeated",recovery_duration=0.)
            return False
        self.failures.append(start)
        self.attempts += 1
        steps = self.plan(start)
        deadline = start+6.
        success = False
        strategy = "recheck"
        try:
            for i,(direction,seconds) in enumerate([("recheck",0.)]+steps):
                a.guard()
                if monotonic()+seconds>=deadline:
                    break
                strategy = direction
                a.status.value = "라인 복구 · {} / {} · {}".format(i,len(steps),direction)
                self.event("search_step",recovery_strategy=direction,duration_ms=round(seconds*1000))
                if seconds:
                    if not a.latest or monotonic()-a.latest[0]>.15:
                        break
                    cmd = a.drive_command(direction)
                    power = .26 if direction in ("forward","back") else .30
                    a.wheel_pulse(*(max(-power,min(power,x)) for x in cmd),duration=seconds,source="search_"+direction)
                    a.cancel.wait(.12)
                if self.check(deadline):
                    success = True
                    self.cautious_until = monotonic()+1.5
                    return True
            return False
        finally:
            a.brake()
            self.event("search_end",recovery_success=success,recovery_strategy=strategy,
                       recovery_duration=round(monotonic()-start,3))
