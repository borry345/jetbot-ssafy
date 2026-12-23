import cv2
import numpy as np
import torch
from models.runtime import load, device, dtype
from models.eraser_model import forward_eraser
from vision.calibration import K, D, new_K
weights = load("eraser")
CONF = 0.40
INPUT_SIZE = 448


def normalized_color(image):
    v = image.max(axis=2).astype(np.float32)
    gain = np.clip(155. / np.maximum(v,1.),1.,2.4)
    gain[v<38] = 0.
    return image.astype(np.float32)*gain[:,:,None]


def eraser_outline(image,box):
    x,y,r,t = map(int,box[:4])
    w,h = r-x,t-y
    if min(w,h)<10 or min(x,y,299-r,299-t)<2:
        return None
    left,top = max(0,x-4),max(0,y-4)
    patch = image[top:t+5,left:r+5]
    b,g,red = cv2.split(normalized_color(cv2.GaussianBlur(patch,(3,3),0)))
    warm = (red-g>=16)&(red-b>=9)&(g-b<=1.25*(red-g))
    violet = (red-g>=11)&(b-g>=16)&(b-g<=3.5*(red-g))
    mask = cv2.morphologyEx((warm|violet).astype(np.uint8),cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    for c in sorted(cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[-2],
                    key=cv2.contourArea,reverse=True):
        area = cv2.contourArea(c)
        if area<.32*w*h:
            break
        rect = cv2.minAreaRect(c)
        a,d = sorted(rect[1])
        cx,cy = np.array(rect[0])+[left,top]
        if (a<7 or d<1.12*a or area<.74*a*d or d>110 or
                abs(cx-(x+r)/2)>.18*w or abs(cy-(y+t)/2)>.18*h):
            continue
        bx,by,bw,bh = cv2.boundingRect(c)
        if min(bx,by,mask.shape[1]-bx-bw,mask.shape[0]-by-bh)<1:
            continue
        polygon = cv2.boxPoints(rect)+[left,top]
        edge = max(np.diff(polygon,axis=0),key=np.linalg.norm)
        angle = (float(np.degrees(np.arctan2(edge[1],edge[0])))+90)%180-90
        return polygon.round().astype(np.int32),angle,np.array([cx,cy+a/2,d,a])
    return None


def eraser_color(crop):
    # Median BGR in the central half limits contamination from the floor.
    h,w = crop.shape[:2]
    if min(h,w)<3:
        return None
    center = normalized_color(crop[h//4:h-h//4,w//4:w-w//4])
    b,g,r = np.median(center,axis=(0,1))
    if np.mean(center[:,:,2]-center[:,:,1]>=5)<.75:
        return None
    if r-g>=16 and r-b>=9 and g-b<=1.25*(r-g):
        return "red"
    if r-g>=11 and b-g>=16 and b-g<=3.5*(r-g):
        return "purple"
    return None


def detect(frame):
    image = cv2.resize(frame, (INPUT_SIZE, INPUT_SIZE))
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    tensor = torch.from_numpy(rgb.transpose(2,0,1).copy()).unsqueeze(0)
    with torch.no_grad():
        outputs = forward_eraser(tensor.to(device=device, dtype=dtype) / 255.0, weights)
    rects, scores = [], []
    for stride, output in zip((8,16,32), outputs):
        raw = output[0].float().cpu().numpy()
        prob = 1 / (1 + np.exp(-np.clip(raw[64], -50, 50)))
        for y,x in zip(*np.where(prob >= CONF)):
            logits = raw[:64,y,x].reshape(4,16)
            dist = np.exp(logits-logits.max(axis=1,keepdims=True))
            l,t,r,b = (dist / dist.sum(axis=1,keepdims=True)).dot(np.arange(16))
            scale = stride * 300.0 / INPUT_SIZE
            a = max(0, int((x+0.5-l)*scale))
            top = max(0, int((y+0.5-t)*scale))
            c = min(299, int((x+0.5+r)*scale))
            bottom = min(299, int((y+0.5+b)*scale))
            if c>a and bottom>top:
                rects.append([a,top,c-a,bottom-top])
                scores.append(float(prob[y,x]))
    if not rects:
        return []
    keep = cv2.dnn.NMSBoxes(rects,scores,CONF,0.45)
    result = []
    for i in np.asarray(keep).flatten():
        a,b,w,h = rects[int(i)]
        if eraser_color(frame[b:b+h,a:a+w]) not in ("red","purple"):
            continue
        result.append(tuple(int(x) for x in corrected_bounds((a,b,a+w,b+h)))+(scores[int(i)],))
    return sorted(result,key=lambda x:x[4],reverse=True)

def corrected_bounds(box):
    x1,y1,x2,y2 = box
    xs,ys = np.meshgrid(np.linspace(x1,x2,7),np.linspace(y1,y2,7))
    points = np.stack((xs,ys),axis=-1).reshape(-1,1,2)
    points = cv2.fisheye.undistortPoints(points,K,D,P=new_K).reshape(-1,2)
    return (*np.floor(points.min(axis=0)).astype(int),
            *np.ceil(points.max(axis=0)).astype(int))


