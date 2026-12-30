"""Rigid-shaft manoeuvres in SI units, outside the synchronised phasor model."""
from math import pi

from inertia import train_inertia
from model import Parameters, number, shaft_mw, TARGET_MW

DIRECTION = {"generacion": 1, "bombeo": -1, "parada": 0}
STEP = 0.2
MAX_TIME = 3600


def maneuver(spec):
    if not isinstance(spec, dict):
        raise ValueError("Se requiere un objeto JSON.")
    duration = number(spec, "duration", 180, 1, MAX_TIME)
    commands = spec.get("commands")
    if not isinstance(commands, list) or not 1 <= len(commands) <= 32:
        raise ValueError("Introduce entre 1 y 32 órdenes.")
    p = Parameters(head_m=number(spec, "head_m", 300, 100, 600),
                   turbine_efficiency=number(spec, "turbine_efficiency", .90, .5, 1),
                   pump_efficiency=number(spec, "pump_efficiency", .88, .5, 1))
    rotation = train_inertia(spec, number(spec, "inertia", 3.5, 1, 12), p.base_mva, number)
    inertia = rotation["effective_j_kgm2"]
    rated = rotation["rated_omega_rad_s"]
    loss = p.mechanical_loss_mw * 1e6 / rated
    turbine_gain = shaft_mw(1, p) * 1e6 / rated
    pump_gain = -shaft_mw(-1, p) * 1e6 / rated
    pilot = loss / turbine_gain

    def requested(direction, command):
        if not direction:
            if "flow_m3s" in command:
                raise ValueError("Omite la consigna en parada.")
            return 0
        mode = "generation" if direction > 0 else "pumping"
        reference = (TARGET_MW[mode] + p.mechanical_loss_mw) / abs(shaft_mw(direction, p))
        q = direction * number(command, "flow_m3s", abs(reference), .001, 300)
        power = shaft_mw(q, p) - p.mechanical_loss_mw
        if abs(power) > p.base_mva or power * direction <= 0:
            raise ValueError("Caudal incompatible con el límite de potencia activa.")
        return q

    phases, events = [], []
    now, direction, flow = 0., 0, 0.
    previous = -1

    def phase(label, length, end_flow, end_speed, kind="grid"):
        nonlocal now, flow, speed
        if length > 0:
            phases.append((now, length, label, kind, flow, end_flow, speed, end_speed))
            now += length
        flow, speed = end_flow, end_speed

    speed = 0.
    for command in commands:
        if not isinstance(command, dict) or not isinstance(command.get("mode"), str) or command["mode"] not in DIRECTION:
            raise ValueError("Usa generacion, bombeo o parada.")
        at = number(command, "time", None, 0, MAX_TIME)
        target = DIRECTION[command["mode"]]
        goal = requested(target, command)
        if at <= previous or at < now - 1e-8:
            raise ValueError(f"Orden a {at:g} s incompatible. Espera hasta {now:.2f} s y usa tiempos crecientes.")
        if target == direction and goal == flow:
            raise ValueError("La orden repite el estado actual.")
        previous = at
        phase("En servicio" if direction else "Reposo", at - now, flow, speed)
        if direction and target != direction:
            phase("Descarga", 15, pilot if direction > 0 else 0, speed)
            phase("Desconexión y frenado", inertia * rated / 600_000, 0, 0, "brake")
            phase("Reposo", 5, 0, 0)
        if target and target != direction:
            turbine = target > 0
            drive = 1_600_000 if turbine else 400_000
            phase("Arranque hidráulico" if turbine else "Arranque por convertidor",
                  1.5 * inertia * rated / drive, pilot if turbine else 0,
                  target * rated, "water" if turbine else "converter")
            phase("Sincronización", 3, flow, speed, "sync")
            if not turbine:
                phase("Llenado", 10, 0, speed)
        if target:
            phase("Admisión" if target != direction else "Cambio de consigna", 17, goal, speed)
        direction = target
        events.append({"time": at, "mode": command["mode"], "ready": now,
                       "flow": goal, "rpm": target * rated * 30 / pi,
                       "power": shaft_mw(goal, p) - p.mechanical_loss_mw if target else 0})
    phase("En servicio" if direction else "Reposo", max(0, duration - now) + STEP, flow, speed)
    # Evaluate analytic states on the sampling grid and include every switch.
    times = {i * STEP for i in range(int(duration / STEP) + 1)}
    times.update(segment[0] for segment in phases if segment[0] <= duration)
    times.add(duration)
    samples = []
    index = 0
    for time in sorted(times):
        while index + 1 < len(phases) and phases[index + 1][0] <= time:
            index += 1
        start, length, label, kind, q0, q1, w0, w1 = phases[index]
        z = (time - start) / length
        omega = w0 + (w1 - w0) * z
        net = inertia * (w1 - w0) / length
        q = q0 + (q1 - q0) * z
        if kind in ("water", "converter"):
            omega = w1 * z ** 2 * (3 - 2 * z)
            net = inertia * w1 * 6 * z * (1 - z) / length
            if kind == "water":
                q = (net + loss * omega / rated) / turbine_gain
        drag = loss * omega / rated
        hydraulic = q * (turbine_gain if q >= 0 else -pump_gain)
        brake = net - hydraulic + drag if kind == "brake" else 0.
        electric = 0. if kind in ("brake", "water") else net - hydraulic + drag
        samples.append(dict(time=time, phase=label, rpm=omega * 30 / pi, flow=q,
                            hydraulic=hydraulic, electric=electric, brake=brake, drag=drag,
                            net=net, active=-electric * omega / 1e6, kinetic=inertia * omega ** 2 / 2e6))
    for i, event in enumerate(events):
        end = min(duration, events[i+1]["time"] if i+1 < len(events) else duration)
        # A trailing two-second window on the measured output, before the next order.
        window = [s for s in samples if end - 2 - STEP <= s["time"] < end]
        event["observed"] = end >= event["ready"] + 2 and bool(window) and all(
            abs(s["rpm"] - event["rpm"]) <= .3 and abs(s["flow"] - event["flow"]) <= .1
            and abs(s["active"] - event["power"]) <= .25 for s in window if s["time"] >= end - 2)
    return {"samples": samples, "rotation": rotation,
            "events": [event for event in events if event["time"] <= duration]}
