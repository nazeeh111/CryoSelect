import csv
import unittest
from pathlib import Path

from cryoselect.benchmark import inputs
from cryoselect.core import Spec, bounds
from cryoselect.fulltrace import envelopes
from cryoselect.tiles import TILE


class FullTraceTests(unittest.TestCase):
    def test_order_algorithms_agree_on_projected_data(self):
        for track in ("etest", "mpw", "uta"):
            spec = Spec() if track == "uta" else TILE
            path = Path("data" if track == "uta" else "data/nist")
            cases, _ = inputs(path, track)
            for case in cases.values():
                expected = bounds(spec, case["columns"])
                got = envelopes(spec, case["columns"], spec.gates)
                self.assertEqual(got["status"], expected.status, case["id"])
                self.assertEqual(got["lo"], expected.lo)
                self.assertEqual(got["hi"], expected.hi)

    def test_intervening_gate_can_decide_or_invalidate(self):
        gates = (0, 1200, 1500, 1510, 1800)
        cols = {100: (0, 10, 40, 40, 50), 1800: (0, 30, 72.4, 71, 140)}
        selected = {d: [col[i] for i in [1, 2, 4]] for d, col in cols.items()}
        self.assertEqual(bounds(TILE, selected).status, "ambiguous")
        self.assertEqual(envelopes(TILE, cols, gates)["status"], "fallback")
        # A severe drop just above a design gate makes the full class empty.
        cols[1800] = (0, 30, 72.4, 50, 140)
        self.assertEqual(envelopes(TILE, cols, gates)["status"], "mismatch")
        with self.assertRaisesRegex(ValueError, "ragged"):
            envelopes(TILE, cols, (1200, 1500, 1510, 1800))

    def test_full_data_audit(self):
        with Path("results/fulltrace/records.csv").open() as f:
            records = list(csv.DictReader(f))
        self.assertEqual(len(records), 2 * (25 + 246 + 22))
        for kind in ("original", "rounded"):
            subset = [r for r in records if r["inputs"] == kind]
            self.assertEqual(len({r["id"] for r in subset}), len(subset))
            self.assertEqual(
                {r["id"] for r in subset if r["status"] == "mismatch"},
                {"U02", "U03", "U04", "U05", "U06"},
            )
            self.assertEqual(
                [r["id"] for r in subset if r["status"] == "ambiguous"],
                [r["id"] for r in subset if r["status_three"] == "ambiguous"],
            )
            self.assertEqual(sum(r["status"] == "ambiguous" for r in subset), 6 + 63 + 2)
            self.assertTrue(all(r["wrong"] == "False" for r in subset))
            for r in subset:
                self.assertEqual(int(r["readings"]), 1116 if r["track"] == "uta" else 362)
                if r["status"] == "ambiguous":
                    self.assertLess(float(r["lo"]), 100)
                    self.assertGreaterEqual(float(r["hi"]), 100)
