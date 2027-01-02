"use strict";

const timelineForm = byId("timeline-form");
const timelineDuration = byId("timeline-duration");
const timelineButton = byId("timeline-run");
const timelinePause = byId("timeline-pause");
const timelineStatus = byId("timeline-status");
const eventNames = { tension: "voltage", frecuencia: "frequency", caudal: "flow", consigna: "flow_m3s" };
const eventUnits = { voltage: "% tensión", frequency: "Hz", flow: "% caudal", flow_m3s: "m³/s" };
let clock = 0;
let pendingRun;
let blockRun;
const blockSample = byId("block-sample");
const tauInput = byId("flow-tau");
const commandsInput = byId("timeline-events");

function isBlockMachine() {
  return pageName === "machine" && source === "scenario" && blockRun?.data === result && !!blockRun;
}

function restoreBlocks() {
  if (!blockRun) return;
  mode.value = blockRun.spec.mode;
  discharge.value = blockRun.pending ?? blockRun.selector;
  if (result !== blockRun.data) {
    updateResults(blockRun.data, blockRun.label, "Línea de tiempo");
    operatingSample.value = blockRun.sample;
    operatingSample.dispatchEvent(new Event("input"));
  }
}

function drawBlockFlow() {
  const active = !!blockRun && result === blockRun.data;
  byId("block-flow").hidden = !active;
  if (!active) return;
  const {time, flow, requested_flow: target} = result.series;
  const i = Math.min(operatingSample.valueAsNumber || 0, time.length - 1);
  blockSample.max = time.length - 1;
  blockSample.value = i;
  const reading = `${format(time[i], 3)} s · pedido ${format(target[i], 3)} · efectivo ${format(flow[i], 3)} m³/s`;
  byId("block-reading").textContent = reading;
  blockSample.setAttribute("aria-valuetext", reading);
  const canvas = byId("block-flow-plot");
  if (!canvas.clientWidth) return;
  canvas.setAttribute("aria-label", reading);
  const low = Math.min(...flow, ...target), high = Math.max(...flow, ...target);
  const margin = Math.max(.1, (high - low) * .15);
  const chart = operatingPlot(canvas.id, [0, time.at(-1)], [low - margin, high + margin], "Tiempo (s)", "m³/s", 2);
  function trace(values, steps) {
    return time.flatMap((t, j) => steps && j && target[j] !== target[j - 1]
      ? [[t, values[j - 1]], [t, values[j]]] : [[t, values[j]]]);
  }
  chart.path(trace(flow, !result.flow_tau_s), "#72e3cb");
  chart.dashed(trace(target, true), "#ffc382");
  chart.dashed([[time[i], low - margin], [time[i], high + margin]], "#c5d6eb");
  chart.point(time[i], flow[i], "#72e3cb");
}

blockSample.oninput = () => {
  operatingSample.value = blockSample.value;
  operatingSample.dispatchEvent(new Event("input"));
};
byId("advance-3d").onclick = () => timelineForm.requestSubmit();

function readEvents() {
  return byId("timeline-events").value.trim().split("\n").filter((line) => line.trim()).map((line) => {
    const words = line.trim().split(/\s+/);
    const [time, variable, offset] = words;
    if (words.length !== 3 || !Object.hasOwn(eventNames, variable)) {
      throw new Error("Formato de evento: segundos variable desvío. Ejemplo: 2 tension -3.");
    }
    const event = { time: Number(time.replace(",", ".")), event: eventNames[variable],
      step: Number(offset.replace(",", ".")) };
    if (!Number.isFinite(event.time) || !Number.isFinite(event.step)) throw new Error("Revisa los valores numéricos.");
    return event;
  });
}

timelineForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const primary = form.querySelector('button[type="submit"]');
  if (primary.disabled || !form.reportValidity()) return;
  const end = clock + timelineDuration.valueAsNumber;
  const label = mode.selectedOptions[0].text;
  const selector = discharge.value;
  const commands = commandsInput.value;
  const inMachine = isBlockMachine();
  const status = text => {
    timelineStatus.textContent = text;
    if (inMachine) byId("status").textContent = text;
  };
  timelineButton.disabled = true;
  timelinePause.disabled = false;
  primary.disabled = true;
  pendingRun = new AbortController();
  try {
    const spec = { ...readSimulationSettings(), duration: Number(end.toFixed(8)), timeline: readEvents(),
      flow_tau_s: mode.value === "generation" ? tauInput.valueAsNumber : 0 };
    let added = "";
    if (blockRun) {
      // Replay from the original equilibrium. Only the new segment receives the new target.
      spec.flow_m3s = blockRun.spec.flow_m3s;
      if (mode.value === "generation" && Number(selector) !== Number(blockRun.selector)) {
        const q = Number(selector);
        if (!q) throw new Error("Ingresá el caudal o usá Volver al caudal inicial.");
        if (spec.timeline.some(e => e.time === clock && ["flow", "flow_m3s"].includes(e.event))) {
          throw new Error("Ya hay un cambio de caudal en este instante. Editalo en Bloques.");
        }
        added = `${clock} consigna ${q}`;
        spec.timeline.push({ time: clock, event: "flow_m3s", step: q });
      }
    }
    const response = await fetch("/api/simulate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(spec), signal: pendingRun.signal,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falló la integración.");
    if (commandsInput.value !== commands || selector !== discharge.value || spec.mode !== mode.value) {
      throw new Error("Cambió la entrada durante el cálculo. Ejecutá el bloque de nuevo.");
    }
    clock = data.series.time.at(-1);
    if (added) {
      const seconds = line => Number(line.trim().split(/\s+/)[0].replace(",", "."));
      commandsInput.value = [...commands.split("\n"), added].filter(line => line.trim())
        .sort((a, b) => seconds(a) - seconds(b)).join("\n");
    }
    discharge.value = spec.mode === "condenser" ? "" : Math.abs(data.series.requested_flow.at(-1));
    blockRun = {spec, data, label, selector: discharge.value, sample: data.series.time.length - 1};
    updateResults(data, label, "Línea de tiempo");
    marker = blockRun.sample;
    draw();
    status(`Reloj: ${format(clock, 3)} s · ${data.events.length} eventos aplicados.`);
    byId("timeline-results").open = true;
  } catch (error) {
    status(error.name === "AbortError"
      ? `Avance pausado. Se conserva el reloj confirmado de ${format(clock, 3)} s.` : error.message);
  } finally {
    pendingRun = undefined;
    timelinePause.disabled = true;
    timelineButton.disabled = false;
    primary.disabled = false;
  }
});
timelinePause.addEventListener("click", () => pendingRun?.abort());
timelineDuration.addEventListener("input", () => {
  timelineButton.textContent = `Ejecutar +${timelineDuration.value || "N"} s`;
});
byId("timeline-reset").addEventListener("click", () => {
  if (timelineButton.disabled) return;
  clock = 0;
  if (blockRun) discharge.value = blockRun.spec.flow_m3s ?? "";
  blockRun = undefined;
  flowSettings();
  drawBlockFlow();
  timelineStatus.textContent = "Reloj reiniciado: 0 s. Se conserva el último resultado hasta la próxima ejecución.";
});

function updateTimelineResults(data) {
  const details = byId("timeline-results");
  const container = byId("timeline-events-summary");
  details.hidden = !data.events?.length;
  const labels = { active: "P (MW)", reactive: "Q (MVAr)", speed: "Velocidad (pu)",
    terminal: "Tensión (pu)", flow: "Caudal (m³/s)", excitation: "Excitación (pu)" };
  container.replaceChildren(...(data.events || []).map((event) => {
    const article = document.createElement("article");
    const heading = document.createElement("h4");
    const changes = Object.entries(event.changes).map(([key, offset]) => `${format(offset, 3)} ${eventUnits[key]}`);
    heading.textContent = `${format(event.time, 3)} s · ${changes.join(" · ")}`;
    article.append(heading);
    const summary = document.createElement("p");
    summary.textContent = !event.reference ? "Equilibrio de referencia no disponible." :
      event.observed ? "Régimen permanente observado al final del tramo." : "Régimen permanente no observado.";
    article.append(summary);
    if (!event.reference) return article;
    const list = document.createElement("dl");
    for (const [key, label] of Object.entries(labels)) {
      const term = document.createElement("dt");
      term.textContent = label;
      const values = document.createElement("dd");
      values.textContent = `Referencia ${format(event.reference[key], 4)} · observado ${event.observed ? format(event.observed[key], 4) : "—"}`;
      list.append(term, values);
    }
    article.append(list);
    return article;
  }));
}
