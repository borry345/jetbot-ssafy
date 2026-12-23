from pathlib import Path
from html import escape
import ipywidgets as w
from ui.panels import Panels, row, tip
from ui.settings import Settings
from ui.station_panel import Stations
from control.mission import Mission
from control.diagnostics import summarize


class Dashboard(Mission, Panels, Settings, Stations):
    timeout = .65
    video_keys = {"forward","back","left","right","turntest","go","workflow","entry_test","nudge_f","nudge_b","pickup","align","lift","ready"}

    def action(self,label,fn,style="",width=115):
        btn = w.Button(description=label,button_style=style,layout=w.Layout(width=str(width)+"px"))
        btn.on_click(lambda _:fn())
        return btn

    def button(self,key,label,style="",width=115):
        btn = self.action(label,lambda:self.start(key),style,width)
        self.buttons[key] = btn
        return btn

    def __init__(self,root,camera,robot,servo):
        self.settings()
        self.buttons = {}
        b = self.button
        self.status,self.health,self.info,self.reference = [w.Label(layout=w.Layout(width="100%")) for _ in range(4)]
        self.motion.layout.width = "100%"
        self.history = w.Textarea(disabled=True,layout=w.Layout(width="98%",height="180px"))
        self.mode = w.ToggleButtons(options=[("트랙","track"),("지우개","eraser"),("YOLO 끄기","off")],
                                    style={"button_width":"95px"})
        self.mode.observe(self.mode_changed,names="value")
        self.live,self.view = [w.Image(format="jpeg",layout=w.Layout(width="100%",max_width="300px")) for _ in range(2)]
        self.on,self.off,self.restart = [self.action(label,lambda k=k:self.camera_action(k)) for k,label in
                                         [("on","카메라 켜기"),("off","카메라 끄기"),("restart","재시작")]]
        self.halt = self.action("■ 전체 정지",self.full_stop,"danger",140)
        header = row(w.HTML("<b style='font-size:17px'>SSAFY　AGV</b>"),self.halt,self.on,self.off,self.restart)
        self.remote_btn = w.ToggleButton(description="원격 켜기",layout=w.Layout(width="115px"))
        self.remote_btn.observe(self.remote_changed,names="value")
        self.remote_info = w.HTML()
        images = row(*[w.VBox([w.HTML("<b>"+label+"</b>"),im],layout=w.Layout(width="49%",align_items="center"))
                       for label,im in [("LIVE　실시간",self.live),("YOLO　최근 검출",self.view)]])
        self.reason = w.HTML()
        self.paths = w.HTML()
        self.log_status = w.HTML()
        self.export_status = w.HTML()
        self.export_btn = self.action("CSV · JSONL 저장",self.export_run,width=160)
        self.exporting = False
        stations = self.station_panel()
        for child in stations.children:
            if isinstance(child,w.HTML) and "랩 기준" in child.value:
                child.value = "자동 탐색 중 짧은 전진과 회전이 가능합니다."
        stations.children = tuple(x for x in stations.children if x is not self.pass_label)
        main = w.VBox([
            row(self.station,b("go","이동","primary"),self.action("자율주행 →",self.open_flow,"success")),
            row(b("pickup","지우개 집기","success"),b("release","내려놓기"),b("place_hold","짐 내리기"),b("place_release","제자리 열기")),
            stations,
            tip("목표 색 선택 → 이동 → 정지 후 지우개 배치 → 손을 뺀 뒤 집기 → 하차 위치에서 내려놓기"),
            row(self.continuous,self.cruise),row(self.stop_y,self.min_size),
            row(self.entry_ms,self.entry_power),row(self.arrival_turn,self.turn_ms),
            row(self.kp,self.kd),row(self.track_ms,self.ref_speed),
            tip("연속 모드는 3회 확인 후 진입 시간만큼 저속 전진합니다. 0ms는 추가 이동 없음.<br>단속 ms는 연속 주행을 끌 때만 사용합니다. 기준 속도 0은 미보정입니다.")])
        pick = w.VBox([self.reference,
            row(b("prepare","정렬 준비"),b("align","정렬 시작","primary"),b("lift","지우개 들기")),
            tip("노랑은 목표, 파랑은 YOLO, 초록 테두리는 현재 윤곽입니다. 윤곽이 없으면 YOLO 박스를 사용합니다. 평행 이동은 윤곽 정렬을 켜야 작동합니다."),
            row(b("place","초기 배치"),b("ready","기준 1회 등록"),b("reset","다시 등록")),
            tip("기준이 없으면 초기 배치 → 지우개 놓기 → 손 빼기 → 기준 1회 등록을 5번 반복합니다.")])
        self.servo_tol = w.IntSlider(description="서보 허용",min=3,max=18,value=12)
        self.retries = w.IntSlider(description="재시도",min=0,max=3,value=2)
        self.angle_enabled = w.Checkbox(value=True,description="윤곽 정렬 (후방 공간 필요)")
        self.angle_tol = w.IntSlider(description="각도 °",min=3,max=15,value=6)
        self.side_enabled = w.Checkbox(value=True,description="평행 이동 보정")
        self.jaw_px = w.IntSlider(description="집게 폭 px",min=0,max=150,value=0)
        self.xy_tol = w.IntSlider(description="위치 px",min=2,max=8,value=4)
        self.size_tol = w.IntSlider(description="크기 %",min=10,max=30,value=20)
        self.tuning += [self.servo_tol,self.retries,self.xy_tol,self.size_tol,self.angle_enabled,self.angle_tol,self.side_enabled,self.jaw_px]
        self.log_error = w.HTML()
        self.prompt = w.HTML()
        self.retry_btn = self.action("다시 보정",lambda:self.decide("retry"))
        self.proceed_btn = self.action("이번만 진행",lambda:self.decide("continue"),"warning")
        self.cancel_btn = self.action("작업 취소",lambda:self.decide("cancel"),"danger")
        self.jog_recovery = {}
        for direction,title in (("left","↶ 좌회전"),("forward","↑ 전진"),("back","↓ 후진"),("right","↷ 우회전")):
            self.jog_recovery[direction] = self.action(title,lambda d=direction:self.decide(d),width=92)
        self.recovery_row = row(*list(self.jog_recovery.values()))
        self.recovery_row.layout.display = "none"
        self.dialog = w.VBox([self.prompt,self.recovery_row,row(self.retry_btn,self.proceed_btn,self.cancel_btn)],
                             layout=w.Layout(display="none",border="2px solid #d48b12",padding="8px"))
        self.trace_label = w.HTML()
        self.summary = w.Textarea(disabled=True,layout=w.Layout(width="98%",height="155px",display="none"))
        self.analyze = self.action("오차 요약 보기",self.show_summary)
        self.hide_summary = self.action("요약 닫기",lambda:setattr(self.summary.layout,"display","none"))
        self.tuning += [self.analyze]
        logs = w.VBox([self.log_status,row(self.export_btn,self.export_status),self.paths,row(b("reload","JSON 다시 읽기")),
                       row(self.servo_tol,self.retries),row(self.xy_tol,self.size_tol),row(self.angle_enabled,self.angle_tol),
                       row(self.side_enabled,self.jaw_px),
                       tip("집게 폭은 집기 높이에서 열린 집게 안쪽 간격입니다. 보정된 300×300 영상 기준이며 0은 미측정입니다. 평행 이동 전 앞뒤 공간을 확보하세요."),
                       tip("서보 단위는 위치값입니다. 집게는 최대 8칸까지 자동 허용합니다. 설정은 현재 세션에 적용됩니다."),
                       self.trace_label,row(self.analyze,self.hide_summary),self.summary,self.history])
        tabs = w.Tab(children=[main,self.flow_panel(),pick,self.motor_panel(),self.arm_panel(),self.camera_panel(),logs])
        for i,title in enumerate(["주행·운반","자율주행","정렬·기준","바퀴","팔·집게","카메라","파일·기록"]):
            tabs.set_title(i,title)
        self.tabs = tabs
        self.health.layout.width = "430px"
        self.panel = w.VBox([header,row(self.remote_btn,self.remote_info),self.status,self.dialog,self.log_error,row(self.mode,self.health),images,self.info,self.motion,self.reason,tabs,
                            row(self.action("■ 전체 정지",self.full_stop,"danger",140),self.action("패널 종료",self.close_panel))],
                            layout=w.Layout(width="100%",max_width="820px",border="1px solid #b8c7d8",padding="10px"))
        self.station_file = Path(root).resolve()/"config"/"station.json"
        self.load_station()
        self.station.observe(self.load_station,names="value")
        self.setup(Path(root).resolve(),camera,robot,servo)
        self.trace_label.value = "상세 기록 · logs/"+self.trace_file.name
        self.confirm.observe(lambda _:self.controls(),names="value")
        self.arrival_turn.observe(lambda _:self.controls(),names="value")
        self.tabs.observe(lambda _:self.controls(),names="selected_index")

    def step_name(self,step):
        action,color = step
        if action=="go":
            return dict((v,k) for k,v in self.station.options)[color]+" 이동"
        return {"align":"지우개 찾기","pickup":"지우개 집기","release":"지우개 놓기"}[action]

    def flow_panel(self):
        self.example = [
            ("go","green"), ("align",None), ("pickup",None),
            ("go","orange"), ("release",None),
            ("go","yellow"), ("align",None), ("pickup",None),
            ("go","blue"), ("release",None),
        ]
        self.plan = list(self.example)
        self.flow_color = w.Dropdown(description="이동 목적지",options=self.station.options,value="green")
        self.flow_list = w.Select(rows=10,layout=w.Layout(width="96%"))
        self.flow_bar = w.IntProgress(min=0,max=5,layout=w.Layout(width="95%"))
        self.flow_status = w.Label("실행 대기",layout=w.Layout(width="100%"))
        self.flow_tip = w.HTML()
        self.flow_busy = False
        self.flow_tags = None
        controls = []
        def edit(key,label,width=115):
            button = self.action(label,lambda:self.edit_plan(key),width=width)
            controls.append(button)
            return button
        add = row(edit("go","+ 이동하기"),edit("align","+ 지우개 찾기",135),
                  edit("pickup","+ 지우개 집기",135),edit("release","+ 지우개 놓기",135))
        change = row(edit("up","↑ 위로",80),edit("down","↓ 아래로",85),
                     edit("recolor","목적지 변경"),edit("remove","삭제",75),
                     edit("empty","비우기",80),edit("example","예시 복원",95))
        drag = []
        if hasattr(w,"TagsInput"):
            choices = [("go",c) for _,c in self.station.options]+[("align",None),("pickup",None),("release",None)]
            self.tag_map = {self.step_name(s):s for s in choices}
            self.flow_tags = w.TagsInput(allowed_tags=list(self.tag_map),allow_duplicates=True,
                                         tag_style="info",layout=w.Layout(width="96%"))
            self.flow_tags.observe(self.reorder_tags,names="value")
            drag = [tip("아래 태그를 드래그해 순서를 바꿀 수 있습니다."),self.flow_tags]
        self.flow_editors = controls+[self.flow_color]
        self.draw_plan(0)
        return w.VBox([tip("이동할 색을 고르고 단계를 추가하세요. 각 이동은 해당 색의 저장된 진입 설정을 사용합니다."),
            self.flow_color,add,*drag,tip("목록에서 한 줄을 선택한 뒤 순서나 목적지를 바꾸세요."),
            self.flow_list,change,self.flow_tip,
            row(self.button("workflow","▶ 순서대로 실행","success",165),
                self.action("■ 전체 정지",self.full_stop,"danger",140)),
            self.flow_bar,self.flow_status,
            tip("찾기는 정렬까지 실행합니다. 집기만 추가해도 필요하면 먼저 정렬합니다. 마지막 단계가 끝나면 정지합니다.")])

    def draw_plan(self,index):
        self.flow_busy = True
        try:
            labels = [self.step_name(x) for x in self.plan]
            self.flow_list.options = ["{:02d}   {}".format(i,s) for i,s in enumerate(labels,1)]
            self.flow_list.index = max(0,min(index,len(labels)-1)) if labels else None
            if self.flow_tags is not None and self.flow_tags.value!=labels:
                self.flow_tags.value = labels
            self.flow_bar.value = 0
            self.flow_bar.max = max(1,len(labels))
            self.flow_status.value = "실행 대기 · {}단계".format(len(labels))
        finally:
            self.flow_busy = False
        if hasattr(self,"done"):
            self.controls()

    def reorder_tags(self,change):
        if self.flow_busy or getattr(self,"busy",False) or getattr(self,"changing",False):
            return
        self.plan = [self.tag_map[name] for name in change["new"] if name in self.tag_map]
        self.draw_plan(0)

    def edit_plan(self,key):
        if self.busy or self.changing or self.done.is_set():
            return
        i = self.flow_list.index
        if key in ("go","align","pickup","release"):
            self.plan.append((key,self.flow_color.value if key=="go" else None))
            i = len(self.plan)-1
        elif key=="example":
            self.plan = list(self.example)
            i = 0
        elif key=="empty":
            self.plan = []
            i = 0
        elif i is None:
            return
        elif key=="remove":
            self.plan.pop(i)
        elif key=="recolor":
            if self.plan[i][0]!="go":
                self.flow_status.value = "목적지를 바꿀 이동 단계를 선택하세요."
                return
            self.plan[i] = ("go",self.flow_color.value)
        else:
            j = i+(-1 if key=="up" else 1)
            if not 0<=j<len(self.plan):
                return
            self.plan[i],self.plan[j] = self.plan[j],self.plan[i]
            i = j
        self.draw_plan(i)

    def open_flow(self):
        self.tabs.selected_index = 1

    def update_log_status(self):
        log = self.telemetry
        self.log_status.value = "로컬 저장 {}건 · 대기 {}건 · 누락 {}건　{}".format(
            log.written,log.queue.qsize(),log.dropped,escape(log.error))

    def export_run(self):
        from threading import Thread
        if self.exporting or self.busy:
            return
        self.exporting = True
        self.export_btn.disabled = True
        def export():
            try:
                self.export_status.value = "logs/exports/"+self.telemetry.export()
            except Exception as exc:
                self.export_status.value = escape(str(exc))
            finally:
                self.exporting = False
                self.export_btn.disabled = self.busy
                self.update_log_status()
        Thread(target=export,daemon=True).start()

    def show_summary(self):
        try:
            self.summary.value = summarize(self.trace_file)
        except Exception as exc:
            self.summary.value = "로그 읽기 실패 · "+str(exc)
        self.summary.layout.display = "flex"

    def close_panel(self):
        from threading import Thread
        if not self.done.is_set():
            Thread(target=self.shutdown,daemon=True).start()

    def mode_changed(self,change):
        self.view.value = b""
        self.rendered = 0
        self.info.value = "YOLO 꺼짐" if change["new"]=="off" else "검출 대기"

    def remote_changed(self,change):
        self.remote_btn.description = "원격 끄기" if change["new"] else "원격 켜기"
        self.remote_btn.button_style = "warning" if change["new"] else ""
        self.set_remote(change["new"])

    def reference_ready(self):
        return self.target is not None and not self.recording and not self.protected

    def task_block(self,k,plan):
        """Why task k cannot start now, or ''. Shared by the buttons and RBP5 commands."""
        if k=="workflow":
            issue = self.plan_problem(plan)
            if issue:
                return issue
        if k in self.video_keys and not self.fresh():
            return "카메라 켜기 또는 재시작"
        if self.carrying and k in ("prepare","pickup","place","align","lift","ready"):
            return "적재 보호 · 내려놓기 또는 집게 열기"
        if k in ("align","pickup") and not self.reference_ready():
            return "정렬·기준 탭에서 5회 등록"
        if k=="lift" and not self.aligned:
            return "먼저 정렬 시작"
        if k=="ready" and not (self.placed and self.recording):
            return "등록 시작 후 초기 배치 필요"
        if k in ("reset","ready") and self.protected:
            return "기준 파일 오류 확인"
        if k.startswith("save") and not self.confirm.value:
            return "저장 허용 체크 필요"
        if k=="turntest" and self.arrival_turn.value=="none":
            return "주행 탭에서 도착 회전 선택"
        return ""

    def controls(self):
        locked = self.busy or self.changing or self.done.is_set()
        self.on.disabled = self.online or self.changing or self.done.is_set()
        self.off.disabled = self.camera is None or self.changing or self.done.is_set()
        self.restart.disabled = self.changing or self.done.is_set()
        self.mode.disabled = locked
        self.export_btn.disabled = locked or self.exporting
        remote_why = "" if self.remote_on else self.remote_block()
        self.remote_btn.disabled = bool(remote_why)
        self.remote_btn.tooltip = remote_why or ("원격 조종 종료 · 정지" if self.remote_on else "관제 화면의 버튼으로 이동과 작업 실행 · 화면 작업 잠김")
        self.draw_remote()
        self.update_log_status()
        valid = self.fresh()
        ref = self.reference_ready()
        self.reference.value = ("고정 위치 x {:.1f} · y {:.1f}".format(*self.target[:2]) if ref else "기준 등록 {}/5".format(len(self.pending)))
        self.paths.value = "<b>팔</b> {}<br><b>기준</b> {}".format(escape(str(self.POSE_FILE)),escape(str(self.REF_PATH)))
        for widget in self.tuning+self.route_settings:
            widget.disabled = locked
        if self.recovering and not self.cancel.is_set() and not self.changing and not self.done.is_set():
            for widget in (self.drive_power,self.turn_power,self.fine_ms,self.far_ms,self.reverse_turn,
                           self.track_ms,self.cruise,self.min_size,self.stop_y,self.xy_tol,self.size_tol):
                widget.disabled = False
        for widget in self.flow_editors+[self.flow_list]:
            widget.disabled = locked
        if self.flow_tags is not None:
            self.flow_tags.layout.display = "none" if locked else ""
        issue = self.plan_problem(self.plan)
        self.flow_tip.value = escape(issue or ("카메라를 켜세요." if not valid else "준비 완료 · 주행 경로와 팔 주변을 비우세요."))
        for k,b in self.buttons.items():
            why = ""
            if locked:
                why = "작업 중 또는 종료됨"
            elif self.remote_on:
                why = "원격 조종 중 · 원격 끄기 또는 전체 정지"
            else:
                why = self.task_block(k,self.plan)
            b.disabled = bool(why)
            b.tooltip = why or b.description
        msg = "패널 종료됨 · 다시 실행하려면 셀 실행" if self.done.is_set() else "작업 중 · 전체 정지로 취소" if locked else ("카메라 대기 · 주행 잠김" if not valid else "영상 정상")
        if self.recovering and not self.cancel.is_set():
            msg = "복구 대기 · 바퀴, 주행, 파일·기록 탭에서 설정 변경 가능"
        elif self.remote_on and not self.busy:
            msg = "원격 조종 중 · 이동과 작업 버튼 잠김 · 전체 정지를 누르면 원격도 꺼짐"
        msg += "　|　"+("적재 보호" if self.carrying else self.reference.value)
        self.reason.value = "<b>"+msg+"</b>　·　비활성 버튼에 마우스를 올리면 이유가 표시됩니다."

def launch():
    from SCSCtrl import TTLServo
    from jetbot import Camera, Robot
    from IPython.display import display
    app = Dashboard(Path.cwd(),Camera,Robot(),TTLServo)
    display(app.panel)
    app.camera_action("on")
    return app
