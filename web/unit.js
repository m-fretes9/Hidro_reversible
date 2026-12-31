"use strict";

const unitView = byId("unit-view");
const unitCanvas = byId("unit-3d");
const unitContext = unitCanvas.getContext("2d");
let cameraYaw = -0.24;
let cameraPitch = 0.25;
let cameraZoom = 1;
let cutaway = true;
let targetHeight = 0;
let waterFlow = 0;
let currentPower = 0;
let shaftRpm = 0;
let rotorAngle = 0;
let previousFrame = 0;
let particleCount = 0;
let particles = [];
let frame;
const tau = 2 * Math.PI;
const polar = (radius, a, y) => [radius * Math.cos(a), y, radius * Math.sin(a)];
const volute = (t) => polar(1.18 - 0.22 * t, -Math.PI / 2 + tau * t, -1.18);
const penstock = (t) => [-3.15 * (1 - t), -0.5 - 0.68 * t, -1.18];
const draft = (t) => [1.6 * t * t, -1.52 - 1.02 * Math.sin((t * Math.PI) / 2), 0];
let geometry;
let drag;

function unitGeometry() {
  const mesh = [];
  let rotating = false;
  const face = (vertices, color) => mesh.push({ vertices, color, rotating });
  function ring(y, height, inner, outer, paint, open = false) {
    for (let i = 0; i < 40; i++) {
      if (open && cutaway && i < 20) continue;
      const a = (tau * i) / 40,
        b = (tau * (i + 1)) / 40;
      const base = [polar(outer, a, y), polar(outer, b, y), polar(inner, b, y), polar(inner, a, y)];
      const top = base.map(([x, h, z]) => [x, h + height, z]);
      face(top, paint[0]);
      face([base[0], base[1], top[1], top[0]], paint[1 + Math.floor(2 * (1 + Math.sin(a + 1)) * 0.74)]);
      face([base[2], base[3], top[3], top[2]], paint[3]);
      if (open && cutaway && (i === 20 || i === 39)) {
        const edge = i === 20 ? [0, 3] : [1, 2];
        face([...edge.map((j) => base[j]), ...edge.reverse().map((j) => top[j])], paint[0]);
      }
    }
  }
  function tube(path, radius, count, spiral = false) {
    let prev;
    for (let i = 0; i <= count; i++) {
      const t = i / count;
      const [x, y, z] = path(t);
      const [x1, y1] = path(t + 0.001);
      const slope = Math.atan2(y1 - y, x1 - x);
      const section = Array.from({ length: 16 }, (_, j) => {
        const a = (tau * j) / 16,
          r = radius(t);
        const u = r * Math.cos(a),
          v = r * Math.sin(a);
        if (spiral) return [x + u * Math.sin(t * tau), y + v, z - u * Math.cos(t * tau)];
        return [x - u * Math.sin(slope), y + u * Math.cos(slope), z + v];
      });
      if (prev) {
        for (let j = 0; j < 16; j++) {
          if (cutaway && (spiral ? t > 0.25 && t < 0.75 : j < 8)) continue;
          const k = (j + 1) % 16;
          face([prev[j], prev[k], section[k], section[j]], `hsl(202 51% ${32 + 13 * Math.cos((j * tau) / 16)}%)`);
        }
      }
      prev = section;
    }
  }
  function cuboid(x, y, z, w, h, d, colors) {
    const vertices = [
      [x, y, z],
      [x + w, y, z],
      [x + w, y + h, z],
      [x, y + h, z],
      [x, y, z + d],
      [x + w, y, z + d],
      [x + w, y + h, z + d],
      [x, y + h, z + d],
    ];
    const sides = [
      [0, 1, 2, 3],
      [4, 7, 6, 5],
      [0, 4, 5, 1],
      [3, 2, 6, 7],
      [0, 3, 7, 4],
      [1, 5, 6, 2],
    ];
    sides.forEach((side, index) =>
      face(
        side.map((id) => vertices[id]),
        colors[index % colors.length],
      ),
    );
  }
  const steel = ["#cadce6", "#9cb8c7", "#64859b", "#385569"];
  const copper = ["#ffd78f", "#e69951", "#c57230", "#754122"];
  const casing = ["#89bbcb", "#4e899f", "#36677f", "#1d4157"];
  tube(penstock, () => 0.34, 10);
  tube(volute, (t) => 0.34 - 0.23 * t, 48, true);
  tube(draft, (t) => 0.38 + 0.23 * t, 20);
  ring(-1.48, 0.06, 0.43, 1.07, casing, true);
  ring(-0.99, 0.08, 0.26, 1.08, steel, true);
  for (let i = 0; i < 16; i++) {
    const a = (tau * i) / 16;
    const start = polar(0.98, a, -1.43),
      end = polar(0.73, a + 0.2, -1.43);
    face([start, end, polar(0.73, a + 0.2, -0.99), polar(0.98, a, -0.99)], i % 2 ? steel[1] : steel[0]);
  }
  ring(0.65, 1.04, 0.98, 1.38, casing, true);
  for (let i = 0; i < 40; i++) {
    if (cutaway && i < 20) continue;
    const a = (tau * i) / 40;
    face(
      [polar(0.96, a, 0.68), polar(0.96, a + 0.085, 0.68), polar(0.96, a + 0.085, 1.73), polar(0.96, a, 1.73)],
      copper[1],
    );
  }
  for (const y of [-0.68, 0.36, 1.79]) {
    ring(y, 0.14, 0.15, 0.36, steel);
    ring(y + 0.14, 0.05, 0.15, 0.28, copper);
  }
  for (let i = 0; i < 3; i++) {
    // Phase leads leave separate stator slots. Each passes below the previous terminal.
    const x = 1.48 + i * 0.26;
    const y = 1.60 - i * 0.12;
    cuboid(1.24, y, -0.09, x - 1.24 + 0.13, 0.06, 0.18, steel);
    cuboid(x, y + 0.06, -0.09, 0.13, 1.78 - y - 0.06, 0.18, casing);
    cuboid(x, 1.78, -0.09, 0.13, 0.23, 0.18, copper);
  }
  cuboid(1.88, 0.23, -0.26, 0.88, 0.78, 0.54, steel);
  cuboid(1.88, -0.64, -0.26, 0.88, 0.73, 0.54, casing);
  cuboid(2, 0.65, 0.29, 0.45, 0.18, 0.02, ["#193d53"]);
  for (let j = 0; j < 4; j++) cuboid(2, -0.54 + j * 0.09, 0.29, 0.62, 0.04, 0.02, ["#152c3b"]);
  rotating = true;
  ring(-1.25, 3.4, 0, 0.155, steel);
  ring(0.72, 0.89, 0.15, 0.68, copper);
  for (let i = 0; i < 16; i++) {
    const a = (i * tau) / 16;
    const foot = [
      polar(0.65, a, 0.74),
      polar(0.92, a, 0.74),
      polar(0.92, a + 0.25, 0.74),
      polar(0.65, a + 0.25, 0.74),
    ];
    const top = foot.map(([x, y, z]) => [x, y + 0.86, z]);
    face(top, steel[0]);
    for (let j = 0; j < 3; j++) face([foot[j], foot[j + 1], top[j + 1], top[j]], copper[j + 1]);
  }
  ring(-1.08, 0.09, 0, 0.68, copper);
  ring(-1.58, 0.06, 0.33, 0.42, copper);
  for (let i = 0; i < 10; i++) {
    const a = (i * tau) / 10;
    const edge = (t, outside) =>
      polar(
        (outside ? 0.71 : 0.66) - (outside ? 0.31 : 0.56) * t,
        a + 0.88 * t + (outside ? 0.24 : 0),
        -1.07 - (outside ? 0.3 : 0.03) - 0.21 * t - 0.25 * t * t * (outside ? 0 : 1),
      );
    for (let j = 0; j < 8; j++) {
      face(
        [edge(j / 8, false), edge(j / 8, true), edge((j + 1) / 8, true), edge((j + 1) / 8, false)],
        `hsl(35 76% ${40 + 4 * j}%)`,
      );
    }
  }
  return mesh;
}

