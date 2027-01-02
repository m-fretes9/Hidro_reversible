import math
import unittest

from dispatch import evaluate_schedule, simulate_interval
from pump_system import circuit, intersection, penstock_check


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


class GenerationLossTests(unittest.TestCase):
    shared = {"pump_system": dict(PIPE, generation_losses=True)}
    ramp = "00:00 parada\n00:15 generacion 12\n00:30 parada"

    def test_daily_energy_and_legacy_dispatch(self):
        base = evaluate_schedule(SCHEDULE)
        day = evaluate_schedule(self.shared)
        self.assertEqual(day["final"], base["final"])
        self.assertEqual(day["rows"][7], base["rows"][7])
        self.assertAlmostEqual(day["summary"]["generation_mwh"], 150.451718, places=6)
        loss = day["summary"]["friction_mwh"] - base["summary"]["friction_mwh"]
        difference = base["summary"]["generation_mwh"] - day["summary"]["generation_mwh"]
        self.assertAlmostEqual(loss * .90, difference)
        self.assertTrue(all(r["friction_mwh"] == 0 for r in day["rows"] if r["mode"] == "idle"))
        self.assertEqual(evaluate_schedule({})["summary"]["friction_mwh"], 0)

    def test_ramp_example_changes_only_the_generation_balance(self):
        spec = {"profile": "ramps", "program": (
            "00:00 bombeo\n02:00 parada\n07:00 generacion 14\n07:45 generacion 30\n"
            "08:30 generacion 18\n09:00 parada\n17:30 generacion 18\n18:30 generacion 36\n"
            "19:15 generacion 28\n20:00 generacion 12\n20:30 parada")}
        base = evaluate_schedule({**spec, **SCHEDULE})
        shared = evaluate_schedule({**spec, **self.shared})
        self.assertEqual(base["final"], shared["final"])
        self.assertEqual(base["summary"]["pumping_mwh"], shared["summary"]["pumping_mwh"])
        self.assertAlmostEqual(base["summary"]["generation_mwh"], 291.167921, places=6)
        self.assertAlmostEqual(shared["summary"]["generation_mwh"], 257.246039, places=6)
        point = simulate_interval({"interval": 72, "schedule": {**spec, **self.shared}, "second": 150})
        self.assertAlmostEqual(point["series"]["flow"][0], 27.75)
        self.assertAlmostEqual(point["operation"]["head_m"], 260.84, places=2)

    def test_linear_ramp_in_both_directions(self):
        spec = dict(self.shared, profile="ramps", program=self.ramp)
        rows = evaluate_schedule(spec)["rows"]
        k = circuit(PIPE)["resistance"]
        for index in (0, 1):
            row = rows[index]
            self.assertAlmostEqual(row["loss_head_m"], 72 * k)
            p0, pm, p1 = [p[2] for p in row["trajectory"]]
            self.assertAlmostEqual((p0 + 4 * pm + p1) / 6, row["average_mw"])
            mean = simulate_interval({"interval": index, "schedule": spec})
            self.assertAlmostEqual(mean["series"]["active"][0], row["average_mw"])
            sample = simulate_interval({"interval": index, "schedule": spec, "second": 450})
            self.assertAlmostEqual(sample["series"]["active"][0], pm)
            self.assertAlmostEqual(sample["operation"]["generation_loss_m"], 36 * k)
            self.assertAlmostEqual(sample["operation"]["head_m"], row["head_trajectory"][1][1])
        self.assertAlmostEqual(rows[0]["head_trajectory"][-1][1], rows[1]["head_trajectory"][0][1])

    def test_truncated_ramp_uses_only_running_part(self):
        spec = dict(self.shared, profile="ramps", program=self.ramp, upper_m3=1350)
        first, empty = evaluate_schedule(spec)["rows"][:2]
        self.assertAlmostEqual(first["running_fraction"], .5)
        self.assertAlmostEqual(first["loss_head_m"], 18 * circuit(PIPE)["resistance"])
        self.assertAlmostEqual(first["friction_mwh"], .003377373, places=9)
        self.assertEqual(empty["friction_mwh"], 0)
        self.assertTrue(empty["limited"])
        self.assertEqual(empty["head_trajectory"], [])
        sample = simulate_interval({"interval": 0, "schedule": spec, "second": 150})
        self.assertAlmostEqual(sample["operation"]["head_m"], 300 - 150 / 120000 - 4 * first["generation_k"])

    def test_invalid_pipe_and_nonpositive_head(self):
        with self.assertRaisesRegex(ValueError, "booleano"):
            circuit(dict(PIPE, generation_losses="false"))
        for profile in ("steps", "ramps"):
            with self.assertRaisesRegex(ValueError, "Salto neto"):
                evaluate_schedule(dict(self.shared, profile=profile, program="00:00 generacion 45", head_m=100))

    def test_positive_head_does_not_guarantee_net_generation(self):
        pipe = dict(PIPE, length_m=30300, generation_losses=True)
        with self.assertRaisesRegex(ValueError, "pérdidas medias"):
            evaluate_schedule({"pump_system": pipe, "program": "00:00 generacion 38\n00:15 parada"})

    def test_ramp_cannot_consume_the_reversal_pause(self):
        spec = {"profile": "ramps", "program": "00:00 bombeo\n00:15 parada\n00:30 generacion 10"}
        with self.assertRaisesRegex(ValueError, "intervalo detenido"):
            evaluate_schedule(spec)
        spec["program"] = spec["program"].replace("00:30", "00:45")
        rows = evaluate_schedule(spec)["rows"]
        self.assertEqual([r["mode"] for r in rows[:3]], ["pumping", "idle", "generation"])

    def test_external_penstock_fit_stays_separate(self):
        fit = penstock_check()
        self.assertAlmostEqual(fit["resistance"], 9.36066e-7, places=12)
        self.assertNotAlmostEqual(fit["resistance"], circuit(PIPE)["resistance"])
        self.assertEqual([r["run"] for r in fit["checks"]], [2, 5, 8])
        for check, expected in zip(fit["checks"], (4.593, -2.580, -8.311)):
            self.assertAlmostEqual(check["error_pct"], expected, places=3)
