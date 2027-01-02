"use strict";

let pageName = "run";
let source = "scenario";
let moves;
let elapsed = 0;
let activeLabel = "";
let curveName = "main";
const discharge = byId("discharge");
const slider = byId("discharge-range");
const moveSample = byId("move-sample");
const unitSample = byId("unit-sample");
const program = byId("dispatch-program");
const profiles = {
  steps: program.value,
  ramps: `00:00 bombeo
02:00 parada
07:00 generacion 14
07:45 generacion 30
08:30 generacion 18
09:00 parada
17:30 generacion 18
18:30 generacion 36
19:15 generacion 28
20:00 generacion 12
20:30 parada`,
};
let profile = "steps";
byId("profile").onchange = (event) => {
  profiles[profile] = program.value;
  profile = event.target.value;
  program.value = profiles[profile];
  source = "scenario";
  byId("rate-row").hidden = profile !== "ramps";
  byId("rate").disabled = profile !== "ramps";
  dispatchResult.hidden = true;
  dispatchStatus.textContent = "Evaluá el nuevo perfil.";
};

function chooseCurve(name) {
  const pump = !!operatingResult?.operation.pump_reference;
  curveName = name === "pump" && !pump ? "main" : name;
  for (const button of document.querySelectorAll("[data-curve]")) {
    button.hidden = button.dataset.curve === "pump" && !pump;
    button.setAttribute("aria-pressed", button.dataset.curve === curveName);
  }
  operatingView.querySelector(".chart-grid").hidden = curveName !== "main";
  pqReferencePanel.hidden = curveName !== "reference";
  pqReferencePanel.open = !pqReferencePanel.hidden;
  byId("pump-reference").classList.toggle("away", curveName !== "pump");
  requestAnimationFrame(() => {
    drawOperation();
    drawPqReference();
  });
}

function showPage(name) {
  if (blockRun && (pageName === "blocks" || isBlockMachine())) blockRun.pending = discharge.value;
  pageName = name;
  document
    .querySelectorAll("[data-show]")
    .forEach((element) => element.classList.toggle("away", !element.dataset.show.split(" ").includes(name)));
  for (const button of document.querySelectorAll("[data-page]")) {
    if (button.dataset.page === name) {
      button.setAttribute("aria-current", "page");
      document.querySelector("h1").textContent = button.textContent;
    } else button.removeAttribute("aria-current");
  }
  document.querySelector(".layout").classList.toggle("wide", ["day", "curves", "diagram"].includes(name));
  if (name === "day") {
    if (!day && !dispatchForm.querySelector("button").disabled) dispatchForm.requestSubmit();
    else if (day && !dispatchResult.hidden) showInterval();
  }
  if (name === "moves" && moves) source = "moves";
  if (name === "blocks") restoreBlocks();
  if (["run", "blocks", "curves"].includes(name) && result) {
    source = result.dispatch_interval ? "interval" : "scenario";
  }
  if (isBlockMachine()) restoreBlocks();
  if (name === "curves") chooseCurve(curveName);
  if (name === "moves")
    byId("inertia-reading").textContent = moves
      ? `Inercia aplicada: ${format(moves.rotation.effective_h_s)} s`
      : "";
  if (source === "day" && !day?.rows[inspectInterval.value]) source = "scenario";
  if (source === "day" && name === "machine") {
    const row = day.rows[inspectInterval.value];
    mode.value = row.mode;
    updateEvent();
    discharge.value = Math.abs(row.pump_intersection ? row.running_flow_m3s : row.requested_flow_m3s).toFixed(4);
  }
  refreshState();
  window.scrollTo(0, 0);
  requestAnimationFrame(() => {
    draw();
    drawMoves();
    drawDay();
    drawOperation();
    drawUnit();
  });
}
document.querySelectorAll("[data-page]").forEach((b) => (b.onclick = () => showPage(b.dataset.page)));
document.querySelectorAll("[data-curve]").forEach((b) => (b.onclick = () => chooseCurve(b.dataset.curve)));