function drawUnit() {
  if (!unitView.open || !unitContext || !unitCanvas.clientWidth) return;
  const { width, height } = unitCanvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  unitCanvas.width = width * ratio;
  unitCanvas.height = height * ratio;
  const c = unitContext;
  c.scale(ratio, ratio);
  const scale = Math.min(width / 6.65, height / 5.7) * cameraZoom;
  function project([x, y, z]) {
    const a = x * Math.cos(cameraYaw) - z * Math.sin(cameraYaw);
    const b = x * Math.sin(cameraYaw) + z * Math.cos(cameraYaw);
    return [
      width * 0.5 + scale * a,
      height * 0.47 - scale * ((y - targetHeight) * Math.cos(cameraPitch) - b * Math.sin(cameraPitch)),
      y * Math.sin(cameraPitch) + b * Math.cos(cameraPitch),
    ];
  }
  function line(points, color, widthPx, arrow = false) {
    const vertices = points.map(project);
    c.beginPath();
    vertices.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.strokeStyle = color;
    c.lineWidth = widthPx;
    c.lineJoin = "round";
    c.stroke();
    if (arrow) {
      const [x, y] = vertices.at(-1),
        [px, py] = vertices.at(-2);
      const a = Math.atan2(y - py, x - px);
      c.beginPath();
      c.moveTo(x, y);
      for (const side of [-1, 1]) {
        c.lineTo(x - 10 * Math.cos(a + side * 0.54), y - 10 * Math.sin(a + side * 0.54));
      }
      c.closePath();
      c.fillStyle = color;
      c.fill();
    }
  }
  const rotate = ([x, y, z]) => [
    x * Math.cos(rotorAngle) - z * Math.sin(rotorAngle),
    y,
    x * Math.sin(rotorAngle) + z * Math.cos(rotorAngle),
  ];
  geometry ??= unitGeometry();
  const mesh = geometry
    .map(({ vertices, color, rotating }) => {
      const projected = vertices.map((v) => project(rotating ? rotate(v) : v));
      return { projected, color, depth: projected.reduce((sum, v) => sum + v[2], 0) / projected.length };
    })
    .sort((a, b) => a.depth - b.depth);
  for (const { projected, color } of mesh) {
    c.beginPath();
    projected.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.closePath();
    c.fillStyle = color;
    c.fill();
    c.lineWidth = 0.55;
    c.strokeStyle = color;
    c.stroke();
  }
  line(
    [
      [2.32, 0.23, 0.28],
      [2.32, 0.09, 0.28],
    ],
    "#ffcf86",
    2,
    true,
  );
  line(
    [
      [1.88, -0.26, 0.28],
      [0.5, -0.26, 0.28],
      [0.15, 0.08, 0.12],
    ],
    "#ffcf86",
    2,
    true,
  );
  for (const { t, lane } of particles) {
    const a = 0.36 + lane * 0.31;
    let point;
    if (t < 0.28) point = penstock(t / 0.28);
    else if (t < a) point = volute(((t - 0.28) / (a - 0.28)) * lane);
    else if (t < 0.76) {
      const f = (t - a) / (0.76 - a);
      point = polar(
        (1.18 - 0.22 * lane) * (1 - f) + 0.16 * f,
        -Math.PI / 2 + tau * lane + 1.2 * f,
        -1.18 - 0.34 * f * f,
      );
    } else point = draft((t - 0.76) / 0.24);
    point[2] += (lane - 0.5) * 0.22;
    const [x, y] = project(point);
    c.beginPath();
    c.arc(x, y, Math.min(3, scale * 0.035), 0, tau);
    c.fillStyle = "#40caff";
    c.fill();
    c.strokeStyle = "#aeedff";
    c.stroke();
  }
  c.font = "12px system-ui";
  c.fillStyle = "#c8e3ef";
  c.textAlign = "left";
  const names =
    targetHeight < 0
      ? ["Distribuidor", "Rodete", "Aspiración"]
      : targetHeight > 0
        ? ["Estator", "Rotor", "Bornes"]
        : ["Generador", "Eje", "Francis"];
  names.forEach((label, i) => c.fillText(label, 10, 21 + 17 * i));
  if (!targetHeight && width > 470 && Math.abs(cameraYaw) < 0.5 && cameraZoom <= 1) {
    const [tx, ty] = project([1.8, 2.16, 0]);
    if (ty > 14) c.fillText("U   V   W", tx - 21, ty);
    for (const [name, h] of [
      ["AVR", 0.54],
      ["Excitador", -0.32],
    ]) {
      const [x, y] = project([2.84, h, 0]);
      c.fillText(name, Math.min(width - c.measureText(name).width - 5, x), y);
    }
  }
}

