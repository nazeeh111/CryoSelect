"""Leave-geometry-out replay. Acquisition-only policies, separate evaluator."""

import json
from dataclasses import replace
from pathlib import Path
from statistics import mean, median

from .core import Spec, assess, certificate
from .policy import METHODS, catalogue, elr_grid, run
from .sources import save, write_csv
from .spice import simulate
from .witness import interpolate, representative


def load_cases(path):
    result = {}
    for item in json.loads(Path(path).read_text()):
        if item["id"] in result:
            raise ValueError("duplicate record")
        item["columns"] = {int(k): tuple(v) for k, v in item["columns"].items()}
        result[item["id"]] = item
    return result


def trainable(donor, case):
    return (
        donor["id"] != case["id"]
        and donor["study"] == case["study"]
        and donor["family"] == case["family"]
        and donor["temp_K"] == case["temp_K"]
        and donor["group"] != case["group"]
    )


def train(cases, case, spec):
    donors = [x for x in cases.values() if trainable(x, case)]
    pool = catalogue(spec, [x["columns"] for x in donors])
    return pool, [x["id"] for x in donors]


def acquire(spec, case, pool, method, budget=None):
    """The policy sees the return value of reveal(), never its backing case."""
    seen = {}

    def reveal(d):
        if d in seen:
            raise RuntimeError("repeat requests are outside this menu")
        seen[d] = case["columns"][d]
        params = case["elr"] if d == spec.menu[0] else None
        return seen[d], params

    box, steps = run(method, spec, reveal, pool, budget)
    if box.status == "mismatch" or not seen:
        grid = None
    elif method == "elr":
        grid = elr_grid(spec, case["elr"])
    else:
        grid = representative(spec, seen)
    return box, steps, grid


def summarize(logs):
    count = len(logs)
    accepted = [r for r in logs if not r["refused"]]
    gaps = [
        r["cost"] - r["lower_bound"]
        for r in accepted
        if r["lower_bound"] is not None and r["method"] != "elr"
    ]
    wrong = sum(r["wrong"] for r in accepted)
    covered = [r["covered"] for r in logs if r["covered"] is not None]
    return dict(
        n=count,
        decided=len(accepted),
        wrong=wrong,
        error_decided=wrong / len(accepted) if accepted else None,
        refused=count - len(accepted),
        refusal_rate=1 - len(accepted) / count,
        mean_regret_decided=mean(r["regret"] for r in accepted) if accepted else None,
        mean_loss=mean(r["loss"] for r in logs),
        coverage=mean(covered) if covered else None,
        mismatches=sum(r["status"] == "mismatch" for r in logs),
        sweeps=sum(r["cost"] for r in logs),
        mean_sweeps=mean(r["cost"] for r in logs),
        mean_decided_sweeps=mean(r["cost"] for r in accepted) if accepted else None,
        mean_points=mean(r["points"] for r in logs),
        mean_excess_if_certified=mean(gaps) if gaps else None,
        at_lower_bound=sum(g == 0 for g in gaps) if gaps else None,
    )


