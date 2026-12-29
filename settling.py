"""Finite-window settling metrics relative to a separately solved equilibrium."""

import numpy as np

# Floors are reporting tolerances for this study, not equipment criteria.
FLOORS = {"active": 0.125, "reactive": 0.125, "speed": 0.00001, "terminal": 0.0001,
          "flow": 0.001, "excitation": 0.0001}
FRACTION = 0.02
MIN_DWELL_SECONDS = 1.0


def settling_metrics(series, reference, event_time):
    if reference is None:
        return None
    elapsed = np.asarray(series["time"])
    after = elapsed >= event_time
    post = elapsed[after] - event_time
    metrics = {}
    for key, floor in FLOORS.items():
        if key not in reference:
            continue
        values = np.asarray(series[key])
        target = float(reference[key])
        band = max(floor, FRACTION * abs(target - values[0]))
        outside = np.flatnonzero(abs(values[after] - target) > band)
        index = int(outside[-1]) + 1 if outside.size else 0
        settled = index < post.size and post[-1] - post[index] >= MIN_DWELL_SECONDS
        metrics[key] = {
            "seconds": float(post[index]) if settled else None,
            "target": target,
            "band": float(band),
        }
    return metrics
