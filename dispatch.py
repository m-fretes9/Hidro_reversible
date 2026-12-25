"""Evaluate a prescribed daily schedule in a closed two-reservoir system."""
from dataclasses import replace
import re

from model import Parameters, TARGET_MW, number, shaft_mw, simulate

STEP_SECONDS = 900
INTERVALS = 96
CAPACITY_M3 = 800_000.0
UPPER_AREA_M2 = 200_000.0
LOWER_AREA_M2 = 300_000.0
MODE_NAMES = {"generacion": "generation", "bombeo": "pumping", "parada": "idle"}
DEFAULT_PROGRAM = "00:00 bombeo\n02:00 parada\n18:00 generacion\n20:00 parada"


def parse_program(program):
    if not isinstance(program, str):
        raise ValueError("El programa debe ser texto.")
    changes = {}
    previous = -1
    for line in program.strip().splitlines():
        match = re.fullmatch(r"([0-9]{2}):([0-9]{2})\s+(generacion|bombeo|parada)", line.strip())
        if not match:
            raise ValueError("Usa una línea HH:MM seguida de bombeo, generacion o parada.")
        hour, minute, name = match.groups()
        hour, minute = int(hour), int(minute)
        position = hour * 4 + minute // 15
        if hour >= 24 or minute not in (0, 15, 30, 45) or position <= previous:
            raise ValueError("Usa cambios en orden creciente, separados por múltiplos de 15 min.")
        changes[position] = MODE_NAMES[name]
        previous = position
    if 0 not in changes:
        raise ValueError("El programa debe empezar a las 00:00.")
    return changes


def evaluate_schedule(spec):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    changes = parse_program(spec.get("program", DEFAULT_PROGRAM))
    params = Parameters(
        head_m=number(spec, "head_m", 300, 100, 600),
        turbine_efficiency=number(spec, "turbine_efficiency", 0.90, 0.50, 1.0),
        pump_efficiency=number(spec, "pump_efficiency", 0.88, 0.50, 1.0),
    )
    upper_initial = number(spec, "upper_m3", 400_000, 0, CAPACITY_M3)
    lower_initial = number(spec, "lower_m3", 400_000, 0, CAPACITY_M3)
    total = upper_initial + lower_initial
    upper = upper_initial
    upper_min = max(0, total - CAPACITY_M3)
    upper_max = min(CAPACITY_M3, total)

    def head(volume):
        # Lower-volume change is the negative of upper-volume change.
        return params.head_m + (volume - upper_initial) * (1 / UPPER_AREA_M2 + 1 / LOWER_AREA_M2)

    reference_flow = {
        mode: (TARGET_MW[mode] + params.mechanical_loss_mw) / abs(shaft_mw(sign, params))
        for mode, sign in (("generation", 1), ("pumping", -1))
    }
    rows = []
    mode = changes[0]
    for index in range(INTERVALS):
        mode = changes.get(index, mode)
        flow = reference_flow.get(mode, 0.0)
        requested = upper - flow * STEP_SECONDS
        next_upper = min(upper_max, max(upper_min, requested))
        moved = upper - next_upper
        fraction = abs(moved / (flow * STEP_SECONDS)) if flow else 0.0
        mean_head = head((upper + next_upper) / 2)
        active_mw = (
            shaft_mw(flow, replace(params, head_m=mean_head)) - params.mechanical_loss_mw
        ) if flow else 0.0
        rows.append({
            "hour": index / 4,
            "mode": mode,
            "running_fraction": min(1.0, fraction),
            "limited": flow != 0 and abs(requested - next_upper) > 1e-8,
            "average_mw": active_mw * min(1.0, fraction),
            "average_flow_m3s": moved / STEP_SECONDS,
            "running_flow_m3s": flow if fraction else 0.0,
            "running_head_m": mean_head,
            "upper_m3": upper,
            "lower_m3": total - upper,
            "head_m": head(upper),
        })
        upper = next_upper

    return {
        "rows": rows,
        "final": {"hour": 24, "upper_m3": upper, "lower_m3": total - upper, "head_m": head(upper)},
        "summary": {
            "generation_mwh": sum(max(0, row["average_mw"]) for row in rows) / 4,
            "pumping_mwh": -sum(min(0, row["average_mw"]) for row in rows) / 4,
            "limited_intervals": sum(row["limited"] for row in rows),
        },
    }


def simulate_interval(spec):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    index = spec.get("interval")
    if type(index) is not int or not 0 <= index < INTERVALS:
        raise ValueError("El intervalo debe estar entre 0 y 95.")
    schedule = spec.get("schedule")
    row = evaluate_schedule(schedule)["rows"][index]
    if row["running_fraction"] == 0:
        raise ValueError("La unidad está detenida durante todo el intervalo.")
    electrical = spec.get("electrical", {})
    if not isinstance(electrical, dict):
        raise ValueError("Se requieren parámetros eléctricos en formato JSON.")
    electrical_keys = ("inertia", "grid_x", "machine_x_pu", "avr_gain", "avr_time_s")
    simulation = {key: electrical[key] for key in electrical_keys if key in electrical}
    for key in ("turbine_efficiency", "pump_efficiency"):
        if key in schedule:
            simulation[key] = schedule[key]
    simulation.update(mode=row["mode"], event="voltage")
    result = simulate(simulation, dispatch_point=row)
    result["dispatch_interval"] = row
    return result