def benchmark(
    cases, labels, spec=Spec(), methods=METHODS, budget=None, spice=False, raw=None, training=None
):
    """All methods share the action menu, stopping test and scoring, except
    unguarded square-law extraction (point prediction) and forced dense cost.
    """
    logs, sims, held, folds = [], [], [], []
    if set(cases) != set(labels):
        raise ValueError("score keys differ from acquisition cohort")
    for uid, case in cases.items():
        if set(case["columns"]) != set(spec.menu):
            raise ValueError("incompatible action menu")
        pool, donors = train(cases if training is None else training, case, spec)
        folds.append(
            dict(
                id=uid,
                group=case["group"],
                family=case["family"],
                eligible=donors,
                consistent_donors=len(pool),
            )
        )
        trials = {m: acquire(spec, case, pool, m, budget) for m in methods}
        # Even the hindsight certificate only runs after the last action.
        cert = certificate(spec, case["columns"])
        ref = labels[uid]
        for method, (box, steps, grid) in trials.items():
            score = assess(spec, box, ref["reference_ua"])
            if method == "elr":
                score["covered"] = None  # Point-only baseline has no interval.
            if method != "elr" and cert and not score["refused"] and len(steps) < cert[0]:
                raise RuntimeError("beaten an exact lower bound")
            record = dict(
                id=uid,
                group=case["group"],
                method=method,
                steps=steps,
                status=box.status,
                lo=box.lo,
                hi=box.hi,
                cost=len(steps),
                points=case["points_per_sweep"] * len(steps),
                measured_seconds=None,
                lower_bound=cert[0] if cert else None,
                optimal_subset=list(cert[1]) if cert else None,
                reference_ua=ref["reference_ua"],
                **score,
            )
            logs.append(record)
            if raw is not None and grid is not None:
                # Each device gets equal weight after pooling only its three
                # sealed output sweeps. No near-zero denominators per point.
                errors, values = [], []
                for i, g in enumerate(spec.gates):
                    knots = [(0, 0.0)] + list(zip(spec.drains, grid[i], strict=False))
                    for d, y in raw[uid][g]:
                        errors.append(abs(interpolate(knots, d) - y))
                        values.append(abs(y))
                held.append(
                    dict(
                        id=uid,
                        method=method,
                        points=len(values),
                        norm_mae=sum(errors) / sum(values),
                    )
                )
            if spice and grid is not None:
                try:
                    op = simulate(spec, grid, case["polarity"])
                    if not score["refused"] and op["load_choice"] != box.status:
                        raise RuntimeError("model/decision disagreement")
                    sims.append(dict(id=uid, method=method, **op))
                except (OSError, RuntimeError, ValueError) as exc:
                    sims.append(dict(id=uid, method=method, converged=False, error=str(exc)))
    summary = {}
    for method in methods:
        row = summarize([r for r in logs if r["method"] == method])
        if spice:
            results = [r for r in sims if r["method"] == method]
            row.update(converged=sum(r["converged"] for r in results), simulated=len(results))
        if raw is not None:
            errors = [r["norm_mae"] for r in held if r["method"] == method]
            row["median_curve_nmae"] = median(errors) if errors else None
        summary[method] = row
    return dict(summary=summary, replays=logs, simulations=sims, curves=held, folds=folds)


def inputs(folder, name="uta"):
    cases = load_cases(folder / (name + "_inputs.json"))
    scores = json.loads((folder / (name + "_scores.json")).read_text())
    if len(scores) != len(set(x["id"] for x in scores)):
        raise ValueError("duplicate reference label")
    return cases, {x["id"]: x for x in scores}


def export(results, out):
    out.mkdir(parents=True, exist_ok=True)
    for key, value in results.items():
        if value:
            save(out / (key + ".json"), value)
    write_csv(out / "summary.csv", [dict(method=m, **v) for m, v in results["summary"].items()])
    if any(not x["converged"] for x in results["simulations"]):
        raise RuntimeError("a simulator check failed, see simulations.json")


def sensitivity(cases, labels, out, spec=Spec()):
    rows = []
    for k in range(1, len(spec.menu) + 1):
        methods = tuple(m for m in METHODS if m != "dense" or k == len(spec.menu))
        results = benchmark(cases, labels, spec, methods, budget=k)
        for m, s in results["summary"].items():
            rows.append(dict(budget=k, method=m, **s))
    write_csv(out / "budgets.csv", rows)
    rows = []
    for target in (1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0):
        results = benchmark(cases, labels, replace(spec, target=target))
        for m, s in results["summary"].items():
            rows.append(dict(target=target, method=m, **s))
    write_csv(out / "targets.csv", rows)
    # Add a controlled cross-sweep gain error to every acquired transfer.
    # Hold scores fixed. This is a perturbation, not another device.
    rows = []
    for absolute, relative in ((0.05, 0.0), (0.15, 0.01), (0.25, 0.05), (0.50, 0.10)):
        for gain in (0.8, 1.0, 1.2):
            stress = {
                uid: dict(
                    c,
                    columns={
                        d: [round(gain * x, 5) for x in vec] for d, vec in c["columns"].items()
                    },
                )
                for uid, c in cases.items()
            }
            for regime, historical in (("frozen", cases), ("rescaled", stress)):
                results = benchmark(
                    stress,
                    labels,
                    replace(spec, absolute=absolute, relative=relative),
                    methods=("decision", "dense"),
                    training=historical,
                )
                for m, s in results["summary"].items():
                    rows.append(
                        dict(
                            training=regime,
                            absolute=absolute,
                            relative=relative,
                            gain=gain,
                            method=m,
                            **s,
                        )
                    )
    write_csv(out / "stress.csv", rows)
