"""Offline check against LabelMe linestrips. python tests/replay.py <dataset>"""
from pathlib import Path
import json,sys,time
import cv2,numpy as np,torch
torch.set_num_threads(3)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from control.line_follow import LineFollow, RouteState, JunctionIntent, trace_tape
from vision.fast_line import fast_path
from types import SimpleNamespace as NS


class Replay(LineFollow):
    command = None
    station = NS(value="yellow")
    stop_y = NS(value=190)
    min_size = NS(value=3.)
    mode = NS(value="off")


def run(root):
    model = Replay()
    times,errors = [],[]
    misses,large = [],[]
    for p in sorted(root.glob("*.png")):
        j = p.with_suffix(".json")
        if not j.is_file():
            continue
        obj = json.loads(j.read_text(encoding="utf-8-sig"))
        paths = [np.array(s["points"],np.int32) for s in obj["shapes"] if s["label"]=="line" and s["shape_type"]=="linestrip"]
        if not paths or (obj["imageWidth"],obj["imageHeight"])!=(300,300):
            continue
        frame = cv2.imdecode(np.fromfile(str(p),np.uint8),1)
        hint,_,_ = model.track_scene(frame,RouteState(),JunctionIntent(),0,None)
        now = time.perf_counter()
        line = fast_path(frame,hint,None,trace_tape)
        times.append((time.perf_counter()-now)*1000)
        if not line:
            misses.append(p.stem)
            continue
        mask = np.full((300,300),255,np.uint8)
        cv2.polylines(mask,paths,False,0,1)
        dist = cv2.distanceTransform(mask,cv2.DIST_L2,5)
        e = [dist[y,x] for x,y in line if y>=170]
        if e:
            errors.append(np.mean(e))
            if errors[-1]>10:
                large.append(p.stem)
    if not times or not errors:
        raise RuntimeError("No matching labeled frames")
    print("input",len(times),"matched",len(errors),"mean distance(px)",np.mean(errors),
          "p95(px)",np.percentile(errors,95),"CV median ms",np.median(times))
    print("missing",len(misses),misses,"over 10px",len(large),large)


if __name__=="__main__":
    run(Path(sys.argv[1]))
