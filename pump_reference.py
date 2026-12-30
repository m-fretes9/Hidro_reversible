"""Reference slices for Liu et al. (2018), Fig. 8, runner B."""

from math import pi

# Coordinates read manually from the axes; see docs/modelo.md.
PRESSURE_AT_13_DEG = (
    (0.147, 5.16), (0.165, 5.11), (0.177, 5.09), (0.186, 5.14),
    (0.194, 5.12), (0.209, 5.08), (0.224, 5.04), (0.240, 4.95),
    (0.260, 4.80), (0.270, 4.71), (0.282, 4.62), (0.296, 4.51),
    (0.307, 4.41), (0.321, 4.29), (0.337, 4.14),
)
RELATIVE_EFFICIENCY_AT_16_DEG = (
    (0.148, 84.2), (0.165, 87.6), (0.180, 90.1), (0.187, 93.1),
    (0.194, 94.0), (0.209, 96.1), (0.222, 97.6), (0.236, 99.2),
    (0.249, 99.6), (0.261, 99.8), (0.283, 100.0), (0.296, 100.0),
    (0.307, 99.7), (0.321, 99.4), (0.337, 99.1),
)


def interpolate_slice(points, flow_coefficient):
    """Linear interpolation within one published slice."""
    for (left, low), (right, high) in zip(points, points[1:]):
        if left <= flow_coefficient <= right:
            return low + (high - low) * (flow_coefficient - left) / (right - left)
    return None


def runner_b_replica():
    """Re-read Fig. 8 at 1571 x 2223 px. Exclude test markers from the fit."""
    training = [(115, 51), (152, 68), (177, 75), (211, 66), (242, 78),
                (263, 83), (278, 94), (306, 119), (329, 146), (349, 169),
                (369, 197), (421, 261), (445, 294), (507, 381)]
    held_out = [(196, 58), (298, 111), (394, 226), (473, 332)]

    def coordinates(x, y):
        return .15 + (x - 121) * .2 / 412, 4 + (424 - y) * 1.2 / 385

    curve = [coordinates(*point) for point in training]
    checks = []
    for point in held_out:
        phi, psi = coordinates(*point)
        prediction = interpolate_slice(curve, phi)
        checks.append({"phi": phi, "psi": psi, "prediction": prediction,
                       "error_pct": 100 * (prediction / psi - 1)})
    return {"curve": curve, "checks": checks, "phi_tolerance": 2 * .2 / 412,
            "psi_tolerance": 2 * 1.2 / 385}


def pump_diagnostics(flow, speed, head_m, diameter_m, synchronous_rpm):
    area = pi * diameter_m ** 2 / 4
    coefficients, pressures, reference_pressures, reference_efficiencies = [], [], [], []
    for discharge, rotor_pu in zip(flow, speed):
        velocity = pi * diameter_m * synchronous_rpm / 60 * rotor_pu
        phi = float(abs(discharge) / (area * velocity)) if velocity > 0 else None
        psi = float(2 * 9.80665 * head_m / velocity ** 2) if velocity > 0 else None
        coefficients.append(phi)
        pressures.append(psi)
        reference_pressures.append(interpolate_slice(PRESSURE_AT_13_DEG, phi) if phi is not None else None)
        reference_efficiencies.append(
            interpolate_slice(RELATIVE_EFFICIENCY_AT_16_DEG, phi) if phi is not None else None
        )

    return {
        "replica": runner_b_replica(),
        "flow_coefficient": coefficients,
        "pressure_coefficient": pressures,
        "reference_pressure": reference_pressures,
        "reference_efficiency_pct": reference_efficiencies,
        "pressure_points": PRESSURE_AT_13_DEG,
        "efficiency_points": RELATIVE_EFFICIENCY_AT_16_DEG,
    }
