"""Lab-side rehearsal of the 4 K protocol from the verified NIST distributions.

The planner receives requests and replies only. There is no intermediate
200 mV transfer in these records. This rehearsal never synthesizes it.
"""

import argparse
import csv
import tempfile
import zipfile
from pathlib import Path

from .benchmark import inputs
from .blind import next_message, record, score, start
from .mdm import parse_mdm
from .sources import NIST, save, verify


def rehearse(source, out, data=Path("data/nist")):
    out.mkdir(parents=True, exist_ok=True)
    lookup = {}
    with (data / "devices.csv").open() as stream:
        for rec in csv.DictReader(stream):
            if rec["use"] == "4 K replay":
                lookup[rec["tile"], rec["family"], rec["site"], rec["curve"]] = rec["member"]
    results = []
    for track, tile, name in (
        ("etest", "ETest", "ETest Tile.zip"),
        ("mpw", "MPW-5", "MPW-5 Test Tile.zip"),
    ):
        cases, labels = inputs(data, track)
        verify(source / name, NIST[name])
        with zipfile.ZipFile(source / name) as archive:
            for uid, c in cases.items():
                key = (tile, c["family"], c["site"])
                pol = c["polarity"]
                s = 1 if pol == "n" else -1
                initial = start(
                    "dry-" + uid,
                    pol,
                    c["w_um"],
                    c["l_um"],
                    family=c["family"],
                    track=track,
                    donors=cases,
                )
                job = initial
                history = []
                while True:
                    request = next_message(job)
                    if request["kind"] == "stop":
                        break
                    # A single MDM contains all body and drain settings. Only the
                    # custodian opens it. Nothing beyond the requested vector leaves.
                    matches = []
                    for sweep in parse_mdm(archive.read(lookup[(*key, "IDVG")])):
                        if sweep.source == sweep.body == 0 and sweep.axis == "VG":
                            d, iv = sweep.magnitude(pol)
                            if s * d == request["vd_mv"]:
                                matches.append(iv)
                    if len(matches) != 1 or list(matches[0]) != list(range(0, 1801, 10)):
                        raise ValueError("missing or repeated requested sweep")
                    reply = dict(
                        state=request["state"],
                        vd_mv=request["vd_mv"],
                        id_ua=[s * matches[0][abs(g)] for g in request["report_vg_mv"]],
                        elapsed_s=None,
                    )
                    history.append(request)
                    job = record(job, reply)
                # Only now materialize the sealed output data in the private work area.
                tmp = Path(".work")
                tmp.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=tmp, ignore_cleanup_errors=True) as folder:
                    (Path(folder) / "IDVD.mdm").write_bytes(archive.read(lookup[(*key, "IDVD")]))
                    result = score(job, request, Path(folder), initial=initial)
                if result["truth"] != (
                    "single" if labels[uid]["reference_ua"] >= 100 else "fallback"
                ):
                    raise RuntimeError("independent reference disagrees")
                results.append(
                    dict(
                        id=uid,
                        track=track,
                        drains_mv=[q["vd_mv"] for q in history],
                        status=request["answer"],
                        sweeps=request["sweeps"],
                        measured_seconds=request["measured_seconds"],
                        **{k: result[k] for k in ("wrong", "refused", "covered", "loss")},
                    )
                )
    save(
        out / "nist_dry_run.json",
        dict(prospective=False, extra_200mv_collected=False, results=results),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, default=Path(".work/nist-dry"))
    args = p.parse_args()
    rehearse(args.source, args.out)
