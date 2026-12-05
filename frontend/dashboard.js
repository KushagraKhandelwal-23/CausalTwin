const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

function isLight() {
  return document.documentElement.getAttribute("data-theme") !== "dark";
}

function getPalette() {
  if (isLight()) {
    return {
      teal: "#0e9f6e",
      coral: "#e13b52",
      amber: "#d97706",
      blue: "#2563eb",
      accent: "#5b4df1",
      text: "#646175",
      ink: "#191825",
      grid: "rgba(91, 77, 241, 0.11)",
      canvasBg: "#fcfbf7",
      surface: "#f2f0e9",
      card: "#ffffff",
      cardBorder: "rgba(25, 24, 37, 0.14)",
      belt: "#edeae1",
      beltBorder: "#d6d1c4",
      alarmBg: "rgba(225, 59, 82, 0.08)",
      safeBg: "rgba(14, 159, 110, 0.08)",
      oscBg: "#faf8f2",
      pillBg: "#ffffff",
      jawFill: "#e8effd",
    };
  }
  return {
    teal: "#34d399",
    coral: "#fb7185",
    amber: "#fbbf24",
    blue: "#60a5fa",
    accent: "#818cf8",
    text: "#a1a7c0",
    ink: "#f3f4f8",
    grid: "rgba(165, 180, 252, 0.13)",
    canvasBg: "#121521",
    surface: "#1d2235",
    card: "#161a28",
    cardBorder: "rgba(165, 180, 252, 0.22)",
    belt: "#1d2336",
    beltBorder: "rgba(165, 180, 252, 0.28)",
    alarmBg: "rgba(251, 113, 133, 0.1)",
    safeBg: "rgba(52, 211, 153, 0.08)",
    oscBg: "#141827",
    pillBg: "#161a28",
    jawFill: "#1b2742",
  };
}

function setupCanvas(canvas, lw, lh) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const targetW = Math.round(lw * dpr);
  const targetH = Math.round(lh * dpr);
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW;
    canvas.height = targetH;
  }
  canvas.dataset.lw = String(lw);
  canvas.dataset.lh = String(lh);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, W: lw, H: lh };
}

const percent = (value) => `${(100 * value).toFixed(1)}%`;
const points = (value) => `${(value * 100).toFixed(1)} pp`;
const lerp = (a, b, t) => a + (b - a) * t;

async function request(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  return response.json();
}

function report(error) {
  $("#error").hidden = !error;
  $("#error").textContent = error ? error.message : "";
}

