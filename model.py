"""Reduced-order, fixed-speed pumped-storage unit in a Thévenin grid."""

from dataclasses import dataclass
from math import isfinite, pi

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import root

from inertia import train_inertia
from operation import diagnostic_series
from settling import settling_metrics


@dataclass(frozen=True)
class Parameters:
    base_mva: float = 125.0
    base_kv: float = 18.0
    frequency_hz: float = 60.0
    head_m: float = 300.0
    turbine_efficiency: float = 0.90
    pump_efficiency: float = 0.88
    inertia_s: float = 3.5
    damping_pu: float = 10.0
    mechanical_loss_mw: float = 1.0
    machine_x_pu: float = 0.35
    grid_x_pu: float = 0.20
    avr_gain: float = 15.0
    avr_time_s: float = 0.30
    excitation_min_pu: float = 0.5
    excitation_max_pu: float = 1.8


TARGET_MW = {"generation": 100.0, "pumping": -120.0, "condenser": -1.0}
EVENT_BOUNDS = {"flow_m3s": (.001, 300, None), "flow": (-25, 25, 10), "voltage": (-10, 10, -3), "frequency": (-1, 1, -0.15)}
WATER_SPECIFIC_WEIGHT = 1000.0 * 9.80665


def shaft_mw(flow, p):
    """Signed shaft power. Positive flow points toward the lower reservoir."""
    factor = p.turbine_efficiency if flow >= 0 else 1 / p.pump_efficiency
    return WATER_SPECIFIC_WEIGHT * p.head_m * flow * factor / 1e6


def ports(delta, excitation, grid_voltage, p):
    internal = excitation * np.exp(1j * delta)
    current = (internal - grid_voltage) / (1j * (p.machine_x_pu + p.grid_x_pu))
    terminal = grid_voltage + 1j * p.grid_x_pu * current
    power = terminal * np.conjugate(current)
    return power, abs(terminal), abs(current)


def operating_point(mode, p, *, flow=None):
    if flow is None:
        target = TARGET_MW[mode] if mode != "condenser" else -p.mechanical_loss_mw
        requested_shaft = target + p.mechanical_loss_mw
        unit_flow = 1.0 if requested_shaft >= 0 else -1.0
        flow = unit_flow * requested_shaft / shaft_mw(unit_flow, p)
    else:
        target = shaft_mw(flow, p) - p.mechanical_loss_mw

    def mismatch(state):
        power, terminal, _ = ports(*state, 1.0, p)
        return (power.real - target / p.base_mva, terminal - 1.0)

    result = root(mismatch, [target / p.base_mva * (p.grid_x_pu + p.machine_x_pu), 1.0])
    error = max(abs(np.asarray(mismatch(result.x))))
    delta, excitation = result.x
    if error > 1e-9 or not result.success or not (
        abs(delta) < pi / 2 and p.excitation_min_pu < excitation < p.excitation_max_pu
    ):
        raise ValueError("No se encontró un punto inicial sincronizado dentro de los límites.")
    return float(delta), float(excitation), flow, float(error)


def number(spec, name, default, low, high):
    value = spec.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f"{name} debe ser un número.")
    if not low <= value <= high or not isfinite(value):
        raise ValueError(f"{name} debe estar entre {low} y {high}.")
    return float(value)


