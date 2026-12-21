import unittest

import numpy as np

from model import simulate


class SimulationTests(unittest.TestCase):
    def test_unperturbed_modes_are_stationary_and_within_rating(self):
        for mode, target in (("generation", 100), ("pumping", -120), ("condenser", -1)):
            with self.subTest(mode=mode):
                result = simulate({"mode": mode, "step": 0})
                series, summary = result["series"], result["summary"]
                np.testing.assert_allclose(series["active"], target, atol=1e-8)
                np.testing.assert_allclose(series["speed"], 1, atol=1e-9)
                np.testing.assert_allclose(series["terminal"], 1, atol=1e-9)
                self.assertLess(summary["initial_residual_pu"], 1e-9)
                self.assertLessEqual(summary["apparent_peak"], 125)
                self.assertEqual(np.sign(series["flow"][0]), (target > 0) - (mode == "pumping"))

    def test_voltage_drop_increases_condenser_reactive_output(self):
        result = simulate({"mode": "condenser", "event": "voltage", "step": -3})
        reactive = result["series"]["reactive"]
        self.assertGreater(reactive[-1], reactive[0] + 5)
        self.assertLess(result["summary"]["voltage_min"], 1)
        self.assertEqual(set(result["series"]["flow"]), {0})

    def test_flow_step_changes_active_power_in_each_direction(self):
        for mode, direction in (("generation", 1), ("pumping", -1)):
            with self.subTest(mode=mode):
                series = simulate({"mode": mode, "event": "flow", "step": 5})["series"]
                self.assertGreater(direction * (series["active"][-1] - series["active"][0]), 4)

    def test_default_scenarios_match_solver_refinement(self):
        for mode in ("generation", "pumping", "condenser"):
            events = ("voltage", "frequency") if mode == "condenser" else ("flow", "voltage", "frequency")
            for event in events:
                with self.subTest(mode=mode, event=event):
                    spec = {"mode": mode, "event": event}
                    baseline = simulate(spec)["series"]
                    refined = simulate(spec, rtol=1e-8, atol=1e-10, max_step=0.01)["series"]
                    for signal, scale in (("active", 125), ("reactive", 125), ("speed", 1),
                                          ("terminal", 1), ("excitation", 1), ("angle", 180)):
                        difference = np.max(np.abs(np.asarray(baseline[signal]) - refined[signal]))
                        self.assertLess(difference / scale, 0.01)

    def test_invalid_cases_are_rejected(self):
        for spec in ({"mode": "condenser", "event": "flow"}, {"duration": 3},
                     {"event_time": 16}, {"step": float("nan")}, {"inertia": "fast"}):
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError):
                    simulate(spec)