// Smooth number tweening for KPIs
const kpiValues = {};
function tweenText(id, targetVal, formatter) {
  const el = $(id);
  if (!el) return;
  const startVal = kpiValues[id] ?? targetVal;
  kpiValues[id] = targetVal;
  const startTime = performance.now();
  const duration = 360;
  function step(now) {
    const t = Math.min(1, (now - startTime) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = formatter(lerp(startVal, targetVal, eased));
    if (t < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

// Application reactive state
const state = {
  payload: { batch: 90, queue: 18, speed: 72, capacity: 64, reduction: 10, target: 0.25, floor: 62 },
  assessment: null,
  graph: null,
  validation: null,
  twinMode: "intervention",
  replaySyncActive: false,
  replaySnapshot: null,
  forecastAnim: { from: null, to: null, start: 0 },
  hoveredNode: null,
  hoveredEdge: null,
  sweepHoverIdx: null,
  company: null,
  activeAsset: null,
  auditLogs: [],
};

// ---------------- 1. LIVE ANIMATED DIGITAL TWIN CANVAS ----------------
const twinVisual = {
  queue: 18,
  infeed: 64.8,
  capacity: 64,
  risk: 0.01,
  current: 5.4,
  target: 0.25,
  loavesOffset: 0,
  jawPhase: 0,
  waveHistory: Array.from({ length: 52 }, () => 5.4),
  biasPulse: 0,
};

function getTwinTarget() {
  if (state.replaySyncActive && state.replaySnapshot && $("#sync-twin").checked) {
    const r = state.replaySnapshot;
    const estRisk = 1 / (1 + Math.exp(-(r.queue - 33) / 5));
    return {
      queue: r.queue,
      infeed: r.infeed,
      capacity: r.bagger_capacity,
      risk: estRisk,
      current: r.motor_current,
      target: state.payload.target,
      label: `REPLAY · MINUTE ${r.minute}`,
      reduction: 0,
      isBias: false,
    };
  }
  const a = state.assessment;
  if (!a) {
    return {
      queue: state.payload.queue,
      infeed: state.payload.speed,
      capacity: state.payload.capacity,
      risk: 0.25,
      current: 5.4,
      target: state.payload.target,
      label: "INITIALIZING ENGINE",
      reduction: 0,
      isBias: false,
    };
  }
  if (state.twinMode === "baseline") {
    return {
      queue: a.baseline.queue_curve[a.baseline.queue_curve.length - 1],
      infeed: a.baseline.infeed,
      capacity: state.payload.capacity,
      risk: a.baseline.risk,
      current: a.baseline.motor_current,
      target: state.payload.target,
      label: "DO NOTHING (0% SLOWDOWN)",
      reduction: 0,
      isBias: false,
    };
  }
  if (state.twinMode === "bias") {
    return {
      queue: a.selected.queue_curve[a.selected.queue_curve.length - 1],
      infeed: a.selected.infeed,
      capacity: state.payload.capacity,
      risk: a.selected.risk,
      current: a.selected.motor_current + 2,
      target: state.payload.target,
      label: "FALSE ALARM TEST (+2.0 A ON SENSOR)",
      reduction: state.payload.reduction,
      isBias: true,
    };
  }
  return {
    queue: a.selected.queue_curve[a.selected.queue_curve.length - 1],
    infeed: a.selected.infeed,
    capacity: state.payload.capacity,
    risk: a.selected.risk,
    current: a.selected.motor_current,
    target: state.payload.target,
    label: `INTERVENTION ACTIVE (-${state.payload.reduction}% INFEED)`,
    reduction: state.payload.reduction,
    isBias: false,
  };
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}

function drawLoaf(ctx, x, y, w, h, heat = 0) {
  const r = Math.round(lerp(222, 240, heat));
  const g = Math.round(lerp(168, 96, heat));
  const b = Math.round(lerp(92, 92, heat));
  ctx.fillStyle = `rgb(${r},${g},${b})`;
  ctx.strokeStyle = "rgba(120, 74, 34, 0.45)";
  ctx.lineWidth = 1;
  drawRoundedRect(ctx, x, y, w, h, 5);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "rgba(255, 248, 232, 0.35)";
  ctx.fillRect(x + 3, y + 2, w - 6, 3);
}

function renderTwinFrame(now) {
  const canvas = $("#twinCanvas");
  if (!canvas) return;
  const C = getPalette();
  const { ctx, W, H } = setupCanvas(canvas, 1140, 250);
  const target = getTwinTarget();

  twinVisual.queue = lerp(twinVisual.queue, target.queue, 0.08);
  twinVisual.infeed = lerp(twinVisual.infeed, target.infeed, 0.1);
  twinVisual.capacity = lerp(twinVisual.capacity, target.capacity, 0.1);
  twinVisual.risk = lerp(twinVisual.risk, target.risk, 0.09);
  twinVisual.current = lerp(twinVisual.current, target.current, 0.12);
  twinVisual.target = target.target;
  twinVisual.loavesOffset = (twinVisual.loavesOffset + twinVisual.infeed * 0.028) % 52;
  twinVisual.jawPhase += twinVisual.capacity * 0.0022;
  twinVisual.biasPulse = Math.max(0, twinVisual.biasPulse - 0.015);

  const noise = Math.sin(now * 0.018) * 0.14 + Math.cos(now * 0.043) * 0.08;
  twinVisual.waveHistory.push(twinVisual.current + noise);
  if (twinVisual.waveHistory.length > 52) twinVisual.waveHistory.shift();

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = C.canvasBg;
  ctx.fillRect(0, 0, W, H);

  // Subtle floor grid lines
  ctx.strokeStyle = C.grid;
  ctx.lineWidth = 1;
  for (let gx = 40; gx < W; gx += 40) {
    ctx.beginPath();
    ctx.moveTo(gx, 0);
    ctx.lineTo(gx, H);
    ctx.stroke();
  }

  const alarm = twinVisual.risk > twinVisual.target;

  // Top status pill
  ctx.font = "700 11.5px system-ui";
  ctx.fillStyle = target.isBias ? C.amber : (alarm ? C.coral : C.teal);
  ctx.fillText(`● ${target.label}`, 22, 24);

  // Net flow balance pill top-right
  const net = twinVisual.infeed - twinVisual.capacity;
  const netStr = `Net Flow: ${net >= 0 ? "+" : ""}${net.toFixed(1)} loaves/min`;
  ctx.font = "600 11.5px system-ui";
  ctx.textAlign = "right";
  ctx.fillStyle = net > 0.5 ? C.coral : C.teal;
  ctx.fillText(netStr, W - 22, 24);
  ctx.textAlign = "left";

  // 1. INFEED CONVEYOR (x: 24..334)
  const beltY = 154;
  ctx.fillStyle = C.belt;
  ctx.strokeStyle = C.beltBorder;
  ctx.lineWidth = 1.5;
  drawRoundedRect(ctx, 24, beltY, 310, 28, 9);
  ctx.fill();
  ctx.stroke();

  ctx.strokeStyle = C.teal;
  ctx.globalAlpha = 0.45;
  ctx.lineWidth = 2;
  for (let rx = 38 + (twinVisual.loavesOffset % 26); rx < 328; rx += 26) {
    ctx.beginPath();
    ctx.moveTo(rx, beltY + 5);
    ctx.lineTo(rx - 7, beltY + 23);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;

  const heat = Math.min(1, Math.max(0, (twinVisual.risk - 0.15) / 0.6));
  for (let lx = 26 + twinVisual.loavesOffset; lx < 312; lx += 52) {
    drawLoaf(ctx, lx, beltY - 22, 30, 19, heat * 0.35);
  }

  ctx.fillStyle = C.ink;
  ctx.font = "700 15px system-ui";
  ctx.fillText("1. Infeed Belt (Control Lever)", 26, 60);
  ctx.font = "700 23px system-ui";
  ctx.fillStyle = C.teal;
  ctx.fillText(`${twinVisual.infeed.toFixed(1)} loaves/min`, 26, 89);
  if (target.reduction > 0) {
    ctx.font = "600 12px system-ui";
    ctx.fillStyle = C.amber;
    ctx.fillText(`Causal intervention: -${target.reduction}% speed`, 26, 109);
  }

  // Flow arrow 1 -> 2
  ctx.strokeStyle = C.teal;
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.moveTo(344, 158);
  ctx.lineTo(382, 158);
  ctx.stroke();
  ctx.fillStyle = C.teal;
  ctx.beginPath();
  ctx.moveTo(388, 158);
  ctx.lineTo(378, 152);
  ctx.lineTo(378, 164);
  ctx.fill();

  // 2. QUEUE BUFFER (x: 392..674)
  const bufX = 392;
  const bufY = 42;
  const bufW = 282;
  const bufH = 182;
  ctx.fillStyle = alarm ? C.alarmBg : C.safeBg;
  ctx.strokeStyle = alarm ? C.coral : C.teal;
  ctx.lineWidth = 2;
  drawRoundedRect(ctx, bufX, bufY, bufW, bufH, 13);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = C.ink;
  ctx.font = "700 15px system-ui";
  ctx.fillText("2. Queue Buffer (State)", bufX + 14, bufY + 24);
  ctx.font = "700 23px system-ui";
  ctx.fillStyle = alarm ? C.coral : C.teal;
  ctx.fillText(`${twinVisual.queue.toFixed(1)} loaves`, bufX + 14, bufY + 51);

  const loafCount = Math.min(36, Math.max(0, Math.round(twinVisual.queue * 0.72)));
  const cols = 9;
  const shake = alarm ? Math.sin(now * 0.04) * 1.4 : 0;
  for (let i = 0; i < loafCount; i += 1) {
    const col = i % cols;
    const row = Math.floor(i / cols);
    const lx = bufX + 14 + col * 28 + (row % 2 ? 2 : 0) + shake;
    const ly = bufY + bufH - 26 - row * 21;
    drawLoaf(ctx, lx, ly, 23, 16, heat);
  }

  const warnY = bufY + bufH - 26 - 2.3 * 21;
  ctx.save();
  ctx.setLineDash([5, 4]);
  ctx.strokeStyle = C.amber;
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(bufX + 10, warnY);
  ctx.lineTo(bufX + bufW - 10, warnY);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = C.pillBg;
  ctx.strokeStyle = C.amber;
  ctx.lineWidth = 1;
  drawRoundedRect(ctx, bufX + bufW - 130, warnY - 19, 120, 16, 4);
  ctx.fill();
  ctx.stroke();
  ctx.font = "700 10.5px system-ui";
  ctx.fillStyle = C.amber;
  ctx.fillText("Jam threshold (~33)", bufX + bufW - 123, warnY - 7);
  ctx.restore();

  // Flow arrow 2 -> 3
  ctx.strokeStyle = alarm ? C.coral : C.teal;
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.moveTo(682, 158);
  ctx.lineTo(720, 158);
  ctx.stroke();
  ctx.fillStyle = alarm ? C.coral : C.teal;
  ctx.beginPath();
  ctx.moveTo(726, 158);
  ctx.lineTo(716, 152);
  ctx.lineTo(716, 164);
  ctx.fill();

  // 3. BAGGER + MOTOR OSCILLOSCOPE + JAM BEACON
  const bagX = 730;
  const bagY = 42;
  const bagW = 386;
  const bagH = 182;
  ctx.fillStyle = C.card;
  ctx.strokeStyle = C.cardBorder;
  ctx.lineWidth = 1.5;
  drawRoundedRect(ctx, bagX, bagY, bagW, bagH, 13);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = C.ink;
  ctx.font = "700 15px system-ui";
  ctx.fillText("3. Bagger & Motor Gauge", bagX + 14, bagY + 24);

  const jawGap = 8 + Math.abs(Math.sin(twinVisual.jawPhase)) * 12;
  ctx.fillStyle = C.jawFill;
  ctx.strokeStyle = C.blue;
  drawRoundedRect(ctx, bagX + 18, bagY + 46, 86, 40 - jawGap / 2, 6);
  ctx.fill();
  ctx.stroke();
  drawRoundedRect(ctx, bagX + 18, bagY + 100 + jawGap / 2, 86, 40 - jawGap / 2, 6);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = C.blue;
  ctx.font = "700 13px system-ui";
  ctx.fillText(`Pace: ${twinVisual.capacity.toFixed(1)}/m`, bagX + 18, bagY + 165);

  // Motor oscilloscope
  const oscX = bagX + 120;
  const oscY = bagY + 46;
  const oscW = 152;
  const oscH = 96;
  ctx.fillStyle = C.oscBg;
  ctx.strokeStyle = target.isBias || twinVisual.biasPulse > 0.1 ? C.amber : C.cardBorder;
  ctx.lineWidth = target.isBias ? 2.2 : 1.2;
  drawRoundedRect(ctx, oscX, oscY, oscW, oscH, 8);
  ctx.fill();
  ctx.stroke();

  ctx.font = "700 11.5px system-ui";
  ctx.fillStyle = C.amber;
  ctx.fillText(`Motor: ${twinVisual.current.toFixed(1)} A`, oscX + 8, oscY + 17);
  ctx.fillStyle = C.text;
  ctx.font = "500 10.5px system-ui";
  ctx.fillText(target.isBias ? "FALSE ALARM (+2.0 A)" : "Downstream symptom", oscX + 8, oscY + 87);

  ctx.strokeStyle = C.amber;
  ctx.lineWidth = 2;
  ctx.beginPath();
  twinVisual.waveHistory.forEach((val, idx) => {
    const px = oscX + 6 + (idx / (twinVisual.waveHistory.length - 1)) * (oscW - 12);
    const norm = Math.min(1, Math.max(0, (val - 3) / 9));
    const py = oscY + 72 - norm * 42;
    if (idx === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.stroke();

  // Jam Risk Beacon
  const beaconX = bagX + 328;
  const beaconY = bagY + 98;
  const pulse = 0.5 + 0.5 * Math.sin(now * 0.008);
  const beaconColor = alarm ? C.coral : C.teal;
  ctx.save();
  ctx.beginPath();
  ctx.arc(beaconX, beaconY, 35 + (alarm ? pulse * 8 : 0), 0, Math.PI * 2);
  ctx.fillStyle = alarm ? `rgba(251, 113, 133, ${0.14 + pulse * 0.14})` : "rgba(45, 212, 191, 0.12)";
  ctx.fill();
  ctx.beginPath();
  ctx.arc(beaconX, beaconY, 28, 0, Math.PI * 2);
  ctx.fillStyle = C.pillBg;
  ctx.strokeStyle = beaconColor;
  ctx.lineWidth = 3;
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = beaconColor;
  ctx.textAlign = "center";
  ctx.font = "700 15px system-ui";
  ctx.fillText(percent(twinVisual.risk), beaconX, beaconY + 5);
  ctx.font = "700 10.5px system-ui";
  ctx.fillStyle = C.text;
  ctx.fillText("MIN-5 RISK", beaconX, beaconY + 50);
  ctx.restore();
}

// ---------------- 2. CURVED BEZIER CAUSAL GRAPH WITH FLOWING PARTICLES ----------------
const GRAPH_POSITIONS = {
  "Previous queue": [112, 54],
  "Infeed rate": [112, 138],
  "Bagger capacity": [112, 222],
  "Queue": [362, 138],
  "Motor current": [608, 82],
  "Jam risk": [608, 194],
};

const NODE_ROLES = {
  "Previous queue": "CARRYOVER",
  "Infeed rate": "CONTROL LEVER",
  "Bagger capacity": "BOTTLENECK",
  "Queue": "STATE BUFFER",
  "Motor current": "SYMPTOM ONLY",
  "Jam risk": "OUTCOME",
};

function getNodeReadout(label) {
  const a = state.assessment;
  const active = state.twinMode === "baseline" ? a?.baseline : a?.selected;
  if (label === "Previous queue") return `${state.payload.queue.toFixed(1)} loaves`;
  if (label === "Infeed rate") return `${(active ? active.infeed : state.payload.speed).toFixed(1)}/min`;
  if (label === "Bagger capacity") return `${state.payload.capacity.toFixed(1)}/min`;
  if (label === "Queue") {
    const q = active ? active.queue_curve[active.queue_curve.length - 1] : state.payload.queue;
    return `${q.toFixed(1)} loaves`;
  }
  if (label === "Motor current") {
    const cur = (active ? active.motor_current : 5.4) + (state.twinMode === "bias" ? 2 : 0);
    return `${cur.toFixed(1)} A`;
  }
  if (label === "Jam risk") return active ? percent(active.risk) : "—";
  return "";
}

function edgeColor(edge, C) {
  if (!edge.supported) return C.text;
  if (edge.child === "Motor current") return C.amber;
  return edge.weight > 0 ? (edge.child === "Jam risk" || edge.parent === "Infeed rate" ? C.coral : C.blue) : C.teal;
}

function cubicBezierPt(p0, p1, p2, p3, t) {
  const u = 1 - t;
  const tt = t * t;
  const uu = u * u;
  return [
    uu * u * p0[0] + 3 * uu * t * p1[0] + 3 * u * tt * p2[0] + tt * t * p3[0],
    uu * u * p0[1] + 3 * uu * t * p1[1] + 3 * u * tt * p2[1] + tt * t * p3[1],
  ];
}

function renderGraphFrame(now) {
  const canvas = $("#graph");
  const g = state.graph;
  if (!canvas || !g) return;
  const C = getPalette();
  const { ctx, W, H } = setupCanvas(canvas, 720, 275);
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = C.canvasBg;
  ctx.fillRect(0, 0, W, H);

  const boxW = 166;
  const boxH = 54;

  g.edges.forEach((edge, idx) => {
    const [x1, y1] = GRAPH_POSITIONS[edge.parent];
    const [x2, y2] = GRAPH_POSITIONS[edge.child];
    const sx = x1 + boxW / 2;
    const sy = y1;
    const ex = x2 - boxW / 2;
    const ey = y2;
    const dx = (ex - sx) * 0.48;
    const p0 = [sx, sy];
    const p1 = [sx + dx, sy];
    const p2 = [ex - dx, ey];
    const p3 = [ex, ey];

    const col = edgeColor(edge, C);
    const isHovered = state.hoveredEdge === idx || state.hoveredNode === edge.parent || state.hoveredNode === edge.child;

    ctx.save();
    ctx.strokeStyle = col;
    ctx.globalAlpha = isHovered ? 1 : 0.78;
    ctx.lineWidth = isHovered ? 3.5 : Math.min(4, 1.8 + Math.abs(edge.weight));
    ctx.setLineDash(edge.supported ? [] : [5, 5]);
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.bezierCurveTo(p1[0], p1[1], p2[0], p2[1], ex, ey);
    ctx.stroke();

    // Arrowhead tangent at end
    const angle = Math.atan2(ey - p2[1], ex - p2[0]);
    ctx.setLineDash([]);
    ctx.fillStyle = col;
    ctx.beginPath();
    ctx.moveTo(ex, ey);
    ctx.lineTo(ex - 11 * Math.cos(angle - 0.36), ey - 11 * Math.sin(angle - 0.36));
    ctx.lineTo(ex - 11 * Math.cos(angle + 0.36), ey - 11 * Math.sin(angle + 0.36));
    ctx.closePath();
    ctx.fill();

    // Particles along Bezier curve
    const speed = 0.00045 + Math.min(0.0006, Math.abs(edge.weight) * 0.00025);
    for (let p = 0; p < 2; p += 1) {
      const t = ((now * speed) + idx * 0.19 + p * 0.5) % 1;
      const [px, py] = cubicBezierPt(p0, p1, p2, p3, t * 0.94);
      ctx.beginPath();
      ctx.arc(px, py, isHovered ? 4.5 : 3.2, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.shadowColor = col;
      ctx.shadowBlur = 7;
      ctx.fill();
    }

    // Weight pill at midpoint (t = 0.5)
    const [mx, my] = cubicBezierPt(p0, p1, p2, p3, 0.5);
    const wText = `${edge.weight >= 0 ? "+" : ""}${edge.weight.toFixed(2)}`;
    ctx.shadowBlur = 0;
    ctx.fillStyle = C.pillBg;
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.2;
    drawRoundedRect(ctx, mx - 23, my - 10, 46, 20, 6);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = C.ink;
    ctx.font = "700 11px system-ui";
    ctx.textAlign = "center";
    ctx.fillText(wText, mx, my + 4);
    ctx.restore();
  });

  for (const [label, [x, y]] of Object.entries(GRAPH_POSITIONS)) {
    const hovered = state.hoveredNode === label;
    const isSymptom = label === "Motor current";
    const isTarget = label === "Jam risk";
    const isControl = label === "Infeed rate";
    const borderCol = isSymptom ? C.amber : isTarget ? C.coral : isControl ? C.teal : C.blue;

    ctx.save();
    ctx.fillStyle = hovered ? C.surface : C.card;
    ctx.strokeStyle = borderCol;
    ctx.lineWidth = hovered ? 2.5 : 1.8;
    if (isSymptom && state.twinMode === "bias") {
      ctx.shadowColor = C.amber;
      ctx.shadowBlur = 12 + 4 * Math.sin(now * 0.01);
    }
    drawRoundedRect(ctx, x - boxW / 2, y - boxH / 2, boxW, boxH, 10);
    ctx.fill();
    ctx.stroke();

    ctx.shadowBlur = 0;
    ctx.textAlign = "center";
    ctx.fillStyle = C.text;
    ctx.font = "700 9px system-ui";
    ctx.fillText(NODE_ROLES[label], x, y - 13);

    ctx.fillStyle = C.ink;
    ctx.font = "700 13.5px system-ui";
    ctx.fillText(label, x, y + 3);

    ctx.fillStyle = borderCol;
    ctx.font = "700 12px system-ui";
    ctx.fillText(getNodeReadout(label), x, y + 19);
    ctx.restore();
  }
}

// ---------------- 3. ANIMATED FORECAST & SWEEP CHARTS ----------------
function drawAnimatedForecast(now) {
  const canvas = $("#forecast");
  const anim = state.forecastAnim;
  if (!canvas || !anim.to) return;
  const C = getPalette();
  const { ctx, W: width, H: height } = setupCanvas(canvas, 720, 250);
  const progress = anim.from ? Math.min(1, (now - anim.start) / 380) : 1;
  const eased = 1 - Math.pow(1 - progress, 3);

  const interpSeries = anim.to.map((s, si) => ({
    color: s.role === "baseline" ? C.coral : C.teal,
    role: s.role,
    values: s.values.map((v, vi) => anim.from ? lerp(anim.from[si].values[vi], v, eased) : v),
  }));

  const padL = 56;
  const padR = 26;
  const padT = 22;
  const padB = 38;
  const x = (i) => padL + i * (width - padL - padR) / Math.max(1, interpSeries[0].values.length - 1);
  const y = (v) => height - padB - v * (height - padT - padB);

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = C.canvasBg;
  ctx.fillRect(0, 0, width, height);

  ctx.font = "12.5px system-ui";
  ctx.textAlign = "left";
  ctx.fillStyle = C.text;
  ctx.strokeStyle = C.grid;
  ctx.lineWidth = 1;

  for (let tick = 0; tick <= 4; tick += 1) {
    const val = tick / 4;
    ctx.fillText(percent(val), 8, y(val) + 4);
    ctx.beginPath();
    ctx.moveTo(padL, y(val));
    ctx.lineTo(width - padR, y(val));
    ctx.stroke();
  }

  for (let i = 0; i < 5; i += 1) {
    ctx.fillText(`Min ${i + 1}`, x(i) - 16, height - 12);
  }

  const ty = y(state.payload.target);
  ctx.save();
  ctx.setLineDash([6, 5]);
  ctx.strokeStyle = C.amber;
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(padL, ty);
  ctx.lineTo(width - padR, ty);
  ctx.stroke();
  ctx.fillStyle = C.amber;
  ctx.font = "600 12px system-ui";
  ctx.fillText(`Limit ${percent(state.payload.target)}`, width - 102, ty - 6);
  ctx.restore();

  for (const { values, color, role } of interpSeries) {
    ctx.save();
    const grad = ctx.createLinearGradient(0, padT, 0, height - padB);
    grad.addColorStop(0, role === "baseline" ? "rgba(251,113,133,0.2)" : "rgba(45,212,191,0.22)");
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    values.forEach((v, i) => i === 0 ? ctx.moveTo(x(i), y(v)) : ctx.lineTo(x(i), y(v)));
    ctx.lineTo(x(values.length - 1), height - padB);
    ctx.lineTo(x(0), height - padB);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    values.forEach((v, i) => i === 0 ? ctx.moveTo(x(i), y(v)) : ctx.lineTo(x(i), y(v)));
    ctx.stroke();

    ctx.fillStyle = color;
    values.forEach((v, i) => {
      ctx.beginPath();
      ctx.arc(x(i), y(v), 4.8, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = C.canvasBg;
      ctx.lineWidth = 1.8;
      ctx.stroke();
    });
    ctx.restore();
  }
}

function drawSweepChart() {
  const canvas = $("#sweep");
  const a = state.assessment;
  if (!canvas || !a || !a.candidates) return;
  const C = getPalette();
  const { ctx, W, H } = setupCanvas(canvas, 720, 150);
  const list = a.candidates;
  const recPct = a.recommendation?.reduction;
  const selPct = state.payload.reduction;

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = C.canvasBg;
  ctx.fillRect(0, 0, W, H);

  const padL = 44;
  const padR = 16;
  const padT = 20;
  const padB = 26;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const stepW = plotW / list.length;
  const barW = stepW * 0.72;

  const targetY = padT + (1 - state.payload.target) * plotH;
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = C.amber;
  ctx.beginPath();
  ctx.moveTo(padL, targetY);
  ctx.lineTo(W - padR, targetY);
  ctx.stroke();
  ctx.restore();

  ctx.font = "11px system-ui";
  ctx.textAlign = "left";
  ctx.fillStyle = C.text;
  ctx.fillText("100%", 6, padT + 6);
  ctx.fillText("0%", 18, H - padB);

  list.forEach((item, idx) => {
    const bx = padL + idx * stepW + (stepW - barW) / 2;
    const bh = Math.max(4, item.risk * plotH);
    const by = H - padB - bh;
    const isSel = idx === selPct;
    const isRec = idx === recPct;
    const isHov = idx === state.sweepHoverIdx;

    ctx.fillStyle = item.feasible ? C.teal : "rgba(251, 113, 133, 0.45)";
    if (isHov) ctx.fillStyle = item.feasible ? "#5eead4" : C.coral;
    drawRoundedRect(ctx, bx, by, barW, bh, 3);
    ctx.fill();

    if (isSel) {
      ctx.strokeStyle = C.ink;
      ctx.lineWidth = 2;
      drawRoundedRect(ctx, bx - 1, by - 1, barW + 2, bh + 2, 4);
      ctx.stroke();
    }
    if (isRec) {
      ctx.fillStyle = C.amber;
      ctx.textAlign = "center";
      ctx.font = "700 12px system-ui";
      ctx.fillText("★", bx + barW / 2, Math.max(12, by - 5));
    }
    if (idx % 2 === 0) {
      ctx.fillStyle = isSel ? C.ink : C.text;
      ctx.font = isSel ? "700 11px system-ui" : "11px system-ui";
      ctx.textAlign = "center";
      ctx.fillText(`${idx}%`, bx + barW / 2, H - 8);
    }
  });
}

let lastReplayArgs = null;
function drawReplayChart(readings, tick) {
  lastReplayArgs = [readings, tick];
  const canvas = $("#history");
  if (!canvas || !readings.length) return;
  const C = getPalette();
  const { ctx, W, H } = setupCanvas(canvas, 760, 230);
  const maxQ = Math.max(40, Math.ceil(Math.max(...readings.map((r) => r.queue)) / 10) * 10);
  const padL = 48;
  const padR = 20;
  const padT = 18;
  const padB = 32;
  const x = (i) => padL + i * (W - padL - padR) / Math.max(1, readings.length - 1);
  const y = (v) => H - padB - (v / maxQ) * (H - padT - padB);

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = C.canvasBg;
  ctx.fillRect(0, 0, W, H);

  ctx.font = "12px system-ui";
  ctx.textAlign = "left";
  ctx.fillStyle = C.text;
  ctx.strokeStyle = C.grid;

  for (let t = 0; t <= 4; t += 1) {
    const val = (maxQ * t) / 4;
    ctx.fillText(val.toFixed(0), 10, y(val) + 4);
    ctx.beginPath();
    ctx.moveTo(padL, y(val));
    ctx.lineTo(W - padR, y(val));
    ctx.stroke();
  }

  for (let i = 0; i < readings.length; i += 4) {
    ctx.fillText(`M${i}`, x(i) - 8, H - 10);
  }

  const warnY = y(33);
  if (warnY > padT) {
    ctx.save();
    ctx.setLineDash([5, 5]);
    ctx.strokeStyle = C.coral;
    ctx.globalAlpha = 0.65;
    ctx.beginPath();
    ctx.moveTo(padL, warnY);
    ctx.lineTo(W - padR, warnY);
    ctx.stroke();
    ctx.restore();
  }

  const visible = readings.slice(0, tick + 1);
  ctx.strokeStyle = C.teal;
  ctx.lineWidth = 3;
  ctx.beginPath();
  visible.forEach((r, i) => i === 0 ? ctx.moveTo(x(i), y(r.queue)) : ctx.lineTo(x(i), y(r.queue)));
  ctx.stroke();

  const last = visible[visible.length - 1];
  ctx.fillStyle = last.queue > 33 ? C.coral : C.teal;
  ctx.beginPath();
  ctx.arc(x(visible.length - 1), y(last.queue), 6, 0, Math.PI * 2);
  ctx.fill();
}

// ---------------- 4. DATA FETCHING & UI UPDATES ----------------
let forecastVersion = 0;
let sensorTest;

function updateDiagnosisAndLevers(result) {
  const diag = result.diagnosis;
  if (!diag) return;
  const C = getPalette();
  const strip = $("#diagnosis-strip");
  strip.className = `diagnosis-strip status-${diag.status}`;
  $("#diag-status").textContent = diag.status === "critical"
    ? "CRITICAL JAM RISK"
    : diag.status === "elevated" ? "ELEVATED RISK" : "OPERATING IN TARGET";
  $("#diag-netflow").textContent = `Net inflow: ${diag.net_flow >= 0 ? "+" : ""}${diag.net_flow.toFixed(1)}/min`;
  $("#diag-why").textContent = diag.root_cause;
  $("#diag-counterfactual").textContent = diag.counterfactual_statement;

  const list = $("#lever-cards");
  list.replaceChildren(...diag.levers.map((lever) => {
    const wrap = document.createElement("div");
    wrap.className = "lever-item";
    const absDrop = Math.abs(lever.risk_delta) * 100;
    const widthPct = lever.causal ? Math.min(100, Math.max(8, absDrop * 1.6)) : 3;
    const fillCol = lever.causal ? C.teal : C.amber;
    const effectText = lever.causal
      ? `${(lever.risk_delta * 100).toFixed(1)} pp risk`
      : "0.0 pp (no causal effect)";
    wrap.innerHTML = `
      <div class="lever-head">
        <span>${lever.name}</span>
        <span class="lever-tag ${lever.causal ? "causal" : "noncausal"}">${effectText}</span>
      </div>
      <div class="lever-track"><div class="lever-fill" style="width:${widthPct}%;background:${fillCol}"></div></div>
      <small>${lever.note}</small>
    `;
    return wrap;
  }));
}

async function simulate() {
  const version = ++forecastVersion;
  const form = $("#controls");
  const payload = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, Number(v)]));
  payload.target /= 100;
  payload.batch = Number($("#batch").value);
  state.payload = payload;

  const result = await request("/api/scenario", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (version !== forecastVersion) return;

  state.assessment = result;
  const { baseline, selected, recommendation, risk_reduction_interval: range } = result;
  sensorTest = result.sensor_bias_test;
  $("#sensor-test").disabled = false;

  tweenText("#baseline", baseline.risk, percent);
  tweenText("#after", selected.risk, percent);
  tweenText("#throughput", selected.throughput, (v) => v.toFixed(1));

  $("#baseline-bar").style.width = `${Math.min(100, baseline.risk * 100)}%`;
  $("#after-bar").style.width = `${Math.min(100, selected.risk * 100)}%`;
  $("#throughput-bar").style.width = `${Math.min(100, (selected.throughput / 85) * 100)}%`;

  const deltaPP = (selected.risk - baseline.risk) * 100;
  $("#risk-delta-badge").textContent = `${deltaPP >= 0 ? "+" : ""}${deltaPP.toFixed(1)} pp`;
  $("#floor-badge").textContent = `Floor ${payload.floor.toFixed(1)}`;

  const applyBtn = $("#apply-rec");
  if (recommendation) {
    $("#rec-kpi").textContent = `${recommendation.reduction}%`;
    $("#rec-bar").style.width = `${(recommendation.reduction / 20) * 100}%`;
    $("#rec-kpi-sub").textContent = `${percent(recommendation.result.risk)} risk · ${recommendation.result.throughput.toFixed(1)}/min`;
    applyBtn.disabled = false;
    applyBtn.dataset.rec = recommendation.reduction;
    $("#rec-badge").textContent = "Feasible Found";
    $("#rec-badge").classList.remove("miss");
  } else {
    $("#rec-kpi").textContent = "None";
    $("#rec-bar").style.width = "100%";
    $("#rec-kpi-sub").textContent = "No 0–20% cut meets both targets";
    applyBtn.disabled = true;
    $("#rec-badge").textContent = "Targets Unmet";
    $("#rec-badge").classList.add("miss");
  }

  $("#interval").textContent = `Selected risk improvement: ${points(baseline.risk - selected.risk)}. Approx. 90% bootstrap interval: ${points(range[0])} to ${points(range[1])}.`;

  const nextSeries = [
    { values: baseline.risk_curve, role: "baseline" },
    { values: selected.risk_curve, role: "selected" },
  ];
  state.forecastAnim = { from: state.forecastAnim.to, to: nextSeries, start: performance.now() };

  $("#recommendation").textContent = recommendation
    ? `Reduce infeed by ${recommendation.reduction}% → ${percent(recommendation.result.risk)} risk at minute 5 and ${recommendation.result.throughput.toFixed(1)} loaves/min.`
    : "No tested speed reduction meets both targets.";

  const smaller = recommendation?.smaller;
  $("#comparison").textContent = smaller
    ? `At ${recommendation.reduction - 1}%: ${percent(smaller.risk)} risk, ${smaller.throughput.toFixed(1)} loaves/min. Missed: ${[smaller.risk > payload.target && "risk target", smaller.throughput < payload.floor && "throughput floor"].filter(Boolean).join(" and ")}.`
    : "";

  updateDiagnosisAndLevers(result);
  drawSweepChart();
  updateComparator(payload);
  updateChatContextBadge();
  updateROI();

  if ($("#hero-rec-pill")) {
    $("#hero-rec-pill").textContent = recommendation ? `Gentlest Fix: -${recommendation.reduction}%` : "No Feasible Cut";
  }
}

async function updateComparator(payload) {
  try {
    const comp = await request("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    $("#compare-baseline-pill").textContent = `Baseline: ${percent(comp.baseline_risk)} · ${comp.baseline_throughput.toFixed(1)}/min`;
    $("#compare-body").replaceChildren(...comp.rows.map((r) => {
      const tr = document.createElement("tr");
      const deltaStr = `${r.risk_delta_pp >= 0 ? "+" : ""}${r.risk_delta_pp.toFixed(1)} pp`;
      tr.innerHTML = `
        <td><strong>${r.name}</strong><br><small>${r.note}</small></td>
        <td>${r.parameter}</td>
        <td><span class="lever-tag ${r.causal ? "causal" : "noncausal"}">${r.causal ? "Real Fix" : "Symptom Only"}</span></td>
        <td>${percent(r.risk)}</td>
        <td class="${r.risk_delta_pp < -1 ? "cyan" : "muted"}">${deltaStr}</td>
        <td>${r.throughput.toFixed(1)}/min</td>
        <td><span class="rec-pill ${r.feasible ? "" : "miss"}">${r.feasible ? "Hits Goals" : "Misses"}</span></td>
      `;
      return tr;
    }));
  } catch {
    // Non-blocking
  }
}

function listItem(content, cls = "") {
  const li = document.createElement("li");
  if (cls) li.className = cls;
  li.textContent = content;
  return li;
}

async function updateEvidence() {
  const batch = $("#batch").value;
  const [graph, validation] = await Promise.all([
    request(`/api/graph?batch=${batch}`),
    request(`/api/validation?batch=${batch}`),
  ]);
  if (batch !== $("#batch").value) return;
  state.graph = graph;
  state.validation = validation;

  $("#edges").replaceChildren(...graph.edges.map((edge) => listItem(
    `${edge.parent} → ${edge.child}: ${edge.weight >= 0 ? "+" : ""}${edge.weight.toFixed(2)} [${edge.interval.map((v) => v.toFixed(2)).join(", ")}] · ${edge.evidence}`
  )));
  $("#correlation").textContent = `Observational correlation with jams: Motor current r = ${graph.motor_jam_correlation.toFixed(2)} vs Infeed r = ${(graph.correlations?.["Infeed rate"] ?? 0).toFixed(2)}. Conventional ML over-weights Motor current, while CausalTwin identifies Infeed as the actionable lever.`;
  $("#validation").textContent = `${validation.holdout_runs} unseen plant runs evaluated.`;
  $("#val-badges").innerHTML = `
    <span class="val-chip">Baseline MAE: <strong>${points(validation.risk_mae)}</strong></span>
    <span class="val-chip">${validation.intervention}% Cut Effect MAE: <strong>${points(validation.effect_mae)}</strong></span>
  `;
  if ($("#hero-corr")) $("#hero-corr").textContent = graph.motor_jam_correlation.toFixed(2);
  if ($("#hero-mae")) $("#hero-mae").textContent = points(validation.risk_mae);
  if ($("#ingest-status")) {
    const extra = Math.max(0, graph.runs - 90);
    $("#ingest-status").textContent = Number(batch) === 90
      ? `Corpus: ${graph.runs} training runs${extra ? ` (+${extra} live)` : ""}`
      : `Viewing prefix: ${batch} training runs`;
  }
}

// ---------------- 5. INCIDENT REPLAY ----------------
let replayTimer;
let replayData = null;
let replayTick = 0;
let replayPaused = false;

function renderReplayTick(tick) {
  if (!replayData) return;
  replayTick = Math.max(0, Math.min(replayData.readings.length - 1, tick));
  const row = replayData.readings[replayTick];
  state.replaySnapshot = row;
  $("#use-state").disabled = false;
  $("#replay-minute").textContent = row.minute;
  $("#replay-scrub").value = replayTick;
  $("#live").textContent = `Run #${replayData.run} · Minute ${row.minute} · Queue ${row.queue.toFixed(1)} loaves · Motor ${row.motor_current.toFixed(1)} A · Bagger ${row.bagger_capacity.toFixed(1)}/min`;
  drawReplayChart(replayData.readings, replayTick);

  const visibleEvents = replayData.events.filter((e) => e.minute <= row.minute).slice(-5).reverse();
  $("#events").replaceChildren(...visibleEvents.map((e) => {
    const cls = e.detail.toLowerCase().includes("jam")
      ? "event-jam"
      : e.detail.toLowerCase().includes("capacity") ? "event-slowdown" : "";
    return listItem(`Min ${e.minute} · ${e.detail}`, cls);
  }));
}

async function startReplay() {
  clearInterval(replayTimer);
  replayPaused = false;
  $("#replay-pause").textContent = "Pause";
  const runId = Number($("#run-select").value || 90);
  updateAttribution(runId);
  replayData = await request(`/api/replay?run=${runId}`);
  $("#replay-scrub").disabled = false;
  $("#replay-scrub").max = replayData.readings.length - 1;
  $("#replay-pause").disabled = false;
  state.replaySyncActive = true;
  replayTick = 0;

  function step() {
    if (replayPaused) return;
    renderReplayTick(replayTick);
    if (replayTick >= replayData.readings.length - 1) {
      clearInterval(replayTimer);
      state.replaySyncActive = false;
      return;
    }
    replayTick += 1;
  }
  replayTimer = setInterval(step, 380);
  step();
}

async function updateAttribution(runId) {
  try {
    const batch = Number($("#batch").value || 90);
    const attr = await request(`/api/attribution?run=${runId}&batch=${batch}`);
    $("#attr-badge").textContent = `Run #${attr.run} · Peak Min ${attr.peak_minute}`;
    $("#attr-summary").textContent = attr.summary;
    $("#attr-inflow-pct").textContent = `${attr.inflow_attribution_pct.toFixed(0)}%`;
    $("#attr-carry-pct").textContent = `${attr.carryover_attribution_pct.toFixed(0)}%`;
    $("#attr-inflow-bar").style.width = `${attr.inflow_attribution_pct.toFixed(1)}%`;
    $("#attr-carry-bar").style.width = `${attr.carryover_attribution_pct.toFixed(1)}%`;
  } catch {
    // Non-blocking
  }
}

async function loadHeldoutRuns() {
  try {
    const data = await request("/api/runs");
    const select = $("#run-select");
    select.replaceChildren(...data.runs.map((r) => {
      const opt = document.createElement("option");
      opt.value = r.run;
      opt.textContent = `Run #${r.run} · maxQ ${r.max_queue.toFixed(0)} · ${r.jam_count} jams`;
      return opt;
    }));
    const dramatic = data.runs.find((r) => r.jam_count >= 5) || data.runs[0];
    if (dramatic) select.value = dramatic.run;
    await updateAttribution(Number(select.value || 92));
  } catch {
    // Keep fallback Run #90 option
  }
}

// ---------------- 6. INTERACTIVE EVENTS, SLIDERS & THEME ----------------
function setControlValues(values) {
  const form = $("#controls");
  for (const [k, v] of Object.entries(values)) {
    const input = form.elements.namedItem(k);
    if (input) input.value = v;
    const slider = document.querySelector(`.range-sync[data-for="${k}"]`);
    if (slider) slider.value = v;
  }
}

function setTwinMode(mode) {
  state.twinMode = mode;
  $$(".mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.twinMode === mode));
}

let simDebounce;
function scheduleSimulate() {
  clearTimeout(simDebounce);
  state.replaySyncActive = false;
  simDebounce = setTimeout(() => run(simulate), 75);
}

$$(".range-sync").forEach((slider) => {
  slider.addEventListener("input", () => {
    const field = slider.dataset.for;
    $("#controls").elements.namedItem(field).value = slider.value;
    scheduleSimulate();
  });
});

$("#controls").querySelectorAll('input[type="number"]').forEach((input) => {
  input.addEventListener("input", () => {
    const slider = document.querySelector(`.range-sync[data-for="${input.name}"]`);
    if (slider) slider.value = input.value;
    scheduleSimulate();
  });
});

$$(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => setTwinMode(btn.dataset.twinMode));
});

$$(".chip-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    $$(".chip-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const preset = btn.dataset.preset;
    state.replaySyncActive = false;
    if (preset === "crisis") {
      setControlValues({ queue: 24, speed: 74, capacity: 61, reduction: 0, target: 25, floor: 62 });
      setTwinMode("baseline");
      await run(simulate);
    } else if (preset === "optimal") {
      setControlValues({ queue: 18, speed: 72, capacity: 64, reduction: 3, target: 25, floor: 62 });
      setTwinMode("intervention");
      await run(simulate);
    } else if (preset === "bias") {
      setControlValues({ queue: 18, speed: 72, capacity: 64, reduction: 10, target: 25, floor: 62 });
      setTwinMode("bias");
      await run(simulate);
      $("#sensor-test").click();
    } else if (preset === "healthy") {
      setControlValues({ queue: 8, speed: 65, capacity: 68, reduction: 0, target: 25, floor: 60 });
      setTwinMode("intervention");
      await run(simulate);
    }
  });
});

$("#reset-controls").addEventListener("click", () => {
  setControlValues({ queue: 18, speed: 72, capacity: 64, reduction: 10, target: 25, floor: 62 });
  setTwinMode("intervention");
  run(simulate);
});

$("#apply-rec").addEventListener("click", () => {
  const rec = $("#apply-rec").dataset.rec;
  if (rec === undefined) return;
  setControlValues({ reduction: rec });
  setTwinMode("intervention");
  run(simulate);
});

$("#sensor-test").addEventListener("click", () => {
  if (!sensorTest) return;
  setTwinMode("bias");
  twinVisual.biasPulse = 1;
  $("#sensor-box").classList.remove("triggered");
  void $("#sensor-box").offsetWidth;
  $("#sensor-box").classList.add("triggered");
  const { before, after, risk } = sensorTest;
  $("#sensor-result").textContent = `Motor current jumped from ${before.toFixed(1)} A → ${after.toFixed(1)} A (+2.0 A). Predicted jam risk remains unchanged at ${percent(risk)} because Motor current is downstream of Queue.`;
});

$("#learn").addEventListener("click", async () => {
  const button = $("#learn");
  const selector = $("#batch");
  button.disabled = selector.disabled = true;
  await run(async () => {
    for (const batch of [30, 60, 90]) {
      selector.value = batch;
      await Promise.all([simulate(), updateEvidence()]);
      if (batch !== 90) await new Promise((resolve) => setTimeout(resolve, 950));
    }
  });
  button.disabled = selector.disabled = false;
});

$("#controls").addEventListener("submit", (e) => { e.preventDefault(); state.replaySyncActive = false; run(simulate); });
$("#batch").addEventListener("change", () => run(() => Promise.all([simulate(), updateEvidence()])));

$("#replay").addEventListener("click", () => run(startReplay));
$("#replay-pause").addEventListener("click", () => {
  replayPaused = !replayPaused;
  $("#replay-pause").textContent = replayPaused ? "Resume" : "Pause";
  state.replaySyncActive = !replayPaused;
});
$("#replay-scrub").addEventListener("input", (e) => {
  replayPaused = true;
  $("#replay-pause").textContent = "Resume";
  state.replaySyncActive = true;
  renderReplayTick(Number(e.target.value));
});

$("#use-state").addEventListener("click", () => {
  if (!state.replaySnapshot) return;
  state.replaySyncActive = false;
  setControlValues({
    queue: state.replaySnapshot.queue.toFixed(1),
    speed: state.replaySnapshot.infeed.toFixed(1),
    capacity: state.replaySnapshot.bagger_capacity.toFixed(1),
  });
  $$(".control-row").slice(0, 3).forEach((el) => {
    el.classList.remove("flash");
    void el.offsetWidth;
    el.classList.add("flash");
  });
  setTwinMode("intervention");
  run(simulate);
});

// Interactive hover & click on Sweep, Forecast, and Graph canvases
$("#sweep").addEventListener("mousemove", (e) => {
  const a = state.assessment;
  if (!a || !a.candidates) return;
  const rect = e.target.getBoundingClientRect();
  const lw = Number(e.target.dataset.lw || 720);
  const x = (e.clientX - rect.left) * (lw / rect.width);
  const padL = 44;
  const plotW = lw - padL - 16;
  const idx = Math.floor(((x - padL) / plotW) * a.candidates.length);
  if (idx >= 0 && idx < a.candidates.length) {
    state.sweepHoverIdx = idx;
    const item = a.candidates[idx];
    $("#sweep-hover-info").textContent = `-${idx}% cut → Risk ${percent(item.risk)} · Throughput ${item.throughput.toFixed(1)}/min · ${item.feasible ? "Meets targets" : "Misses target"}`;
  } else {
    state.sweepHoverIdx = null;
  }
  drawSweepChart();
});

$("#sweep").addEventListener("mouseleave", () => {
  state.sweepHoverIdx = null;
  $("#sweep-hover-info").textContent = "Teal bars meet both risk & output goals";
  drawSweepChart();
});

$("#sweep").addEventListener("click", () => {
  if (state.sweepHoverIdx === null) return;
  setControlValues({ reduction: state.sweepHoverIdx });
  setTwinMode("intervention");
  run(simulate);
});

$("#forecast").addEventListener("mousemove", (e) => {
  const a = state.assessment;
  const tip = $("#forecast-tooltip");
  if (!a) return;
  const rect = e.target.getBoundingClientRect();
  const relX = (e.clientX - rect.left) / rect.width;
  const idx = Math.max(0, Math.min(4, Math.round((relX - 0.08) / 0.84 * 4)));
  tip.hidden = false;
  tip.style.left = `${Math.min(rect.width - 170, Math.max(10, e.clientX - rect.left + 12))}px`;
  tip.style.top = `${Math.max(8, e.clientY - rect.top - 48)}px`;
  tip.innerHTML = `<strong>Minute ${idx + 1}</strong><br>Baseline: ${percent(a.baseline.risk_curve[idx])}<br>Selected: ${percent(a.selected.risk_curve[idx])}`;
});

$("#forecast").addEventListener("mouseleave", () => {
  $("#forecast-tooltip").hidden = true;
});

$("#graph").addEventListener("mousemove", (e) => {
  const g = state.graph;
  const tip = $("#graph-tooltip");
  if (!g) return;
  const rect = e.target.getBoundingClientRect();
  const lw = Number(e.target.dataset.lw || 720);
  const lh = Number(e.target.dataset.lh || 275);
  const mx = (e.clientX - rect.left) * (lw / rect.width);
  const my = (e.clientY - rect.top) * (lh / rect.height);

  state.hoveredNode = null;
  state.hoveredEdge = null;
  for (const [label, [nx, ny]] of Object.entries(GRAPH_POSITIONS)) {
    if (Math.abs(mx - nx) <= 83 && Math.abs(my - ny) <= 27) {
      state.hoveredNode = label;
      const corr = g.correlations?.[label];
      tip.hidden = false;
      tip.style.left = `${Math.min(rect.width - 210, Math.max(10, e.clientX - rect.left + 12))}px`;
      tip.style.top = `${Math.max(8, e.clientY - rect.top - 48)}px`;
      tip.innerHTML = `<strong>${label}</strong> <small>(${NODE_ROLES[label]})</small><br>Current: ${getNodeReadout(label)}${corr !== undefined ? `<br>Jam corr: r = ${corr.toFixed(2)}` : ""}`;
      return;
    }
  }
  tip.hidden = true;
});

$("#graph").addEventListener("mouseleave", () => {
  state.hoveredNode = null;
  state.hoveredEdge = null;
  $("#graph-tooltip").hidden = true;
});

$("#graph").addEventListener("click", () => {
  if (!state.hoveredNode) return;
  const node = state.hoveredNode;
  const qMap = {
    "Motor current": "Does motor current cause jams?",
    "Infeed rate": "Solve all problems",
    "Bagger capacity": "Compare interventions",
    "Queue": "Why is it backing up?",
    "Previous queue": "Why is it backing up?",
    "Jam risk": "How accurate is the model?",
  };
  openAndAskTwin(qMap[node] || "Why is it backing up?", `Explain causal node: ${node}`);
});

function animationLoop(now) {
  renderTwinFrame(now);
  renderGraphFrame(now);
  drawAnimatedForecast(now);
  requestAnimationFrame(animationLoop);
}

async function run(action) {
  report(null);
  try { await action(); }
  catch (error) { report(error); }
}

// ---------------- 7. GUIDED 4-STEP JUDGE PITCH TOUR & BRIEF EXPORT ----------------
function initPitchTour() {
  const banner = $("#pitch-banner");
  const steps = [
    {
      badge: "Step 1 of 4 · The Slowdown Crisis",
      title: "Detecting Why the Line Is Backing Up",
      body: "Queue is at 24 loaves while Infeed (74/m) outpaces Bagger capacity (61/m) by +13/min. Baseline minute-5 jam risk spikes past 90%. Watch the loaves stack in the live buffer.",
      spotlight: "#twin-card",
      action: async () => {
        document.querySelector('.chip-btn[data-preset="crisis"]')?.click();
        $("#twin-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
      },
    },
    {
      badge: "Step 2 of 4 · The Correlation Trap",
      title: "Why Conventional ML Gets Fooled by Motor Current",
      body: "Motor current strongly correlates with jams (r = 0.75). Injecting a +2.0 A sensor bias flashes the oscilloscope warning—yet predicted jam risk moves 0.0 pp because Motor current is downstream of Queue.",
      spotlight: "#controls-card",
      action: async () => {
        setControlValues({ queue: 18, speed: 72, capacity: 64, reduction: 10, target: 25, floor: 62 });
        await run(simulate);
        $("#sensor-test")?.click();
        $("#twin-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
      },
    },
    {
      badge: "Step 3 of 4 · Gentlest Counterfactual Fix",
      title: "Finding the Smallest Feasible Speed Cut (3%)",
      body: "CausalTwin sweeps every 1% adjustment from 0% to 20% under identical shock draws. Slowing Infeed by just 3% drops risk below 25% while protecting the 62.0 loaves/min output floor.",
      spotlight: "#forecast-card",
      action: async () => {
        setControlValues({ queue: 18, speed: 72, capacity: 64, reduction: 3, target: 25, floor: 62 });
        setTwinMode("intervention");
        await run(simulate);
        $("#simulator-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
      },
    },
    {
      badge: "Step 4 of 4 · Live Causal Learning & Unseen Replay",
      title: "Validating on 30 Unseen Plant Runs",
      body: "Inspect how edge weights converge from 30 → 90 shifts with 0.7 pp Holdout Risk MAE, then scroll to Shift Replay to see root-cause attribution for unseen Run #92.",
      spotlight: "#graph-card",
      action: async () => {
        $("#causal-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
        $("#learn")?.click();
      },
    },
  ];

  let idx = 0;

  function clearSpotlights() {
    $$(".spotlight-ring").forEach((el) => el.classList.remove("spotlight-ring"));
  }

  async function showStep(i) {
    idx = Math.max(0, Math.min(steps.length - 1, i));
    const s = steps[idx];
    banner.hidden = false;
    $("#pitch-step-badge").textContent = s.badge;
    $("#pitch-step-title").textContent = s.title;
    $("#pitch-step-body").textContent = s.body;
    $("#pitch-prev").disabled = idx === 0;
    $("#pitch-next").textContent = idx === steps.length - 1 ? "Finish Tour ✓" : "Next Step →";
    clearSpotlights();
    $(s.spotlight)?.classList.add("spotlight-ring");
    await s.action();
  }

  $("#pitch-tour-btn")?.addEventListener("click", () => showStep(0));
  $("#pitch-prev")?.addEventListener("click", () => showStep(idx - 1));
  $("#pitch-next")?.addEventListener("click", () => {
    if (idx >= steps.length - 1) {
      banner.hidden = true;
      clearSpotlights();
    } else {
      showStep(idx + 1);
    }
  });
  $("#pitch-exit")?.addEventListener("click", () => {
    banner.hidden = true;
    clearSpotlights();
  });

  if (new URLSearchParams(window.location.search).get("tour") === "1") {
    setTimeout(() => showStep(0), 450);
  }
}

function initBriefExport() {
  const btn = $("#export-brief-btn");
  if (!btn) return;
  btn.addEventListener("click", () => {
    const a = state.assessment;
    const g = state.graph;
    const v = state.validation;
    const p = state.payload;
    if (!a || !g || !v) return;

    const rec = a.recommendation
      ? `Reduce infeed by ${a.recommendation.reduction}% -> ${percent(a.recommendation.result.risk)} risk @ ${a.recommendation.result.throughput.toFixed(1)} loaves/min`
      : "No 0-20% speed reduction satisfies both risk limit and throughput floor.";

    const md = [
      "# CausalTwin Incident & Counterfactual Brief",
      `Generated: ${new Date().toISOString()}`,
      "",
      "## Operating Point",
      `- Initial Queue: ${p.queue.toFixed(1)} loaves`,
      `- Infeed Belt Speed: ${p.speed.toFixed(1)} loaves/min`,
      `- Bagger Capacity: ${p.capacity.toFixed(1)} loaves/min`,
      `- Targets: Risk <= ${(p.target * 100).toFixed(0)}%, Throughput >= ${p.floor.toFixed(1)} loaves/min`,
      "",
      "## Diagnosis & Recommendation",
      `- Root Cause: ${a.diagnosis.root_cause}`,
      `- Baseline Min-5 Risk (0% cut): ${percent(a.baseline.risk)}`,
      `- Selected (${p.reduction}% cut): ${percent(a.selected.risk)} risk, ${a.selected.throughput.toFixed(1)} loaves/min`,
      `- Gentlest Viable Fix: ${rec}`,
      `- False Alarm Check (+2.0 A Motor Current): 0.0 pp risk improvement (r = ${g.motor_jam_correlation.toFixed(2)})`,
      "",
      "## Model Validation & Causal Edges",
      `- Training Corpus: ${g.runs} runs | Unseen Holdout: ${v.holdout_runs} runs`,
      `- Holdout Risk MAE: ${points(v.risk_mae)} | 10% Intervention Effect MAE: ${points(v.effect_mae)}`,
      ...g.edges.map((e) => `- ${e.parent} -> ${e.child}: ${e.weight >= 0 ? "+" : ""}${e.weight.toFixed(3)} (90% CI: ${e.interval.map((x) => x.toFixed(3)).join(", ")})`),
    ].join("\n");

    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "causaltwin-incident-brief.md";
    link.click();
    URL.revokeObjectURL(url);

    const orig = btn.textContent;
    btn.textContent = "Brief Exported ✓";
    setTimeout(() => { btn.textContent = orig; }, 1800);
  });
}

function buildWholeReportMarkdown(data) {
  const s = data.scenario;
  const a = data.assessment;
  const g = data.graph;
  const v = data.validation;
  const attr = data.attribution;
  const rec = a.recommendation;
  const [ciLo, ciHi] = a.risk_reduction_interval;

  return [
    "# CausalTwin — Whole Operations & Causal Audit Report",
    `Generated: ${new Date().toLocaleString()}`,
    "",
    "## 1. Executive Summary & Operating Point",
    `- Queue: ${s.queue.toFixed(1)} loaves | Infeed: ${s.speed.toFixed(1)}/min | Bagger Capacity: ${s.capacity.toFixed(1)}/min`,
    `- Goals: Min-5 Jam Risk <= ${(s.target * 100).toFixed(0)}% | Output Floor >= ${s.floor.toFixed(1)} loaves/min`,
    `- Root Cause: ${a.diagnosis.root_cause}`,
    `- Baseline Risk (0% cut): ${percent(a.baseline.risk)} (${a.baseline.throughput.toFixed(1)} loaves/min)`,
    `- Selected (${s.reduction}% cut): ${percent(a.selected.risk)} risk (${a.selected.throughput.toFixed(1)} loaves/min, 90% CI reduction: ${points(ciLo)} to ${points(ciHi)})`,
    `- Gentlest Viable Fix: ${rec ? `-${rec.reduction}% (${percent(rec.result.risk)} risk @ ${rec.result.throughput.toFixed(1)}/min)` : "No 0-20% cut meets both targets"}`,
    `- False-Alarm Proof (+2.0 A Motor Current): 0.0 pp risk change (obs. r = ${g.motor_jam_correlation.toFixed(2)})`,
    "",
    "## 2. Structural Causal Edges (90% Bootstrap CI)",
    ...g.edges.map((e) => `- ${e.parent} -> ${e.child}: ${e.weight >= 0 ? "+" : ""}${e.weight.toFixed(3)} [${e.interval.map((x) => x.toFixed(3)).join(", ")}] (${e.evidence})`),
    "",
    "## 3. Learning Convergence & Holdout Validation (30 Unseen Runs)",
    ...data.convergence.map((c) => `- ${c.runs} shifts: Risk MAE = ${points(c.risk_mae)}, 10% Effect MAE = ${points(c.effect_mae)}, Motor r = ${c.motor_jam_correlation.toFixed(3)}`),
    "",
    "## 4. Multi-Lever Counterfactual Comparison",
    ...data.comparison.rows.map((r) => `- ${r.name} (${r.parameter}): ${percent(r.risk)} (${r.risk_delta_pp >= 0 ? "+" : ""}${r.risk_delta_pp.toFixed(1)} pp), ${r.throughput.toFixed(1)}/min — ${r.feasible ? "Hits Goals" : "Misses"}`),
    "",
    "## 5. Full 0–20% Speed Reduction Sweep",
    "| Cut | Min-5 Risk | Output | End Queue | Feasible |",
    "| --- | --- | --- | --- | --- |",
    ...a.candidates.map((c) => `| -${c.reduction}% | ${percent(c.risk)} | ${c.throughput.toFixed(1)}/m | ${c.queue.toFixed(1)} | ${c.feasible ? "Yes" : "No"} |`),
    "",
    `## 6. Held-Out Incident Attribution (Run #${attr.run})`,
    `- ${attr.summary}`,
    `- Infeed-over-capacity share: ${attr.inflow_attribution_pct.toFixed(0)}% | Queue carryover share: ${attr.carryover_attribution_pct.toFixed(0)}%`,
    `- Unseen Corpus Totals (${data.holdout_overview.total_runs} runs): ${data.holdout_overview.total_jams} total jam alerts across ${data.holdout_overview.runs_with_jams} runs`,
    "",
    `## 7. Company Operations & Audit Log (${data.company?.company_name || "Operations"})`,
    `- Dataset Source: ${data.dataset?.source || "Bundled Plant Telemetry"}`,
    `- Unit Economics: $${Number(data.company?.cost_per_jam ?? 450).toFixed(0)}/jam · $${Number(data.company?.unit_margin ?? 0.35).toFixed(2)}/unit · ${Number(data.company?.shift_hours ?? 8)}h shift`,
    ...(data.audit_logs?.length
      ? data.audit_logs.slice(0, 8).map((l) => `- [${l.timestamp}] ${l.operator} · ${l.asset_name}: ${l.action} (Savings: $${Number(l.estimated_savings_usd || 0).toFixed(0)})`)
      : ["- No operator sign-offs recorded yet."]),
  ].join("\n");
}

function renderWholeReportModal(data) {
  const s = data.scenario;
  const a = data.assessment;
  const g = data.graph;
  const v = data.validation;
  const attr = data.attribution;
  const rec = a.recommendation;
  const [ciLo, ciHi] = a.risk_reduction_interval;

  $("#report-meta").textContent = `Generated ${new Date().toLocaleTimeString()} · Corpus: ${g.runs} training runs · Holdout: ${v.holdout_runs} unseen runs · Selected Shift: Run #${attr.run}`;

  $("#report-body").innerHTML = `
    <section class="report-section">
      <h3><span>1. Executive Diagnosis &amp; Minimum Intervention</span><span class="rec-pill ${rec ? "" : "miss"}">${rec ? `Recommended: -${rec.reduction}%` : "No Feasible Cut"}</span></h3>
      <div class="report-kpi-grid">
        <div class="report-kpi"><span>Baseline Risk (0% cut)</span><strong class="coral">${percent(a.baseline.risk)}</strong></div>
        <div class="report-kpi"><span>Selected (${s.reduction}% cut)</span><strong class="cyan">${percent(a.selected.risk)}</strong></div>
        <div class="report-kpi"><span>Expected Output</span><strong class="blue">${a.selected.throughput.toFixed(1)}/min</strong></div>
        <div class="report-kpi"><span>Holdout Risk MAE</span><strong>${points(v.risk_mae)}</strong></div>
      </div>
      <p style="margin:6px 0"><strong>Root Cause:</strong> ${a.diagnosis.root_cause}</p>
      <p style="margin:6px 0"><strong>Counterfactual Proof:</strong> ${a.diagnosis.counterfactual_statement}</p>
      <p class="muted small-note" style="margin:4px 0 0">90% bootstrap CI for ${s.reduction}% cut risk improvement: ${points(ciLo)} to ${points(ciHi)}.</p>
    </section>

    <section class="report-section">
      <h3><span>2. Learning Convergence (30 → 60 → 90 Shifts)</span><span class="pill">Motor r = ${g.motor_jam_correlation.toFixed(2)} vs Causal 0.0 pp</span></h3>
      <div class="report-table-wrap">
        <table class="report-table">
          <thead><tr><th>Training Shifts</th><th>Holdout Risk MAE</th><th>10% Intervention Effect MAE</th><th>Motor Jam Corr (r)</th></tr></thead>
          <tbody>
            ${data.convergence.map((c) => `
              <tr>
                <td><strong>${c.runs} runs</strong></td>
                <td>${points(c.risk_mae)}</td>
                <td>${points(c.effect_mae)}</td>
                <td>${c.motor_jam_correlation.toFixed(3)}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
    </section>

    <section class="report-section">
      <h3><span>3. Structural Causal Graph Edges (90% Bootstrap CI)</span></h3>
      <div class="report-table-wrap">
        <table class="report-table">
          <thead><tr><th>Causal Edge</th><th>Weight</th><th>90% Interval</th><th>Evidence Source</th></tr></thead>
          <tbody>
            ${g.edges.map((e) => `
              <tr>
                <td><strong>${e.parent} → ${e.child}</strong></td>
                <td>${e.weight >= 0 ? "+" : ""}${e.weight.toFixed(3)}</td>
                <td>[${e.interval.map((x) => x.toFixed(3)).join(", ")}]</td>
                <td>${e.evidence}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
    </section>

    <section class="report-section">
      <h3><span>4. Multi-Lever Counterfactual Comparison</span></h3>
      <div class="report-table-wrap">
        <table class="report-table">
          <thead><tr><th>Action</th><th>Parameter</th><th>Nature</th><th>Min-5 Risk</th><th>Delta</th><th>Output</th><th>Status</th></tr></thead>
          <tbody>
            ${data.comparison.rows.map((r) => `
              <tr>
                <td><strong>${r.name}</strong></td>
                <td>${r.parameter}</td>
                <td>${r.causal ? "Causal Lever" : "Symptom Only"}</td>
                <td>${percent(r.risk)}</td>
                <td>${r.risk_delta_pp >= 0 ? "+" : ""}${r.risk_delta_pp.toFixed(1)} pp</td>
                <td>${r.throughput.toFixed(1)}/min</td>
                <td><span class="rec-pill ${r.feasible ? "" : "miss"}">${r.feasible ? "Hits Goals" : "Misses"}</span></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
    </section>

    <section class="report-section">
      <h3><span>5. Complete 0–20% Speed Reduction Sweep</span><span class="muted small-note">Goals: Risk ≤ ${(s.target * 100).toFixed(0)}%, Output ≥ ${s.floor.toFixed(1)}/m</span></h3>
      <div class="report-table-wrap">
        <table class="report-table">
          <thead><tr><th>Slowdown</th><th>Min-5 Risk</th><th>Output</th><th>End Queue</th><th>Feasible</th></tr></thead>
          <tbody>
            ${a.candidates.map((c) => `
              <tr>
                <td><strong>-${c.reduction}%</strong>${rec && c.reduction === rec.reduction ? " ★" : ""}</td>
                <td>${percent(c.risk)}</td>
                <td>${c.throughput.toFixed(1)}/min</td>
                <td>${c.queue.toFixed(1)} loaves</td>
                <td><span class="rec-pill ${c.feasible ? "" : "miss"}">${c.feasible ? "Yes" : "No"}</span></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
    </section>

    <section class="report-section">
      <h3><span>6. Held-Out Incident Attribution &amp; Unseen Fleet Summary</span><span class="pill">Run #${attr.run}</span></h3>
      <p style="margin:4px 0 10px">${attr.summary}</p>
      <div class="report-kpi-grid">
        <div class="report-kpi"><span>Infeed Surplus Share</span><strong class="coral">${attr.inflow_attribution_pct.toFixed(0)}%</strong></div>
        <div class="report-kpi"><span>Carryover Share</span><strong class="blue">${attr.carryover_attribution_pct.toFixed(0)}%</strong></div>
        <div class="report-kpi"><span>Unseen Runs w/ Jams</span><strong>${data.holdout_overview.runs_with_jams} / ${data.holdout_overview.total_runs}</strong></div>
        <div class="report-kpi"><span>Total Unseen Alerts</span><strong class="coral">${data.holdout_overview.total_jams}</strong></div>
      </div>
    </section>

    <section class="report-section">
      <h3><span>7. Company Governance, Economics &amp; Audit Trail</span><span class="pill">${data.company?.company_name || "Operations"}</span></h3>
      <p class="muted small-note" style="margin:2px 0 8px">Source: <strong>${data.dataset?.source || "Bundled Telemetry"}</strong> · Jam Cost: $${Number(data.company?.cost_per_jam ?? 450).toFixed(0)} · Unit Margin: $${Number(data.company?.unit_margin ?? 0.35).toFixed(2)}</p>
      ${data.audit_logs?.length ? `
        <div class="report-table-wrap">
          <table class="report-table">
            <thead><tr><th>Time</th><th>Operator</th><th>Asset</th><th>Action</th><th>Est. Savings</th></tr></thead>
            <tbody>
              ${data.audit_logs.slice(0, 8).map((l) => `
                <tr>
                  <td>${l.timestamp}</td>
                  <td>${l.operator}</td>
                  <td>${l.asset_name}</td>
                  <td>${l.action}</td>
                  <td class="cyan">$${Number(l.estimated_savings_usd || 0).toFixed(0)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      ` : `<p class="muted small-note">No operator sign-offs logged yet.</p>`}
    </section>
  `;
}

function initWholeReport() {
  const modal = $("#report-modal");
  if (!modal) return;
  let latestReport = null;

  function downloadFile(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function openWholeReport() {
    modal.hidden = false;
    $("#report-meta").textContent = "Compiling full audit report from live CausalTwin engine…";
    $("#report-body").innerHTML = `<p class="muted">Running causal graph, convergence, 0–20% counterfactual sweep, and holdout attribution…</p>`;
    try {
      const runId = Number($("#run-select")?.value || 92);
      const data = await request("/api/report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: state.payload, run_id: Math.max(90, Math.min(119, runId)) }),
      });
      latestReport = data;
      renderWholeReportModal(data);
    } catch (err) {
      $("#report-body").innerHTML = `<p class="coral">Failed to generate report: ${err.message}</p>`;
    }
  }

  $("#nav-report-tag")?.addEventListener("click", openWholeReport);
  $("#generate-report-btn")?.addEventListener("click", openWholeReport);
  $("#report-close")?.addEventListener("click", () => { modal.hidden = true; });
  modal.addEventListener("click", (e) => {
    if (e.target === modal) modal.hidden = true;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) modal.hidden = true;
  });

  $("#report-print-btn")?.addEventListener("click", () => window.print());
  $("#report-dl-pptx")?.addEventListener("click", () => {
    const p = state.payload;
    const runId = Math.max(90, Math.min(119, Number($("#run-select")?.value || 92)));
    const qs = new URLSearchParams({
      queue: p.queue, speed: p.speed, capacity: p.capacity,
      reduction: p.reduction, target: p.target, floor: p.floor, run_id: runId,
    });
    window.location.href = `/api/pitch/pptx?${qs.toString()}`;
  });
  $("#report-dl-md")?.addEventListener("click", () => {
    if (!latestReport) return;
    downloadFile("causaltwin-whole-report.md", buildWholeReportMarkdown(latestReport), "text/markdown;charset=utf-8");
  });
  $("#report-dl-json")?.addEventListener("click", () => {
    if (!latestReport) return;
    downloadFile("causaltwin-whole-report.json", JSON.stringify(latestReport, null, 2), "application/json;charset=utf-8");
  });
  $("#report-copy-btn")?.addEventListener("click", async () => {
    if (!latestReport) return;
    const btn = $("#report-copy-btn");
    await navigator.clipboard?.writeText(buildWholeReportMarkdown(latestReport)).catch(() => {});
    const orig = btn.textContent;
    btn.textContent = "Copied ✓";
    setTimeout(() => { btn.textContent = orig; }, 1600);
  });
}

function initThemeToggle() {
  const btn = $("#theme-toggle");
  if (!btn) return;
  const sync = () => {
    btn.textContent = isLight() ? "☾" : "☀";
  };
  sync();
  btn.addEventListener("click", () => {
    const next = isLight() ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("causaltwin-theme-v2", next);
    sync();
    drawSweepChart();
    if (lastReplayArgs) drawReplayChart(...lastReplayArgs);
    if (state.assessment) updateDiagnosisAndLevers(state.assessment);
  });
}

function initWebsiteEffects() {
  const reveals = $$(".reveal");
  if ("IntersectionObserver" in window) {
    const revObs = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("visible");
          revObs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.06 });
    reveals.forEach((el) => revObs.observe(el));

    const sections = $$(".section-anchor");
    const navLinks = $$(".nav-link");
    const navObs = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          const id = entry.target.getAttribute("id");
          navLinks.forEach((link) => {
            link.classList.toggle("active", link.getAttribute("href") === `#${id}`);
          });
        }
      });
    }, { rootMargin: "-30% 0px -60% 0px" });
    sections.forEach((sec) => navObs.observe(sec));
  } else {
    reveals.forEach((el) => el.classList.add("visible"));
  }
}

// ---------------- 8. CONTINUOUS INGESTION & CHATBOT ----------------
async function ingestNewEpisode(mode) {
  $("#batch").value = "90";
  const body = mode === "custom"
    ? {
      mode: "custom",
      queue: state.payload.queue,
      speed: state.payload.speed,
      capacity: state.payload.capacity,
      motor_bias: state.twinMode === "bias" ? 2.0 : 0.0,
    }
    : { mode };
  const res = await request("/api/ingest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  $("#ingest-status").textContent = `Corpus: ${res.total_runs} training runs (+${res.added_runs} live · last peakQ ${res.peak_queue.toFixed(1)})`;
  await Promise.all([simulate(), updateEvidence()]);
}

$("#ingest-fault")?.addEventListener("click", () => run(() => ingestNewEpisode("fault")));
$("#ingest-balanced")?.addEventListener("click", () => run(() => ingestNewEpisode("balanced")));
$("#ingest-custom")?.addEventListener("click", () => run(() => ingestNewEpisode("custom")));
$("#ingest-reset")?.addEventListener("click", () => run(async () => {
  $("#batch").value = "90";
  await request("/api/reset_stream", { method: "POST" });
  await Promise.all([simulate(), updateEvidence()]);
}));

$("#run-select")?.addEventListener("change", (e) => updateAttribution(Number(e.target.value)));

function updateChatContextBadge() {
  const p = state.payload;
  if ($("#chat-context-badge")) {
    $("#chat-context-badge").textContent = `Q=${p.queue.toFixed(0)} · Infeed=${p.speed.toFixed(0)} · Cap=${p.capacity.toFixed(0)} · Cut=${p.reduction}%`;
  }
}

function appendChatMessage(role, text, extra = {}) {
  const container = $("#chat-messages");
  const msg = document.createElement("div");
  msg.className = `chat-msg ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "chat-bubble";
  bubble.textContent = text;
  msg.appendChild(bubble);

  if (extra.badges?.length) {
    const badgeRow = document.createElement("div");
    badgeRow.className = "chat-badges";
    extra.badges.forEach((b) => {
      const span = document.createElement("span");
      span.className = "chat-badge";
      span.textContent = b;
      badgeRow.appendChild(span);
    });
    msg.appendChild(badgeRow);
  }

  if (extra.suggested_controls) {
    const applyBtn = document.createElement("button");
    applyBtn.type = "button";
    applyBtn.className = "chat-apply-btn";
    applyBtn.textContent = "Apply Scenario to Live Twin & Lab";
    applyBtn.addEventListener("click", () => {
      setControlValues(extra.suggested_controls);
      setTwinMode("intervention");
      run(simulate);
      $("#twin-section")?.scrollIntoView({ behavior: "smooth" });
    });
    msg.appendChild(applyBtn);
  }

  if (extra.followups?.length) {
    const chipRow = document.createElement("div");
    chipRow.className = "chat-chips";
    extra.followups.forEach((f) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chat-chip";
      btn.dataset.q = f;
      btn.textContent = f;
      chipRow.appendChild(btn);
    });
    msg.appendChild(chipRow);
  }

  container.appendChild(msg);
  container.scrollTop = container.scrollHeight;
  return msg;
}

async function askChatbot(query, displayLabel = null) {
  const trimmed = query.trim();
  if (!trimmed) return;
  appendChatMessage("user", displayLabel || trimmed);
  const thinking = appendChatMessage("bot", "Running causal inference…");
  try {
    const res = await request("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: trimmed, context: state.payload }),
    });
    thinking.remove();
    appendChatMessage("bot", res.reply, res);
  } catch (err) {
    thinking.remove();
    appendChatMessage("bot", `Error querying CausalTwin engine: ${err.message}`);
  }
}

function openAndAskTwin(query, displayLabel = null) {
  const drawer = $("#chat-drawer");
  const launcher = $("#chat-launcher");
  if (drawer && launcher) {
    drawer.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
  }
  askChatbot(query, displayLabel);
}

function initAnswerableStudioBoxes() {
  const selector = ".kpi-card, #diagnosis-strip, .recommendation, #sensor-box, .lever-item, #edges li, .val-chip, #compare-body tr, #attribution-card, #company-section .report-kpi";
  const markAll = () => {
    $$(selector).forEach((el) => el.classList.add("answerable-box"));
  };
  markAll();
  const obs = new MutationObserver(markAll);
  const mainEl = $(".studio-main");
  if (mainEl) {
    obs.observe(mainEl, { childList: true, subtree: true });
    mainEl.addEventListener("click", (e) => {
      if (e.target.closest("button, a, input, select, textarea, label")) return;
      const box = e.target.closest(selector);
      if (!box) return;
      const txt = (box.textContent || "").toLowerCase();
      let query = "Solve all problems";
      let label = "Explain this metric";
      if (box.matches("#attribution-card")) {
        const runId = $("#run-select")?.value || "92";
        query = `Explain Run #${runId}`;
        label = `Explain Run #${runId}`;
      } else if (box.closest("#company-section")) {
        query = "Show shift ROI";
        label = "Explain Shift ROI & Policy";
      } else if (txt.includes("motor") || box.matches("#sensor-box")) {
        query = "Does motor current cause jams?";
        label = "Explain Motor Current vs Jam Risk";
      } else if (txt.includes("mae") || txt.includes("unseen") || box.matches(".val-chip")) {
        query = "How accurate is the model?";
        label = "Explain Holdout Validation MAE";
      } else if (box.matches("#compare-body tr") || box.matches(".lever-item")) {
        query = "Compare interventions";
        label = `Compare: ${(box.querySelector("strong, span")?.textContent || "Intervention").trim()}`;
      } else if (txt.includes("risk if unchanged") || box.matches("#diagnosis-strip")) {
        query = "Why is it backing up?";
        label = "Why is the line backing up?";
      } else if (txt.includes("tweak") || txt.includes("gentlest") || box.matches(".recommendation")) {
        query = "Solve all problems";
        label = "Explain Gentlest Viable Fix";
      } else if (txt.includes("expected output") || txt.includes("throughput")) {
        query = `What if I cut speed by ${state.payload.reduction}%?`;
        label = `Check output at -${state.payload.reduction}% cut`;
      } else if (box.matches("#edges li")) {
        const edgeTxt = box.textContent.split(":")[0].trim();
        query = edgeTxt.includes("Motor") ? "Does motor current cause jams?" : "Why is it backing up?";
        label = `Explain causal edge: ${edgeTxt}`;
      }
      openAndAskTwin(query, label);
    });
  }
}

function initChatbot() {
  const drawer = $("#chat-drawer");
  const launcher = $("#chat-launcher");
  const toggleDrawer = (open) => {
    drawer.hidden = !open;
    launcher.setAttribute("aria-expanded", String(open));
    if (open) $("#chat-input")?.focus();
  };
  launcher?.addEventListener("click", () => toggleDrawer(drawer.hidden));
  $("#chat-close")?.addEventListener("click", () => toggleDrawer(false));

  $("#chat-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#chat-input");
    const val = input.value;
    input.value = "";
    askChatbot(val);
  });

  $("#chat-messages")?.addEventListener("click", (e) => {
    const chip = e.target.closest(".chat-chip");
    if (chip && chip.dataset.q) {
      askChatbot(chip.dataset.q);
    }
  });
}

async function initSession() {
  try {
    const res = await fetch("/api/auth/me");
    if (res.ok) {
      const { user } = await res.json();
      if (user && $("#user-badge")) $("#user-badge").textContent = `${user.name} · ${user.role}`;
    }
  } catch {
    // Non-blocking
  }
  $("#logout-btn")?.addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });
}

