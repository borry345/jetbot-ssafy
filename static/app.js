"use strict";

const STALE_MS = 5000;   // 이보다 오래 새 기록이 없으면 "연결 없음"
const GAP_MS = 3000;     // 이보다 벌어지면 그래프 선을 끊는다
const WINDOW_MS = 5 * 60 * 1000;
const KEEP = 300;
const MODES = { idle: "대기", remote: "원격 조종", auto: "작업 중" };
const STATES = { stop: "정지", forward: "전진", backward: "후진", left: "좌회전", right: "우회전", unknown: "알 수 없음" };

const $ = (id) => document.getElementById(id);
const records = new Map();   // id → 기록
let list = [];               // 시각 오름차순
let clockOffset = 0;         // 서버 시각 - 브라우저 시각
let serverUp = false;

const now = () => Date.now() + clockOffset;
const clock = (t) => new Date(t).toLocaleTimeString("ko-KR", { hour12: false });
const fixed = (v, digits) => (typeof v === "number" ? v.toFixed(digits) : "–");
const label = (map, key) => (key == null ? "–" : map[key] ?? key);
const yesNo = (v, yes, no) => (v == null ? "–" : v ? yes : no);
const text = (id, value) => { $(id).textContent = value; };

function merge(incoming) {
  for (const r of incoming) records.set(r.id, r);
  list = [...records.values()].sort((a, b) => a.t - b.t);
  for (const old of list.splice(0, Math.max(0, list.length - KEEP))) records.delete(old.id);
}

function renderLink() {
  const last = list.at(-1);
  const age = last ? Math.max(0, now() - last.t) : null;
  const live = serverUp && age !== null && age < STALE_MS;
  document.body.classList.toggle("offline", !live);
  let message = `연결됨 · ${(age / 1000).toFixed(0)}초 전`;
  if (!serverUp) message = "서버와 연결이 끊겼습니다";
  else if (age === null) message = "기록이 아직 없습니다";
  else if (!live) message = `연결 없음 · 마지막 수신 ${new Date(last.t).toLocaleString("ko-KR", { hour12: false })}`;
  text("link-text", message);
  if (!live) $("prompt").hidden = true;
}

function gauge(bar, value) {
  const size = Math.min(Math.abs(value ?? 0), 1) * 50;
  bar.style.width = `${size}%`;
  bar.style.left = `${value < 0 ? 50 - size : 50}%`;
}

function renderCurrent() {
  const d = list.at(-1)?.data;
  if (!d) return;
  text("task", d.task ?? "–");
  text("mode", label(MODES, d.mode));
  $("mode").classList.toggle("on", d.mode === "auto" || d.mode === "remote");
  text("state", label(STATES, d.state));
  text("result", d.result === "" ? "없음" : d.result ?? "–");
  text("last-stop", d.last_stop || "–");
  text("left", fixed(d.left_power, 2));
  text("right", fixed(d.right_power, 2));
  gauge($("left-bar"), d.left_power);
  gauge($("right-bar"), d.right_power);
  text("carrying", yesNo(d.carrying, "있음", "없음"));
  text("fps", fixed(d.camera_fps, 1));
  text("stream", yesNo(d.stream, "영상 송출 켜짐", "영상 송출 꺼짐"));

  for (const [id, power] of [["wheel-l", d.left_power], ["wheel-r", d.right_power]]) {
    $(id).classList.toggle("fwd", power > 0);
    $(id).classList.toggle("rev", power < 0);
  }
  for (const way of ["forward", "backward", "left", "right"]) $(`arrow-${way}`).classList.toggle("on", d.state === way);
  $("cargo").classList.toggle("on", d.carrying === true);

  $("prompt").hidden = !d.prompt;
  text("prompt-text", d.prompt ?? "");
  text("prompt-choices", d.prompt_choices ? `선택지: ${d.prompt_choices} (AGV 관제 프로그램에서 응답)` : "");
}

function cell(row, value, className) {
  const td = row.insertCell();
  td.textContent = value;
  if (className) td.className = className;
}

function renderTable() {
  const body = $("rows");
  body.replaceChildren();
  for (const r of list.slice(-30).reverse()) {
    const row = body.insertRow();
    const d = r.data;
    cell(row, clock(r.t));
    cell(row, r.seq ?? "–");
    cell(row, label(MODES, d.mode));
    cell(row, label(STATES, d.state));
    cell(row, d.task ?? "–");
    cell(row, fixed(d.left_power, 2), "num");
    cell(row, fixed(d.right_power, 2), "num");
    cell(row, yesNo(d.carrying, "있음", "없음"));
    cell(row, fixed(d.camera_fps, 1), "num");
  }
  text("count", `화면에 보관 중 ${list.length}건 · 표는 최근 30건`);
}

function svg(name, attrs, parent) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  parent?.append(el);
  return el;
}

