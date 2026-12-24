"""MQTT transport only: connect, reconnect, subscribe and publish. Never touches motors."""
import json
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic


def read_config(path):
    if not path.is_file():
        raise ValueError("config/{} 파일 없음".format(path.name))
    try:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError:
        raise ValueError("config/{} JSON 형식 오류".format(path.name))
    if not isinstance(obj,dict):
        raise ValueError("config/{} JSON 형식 오류".format(path.name))
    host,port,agv_id = obj.get("host"),obj.get("port",1883),obj.get("agv_id")
    if not isinstance(host,str) or not host.strip():
        raise ValueError("config/{}에 브로커 주소(host)를 입력하세요".format(path.name))
    if type(port) is not int or not 0<port<65536:
        raise ValueError("config/{}의 port 확인".format(path.name))
    if not isinstance(agv_id,str) or not agv_id or any(c in "/+#" or c.isspace() for c in agv_id):
        raise ValueError("config/{}의 agv_id 확인".format(path.name))
    return host.strip(),port,agv_id


def paho_client(client_id):
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        raise ValueError("paho-mqtt 미설치 · pip install paho-mqtt==1.6.1")
    return mqtt.Client(client_id=client_id,clean_session=True,protocol=mqtt.MQTTv311)


class MqttLink:
    """Received messages go to inbox as (epoch, receive time, payload, retained)."""
    def __init__(self,path,factory=None):
        self.path = path
        self.factory = factory or paho_client
        self.client = None
        self.inbox = Queue(maxsize=200)
        self.lost = Event()     # taken by the watchdog thread, which stops the wheels
        self.lost_reason = ""
        self.epoch = 0          # commands from an earlier connection are never driven
        self.session = 0        # counts disconnects only; streaming ends with its session
        self.frame = None       # (session, publish result) of the last camera frame
        self.connected = self.closed = False
        self.problem = ""       # reason the remote feature is unavailable
        self.state = "연결 대기"
        self.host = self.agv_id = ""
        self.port = 0

    def start(self):
        try:
            self.host,self.port,self.agv_id = read_config(self.path)
            client = self.factory("agv-"+self.agv_id)
            client.on_connect = self.on_connect
            client.on_disconnect = self.on_disconnect
            client.on_message = self.on_message
            client.suppress_exceptions = True
            client.reconnect_delay_set(1,5)
            client.connect_async(self.host,self.port,keepalive=5)
            client.loop_start()
            self.client = client
            self.state = "연결 중"
        except Exception as exc:
            self.problem = str(exc) or type(exc).__name__

    def topic(self,name):
        return "agv/{}/{}".format(self.agv_id,name)

    def on_connect(self,client,userdata,flags,rc):
        if self.closed:
            return
        if rc!=0:
            self.state = "연결 거부 (코드 {})".format(rc)
            return
        client.subscribe(self.topic("command"),qos=1)
        self.connected = True
        self.state = "연결됨"

    def on_disconnect(self,client,userdata,rc):
        was,self.connected = self.connected,False
        self.epoch += 1
        self.session += 1
        self.discard_drives()
        if self.closed:
            return
        if was:
            self.state = "연결 끊김 · 재접속 중"
            self.lost_reason = "MQTT 연결 끊김"
            self.lost.set()

    def on_message(self,client,userdata,message):
        if self.closed:
            return
        item = (self.epoch,monotonic(),bytes(message.payload),bool(message.retain))
        try:
            self.inbox.put_nowait(item)
        except Full:
            # The receiver is stuck: signal a stop of remote motion and start over.
            self.epoch += 1
            self.discard_drives(item)
            self.lost_reason = "원격 명령 처리 지연"
            self.lost.set()

    def discard_drives(self,*extra):
        """Empty the inbox but keep stops: a local task is not stopped by lost itself."""
        items = []
        while True:
            try:
                items.append(self.inbox.get_nowait())
            except Empty:
                break
        for item in [x for x in items+list(extra) if b"stop" in x[2]][-100:]:
            self.inbox.put_nowait(item)

    def clear(self):
        while True:
            try:
                self.inbox.get_nowait()
            except Empty:
                return

    def publish(self,name,obj):
        if not self.connected or self.closed:
            return False
        text = json.dumps(obj,ensure_ascii=False,allow_nan=False)
        self.client.publish(self.topic(name),text,qos=0,retain=False)
        return True

    def frame_ready(self):
        """False while the previous frame is still waiting to be written to the socket."""
        if not self.connected or self.closed:
            return False
        if self.frame is None or self.frame[0]!=self.session:
            return True
        info = self.frame[1]
        return info.rc!=0 or info.is_published()

    def publish_frame(self,data):
        session = self.session
        self.frame = session,self.client.publish(self.topic("camera"),data,qos=0,retain=False)

    def close(self):
        """Return False when the network thread did not end in time (it is a daemon)."""
        if self.closed:
            return True
        self.closed = True
        self.connected = False
        self.state = "종료됨"
        self.clear()
        if self.client is None:
            return True
        def end():
            try:
                self.client.disconnect()
            finally:
                self.client.loop_stop()
        # loop_stop has no timeout of its own and may wait for a pending connect.
        thread = Thread(target=end,daemon=True)
        thread.start()
        thread.join(6)
        return not thread.is_alive()