initThemeToggle();
initWebsiteEffects();
initChatbot();
initSession();
initBriefExport();
initWholeReport();
initCompanyOps();
initAnswerableStudioBoxes();
requestAnimationFrame(animationLoop);
run(async () => {
  await Promise.all([simulate(), updateEvidence(), loadHeldoutRuns()]);
  initPitchTour();
});

// ---------------- 9. COMPANY ASSETS, ROI, CSV UPLOAD & AUDIT LOG ----------------
function computeROI() {
  const a = state.assessment;
  const c = state.company;
  if (!a || !c) return { jamSaved: 0, outputVal: 0, netVal: 0 };
  const riskDrop = Math.max(0, a.baseline.risk - a.selected.risk);
  const shiftHrs = Number(c.shift_hours || 8);
  const costPerJam = Number(c.cost_per_jam || 450);
  const unitMargin = Number(c.unit_margin || 0.35);
  const jamSaved = riskDrop * shiftHrs * 2 * costPerJam;
  const outputVal = a.selected.throughput * 60 * shiftHrs * unitMargin;
  return { jamSaved, outputVal, netVal: jamSaved + outputVal };
}

function updateROI() {
  const a = state.assessment;
  const c = state.company;
  if (!a || !c) return;
  const { jamSaved, outputVal, netVal } = computeROI();
  const fmtMoney = (v) => `$${Math.round(v).toLocaleString()}`;
  if ($("#roi-jam-saved")) $("#roi-jam-saved").textContent = fmtMoney(jamSaved);
  if ($("#roi-output-val")) $("#roi-output-val").textContent = fmtMoney(outputVal);
  if ($("#roi-net-val")) $("#roi-net-val").textContent = fmtMoney(netVal);
  if ($("#roi-inline-summary")) {
    $("#roi-inline-summary").textContent = `Est. shift jam savings: ${fmtMoney(jamSaved)} · Output value: ${fmtMoney(outputVal)}`;
  }
  const selPct = a.selected.risk * 100;
  const warn = Number(c.alert_warn_pct || 20);
  const crit = Number(c.alert_crit_pct || 40);
  const pill = $("#policy-alert-pill");
  if (pill) {
    if (selPct >= crit) {
      pill.textContent = `Policy: CRITICAL (≥${crit}%)`;
      pill.style.color = "var(--coral)";
    } else if (selPct >= warn) {
      pill.textContent = `Policy: WARNING (≥${warn}%)`;
      pill.style.color = "var(--amber)";
    } else {
      pill.textContent = `Policy: COMPLIANT (<${warn}%)`;
      pill.style.color = "var(--cyan)";
    }
  }
}

