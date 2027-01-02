"use strict";

const operatingView = document.getElementById("operating-view");
const operatingSample = document.getElementById("operating-sample");
let operatingResult;

function operatingPlot(id, xRange, yRange, xUnit, yUnit, digits = 0) {
  const canvas = document.getElementById(id);
  const { width, height } = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const c = canvas.getContext("2d");
  c.scale(ratio, ratio);
  const left = 49;
  const right = width - 16;
  const top = 22;
  const bottom = height - 37;
  const x = (value) => left + (value - xRange[0]) / (xRange[1] - xRange[0]) * (right - left);
  const y = (value) => bottom - (value - yRange[0]) / (yRange[1] - yRange[0]) * (bottom - top);
  c.font = "11px system-ui";
  c.fillStyle = "#a7bbc9";
  function path(points, stroke, fill) {
    c.beginPath();
    for (const [index, [px, py]] of points.entries()) {
      if (index === 0) c.moveTo(x(px), y(py));
      else c.lineTo(x(px), y(py));
    }
    if (fill) {
      c.fillStyle = fill;
      c.fill();
    }
    c.strokeStyle = stroke;
    c.stroke();
    c.fillStyle = "#a7bbc9";
  }
  c.textAlign = "right";
  c.fillText(yUnit, Math.max(left, c.measureText(yUnit).width + 3), 12);
  for (let tick = 0; tick <= 4; tick += 1) {
    const value = yRange[0] + tick * (yRange[1] - yRange[0]) / 4;
    path([[xRange[0], value], [xRange[1], value]], "#2a3b49");
    c.fillText(format(value, digits), left - 5, y(value) + 4);
  }
  c.textAlign = "center";
  for (let tick = 0; tick <= 4; tick += 1) {
    const value = xRange[0] + tick * (xRange[1] - xRange[0]) / 4;
    c.fillText(format(value, digits), x(value), bottom + 15);
  }
  c.fillText(xUnit, (left + right) / 2, height - 3);
  return {
    path,
    point(px, py, color, square = false) {
      c.fillStyle = color;
      if (square) c.fillRect(x(px) - 3, y(py) - 3, 6, 6);
      else {
        c.beginPath();
        c.arc(x(px), y(py), 4, 0, Math.PI * 2);
        c.fill();
      }
    },
    dashed(points, color) {
      c.setLineDash([4, 4]);
      path(points, color);
      c.setLineDash([]);
    },
  };
}

function describeOperatingPoint(id, reading) {
  document.getElementById(`${id}-reading`).textContent = reading;
  document.getElementById(`${id}-plot`).setAttribute("aria-label", reading);
}

