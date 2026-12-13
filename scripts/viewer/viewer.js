import {worldView} from "./scene.js";

const $ = id => document.getElementById(id);
const world = worldView($("world"));
const result = ok => ok ? "Success" : "Failure";
const seconds = tick => (tick / meta.config.physics_hz).toFixed(3) + " s";
let library, current, meta, tracks, cameras, charts, entries;
let index = 0, timer, pending, generation = 0;

function add(parent, tag, text, className) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  parent.append(el);
  return el;
}

async function get(path, signal) {
  const response = await fetch(path, {signal});
  if (!response.ok) throw Error("Could not read " + path + ". Check the recording files.");
  return response;
}

function error(e) {
  if (e.name === "AbortError") return;
  pause();
  $("message").textContent = e.message;
  $("message").hidden = false;
}

function browse(show) {
  $("library").hidden = !show;
  $("browse").setAttribute("aria-expanded", show);
}

function filter() {
  const fields = [...new FormData($("filters"))];
  const items = library.filter(item => fields.every(([key, value]) => !value || String(item[key]) === value));
  $("count").value = items.length + " / " + library.length;
  $("episodes").replaceChildren();
  if (!items.length) add($("episodes"), "p", "No matching episodes. Clear a filter to see more.");
  for (const item of items) {
    const button = add($("episodes"), "button");
    button.title = item.name;
    button.setAttribute("aria-current", current === item.id);
    add(button, "b", item.result, item.result.toLowerCase());
    add(button, "strong", item.task);
    add(button, "small", item.robot + " · Seed " + item.seed + " · " + (item.run || item.source) +
        (item.failure_category ? " · " + item.failure_category : ""));
    button.onclick = () => {
      if (innerWidth <= 900) browse(false);
      openEpisode(item.id);
    };
  }
}

function cameraGrid() {
  $("cameras").replaceChildren();
  cameras = meta.cameras.map(name => ["RGB", "Depth · 0–3 m"].map(type => {
    const panel = add($("cameras"), "div", null, "camera");
    const canvas = add(panel, "canvas");
    add(panel, "span", name + " / " + type);
    return {canvas, status: add(panel, "output"), ctx: canvas.getContext("2d")};
  }));
}

// Raw RGB bytes and little-endian float32 depth. Keep the original values for probing.
function images(buffer) {
  const data = new DataView(buffer);
  const length = data.getUint32(0, true);
  let offset = 4 + length;
  const sizes = JSON.parse(new TextDecoder().decode(buffer.slice(4, offset)));
  for (const [i, size] of sizes.entries()) {
    const [color, depth] = cameras[i];
    for (const panel of cameras[i]) {
      panel.canvas.width = size ? size[1] : 640;
      panel.canvas.height = size ? size[0] : 480;
      panel.status.value = size ? "" : "Frame dropped";
      panel.canvas.onpointermove = null;
      panel.canvas.onpointerleave = null;
    }
    if (!size) continue;
    const [h, w] = size, n = w*h;
    const rgb = new Uint8Array(buffer, offset, 3*n);
    offset += 3*n;
    const meters = new DataView(buffer, offset, 4*n);
    offset += 4*n;
    const a = color.ctx.createImageData(w,h), b = depth.ctx.createImageData(w,h);
    for (let j = 0; j < n; j++) {
      const k = 4*j;
      a.data[k] = rgb[3*j];
      a.data[k+1] = rgb[3*j+1];
      a.data[k+2] = rgb[3*j+2];
      a.data[k+3] = 255;
      const z = meters.getFloat32(k, true);
      if (!(z > 0 && isFinite(z))) continue;
      const t = Math.min(z/3, 1);
      b.data[k] = 249 - 450*t;
      b.data[k+1] = 234 - 211*t;
      b.data[k+2] = 63 + 146*(1 - Math.abs(2*t-1));
      b.data[k+3] = 255;
    }
    color.ctx.putImageData(a,0,0);
    depth.ctx.putImageData(b,0,0);
    depth.canvas.onpointermove = e => {
      const cw = depth.canvas.clientWidth, ch = depth.canvas.clientHeight;
      const scale = Math.min(cw/w, ch/h);
      const x = Math.floor((e.offsetX-cw/2)/scale + w/2);
      const y = Math.floor((e.offsetY-ch/2)/scale + h/2);
      const z = x>=0 && y>=0 && x<w && y<h ? meters.getFloat32((y*w+x)*4,true) : null;
      depth.status.value = z > 0 && isFinite(z) ? z.toFixed(3) + " m" : "";
    };
    depth.canvas.onpointerleave = () => { depth.status.value = ""; };
  }
}

function closest(tick) {
  const i = tracks.tick.findIndex(t => t >= tick);
  return i < 0 ? tracks.tick.length-1 : i;
}

