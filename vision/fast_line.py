"""Trace a thin dark stripe on fresh raw frames, guided by the current route."""
import cv2
import numpy as np

KERNEL = cv2.getStructuringElement(cv2.MORPH_RECT,(65,1))
YS = np.arange(264,103,-8)


def stripe_rows(frame,shadow=False):
    b,g,r = cv2.split(frame[YS])
    gray = cv2.cvtColor(frame[YS],cv2.COLOR_BGR2GRAY) if shadow else cv2.max(cv2.max(b,g),r)
    dark = (gray<=135) & (cv2.morphologyEx(gray,cv2.MORPH_BLACKHAT,KERNEL)>=12)
    if not shadow:
        dark = cv2.morphologyEx(dark.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((1,5),np.uint8))
    edges = np.diff(np.pad(dark.astype(np.int16),((0,0),(1,1)),mode="constant"),axis=1)
    r,a = np.where(edges==1)
    _,b = np.where(edges==-1)
    rows = [[] for y in YS]
    for i,start,end in zip(r.tolist(),a.tolist(),b.tolist()):
        if (2 if shadow else 4)<=end-start<=(50 if shadow else 60) and start>=7 and end<=293:
            rows[i].append(((start+end-1)//2,int(YS[i])))
    return rows


def fast_path(frame,hint,previous,trace):
    if not hint:
        return None
    ref = hint[0][0] if previous is None else previous
    _,paths = trace(stripe_rows(frame),300,ref)
    def cost(p):
        def x(points,y):
            return min(points,key=lambda pair:abs(pair[1]-y))[0]
        return sum(abs(x(p,y)-x(hint,y)) for y in (240,192,144)) + .6*abs(p[0][0]-ref)
    for shadow in (False,True):
        if shadow:
            _,paths = trace(stripe_rows(frame,True),300,ref)
        if paths:
            path = min(paths,key=cost)
            if abs(path[0][0]-ref)<=52 and abs(path[0][0]-hint[0][0])<=72:
                return path
    return None
