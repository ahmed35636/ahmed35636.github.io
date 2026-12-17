import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("record", Path(__file__).resolve().parents[1]/"record.py")
record = importlib.util.module_from_spec(spec)
spec.loader.exec_module(record)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(t=i, sequence=i+1, elapsed_us=u, command=0, running=0, latched=0)
                     for i, u in enumerate((0, 1000100, 1999990))]

    def test_jitter(self):
        self.assertEqual(record.summarize(self.rows, 3)["peak_abs_jitter_us"], 110)

    def test_incomplete_or_conflicting(self):
        with self.assertRaises(ValueError):
            record.summarize(self.rows, 4)
        self.rows[1].update(command=1, latched=8)
        with self.assertRaises(ValueError):
            record.summarize(self.rows, 3)

    def test_discontinuity(self):
        self.rows[1]["sequence"] = 1
        with self.assertRaises(ValueError):
            record.summarize(self.rows, 3)
