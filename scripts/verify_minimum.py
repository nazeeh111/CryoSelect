"""Independent integer check of the published three-verdict lower bounds.

Uses no planner functions or simulator. Currents in inequalities have units
of 1/200 microampere. Measurement reports have units of 1/10 microampere.
Only the study-specific menu, thresholds and default bands are checked.
"""

import json
from decimal import Decimal
from itertools import combinations
from pathlib import Path

CAP = 2_000_000
TARGETS = (5_000, 15_000, 20_000)
SCOPES = {
    "etest": ((100, 1800), (1400, 600, 200)),
    "mpw": ((100, 1800), (1400, 600, 200)),
    "uta": ((10, 370, 740, 1110, 1480, 1850), (1480, 740, 370)),
}


def read(path):
    return json.loads(Path(path).read_text(), parse_float=Decimal)


def units(columns):
    def tenth(x):
        q = int(10 * x)
        if 10 * x != q or abs(q) > 100_000:
            raise ValueError("invalid report grid")
        return q

    return {int(d): tuple(tenth(v) for v in col) for d, col in columns.items()}


def samples(columns):
    # Unlike the planner, compare all ordered pairs directly.
    if any(len(col) != 3 for col in columns.values()):
        raise ValueError("missing mode")
    return [
        (i, d, max(0, 20 * q - 50 - abs(q)), min(CAP, 20 * q + 50 + abs(q)))
        for d, col in columns.items()
        for i, q in enumerate(col)
    ]


def interval(reports, i, d):
    lo = max([0] + [a for j, e, a, _ in reports if j <= i and e <= d])
    hi = min([CAP] + [b for j, e, _, b in reports if j >= i and e >= d])
    if lo > hi:
        raise ValueError("inconsistent transcript")
    return lo, hi


def verdict(columns, limits):
    reports = samples(columns)
    for i, d, _, _ in reports:
        interval(reports, i, d)
    modes = [interval(reports, i, d) for i, d in enumerate(limits)]
    if any(hi < t for (_, hi), t in zip(modes, TARGETS, strict=True)):
        return "fallback"
    if all(lo >= t for (lo, _), t in zip(modes, TARGETS, strict=True)):
        return "single"
    return "ambiguous"


def verify_refusal(known, menu, limits):
    # Invert each piece of the two integer band endpoints algebraically.
    # No grid search, tolerance, interpolation or float arithmetic is needed.
    above, below = known.copy(), known.copy()
    for d in set(menu) - set(known):
        pairs = [interval(samples(known), i, d) for i in range(3)]
        above[d] = tuple(min(100_000, (hi + 50) // 19) for _, hi in pairs)
        below[d] = tuple(-((50 - lo) // (21 if lo >= 50 else 19)) for lo, _ in pairs)
    if any(verdict(alt, limits) != "ambiguous" for alt in (above, below)):
        raise ValueError("a missing measurement could still decide")


def check_certificate(cert, columns, menu, limits):
    if set(columns) != set(menu) or verdict(columns, limits) != cert["status"]:
        raise ValueError("wrong full status")
    cost = cert["min_sweeps"]
    known = {d: columns[d] for d in cert["subset_mv"]}
    if len(known) != cost or verdict(known, limits) != cert["status"]:
        raise ValueError("insufficient subset")
    if cert["status"] != "ambiguous":
        # Without any report, both the all-zero and cap tables are possible.
        if cost != 1 or verdict({}, limits) != "ambiguous":
            raise ValueError("unexpected sign certificate")
        return 0
    verify_refusal(known, menu, limits)
    # Necessity: materialize the conflicting transcript for every cheaper
    # prefix. Its reports must exactly match the archive on the prefix.
    cheaper = {tuple(s) for k in range(cost) for s in combinations(menu, k)}
    count = len(cheaper)
    for w in cert["cheaper_alternatives"]:
        kept = tuple(w["seen_mv"])
        cheaper.remove(kept)
        alt = units(w["alternative_ua"])
        if set(alt) != set(menu) - set(kept) or w["cost"] != len(kept):
            raise ValueError("a witness overwrote an observation")
        alt.update({d: columns[d] for d in kept})
        if verdict(alt, limits) != w["verdict"] or w["verdict"] not in ("single", "fallback"):
            raise ValueError("a cheaper subset lacks a contrary completion")
    if cheaper:
        raise ValueError("missing contrary completion")
    return count


def verify():
    root = Path("results/identification")
    certs = read(root / "certificates.json")
    replays = read(root / "replays.json")
    totals = read(root / "summary.json")
    if len(certs) != 293 or len(replays) != 586 or len(totals) != 6:
        raise ValueError("incomplete archive")
    witnesses = 0
    for track, (menu, limits) in SCOPES.items():
        folder = Path("data" if track == "uta" else "data/nist")
        cases = {r["id"]: units(r["columns"]) for r in read(folder / (track + "_inputs.json"))}
        archive = {c["id"]: c for c in certs if c["track"] == track}
        if set(archive) != set(cases):
            raise ValueError("incomplete certificate records")
        lower = sum(c["min_sweeps"] for c in archive.values())
        for uid, cert in archive.items():
            witnesses += check_certificate(cert, cases[uid], menu, limits)
        for method in ("screened", "polarity"):
            logs = {r["id"]: r for r in replays if r["track"] == track and r["method"] == method}
            if set(logs) != set(cases):
                raise ValueError("incomplete replay")
            spent = 0
            for uid, r in logs.items():
                prefix = {}
                for step in r["steps"]:
                    d = step["drain_mv"]
                    if d in prefix or d not in menu:
                        raise ValueError("illegal request")
                    prefix[d] = cases[uid][d]
                    if verdict(prefix, limits) != step["status"]:
                        raise ValueError("wrong prefix verdict")
                cost = archive[uid]["min_sweeps"]
                if (
                    cost != r["lower_bound"]
                    or len(prefix) < cost
                    or len(prefix) != r["cost"]
                    or verdict(prefix, limits) != r["status"]
                    or r["status"] != archive[uid]["status"]
                ):
                    raise ValueError("replay failed the integer check")
                if r["status"] == "ambiguous":
                    verify_refusal(prefix, menu, limits)
                spent += len(prefix)
            [t] = [t for t in totals if t["track"] == track and t["method"] == method]
            if (t["lower_bound"], t["sweeps"]) != (lower, spent):
                raise ValueError("cohort accounting drift")
            print(track, method, "minimum", lower, "sweeps purchased", spent)
    print(
        "Integer proof check passed on",
        len(certs),
        "records and",
        witnesses,
        "contrary completions.",
    )


if __name__ == "__main__":
    verify()
