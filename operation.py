"""Operating-point diagnostics for the reduced-order simulator."""

from math import sqrt

from pump_reference import pump_diagnostics

# Iliev et al. (2019), Table 1 and Fig. 7b. Unlabelled contour coordinates
# are approximate manual readings of the published figure.
RPT_BOUNDS = ((0.17, 0.27), (0.06, 0.17))
RPT_BEP = (0.221, 0.138)
RPT_CONTOURS = (
    ((0.218, 0.139), (0.221, 0.141), (0.226, 0.140), (0.229, 0.137),
     (0.229, 0.132), (0.226, 0.126), (0.222, 0.126), (0.219, 0.130),
     (0.217, 0.135), (0.218, 0.139)),
    ((0.214, 0.143), (0.219, 0.147), (0.227, 0.147), (0.235, 0.144),
     (0.239, 0.137), (0.237, 0.132), (0.231, 0.125), (0.224, 0.120),
     (0.217, 0.121), (0.213, 0.128), (0.211, 0.136), (0.214, 0.143)),
    ((0.201, 0.149), (0.211, 0.154), (0.231, 0.155), (0.240, 0.153),
     (0.245, 0.147), (0.246, 0.140), (0.243, 0.132), (0.233, 0.121),
     (0.224, 0.114), (0.215, 0.111), (0.207, 0.113), (0.202, 0.121), (0.201, 0.149)),
    ((0.197, 0.156), (0.204, 0.164), (0.216, 0.167), (0.239, 0.165),
     (0.249, 0.161), (0.252, 0.153), (0.251, 0.145), (0.246, 0.134),
     (0.238, 0.125), (0.226, 0.116), (0.211, 0.103), (0.202, 0.101),
     (0.195, 0.108), (0.193, 0.128), (0.197, 0.156)),
    ((0.190, 0.115), (0.191, 0.097), (0.195, 0.085), (0.202, 0.081),
     (0.212, 0.083), (0.222, 0.090), (0.237, 0.101), (0.253, 0.113), (0.260, 0.120)),
)
RUNNER_DIAMETER_M = 2.32  # Illustrative prototype runner
SYNCHRONOUS_SPEED_RPM = 300.0  # Illustrative 24-pole machine at 60 Hz


def armature_limit_mva(base_mva, terminal_pu):
    """Apparent power at rated stator current and the sampled terminal voltage."""
    return base_mva * terminal_pu


def diagnostic_series(mode, p, series, shaft_mw):
    flow = series["flow"]
    speed = series["speed"]
    velocity_scale = sqrt(9.80665 * p.head_m)
    speed_factor = speed * (SYNCHRONOUS_SPEED_RPM / 60 * RUNNER_DIAMETER_M / velocity_scale)
    flow_factor = flow / (RUNNER_DIAMETER_M ** 2 * velocity_scale)
    n_range, q_range = RPT_BOUNDS
    in_bounds = (
        (n_range[0] <= speed_factor) & (speed_factor <= n_range[1])
        & (q_range[0] <= flow_factor) & (flow_factor <= q_range[1])
    ) if mode == "generation" else None

    # At the sampled shaft-power magnitude and constant efficiency, H|Q| is
    # constant. A sampled curve can be scaled from these point-wise products.
    return {
        "mode": mode,
        "head_m": p.head_m,
        "armature_limit_mva": armature_limit_mva(p.base_mva, series["terminal"]).tolist(),
        "shaft_mw": [shaft_mw(value, p) for value in flow],
        "pump_reference": pump_diagnostics(
            flow, speed, p.head_m, RUNNER_DIAMETER_M, SYNCHRONOUS_SPEED_RPM
        ) if mode == "pumping" else None,
        "hill": {
            "speed_factor": speed_factor.tolist(),
            "flow_factor": flow_factor.tolist(),
            "within_test_ranges": in_bounds.tolist() if in_bounds is not None else None,
            "reference": {
                "bounds": RPT_BOUNDS,
                "bep": RPT_BEP,
                "efficiency_bep": 0.896,
                "contours": RPT_CONTOURS,
                "diameter_m": RUNNER_DIAMETER_M,
                "speed_rpm": SYNCHRONOUS_SPEED_RPM,
            },
        },
    }
