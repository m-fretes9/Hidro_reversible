"""Flow commands on the fixed-speed generation timeline."""
import math
import unittest

import numpy as np

from model import simulate


def command(t, q):
    return {"time": t, "event": "flow_m3s", "step": q}


class BlockFlowTests(unittest.TestCase):
    def test_change_at_join_preserves_history_and_states(self):
        voltage = {"time": 2, "event": "voltage", "step": -3}
        first = simulate({"duration": 10, "flow_m3s": 18, "timeline": [voltage]})
        for tau in (0, 2):
            second = simulate({"duration": 20, "flow_m3s": 18, "flow_tau_s": tau,
                               "timeline": [voltage, command(10, 22)]})
            series = second["series"]
            edge = series["time"].index(10)
            for key in ("angle", "speed", "excitation", "active", "reactive", "time"):
                np.testing.assert_allclose(series[key][:edge + 1], first["series"][key], atol=1e-9)
            self.assertEqual(set(series["flow"][:edge]), {18})
            self.assertEqual(series["requested_flow"][edge], 22)
            self.assertEqual(series["flow"][edge], 18 if tau else 22)
            self.assertEqual(series["grid_voltage"][-1], .97)
            self.assertEqual(second["events"][-1]["reference"]["flow"], 22)

    def test_first_command_preserves_previous_sampling_grid(self):
        first = simulate({"duration": 10, "timeline": []})
        second = simulate({"duration": 20, "timeline": [command(10, 22)]})
        end = len(first["series"]["time"])
        np.testing.assert_allclose(first["series"]["time"], second["series"]["time"][:end])
        np.testing.assert_allclose(first["series"]["active"], second["series"]["active"][:end])

    def test_time_constant_and_electrical_disturbance(self):
        spec = {"flow_m3s": 18, "flow_tau_s": 2, "duration": 20,
                "timeline": [command(10, 22), {"time": 12, "event": "frequency", "step": -.15}]}
        result = simulate(spec)
        s = result["series"]
        for t in (10, 11, 12, 15, 20):
            i = s["time"].index(t)
            q = 22 - 4 * math.exp(-(t - 10) / 2)
            self.assertAlmostEqual(s["flow"][i], q)
            self.assertAlmostEqual(result["operation"]["shaft_mw"][i], .00980665 * 300 * .9 * q)
        self.assertIsNone(result["events"][0]["observed"])
        self.assertEqual(result["events"][1]["reference"]["flow"], 22)
        fine = simulate(spec, max_step=.01, rtol=1e-9, atol=1e-11)
        np.testing.assert_allclose(s["active"], fine["series"]["active"], atol=.003)

    def test_overlapping_commands_and_return_to_initial_basis(self):
        events = [command(1, 22), command(2, 21), {"time": 3, "event": "flow", "step": -10}]
        result = simulate({"flow_m3s": 20, "flow_tau_s": 1, "timeline": events})
        s = result["series"]
        q2 = 22 - 2 / math.e
        self.assertAlmostEqual(s["flow"][s["time"].index(2)], q2)
        self.assertAlmostEqual(s["flow"][s["time"].index(3)], 21 + (q2 - 21) / math.e)
        self.assertEqual(s["requested_flow"][-1], 18)
        self.assertEqual(result["events"][-1]["offsets"], {"flow": -10})
        self.assertIsNotNone(result["events"][-1]["observed"])

    def test_future_commands_and_unobserved_short_window(self):
        spec = {"flow_m3s": 18, "flow_tau_s": 2, "timeline": [command(10, 22)]}
        self.assertEqual(simulate(dict(spec, duration=8))["events"], [])
        event = simulate(dict(spec, duration=10))["events"][0]
        self.assertIsNone(event["observed"])
        self.assertEqual(event["reference"]["flow"], 22)

    def test_constraints(self):
        for mode in ("pumping", "condenser"):
            with self.assertRaises(ValueError):
                simulate({"mode": mode, "timeline": [command(5, 10)]})
            with self.assertRaises(ValueError):
                simulate({"mode": mode, "flow_tau_s": 2})
        for q in (0, .01, -2, 65, True, None):
            with self.assertRaises(ValueError):
                simulate({"timeline": [command(1, q)]})
        for tau in (True, -.1, .01, 31):
            with self.assertRaises(ValueError):
                simulate({"flow_tau_s": tau})
        for events in ([command(2, 18), {"time": 2, "event": "flow", "step": 1}],
                       [{"time": 2, "event": "flow"}, command(2, 18)]):
            with self.assertRaises(ValueError):
                simulate({"timeline": events})