function flowSettings() {
  const row = source === "day" ? day?.rows[inspectInterval.value] : result?.dispatch_interval;
  const solved = pageName === "machine" && ["interval", "day"].includes(source) &&
    row?.pump_intersection && mode.value === "pumping";
  const continuing = !!blockRun && (pageName === "blocks" || isBlockMachine());
  mode.disabled = continuing;
  tauInput.disabled = !!blockRun || mode.value !== "generation";
  byId("response-field").hidden = mode.value !== "generation";
  const blocked = mode.value === "condenser";
  const pumpLocked = continuing && mode.value === "pumping";
  byId("advance-3d").hidden = !isBlockMachine();
  byId("advance-3d").textContent = `Avanzar +${timelineDuration.value} s desde ${format(clock)} s`;
  byId("restore-flow").textContent = continuing ? "Volver al caudal inicial" : "Referencia del modo";
  byId("restore-flow").hidden = solved || pumpLocked || blocked;
  discharge.disabled = slider.disabled = blocked || solved || pumpLocked;
  byId("settings").querySelector("button[type=submit]").hidden = solved || isBlockMachine();
  document.querySelector('label[for="discharge"]').textContent = solved
    ? "Caudal calculado · m³/s" : "Caudal solicitado · m³/s";
  const estimate =
    mode.value === "generation"
      ? 101000 / (9.80665 * byId("head_m").value * byId("turbine_efficiency").value)
      : (119000 * byId("pump_efficiency").value) / (9.80665 * byId("head_m").value);
  const magnitude = blocked ? 0 : discharge.valueAsNumber || estimate;
  slider.max = Math.max(120, Math.ceil(magnitude));
  slider.value = magnitude;
  discharge.placeholder = format(magnitude, 2);
  byId("flow-note").textContent = blocked
    ? "Caudal nulo"
    : mode.value === "pumping"
      ? "Bombeo ilustrativo · sin modulación validada."
      : discharge.value
        ? "Consigna manual · generación"
        : "Referencia de potencia · 100 MW";
  if (continuing && mode.value === "generation") {
    byId("flow-note").textContent = `El cambio se aplica a los ${format(clock)} s. Reiniciá el reloj para cambiar el modo o τ.`;
  }
  if (pumpLocked) byId("flow-note").textContent = "Bombeo fijo. Los cambios porcentuales son solo ensayos ilustrativos.";
  if (solved) byId("flow-note").textContent = "Intersección a 300 rpm. Editá la conducción en Despacho.";
  byId("apply-interval").hidden = !(
    ["interval", "day"].includes(source) &&
    pageName === "machine" &&
    !solved && row?.mode === mode.value &&
    evaluatedSchedule &&
    row.hour === day?.rows[inspectInterval.value]?.hour
  );
}
slider.oninput = () => {
  discharge.value = Math.max(0.1, slider.valueAsNumber);
  flowSettings();
};
discharge.oninput = flowSettings;
byId("restore-flow").onclick = () => {
  discharge.value = blockRun && (pageName === "blocks" || isBlockMachine())
    ? Math.abs(blockRun.data.series.flow[0]) : "";
  flowSettings();
};
mode.addEventListener("change", () => {
  discharge.value = "";
  flowSettings();
});
for (const key of ["head_m", "turbine_efficiency", "pump_efficiency"]) byId(key).oninput = flowSettings;

function displayScenario(data, label) {
  activeLabel = label;
  const row = data.dispatch_interval;
  source = row ? "interval" : "scenario";
  if (row) {
    mode.value = row.mode;
    updateEvent();
    discharge.value = Math.abs(row.pump_intersection || data.dispatch_second !== undefined ? data.series.flow[0] : row.requested_flow_m3s).toFixed(4);
  }
  chooseCurve(data.operation.mode === "pumping" ? "pump" : "main");
  refreshState();
}

function showInterval() {
  const row = day.rows[inspectInterval.value];
  if (!row) {
    byId("system-summary").hidden = true;
    byId("state").textContent = "Sin servicio";
    source = "scenario";
    return;
  }
  source = "day";
  const summary = byId("system-summary");
  summary.hidden = !row.pump_intersection && !row.generation_k;
  summary.textContent = row.pump_intersection
    ? `Bomba a 13° · ${format(row.static_mean_head_m)} m de salto estático + ${format(row.loss_head_m)} m de pérdidas = ${format(row.running_head_m)} m. Referencia ${format(row.requested_flow_m3s)} m³/s · calculado ${format(row.running_flow_m3s)} m³/s.` : "";
  if (row.generation_k) {
    summary.textContent = `Promedio por volumen · ${format(row.static_mean_head_m, 3)} m de salto estático − ${format(row.loss_head_m, 3)} m de pérdidas = ${format(row.running_head_m, 3)} m netos. Fricción · ${format(row.friction_mwh, 3)} MWh hidráulicos.`;
  }
  byId("state").textContent =
    `${intervalTime(row.hour)} · ${scheduledModes[row.mode]} · ${format(row.average_mw)} MW · ${format(row.average_flow_m3s)} m³/s`;
}
inspectInterval.addEventListener("change", showInterval);
byId("apply-interval").onclick = () => {
  const row = day.rows[inspectInterval.value];
  if (
    !discharge.reportValidity() ||
    scheduleChanged()
  ) {
    byId("status").textContent = "Verificá el caudal y evaluá el programa editado.";
    return;
  }
  const time = intervalTime(row.hour);
  const name = row.mode === "generation" ? "generacion" : "bombeo";
  const lines = program.value
    .trim()
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => !line.startsWith(time));
  lines.push([time, name, discharge.value].join(" ").trim());
  program.value = lines.sort().join("\n");
  showPage("day");
  byId("edit-day").open = true;
  dispatchForm.requestSubmit();
};

