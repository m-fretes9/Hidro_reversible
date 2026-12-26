"""Reduced-order, fixed-speed pumped-storage unit in a Thévenin grid."""

from dataclasses import dataclass
from math import isfinite, pi

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import root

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
EVENTS = ("flow", "voltage", "frequency")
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
    event = spec.get("event", "voltage")
    if not isinstance(mode, str) or mode not in TARGET_MW or event not in EVENTS:
        raise ValueError("Selecciona un modo y una perturbación válidos.")
    if mode == "condenser" and event == "flow":
        raise ValueError("La compensación síncrona mantiene el caudal nulo.")
    duration = number(spec, "duration", 15, 4, 60)
    event_time = number(spec, "event_time", 2, 0.1, duration - 0.1)
    bounds = {"flow": (-25, 25, 10), "voltage": (-10, 10, -3), "frequency": (-1, 1, -0.15)}
    low, high, default = bounds[event]
    step = number(spec, "step", default, low, high)
    p = Parameters(
        inertia_s=number(spec, "inertia", 3.5, 1.0, 12.0),
        grid_x_pu=number(spec, "grid_x", 0.20, 0.05, 0.45),
        machine_x_pu=number(spec, "machine_x_pu", 0.35, 0.10, 0.65),
        avr_gain=number(spec, "avr_gain", 15.0, 1.0, 30.0),
        avr_time_s=number(spec, "avr_time_s", 0.30, 0.05, 2.0),
        head_m=(dispatch_point["running_head_m"] if dispatch_point is not None
                else number(spec, "head_m", 300.0, 100.0, 600.0)),
        turbine_efficiency=number(spec, "turbine_efficiency", 0.90, 0.50, 1.0),
        pump_efficiency=number(spec, "pump_efficiency", 0.88, 0.50, 1.0),
    )
    prescribed_flow = dispatch_point["running_flow_m3s"] if dispatch_point is not None else None
    delta, bias, flow, error = operating_point(mode, p, flow=prescribed_flow)
    grid_voltage = 1 + step / 100 if event == "voltage" else 1.0
    grid_speed = 1 + step / p.frequency_hz if event == "frequency" else 1.0
    final_flow = flow * (1 + step / 100) if event == "flow" else flow

    def dynamics(_time, state):
        angle, speed, excitation = state
        power, terminal, _ = ports(angle, excitation, grid_voltage, p)
        torque = (shaft_mw(final_flow, p) / p.base_mva - power.real) / speed
        losses = p.mechanical_loss_mw / p.base_mva + p.damping_pu * (speed - grid_speed)
        command = np.clip(
            bias + p.avr_gain * (1 - terminal), p.excitation_min_pu, p.excitation_max_pu
        )
        return (
            2 * pi * p.frequency_hz * (speed - grid_speed),
            (torque - losses) / (2 * p.inertia_s),
            (command - excitation) / p.avr_time_s,
        )

    def synchronism_limit(_time, state):
        return pi - abs(state[0])

    synchronism_limit.terminal = True
    before = np.linspace(0, event_time, max(2, round(event_time * 25)), endpoint=False)
    after = np.linspace(event_time, duration, max(2, round((duration - event_time) * 25) + 1))
    initial = np.array([delta, 1.0, bias])
    solution = solve_ivp(
        dynamics, (event_time, duration), initial, method="RK45", t_eval=after,
        rtol=rtol, atol=atol, max_step=max_step, events=synchronism_limit,
    )
    if not solution.success:
        raise ValueError("Falló la integración numérica; reduce el tamaño de la perturbación.")
    time = np.concatenate((before, solution.t))
    angle, speed, excitation = np.hstack((
        np.repeat(initial[:, None], len(before), axis=1), solution.y,
    ))
    voltage = np.where(time < event_time, 1.0, grid_voltage)
    signed_flow = np.where(time < event_time, flow, final_flow)
    power, terminal, current = ports(angle, excitation, voltage, p)
    apparent = np.abs(power)
    series = {
        "time": time, "active": power.real * p.base_mva, "reactive": power.imag * p.base_mva,
        "speed": speed, "excitation": excitation, "terminal": terminal, "grid_voltage": voltage,
        "angle": np.degrees(angle), "flow": signed_flow, "current": current,
    }
    reference = None
    if solution.status == 0:
        def mismatch(state):
            direction = dynamics(event_time, (state[0], grid_speed, state[1]))
            return direction[1:]

        equilibrium = root(mismatch, [delta, bias])
        eq_angle, eq_excitation = equilibrium.x
        if equilibrium.success and abs(eq_angle) < pi / 2 and np.max(np.abs(mismatch(equilibrium.x))) < 1e-8:
            eq_power, eq_terminal, _ = ports(eq_angle, eq_excitation, grid_voltage, p)
            reference = {
                "active": eq_power.real * p.base_mva,
                "reactive": eq_power.imag * p.base_mva,
                "speed": grid_speed,
                "terminal": eq_terminal,
            }
    return {
        "series": {key: values.tolist() for key, values in series.items()},
        "summary": {
            "initial_active": float(power.real[0] * p.base_mva),
            "initial_reactive": float(power.imag[0] * p.base_mva),
            "voltage_min": float(min(terminal)),
            "speed_max_deviation": float(np.max(np.abs(speed - 1)) * p.frequency_hz),
            "apparent_peak": float(max(apparent) * p.base_mva),
            "max_current": float(max(current)),
            "initial_residual_pu": error,
            "angle_limit_reached": solution.status == 1,
        },
        "event_time": event_time,
        "settling": settling_metrics(series, reference, event_time),
        "operation": diagnostic_series(mode, p, series, shaft_mw),
    }


def compare_modes(spec):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    if spec.get("event", "voltage") not in ("voltage", "frequency"):
        raise ValueError("Para comparar los tres modos, elige tensión o frecuencia de red.")
    modes, errors = {}, {}
    for mode in TARGET_MW:
        try:
            modes[mode] = simulate({**spec, "mode": mode})["settling"]
        except ValueError as error:
            modes[mode] = None
            errors[mode] = str(error)
    if len(errors) == len(modes):
        raise ValueError(next(iter(errors.values())))
    return {"modes": modes, "errors": errors}