function renderAuditLogs(logs) {
  state.auditLogs = logs || [];
  const ul = $("#audit-log-list");
  if (!ul) return;
  if (!state.auditLogs.length) {
    ul.innerHTML = `<li class="muted">No operator sign-offs recorded yet. Click <strong>Approve &amp; Sign Off Action</strong> in the What-If Lab to log one.</li>`;
    return;
  }
  ul.replaceChildren(...state.auditLogs.map((item) => {
    const li = document.createElement("li");
    li.className = "audit-item";
    const riskTxt = item.baseline_risk > 0
      ? `Risk ${percent(item.baseline_risk)} → ${percent(item.new_risk)} · ${item.throughput.toFixed(1)}/min`
      : item.notes;
    const savTxt = item.estimated_savings_usd > 0 ? `<strong class="cyan">+$${Math.round(item.estimated_savings_usd).toLocaleString()} saved</strong>` : "";
    li.innerHTML = `
      <div class="audit-item-head">
        <strong>${item.action}</strong>
        ${savTxt}
      </div>
      <div>${item.asset_name} · <span class="muted">${riskTxt}</span></div>
      <div class="audit-item-meta">${item.timestamp} · Signed off by ${item.operator}</div>
    `;
    return li;
  }));
}

function applyCompanyAsset(asset) {
  if (!asset) return;
  state.activeAsset = asset;
  if ($("#studio-line-title")) $("#studio-line-title").textContent = asset.name;
  setControlValues({
    queue: asset.queue,
    speed: asset.speed,
    capacity: asset.capacity,
    reduction: asset.reduction,
    target: Math.round(asset.target * 100),
    floor: asset.floor,
  });
}

