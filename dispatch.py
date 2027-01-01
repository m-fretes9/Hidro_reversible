"""Evaluate a prescribed daily schedule in a closed two-reservoir system."""
from dataclasses import replace
from math import sqrt
import re

from pump_system import circuit, head_loss, intersection, penstock_check
from model import Parameters, TARGET_MW, WATER_SPECIFIC_WEIGHT, number, shaft_mw, simulate

STEP_SECONDS = 900
INTERVALS = 96
CAPACITY_M3 = 800_000.0
UPPER_AREA_M2 = 200_000.0
LOWER_AREA_M2 = 300_000.0
VOLUME_SLOPE = 1 / UPPER_AREA_M2 + 1 / LOWER_AREA_M2
MODE_NAMES = {"generacion": "generation", "bombeo": "pumping", "parada": "idle"}
DEFAULT_PROGRAM = "00:00 bombeo\n02:00 parada\n18:00 generacion\n20:00 parada"


def parse_program(program):
    if not isinstance(program, str):
        raise ValueError("El programa debe ser texto.")
    changes = {}
    previous = -1
    for line in program.strip().splitlines():
        match = re.fullmatch(r"([0-9]{2}):([0-9]{2})\s+(generacion|bombeo|parada)(?:\s+(\d+(?:[.,]\d+)?))?", line.strip())
        if not match:
            raise ValueError("Usa una línea HH:MM seguida de bombeo, generacion o parada y un caudal opcional en m³/s.")
        hour, minute, name, discharge = match.groups()
        hour, minute = int(hour), int(minute)
        position = hour * 4 + minute // 15
        if hour >= 24 or minute not in (0, 15, 30, 45) or position <= previous:
            raise ValueError("Usa cambios en orden creciente, separados por múltiplos de 15 min.")
        magnitude = float(discharge.replace(",", ".")) if discharge is not None else None
        if magnitude is not None and (
            (name == "parada" and magnitude != 0) or (name != "parada" and not 0 < magnitude <= 300)
        ):
            raise ValueError("Usa caudal 0 en parada o una magnitud positiva de hasta 300 m³/s en servicio.")
        changes[position] = (MODE_NAMES[name], magnitude)
        previous = position
    if 0 not in changes:
        raise ValueError("El programa debe empezar a las 00:00.")
    return changes


def generation_ramps(changes, reference, rate):
    """Interpolate generation knots. Anchor starts and stops at zero."""
    knots = {}
    previous_mode = "idle"
    last_pump_end = None
    for index, (mode, magnitude) in changes.items():
        if "pumping" in (previous_mode, mode) and "generation" in (previous_mode, mode):
            raise ValueError("Intercala una parada entre bombeo y generación.")
        if previous_mode == "pumping" and mode == "idle":
            last_pump_end = index
        if mode == "generation":
            if previous_mode == "idle" and index:
                if last_pump_end == index - 1:
                    raise ValueError("Reserva un intervalo detenido antes del arranque.")
                knots[index - 1] = 0
            knots[index] = reference if magnitude is None else magnitude
        elif previous_mode == "generation":
            knots[index] = 0
        previous_mode = mode
    if previous_mode == "generation":
        knots[INTERVALS] = knots[max(changes)]

    ramps = {}
    for left, right in zip(knots, list(knots)[1:]):
        if knots[left] == knots[right] == 0:
            continue
        slope = (knots[right] - knots[left]) / (right - left)
        if abs(slope) > rate * 15 + 1e-9:
            raise ValueError("La rampa supera el límite en m³/s por minuto.")
        for index in range(left, right):
            start = knots[left] + slope * (index - left)
            ramps[index] = (start, start + slope)
    return ramps


