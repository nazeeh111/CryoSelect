"""The custom plan has exact decimal semantics and no training pool."""

import json
import subprocess
import sys
import unittest
from decimal import Decimal
from fractions import Fraction as F
from io import StringIO
from pathlib import Path

from cryoselect.planning import DecimalSpec, plan
from scripts import verify_minimum


def ask(spec, seen, method="decision", budget=1):
    raw = '{"spec":' + spec + ',"seen":' + seen + ',"budget":' + str(budget) + "}"
    return plan(StringIO(raw), method)


class DecimalPlan(unittest.TestCase):
    def test_inclusive_threshold_and_just_below(self):
        exact = '{"absolute":0,"relative":0}'
        tie = ask(exact, '{"370":[25,75,100]}')
        self.assertEqual(tie["action"], "single")
        below = ask(exact, '{"370":[25,75,99.999999999999999]}')
        self.assertEqual(below["action"], "fallback")
        self.assertLess(F(below["interval_ua_exact"][1]), 100)
        self.assertGreater(below["worst_loss"]["single"], 0)
        higher = ask(
            '{"absolute":0,"relative":0,"target":100.000000000000001}', '{"370":[25,75,100]}'
        )
        self.assertEqual(higher["action"], "fallback")
        self.assertGreater(F(higher["target_ua_exact"]), 100)

    def test_no_silent_collapse_of_a_band_or_contradiction(self):
        tiny = ask('{"absolute":1e-15,"relative":0}', '{"370":[25,75,100]}')
        self.assertEqual((tiny["status"], tiny["action"]), ("ambiguous", "abstain"))
        self.assertLess(tiny["interval_ua"][0], 100)
        self.assertGreater(tiny["interval_ua"][1], 100)
        broken = ask(
            '{"absolute":0,"relative":0}',
            '{"370":[25,75,100],"740":[25,75,99.999999999999999]}',
            budget=2,
        )
        self.assertEqual((broken["status"], broken["action"]), ("mismatch", "abstain"))
        self.assertEqual(broken["interval_ua_exact"], [None, None])

    def test_exact_screening_and_budget(self):
        seen = '{"370":[100,100,100]}'
        spec = '{"relative":0,"absolute":0.25,"weights":[0.25,0.75,0.9975]}'
        self.assertEqual(ask(spec, seen, "screened")["action"], "single")
        near = spec.replace('"absolute":0.25', '"absolute":0.250000000000001')
        partial = ask(near, seen, "screened")
        self.assertEqual(partial["status"], "ambiguous")
        self.assertFalse(partial["certified"])
        self.assertLess(F(partial["interval_ua_exact"][0]), 100)
        self.assertEqual(partial["action"], "abstain")
        for settings, data in [
            ("{}", '{"370":[25,75,99.999999999999999]}'),
            ('{"cap":10000.000000000000001}', seen),
            ('{"absolute":0.049999999999999999}', seen),
        ]:
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                ask(settings, data, "screened")

    def test_uncertainty_uses_exact_widths_before_lattice_ties(self):
        spec = (
            '{"drains":[100,200,300],"compliance":[100,200,300],'
            '"cap":99.999999999999999,"target":60,"absolute":0,"relative":0}'
        )
        y = "49.999999999999999"
        seen = '{"200":[' + ",".join([y] * 3) + "]}"
        self.assertLess(3 * F(y) ** 2, 3 * 50**2)
        self.assertEqual(ask(spec, seen, "uncertainty", 2)["request_drain_mv"], 300)
        high = seen[:-1] + ',"300":[55,55,55]}'
        low = seen[:-1] + ',"100":[40,40,40]}'
        self.assertEqual(ask(spec, high, "uncertainty", 2)["action"], "fallback")
        self.assertEqual(ask(spec, low, "uncertainty", 2)["action"], "abstain")

        tie_spec = spec.replace("99.999999999999999", "100")
        self.assertEqual(ask(tie_spec, "{}", "uncertainty")["request_drain_mv"], 200)
        tied = ask(tie_spec, seen.replace(y, "50"), "uncertainty", 2)
        self.assertEqual(tied["request_drain_mv"], 100)

    def test_available_must_not_silently_expand_the_menu(self):
        command = [sys.executable, "-B", "-S", "-m", "cryoselect", "plan", "--method", "screened"]
        for menu in (False, None, 0, "", {}, [], True, 370):
            job = json.dumps({"spec": {"available": menu}, "seen": {}})
            with self.subTest(menu=menu):
                process = subprocess.run(
                    command,
                    input=job,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual((process.returncode, process.stdout), (2, ""))
                self.assertIn("spec.available", process.stderr)
                self.assertNotIn("Traceback", process.stderr)
        self.assertEqual(ask("{}", "{}", "screened")["request_drain_mv"], 1480)
        limited = '{"available":[10,370]}'
        self.assertEqual(ask(limited, "{}", "screened")["request_drain_mv"], 370)
        for method in ("decision", "screened", "uncertainty", "direct", "grid"):
            with self.subTest(method=method):
                self.assertIn(ask(limited, "{}", method)["request_drain_mv"], (10, 370))

    def test_exact_signed_extremes_against_exhaustive_reports(self):
        reports = [F(k, 10) for k in range(-10, 11)]
        for relative in (0, 0.05, 0.9):
            spec = DecimalSpec(cap=1, target=0.2, absolute=0.05, relative=relative)
            for step in range(101):
                current = F(step, 100)
                covering = [
                    y for y in reports if abs(current - y) <= spec.absolute + spec.relative * abs(y)
                ]
                self.assertEqual(spec.extreme(current, False), min(covering))
                self.assertEqual(spec.extreme(current, True), max(covering))

    def test_invalid_shapes_and_numbers(self):
        for text in [
            "[]",
            '{"spec":{},"seen":[]}',
            '{"spec":{},"seen":{"370":true}}',
            '{"spec":{"target":1e500},"seen":{}}',
            '{"spec":{},"seen":{},"seen":{}}',
            '{"spec":{"weights":[1,1,false]},"seen":{}}',
            '{"spec":{},"seen":{"370":[0,true,20]}}',
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                plan(StringIO(text), "screened")

    def test_budget_and_screened_refusal_are_different(self):
        cases = json.loads(Path("data/uta_inputs.json").read_text())
        full = next(c["columns"] for c in cases if c["id"] == "U09")
        steps = {d: full[d] for d in ("370", "1110", "1480", "1850")}
        complete = ask("{}", json.dumps(steps), "screened", 6)
        self.assertTrue(complete["proved_full_menu_refusal"])
        self.assertEqual(complete["action"], "abstain")
        remaining = {"370": steps["370"]}
        partial = ask("{}", json.dumps(remaining), "screened", 1)
        self.assertFalse(partial["proved_full_menu_refusal"])
        self.assertEqual(partial["action"], "abstain")
        for method in ("screened", "grid", "direct", "decision", "uncertainty"):
            pending = ask("{}", json.dumps(remaining), method, 2)
            self.assertEqual(pending["action"], "measure")
            self.assertNotIn(str(pending["request_drain_mv"]), remaining)

    def test_all_public_records_against_independent_integer_verdict(self):
        nist = json.loads(Path("data/nist/spec.json").read_text())
        count = 0
        for track, (_, limits) in verify_minimum.SCOPES.items():
            folder = Path("data") if track == "uta" else Path("data/nist")
            spec = {} if track == "uta" else nist
            for record in json.loads((folder / f"{track}_inputs.json").read_text()):
                columns = record["columns"]
                received = ask(json.dumps(spec), json.dumps(columns), "screened", len(columns))
                integer = verify_minimum.units(json.loads(json.dumps(columns), parse_float=Decimal))
                self.assertEqual(received["status"], verify_minimum.verdict(integer, limits))
                self.assertTrue(received["stop"])
                count += 1
        self.assertEqual(count, 293)
