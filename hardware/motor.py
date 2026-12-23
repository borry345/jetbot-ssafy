SETTLE = 0.35
DIRECTIONS = {"left":(-1,1),"right":(1,-1),"forward":(1,1),"back":(-1,-1)}



class Motor:
    def drive_command(self, action, boost=0):
        speed = self.turn_power.value if action in ("left","right") else self.drive_power.value
        speed = min(0.55, speed + 0.035*boost)
        if action=="back":
            speed = min(speed,0.36)
        if action in ("left","right") and self.reverse_turn.value:
            action = "right" if action=="left" else "left"
        return tuple(sign*speed for sign in DIRECTIONS[action])

    def pulse(self, action,duration,boost=0):
        cmd = self.drive_command(action,boost)
        self.motion.value = "{} · L {:+.2f} / R {:+.2f} · {:.0f}ms".format(action,cmd[0],cmd[1],duration*1000)
        self.wheel_pulse(cmd[0],cmd[1],duration,action)
        self.cancel.wait(.19 if duration>.12 else .24)
        self.guard()

