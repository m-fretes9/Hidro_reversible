import unittest

import numpy as np

from model import compare_modes, simulate
from settling import settling_metrics


class SettlingTests(unittest.TestCase):
    def test_reentry_after_a_late_exit_sets_the_time(self):
        series = {"time": np.arange(6), "active": [0, 10, 10, 9, 10, 10]}
        reference = {"active": 10, "reactive": 0, "speed": 1, "terminal": 1}
        for key in ("reactive", "speed", "terminal"):
            series[key] = np.full(6, reference[key])
        metrics = settling_metrics(series, reference, event_time=1)
        self.assertEqual(metrics["active"]["seconds"], 3)
        self.assertEqual(metrics["speed"]["seconds"], 0)

    def test_last_sample_in_band_is_insufficient(self):
        series = {"time": np.arange(4), "active": [0, 8, 9, 10]}
        reference = {"active": 10, "reactive": 0, "speed": 1, "terminal": 1}
        for key in ("reactive", "speed", "terminal"):
            series[key] = np.full(4, reference[key])
        self.assertIsNone(settling_metrics(series, reference, 1)["active"]["seconds"])
        self.assertIsNone(settling_metrics(series, None, 1))

    def test_frequency_target_is_the_new_synchronous_speed(self):
        run = simulate({"event": "frequency", "step": -0.3})
        self.assertAlmostEqual(run["settling"]["speed"]["target"], 1 - 0.3 / 60)
        self.assertIsNotNone(run["settling"]["speed"]["seconds"])

    def test_comparison_uses_all_three_modes_and_requires_common_event(self):
        modes = compare_modes({"event": "voltage", "step": -3})["modes"]
        self.assertEqual(set(modes), {"generation", "pumping", "condenser"})
        self.assertGreater(modes["pumping"]["terminal"]["seconds"], modes["generation"]["terminal"]["seconds"])
        self.assertIsNone(compare_modes({"event": "voltage", "duration": 4})["modes"]["pumping"]["active"]["seconds"])
        with self.assertRaises(ValueError):
            compare_modes({"event": "flow"})
