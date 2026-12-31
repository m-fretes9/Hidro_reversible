"""Illustrative pump-only circuit at nominal speed, using Liu Fig. 8 by similarity."""
from math import pi

from scipy.optimize import brentq

from model import number
from operation import RUNNER_DIAMETER_M, SYNCHRONOUS_SPEED_RPM
from pump_reference import PRESSURE_AT_13_DEG

G = 9.80665


def circuit(spec):
    """Darcy coefficient in m/(m³/s)², with a constant illustrative friction factor."""
    if not isinstance(spec, dict):
        raise ValueError("Se requieren los parámetros de la conducción de bombeo.")
    diameter = number(spec, "diameter_m", None, 0.5, 12)
    length = number(spec, "length_m", None, 1, 50000)
    factor = number(spec, "darcy", None, .005, .1)
    area = pi * diameter ** 2 / 4
    resistance = factor * length / (2 * G * diameter * area ** 2)
    tip = pi * RUNNER_DIAMETER_M * SYNCHRONOUS_SPEED_RPM / 60
    flow_scale = pi * RUNNER_DIAMETER_M ** 2 * tip / 4
    curve = [(phi * flow_scale, psi * tip ** 2 / (2 * G)) for phi, psi in PRESSURE_AT_13_DEG]
    return {"resistance": resistance, "curve": curve}


def intersection(system, initial_head, volume_slope, capacity, seconds):
    """Find every crossing, including tangencies and the reservoir clipping corner."""
    resistance = system["resistance"]
    curve = system["curve"]
    crossings = []
    for (left, low), (right, high) in zip(curve, curve[1:]):
        slope = (high - low) / (right - left)

        def residual(q):
            rise = volume_slope * min(q * seconds, capacity) / 2
            return low + slope * (q - left) - initial_head - rise - resistance * q ** 2

        # Split each quadratic at its stationary point on either side of the cap.
        cutoff = capacity / seconds
        splits = [left, right, cutoff]
        for linear in (slope, slope - volume_slope * seconds / 2):
            splits.append(linear / (2 * resistance))
        knots = sorted({q for q in splits if left <= q <= right})
        roots = [q for q in knots if abs(residual(q)) < 1e-9]
        for a, b in zip(knots, knots[1:]):
            if residual(a) * residual(b) < 0:
                roots.append(brentq(residual, a, b))
        for q in sorted(roots):
            if crossings and abs(crossings[-1][0] - q) < 1e-8:
                crossings[-1] = (q, max(slope, crossings[-1][1]))
            else:
                crossings.append((q, slope))
    if not crossings:
        raise ValueError("Sin intersección dentro del dominio de Liu a 13°. Revisá salto y conducción.")
    if len(crossings) > 1:
        raise ValueError("Hay varias intersecciones. La selección de rama requiere datos de estabilidad.")
    q, slope = crossings[0]
    if slope >= 0:
        raise ValueError("Intersección en rama no descendente. Falta un criterio de estabilidad.")
    return q
