import cv2
import numpy as np
import torch
from models.runtime import load, device, dtype
from models.track_model import forward_track
track_weights = load("track")
LABELS = ("orange","green","line","purple","blue","red","yellow")
LINE_CONF, MARKER_CONF = 0.20, 0.33
def track_detect(frame):
    rgb = cv2.cvtColor(cv2.resize(frame,(320,320)),cv2.COLOR_BGR2RGB)
    t = torch.from_numpy(rgb.transpose(2,0,1).copy()).unsqueeze(0)
    with torch.no_grad():
        outputs = forward_track(t.to(device=device,dtype=dtype)/255.0,track_weights)
    proto = outputs[-1][0].float().cpu().numpy()
    mask = np.zeros((300,300),np.uint8)
    groups = [[] for _ in LABELS]
    for stride,out in zip((8,16,32),outputs[:3]):
        raw = out[0].float().cpu().numpy()
        prob = 1/(1+np.exp(-np.clip(raw[64:71],-50,50)))
        for y,x in zip(*np.where(prob.max(axis=0)>=LINE_CONF)):
            cls = int(prob[:,y,x].argmax())
            score = float(prob[cls,y,x])
            if cls!=2 and score<MARKER_CONF:
                continue
            logits = raw[:64,y,x].reshape(4,16)
            dist = np.exp(logits-logits.max(axis=1,keepdims=True))
            l,t,r,b = (dist/dist.sum(axis=1,keepdims=True)).dot(np.arange(16))
            scale = stride*300/320
            a = max(0,int(round((x+.5-l)*scale)))
            top = max(0,int(round((y+.5-t)*scale)))
            c = min(300,int(round((x+.5+r)*scale)))
            d = min(300,int(round((y+.5+b)*scale)))
            if c>a and d>top:
                groups[cls].append(([a,top,c-a,d-top],score,raw[71:,y,x]))
    markers = []
    for cls,items in enumerate(groups):
        if not items:
            continue
        boxes,scores,coeffs = zip(*items)
        keep = cv2.dnn.NMSBoxes(list(boxes),list(scores),LINE_CONF,.45)
        for idx in np.asarray(keep).flatten()[:25]:
            a,b,w,h = boxes[idx]
            if cls==2:
                pixels = coeffs[idx].dot(proto.reshape(32,-1)).reshape(proto.shape[1:])
                dense = cv2.resize(pixels,(300,300))
                mask[b:b+h,a:a+w] |= (dense[b:b+h,a:a+w]>0).astype(np.uint8)
            else:
                markers.append((LABELS[cls],scores[idx],(a,b,a+w,b+h)))
    return mask,markers

