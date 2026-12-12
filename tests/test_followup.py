"""Protocol edge cases. The two additional probes here use constructed replies."""

import unittest
from pathlib import Path
from unittest.mock import patch

from cryoselect.blind import next_message, record, score, start


class FollowupTests(unittest.TestCase):
    def session(self, followup=True, probe=(-20, -80, -110)):
        initial = start("L", "p", 1.0, 0.3, track="mpw", probe=True, pmos_followup=followup)
        job = initial
        logs = []
        synthetic = {
            -100: (-10, -50, -80),
            -1800: (-40, -100, -155),
            -200: probe,
            -1400: (-35, -95, -150),
        }
        while (q := next_message(job))["kind"] == "request":
            logs.append(q)
            v = q["vd_mv"]
            self.assertLess(v, 0)
            job = record(
                job, dict(state=q["state"], vd_mv=v, id_ua=list(synthetic[v]), elapsed_s=2.0)
            )
        return initial, logs, job, q

    def test_preserves_each_stop_and_duration(self):
        init, logs, job, stop = self.session()
        self.assertEqual(
            [q["phase"] for q in logs], ["primary", "primary", "additional", "pmos_followup"]
        )
        self.assertEqual([q["vd_mv"] for q in logs[-2:]], [-200, -1400])
        self.assertEqual(logs[2]["primary"], stop["primary"])
        self.assertEqual(logs[3]["additional"], stop["additional"])
        self.assertEqual(stop["primary"]["measured_seconds"], 4.0)
        self.assertEqual(stop["additional"]["measured_seconds"], 6.0)
        self.assertEqual(stop["measured_seconds"], 8.0)
        self.assertEqual(stop["points"], 724)
        self.assertEqual(stop["primary"]["action"], "abstain")
        self.assertEqual(stop["additional"]["action"], "abstain")
        self.assertEqual(stop["action"], "single")
        with patch("cryoselect.blind.reference", return_value=110):
            audit = score(job, stop, Path("unread"), initial=init)
        self.assertTrue(audit["refused"])
        self.assertTrue(audit["additional"]["refused"])
        self.assertFalse(audit["pmos_followup"]["refused"])
        self.assertFalse(audit["pmos_followup"]["wrong"])
        with patch("cryoselect.blind.reference", side_effect=AssertionError("early curve")):
            with self.assertRaisesRegex(ValueError, "commitment"):
                score(job, dict(stop, additional={}), Path("sealed"), initial=init)

    def test_no_unrequested_scan(self):
        for followup, probe, answer in [
            (False, (-20, -80, -110), "ambiguous"),
            (True, (-35, -90, -150), "single"),
            (True, (-200, -5, -1), "mismatch"),
        ]:
            _, req, _, stop = self.session(followup, probe)
            self.assertEqual(stop["answer"], answer)
            self.assertEqual(len(req), 3)
            self.assertEqual(stop["primary"]["answer"], "ambiguous")

    def test_pmos_only_and_precommitment(self):
        for pol, probe in (("p", False), ("n", True)):
            with self.assertRaisesRegex(ValueError, "1400 mV"):
                start("X", pol, 1, 0.5, track="mpw", probe=probe, pmos_followup=True)
        _, _, final, _ = self.session()
        with self.assertRaisesRegex(ValueError, "stale"):
            next_message(dict(final, pmos_followup=False))
