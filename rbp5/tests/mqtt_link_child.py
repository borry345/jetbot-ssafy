"""강제 종료 테스트(T-18)가 자식 프로세스로 띄우는 스크립트. 전진 1건의 응답을 받으면 SENT를 출력하고 계속 돈다."""
import sys

from PySide6.QtCore import QCoreApplication

from agv_gui.config import MqttSettings
from agv_gui.domain.states import LinkState
from agv_gui.services.mqtt_agv_link import MqttAgvLink

app = QCoreApplication([])
link = MqttAgvLink("agv01", MqttSettings(port=int(sys.argv[1])))


def on_state(state):
    if state is LinkState.CONNECTED:
        link.send(1, {"cmd": "forward"})


def on_result(seq, ok, error):
    print("SENT" if ok else error, flush=True)


link.state_changed.connect(on_state)
link.command_result.connect(on_result)
link.open()
sys.exit(app.exec())
