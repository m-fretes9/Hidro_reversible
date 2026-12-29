"use strict";

const unitView = byId("unit-view");
const unitCanvas = byId("unit-3d");
const unitContext = unitCanvas.getContext("2d");
let cameraYaw = -.54;
let cameraPitch = .25;
let cameraZoom = 1;
let cutaway = true;
let unitMode = "generation";
let drag;

function unitGeometry() {
  const mesh = [];
  const face = (vertices, color) => mesh.push({ vertices, color });
  function cylinder(bottom, top, lowerRadius, upperRadius, colors, open = false) {
    const steps = 24;
    const point = (radius, angle, h) => [radius * Math.cos(angle), h, radius * Math.sin(angle)];
    for (let i = 0; i < steps; i += 1) {
      if (open && i < 8) continue;
      const a = 2 * Math.PI * i / steps, b = 2 * Math.PI * (i + 1) / steps;
      const lo = point(lowerRadius, a, bottom), hi = point(lowerRadius, b, bottom);
      const topA = point(upperRadius, a, top), topB = point(upperRadius, b, top);
      face([lo, hi, topB, topA], colors[i % colors.length]);
      face([[0, top, 0], topA, topB], colors[0]);
    }
  }
  function cuboid(x, y, z, w, h, d, colors) {
    const vertices = [[x,y,z],[x+w,y,z],[x+w,y+h,z],[x,y+h,z],
      [x,y,z+d],[x+w,y,z+d],[x+w,y+h,z+d],[x,y+h,z+d]];
    const sides = [[0,1,2,3],[4,7,6,5],[0,4,5,1],[3,2,6,7],[0,3,7,4],[1,5,6,2]];
    sides.forEach((side, index) => face(side.map((id) => vertices[id]), colors[index % colors.length]));
  }
  cylinder(-2.35, -1.63, 1.00, .44, ["#235979", "#2b729b"]);
  cylinder(-1.63, -1.15, 1.05, 1.21, ["#335c73", "#46798c"], cutaway);
  cylinder(-1.44, -.99, .72, .47, ["#e99a47", "#a45d2a"]);
  cylinder(-.99, 1.73, .13, .13, ["#dce5ed", "#8196aa"]);
  cylinder(.57, 1.64, 1.33, 1.33, ["#51728f", "#648ca6"], cutaway);
  cylinder(.67, 1.54, .75, .75, ["#bf7540", "#91563d"]);
  cylinder(1.63, 1.80, .84, .84, ["#b3cad5", "#8da4b4"], cutaway);
  cuboid(1.76, .2, -.3, .88, .85, .65, ["#c59450", "#926642", "#e6b975"]);
  cuboid(1.76, -.72, -.3, .88, .64, .65, ["#777f9e", "#565e7c", "#9ca8c8"]);
  for (let i = 0; i < 3; i += 1) cuboid(1.4 + i * .3, 1.48, 0, .15, .19, .24, ["#e9d288", "#b38e42"]);
  return mesh;
}

