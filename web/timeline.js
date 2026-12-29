"use strict";

const timelineForm = byId("timeline-form");
const timelineDuration = byId("timeline-duration");
const timelineButton = byId("timeline-run");
const timelinePause = byId("timeline-pause");
const timelineStatus = byId("timeline-status");
const eventNames = { tension: "voltage", frecuencia: "frequency", caudal: "flow" };
const eventUnits = { voltage: "% tensión", frequency: "Hz", flow: "% caudal" };
let clock = 0;
let pendingRun;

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
  timelineButton.disabled = true;
  timelinePause.disabled = false;
  primary.disabled = true;
  pendingRun = new AbortController();
  try {
    const spec = { ...readSimulationSettings(), duration: Number(end.toFixed(8)), timeline: readEvents() };
    const response = await fetch("/api/simulate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(spec), signal: pendingRun.signal,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falló la integración.");
    clock = data.series.time.at(-1);
    updateResults(data, mode.selectedOptions[0].text, "Línea de tiempo");
    timelineStatus.textContent = `Reloj: ${format(clock, 3)} s · ${data.events.length} eventos aplicados.`;
    byId("timeline-results").open = true;
  } catch (error) {
    timelineStatus.textContent = error.name === "AbortError"
      ? `Avance pausado. Se conserva el reloj confirmado de ${format(clock, 3)} s.` : error.message;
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
  timelineStatus.textContent = "Reloj reiniciado: 0 s. El próximo tramo empieza en equilibrio.";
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
