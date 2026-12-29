import unittest

from dispatch import CAPACITY_M3, STEP_SECONDS, evaluate_schedule, simulate_interval


class DispatchTests(unittest.TestCase):
    def test_interval_seeds_the_curves_with_the_running_point(self):
        for index in (0, 72):
            with self.subTest(index=index):
                result = simulate_interval({"schedule": {}, "interval": index})
                row, operation = result["dispatch_interval"], result["operation"]
                self.assertAlmostEqual(result["series"]["flow"][0], row["running_flow_m3s"])
                self.assertAlmostEqual(operation["head_m"], row["running_head_m"])
                self.assertAlmostEqual(
                    result["summary"]["initial_active"] * row["running_fraction"], row["average_mw"]
                )

    def test_curtailed_interval_uses_running_flow_not_average(self):
        result = simulate_interval({
            "schedule": {"program": "00:00 bombeo", "upper_m3": CAPACITY_M3 - 1000},
            "interval": 0,
        })
        row = result["dispatch_interval"]
        self.assertLess(row["running_fraction"], 1)
        self.assertAlmostEqual(result["series"]["flow"][0], row["running_flow_m3s"])
        self.assertGreater(abs(result["series"]["flow"][0]), abs(row["average_flow_m3s"]))

    def test_unavailable_intervals_cannot_seed_a_simulation(self):
        for index in (-1, 96, True, 8):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    simulate_interval({"schedule": {}, "interval": index})

    def test_explicit_changes_preserve_mode_and_update_flow(self):
        day = evaluate_schedule({"program": "00:00 generacion 20\n00:15 generacion 30\n00:30 parada"})
        self.assertEqual([row["requested_flow_m3s"] for row in day["rows"][:3]], [20, 30, 0])
        self.assertAlmostEqual(day["rows"][1]["average_flow_m3s"], 30)
        self.assertGreater(day["rows"][1]["average_mw"], day["rows"][0]["average_mw"])
        self.assertEqual(day["final"]["upper_m3"], 355000)
        self.assertAlmostEqual(evaluate_schedule({})["summary"]["generation_mwh"], 200.667505930877)

    def test_explicit_unit_limit_and_illustrative_pumping(self):
        day = evaluate_schedule({"program": "00:00 generacion 200\n00:15 bombeo 25"})
        first, second = day["rows"][:2]
        self.assertTrue(first["unit_limited"])
        self.assertLessEqual(first["average_mw"], 125.000001)
        self.assertTrue(second["illustrative_pump_setpoint"])
        self.assertEqual(second["requested_flow_m3s"], -25)
        with self.assertRaises(ValueError):
            evaluate_schedule({"program": "00:00 parada 15"})

    def test_day_conserves_water_at_every_boundary(self):
        day = evaluate_schedule({})
        rows = day["rows"]
        self.assertEqual(len(rows), 96)
        self.assertEqual(day["final"]["hour"], 24)
        self.assertLess(rows[0]["average_mw"], 0)
        self.assertGreater(rows[72]["average_mw"], 0)
        self.assertEqual(rows[8]["average_flow_m3s"], 0)
        boundaries = [*rows, day["final"]]
        for row, successor in zip(rows, boundaries[1:]):
            self.assertAlmostEqual(successor["upper_m3"] + successor["lower_m3"], 800_000)
            self.assertAlmostEqual(
                row["upper_m3"] - successor["upper_m3"], row["average_flow_m3s"] * STEP_SECONDS
            )
        self.assertGreater(rows[8]["head_m"], rows[0]["head_m"])

    def test_pumping_stops_when_upper_reservoir_is_full(self):
        day = evaluate_schedule({"program": "00:00 bombeo", "upper_m3": CAPACITY_M3 - 1000})
        first, second = day["rows"][:2]
        self.assertTrue(first["limited"])
        self.assertGreater(first["running_fraction"], 0)
        self.assertLess(first["running_fraction"], 1)
        self.assertEqual(second["running_fraction"], 0)
        self.assertEqual(second["average_mw"], 0)
        self.assertEqual(day["final"]["upper_m3"], CAPACITY_M3)
        self.assertEqual(day["summary"]["limited_intervals"], 96)

    def test_generation_respects_the_lower_reservoir_limit(self):
        result = evaluate_schedule({"program": "00:00 generacion", "lower_m3": CAPACITY_M3 - 2000})
        self.assertAlmostEqual(result["rows"][0]["average_flow_m3s"] * STEP_SECONDS, 2000)
        self.assertEqual(result["final"]["lower_m3"], CAPACITY_M3)

    def test_program_rejects_unsorted_missing_and_off_grid_changes(self):
        for program in ("", "01:00 bombeo", "00:00 bombeo\n01:01 parada",
                        "00:00 bombeo\n01:00 parada\n00:45 generacion", "00:00 bombeo\n24:00 parada"):
            with self.subTest(program=program):
                with self.assertRaises(ValueError):
                    evaluate_schedule({"program": program})
