"""Bound checks include exhaustively enumerated, independently filtered grids."""

import math
import unittest
from dataclasses import replace
from itertools import combinations, product

from cryoselect.core import Spec, assess, bounds, certificate
from cryoselect.policy import catalogue, decision_next, run, token
from cryoselect.witness import hard_family, prove, representative


class LatticeTests(unittest.TestCase):
    def test_bruteforce(self):
        sp = Spec(
            gates=(1, 2),
            drains=(1, 2),
            compliance=(2, 1),
            weights=(1.0, 1.0),
            target=1.0,
            cap=2.0,
            absolute=0.0,
            relative=0.0,
        )
        grids = [
            (a, b, c, d)
            for a, b, c, d in product(range(3), repeat=4)
            if a <= b <= d and a <= c <= d
        ]
        for p, q in product([None] + list(product(range(3), repeat=2)), repeat=2):
            obs = {j + 1: v for j, v in enumerate((p, q)) if v is not None}
            feasible = [
                x
                for x in grids
                if (p is None or (x[0], x[2]) == p) and (q is None or (x[1], x[3]) == q)
            ]
            b = bounds(sp, obs)
            if not feasible:
                self.assertEqual(b.status, "mismatch")
                continue
            values = [min(g[1], g[2]) for g in feasible]
            self.assertEqual((b.lo, b.hi), (min(values), max(values)))
            for model in (b.lower, b.upper):
                self.assertIn(tuple(model[0] + model[1]), feasible)

    def test_incomparability_and_lower_bound(self):
        family = list(hard_family())
        sp, state, high = family[-1]
        self.assertEqual(len(prove()), 8)
        for _, bits, cols in family:
            changed = {d for d in high if high[d] != cols[d]}
            self.assertEqual(
                changed, {d for b, d in zip(bits, sp.compliance, strict=False) if not b}
            )
        for pair in combinations(high, 2):
            self.assertEqual(bounds(sp, {k: high[k] for k in pair}).status, "ambiguous")
        self.assertEqual(certificate(sp, high, {d: i + 1 for i, d in enumerate(sp.drains)})[0], 10)
        # A refusal costs money. It does not turn an ambiguous set into success.
        a = assess(sp, bounds(sp, {}), 10.0)
        self.assertEqual((a["wrong"], a["regret"], a["loss"]), (False, None, 0.05))

    def test_worst_case_with_bounded_perturbations(self):
        for sp, bits, cols in hard_family():
            sp = replace(sp, absolute=0.25, relative=0.05)
            for frac in (-1, 0, 1):
                readings = {d: [x + frac * 0.02 * x for x in v] for d, v in cols.items()}
                b, steps = run("decision", sp, lambda d, c=readings: (c[d], None))
                self.assertLessEqual(len(steps), 3)
                self.assertEqual(b.status, "single" if all(bits) else "fallback")

    def test_empirical_tree(self):
        family = list(hard_family())
        spec = family[0][0]
        donors = [family[7][2], family[5][2], family[5][2], family[6][2]]
        prior = catalogue(spec, donors)
        self.assertEqual(decision_next(spec, {}, prior), 740)
        self.assertEqual(decision_next(spec, {740: family[7][2][740]}, prior), 370)

    def test_monotonicity_conflict(self):
        sp = Spec()
        b = bounds(sp, {370: (20, 200, 500), 740: (30, 100, 600)})
        self.assertEqual(b.status, "mismatch")
        self.assertIsNone(b.lo)
        with self.assertRaises(ValueError):
            representative(sp, {10: (10, 0, 40)})
        for bad in (math.nan, math.inf, True, "12"):
            with self.assertRaises(ValueError):
                bounds(sp, {10: (0, bad, 0)})

    def test_ties_and_uncertainty(self):
        spec = replace(Spec(), absolute=0.0, relative=0.0)
        col = (25.0, 75.0, 100.0)
        b = bounds(spec, {370: col})
        self.assertEqual(b.status, "single")  # Inclusive requirement.
        self.assertEqual(token(spec, 370, col), 7)
        self.assertEqual(bounds(Spec(), {370: col}).status, "ambiguous")
        self.assertEqual(bounds(spec, {370: (25.0, 75.0, 99.0)}).status, "fallback")
        self.assertEqual(bounds(spec, {10: (-1, 1, 1)}).status, "mismatch")
        with self.assertRaises(ValueError):
            replace(spec, drains=(0, 1))

    def test_budget_and_unrequested_read(self):
        calls = []

        def reveal(d):
            calls.append(d)
            if len(calls) > 1:
                raise AssertionError("over budget")
            return (5.0, 100.0, 200.0), None

        b, steps = run("decision", Spec(), reveal, budget=1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(steps), 1)
        self.assertEqual(b.status, "fallback")
        b, _ = run("decision", Spec(), reveal, budget=0)
        self.assertEqual(b.status, "ambiguous")