function syncCompanyUI(data) {
  const c = data.company;
  state.company = c;
  if ($("#comp-name")) $("#comp-name").value = c.company_name;
  if ($("#comp-jam-cost")) $("#comp-jam-cost").value = c.cost_per_jam;
  if ($("#comp-unit-margin")) $("#comp-unit-margin").value = c.unit_margin;
  if ($("#comp-shift-hrs")) $("#comp-shift-hrs").value = c.shift_hours;
  if ($("#comp-warn-pct")) $("#comp-warn-pct").value = c.alert_warn_pct;
  if ($("#comp-crit-pct")) $("#comp-crit-pct").value = c.alert_crit_pct;

  if ($("#dataset-badge") && data.dataset) {
    $("#dataset-badge").textContent = data.dataset.is_custom ? `Custom: ${data.dataset.source}` : "Bundled Telemetry";
  }

  const select = $("#asset-select");
  if (select && c.assets?.length) {
    select.replaceChildren(...c.assets.map((a) => {
      const opt = document.createElement("option");
      opt.value = a.id;
      opt.textContent = a.name;
      return opt;
    }));
    select.value = c.active_asset_id || c.assets[0].id;
    const active = c.assets.find((a) => a.id === select.value) || c.assets[0];
    state.activeAsset = active;
    if ($("#studio-line-title")) $("#studio-line-title").textContent = active.name;
  }

  renderAuditLogs(data.audit_logs || []);
  updateROI();
}

