import unittest
from pathlib import Path
from unittest.mock import patch

from cryoselect.benchmark import inputs
from cryoselect.blind import next_message, record, score, start


class ExtraProbeTests(unittest.TestCase):
    def setUp(self):
        self.cases, _ = inputs(Path("data/nist"), "etest")
        self.case = self.cases["etest-nfet_01v8-8392_11_12"]

    def complete_endpoints(self, extra):
        job = start(
            "new",
            "n",
            0.42,
            0.15,
            donors=self.cases,
            track="etest",
            family="nfet_01v8",
            probe=extra,
        )
        orig = job
        for _ in range(2):
            msg = next_message(job)
            self.assertEqual(msg["phase"], "primary")
            self.assertEqual(msg["points"], 181)
            self.assertEqual(msg["temp_K"], 4)
            d = msg["vd_mv"]
            job = record(
                job,
                dict(
                    state=msg["state"], vd_mv=d, id_ua=list(self.case["columns"][d]), elapsed_s=2.0
                ),
            )
        return orig, job

    def test_optional_probe_lock(self):
        _, primary = self.complete_endpoints(False)
        self.assertEqual(next_message(primary)["answer"], "ambiguous")
        initial, extended = self.complete_endpoints(True)
        msg = next_message(extended)
        self.assertEqual(msg["primary"], next_message(primary)["primary"])
        self.assertEqual((msg["phase"], msg["vd_mv"]), ("additional", 200))
        # Synthetic example only. No archive response is substituted here.
        reply = dict(state=msg["state"], vd_mv=200, id_ua=[55.0, 100.0, 155.0], elapsed_s=1.5)
        final = record(extended, reply)
        stop = next_message(final)
        self.assertEqual(stop["sweeps"], 3)
        self.assertEqual(stop["primary"]["sweeps"], 2)
        self.assertEqual(stop["answer"], "single")
        self.assertEqual(stop["primary"]["answer"], "ambiguous")
        self.assertEqual(stop["measured_seconds"], 5.5)
        with self.assertRaises(ValueError):
            record(final, reply)
        with self.assertRaisesRegex(ValueError, "initial job"):
            score(final, stop, Path("missing"), initial=dict(initial, width_um=0.43))

        def reference_csv(path):
            vg = float(path.stem.split("Vg")[1].replace("p", "."))
            return (
                "Vd_src,Vg_src,Id,Ig\n"
                + "".join(f"{i * 0.025},{vg},0.00015,0\n" for i in range(73))
            ).encode()

        with (
            patch("cryoselect.blind.protocol_id", return_value=final["protocol"]),
            patch.object(Path, "read_bytes", reference_csv),
        ):
            audit = score(final, stop, Path("sealed"), initial=initial)
        self.assertTrue(audit["refused"])
        self.assertFalse(audit["additional"]["refused"])
        self.assertFalse(audit["additional"]["wrong"])

    def test_no_extension_after_proof(self):
        job = start("X", "p", 1.0, 0.35, track="mpw", probe=True)
        while (msg := next_message(job))["kind"] == "request":
            self.assertLess(msg["vd_mv"], 0)
            self.assertEqual(msg["phase"], "primary")
            job = record(
                job,
                dict(
                    state=msg["state"],
                    vd_mv=msg["vd_mv"],
                    id_ua=[-60.0, -150.0, -300.0],
                    elapsed_s=None,
                ),
            )
        self.assertEqual(msg["answer"], "single")
        self.assertLessEqual(msg["sweeps"], 2)

    def test_invalid_track_family_and_probe(self):
        for kwargs in (
            dict(probe=True),
            dict(track="mpw", family="pfet_01v8"),
            dict(track="mpw", probe=True, budget=1),
            dict(track="rt"),
        ):
            with self.assertRaises(ValueError):
                start("Z", "n", 1.0, 0.15, **kwargs)
