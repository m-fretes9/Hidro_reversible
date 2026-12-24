"use strict";

const dispatchForm = document.getElementById("dispatch-form");
const dispatchResult = document.getElementById("dispatch-result");
const dispatchStatus = document.getElementById("dispatch-status");
let day;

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
  plotDay("dispatch-power", [{ points: step("average_mw"), color: "#72e3cb" }], "MW");
  plotDay("dispatch-flow", [{ points: step("average_flow_m3s"), color: "#72e3cb" }], "m³/s");
  plotDay("dispatch-volume", [
    { points: boundary("upper_m3", 1000), color: "#72e3cb" },
    { points: boundary("lower_m3", 1000), color: "#ffc382" },
  ], "mil m³");
  plotDay("dispatch-head", [{ points: boundary("head_m"), color: "#72e3cb" }], "m", 1);
}

function showIntervals(rows) {
  const names = { generation: "Generación", pumping: "Bombeo", idle: "Parada" };
  const pad = (number) => String(number).padStart(2, "0");
  document.getElementById("dispatch-intervals").replaceChildren(...rows.map((row) => {
    const tr = document.createElement("tr");
    const start = `${pad(Math.floor(row.hour))}:${pad(row.hour % 1 * 60)}`;
    const mode = names[row.mode] + (row.limited ? " (limitado)" : "");
    for (const value of [start, mode, format(row.running_fraction * 100, 1), format(row.average_mw, 1)]) {
      tr.insertCell().textContent = value;
    }
    return tr;
  }));
}

dispatchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = dispatchForm.querySelector("button");
  const payload = Object.fromEntries(new FormData(dispatchForm));
  for (const id of ["head_m", "turbine_efficiency", "pump_efficiency"]) {
    const input = document.getElementById(id);
    if (!input.checkValidity()) {
      input.closest("details").open = true;
      input.reportValidity();
      return;
    }
    payload[id] = input.valueAsNumber;
  }
  payload.upper_m3 = Number(payload.upper_m3);
  payload.lower_m3 = Number(payload.lower_m3);
  button.disabled = true;
  day = undefined;
  dispatchResult.hidden = true;
  dispatchStatus.textContent = "Evaluando programa…";
  try {
    const response = await fetch("/api/dispatch", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falló la evaluación.");
    day = data;
    const { summary, final } = data;
    dispatchResult.hidden = false;
    drawDay();
    showIntervals(data.rows);
    dispatchStatus.textContent = `Generación: ${format(summary.generation_mwh, 1)} MWh · Consumo: ${format(summary.pumping_mwh, 1)} MWh · Intervalos limitados por embalse: ${summary.limited_intervals} · Volúmenes finales: ${format(final.upper_m3, 0)} y ${format(final.lower_m3, 0)} m³.`;
  } catch (error) {
    dispatchStatus.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

new ResizeObserver(drawDay).observe(dispatchResult);
