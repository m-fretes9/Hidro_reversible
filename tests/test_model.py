import unittest

import numpy as np

from model import simulate
from operation import armature_limit_mva
from pump_reference import PRESSURE_AT_13_DEG, interpolate_slice


class SimulationTests(unittest.TestCase):
    def test_pump_reference_interpolates_only_inside_each_slice(self):
        self.assertAlmostEqual(interpolate_slice(PRESSURE_AT_13_DEG, 0.157), 5.1322222222)
        self.assertEqual(interpolate_slice(PRESSURE_AT_13_DEG, 0.337), 4.14)
        self.assertIsNone(interpolate_slice(PRESSURE_AT_13_DEG, 0.34))
        self.assertIsNone(interpolate_slice(PRESSURE_AT_13_DEG, 0.14))

    def test_pump_view_uses_sample_flow_and_speed_without_changing_initial_power(self):
        base = simulate({"mode": "pumping", "event": "flow", "step": 10})
        pump = base["operation"]["pump_reference"]
        flow = base["series"]["flow"]
        self.assertAlmostEqual(pump["flow_coefficient"][0], 0.231054, places=5)
        self.assertAlmostEqual(pump["pressure_coefficient"][0], 4.430535, places=5)
        self.assertAlmostEqual(pump["flow_coefficient"][-1] / pump["flow_coefficient"][0],
                               abs(flow[-1] / flow[0]) / base["series"]["speed"][-1])
        self.assertAlmostEqual(base["summary"]["initial_active"], -120)
        self.assertIsNone(simulate({})["operation"]["pump_reference"])
        outside = simulate({"mode": "pumping", "head_m": 100})["operation"]["pump_reference"]
        self.assertIsNone(outside["reference_pressure"][0])
        self.assertIsNone(outside["reference_efficiency_pct"][0])

    def test_armature_circle_against_published_103_mva_example(self):
        # SynGenLib: the tabulated rated-power case is armature-limited;
        # the part-load case is asymmetric and narrower than this circle.
        radius = armature_limit_mva(103.0, 1.0)
        rated_q = np.sqrt(radius ** 2 - 92.70 ** 2)
        self.assertAlmostEqual(rated_q, 44.90, places=2)
        part_load_q = np.sqrt(radius ** 2 - 69.53 ** 2)
        self.assertGreater(part_load_q, max(63.73, 57.56))

    def test_operation_uses_the_selected_scenario_samples(self):
        result = simulate({"mode": "generation", "event": "flow", "step": 10})
        series, operation = result["series"], result["operation"]
        self.assertEqual(operation["head_m"], 300.0)
        self.assertAlmostEqual(operation["shaft_mw"][0], 101.0)
        self.assertAlmostEqual(operation["shaft_mw"][-1], 111.1)
        np.testing.assert_allclose(operation["armature_limit_mva"], np.array(series["terminal"]) * 125)
        hill = operation["hill"]
        self.assertAlmostEqual(hill["flow_factor"][-1] / hill["flow_factor"][0], 1.1)
        self.assertTrue(hill["within_test_ranges"][0])

    def test_hill_flags_operation_outside_reference_and_unsupported_modes(self):
        unusual = simulate({"mode": "generation", "head_m": 100})["operation"]["hill"]
        self.assertFalse(unusual["within_test_ranges"][0])
        for mode in ("pumping", "condenser"):
            with self.subTest(mode=mode):
                self.assertIsNone(simulate({"mode": mode})["operation"]["hill"]["within_test_ranges"])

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

    def test_hydraulic_parameters_change_flow_at_the_same_power_setpoint(self):
        cases = (
            ("generation", "head_m", 450, 300 / 450),
            ("generation", "turbine_efficiency", 0.75, 0.90 / 0.75),
            ("pumping", "pump_efficiency", 0.70, 0.70 / 0.88),
        )
        for mode, parameter, value, flow_ratio in cases:
            with self.subTest(parameter=parameter):
                baseline = simulate({"mode": mode})["series"]
                changed = simulate({"mode": mode, parameter: value})["series"]
                self.assertAlmostEqual(changed["flow"][0] / baseline["flow"][0], flow_ratio)
                self.assertAlmostEqual(changed["active"][0], baseline["active"][0])

    def test_electrical_parameters_change_voltage_step_response(self):
        spec = {"mode": "generation", "event": "voltage"}
        baseline = simulate(spec)["series"]
        for parameter, value, signal in (
            ("machine_x_pu", 0.5, "reactive"),
            ("avr_gain", 5, "excitation"),
            ("avr_time_s", 1.0, "excitation"),
            ("inertia", 7, "speed"),
        ):
            with self.subTest(parameter=parameter):
                changed = simulate({**spec, parameter: value})["series"]
                self.assertGreater(np.ptp(np.asarray(changed[signal]) - baseline[signal]), 1e-5)
                self.assertAlmostEqual(changed["active"][0], baseline["active"][0])

    def test_equipment_controls_reject_values_outside_model_range(self):
        cases = (
            ("machine_x_pu", 0.05), ("avr_gain", 31), ("avr_time_s", 0),
            ("head_m", 700), ("turbine_efficiency", 1.1), ("pump_efficiency", 0),
        )
        for parameter, value in cases:
            with self.subTest(parameter=parameter):
                with self.assertRaisesRegex(ValueError, parameter):
                    simulate({parameter: value})