function drawPumpReference(pump, sample) {
  document.getElementById("pump-reference").hidden = pump == null;
  if (pump == null) return;
  const phi = pump.flow_coefficient[sample];
  const psi = pump.pressure_coefficient[sample];
  const pressureAtPhi = pump.reference_pressure[sample];
  const efficiencyAtPhi = pump.reference_efficiency_pct[sample];
  const pressure = operatingPlot("pump-pressure-plot",
    [Math.min(0.14, phi ?? 0.14) - .01, Math.max(0.35, phi ?? 0.35) + .01],
    [Math.min(4, psi ?? 4) - .1, Math.max(5.2, psi ?? 5.2) + .1],
    "φ (adim.)", "ψ (adim.)", 2);
  pressure.path(pump.pressure_points, "#72e3cb");
  const efficiency = operatingPlot("pump-efficiency-plot", [.14, .35], [83, 101], "φ (adim.)", "η relativa (%)", 2);
  efficiency.path(pump.efficiency_points, "#72e3cb");
  if (phi === null || psi === null) {
    describeOperatingPoint("pump-pressure", "Muestra sin velocidad positiva para convertir las coordenadas.");
    describeOperatingPoint("pump-efficiency", "Lectura no disponible para esta muestra.");
    return;
  }
  if (pressureAtPhi !== null) {
    pressure.dashed([[phi, psi], [phi, pressureAtPhi]], "#aac5cd");
    pressure.point(phi, pressureAtPhi, "#72e3cb", true);
  }
  pressure.point(phi, psi, "#ffc382");
  const replica = pump.replica;
  const errors = replica.checks.map(row => Math.abs(row.error_pct));
  document.getElementById("replica").textContent = "Rodete B · comprobación de lectura a 13°. " +
    replica.checks.map(row => `φ ${format(row.phi, 4)} → ψ leído ${format(row.psi, 3)}, interpolado ${format(row.prediction, 3)}`).join(" · ") +
    `. Error máximo ${format(Math.max(...errors), 2)} %. Lectura ±2 px (φ ±0,001 y ψ ±0,0063). Cuatro puntos reservados de la misma figura. Falta validación independiente de planta.`;
  const pressureContext = pressureAtPhi === null
    ? "Caudal fuera del rango publicado del corte a 13°."
    : `Referencia (cuadrado) ψ = ${format(pressureAtPhi, 4)} · desvío ${format(100*(psi/pressureAtPhi-1), 2)} %.`;
  describeOperatingPoint("pump-pressure", `Simulación: φ = ${format(phi, 3)} · ψ = ${format(psi, 3)}. ${pressureContext}`);
  if (efficiencyAtPhi !== null) efficiency.point(phi, efficiencyAtPhi, "#ffc382");
  describeOperatingPoint("pump-efficiency", efficiencyAtPhi === null
    ? "Caudal fuera del rango publicado del corte a 16°."
    : `Lectura relativa del rodete B a este φ: ${format(efficiencyAtPhi, 1)} %.`);
}

function drawHydraulics(magnitude, head, data) {
  const system = data.operation.pump_system;
  const guide = document.getElementById("hq-guide");
  const method = document.getElementById("pump-method");
  if (data.dispatch_interval?.generation_k) {
    const k = data.dispatch_interval.generation_k;
    const loss = data.operation.generation_loss_m;
    const base = head + loss;
    const maxFlow = Math.sqrt(base / k);
    const pipe = Array.from({length:101}, (_, i) => {
      const q = maxFlow * i / 100;
      return [q, base - k * q ** 2];
    });
    const hq = operatingPlot("hq-plot", [0, maxFlow * 1.03], [0, base * 1.12], "|Q| (m³/s)", "H (m)", 1);
    hq.dashed([[0, base], [maxFlow, base]], "#a7bbc9");
    hq.path(pipe, "#70bcff");
    hq.point(magnitude, head, "#ffc382");
    const equivalent = data.dispatch_second === undefined;
    guide.textContent = `Azul · salto disponible en la conducción. Gris · salto estático. Naranja · ${equivalent ? "media en servicio" : "muestra instantánea"}. Pérdidas de ${format(loss, 3)} m.`;
    if (equivalent && Math.abs(loss - k * magnitude ** 2) > 1e-6) {
      guide.textContent += " En una rampa, la pérdida media por volumen supera la pérdida al caudal medio. Elegí un segundo para ver el punto instantáneo.";
    }
    return;
  }
  if (system) {
    const row = data.dispatch_interval;
    const left = system.curve[0][0], right = system.curve.at(-1)[0];
    const base = row.static_mean_head_m;
    const pipe = Array.from({length:81}, (_, index) => {
      const q = left + (right - left) * index / 80;
      return [q, base + system.resistance * q * q];
    });
    const heights = [...system.curve, ...pipe].map(point => point[1]);
    const hq = operatingPlot("hq-plot", [left - 1, right + 1],
      [Math.min(...heights, head) - 5, Math.max(...heights, head) + 5], "|Q| (m³/s)", "H (m)", 1);
    hq.path(system.curve, "#72e3cb");
    hq.path(pipe, "#b69cf9");
    hq.point(magnitude, row.running_head_m, "#72e3cb", true);
    hq.point(magnitude, head, "#ffc382");
    guide.textContent = `Verde · bomba a 13° y 300 rpm. Violeta · conducción al salto medio. Naranja · muestra. Intersección a ${format(row.running_head_m, 3)} m, con pérdidas de ${format(row.loss_head_m, 3)} m.`;
    method.textContent = "Ensayo ilustrativo a 300 rpm. La curva de presión de Liu determina el caudal al salto medio. La coincidencia inicial es consecuencia del cálculo. El corte a 16° solo informa eficiencia relativa.";
    return;
  }
  method.textContent = "Caudal ilustrativo por potencia o consigna. La unidad de 2,32 m y 300 rpm se compara con otro rodete. En Despacho podés ensayar una conducción hipotética.";
  guide.textContent = "Isopotencia a rendimiento constante y salto prescrito. Sin curva propia de la máquina.";
  const hq = operatingPlot("hq-plot", [0, Math.max(magnitude * 2, 5)], [0, head * 2.1], "|Q| (m³/s)", "H (m)");
  if (magnitude > 0) {
    const isoPower = Array.from({ length: 41 }, (_, index) => {
      const discharge = magnitude * (0.5 + 1.5 * index / 40);
      return [discharge, head * magnitude / discharge];
    });
    hq.path(isoPower, "#72e3cb");
    hq.dashed([[0, head], [Math.max(magnitude * 2, 5), head]], "#a7bbc9");
  }
  hq.point(magnitude, head, "#ffc382");
}

