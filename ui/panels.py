import ipywidgets as w


def row(*items):
    return w.HBox(items,layout=w.Layout(flex_flow="row wrap",align_items="center"))


def tip(msg):
    return w.HTML("<div style='padding:5px 2px;color:#526379'>"+msg+"</div>")


class Panels:
    def camera_panel(self):
        self.pause = w.ToggleButton(description="표시 일시정지",layout=w.Layout(width="145px"))
        self.pause.observe(lambda ev:setattr(self.pause,"description","표시 재개" if ev["new"] else "표시 일시정지"),names="value")
        self.correct = w.Checkbox(description="실시간 왜곡 보정",value=True,indent=False)
        self.preview_fps = w.IntSlider(description="표시 FPS",min=2,max=25,value=12)
        return w.VBox([row(self.pause,self.action("사진 저장",self.photo)),
                       row(self.correct,self.preview_fps),
                       tip("왼쪽은 실시간, 오른쪽은 마지막 YOLO 결과입니다. 표시 정지는 두 화면만 멈춥니다.<br>카메라 끄기는 주행과 작업을 중단합니다. 재시작 후 명령을 다시 선택하세요.")])

    def motor_panel(self):
        b = self.button
        return w.VBox([
            tip("한 번 누르면 미세 시간만큼 움직입니다. 회전 시험은 도착 회전 방향과 회전 시간을 사용합니다."),
            row(b("left","↶ 좌회전"),b("forward","↑ 전진"),b("back","↓ 후진"),b("right","↷ 우회전")),
            row(self.drive_power,self.turn_power),row(self.fine_ms,self.far_ms),
            row(self.reverse_turn,b("turntest","회전 시험")),
            tip("먼 거리 시간은 지우개 정렬 시 사용합니다. 주행 탭에서 도착 회전을 설정하세요.")])

    def arm_panel(self):
        b = self.button
        self.current,self.goals,self.limits = {},{},{}
        self.speed = w.IntSlider(description="서보 속도",min=30,max=300,value=190,step=10)
        self.step = w.ToggleButtons(options=[1,5,10,20],value=5,layout=w.Layout(width="240px"),
                                    style={"button_width":"50px"})
        parts = [row(b("servo_home","서보 초기화","warning",135),
                     w.Label("ID 1~4 → 512  ·  ID 5 → 700  ·  집게도 움직입니다")),
                 row(b("up","팔 올리기"),b("down","팔 내리기"),b("open","집게 열기"),b("close","집게 닫기"),b("read","위치 읽기")),
                 row(w.Label("스텝"),self.step,self.speed),
                 tip("각 줄은 ID · 현재값 · 미세 이동 · 목표값 · 이동 순서입니다. 먼저 위치 읽기를 누르세요.")]
        for i,name in enumerate(["좌우 회전","몸체 관절","끝 관절","집게","카메라 상하"],1):
            self.current[i] = w.Label("—",layout=w.Layout(width="45px"))
            self.goals[i] = w.Text(placeholder="목표",layout=w.Layout(width="85px"))
            self.limits[i] = w.IntRangeSlider(description="ID "+str(i),min=0,max=1023,value=(0,1023),continuous_update=False,layout=w.Layout(width="90%"))
            parts.append(row(w.Label("{}  {}".format(i,name),layout=w.Layout(width="120px")),self.current[i],
                             b("jog-"+str(i),"−","",46),b("jog+"+str(i),"+","",46),self.goals[i],b("goal"+str(i),"이동","",75)))
        limits = w.Accordion(children=[w.VBox(list(self.limits.values()))])
        limits.set_title(0,"ID별 목표 허용 범위 · 장치에 맞춰 좁혀 주세요")
        limits.selected_index = None
        self.confirm = w.Checkbox(description="현재 자세 저장 허용 (1회)",indent=False)
        parts += [limits,self.confirm,row(*[b("save"+key,label+" 저장") for key,label in
                  [("down","내림"),("up","올림"),("open","열림"),("close","닫힘")]]),
                  tip("저장 전 원본을 logs에 백업합니다. ID 4를 직접 움직인 뒤에는 집게 열기로 적재 보호를 해제하세요.")]
        self.tuning += [self.step,self.speed,self.confirm]+list(self.goals.values())+list(self.limits.values())
        return w.VBox(parts)
