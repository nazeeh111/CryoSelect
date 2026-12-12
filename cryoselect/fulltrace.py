"""Post-lock scope check using every gate reading at every permitted drain.

The decision and reference are unchanged. A stronger class imposes order
all the way to zero gate, with no extra condition at zero gate. Any contradiction
is reported as mismatch before inspecting the decision interval.
"""

import argparse
import csv
import math
import zipfile
from collections import Counter
from pathlib import Path

from .benchmark import inputs
from .core import Spec, bounds, normalized
from .mdm import parse_mdm
from .sources import NIST, read_csv, uta_hashes, verify, write_csv
from .tiles import TILE


def envelopes(spec, columns, gates, rounded=True):
    """Cumulative predecessor/successor bounds with non-target rows retained."""
    if (
        set(columns) != set(spec.menu)
        or not set(spec.gates) <= set(gates)
        or list(gates) != sorted(set(gates))
    ):
        raise ValueError("wrong gate or drain axis")
    if any(len(col) != len(gates) for col in columns.values()):
        raise ValueError("ragged trace")
    # Project order along each measured column. Propagate along drain by
    # comparing all measured predecessors at that same gate index.
    lowers, uppers = {}, {}
    for d, values in columns.items():
        intervals = [spec.interval(round(x, 1) if rounded else x) for x in values]
        a, b = map(list, zip(*intervals, strict=True))
        for i in range(1, len(gates)):
            a[i] = max(a[i], a[i - 1])
        for i in reversed(range(len(gates) - 1)):
            b[i] = min(b[i], b[i + 1])
        lowers[d], uppers[d] = a, b
    # Consistency at all measured nodes is sufficient: conflicting unmeasured
    # nodes would have a measured predecessor and successor witnessing the clash.
    running = [0.0] * len(gates)
    for d in sorted(columns):
        for j, gate in enumerate(gates):
            running[j] = max(running[j], lowers[d][j])
            if running[j] > uppers[d][j]:
                return dict(
                    status="mismatch", lo=None, hi=None, conflict_drain_mv=d, conflict_gate_mv=gate
                )
    mode_lo, mode_hi = [], []
    for g, d, w in zip(spec.gates, spec.compliance, spec.weights, strict=True):
        i = gates.index(g)
        mode_lo.append(
            normalized(max((a[i] for bias, a in lowers.items() if bias <= d), default=0.0), w)
        )
        mode_hi.append(
            normalized(min((b[i] for bias, b in uppers.items() if bias >= d), default=spec.cap), w)
        )
    low, high = min(mode_lo), min(mode_hi)
    status = "single" if low >= spec.target else "fallback" if high < spec.target else "ambiguous"
    return dict(status=status, lo=low, hi=high, conflict_drain_mv=None, conflict_gate_mv=None)


def analyze(track, case, labels, spec, cols):
    gates = tuple(range(0, spec.gates[-1] + 1, 10))
    small = bounds(spec, case["columns"])
    if any(
        tuple(round(col[g // 10], 1) for g in spec.gates) != case["columns"][d]
        for d, col in cols.items()
    ):
        raise ValueError("full curves disagree with the public projection")
    rows = []
    for rounded in (True, False):
        full = envelopes(spec, cols, gates, rounded)
        if rounded and full["status"] != "mismatch":
            if full["lo"] < small.lo - 1e-7 or full["hi"] > small.hi + 1e-7:
                raise RuntimeError("non-nested intervals")
        interval = full["status"] != "mismatch"
        decided = full["status"] in ("single", "fallback")
        y = labels[case["id"]]["reference_ua"]
        if not math.isfinite(y):
            raise ValueError("missing score")
        rows.append(
            dict(
                track=track,
                id=case["id"],
                inputs="rounded" if rounded else "original",
                status_three=small.status,
                lo_three=small.lo,
                hi_three=small.hi,
                readings=len(cols) * len(gates),
                **full,
                covered=interval and full["lo"] <= y <= full["hi"],
                wrong=decided and ((full["status"] == "single") != (y >= spec.target)),
            )
        )
    return rows


def nist_records(directory, data):
    with (data / "nist/devices.csv").open() as stream:
        index = list(csv.DictReader(stream))
    for track, source, name in (
        ("etest", "ETest", "ETest Tile.zip"),
        ("mpw", "MPW-5", "MPW-5 Test Tile.zip"),
    ):
        cases, labels = inputs(data / "nist", track)
        verify(directory / name, NIST[name])
        seen = set()
        with zipfile.ZipFile(directory / name) as z:
            for row in index:
                if row["tile"] != source or row["curve"] != "IDVG" or row["use"] != "4 K replay":
                    continue
                uid = f"{track}-{row['family']}-{row['site']}"
                case = cases[uid]
                cols = {}
                for sweep in parse_mdm(z.read(row["member"])):
                    if sweep.body == sweep.source == 0:
                        d, iv = sweep.magnitude(case["polarity"])
                        if list(iv) != list(range(0, 1801, 10)) or d in cols:
                            raise ValueError("unexpected gate trace")
                        cols[d] = list(iv.values())
                if uid in seen:
                    raise ValueError("duplicate input")
                seen.add(uid)
                yield from analyze(track, case, labels, TILE, cols)
        if seen != set(cases):
            raise ValueError("incomplete NIST trace set")


def uta_records(directory, data):
    cases, labels = inputs(data)
    hashes = uta_hashes(data / "uta_blobs.txt")
    with (data / "uta_sweeps.csv").open() as stream:
        index = list(csv.DictReader(stream))
    for uid, case in cases.items():
        cols = {}
        for r in index:
            if r["device"] != uid or r["axis"] != "Vg":
                continue
            path = directory / r["source"]
            content = verify(path, hashes[r["source"]], git=True)
            _, d, vec = read_csv(content, case["polarity"], path.name)
            if d in cols:
                raise ValueError("duplicate UTA trace")
            cols[d] = vec
        yield from analyze("uta", case, labels, Spec(), cols)


def summary(rows):
    out = []
    for track in ("etest", "mpw", "uta"):
        for kind in ("rounded", "original"):
            group = [x for x in rows if x["track"] == track and x["inputs"] == kind]
            if not group:
                raise ValueError("missing group")
            count = Counter(r["status"] for r in group)
            uncertain = Counter(r["status"] for r in group if r["status_three"] == "ambiguous")
            out.append(
                dict(
                    track=track,
                    inputs=kind,
                    n=len(group),
                    calls=count["single"] + count["fallback"],
                    mismatch=count["mismatch"],
                    ambiguous=count["ambiguous"],
                    wrong=sum(x["wrong"] for x in group),
                    covered=sum(x["covered"] for x in group),
                    refusals_resolved=uncertain["single"] + uncertain["fallback"],
                    refusals_inconsistent=uncertain["mismatch"],
                    refusals_still_ambiguous=uncertain["ambiguous"],
                )
            )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("nist", type=Path)
    p.add_argument("uta", type=Path)
    p.add_argument("--out", type=Path, default=Path(".work/fulltrace"))
    args = p.parse_args()
    rows = list(nist_records(args.nist, Path("data"))) + list(uta_records(args.uta, Path("data")))
    totals = summary(rows)
    write_csv(args.out / "records.csv", rows)
    write_csv(args.out / "summary.csv", totals)
    print((args.out / "summary.csv").read_text())