function drawOperation() {
  if (!operatingResult) return;
  const { series, operation } = operatingResult;
  const sample = operatingSample.valueAsNumber;
  const flow = series.flow[sample];
  const magnitude = Math.abs(flow);
  const head = operation.head_m;
  const active = series.active[sample];
  const reactive = series.reactive[sample];
  const radius = operation.armature_limit_mva[sample];
  const time = `${format(series.time[sample], 2)} s`;
  document.getElementById("operating-time").textContent = time;
  operatingSample.setAttribute("aria-valuetext", time);
  const limit = 1.12 * Math.max(radius, Math.abs(active), Math.abs(reactive));
  const pq = operatingPlot("pq-plot", [-limit, limit], [-limit, limit], "P (MW)", "Q (MVAr)");
  const circle = Array.from({ length: 81 }, (_, index) => {
    const angle = index * Math.PI / 40;
    return [radius * Math.cos(angle), radius * Math.sin(angle)];
  });
  pq.path(circle, "#72e3cb", "#72e3cb2b");
  pq.point(active, reactive, "#ffc382");
  const currentStatus = Math.hypot(active, reactive) <= radius + 1e-8 ? "Dentro" : "Fuera";
  describeOperatingPoint("pq", `${format(active, 2)} MW · ${format(reactive, 2)} MVAr · V = ${format(series.terminal[sample], 3)} pu. ${currentStatus} del límite de armadura.`);

  const { reference, speed_factor, flow_factor, within_test_ranges } = operation.hill;
  const [xBounds, yBounds] = reference.bounds;
  const n = speed_factor[sample], q = flow_factor[sample];
  const showHillPoint = operation.mode === "generation";
  const hill = operatingPlot(
    "hill-plot",
    [Math.min(xBounds[0], showHillPoint ? n : xBounds[0]) - .005, Math.max(xBounds[1], showHillPoint ? n : xBounds[1]) + .005],
    [Math.min(yBounds[0], showHillPoint ? q : yBounds[0]) - .005, Math.max(yBounds[1], showHillPoint ? q : yBounds[1]) + .005],
    "n_ED (adim.)", "Q_ED (adim.)", 3,
  );
  const [xa, xb] = xBounds, [ya, yb] = yBounds;
  hill.dashed([[xa, ya], [xb, ya], [xb, yb], [xa, yb], [xa, ya]], "#a7bbc9");
  for (const contour of reference.contours) hill.path(contour, "#72e3cb");
  hill.point(...reference.bep, "#72e3cb", true);
  if (showHillPoint) {
    hill.point(n, q, "#ffc382");
    const coverage = within_test_ranges[sample] ? "Dentro de los rangos tabulados" : "Fuera de los rangos tabulados";
    describeOperatingPoint("hill", `${coverage}. n_ED = ${format(n, 3)} · Q_ED = ${format(q, 3)}. Mejor punto del ensayo: ${format(reference.efficiency_bep * 100, 1)} %.`);
  } else {
    describeOperatingPoint("hill", operation.mode === "pumping"
      ? "Bombeo sin cobertura en este mapa de turbinado."
      : "Compensación síncrona sin flujo hidráulico.");
  }

  drawHydraulics(magnitude, head, operatingResult);
  describeOperatingPoint("hq", `Caudal firmado ${format(flow, 2)} m³/s · salto ${format(head, 1)} m · eje ${format(operation.shaft_mw[sample], 2)} MW · velocidad ${format(series.speed[sample], 4)} pu.`);


  drawPumpReference(operation.pump_reference, sample);
}

