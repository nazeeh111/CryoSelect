import json
import unittest
from dataclasses import replace
from pathlib import Path

from cryoselect.benchmark import acquire, benchmark, inputs, train
from cryoselect.core import Spec, bounds, certificate
from cryoselect.policy import METHODS, extract_elr
from cryoselect.spice import card
from cryoselect.witness import consistent, reversals


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.labels = inputs(Path("data"))

    def test_fits_and_withheld(self):
        sp = Spec()
        cols = self.cases["U01"]["columns"]
        partial = {k: cols[k] for k in (10, 740, 1480)}
        x, y = reversals(sp, partial).values()
        self.assertTrue(consistent(sp, x, partial) and consistent(sp, y, partial))
        self.assertLess(sp.capacity(x), 100)
        self.assertGreater(sp.capacity(y), 100)
        self.assertFalse(consistent(sp, x, {370: cols[370]}))
        self.assertTrue(consistent(sp, y, {370: cols[370]}))
        self.assertEqual(bounds(sp, {370: cols[370]}).status, "single")
        for grid, name in ((x, "weak"), (y, "strong")):
            self.assertEqual(card(sp, grid, "n"), Path("cards/" + name + ".inc").read_text())

    def test_dense_abstains(self):
        for key in ("U09", "U13"):
            cols = self.cases[key]["columns"]
            b = bounds(Spec(), cols)
            self.assertTrue(b.lo < 100 <= b.hi)
            self.assertIsNone(certificate(Spec(), cols))
            self.assertTrue(consistent(Spec(), b.upper, cols) and consistent(Spec(), b.lower, cols))

    def test_geometry_group_and_disjoint_labels(self):
        self.assertEqual(len({x["group"] for x in self.cases.values()}), 21)
        sp = Spec()
        for uid in ("U09", "U10"):
            _, donors = train(self.cases, self.cases[uid], sp)
            self.assertFalse(set(donors) & {"U09", "U10"})
        for c in self.cases.values():
            self.assertNotIn("reference_ua", c)
            pool, donors = train(self.cases, c, sp)
            self.assertNotIn(c["id"], donors)
            self.assertTrue(all(self.cases[x]["polarity"] == c["polarity"] for x in donors))
            b, steps, _ = acquire(sp, c, pool, "decision")
            # Replacing every unrequested column cannot change this transcript.
            used = {x["drain_mv"] for x in steps}
            reduced = dict(c, columns={d: v for d, v in c["columns"].items() if d in used})
            self.assertEqual((b, steps), acquire(sp, reduced, pool, "decision")[:2])

    def test_reproduce_offline(self):
        result = benchmark(self.cases, self.labels)
        self.assertEqual(
            result["replays"], json.loads(Path("results/uta/replays.json").read_text())
        )
        self.assertEqual(len(result["replays"]), 22 * len(METHODS))
        summary = result["summary"]
        self.assertEqual(summary["elr"]["wrong"], 3)
        self.assertEqual(summary["decision"]["sweeps"], 34)
        self.assertEqual(summary["decision"]["decided"], 20)
        self.assertEqual(summary["decision"]["wrong"], 0)
        self.assertEqual(summary["decision"]["at_lower_bound"], 19)
        self.assertEqual(summary["dense"]["sweeps"], 132)
        self.assertIsNone(summary["elr"]["coverage"])

    def test_gain_stress_and_conflicts(self):
        shifted = {
            k: dict(c, columns={d: [0.8 * x for x in col] for d, col in c["columns"].items()})
            for k, c in self.cases.items()
        }
        res = benchmark(shifted, self.labels, methods=("decision", "dense"))["summary"]
        self.assertEqual(res["decision"]["wrong"], 2)
        self.assertLess(res["dense"]["coverage"], 0.5)
        b = bounds(replace(Spec(), absolute=0, relative=0), {10: [1, 2, 3], 370: [1, 1, 2]})
        self.assertEqual(b.status, "mismatch")

    def test_standard_extraction_known_slope(self):
        g = list(range(0, 2000, 10))
        result = extract_elr(10, g, [0.1 * max(0.0, v - 505.0) for v in g])
        self.assertAlmostEqual(result["beta"], 0.01)
        self.assertAlmostEqual(result["vt_mv"], 500.0)
        self.assertIsNone(extract_elr(10, g, [0.0] * len(g)))