async function initCompanyOps() {
  try {
    const data = await request("/api/company");
    syncCompanyUI(data);
  } catch {
    // Non-blocking
  }

  $("#asset-select")?.addEventListener("change", async (e) => {
    const id = e.target.value;
    const asset = state.company?.assets?.find((a) => a.id === id);
    if (!asset) return;
    applyCompanyAsset(asset);
    setTwinMode("intervention");
    await run(simulate);
    request("/api/company/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active_asset_id: id }),
    }).catch(() => {});
  });

  $("#company-settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = Object.fromEntries(new FormData(e.target));
    const payload = {
      company_name: raw.company_name,
      cost_per_jam: Number(raw.cost_per_jam),
      unit_margin: Number(raw.unit_margin),
      shift_hours: Number(raw.shift_hours),
      alert_warn_pct: Number(raw.alert_warn_pct),
      alert_crit_pct: Number(raw.alert_crit_pct),
    };
    const res = await request("/api/company/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.company = res.company;
    updateROI();
    $("#company-save-status").textContent = "Policy saved ✓";
    setTimeout(() => { $("#company-save-status").textContent = ""; }, 2000);
  });

  $("#approve-action-btn")?.addEventListener("click", async () => {
    const a = state.assessment;
    if (!a) return;
    const btn = $("#approve-action-btn");
    const { jamSaved } = computeROI();
    const res = await request("/api/audit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        asset_name: state.activeAsset?.name || "Line 01 · Bakery Packaging",
        action: `Approved -${state.payload.reduction}% speed adjustment`,
        baseline_risk: a.baseline.risk,
        new_risk: a.selected.risk,
        throughput: a.selected.throughput,
        estimated_savings_usd: jamSaved,
        notes: a.diagnosis.root_cause.slice(0, 220),
      }),
    });
    renderAuditLogs(res.audit_logs);
    const orig = btn.textContent;
    btn.textContent = "Approved & Logged ✓";
    setTimeout(() => { btn.textContent = orig; }, 1800);
  });

  $("#clear-audit-btn")?.addEventListener("click", async () => {
    const res = await request("/api/audit", { method: "DELETE" });
    renderAuditLogs(res.audit_logs);
  });

  // CSV Upload Modal
  const csvModal = $("#csv-modal");
  const csvErr = $("#csv-error");
  $("#open-csv-btn")?.addEventListener("click", () => { csvErr.hidden = true; csvModal.hidden = false; });
  $("#csv-close")?.addEventListener("click", () => { csvModal.hidden = true; });
  csvModal?.addEventListener("click", (e) => { if (e.target === csvModal) csvModal.hidden = true; });

  $("#csv-file-input")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    $("#csv-text-input").value = await file.text();
  });

  $("#csv-upload-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    csvErr.hidden = true;
    const file = $("#csv-file-input")?.files?.[0];
    const filename = file?.name || "company_telemetry.csv";
    const csv_text = $("#csv-text-input").value;
    try {
      const res = await request("/api/company/upload_csv", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename, csv_text }),
      });
      if ($("#dataset-badge")) $("#dataset-badge").textContent = `Custom: ${filename} (${res.summary.runs} shifts)`;
      renderAuditLogs(res.audit_logs);
      csvModal.hidden = true;
      await Promise.all([simulate(), updateEvidence()]);
    } catch (err) {
      csvErr.hidden = false;
      csvErr.textContent = err.message;
    }
  });

  $("#reset-dataset-btn")?.addEventListener("click", async () => {
    const res = await request("/api/company/reset_dataset", { method: "POST" });
    if ($("#dataset-badge")) $("#dataset-badge").textContent = "Bundled Telemetry";
    renderAuditLogs(res.audit_logs);
    csvModal.hidden = true;
    await Promise.all([simulate(), updateEvidence()]);
  });

  // Add Custom Asset Modal
  const assetModal = $("#asset-modal");
  $("#open-asset-btn")?.addEventListener("click", () => { assetModal.hidden = false; });
  $("#asset-close")?.addEventListener("click", () => { assetModal.hidden = true; });
  assetModal?.addEventListener("click", (e) => { if (e.target === assetModal) assetModal.hidden = true; });

  $("#asset-create-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = Object.fromEntries(new FormData(e.target));
    const res = await request("/api/company/assets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: raw.name,
        unit: raw.unit,
        upstream_label: raw.upstream_label,
        bottleneck_label: raw.bottleneck_label,
        symptom_label: raw.symptom_label,
        queue: Number(raw.queue),
        speed: Number(raw.speed),
        capacity: Number(raw.capacity),
        floor: Number(raw.floor),
      }),
    });
    syncCompanyUI({ company: res.company, audit_logs: state.auditLogs });
    applyCompanyAsset(res.asset);
    assetModal.hidden = true;
    e.target.reset();
    await run(simulate);
  });
}
