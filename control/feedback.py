"""Command-scoped feedback, operator decisions and diagnostic traces."""
from datetime import datetime
from html import escape
from threading import Event, Lock
from time import monotonic
import json


class Feedback:
    def init_feedback(self):
        self.log_lock = Lock()
        self.answer_lock = Lock()
        self.question = None
        self.question_count = 0
        self.command = None
        self.task_id = None
        self.started_task = monotonic()
        self.trace_file = self.root/"logs"/datetime.now().strftime("trace_%Y%m%d_%H%M%S_%f.jsonl")
        self.approved = {}
        self.trace("session", version="4.0")

    def trace(self,event,**fields):
        now = monotonic()
        packet = self.latest
        row = dict(time=datetime.now().isoformat(timespec="milliseconds"),
                   task=self.task_id,command=self.command,event=event,
                   elapsed_ms=round((now-self.started_task)*1000),
                   frame=self.count,age_ms=round(1000*(now-packet[0])) if packet else None,
                   carrying=self.carrying)
        row.update(fields)
        if event in ("station_pass","search_step","search_end","entry_end","oscillation","place_start","place_complete","start","finish","recovery","resume","arrival","stop","failure","wheel_request","wheel_end","decision","contact","raised"):
            selected = {k:v for k,v in fields.items() if k not in ("stack","pose_path","reference_path")}
            self.telemetry.put(self.task_id,event,command=self.command,elapsed_ms=row["elapsed_ms"],
                               carrying=self.carrying,**selected)
        def scalar(x):
            return x.tolist() if hasattr(x,"tolist") else str(x)
        try:
            with self.log_lock, self.trace_file.open("a",encoding="utf8") as f:
                f.write(json.dumps(row,ensure_ascii=False,default=scalar)+"\n")
        except OSError as exc:
            self.log_error.value = "진단 로그 저장 실패 · "+escape(str(exc))

    def tolerance(self,i):
        return min(self.servo_tol.value,8) if i==4 else self.servo_tol.value

    def limit(self,i):
        return 15 if i==4 else 25

    def decide(self,choice,prompt_id=None):
        """First answer wins, from the screen or from RBP5. Returns the refusal reason or ''."""
        with self.answer_lock:
            q = self.question
            if q is None or q["event"].is_set() or (prompt_id is not None and prompt_id!=q["id"]):
                return "이미 끝났거나 번호가 다른 확인창"
            if choice not in q["choices"]:
                return "지금 선택할 수 없는 응답"
            q["answer"] = choice
            q["event"].set()
            return ""

    def recover(self,code,message,auto=1,manual=False):
        """Brake, try a bounded stationary recheck, then ask before resuming."""
        self.brake()
        self.guard()
        count = self.recovery_counts.get(code,0)+1
        self.recovery_counts[code] = count
        self.trace("recovery",reason=code,detail=message,attempt=count,automatic=count<=auto)
        self.note(message)
        if count<=auto:
            self.status.value = "{} · 정지 재확인 {}/{}".format(message,count,auto)
            self.cancel.wait(.25)
            self.guard()
            return True
        while True:
            self.guard()
            action = self.ask(message,recovery=True,manual=manual)
            if action=="retry":
                self.recovery_counts[code] = 0
                self.trace("resume",reason=code,drive=self.drive_power.value,turn=self.turn_power.value,
                           fine_ms=self.fine_ms.value,far_ms=self.far_ms.value,reverse=self.reverse_turn.value,
                           track_ms=self.track_ms.value,xy=self.xy_tol.value,size=self.size_tol.value,
                           min_area=self.min_size.value,stop_y=self.stop_y.value)
                return False
            if not manual or action not in self.jog_recovery:
                raise InterruptedError("허용되지 않은 복구 선택")
            self.guard()
            self.trace("manual_adjust",direction=action)
            self.pulse(action,min(.12,self.fine_ms.value/1000.))
            message = "수동 이동 완료 · LIVE에서 확인 후 재검사하세요"

    def ask(self,message,retry=True,recovery=False,manual=False):
        self.brake()
        self.guard()
        choices = (["retry"] if retry else [])+([] if recovery else ["continue"])+["cancel"]
        if manual:
            choices += list(self.jog_recovery)
        with self.answer_lock:
            self.question_count += 1
            q = {"event":Event(),"answer":"cancel","id":self.question_count,"choices":choices,"message":message}
            self.question = q
        self.note(message)
        self.trace("question",reason=message)
        self.prompt.value = "<b>확인 필요</b>　"+escape(message)+"<br>실제 자세를 확인하세요. 60초 후 자동 취소됩니다."
        self.recovering = recovery
        self.retry_btn.description = "재검사 후 재개" if recovery else "다시 보정"
        self.proceed_btn.layout.display = "none" if recovery else "flex"
        self.proceed_btn.disabled = recovery
        self.recovery_row.layout.display = "flex" if manual else "none"
        if recovery:
            self.prompt.value = ("<b>정지 후 확인</b>　"+escape(message)+
                "<br>설정 변경 가능 · 재검사에 통과해야 진행합니다. 60초 후 취소됩니다."+
                ("<br>아래 버튼은 한 번씩만 이동합니다. 왼쪽 LIVE를 확인하세요." if manual else ""))
        self.controls()
        self.retry_btn.disabled = not retry
        self.retry_btn.layout.display = "flex" if retry else "none"
        self.dialog.layout.display = "flex"
        self.status.value = "바퀴 정지 · 사용자 확인 대기"
        try:
            deadline = monotonic()+60
            while not q["event"].wait(.05):
                self.guard()
                if monotonic()>=deadline:
                    raise InterruptedError("확인 시간 초과")
            self.guard()
            answer = q["answer"]
            self.trace("decision",choice=answer,reason=message)
            if answer=="cancel":
                raise InterruptedError("사용자가 취소했습니다")
            return answer
        finally:
            with self.answer_lock:
                self.question = None
            self.dialog.layout.display = "none"
            self.recovering = False
            self.controls()

    def compare_reference(self,p,ref,pending=False):
        if not isinstance(ref,dict) or any(type(ref.get(k)) is not int for k in p):
            raise ValueError("기준 자세 정보 누락 · 기준 재등록 필요")
        diff = {k:p[k]-ref[k] for k in p if p[k]!=ref[k]}
        self.trace("reference",saved=ref,current=p,delta=diff,pending=pending)
        warnings = []
        for k,d in diff.items():
            i = int(k[-1]) if k[-1].isdigit() else (4 if k in ("opened","closed") else 2)
            if abs(d)>self.limit(i):
                raise ValueError("기준 {} 변경 {:+d} · 기준 재등록 필요".format(k,d))
            if abs(d)>self.tolerance(i):
                warnings.append("{} {:+d}".format(k,d))
        if warnings:
            self.ask("기준 대비 JSON 변경 "+", ".join(warnings)+" · 현재 JSON으로 진행할까요?",False)
        elif diff:
            self.note("저장 자세 차이 허용 · "+str(diff))

    def wheel_pulse(self,left,right,duration,source):
        self.trace("wheel_request",left=left,right=right,planned_ms=round(duration*1000),source=source)
        start = monotonic()
        sent = False
        try:
            self.drive(left,right)
            sent = True
            self.cancel.wait(duration)
        finally:
            self.brake()
            self.trace("wheel_end",sent=sent,elapsed_pulse_ms=round((monotonic()-start)*1000),
                       cancelled=self.cancel.is_set())
        self.guard()