// 최근 5분 선 그래프. 값이 없거나 수신이 끊긴 구간은 선을 잇지 않는다.
function makeChart(host, series, scale) {
  const root = svg("svg", {}, host);
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  host.append(tip);
  let hoverX = null;

  function draw() {
    const width = host.clientWidth, height = host.clientHeight;
    if (!width) return;
    const left = 34, right = 8, top = 8, bottom = 20;
    // 수신이 끊기면 마지막 수신 시점에서 멈춰, 그 직전 5분을 계속 보여 준다.
    const last = list.at(-1);
    const stale = last && now() - last.t >= STALE_MS;
    const end = stale ? last.t : now(), start = end - WINDOW_MS;
    const points = list.filter((r) => r.t >= start);
    const [min, max] = scale(points);
    const x = (t) => left + ((Math.min(t, end) - start) / WINDOW_MS) * (width - left - right);
    const y = (v) => top + ((max - Math.min(max, Math.max(min, v))) / (max - min)) * (height - top - bottom);
    root.setAttribute("viewBox", `0 0 ${width} ${height}`);
    root.replaceChildren();

    for (const v of [min, (min + max) / 2, max]) {
      svg("line", { x1: left, x2: width - right, y1: y(v), y2: y(v), class: v === 0 ? "base" : "grid" }, root);
      svg("text", { x: left - 6, y: y(v) + 4, "text-anchor": "end" }, root).textContent = Number(v.toFixed(2));
    }
    for (const [ago, name] of [[5, "5분 전"], [2.5, "2분 30초 전"], [0, stale ? `마지막 수신 ${clock(end)}` : "지금"]]) {
      if (ago === 2.5 && width < 450) continue; // 좁으면 라벨이 겹친다
      const anchor = ago === 5 ? "start" : ago === 0 ? "end" : "middle";
      svg("text", { x: x(end - ago * 60000), y: height - 5, "text-anchor": anchor }, root).textContent = name;
    }
    for (const { key, color } of series) {
      let path = "", previous = null;
      for (const r of points) {
        const v = r.data[key];
        if (typeof v !== "number") { previous = null; continue; }
        const move = previous === null || r.t - previous > GAP_MS;
        path += `${move ? "M" : "L"}${x(r.t).toFixed(1)} ${y(v).toFixed(1)}`;
        if (move) path += "h0.01"; // 한 점만 있어도 보이게
        previous = r.t;
      }
      svg("path", { d: path, class: "series", stroke: `var(${color})` }, root);
    }

    tip.hidden = true;
    if (hoverX === null || !points.length) return;
    const near = points.reduce((a, b) => (Math.abs(x(b.t) - hoverX) < Math.abs(x(a.t) - hoverX) ? b : a));
    svg("line", { x1: x(near.t), x2: x(near.t), y1: top, y2: height - bottom, class: "cross" }, root);
    tip.textContent = [clock(near.t), ...series.map((s) => `${s.name} ${fixed(near.data[s.key], s.digits)}`)].join("  ·  ");
    tip.hidden = false;
    tip.style.left = `${Math.max(0, Math.min(x(near.t) + 8, width - tip.offsetWidth))}px`;
  }

  host.addEventListener("pointermove", (e) => { hoverX = e.clientX - host.getBoundingClientRect().left; draw(); });
  host.addEventListener("pointerleave", () => { hoverX = null; draw(); });
  return draw;
}

const charts = [
  makeChart($("power-chart"),
    [{ key: "left_power", name: "왼쪽", color: "--s1", digits: 2 }, { key: "right_power", name: "오른쪽", color: "--s2", digits: 2 }],
    (points) => {
      const peak = Math.max(0.5, ...points.flatMap((r) => [Math.abs(r.data.left_power ?? 0), Math.abs(r.data.right_power ?? 0)]));
      const limit = Math.ceil(peak * 2) / 2;
      return [-limit, limit];
    }),
  makeChart($("fps-chart"),
    [{ key: "camera_fps", name: "fps", color: "--s1", digits: 1 }],
    (points) => [0, Math.ceil(Math.max(10, ...points.map((r) => r.data.camera_fps ?? 0)) / 10) * 10]),
];

function render() {
  renderCurrent();
  renderTable();
  renderLink();
  charts.forEach((draw) => draw());
}

function fault(message) {
  $("fault").hidden = !message;
  text("fault", message);
}

const source = new EventSource("/events");
function on(name, handle) {
  source.addEventListener(name, (event) => {
    const payload = JSON.parse(event.data);
    clockOffset = payload.now - Date.now();
    serverUp = true;
    handle(payload);
  });
}
on("snapshot", (p) => {
  records.clear();
  merge(p.records);
  text("agv", p.agv);
  document.title = `${p.agv} 관제`;
  $("demo").hidden = !p.demo;
  fault(p.error);
  render();
});
on("records", (p) => { merge(p.records); fault(""); render(); });
on("fault", (p) => fault(p.message));
on("ping", () => {});
source.onerror = () => { serverUp = false; renderLink(); };

// 새 기록이 없어도 "몇 초 전"과 그래프의 시간 축은 흐른다.
setInterval(() => { renderLink(); charts.forEach((draw) => draw()); }, 1000);
addEventListener("resize", () => charts.forEach((draw) => draw()));