function animateUnit(now) {
  frame = undefined;
  if (!unitCanvas.clientWidth || !unitView.open || !unitContext) return;
  const dt = Math.min(0.08, (now - previousFrame) / 1000);
  if (dt >= 0.033) {
    previousFrame = now;
    rotorAngle += (((tau * shaftRpm) / 60) * dt) / 24;
    particleCount += Math.abs(waterFlow) * dt * 1.6;
    while (particleCount >= 1) {
      particleCount--;
      particles.push({ t: waterFlow > 0 ? 0 : 1, lane: Math.random() });
    }
    particles.forEach((p) => {
      p.t += Math.sign(waterFlow) * dt * 0.39;
    });
    particles = particles.filter((p) => p.t >= 0 && p.t <= 1);
    drawUnit();
  }
  if (shaftRpm || waterFlow) frame = requestAnimationFrame(animateUnit);
}

function updateUnitState(flow, rpm, power) {
  if (Math.sign(flow) !== Math.sign(waterFlow)) {
    particles = [];
    particleCount = 0;
  }
  currentPower = power;
  waterFlow = flow;
  shaftRpm = rpm;
  const diagram = document.querySelector(".unit-diagram");
  const direction =
    flow < 0 ? "pump" : flow > 0 ? (power > 0 ? "generate" : "admission") : power < 0 ? "consume" : "idle";
  const url = "unit-diagram.svg?v=10#" + direction;
  if (diagram.getAttribute("src") !== url) diagram.src = url;
  byId("unit-flow").textContent =
    (flow > 0 ? "Agua hacia el embalse inferior" : flow < 0 ? "Agua hacia el embalse superior" : "Caudal nulo") +
    (power > 0 ? " · Entrega a la red" : power < 0 ? " · Consumo de la red" : " · Sin intercambio eléctrico");
  if (!frame && unitCanvas.clientWidth) frame = requestAnimationFrame(animateUnit);
  drawUnit();
}

