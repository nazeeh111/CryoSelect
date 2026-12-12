"""4 K nonidentification even after retaining all 362 transfer readings."""

import argparse
import csv
import json
import subprocess
import tempfile
import zipfile
from dataclasses import replace
from pathlib import Path

from .benchmark import inputs
from .core import bounds
from .mdm import parse_mdm
from .sources import NIST, save, verify, write_csv
from .spice import deck, executable, pwl, simulate, validate
from .tiles import TILE

SITE = "etest-nfet_01v8-8392_11_12"
GATES = tuple(range(10, 1801, 10))
WEIGHTS = {"late4": (0.0, 0.02, 0.15, 0.65, 1.0), "early4": (0.0, 0.60, 0.85, 0.97, 1.0)}


def fit(cols):
    """Project both complete endpoint curves into order bands. No output files."""
    spec = replace(
        TILE,
        gates=GATES,
        drains=TILE.menu,
        available=(),
        compliance=(100,) * len(GATES),
        weights=(1.0,) * len(GATES),
    )
    if any(abs(y[0]) > spec.absolute for y in cols.values()):
        raise ValueError("zero gate cannot anchor at zero")
    band = bounds(spec, {d: v[1:] for d, v in cols.items()})
    if band.status == "mismatch":
        raise ValueError("no monotone fit to all gate samples")
    mid = band.center()
    fitted = {d: [0.0] + [r[k] for r in mid] for k, d in enumerate(TILE.menu)}
    err = max(
        abs(a - b) / (TILE.absolute + TILE.relative * abs(b))
        for d in cols
        for a, b in zip(fitted[d], cols[d], strict=True)
    )
    if err > 1 + 1e-8:
        raise RuntimeError("inconsistent fit")
    return fitted, err


