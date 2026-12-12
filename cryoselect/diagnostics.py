"""Post-scoring checks. None of these quantities is a policy input."""

from collections import defaultdict
from pathlib import Path

from .benchmark import acquire, inputs, train
from .core import Spec, bounds
from .policy import catalogue, fixed_order, stopping_cost
from .sources import inventory_uta, save, write_csv
from .spice import card, deck, simulate


def posthoc(spec, cases):
    """Full-cohort order optima, which are descriptive only."""
    totals = {}
    for pol in ("all", "p", "n"):
        group = [c["columns"] for c in cases.values() if pol == "all" or c["polarity"] == pol]
        pool = catalogue(spec, group)
        if len(pool) != len(group):
            raise ValueError("cannot compare proof masks on inconsistent cases")
        order = fixed_order(spec, pool)
        pos = tuple(spec.drains.index(k) for k in order)
        total = sum(stopping_cost(pos, row, (1 << len(spec.gates)) - 1) for row in pool)
        totals[pol] = dict(n=len(pool), sweeps=total, order_mv=list(order))
    return totals


def interior(cases, out, spice=False):
    """Two surfaces agree at all acquisition knots, but split at 550 mV."""
    spec = Spec(
        drains=(10, 370, 550, 740, 1110, 1480, 1850),
        compliance=(1480, 740, 550),
        weights=(0.025, 0.075, 1.0),
        target=1000.0,
        absolute=0.0,
        relative=0.0,
    )
    cols = cases["U01"]["columns"]
    base = bounds(spec, cols)
    if base.status != "ambiguous":
        raise ValueError("off-grid example no longer ambiguous")
    answer = dict(id="U01", capacity_interval_ua=[base.lo, base.hi], models={})
    for name, q in (("late", 0.25), ("early", 0.75)):
        grid = base.center()
        for row in grid:
            row[2] = (1 - q) * row[1] + q * row[3]
        model = card(spec, grid, "n")
        circuit = deck(spec, "n", include=name + ".inc")
        (out / (name + ".inc")).write_text(model)
        (out / (name + ".cir")).write_text(circuit)
        item = dict(grid=grid, capacity_ua=spec.capacity(grid))
        if spice:
            item["op"] = simulate(
                spec,
                grid,
                "n",
                include_text=model,
                circuit=circuit.replace(name + ".inc", "device.inc"),
            )
        answer["models"][name] = item
    return answer


def coverage(cases, raw, spec=Spec()):
    checks = []
    for method in ("decision", "dense"):
        for uid, c in cases.items():
            pool, _ = train(cases, c, spec)
            b, _, _ = acquire(spec, c, pool, method)
            cross = [
                [
                    b.lower[i][j] <= raw[uid][g][d] <= b.upper[i][j]
                    for j, d in enumerate(spec.drains)
                ]
                for i, g in enumerate(spec.gates)
            ]
            target = [cross[i][j] for i, j, _ in spec.modes]
            checks.append(
                dict(
                    id=uid,
                    method=method,
                    covered_modes=sum(target),
                    all_modes=all(target),
                    covered_knots=sum(map(sum, cross)),
                    all_knots=all(map(all, cross)),
                )
            )
    return checks


def main(source, out, spice):
    out.mkdir(parents=True, exist_ok=True)
    cases, _ = inputs(Path("data"))
    offgrid = interior(cases, out, spice)
    if any(
        (m["capacity_ua"] >= 1000) != (name == "early") for name, m in offgrid["models"].items()
    ):
        raise ValueError("missing reversal at the interior voltage")
    save(out / "posthoc.json", posthoc(Spec(), cases))
    if source is None:
        save(out / "offgrid.json", offgrid)
        return
    devices = inventory_uta(source, Path("data/uta_blobs.txt"), out / "reconstructed")
    raw = {
        d["code"]: {g: dict(zip(range(0, 1860, 10), v, strict=False)) for g, v in d["rows"].items()}
        for d in devices.values()
    }
    checks = coverage(cases, raw)
    write_csv(out / "crossings.csv", checks)
    totals = defaultdict(lambda: defaultdict(int))
    for row in checks:
        for k in ("covered_modes", "all_modes", "covered_knots", "all_knots"):
            totals[row["method"]][k] += row[k]
    save(out / "coverage.json", totals)
    offgrid["nominal_held_out_ua"] = round(raw["U01"][1850][550], 5)
    save(out / "offgrid.json", offgrid)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, nargs="?", help="77 K data for additional held-out checks")
    p.add_argument("--out", type=Path, default=Path(".work/details"))
    p.add_argument("--spice", action="store_true")
    args = p.parse_args()
    main(args.source, args.out, args.spice)
