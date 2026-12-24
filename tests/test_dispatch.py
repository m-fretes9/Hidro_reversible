import unittest

from dispatch import CAPACITY_M3, STEP_SECONDS, evaluate_schedule


class DispatchTests(unittest.TestCase):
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
