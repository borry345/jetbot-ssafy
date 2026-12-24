"""Compare mock motor on-time. Never interpret this as real travel speed."""
from mock_run import fixture,tempfile,Path,time,wait


def benchmark(a):
    a.mode.value="off"
    a.on.click()
    wait(lambda:a.fresh() and not a.changing)
    a.entry_ms.value = 0
    a.buttons["prepare"].click()
    wait(lambda:not a.busy)
    stamps = []
    send,stop = a.robot.set_motors,a.robot.stop
    def begin(l,r):
        if not a.robot.running:
            stamps.append([time.perf_counter(),None])
        send(l,r)
    def end():
        if a.robot.running:
            stamps[-1][1] = time.perf_counter()
        stop()
    a.robot.set_motors,a.robot.stop = begin,end
    def scene(img,route,junction,idx,previous):
        time.sleep(.4)
        return [(150,264),(150,192),(150,138)],idx>=8,220 if idx>=8 else 0
    a.track_scene = scene
    for mode in (False,True):
        stamps.clear()
        a.continuous.value = mode
        a.buttons["go"].click()
        wait(lambda:not a.busy,20)
        assert "목표 구역" in a.status.value,a.status.value
        total = stamps[-1][1]-stamps[0][0]
        moving = sum(e-b for b,e in stamps)
        print("continuous",mode,"intervals",len(stamps),"on seconds",round(moving,2),
              "window",round(total,2),"duty %",round(moving/total*100,1),flush=True)
        assert len(stamps)==(1 if mode else 8)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        app = fixture(Path(folder))
        try:
            benchmark(app)
        finally:
            app.shutdown()
