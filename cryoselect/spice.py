"""DC-only ngspice cards and independent loaded operating point checks."""

import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def _number(x):
    if not math.isfinite(x):
        raise ValueError("SPICE input must be finite")
    return f"{x:.13g}"


def validate(spec, grid, pol):
    if pol not in ("n", "p") or len(grid) != len(spec.gates):
        raise ValueError("invalid card polarity or shape")
    for i, row in enumerate(grid):
        if len(row) != len(spec.drains):
            raise ValueError("invalid number of drain knots")
        for j, val in enumerate(row):
            if (
                not 0 <= val <= spec.cap
                or (j and val < row[j - 1] - 1e-9)
                or (i and val < grid[i - 1][j] - 1e-9)
            ):
                raise ValueError("negative or nonmonotone current")


def pwl(node, xs, ys, sign):
    control = f"max(0,min({_number(xs[-1] / 1000)},{sign}*v({node},s)))"
    table = ",".join(f"{_number(x / 1000)},{_number(y)}" for x, y in zip(xs, ys, strict=False))
    return f"pwl({control},0,0,{table})"


def card(spec, grid, pol, name="CELL"):
    """Behavioral drain current, with piecewise-linear hats in gate voltage."""
    validate(spec, grid, pol)
    if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_]*", name):
        raise ValueError("invalid subcircuit name")
    sign = 1 if pol == "n" else -1
    parts = []
    for i, row in enumerate(grid):
        hat = pwl("g", spec.gates, [int(i == j) for j in range(len(grid))], sign)
        amp = pwl("d", spec.drains, row, sign)
        parts.append(hat + "*\n+ " + amp)
    return (
        f"* {pol}MOS, D G S, body tied to S. Fixed-temperature DC only.\n"
        "* Interpolation and clamps are numerical extensions. See model card.\n"
        f".subckt {name} d g s\nBchannel d s I={sign}e-6*(\n+ "
        + " +\n+ ".join(parts)
        + f")\n.ends {name}\n"
    )


def deck(spec, pol, name="CELL", include="device.inc"):
    """Independent loads plus voltage-clamped checks at all target crossings."""
    s = 1 if pol == "n" else -1
    supply = spec.drains[-1] / 1000
    if supply <= max(spec.compliance) / 1000:
        supply = max(spec.compliance) / 1000 + 0.1
    lines = [
        "Three DC loads and compliance probes",
        f".include {include}",
        ".options reltol=1e-8 abstol=1e-14 vntol=1e-10",
        f"Vrail rail 0 {_number(s * supply)}",
    ]
    signals = []
    for i, j, w in spec.modes:
        d = spec.drains[j] / 1000
        r = (supply - d) / (spec.target * 1e-6 * w)
        lines.extend(
            [
                f"Vg{i} g{i} 0 {_number(s * spec.gates[i] / 1000)}",
                f"R{i} rail y{i} {_number(r)}",
                f"X{i} y{i} g{i} 0 {name}",
                f"Vtest{i} test{i} 0 {_number(s * d)}",
                f"Xtest{i} test{i} g{i} 0 {name}",
            ]
        )
        signals.extend([f"v(y{i})", f"i(vtest{i})"])
    lines += [
        ".control",
        "set wr_singlescale",
        "set numdgt=15",
        "op",
        "wrdata op.dat " + " ".join(signals),
        "quit",
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def executable():
    if shutil.which("ngspice"):
        return ["ngspice"]
    if shutil.which("stackplus-native"):
        return ["stackplus-native", "ngspice"]
    raise RuntimeError("ngspice is required to run SPICE checks")


def simulate(spec, grid, pol, work=Path(".work"), *, include_text=None, circuit=None):
    """Run an actual ngspice process. Verify numeric output, currents and load KCL."""
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work, ignore_cleanup_errors=True) as folder:
        tmp = Path(folder)
        (tmp / "device.inc").write_text(include_text or card(spec, grid, pol))
        (tmp / "check.cir").write_text(circuit or deck(spec, pol))
        job = subprocess.run(
            executable() + ["-n", "-b", "check.cir"],
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=30,
        )
        log = job.stdout + "\n" + job.stderr
        if (
            job.returncode != 0
            or not (tmp / "op.dat").is_file()
            or re.search(r"(?i)(fatal|error:|failed to converge|aborted|singular matrix)", log)
        ):
            raise RuntimeError("ngspice operating point failed\n" + log[-1600:])
        data = (tmp / "op.dat").read_text().strip().splitlines()
        if len(data) != 1:
            raise RuntimeError("expected exactly one operating point")
        values = list(map(float, data[0].split()))
    if len(values) != 1 + 2 * len(grid) or not all(map(math.isfinite, values)):
        raise RuntimeError("invalid ngspice output")
    s = 1 if pol == "n" else -1
    vout = [s * v * 1000 for v in values[1::2]]
    test = [-s * i * 1e6 for i in values[2::2]]
    capacity = min(x / w for x, w in zip(test, spec.weights, strict=False))
    err = max(abs(test[i] - grid[i][j]) for i, j, _ in spec.modes)
    supply = spec.drains[-1]
    if supply <= max(spec.compliance):
        supply = max(spec.compliance) + 100
    residual = []
    for i, j, w in spec.modes:
        v = vout[i]
        if not -1e-4 <= v <= supply + 1e-4:
            raise RuntimeError("out-of-rail load result")
        knots = [(0, 0.0)] + list(zip(spec.drains, grid[i], strict=False))
        current = grid[i][-1]
        for (a, x), (b, y) in zip(knots, knots[1:], strict=False):
            if v <= b:
                current = x + (y - x) * (v - a) / (b - a)
                break
        load = spec.target * w * (supply - v) / (supply - spec.drains[j])
        residual.append(abs(current - load))
    if err > 2e-4 or max(residual) > 2e-3:
        raise RuntimeError(f"inconsistent circuit: probe error {err}, KCL {residual}")
    return dict(
        converged=True,
        capacity_ua=round(capacity, 7),
        abs_vout_mv=[round(v, 6) for v in vout],
        max_probe_error_ua=float(f"{err:.4g}"),
        max_kcl_error_ua=float(f"{max(residual):.4g}"),
        load_choice="single"
        if all(v <= d + 1e-5 for v, d in zip(vout, spec.compliance, strict=False))
        else "fallback",
    )
