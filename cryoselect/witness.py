"""Constructive non-identification and the cost lower-bound instance."""

from dataclasses import replace
from itertools import product

from .core import Spec, bounds, certificate
from .policy import run
from .sources import save
from .spice import card, deck, simulate, validate


def interpolate(points, x):
    if x <= points[0][0]:
        return points[0][1]
    for (a, u), (b, v) in zip(points, points[1:], strict=False):
        if x <= b:
            return u + (v - u) * (x - a) / (b - a)
    return points[-1][1]


def representative(spec, seen):
    """One feasible sparse model. Hold the last measured drain level flat."""
    if not seen:
        raise ValueError("no acquired sweeps for fitting")
    center = bounds(spec, seen).center()
    rows = []
    for row in center:
        knots = [(0, 0.0)] + [(d, x) for d, x in zip(spec.drains, row, strict=False) if d in seen]
        rows.append([interpolate(knots, d) for d in spec.drains])
    return rows


def reversals(spec, partial):
    """This construction never sees the withheld column."""
    if set(partial) != {10, 740, 1480} or spec.drains != Spec().drains:
        raise ValueError("expected the documented three-sweep witness")
    base = representative(spec, partial)
    if bounds(spec, partial).status != "ambiguous":
        raise ValueError("partial data already decide or are infeasible")
    result = {}
    for name, fraction in (("weak", 0.025), ("strong", 0.85)):
        grid = [list(row) for row in base]
        for row in grid:
            row[1] = row[0] + fraction * (row[2] - row[0])
        validate(spec, grid, "n")
        result[name] = grid
    return result


def consistent(spec, grid, seen):
    for d, obs in seen.items():
        j = spec.drains.index(d)
        for row, y in zip(grid, obs, strict=False):
            a, b = spec.interval(y)
            if not a <= row[j] <= b:
                return False
    return True


def examples(cases, out, spice=False):
    spec = Spec()
    out.mkdir(exist_ok=True, parents=True)
    cols = cases["U01"]["columns"]
    partial = {d: cols[d] for d in (10, 740, 1480)}
    box = bounds(spec, partial)
    report = {"id": "U01", "partial": partial, "capacity_interval": [box.lo, box.hi]}
    pair = reversals(spec, partial)
    withheld = {370: cols[370]}
    updated = bounds(spec, {**partial, **withheld})
    report.update(
        revealed=withheld, after=updated.status, after_interval=[updated.lo, updated.hi], models={}
    )
    models = [(name, grid, "n") for name, grid in pair.items()]
    for name, grid in pair.items():
        report["models"][name] = dict(
            grid=grid,
            capacity=spec.capacity(grid),
            consistent=consistent(spec, grid, partial),
            survives=consistent(spec, grid, withheld),
        )
    if not (
        spec.capacity(pair["weak"]) < spec.target <= spec.capacity(pair["strong"])
        and all(m["consistent"] for m in report["models"].values())
        and not report["models"]["weak"]["survives"]
        and report["models"]["strong"]["survives"]
        and updated.status == "single"
    ):
        raise RuntimeError("decision reversal failed")
    remaining = {}
    for device in ("U09", "U13"):
        full = cases[device]["columns"]
        b = bounds(spec, full)
        if b.status != "ambiguous":
            raise RuntimeError("dense witness must abstain")
        for tag, grid in (("lower", b.lower), ("upper", b.upper)):
            if not consistent(spec, grid, full):
                raise RuntimeError("dense witness violates readings")
            models.append((device + "_" + tag, grid, "p"))
        remaining[device] = [b.lo, b.hi]
    report["dense_ambiguity"] = remaining
    for name, grid, pol in models:
        model = card(spec, grid, pol)
        circuit = deck(spec, pol, include=name + ".inc")
        (out / (name + ".inc")).write_text(model)
        (out / (name + ".cir")).write_text(circuit)
        if spice:
            # Identical include contents, renamed in the temporary directory.
            result = simulate(
                spec,
                grid,
                pol,
                include_text=model,
                circuit=circuit.replace(name + ".inc", "device.inc"),
            )
            expected = "single" if spec.capacity(grid) >= spec.target else "fallback"
            if result["load_choice"] != expected:
                raise RuntimeError("SPICE disagrees with lattice")
            report.setdefault("spice", {})[name] = result
    save(out / "witness.json", report)
    return report


def hard_family():
    """Independent, incomparable target crossings. Proof in the paper."""
    spec = replace(Spec(), absolute=0.0, relative=0.0)
    for state in product((0, 1), repeat=len(spec.gates)):
        cols = {}
        for k, d in enumerate(spec.drains):
            values = []
            for h in range(len(spec.gates)):
                x = 0.0
                for i, j, w in spec.modes:
                    if i <= h and j <= k:
                        high = (i, j) != (h, k) or state[i]
                        x = max(x, (1.2 if high else 0.8) * spec.target * w)
                values.append(x)
            cols[d] = values
        yield spec, state, cols


def prove():
    records = []
    for spec, state, cols in hard_family():
        b, trace = run("decision", spec, lambda d, columns=cols: (columns[d], None))
        cost, subset = certificate(spec, cols)
        if b.status != ("single" if all(state) else "fallback"):
            raise RuntimeError("policy failed hard family")
        records.append(
            dict(
                bits=list(state),
                answer=b.status,
                optimum=cost,
                certificate=list(subset),
                actions=[t["drain_mv"] for t in trace],
            )
        )
    if records[-1]["optimum"] != 3 or max(len(r["actions"]) for r in records) != 3:
        raise RuntimeError("cost proof check failed")
    return records
