import math
import unittest

from dispatch import evaluate_schedule, simulate_interval
from pump_system import circuit, intersection


PIPE = {"diameter_m": 3, "length_m": 7500, "darcy": .02}
SCHEDULE = {"pump_system": PIPE}


class PumpSystemTests(unittest.TestCase):
    def test_service_point_at_0145(self):
        result = simulate_interval({"interval": 7, "schedule": SCHEDULE})
        row = result["dispatch_interval"]
        self.assertTrue(row["pump_intersection"])
        self.assertFalse(row["illustrative_pump_setpoint"])
        self.assertEqual(row["running_fraction"], 1)
        q = -row["running_flow_m3s"]
        self.assertAlmostEqual(q, 29.748315, places=6)
        v = q / (math.pi * 1.5 ** 2)
        loss = .02 * (7500 / 3) * v ** 2 / (2 * 9.80665)
        self.assertAlmostEqual(row["loss_head_m"], loss)
        head = row["static_mean_head_m"] + loss
        self.assertAlmostEqual(head, 346.836841, places=6)
        self.assertAlmostEqual(result["operation"]["head_m"], head)
        self.assertAlmostEqual(result["series"]["active"][0], -1 - q * .00980665 * head / .88)
        pump = result["operation"]["pump_reference"]
        self.assertAlmostEqual(pump["pressure_coefficient"][0], pump["reference_pressure"][0])
        self.assertLess(evaluate_schedule({"pump_system": dict(PIPE, length_m=10000)})
                        ["rows"][7]["average_mw"] * -1, -row["average_mw"])

    def test_water_and_energy(self):
        day = evaluate_schedule(SCHEDULE)
        total = 0
        for row, nxt in zip(day["rows"], day["rows"][1:] + [day["final"]]):
            moved = row["average_flow_m3s"] * 900
            self.assertAlmostEqual(nxt["upper_m3"], row["upper_m3"] - moved)
            self.assertAlmostEqual(nxt["lower_m3"], row["lower_m3"] + moved)
            if row["mode"] == "pumping":
                total -= (row["trajectory"][0][2] + row["trajectory"][2][2]) / 8
            else:
                self.assertEqual(row["loss_head_m"], 0)
        self.assertAlmostEqual(total, day["summary"]["pumping_mwh"])
        self.assertAlmostEqual(total, 233.270557, places=6)

    def test_limited_service_and_sample(self):
        spec = dict(SCHEDULE, lower_m3=10000)
        first, second = evaluate_schedule(spec)["rows"][:2]
        self.assertTrue(first["limited"])
        self.assertAlmostEqual(first["average_flow_m3s"], -10000 / 900)
        self.assertEqual(second["lower_m3"], 0)
        self.assertEqual(second["loss_head_m"], 0)
        self.assertEqual(second["running_fraction"], 0)
        sample = simulate_interval({"interval": 0, "schedule": spec, "second": 100})
        rise = -first["running_flow_m3s"] * 100 / 120000
        self.assertAlmostEqual(sample["operation"]["head_m"], 300 + rise + first["loss_head_m"])
        with self.assertRaisesRegex(ValueError, "detenida"):
            simulate_interval({"interval": 0, "schedule": spec, "second": 600})

    def test_ramp_second_and_stop(self):
        spec = {"profile": "ramps", "program": "00:00 parada\n00:15 generacion 12\n00:30 parada",
                "upper_m3": 1350}
        actual = simulate_interval({"interval": 0, "schedule": spec, "second": 150})
        self.assertEqual(actual["dispatch_second"], 150)
        self.assertEqual(actual["series"]["flow"][0], 2)
        self.assertAlmostEqual(actual["operation"]["head_m"], 300 - 150 / 120000)
        for second in (0, 450, 899, 900, True, -1, None, 1.5):
            with self.subTest(second=second), self.assertRaises(ValueError):
                simulate_interval({"interval": 0, "schedule": spec, "second": second})

    def test_branch_rejection(self):
        # H = 4q + 1 against H0 + q² has two roots or a tangency.
        system = {"curve": [(1, 5), (3, 13)], "resistance": 1}
        for head, error in [(4.5, "varias"), (5, "no descendente"), (6, "Sin intersección")]:
            with self.subTest(head=head), self.assertRaisesRegex(ValueError, error):
                intersection(system, head, 0, 1e5, 900)
        # One root shared by two segments and the reservoir cutoff.
        system["curve"] = [(1, 9), (2, 8), (3, 7)]
        self.assertAlmostEqual(intersection(system, 3, 1, 2, 1), 2)

    def test_incompatible_inputs(self):
        for invalid in (None, {}, dict(PIPE, darcy=0), dict(PIPE, length_m=-1),
                        dict(PIPE, diameter_m=True)):
            with self.assertRaises(ValueError):
                circuit(invalid)
        with self.assertRaisesRegex(ValueError, "Quitá"):
            evaluate_schedule(dict(SCHEDULE, program="00:00 bombeo 30"))
        for length, error in [(6000, "125 MW"), (8500, "rama"), (50000, "dominio")]:
            with self.subTest(length=length), self.assertRaisesRegex(ValueError, error):
                evaluate_schedule({"pump_system": dict(PIPE, length_m=length)})
