import csv
import json
import unittest
from pathlib import Path

from cryoselect.benchmark import benchmark, inputs, train
from cryoselect.core import bounds, certificate
from cryoselect.mdm import parse_mdm
from cryoselect.tiles import TILE, transfer


class NISTTests(unittest.TestCase):
    root = Path("data/nist")

    def test_counts_and_exclusions(self):
        meta = json.loads((self.root / "inventory.json").read_text())
        self.assertEqual(meta["readings"], 1400298)
        self.assertEqual(meta["paired_keys"], 406)
        self.assertEqual(meta["sweep_blocks"], 9346)
        self.assertEqual(meta["errors"], [])
        with (self.root / "layout.csv").open() as f:
            sites = {r["site"]: r for r in csv.DictReader(f)}
        self.assertEqual(len(sites), 288)
        self.assertEqual(sites["17_6"]["status"], "disconnected; no files")
        self.assertEqual(sites["23_4"]["status"], "flagged")
        self.assertEqual(sites["23_4"]["row"], "186")
        self.assertEqual(sites["1_1"]["w_um"], "0.36")
        with (self.root / "sweeps.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 9346)
        self.assertEqual(sum(int(x["points"]) for x in rows), 1400298)
        self.assertEqual({x["temperature"] for x in rows}, {"4 K", "RT"})

    def test_interior_only(self):
        cases, labels = inputs(self.root, "etest")
        c = cases["etest-nfet_01v8-8392_11_12"]
        b = bounds(TILE, c["columns"], exact=True)
        self.assertEqual(b.status, "ambiguous")
        self.assertEqual(b.lo, 77.4)
        self.assertAlmostEqual(b.hi, 242.0)
        self.assertIsNone(certificate(TILE, c["columns"]))
        self.assertEqual(labels[c["id"]]["reference_ua"], 135.45)
        self.assertTrue(set(TILE.menu).isdisjoint(TILE.compliance))

    def test_archived_decisions(self):
        for name, n, accepted, sweeps, first in (
            ("etest", 25, 19, 32, 18),
            ("mpw", 246, 183, 333, 159),
        ):
            cases, labels = inputs(self.root, name)
            self.assertEqual(len(cases), n)
            self.assertFalse(any(c["site"] in ("23_4", "17_6") for c in cases.values()))
            res = benchmark(cases, labels, TILE, methods=("decision", "dense", "fixed-trained"))
            row = res["summary"]["decision"]
            self.assertEqual(
                (row["wrong"], row["decided"], row["sweeps"], row["at_lower_bound"]),
                (0, accepted, sweeps, first),
            )
            self.assertEqual(row["sweeps"], res["summary"]["fixed-trained"]["sweeps"])
            self.assertEqual(res["summary"]["dense"]["decided"], accepted)
            for log in res["replays"]:
                self.assertTrue(all(x["drain_mv"] in TILE.menu for x in log["steps"]))
                self.assertIsNone(log["measured_seconds"])
                self.assertEqual(log["points"], 181 * log["cost"])
            for f in res["folds"]:
                self.assertTrue(all(cases[z]["group"] != f["group"] for z in f["eligible"]))

    def test_temperature_holdout(self):
        rt, _ = inputs(self.root, "rt")
        self.assertTrue(all(c["temp_K"] is None for c in rt.values()))
        self.assertTrue(all(len(train(rt, c, TILE)[0]) == 0 for c in rt.values()))
        hold = transfer(self.root)
        self.assertEqual(len(hold), 4)
        self.assertEqual(sum(x["refused"] for x in hold), 2)
        self.assertTrue(all(x["donors_4K"] > 0 for x in hold))

    def test_column_header_signed_body(self):
        sample = b"""! VERSION = 6.00
BEGIN_DB
 ICCAP_VAR VS 0
 ICCAP_VAR VB 0.75
 ICCAP_VAR VD -0.1
 #VG IG ID IB
 0 1e-8 1e-12 0
 -0.01 1e-9 -2.2e-6 0
END_DB
"""
        (curve,) = parse_mdm(sample)
        self.assertEqual(curve.body, 0.75)
        d, iv = curve.magnitude("p")
        self.assertEqual(d, 100)
        self.assertAlmostEqual(iv[10], 2.2)
        self.assertLess(iv[0], 0)
        for bad in (
            sample[:-8],
            sample.replace(b"#VG IG ID IB", b"#VG IG IG IB"),
            sample.replace(b"-2.2e-6", b"NaN"),
        ):
            with self.assertRaises(ValueError):
                list(parse_mdm(bad))