function ledger() {
  const {config, verdict} = meta;
  const rows = [];
  const mark = (tick, kind, label) => rows.push({tick, kind, label});
  for (const e of verdict.events) {
    const spec = config.events.find(item => item.seq === e.seq);
    const id = e.task ? e.task + "@" + e.rev : e.device;
    mark(e.tick, "event", e.op + " " + id + " · " + (spec?.text || e.mode || ""));
    if (e.ack_ticks != null) {
      mark(e.tick+e.ack_ticks, "ack", id + (e.timely ? " acknowledged" : " acknowledged late"));
    } else if (e.ack_required) {
      mark(Math.min(config.end_tick, e.tick+config.task_ack_limit_ticks), "ack", id + " missing acknowledgment");
    }
    if (e.verified_tick != null) mark(e.verified_tick, "check", id + " first verified");
    if (e.final != null && !e.retired_by) mark(config.end_tick, "check", id + (e.final ? " passed" : " failed"));
  }
  const history = verdict.lift_history;
  if (history?.first_grasp_tick != null) mark(history.first_grasp_tick, "check", "First two-finger grasp");
  if (history?.first_collision) {
    const {tick, bodies} = history.first_collision;
    mark(tick, "check", "Contact · " + bodies.map(name => name || "world").join(" / "));
  }
  const rule = r => (r.always || r.forbid || r.require || []).join(" ");
  for (const r of verdict.checks) {
    const kind = r.always ? "always" : r.forbid ? "forbid" : "require";
    mark(r.tick ?? config.end_tick, "check", kind + " " + rule(r) + (r.outcome ? " passed" : " failed"));
  }
  for (const r of verdict.violations) mark(r.tick, "violation", rule(r));
  $("verdict").textContent = JSON.stringify(verdict, null, 2);
  $("summary").textContent = verdict.passed + " / " + verdict.active + " active goals passed";
  $("markers").replaceChildren();
  $("log").replaceChildren();
  entries = rows.sort((a,b) => a.tick-b.tick).map(({tick, kind, label}) => {
    const pin = add($("markers"), "button", null, kind);
    pin.style.left = tick/config.end_tick*100 + "%";
    pin.style.top = ["event","ack","check","violation"].indexOf(kind)*5 + "px";
    pin.title = seconds(tick) + " · " + kind + " · " + label;
    pin.setAttribute("aria-label", pin.title);
    const button = add($("log"), "button", null, kind);
    add(button, "span", seconds(tick));
    const text = add(button, "span");
    add(text, "b", kind[0].toUpperCase() + kind.slice(1) + "  ");
    text.append(label);
    const frame = closest(tick);
    button.onclick = pin.onclick = () => seek(frame);
    return {button, frame};
  });
}

function plots() {
  $("plots").replaceChildren();
  const mode = $("mode").value;
  const channels = [];
  const column = (key,i) => tracks[key].map(row => row[i]);
  const channel = (name, actual, command) => channels.push({name, actual, command});
  const joints = meta.joints.length;
  if (mode.startsWith("Joint")) {
    const goal = mode === "Joint goal" ? "joint_target" : "action";
    meta.joints.forEach((name,i) => mode === "Joint velocity" ?
      channel(name + " · rad/s", column("dq",i)) :
      channel(name + " · rad", column("q",i), column(goal,i)));
    const width = column("action",joints).map((v,j) => tracks.gripper_valid[j] ? v : null);
    channel("Gripper · m", column("gripper",0), width);
  } else if (mode === "Action") {
    [...meta.joints.map(n => n + " · rad"),"Gripper · m","Forward · m/s","Yaw · rad/s"].forEach(
      (name,i) => channel(name, null, column("action",i)));
  } else if (mode === "TCP position") {
    ["X","Y","Z"].forEach((name,i) => channel(name+" · m", column("tcp",i),
      column("tcp_target",i).map((v,j) => tracks.tcp_valid[j] ? v : null)));
  } else {
    ["X · m","Y · m","Yaw · rad"].forEach((name,i) => channel(name, column("odometry",i)));
  }
  $("measured").hidden = !channels.some(c => c.actual);
  $("command").hidden = !channels.some(c => c.command);
  charts = channels.map(({name,actual,command}) => {
    const row = add($("plots"), "div", null, "plot");
    add(row,"span",name);
    const canvas = add(row,"canvas"), output = add(row,"output");
    const values = [...(actual || []), ...(command || [])].filter(Number.isFinite);
    const low = values.length ? Math.min(...values) : 0, high = values.length ? Math.max(...values) : 0;
    const span = Math.max(high-low, .001);
    row.title = "Range " + low.toFixed(4) + " to " + high.toFixed(4);
    canvas.onclick = e => seek(closest(e.offsetX/canvas.clientWidth * meta.config.end_tick));
    return () => {
      const w = canvas.width = 2*canvas.clientWidth, h = canvas.height = 2*canvas.clientHeight;
      const ctx = canvas.getContext("2d");
      const x = i => tracks.tick[i]/meta.config.end_tick*w;
      ctx.fillStyle = "#f4f8fb";
      ctx.fillRect(0,0,w,h);
      output.replaceChildren();
      for (const [data, color] of [[actual,"#1166bc"], [command,"#ba5d00"]]) {
        if (!data) continue;
        ctx.beginPath();
        let gap = true;
        data.forEach((v,i) => {
          if (v == null) { gap = true; return; }
          const y = h/2 - (v-(low+high)/2)/span*(h-16);
          if (gap) ctx.moveTo(x(i),y); else ctx.lineTo(x(i),y);
          gap = false;
        });
        ctx.lineWidth = 3;
        ctx.strokeStyle = color;
        if (data === command) ctx.setLineDash([9,5]);
        ctx.stroke();
        const value = data[index]?.toFixed(3).replace(/^-0\.000$/, "0.000") ?? "—";
        if (data === command) add(output,"span",(actual ? "\n" : "") + value);
        else output.append(value);
      }
      ctx.fillStyle = "#19354c";
      ctx.fillRect(x(index),0,2,h);
    };
  });
  charts.forEach(draw => draw());
}

