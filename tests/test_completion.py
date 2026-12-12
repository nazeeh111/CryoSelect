"""Independently check full-verdict certificates and permitted stopping."""

import json
import math
import unittest
from itertools import combinations, product
from pathlib import Path

from cryoselect.benchmark import inputs, train
from cryoselect.completion import inspect, minimum, polarity_order, run
from cryoselect.core import Spec, bounds
from cryoselect.tiles import TILE


class CompletionTests(unittest.TestCase):
    def test_exhaustive_possible_continuations(self):
        # Two gates, two drains, and all combinations of signed tenth-unit
        # reports. Evaluate each prefix against every feasible full transcript.
        sp = Spec(
            gates=(1, 2),
            drains=(1, 2),
            compliance=(2, 1),
            weights=(1.0, 1.0),
            cap=0.3,
            target=0.15,
            absolute=0.08,
            relative=0.1,
        )
        values = [q / 10 for q in range(-3, 4)]
        columns = list(product(values, repeat=2))
        by_key = {}
        for a, b in product(columns, repeat=2):
            full = bounds(sp, {1: a, 2: b})
            if full.status == "mismatch":
                continue
            for key in ((a, b), (a, None), (None, b), (None, None)):
                by_key.setdefault(key, set()).add(full.status)
        for key, replies in by_key.items():
            prefix = {i + 1: x for i, x in enumerate(key) if x is not None}
            state = inspect(sp, prefix)
            self.assertEqual(state.passing is not None, "single" in replies)
            self.assertEqual(state.failing is not None, "fallback" in replies)
            self.assertEqual(state.exhausted, replies == {"ambiguous"})
            for side, data in (("single", state.passing), ("fallback", state.failing)):
                if data is not None:
                    self.assertEqual(bounds(sp, {**prefix, **data}).status, side)
            if not state.active:
                self.assertEqual(replies, {state.box.status})

    def test_all_recorded_lower_bound_certificates(self):
        with Path("results/identification/certificates.json").open() as f:
            certs = json.load(f)
        self.assertEqual(len(certs), 293)
        self.assertEqual(len({c["id"] for c in certs}), 293)
        for track, total in (("etest", 31), ("mpw", 309), ("uta", 28)):
            cases, _ = inputs(Path("data" if track == "uta" else "data/nist"), track)
            spec = Spec() if track == "uta" else TILE
            selected = [c for c in certs if c["track"] == track]
            self.assertEqual({c["id"] for c in selected}, set(cases))
            self.assertEqual(sum(c["min_sweeps"] for c in selected), total)
            for c in selected:
                cols = cases[c["id"]]["columns"]
                status = bounds(spec, cols).status
                self.assertEqual(c["status"], status)
                subset = c["subset_mv"]
                self.assertEqual(len(set(subset)), c["min_sweeps"])
                state = inspect(spec, {d: cols[d] for d in subset})
                self.assertEqual(state.box.status, status)
                self.assertFalse(state.active)
                if status != "ambiguous":
                    self.assertEqual(c["min_sweeps"], 1)
                    self.assertEqual(bounds(spec, {}).status, "ambiguous")
                    continue
                # A different, feasible full transcript for each cheaper
                # subset independently establishes necessity of the cost.
                alternatives = c["cheaper_alternatives"]
                cheaper = {a for k in range(len(subset)) for a in combinations(spec.menu, k)}
                self.assertEqual({tuple(w["seen_mv"]) for w in alternatives}, cheaper)
                for w in alternatives:
                    keep = {d: cols[d] for d in w["seen_mv"]}
                    other = {int(k): v for k, v in w["alternative_ua"].items()}
                    self.assertEqual(set(other), set(spec.menu) - set(keep))
                    self.assertTrue(
                        all(
                            abs(x) <= spec.cap and x == round(x, 1)
                            for col in other.values()
                            for x in col
                        )
                    )
                    result = bounds(spec, {**keep, **other})
                    self.assertEqual(result.status, w["verdict"])
                    self.assertIn(result.status, ("single", "fallback"))

    def test_abstention_and_budget_are_distinct(self):
        cases, _ = inputs(Path("data"))
        sp = Spec()
        for uid in ("U09", "U13"):
            c = cases[uid]
            col = c["columns"]
            cost, subset, alts = minimum(sp, col)
            self.assertEqual((cost, subset, len(alts)), (4, (370, 1110, 1480, 1850), 42))
            first = polarity_order(sp, "p")
            for limit in (1, 3, 4, 6):
                offered = []

                def query(d, expected=offered, source=col):
                    self.assertNotIn(d, (10, 740))
                    expected.append(d)
                    return source[d]

                state, _, _ = run(sp, query, first=first, budget=limit)
                self.assertEqual(len(offered), min(limit, 4))
                self.assertEqual(state.box.status, "ambiguous")
                self.assertEqual(state.exhausted, limit >= 4)
            pool, _ = train(cases, c, sp)
            state, steps, _ = run(sp, col.__getitem__, pool)
            self.assertEqual(len(steps), 5 if uid == "U09" else 4)
            self.assertTrue(state.exhausted)
            costs = {d: 1.0 for d in sp.menu}
            costs[370] = 2.0
            self.assertGreaterEqual(minimum(sp, col, costs)[0], 4.0)

    def test_touching_bands_and_genuine_gaps(self):
        sp = Spec()
        self.assertEqual(sp.interval(1.3)[0], 0.985)
        self.assertEqual(sp.interval(0.7)[1], 0.985)
        cols = {d: (1.3, 0.7, 0.7) for d in sp.menu}
        self.assertEqual(bounds(sp, cols).status, "fallback")
        state, steps, _ = run(sp, cols.__getitem__, first=(370, 1480))
        self.assertEqual((state.box.status, len(steps)), ("fallback", 1))
        self.assertEqual(inspect(sp, {370: (1.3, 0.6, 0.7)}).box.status, "mismatch")
        # Check both ends exactly for the entire default signed report grid.
        for t in range(-100000, 100001):
            a, b = sp.interval(t / 10)
            if (a, b) != (
                max(0, 20 * t - 50 - abs(t)) / 200,
                min(2000000, 20 * t + 50 + abs(t)) / 200,
            ):
                self.fail(f"noncanonical endpoints for {t}/10")
        custom = Spec(
            gates=(1, 2),
            drains=(1, 2),
            compliance=(2, 1),
            weights=(0.1, 0.1),
            target=3.0,
            absolute=0.0,
            relative=0.0,
        )
        self.assertEqual(bounds(custom, {1: (0.3, 0.3)}).status, "single")

    def test_exact_weight_and_absolute_ties(self):
        from cryoselect.policy import token

        spec = Spec(
            gates=(1, 2),
            drains=(1, 2),
            compliance=(2, 1),
            weights=(1.0, 1.0),
            cap=1.0,
            target=0.65,
            absolute=0.05,
            relative=0.0,
        )
        self.assertEqual(inspect(spec, {1: (0.7, 0.7), 2: (0.7, 0.7)}).box.status, "single")
        spec = Spec(
            gates=(1, 2),
            drains=(1, 2),
            compliance=(2, 1),
            weights=(0.68, 0.68),
            cap=10.0,
            target=6.25,
            absolute=0.05,
            relative=0.0,
        )
        full = {1: (4.3, 4.3), 2: (4.2, 4.2)}
        self.assertEqual(inspect(spec, full).box.status, "single")
        self.assertEqual(token(spec, 1, full[1]), 3)
        self.assertEqual(bounds(spec, full).lo, 6.25)
        self.assertEqual(bounds(spec, full).hi, 6.25)

    def test_all_refusals_keeps_denominator_and_undefined_regret(self):
        import io
        import tempfile
        from contextlib import redirect_stdout
        from unittest.mock import patch

        from cryoselect.identification import evaluate

        cases, labels = inputs(Path("data/nist"), "etest")
        uid = "etest-nfet_01v8-8392_11_12"
        single = ({uid: cases[uid]}, {uid: labels[uid]})
        Path(".work").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=".work", ignore_cleanup_errors=True) as folder:
            with (
                patch("cryoselect.identification.inputs", return_value=single),
                redirect_stdout(io.StringIO()),
            ):
                evaluate(Path(folder), tracks=("etest",))
            rows = json.loads((Path(folder) / "summary.json").read_text())
        self.assertEqual(len(rows), 2)
        for r in rows:
            self.assertEqual((r["n"], r["decided"], r["refused"], r["lower_bound"]), (1, 0, 1, 2))
            self.assertIsNone(r["mean_regret_decided"])
            self.assertEqual(r["mean_loss"], 0.05)

    def test_scope_and_bad_inputs(self):
        for bad in [Spec(absolute=0.01), Spec(cap=9999.99)]:
            with self.assertRaises(ValueError):
                inspect(bad, {})
        for v in [math.inf, 10000.1, 0.101, True]:
            with self.assertRaises(ValueError):
                inspect(Spec(), {370: (0, 0, v)})
        impossible = inspect(Spec(), {370: (4, 2, 1)})
        self.assertEqual(impossible.box.status, "mismatch")
        self.assertFalse(impossible.exhausted)
        self.assertFalse(impossible.active)
        with self.assertRaises(ValueError):
            minimum(Spec(), {370: (0, 0, 0)})
