import json
from pathlib import Path
import unittest


class PqReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "web" / "reference-pq-103.json"
        cls.reference = json.loads(path.read_text(encoding="utf-8"))

    def test_matches_published_worked_example(self):
        rows = {row["p_mw"]: row for row in self.reference["rows"]}
        part_load = rows[69.525]
        self.assertAlmostEqual(part_load["q_min"], -63.7263, delta=0.0001)
        self.assertAlmostEqual(part_load["q_max"], 57.5561, delta=0.0001)
        self.assertAlmostEqual(rows[92.7]["q_max"], 44.8967, delta=0.0001)

    def test_bounds_and_sampling_domain(self):
        rows = self.reference["rows"]
        self.assertEqual(self.reference["voltage_kv"], 11)
        self.assertEqual([rows[0]["p_mw"], rows[-1]["p_mw"]], [0, 103])
        self.assertTrue(all(left["p_mw"] < right["p_mw"] for left, right in zip(rows, rows[1:])))
        for row in rows:
            with self.subTest(power=row["p_mw"]):
                self.assertGreaterEqual(row["q_max"], row["q_min"])
                self.assertLessEqual(row["q_max"], min(row["q_stator"], row["q_rotor_max"]) + 1e-5)
                self.assertGreaterEqual(row["q_min"], max(-row["q_stator"], row["q_stability_min"]) - 1e-5)
