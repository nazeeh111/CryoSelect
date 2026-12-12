import unittest
from pathlib import Path
from unittest.mock import patch

from cryoselect.benchmark import acquire, inputs, train
from cryoselect.blind import next_message, record, score, start
from cryoselect.core import Spec


class BlindTests(unittest.TestCase):
    def setUp(self):
        self.cases, self.labels = inputs(Path("data"))
        self.job = start("A", "p", 1.6, 0.35, donors=self.cases)
        self.request = next_message(self.job)
        self.reply = dict(
            state=self.request["state"],
            vd_mv=self.request["vd_mv"],
            id_ua=[-16.65, -169.03, -379.4],
            elapsed_s=None,
        )

    def test_replay_exactly(self):
        for x in self.cases.values():
            state = start("trial", x["polarity"], x["w_um"], x["l_um"], donors=self.cases)
            s = 1 if x["polarity"] == "n" else -1
            while (q := next_message(state))["kind"] == "request":
                self.assertEqual(q["vg_step_mv"], 10 * s)
                col = x["columns"][s * q["vd_mv"]]
                state = record(
                    state,
                    dict(
                        state=q["state"],
                        vd_mv=q["vd_mv"],
                        id_ua=[s * v for v in col],
                        elapsed_s=None,
                    ),
                )
            pool, _ = train(self.cases, x, Spec())
            b, trace, _ = acquire(Spec(), x, pool, "decision")
            self.assertEqual(q["answer"], b.status)
            self.assertEqual(q["sweeps"], len(trace))
            self.assertIsNone(q["measured_seconds"])
            self.assertEqual(
                [s * t["vd_mv"] for t in state["transcript"]], [r["drain_mv"] for r in trace]
            )

    def test_early_refusal_is_consistent_in_both_stop_fields(self):
        c = self.cases["U09"]
        for order, stop_after in (("screened", 5), ("polarity", 4)):
            initial = start("A", "p", c["w_um"], c["l_um"], donors=self.cases, order=order)
            job = initial
            while (q := next_message(job))["kind"] == "request":
                data = c["columns"][-q["vd_mv"]]
                job = record(
                    job,
                    dict(
                        state=q["state"], vd_mv=q["vd_mv"], id_ua=[-y for y in data], elapsed_s=None
                    ),
                )
            self.assertEqual(q["sweeps"], stop_after)
            for msg in (q, q["primary"]):
                self.assertEqual(msg["action"], "abstain")
                self.assertTrue(msg["proved_full_menu_refusal"])
                self.assertIn("continuations", msg["reason"])
            with self.assertRaisesRegex(ValueError, "initial job"):
                score(job, q, Path("sealed"), initial=dict(initial, order="decision"))

    def test_fail_closed(self):
        for mod in (
            dict(vd_mv=100),
            dict(state="wrong"),
            dict(id_ua=[0]),
            dict(elapsed_s=-1),
            dict(final_curve=[1]),
            dict(id_ua=[0, 1, float("inf")]),
        ):
            with self.assertRaises(ValueError):
                record(self.job, dict(self.reply, **mod))
        second = record(self.job, self.reply)
        with self.assertRaises(ValueError):
            record(second, self.reply)
        with self.assertRaises(ValueError):
            next_message(dict(second, budget=3))
        with self.assertRaises(ValueError):
            next_message(dict(second, protocol="different"))
        with patch.object(Path, "read_bytes", side_effect=AssertionError("opened a sealed curve")):
            # Checking the software revision is a local code read. Stub it out
            # so this assertion detects an attempted sealed-input read only.
            with patch("cryoselect.blind.protocol_id", return_value=self.job["protocol"]):
                with self.assertRaises(ValueError):
                    score(self.job, {}, Path("nonexistent"), initial=self.job)

    def test_duration_and_exhaustion(self):
        job = start("T", "n", 1.6, 0.15, 1)
        request = next_message(job)
        response = dict(
            state=request["state"], vd_mv=request["vd_mv"], id_ua=[25, 75, 100], elapsed_s=2.5
        )
        final = record(job, response)
        stop = next_message(final)
        self.assertEqual(stop["answer"], "ambiguous")
        self.assertEqual(stop["measured_seconds"], 2.5)
        with self.assertRaises(ValueError):
            record(final, response)
        with self.assertRaises(ValueError):
            score(final, dict(stop, answer="single"), Path("nonexistent"), initial=job)

    def test_sealed_range_is_enforced_on_every_sample(self):
        job = start("T", "n", 1.6, 0.15, 1)
        q = next_message(job)
        state = record(
            job, dict(state=q["state"], vd_mv=q["vd_mv"], id_ua=[25.0, 75.0, 100.0], elapsed_s=None)
        )
        stop = next_message(state)
        # The out-of-range point is outside the three scored crossings.
        invalid = "Vd_src,Vg_src,Id,Ig\n" + "".join(
            f"{i / 100:.2f},1.11,{0.011 if i == 101 else 0.0001},0\n" for i in range(186)
        )
        with (
            patch("cryoselect.blind.protocol_id", return_value=job["protocol"]),
            patch.object(Path, "read_bytes", return_value=invalid.encode()),
        ):
            with self.assertRaisesRegex(ValueError, "sealed reference exceeds"):
                score(state, stop, Path("unused"), initial=job)
