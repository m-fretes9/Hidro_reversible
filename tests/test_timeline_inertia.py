import unittest

import numpy as np

from model import simulate


class TimelineTests(unittest.TestCase):
    def test_advancing_keeps_previous_event_and_replays_the_same_history(self):
        events = [{"time": 2, "event": "voltage", "step": -3},
                  {"time": 12, "event": "frequency", "step": -.15}]
        first = simulate({"duration": 10, "timeline": events})
        next_run = simulate({"duration": 20, "timeline": events})
        series = next_run["series"]
        idx = series["time"].index(10)
        for key in ("angle", "speed", "excitation"):
            self.assertAlmostEqual(series[key][idx], first["series"][key][-1], places=5)
        idx = series["time"].index(12)
        self.assertAlmostEqual(series["grid_voltage"][idx], .97)
        self.assertAlmostEqual(series["grid_frequency"][idx], 59.85)
        self.assertLess(abs(series["speed"][idx] - series["speed"][idx - 1]), .001)
        self.assertEqual(next_run["events"][1]["offsets"], {"voltage": -3, "frequency": -.15})
        self.assertIsNotNone(next_run["events"][0]["reference"])

    def test_window_without_dwell_does_not_report_observed_equilibrium(self):
        run = simulate({"duration": 4, "timeline": [{"time": 3.9, "event": "voltage", "step": -3}]})
        self.assertIsNone(run["events"][0]["observed"])
        self.assertIsNotNone(run["events"][0]["reference"])
        self.assertIsNone(run["events"][0]["settling"]["active"]["seconds"])

    def test_independent_inertias_change_physical_response(self):
        mode = {"inertia_model": "physical"}
        baseline = simulate(mode)
        parts = baseline["rotation"]["parts"]
        j_total = sum(part["mass_kg"] * part["gyration_m"] ** 2 for part in parts.values())
        self.assertAlmostEqual(baseline["rotation"]["effective_j_kgm2"], j_total)
        self.assertAlmostEqual((baseline["series"]["hydraulic_torque"][0] -
                                baseline["series"]["electromagnetic_torque"][0]) *
                               baseline["rotation"]["rated_omega_rad_s"], 1e6, places=3)
        for key, value in (("runner_mass_kg", 160_000), ("rotor_mass_kg", 350_000)):
            with self.subTest(key=key):
                result = simulate({**mode, key: value})
                self.assertGreater(result["rotation"]["effective_h_s"], baseline["rotation"]["effective_h_s"])
                self.assertGreater(np.max(np.abs(np.asarray(result["series"]["speed"]) -
                                                baseline["series"]["speed"])), 1e-6)