def simulate(spec, *, rtol=1e-6, atol=1e-8, max_step=0.05, dispatch_point=None):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    mode = spec.get("mode", "generation")
    if not isinstance(mode, str) or mode not in TARGET_MW:
        raise ValueError("Selecciona un modo válido.")
    timeline = spec.get("timeline")
    duration = number(spec, "duration", 15, 4 if timeline is None else 1, 60 if timeline is None else 120)
    if timeline is None:
        event_time = number(spec, "event_time", 2, 0.1, duration - 0.1)
        timeline = [{"time": event_time, "event": spec.get("event", "voltage")}]
        if "step" in spec:
            timeline[0]["step"] = spec["step"]
    tau = number(spec, "flow_tau_s", 0, 0, 30)
    if tau and (tau < .05 or mode != "generation"):
        raise ValueError("El retardo del caudal solo admite de 0,05 a 30 s en generación, o cero para desactivarlo.")
    rotation = train_inertia(spec, number(spec, "inertia", 3.5, 1.0, 12.0), Parameters.base_mva, number)
    p = Parameters(
        inertia_s=rotation["effective_h_s"],
        grid_x_pu=number(spec, "grid_x", 0.20, 0.05, 0.45),
        machine_x_pu=number(spec, "machine_x_pu", 0.35, 0.10, 0.65),
        avr_gain=number(spec, "avr_gain", 15.0, 1.0, 30.0),
        avr_time_s=number(spec, "avr_time_s", 0.30, 0.05, 2.0),
        head_m=(dispatch_point["running_head_m"] if dispatch_point is not None
                else number(spec, "head_m", 300.0, 100.0, 600.0)),
        turbine_efficiency=number(spec, "turbine_efficiency", 0.90, 0.50, 1.0),
        pump_efficiency=number(spec, "pump_efficiency", 0.88, 0.50, 1.0),
    )
    events = parse_timeline(timeline, mode, duration, p)
    prescribed_flow = dispatch_point["running_flow_m3s"] if dispatch_point is not None else None
    if dispatch_point is None and "flow_m3s" in spec:
        magnitude = number(spec, "flow_m3s", None, 0.001, 300)
        if mode == "condenser":
            raise ValueError("La compensación trabaja con caudal cero.")
        prescribed_flow = magnitude if mode == "generation" else -magnitude
        active = shaft_mw(prescribed_flow, p) - p.mechanical_loss_mw
        if abs(active) > p.base_mva or (mode == "generation" and active <= 0):
            raise ValueError("Revisa el caudal. La potencia excede la base o no cubre las pérdidas.")
    delta, bias, flow, error = operating_point(mode, p, flow=prescribed_flow)
    initial = np.array([delta, 1.0, bias])
    series, event_results, angle_limit = integrate_timeline(
        p, initial, flow, events, duration, rtol, atol, max_step, tau
    )
    apparent = np.hypot(series["active"], series["reactive"])
    shaft_w = WATER_SPECIFIC_WEIGHT * p.head_m * series["flow"] * np.where(
        series["flow"] >= 0, p.turbine_efficiency, 1 / p.pump_efficiency
    )
    mechanical_speed = rotation["rated_omega_rad_s"] * series["speed"]
    series["hydraulic_torque"] = shaft_w / mechanical_speed
    series["electromagnetic_torque"] = series["active"] * 1e6 / mechanical_speed
    return {
        "series": {key: values.tolist() for key, values in series.items()},
        "summary": {
            "initial_active": float(series["active"][0]),
            "initial_reactive": float(series["reactive"][0]),
            "voltage_min": float(min(series["terminal"])),
            "speed_max_deviation": float(np.max(np.abs(series["speed"] - 1)) * p.frequency_hz),
            "apparent_peak": float(max(apparent)),
            "max_current": float(max(series["current"])),
            "initial_residual_pu": error,
            "angle_limit_reached": angle_limit,
        },
        "flow_tau_s": tau,
        "event_time": event_results[0]["time"] if event_results else None,
        "events": event_results,
        "settling": event_results[-1]["settling"] if event_results else None,
        "rotation": rotation,
        "operation": diagnostic_series(mode, p, series, shaft_mw),
    }


def parse_timeline(timeline, mode, duration, p):
    if not isinstance(timeline, list) or len(timeline) > 32:
        raise ValueError("La línea de tiempo admite hasta 32 perturbaciones.")
    events = {}
    for entry in timeline:
        if not isinstance(entry, dict):
            raise ValueError("Cada perturbación debe incluir instante, variable y desvío.")
        variable = entry.get("event")
        if not isinstance(variable, str) or variable not in EVENT_BOUNDS:
            raise ValueError("Selecciona una variable de perturbación válida.")
        if mode == "condenser" and variable == "flow":
            raise ValueError("La compensación síncrona mantiene el caudal nulo.")
        at = number(entry, "time", None, 0.1, 120)
        low, high, default = EVENT_BOUNDS[variable]
        value = number(entry, "step", default, low, high)
        changes = events.setdefault(at, {})
        if variable == "flow_m3s":
            if mode != "generation":
                raise ValueError("La consigna en m³/s por evento solo está disponible en generación.")
            if not 0 < shaft_mw(value, p) - p.mechanical_loss_mw <= p.base_mva:
                raise ValueError("La consigna debe cubrir las pérdidas sin superar 125 MW.")
        if variable in changes or (variable in ("flow", "flow_m3s") and
                                   ("flow" in changes or "flow_m3s" in changes)):
            raise ValueError("Solo se admite un cambio por variable e instante.")
        changes[variable] = value
    return [(at, changes) for at, changes in sorted(events.items()) if at <= duration]