function updateOperatingView(data) {
  if (!data.operation) {
    operatingView.hidden = true;
    return;
  }
  operatingResult = data;
  operatingView.hidden = false;
  operatingSample.max = data.series.time.length - 1;
  operatingSample.value = data.dispatch_interval ? "0" : operatingSample.max;
  drawOperation();
}

operatingSample.addEventListener("input", drawOperation);
new ResizeObserver(drawOperation).observe(operatingView);

const pqReferencePanel = document.getElementById("pq-reference");
const pqReferencePower = document.getElementById("pq-reference-power");
let pqReferenceRows;

function drawPqReference() {
  if (!pqReferencePanel.open || !pqReferenceRows) return;
  const requested = pqReferencePower.valueAsNumber;
  const upperIndex = pqReferenceRows.findIndex((row) => row.p_mw >= requested);
  const upper = pqReferenceRows[upperIndex];
  const lower = pqReferenceRows[Math.max(0, upperIndex - 1)];
  const t = lower === upper ? 0 : (requested - lower.p_mw) / (upper.p_mw - lower.p_mw);
  const at = (key) => lower[key] + (upper[key] - lower[key]) * t;
  const points = (key, sign = 1) => pqReferenceRows.map((row) => [row.p_mw, row[key] * sign]);
  const chart = operatingPlot("pq-reference-plot", [0, 108], [-110, 110], "P (MW)", "Q (MVAr)");
  const shape = [...points("q_max"), ...points("q_min").reverse(), [0, pqReferenceRows[0].q_max]];
  chart.path(shape, "#72e3cb", "#72e3cb28");
  chart.dashed(points("q_stator"), "#a7bbc9");
  chart.dashed(points("q_stator", -1), "#a7bbc9");
  chart.path(points("q_rotor_max"), "#ffc382");
  chart.path(points("q_stability_min"), "#ab9cf9");
  const limits = [at("q_min"), at("q_max")];
  chart.dashed([[requested, limits[0]], [requested, limits[1]]], "#fff");
  for (const limit of limits) chart.point(requested, limit, "#fff");
  const activeText = `${format(requested, 2)} MW`;
  document.getElementById("pq-reference-value").textContent = activeText;
  pqReferencePower.setAttribute("aria-valuetext", activeText);
  describeOperatingPoint("pq-reference",
    `A ${activeText}: Q admisible de ${format(limits[0], 2)} a ${format(limits[1], 2)} MVAr · armadura ±${format(at("q_stator"), 2)} MVAr.`);
}

pqReferencePanel.addEventListener("toggle", async () => {
  if (!pqReferencePanel.open) return;
  if (!pqReferenceRows) {
    try {
      const response = await fetch("reference-pq-103.json?v=8");
      if (!response.ok) throw new Error("No se pudo cargar el caso de 103 MVA.");
      pqReferenceRows = (await response.json()).rows;
    } catch (error) {
      document.getElementById("pq-reference-reading").textContent = error.message;
      return;
    }
  }
  drawPqReference();
});
pqReferencePower.addEventListener("input", drawPqReference);
new ResizeObserver(drawPqReference).observe(pqReferencePanel);
