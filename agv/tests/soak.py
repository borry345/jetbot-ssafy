"""Five-minute simulated camera/drive test. No JetBot imports."""
from mock_run import fixture, wait, Path, tempfile, time

with tempfile.TemporaryDirectory() as folder:
    a = fixture(Path(folder))
    try:
        a.on.click()
        wait(lambda:a.fresh() and a.rendered and not a.changing,20)
        a.arrival_turn.value = "right"
        a.turn_ms.value = 1100
        start = time.monotonic()
        loops = 0
        while time.monotonic()-start < 300:
            a.buttons["turntest"].click()
            wait(lambda:a.robot.running)
            n = a.display_count
            time.sleep(.65)
            assert a.display_count > n and a.fresh()
            wait(lambda:not a.busy)
            assert not a.robot.running
            loops += 1
            if loops%15==0:
                print("cycles",loops,"frames",a.count,"shown",a.display_count,flush=True)
        print("PASS",loops,a.count,a.display_count)
    finally:
        a.shutdown()