function pause() {
  clearTimeout(timer);
  timer = null;
  $("play").textContent = "Play";
}

async function show(frame) {
  pending?.abort();
  const request = pending = new AbortController();
  try {
    const response = await get(current + "/frame/" + frame, request.signal);
    const buffer = await response.arrayBuffer();
    if (request !== pending) return;
    images(buffer);
    index = frame;
    const tick = tracks.tick[index];
    $("time").value = seconds(tick) + " / " + seconds(meta.config.end_tick);
    $("sample").textContent = "Frame " + (index+1) + " / " + meta.frames + " · Tick " + tick;
    $("scrub").value = tick;
    $("instruction").textContent = tracks.instruction[index] || "No active instruction";
    $("message").hidden = true;
    world.show(index);
    charts.forEach(draw => draw());
    for (const {button,frame} of entries) button.setAttribute("aria-current", frame === index);
  } catch (e) { error(e); }
}

function seek(frame) {
  pause();
  show(Math.max(0,Math.min(frame,meta.frames-1)));
}

function play() {
  if (timer != null) return pause();
  const start = index === meta.frames-1 ? 0 : index;
  const speed = Number($("speed").value) * meta.config.physics_hz / 1000;
  const epoch = performance.now() - tracks.tick[start] / speed;
  $("play").textContent = "Pause";
  async function advance(frame) {
    const id = timer;
    await show(frame);
    if (timer !== id) return;
    if (index === meta.frames-1) return pause();
    timer = setTimeout(() => advance(index+1), epoch + tracks.tick[index+1]/speed - performance.now());
  }
  timer = setTimeout(() => advance(start),0);
}

async function openEpisode(id) {
  pause();
  pending?.abort();
  const token = ++generation;
  current = id;
  filter();
  document.querySelector("article").hidden = true;
  $("message").hidden = true;
  try {
    const data = await (await get(id + "/samples")).json();
    if (token !== generation) return;
    ({meta,tracks} = data);
    index = 0;
    $("task").textContent = meta.task;
    $("meta").textContent = meta.robot + " · Seed " + meta.seed + " · " + meta.source + " · " + meta.fps + " Hz";
    const failure = meta.verdict.failure_category;
    $("result").textContent = result(meta.success) + (failure ? " · " + failure : "");
    $("result").className = result(meta.success).toLowerCase();
    $("scrub").max = meta.config.end_tick;
    document.querySelector("article").hidden = false;
    cameraGrid();
    ledger();
    plots();
    world.load(tracks);
    $("model").textContent = meta.privileged ? "Loading stored poses…" : "Trajectories only";
    await show(0);
    if (!meta.privileged || token !== generation) return;
    const model = await (await get(id + "/replay")).json();
    if (token !== generation) return;
    world.replay(model);
    $("model").textContent = "Stored poses · " + Object.keys(model.clouds).length + " bodies";
  } catch (e) { if (token === generation) error(e); }
}

async function init() {
  library = await (await get("index")).json();
  for (const item of library) item.result = result(item.success);
  for (const select of $("filters").querySelectorAll("select")) {
    select.add(new Option("All", ""));
    const choices = [...new Set(library.map(item => item[select.name]).filter(value => value !== ""))];
    if (select.name === "run") select.parentElement.hidden = !choices.length;
    choices.sort((a,b) => String(a).localeCompare(String(b), "en", {numeric:true}));
    choices.forEach(value => select.add(new Option(value,value)));
  }
  $("filters").onchange = filter;
  $("filters").onreset = () => setTimeout(filter);
  $("browse").onclick = () => browse($("library").hidden);
  browse(innerWidth > 900);
  $("mode").onchange = plots;
  $("fit").onclick = world.fit;
  $("play").onclick = play;
  $("prev").onclick = () => seek(index-1);
  $("next").onclick = () => seek(index+1);
  $("scrub").oninput = e => seek(closest(Number(e.target.value)));
  $("speed").onchange = () => { if (timer != null) {pause(); play();} };
  document.onkeydown = e => {
    if (!meta || ["SELECT","INPUT","BUTTON"].includes(e.target.tagName)) return;
    if (e.key === " ") { e.preventDefault(); play(); }
    if (e.key === "ArrowRight") seek(index+1);
    if (e.key === "ArrowLeft") seek(index-1);
  };
  new ResizeObserver(() => charts?.forEach(draw => draw())).observe($("plots"));
  await openEpisode((library.find(item => item.success) || library[0]).id);
}
init().catch(error);
