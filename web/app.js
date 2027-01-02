"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("settings");
const mode = byId("mode");
const eventInput = byId("event");
const step = byId("step");
const signal = byId("signal");
const charts = Array.from(document.querySelectorAll("#temporal-response .plot:not(#block-flow .plot)"), (plot) => {
  const canvas = plot.querySelector("canvas");
  return { canvas, context: canvas.getContext("2d"), cursor: plot.querySelector("output") };
});
const units = {
  active: "MW", reactive: "MVAr", terminal: "pu", speed: "pu",
  excitation: "pu", angle: "°", flow: "m³/s", current: "pu",
  hydraulic_torque: "N·m", electromagnetic_torque: "N·m",
};
const labels = {
  active: "Potencia activa", reactive: "Potencia reactiva",
  terminal: "Tensión terminal", speed: "Velocidad",
};
const eventSettings = {
  voltage: [-3, -10, 10, "%"], frequency: [-0.15, -1, 1, "Hz"], flow: [10, -25, 25, "%"],
};
const format = (value, digits = 2) => value.toLocaleString("es", { maximumFractionDigits: digits });
let result;
let csvUrl;
let marker;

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

function drawChart(chart) {
  const { canvas, context, cursor } = chart;
  const seriesKey = canvas.dataset.signal || signal.value;
  const unit = units[seriesKey];
  const label = labels[seriesKey] || signal.selectedOptions[0].text;
  const { time, [seriesKey]: values } = result.series;
  const ratio = window.devicePixelRatio || 1;
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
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
  chart.range = { left, right, end };

  context.font = "11px system-ui";
  context.fillStyle = "#a7bbc9";
  context.textAlign = "right";
  context.fillText(unit, left - 8, top - 9);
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
  const eventTimes = new Set(result.events?.map((item) => item.time) ?? [result.event_time]);
  for (const at of eventTimes) {
    if (at === null) continue;
    context.moveTo(x(at), top);
    context.lineTo(x(at), bottom);
  }
  context.stroke();
  context.setLineDash([]);

  context.beginPath();
  context.moveTo(x(time[0]), y(values[0]));
  for (let i = 1; i < time.length; i += 1) {
    if (eventTimes.has(time[i]) && seriesKey === "flow" && !result.flow_tau_s) {
      context.lineTo(x(time[i]), y(values[i - 1]));
    }
    context.lineTo(x(time[i]), y(values[i]));
  }
  context.strokeStyle = "#72e3cb";
  context.lineWidth = 2.3;
  context.stroke();
  cursor.hidden = marker === undefined;
  if (marker !== undefined) {
    const position = x(time[marker]);
    context.beginPath();
    context.strokeStyle = "#a7bbc9";
    context.lineWidth = 1;
    context.moveTo(position, top);
    context.lineTo(position, bottom);
    context.stroke();
    context.beginPath();
    context.arc(position, y(values[marker]), 3.8, 0, 2 * Math.PI);
    context.fillStyle = "#72e3cb";
    context.fill();
    cursor.textContent = `${format(time[marker], 2)} s · ${format(values[marker], 6)} ${unit}`;
  }
  canvas.setAttribute("aria-label", `${label}, rango de ${format(min, 6)} a ${format(max, 6)} ${unit}`);
}

function draw() {
  if (result) charts.forEach(drawChart);
  if (typeof drawBlockFlow === "function") drawBlockFlow();
}

function updateResults(data, label, eventLabel) {
  result = data;
  marker = undefined;
  for (const id of ["initial_active", "initial_reactive", "voltage_min"]) {
    byId(id).textContent = format(data.summary[id], id === "voltage_min" ? 3 : 1);
  }
  byId("scenario").textContent = data.event_time === null || eventLabel === "Línea de tiempo"
    ? `${label} · ${eventLabel}` : `${label} · ${eventLabel} a ${format(data.event_time)} s`;
  if (data.rotation) {
    const { model, effective_h_s, effective_j_kgm2, parts } = data.rotation;
    const details = model === "physical"
      ? ` · J rotor ${format(parts.rotor.j_kgm2, 0)} · J rodete ${format(parts.runner.j_kgm2, 0)} kg·m²` : "";
    byId("inertia-reading").textContent = `H aplicado: ${format(effective_h_s, 4)} s · J equivalente: ${format(effective_j_kgm2, 0)} kg·m²${details}.`;
  }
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
    grid_frequency: "f_red_Hz", hydraulic_torque: "par_hidraulico_Nm",
    electromagnetic_torque: "par_electromagnetico_Nm", angle: "angulo_grados", flow: "caudal_m3_s", requested_flow: "caudal_solicitado_m3_s", current: "corriente_pu",
  };
  const rows = data.series.time.map((_, index) => Object.keys(columns).map((key) => data.series[key][index]).join(","));
  csvUrl = URL.createObjectURL(new Blob([[Object.values(columns).join(","), ...rows].join("\n")], { type: "text/csv" }));
  byId("download").href = csvUrl;
  byId("download").hidden = false;
  draw();
  updateOperatingView(data);
  if (typeof updateTimelineResults === "function") updateTimelineResults(data);
  if (typeof displayScenario === "function") displayScenario(data, label);
  byId("compare-status").textContent = "";
  renderSettling([[label, data.settling]]);
}

