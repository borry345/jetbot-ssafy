"""Arrival is confirmed on three different inference frames, then a bounded entry."""
class Station:
    def __init__(self,threshold,entry_ms):
        self.threshold = threshold
        self.seconds = entry_ms/1000.
        self.hits = 0
        self.last = -1
        self.near = False
        self.end = None
        self.state = "cruise"
        self.misses = 0

    def observe(self,stamp,close,cy,now):
        if self.end is not None or stamp<=self.last:
            return
        self.last = stamp
        self.misses = 0 if cy else self.misses+1
        if cy>=self.threshold-55:
            self.near = True
        elif cy and cy<self.threshold-75:
            self.near = False
        self.hits = self.hits+1 if close else 0
        if self.hits>=3:
            self.state = "entry"
        elif close:
            self.state = "confirm"
        elif self.near and self.misses>=2:
            self.state = "lost_target"
        else:
            self.state = "approach" if self.near else "cruise"

    def start_entry(self,now):
        if self.end is None:
            self.end = now+self.seconds

    def complete(self,now):
        return self.end is not None and now>=self.end
