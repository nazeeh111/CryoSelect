"""Separate NIST endpoint-sweep benchmark. Gates and drains in mV, currents in uA."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from .benchmark import benchmark, export, inputs, summarize
from .core import Spec, assess
from .nist import inventory_nist
from .policy import catalogue, extract_elr, run
from .sources import save, write_csv

# 1.8 V rail with 16 kilohm pull resistors. All compliance points are
# present in both output grids (20 and 25 mV spacing). None can be queried.
TILE = Spec(
    gates=(1200, 1500, 1800),
    drains=(100, 200, 600, 1400, 1800),
    available=(100, 1800),
    compliance=(1400, 600, 200),
)
METHODS = (
    "grid",
    "high-first",
    "fixed-trained",
    "elr",
    "elr-guarded",
    "uncertainty",
    "decision",
    "dense",
)
TRACKS = ("etest", "mpw", "rt")


def build(folder, out):
    """First inventory every group, then select only same-rail ties."""
    grouped = inventory_nist(folder, out)
    raw = defaultdict(dict)
    cohorts = defaultdict(list)
    labels = defaultdict(list)
    counts = Counter()
    for key, curves in sorted(grouped.items()):
        tile, family, site, w, length, mult, temp = key
        if "01v8" not in family or (tile == "MPW-5" and site == "23_4"):
            continue
        track = "rt" if temp == "RT" else "etest" if tile == "ETest" else "mpw"
        pol = family[0]
        uid = f"{track}-{family}-{site}"
        col, row = {}, {}
        for sweep in curves:
            if sweep.body != 0 or sweep.source != 0:
                continue
            fixed, iv = sweep.magnitude(pol)
            target = col if sweep.axis == "VG" else row
            if fixed in target:
                raise ValueError(f"{uid} repeated zero-body bias")
            target[fixed] = iv
        if sorted(col) != list(TILE.menu) or any(
            list(vec) != list(range(0, 1801, 10)) for vec in col.values()
        ):
            raise ValueError("different acquisition menu " + uid)
        if not set(TILE.gates).issubset(row):
            raise ValueError("missing reference gate " + uid)
        columns = {str(d): [round(vec[g], 1) for g in TILE.gates] for d, vec in col.items()}
        cohorts[track].append(
            dict(
                id=uid,
                group=f"{pol}-{w:g}x{length:g}",
                polarity=pol,
                family=family,
                study=track,
                temp_K=None if temp == "RT" else 4,
                w_um=w,
                l_um=length,
                site=site,
                columns=columns,
                points_per_sweep=181,
                elr=extract_elr(100, list(col[100]), list(col[100].values())),
            )
        )
        values = [
            row[g][d] / wt
            for g, d, wt in zip(TILE.gates, TILE.compliance, TILE.weights, strict=True)
        ]
        labels[track].append(
            dict(
                id=uid,
                reference_ua=round(min(values), 8),
                bottleneck=1 + values.index(min(values)),
                n_sealed=len(row),
                n_swept=sum(map(len, row.values())),
            )
        )
        raw[track][uid] = {g: list(y.items()) for g, y in row.items()}
        counts[track] += 1
    if counts != {"etest": 25, "mpw": 246, "rt": 4}:
        raise ValueError(f"unexpected cohort {counts}")
    for t in TRACKS:
        save(out / (t + "_inputs.json"), cohorts[t])
        save(out / (t + "_scores.json"), labels[t])
    save(out / "spec.json", asdict(TILE))
    return raw


def transfer(data):
    """A strict temperature holdout. Freeze ordering from MPW only, omit W/L matches."""
    cold, _ = inputs(data, "mpw")
    rt, refs = inputs(data, "rt")
    rows = []
    for uid, c in rt.items():
        donors = [
            x for x in cold.values() if x["family"] == c["family"] and x["group"] != c["group"]
        ]
        pool = catalogue(TILE, [x["columns"] for x in donors])
        box, trace = run("decision", TILE, lambda d, case=c: (case["columns"][d], None), pool)
        rows.append(
            dict(
                id=uid,
                study="RT reference",
                donors_4K=len(donors),
                held_group=c["group"],
                steps=trace,
                status=box.status,
                reference_ua=refs[uid]["reference_ua"],
                **assess(TILE, box, refs[uid]["reference_ua"]),
            )
        )
    return rows


def evaluate(data, out, spice=False, raw=None):
    out.mkdir(parents=True, exist_ok=True)
    summary = []
    for t in TRACKS:
        cases, labels = inputs(data, t)
        result = benchmark(cases, labels, TILE, METHODS, spice=spice, raw=raw[t] if raw else None)
        export(result, out / t)
        for m, values in result["summary"].items():
            summary.append(dict(track=t, method=m, **values))
        logs = result["replays"]
        by_family = []
        for family in sorted({x["family"] for x in cases.values()}):
            for m in METHODS:
                group = [r for r in logs if r["method"] == m and cases[r["id"]]["family"] == family]
                by_family.append(dict(family=family, method=m, **summarize(group)))
        write_csv(out / t / "families.csv", by_family)
        print(t, result["summary"]["decision"], flush=True)
    save(out / "temperature_holdout.json", transfer(data))
    write_csv(out / "summary.csv", summary)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path)
    p.add_argument("--data", type=Path, default=Path("data/nist"))
    p.add_argument("--out", type=Path, default=Path(".work/tiles"))
    p.add_argument("--spice", action="store_true")
    p.add_argument(
        "--build", action="store_true", help="write derived locks into the data directory"
    )
    args = p.parse_args()
    if args.build and not args.raw:
        p.error("--build requires --raw")
    raw = None
    if args.raw:
        target = args.data if args.build else args.out / "reconstructed"
        raw = build(args.raw, target)
        if not args.build:
            for f in target.iterdir():
                if f.is_file() and f.read_bytes() != (args.data / f.name).read_bytes():
                    raise RuntimeError("inventory drift " + f.name)
    evaluate(args.data, args.out, args.spice, raw)


if __name__ == "__main__":
    main()