def service_fraction(q0, q1, volume):
    # Integral of a linear ramp until the reservoir reaches its boundary.
    average = volume / STEP_SECONDS
    if average <= 0:
        return 0.0
    if average >= (q0 + q1) / 2 - 1e-10:
        return 1.0
    end_flow = sqrt(max(0, q0 ** 2 + 2 * (q1 - q0) * average))
    return 2 * average / (q0 + end_flow)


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
        return params.head_m + (volume - upper_initial) * VOLUME_SLOPE

    system = circuit(spec["pump_system"]) if "pump_system" in spec else None
    generation_k = system["resistance"] if system and system["generation_losses"] else 0.
    reference_flow = {
        mode: (TARGET_MW[mode] + params.mechanical_loss_mw) / abs(shaft_mw(sign, params))
        for mode, sign in (("generation", 1), ("pumping", -1))
    }
    profile = spec.get("profile", "steps")
    if profile not in ("steps", "ramps"):
        raise ValueError("Selecciona escalones o rampas.")
    ramps = {}
    if profile == "ramps":
        rate = number(spec, "ramp_rate", 3, .01, 10)
        ramps = generation_ramps(changes, reference_flow["generation"], rate)
        # One conservative ceiling keeps adjacent knots continuous.
        worst = replace(params, head_m=head(upper_max))
        max_flow = (params.base_mva + params.mechanical_loss_mw) / shaft_mw(1, worst)
    turbine_mw = shaft_mw(1, params) / params.head_m
    pump_mw = -shaft_mw(-1, params) / params.head_m
    rows = []
    setting = changes[0]
    for index in range(INTERVALS):
        setting = changes.get(index, setting)
        mode, magnitude = setting
        flow = reference_flow.get(mode, 0.0) if magnitude is None else (
            -magnitude if mode == "pumping" else magnitude
        )
        requested_flow = flow
        unit_limited = False
        coupled = mode == "pumping" and system is not None
        loss_head = 0.
        if coupled:
            if magnitude is not None:
                raise ValueError("Quitá el caudal de las líneas de bombeo para resolver la intersección.")
            space = upper_max - upper
            flow = -intersection(system, head(upper), VOLUME_SLOPE, space, STEP_SECONDS) if space > 0 else 0.
            loss_head = head_loss(system["resistance"], flow)
            last_head = head(upper + min(space, -flow * STEP_SECONDS)) + loss_head
            power = shaft_mw(flow, replace(params, head_m=last_head)) - params.mechanical_loss_mw
            if abs(power) > params.base_mva:
                raise ValueError(f"Intervalo {index}: la intersección exige {abs(power):.2f} MW y supera 125 MW.")
        elif index in ramps:
            mode = "generation"
            left, right = ramps[index]
            requested_flow = (left + right) / 2
            start_flow, end_flow = min(left, max_flow), min(right, max_flow)
            flow = (start_flow + end_flow) / 2
            unit_limited = max(left, right) > max_flow
        elif flow and (magnitude is not None or profile == "ramps"):
            # Explicit setpoints use an active-power ceiling at the larger
            # head attainable in the interval. Legacy references keep their
            # original behavior.
            trial_volume = min(upper_max, max(upper_min, upper - flow * STEP_SECONDS))
            worst_head = max(head(upper), head(trial_volume))
            ceiling = params.base_mva + (params.mechanical_loss_mw if flow > 0 else -params.mechanical_loss_mw)
            per_discharge = abs(shaft_mw(1 if flow > 0 else -1, replace(params, head_m=worst_head)))
            unit_limited = abs(flow) > ceiling / per_discharge
            if unit_limited:
                flow *= ceiling / (per_discharge * abs(flow))
            if flow > 0 and shaft_mw(flow, replace(params, head_m=min(head(upper), head(trial_volume)))) <= params.mechanical_loss_mw:
                raise ValueError("La consigna de generación no cubre las pérdidas mecánicas en este tramo.")
        if index not in ramps:
            start_flow = end_flow = flow
        requested = upper - flow * STEP_SECONDS
        next_upper = min(upper_max, max(upper_min, requested))
        moved = upper - next_upper
        fraction = abs(moved / (flow * STEP_SECONDS)) if flow else 0.0
        if index in ramps:
            fraction = service_fraction(start_flow, end_flow, moved)
            flow = moved / (STEP_SECONDS * fraction) if fraction else 0
        static_head = head((upper + next_upper) / 2)
        stop_flow = start_flow + fraction * (end_flow - start_flow)
        pipe_k = generation_k if mode == "generation" and fraction else 0.
        if pipe_k:
            # For a linear ramp dHnet/dt = -q(S + 2K dq/dt), so extrema are at the ends.
            if min(head(upper) - pipe_k * start_flow ** 2,
                   head(next_upper) - pipe_k * stop_flow ** 2) <= 0:
                raise ValueError(f"Intervalo {index}. Salto neto no positivo en generación. "
                                 "Reducí el caudal o revisá la conducción.")
            # Volume-weighted loss integrates K q³ exactly up to a reservoir cutoff.
            loss_head = (head_loss(pipe_k, start_flow) + head_loss(pipe_k, stop_flow)) / 2
        mean_head = static_head - loss_head if pipe_k else static_head + loss_head
        friction_mwh = WATER_SPECIFIC_WEIGHT * abs(moved) * loss_head / 3.6e9
        active_mw = (
            shaft_mw(flow, replace(params, head_m=mean_head)) - params.mechanical_loss_mw
        ) if flow else 0.0
        if (index in ramps or pipe_k) and fraction and active_mw <= 0:
            raise ValueError("La generación no cubre las pérdidas medias del intervalo.")
        trace = []
        heads = []
        for t in (0, fraction / 2, fraction):
            q = start_flow + t * (end_flow - start_flow) if fraction else 0
            v = upper - STEP_SECONDS * t * (start_flow + q) / 2
            net_head = head(v) - pipe_k * q ** 2 if pipe_k else head(v) + loss_head
            power = shaft_mw(q, replace(params, head_m=net_head)) - params.mechanical_loss_mw if fraction else 0
            trace.append([index / 4 + t / 4, q, power])
            if fraction and (pipe_k or coupled):
                heads.append([index / 4 + t / 4, net_head])
        if fraction < 1 - 1e-9:
            trace.extend([[trace[-1][0], 0, 0], [(index + 1) / 4, 0, 0]])
        rows.append({
            "trajectory": trace,
            "head_trajectory": heads,
            "generation_k": pipe_k,
            "friction_mwh": friction_mwh,
            "last_running_flow_m3s": stop_flow if fraction else 0,
            "start_flow_m3s": start_flow if fraction else 0,
            "end_flow_m3s": end_flow if fraction >= 1 - 1e-9 else 0,
            "hour": index / 4,
            "mode": mode,
            "running_fraction": min(1.0, fraction),
            "limited": abs(requested - next_upper) > 1e-8 or (coupled and not flow),
            "average_mw": active_mw * min(1.0, fraction),
            "requested_flow_m3s": requested_flow,
            "unit_limited": unit_limited,
            "illustrative_pump_setpoint": mode == "pumping" and not coupled,
            "pump_intersection": coupled and bool(fraction),
            "static_mean_head_m": static_head,
            "loss_head_m": loss_head,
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
        "pump_system": system,
        "penstock_check": penstock_check() if system else None,
        "hydraulics": {"slope": VOLUME_SLOPE,
                       "generation": turbine_mw, "pumping": pump_mw,
                       "loss_mw": params.mechanical_loss_mw},
        "final": {"hour": 24, "upper_m3": upper, "lower_m3": total - upper, "head_m": head(upper)},
        "summary": {
            "friction_mwh": sum(row["friction_mwh"] for row in rows),
            "generation_mwh": sum(max(0, row["average_mw"]) for row in rows) / 4,
            "pumping_mwh": -sum(min(0, row["average_mw"]) for row in rows) / 4,
            "limited_intervals": sum(row["limited"] for row in rows),
            "unit_limited_intervals": sum(row["unit_limited"] for row in rows),
            "illustrative_pump_intervals": sum(row["illustrative_pump_setpoint"] for row in rows),
        },
    }


def simulate_interval(spec):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    index = spec.get("interval")
    if type(index) is not int or not 0 <= index < INTERVALS:
        raise ValueError("El intervalo debe estar entre 0 y 95.")
    schedule = spec.get("schedule")
    day = evaluate_schedule(schedule)
    row = day["rows"][index]
    if row["running_fraction"] == 0:
        raise ValueError("La unidad está detenida durante todo el intervalo.")
    electrical = spec.get("electrical", {})
    if not isinstance(electrical, dict):
        raise ValueError("Se requieren parámetros eléctricos en formato JSON.")
    electrical_keys = ("inertia", "grid_x", "machine_x_pu", "avr_gain", "avr_time_s", "inertia_model",
                       "rotor_mass_kg", "rotor_gyration_m", "runner_mass_kg", "runner_gyration_m")
    simulation = {key: electrical[key] for key in electrical_keys if key in electrical}
    for key in ("turbine_efficiency", "pump_efficiency"):
        if key in schedule:
            simulation[key] = schedule[key]
    simulation.update(mode=row["mode"], event="voltage")
    point = row
    if "second" in spec:
        second = spec["second"]
        if type(second) is not int or not 0 <= second < STEP_SECONDS:
            raise ValueError("El segundo debe ser un entero entre 0 y 899.")
        service_time = row["running_fraction"] * STEP_SECONDS
        if second >= service_time:
            raise ValueError("La unidad ya está detenida en ese segundo del intervalo.")
        start = row["start_flow_m3s"]
        q = start + (row["last_running_flow_m3s"] - start) * second / service_time
        if not q:
            raise ValueError("Elegí un segundo con caudal en servicio.")
        static = row["head_m"] - VOLUME_SLOPE * second * (start + q) / 2
        loss = head_loss(row["generation_k"], q) if row["generation_k"] else row["loss_head_m"]
        net_head = static - loss if row["generation_k"] else static + loss
        point = dict(row, running_flow_m3s=q, running_head_m=net_head, loss_head_m=loss)
    result = simulate(simulation, dispatch_point=point)
    if row["generation_k"]:
        result["operation"]["generation_loss_m"] = point["loss_head_m"]
    if row["pump_intersection"]:
        result["operation"]["pump_system"] = day["pump_system"]
    if "second" in spec:
        result["dispatch_second"] = second
    result["dispatch_interval"] = row
    return result