function setCutaway(value) {
  geometry = undefined;
  cutaway = value;
  byId("unit-cut").setAttribute("aria-pressed", value);
  byId("unit-outside").setAttribute("aria-pressed", !value);
  drawUnit();
}

byId("unit-cut").onclick = () => setCutaway(true);
byId("unit-outside").onclick = () => setCutaway(false);
byId("unit-left").onclick = () => {
  cameraYaw -= 0.2;
  drawUnit();
};
byId("unit-right").onclick = () => {
  cameraYaw += 0.2;
  drawUnit();
};
byId("unit-zoom-in").onclick = () => {
  cameraZoom = Math.min(1.8, cameraZoom + 0.15);
  drawUnit();
};
byId("unit-zoom-out").onclick = () => {
  cameraZoom = Math.max(0.55, cameraZoom - 0.15);
  drawUnit();
};
byId("unit-reset").onclick = () => {
  targetHeight = 0;
  cameraYaw = -0.24;
  cameraPitch = 0.25;
  cameraZoom = 1;
  setCutaway(true);
};
byId("runner-view").onclick = () => {
  targetHeight = -1.2;
  cameraZoom = 1.95;
  cameraPitch = 0.14;
  setCutaway(true);
};
byId("generator-view").onclick = () => {
  targetHeight = 1.15;
  cameraZoom = 1.65;
  cameraPitch = 0.32;
  setCutaway(true);
};
unitView.addEventListener("toggle", () => updateUnitState(waterFlow, shaftRpm, currentPower));
new ResizeObserver(drawUnit).observe(unitCanvas);
unitCanvas.addEventListener("pointerdown", (event) => {
  drag = [event.clientX, event.clientY];
  unitCanvas.setPointerCapture(event.pointerId);
});
unitCanvas.addEventListener("pointermove", (event) => {
  if (!drag) return;
  cameraYaw += (event.clientX - drag[0]) / 150;
  cameraPitch = Math.max(-0.9, Math.min(0.9, cameraPitch + (event.clientY - drag[1]) / 150));
  drag = [event.clientX, event.clientY];
  drawUnit();
});
unitCanvas.addEventListener("lostpointercapture", () => {
  drag = undefined;
});

const schematic = document.querySelector(".unit-diagram");
schematic.tabIndex = 0;
schematic.setAttribute("role", "button");
schematic.setAttribute("aria-label", "Ampliar o restaurar el esquema");
schematic.onclick = () => schematic.classList.toggle("enlarged");
schematic.onkeydown = (event) => {
  if (event.key === "Escape") schematic.classList.remove("enlarged");
  if (["Enter", " "].includes(event.key)) {
    event.preventDefault();
    schematic.click();
  }
};