function refreshState() {
  flowSettings();
  if (pageName === "day") return;
  const daily = source === "day" && day?.rows[inspectInterval.value];
  byId("day-position").hidden = !daily;
  byId("inspect-sample").hidden = !daily;
  unitSample.hidden = byId("sample-label").hidden = !!daily;
  if (pageName === "moves" && !moves) {
    byId("state").textContent = "Reposo · 0 s";
    return;
  }
  let flow, rpm, power, label, time, requested;
  if (daily) {
    time = byId("day-minute").valueAsNumber;
    const t = time / 900;
    const f = daily.running_fraction;
    const running = t < f;
    flow = running ? daily.start_flow_m3s + ((daily.last_running_flow_m3s - daily.start_flow_m3s) * t) / f : 0;
    rpm = running ? (daily.mode === "pumping" ? -300 : 300) : 0;
    const volume = (time * (daily.start_flow_m3s + flow)) / 2;
    const staticHead = daily.head_m - volume * day.hydraulics.slope;
    const head = daily.generation_k ? staticHead - daily.generation_k * flow ** 2 : staticHead + daily.loss_head_m;
    byId("inspect-sample").disabled = !running || !flow;
    power = running ? day.hydraulics[daily.mode] * flow * head - day.hydraulics.loss_mw : 0;
    requested = daily.requested_flow_m3s;
    label = intervalTime(daily.hour) + " · " + scheduledModes[daily.mode];
    byId("day-time").textContent = time + " s" + (running ? " · " + format(head) + " m" : " · parada");
  } else if (source === "moves" && moves) {
    const sample = moves.samples[moveSample.valueAsNumber];
    ({ flow, rpm, time, active: power, phase: label } = sample);
    requested = moves.events.filter((e) => e.time <= time).at(-1)?.flow ?? 0;
    if (pageName === "machine") {
      mode.value = requested < 0 ? "pumping" : "generation";
      discharge.value = requested ? Math.abs(requested).toFixed(4) : "";
      flowSettings();
      if (!requested) byId("flow-note").textContent = "Orden de parada · el selector inicia un escenario nuevo.";
    }
    unitSample.max = moveSample.max;
    unitSample.value = moveSample.value;
  } else if (result) {
    const i = operatingSample.valueAsNumber;
    flow = result.series.flow[i];
    rpm = result.series.speed[i] * (result.operation.mode === "pumping" ? -300 : 300);
    power = result.series.active[i];
    time = result.series.time[i];
    label = activeLabel;
    requested = result.dispatch_interval?.requested_flow_m3s ?? result.series.requested_flow[i];
    unitSample.max = operatingSample.max;
    unitSample.value = i;
  } else return;
  const reference = daily ? daily.pump_intersection : source === "interval" && result?.dispatch_interval?.pump_intersection;
  const requestLabel = reference ? "Referencia" : daily || source === "interval" ? "Pedido medio" : "Pedido";
  const text = `${label} · ${format(time)} s · ${format(power)} MW · ${format(flow)} m³/s`;
  byId("state").textContent = text;
  byId("flow-result").textContent =
    `${requestLabel} ${format(requested)} · efectivo ${format(flow)} m³/s`;
  byId("machine-readout").textContent =
    `${requestLabel} ${format(requested)} · efectivo ${format(flow)} m³/s · ${format(rpm, 1)} rpm · ${power > 0 ? "Entrega a red" : power < 0 ? "Consumo de red" : "Sin intercambio"}`;
  updateUnitState(flow, rpm, power);
}

byId("day-minute").oninput = refreshState;
byId("inspect-sample").onclick = () => {
  inspectSecond.value = byId("day-minute").value;
  showPage("day");
  inspectForm.requestSubmit();
};
inspectSecond.oninput = () => {
  if (inspectSecond.validity.valid) byId("day-minute").value = inspectSecond.value || 450;
};
operatingSample.addEventListener("input", () => {
  if (blockRun && blockRun.data === result) {
    blockRun.sample = operatingSample.valueAsNumber;
    marker = blockRun.sample;
    draw();
  }
  refreshState();
});
unitSample.oninput = () => {
  const active = source === "moves" ? moveSample : operatingSample;
  active.value = unitSample.value;
  active.dispatchEvent(new Event("input"));
};

