import os
import random
import tempfile
import unittest
from datetime import date

from signalgate.data import Answer
from signalgate.digest import build_digest, check_grounding, render_text
from signalgate.export import read_rows, weeks_from_rows, write_export
from signalgate.gate import analyse


def _week(rng, label, rates):
    prompts = {}
    for p in range(5):
        out = []
        for d in range(7):
            brands = tuple(b for b, r in rates.items() if rng.random() < r)
            out.append(Answer(f"{label}{d + 1}-q{p}-ch", brands, f"src{p}"))
        prompts[f"q{p}"] = out
    return {("accounting", "chatgpt"): prompts}


class TestDigestGrounding(unittest.TestCase):
    def setUp(self):
        rng = random.Random(5)
        base = {f"brand_{i:04d}": 0.3 for i in range(20)}
        moved = dict(base, brand_0001=0.95)
        a, b = _week(rng, "A", base), _week(rng, "B", moved)
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "export.csv")
        write_export(self.path, [(date(2026, 11, 30), a), (date(2026, 12, 7), b)])
        self.rows = read_rows(self.path)
        wa, wb = weeks_from_rows(self.rows, date(2026, 11, 30), date(2026, 12, 7))
        cells = [("accounting", "chatgpt", f"brand_{i:04d}") for i in range(20)]
        run = analyse(wa, wb, cells)
        self.dg = build_digest(run, wa, wb, "2026-11-30", "2026-12-07", watch=["brand_0002"])
        self.text = render_text(self.dg)

    def test_export_round_trip(self):
        self.assertEqual(len(self.rows), 70)

    def test_only_real_change_reported_and_grounded(self):
        self.assertEqual([c["cell"]["brand"] for c in self.dg["changes"]], ["brand_0001"])
        self.assertEqual(check_grounding(self.dg, self.text, self.rows), [])

    def test_invented_number_fails(self):
        bad = self.text.replace("passed the noise check", "passed the noise check (up 17 pts overall)")
        self.assertTrue(any("17" in p for p in check_grounding(self.dg, bad, self.rows)))

    def test_tampered_row_fails(self):
        rows = [dict(r) for r in self.rows]
        hit = self.dg["changes"][0]["rows"]["mentioned_b"][0]
        for r in rows:
            if r["row_id"] == hit:
                r["brands"] = ""
        self.assertTrue(check_grounding(self.dg, self.text, rows))


if __name__ == "__main__":
    unittest.main()
