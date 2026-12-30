import math
import unittest

from dispatch import evaluate_schedule, simulate_interval
from maneuver import maneuver
from model import simulate
from pump_reference import runner_b_replica


class OperatingTests(unittest.TestCase):
    def test_original_pump_point_and_held_out_markers(self):
        result = simulate_interval({"interval": 7, "schedule": {}})
        row = result["dispatch_interval"]
        self.assertTrue(row["illustrative_pump_setpoint"])
        self.assertEqual(row["running_fraction"], 1)
        self.assertAlmostEqual(row["running_head_m"], 302.002213, places=5)
        self.assertAlmostEqual(row["running_flow_m3s"], -35.594894, places=5)
        pump = result["operation"]["pump_reference"]
        for key, expected in (("flow_coefficient", .231054), ("pressure_coefficient", 4.460105),
                              ("reference_pressure", 5.000320), ("reference_efficiency_pct", 98.634773)):
            self.assertAlmostEqual(pump[key][0], expected, places=5)
        replica = runner_b_replica()
        train = {point[0] for point in replica["curve"]}
        self.assertEqual(len(replica["checks"]), 4)
        for row in replica["checks"]:
            self.assertNotIn(row["phi"], train)
            self.assertLess(abs(row["error_pct"]), .75)

    def test_selector_signs_and_bounds(self):
        for mode, sign in (("generation", 1), ("pumping", -1)):
            for q in (12, 36):
                self.assertEqual(simulate({"flow_m3s": q, "mode": mode})["series"]["flow"][0], sign*q)
        for q in (-10, 0, 70, True):
            with self.assertRaises(ValueError):
                simulate({"flow_m3s": q})
        with self.assertRaises(ValueError):
            simulate({"mode": "condenser", "flow_m3s": 20})

    def test_ramp_integrals_and_boundaries(self):
        spec = {"profile": "ramps", "program": "00:00 parada\n00:15 generacion 12\n00:45 generacion 30\n01:00 parada"}
        day = evaluate_schedule(spec)
        self.assertEqual([r["average_flow_m3s"] for r in day["rows"][:4]], [6, 16.5, 25.5, 15])
        self.assertEqual(day["final"]["upper_m3"], 343300)
        self.assertEqual(day["final"]["lower_m3"], 456700)
        for i, row in enumerate(day["rows"][:4]):
            self.assertAlmostEqual(row["end_flow_m3s"], day["rows"][i+1]["start_flow_m3s"])
            p0, pm, p1 = [p[2] for p in row["trajectory"]]
            self.assertAlmostEqual((p0 + 4*pm + p1) / 6, row["average_mw"])
        sample = simulate_interval({"interval": 1, "schedule": spec})
        self.assertAlmostEqual(sample["series"]["active"][0], day["rows"][1]["average_mw"])
        clipped = evaluate_schedule({**spec, "upper_m3": 1350})
        self.assertAlmostEqual(clipped["rows"][0]["running_fraction"], .5)
        self.assertAlmostEqual(clipped["rows"][0]["running_flow_m3s"], 3)
        self.assertEqual(clipped["final"]["upper_m3"], 0)

    def test_rate_mode_and_unit_limits(self):
        for program in ("00:00 bombeo\n00:15 generacion 20", "00:00 parada\n00:15 generacion 60"):
            with self.assertRaises(ValueError):
                evaluate_schedule({"profile":"ramps", "program":program})
        row = evaluate_schedule({"profile":"ramps","program":"00:00 generacion 90"})["rows"][0]
        self.assertTrue(row["unit_limited"])
        self.assertTrue(all(p[2] <= 125 for p in row["trajectory"]))


class ManeuverTests(unittest.TestCase):
    commands = [{"time": 0, "mode":"generacion"}, {"time":80, "mode":"bombeo"},
                {"time":300, "mode":"generacion"}, {"time":450, "mode":"parada"}]

    def test_both_reversals_and_continuity(self):
        result = maneuver({"duration":540,"commands":self.commands})
        samples = result["samples"]
        block = maneuver({"duration":180,"commands":self.commands})
        self.assertEqual(block["samples"], samples[:len(block["samples"])])
        self.assertFalse(block["events"][-1]["observed"])
        self.assertTrue(all(e["observed"] for e in result["events"]))
        for left, right in zip(samples, samples[1:]):
            self.assertLess(abs(left["rpm"] - right["rpm"]), 4)
            self.assertGreaterEqual(left["rpm"]*right["rpm"], 0)
        self.assertAlmostEqual(min(s["rpm"] for s in samples), -300)
        self.assertEqual(samples[-1]["kinetic"], 0)
        self.assertEqual(samples[-1]["flow"], 0)

    def test_shaft_power_and_inertia(self):
        for inertia in (2, 5):
            result = maneuver({"inertia":inertia, "duration":240,
                               "commands":[{"time":0,"mode":"bombeo"}]})
            self.assertAlmostEqual(result["events"][0]["ready"], 30 + 1.5*2*125e6*inertia/(10*math.pi*400000))
            work = 0
            for a,b in zip(result["samples"], result["samples"][1:]):
                self.assertAlmostEqual(a["hydraulic"]+a["electric"]+a["brake"]-a["drag"], a["net"])
                work += (a["net"]*a["rpm"]+b["net"]*b["rpm"])*math.pi/60*(b["time"]-a["time"])/1e6
            self.assertAlmostEqual(work, result["samples"][-1]["kinetic"], delta=.01)
            self.assertAlmostEqual(work, 125*inertia, delta=.01)

    def test_load_change_and_interlock(self):
        commands = [self.commands[0], {"time":60, "mode":"generacion", "flow_m3s":22}]
        self.assertEqual(maneuver({"duration":100, "commands":commands})["samples"][-1]["flow"],22)
        with self.assertRaises(ValueError):
            maneuver({"commands":[self.commands[0], {"time":3, "mode":"parada"}]})
