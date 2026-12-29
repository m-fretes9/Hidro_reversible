"""Physical rotor and runner inertia on the rigid common shaft."""

from math import pi

from operation import SYNCHRONOUS_SPEED_RPM


def train_inertia(spec, inertia_s, base_mva, number):
    omega = SYNCHRONOUS_SPEED_RPM * 2 * pi / 60
    inputs = (("rotor", 280_000, 1.62), ("runner", 125_000, 1.10))
    parts = {}
    for name, mass_default, radius_default in inputs:
        mass = number(spec, f"{name}_mass_kg", mass_default, 100, 1_000_000)
        radius = number(spec, f"{name}_gyration_m", radius_default, .1, 6)
        parts[name] = {"mass_kg": mass, "gyration_m": radius, "j_kgm2": mass * radius ** 2}
    j_total = sum(part["j_kgm2"] for part in parts.values())
    physical_h = j_total * omega ** 2 / (2 * base_mva * 1e6)
    representation = spec.get("inertia_model", "equivalent")
    if representation not in ("equivalent", "physical"):
        raise ValueError("Selecciona inercia equivalente o masas y radios.")
    h = physical_h if representation == "physical" else inertia_s
    if not 1 <= h <= 12:
        raise ValueError("La inercia resultante debe quedar entre 1 y 12 s para este modelo.")
    return {
        "model": representation,
        "effective_h_s": h,
        "effective_j_kgm2": 2 * h * base_mva * 1e6 / omega ** 2,
        "rated_omega_rad_s": omega,
        "parts": parts,
    }
