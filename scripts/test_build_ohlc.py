import csv
import tempfile
import unittest
from pathlib import Path
from build_ohlc import build

class TestBuild(unittest.TestCase):
    def test_closed_bars(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"raw.csv";o=Path(d)/"bars.csv"
            raw="time,bid,ask\n2024-01-01T00:00:00+00:00,10,11\n2024-01-01T00:00:10+00:00,12,13\n2024-01-01T00:00:20+00:00,9,10\n2024-01-01T00:01:00+00:00,15,16\n"
            p.write_text(raw)
            m=build([p],o)
            self.assertEqual(m["bars"],1)
            with o.open() as f:r=list(csv.DictReader(f))
            self.assertEqual([float(r[0][k]) for k in ("open","high","low","close")],[10,12,9,9])
            self.assertEqual(p.read_text(),raw)
            with self.assertRaises(ValueError):build([p],p)
    def test_bad_quote(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"raw.csv";o=Path(d)/"bars.csv"
            p.write_text("time,bid,ask\n2024-01-01T00:00:00+00:00,12,11\n")
            with self.assertRaises(ValueError):build([p],o)
            self.assertFalse(o.exists())
