"""Pixel-domain PD controller, with curvature feed-forward and slew limit."""
import math


class Steering:
    def __init__(self):
        self.prev = None
        self.d = self.left = self.right = 0.

    def step(self,path,now,cruise,kp,kd,cap=None,reverse=False):
        def x(y):
            return float(min(path,key=lambda p:abs(p[1]-y))[0])
        near,mid,far = x(240),x(192),x(138)
        offset = mid-150.
        heading = (far-near)/150.
        bend = abs(far-2*mid+near)/150.
        error = offset/150.
        dt = .04 if self.prev is None else max(.01,min(.12,now-self.prev[0]))
        change = 0 if self.prev is None else (error-self.prev[1])/dt
        self.prev = (now,error)
        self.d = .7*self.d+.3*max(-2.,min(2.,change))
        turn = kp*error+.40*heading+kd*self.d
        speed = min(.55,cruise)
        curve = min(1.,abs(turn)*1.8+bend*.75)
        speed *= 1.-.38*curve
        if cap is not None:
            speed = min(speed,cap)
        inner = max(.06,speed-abs(turn))
        left,right = (inner,speed) if turn<0 else (speed,inner)
        if reverse:
            left,right = right,left
        def slew(old,new):
            return min(new,old+dt*1.65) if new>=old else max(new,old-dt*3.5)
        self.left,self.right = slew(self.left,left),slew(self.right,right)
        if cap is not None:
            self.left,self.right = min(self.left,cap),min(self.right,cap)
        return self.left,self.right,dict(line_error_px=offset,heading_deg=round(math.degrees(math.atan2(far-near,102)),2),
                                         curvature=bend,steering=turn)