def integrate_timeline(p, initial, initial_flow, events, duration, rtol, atol, max_step, tau):
    def measurements(time, states, voltage, flow, grid_speed, target):
        angle, speed, excitation = states
        power, terminal, current = ports(angle, excitation, voltage, p)
        return {
            "time": time, "active": power.real * p.base_mva, "reactive": power.imag * p.base_mva,
            "speed": speed, "excitation": excitation, "terminal": terminal,
            "grid_voltage": np.full(time.size, voltage),
            "grid_frequency": np.full(time.size, grid_speed * p.frequency_hz),
            "angle": np.degrees(angle), "flow": np.broadcast_to(flow, time.shape),
            "requested_flow": np.full(time.size, target), "current": current,
        }

    def synchronism_limit(_time, state):
        return pi - abs(state[0])

    synchronism_limit.terminal = True
    first_time = events[0][0] if events else duration
    before = np.linspace(0, first_time, max(2, round(first_time * 25)) + int(not events), endpoint=not events)
    blocks = [measurements(before, np.repeat(initial[:, None], before.size, axis=1), 1, initial_flow, 1, initial_flow)]
    state = initial
    offsets, event_results = {}, []
    angle_limit = False

    for index, (start, changes) in enumerate(events):
        end = events[index + 1][0] if index + 1 < len(events) else duration
        previous = blocks[-1]
        if "flow_m3s" in changes:
            offsets.pop("flow", None)
        if "flow" in changes:
            offsets.pop("flow_m3s", None)
        offsets.update(changes)
        voltage = 1 + offsets.get("voltage", 0) / 100
        grid_speed = 1 + offsets.get("frequency", 0) / p.frequency_hz
        target = offsets.get("flow_m3s", initial_flow * (1 + offsets.get("flow", 0) / 100))
        incoming = previous["flow"][-1]

        def flow_at(t):
            if not tau:
                return target
            # Exact first-order response, including an interrupted change of target.
            return target + (incoming - target) * np.exp(-(t - start) / tau)

        def dynamics(t, x):
            shaft = shaft_mw(flow_at(t), p) / p.base_mva
            angle, speed, excitation = x
            power, terminal, _ = ports(angle, excitation, voltage, p)
            hydraulic_torque = shaft / speed
            electromagnetic_torque = power.real / speed
            losses = p.mechanical_loss_mw / p.base_mva + p.damping_pu * (speed - grid_speed)
            command = np.clip(initial[2] + p.avr_gain * (1 - terminal),
                              p.excitation_min_pu, p.excitation_max_pu)
            return (2 * pi * p.frequency_hz * (speed - grid_speed),
                    (hydraulic_torque - electromagnetic_torque - losses) / (2 * p.inertia_s),
                    (command - excitation) / p.avr_time_s)

        if end > start:
            samples = np.linspace(start, end, max(2, round((end - start) * 25) + 1))
            solution = solve_ivp(dynamics, (start, end), state, method="RK45", t_eval=samples,
                                 rtol=rtol, atol=atol, max_step=max_step, events=synchronism_limit)
            if not solution.success:
                raise ValueError("Falló la integración numérica; reduce la perturbación.")
            angle_limit = solution.status == 1
            time, states = solution.t, solution.y
            if angle_limit and solution.t_events[0][-1] > time[-1]:
                time = np.append(time, solution.t_events[0][-1])
                states = np.column_stack((states, solution.y_events[0][-1]))
        else:
            time, states = np.array([start]), state[:, None]

        block = measurements(time, states, voltage, flow_at(time), grid_speed, target)
        state = states[:, -1]
        reference, observed, metrics = None, None, None
        if not angle_limit:
            def mismatch(pair):
                return dynamics(np.inf, (pair[0], grid_speed, pair[1]))[1:]

            eq = root(mismatch, state[[0, 2]])
            eq_angle, eq_excitation = eq.x
            if eq.success and abs(eq_angle) < pi / 2 and np.max(np.abs(mismatch(eq.x))) < 1e-8:
                power, terminal, _ = ports(eq_angle, eq_excitation, voltage, p)
                reference = {"active": float(power.real * p.base_mva), "reactive": float(power.imag * p.base_mva),
                             "speed": grid_speed, "terminal": float(terminal),
                             "flow": target, "excitation": float(eq_excitation)}
                joined = {key: np.append(previous[key][-1], block[key]) for key in block}
                joined["time"][0] = np.nextafter(start, -np.inf)
                metrics = settling_metrics(joined, reference, start)
                if all(item["seconds"] is not None for item in metrics.values()):
                    observed = {key: float(block[key][-1]) for key in reference}
        event_results.append({"time": start, "changes": changes, "offsets": offsets.copy(),
                              "reference": reference, "observed": observed, "settling": metrics})
        if blocks[-1]["time"][-1] == start:
            blocks[-1] = {key: values[:-1] for key, values in previous.items()}
        blocks.append(block)
        if angle_limit:
            break
    series = {key: np.concatenate([block[key] for block in blocks]) for key in blocks[0]}
    return series, event_results, angle_limit


def compare_modes(spec):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    if spec.get("event", "voltage") not in ("voltage", "frequency"):
        raise ValueError("Para comparar los tres modos, elige tensión o frecuencia de red.")
    common = {k: v for k, v in spec.items() if k != "flow_m3s"}
    modes, errors = {}, {}
    for mode in TARGET_MW:
        try:
            modes[mode] = simulate({**common, "mode": mode})["settling"]
        except ValueError as error:
            modes[mode] = None
            errors[mode] = str(error)
    if len(errors) == len(modes):
        raise ValueError(next(iter(errors.values())))
    return {"modes": modes, "errors": errors}