def surface(fitted, weights):
    """Interpolate in gate on each boundary, then use a nonlinear drain fraction."""
    if not (list(weights) == sorted(weights) and weights[0] == 0 and weights[-1] == 1):
        raise ValueError("invalid drain weight")
    lo, hi = fitted[100], fitted[1800]
    full = [[(1 - x) * u + x * v for x in weights] for u, v in zip(lo, hi, strict=True)]
    return [full[g // 10] for g in TILE.gates]


def endpoint_card(fitted, weights):
    parts = []
    for d, amps in fitted.items():
        fraction = weights if d == 1800 else [1 - z for z in weights]
        a = pwl("d", TILE.drains, fraction, 1)
        b = pwl("g", GATES, amps[1:], 1)
        # Split only between parameters for short physical SPICE lines.
        tokens = b.split(",")
        line = ",\n+ ".join(",".join(tokens[i : i + 8]) for i in range(0, len(tokens), 8))
        parts.append(a + "*\n+ " + line)
    return (
        "* 4 K ETest 8392_11_12. Endpoint fit, source and body tied.\n"
        ".subckt CELL d g s\nBfit d s I=1e-6*(\n+ " + " +\n+ ".join(parts) + ")\n.ends CELL\n"
    )


def check_dc(include, fitted):
    test = """Endpoint consistency verification
.include device.inc
Vg g 0 0
Vlo l 0 0.1
Vhi h 0 1.8
Xlo l g 0 CELL
Xhi h g 0 CELL
.control
set wr_singlescale
set numdgt=15
dc Vg 0 1.8 0.01
wrdata dc.dat i(vlo) i(vhi)
quit
.endc
.end
"""
    Path(".work").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=".work", ignore_cleanup_errors=True) as d:
        tmp = Path(d)
        (tmp / "device.inc").write_text(include)
        (tmp / "end.cir").write_text(test)
        p = subprocess.run(
            executable() + ["-n", "-b", "end.cir"],
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if p.returncode or not (tmp / "dc.dat").is_file():
            raise RuntimeError((p.stdout + p.stderr)[-1200:])
        rows = [list(map(float, x.split())) for x in (tmp / "dc.dat").read_text().splitlines()]
    if len(rows) != 181 or any(
        len(r) != 3 or abs(r[0] - i * 0.01) > 1e-8 for i, r in enumerate(rows)
    ):
        raise RuntimeError("invalid simulated gate sweep")
    deviations = [
        abs(-r[j + 1] * 1e6 - fitted[bias][i])
        for i, r in enumerate(rows)
        for j, bias in enumerate(TILE.menu)
    ]
    if not all(e < 1e-4 for e in deviations):
        raise RuntimeError("SPICE disagrees with the full endpoint fits")
    return max(deviations)


def witness(data, out, spice=False):
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((data / "anchors.json").read_text())
    fitted = {int(k): v for k, v in summary["fit"].items()}
    if summary["id"] != SITE:
        raise ValueError("record mismatch")
    report = {
        "id": SITE,
        "checked_gate_points": 362,
        "models": {},
        "max_fraction_of_allowed_error": summary["max_fraction_of_allowed_error"],
    }
    for name, weights in WEIGHTS.items():
        grid = surface(fitted, weights)
        validate(TILE, grid, "n")
        inc = endpoint_card(fitted, weights)
        (out / (name + ".inc")).write_text(inc)
        (out / (name + ".cir")).write_text(deck(TILE, "n", include=name + ".inc"))
        cap = TILE.capacity(grid)
        detail = dict(
            capacity_ua=cap,
            choice="single" if cap >= TILE.target else "fallback",
            fractions=weights,
            grid=grid,
        )
        if spice:
            detail["op"] = simulate(TILE, grid, "n", include_text=inc)
            detail["dc_max_error_ua"] = check_dc(inc, fitted)
            if detail["op"]["load_choice"] != detail["choice"]:
                raise RuntimeError("load test disagrees")
        report["models"][name] = detail
    if [r["choice"] for r in report["models"].values()] != ["fallback", "single"]:
        raise RuntimeError("missing reversal")
    save(out / "limits.json", report)
    return report


def extract(folder, data, output):
    """Post-lock checks using raw archives. Output-derived probes are diagnostics only."""
    cases = {}
    for track in ("etest", "mpw"):
        cases.update(inputs(data, track)[0])
    codes = {(x["study"], x["family"], x["site"]): x for x in cases.values()}
    with (data / "devices.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    extras = []
    for track, archive in (("etest", "ETest Tile.zip"), ("mpw", "MPW-5 Test Tile.zip")):
        verify(folder / archive, NIST[archive])
        with zipfile.ZipFile(folder / archive) as z:
            for r in rows:
                tile = "etest" if r["tile"] == "ETest" else "mpw"
                if tile != track or r["use"] != "4 K replay":
                    continue
                case = codes[track, r["family"], r["site"]]
                if r["curve"] == "IDVG" and case["id"] == SITE:
                    curves = {}
                    for sweep in parse_mdm(z.read(r["member"])):
                        if sweep.body == sweep.source == 0:
                            d, vec = sweep.magnitude("n")
                            curves[d] = list(vec.values())
                    fitted, worst = fit(curves)
                    save(
                        output / "anchors.json",
                        dict(id=SITE, fit=fitted, max_fraction_of_allowed_error=worst),
                    )
                cols = case["columns"]
                if r["curve"] != "IDVD" or bounds(TILE, cols).status != "ambiguous":
                    continue
                sealed = {}
                for sweep in parse_mdm(z.read(r["member"])):
                    if sweep.body == sweep.source == 0:
                        g, vec = sweep.magnitude(case["polarity"])
                        sealed[g] = vec
                # The IDVD points are part of the outcome, never unseen validation.
                cross = {d: [round(sealed[g][d], 1) for g in TILE.gates] for d in TILE.compliance}
                state = {
                    f"proxy_{d}mV": bounds(TILE, {**cols, d: y}).status for d, y in cross.items()
                }
                extras.append(
                    dict(
                        track=track,
                        id=case["id"],
                        **state,
                        proxy_200_1400mV=bounds(
                            TILE, {**cols, 200: cross[200], 1400: cross[1400]}
                        ).status,
                        all_three=bounds(TILE, {**cols, **cross}).status,
                        zero_error=bounds(TILE, cols, exact=True).status,
                    )
                )
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "post_lock_proxies.csv", extras)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/nist"))
    p.add_argument("--raw", type=Path)
    p.add_argument("--out", type=Path, default=Path(".work/limits"))
    p.add_argument("--spice", action="store_true")
    args = p.parse_args()
    if args.raw:
        extract(args.raw, args.data, args.out)
    print(witness(args.out if args.raw else args.data, args.out, args.spice))
