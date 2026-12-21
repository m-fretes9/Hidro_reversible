"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("settings");
const mode = byId("mode");
const eventInput = byId("event");
const step = byId("step");
const signal = byId("signal");
const canvas = byId("chart");
const cursor = byId("cursor");
const context = canvas.getContext("2d");
const units = {
  active: "MW", reactive: "MVAr", terminal: "pu", speed: "pu",
  excitation: "pu", angle: "°", flow: "m³/s", current: "pu",
};
const eventSettings = {
  voltage: [-3, -10, 10, "%"], frequency: [-0.15, -1, 1, "Hz"], flow: [10, -25, 25, "%"],
};
const format = (value, digits = 2) => value.toLocaleString("es", { maximumFractionDigits: digits });
let result;
let csvUrl;
let marker;
let chartRange;

function updateEvent() {
  const flowOption = [...eventInput.options].find((option) => option.value === "flow");
  flowOption.disabled = mode.value === "condenser";
  if (flowOption.disabled && eventInput.value === "flow") eventInput.value = "voltage";
  const [value, min, max, unit] = eventSettings[eventInput.value];
  step.value = value;
  step.min = min;
  step.max = max;
  byId("step-label").textContent = `Escalón (${unit})`;
}

function draw() {
  if (!result) return;
  const { time, [signal.value]: values } = result.series;
  const ratio = window.devicePixelRatio || 1;
  const { width, height } = canvas.getBoundingClientRect();
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  context.scale(ratio, ratio);
  const left = 67;
  const right = width - 17;
  const top = 23;
  const bottom = height - 42;
  const end = time.at(-1);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const padding = (max - min) * 0.12 || Math.max(Math.abs(max) * 0.02, 0.00001);
  const low = min - padding;
  const high = max + padding;
  const x = (value) => left + value / end * (right - left);
  const y = (value) => bottom - (value - low) / (high - low) * (bottom - top);
  chartRange = { left, right, end };

  context.font = "11px system-ui";
  context.fillStyle = "#a7bbc9";
  context.textAlign = "right";
  context.fillText(units[signal.value], left - 8, top - 9);
  const digits = Math.min(8, Math.max(1, 1 - Math.floor(Math.log10((high - low) / 4))));
  for (let row = 0; row <= 4; row += 1) {
    const level = low + (high - low) * row / 4;
    context.beginPath();
    context.strokeStyle = "#2a3b49";
    context.moveTo(left, y(level));
    context.lineTo(right, y(level));
    context.stroke();
    context.fillText(format(level, digits), left - 8, y(level) + 4);
  }
  context.textAlign = "center";
  for (let column = 0; column <= 5; column += 1) {
    const tick = end * column / 5;
    context.fillText(format(tick, 1), x(tick), bottom + 17);
  }
  context.fillText("Tiempo (s)", (left + right) / 2, height - 3);

  context.strokeStyle = "#ffc382";
  context.setLineDash([5, 5]);
  context.beginPath();
  context.moveTo(x(result.event_time), top);
  context.lineTo(x(result.event_time), bottom);
  context.stroke();
  context.setLineDash([]);

  context.beginPath();
  context.moveTo(x(time[0]), y(values[0]));
  for (let i = 1; i < time.length; i += 1) {
    if (time[i] === result.event_time && signal.value === "flow") {
      context.lineTo(x(time[i]), y(values[i - 1]));
    }
    context.lineTo(x(time[i]), y(values[i]));
  }
  context.strokeStyle = "#72e3cb";
  context.lineWidth = 2.3;
  context.stroke();
  if (marker !== undefined) {
    context.beginPath();
    context.arc(x(time[marker]), y(values[marker]), 3.8, 0, 2 * Math.PI);
    context.fillStyle = "#72e3cb";
    context.fill();
  }
  canvas.setAttribute("aria-label", `${signal.selectedOptions[0].text}, rango de ${format(min, 6)} a ${format(max, 6)} ${units[signal.value]}`);
}

function updateResults(data, label, eventLabel) {
  result = data;
  marker = undefined;
  cursor.hidden = true;
  for (const id of ["initial_active", "initial_reactive", "voltage_min"]) {
    byId(id).textContent = format(data.summary[id], id === "voltage_min" ? 3 : 1);
  }
  byId("scenario").textContent = `${label} · ${eventLabel} a ${format(data.event_time)} s`;
  const notices = [];
  if (data.summary.angle_limit_reached) notices.push("La integración se detuvo al alcanzar |δ| = 180°.");
  if (data.summary.apparent_peak > 125.001 || data.summary.max_current > 1.00001) {
    notices.push(`Se supera un límite nominal. Pico de ${format(data.summary.apparent_peak, 1)} MVA y ${format(data.summary.max_current, 3)} pu de corriente.`);
  }
  byId("warning").textContent = notices.join(" ");
  byId("warning").hidden = !notices.length;
  if (csvUrl) URL.revokeObjectURL(csvUrl);
  const columns = {
    time: "tiempo_s", active: "P_MW", reactive: "Q_MVAr", speed: "velocidad_pu",
    excitation: "excitacion_pu", terminal: "V_terminal_pu", grid_voltage: "V_red_pu",
    angle: "angulo_grados", flow: "caudal_m3_s", current: "corriente_pu",
  };
  const rows = data.series.time.map((_, index) => Object.keys(columns).map((key) => data.series[key][index]).join(","));
  csvUrl = URL.createObjectURL(new Blob([[Object.values(columns).join(","), ...rows].join("\n")], { type: "text/csv" }));
  byId("download").href = csvUrl;
  byId("download").hidden = false;
  draw();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const status = byId("status");
  const button = form.querySelector("button");
  const spec = Object.fromEntries(new FormData(form));
  for (const key of ["step", "duration", "event_time", "inertia", "grid_x"]) spec[key] = Number(spec[key]);
  const label = mode.selectedOptions[0].text;
  const eventLabel = eventInput.selectedOptions[0].text;
  button.disabled = true;
  status.textContent = "Integrando el modelo…";
  try {
    const response = await fetch("/api/simulate", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(spec),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "La simulación falló.");
    updateResults(data, label, eventLabel);
    status.textContent = "Simulación completada.";
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
mode.addEventListener("change", () => {
  if (mode.value === "condenser" && eventInput.value === "flow") updateEvent();
  else [...eventInput.options].find((option) => option.value === "flow").disabled = mode.value === "condenser";
});
eventInput.addEventListener("change", updateEvent);
signal.addEventListener("change", () => {
  marker = undefined;
  cursor.hidden = true;
  draw();
});
canvas.addEventListener("pointermove", (event) => {
  if (!result || !chartRange) return;
  const { left, right, end } = chartRange;
  const fraction = Math.max(0, Math.min(1, (event.offsetX - left) / (right - left)));
  const target = fraction * end;
  const { time, [signal.value]: values } = result.series;
  marker = time.reduce((closest, value, index) => Math.abs(value - target) < Math.abs(time[closest] - target) ? index : closest, 0);
  cursor.textContent = `${format(time[marker], 2)} s · ${format(values[marker], 6)} ${units[signal.value]}`;
  cursor.hidden = false;
  draw();
});
canvas.addEventListener("pointerleave", () => {
  marker = undefined;
  cursor.hidden = true;
  draw();
});
new ResizeObserver(draw).observe(canvas);
updateEvent();
form.requestSubmit();
