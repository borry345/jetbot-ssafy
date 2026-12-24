from threading import Thread, Lock
from time import monotonic, sleep, strftime
import cv2
from vision.calibration import undistort_frame


def jpeg(frame):
    ok, data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    if not ok:
        raise RuntimeError("JPEG 변환 실패")
    return data.tobytes()


class CameraService:
    def init_camera(self, factory):
        self.factory = factory
        self.lock, self.lifecycle = Lock(), Lock()
        self.camera = self.latest = None
        self.epoch = self.count = 0
        self.online = self.changing = self.frozen = False
        self.rendered = self.started = 0
        self.change_start = 0
        self.cam_message = "꺼짐"
        self.display_count = 0
        self.receive_fps = 0.
        self.auto_reconnect = True
        self.reconnect_at = None

    def fresh(self):
        item = self.latest
        return bool(self.online and item and monotonic()-item[0] < self.timeout)

    def camera_action(self, action):
        if self.done.is_set() or not self.lifecycle.acquire(False):
            return
        if action != "auto":
            self.auto_reconnect = True
        self.reconnect_at = None
        self.change_start = monotonic()
        self.changing = True
        self.stop("카메라 자동 복구 중" if action=="auto" else "카메라 전환")
        self.online = False
        self.epoch += 1
        self.latest = None
        self.cam_message = "연결 변경 중"
        self.controls()
        Thread(target=self.switch, args=(action,), daemon=True).start()

    def switch(self, action):
        try:
            self.view.value = self.live.value = b""
            self.rendered = 0
            self.info.value = "검출 대기"
            old = self.camera
            if old is not None:
                try:
                    old.unobserve(self.callback, names="value")
                except ValueError:
                    pass
                old.stop()
                if hasattr(self.factory, "clear_instance"):
                    cap = getattr(old, "cap", None)
                    if cap is not None and hasattr(cap, "release"):
                        cap.release()
                    self.factory.clear_instance()
                self.camera = None
            self.latest = None
            self.cam_message = "꺼짐"
            self.status.value = "카메라 꺼짐" if action=="off" else "카메라 연결 중"
            if action == "off" or self.done.is_set():
                return
            generation = self.epoch

            def incoming(change):
                frame = change["new"]
                if frame is not None and frame.shape[:2] == (300, 300):
                    with self.lock:
                        if generation == self.epoch:
                            self.latest = (monotonic(), frame.copy())
                            self.count += 1

            self.callback = incoming
            cam = self.factory.instance(width=300, height=300)
            self.camera = cam
            cam.observe(incoming, names="value")
            self.started = monotonic()
            self.online = True
            self.cam_message = "프레임 대기"
            self.pause.value = False
            # 일부 JetBot 버전은 stop 이후 같은 인스턴스를 반환한다.
            for _ in range(15):
                if self.latest or self.done.wait(.04):
                    break
            if not self.latest and not self.done.is_set() and hasattr(cam, "start"):
                thread = getattr(cam, "thread", None)
                if thread is None or not thread.is_alive():
                    cam.start()
            if action=="auto":
                self.trace("camera_reconnect",received=self.fresh())
                self.status.value = "카메라 복구 · 상태 확인 후 작업을 다시 선택하세요" if self.fresh() else "수신 대기 · 실패 시 재시작"
            elif not self.busy and self.fresh():
                self.status.value = "카메라 연결됨 · 이동 전 팔 위치와 트랙을 확인하세요"
        except Exception as exc:
            self.online = False
            self.cam_message = "카메라 오류 · " + str(exc)
            self.note(self.cam_message)
        finally:
            self.changing = False
            self.lifecycle.release()
            self.controls()

    def monitor(self):
        last = self.count
        start = monotonic()
        fps = 0
        prev = None
        while not self.done.wait(.05):
            now = monotonic()
            if now-start >= 1:
                fps = (self.count-last)/(now-start)
                last, start = self.count, now
                self.receive_fps = fps
            valid = self.fresh()
            stalled = self.online and not valid and now-self.started > self.timeout
            if stalled and not self.frozen:
                self.stop("영상 중단 · 바퀴 정지 후 수신 재확인")
                self.note(self.status.value)
                self.trace("camera_stall",epoch=self.epoch)
                if self.auto_reconnect:
                    self.reconnect_at = now+.55
            if valid:
                if self.frozen:
                    self.trace("camera_recovered",epoch=self.epoch)
                    self.status.value = "수신 복구 · 상태 확인 후 다시 명령하세요"
                self.reconnect_at = None
                if now-self.started>5:
                    self.auto_reconnect = True
            if (stalled and self.reconnect_at is not None and now>=self.reconnect_at
                    and not self.busy and not self.changing and self.auto_reconnect):
                self.auto_reconnect = False
                self.camera_action("auto")
            self.frozen = stalled
            if valid != prev:
                prev = valid
                self.controls()
            if now-getattr(self, "_report", 0) < .25:
                continue
            self._report = now
            item = self.latest
            if valid and item:
                msg = "수신 {:.1f} FPS · #{} · {:.0f} ms".format(fps, self.count, (now-item[0])*1000)
                if self.pause.value:
                    msg += " · 표시 일시정지"
                if self.rendered and self.mode.value != "off":
                    msg += "  |  검출 영상 {:.1f}초 전".format(max(0, now-self.rendered))
            else:
                msg = "영상 중단 · 재시작 필요" if stalled else self.cam_message
            if self.changing and now-self.change_start>5:
                msg = "드라이버 응답 지연 · 전원과 카메라 점유 확인 후 커널 재시작"
            self.health.value = msg

    def stream(self):
        previous = None
        while not self.done.wait(1./self.preview_fps.value):
            item = self.latest
            if not self.fresh() or not item or item[0] == previous or self.pause.value:
                continue
            try:
                previous, frame = item
                if self.correct.value:
                    frame = undistort_frame(frame)
                data = jpeg(frame)
                if previous >= self.started and self.online:
                    self.live.value = data
                    self.display_count += 1
            except Exception as exc:
                self.health.value = str(exc)

    def render(self, frame, stamp):
        if self.online and stamp >= self.started and not self.pause.value and self.mode.value != "off":
            self.view.value = jpeg(frame)
            self.rendered = stamp

    def photo(self):
        item = self.latest
        if not self.fresh() or not item:
            self.status.value = "저장할 새 영상이 없습니다"
            return
        path = self.root/"logs"/strftime("camera_%Y%m%d_%H%M%S.jpg")
        try:
            path.write_bytes(jpeg(item[1]))
            self.status.value = "원본 저장 · " + path.name
        except Exception as exc:
            self.status.value = str(exc)
