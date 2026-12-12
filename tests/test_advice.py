import unittest
from dataclasses import replace

from cryoselect.__main__ import unique_object
from cryoselect.core import Spec, advice, bounds


class AdviceTests(unittest.TestCase):
    def test_worst_loss_and_fallback(self):
        spec = replace(Spec(), absolute=0.0, relative=0.0)
        weak = bounds(spec, {370: (10.0, 50.0, 80.0)})
        self.assertEqual(advice(spec, weak)["action"], "fallback")
        self.assertAlmostEqual(advice(spec, weak)["worst_loss"]["single"], 1 - 10 / 0.25 / 100)
        partial = bounds(spec, {10: (10.0, 50.0, 80.0)})
        self.assertEqual(advice(spec, partial, request=370)["action"], "measure")
        self.assertEqual(advice(spec, partial)["action"], "abstain")
        self.assertEqual(advice(spec, partial)["worst_loss"]["abstain"], 0.05)
        self.assertEqual(advice(spec, partial)["worst_loss"]["fallback"], 1.0)
        with self.assertRaises(ValueError):
            advice(spec, weak, request=370)

    def test_point_estimate_and_mismatch(self):
        sp = Spec()
        single = bounds(sp, {370: [50.0, 120.0, 180.0]})
        self.assertTrue(advice(sp, single)["certified"])
        self.assertFalse(advice(sp, single, point_only=True)["certified"])
        mismatch = bounds(sp, {370: [50.0, 20.0, 180.0]})
        self.assertIsNone(advice(sp, mismatch)["worst_loss"])
        self.assertEqual(advice(sp, mismatch)["action"], "abstain")
        with self.assertRaises(ValueError):
            unique_object([("370", []), ("370", [])])
