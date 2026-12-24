import numpy as np
import json
from pathlib import Path


class PickPlace:
    def write_ref(self, done, pose, pending, pending_pose):
        payload = dict(target=None if done is None else done.tolist(),pose=pose,
                       pending=pending,pending_pose=pending_pose)
        self.backup(self.REF_PATH)
        tmp = self.REF_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload,indent=2),encoding="utf-8")
        tmp.replace(self.REF_PATH)

    def read_ref(self):
        if not self.REF_PATH.exists():
            return None,None,[],None
        obj = json.loads(self.REF_PATH.read_text(encoding="utf-8-sig"))
        ref = obj["target"]
        for row in obj.get("pending",[])+([] if ref is None else [ref]):
            v = np.asarray(row,dtype=float)
            if v.shape!=(4,) or not np.isfinite(v).all() or min(v[2:])<=0:
                raise ValueError("저장된 기준 좌표 확인")
        return (None if ref is None else np.asarray(ref,dtype=float),
                obj.get("pose"),obj.get("pending",[]),obj.get("pending_pose"))

    def calibrate(self, p):
        if self.pending:
            self.compare_reference(p,self.pending_pose,True)
        self.prepare_search(p)
        self.status.value = "지우개 위치 측정 중"
        while True:
            values = self.sample(3)
            ref = np.median(values,axis=0)
            if (min(ref[2:])<=0 or np.max(np.abs(values[:,:2]-ref[:2]))>4
                    or np.max(np.abs(values[:,2:]/ref[2:]-1))>0.20):
                self.recover("jitter","등록 영상 흔들림 · 지우개를 고정하고 재측정",2)
                continue
            if self.pending:
                base = np.median(self.pending,axis=0)
                if max(abs(base[:2]-ref[:2]))>8 or max(abs(ref[2:]/base[2:]-1))>0.25:
                    self.recover("placement","기존 기준과 차이가 큼 · 배치 확인",1)
                    continue
            break
        self.trace("calibration",samples=values,median=ref,index=len(self.pending)+1)
        self.guard()
        rows = self.pending+[ref.tolist()]
        if len(rows)==5:
            fixed = np.median(rows,axis=0)
            self.write_ref(fixed,p,[],None)
            self.target,self.saved_pose,self.pending,self.pending_pose = fixed,p,[],None
            self.status.value = "5/5 저장 완료 · 정렬 시작 가능"
        else:
            self.write_ref(self.target,self.saved_pose,rows,p)
            self.pending,self.pending_pose = rows,p
            self.status.value = "{}/5 저장 · 초기 배치 후 다음 위치 등록".format(len(rows))

    def lift(self, p):
        self.brake()
        self.verify(self.search_pose(p))
        attempt = 0
        while True:
            self.status.value = "팔 접힘 · 집기 직전 위치 확인"
            points = self.sample(3)
            states = [self.position_state(v) for v in points]
            center = np.median(points,axis=0)
            self.trace("pre_grasp",attempt=attempt+1,points=points,states=states)
            angles = self.sample_angles
            fits = [self.grip_fits(v,a) for v,a in zip(points,angles)]
            self.trace("grip_fit",angles=angles,accepted=fits,jaw_px=self.jaw_px.value)
            if (fits[-1] and sum(fits)>=2 and self.grip_fits(center,angles[-1])):
                break
            attempt += 1
            if attempt>2:
                self.recover("grasp_shift","집기 직전 위치 이탈 · 재정렬 필요",0,True)
                attempt = 0
            self.guard()
            self.trace("grasp_realign",attempt=attempt,delta=center-self.target)
            self.align(p)
        self.brake()
        self.guard()
        self.status.value = "정렬 확정 · 팔을 앞으로 이동"
        grip = self.grip_pose(p)
        self.check_goal(1,grip["up1"])
        self.check_goal(1,grip["down1"])
        self.trace("pan_grasp",up1=grip["up1"],down1=grip["down1"])
        self.set_pose(grip,"up")
        self.verify(grip)
        self.guard()
        self.set_pose(grip,"down")
        self.cancel.wait(0.3)
        self.guard()
        self.carrying = True
        self.grasp_close(p)
        self.cancel.wait(0.35)
        if getattr(self,"_pan_offset",0):
            self.set_pose(self.search_pose(p),"up")
            self.guard()
        self.raise_arm(p)
        self._pan_offset = 0
        self.status.value = "팔 올림 완료 · 파지 확인 후 내려놓기"

    def release(self,p,key="release"):
        poses = json.loads(self.POSE_FILE.read_text(encoding="utf-8-sig"))["poses"]
        if "place_closed" not in poses:
            fallback = self.root/"config"/"v4"/"jetank_pose_manual.json"
            if not fallback.exists():
                fallback = Path(__file__).resolve().parents[1]/"config"/"v4"/"jetank_pose_manual.json"
            poses = json.loads(fallback.read_text(encoding="utf8"))["poses"]
        down = {i:poses["place_closed"][str(i)] for i in range(1,6)}
        opened = {i:poses["place_open"][str(i)] for i in range(1,6)}
        down[1] = opened[1] = 900
        if any(opened[i]!=down[i] for i in (1,2,3,5)):
            raise ValueError("내려놓기 두 자세는 집게 ID 4만 달라야 합니다")
        opened[4] = p["opened"]
        for i,value in down.items():
            if type(value) is not int:
                raise ValueError("내려놓기 위치값 확인")
            self.check_goal(i,value)
        self.check_goal(4,p["opened"])
        if abs(down[4]-p["opened"])<=8:
            raise ValueError("내려놓기 열림과 닫힘 간격 확인")
        self.trace("place_start",targets={i:down[i] for i in (1,2,3,5)},
                   held_grip=self.read_position(4),open_target=opened[4])
        if key!="place_release":
            self.carrying = True
            # Preserve the existing grip (including contact-limited holding).
            self.move_arm(down)
            self.move(5,down[5])
            self.cancel.wait(.3)
            self.guard()
            if key=="place_hold":
                self.status.value = "짐 내림 완료 · 집게 닫힘 유지"
                return
        for i in (1,2,3,5):
            actual = self.read_position(i)
            if abs(actual-down[i])>self.tolerance(i):
                if abs(actual-down[i])>self.limit(i) or key=="place_release":
                    raise RuntimeError("ID {} 실제 {} · 짐 내리기 후 제자리 열기를 누르세요".format(i,actual))
                self.move(i,down[i])
        self.guard()
        self.move(4,opened[4])
        self.carrying = False
        self.trace("place_complete",actual=self.snapshot())
        if key=="release":
            self.cancel.wait(.2)
            self.guard()
            self.standby(p)
            self.status.value = "내려놓기 완료 · 빈손 대기 자세"
        else:
            self.status.value = "제자리에서 집게 열림"
