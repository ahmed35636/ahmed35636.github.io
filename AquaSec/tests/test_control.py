import random
import unittest

from aquasec.control import Controller, Inputs, Trip
from aquasec.plant import SCENARIOS, simulate


class ControlTests(unittest.TestCase):
    def test_hysteresis_and_thresholds(self):
        c = Controller()
        for seq, (level, expected) in enumerate([(351, False), (350, True), (749, True),
                                                  (750, False), (749, False), (350, True)]):
            c.scan(Inputs(level, seq, c.command, start=not seq))
            self.assertEqual(c.command, expected)

    def test_stale_counter_and_rollover(self):
        c = Controller()
        for seq in (65534, 65535, 0, 1, 1, 1):
            self.assertEqual(c.scan(Inputs(500, seq)), Trip.NONE)
        self.assertEqual(c.scan(Inputs(500, 1)), Trip.STALE)
        self.assertFalse(c.scan(Inputs(500, 2)))
        self.assertEqual(c.latched, Trip.STALE)

    def test_reset_must_be_fresh_and_separate_from_start(self):
        c = Controller()
        c.scan(Inputs(300, 0, stop=True, reset=True))
        c.scan(Inputs(300, 1, reset=True))
        self.assertEqual(c.latched, Trip.STOP)
        c.scan(Inputs(300, 2))
        c.scan(Inputs(300, 3, start=True, reset=True))
        self.assertFalse(c.latched)
        c.scan(Inputs(300, 4, start=True))
        self.assertFalse(c.running)
        c.scan(Inputs(300, 5))
        c.scan(Inputs(300, 6, start=True))
        self.assertTrue(c.command)

    def test_reset_permissives(self):
        for x in (Inputs(801, 2, reset=True), Inputs(300, 2, reset=True, feedback=True),
                  Inputs(300, 1, reset=True), Inputs(300, 2, reset=True, source_ok=False)):
            c = Controller()
            c.scan(Inputs(300, 1, stop=True))
            c.scan(x)
            self.assertTrue(c.latched)
        c = Controller(latched=Trip.HIGH_HIGH)
        c.scan(Inputs(800, 2, reset=True))
        self.assertFalse(c.latched)

    def test_independent_causes(self):
        c = Controller()
        self.assertEqual(c.scan(Inputs(900, 1, source_ok=False, stop=True, start=True)),
                         Trip.HIGH_HIGH | Trip.SOURCE_LOW | Trip.STOP)
        self.assertEqual(c.scan(Inputs(65535, 2, high_switch=True)), Trip.BAD_LEVEL | Trip.HIGH_HIGH)
        self.assertEqual(c.latched, 43)
        self.assertFalse(c.command)

    def test_seeded_permissive_invariants(self):
        rng = random.Random(101)
        for _ in range(100):
            c = Controller()
            for seq in range(100):
                x = Inputs(rng.randrange(1010), seq, c.command, rng.random() < .02,
                           rng.random() > .03, rng.random() < .02, rng.random() < .25,
                           rng.random() < .5)
                before = c.latched
                active = c.scan(x)
                self.assertEqual(active & c.latched, active)
                if before or active:
                    self.assertFalse(c.running)
                if c.command:
                    self.assertTrue(c.running and x.source_ok and not c.latched and x.level < 750)


class ProcessTests(unittest.TestCase):
    def test_every_interval_conserves_water(self):
        for case in SCENARIOS:
            last = 300
            for r in simulate(case):
                self.assertEqual(r["litres"], last)
                last = r["end_litres"]
                self.assertTrue(0 <= last <= 1000)
                self.assertEqual(r["litres"] + r["supply"], last + r["delivered"] + r["spill"])
                self.assertGreaterEqual(r["unmet"], 0)

    def test_nominal_cycle(self):
        rows = list(simulate())
        self.assertEqual([r["t"] for r in rows if r["command"] != r["feedback"]], [1, 77, 178])
        self.assertFalse(any(r["latched"] or r["spill"] or r["unmet"] for r in rows))

    def test_first_trip_and_latch_release(self):
        for name, onset, mask, reset in (("stale", 10, 4, 20), ("source", 12, 8, 30),
                                         ("invalid", 8, 2, 20), ("proof", 10, 16, 20),
                                         ("stop", 10, 32, 20)):
            rows = list(simulate(name))
            self.assertEqual([r["t"] for r in rows if r["latched"] == mask], list(range(onset, reset)))
            self.assertFalse(rows[reset]["running"])
            self.assertTrue(rows[reset+3]["running"])

    def test_stuck_final_element(self):
        rows = list(simulate("overfill"))
        self.assertEqual(rows[102]["latched"], Trip.HIGH_HIGH)
        self.assertEqual(rows[104]["latched"], 17)
        self.assertTrue(all(not r["command"] for r in rows[102:]))
        self.assertEqual(sum(r["spill"] for r in rows), 28)
        self.assertEqual(rows[-1]["active"], 0)
        self.assertEqual(rows[-1]["latched"], 17)

    def test_delivery_deficit(self):
        rows = list(simulate("surge"))
        self.assertEqual(sum(r["unmet"] for r in rows), 130)
        self.assertEqual(sum(r["delivered"] for r in rows), 4*150 + 16*90 - 130)