function readSimulationSettings() {
  const spec = Object.fromEntries(new FormData(form));
  spec.mode = mode.value;
  for (const input of form.querySelectorAll('input[type="number"]')) {
    if (input.name) spec[input.name] = input.valueAsNumber;
  }
  if (byId("discharge").value && mode.value !== "condenser") {
    spec.flow_m3s = byId("discharge").valueAsNumber;
  }
  return spec;
}

function renderSettling(rows) {
  byId("settling-results").replaceChildren(...rows.map(([label, metrics, error]) => {
    const row = document.createElement("tr");
    const name = document.createElement("th");
    name.scope = "row";
    name.textContent = label;
    row.append(name);
    if (!metrics) {
      const cell = row.insertCell();
      cell.colSpan = 4;
      cell.textContent = error || "Equilibrio posterior no disponible";
      return row;
    }
    for (const key of ["active", "reactive", "speed", "terminal"]) {
      const { seconds, target, band } = metrics[key];
      const cell = row.insertCell();
      cell.textContent = seconds === null ? "No observado" : format(seconds, 2);
      cell.title = `Equilibrio: ${format(target, 6)} ${units[key]} · banda ±${format(band, 6)} ${units[key]}`;
    }
    return row;
  }));
}

const compareButton = byId("compare-modes");
compareButton.addEventListener("click", async () => {
  const status = byId("compare-status");
  const spec = readSimulationSettings();
  if (spec.event === "flow") {
    status.textContent = "Elegí un escalón de tensión o frecuencia para comparar los tres modos.";
    return;
  }
  if (!form.reportValidity()) return;
  const primaryButton = form.querySelector('button[type="submit"]');
  if (primaryButton.disabled) {
    status.textContent = "Espera a que termine la simulación activa.";
    return;
  }
  compareButton.disabled = true;
  primaryButton.disabled = true;
  status.textContent = "Comparando los modos…";
  const description = eventInput.selectedOptions[0].text;
  try {
    const response = await fetch("/api/compare", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(spec),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falló la comparación.");
    renderSettling(Object.entries(data.modes).map(([key, metrics]) => [
      mode.querySelector(`option[value="${key}"]`).text, metrics, data.errors[key],
    ]));
    status.textContent = `${description} · escalón ${format(spec.step)} ${eventSettings[spec.event][3]} · ${format(spec.duration - spec.event_time)} s posteriores al escalón.`;
  } catch (error) {
    status.textContent = error.message;
  } finally {
    compareButton.disabled = false;
    primaryButton.disabled = false;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (pageName === "blocks" || isBlockMachine()) {
    timelineForm.requestSubmit();
    return;
  }
  const status = byId("status");
  const button = form.querySelector("button.run");
  const spec = readSimulationSettings();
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
form.addEventListener("invalid", (event) => {
  const group = event.target.closest("details");
  if (group) group.open = true;
}, true);
mode.addEventListener("change", () => {
  if (mode.value === "condenser" && eventInput.value === "flow") updateEvent();
  else [...eventInput.options].find((option) => option.value === "flow").disabled = mode.value === "condenser";
});
eventInput.addEventListener("change", updateEvent);
signal.addEventListener("change", draw);
const observer = new ResizeObserver(draw);
for (const chart of charts) {
  observer.observe(chart.canvas);
  chart.canvas.addEventListener("pointermove", (event) => {
    if (!result || !chart.range) return;
    const { left, right, end } = chart.range;
    const fraction = Math.max(0, Math.min(1, (event.offsetX - left) / (right - left)));
    const target = fraction * end;
    const { time } = result.series;
    const closest = time.reduce((best, value, index) =>
      Math.abs(value - target) < Math.abs(time[best] - target) ? index : best, 0);
    if (closest === marker) return;
    marker = closest;
    draw();
  });
  chart.canvas.addEventListener("pointerleave", () => {
    marker = blockRun?.data === result ? operatingSample.valueAsNumber : undefined;
    draw();
  });
}
updateEvent();
window.addEventListener("DOMContentLoaded", () => form.requestSubmit());
