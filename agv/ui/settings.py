import ipywidgets as widgets


class Settings:
    def settings(self):
        self.drive_power = widgets.FloatSlider(description="직진 출력",min=0.15,max=0.55,step=0.01,value=0.30)
        self.turn_power = widgets.FloatSlider(description="회전 출력",min=0.15,max=0.55,step=0.01,value=0.32)
        self.fine_ms = widgets.IntSlider(description="미세 ms",min=45,max=160,step=5,value=95)
        self.far_ms = widgets.IntSlider(description="접근 ms",min=120,max=280,step=10,value=200)
        self.reverse_turn = widgets.Checkbox(description="좌우 회전 반전",value=False)
        self.motion = widgets.Label(value="시험 버튼은 미세 시간만큼 1회 이동합니다.")
        self.tuning = [self.drive_power,self.turn_power,self.fine_ms,self.far_ms,self.reverse_turn]


        self.station = widgets.Dropdown(description="목표 색상",options=[("노랑","yellow"),("빨강","red"),("초록","green"),("주황","orange"),("보라","purple"),("파랑","blue")])
        self.stop_y = widgets.IntSlider(description="정지 y",min=60,max=285,value=190)
        self.min_size = widgets.FloatSlider(description="최소 면적 %",min=.5,max=30,step=.5,value=3)
        self.cruise = widgets.IntSlider(description="순항 %",min=80,max=140,step=5,value=120)
        self.track_ms = widgets.IntSlider(description="단속 ms",min=50,max=250,step=10,value=120)
        self.arrival_turn = widgets.Dropdown(description="도착 회전",options=[("없음","none"),("좌회전","left"),("우회전","right")])
        self.turn_ms = widgets.IntSlider(description="회전 ms",min=50,max=1800,step=25,value=400)
        self.continuous = widgets.Checkbox(description="연속 주행",value=True,indent=False)
        self.kp = widgets.FloatSlider(description="P 조향",min=.2,max=1.2,step=.02,value=.72)
        self.kd = widgets.FloatSlider(description="D 감쇠",min=0,max=.12,step=.005,value=.035,readout_format=".3f")
        self.entry_ms = widgets.IntSlider(description="진입 ms",min=0,max=2500,step=20,value=700)
        self.entry_power = widgets.FloatSlider(description="진입 출력",min=.15,max=.35,step=.01,value=.30)
        self.ref_speed = widgets.FloatSlider(description="기준 cm/s",min=0,max=150,step=.5,value=0)
        self.route_settings = [self.continuous,self.kp,self.kd,self.entry_ms,self.entry_power,self.ref_speed,self.cruise,self.station,self.stop_y,self.min_size,self.track_ms,self.arrival_turn,self.turn_ms]