function drawUnit() {
  if (!unitView.open || !unitContext) return;
  const { width, height } = unitCanvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  unitCanvas.width = width * ratio;
  unitCanvas.height = height * ratio;
  const c = unitContext;
  c.scale(ratio, ratio);
  const scale = Math.min(width, height) * .18 * cameraZoom;
  function project([x, y, z]) {
    const a = x * Math.cos(cameraYaw) - z * Math.sin(cameraYaw);
    const b = x * Math.sin(cameraYaw) + z * Math.cos(cameraYaw);
    return [width * .43 + scale * a,
      height * .49 - scale * (y * Math.cos(cameraPitch) - b * Math.sin(cameraPitch)),
      y * Math.sin(cameraPitch) + b * Math.cos(cameraPitch)];
  }
  function line(points, color, widthPx, arrow = false) {
    const vertices = points.map(project);
    c.beginPath();
    vertices.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
    c.strokeStyle = color;
    c.lineWidth = widthPx;
    c.lineJoin = "round";
    c.stroke();
    if (arrow) {
      const [x, y] = vertices.at(-1), [px, py] = vertices.at(-2);
      const a = Math.atan2(y - py, x - px);
      c.beginPath();
      c.moveTo(x, y);
      for (const side of [-1, 1]) {
        c.lineTo(x - 10 * Math.cos(a + side * .54), y - 10 * Math.sin(a + side * .54));
      }
      c.closePath();
      c.fillStyle = color;
      c.fill();
    }
  }
  const water = [[-2.45, -.51, -.25], [-1.85, -.51, -.25], [-1.42, -1.29, -.14], [-.78, -1.36, 0]];
  line(water, "#234b6d", 15);
  const mesh = unitGeometry().map(({ vertices, color }) => {
    const projected = vertices.map(project);
    return { projected, color, depth: projected.reduce((sum, v) => sum + v[2], 0) / projected.length };
  }).sort((a, b) => a.depth - b.depth);
  for (const { projected, color } of mesh) {
    c.beginPath();
    projected.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
    c.closePath();
    c.fillStyle = color;
    c.fill();
  }
  if (unitMode !== "condenser") line(unitMode === "pumping" ? [...water].reverse() : water, "#67c9ff", 2, true);
  line([[2.2, .22, .35], [2.2, -.08, .35], [1.8, -.08, .35]], "#efd093", 2, true);
  line([[1.78, -.42, .32], [.25, .3, .65], [.12, .8, .85]], "#efd093", 2, true);
  const electrical = [[1.7, 1.7, .15], [2.5, 1.75, .15]];
  line(unitMode === "pumping" ? [...electrical].reverse() : electrical, "#f0f5fa", 2, true);
  if (unitMode === "condenser") line([...electrical].reverse(), "#f0f5fa", 2, true);
  c.font = "12px system-ui";
  c.fillStyle = "#e9f3f9";
  c.textAlign = "center";
  for (const [label, anchor] of [
    ["Estator / rotor", [0, 2.06, 0]], ["Rodete / distribuidor", [-.53, -1.77, 1.35]],
    ["Aspiración", [0, -2.56, 0]], ["AVR", [2.20, 1.19, .26]],
    ["Excitador", [2.20, -.82, .38]], ["Bornes", [1.8, 1.91, 0]],
  ]) {
    const [x, y] = project(anchor);
    c.fillText(label, x, y);
  }
}

function updateUnitMode(mode) {
  if (mode) unitMode = mode;
  drawUnit();
}

function setCutaway(value) {
  cutaway = value;
  byId("unit-cut").setAttribute("aria-pressed", value);
  byId("unit-outside").setAttribute("aria-pressed", !value);
  drawUnit();
}

byId("unit-cut").onclick = () => setCutaway(true);
byId("unit-outside").onclick = () => setCutaway(false);
byId("unit-left").onclick = () => { cameraYaw -= .2; drawUnit(); };
byId("unit-right").onclick = () => { cameraYaw += .2; drawUnit(); };
byId("unit-zoom-in").onclick = () => { cameraZoom = Math.min(1.8, cameraZoom + .15); drawUnit(); };
byId("unit-zoom-out").onclick = () => { cameraZoom = Math.max(.55, cameraZoom - .15); drawUnit(); };
byId("unit-reset").onclick = () => { cameraYaw = -.54; cameraPitch = .25; cameraZoom = 1; setCutaway(true); };
unitView.addEventListener("toggle", drawUnit);
new ResizeObserver(drawUnit).observe(unitCanvas);
unitCanvas.addEventListener("pointerdown", (event) => {
  drag = [event.clientX, event.clientY];
  unitCanvas.setPointerCapture(event.pointerId);
});
unitCanvas.addEventListener("pointermove", (event) => {
  if (!drag) return;
  cameraYaw += (event.clientX - drag[0]) / 150;
  cameraPitch = Math.max(-.9, Math.min(.9, cameraPitch + (event.clientY - drag[1]) / 150));
  drag = [event.clientX, event.clientY];
  drawUnit();
});
unitCanvas.addEventListener("lostpointercapture", () => { drag = undefined; });
