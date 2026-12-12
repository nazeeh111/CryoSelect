"""Compact robustness checks on the two NIST 4 K cohorts, using frozen priors."""

import argparse
from dataclasses import replace
from pathlib import Path

from .benchmark import benchmark, inputs
from .core import bounds
from .sources import write_csv
from .tiles import METHODS, TILE


def study(source, out):
    out.mkdir(parents=True, exist_ok=True)
    logs = []
    costs = []
    for t in ("etest", "mpw"):
        cases, labels = inputs(source, t)
        for gain in (0.8, 1.0, 1.2):
            # The test device alone is shifted after the historical table is
            # frozen. Keep the reference and train/test folds fixed.
            shifted = {
                uid: dict(
                    x,
                    columns={
                        d: [round(gain * v, 5) for v in col] for d, col in x["columns"].items()
                    },
                )
                for uid, x in cases.items()
            }
            for abs_ua, rel in ((0.05, 0.0), (0.15, 0.01), (0.25, 0.05), (0.5, 0.1)):
                spec = replace(TILE, absolute=abs_ua, relative=rel)
                results = benchmark(
                    shifted, labels, spec, methods=("decision", "dense"), training=cases
                )
                for method, r in results["summary"].items():
                    logs.append(
                        dict(track=t, gain=gain, absolute=abs_ua, relative=rel, method=method, **r)
                    )
        for budget in (1, 2):
            methods = [m for m in METHODS if m != "dense" or budget == 2]
            results = benchmark(cases, labels, TILE, methods=methods, budget=budget)
            for method, r in results["summary"].items():
                costs.append(dict(track=t, budget=budget, method=method, **r))
    write_csv(out / "stress.csv", logs)
    write_csv(out / "budgets.csv", costs)


def fixed_diagnostic(data, out):
    """Pure hindsight check. These first biases were selected after inspecting all data."""
    cases, labels = inputs(data)
    rows = []
    for uid, c in cases.items():
        from .core import Spec, assess

        d = 370 if c["polarity"] == "n" else 1480
        box = bounds(Spec(), {d: c["columns"][d]})
        rows.append(
            dict(
                id=uid,
                first_mv=d,
                status=box.status,
                **assess(Spec(), box, labels[uid]["reference_ua"]),
            )
        )
    write_csv(out / "posthoc_one.csv", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path(".work/sensitivity"))
    opt = p.parse_args()
    study(Path("data/nist"), opt.out)
    fixed_diagnostic(Path("data"), opt.out)
