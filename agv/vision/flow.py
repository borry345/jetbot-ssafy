"""Image motion in px/s only. Never used as an odometer or steering input."""
import cv2
import numpy as np


class ImageSpeed:
    def __init__(self):
        self.previous = None
        self.value = None

    def update(self,frame,stamp):
        if self.previous is not None and stamp-self.previous[0]<.095:
            return self.value
        img = cv2.cvtColor(frame[125:275,30:270],cv2.COLOR_BGR2GRAY)
        old = self.previous
        self.previous = stamp,img
        self.value = None
        if old is None or stamp-old[0]>.35:
            return None
        try:
            points = cv2.goodFeaturesToTrack(old[1],maxCorners=28,qualityLevel=.04,minDistance=10)
            if points is None or len(points)<5:
                return None
            nxt,ok,err = cv2.calcOpticalFlowPyrLK(old[1],img,points,None,winSize=(15,15),maxLevel=2)
            if nxt is None:
                return None
            good = ((ok!=0)&(err<16)).reshape(-1)
            offsets = (nxt-points).reshape(-1,2)[good]
            if len(offsets)>=5 and np.isfinite(offsets).all():
                self.value = round(float(np.median(offsets[:,1]))/(stamp-old[0]),2)
        except cv2.error:
            return None
        return self.value
