import json
import ipywidgets as w
from ui.panels import row,tip


class Stations:
    def station_panel(self):
        self.station_message = w.Label(layout=w.Layout(width="100%"))
        self.pass_label = w.Label("순환 0회 · 발판 통과 0회",layout=w.Layout(width="100%"))
        self.reverse_search = w.Checkbox(description="탐색 시 후진 허용 (후방 확인)",value=False,indent=False)
        self.search_ms = w.IntSlider(description="탐색 ms",min=50,max=160,step=10,value=90)
        self.search_enabled = w.Checkbox(description="라인 소실 시 능동 탐색",value=True,indent=False)
        self.route_settings += [self.reverse_search,self.search_ms,self.search_enabled]
        b = self.button
        return w.VBox([self.pass_label,row(self.search_enabled,self.reverse_search),self.search_ms,
            tip("자율주행은 목표 색을 랩 기준으로 사용합니다. 자동 탐색 중 짧은 전진과 회전이 가능합니다."),
            row(b("entry_test","진입 시험"),b("nudge_f","전진 100ms"),b("nudge_b","후진 100ms"),
                b("store_entry","이 색 설정 저장")),self.station_message])

    def load_station(self,change=None):
        self.entry_ms.value = 700
        self.entry_power.value = .30
        try:
            if self.station_file.exists():
                obj = json.loads(self.station_file.read_text(encoding="utf-8-sig"))
                pair = obj.get(self.station.value,{})
                ms,power = pair.get("ms",700),pair.get("power",.30)
                if not (type(ms) is int and 0<=ms<=2500 and .15<=power<=.35):
                    raise ValueError("진입 시간 및 출력 확인")
                self.entry_ms.value,self.entry_power.value = ms,power
            self.station_message.value = "{} · {} ms, 출력 {:.2f}".format(self.station.value,self.entry_ms.value,self.entry_power.value)
        except Exception as exc:
            self.station_message.value = "설정 오류 · 기본값 적용 · "+str(exc)

    def station_command(self,key):
        if key=="store_entry":
            p = self.station_file
            data = json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}
            data[self.station.value] = dict(ms=self.entry_ms.value,power=self.entry_power.value)
            p.parent.mkdir(parents=True,exist_ok=True)
            self.backup(p)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(data,indent=2),encoding="utf8")
            tmp.replace(p)
            self.load_station()
            self.status.value = "저장 완료 · "+self.station_message.value
            return
        ms = self.entry_ms.value if key=="entry_test" else 100
        speed = self.entry_power.value*(-1 if key=="nudge_b" else 1)
        if ms:
            self.wheel_pulse(speed,speed,ms/1000.,key)
        self.status.value = "시험 완료 · {} ms · 위치 확인 후 설정을 저장하세요".format(ms)
