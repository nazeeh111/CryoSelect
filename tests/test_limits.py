import json
import unittest
from pathlib import Path

from cryoselect.limits import TILE, WEIGHTS, endpoint_card, surface
from cryoselect.spice import validate


class FullSweepTests(unittest.TestCase):
    def test_4k_indistinguishable_endpoints(self):
        fit = json.loads(Path("data/nist/anchors.json").read_text())
        self.assertLess(fit["max_fraction_of_allowed_error"], 1.0)
        cols = {int(k): v for k, v in fit["fit"].items()}
        self.assertEqual([len(v) for v in cols.values()], [181, 181])
        self.assertTrue(all(a <= b for a, b in zip(cols[100], cols[1800], strict=True)))
        models = []
        for name, x in WEIGHTS.items():
            self.assertEqual(x[0], 0.0)
            self.assertEqual(x[-1], 1.0)
            grid = surface(cols, x)
            validate(TILE, grid, "n")
            models.append(grid)
            self.assertEqual(
                endpoint_card(cols, x), Path("results/limits/" + name + ".inc").read_text()
            )
        for left, right in zip(*models, strict=True):
            self.assertEqual(left[0], right[0])
            self.assertEqual(left[-1], right[-1])
        self.assertAlmostEqual(TILE.capacity(models[0]), 81.09428)
        self.assertAlmostEqual(TILE.capacity(models[1]), 187.7644)
