"""Read JSONL diagnostics without loading JetBot, PyTorch or widgets."""
from pathlib import Path
import json
from collections import Counter, deque


def summarize(path):
    stats = {}
    totals = Counter()
    causes = Counter()
    recent = deque(maxlen=5)
    worst_latency = 0
    with Path(path).open(encoding="utf8") as src:
        for line in src:
            try:
                e = json.loads(line)
            except ValueError:
                totals["invalid"] += 1
                continue
            name = e.get("event")
            totals[name] += 1
            if name=="recovery":
                causes[e["reason"]] += 1
            if name=="servo_result":
                i = e["id"]
                stat = stats.setdefault(i,Counter())
                stat["attempts"] += 1
                stat["retries"] += int(e["attempt"]>1)
                stat["max_abs"] = max(stat["max_abs"], abs(e["error"]))
                stat["last_error"] = e["error"]
                stat["last_goal"] = e["goal"]
                stat["last_actual"] = e["actual"]
            if name in ("track","detection"):
                worst_latency = max(worst_latency,e.get("inference_ms",0))
                if name=="detection" and not e.get("boxes"):
                    totals["miss"] += 1
            if name=="route" and not e.get("line"):
                totals["lost"] += 1
            if name in ("failure","decision","hold_failed","stop"):
                recent.append("{} {} · {} {}".format(e["time"][11:19],e.get("command") or "-",e.get("choice",""),e.get("error",e.get("reason",""))))
    rows = ["작업 {}회 · 중단/오류 {}회 · 오차 승인 {}회".format(totals["start"],totals["failure"],totals["servo_override"])]
    for i,v in sorted(stats.items()):
        rows.append("ID {}  최근 목표 {} / 실측 {} / 오차 {:+d}  · 최대 절대오차 {}  · 명령 {}회 중 재시도 {}회".format(
            i,v["last_goal"],v["last_actual"],v["last_error"],v["max_abs"],v["attempts"],v["retries"]))
    rows.append("바퀴 명령 {}회 · 라인 없음 {}회 · 지우개 미검출 {}회 · 최대 추론 지연 {} ms".format(
        totals["wheel_request"],totals["lost"],totals["miss"],worst_latency))
    rows.append("복구 판단 {}회 · 재검사 선택 {}회 · 수동 보정 {}회 · 서보 통신 복구 {}회".format(
        totals["recovery"],totals["resume"],totals["manual_adjust"],totals["servo_read_recovered"]))
    if causes:
        rows.append("복구 사유  "+" / ".join("{} ×{}".format(k,v) for k,v in causes.most_common()))
    if totals["invalid"]:
        rows.append("읽지 못한 줄 {}개".format(totals["invalid"]))
    return "\n".join(rows+list(recent))


if __name__=="__main__":
    import sys
    files = sorted((Path(__file__).resolve().parents[1]/"logs").glob("trace_*.jsonl"))
    if len(sys.argv)==1 and not files:
        raise SystemExit("기록 파일 없음")
    print(summarize(sys.argv[1] if len(sys.argv)>1 else files[-1]))
