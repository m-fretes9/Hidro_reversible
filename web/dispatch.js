"use strict";

const dispatchForm = document.getElementById("dispatch-form");
const dispatchResult = document.getElementById("dispatch-result");
const dispatchStatus = document.getElementById("dispatch-status");
const inspectForm = document.getElementById("dispatch-inspect");
const inspectInterval = document.getElementById("dispatch-interval");
const inspectStatus = document.getElementById("dispatch-inspect-status");
const scheduledModes = { generation: "Generación", pumping: "Bombeo", idle: "Parada" };
let day;
let evaluatedSchedule;
const solvePump = document.getElementById("solve-pump");
const inspectSecond = document.getElementById("inspect-second");
solvePump.onchange = () => {
  document.getElementById("pipe-data").hidden = !solvePump.checked;
  for (const field of document.querySelectorAll("#pipe-data input")) field.disabled = !solvePump.checked;
};

function scheduleInputs() {
  const payload = Object.fromEntries(new FormData(dispatchForm));
  for (const id of ["head_m", "turbine_efficiency", "pump_efficiency"]) {
    payload[id] = document.getElementById(id).valueAsNumber;
  }
  if ("ramp_rate" in payload) payload.ramp_rate = Number(payload.ramp_rate);
  payload.upper_m3 = Number(payload.upper_m3);
  payload.lower_m3 = Number(payload.lower_m3);
  if (solvePump.checked) {
    payload.pump_system = {
      diameter_m: document.getElementById("pipe-diameter").valueAsNumber,
      length_m: document.getElementById("pipe-length").valueAsNumber,
      darcy: document.getElementById("pipe-friction").valueAsNumber,
      generation_losses: document.getElementById("generation-losses").checked,
    };
  }
  return payload;
}

function scheduleChanged() {
  return JSON.stringify(scheduleInputs()) !== JSON.stringify(evaluatedSchedule);
}

function plotDay(id, traces, unit, digits = 0) {
  const values = traces.flatMap(({ points }) => points.map((point) => point[1]));
  const low = Math.min(...values), high = Math.max(...values);
  const margin = Math.max((high - low) * .10, .25);
  const plot = operatingPlot(id, [0, 24], [low - margin, high + margin], "Hora", unit, digits);
  for (const { points, color } of traces) plot.path(points, color);
}

function drawDay() {
  if (!day) return;
  const { rows, final } = day;
  const step = (key) => rows.flatMap(({ hour, [key]: value }) => [[hour, value], [hour + .25, value]]);
  const boundary = (key, scale = 1) => [...rows, final].map((row) => [row.hour, row[key] / scale]);
  const trajectory = index => rows.flatMap(row => row.trajectory.map(point => [point[0],point[index]]));
  plotDay("dispatch-power", [
    {points:step("average_mw"), color:"#a7bbc9"},
    {points:trajectory(2), color:"#72e3cb"},
  ], "MW");
  plotDay("dispatch-flow", [
    {points:step("requested_flow_m3s"), color:"#ffc382"},
    {points:step("average_flow_m3s"), color:"#a7bbc9"},
    {points:trajectory(1), color:"#72e3cb"},
  ], "m³/s");
  plotDay("dispatch-volume", [
    { points: boundary("upper_m3", 1000), color: "#72e3cb" },
    { points: boundary("lower_m3", 1000), color: "#ffc382" },
  ], "mil m³");
  const heads = [{ points: boundary("head_m"), color: "#72e3cb" }];
  if (day.pump_system) {
    // Separate strokes so a shutdown never connects two service points.
    for (const row of rows) {
      if (row.head_trajectory.length) {
        heads.push({points:row.head_trajectory, color:row.pump_intersection ? "#ffc382" : "#70bcff"});
      }
    }
  }
  document.getElementById("head-legend").hidden = !day.pump_system;
  plotDay("dispatch-head", heads, "m", 1);
}

function showPipeCheck(check) {
  byId("pipe-check").hidden = !check;
  if (!check) return;
  byId("pipe-fit").textContent = `Pérdida = K · caudal², con K = ${format(check.resistance * 1e7, 4)} × 10⁻⁷ s²/m⁵ en esa instalación.`;
  byId("pipe-errors").replaceChildren(...check.checks.map(row => {
    const item = document.createElement("li");
    item.textContent = `Ensayo ${row.run} · ${format(row.flow)} m³/s · Medición ${format(row.observed)} m · Cálculo ${format(row.predicted, 3)} m · Error ${format(row.error_pct)} %`;
    return item;
  }));
}

function intervalTime(hour) {
  const pad = (number) => String(number).padStart(2, "0");
  return `${pad(Math.floor(hour))}:${pad(hour % 1 * 60)}`;
}

function showIntervals(rows) {
  document.getElementById("dispatch-intervals").replaceChildren(...rows.map((row) => {
    const tr = document.createElement("tr");
    const start = intervalTime(row.hour);
    const mode = scheduledModes[row.mode] + (row.limited || row.unit_limited ? " (limitado)" : "");
    for (const value of [start, mode, format(row.running_fraction * 100, 1), format(row.average_mw, 1)]) {
      tr.insertCell().textContent = value;
    }
    return tr;
  }));
  const choices = rows.flatMap((row, index) => row.running_fraction > 0
    ? [new Option(`${intervalTime(row.hour)} · ${scheduledModes[row.mode]}`, index)] : []);
  const selected = inspectInterval.value;
  inspectInterval.replaceChildren(...choices);
  if (choices.some(option => option.value === selected)) inspectInterval.value = selected;
  inspectForm.hidden = choices.length === 0;
  inspectStatus.textContent = "";
}

dispatchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = dispatchForm.querySelector("button");
  const payload = scheduleInputs();
  for (const id of ["head_m", "turbine_efficiency", "pump_efficiency"]) {
    const input = document.getElementById(id);
    if (!input.checkValidity()) {
      showPage("run");
      input.closest("details").open = true;
      input.reportValidity();
      return;
    }
  }
  button.disabled = true;
  day = undefined;
  evaluatedSchedule = undefined;
  if (source === "day") source = "scenario";
  dispatchResult.hidden = true;
  byId("state").textContent = "";
  dispatchStatus.textContent = "Evaluando programa…";
  try {
    const response = await fetch("/api/dispatch", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falló la evaluación.");
    if (JSON.stringify(payload) !== JSON.stringify(scheduleInputs())) {
      throw new Error("Cambió el programa durante el cálculo. Evaluá de nuevo.");
    }
    day = data;
    evaluatedSchedule = payload;
    const { summary, final } = data;
    dispatchResult.hidden = false;
    drawDay();
    showIntervals(data.rows);
    showPipeCheck(data.penstock_check);
    if (pageName === "day") showInterval();
    const pumpWarning = data.pump_system
      ? ` Fricción en la conducción · ${format(summary.friction_mwh, 3)} MWh hidráulicos. Ensayo ilustrativo de Liu. El caudal de bombeo de referencia es comparativo.`
      : summary.illustrative_pump_intervals ? " El caudal prescrito de bombeo es ilustrativo y requiere validación." : "";
    dispatchStatus.textContent = `Generación: ${format(summary.generation_mwh, 1)} MWh · Consumo: ${format(summary.pumping_mwh, 1)} MWh · Intervalos limitados por embalse: ${summary.limited_intervals} · Volúmenes finales: ${format(final.upper_m3, 0)} y ${format(final.lower_m3, 0)} m³ · Intervalos limitados por potencia activa: ${summary.unit_limited_intervals}.${pumpWarning}`;
  } catch (error) {
    byId("edit-day").open = true;
    dispatchStatus.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

inspectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!evaluatedSchedule || scheduleChanged()) {
    inspectStatus.textContent = "Evaluá el programa editado antes de simular.";
    return;
  }
  const interval = Number(inspectInterval.value);
  const second = inspectSecond.value === "" ? undefined : inspectSecond.valueAsNumber;
  const electrical = { inertia_model: document.getElementById("inertia_model").value };
  for (const id of ["inertia", "grid_x", "machine_x_pu", "avr_gain", "avr_time_s", "rotor_mass_kg", "rotor_gyration_m", "runner_mass_kg", "runner_gyration_m"]) {
    const input = document.getElementById(id);
    if (!input.checkValidity()) {
      showPage("run");
      input.closest("details").open = true;
      input.reportValidity();
      return;
    }
    electrical[id] = input.valueAsNumber;
  }
  const primaryButton = document.querySelector("#settings button[type='submit']");
  if (primaryButton.disabled) {
    inspectStatus.textContent = "Espera a que termine la simulación activa.";
    return;
  }
  const buttons = [primaryButton, inspectForm.querySelector("button"), dispatchForm.querySelector("button")];
  buttons.forEach((button) => { button.disabled = true; });
  inspectStatus.textContent = "Simulando intervalo…";
  try {
    const response = await fetch("/api/dispatch/simulate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ interval, second, schedule: evaluatedSchedule, electrical }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falló la simulación del intervalo.");
    if (interval !== Number(inspectInterval.value) || scheduleChanged() ||
        (second === undefined ? inspectSecond.value !== "" : second !== inspectSecond.valueAsNumber)) {
      throw new Error("La selección cambió. Volvé a simular el intervalo.");
    }
    const row = data.dispatch_interval;
    const title = `${intervalTime(row.hour)} ${second === undefined ? "· media" : `+ ${second} s`} · ${scheduledModes[row.mode]}`;
    updateResults(data, title, "Tensión de red −3 %");
    inspectStatus.textContent = `${title}. Salto ${format(data.operation.head_m, 2)} m · caudal ${format(data.series.flow[0], 2)} m³/s · ${format(100 * row.running_fraction, 1)} % del intervalo en servicio.`;
    chooseCurve(row.mode === "pumping" && !row.pump_intersection ? "pump" : "main");
    showPage("curves");
  } catch (error) {
    inspectStatus.textContent = error.message;
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
});

new ResizeObserver(drawDay).observe(dispatchResult);

document.getElementById("dispatch-export").addEventListener("click", () => {
  if (!day) return;
  const columns = ["hour", "mode", "requested_flow_m3s", "running_flow_m3s",
    "start_flow_m3s", "end_flow_m3s", "last_running_flow_m3s", "average_flow_m3s", "running_fraction", "average_mw", "upper_m3", "lower_m3", "head_m",
    "running_head_m", "static_mean_head_m", "loss_head_m", "pump_intersection", "limited", "unit_limited", "illustrative_pump_setpoint", "generation_k", "friction_mwh"];
  const csv = [columns.join(","), ...day.rows.map((row) => columns.map((key) => row[key]).join(","))];
  const url = URL.createObjectURL(new Blob([csv.join("\n")], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "despacho.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