function drawMoves() {
  if (!moves) return;
  const sample = moves.samples[moveSample.valueAsNumber];
  byId("move-time").textContent = `${format(sample.time)} s · ${sample.phase}`;
  byId("move-data").textContent =
    `${format(sample.rpm)} rpm · ${format(sample.active)} MW · ${format(sample.flow)} m³/s · par neto ${format(sample.net / 1000)} kN·m · ${format(sample.kinetic)} MJ`;
  const charts = [
    ["rpm", "rpm"],
    ["active", "MW"],
    ["flow", "m³/s"],
    ["torque", "MN·m"],
  ];
  for (const [id, unit] of charts) {
    if (!byId("move-" + id).clientWidth) continue;
    const keys = id === "torque" ? ["hydraulic", "electric", "brake"] : [id];
    const series = keys.map((key) => moves.samples.map((s) => [s.time, s[key] / (id === "torque" ? 1e6 : 1)]));
    const values = series.flatMap((points) => points.map((point) => point[1]));
    const low = Math.min(0, ...values),
      high = Math.max(0, ...values);
    const pad = (high - low) * 0.1 || 0.1;
    const plot = operatingPlot("move-" + id, [0, elapsed], [low - pad, high + pad], "s", unit, 1);
    series.forEach((points, i) => plot.path(points, ["#72e3cb", "#ffc382", "#b69cf7"][i]));
    plot.dashed(
      [
        [sample.time, low - pad],
        [sample.time, high + pad],
      ],
      "#e8f4ff",
    );
  }
}
moveSample.oninput = () => {
  drawMoves();
  refreshState();
};
new ResizeObserver(drawMoves).observe(byId("moves"));
const movesForm = byId("moves-form");
const moveButton = movesForm.querySelector(".run");
byId("advance").oninput = () => {
  moveButton.textContent = "Ejecutar +" + byId("advance").value + " s";
};
byId("restart").onclick = () => {
  if (moveButton.disabled) return;
  elapsed = 0;
  moves = null;
  source = "scenario";
  byId("moves-status").textContent = "Desde reposo · 0 s";
  for (const id of ["move-events", "move-data", "move-time"]) byId(id).textContent = "";
  byId("move-download").hidden = true;
  moveSample.max = 0;
  byId("moves")
    .querySelectorAll("canvas")
    .forEach((canvas) => {
      canvas.width = 0;
    });
  refreshState();
};
movesForm.onsubmit = async (event) => {
  event.preventDefault();
  const status = byId("moves-status");
  moveButton.disabled = true;
  try {
    const commands = byId("commands")
      .value.trim()
      .split("\n")
      .map((line) => {
        const words = line.trim().split(/\s+/);
        if (words.length < 2 || words.length > 3) throw Error("Usá segundos, modo y caudal opcional.");
        const [time, mode, flow] = words;
        const command = { time: Number(time.replace(",", ".")), mode };
        if (flow) command.flow_m3s = Number(flow.replace(",", "."));
        return command;
      });
    const spec = { ...readSimulationSettings(), commands, duration: elapsed + byId("advance").valueAsNumber };
    const response = await fetch("/api/maneuver", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(spec),
    });
    const data = await response.json();
    if (!response.ok) throw Error(data.error);
    moves = data;
    elapsed = data.samples.at(-1).time;
    source = "moves";
    moveSample.max = data.samples.length - 1;
    moveSample.value = moveSample.max;
    status.textContent = `Reloj ${elapsed} s · H = ${format(data.rotation.effective_h_s)} s`;
    byId("move-events").replaceChildren(
      ...data.events.map((entry) => {
        const line = document.createElement("p");
        line.textContent = `${entry.time} s · ${entry.mode} · objetivo ${format(entry.rpm)} rpm, ${format(entry.power)} MW y ${format(entry.flow)} m³/s · fin previsto ${format(entry.ready)} s · régimen ${entry.observed ? "observado" : "no observado"}`;
        return line;
      }),
    );
    const download = byId("move-download");
    if (download.href) URL.revokeObjectURL(download.href);
    const columns = Object.keys(data.samples[0]);
    const csv = [columns.join(","), ...data.samples.map((row) => columns.map((k) => row[k]).join(","))];
    download.href = URL.createObjectURL(new Blob([csv.join("\n")], { type: "text/csv" }));
    download.hidden = false;
    refreshState();
    drawMoves();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    moveButton.disabled = false;
  }
};
showPage("run");
